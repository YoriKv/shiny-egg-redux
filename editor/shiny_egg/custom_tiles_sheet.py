"""What the Custom Tiles window shows and does that is not Qt: the sheet the
person arranges, drawn and edited at two grains, the room, the collision
cells, the level's characters the picker offers, the records Place in Level
arms, a record in hand drawn as what it places, and a level cell taken as a
tile.

- The sheet is :data:`COLUMNS` places a row, as tall as
  :func:`sheet_rows` says: :func:`sheet_picture` and :func:`sheet_collision`
  draw each place's tile in the level's graphics and its behaviour as the
  canvas's collision overlay draws its cell
  (:func:`shiny_egg.collision.collision_cell`); an empty place draws
  nothing.
- **The tiles grain**: :class:`PlaceSelection` is a click, a sweep and a
  drag that moves what is selected, in places; :func:`copied`,
  :func:`pasted`, :func:`tiles_mirrored`, :func:`tiles_flipped`,
  :func:`tiles_deleted` and :func:`behaviours_set` are its edits, each a
  :class:`~shiny_egg.custom_tiles.Batch`.
- **The cells grain**: :class:`SheetSurface` is the sheet's 8x8 cells as the
  Tilemap Editor's :class:`~shiny_egg.tilemap_tools.Tools` paint them, a
  gesture one batch (:func:`cells_batch`).
- :func:`direct_record` and :func:`pattern_record` are the records that
  place one place's tile and a rectangle of places; :func:`held_at` is
  where the sheet holds what such a record places.
- :class:`LevelCharacters` is Layer 1's 1,024 characters as the level has
  them loaded, a :class:`~shiny_egg.tilemap_layers.CharacterSource`.
- :func:`ghost_pieces` draws a direct tile or a tile pattern in hand on the
  canvas as what it places; :func:`level_cell` is a cell of the level as a
  tile's words and behaviour.

``docs/editor/custom-tiles.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from shiny_egg.collision import (
    TAG_SHIFT,
    cell_fill,
    cell_group,
    collision_cell,
    page_entry,
)
from shiny_egg.custom_tiles import (
    BEHAVIOURS,
    COLUMNS,
    Arranged,
    Batch,
    Behaviour,
    Entry,
    Made,
    Words,
    behaviour_of,
)
from shiny_egg.edit import Level, nominal
from shiny_egg.level import (
    CELL_SIDE,
    cell_rows,
    cell_word,
    layer_1_tiles,
    map16_words,
)
from shiny_egg.level_snapshot import LevelSnapshot, cell_index, drawn_row
from shiny_egg.object_collision import TAGS
from shiny_egg.objects import LevelObject, ObjectError, Pattern
from shiny_egg.raster import BYTES_PER_PIXEL, Raster, faded, lay_cells
from shiny_egg.sprite_plane import Piece
from shiny_egg.tilemap_layers import EVERY_ROW, character_sheet
from shiny_egg.tilemap_stamps import Cell, Stamp, flipped, mirrored
from shiny_egg.tilemap_tools import Box
from shiny_egg.tiles import CHARACTER_SIDE
from yi_tools.custom_tiles import (
    DIRECT_TILE,
    HOLE_WORD,
    PATTERN_SIDES,
    ROOM,
    TILE_BYTES,
    TILE_PATTERN,
    CustomTiles,
    CustomTilesError,
)

#: The quarters of a tile, across and down: a place is this many cells.
QUARTERS = 2
#: How opaque a tile of another behaviour than the filter's is drawn, of 255.
DIMMED_ALPHA = 64
#: The cell word an empty place gives a tile pattern: a transparent cell.
EMPTY_WORD = 0x0000
#: How opaque a direct tile in hand is drawn on the canvas, of 255: the
#: Tilemap Editor's ghost's 0.6.
GHOST_ALPHA = 153


def entries_in_use(declared: CustomTiles) -> tuple[Entry, ...]:
    """The collision entries ``declared``'s pages carry, each once: those
    a behaviour is in :data:`~shiny_egg.custom_tiles.BEHAVIOURS`' order,
    then any other ascending."""
    held = {one.bg_type for one in declared.pages}
    named = [one.entry for one in BEHAVIOURS if one.entry in held]
    return (*named, *sorted(held - set(named)))


def entry_name(entry: Entry) -> str:
    """The behaviour's name, or an entry no behaviour is as its bytes."""
    found = behaviour_of(entry)
    if found is not None:
        return found.name
    return "Collision " + " ".join(f"${one:02X}" for one in entry)


def room(declared: CustomTiles) -> tuple[int, int]:
    """The tiles' room used and the room, in tiles: a hole a deleted tile
    left holds its room until a tile of its behaviour fills it."""
    return declared.used // TILE_BYTES, ROOM // TILE_BYTES


def room_text(declared: CustomTiles) -> str:
    used, whole = room(declared)
    return f"{used} of {whole} tiles"


# -- the pictures ------------------------------------------------------------------


def shape(snapshot: LevelSnapshot, entry: Entry) -> tuple[bytes, ...]:
    """``entry``'s collision cell, sixteen rows of premultiplied pixels."""
    return tuple(collision_cell(bytes(entry), snapshot.slope_panels))


def legend(entry: Entry) -> str:
    """What the collision overlay's legend calls a cell of ``entry``, its
    fill and its group, then a line for its secondary tag as Properties
    says it (:data:`shiny_egg.object_collision.TAGS`)."""
    data = bytes(entry)
    kinds = [one.value for one in (cell_fill(data), cell_group(data)) if one]
    lines = [" \N{MIDDLE DOT} ".join(kinds) if kinds else "No collision"]
    tag = data[1] >> TAG_SHIFT
    if tag in TAGS:
        name, sentence = TAGS[tag]
        lines.append(f"{name[:1].upper()}{name[1:]}: {sentence}.")
    return "\n".join(lines)


# -- the sheet ---------------------------------------------------------------------


def sheet_rows(held: Arranged) -> int:
    """The rows of places the sheet shows: those that hold a tile and one
    empty row below them to put more in."""
    return held.rows + 1


def place_of(cell: Cell) -> int:
    """The place a cell of places, ``(column, row)``, is."""
    return cell[1] * COLUMNS + cell[0]


def cell_of(place: int) -> Cell:
    """The ``(column, row)`` of ``place``."""
    return place % COLUMNS, place // COLUMNS


def places_in(box: Box) -> tuple[int, ...]:
    """The places of a rectangle of places, row by row."""
    return tuple(place_of(cell) for cell in box.cells())


def places_under(box: Box) -> Box:
    """The rectangle of places a rectangle of 8x8 cells touches."""
    left, top = box.left // QUARTERS, box.top // QUARTERS
    right = (box.left + box.width - 1) // QUARTERS
    bottom = (box.top + box.height - 1) // QUARTERS
    return Box(left, top, right - left + 1, bottom - top + 1)


def cells_of(box: Box) -> Box:
    """The rectangle of 8x8 cells a rectangle of places covers."""
    return Box(
        box.left * QUARTERS,
        box.top * QUARTERS,
        box.width * QUARTERS,
        box.height * QUARTERS,
    )


def tiles_in(held: Arranged, box: Box) -> tuple[int, ...]:
    """The cell words of the tiles in a rectangle of places, row by row."""
    found = (held.tile_at(place) for place in places_in(box))
    return tuple(one.cell_word for one in found if one is not None)


def sheet_picture(
    snapshot: LevelSnapshot,
    rows: int,
    words_at: Callable[[int], Sequence[int] | None],
    entry_at: Callable[[int], Entry | None],
    dimmed: Entry | None = None,
) -> Raster:
    """The sheet's ``rows`` of places, each the tile ``words_at`` gives it
    drawn with the level's Layer 1 characters and colors, color 0
    transparent; a place it gives ``None`` is left transparent. Where
    ``dimmed`` is an entry, a tile ``entry_at`` gives another is faded."""
    tiles = layer_1_tiles(snapshot)
    raster = Raster.blank(COLUMNS * CELL_SIDE, rows * CELL_SIDE)
    for row in range(rows):
        cells = []
        for column in range(COLUMNS):
            place = row * COLUMNS + column
            words = words_at(place)
            if words is None:
                cells.append(None)
                continue
            drawn = cell_rows(tiles, words)
            if dimmed is not None and entry_at(place) != dimmed:
                drawn = tuple(faded(line, DIMMED_ALPHA) for line in drawn)
            cells.append(drawn)
        lay_cells(raster, row * CELL_SIDE, cells)
    return raster


def sheet_collision(
    snapshot: LevelSnapshot, rows: int, entry_at: Callable[[int], Entry | None]
) -> Raster:
    """Each place's behaviour, as ``entry_at`` gives it, drawn as the
    canvas's collision overlay draws a cell, laid as :func:`sheet_picture`
    lays the tiles; an empty place draws nothing."""
    raster = Raster.blank(COLUMNS * CELL_SIDE, rows * CELL_SIDE)
    for row in range(rows):
        entries = (entry_at(row * COLUMNS + column) for column in range(COLUMNS))
        lay_cells(
            raster,
            row * CELL_SIDE,
            [None if entry is None else shape(snapshot, entry) for entry in entries],
        )
    return raster


# -- the tiles grain ------------------------------------------------------------------


class PlaceSelection:
    """The tiles grain's selection over a sheet ``rows`` tall: a press
    selects a place, a drag sweeps a rectangle of places from where it
    started, clamped to the sheet, and a press on nothing clears; a press
    inside the selection and a drag moves it, :attr:`moving` the offset so
    far, which :meth:`release` answers. A press on a place selected and no
    drag selects that place alone."""

    def __init__(self, rows: Callable[[], int]) -> None:
        self._rows = rows
        self.selection: Box | None = None
        #: The offset a drag of the selection has reached, in places.
        self.moving: tuple[int, int] | None = None
        self._anchor: Cell | None = None
        self._grabbed: Cell | None = None

    def _clamped(self, cell: Cell) -> Cell:
        return (
            min(max(cell[0], 0), COLUMNS - 1),
            min(max(cell[1], 0), self._rows() - 1),
        )

    def select(self, box: Box | None) -> None:
        self.selection = box
        self.moving = self._anchor = self._grabbed = None

    def press(self, cell: Cell | None) -> None:
        if cell is None:
            self.select(None)
            return
        box = self.selection
        if box is not None and cell in set(box.cells()):
            self._grabbed = cell
            self.moving = (0, 0)
            return
        self.select(Box(cell[0], cell[1], 1, 1))
        self._anchor = cell

    def drag(self, cell: Cell) -> None:
        if self._anchor is not None:
            self.selection = Box.between(self._anchor, self._clamped(cell))
        elif self._grabbed is not None:
            box = self.selection
            dx = min(
                max(cell[0] - self._grabbed[0], -box.left),
                COLUMNS - box.left - box.width,
            )
            dy = max(cell[1] - self._grabbed[1], -box.top)
            self.moving = (dx, dy)

    def release(self) -> tuple[int, int] | None:
        """The left button came up: the offset to move the selection by, or
        ``None`` where the gesture was no move."""
        grabbed, moving = self._grabbed, self.moving
        self._anchor = self._grabbed = None
        self.moving = None
        if grabbed is None:
            return None
        if moving == (0, 0):
            self.selection = Box(grabbed[0], grabbed[1], 1, 1)
            return None
        return moving

    @property
    def landing(self) -> Box | None:
        """Where a move under way would put the selection."""
        if self.moving is None or self.selection is None:
            return None
        return replace(
            self.selection,
            left=self.selection.left + self.moving[0],
            top=self.selection.top + self.moving[1],
        )


@dataclass(frozen=True)
class TileClip:
    """Tiles copied at the tiles grain: a rectangle of places, row by row,
    each its tile's words and behaviour or ``None`` for an empty one."""

    width: int
    height: int
    tiles: tuple[tuple[Words, Behaviour] | None, ...]

    @property
    def count(self) -> int:
        return sum(one is not None for one in self.tiles)


def _behaviour(entry: Entry) -> Behaviour:
    """The behaviour offered with ``entry``, or one named by its bytes for an
    entry none is, which a tile keeps where it is copied."""
    return behaviour_of(entry) or Behaviour(entry_name(entry), entry)


def copied(held: Arranged, box: Box) -> TileClip:
    """The tiles of a rectangle of places, for :func:`pasted`."""
    tiles = []
    for place in places_in(box):
        one = held.tile_at(place)
        tiles.append(
            None
            if one is None
            else (one.words, _behaviour(held.entry_of(one.cell_word)))
        )
    return TileClip(box.width, box.height, tuple(tiles))


def pasted(held: Arranged, clip: TileClip, corner: Cell) -> tuple[Batch, Box, int]:
    """``clip`` laid with its first place at ``corner``: a new tile with the
    copied words and behaviour on each empty place, and a tile there given
    them; an empty place copied leaves its place as it is. The batch, the
    rectangle it landed on and how many copied tiles fell off the sheet's
    right edge."""
    made, words, behaviours = [], {}, {}
    width = min(clip.width, COLUMNS - corner[0])
    for at, one in enumerate(clip.tiles):
        dx, dy = at % clip.width, at // clip.width
        if one is None or dx >= width:
            continue
        place = place_of((corner[0] + dx, corner[1] + dy))
        held_tile = held.tile_at(place)
        if held_tile is None:
            made.append(Made(place, one[1], one[0]))
            continue
        words[held_tile.cell_word] = one[0]
        if held.entry_of(held_tile.cell_word) != one[1].entry:
            behaviours[held_tile.cell_word] = one[1]
    short = sum(
        one is not None for at, one in enumerate(clip.tiles) if at % clip.width >= width
    )
    box = Box(corner[0], corner[1], width, clip.height)
    return Batch(made=tuple(made), words=words, behaviours=behaviours), box, short


def tiles_mirrored(held: Arranged, box: Box, x: bool, y: bool) -> Batch:
    """The tiles of a rectangle of places mirrored as one picture: each tile
    changes places across the axis within it, its quarters change places
    and every word's flip bit toggles."""
    moved, words = {}, {}
    for column, row in box.cells():
        one = held.tile_at(place_of((column, row)))
        if one is None:
            continue
        to = (
            2 * box.left + box.width - 1 - column if x else column,
            2 * box.top + box.height - 1 - row if y else row,
        )
        moved[one.cell_word] = place_of(to)
        words[one.cell_word] = mirrored_quarters(one.words, x, y)
    return Batch(words=words, moved=moved)


def tiles_flipped(held: Arranged, box: Box, x: bool, y: bool) -> Batch:
    """Each cell of the tiles of a rectangle of places flipped where it
    stands: every word's flip bit toggled, nothing moved."""
    words = {}
    for word in tiles_in(held, box):
        one = held.tile_at(held.place_of(word))
        words[word] = flipped(Stamp(QUARTERS, QUARTERS, one.words), x, y).words
    return Batch(words=words)


def tiles_deleted(held: Arranged, box: Box) -> Batch:
    """The tiles of a rectangle of places deleted."""
    return Batch(deleted=frozenset(tiles_in(held, box)))


def behaviours_set(held: Arranged, words: Iterable[int], chosen: Behaviour) -> Batch:
    """The tiles ``words`` given ``chosen``, those that have it already
    left out."""
    return Batch(
        behaviours={
            word: chosen for word in words if held.entry_of(word) != chosen.entry
        }
    )


def tile_stamp(held: Arranged, box: Box) -> Stamp:
    """A rectangle of places as a stamp of its 8x8 cells, an empty place's
    four :data:`~yi_tools.custom_tiles.HOLE_WORD`: what a right click or a
    right drag at the tiles grain takes in hand."""
    cells = cells_of(box)
    return Stamp.taken(
        lambda cell: _cell_word(held, cell, {}),
        cells.left,
        cells.top,
        cells.width,
        cells.height,
    )


def mirrored_quarters(words: Sequence[int], x: bool, y: bool) -> Words:
    """The tile ``words`` mirrored as a picture: its quarters change places
    across the axis and each one's flip bit toggles
    (:func:`~shiny_egg.tilemap_stamps.mirrored`)."""
    return mirrored(Stamp(QUARTERS, QUARTERS, tuple(words)), x, y).words


# -- the cells grain ------------------------------------------------------------------


def _quarter(cell: Cell) -> tuple[int, int]:
    """The place a cell is in, and which of its four words it is."""
    place = place_of((cell[0] // QUARTERS, cell[1] // QUARTERS))
    return place, cell[1] % QUARTERS * QUARTERS + cell[0] % QUARTERS


def _cell_word(held: Arranged, cell: Cell, shown: Mapping[int, Words]) -> int:
    place, quarter = _quarter(cell)
    words = shown.get(place)
    if words is None:
        one = held.tile_at(place)
        if one is None:
            return HOLE_WORD
        words = one.words
    return words[quarter]


def cells_batch(
    held: Arranged, words: Mapping[Cell, int], behaviour: Behaviour
) -> Batch:
    """8x8 cells laid on the sheet as a batch: each tile they land on drawn
    with them, and a tile of ``behaviour`` made on each empty place they
    land on, its other cells :data:`~yi_tools.custom_tiles.HOLE_WORD`; an
    empty place given only holes stays empty."""
    by_place: dict[int, dict[int, int]] = {}
    for cell, word in words.items():
        place, quarter = _quarter(cell)
        by_place.setdefault(place, {})[quarter] = word
    made, changed = [], {}
    for place, quarters in sorted(by_place.items()):
        one = held.tile_at(place)
        base = [HOLE_WORD] * 4 if one is None else list(one.words)
        for quarter, word in quarters.items():
            base[quarter] = word
        if one is None:
            if any(word != HOLE_WORD for word in base):
                made.append(Made(place, behaviour, tuple(base)))
        elif tuple(base) != one.words:
            changed[one.cell_word] = tuple(base)
    return Batch(made=tuple(made), words=changed)


class SheetSurface:
    """The sheet's 8x8 cells as the tools' surface: :data:`COLUMNS` places
    of two by two cells across, ``rows`` places down. ``shown`` hears the
    places a stroke under way redrew; ``committed`` a gesture's batch and its
    name, which the window makes one step; ``behaviour`` is what a tile made
    on an empty place behaves as."""

    attributes = True
    #: What Delete leaves in a cell: a transparent one.
    blank = HOLE_WORD

    def __init__(
        self,
        held: Arranged,
        rows: int,
        shown: Callable[[set[int]], None],
        committed: Callable[[Batch, str], None],
        behaviour: Callable[[], Behaviour],
    ) -> None:
        self.held = held
        self.rows = rows
        self._show = shown
        self._commit = committed
        self._behaviour = behaviour
        #: The places a stroke under way has drawn, with their words.
        self.stroke: dict[int, Words] = {}

    @property
    def size(self) -> tuple[int, int]:
        return COLUMNS * QUARTERS, self.rows * QUARTERS

    def word(self, cell: Cell) -> int:
        return _cell_word(self.held, cell, self.stroke)

    def words_at(self, place: int) -> Words | None:
        """The words ``place`` is drawn with now, a stroke's included; ``None``
        for an empty place no stroke has reached."""
        if place in self.stroke:
            return self.stroke[place]
        one = self.held.tile_at(place)
        return None if one is None else one.words

    def show(self, words: Mapping[Cell, int]) -> None:
        changed = set()
        for cell, word in words.items():
            place, quarter = _quarter(cell)
            drawn = list(self.words_at(place) or (HOLE_WORD,) * 4)
            drawn[quarter] = word
            self.stroke[place] = tuple(drawn)
            changed.add(place)
        self._show(changed)

    def commit(self, words: Mapping[Cell, int], label: str) -> bool:
        self.stroke = {}
        self._commit(cells_batch(self.held, words, self._behaviour()), label)
        return True

    def restore(self) -> None:
        changed = set(self.stroke)
        self.stroke = {}
        self._show(changed)


def landing(hand: Stamp | None, cell: Cell | None) -> Cell | None:
    """Where a press on quarter ``cell`` of the enlarged tile lays ``hand``:
    moved back so the hand lies inside the tile where it fits, so a block of
    four stamps the whole tile from any quarter."""
    if hand is None or cell is None:
        return cell
    return tuple(
        max(0, min(at, QUARTERS - span)) if span <= QUARTERS else at
        for at, span in zip(cell, (hand.width, hand.height), strict=True)
    )


# -- the records ---------------------------------------------------------------------


def direct_record(document: Level, held: Arranged, place: int) -> LevelObject:
    """A direct tile placing the tile at ``place``, as ``document``'s
    cartridge first places one: what Place in Level arms for one place."""
    one = held.tile_at(place)
    if one is None:
        raise CustomTilesError(f"Place {place} holds no tile to place.")
    return document.new(False, DIRECT_TILE, one.cell_word)


def pattern_words(held: Arranged, box: Box) -> tuple[int, ...]:
    """The cell words of a rectangle of places, row by row, an empty place
    :data:`EMPTY_WORD`."""
    found = (held.tile_at(place) for place in places_in(box))
    return tuple(EMPTY_WORD if one is None else one.cell_word for one in found)


def pattern_record(document: Level, held: Arranged, box: Box) -> LevelObject:
    """A tile pattern of a rectangle of places, its size the rectangle's, as
    ``document``'s cartridge first places one: what Place in Level arms for
    several places. Refused, in a sentence, past the sixteen cells a side a
    pattern holds."""
    if box.height not in PATTERN_SIDES or box.width not in PATTERN_SIDES:
        raise CustomTilesError(
            f"A tile pattern is at most {PATTERN_SIDES.stop - 1} tiles a side: "
            f"select fewer than {box.width}\N{MULTIPLICATION SIGN}{box.height}."
        )
    try:
        pattern = Pattern(box.width, box.height, pattern_words(held, box))
    except ObjectError as error:
        raise CustomTilesError(str(error)) from None
    return document.new(False, TILE_PATTERN, pattern=pattern)


def held_at(held: Arranged, record: LevelObject) -> tuple[Box, ...]:
    """Where ``held``'s sheet holds what a direct tile or a tile pattern
    ``record`` places: a pattern whose words lie on the sheet as its
    rectangle does, an empty place its hole, that rectangle; else a place
    for each tile it names that the sheet holds, in place order."""
    pattern = record.pattern
    if pattern is None:
        words: Iterable[int] = (record.word,)
    else:
        box = _laid_as(held, pattern)
        if box is not None:
            return (box,)
        words = pattern.words
    places = sorted({held.places[word] for word in words if word in held.places})
    return tuple(Box(*cell_of(place), 1, 1) for place in places)


def _laid_as(held: Arranged, pattern: Pattern) -> Box | None:
    """The rectangle of places whose words are ``pattern``'s, counted from
    the place of the first tile it names; ``None`` where there is none."""
    for index, word in enumerate(pattern.words):
        if word not in held.places:
            continue
        column, row = cell_of(held.places[word])
        left, top = column - index % pattern.width, row - index // pattern.width
        if left < 0 or top < 0 or left + pattern.width > COLUMNS:
            return None
        box = Box(left, top, pattern.width, pattern.height)
        return box if pattern_words(held, box) == pattern.words else None
    return None


class LevelCharacters:
    """Layer 1's 1,024 characters as ``snapshot``'s level has them loaded,
    under its colors: what the picker offers a quarter from."""

    side = CHARACTER_SIDE
    attributes = True
    palette_rows = (0, 16)
    rows = EVERY_ROW

    def __init__(self, snapshot: LevelSnapshot) -> None:
        self._tiles = layer_1_tiles(snapshot)
        self.cgram = snapshot.cgram

    def characters(self, row: int, flags: int) -> Raster:
        return character_sheet(self._tiles, row, flags, self.rows)

    def stamp(self, stamp: Stamp) -> Raster:
        """``stamp`` drawn a character a word: the hand's ghost."""
        side = CHARACTER_SIDE
        raster = Raster.blank(stamp.width * side, stamp.height * side)
        pixels, stride = raster.pixels, raster.stride
        span = side * BYTES_PER_PIXEL
        for dx, dy, word in stamp.cells():
            start = dy * side * stride + dx * span
            for line in self._tiles.tile(word):
                pixels[start : start + span] = line
                start += stride
        return raster


# -- the canvas ------------------------------------------------------------------------


def ghost_pieces(items: Iterable[object], snapshot: LevelSnapshot) -> tuple:
    """Each record of ``items``, what is in hand where it would land, that
    carries a cell word or a tile pattern, drawn over the cells it names as
    the tiles it places in ``snapshot``'s graphics, faded: a direct tile its
    word on every cell, a pattern repeated from the record's own cell the
    way the object grows (``docs/yi/custom-tiles.md``)."""
    found = []
    tiles = None
    drawn: dict[int, tuple[bytes, ...]] = {}

    def faded_tile(word: int) -> tuple[bytes, ...]:
        if word not in drawn:
            drawn[word] = tuple(
                faded(row, GHOST_ALPHA)
                for row in cell_rows(tiles, map16_words(snapshot, word))
            )
        return drawn[word]

    for index, item in enumerate(items):
        if not isinstance(item, LevelObject) or (
            item.word is None and item.pattern is None
        ):
            continue
        tiles = tiles or layer_1_tiles(snapshot)
        x, y, width, height = nominal(item)
        raster = Raster.blank(width * CELL_SIDE, height * CELL_SIDE)
        own = drawn_row(item.y)
        for row in range(height):
            words = [
                item.word
                if item.pattern is None
                else item.pattern.word(abs(x + column - item.x), abs(y + row - own))
                for column in range(width)
            ]
            lay_cells(raster, row * CELL_SIDE, [faded_tile(word) for word in words])
        found.append(Piece(index, x * CELL_SIDE, y * CELL_SIDE, raster, mark=True))
    return tuple(found)


def level_cell(snapshot: LevelSnapshot, cell: Cell) -> tuple[Words, Behaviour | None]:
    """Layer 1's cell ``cell`` of ``snapshot``'s level as a tile: its four
    tilemap words, and its page's behaviour where one is offered."""
    word = cell_word(snapshot, cell_index(*cell))
    return map16_words(snapshot, word), behaviour_of(page_entry(snapshot, word))
