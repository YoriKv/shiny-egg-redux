"""What Project > Graphics shows beside a file: the palette rows it can be
drawn under, the row it opens under, its row in the list, and the footer.

**A palette row is a display palette and nothing more** (a palette is never a
fact about a file: ``docs/editor/graphics.md``). The rows come from three
places, in this order: the current level (its CGRAM, sixteen rows of sixteen,
or BG3's eight groups of four for a 2bpp file), the project's palette
catalogue (:func:`shiny_egg.palettes.catalogue`), and the grey ramp, which is
always there. A catalogue entry's row loads into the end of its CGRAM row, as
every in-level slot does (fifteen colors into 1-15, four into 12-15), so it is
placed there with black before it. Each color carries the blob offset it is
loaded from, where it has one, so a pen drawn in it can be changed there.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from shiny_egg import palette_map, palettes
from shiny_egg.graphics import GraphicsFile, Status, grey_ramp
from shiny_egg.graphics_catalog import Kind, Use
from shiny_egg.graphics_layouts import FONT_1BPP, MODE7, PLANAR_2BPP, PLANAR_4BPP
from shiny_egg.graphics_png import BLACK, Color, GraphicsError, read_png
from shiny_egg.header import BG1_PALETTE, BG2_PALETTE, BG3_PALETTE, SPRITE_PALETTE
from shiny_egg.header_catalog import field
from shiny_egg.level_colors import LevelCurrent, WorkspaceColors, current_colors
from shiny_egg.palette_map import COLORS, ROW
from shiny_egg.palettes import Family
from shiny_egg.project import Project
from shiny_egg.text_search import holds_words
from shiny_egg.wording import DATA_FILE, bytes_used, plural
from yi_tools.packed import Room

#: The heading of the grey ramp, and its row's name.
GREY = "Gray ramp"
#: The catalogue's families that are no CGRAM rows a tile is drawn under: a
#: color each, and a gradient's keyframes.
NOT_ROWS = frozenset({palettes.BACKDROP_FAMILY, palettes.GRADIENT_FAMILY})
#: The colors a 2bpp group has, and the groups BG3 reads in Mode 1.
GROUP = 4
BG3_GROUPS = 8

#: Which level row Automatic draws a 4bpp file under where the current level
#: draws none of it (:func:`automatic_row`), by the first of these that names
#: it (:attr:`GraphicsFile.uses`): a fallback guess, right for under half of
#: the files a level draws.
DEFAULT_ROWS = (
    (Use.BG1, 4),
    (Use.WORLD6_BG1, 4),
    (Use.BG2, 6),
    (Use.YOSHI, 13),
    (Use.SPRITES, 8),
    (Use.WORLD_MAP, 8),
)
#: A 4bpp file none of them names: a background row.
BACKGROUND_ROW = 4
#: Which catalogue palettes Automatic draws a 4bpp file under with no current
#: level, by the first of these that names it: the header field that selects
#: them, whose ``$00`` is taken, found by the title the palette catalogue gives
#: it (the field's label, :func:`shiny_egg.palettes.catalogue`). World 6's BG1
#: takes BG1's: its own entries are told apart only by a suffix in words.
CATALOGUE_GUESSES = (
    (Use.BG1, BG1_PALETTE),
    (Use.WORLD6_BG1, BG1_PALETTE),
    (Use.BG2, BG2_PALETTE),
    (Use.SPRITES, SPRITE_PALETTE),
)
#: Which Mode 7 palette Automatic draws a Mode 7 file under, by its LZ2
#: number: its scene's (``docs/yi/mode7.md``). A file whose unpack ORs in a
#: row a character (:attr:`GraphicsFile.rows`) takes the row most of its
#: characters are drawn under.
MODE7_GUESSES = {
    0xB1: palettes.TITLE_ISLAND,
    **dict.fromkeys(range(0xB3, 0xB7), palettes.BOWSER),
    0xB7: palettes.HOOKBILL,
    0xB8: palettes.HOOKBILL,
    **dict.fromkeys(range(0xB9, 0xBD), palettes.RAPHAEL),
}
#: The BG3 group Automatic draws a 2bpp file under with a current level.
DEFAULT_GROUP = 0
#: The picker's first entry: each file under its own best guess.
AUTOMATIC = "Automatic"
#: A file's usage in the current level where it has none: no palette.
NO_USAGE: Mapping[int, int] = MappingProxyType({})


@dataclass(frozen=True)
class PaletteRow:
    """One row the picker offers: its name, unique among the rows, the
    heading it is listed under, its colors, and each color's blob offset
    (:class:`~shiny_egg.palettes.Swatch`), ``None`` for one with no
    source."""

    name: str
    heading: str
    colors: tuple[Color, ...]
    offsets: tuple[int | None, ...]


def row_name(row: int) -> str:
    """One of CGRAM's sixteen rows, as the picker names it."""
    part = "background" if row < palettes.BACKGROUND_ROWS else "sprites"
    return f"Row ${row:X}, {part}"


def group_name(group: int) -> str:
    """One of BG3's eight four-color groups, as the picker names it."""
    first = group * GROUP
    return f"BG3 palette {group} (CGRAM ${first:02X}-${first + GROUP - 1:02X})"


def level_row_name(file: GraphicsFile, palette: int) -> str | None:
    """The level row a palette of ``file``'s characters names
    (:data:`shiny_egg.graphics_source.Character`): a CGRAM row for 4bpp, a
    BG3 group for 2bpp; ``None`` for any other layout."""
    if file.layout is PLANAR_2BPP:
        return group_name(palette)
    if file.layout is PLANAR_4BPP:
        return row_name(palette)
    return None


def _width(file: GraphicsFile) -> int:
    """How many colors a row the file is drawn under holds: four for 2bpp,
    sixteen for anything else, which a 1bpp file takes the first two of."""
    return GROUP if file.layout is PLANAR_2BPP else ROW


def level_rows(
    file: GraphicsFile,
    cgram: Sequence[Color],
    offsets: Sequence[int | None],
    heading: str,
) -> list[PaletteRow]:
    """The level's :data:`~shiny_egg.palette_map.COLORS` colors, each with
    its blob offset of ``offsets``, as rows for ``file``, under
    ``heading``."""
    width = _width(file)
    names = (
        [group_name(group) for group in range(BG3_GROUPS)]
        if width == GROUP
        else [row_name(row) for row in range(COLORS // ROW)]
    )
    return [
        PaletteRow(
            name,
            heading,
            tuple(cgram[number * width : number * width + width]),
            tuple(offsets[number * width : number * width + width]),
        )
        for number, name in enumerate(names)
    ]


def catalogue_rows(
    file: GraphicsFile, families: Sequence[Family], blob: bytes
) -> list[PaletteRow]:
    """Every row of the palette catalogue's entries ``file`` can be drawn
    under, as ``blob`` holds them, each under its family's title. A row is
    placed at the end of sixteen; a 4bpp file takes the rows of fifteen or
    more, a 2bpp one each whole group of four of any row (its color 0 the
    black before a row of fifteen)."""
    width = _width(file)
    rows = []
    for family in families:
        if family.title in NOT_ROWS:
            continue
        for entry in family.entries:
            if not entry.is_row:
                continue
            for number, offsets in enumerate(entry.rows):
                colors = [
                    palettes.rgb(palette_map.word(blob, offset)) for offset in offsets
                ]
                placed = [BLACK] * (ROW - len(colors)) + colors
                sources = [None] * (ROW - len(colors)) + list(offsets)
                title = (
                    entry.title
                    if len(entry.rows) == 1
                    else f"{entry.title}, row {number + 1}"
                )
                if width == ROW:
                    if len(colors) >= ROW - 1:
                        rows.append(
                            PaletteRow(
                                title, family.title, tuple(placed), tuple(sources)
                            )
                        )
                    continue
                first = ROW - len(colors)
                for group in range(ROW // GROUP):
                    start = group * GROUP
                    if start + 1 >= first:
                        rows.append(
                            PaletteRow(
                                f"{title}, colors {start}-{start + GROUP - 1}",
                                family.title,
                                tuple(placed[start : start + GROUP]),
                                tuple(sources[start : start + GROUP]),
                            )
                        )
    return rows


def grey_row(file: GraphicsFile) -> PaletteRow:
    ramp = grey_ramp(file.layout)
    return PaletteRow(GREY, GREY, ramp, (None,) * len(ramp))


def palette_rows(
    file: GraphicsFile,
    level: tuple[str, Sequence[Color], Sequence[int | None]] | None,
    families: Sequence[Family],
    blob: bytes,
) -> list[PaletteRow]:
    """Every row ``file`` can be drawn under: ``level``'s, given as its
    heading, its CGRAM colors and their blob offsets, then the catalogue's,
    then the grey ramp."""
    rows = [] if level is None else level_rows(file, level[1], level[2], level[0])
    rows += catalogue_rows(file, families, blob)
    rows.append(grey_row(file))
    return rows


def rows_for(
    file: GraphicsFile, colors: WorkspaceColors, current: LevelCurrent | None
) -> list[PaletteRow]:
    """Every row ``file`` can be drawn under, with ``current`` the current level
    and ``colors`` the palette catalogue as the workspace reads it."""
    return palette_rows(file, current_colors(current), colors.families, colors.blob)


def used_rows(
    file: GraphicsFile, used: Mapping[int, int], rows: Sequence[PaletteRow]
) -> dict[str, int]:
    """The rows of ``rows`` (:func:`palette_rows`) ``file`` is drawn with in
    the current level, in their order, each with how many of its characters
    are: the level's rows its ``used`` palettes name
    (:func:`shiny_egg.graphics_source.level_usage`), and each catalogue row
    whose colors are loaded where one of those rows' are, every color with a
    blob offset at that offset, counted as that level row."""
    level = {}
    for palette, count in used.items():
        name = level_row_name(file, palette)
        if name is not None:
            level[name] = count
    named = {row.name: row for row in rows if row.name in level}
    found = {}
    for row in rows:
        if row.name in named:
            found[row.name] = level[row.name]
            continue
        counts = [
            level[name]
            for name, one in named.items()
            if any(offset is not None for offset in row.offsets)
            and all(
                offset is None or offset == theirs
                for offset, theirs in zip(row.offsets, one.offsets, strict=True)
            )
        ]
        if counts:
            found[row.name] = max(counts)
    return found


def automatic_row(
    file: GraphicsFile,
    rows: Sequence[PaletteRow],
    level_shown: bool,
    used: Mapping[int, int] = NO_USAGE,
) -> str:
    """The name of the row Automatic draws ``file`` under, one of ``rows``
    (:func:`palette_rows`): its best guess at where the file is drawn.

    With a current level, the level's row ``file`` is drawn with the most in
    it, the lower on a tie, by its ``used`` palettes
    (:func:`shiny_egg.graphics_source.level_usage`); where it draws none of
    the file, a 2bpp file's first BG3 group, a 4bpp file's row by what names
    it (:data:`DEFAULT_ROWS`). Without one, the first palette (``$00``) the
    matching header field selects in the catalogue
    (:data:`CATALOGUE_GUESSES`). A Mode 7 file, with a current level or not,
    under its scene's palette (:data:`MODE7_GUESSES`). Grey for the 1bpp and
    SuperFX layouts and wherever nothing matches."""
    if file.layout is MODE7:
        return _mode7_row(file, rows)
    if level_shown and used:
        names = {row.name for row in rows}
        palette = min(used, key=lambda one: (-used[one], one))
        name = level_row_name(file, palette)
        if name in names:
            return name
    if file.layout is PLANAR_2BPP:
        if level_shown:
            return group_name(DEFAULT_GROUP)
        wanted = [BG3_PALETTE]
    elif file.layout is PLANAR_4BPP:
        if level_shown:
            found = (row for use, row in DEFAULT_ROWS if use in file.uses)
            return row_name(next(found, BACKGROUND_ROW))
        wanted = [pick for use, pick in CATALOGUE_GUESSES if use in file.uses]
    else:
        return GREY
    names = {row.name for row in rows}
    for header_field in wanted:
        title = f"{field(header_field).label} $00"
        for name in (
            title,
            f"{title}, row 1",
            f"{title}, colors 0-3",
            f"{title}, row 1, colors 0-3",
        ):
            if name in names:
                return name
    return GREY


def _mode7_row(file: GraphicsFile, rows: Sequence[PaletteRow]) -> str:
    title = MODE7_GUESSES.get(file.ids[0])
    if title is None:
        return GREY
    if file.rows:
        rows_used = [row >> 4 for row in file.rows]
        row = max(set(rows_used), key=lambda one: (rows_used.count(one), -one))
    else:
        row = 0
    names = {one.name for one in rows}
    for name in (title, f"{title}, row {row + 1}"):
        if name in names:
            return name
    return GREY


@dataclass(frozen=True)
class RowChoice:
    """How a picker resolves for one file (:func:`row_choice`)."""

    #: The name of the row Automatic resolves to (:func:`automatic_row`).
    automatic: str
    #: The row the file is drawn and written under: the one picked where
    #: the file has it, else Automatic's.
    row: PaletteRow
    #: The rows the current level draws the file with (:func:`used_rows`);
    #: none with no current level.
    used: dict[str, int]


def row_choice(
    file: GraphicsFile,
    rows: Sequence[PaletteRow],
    chosen: str,
    level_shown: bool,
    used: Mapping[int, int] = NO_USAGE,
) -> RowChoice:
    """How the picker's entry ``chosen`` resolves for ``file`` among
    ``rows``, by its ``used`` palettes in the current level where
    ``level_shown``."""
    automatic = automatic_row(file, rows, level_shown, used)
    names = {row.name: row for row in rows}
    return RowChoice(
        automatic,
        names[chosen] if chosen in names else names[automatic],
        used_rows(file, used, rows) if level_shown else {},
    )


# -- the list --------------------------------------------------------------


def cell_count(file: GraphicsFile) -> int:
    """How many cells (:attr:`Layout.cell`) the file's picture has."""
    width, height = file.shape
    cell_width, cell_height = file.layout.cell
    return -(-width // cell_width) * -(-height // cell_height)


def matches(file: GraphicsFile, query: str, status: Status | None = None) -> bool:
    """Whether the file's name, purpose and the word of its ``status`` where
    one is given (``deleted``) hold every word of ``query``, any case."""
    said = "" if status is None else status.state.value
    return holds_words(f"{file.name} {file.purpose} {said}", query)


#: What the Description cell's tooltip adds for a file nothing loads, by
#: whether a Level Graphics slot offers it.
REPLACEABLE = (
    "Nothing in the game shows it, so its picture can be replaced with "
    "other art of the same size"
)
OFFERED = (
    REPLACEABLE + ", and Level > Level Graphics can then give it to a "
    "level, in a slot under {groups}."
)
NOT_OFFERED = (
    REPLACEABLE + ". No Level > Level Graphics slot takes a file of its "
    "format and length, so no level can load it."
)


def purpose_tip(file: GraphicsFile, groups: Sequence[str]) -> str:
    """The Description cell's tooltip: the purpose, and for a file nothing
    loads what replacing it means, ``groups`` the Level Graphics headings
    whose slots offer it. An LZ16 stream in an LZ2 slot is no picture to
    replace, so its tooltip is its purpose alone."""
    if not file.unused:
        return file.purpose
    if file.kind is Kind.LZ16_IN_LZ2:
        return f"{file.purpose}."
    if groups:
        then = OFFERED.format(groups=" or ".join(groups))
    else:
        then = NOT_OFFERED
    return f"{file.purpose}. {then}"


def cell_text(file: GraphicsFile, index: int, changed: bool) -> str:
    """The cell at ``index`` in a line: ``Tile $1A``, ``Glyph $41``, and
    whether it differs from stock."""
    noun = "Glyph" if file.layout is FONT_1BPP else "Tile"
    return f"{noun} ${index:02X}{', changed' if changed else ''}"


def flattened(project: Project, file: GraphicsFile) -> bool:
    """Whether the overlay's picture of ``file`` is a PNG that is not
    indexed: one an image editor saved flattened in place, which importing
    over itself repairs."""
    path = project.overlay / file.picture_relative
    if not path.is_file():
        return False
    try:
        return not read_png(path.read_bytes()).indexed
    except GraphicsError:
        return False


# -- the footer --------------------------------------------------------------


#: What the footer's line is about.
ROOM = "Compressed graphics and tilemaps"


def room_text(room: Room, in_file: int | None = None) -> str:
    """Whether the graphics fit, in a status line: used against the room,
    and the build refused when over; then, where the added files are in the
    MSU-1 data file rather than the run, their ``in_file`` bytes there
    (:func:`shiny_egg.graphics.in_data_file`)."""
    line = f"{ROOM}: {bytes_used(room.used, room.room)}"
    if room.over > 0:
        line = f"{line}: too big to build"
    if in_file is not None:
        held = f"{in_file:,} {plural(in_file, 'byte')}"
        line = f"{line}; added files: {held} in the {DATA_FILE}"
    return line


def room_tip(room: Room) -> str:
    """What to do about the graphics over the room, for the footer's
    tooltip; ``""`` when they fit."""
    if room.over <= 0:
        return ""
    hint = (
        "shrink or revert an edit"
        if room.expandable
        else "switch on Expandable graphics in Project > Features, or shrink "
        "or revert an edit"
    )
    return f"Too big to build. To make them fit, {hint}."
