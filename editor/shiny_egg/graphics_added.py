"""Graphics files a project adds: LZ16 and LZ2 files the cartridge does not
ship, made blank, from a PNG or as a copy of another, described, and deleted
again.

An added file is one line of the records file
(:data:`~shiny_egg.graphics_catalog.ADDED_RECORDS`, written by
:func:`yi_tools.added_graphics.fragment`) and its picture in the overlay; the
catalogue lists it (:func:`~shiny_egg.graphics_catalog.added_file`). Each
operation takes the kind (:class:`~yi_tools.added_graphics.AddedKind`) as
data, writes both at once through :meth:`Project.save`, straight to disk as
Import and Revert do, and refuses with a :class:`GraphicsError` naming the
file or the number; what every kind shares, the records read, the free
numbers and the rows' room among them, is :mod:`shiny_egg.added_files`'s.
:func:`replacing` is the changes that make the whole set another, which File
> Import ROM stages through the workspace.
``docs/editor/graphics.md`` has the rules, ``docs/yi/added-graphics.md`` the
format.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg import (
    graphics,
    level_graphics,
    tilemap_added,
    title_tiles,
)
from shiny_egg.added_files import (
    addable,
    declared_in,
    described,
    said_levels,
    with_record,
    without,
)
from shiny_egg.asset_loading import loading
from shiny_egg.changer_kinds import MODELS, changers_of
from shiny_egg.custom_sprites import readable
from shiny_egg.graphics_catalog import (
    ADDED_RECORDS,
    GRAPHICS_KINDS,
    LZ2_TABLE,
    GraphicsFile,
    added_file,
    added_layout,
    catalogue,
    table_of,
)
from shiny_egg.graphics_pictures import write_picture
from shiny_egg.graphics_png import Color, GraphicsError
from shiny_egg.level_settings import LevelSettingsError, read_settings
from shiny_egg.project import Project
from shiny_egg.workspace import Reads, saved
from yi_tools.added_graphics import (
    TILEMAP,
    AddedFile,
    AddedGraphicsError,
    AddedKind,
    checked,
    fragment,
)
from yi_tools.changer_tables import ChangerError
from yi_tools.custom_sprites import CustomSprite, spelled


@dataclass(frozen=True)
class Shape:
    """What an added file may be made as: its kind and length, with the
    Level Graphics heading whose slots take a file of them."""

    kind: AddedKind
    length: int
    #: The heading (:data:`shiny_egg.level_graphics.GROUPS`).
    heading: str
    #: What its slots hold, in a person's words: ``Layer 2 tiles``.
    noun: str

    @property
    def text(self) -> str:
        """As the add dialog offers it: ``Layer 2 tiles, LZ16, 4,096
        bytes``."""
        return f"{self.noun}, {self.kind.format}, {self.length:,} bytes"


def kind_of(file: GraphicsFile) -> AddedKind | None:
    """The kind of added file whose table and compression ``file`` has, the
    kind a duplicate of it is; ``None`` for a file of neither."""
    for kind in GRAPHICS_KINDS:
        if file.table == kind.table and file.kind is GRAPHICS_KINDS[kind]:
            return kind
    return None


def shapes(project: Project) -> tuple[Shape, ...]:
    """What an added file is offered as: each kind and length a slot of a
    level graphics setting takes (:func:`shiny_egg.level_graphics.slot_fit`
    over the tileset tables) for a file of that kind's table, compression
    and layout, with the first heading whose slots take it, in slot
    order."""
    files, read = catalogue(project), loading(project)
    found: dict[tuple[str, int], Shape] = {}
    for info in level_graphics.SLOTS:
        fit = level_graphics.slot_fit(files, read, info.slot)
        noun = info.name.rsplit(" ", 1)[0]
        for kind in GRAPHICS_KINDS:
            if fit.table != kind.table or GRAPHICS_KINDS[kind] not in fit.kinds:
                continue
            for length in sorted(fit.sizes):
                if kind.legal_length(length) and (
                    added_layout(kind, length) in fit.layouts
                ):
                    found.setdefault(
                        (info.group, length), Shape(kind, length, info.group, noun)
                    )
    return tuple(found.values())


def add(
    project: Project, one: AddedFile, pixels: bytes, palette: Sequence[Color]
) -> GraphicsFile:
    """Add the file ``one`` to ``project``, its picture ``pixels`` (a whole
    picture of its length; blank is every index 0) written under
    ``palette``: one save of the records file and the picture. Refused with
    Expandable graphics off, for a number, length or description
    :func:`yi_tools.added_graphics.refusal` refuses, for a number taken, and
    for rows past the room (:func:`yi_tools.added_graphics.rows_refusal`)."""
    held = addable(project, one)
    file = added_file(one)
    try:
        file.layout.encode(pixels, one.length)
    except GraphicsError as error:
        raise GraphicsError(f"{file.name}: {error}") from None
    project.save(
        {
            ADDED_RECORDS: with_record(held, one),
            file.picture_relative: write_picture(file, pixels, palette),
        }
    )
    return file


def add_from_png(
    project: Project, one: AddedFile, data: bytes, palette: Sequence[Color]
) -> GraphicsFile:
    """:func:`add` with the PNG ``data`` as its picture, read by
    :func:`shiny_egg.graphics.import_png`'s rules: an indexed one as it is,
    a flattened one matched against a blank picture under ``palette``, and
    the size checked."""
    addable(project, one)
    file = added_file(one)
    pixels = graphics.png_pixels(file, data, lambda: graphics.blank(file), palette)
    return add(project, one, pixels, palette)


def not_duplicable(source: GraphicsFile) -> str | None:
    """Why :func:`duplicate` refuses ``source``, or ``None`` where it takes
    it: a file of the LZ16 table, stock or added, and an LZ2 file, stock or
    added, of a length and layout an added LZ2 file has."""
    kind = kind_of(source)
    if kind is None:
        return f"no level can load another {source.kind.value} file"
    if kind.legal_length(source.size) and source.layout is added_layout(
        kind, source.size
    ):
        return None
    shapes_text = " or ".join(
        f"{added_layout(kind, length).label} of {length:,} bytes"
        for length in reversed(kind.lengths)
    )
    return (
        f"it is {source.layout.label} of {source.size:,} bytes, and an added "
        f"{kind.format} file is {shapes_text}"
    )


def duplicate(
    reads: Reads,
    source: GraphicsFile,
    number: int,
    palette: Sequence[Color],
    description: str = "",
) -> GraphicsFile:
    """Add file ``number`` of ``source``'s kind as a copy of ``source``: its
    length, and its picture as ``reads`` has it (a staged picture included),
    described as ``description``. Any file :func:`not_duplicable` gives a
    reason for is refused with it."""
    if (refused := not_duplicable(source)) is not None:
        raise GraphicsError(f"{source.name} cannot be duplicated: {refused}")
    kind = kind_of(source)
    pixels = graphics.picture(reads, source)
    one = AddedFile(number, source.size, kind, description)
    return add(reads.project, one, pixels, palette)


def describe(project: Project, file: GraphicsFile, description: str) -> GraphicsFile:
    """Give the added file ``file`` the description ``description``,
    ``""`` for none: its record line rewritten, in one save; the file as the
    catalogue now lists it. Refused for a file the cartridge ships and for a
    description :func:`yi_tools.added_graphics.description_refusal`
    refuses."""
    if not file.added:
        raise GraphicsError(
            f"{file.name} cannot be described: it is one of the original game's files"
        )
    return added_file(described(project, kind_of(file), file.ids[0], description))


def delete(reads: Reads, file: GraphicsFile) -> None:
    """Take the added file ``file`` away: its picture, an overlay raw form
    of it and its record line, in one save; a records file left with no line
    is the stock one, and leaves the overlay. Refused for a file the
    cartridge ships, while a level's graphics setting names its number in
    a slot of its table (:func:`naming`) or a title tile slot names it
    (:func:`title_naming`), as ``reads`` has it or as saved: the file goes
    from disk, and a staged change can be undone; so too while a Sprite
    Graphics Changer or a Graphic/Palette Changer loads it
    (:func:`changers_naming`); and while a custom
    sprite of the project names it (:func:`sprites_naming`)."""
    if not file.added:
        raise GraphicsError(
            f"{file.name} cannot be deleted: it is one of the original game's "
            f"files; Revert puts the stock file back"
        )
    _deletable(file, reads, saved(reads.project))
    reads.project.save(
        {
            file.picture_relative: None,
            file.relative: None,
            ADDED_RECORDS: without(reads.project, kind_of(file), file.ids[0]),
        }
    )


def naming(reads: Reads, file: GraphicsFile) -> list[int]:
    """The levels, ascending, whose graphics setting as ``reads`` has it (a
    staged one counts) names ``file``'s number in a slot of its table. A
    records file that cannot be read is a :class:`LevelSettingsError`."""
    number = file.ids[0]
    read = loading(reads.project)
    slots = [
        info.slot
        for info in level_graphics.SLOTS
        if table_of(level_graphics.slot_entry(read, info.slot).lz16) == file.table
    ]
    return [
        level
        for level, one in sorted(read_settings(reads).items())
        if one.graphics is not None
        and any(one.graphics[slot] == number for slot in slots)
    ]


def sprites_naming(project: Project, file: GraphicsFile) -> list[CustomSprite]:
    """The custom sprites of ``project``, by ID, whose graphics row names
    ``file``: a file of the spriteset's LZ16 table, by the number
    :func:`shiny_egg.custom_sprite_choices.number_of` gives it."""
    if file.table != table_of(True):
        return []
    return [one for one in readable(project) if one.graphics == file.ids[0]]


def changers_naming(reads: Reads, file: GraphicsFile) -> tuple[int, ...]:
    """The changers that load ``file`` as ``reads`` has their table (a staged
    change counts), whatever the feature: Sprite Graphics Changers an LZ16
    file, Graphic/Palette Changers an LZ2 file; a :class:`GraphicsError` for a
    table that cannot be read."""
    for model in MODELS:
        if file.table == table_of(model.LZ16):
            try:
                return model.naming(model.read(reads), file.ids[0])
            except ChangerError as error:
                raise GraphicsError(str(error)) from None
    return ()


def said_changers(ids: Sequence[int]) -> str:
    """The changers ``ids``, all of one kind, as a refusal names them, by
    ID."""
    many = "s" if len(ids) > 1 else ""
    named = ", ".join(spelled(id) for id in ids)
    return f"{changers_of(ids[0]).NAME}{many} {named}"


def said_sprites(sprites: Sequence[CustomSprite]) -> str:
    """``sprites`` as a refusal names them: ``$04D  Snifit Two``, by comma."""
    return ", ".join(f"{spelled(one.id)}  {one.name}" for one in sprites)


def title_naming(reads: Reads, file: GraphicsFile) -> list[int]:
    """The title's tile slots, 0 for the first, that load ``file`` as
    ``reads`` has their table (a staged one counts) and the features
    (:func:`shiny_egg.title_tiles.loading`)."""
    if file.table != LZ2_TABLE:
        return []
    slots = title_tiles.loading(reads)
    return [slot for slot, number in enumerate(slots) if number == file.ids[0]]


def _deletable(file: GraphicsFile, reads: Reads, *views: Reads) -> None:
    """Refuse to take ``file`` away while a level's graphics setting or a
    title tile slot, or a changer, as ``reads`` or any of
    ``views`` has it names it, or a custom sprite of the project does."""
    try:
        levels = sorted(
            {level for view in (reads, *views) for level in naming(view, file)}
        )
        slots = sorted(
            {slot for view in (reads, *views) for slot in title_naming(view, file)}
        )
        changers = sorted(
            {id for view in (reads, *views) for id in changers_naming(view, file)}
        )
    except (GraphicsError, LevelSettingsError, ValueError) as error:
        raise GraphicsError(f"{file.name} cannot be deleted: {error}") from None
    sprites = sprites_naming(reads.project, file)
    holders = []
    if levels:
        holders.append(said_levels(levels))
    if slots:
        named = " and ".join(title_tiles.slot_range(slot) for slot in slots)
        holders.append(
            f"the title's extra tiles {named} load it; give them another file "
            f"in Project > Title Screen first"
        )
    if sprites:
        many = len(sprites) > 1
        holders.append(
            f"custom sprite{'s' if many else ''} {said_sprites(sprites)} "
            f"name{'' if many else 's'} it; give {'them' if many else 'it'} "
            f"another file in Project > Sprites first"
        )
    if changers:
        many = len(changers) > 1
        holders.append(
            f"{said_changers(changers)} load{'' if many else 's'} it; give "
            f"{'them' if many else 'it'} another file in Project > Sprites first"
        )
    if holders:
        raise GraphicsError(f"{file.name} cannot be deleted: {'; '.join(holders)}")


def replacing(
    reads: Reads,
    files: Iterable[AddedFile],
    raws: Mapping[AddedFile, bytes],
    palette: Callable[[GraphicsFile], Sequence[Color]],
) -> dict[Path, bytes | None]:
    """The overlay's changes, to stage as one, that make ``reads``' project
    declare exactly ``files``, of every kind: the records file, the picture
    of each graphics file of ``raws`` made from those raw bytes under
    ``palette`` of it (an overlay raw form of it taken away), and each
    tilemap's raw form (:func:`shiny_egg.tilemap_added.replacing`). A file
    of ``files`` not in ``raws`` keeps the picture or raw form ``reads``
    has, so it must be declared already with its length. Refused as
    :func:`add` refuses ``files`` together
    (:func:`yi_tools.added_graphics.checked`), and as :func:`delete` and
    :func:`shiny_egg.tilemap_added.delete` refuse a declared file left out
    that a level's setting or a Sprite Graphics Changer as ``reads`` has it,
    or a custom sprite, names (a file taken away is staged beside the setting
    that stops naming it, so a saved one is not checked); Expandable graphics
    is the caller's to switch on."""
    try:
        wanted = checked(files)
    except AddedGraphicsError as error:
        raise GraphicsError(str(error)) from None
    every = declared_in(reads)
    changes = tilemap_added.replacing(
        reads,
        (one for one in every if one.kind is TILEMAP),
        (one for one in wanted if one.kind is TILEMAP),
        raws,
    )
    held = {one.order: one for one in every if one.kind is not TILEMAP}
    orders = {one.order for one in wanted}
    for one in held.values():
        if one.order not in orders:
            file = added_file(one)
            _deletable(file, reads)
            changes[file.picture_relative] = changes[file.relative] = None
    for one in wanted:
        if one.kind is TILEMAP:
            continue
        file = added_file(one)
        if one not in raws:
            kept = held.get(one.order)
            if kept is None or kept.length != one.length:
                raise GraphicsError(f"{one.name} is given no picture")
            continue
        changes[file.picture_relative] = write_picture(
            file, file.layout.decode(raws[one]), palette(file)
        )
        if reads.holds(file.relative):
            changes[file.relative] = None
    if wanted:
        records = fragment(wanted).encode("utf-8")
        if records != reads.read_file(ADDED_RECORDS):
            changes[ADDED_RECORDS] = records
    elif reads.holds(ADDED_RECORDS):
        changes[ADDED_RECORDS] = None
    return changes
