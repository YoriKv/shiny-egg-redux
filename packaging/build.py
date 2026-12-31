#!/usr/bin/env python3
"""Freeze the editor into a standalone app with PyInstaller.

This is the editor's one build recipe. ``.github/workflows/release.yml`` runs
this same script on each runner, so a local build is exactly what a release
ships, with no second copy of the flags to drift out of step.

    python3 packaging/build.py                    # dist/shiny-egg (.app on macOS)
    python3 packaging/build.py --archive          # ... plus the release archive
    python3 packaging/build.py --appimage         # ... plus the AppImage (Linux)
    python3 packaging/build.py --target windows   # the Windows app, from WSL

PyInstaller is not a cross-compiler: it freezes the interpreter it runs under.
So a build targets the OS it runs on, with one exception -- under WSL,
``--target windows`` reaches the Windows interpreter as ``uv.exe`` over interop,
while every other step (the licence, the archive) runs here.

Standard library only, and it drives ``uv run --with pyinstaller``, so it needs
no environment of its own: any Python 3.9+ with ``uv`` on PATH will do.

The output is not a release unless CI made it: nothing local versions, signs or
notarises it, and ``THIRD-PARTY.md`` inside a local build is stamped as one, so
a binary handed to someone cannot be taken for a released one.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import platform
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

# The core's pin and patch stamp, shared with build_mesen_core.py.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mesen_pin  # noqa: E402

# Located from the script rather than from git: under WSL `git.exe rev-parse`
# answers in Windows form, which a POSIX path cannot take.
REPO_ROOT = Path(__file__).resolve().parent.parent
DIST = REPO_ROOT / "dist"
BUILD = REPO_ROOT / "build"

APP_NAME = "shiny-egg"
# Every path PyInstaller is handed from the checkout is repository-relative and
# forward-slashed, with the repository as the working directory. That is the one
# spelling both the native interpreter and a Windows one driven from WSL read
# the same way: a POSIX absolute path means nothing to uv.exe.
ENTRY_POINT = "editor/shiny_egg/__main__.py"
# The yi_tools modules the build reads as source at run time, to key its cache
# of compiled streams (`yi_tools.packed.CODEC_SOURCES`). PyInstaller ships a
# module compiled, so the sources of these are added beside their .pyc, and
# Python imports the source of the two.
CODEC_SOURCES = ("lz2", "lz16", "stream_codec")
VERSION_FILE = REPO_ROOT / "editor" / "shiny_egg" / "__init__.py"
CHANGELOG = REPO_ROOT / "CHANGELOG.md"

# The committed Mesen cores, one directory per <os>-<arch>
# (packaging/build_mesen_core.py), and where the bundle carries this platform's:
# the same path under the bundle's data root, which `yi_tools.paths.REPOSITORY`
# names in a frozen app.
CORE_ROOT = "mesen-cores"

# The AppImage's desktop file and AppStream metadata, both named after the
# reverse-DNS id software centres key them by. The last segment is underscored
# because AppStream discourages a hyphen there.
LINUX_PACKAGING = REPO_ROOT / "packaging" / "linux"
APP_ID = "io.github.yorikv.shiny_egg_redux"
# The 256x256 icon packaging/make_icons.py derives from the app icon.
APP_ICON = REPO_ROOT / "packaging" / "shiny-egg.png"

# Where releases are published. The AppImage's embedded update information
# points here.
PUBLIC_REPOSITORY = "YoriKv/shiny-egg-redux"

# PyInstaller stamps LSMinimumSystemVersion from the build Python's own
# deployment target (11.0 on arm64), but the app's real floor is Qt's: PySide6
# 6.10+ wheels are macosx_13_0. Stamping the honest minimum gets older systems a
# clear "requires macOS 13" dialog instead of a launch crash.
MACOS_MIN_VERSION = "13.0"

# Homebrew's sdl2 is sdl2-compat: a shim the macOS core links that opens SDL3
# by this name when it loads, first beside itself. PyInstaller's dependency
# analysis bundles the shim and cannot see the open, so the build bundles SDL3
# beside it.
SDL2_SHIM = "libSDL2-2.0.0.dylib"
SDL3_NAME = "libSDL3.dylib"


# ── Targets ──────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Target:
    """One leg of the release: what is frozen, with what, and what it ships as."""

    system: str  # windows | linux | macos
    slug: str  # the release asset is filed under shiny-egg-<slug>
    core: str  # the core's <os>-<arch> directory under mesen-cores/
    library: str  # the core's file name in that directory
    asar: str  # the assembler binary, under yi/
    icon: str | None  # the build-time icon; Linux has none
    appimage_arch: str | None = None  # Linux only: the AppImage's architecture

    @property
    def separator(self) -> str:
        """PyInstaller's SOURCE<sep>DEST separator, which is the *target's* --
        a Windows PyInstaller wants ``;`` even when WSL is the one calling it."""
        return ";" if self.system == "windows" else ":"

    @property
    def app_path(self) -> str:
        """What PyInstaller leaves in dist/: --windowed makes a bundle on macOS."""
        if self.system == "macos":
            return f"dist/{APP_NAME}.app"
        return f"dist/{APP_NAME}"

    @property
    def licence_dir(self) -> str:
        """Where LICENSE and THIRD-PARTY.md go: beside the executable for the
        onedir builds, in Resources/ for the macOS bundle."""
        if self.system == "macos":
            return f"{self.app_path}/Contents/Resources"
        return self.app_path

    @property
    def launcher(self) -> str:
        """The executable a person runs."""
        if self.system == "macos":
            return f"{self.app_path}/Contents/MacOS/{APP_NAME}"
        if self.system == "windows":
            return f"{self.app_path}/{APP_NAME}.exe"
        return f"{self.app_path}/{APP_NAME}"

    @property
    def archive(self) -> str:
        """The release archive, under dist/."""
        suffix = ".tar.gz" if self.system == "linux" else ".zip"
        return f"{APP_NAME}-{self.slug}{suffix}"

    @property
    def appimage(self) -> str | None:
        """The AppImage, under dist/. No version in the name: the embedded update
        information points at the latest release's asset of this exact name."""
        if self.appimage_arch is None:
            return None
        return f"{APP_NAME}-{self.appimage_arch}.AppImage"

    def assets(self, *, appimage: bool) -> list[str]:
        """Every file this leg publishes, as named under dist/."""
        names = [self.archive]
        if appimage and self.appimage:
            names += [self.appimage, f"{self.appimage}.zsync"]
        return names


#: One entry per release asset, keyed by (system, normalised machine). uv's
#: Python is single-arch, so PyInstaller cannot emit a universal2 app: the two
#: macOS assets come from two runners, told apart by the machine they ran on.
#: The macOS assembler is one universal Mach-O that serves both.
TARGETS: dict[tuple[str, str], Target] = {
    # Embedded into the .exe and shown in Explorer and the taskbar.
    ("windows", "x64"): Target(
        "windows",
        "win",
        "windows-x64",
        "MesenCore.dll",
        "asar.exe",
        "packaging/shiny-egg.ico",
    ),
    # Linux has no build-time icon; the app sets its window icon at runtime.
    ("linux", "x64"): Target(
        "linux", "linux", "linux-x64", "MesenCore.so", "asar", None, "x86_64"
    ),
    # Baked into the app's Info.plist and shown in the Dock and Finder.
    ("macos", "arm64"): Target(
        "macos",
        "mac-arm64",
        "macos-arm64",
        "MesenCore.dylib",
        "asar-macos",
        "packaging/shiny-egg.icns",
    ),
    ("macos", "x64"): Target(
        "macos",
        "mac-intel",
        "macos-x64",
        "MesenCore.dylib",
        "asar-macos",
        "packaging/shiny-egg.icns",
    ),
}

_MACHINES = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}


def normalise_machine(machine: str) -> str:
    """``platform.machine()`` in the <os>-<arch> spelling the core directories use."""
    return _MACHINES.get(machine.lower(), machine.lower())


def host_system() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    if sys.platform.startswith("linux"):
        return "linux"
    die(f"unsupported platform: {sys.platform}")


def is_wsl() -> bool:
    return sys.platform.startswith("linux") and (
        "WSL_DISTRO_NAME" in os.environ or "microsoft" in platform.release().lower()
    )


def resolve_target(system: str, machine: str) -> Target:
    target = TARGETS.get((system, normalise_machine(machine)))
    if target is None:
        die(f"no recipe for {system} on {machine}; known: {sorted(TARGETS)}")
    return target


# ── Environment ──────────────────────────────────────────────────────────────
def uv_invocation(
    environ: Mapping[str, str],
    *,
    host: str,
    target: Target,
    wsl: bool,
    venv_linux: bool,
) -> tuple[str, dict[str, str]]:
    """The uv executable to freeze with, and the environment to give it.

    This checkout keeps two virtualenvs: ``.venv`` for Windows and
    ``.venv-linux`` for WSL, which ``.envrc`` selects through
    ``UV_PROJECT_ENVIRONMENT``.
    """
    env = dict(environ)
    if target.system == "windows" and host == "linux":
        # The Windows uv, reached over interop. UV_PROJECT_ENVIRONMENT is dropped
        # because handing .envrc's `.venv-linux` to it would fill the Linux
        # environment with Windows wheels; unset, uv.exe takes its default,
        # .venv. VIRTUAL_ENV names the Linux one too, and goes for the same
        # reason should WSLENV ever carry it across.
        env.pop("UV_PROJECT_ENVIRONMENT", None)
        env.pop("VIRTUAL_ENV", None)
        return "uv.exe", env
    if host == "linux" and "UV_PROJECT_ENVIRONMENT" not in env and (wsl or venv_linux):
        # Named rather than inherited: without direnv loaded, a bare `uv` would
        # target .venv and overwrite the Windows environment with Linux binaries.
        # CI has neither venv and is not WSL, so it keeps the `.venv` that
        # `uv sync --frozen` made.
        env["UV_PROJECT_ENVIRONMENT"] = ".venv-linux"
    return "uv", env


# ── Shell helpers ────────────────────────────────────────────────────────────
def info(message: str = "") -> None:
    print(message, flush=True)


def die(message: str) -> NoReturn:
    print(f"error: {message}", file=sys.stderr, flush=True)
    raise SystemExit(1)


def show(cmd: list[str]) -> str:
    return subprocess.list2cmdline(cmd) if os.name == "nt" else shlex.join(cmd)


def run(
    cmd: list,
    *,
    dry_run: bool,
    env: Mapping[str, str] | None = None,
    cwd: Path = REPO_ROOT,
) -> None:
    parts = [str(part) for part in cmd]
    info(f"  $ {show(parts)}")
    if dry_run:
        return
    result = subprocess.run(parts, cwd=cwd, env=None if env is None else dict(env))
    if result.returncode != 0:
        die(f"command failed with exit code {result.returncode}: {show(parts)}")


def remove(path: Path, *, dry_run: bool) -> None:
    if not path.exists() and not path.is_symlink():
        return
    info(f"  rm -rf {path.relative_to(REPO_ROOT).as_posix()}")
    if not dry_run:
        shutil.rmtree(path) if path.is_dir() else path.unlink()


def read_version() -> str:
    """``__version__`` from the package, the single source of truth."""
    match = re.search(
        r'^__version__\s*=\s*"([^"]+)"', VERSION_FILE.read_text(encoding="utf-8"), re.M
    )
    if not match:
        die(f"could not read __version__ from {VERSION_FILE}")
    return match.group(1)


# ── Build steps ──────────────────────────────────────────────────────────────
#: How the committed cores are brought up to date; docs/development.md has it.
REFRESH_CORES = (
    "Run the 'Mesen core' workflow (`gh workflow run mesen-core.yml`), unpack "
    f"its mesen-cores-all artifact into {CORE_ROOT}/ and commit it."
)


def require_core(target: Target) -> None:
    """Stop before freezing when this platform's core is missing or was built
    from another pin or other patches: an app without one fails at the first
    level it opens, and a stale one is not what the release's source attachment
    describes."""
    folder = REPO_ROOT / CORE_ROOT / target.core
    for name in (target.library, "provenance.json"):
        if not (folder / name).is_file():
            die(f"no {CORE_ROOT}/{target.core}/{name}. {REFRESH_CORES}")
    built = json.loads((folder / "provenance.json").read_text()).get("stamp")
    if built is None:
        die(
            f"{CORE_ROOT}/{target.core}/provenance.json has no stamp, so the "
            f"core cannot be held to the current pin and patches. {REFRESH_CORES}"
        )
    if built != mesen_pin.stamp():
        die(
            f"{CORE_ROOT}/{target.core} was built from another pin or other "
            "patches than packaging/mesen-pin.json and packaging/mesen-patches/ "
            f"now name. {REFRESH_CORES}"
        )


def homebrew_prefix(formula: str) -> Path:
    """Where Homebrew keeps ``formula``, which it names whether installed or not."""
    brew = shutil.which("brew")
    if brew is None:
        die(f"brew not on PATH; a macOS build bundles Homebrew's {formula}")
    done = subprocess.run(
        [brew, "--prefix", formula], capture_output=True, text=True, check=False
    )
    if done.returncode != 0 or not done.stdout.strip():
        die(f"`brew --prefix {formula}` failed: {done.stderr.strip()}")
    return Path(done.stdout.strip())


def bundled_libraries(target: Target, prefix=homebrew_prefix) -> list[str]:
    """The libraries the freeze adds beside the dependency analysis' own: on
    macOS, Homebrew's SDL3 as ``SDL3_NAME``; elsewhere none."""
    if target.system != "macos":
        return []
    library = prefix("sdl3") / "lib" / SDL3_NAME
    if not library.exists():
        die(
            f"no {library}: the macOS app bundles SDL3 for the core's "
            "sdl2-compat. Run `brew install sdl3`."
        )
    return [str(library)]


def pyinstaller_command(
    target: Target,
    uv: str,
    *,
    clean: bool = False,
    libraries: Sequence[str] = (),
) -> list[str]:
    """The freeze.

    ``--windowed``: no console window on Windows and macOS (a no-op on Linux).
    ``--debug noarchive``: every module ships as a file and none in the
    executable's archive. The archive's importer exists in the main interpreter
    only, and a build compresses graphics in others (`yi_tools.packed.price`),
    which would find no module, the standard library's included. It turns no
    debug output on.
    PySide6's bundled PyInstaller hooks pull in the Qt plugins.
    ``--collect-data``: PyInstaller follows imports only, so the package's data
    files (shiny_egg/resources) must be collected explicitly or the frozen app
    starts without its icon or its fonts. pyinstaller comes in ephemerally with
    ``--with``, so it need not sit in the dev dependency group and uv.lock.

    **The disassembly ships with the app, and so do the assembler and the
    core.** The editor does not open a ROM: it assembles one, out of ``yi/src``
    and the assets extracted from the person's own cartridge, and draws levels
    by running it. So asar, ``src/`` and the core are runtime inputs. They land
    where ``yi_tools.paths`` looks in a frozen app: ``WORK_ROOT`` and
    ``REPOSITORY`` are both the bundle's data root (``sys._MEIPASS``), so
    ``src/``, the assembler and ``mesen-cores/<os>-<arch>/`` sit there as they
    sit beside ``yi_tools`` and at the repository root in a checkout. Nothing
    under ``yi/assets`` is named: game data never ships. ``CODEC_SOURCES`` land
    in ``yi_tools/``, where each module's ``__file__`` points in a frozen app.

    asar and the core come in with --add-binary: asar for the execute bit, which
    a data file does not keep, and the core for the dependency analysis that
    bundles what it links (SDL2, X11 and the rest, loaded and never called).
    That analysis sees links only: on macOS the SDL2 it bundles is the
    sdl2-compat shim, which opens SDL3 when it loads, so ``libraries`` (from
    `bundled_libraries`) puts SDL3 at the top level, beside the shim. Those are
    absolute paths, native to the macOS freeze. Homebrew's ``libSDL3.dylib`` is
    a symlink to ``libSDL3.0.dylib``, which is not collected, so PyInstaller
    copies the file it points to under the link's name.
    """
    sep = target.separator
    core = f"{CORE_ROOT}/{target.core}"
    cmd = [
        uv,
        "run",
        "--with",
        "pyinstaller",
        "pyinstaller",
        "--name",
        APP_NAME,
        "--windowed",
        "--debug",
        "noarchive",
        "--noconfirm",
    ]
    if clean:
        cmd.append("--clean")
    cmd += [
        "--add-binary",
        f"{core}/{target.library}{sep}{core}",
        "--add-data",
        f"{core}/provenance.json{sep}{core}",
        "--add-binary",
        f"yi/{target.asar}{sep}.",
        "--add-data",
        f"yi/src{sep}src",
        "--add-data",
        f"yi/asar-licenses{sep}asar-licenses",
        "--collect-data",
        "shiny_egg",
    ]
    for module in CODEC_SOURCES:
        cmd += ["--add-data", f"yi/yi_tools/{module}.py{sep}yi_tools"]
    for library in libraries:
        cmd += ["--add-binary", f"{library}{sep}."]
    if target.icon:
        cmd += ["--icon", target.icon]
    cmd.append(ENTRY_POINT)
    return cmd


def git_revision() -> str:
    """HEAD, through Windows git where there is one (this checkout's git is the
    Windows one; see CLAUDE.md), and the platform's own otherwise."""
    for git in ("git.exe", "git"):
        if not shutil.which(git):
            continue
        done = subprocess.run(
            [git, "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True
        )
        if done.returncode == 0 and done.stdout.strip():
            return done.stdout.strip()
    return "unknown"


def provenance_note(environ: Mapping[str, str], revision=git_revision) -> str:
    """What is appended to the bundled THIRD-PARTY.md: where this build came from.

    CI knows the repository, the commit and the tag; a local build names its
    revision and says it is not a release, since it has no tag to name.
    """
    if environ.get("GITHUB_ACTIONS") == "true":
        server = environ.get("GITHUB_SERVER_URL", "https://github.com")
        return (
            "\n## This release\n\n"
            f"- Source: {server}/{environ['GITHUB_REPOSITORY']}\n"
            f"- Revision: `{environ['GITHUB_SHA']}`\n"
            f"- Built: {environ['GITHUB_REF_NAME']}\n"
        )
    return (
        "\n## This build\n\n"
        f"- Built locally from revision `{revision()}`, not from a release tag.\n"
    )


def bundle_licence(target: Target, *, dry_run: bool) -> None:
    """Put the terms and the directions beside the executable.

    The GPL asks every binary handed out to carry a copy of the licence.
    THIRD-PARTY.md travels with LICENSE because it does a different job: it is
    the "clear directions next to the object code" GPLv3 section 6d asks for
    when the corresponding source for a bundled component -- the Mesen core --
    lives in someone else's repository.

    Runs before the macOS re-sign: adding a file to a signed bundle invalidates
    its signature.
    """
    destination = REPO_ROOT / target.licence_dir
    info(f"  LICENSE THIRD-PARTY.md -> {target.licence_dir}/ (+ provenance)")
    if dry_run:
        return
    for name in ("LICENSE", "THIRD-PARTY.md"):
        shutil.copy2(REPO_ROOT / name, destination / name)
    # newline="\n": LF on every runner, as the repository writes it.
    with (destination / "THIRD-PARTY.md").open(
        "a", encoding="utf-8", newline="\n"
    ) as f:
        f.write(provenance_note(os.environ))


def require_sdl3_bundled(target: Target, *, dry_run: bool) -> None:
    """Stop when the frozen .app lacks SDL3 beside its SDL2 shim. Launching the
    app proves nothing on a machine with Homebrew's SDL3, the build's own."""
    app = REPO_ROOT / target.app_path
    info(f"  {SDL3_NAME} beside {SDL2_SHIM} in {target.app_path}")
    if dry_run:
        return
    shims = [path for path in app.rglob(SDL2_SHIM) if not path.is_symlink()]
    if len(shims) != 1:
        die(f"{target.app_path} holds {len(shims)} copies of {SDL2_SHIM}, not one")
    folder = shims[0].parent
    if not (folder / SDL3_NAME).is_file():
        die(
            f"{folder.relative_to(REPO_ROOT).as_posix()} has {SDL2_SHIM} without "
            f"{SDL3_NAME}, so the app cannot start on a Mac without Homebrew's SDL3"
        )


def stamp_macos_minimum(target: Target, *, dry_run: bool) -> None:
    """Write the honest LSMinimumSystemVersion into the bundle, then re-sign.

    Editing Info.plist invalidates the ad-hoc signature PyInstaller applied, and
    arm64 refuses to launch an unsigned binary, so the two always go together.
    """
    plist_path = REPO_ROOT / target.app_path / "Contents" / "Info.plist"
    info(f"  Info.plist: LSMinimumSystemVersion = {MACOS_MIN_VERSION}")
    if not dry_run:
        with plist_path.open("rb") as handle:
            plist = plistlib.load(handle)
        plist["LSMinimumSystemVersion"] = MACOS_MIN_VERSION
        with plist_path.open("wb") as handle:
            plistlib.dump(plist, handle)
    run(
        ["codesign", "--force", "--deep", "--sign", "-", target.app_path],
        dry_run=dry_run,
    )


def make_archive(target: Target, *, dry_run: bool) -> Path:
    """Pack the built app into this leg's release asset."""
    archive = DIST / target.archive
    app = REPO_ROOT / target.app_path
    if target.system == "macos":
        # ditto, not zipfile: a .app is full of symlinks and executable bits a
        # plain zip writer flattens, leaving an unlaunchable bundle. --keepParent
        # keeps shiny-egg.app as the archive's top level.
        run(["ditto", "-c", "-k", "--keepParent", app, archive], dry_run=dry_run)
        return archive
    if target.system == "windows":
        info(f"  zip {target.app_path}/* -> dist/{archive.name}")
        if not dry_run:
            # The folder's contents at the archive root, with no wrapping folder:
            # how the published Windows asset unpacks.
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
                for path in sorted(app.rglob("*")):
                    if path.is_file():
                        bundle.write(path, path.relative_to(app).as_posix())
        return archive
    info(f"  tar {target.app_path}/ -> dist/{archive.name}")
    if not dry_run:
        # tarfile keeps symlinks as symlinks and the exec bit, both of which the
        # Qt libraries in the onedir output need; the folder is the top level.
        with tarfile.open(archive, "w:gz") as bundle:
            bundle.add(app, arcname=APP_NAME)
    return archive


# ── The AppImage ─────────────────────────────────────────────────────────────
def release_date(changelog: str, version: str, today: datetime.date) -> str:
    """The date CHANGELOG.md gives this version, else today.

    release.sh stamps the heading's "unreleased" marker with the date before it
    tags, so a release build reads the release's own date; a build of
    unreleased work falls back to today.
    """
    match = re.search(
        rf"^## v{re.escape(version)} - (\d{{4}}-\d{{2}}-\d{{2}})\s*$", changelog, re.M
    )
    return match.group(1) if match else today.isoformat()


def stamp_appdata(appdata: str, version: str, date: str) -> str:
    """The AppStream metadata with this build's <releases> entry added.

    Stamped here rather than kept in the XML, so a release never has to edit the
    metadata to keep it honest.
    """
    if ET.fromstring(appdata).find("releases") is not None:
        die("packaging/linux's appdata already has <releases>; build.py adds it")
    releases = (
        f'  <releases>\n    <release version="{version}" date="{date}"/>\n'
        "  </releases>\n"
    )
    return appdata.replace("</component>", releases + "</component>", 1)


def assemble_appdir(target: Target, *, dry_run: bool) -> Path:
    """Lay the frozen app out as an AppDir for appimagetool.

    The top-level desktop file, icon, ``.DirIcon`` and executable ``AppRun`` are
    what the AppImage format requires; the copies under ``usr/share`` are where
    desktop integration and software catalogues look for them. LICENSE and the
    stamped THIRD-PARTY.md come along inside the app folder.
    """
    appdir = BUILD / "AppDir"
    info(f"  {target.app_path} -> {appdir.relative_to(REPO_ROOT).as_posix()}")
    if dry_run:
        return appdir
    if appdir.exists():
        shutil.rmtree(appdir)
    share = appdir / "usr" / "share"
    # Symlinks as symlinks: the onedir output relies on them, as for the tarball.
    shutil.copytree(
        REPO_ROOT / target.app_path, appdir / "usr" / "lib" / APP_NAME, symlinks=True
    )

    desktop = LINUX_PACKAGING / f"{APP_ID}.desktop"
    for where in (appdir, share / "applications"):
        where.mkdir(parents=True, exist_ok=True)
        shutil.copy2(desktop, where / desktop.name)

    icon_dir = share / "icons" / "hicolor" / "256x256" / "apps"
    icon_dir.mkdir(parents=True)
    for where in (
        appdir / f"{APP_NAME}.png",
        appdir / ".DirIcon",
        icon_dir / f"{APP_NAME}.png",
    ):
        shutil.copy2(APP_ICON, where)

    # The legacy .appdata.xml name, not .metainfo.xml: it is the one appimagetool
    # finds and the AppImage catalogue's lint validates.
    version = read_version()
    date = release_date(
        CHANGELOG.read_text(encoding="utf-8"), version, datetime.date.today()
    )
    appdata_name = f"{APP_ID}.appdata.xml"
    appdata = (LINUX_PACKAGING / appdata_name).read_text(encoding="utf-8")
    (share / "metainfo").mkdir()
    (share / "metainfo" / appdata_name).write_text(
        stamp_appdata(appdata, version, date), encoding="utf-8", newline="\n"
    )

    apprun = appdir / "AppRun"
    # The AppImage runtime sets APPDIR; the fallback lets an extracted AppDir
    # run on its own too.
    apprun.write_text(
        "#!/bin/sh\n"
        'HERE="${APPDIR:-$(dirname "$(readlink -f "$0")")}"\n'
        f'exec "$HERE/usr/lib/{APP_NAME}/{APP_NAME}" "$@"\n',
        encoding="utf-8",
        newline="\n",
    )
    apprun.chmod(0o755)
    return appdir


def update_information(target: Target) -> str:
    """Where an AppImage updater looks for the next release's delta index."""
    owner, repository = PUBLIC_REPOSITORY.split("/")
    return f"gh-releases-zsync|{owner}|{repository}|latest|{target.appimage}.zsync"


def make_appimage(target: Target, *, dry_run: bool) -> list[Path] | None:
    """Pack the frozen app into a type-2 AppImage plus its .zsync, or say why not.

    Nothing here fetches appimagetool. The release workflow puts a pinned one on
    PATH; a machine without one skips the AppImage and builds everything else.
    """
    tool = shutil.which("appimagetool")
    if tool is None:
        info(
            "  appimagetool is not on PATH, so no AppImage is built. The release "
            "workflow installs a pinned one; put appimagetool on PATH to build "
            "it here."
        )
        return None
    appdir = assemble_appdir(target, dry_run=dry_run)
    output = DIST / target.appimage
    zsync = DIST / f"{target.appimage}.zsync"
    for stale in (output, zsync):
        remove(stale, dry_run=dry_run)
    # appimagetool is an AppImage itself, and neither CI runners nor WSL can be
    # counted on for FUSE to mount it; ARCH saves it guessing from the bundled
    # libraries. The .zsync is written to the working directory, hence cwd.
    env = dict(os.environ, APPIMAGE_EXTRACT_AND_RUN="1", ARCH=target.appimage_arch)
    # appimagetool's own validation fetches the metadata's URLs and fails on
    # one it cannot reach: validate here without the network, and tell it not
    # to.
    validator = shutil.which("appstreamcli")
    if validator is None:
        info(
            "  appstreamcli is not on PATH, so the AppStream metadata is not validated."
        )
    else:
        metadata = appdir / "usr" / "share" / "metainfo" / f"{APP_ID}.appdata.xml"
        run([validator, "validate", "--no-net", metadata], dry_run=dry_run)
    run(
        [
            tool,
            "--no-appstream",
            "--updateinformation",
            update_information(target),
            appdir,
            output,
        ],
        dry_run=dry_run,
        env=env,
        cwd=DIST,
    )
    if not dry_run:
        missing = [p.name for p in (output, zsync) if not p.is_file()]
        if missing:
            die(f"appimagetool finished without writing {', '.join(missing)}")
    return [output, zsync]


# ── Housekeeping ─────────────────────────────────────────────────────────────
def clean(*, dry_run: bool) -> None:
    """Delete this recipe's own output and nothing else.

    Not the whole of build/ and dist/: `uv build` writes wheels into dist/, and
    other tools may keep things in build/.
    """
    paths = [
        REPO_ROOT / f"{APP_NAME}.spec",
        BUILD / APP_NAME,
        BUILD / "AppDir",
        *sorted(DIST.glob(f"{APP_NAME}*")),
    ]
    for path in paths:
        remove(path, dry_run=dry_run)


def size_of(path: Path) -> str:
    if path.is_file():
        total = path.stat().st_size
    else:
        total = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return f"{total / 1_000_000:.1f} MB"


# ── Entry point ──────────────────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="packaging/build.py",
        description=(
            "Freeze Shiny Egg with PyInstaller into dist/, exactly as the\n"
            "release workflow does. Builds for the OS it runs on; from WSL,\n"
            "--target windows builds the Windows app through uv.exe."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  python3 packaging/build.py -a                the app and its archive\n"
            "  python3 packaging/build.py -a -i             ... and the AppImage\n"
            "  python3 packaging/build.py -t windows -c -a  the Windows app, from WSL\n"
            "  python3 packaging/build.py -n                print the plan only\n"
        ),
    )
    parser.add_argument(
        "-t",
        "--target",
        choices=("windows", "linux", "macos"),
        help="the OS to build for (default: this one; windows also from WSL)",
    )
    parser.add_argument(
        "-a",
        "--archive",
        action="store_true",
        help="also pack the release archive (zip / tar.gz) into dist/",
    )
    parser.add_argument(
        "-i",
        "--appimage",
        action="store_true",
        help=(
            "also pack the AppImage and its .zsync into dist/ (Linux; skipped "
            "with a message when appimagetool is not on PATH)"
        ),
    )
    parser.add_argument(
        "-c",
        "--clean",
        action="store_true",
        help=(
            "delete this recipe's previous output first; pass it when switching "
            "platforms in one checkout"
        ),
    )
    parser.add_argument(
        "-n", "--dry-run", action="store_true", help="print the plan; change nothing"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    host = host_system()
    system = args.target or host
    wsl = is_wsl()
    if system != host and not (system == "windows" and wsl):
        die(
            f"cannot build for {system} on {host}: PyInstaller freezes the "
            "interpreter it runs under, and the one other interpreter in reach "
            "is Windows', from WSL."
        )
    target = resolve_target(system, platform.machine())
    if args.appimage and target.system != "linux":
        die("--appimage builds on Linux only")

    uv, env = uv_invocation(
        os.environ,
        host=host,
        target=target,
        wsl=wsl,
        venv_linux=(REPO_ROOT / ".venv-linux").is_dir(),
    )
    if not shutil.which(uv):
        die(
            f"{uv} not on PATH; a {target.system} build needs it. From WSL, the "
            "Windows build reaches the Windows uv over interop."
        )
    if uv == "uv.exe" and not str(REPO_ROOT).startswith("/mnt/"):
        # A Windows process sees the WSL filesystem only through /mnt/<drive>.
        die(f"{REPO_ROOT} is not on a Windows drive, so uv.exe cannot see it")
    require_core(target)
    libraries = bundled_libraries(target)

    info("Build plan:")
    info(f"  repo:     {REPO_ROOT}")
    info(f"  version:  {read_version()}")
    info(f"  target:   {target.system} ({target.slug}), core {target.core}")
    info(f"  host:     {platform.platform()}{' (WSL)' if wsl else ''}")
    info(
        f"  uv:       {uv}  UV_PROJECT_ENVIRONMENT="
        + env.get("UV_PROJECT_ENVIRONMENT", "(unset)")
    )
    info(f"  output:   {target.app_path}")
    info()

    if args.clean:
        info("Cleaning previous build output ...")
        clean(dry_run=args.dry_run)

    info("Freezing with PyInstaller ...")
    run(
        pyinstaller_command(target, uv, clean=args.clean, libraries=libraries),
        dry_run=args.dry_run,
        env=env,
    )

    info("Bundling the licence ...")
    bundle_licence(target, dry_run=args.dry_run)

    if target.system == "macos":
        info("Checking the bundled SDL3 ...")
        require_sdl3_bundled(target, dry_run=args.dry_run)
        info("Stamping the minimum macOS version ...")
        stamp_macos_minimum(target, dry_run=args.dry_run)

    produced: list[Path] = []
    if args.archive:
        info("Packing the release archive ...")
        produced.append(make_archive(target, dry_run=args.dry_run))
    if args.appimage:
        info("Packing the AppImage ...")
        produced += make_appimage(target, dry_run=args.dry_run) or []

    info()
    if args.dry_run:
        info("(dry run) nothing was built.")
        return 0
    app = REPO_ROOT / target.app_path
    info(f"Built {target.app_path}/ ({size_of(app)})")
    info(f"  run it:   {target.launcher}")
    for path in produced:
        info(f"  packaged: dist/{path.name} ({size_of(path)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
