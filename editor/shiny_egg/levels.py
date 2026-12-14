"""The levels a project has, as level-data IDs.

A level is its object file, ``LevelData/DATA_level_<ID>_obj.bin`` under the
assets root, where ``yi_tools.extract`` cuts one per level the cartridge
holds. The overlay is laid over them, so a level a project adds is listed
and one it only edits is listed once. A level is called by its ID in hex; a
stage has the cartridge's name (:mod:`shiny_egg.stage_names`).

Extraction also derives a file for each level the cartridge has none for
(:data:`yi_tools.level_layout.DERIVED`), which only a build with Expandable
levels reads: among them the levels that feature adds
(:data:`yi_tools.level_data.ADDED_LEVELS`), blank as extracted. A level whose
object file is one of them is listed only while the project has that feature
on: the stock build would not read its edits.

**A deleted level is blank: both its files are no bytes**, which only a
build with Expandable levels places (Project > Levels deletes a level so).
:func:`blank_level` is the one test. Every reader of a level's streams goes
through :func:`read_objects` and :func:`read_sprites`, which read a file of
no bytes as :data:`~yi_tools.level_data.BLANK_OBJECTS` and
:data:`~yi_tools.level_data.BLANK_SPRITES`.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path, PurePosixPath

from shiny_egg.project import ASSETS_NAME, Project
from yi_tools import level_data
from yi_tools.features import EXPANDABLE_LEVELS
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
    unread = () if expandable(project) else derived_names()
    return tuple(
        found[0]
        for name in project.names(LEVEL_FOLDER)
        if (found := file_level(name)) and found[1] == "obj" and name not in unread
    )


def expandable(project: Project) -> bool:
    """Whether ``project``'s next build has Expandable levels, and so reads the
    derived level files."""
    return EXPANDABLE_LEVELS.id in project.feature_state


def derived_names() -> frozenset[str]:
    """The names of the derived level files, which only a build with Expandable
    levels reads."""
    return frozenset(derived.relative.name for derived in DERIVED)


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
