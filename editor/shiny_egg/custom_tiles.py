"""A project's custom tiles as the editor edits them: tiles a person paints
and gives a behaviour, the pages that hold them, which nobody sees, and the
sheet the person arranges them on.

The declaration is :data:`RECORDS`, the file :mod:`yi_tools.custom_tiles`
reads and writes, at the path the source ships its empty one: the overlay's
copy replaces it. Every reading goes through a
:class:`~shiny_egg.workspace.Reads`, so a staged edit counts.

- :data:`BEHAVIOURS` is what a tile may be: the stock collision table's
  entries a custom page can carry, each named.
- :func:`add`, :func:`with_words`, :func:`deleted` and :func:`with_behaviour`
  are a declaration changed, each returning the new one: a tile goes in a
  page of its behaviour, the page made when none has room, and a page left
  with no tile goes.
- :class:`Arranged` is the declaration with each tile's place on the sheet,
  sixteen places a row, kept in :data:`SHEET`, an editor file no build reads
  (:func:`read_arranged`, :func:`sheet_bytes`).
- :func:`apply` stages a :class:`Batch` -- tiles made, painted, given
  another behaviour, deleted and moved, in any mix -- as one step of the
  project's history, the declaration and the sheet together, and
  :func:`replace_all` a whole declaration and sheet;
  :func:`add_tile`, :func:`set_words`, :func:`delete_tile` and
  :func:`set_behaviour` are batches of one. A
  tile's cell word is named by records in level files (:func:`placements`):
  a behaviour changed moves the tile to another page, and every record
  naming it follows in the same step.
- :func:`picture` is a tile drawn in a level's graphics.

``docs/editor/custom-tiles.md`` is the design. Qt-free.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from itertools import pairwise
from pathlib import Path
from typing import NamedTuple

from shiny_egg.level import CELL_SIDE, cell_rows, layer_1_tiles
from shiny_egg.level_snapshot import LevelSnapshot
from shiny_egg.levels import level_ids, object_file, read_objects
from shiny_egg.objects import sizes_carried
from shiny_egg.project import CUSTOM_TILES_SHEET, json_bytes
from shiny_egg.project_history import record_files
from shiny_egg.project_levels import ProjectLevels
from shiny_egg.raster import Raster
from shiny_egg.workspace import Reads, Workspace
from yi_tools import custom_tiles
from yi_tools.custom_tiles import (
    FIRST_PAGE,
    LAST_PAGE,
    ROOM,
    TILE_BYTES,
    CustomTiles,
    CustomTilesError,
    Page,
    Tile,
    checked,
    fragment,
    parse,
)
from yi_tools.features import CUSTOM_TILES
from yi_tools.level_data import (
    PATTERN_DIMS_LENGTH,
    MissingTerminator,
    TruncatedRecord,
    pattern_carried,
    record_offsets,
    word_carried,
)

#: The declaration, overlay-relative: the source's own, which declares none.
RECORDS = Path(custom_tiles.RECORDS)
#: The sheet: each tile's place, an editor file
#: (:data:`~shiny_egg.project.EDITOR_FILES`), so a rearrangement alone is no
#: change to what a build reads.
SHEET = CUSTOM_TILES_SHEET

#: The undo steps an edit is recorded as.
ADD_LABEL = "Add Custom Tile"
WORDS_LABEL = "Paint Custom Tile"
DELETE_LABEL = "Delete Custom Tile"
BEHAVIOUR_LABEL = "Change Tile Behaviour"
MOVE_LABEL = "Move Custom Tiles"
IMPORT_LABEL = "Import Custom Tiles"

#: The sheet's places a row.
COLUMNS = 16

#: The last tile number a page holds.
_LAST_TILE = 0xFF

type Entry = tuple[int, int, int]
type Words = tuple[int, int, int, int]


@dataclass(frozen=True)
class Behaviour:
    """What a tile is to the player and the sprites: a ``DATA_bg_type_table``
    entry a custom page carries, and its name."""

    name: str
    entry: Entry


# -- the behaviours -------------------------------------------------------------

#: What each of ``DATA_slope_panels_table``'s 32 panels is, from its surface
#: bytes: ground for a page without MD, read by the foot probes, a ceiling for
#: one with MD, read by the head probes. A steep slope climbs two cells over
#: one, upper and lower; a gentle one climbs one over two, the lower part
#: first; a ceiling "lowers" the way its underside comes down.
SLOPES: dict[int, str] = {
    0x00: "steep, rising right, upper cell",
    0x01: "steep, rising right, lower cell",
    0x02: "steep, rising left, upper cell",
    0x03: "steep, rising left, lower cell",
    0x04: "45 degrees, rising right",
    0x05: "45 degrees, rising left",
    0x06: "gentle, rising right, lower part",
    0x07: "gentle, rising right, upper part",
    0x08: "gentle, rising left, upper part",
    0x09: "gentle, rising left, lower part",
    0x0A: "curved, rising right, foot",
    0x0B: "curved, rising right, shallow top",
    0x0C: "curved, rising right, steep side",
    0x0D: "curved, rising left, shallow top",
    0x0E: "curved, rising left, foot",
    0x0F: "curved, rising left, steep side",
    0x10: "curved, rising right, crest",
    0x11: "curved, rising left, crest",
    0x12: "ceiling, gentle, lowering right, upper part",
    0x13: "ceiling, gentle, lowering right, lower part",
    0x14: "ceiling, gentle, lowering left, lower part",
    0x15: "ceiling, gentle, lowering left, upper part",
    0x16: "ceiling, 45 degrees, lowering right",
    0x17: "ceiling, 45 degrees, lowering left",
    0x18: "a step up to the right",
    0x19: "a step up to the left",
    0x1A: "a peak",
    0x1B: "a rounded top",
    0x1C: "ceiling, steep, lowering right, upper cell",
    0x1D: "ceiling, steep, lowering right, lower cell",
    0x1E: "ceiling, steep, lowering left, upper cell",
    0x1F: "ceiling, steep, lowering left, lower cell",
}


def _slopes(shape: int, tag: int, words: str, indexes: Iterable[int]) -> tuple:
    """A slope behaviour for each panel of ``indexes``, its page's byte 0
    ``shape`` and secondary tag ``tag``, named with ``words`` after the
    panel's."""
    return tuple(
        Behaviour(f"Slope, {SLOPES[index]}{words}", (shape, tag << 3, index))
        for index in indexes
    )


#: The behaviours offered, in the order a person reads them: the stock
#: collision table's distinct entries less those :data:`LEFT_OUT` names,
#: named in the words of the collision overlay's legend
#: (:class:`~shiny_egg.collision.Fill`, :class:`~shiny_egg.collision.Group`)
#: and of the secondary tags (:data:`shiny_egg.object_collision.TAGS`).
BEHAVIOURS: tuple[Behaviour, ...] = (
    Behaviour("No collision", (0x00, 0x00, 0x00)),
    Behaviour("Solid", (0x02, 0x00, 0x00)),
    Behaviour("Solid from above", (0x01, 0x00, 0x00)),
    Behaviour("Inside a cross-section", (0x20, 0x00, 0x00)),
    Behaviour("Solid from above, inside a cross-section", (0x21, 0x00, 0x00)),
    Behaviour("Water", (0x08, 0x00, 0x00)),
    Behaviour("Solid from above, in water", (0x09, 0x00, 0x00)),
    Behaviour("Lava", (0x18, 0x28, 0x00)),
    Behaviour("Lava, without the lava tag", (0x18, 0x00, 0x00)),
    Behaviour("Door", (0x00, 0x01, 0x00)),
    Behaviour("Coin", (0x00, 0x30, 0x00)),
    Behaviour("Switch coin", (0x00, 0xB0, 0x00)),
    Behaviour("Switch block", (0x00, 0x78, 0x00)),
    Behaviour("Super Baby Mario block", (0x00, 0x80, 0x00)),
    Behaviour("Snowy tree", (0x00, 0xA8, 0x00)),
    Behaviour("Solid, snow", (0x02, 0x08, 0x00)),
    Behaviour("Solid from above, soap", (0x01, 0x10, 0x00)),
    Behaviour("Solid, squishy block", (0x02, 0x18, 0x00)),
    Behaviour("Solid, mud", (0x02, 0x20, 0x00)),
    Behaviour("Solid, lava", (0x02, 0x28, 0x00)),
    Behaviour("Solid, breakable", (0x02, 0x40, 0x00)),
    Behaviour("Solid, falling rock", (0x02, 0x70, 0x00)),
    Behaviour("Solid, ice", (0x02, 0xB8, 0x00)),
    Behaviour("Solid, icicle", (0x02, 0xD0, 0x00)),
    Behaviour("Solid, spikes", (0x02, 0xD8, 0x00)),
    *_slopes(0x04, 1, "", range(0x00, 0x0A)),
    *_slopes(0x04, 0, "", range(0x0A, 0x12)),
    *_slopes(0x04, 0, "", (0x1B,)),
    *_slopes(0x04, 4, ", mud", (0x04, 0x05)),
    *_slopes(0x0C, 0, ", in water", (0x04, 0x05)),
    Behaviour("Stairs, rising right", (0x04, 0x60, 0x18)),
    Behaviour("Stairs, rising left", (0x04, 0x68, 0x19)),
    *_slopes(0x04, 25, ", hurts from above", (0x1A,)),
    *_slopes(0x24, 0, ", inside a cross-section", range(0x00, 0x0A)),
    *_slopes(
        0x25,
        0,
        ", inside a cross-section",
        (*range(0x12, 0x18), *range(0x1C, 0x20)),
    ),
)

#: The stock entries not offered, by their secondary tag, and why: each reads
#: more of a cell than its page's entry. Tag 9, the train track, is besides
#: refused by :func:`yi_tools.custom_tiles.bg_type_refusal`.
LEFT_OUT: dict[int, str] = {
    7: "the sprite block spawns a sprite by the tile's number",
    9: "the train track reads a table by the page",
    11: "the post is driven in through a table by the tile",
    17: "the donut lift spawns a sprite by the tile",
    18: "the number platform hands the tile's number to its sprite",
    19: "the waterfall's speed is by the page",
    20: "the pipe mouth is entered by its tile's entry bits",
    24: "the unstable snow platform spawns a sprite by the tile",
}

_NAMED = {one.entry: one for one in BEHAVIOURS}


def behaviour_of(entry: Sequence[int]) -> Behaviour | None:
    """The behaviour offered with ``entry``; ``None`` for an entry none is,
    as a declaration written by hand may carry."""
    return _NAMED.get(tuple(entry))


def directed(entry: Sequence[int]) -> bool:
    """Whether the behaviour ``entry`` is has a direction its picture shows:
    a slope or stairs rising or a ceiling lowering one way, which a tile
    mirrored no longer matches."""
    found = behaviour_of(entry)
    return found is not None and ("rising" in found.name or "lowering" in found.name)


# -- reading ----------------------------------------------------------------------


def read(reads: Reads) -> CustomTiles:
    """The declaration as ``reads`` has :data:`RECORDS`. A file
    :func:`~yi_tools.custom_tiles.parse` refuses is a
    :class:`~yi_tools.custom_tiles.CustomTilesError` naming the file and its
    line: the editor does not rewrite a file it cannot read."""
    data = reads.read_file(RECORDS)
    try:
        return parse(data.decode("utf-8"))
    except (CustomTilesError, UnicodeDecodeError) as error:
        raise CustomTilesError(f"{RECORDS.as_posix()}: {error}") from None


def feature_on(reads: Reads) -> bool:
    """Whether the next build of ``reads``' project has Custom tiles."""
    return CUSTOM_TILES.id in reads.project.feature_state


def tile(declared: CustomTiles, cell_word: int) -> Tile:
    """The tile of ``declared`` whose cell word is ``cell_word``."""
    for one in declared.tiles:
        if one.cell_word == cell_word:
            return one
    raise CustomTilesError(f"no custom tile is ${cell_word:04X}")


def page(declared: CustomTiles, number: int) -> Page:
    """Page ``number`` of ``declared``."""
    for one in declared.pages:
        if one.number == number:
            return one
    raise CustomTilesError(f"no custom page is ${number:02X}")


def behaviour(declared: CustomTiles, cell_word: int) -> Entry:
    """The collision entry of the tile whose cell word is ``cell_word``: its
    page's."""
    return page(declared, tile(declared, cell_word).page).bg_type


# -- changing a declaration ---------------------------------------------------------


def _with_tile(declared: CustomTiles, entry: Entry, words: Words) -> tuple:
    """The pages and tiles of ``declared`` with a tile of ``words`` added in
    a page of ``entry``, and the tile."""
    pages = list(declared.pages)
    held = [one for one in pages if one.bg_type == entry]
    taken = {one.cell_word for one in declared.tiles}
    # A hole costs no byte; a number past a page's highest costs a tile's.
    for one in held:
        tiles = declared.tiles_of(one.number)
        free = next(
            (n for n in range(tiles[-1].tile) if one.number << 8 | n not in taken),
            None,
        )
        if free is not None:
            return pages, Tile(one.number, free, words)
    for one in held:
        highest = declared.tiles_of(one.number)[-1].tile
        if highest < _LAST_TILE:
            return pages, Tile(one.number, highest + 1, words)
    used = {one.number for one in pages}
    number = next((n for n in range(FIRST_PAGE, LAST_PAGE + 1) if n not in used), None)
    if number is None:
        raise CustomTilesError(
            f"No page is left for another behaviour: the "
            f"{LAST_PAGE - FIRST_PAGE + 1} custom pages each have one. Delete "
            f"the tiles of a behaviour no longer used first."
        )
    pages.append(Page(number, entry))
    return pages, Tile(number, 0, words)


def add(
    declared: CustomTiles, behaviour: Behaviour, words: Sequence[int]
) -> tuple[CustomTiles, int]:
    """``declared`` with a tile of ``words`` that behaves as ``behaviour``,
    and its cell word: in a page of that behaviour, at its lowest free
    number below its highest tile first, else after it, else in the next
    free page, made. Refused, in a sentence a person reads, past the room
    the cartridge has for tiles or when no page is left."""
    words = tuple(words)
    pages, made = _with_tile(declared, behaviour.entry, words)
    tiles = [*declared.tiles, made]
    used = CustomTiles(tuple(sorted(pages)), tuple(sorted(tiles))).used
    if used > ROOM:
        raise CustomTilesError(
            f"No room for another tile: the custom tiles have {ROOM:,} bytes, "
            f"{ROOM // TILE_BYTES} tiles, and every one is taken. Delete a tile "
            f"first."
        )
    return checked(pages, tiles), made.cell_word


def with_words(
    declared: CustomTiles, cell_word: int, words: Sequence[int]
) -> CustomTiles:
    """``declared`` with the tile whose cell word is ``cell_word`` drawn with
    ``words``."""
    held = tile(declared, cell_word)
    return checked(
        declared.pages,
        (
            Tile(held.page, held.tile, tuple(words)) if one is held else one
            for one in declared.tiles
        ),
    )


def deleted(declared: CustomTiles, cell_word: int) -> CustomTiles:
    """``declared`` without the tile whose cell word is ``cell_word``; its
    page goes with it when it held no other."""
    held = tile(declared, cell_word)
    tiles = [one for one in declared.tiles if one is not held]
    kept = {one.page for one in tiles}
    return checked((one for one in declared.pages if one.number in kept), tiles)


def with_behaviour(
    declared: CustomTiles, cell_word: int, behaviour: Behaviour
) -> tuple[CustomTiles, int]:
    """``declared`` with the tile whose cell word is ``cell_word`` behaving
    as ``behaviour``, and its cell word now: it moves to a page of that
    behaviour as :func:`add` places a tile, and keeps its word when its own
    page already has it."""
    held = tile(declared, cell_word)
    if page(declared, held.page).bg_type == behaviour.entry:
        return declared, cell_word
    return add(deleted(declared, cell_word), behaviour, held.words)


# -- placements ---------------------------------------------------------------------


class PlacementError(ValueError):
    """A level file whose records cannot be walked: the level and why."""


@dataclass(frozen=True)
class Placement:
    """A record that carries a cell word: its level, its index in the
    stream, and the word. A tile pattern is a placement of each word it
    holds, once."""

    level: int
    index: int
    word: int

    @property
    def custom(self) -> bool:
        """Whether the word names a custom page."""
        return self.word >> 8 >= FIRST_PAGE


def _carried(
    stream: bytes, properties: bytes
) -> Iterator[tuple[int, tuple[tuple[int, int], ...]]]:
    """Each record of the object stream ``stream`` that carries a cell word
    or a tile pattern under ``properties``: its index, and where each word
    it carries is with the word. The whole stream is walked before the
    first is given."""
    try:
        starts, terminator = record_offsets(stream, properties)
    except MissingTerminator:
        raise ValueError("the records run past the stream without their $FF") from None
    except TruncatedRecord as error:
        raise ValueError(f"record {error.index} runs past the stream") from None
    for index, (at, end) in enumerate(pairwise([*starts, terminator])):
        first = stream[at]
        if first and word_carried(properties, first):
            yield index, ((end - 2, int.from_bytes(stream[end - 2 : end], "little")),)
        elif first and pattern_carried(properties, first):
            words = at + 3 + sum(sizes_carried(properties, first)) + PATTERN_DIMS_LENGTH
            yield (
                index,
                tuple(
                    (one, int.from_bytes(stream[one : one + 2], "little"))
                    for one in range(words, end, 2)
                ),
            )


def carried(
    read: Callable[[Path], bytes], levels: Iterable[int], properties: bytes
) -> tuple[Placement, ...]:
    """Every record of ``levels``' object files, as ``read`` gives them,
    that carries a cell word or a tile pattern under ``properties``,
    ``DATA_object_property_table``, once for each word it holds: under a
    property table without Custom tiles, none. A file whose records cannot
    be walked is a :class:`PlacementError` naming its level."""
    found = []
    for level in levels:
        stream = read_objects(read, level)
        try:
            for index, words in _carried(stream, properties):
                held = dict.fromkeys(word for _, word in words)
                found += [Placement(level, index, word) for word in held]
        except ValueError as error:
            raise PlacementError(f"level ${level:02X}: {error}") from None
    return tuple(found)


def placements(levels: ProjectLevels) -> tuple[Placement, ...]:
    """Every record in the project's levels, as Save would leave them, that
    places a custom tile, in level and stream order. They are read by the
    built ROM's property table: a project never built has placed none,
    since the objects that place one are offered only by a loaded level's
    cartridge."""
    properties = levels.properties()
    if properties is None:
        return ()
    levels.check_stock()
    return tuple(
        one for one in carried(levels.read, levels.levels(), properties) if one.custom
    )


def overlay_carried(reads: Reads, properties: bytes) -> tuple[Placement, ...]:
    """:func:`carried` over the level files the overlay holds as Save would
    leave them: the only ones that can carry a word, since the cartridge's
    own levels place no direct tile or tile pattern."""
    held = [
        level for level in level_ids(reads.project) if reads.holds(object_file(level))
    ]
    return carried(reads.read_file, held, properties)


def placed(found: Iterable[Placement], words: Iterable[int]) -> tuple[int, int]:
    """How many records of ``found`` place any of ``words``, and in how many
    levels."""
    wanted = set(words)
    records = {(one.level, one.index) for one in found if one.word in wanted}
    return len(records), len({level for level, _ in records})


# -- the sheet ----------------------------------------------------------------------

#: A :data:`SHEET` key: a cell word in four hex digits, written upper case.
_SHEET_WORD = re.compile(r"[0-9A-Fa-f]{4}")
#: What a :data:`SHEET` value holds: a tile's place.
_SHEET_FIELDS = frozenset({"row", "column"})


@dataclass(frozen=True)
class Arranged:
    """The declaration and each tile's place on the sheet, by cell word: a
    place is ``row * COLUMNS + column``, and holds one tile or none."""

    declared: CustomTiles
    places: Mapping[int, int] = field(default_factory=dict)

    @cached_property
    def by_place(self) -> dict[int, Tile]:
        """Each place that holds a tile, and the tile."""
        tiles = {one.cell_word: one for one in self.declared.tiles}
        return {place: tiles[word] for word, place in self.places.items()}

    def place_of(self, word: int) -> int:
        """The place of the tile whose cell word is ``word``."""
        return self.places[word]

    def tile_at(self, place: int) -> Tile | None:
        """The tile at ``place``, or ``None`` where it is empty."""
        return self.by_place.get(place)

    @property
    def rows(self) -> int:
        """The rows that hold a tile, from the first: none with no tile."""
        return max(self.places.values(), default=-1) // COLUMNS + 1

    def entry_of(self, word: int) -> Entry:
        """The collision entry of the tile ``word``: its page's."""
        return behaviour(self.declared, word)


def first_empty(taken: Iterable[int]) -> int:
    """The lowest place not among ``taken``."""
    held = set(taken)
    return next(place for place in range(len(held) + 1) if place not in held)


def arranged(declared: CustomTiles, recorded: Mapping[int, int]) -> Arranged:
    """``declared`` with each tile at its place in ``recorded``, by cell
    word; a tile it gives none takes the first empty place, in cell-word
    order."""
    places = {
        word: place
        for word, place in recorded.items()
        if any(one.cell_word == word for one in declared.tiles)
    }
    for one in sorted(declared.tiles, key=lambda one: one.cell_word):
        if one.cell_word not in places:
            places[one.cell_word] = first_empty(places.values())
    return Arranged(declared, places)


def _places(data: bytes) -> dict[int, int]:
    """The places :data:`SHEET`'s bytes ``data`` give, by cell word: an
    object keyed by cell word, each value ``{"row": r, "column": c}``.
    Refused, saying what is wrong, where it is not UTF-8 JSON of that shape,
    a column is past the sheet's, or a place is given twice."""
    try:
        found = json.loads(data.decode("utf-8"))
    except UnicodeDecodeError as error:
        raise CustomTilesError(f"not UTF-8: {error.reason}") from None
    except json.JSONDecodeError as error:
        raise CustomTilesError(
            f"not JSON: {error.msg} at line {error.lineno}, column {error.colno}"
        ) from None
    if not isinstance(found, dict):
        raise CustomTilesError("not an object of tiles by cell word")
    places: dict[int, int] = {}
    for key, value in found.items():
        if not _SHEET_WORD.fullmatch(key):
            raise CustomTilesError(f'{key!r} is no cell word, as "A800"')
        word = int(key, 16)
        if not isinstance(value, dict) or not _SHEET_FIELDS <= value.keys():
            raise CustomTilesError(
                f'${word:04X} is not given as {{"row": ..., "column": ...}}'
            )
        if unknown := sorted(value.keys() - _SHEET_FIELDS):
            raise CustomTilesError(
                f"${word:04X} has {', '.join(map(repr, unknown))}: a tile has "
                f'"row" and "column" alone'
            )
        row, column = value["row"], value["column"]
        if type(row) is not int or row < 0:
            raise CustomTilesError(f"${word:04X}'s row is not a whole number from 0")
        if type(column) is not int or not 0 <= column < COLUMNS:
            raise CustomTilesError(
                f"${word:04X}'s column is not a whole number from 0 to {COLUMNS - 1}"
            )
        place = row * COLUMNS + column
        if place in places.values():
            raise CustomTilesError(
                f"${word:04X} is given row {row} column {column}, which another "
                f"tile has"
            )
        places[word] = place
    return places


def read_arranged(reads: Reads) -> Arranged:
    """The declaration as ``reads`` has :data:`RECORDS`, and each tile at the
    place :data:`SHEET` gives it (:func:`arranged`): with no sheet, in
    cell-word order. Refused as :func:`read` refuses, and, naming the sheet,
    where :func:`_places` refuses it. A place it gives a tile the
    declaration lacks is passed over: the declaration is reverted, checked
    out or edited without the sheet."""
    declared = read(reads)
    data = reads.read_file(SHEET)
    try:
        recorded = _places(data) if data else {}
    except CustomTilesError as error:
        raise CustomTilesError(f"{SHEET.as_posix()}: {error}") from None
    return arranged(declared, recorded)


def sheet_bytes(held: Arranged) -> bytes:
    """:data:`SHEET` for ``held``, as the project's JSON files are written
    (:func:`~shiny_egg.project.json_bytes`): each tile's place by its cell
    word, in cell-word order; empty, and so no file, with no tile."""
    if not held.places:
        return b""
    return json_bytes(
        {
            f"{word:04X}": {"row": place // COLUMNS, "column": place % COLUMNS}
            for word, place in sorted(held.places.items())
        }
    )


# -- the batch ----------------------------------------------------------------------


@dataclass(frozen=True)
class Made:
    """A tile to make: its place (``None`` for the first empty one), its
    behaviour and its four words."""

    place: int | None
    behaviour: Behaviour
    words: Words


@dataclass(frozen=True)
class Batch:
    """Changes to the tiles, made together: by the cell word each tile has
    before them, the tiles deleted, those given another behaviour, those
    drawn with other words and those moved to another place; and the tiles
    made, last."""

    made: tuple[Made, ...] = ()
    words: Mapping[int, Words] = field(default_factory=dict)
    behaviours: Mapping[int, Behaviour] = field(default_factory=dict)
    deleted: frozenset[int] = frozenset()
    moved: Mapping[int, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Result:
    """A batch applied: the sheet it leaves, each tile's cell word now by its
    word before (where a behaviour moved it, another), and the words of the
    tiles made, in the batch's order."""

    arranged: Arranged
    renamed: Mapping[int, int]
    made: tuple[int, ...]

    @property
    def moved(self) -> dict[int, int]:
        """The tiles whose cell word changed, from the word before."""
        return {old: new for old, new in self.renamed.items() if old != new}


def applied(held: Arranged, batch: Batch) -> Result:
    """``held`` with ``batch`` applied: the deletions first, then the
    behaviours (:func:`with_behaviour`), the words and the moves, then the
    tiles made (:func:`add`). Refused, in a sentence a person reads, where a
    tile named is none, a move would land on a tile outside the moved set or
    off the sheet, a tile is made on a place that holds one, or the room or
    the pages run out."""
    declared, places = held.declared, dict(held.places)
    named = set(batch.words) | set(batch.behaviours) | set(batch.moved)
    for word in named | batch.deleted:
        if word not in places:
            raise CustomTilesError(f"no custom tile is ${word:04X}")
    if named & batch.deleted:
        raise CustomTilesError("a tile deleted is changed in the same step")
    for word in sorted(batch.deleted):
        declared = deleted(declared, word)
        del places[word]
    renamed = {word: word for word in places}
    for word, chosen in sorted(batch.behaviours.items()):
        declared, now = with_behaviour(declared, word, chosen)
        renamed[word] = now
        places[now] = places.pop(word) if now != word else places[word]
    for word, words in batch.words.items():
        declared = with_words(declared, renamed[word], words)
    if batch.moved:
        moving = {renamed[word] for word in batch.moved}
        for word, place in batch.moved.items():
            if place < 0:
                raise CustomTilesError("The tiles cannot go past the sheet's edge.")
            places[renamed[word]] = place
        landed = {places[word] for word in moving}
        covered = [
            word
            for word, place in places.items()
            if place in landed and word not in moving
        ]
        if covered:
            raise CustomTilesError(
                f"The tiles cannot go there: {len(covered)} other tile"
                f"{'' if len(covered) == 1 else 's'} would be under them. Move "
                f"those first, or choose empty places."
            )
    made = []
    for one in batch.made:
        place = first_empty(places.values()) if one.place is None else one.place
        if place in places.values():
            raise CustomTilesError(f"Place {place} holds a tile already.")
        declared, word = add(declared, one.behaviour, one.words)
        places[word] = place
        made.append(word)
    return Result(Arranged(declared, places), renamed, tuple(made))


def moving(held: Arranged, places: Iterable[int], dx: int, dy: int) -> Batch:
    """The tiles at ``places`` moved ``dx`` places across and ``dy`` down,
    as a batch; a tile that would leave the sheet's sixteen columns or its
    top is refused."""
    moved = {}
    for place in places:
        one = held.tile_at(place)
        if one is None:
            continue
        column, row = place % COLUMNS + dx, place // COLUMNS + dy
        if not (0 <= column < COLUMNS and row >= 0):
            raise CustomTilesError("The tiles cannot go past the sheet's edge.")
        moved[one.cell_word] = row * COLUMNS + column
    return Batch(moved=moved)


# -- the steps ---------------------------------------------------------------------


class Retarget(NamedTuple):
    """A tile's behaviour changed: its cell word now, how many records were
    made to name it, and the levels they are in, whose open tabs are made
    anew from their files (``LevelPane.follow_files``)."""

    word: int
    records: int
    levels: tuple[int, ...]


@dataclass(frozen=True)
class Applied:
    """A batch staged (:func:`apply`): what :func:`applied` answered, how
    many records were made to name a tile's new cell word, and the levels
    they are in, whose open tabs are made anew from their files."""

    result: Result
    records: int = 0
    levels: tuple[int, ...] = ()


def _stage(workspace: Workspace, before: Arranged, held: Arranged) -> None:
    """``held``, which was ``before``, as :data:`SHEET` and, where its tiles
    changed, :data:`RECORDS`: a declaration of nothing is the stock file and
    a sheet of nothing is empty, which
    :meth:`~shiny_egg.workspace.Workspace.put` takes out of the project."""
    if held.declared != before.declared:
        workspace.put(
            RECORDS,
            workspace.project.stock(RECORDS)
            if not held.declared.pages
            else fragment(held.declared).encode("utf-8"),
        )
    workspace.put(SHEET, sheet_bytes(held))


def apply(
    workspace: Workspace, levels: ProjectLevels | None, batch: Batch, label: str
) -> Applied:
    """``batch`` applied to the sheet as ``workspace`` has it
    (:func:`applied`) and staged as one step of the project's history called
    ``label``: the declaration, the sheet, and each level file of
    ``levels`` whose records name a tile a behaviour moved, rewritten to name
    its new cell word. ``levels`` may be ``None`` for a batch that gives no
    tile another behaviour. No step is made where nothing changes."""
    held = read_arranged(workspace)
    result = applied(held, batch)
    if result.arranged == held:
        return Applied(result)
    moved = result.moved
    if moved and levels is None:
        raise ValueError("a behaviour changed moves records, and no levels are given")
    found = [one for one in placements(levels) if one.word in moved] if moved else []
    touched = tuple(sorted({one.level for one in found}))
    properties = None if levels is None else levels.properties()
    before = {path: workspace.read_file(path) for path in (RECORDS, SHEET)}
    streams = {}
    for level in touched:
        path = object_file(level)
        before[path] = workspace.read_file(path)
        stream = bytearray(read_objects(levels.read, level))
        for _, words in _carried(bytes(stream), properties):
            for at, word in words:
                if word in moved:
                    stream[at : at + 2] = moved[word].to_bytes(2, "little")
        streams[path] = bytes(stream)
    _stage(workspace, held, result.arranged)
    for path, stream in streams.items():
        workspace.put(path, stream)
    record_files(workspace, before, label, touched)
    records = len({(one.level, one.index) for one in found})
    return Applied(result, records, touched)


def replace_all(workspace: Workspace, held: Arranged, label: str) -> bool:
    """The declaration and the sheet made ``held``'s, as one step of the
    project's history called ``label``, no level file touched; whether
    anything changed."""
    before = read_arranged(workspace)
    if held == before:
        return False
    files = {path: workspace.read_file(path) for path in (RECORDS, SHEET)}
    _stage(workspace, before, held)
    record_files(workspace, files, label, ())
    return True


def add_tile(
    workspace: Workspace,
    behaviour: Behaviour,
    words: Sequence[int],
    place: int | None = None,
) -> int:
    """A tile of ``words`` that behaves as ``behaviour`` added (:func:`add`)
    at ``place``, or the first empty one, as one step called
    :data:`ADD_LABEL`; its cell word."""
    batch = Batch(made=(Made(place, behaviour, tuple(words)),))
    (word,) = apply(workspace, None, batch, ADD_LABEL).result.made
    return word


def set_words(workspace: Workspace, cell_word: int, words: Sequence[int]) -> None:
    """The tile ``cell_word`` drawn with ``words``, as one step called
    :data:`WORDS_LABEL`; none when it already is."""
    apply(workspace, None, Batch(words={cell_word: tuple(words)}), WORDS_LABEL)


def delete_tile(workspace: Workspace, levels: ProjectLevels, cell_word: int) -> int:
    """The tile ``cell_word`` deleted (:func:`deleted`), as one step called
    :data:`DELETE_LABEL`; how many records still place it, which draw page
    0's tile from now on and are left as they are."""
    left, _ = placed(placements(levels), (cell_word,))
    apply(workspace, levels, Batch(deleted=frozenset({cell_word})), DELETE_LABEL)
    return left


def set_behaviour(
    workspace: Workspace,
    levels: ProjectLevels,
    cell_word: int,
    behaviour: Behaviour,
) -> Retarget:
    """The tile ``cell_word`` behaving as ``behaviour`` (:func:`with_behaviour`)
    and every record that places it naming its new cell word, the
    declaration and each level file it touches one step called
    :data:`BEHAVIOUR_LABEL`. A tile alone in its page may keep its word, its
    page made again with the new behaviour: no record moves then. Nothing
    changes, and no step is made, when the tile's page already has that
    behaviour."""
    done = apply(
        workspace, levels, Batch(behaviours={cell_word: behaviour}), BEHAVIOUR_LABEL
    )
    return Retarget(done.result.renamed[cell_word], done.records, done.levels)


# -- the picture --------------------------------------------------------------------


def picture(snapshot: LevelSnapshot, words: Sequence[int]) -> Raster:
    """A tile of ``words`` as a 16 by 16 picture drawn with what the level of
    ``snapshot`` has loaded: its Layer 1 characters and colors. Color 0 is
    transparent."""
    rows = cell_rows(layer_1_tiles(snapshot), words)
    return Raster(CELL_SIDE, CELL_SIDE, bytearray(b"".join(rows)))
