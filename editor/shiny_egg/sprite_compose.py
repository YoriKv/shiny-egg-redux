"""OAM entries to one picture: what the emulator worker makes a record's
:class:`~shiny_egg.sprite_art.SpriteArt` of.

An entry is drawn as the PPU draws it: its characters from VRAM under the
sprite registers the game set, colored from the OBJ half of CGRAM, flipped
as its attributes say, and in front of every entry after it in the list.
Qt-free, and no core: the worker reads the bytes, this composes them.
``docs/yi/sprite-capture.md`` has where the entries come from.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from shiny_egg import tiles as tilemap
from shiny_egg.raster import BYTES_PER_PIXEL, TRANSPARENT, Raster, colors
from shiny_egg.tiles import CHARACTER_SIDE, Tiles

#: The first color of the OBJ palettes in CGRAM.
OBJ_COLORS = 128
#: The small and large side, in pixels, of each OBSEL size pair. Pairs 6 and
#: 7 are the undocumented rectangles, which no shipped game sets.
SIZES = ((8, 16), (8, 32), (8, 64), (16, 32), (16, 64), (32, 64))
#: The attribute byte ``vhoopppN``.
NAME_TABLE = 0x01
PALETTE_SHIFT = 1
H_FLIP = 0x40
V_FLIP = 0x80
#: Characters to a row of the OBJ name table.
ROW = 16


@dataclass(frozen=True)
class OamPiece:
    """One OAM entry: its top-left pixel, the tile byte, the attribute byte
    ``vhoopppN`` and whether it is the large size."""

    x: int
    y: int
    tile: int
    attributes: int
    large: bool


def compose(
    pieces: Sequence[OamPiece],
    vram: bytes,
    cgram: bytes,
    size: int,
    low: int,
    high: int,
) -> tuple[int, int, Raster, frozenset[int], frozenset[tuple[int, int, bytes]]] | None:
    """The pieces drawn back to front (the first in front) into the smallest
    picture that holds them, where its top-left pixel is in the pieces'
    coordinates; the CGRAM entries the pieces draw with: every non-zero
    color index of every character in its piece's palette, whether or not
    a piece in front covers it; and those characters, blank ones left out,
    each as its VRAM byte address, the CGRAM row it is drawn in and its bytes
    (:attr:`~shiny_egg.sprite_art.SpriteArt.characters`). ``None`` when
    there are none or every pixel is clear.

    ``size`` is OBSEL's size pair; ``low`` and ``high`` the byte addresses in
    VRAM of character 0 and of character 256."""
    if not 0 <= size < len(SIZES):
        raise ValueError(f"OBSEL size pair {size} is not one a game sets")
    if not pieces:
        return None
    small, large = SIZES[size]
    sides = [large if piece.large else small for piece in pieces]
    left = min(piece.x for piece in pieces)
    top = min(piece.y for piece in pieces)
    width = (
        max(piece.x + side for piece, side in zip(pieces, sides, strict=True)) - left
    )
    height = (
        max(piece.y + side for piece, side in zip(pieces, sides, strict=True)) - top
    )
    raster = Raster.blank(width, height)
    tables = (
        Tiles(vram, cgram, low, 4, OBJ_COLORS),
        Tiles(vram, cgram, high, 4, OBJ_COLORS),
    )
    opaque = False
    used: set[int] = set()
    characters: set[tuple[int, int, bytes]] = set()
    for piece, side in reversed(list(zip(pieces, sides, strict=True))):
        tiles = tables[piece.attributes & NAME_TABLE]
        word = (
            (piece.attributes >> PALETTE_SHIFT & 7) << 10
            | (tilemap.H_FLIP if piece.attributes & H_FLIP else 0)
            | (tilemap.V_FLIP if piece.attributes & V_FLIP else 0)
        )
        span = side // CHARACTER_SIDE
        for row in range(span):
            for column in range(span):
                # A large entry's characters run right and down from its tile,
                # wrapping inside the row of 16 and the table of 256.
                number = (piece.tile & 0xF0) + row * ROW & 0xF0 | (
                    piece.tile + column & 0x0F
                )
                drawn = tiles.colors(word | number)
                if drawn:
                    used |= drawn
                    entry = word | number
                    characters.add(
                        (tiles.address(entry), tiles.row(entry), tiles.raw(entry))
                    )
                at_column = span - 1 - column if piece.attributes & H_FLIP else column
                at_row = span - 1 - row if piece.attributes & V_FLIP else row
                opaque |= _paint(
                    raster,
                    tiles.tile(word | number),
                    piece.x - left + at_column * CHARACTER_SIDE,
                    piece.y - top + at_row * CHARACTER_SIDE,
                )
    if not opaque:
        return None
    return left, top, raster, frozenset(used), frozenset(characters)


def _paint(raster: Raster, rows: tuple[bytes, ...], x: int, y: int) -> bool:
    """Lay a character's opaque pixels over the raster; whether it had any."""
    pixels = raster.pixels
    stride = raster.stride
    painted = False
    for line, row in enumerate(rows):
        at = (y + line) * stride + x * BYTES_PER_PIXEL
        for pixel in range(CHARACTER_SIDE):
            color = row[pixel * BYTES_PER_PIXEL : (pixel + 1) * BYTES_PER_PIXEL]
            if color != TRANSPARENT:
                start = at + pixel * BYTES_PER_PIXEL
                pixels[start : start + BYTES_PER_PIXEL] = color
                painted = True
    return painted


def layer_raster(width: int, height: int, pixels: bytes, differs: bytes) -> Raster:
    """A box of the screen's own output, RGB555 words, as a raster: opaque
    where ``differs`` says the record changed the pixel, clear elsewhere."""
    raster = Raster.blank(width, height)
    shown = colors(pixels)
    for at, changed in enumerate(differs):
        if changed:
            start = at * BYTES_PER_PIXEL
            raster.pixels[start : start + BYTES_PER_PIXEL] = shown[at]
    return raster
