"""What each Layer 1 cell is to the player, from a :class:`LevelSnapshot` to
a :class:`Raster` laid over the level: solid, semi-solid, slope, passage,
exit, collectible, and the outlines of what a cell does, liquids among them.

Collision is the Map16 page's, the high byte of a cell word, through the
game's own tables, which the worker captures beside the snapshot by label;
``docs/yi/superfx.md`` §3.3.2 is the format. Each page's 16×16 cell is made
once (a pipe-mouth page's once per word, since its entry bits are per tile)
and placed by slice assignment, as :class:`~shiny_egg.level.Layer1` composes
rows. ``docs/editor/canvas.md`` has the overlay.

The overlay is faithful: a slope shows what its panel says and nothing is
filled under it, and a page's switch-dependent solidity (the ! switch's
blocks, Super Baby Mario's) is drawn as the table stamps it, switch off.
"""

from __future__ import annotations

import struct
from enum import Enum

from shiny_egg.level import CELL_SIDE, HEIGHT, WIDTH, cell_row
from shiny_egg.level_snapshot import CELLS_TALL, CELLS_WIDE, LevelSnapshot
from shiny_egg.raster import BYTES_PER_PIXEL, Raster, faded

# -- DATA_bg_type_table: three bytes a Map16 page ------------------------------

ENTRY = 3
#: Byte 0: the shape and surface flags.
MD = 0x01  # partial-solid: solid from above (head and foot probes)
AL = 0x02  # solid on every side
SK = 0x04  # slope: byte 2 names its panel
WT = 0x08  # liquid, not solid
MG = 0x10  # with WT: lava rather than water
TN = 0x20  # inside a cross-section: not solid
#: Byte 1: the door bits, then the secondary tag in bits 3-7.
DR = 0x01  # door
BD = 0x02  # bonus door
TAG_SHIFT = 3
#: The secondary tags the editor tells apart, the overlay and the sprites'
#: neighbours, by what the game does with them (``docs/yi/superfx.md``
#: §3.3.2 has all 28).
LAVA = 0x05  # every probe: the lava death
COIN = 0x06
HURT = 0x0A  # every probe: hurt
FALLING_ROCK = 0x0E  # stood on: a falling rock platform
SWITCH_BLOCK = 0x0F  # solid while the ! switch runs
SUPER_BABY_MARIO_BLOCK = 0x10  # solid while Baby Mario is Super
DONUT_LIFT = 0x11  # stood on: a donut lift
PIPE = 0x14
SWITCH_COIN = 0x16  # a coin while the ! switch runs
ICE = 0x17  # a sprite starting in it is centred in the block
UNSTABLE_SNOW = 0x18  # stood on: an unstable snow platform
HURTS_FROM_ABOVE = 0x19  # the foot probes: hurt
ICICLE = 0x1A  # the head probes: hurt
SPIKES = 0x1B  # every probe: the spike death
#: The tags that hurt or kill the player on contact.
DAMAGE = frozenset((LAVA, HURT, HURTS_FROM_ABOVE, ICICLE, SPIKES))
#: The tags that become a falling platform when stood on.
FALLING_FLOOR = frozenset((FALLING_ROCK, DONUT_LIFT, UNSTABLE_SNOW))
#: The tags the collision decoder makes solid while a flag is set.
SWITCHED = frozenset((SWITCH_BLOCK, SUPER_BABY_MARIO_BLOCK))

# -- DATA_slope_panels_table: 128 bytes a slope, 8 a column --------------------

PANEL = 128
COLUMN = 8
#: The surface byte of a column, signed pixel rows from the cell's top: the
#: foot probes' pair (bytes 2 and 3) for a slope stood on, solid below; the
#: head probes' (bytes 0 and 1) for an MD slope, a ceiling, solid above.
#: ``CODE_0AD1C7`` takes MD and SK for the head and SK alone for the foot.
GROUND_SURFACE = 3
CEILING_SURFACE = 1

#: The bits of a ``DATA_0AEBBC`` byte that let the player in, one a
#: direction pressed.
ENTRY_BITS = 0x0F


def _color(red: int, green: int, blue: int, alpha: int) -> bytes:
    """One pixel, premultiplied as the canvas paints it."""
    return faded(bytes((red, green, blue, 0xFF)), alpha)


#: The fills: what the player can do with the cell.
SOLID = _color(0xE6, 0x3A, 0x3A, 0xD8)
SEMI_SOLID = _color(0xF0, 0x66, 0x2A, 0xD8)
PASSAGE = _color(0x3C, 0x9C, 0xE8, 0x70)
EXIT = _color(0x35, 0xC8, 0x55, 0xB0)
COLLECTIBLE = _color(0xEE, 0xCC, 0x2A, 0xB0)
#: The dotted outlines over the fill: what the cell does. Water and lava are
#: not solid, so an outline with no fill: lava the damage one, as it kills a
#: sprite in it and, through its lava tag, the player.
PIPE_OUTLINE = _color(0x3D, 0xE8, 0xE8, 0xF0)
DOOR_OUTLINE = _color(0xE0, 0x52, 0xD6, 0xF0)
BONUS_DOOR_OUTLINE = _color(0xF2, 0x9A, 0x28, 0xF0)
FALLING_FLOOR_OUTLINE = _color(0xF2, 0xF2, 0xF2, 0xF0)
SWITCH_BLOCK_OUTLINE = _color(0x4D, 0x9A, 0xFF, 0xF0)
DAMAGE_OUTLINE = _color(0xFF, 0x46, 0x7A, 0xF0)
LIQUID_OUTLINE = _color(0xA8, 0x6C, 0xF0, 0xF0)

_CLEAR = bytes(BYTES_PER_PIXEL)
_EMPTY = (bytes(CELL_SIDE * BYTES_PER_PIXEL),) * CELL_SIDE


class Fill(Enum):
    """What fills a cell: what the player can do with it, the overlay's
    flat fill by precedence. A slope's fill is the rows its panel makes
    solid."""

    EXIT = "Exit"
    COIN = "Coin"
    SLOPE = "Slope"
    SOLID = "Solid"
    SEMI_SOLID = "Solid from above"
    PASSAGE = "Inside a cross-section"


class Group(Enum):
    """The behaviour group a cell's dotted outline names."""

    PIPE = "Pipe mouth"
    BONUS_DOOR = "Bonus door"
    DOOR = "Door"
    FALLING_FLOOR = "Falling floor"
    SWITCH_BLOCK = "Switch block"
    DAMAGE = "Damage"
    LIQUID = "Water"


def cell_fill(entry: bytes, entry_bits: int = 0) -> Fill | None:
    """What fills a cell of page ``entry``, or ``None``: an exit over
    everything, a coin, then the shape. A pipe mouth's ``entry_bits`` are
    its tile's ``DATA_0AEBBC`` byte."""
    shape, doors = entry[0], entry[1]
    tag = doors >> TAG_SHIFT
    if doors & (DR | BD) or (tag == PIPE and entry_bits & ENTRY_BITS):
        return Fill.EXIT
    if tag in (COIN, SWITCH_COIN):
        return Fill.COIN
    if shape & SK:
        return Fill.SLOPE
    if shape & AL:
        return Fill.SOLID
    if shape & MD:
        return Fill.SEMI_SOLID
    if shape & TN:
        return Fill.PASSAGE
    return None


def cell_group(entry: bytes) -> Group | None:
    """The behaviour group of a cell of page ``entry``, or ``None``."""
    shape, doors = entry[0], entry[1]
    tag = doors >> TAG_SHIFT
    if tag == PIPE:
        return Group.PIPE
    if doors & BD:
        return Group.BONUS_DOOR
    if doors & DR:
        return Group.DOOR
    if tag in FALLING_FLOOR:
        return Group.FALLING_FLOOR
    if tag in SWITCHED:
        return Group.SWITCH_BLOCK
    if tag in DAMAGE or shape & MG:
        return Group.DAMAGE
    if shape & WT:
        return Group.LIQUID
    return None


#: Each flat fill's pixel; a slope's is drawn row by row.
_FILLS = {
    Fill.EXIT: EXIT,
    Fill.COIN: COLLECTIBLE,
    Fill.SOLID: SOLID,
    Fill.SEMI_SOLID: SEMI_SOLID,
    Fill.PASSAGE: PASSAGE,
}
_OUTLINES = {
    Group.PIPE: PIPE_OUTLINE,
    Group.BONUS_DOOR: BONUS_DOOR_OUTLINE,
    Group.DOOR: DOOR_OUTLINE,
    Group.FALLING_FLOOR: FALLING_FLOOR_OUTLINE,
    Group.SWITCH_BLOCK: SWITCH_BLOCK_OUTLINE,
    Group.DAMAGE: DAMAGE_OUTLINE,
    Group.LIQUID: LIQUID_OUTLINE,
}


def slope_rows(entry: bytes, panels: bytes) -> tuple[range, ...]:
    """The solid rows of each of a slope cell's sixteen columns, from its
    panel's surface bytes, the rows the player's probes hit
    (``CODE_0AD217``): below the surface for a slope stood on, at or above
    it for a ceiling. A surface off the cell leaves its column all solid or
    all clear."""
    index = entry[2]
    at = index * PANEL
    if at + PANEL - COLUMN + GROUND_SURFACE >= len(panels):
        raise ValueError(f"slope ${index:02X} is past the slope panels")
    ceiling = bool(entry[0] & MD)
    surface = CEILING_SURFACE if ceiling else GROUND_SURFACE
    columns = []
    for x in range(CELL_SIDE):
        (y,) = struct.unpack_from("<b", panels, at + x * COLUMN + surface)
        if ceiling:
            columns.append(range(min(y + 1, CELL_SIDE)) if y >= 0 else range(0))
        else:
            columns.append(range(max(y + 1, 0), CELL_SIDE))
    return tuple(columns)


def collision_cell(entry: bytes, panels: bytes, entry_bits: int = 0) -> list[bytes]:
    """A cell's sixteen rows of pixels for its page's ``entry``; a pipe
    mouth's ``entry_bits`` are its tile's ``DATA_0AEBBC`` byte."""
    pixels = [[_CLEAR] * CELL_SIDE for _ in range(CELL_SIDE)]
    fill = cell_fill(entry, entry_bits)
    if fill is Fill.SLOPE:
        for x, rows in enumerate(slope_rows(entry, panels)):
            for y in rows:
                pixels[y][x] = SOLID
    elif fill is not None:
        for row in pixels:
            row[:] = [_FILLS[fill]] * CELL_SIDE
    group = cell_group(entry)
    if group is not None:
        outline = _OUTLINES[group]
        last = CELL_SIDE - 1
        # Two on, two off.
        for i in (i for i in range(CELL_SIDE) if i & 3 < 2):
            pixels[0][i] = pixels[last][i] = outline
            pixels[i][0] = pixels[i][last] = outline
    return [b"".join(row) for row in pixels]


class Collision:
    """One snapshot's collision overlay. Each page's cell, and each pipe
    mouth's, is made once, on first use."""

    def __init__(self, snapshot: LevelSnapshot) -> None:
        self._snapshot = snapshot
        self._cells: dict[int, tuple[bytes, ...]] = {}

    def render(self) -> Raster:
        """The whole level, as big as Layer 1. A cell with no collision is
        transparent."""
        raster = Raster.blank(WIDTH, HEIGHT)
        pixels = raster.pixels
        stride = raster.stride
        unpack = struct.Struct(f"<{CELLS_WIDE}H").unpack
        cells = self._cells
        span = CELLS_WIDE * CELL_SIDE * BYTES_PER_PIXEL
        for row in range(CELLS_TALL):
            words = unpack(cell_row(self._snapshot, row))
            strips = zip(
                *[cells.get(word) or self._cell(word) for word in words], strict=True
            )
            at = row * CELL_SIDE * stride
            for strip in strips:
                pixels[at : at + span] = b"".join(strip)
                at += stride
        return raster

    def _cell(self, word: int) -> tuple[bytes, ...]:
        """A cell word's sixteen rows: its page's, shared by every word of
        the page but a pipe mouth's."""
        snapshot = self._snapshot
        page = word >> 8
        entry = page_entry(snapshot, word)
        pipe = entry[1] >> TAG_SHIFT == PIPE
        key = word if pipe else page << 8
        rows = self._cells.get(key)
        if rows is None:
            bits = pipe_entry_bits(snapshot, word)
            made = collision_cell(entry, snapshot.slope_panels, bits)
            rows = _EMPTY if made == list(_EMPTY) else tuple(made)
            self._cells[key] = rows
        self._cells[word] = rows
        return rows


def page_entry(snapshot: LevelSnapshot, word: int) -> bytes:
    """The ``DATA_bg_type_table`` entry of cell word ``word``'s page."""
    page = word >> 8
    entry = snapshot.bg_types[page * ENTRY : page * ENTRY + ENTRY]
    if len(entry) != ENTRY:
        raise ValueError(
            f"cell word ${word:04X} names a page the collision table lacks"
        )
    return entry


def pipe_entry_bits(snapshot: LevelSnapshot, word: int) -> int:
    """Cell word ``word``'s ``DATA_0AEBBC`` byte where its page is a pipe
    mouth's, else 0: the directions the player enters it by."""
    if cell_tag(snapshot, word) != PIPE:
        return 0
    tile = word & 0xFF
    entries = snapshot.pipe_entries
    return entries[tile] if tile < len(entries) else 0


def cell_tag(snapshot: LevelSnapshot, word: int) -> int:
    """The secondary tag of cell word ``word``: its page's byte 1, bits 3-7,
    which a probe reads as ``R7 & $F800`` (``CODE_bg_unit_decode_attrs``)."""
    return page_entry(snapshot, word)[1] >> TAG_SHIFT


def collision_raster(snapshot: LevelSnapshot) -> Raster:
    """``snapshot``'s collision overlay, the whole level."""
    return Collision(snapshot).render()
