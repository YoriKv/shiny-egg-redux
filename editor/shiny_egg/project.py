"""A project: a folder holding what a hack changes, laid over the disassembly.

**Nothing a project holds is written into ``yi/``.** A project is a folder with
a ``project.json`` and a sparse ``overlay/``: a mirror of the trees the build
reads, holding only the files that differ. :mod:`shiny_egg.build` merges the
checkout's source, the extracted assets and the overlay into one tree, overlay
last, and assembles that.

- **The checkout stays byte-exact**, so ``uv run yi check`` keeps meaning what
  it says.
- **The overlay is the diff.** What is in it is what has been changed, and
  deleting a file from it puts that file back to stock.
- **Several projects share one checkout and one extraction.**
- **A project builds the one release**, :data:`TARGET`.

The overlay's top-level folders are the names in :attr:`Project.roots`:
``overlay/YI/Banks/Bank10.asm`` shadows ``yi/src/YI/Banks/Bank10.asm``, and
``overlay/assets/LevelData/x.bin`` an extracted file. ``overlay-base/``
mirrors the overlay's source files with the stock files they were derived
from, so a later checkout's changes can be merged in
(:mod:`shiny_egg.overlay_base`).

Projects live in :func:`projects_root`, one folder each.

Qt-free: a project is a directory layout and a JSON file.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Iterable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePath

from shiny_egg import APP_ID
from yi_tools.assets import STATE_FILE
from yi_tools.build_outputs import symbol_files
from yi_tools.cartridge_ram import RAM_SIZES, STOCK_RAM, ram_name
from yi_tools.features import (
    EXPANDABLE_LEVELS,
    FeatureError,
    checked,
    checked_ram,
    needed_ram,
)
from yi_tools.migrations import Migration, migrate
from yi_tools.patches import ID_PATTERN as PATCH_ID_PATTERN
from yi_tools.paths import ASSETS_DIR, GAME_FOLDER, GLOBAL_FOLDER, SRC_DIR
from yi_tools.rom_versions import DEFAULT_VERSION, ROM_VERSIONS, RomVersion
from yi_tools.scroll_settings import SETTINGS as SCROLL_SETTINGS

PROJECT_FILE = "project.json"
OVERLAY_DIR = "overlay"
#: The stock files the overlay's source files were derived from, at the same
#: relative paths (:mod:`shiny_egg.overlay_base`).
BASE_DIR = "overlay-base"
#: The project's own asar patches, beside the overlay (:mod:`shiny_egg.patches`).
PATCHES_DIR = "patches"
#: The project's custom sprites, one ``<id>.json`` each, beside the overlay
#: (:mod:`shiny_egg.custom_sprites`).
SPRITES_DIR = "sprites"
#: The project's own songs, ``<id>.json`` and the package ``<id>/`` each,
#: beside the overlay (:mod:`shiny_egg.project_audio`).
MUSIC_DIR = "music"

#: The Custom Tiles sheet's arrangement (:mod:`shiny_egg.custom_tiles`).
CUSTOM_TILES_SHEET = Path("custom-tiles-sheet.json")
#: The character table Project > Strings spells text with in place of the
#: stock one (:mod:`shiny_egg.strings_table`).
STRINGS_TABLE = Path("strings-table.tbl")

#: The editor's own files, kept beside the overlay by their path in the
#: project folder: the workspace stages, saves and undoes a change to one as
#: it does an overlay file's, and no build reads one. Not being the
#: overlay's, none is merged, fingerprinted or listed by Project > Files. None
#: has a stock file: one the project has not got reads as empty
#: (:meth:`Project.stock`).
EDITOR_FILES = frozenset({CUSTOM_TILES_SHEET, STRINGS_TABLE})

#: Where a project's cartridge is built, and the record of what it was built
#: from (:mod:`shiny_egg.build`).
OUTPUT_DIR = "build"
BUILD_STATE = ".build-state.json"

#: The name the overlay and the merged tree file the extracted assets under.
ASSETS_NAME = "assets"
#: The overlay's roots that hold source, as the overlay names them: the files
#: that have a base (:meth:`Project.base`).
SOURCE_ROOTS = (GAME_FOLDER, GLOBAL_FOLDER)

#: The release every project builds. The gate in ``yi_tools`` keeps the
#: others byte-exact; the editor edits this one.
TARGET: RomVersion = ROM_VERSIONS[DEFAULT_VERSION]


#: The ``project.json`` layout this build writes and reads, and the numbered
#: steps that bring an older project forward as it is opened for use
#: (:func:`upgrade_format`), each producing the next; none while this is the
#: first. A file written by a newer one is refused rather than read as if it
#: were this layout. The steps that change no format are
#: :data:`shiny_egg.project_upgrade.DETECTED_STEPS`.
FORMAT_VERSION = 1
FORMAT_STEPS: tuple[Migration, ...] = ()

#: What a project folder may be called: the safe intersection of what Windows,
#: macOS and Linux accept. The folder name is the project's identity.
NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

#: Device names Windows will not create a folder under.
RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{digit}" for digit in range(1, 10)}
    | {f"lpt{digit}" for digit in range(1, 10)}
)

#: The ``project.json`` key holding the ids of the features the project asks
#: its build for (:mod:`shiny_egg.features`). A file without it asks for none.
FEATURES_KEY = "features"

#: The ``project.json`` key holding the cartridge RAM chosen for the project,
#: in KB (:mod:`yi_tools.cartridge_ram`). A file without it chose the
#: original's.
CARTRIDGE_RAM_KEY = "cartridge_ram"

#: The ``project.json`` key holding the project's patches: ``order``, every
#: patch's id in apply order, and ``enabled``, the ids of those on
#: (:mod:`shiny_egg.patches`). A file without it has none listed.
PATCHES_KEY = "patches"

#: The ``project.json`` key holding the levels' nicknames, the editor's own
#: names for them: a level's ID in two upper-case hex digits to its nickname
#: (``{"3A": "Ice cave"}``). They name the level's tab and reach nothing the
#: build reads. A file without it has none.
NICKNAMES_KEY = "nicknames"
#: The ``project.json`` key holding the sprites' nicknames: a sprite's ID in
#: three upper-case hex digits to its nickname (``{"01E": "Red guy"}``). They
#: name the sprite in the editor's lists and reach nothing the build reads.
#: A file without it has none.
SPRITE_NICKNAMES_KEY = "sprite_nicknames"
#: The ``project.json`` key holding the BG scroll settings' nicknames: a
#: setting's number in two upper-case hex digits to its nickname. Each is
#: checked, kept and shown as a level's, beside the setting's own name.
SCROLL_NICKNAMES_KEY = "scroll_nicknames"
#: The ``project.json`` key that is ``true`` once the middle rings were given
#: the stock game's checkpoints (:mod:`shiny_egg.ring_population`), which is
#: done once. A file without it has not had them given.
RINGS_POPULATED_KEY = "rings_populated"
#: The longest nickname, in characters: a longer one is cut there.
NICKNAME_LENGTH = 32
_NICKNAME_ID = re.compile(r"^[0-9A-F]{2}$")
_SPRITE_NICKNAME_ID = re.compile(r"^[0-9A-F]{3}$")
_SCROLL_NICKNAME_ID = re.compile(r"^[01][0-9A-F]$")

#: The features :meth:`Project.create` switches on in a new project. Only
#: creation sets them: an existing file without :data:`FEATURES_KEY` still
#: asks for none.
NEW_PROJECT_FEATURES: tuple[str, ...] = (EXPANDABLE_LEVELS.id,)

#: Changes waiting to be saved: a path relative to the overlay, its first part
#: one of :attr:`Project.roots`, or one of :data:`EDITOR_FILES`, mapped to the
#: file's new bytes, or to ``None`` to take the project's copy away and put the
#: stock file back.
Changes = Mapping[Path, bytes | None]


class ProjectError(Exception):
    """A project could not be created, opened or saved."""


def valid_name(name: str) -> bool:
    return bool(NAME_PATTERN.match(name)) and name not in RESERVED_NAMES


#: Where :func:`projects_root` answers when redirected; only
#: :func:`use_projects_root` sets it.
_root: Path | None = None


def use_projects_root(root: Path | None) -> None:
    """Point every later :func:`projects_root` call at ``root``; ``None`` puts
    the platform's back. For tests, which must neither list nor write the
    developer's own projects."""
    global _root
    _root = root


#: Where :func:`assets_root` answers when redirected; only
#: :func:`use_assets_root` sets it.
_assets: Path | None = None


def use_assets_root(root: Path | None) -> None:
    """Point every later :func:`assets_root` call at ``root``; ``None`` puts
    the checkout's back. For tests, which must never extract into the
    checkout."""
    global _assets
    _assets = root


def assets_root() -> Path:
    """The extracted assets every project lies over and the first run
    (:mod:`shiny_egg.setup`) fills: the checkout's, or in the frozen editor
    the application's data directory, since an installed application never
    writes inside itself."""
    if _assets is not None:
        return _assets
    if getattr(sys, "frozen", False):
        return data_dir() / ASSETS_NAME
    return ASSETS_DIR


def data_dir() -> Path:
    """This application's data directory, by each platform's convention and
    the environment variable that moves it."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return base / APP_ID


def projects_root() -> Path:
    """The folder projects are kept in. Computed without Qt, so the model
    stays headless; made when the first project is."""
    return _root if _root is not None else data_dir() / "projects"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def write_atomic(path: Path, data: bytes) -> None:
    """Write through a temporary file, so an interrupted write leaves the old
    file rather than a truncated one."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def prune_empty(path: Path, stop: Path) -> None:
    """Remove each empty folder above ``path``, up to and not including
    ``stop``. One that is not empty is left."""
    for parent in path.parents:
        if parent == stop:
            break
        with suppress(OSError):
            parent.rmdir()


#: A file's stamp: size and modification time in nanoseconds.
Stamp = tuple[int, int]


def file_stamps(folders: Iterable[Path]) -> dict[Path, Stamp]:
    """The stamp of every file under each of ``folders``, by absolute path:
    a ``stat`` apiece. A folder that is not there holds none."""
    found: dict[Path, Stamp] = {}
    pending = list(folders)
    while pending:
        directory = pending.pop()
        try:
            entries = list(os.scandir(directory))
        except FileNotFoundError:
            continue
        for entry in entries:
            if entry.is_dir():
                pending.append(Path(entry.path))
            else:
                stat = entry.stat()
                found[Path(entry.path)] = (stat.st_size, stat.st_mtime_ns)
    return found


def overlay_stamps(paths: Iterable[Path]) -> dict[Path, Stamp]:
    """The stamp of each of ``paths`` that is a file, by the path given: one
    listing of each parent folder, not a ``stat`` a path, so a sweep on every
    activation stays cheap. A folder that is not there holds none."""
    wanted = set(paths)
    found: dict[Path, Stamp] = {}
    for directory in {path.parent for path in wanted}:
        try:
            entries = list(os.scandir(directory))
        except FileNotFoundError:
            continue
        for entry in entries:
            path = Path(entry.path)
            if path in wanted and entry.is_file():
                stat = entry.stat()
                found[path] = (stat.st_size, stat.st_mtime_ns)
    return found


def json_bytes(metadata: dict) -> bytes:
    """``metadata`` as a project folder's JSON files are written."""
    return (json.dumps(metadata, indent=2) + "\n").encode("utf-8")


def _read_object(folder: Path) -> tuple[dict, str, int]:
    """``project.json`` under ``folder``, how a refusal names it, and its
    format, checked to be one this build reads or brings forward;
    :class:`ProjectError` naming the folder and the problem otherwise."""
    path = folder / PROJECT_FILE
    if not path.is_file():
        raise ProjectError(f"{folder} is not a project: it has no {PROJECT_FILE}")
    where = f"{folder.name}/{PROJECT_FILE}"
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProjectError(f"{where} cannot be read: {error}") from error
    if not isinstance(found, dict):
        raise ProjectError(f"{where} does not hold a JSON object")
    held = found.get("format")
    if type(held) is not int or held < 1:
        raise ProjectError(f"{where} has no valid format version (found {held!r})")
    if held > FORMAT_VERSION:
        raise ProjectError(
            f"{where} is format {held}, written by a newer Shiny Egg; this one "
            f"reads format {FORMAT_VERSION}"
        )
    return found, where, held


def upgrade_format(folder: Path) -> tuple[Migration, ...]:
    """Bring the project at ``folder`` to :data:`FORMAT_VERSION` by
    :data:`FORMAT_STEPS`, recording each step's format in ``project.json``
    as it finishes; the steps applied."""
    _, _, held = _read_object(folder)

    def store(version: int) -> None:
        found, _, _ = _read_object(folder)
        write_atomic(folder / PROJECT_FILE, json_bytes({**found, "format": version}))

    return migrate(folder, held, FORMAT_STEPS, store)


def _read_metadata(folder: Path) -> dict:
    """``project.json`` under ``folder``, checked; :class:`ProjectError` naming
    the folder and the problem otherwise. A file of an older format is
    checked for its format alone: the rest is checked against this format
    once :func:`upgrade_format` has brought it here."""
    found, where, held = _read_object(folder)
    if held < FORMAT_VERSION:
        return found
    asked = found.get(FEATURES_KEY, [])
    if not isinstance(asked, list) or not all(type(held) is str for held in asked):
        raise ProjectError(f"{where} does not hold its features as a list of ids")
    try:
        checked(asked)
    except FeatureError as error:
        raise ProjectError(
            f"{where} asks for features this Shiny Egg cannot build: {error}"
        ) from error
    size = found.get(CARTRIDGE_RAM_KEY, STOCK_RAM)
    if type(size) is not int or size not in RAM_SIZES:
        raise ProjectError(
            f"{where} asks for {size!r} KB of cartridge RAM: the sizes are "
            f"{', '.join(map(ram_name, RAM_SIZES))}"
        )
    if not _patch_manifest(found.get(PATCHES_KEY, {})):
        raise ProjectError(
            f'{where} does not hold its patches as {{"order": [...], '
            f'"enabled": [...]}}, lists of patch ids'
        )
    if type(found.get(RINGS_POPULATED_KEY, False)) is not bool:
        raise ProjectError(f"{where} does not hold {RINGS_POPULATED_KEY} as a boolean")
    if not _nicknames(found.get(NICKNAMES_KEY, {})):
        raise ProjectError(
            f'{where} does not hold its nicknames as {{"3A": "name", ...}}: a '
            f"level's ID in two hex digits to a name of 1 to {NICKNAME_LENGTH} "
            f"characters, trimmed"
        )
    if not _nicknames(found.get(SPRITE_NICKNAMES_KEY, {}), _SPRITE_NICKNAME_ID):
        raise ProjectError(
            f"{where} does not hold its sprite nicknames as "
            f'{{"01E": "name", ...}}: a sprite\'s ID in three hex digits to a '
            f"name of 1 to {NICKNAME_LENGTH} characters, trimmed"
        )
    if not _nicknames(found.get(SCROLL_NICKNAMES_KEY, {}), _SCROLL_NICKNAME_ID):
        raise ProjectError(
            f"{where} does not hold its BG scroll settings' nicknames as "
            f'{{"0C": "name", ...}}: a setting, $00 to ${SCROLL_SETTINGS - 1:02X}, '
            f"in two hex digits to a name of 1 to {NICKNAME_LENGTH} characters, "
            f"trimmed"
        )
    return found


def _nicknames(held: object, key: re.Pattern = _NICKNAME_ID) -> bool:
    """Whether ``held`` is a :data:`NICKNAMES_KEY` value, or with ``key``
    a :data:`SPRITE_NICKNAMES_KEY` or :data:`SCROLL_NICKNAMES_KEY` one: each
    key an ID, each value a nickname as :func:`nickname` leaves one."""
    return isinstance(held, dict) and all(
        key.match(level) and type(name) is str and name and nickname(name) == name
        for level, name in held.items()
    )


def nickname(text: str) -> str:
    """``text`` as a nickname: trimmed, and cut at :data:`NICKNAME_LENGTH`;
    empty is none."""
    return text.strip()[:NICKNAME_LENGTH].rstrip()


def _patch_manifest(held: object) -> bool:
    """Whether ``held`` is a :data:`PATCHES_KEY` value: ``order`` and
    ``enabled``, each a list of patch ids, and nothing else."""
    return (
        isinstance(held, dict)
        and set(held) <= {"order", "enabled"}
        and all(
            isinstance(ids, list)
            and all(type(i) is str and PATCH_ID_PATTERN.match(i) for i in ids)
            for ids in held.values()
        )
    )


@dataclass(frozen=True)
class Project:
    """One project folder.

    ``source`` and ``assets`` are the checkout trees the overlay lies over,
    held so a test or a caller can point a project at other copies.
    """

    root: Path
    source: Path = SRC_DIR
    assets: Path = field(default_factory=assets_root)

    @property
    def name(self) -> str:
        return self.root.name

    @property
    def overlay(self) -> Path:
        return self.root / OVERLAY_DIR

    def base(self, relative: Path) -> Path:
        """Where the base of the overlay's file at ``relative`` is kept: the
        stock file its copy was derived from. Only a file under
        :data:`SOURCE_ROOTS` has one."""
        return self.root / BASE_DIR / relative

    @property
    def patches_dir(self) -> Path:
        return self.root / PATCHES_DIR

    @property
    def sprites_dir(self) -> Path:
        return self.root / SPRITES_DIR

    @property
    def music_dir(self) -> Path:
        return self.root / MUSIC_DIR

    @property
    def roots(self) -> dict[str, Path]:
        """The trees the overlay lies over, by the name each is filed under in
        the overlay and in the merged tree."""
        return {
            GAME_FOLDER: self.source / GAME_FOLDER,
            GLOBAL_FOLDER: self.source / GLOBAL_FOLDER,
            ASSETS_NAME: self.assets,
        }

    def extracted(self) -> int:
        """When the extraction of :attr:`assets` was recorded, in nanoseconds:
        another extraction changes it."""
        return (self.assets / STATE_FILE).stat().st_mtime_ns

    @property
    def rom(self) -> Path:
        """Where this project's own cartridge is, built or not."""
        return self.root / OUTPUT_DIR / TARGET.output_name

    @property
    def built(self) -> bool:
        """Whether a build is on disk: :attr:`rom` and the two symbol files
        every build writes beside it."""
        return all(path.is_file() for path in (self.rom, *symbol_files(self.rom)))

    @property
    def metadata(self) -> dict:
        return _read_metadata(self.root)

    def _record(self, key: str, value: object | None) -> None:
        """Record ``value`` under ``key`` of the metadata, ``None`` taking the
        key away, and stamp ``modified``."""
        metadata = {**self.metadata, key: value, "modified": _now()}
        if value is None:
            del metadata[key]
        write_atomic(self.root / PROJECT_FILE, json_bytes(metadata))

    @property
    def feature_state(self) -> tuple[str, ...]:
        """The features this project asks its build for, as ids in
        declaration order. What the cartridge on disk has is
        :func:`shiny_egg.build.built_features`."""
        return checked(self.metadata.get(FEATURES_KEY, ()))

    def set_feature_state(self, ids: Iterable[str]) -> None:
        """Record ``ids`` as the features the next build has, and stamp
        ``modified``. :func:`shiny_egg.features.enable` and ``disable`` are
        the switch; this is only the record."""
        self._record(FEATURES_KEY, list(checked(ids)))

    @property
    def cartridge_ram(self) -> int:
        """The cartridge RAM this project asks its build for, in KB: the size
        chosen, or the least its features need when that is more, so a
        feature's need is met while it is on and leaves the choice as it
        was. What the cartridge on disk has is
        :func:`shiny_egg.build.built_ram`."""
        chosen = self.metadata.get(CARTRIDGE_RAM_KEY, STOCK_RAM)
        return max(chosen, needed_ram(self.feature_state))

    def set_cartridge_ram(self, size: int) -> None:
        """Record ``size``, in KB, as the cartridge RAM chosen, and stamp
        ``modified``; refused when a feature that is on needs more."""
        checked_ram(size, self.feature_state)
        self._record(CARTRIDGE_RAM_KEY, size)

    @property
    def patch_state(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """The patch manifest: every listed id in apply order, and the ids
        of those on. What is in :attr:`patches_dir` is reconciled with it by
        :func:`shiny_egg.patches.listed`."""
        held = self.metadata.get(PATCHES_KEY, {})
        return tuple(held.get("order", ())), tuple(held.get("enabled", ()))

    def set_patch_state(self, order: Iterable[str], enabled: Iterable[str]) -> None:
        """Record the patch manifest and stamp ``modified``. A repeated id is
        kept once, where it first stands."""
        manifest = {
            "order": list(dict.fromkeys(order)),
            "enabled": list(dict.fromkeys(enabled)),
        }
        self._record(PATCHES_KEY, manifest)

    @property
    def rings_populated(self) -> bool:
        """Whether the middle rings were given the stock game's checkpoints
        (:mod:`shiny_egg.ring_population`)."""
        return self.metadata.get(RINGS_POPULATED_KEY, False)

    def set_rings_populated(self, done: bool) -> None:
        """Record whether the rings were given them, and stamp ``modified``."""
        self._record(RINGS_POPULATED_KEY, True if done else None)

    @property
    def nicknames(self) -> dict[int, str]:
        """Each nicknamed level's nickname, by level."""
        return self._nicknames_of(NICKNAMES_KEY)

    def set_nickname(self, level: int, text: str) -> str:
        """Record ``text`` as ``level``'s nickname, as :func:`nickname`
        leaves it, a blank one removing it, and stamp ``modified``; the
        nickname kept."""
        return self._set_nickname(NICKNAMES_KEY, f"{level:02X}", text)

    @property
    def sprite_nicknames(self) -> dict[int, str]:
        """Each nicknamed sprite's nickname, by ID."""
        return self._nicknames_of(SPRITE_NICKNAMES_KEY)

    def set_sprite_nickname(self, id: int, text: str) -> str:
        """Record ``text`` as sprite ``id``'s nickname, as :meth:`set_nickname`
        records a level's."""
        return self._set_nickname(SPRITE_NICKNAMES_KEY, f"{id:03X}", text)

    @property
    def scroll_nicknames(self) -> dict[int, str]:
        """Each nicknamed BG scroll setting's nickname, by setting."""
        return self._nicknames_of(SCROLL_NICKNAMES_KEY)

    def set_scroll_nickname(self, setting: int, text: str) -> str:
        """Record ``text`` as BG scroll setting ``setting``'s nickname, as
        :meth:`set_nickname` records a level's. An edit is a step of the
        project's history (:func:`shiny_egg.project_history.nickname_scroll`)."""
        return self._set_nickname(SCROLL_NICKNAMES_KEY, f"{setting:02X}", text)

    def _nicknames_of(self, key: str) -> dict[int, str]:
        return {int(id, 16): name for id, name in self.metadata.get(key, {}).items()}

    def _set_nickname(self, key: str, id: str, text: str) -> str:
        name = nickname(text)
        names = dict(self.metadata.get(key, {}))
        names.pop(id, None)
        if name:
            names[id] = name
        self._record(key, dict(sorted(names.items())))
        return name

    @property
    def build_state(self) -> dict:
        """The record of the build that made :attr:`rom` (:mod:`shiny_egg.build`);
        empty without one."""
        try:
            state = json.loads(
                (self.root / OUTPUT_DIR / BUILD_STATE).read_text(encoding="utf-8")
            )
        except OSError, ValueError:
            return {}
        return state if isinstance(state, dict) else {}

    @classmethod
    def create(
        cls,
        name: str,
        root: Path | None = None,
        source: Path = SRC_DIR,
        assets: Path | None = None,
    ) -> Project:
        """Make a new, empty project called ``name`` in ``root`` (by default
        :func:`projects_root`), refusing to overwrite anything, with
        :data:`NEW_PROJECT_FEATURES` switched on."""
        if not valid_name(name):
            raise ProjectError(
                f"{name!r} is not a usable project name: lowercase letters, "
                f"digits, '-' and '_', starting with a letter or digit"
            )
        folder = (root or projects_root()) / name
        if folder.exists():
            raise ProjectError(f"there is already a project or folder called {name!r}")
        project = cls(root=folder, source=source, assets=assets or assets_root())
        project.overlay.mkdir(parents=True)
        stamp = _now()
        write_atomic(
            folder / PROJECT_FILE,
            json_bytes(
                {
                    "format": FORMAT_VERSION,
                    "name": name,
                    "created": stamp,
                    "modified": stamp,
                    FEATURES_KEY: list(checked(NEW_PROJECT_FEATURES)),
                }
            ),
        )
        return project

    @classmethod
    def open(
        cls, folder: Path, source: Path = SRC_DIR, assets: Path | None = None
    ) -> Project:
        """Open the project at ``folder``, refusing one whose ``project.json``
        is missing, unreadable, from a newer format or asking for a feature
        this build does not declare. One of an older format is opened as it
        is: :func:`shiny_egg.project_upgrade.upgrade` brings it forward as it
        is opened for use.

        The folder is the identity: a stored ``name`` that has drifted from it
        (the folder renamed outside the editor) is not an error.
        """
        if not folder.is_dir():
            raise ProjectError(f"{folder} is not a folder")
        _read_metadata(folder)
        return cls(root=folder, source=source, assets=assets or assets_root())

    @property
    def changed(self) -> list[Path]:
        """Every file in the overlay, relative to it, so each carries the name
        of the root it lies over. A missing ``overlay/`` is an empty one: git
        does not keep empty folders."""
        if not self.overlay.is_dir():
            return []
        return sorted(
            found.relative_to(self.overlay)
            for found in self.overlay.rglob("*")
            if found.is_file()
        )

    def names(self, folder: Path) -> list[str]:
        """The files of ``folder`` by name, sorted: those of the root it is
        under and those the overlay adds. ``folder`` is relative to the
        overlay, as :attr:`changed` names a file."""
        stock = self.stock_path(folder)
        # The listing says which entries are files: a stat of each costs
        # seconds where the disk is far.
        found = set()
        for directory in (stock, self.overlay / folder):
            if directory.is_dir():
                with os.scandir(directory) as entries:
                    found |= {entry.name for entry in entries if entry.is_file()}
        return sorted(found)

    def kept(self, relative: Path) -> Path:
        """Where the project keeps its copy of the file at ``relative``, a
        path as :data:`Changes` names one: an editor file in the project
        folder, any other in the overlay."""
        return (self.root if relative in EDITOR_FILES else self.overlay) / relative

    def read(self, relative: Path) -> bytes:
        """The file at ``relative``, a path as :data:`Changes` names one: the
        project's copy where it has one, else the stock file."""
        saved = self.kept(relative)
        if saved.is_file():
            return saved.read_bytes()
        return self.stock(relative)

    def stock_path(self, relative: PurePath) -> Path:
        """Where the stock file or folder at ``relative``, a path in the
        overlay, is."""
        return self.roots[relative.parts[0]].joinpath(*relative.parts[1:])

    def stock(self, relative: Path) -> bytes:
        """The stock file at ``relative``, whatever the overlay holds; an
        editor file's is empty."""
        if relative in EDITOR_FILES:
            return b""
        return self.stock_path(relative).read_bytes()

    def outside(self, paths: Iterable[Path]) -> list[Path]:
        """Those of ``paths``, relative to the overlay, that are not files
        under one of :attr:`roots`: nothing reads them."""
        return [
            relative
            for relative in paths
            if len(relative.parts) < 2
            or relative.parts[0] not in self.roots
            or ".." in relative.parts
        ]

    def base_changes(self, changes: Changes) -> dict[Path, bytes | None]:
        """What a save of ``changes`` does to the bases (:meth:`base`), by
        each one's path in the project folder: the stock file, recorded when
        the overlay's copy of a source file is new or has no base, or
        ``None``, the base taken away with its copy. A file the checkout has
        not got has none, so a base left from another copy is taken away."""
        found: dict[Path, bytes | None] = {}
        for relative, data in changes.items():
            if relative.parts[0] not in SOURCE_ROOTS:
                continue
            base = self.base(relative)
            where = base.relative_to(self.root)
            if data is None:
                found[where] = None
            elif not self.kept(relative).is_file() or not base.is_file():
                stock = self.stock_path(relative)
                found[where] = stock.read_bytes() if stock.is_file() else None
        return found

    def save(self, changes: Changes) -> None:
        """Write ``changes`` where the project keeps each file (:meth:`kept`)
        and stamp ``modified``.

        Every path is checked before anything is written: one outside the
        overlay's roots, and no editor file, would be read by nothing, so it
        is refused by name. Each file is written atomically; a deletion also
        removes the folders it leaves empty.

        A source file's :meth:`base` goes with it (:meth:`base_changes`).
        """
        stray = sorted(
            relative.as_posix()
            for relative in self.outside(changes)
            if relative not in EDITOR_FILES
        )
        if stray:
            raise ProjectError(
                f"{self.name} cannot save outside "
                f"{', '.join(f'{name}/' for name in self.roots)}: {', '.join(stray)}"
            )
        metadata = self.metadata
        # Read before a copy is written: a copy being new is what it asks.
        for where, data in self.base_changes(changes).items():
            base = self.root / where
            if data is None:
                base.unlink(missing_ok=True)
                prune_empty(base, self.root)
            else:
                base.parent.mkdir(parents=True, exist_ok=True)
                write_atomic(base, data)
        for relative, data in changes.items():
            path = self.kept(relative)
            if data is None:
                path.unlink(missing_ok=True)
                # Up to the folder kept() puts it under, the overlay or the
                # project's own.
                prune_empty(path, path.parents[len(relative.parts) - 1])
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                write_atomic(path, data)
        write_atomic(
            self.root / PROJECT_FILE, json_bytes({**metadata, "modified": _now()})
        )


@dataclass(frozen=True)
class Listed:
    """A folder in the projects root that holds a ``project.json``.
    ``problem`` is why :meth:`Project.open` would refuse it, or ``""``."""

    root: Path
    problem: str

    @property
    def name(self) -> str:
        return self.root.name


def projects() -> list[Listed]:
    """Every project in :func:`projects_root`, by name.

    One that cannot be opened is listed with the reason rather than left out:
    it is still the person's work, and a list it is missing from reads as
    data loss.
    """
    folder = projects_root()
    if not folder.is_dir():
        return []
    found = []
    for entry in sorted(folder.iterdir()):
        if not (entry / PROJECT_FILE).is_file():
            continue
        try:
            _read_metadata(entry)
        except ProjectError as error:
            found.append(Listed(entry, str(error)))
        else:
            found.append(Listed(entry, ""))
    return found
