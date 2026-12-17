"""Tilemaps a project adds: files the cartridge does not ship, for a level's
Layer 2 or Layer 3, made blank or as a copy of another, described, and
deleted again.

An added tilemap is one line of the records file the added graphics files
share (:data:`~shiny_egg.graphics_catalog.ADDED_RECORDS`, of the kind
:data:`yi_tools.added_graphics.TILEMAP`) and its raw form in the overlay;
the tilemap catalog lists it
(:func:`~shiny_egg.tilemap_catalog.added_tilemap`). Each operation writes
both together through :meth:`Project.save`, straight to disk as added
graphics files are, and refuses with a :class:`GraphicsError` naming the
file or the number. What every kind shares, the records read, the free
numbers and the rows' room among them, is :mod:`shiny_egg.added_files`'s.
:func:`replacing` is the changes to the raw forms that make the project's
tilemaps another set, which File > Import ROM stages through
:func:`shiny_egg.graphics_added.replacing`.
``docs/editor/tilemaps.md#added-tilemaps`` has the rules.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from shiny_egg.added_files import (
    addable,
    described,
    said_levels,
    with_record,
    without,
)
from shiny_egg.graphics_catalog import ADDED_RECORDS
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.level_settings import LevelSettingsError, read_settings
from shiny_egg.project import Project
from shiny_egg.tilemap_catalog import (
    ADDED_GROUPS,
    IN_CODE,
    Group,
    Kind,
    TilemapFile,
    added_tilemap,
)
from shiny_egg.workspace import Reads, saved
from yi_tools.added_graphics import TILEMAP, AddedFile

#: The word a blank Layer 3 tilemap holds in every cell: what the game fills
#: BG3's tilemap with for BG3 tileset ``$00``, which loads no file.
BLANK_BG3_WORD = 0x01CE
#: The layer a level loads an added tilemap of each length on, as Add
#: offers it.
LAYER_BY_LENGTH = {
    length: 2 if group is Group.LEVEL_BG2 else 3
    for length, group in ADDED_GROUPS.items()
}


def blank(length: int) -> bytes:
    """A blank tilemap of ``length`` bytes: Layer 2's every word 0, Layer
    3's every word :data:`BLANK_BG3_WORD`."""
    if LAYER_BY_LENGTH[length] == 2:
        return bytes(length)
    return BLANK_BG3_WORD.to_bytes(2, "little") * (length // 2)


def add(project: Project, one: AddedFile) -> TilemapFile:
    """Add the tilemap ``one`` to ``project``, blank (:func:`blank`): one save
    of the records file and its raw form. Refused as
    :func:`shiny_egg.added_files.addable` refuses."""
    return _add(project, one, blank)


def _add(project: Project, one: AddedFile, data: Callable[[int], bytes]) -> TilemapFile:
    """Add ``one``, its raw form ``data`` of its length, once
    :func:`~shiny_egg.added_files.addable` takes it."""
    held = addable(project, one)
    file = added_tilemap(one)
    project.save(
        {ADDED_RECORDS: with_record(held, one), file.relative: data(one.length)}
    )
    return file


def not_duplicable(source: TilemapFile) -> str | None:
    """Why :func:`duplicate` refuses ``source``, or ``None`` where it takes
    it: a compressed tilemap of screen words, stock or added, of a length
    an added tilemap has."""
    if source.code is not None:
        return IN_CODE
    if source.id is None:
        return "it is one of the title screen's uncompressed files"
    if source.kind is not Kind.SCREEN:
        return f"it is a {source.kind.value}, and an added tilemap is screen words"
    if not TILEMAP.legal_length(source.size):
        return (
            f"it is {source.size:,} bytes, and an added tilemap is "
            f"{TILEMAP.lengths_text}"
        )
    return None


def duplicate(
    reads: Reads, source: TilemapFile, number: int, description: str
) -> TilemapFile:
    """Add tilemap ``number`` as a copy of ``source``: its length, and its
    bytes as ``reads`` has them (a staged edit included), described as
    ``description``. A file :func:`not_duplicable` gives a reason for is
    refused with it."""
    if (refused := not_duplicable(source)) is not None:
        raise GraphicsError(f"{source.name} cannot be duplicated: {refused}")
    data = reads.read_file(source.relative)
    if len(data) != source.size:
        raise GraphicsError(
            f"{source.name} cannot be duplicated: {source.relative.name} is "
            f"{len(data):,} bytes; the game reads {source.size:,}"
        )
    one = AddedFile(number, source.size, TILEMAP, description)
    return _add(reads.project, one, lambda _length: data)


def describe(project: Project, file: TilemapFile, description: str) -> TilemapFile:
    """Give the added tilemap ``file`` the description ``description``,
    ``""`` for none: its record line rewritten, in one save; the file as the
    catalog now lists it. Refused for a file the cartridge ships and for a
    description :func:`yi_tools.added_graphics.description_refusal`
    refuses."""
    if not file.added:
        raise GraphicsError(
            f"{file.name} cannot be described: it is one of the original game's files"
        )
    return added_tilemap(described(project, TILEMAP, file.id, description))


def naming(reads: Reads, file: TilemapFile) -> list[int]:
    """The levels, ascending, whose tilemaps setting as ``reads`` has it (a
    staged one counts) names ``file``'s number on either layer. A records
    file that cannot be read is a :class:`LevelSettingsError`."""
    return [
        level
        for level, one in sorted(read_settings(reads).items())
        if one.tilemaps is not None and file.id in one.tilemaps
    ]


def _deletable(file: TilemapFile, reads: Reads, *views: Reads) -> None:
    """Refuse to take ``file`` away while a level's tilemaps setting as
    ``reads`` or any of ``views`` has it names it."""
    try:
        levels = sorted(
            {level for view in (reads, *views) for level in naming(view, file)}
        )
    except LevelSettingsError as error:
        raise GraphicsError(f"{file.name} cannot be deleted: {error}") from None
    if levels:
        raise GraphicsError(f"{file.name} cannot be deleted: {said_levels(levels)}")


def delete(reads: Reads, file: TilemapFile) -> None:
    """Take the added tilemap ``file`` away: its raw form and its record
    line, in one save; a records file left with no line leaves the overlay.
    Refused for a file the cartridge ships, and while a level's tilemaps
    setting names it (:func:`naming`), as ``reads`` has it or as saved: the
    file goes from disk, and a staged change can be undone."""
    if not file.added:
        raise GraphicsError(
            f"{file.name} cannot be deleted: it is one of the original game's "
            f"files; Revert puts the stock file back"
        )
    _deletable(file, reads, saved(reads.project))
    project = reads.project
    project.save(
        {
            file.relative: None,
            ADDED_RECORDS: without(project, TILEMAP, file.id),
        }
    )


def replacing(
    reads: Reads,
    held: Iterable[AddedFile],
    wanted: Iterable[AddedFile],
    raws: Mapping[AddedFile, bytes],
) -> dict[Path, bytes | None]:
    """The overlay's changes to the raw forms that take the project's added
    tilemaps from ``held`` to ``wanted``, the records file left to the
    caller (:func:`shiny_egg.graphics_added.replacing`, which writes every
    kind's): the raw form of each of ``wanted`` in ``raws`` written, of each
    of ``held`` not wanted taken away. A tilemap of ``wanted`` not in
    ``raws`` keeps the raw form ``reads`` has, so it must be held already
    with its length. Refused for a held tilemap left out that a level's
    setting as ``reads`` has it names: what it takes away is staged beside
    that setting, so a saved one naming it is not checked."""
    wanted = tuple(wanted)
    numbers = {one.number for one in wanted}
    before = {one.number: one for one in held}
    changes: dict[Path, bytes | None] = {}
    for one in before.values():
        if one.number not in numbers:
            file = added_tilemap(one)
            _deletable(file, reads)
            changes[file.relative] = None
    for one in wanted:
        if one not in raws:
            kept = before.get(one.number)
            if kept is None or kept.length != one.length:
                raise GraphicsError(f"{one.name} is given no file")
            continue
        changes[added_tilemap(one).relative] = raws[one]
    return changes
