"""What is behind and around Layer 1: the backdrop, and the planes of Layers
2 and 3, from a :class:`LevelSnapshot` to :class:`Raster`\\ s.

Nothing here parses the cartridge: the registers, VRAM, CGRAM and the
gradient's streams are the machine's, as the game's load left them. Which
plane goes where is a model of the PPU's priorities and color math, not the
PPU, and the placement is a static view with no camera:
``docs/editor/rendering.md`` "Layers 2 and 3" is the design and its rules.
Qt-free.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from enum import Enum

from shiny_egg.level import HEIGHT
from shiny_egg.level_snapshot import LevelSnapshot
from shiny_egg.ppu import DEPTHS, MAIN, SUB, Registers
from shiny_egg.raster import Raster, channel, colors, lay_cells
from shiny_egg.tiles import (
    CHARACTER_SIDE,
    H_FLIP,
    PALETTE,
    PRIORITY,
    TILE_NUMBER,
    V_FLIP,
    VRAM_BYTES,
    Tiles,
)

#: The BG modes whose Layers 2 and 3 are drawn here.
_MODES = range(3)
#: A tilemap's screen of 32 by 32 words, in bytes.
_SCREEN_WORDS = 32
_SCREEN_BYTES = _SCREEN_WORDS * _SCREEN_WORDS * 2
#: COLDATA's plane bits: red, green, blue.
_PLANES = (0x20, 0x40, 0x80)
_INTENSITY = 0x1F
#: The gradient's ramp: the streams' last lines, 23 keyframe segments of 16,
#: after a flat run of the top keyframe.
RAMP_LINES = 368


class Place(Enum):
    """Where a plane is painted, from the back: :attr:`BACK` and :attr:`MID`
    under Layer 1, :attr:`OVERLAY` and :attr:`FRONT` over it."""

    BACK = "back"
    MID = "mid"
    OVERLAY = "overlay"
    FRONT = "front"


class Blend(Enum):
    """How a plane meets what is under it: painted over, or subtracted from
    it channel by channel, stopping at black, as the PPU's color math."""

    NORMAL = "normal"
    SUBTRACT = "subtract"


#: The planes under Layer 1 and over it, each back to front, by layer and
#: place. :data:`UNDER_SUBSCREEN_BG2` is the order under Layer 1 where BG2 is
#: on the subscreen only and BG3 on the main screen: the subscreen shows
#: only where the main screen is empty, so all of BG3 is over BG2.
UNDER = ((3, Place.BACK), (2, Place.BACK), (3, Place.MID))
UNDER_SUBSCREEN_BG2 = ((2, Place.BACK), (3, Place.BACK))
OVER = ((3, Place.OVERLAY), (2, Place.OVERLAY), (2, Place.FRONT), (3, Place.FRONT))


@dataclass(frozen=True)
class BackgroundLayer:
    #: 2 or 3.
    layer: int
    #: The layer's tilemap, the size of its tilemap; color 0 transparent.
    #: Drawn with its bottom on the level's, repeated across from the left
    #: and not up.
    raster: Raster
    place: Place
    blend: Blend = Blend.NORMAL


@dataclass(frozen=True)
class Background:
    #: One opaque pixel, or a column of :data:`shiny_egg.level.HEIGHT` rows:
    #: the color behind every layer, level row by level row.
    backdrop: bytes | Raster
    #: Painted before Layer 1, back to front.
    under: tuple[BackgroundLayer, ...]
    #: Painted after Layer 1, back to front.
    over: tuple[BackgroundLayer, ...]


def background(snapshot: LevelSnapshot) -> Background:
    """The backdrop, and the planes of Layers 2 and 3 in the order they are
    painted: BG3 back, BG2 back, BG3 mid, Layer 1, the overlays (BG3, then
    BG2), BG2 front, BG3 front; BG2 back before BG3 back where BG2 is on the
    subscreen only and BG3 on the main screen. A plane with nothing on it is
    left out, and so is Layer 3 where its tilemap is not one the level's load
    put in VRAM."""
    registers = Registers.decode(snapshot.registers)
    planes: dict[tuple[int, Place], BackgroundLayer] = {}
    for layer, depth in shown_layers(snapshot, registers):
        main = registers.enabled(layer, MAIN)
        sub = registers.enabled(layer, SUB)
        tiles = Layer.of(snapshot, registers, layer, depth)
        if sub and not main and registers.subtracts:
            made = [(None, Place.OVERLAY, Blend.SUBTRACT)]
        else:
            split = Place.FRONT if main else Place.MID if layer == 3 else None
            if split is None:
                made = [(None, Place.BACK, Blend.NORMAL)]
            else:
                made = [
                    (False, Place.BACK, Blend.NORMAL),
                    (True, split, Blend.NORMAL),
                ]
        for priority, place, blend in made:
            if tiles.draws(priority):
                planes[layer, place] = BackgroundLayer(
                    layer, tiles.render(priority), place, blend
                )
    behind = registers.enabled(3, MAIN) and not registers.enabled(2, MAIN)
    return Background(
        backdrop(snapshot, registers),
        tuple(
            planes[key]
            for key in (UNDER_SUBSCREEN_BG2 if behind else UNDER)
            if key in planes
        ),
        tuple(planes[key] for key in OVER if key in planes),
    )


def shown_layers(
    snapshot: LevelSnapshot, registers: Registers
) -> tuple[tuple[int, int], ...]:
    """Layers 2 and 3 as the level shows them, each with its bits a pixel:
    a picture on the main screen or the subscreen, and Layer 3 only where
    its tilemap is one the level's load put in VRAM."""
    if registers.mode not in _MODES:
        raise ValueError(f"BG mode {registers.mode} draws no Layer 2 or 3 here")
    return tuple(
        (layer, depth)
        for layer, depth in zip((2, 3), DEPTHS[registers.mode][1:], strict=True)
        if depth is not None
        and (registers.enabled(layer, MAIN) or registers.enabled(layer, SUB))
        and (layer == 2 or snapshot.bg3_tilemap_loaded)
    )


class Layer:
    """A background layer's tilemap: ``wide`` by ``tall`` words at byte
    ``address`` of ``vram``, each a tile of ``side`` pixels (8, or 16 for four
    characters), its characters at byte ``characters``, ``depth`` bits a
    pixel, colored from ``cgram`` with its palettes from color ``first``."""

    def __init__(
        self,
        vram: bytes,
        cgram: bytes,
        address: int,
        size: tuple[int, int],
        side: int,
        characters: int,
        depth: int,
        first: int = 0,
    ) -> None:
        self._vram = vram
        self._address = address
        self._wide, self._tall = size
        self._side = side
        self._tiles = Tiles(vram, cgram, characters, depth, first)
        self._cells: dict[int, tuple[bytes, ...]] = {}
        #: Whether each word's every pixel is transparent.
        self._clear: dict[int, bool] = {}

    @classmethod
    def of(
        cls, snapshot: LevelSnapshot, registers: Registers, layer: int, depth: int
    ) -> Layer:
        """Layer 2 or 3 of a level, as the registers place it."""
        address, wide, tall = registers.tilemap(layer)
        side = CHARACTER_SIDE * (2 if registers.large_tiles(layer) else 1)
        return cls(
            snapshot.vram,
            snapshot.cgram,
            address,
            (wide, tall),
            side,
            registers.characters(layer),
            depth,
            first_color(registers.mode, layer),
        )

    @property
    def tiles(self) -> Tiles:
        """The layer's characters and colors."""
        return self._tiles

    def entries(self) -> frozenset[int]:
        """Every character the tilemap names, as a tilemap word's number and
        palette bits: a 16 by 16 tile's four, the next one across and the
        two sixteen on below."""
        parts = (0, 1, 16, 17) if self._side > CHARACTER_SIDE else (0,)
        found: set[int] = set()
        for word in {word for row in range(self._tall) for word in self.words(row)}:
            number = word & TILE_NUMBER
            for part in parts:
                found.add(word & PALETTE | (number + part) & TILE_NUMBER)
        return frozenset(found)

    @property
    def size(self) -> tuple[int, int]:
        """The tilemap in pixels."""
        return self._wide * self._side, self._tall * self._side

    def words(self, row: int) -> tuple[int, ...]:
        """A row of the tilemap's words. A tilemap of two or four screens
        holds them one after another, left to right then top to bottom; one
        narrower than a screen is the first words of each of its rows; an
        address wraps at the end of VRAM."""
        down = row // _SCREEN_WORDS * (2 if self._wide == 64 else 1)
        within = row % _SCREEN_WORDS * _SCREEN_WORDS * 2
        words: tuple[int, ...] = ()
        for across in range(max(self._wide // _SCREEN_WORDS, 1)):
            at = (self._address + (down + across) * _SCREEN_BYTES + within) % VRAM_BYTES
            words += struct.unpack_from(f"<{_SCREEN_WORDS}H", self._vram, at)
        return words[: self._wide]

    def render(self, priority: bool | None = None) -> Raster:
        """The whole tilemap; with ``priority``, only the words whose
        priority bit is that, the rest transparent."""
        raster = Raster.blank(*self.size)
        for row in range(self._tall):
            lay_cells(
                raster,
                row * self._side,
                [self._drawn(word, priority) for word in self.words(row)],
            )
        return raster

    def draws(self, priority: bool | None = None) -> bool:
        """Whether :meth:`render` with ``priority`` draws any pixel."""
        return any(
            self._drawn(word, priority) is not None
            for row in range(self._tall)
            for word in self.words(row)
        )

    def _drawn(self, word: int, priority: bool | None) -> tuple[bytes, ...] | None:
        """A word's rows of pixels as :meth:`render` with ``priority`` draws
        them; ``None`` where it draws nothing there."""
        if priority is not None and bool(word & PRIORITY) != priority:
            return None
        if word not in self._clear:
            self._clear[word] = all(row.count(0) == len(row) for row in self.cell(word))
        return None if self._clear[word] else self.cell(word)

    def characters(self) -> tuple[tuple[int, ...], ...]:
        """The tilemap as it is drawn, a row of 8 by 8 characters at a time:
        each a tilemap word naming one character, with the palette and the
        flips of the word that draws it; a 16 by 16 tile is the four
        :meth:`cell` places."""
        if self._side == CHARACTER_SIDE:
            return tuple(self.words(row) for row in range(self._tall))
        drawn: list[tuple[int, ...]] = []
        for row in range(self._tall):
            tiles = [self._parts(word) for word in self.words(row)]
            drawn += [tuple(part for tile in tiles for part in tile[y]) for y in (0, 1)]
        return tuple(drawn)

    def cell(self, word: int) -> tuple[bytes, ...]:
        """A word's rows of pixels: one character, or four as a 16 by 16
        tile, the next one across and the ones sixteen on below, each
        flipped with the whole."""
        rows = self._cells.get(word)
        if rows is not None:
            return rows
        if self._side == CHARACTER_SIDE:
            rows = self._tiles.tile(word)
        else:
            parts = [
                [self._tiles.tile(part) for part in row] for row in self._parts(word)
            ]
            rows = tuple(
                left + right for top in parts for left, right in zip(*top, strict=True)
            )
        self._cells[word] = rows
        return rows

    @staticmethod
    def _parts(word: int) -> tuple[tuple[int, int], tuple[int, int]]:
        """A 16 by 16 tile's four characters as drawn, upper left, upper
        right, lower left, lower right: each the word naming its character,
        the next one across and the ones sixteen on below, swapped by the
        flips."""
        h, v = bool(word & H_FLIP), bool(word & V_FLIP)
        number = word & TILE_NUMBER
        rest = word & ~TILE_NUMBER

        def part(x: int, y: int) -> int:
            return rest | (number + (x ^ h) + (y ^ v) * 16) & TILE_NUMBER

        return (part(0, 0), part(1, 0)), (part(0, 1), part(1, 1))


def first_color(mode: int, layer: int) -> int:
    """The CGRAM color a layer's palette 0 starts at: mode 0 gives each
    layer 32 colors of its own; in every other mode they start at 0, mode
    1's 2bpp BG3 sharing BG1's first 32."""
    return (layer - 1) * 32 if mode == 0 else 0


def backdrop(snapshot: LevelSnapshot, registers: Registers) -> bytes | Raster:
    """The backdrop as the PPU composes it: one color, or, where the level
    streams a gradient and color math reaches the backdrop, a column of
    :data:`HEIGHT` rows, the ramp's :data:`RAMP_LINES` lines stretched from
    the level's top to its bottom."""
    lines = backdrop_lines(snapshot, registers)
    if len(lines) == 1:
        return lines[0]
    ramp = lines[-RAMP_LINES:]
    rows = (ramp[y * RAMP_LINES // HEIGHT] for y in range(HEIGHT))
    return Raster(1, HEIGHT, bytearray(b"".join(rows)))


def backdrop_lines(snapshot: LevelSnapshot, registers: Registers) -> list[bytes]:
    """The backdrop on each line of the gradient's streams, an opaque pixel
    each, or its one color where the level streams none: CGRAM color 0
    with the fixed color added or subtracted where color math reaches the
    backdrop, as the PPU's color math makes it. The fixed color is each
    line's of the streams, else the registers' own."""
    base = colors(snapshot.cgram[:2])[0]
    if not registers.backdrop_math:
        return [base]
    if snapshot.gradient:
        fixed = fixed_colors(snapshot.gradient)
    else:
        fixed = (registers.fixed,)
    under = tuple(value >> 3 for value in base[:3])
    halve = registers.halves and not registers.adds_subscreen
    lines = []
    for color in fixed:
        mixed = []
        for own, added in zip(under, color, strict=True):
            value = max(0, own - added) if registers.subtracts else min(31, own + added)
            mixed.append(channel(value >> 1 if halve else value))
        lines.append(bytes((*mixed, 0xFF)))
    return lines


def fixed_colors(gradient: bytes) -> tuple[tuple[int, int, int], ...]:
    """The fixed color of each line, red, green and blue of 0 to 31: the
    line's byte of the first stream then its two of the second, each
    setting the planes its bits 5-7 name to its bits 0-4, as COLDATA does."""
    if len(gradient) % 3:
        raise ValueError(
            f"a gradient of {len(gradient)} bytes is not two streams of one and "
            f"two bytes a line"
        )
    count = len(gradient) // 3
    lines = []
    color = [0, 0, 0]
    for line in range(count):
        at = count + 2 * line
        for byte in (gradient[line], gradient[at], gradient[at + 1]):
            for plane, bit in enumerate(_PLANES):
                if byte & bit:
                    color[plane] = byte & _INTENSITY
        lines.append(tuple(color))
    return tuple(lines)
