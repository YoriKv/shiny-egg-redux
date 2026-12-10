"""Build Mesen's emulation core for this machine from a local MesenCE checkout.

``yi_tools.emu`` drives ``MesenCore`` -- the emulator without its .NET front
end -- through ctypes. Mesen's makefile has a ``core`` target that builds exactly
that shared library, so no .NET SDK is involved on Linux or macOS; Windows
builds the same thing from ``InteropDLL/InteropDLL.vcxproj``.

    uv run python packaging/build_mesen_core.py --source <MesenCE checkout>

``--source`` defaults to ``$MESEN_SOURCE``. The checkout must be at the commit
``mesen-pin.json`` names; it is never written: the tree is copied into
``tmp/mesen-build/`` (reused while it is at the same commit with the same
patches), the patches in ``mesen-patches/`` are applied to the copy, the
structures ``yi_tools.emu`` mirrors are held against the copy's headers, and
the library is installed into ``mesen-cores/<os>-<arch>/`` at the repository
root, where :func:`yi_tools.emu.core.library_path` looks. The cores there are
committed, so a run replaces a tracked file: the committed set comes from the
"Mesen core" workflow, and ``docs/development.md`` says when to refresh it.

Build dependencies:

- **Linux** -- ``make``, ``libsdl2-dev`` and ``libx11-dev``, plus ``clang``;
  ``g++`` is the fallback when no ``clang++`` is on the path.
- **macOS** -- ``brew install sdl2``.
- **Windows** -- the Visual Studio build tools; the build runs through MSBuild
  and the layout probe through ``cl``.

SDL is linked but never called: the binding passes a software renderer and
``noInput`` and never starts audio output, so nothing needs a display or a
sound device at runtime.

**Licence.** MesenCE is GPL-3.0-or-later, which this GPL-3.0-only repository may
build against and distribute under GPL-3.0. Distributing a built core obliges
offering its corresponding source: the pin file names the upstream commit, the
patches are the prominent notice of what was changed, and the
``provenance.json`` written next to each library records both, with the
:func:`mesen_pin.stamp` that ``build.py`` holds against the current pin.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

PACKAGING = Path(__file__).resolve().parent
REPO = PACKAGING.parent

# The binding names the library and its folder; it loads no library on import.
sys.path.insert(0, str(REPO / "yi"))
from yi_tools.emu.core import (  # noqa: E402
    DEV_DIR_NAME,
    EmulatorUnavailable,
    library_name,
    platform_dir,
)

sys.path.insert(0, str(PACKAGING))
from mesen_pin import patches, pin, stamp  # noqa: E402

DEV_ROOT = REPO / DEV_DIR_NAME
BUILD_ROOT = REPO / "tmp" / "mesen-build"
SOURCE_ENV = "MESEN_SOURCE"


def _git(cwd: Path, *args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def check_source(source: Path) -> str:
    """The checkout's commit, after checking it is a MesenCE tree at the pin."""
    if not (source / "InteropDLL").is_dir() or not (source / "Core").is_dir():
        raise SystemExit(f"{source} is not a MesenCE checkout (no Core/, InteropDLL/)")
    commit = _git(source, "rev-parse", "HEAD")
    if commit != pin()["commit"]:
        raise SystemExit(
            f"{source} is at {commit or 'an unknown commit'}, not the pinned "
            f"{pin()['commit']} ({pin()['ref']}). Check that commit out: the "
            "binding mirrors that revision's structures."
        )
    return commit


def copy_tree(source: Path, commit: str, into: Path) -> Path:
    """Copy ``source`` into ``into``, or reuse a copy made from the same commit
    and the same patches. Any other copy is replaced whole: Mesen's makefile
    does not track header dependencies, so building over a tree whose headers
    a patch changed would link objects compiled against the old layouts."""
    marker = into / ".pinned-tree"
    wanted = stamp()
    if marker.exists() and marker.read_text() == wanted:
        print(f"> reusing  {into} at {commit[:12]}")
        return into
    if into.exists():
        shutil.rmtree(into)
    print(f"> copying  {source} -> {into}")
    shutil.copytree(source, into, ignore=shutil.ignore_patterns(".git"))
    marker.write_text(wanted)
    return into


def apply_patches(tree: Path) -> list[str]:
    """Apply every patch to ``tree``, and say which. Idempotent.

    ``--ignore-whitespace`` because the patches are stored with LF endings while
    Mesen's tree may check out CRLF.

    The copy has no ``.git`` and sits inside this repository, so ``git`` would
    find this repository above it and silently skip every hunk outside the
    working directory -- a patch "applied" with no file touched.
    ``GIT_CEILING_DIRECTORIES`` stops that discovery, so ``git apply`` treats
    the tree as plain files.
    """
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(tree.parent)}
    applied = []
    for patch in patches():
        base = ["git", "apply", "-p1", "--ignore-whitespace"]
        already = subprocess.run(
            [*base, "--reverse", "--check", str(patch)],
            cwd=tree,
            capture_output=True,
            env=env,
        )
        if already.returncode == 0:
            print(f"> patched  {patch.name} (already applied)")
            applied.append(patch.name)
            continue
        result = subprocess.run(
            [*base, str(patch)], cwd=tree, capture_output=True, text=True, env=env
        )
        if result.returncode != 0:
            raise SystemExit(
                f"{patch.name} does not apply to {tree}:\n{result.stderr}\n"
                "The pin has moved under the patch, or upstream has fixed it. "
                "Rebase or delete the patch."
            )
        print(f"> patched  {patch.name}")
        applied.append(patch.name)
    return applied


def wants_gcc(compiler: str | None) -> bool:
    """Whether to tell the makefile to use gcc, for ``--clang``/``--gcc``/neither.

    clang is the makefile's default and makes the faster core.
    """
    if compiler == "gcc":
        return True
    if platform.system() == "Windows" or shutil.which("clang++"):
        return False
    if compiler == "clang":
        raise SystemExit("--clang was given but there is no clang++ on the path")
    print("> clang++ not found: building with gcc, which makes a slower core")
    return True


def build(tree: Path, jobs: int, use_gcc: bool) -> Path:
    """Build the shared library and return where it landed."""
    name = library_name()

    if platform.system() == "Windows":
        # SolutionDir must be passed: MSBuild only defines it for a solution
        # build, and the project's OutDir is relative to it.
        print("> building MesenCore with MSBuild")
        result = subprocess.run(
            [
                "msbuild",
                str(tree / "InteropDLL" / "InteropDLL.vcxproj"),
                f"/p:SolutionDir={tree}{os.sep}",
                "/p:Configuration=Release",
                "/p:Platform=x64",
                f"/m:{jobs}",
            ]
        )
        if result.returncode != 0:
            raise SystemExit(
                "the Mesen core build failed: it needs the Visual Studio 2022 "
                "build tools (PlatformToolset v143)."
            )
    else:
        env = {**os.environ}
        if use_gcc:
            # Objects carry no record of their compiler: switching compiler over
            # an existing build tree needs the tree deleted first.
            env["USE_GCC"] = "true"
        print(f"> building MesenCore in {tree} (make core -j{jobs})")
        result = subprocess.run(["make", "core", f"-j{jobs}"], cwd=tree, env=env)
        if result.returncode != 0:
            raise SystemExit(
                "the Mesen core build failed. This is usually a missing build "
                "dependency -- see this script's module docstring."
            )

    found = [p for p in tree.rglob(name) if p.is_file()]
    if not found:
        raise SystemExit(f"the build reported success but produced no {name}")
    hint = "Release" if platform.system() == "Windows" else "InteropDLL"
    preferred = [p for p in found if hint in p.parts]
    return max(preferred or found, key=lambda p: p.stat().st_mtime)


def _compile_with_msvc(source: Path, binary: Path, roots: list[Path]) -> None:
    """Compile the probe with the compiler that built the library: ``cl``,
    run inside the build tools' own environment, which ``vswhere`` finds."""
    vswhere = (
        Path(os.environ["ProgramFiles(x86)"])
        / "Microsoft Visual Studio"
        / "Installer"
        / "vswhere.exe"
    )
    found = subprocess.run(
        [str(vswhere), "-latest", "-products", "*", "-property", "installationPath"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if not found:
        raise SystemExit("the layout check needs the Visual Studio build tools")
    vcvars = Path(found) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
    includes = " ".join(f'/I"{root}"' for root in roots)
    # Run in the probe's folder so the object file lands there: a quoted
    # folder for /Fo ends in a backslash, which escapes the quote.
    subprocess.run(
        f'"{vcvars}" >nul && cl /nologo /std:c++17 /EHsc /w {includes} '
        f"{source.name} /Fe:{binary.name}",
        shell=True,
        check=True,
        cwd=source.parent,
    )


def check_layout(tree: Path, use_gcc: bool) -> None:
    """Compile ``yi_tools.emu.layout``'s probe against the patched tree and
    refuse the build if any mirrored structure differs from its header."""
    from yi_tools.emu import layout

    probe_dir = tree / "yi-layout-probe"
    probe_dir.mkdir(exist_ok=True)
    source = probe_dir / "probe.cpp"
    binary = probe_dir / ("probe.exe" if platform.system() == "Windows" else "probe")
    source.write_text(layout.probe_source(), encoding="utf-8", newline="\n")
    roots = [tree / sub for sub in ("", "Core", "Utilities")]
    if platform.system() == "Windows":
        _compile_with_msvc(source, binary, roots)
    else:
        compiler = "g++" if use_gcc else "clang++"
        if not shutil.which(compiler):
            raise SystemExit(f"the layout check needs {compiler} on the path")
        subprocess.run(
            [
                compiler,
                "-std=c++17",
                "-w",
                *(f"-I{root}" for root in roots),
                str(source),
                "-o",
                str(binary),
            ],
            check=True,
        )
    output = subprocess.run([str(binary)], check=True, capture_output=True, text=True)
    wrong = layout.mismatches(output.stdout)
    if wrong:
        raise SystemExit(
            "yi_tools.emu mirrors a structure differently than this tree's headers:\n  "
            + "\n  ".join(wrong)
        )
    print(f"> layout   {len(output.stdout.splitlines())} sizes and offsets agree")


def install(library: Path, destination: Path, applied: list[str]) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / library.name
    shutil.copy2(library, target)
    (destination / "provenance.json").write_text(
        json.dumps(
            {
                **pin(),
                "built_on": platform.platform(),
                "platform": platform_dir(),
                "patches": applied,
                "stamp": stamp(),
            },
            indent=2,
        )
        + "\n"
    )
    return target


def smoke_test(library: Path) -> None:
    """Load the library and ask its version, so a bad build fails here."""
    from yi_tools.emu.core import MesenCore

    with MesenCore(library) as core:
        print(f"> loaded   MesenCore reports version {core.version}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--source",
        default=os.environ.get(SOURCE_ENV),
        help=f"the MesenCE checkout to build (default: ${SOURCE_ENV})",
    )
    parser.add_argument(
        "--build-dir",
        default=str(BUILD_ROOT),
        help="where the checkout is copied and built (default: tmp/mesen-build)",
    )
    parser.add_argument("--output", help="install here instead of mesen-cores/")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    compiler = parser.add_mutually_exclusive_group()
    compiler.add_argument(
        "--clang", action="store_const", const="clang", dest="compiler"
    )
    compiler.add_argument("--gcc", action="store_const", const="gcc", dest="compiler")
    parser.add_argument("--skip-smoke-test", action="store_true")
    args = parser.parse_args()

    try:
        platform_dir()
    except EmulatorUnavailable as error:
        raise SystemExit(str(error)) from None
    if not args.source:
        raise SystemExit(
            f"no MesenCE checkout: pass --source or set ${SOURCE_ENV} to a "
            f"checkout of {pin()['repository']} at {pin()['commit']}"
        )

    source = Path(args.source).expanduser().resolve()
    commit = check_source(source)
    tree = copy_tree(source, commit, Path(args.build_dir).resolve())
    applied = apply_patches(tree)
    use_gcc = wants_gcc(args.compiler)
    library = build(tree, args.jobs, use_gcc=use_gcc)
    check_layout(tree, use_gcc)
    root = Path(args.output) if args.output else DEV_ROOT
    target = install(library, root / platform_dir(), applied)

    if not args.skip_smoke_test:
        smoke_test(target)
    print(f"> installed {target} ({target.stat().st_size / 1_048_576:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
