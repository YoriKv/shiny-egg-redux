"""What the world map says about each level, as the source holds it, and the
map drawn.

**The documents are source files** as the workspace reads them: the
entrance tables' file, and a table file of ``YI/Tables/WorldMap/`` for each
of the Yoshi colors and the map tables, which ``Bank02.asm`` and
``Bank17.asm`` include. Each table is a run of literal data from its label
(:data:`TABLES`), read with ``asm_data.run`` (:func:`read`) and written in
place with ``asm_data.rewritten``; the entrance records' last byte is written
as a ``!Define_YI_LevelID_*``, whose values are read from
:data:`LEVEL_IDS`. An edit is a function of the files as they read that
answers the texts it changes (``{path: text}``); :func:`edit` stages them
and records one step on the workspace's history, and what a project has
edited is its files' difference from the stock ones (:func:`differences`).
Every table is a preview table (``shiny_egg.preview``), shown on the canvas
and in a run before a build.

:func:`map_layers` is a world's map as its screen loads it, through the
Tilemaps window's own scene, placement and colors, and :func:`map_picture`
its band as one picture.

``docs/editor/world-map.md`` is the design. Qt-free.
"""

from __future__ import annotations

import enum
from collections.abc import Callable, Iterable, Mapping
from dataclasses import astuple, dataclass, fields, replace
from pathlib import Path

from shiny_egg import raster
from shiny_egg.background import Layer
from shiny_egg.palettes import BACKGROUND_ROWS
from shiny_egg.preview import (
    DOTS_X,
    DOTS_Y,
    ENTRANCE_INDEXES,
    ENTRANCES,
    ENTRANCES_FILE,
    LEVEL_ICON_PALETTES,
    LEVEL_IDS,
    MIDWAY_INDEXES,
    MIDWAYS,
    PATH_YOSHI_COLORS,
    STANDING_YOSHIS,
    STANDING_YOSHIS_WORLD6,
    WALK_X,
    WALK_Y,
    YOSHI_COLORS,
    SourceTable,
)
from shiny_egg.project_history import record_files
from shiny_egg.raster import Raster, colors
from shiny_egg.stages import (
    ENTRANCE_LENGTH,
    EXTRA_PLACE,
    MIDWAY_LENGTH,
    entrance_offset,
    midway_offsets,
    slot_label,
)
from shiny_egg.tilemap_catalog import Group, Scene
from shiny_egg.tilemap_layers import Slot, layered
from shiny_egg.tilemap_rows import scene_colors
from shiny_egg.tilemaps import Shown, Sources, placement, shown_layer, vram
from shiny_egg.tiles import palette_row, with_palette_row
from shiny_egg.workspace import Reads, Workspace
from yi_tools import asm_data
from yi_tools.level_data import ADDED_LEVELS, SLOTS, SLOTS_PER_WORLD

type Read = Callable[[Path], bytes]
#: An edit: each file it changes, as its new text.
type Texts = dict[Path, str]

# The tables are the preview layer's, defined there: the entrance tables'
# runs end at the address label of the next table, the others at the end of
# their table files.
#: Every table, by the :class:`WorldMap` field it is read into.
TABLES: dict[str, SourceTable] = {
    "entrance_indexes": ENTRANCE_INDEXES,
    "entrances": ENTRANCES,
    "midway_indexes": MIDWAY_INDEXES,
    "midways": MIDWAYS,
    "yoshi_colors": YOSHI_COLORS,
    "path_yoshi_colors": PATH_YOSHI_COLORS,
    "dots_x": DOTS_X,
    "dots_y": DOTS_Y,
    "walk_x": WALK_X,
    "walk_y": WALK_Y,
    "standing_yoshis": STANDING_YOSHIS,
    "standing_yoshis_world6": STANDING_YOSHIS_WORLD6,
    "icon_palettes": LEVEL_ICON_PALETTES,
}
#: The files edited: the entrance tables', then each table file.
DOCUMENTS: tuple[Path, ...] = (
    ENTRANCES_FILE,
    *(table.path for table in TABLES.values() if table.path != ENTRANCES_FILE),
)

#: The places of a world with a map position and walk points: its stages.
MAP_PLACES = EXTRA_PLACE
#: A level's walk points after a clear; a point of ``0, 0`` ends them.
WALK_POINTS = 4
WORD = 2
#: The Yoshi colors a level can give: the eight Yoshi palettes, by name
#: (``docs/yi/world-map.md`` §5).
YOSHI_COLOR_NAMES = (
    "Green",
    "Pink",
    "Yellow",
    "Light Blue",
    "Purple",
    "Brown",
    "Red",
    "Dark Blue",
)
YOSHI_COLOR_COUNT = len(YOSHI_COLOR_NAMES)
#: The path Yoshi's palettes: ``DATA_map_active_yoshi_color_ptr``'s entries,
#: the palette catalogue's world map Yoshi family.
PATH_YOSHI_COLOR_COUNT = 10
#: The tile word of each look a stage's standing Yoshi can wear, by look: a
#: look is numbered by the path Yoshi color it pairs with in the stock game
#: (``docs/yi/world-map.md`` §5).
STANDING_YOSHI_WORDS = (0x3960, 0x3966, 0x3D60, 0x3D66, 0x3F60, 0x3F66, 0x3B66, 0x3B60)
STANDING_YOSHI_LOOKS = len(STANDING_YOSHI_WORDS)
#: The world, from 0, whose standing Yoshis have a table of their own; the
#: others share one, a word a place.
OWN_STANDING_WORLD = 5
#: The places with a level panel picture's palette word to edit: the
#: stages, the Extra and the bonus; places 10 and 11 are the Score box's.
ICON_PLACES = EXTRA_PLACE + 2
#: The rows an icon palette can be set to: ``CODE_17B706`` makes an OBJ
#: palette of the row less 3, so a lower one corrupts that sprite.
ICON_ROWS = range(3, BACKGROUND_ROWS)

#: The rows of the map picture the screen's map band shows, top and past the
#: bottom (``docs/yi/world-map.md`` §1).
BAND_TOP = 109
BAND_END = 225
BAND_HEIGHT = BAND_END - BAND_TOP
#: A walk point is in the walking Yoshi's own position: the dot less this.
WALK_OFFSET = (8, 4)
#: A stage's Yoshi body round its dot: left, top, right and bottom past it.
BODY = (-8, 4, 8, 20)
#: The dot x the camera never settles on while odd: the H of
#: ``x - 8 - $74`` strictly between 0 and 256.
UNSETTLED = range(0x7D, 0x17C)

# The undo steps, each formatted with the slot's label.
ENTRANCE_STEP = "Change {}'s Entrance"
MIDWAY_STEP = "Change {}'s Checkpoint"
CLEAR_MIDWAY_STEP = "Clear {}'s Checkpoint"
YOSHI_COLOR_STEP = "Change {}'s Yoshi Color"
PATH_YOSHI_COLOR_STEP = "Change {}'s Path Yoshi Color"
STANDING_YOSHI_STEP = "Change {}'s Standing Yoshi"
ICON_PALETTE_STEP = "Change {}'s Icon Palette"
#: The step of a standing Yoshi Worlds 1-5 share, formatted with its stage
#: number (:func:`standing_yoshi_step`).
SHARED_STANDING_YOSHI_STEP = "Change Stage {}'s Standing Yoshi in Worlds 1-5"
DOT_STEP = "Move {}'s Map Position"
WALK_STEP = "Move {}'s Walk Point"
ADD_WALK_STEP = "Add {}'s Walk Point"
REMOVE_WALK_STEP = "Remove {}'s Walk Point"
REVERT_STEP = "Revert {}"
REVERT_ALL_STEP = "Revert World Map"


class Part(enum.Enum):
    """What a slot holds in the tables."""

    ENTRANCE = "entrance"
    MIDWAY = "checkpoints"
    YOSHI_COLOR = "Yoshi color"
    PATH_YOSHI_COLOR = "path Yoshi color"
    STANDING_YOSHI = "standing Yoshi"
    ICON_PALETTE = "icon palette"
    DOT = "map position"
    WALK = "walk points"


@dataclass(frozen=True)
class Entrance:
    """A ``DATA_map_level_entrances`` record."""

    #: The level-data ID played.
    plays: int
    #: Where Yoshi enters, in cells.
    x: int
    y: int
    #: The slot a clear advances the map to.
    unlocks: int


@dataclass(frozen=True)
class Midway:
    """A ``DATA_map_level_midway_entrances`` record: a level re-entered at a
    middle ring."""

    plays: int
    x: int
    y: int
    #: The state Yoshi arrives in.
    state: int

    @property
    def used(self) -> bool:
        """An all-zero record is an unused page."""
        return any(astuple(self))


#: A midway record with nothing in it.
CLEARED = Midway(0, 0, 0, 0)


@dataclass(frozen=True)
class WorldMap:
    """Every table's bytes as the source emits them, read slot by slot."""

    entrance_indexes: bytes
    entrances: bytes
    midway_indexes: bytes
    midways: bytes
    yoshi_colors: bytes
    path_yoshi_colors: bytes
    dots_x: bytes
    dots_y: bytes
    walk_x: bytes
    walk_y: bytes
    standing_yoshis: bytes
    standing_yoshis_world6: bytes
    icon_palettes: bytes

    def entrance_offset(self, slot: int) -> int | None:
        """The byte offset of ``slot``'s entrance record; ``None`` for no
        record."""
        return entrance_offset(self.entrance_indexes, _checked(slot))

    def entrance(self, slot: int) -> Entrance | None:
        at = self.entrance_offset(slot)
        if at is None:
            return None
        return Entrance(*self.entrances[at : at + ENTRANCE_LENGTH])

    def midway_offsets(self, slot: int) -> tuple[int, ...]:
        """The byte offsets of ``slot``'s midway records, a page each
        (:func:`stages.midway_offsets`)."""
        return midway_offsets(self.midway_indexes, len(self.midways), _checked(slot))

    def midways_of(self, slot: int) -> tuple[Midway, ...]:
        return tuple(
            Midway(*self.midways[at : at + MIDWAY_LENGTH])
            for at in self.midway_offsets(slot)
        )

    def yoshi_color(self, slot: int) -> int | None:
        """Yoshi's color in ``slot``'s level; ``None`` past the table."""
        return _byte(self.yoshi_colors, _checked(slot))

    def path_yoshi_color(self, slot: int) -> int | None:
        """The path Yoshi's palette on ``slot``; ``None`` past the table."""
        return _byte(self.path_yoshi_colors, _checked(slot))

    def standing_yoshi(self, slot: int) -> int | None:
        """The look of ``slot``'s standing Yoshi, one of
        :data:`STANDING_YOSHI_WORDS`; ``None`` for a place that is not a
        stage. A word that is none of the looks raises, naming the slot."""
        at = standing_at(slot)
        if at is None:
            return None
        word = int.from_bytes(_bytes(self, *at, WORD), "little")
        if word not in STANDING_YOSHI_WORDS:
            raise ValueError(
                f"{slot_label(slot)}'s standing Yoshi ${word:04X} is none of the "
                f"{STANDING_YOSHI_LOOKS} looks"
            )
        return STANDING_YOSHI_WORDS.index(word)

    def icon_palette(self, slot: int) -> int | None:
        """The BG palette row ``slot``'s level panel picture is drawn in once
        cleared, 0 to 7; ``None`` for the Score box's places and past the
        table."""
        at = icon_palette_at(slot)
        if at is None or at + WORD > len(self.icon_palettes):
            return None
        return palette_row(int.from_bytes(self.icon_palettes[at : at + WORD], "little"))

    def dot(self, slot: int) -> tuple[int, int] | None:
        """Where ``slot``'s Yoshi stands on the map; ``None`` for a place
        that is not a stage."""
        index = _map_index(slot)
        if index is None:
            return None
        return raster.words(self.dots_x)[index], raster.words(self.dots_y)[index]

    def walk(self, slot: int) -> tuple[tuple[int, int], ...] | None:
        """The :data:`WALK_POINTS` points Yoshi walks through after
        ``slot``'s clear, the unused ones ``0, 0``; ``None`` for a place
        that is not a stage."""
        index = _map_index(slot)
        if index is None:
            return None
        first = index * WALK_POINTS
        xs = raster.words(self.walk_x)[first : first + WALK_POINTS]
        ys = raster.words(self.walk_y)[first : first + WALK_POINTS]
        return tuple(zip(xs, ys, strict=True))

    def with_point(self, slot: int, point: int | None, x: int, y: int) -> WorldMap:
        """This map with ``slot``'s dot, or its walk point ``point``, at
        ``x``, ``y``: what a drag shows before it is made."""
        index = _map_index(slot)
        if index is None:
            raise ValueError(f"{slot_label(slot)} has no map position")
        if point is None:
            at, xs, ys = index * WORD, "dots_x", "dots_y"
        else:
            at, xs, ys = (index * WALK_POINTS + point) * WORD, "walk_x", "walk_y"
        return replace(
            self,
            **{
                xs: _put(getattr(self, xs), at, x),
                ys: _put(getattr(self, ys), at, y),
            },
        )

    def walk_used(self, slot: int) -> int:
        """How many of ``slot``'s walk points are walked: each up to the
        first ``0, 0``. 0 for a place that is not a stage, and for a row
        whose first point is ``0, 0``: an 8th stage's, which a clear never
        walks (``docs/yi/world-map.md`` §2)."""
        points = self.walk(slot)
        if points is None or points[0] == (0, 0):
            return 0
        used = 1
        while used < WALK_POINTS and points[used] != (0, 0):
            used += 1
        return used


def _checked(slot: int) -> int:
    if not 0 <= slot < SLOTS:
        raise ValueError(f"no world-map slot {slot}")
    return slot


def _put(data: bytes, at: int, word: int) -> bytes:
    return data[:at] + word.to_bytes(WORD, "little") + data[at + WORD :]


def _byte(data: bytes, index: int) -> int | None:
    return data[index] if index < len(data) else None


def _map_index(slot: int) -> int | None:
    """``slot``'s index into the map position and walk tables, a world's
    stages after another's; ``None`` for a place that is not a stage."""
    world, place = divmod(_checked(slot), SLOTS_PER_WORLD)
    return world * MAP_PLACES + place if place < MAP_PLACES else None


def icon_palette_at(slot: int) -> int | None:
    """The byte offset of ``slot``'s level panel picture's palette word;
    ``None`` for the Score box's places."""
    place = _checked(slot) % SLOTS_PER_WORLD
    return slot * WORD if place < ICON_PLACES else None


def standing_at(slot: int) -> tuple[SourceTable, int] | None:
    """The table and byte offset of ``slot``'s standing Yoshi's word: its
    place's in World 6's own table, else in the table Worlds 1-5 share;
    ``None`` for a place that is not a stage."""
    world, place = divmod(_checked(slot), SLOTS_PER_WORLD)
    if place >= MAP_PLACES:
        return None
    table = STANDING_YOSHIS_WORLD6 if world == OWN_STANDING_WORLD else STANDING_YOSHIS
    return table, place * WORD


def shares_standing_yoshi(slot: int) -> bool:
    """Whether ``slot``'s standing Yoshi is a word Worlds 1-5 share: setting
    it sets that stage's in each of them."""
    at = standing_at(slot)
    return at is not None and at[0] == STANDING_YOSHIS


def standing_yoshi_step(slot: int) -> str:
    """The undo step of setting ``slot``'s standing Yoshi, formatted with the
    slot's label as the other steps are: a shared one names its stage in
    Worlds 1-5."""
    if shares_standing_yoshi(slot):
        place = slot % SLOTS_PER_WORLD + 1
        return SHARED_STANDING_YOSHI_STEP.format(place)
    return STANDING_YOSHI_STEP


def defines(read: Read) -> dict[str, int]:
    """The level IDs' defines, as ``read`` gives their file."""
    return asm_data.defines(read(LEVEL_IDS).decode("utf-8"), LEVEL_IDS.as_posix())


def read(read_file: Read) -> WorldMap:
    """Every table, its file as ``read_file`` gives it."""
    known = defines(read_file)
    texts = {path: read_file(path).decode("utf-8") for path in DOCUMENTS}
    return WorldMap(
        **{
            field: table.run(texts[table.path], known).data
            for field, table in TABLES.items()
        }
    )


def added_played(found: WorldMap) -> set[int]:
    """The levels Additional level IDs adds that a slot's entrance or midway
    entrance plays, which a build without it does not have."""
    plays = set()
    for slot in range(SLOTS):
        entrance = found.entrance(slot)
        plays |= {one.plays for one in found.midways_of(slot)}
        if entrance is not None:
            plays.add(entrance.plays)
    return plays & set(ADDED_LEVELS)


# -- edits ---------------------------------------------------------------------

#: Bytes written over a table from an offset.
type Write = tuple[SourceTable, int, bytes]


def written(read_file: Read, writes: Iterable[Write]) -> Texts:
    """The files ``writes`` change, as their texts with each table's bytes
    from each offset made those given: every value they reach rewritten in
    place, a ``dw`` from the bytes around it."""
    known = defines(read_file)
    texts: Texts = {}
    for table, at, data in writes:
        path = table.path
        text = texts[path] if path in texts else read_file(path).decode("utf-8")
        run = table.run(text, known)
        if at + len(data) > len(run.data):
            raise ValueError(
                f"{table.start} has no bytes {at:#x} to {at + len(data):#x}"
            )
        patched = bytearray(run.data)
        patched[at : at + len(data)] = data
        numbers = {
            value.offset: int.from_bytes(
                patched[value.offset : value.offset + value.width], "little"
            )
            for value in run.values
            if value.offset < at + len(data) and at < value.offset + value.width
        }
        texts[path] = asm_data.rewritten(
            text, table.start, table.run_end, numbers, path.as_posix(), known
        )
    return texts


def _fits(name: str, value: int, limit: int) -> None:
    if not 0 <= value < limit:
        raise ValueError(f"{name} {value:#x} is not 0 to {limit - 1:#x}")


def _record(record: Entrance | Midway) -> bytes:
    """An entrance or midway record as its four bytes."""
    for field in fields(record):
        _fits(field.name, getattr(record, field.name), 0x100)
    return bytes(astuple(record))


def set_entrance(read_file: Read, slot: int, entrance: Entrance) -> Texts:
    """``slot``'s entrance record made ``entrance``."""
    at = read(read_file).entrance_offset(slot)
    if at is None:
        raise ValueError(f"{slot_label(slot)} has no entrance record")
    return written(read_file, [(ENTRANCES, at, _record(entrance))])


def set_midway(read_file: Read, slot: int, page: int, midway: Midway) -> Texts:
    """``slot``'s midway record of ``page`` made ``midway``."""
    pages = read(read_file).midway_offsets(slot)
    if not 0 <= page < len(pages):
        raise ValueError(f"{slot_label(slot)} has no checkpoint page {page}")
    return written(read_file, [(MIDWAYS, pages[page], _record(midway))])


def clear_midway(read_file: Read, slot: int, page: int) -> Texts:
    """``slot``'s midway record of ``page`` made all zero: an unused page."""
    return set_midway(read_file, slot, page, CLEARED)


def set_yoshi_color(read_file: Read, slot: int, color: int) -> Texts:
    _fits("Yoshi color", color, YOSHI_COLOR_COUNT)
    if read(read_file).yoshi_color(slot) is None:
        raise ValueError(f"{slot_label(slot)} has no Yoshi color")
    return written(read_file, [(YOSHI_COLORS, slot, bytes([color]))])


def set_path_yoshi_color(read_file: Read, slot: int, color: int) -> Texts:
    _fits("path Yoshi color", color, PATH_YOSHI_COLOR_COUNT)
    if read(read_file).path_yoshi_color(slot) is None:
        raise ValueError(f"{slot_label(slot)} has no path Yoshi color")
    return written(read_file, [(PATH_YOSHI_COLORS, slot, bytes([color]))])


def set_standing_yoshi(read_file: Read, slot: int, look: int) -> Texts:
    """``slot``'s standing Yoshi made ``look``: in Worlds 1-5, its stage's
    word they share."""
    _fits("standing Yoshi look", look, STANDING_YOSHI_LOOKS)
    at = standing_at(slot)
    if at is None:
        raise ValueError(f"{slot_label(slot)} has no standing Yoshi")
    table, offset = at
    word = STANDING_YOSHI_WORDS[look].to_bytes(WORD, "little")
    return written(read_file, [(table, offset, word)])


def set_icon_palette(read_file: Read, slot: int, row: int) -> Texts:
    """``slot``'s level panel picture drawn in BG palette row ``row`` once
    cleared: its word's palette field alone."""
    if row not in ICON_ROWS:
        raise ValueError(
            f"icon palette row {row} is not {ICON_ROWS[0]} to {ICON_ROWS[-1]}"
        )
    found = read(read_file)
    if found.icon_palette(slot) is None:
        raise ValueError(f"{slot_label(slot)} has no icon palette")
    at = icon_palette_at(slot)
    word = int.from_bytes(found.icon_palettes[at : at + WORD], "little")
    data = with_palette_row(word, row).to_bytes(WORD, "little")
    return written(read_file, [(LEVEL_ICON_PALETTES, at, data)])


def _point(x: int, y: int) -> tuple[bytes, bytes]:
    _fits("x", x, 0x10000)
    _fits("y", y, 0x10000)
    return x.to_bytes(WORD, "little"), y.to_bytes(WORD, "little")


def _stage_index(slot: int) -> int:
    index = _map_index(slot)
    if index is None:
        raise ValueError(f"{slot_label(slot)} has no map position")
    return index


def move_dot(read_file: Read, slot: int, x: int, y: int) -> Texts:
    """Where ``slot``'s Yoshi stands on the map made ``x``, ``y``."""
    at = _stage_index(slot) * WORD
    left, top = _point(x, y)
    return written(read_file, [(DOTS_X, at, left), (DOTS_Y, at, top)])


def move_walk_point(read_file: Read, slot: int, point: int, x: int, y: int) -> Texts:
    """``slot``'s walk point ``point``, a used one, made ``x``, ``y``, which
    may not be ``0, 0``: that would end the walk before it."""
    used = read(read_file).walk_used(slot)
    _fits("walk point", point, WALK_POINTS)
    if point >= used:
        raise ValueError(f"{slot_label(slot)}'s walk point {point + 1} is not used")
    if (x, y) == (0, 0):
        raise ValueError(
            f"{slot_label(slot)}'s walk point {point + 1} cannot be at 0, 0: "
            "that ends the walk"
        )
    return _walk_point(read_file, slot, point, x, y)


def _walk_point(read_file: Read, slot: int, point: int, x: int, y: int) -> Texts:
    at = (_stage_index(slot) * WALK_POINTS + point) * WORD
    left, top = _point(x, y)
    return written(read_file, [(WALK_X, at, left), (WALK_Y, at, top)])


def add_walk_point(read_file: Read, slot: int) -> Texts:
    """A walk point after ``slot``'s last used one, where that one is; the
    first where the stage's Yoshi walks from."""
    found = read(read_file)
    used = found.walk_used(_checked(slot))
    _stage_index(slot)
    if used == WALK_POINTS:
        raise ValueError(f"{slot_label(slot)} walks through all {WALK_POINTS} points")
    if used:
        x, y = found.walk(slot)[used - 1]
    else:
        dot_x, dot_y = found.dot(slot)
        x, y = dot_x - WALK_OFFSET[0], dot_y - WALK_OFFSET[1]
    return _walk_point(read_file, slot, used, x, y)


def remove_walk_point(read_file: Read, slot: int) -> Texts:
    """``slot``'s last used walk point made ``0, 0``; the first is always
    walked to and stays."""
    used = read(read_file).walk_used(_checked(slot))
    _stage_index(slot)
    if not used:
        raise ValueError(f"{slot_label(slot)} has no walk point")
    if used == 1:
        raise ValueError(f"{slot_label(slot)}'s first walk point is always walked to")
    return _walk_point(read_file, slot, used - 1, 0, 0)


def settled_x(x: int) -> int:
    """A dot x the camera settles on: an odd one in :data:`UNSETTLED` made
    even."""
    return x & ~1 if x in UNSETTLED else x


# -- where the tables' points are on the map band ------------------------------


def band_pixel(x: int, y: int, walk: bool = False) -> tuple[int, int]:
    """A dot, or with ``walk`` a walk point, as a pixel of the band
    :func:`map_picture` draws."""
    if walk:
        x, y = x + WALK_OFFSET[0], y + WALK_OFFSET[1]
    return x, y - BAND_TOP


def table_point(x: int, y: int, walk: bool = False) -> tuple[int, int]:
    """A pixel of the band as a dot, or with ``walk`` a walk point:
    :func:`band_pixel`'s inverse."""
    y += BAND_TOP
    if walk:
        x, y = x - WALK_OFFSET[0], y - WALK_OFFSET[1]
    return x, y


# -- what a project has edited -------------------------------------------------


def spans(
    found: WorldMap, slot: int
) -> dict[Part, tuple[tuple[SourceTable, int, int], ...]]:
    """The bytes of the tables ``slot`` holds, by part: each table, offset
    and length."""
    held: dict[Part, tuple[tuple[SourceTable, int, int], ...]] = {}
    at = found.entrance_offset(slot)
    if at is not None:
        held[Part.ENTRANCE] = ((ENTRANCES, at, ENTRANCE_LENGTH),)
    pages = found.midway_offsets(slot)
    if pages:
        held[Part.MIDWAY] = tuple((MIDWAYS, page, MIDWAY_LENGTH) for page in pages)
    if found.yoshi_color(slot) is not None:
        held[Part.YOSHI_COLOR] = ((YOSHI_COLORS, slot, 1),)
    if found.path_yoshi_color(slot) is not None:
        held[Part.PATH_YOSHI_COLOR] = ((PATH_YOSHI_COLORS, slot, 1),)
    index = _map_index(slot)
    if index is not None:
        held[Part.DOT] = ((DOTS_X, index * WORD, WORD), (DOTS_Y, index * WORD, WORD))
        walk = WALK_POINTS * WORD
        held[Part.WALK] = ((WALK_X, index * walk, walk), (WALK_Y, index * walk, walk))
        table, offset = standing_at(slot)
        held[Part.STANDING_YOSHI] = ((table, offset, WORD),)
    if found.icon_palette(slot) is not None:
        held[Part.ICON_PALETTE] = ((LEVEL_ICON_PALETTES, icon_palette_at(slot), WORD),)
    return held


def _bytes(found: WorldMap, table: SourceTable, at: int, length: int) -> bytes:
    field = next(name for name, one in TABLES.items() if one == table)
    return getattr(found, field)[at : at + length]


def held(found: WorldMap, slot: int) -> dict[Part, bytes]:
    """The bytes ``slot`` holds of each part, its spans' one after another."""
    return {
        part: b"".join(_bytes(found, *span) for span in where)
        for part, where in spans(found, slot).items()
    }


def changed(have: WorldMap, stock: WorldMap) -> dict[int, frozenset[Part]]:
    """Each slot whose bytes ``have`` changes from ``stock``, with the parts
    changed, each slot's records found by each map's own index tables."""
    found = {}
    for slot in range(SLOTS):
        mine, theirs = held(have, slot), held(stock, slot)
        parts = frozenset(
            part for part in {*mine, *theirs} if mine.get(part) != theirs.get(part)
        )
        if parts:
            found[slot] = parts
    return found


def differences(workspace: Workspace) -> dict[int, frozenset[Part]]:
    """What ``workspace``'s project, as Save would leave it, has edited of
    the stock tables, by slot."""
    return changed(read(workspace.read_file), read(workspace.project.stock))


def reverted(read_file: Read, stock: Read, slots: Iterable[int]) -> Texts:
    """Every table's bytes of each of ``slots`` made the stock files', each
    slot's records found by each file's own index tables."""
    have, was = read(read_file), read(stock)
    writes: list[Write] = []
    for slot in slots:
        theirs = spans(was, slot)
        for part, where in spans(have, slot).items():
            sizes = [length for _, _, length in where]
            if sizes != [length for _, _, length in theirs.get(part, ())]:
                raise ValueError(
                    f"{slot_label(slot)}'s {part.value} no longer match the "
                    f"original game's layout, so they cannot be reverted"
                )
            writes += [
                (table, at, _bytes(was, *stock_span))
                for (table, at, _), stock_span in zip(where, theirs[part], strict=True)
            ]
    return written(read_file, writes)


def edit(workspace: Workspace, changes: Mapping[Path, str], label: str) -> None:
    """Stage ``changes`` in ``workspace`` as one undo step called ``label``;
    none when no file reads otherwise."""
    before = {path: workspace.read_file(path) for path in changes}
    for path, text in changes.items():
        workspace.put(path, text.encode("utf-8"))
    record_files(workspace, before, label)


# -- the picture ---------------------------------------------------------------


def map_scene(known: Sources, world: int) -> Scene:
    """The load of world ``world``'s map, 1 to 6."""
    for file in known.files:
        for scene in file.scenes:
            if scene.group is Group.WORLD_MAP and scene.variant == str(world):
                return scene
    raise ValueError(f"no file is placed on World {world}'s map")


#: The layers a world map's screen draws: BG3 is the parchment behind.
MAP_LAYERS = (1, 2, 3)


def map_slots(known: Sources, world: int) -> dict[int, Slot]:
    """The file world ``world``'s map shows on each of :data:`MAP_LAYERS`,
    by layer: what :func:`map_picture` draws and the Tilemap Editor opens
    on."""
    scene = map_scene(known, world)
    slots: dict[int, Slot] = {}
    for file in known.files:
        if scene not in file.scenes:
            continue
        shown = placement(file, scene, known)
        if isinstance(shown, Shown) and shown.layer in MAP_LAYERS:
            slots[shown.layer] = Slot(file, shown)
    if set(slots) != set(MAP_LAYERS):
        raise ValueError(f"{scene.screen} places no BG1, BG2 and BG3 file")
    return slots


@dataclass(frozen=True)
class MapLayers:
    """A world's map as its screen loads it: the screen's CGRAM, VRAM as
    its load leaves it, which holds the sprites' characters too, and BG1,
    BG2 and BG3 over them, by number."""

    screen: str
    cgram: bytes
    vram: bytes
    drawn: dict[int, Layer]

    @property
    def backdrop(self) -> bytes:
        return colors(self.cgram[:WORD])[0]


def map_layers(reads: Reads, known: Sources, world: int, blob: bytes) -> MapLayers:
    """World ``world``'s map layers under its own colors (``blob``, the
    palette blob), the graphics and the tilemaps as ``reads`` has them: a
    workspace's view for its staged edits,
    :func:`~shiny_egg.workspace.saved` for the disk."""
    scene = map_scene(known, world)
    slots = map_slots(known, world)
    own = scene_colors(scene, known, blob)
    if own is None:
        raise ValueError(f"{scene.screen}'s colors are not read")
    images = {
        number: vram(reads, known, slot.file, slot.shown)
        for number, slot in slots.items()
    }
    drawn = {
        number: shown_layer(images[number], own.cgram, slot.shown)
        for number, slot in slots.items()
    }
    width, height = drawn[1].size
    if any(layer.size != (width, height) for layer in drawn.values()):
        raise ValueError(f"{scene.screen}'s layers differ in size")
    return MapLayers(scene.screen, own.cgram, images[1], drawn)


def band(whole: Raster) -> Raster:
    """The rows of a 512 by 256 map picture the screen's band shows."""
    stride = whole.stride
    return Raster(
        whole.width,
        BAND_HEIGHT,
        whole.pixels[BAND_TOP * stride : BAND_END * stride],
    )


def map_picture(reads: Reads, known: Sources, world: int, blob: bytes) -> Raster:
    """World ``world``'s map band, 512 by :data:`BAND_HEIGHT`, as the screen
    below its level panel shows it under its own colors, with no sprites
    (:func:`map_layers`): the backdrop, BG3's parchment, then BG2's and
    BG1's files, each priority's words over the other's."""
    layers = map_layers(reads, known, world, blob)
    # Mode 1, BG3 not raised: BG3 whole, BG2's low words, BG1's, then BG2's
    # high, BG1's (docs/yi/world-map.md §6).
    return band(
        layered(
            layers.backdrop,
            {number: layer.render for number, layer in layers.drawn.items()},
        )
    )
