"""The levels a project has, as level-data IDs.

A level is its object file, ``LevelData/DATA_level_<ID>_obj.bin`` under the
assets root, where ``yi_tools.extract`` cuts one per level the cartridge
holds. The overlay is laid over them, so a level a project adds is listed
and one it only edits is listed once. A level is called by its ID in hex; a
stage has the cartridge's name (:mod:`shiny_egg.stage_names`).

Extraction also derives a file for each level the cartridge has none for
(:data:`yi_tools.level_layout.DERIVED`), which only a build with Expandable
levels reads: among them the levels Additional level IDs adds
(:data:`yi_tools.level_data.ADDED_LEVELS`), blank as extracted, which only a
build with that feature too reads. A level whose object file is one of them
is listed only while the project has the feature that reads it on
(:func:`unread_names`): the build would not read its edits.

**A deleted level is blank: both its files are no bytes**, which only a
build with Expandable levels places (Project > Levels deletes a level so).
:func:`blank_level` is the one test. Every reader of a level's streams goes
through :func:`read_objects` and :func:`read_sprites`, which read a file of
no bytes as :data:`~yi_tools.level_data.BLANK_OBJECTS` and
:data:`~yi_tools.level_data.BLANK_SPRITES`.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path, PurePosixPath

from shiny_egg.project import ASSETS_NAME, Project
from yi_tools import level_data
from yi_tools.features import ADDITIONAL_LEVEL_IDS, EXPANDABLE_LEVELS, Feature
from yi_tools.level_data import (
    BLANK_OBJECTS,
    BLANK_SPRITES,
    LEVEL_FILE_LABEL,
    level_label,
)
from yi_tools.level_layout import DERIVED

#: The folder of the level files, relative to the overlay.
LEVEL_FOLDER = Path(ASSETS_NAME, level_data.LEVEL_FOLDER)


def stock_folder(project: Project) -> Path:
    """The folder of the extracted level files ``project`` lies over."""
    return project.assets / level_data.LEVEL_FOLDER


def file_level(name: str) -> tuple[int, str] | None:
    """The level-data ID and the kind, ``obj`` or ``spr``, of the level file
    called ``name``; ``None`` for a name no level's file has."""
    path = PurePosixPath(name)
    match = LEVEL_FILE_LABEL.fullmatch(path.stem) if path.suffix == ".bin" else None
    return (int(match[1], 16), match[2]) if match else None


def level_ids(project: Project) -> tuple[int, ...]:
    """Every level of ``project`` its next build reads, ascending."""
    unread = unread_names(project.feature_state)
    return tuple(
        found[0]
        for name in project.names(LEVEL_FOLDER)
        if (found := file_level(name)) and found[1] == "obj" and name not in unread
    )


def expandable(project: Project) -> bool:
    """Whether ``project``'s next build has Expandable levels, and so reads the
    derived level files other than the added levels'."""
    return EXPANDABLE_LEVELS.id in project.feature_state


def unread_names(features: Iterable[str]) -> frozenset[str]:
    """The names of the derived level files a build with ``features`` on does
    not read: every one without Expandable levels, and the added levels'
    without Additional level IDs."""
    features = tuple(features)
    if not EXPANDABLE_LEVELS.on(features):
        return frozenset(derived.relative.name for derived in DERIVED)
    if ADDITIONAL_LEVEL_IDS.on(features):
        return frozenset()
    return frozenset(
        derived.relative.name
        for derived in DERIVED
        if derived.level in level_data.ADDED_LEVELS
    )


def reading_feature(level: int) -> Feature:
    """The feature whose build reads ``level``'s derived files: Additional
    level IDs for an added level, else Expandable levels."""
    if level in level_data.ADDED_LEVELS:
        return ADDITIONAL_LEVEL_IDS
    return EXPANDABLE_LEVELS


def added_features(features: Iterable[str]) -> tuple[str, ...]:
    """The features a project with ``features`` on needs switched on to have
    the added levels, in the order they switch on: Expandable levels and
    Additional level IDs, which is built on it, each that is off."""
    held = set(features)
    return tuple(
        one
        for one in (EXPANDABLE_LEVELS.id, ADDITIONAL_LEVEL_IDS.id)
        if one not in held
    )


def object_file(level: int) -> Path:
    """Where ``level``'s object stream is, relative to the overlay."""
    return Path(ASSETS_NAME, level_data.level_file(level_label(level, "obj")))


def sprite_file(level: int) -> Path:
    """Where ``level``'s sprite stream is, relative to the overlay."""
    return Path(ASSETS_NAME, level_data.level_file(level_label(level, "spr")))


#: Reads an overlay file: ``Project.read`` as saved, or
#: ``Workspace.read_file`` as Save would leave it.
type Reader = Callable[[Path], bytes]


def read_objects(read: Reader, level: int) -> bytes:
    """``level``'s object stream as ``read`` has its file: a blank level's
    is :data:`~yi_tools.level_data.BLANK_OBJECTS`."""
    return read(object_file(level)) or BLANK_OBJECTS


def read_sprites(read: Reader, level: int) -> bytes:
    """``level``'s sprite stream as ``read`` has its file: a blank level's
    is :data:`~yi_tools.level_data.BLANK_SPRITES`."""
    return read(sprite_file(level)) or BLANK_SPRITES


def blank_level(read: Reader, level: int) -> bool:
    """Whether ``level`` is blank (deleted): its object file, as ``read``
    has it, is no bytes."""
    return not read(object_file(level))


def level_files(level: int) -> tuple[Path, Path]:
    """The files an edit of ``level`` can stage: its object file and its
    sprite file."""
    return object_file(level), sprite_file(level)


def label(level: int) -> str:
    """What a level is called on screen."""
    return f"${level:02X}"
