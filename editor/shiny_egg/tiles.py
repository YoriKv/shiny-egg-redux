"""Tilemap words to pixels: a layer's characters, flipped and colored.

What every layer's renderer shares (:mod:`shiny_egg.level`,
:mod:`shiny_egg.background`). Each character and each tilemap word is decoded
the first time it is named and kept as rows of pixel bytes, so a layer is
composed by joins and slice assignments. Qt-free.
"""

from __future__ import annotations

from shiny_egg.graphics_layouts import CHARACTER_SIDE, character_rows
from shiny_egg.raster import BYTES_PER_PIXEL, colors

#: A tilemap word's fields.
TILE_NUMBER = 0x03FF
PALETTE = 0x1C00
#: Where the palette field sits in a word.
PALETTE_SHIFT = 10
PRIORITY = 0x2000
H_FLIP = 0x4000
V_FLIP = 0x8000
#: Bytes of VRAM: a character's address wraps at its end.
VRAM_BYTES = 0x10000
#: CGRAM entries to a row, as the palette windows lay them out.
CGRAM_ROW = 16

_ROW_BYTES = CHARACTER_SIDE * BYTES_PER_PIXEL


def character_address(base: int, entry: int, depth: int) -> int:
    """The VRAM byte address of the character a tilemap word ``entry``
    names, for a layer whose characters start at byte ``base``, ``depth``
    bits a pixel: an address wraps at VRAM's end."""
    return (base + (entry & TILE_NUMBER) * depth * 8) % VRAM_BYTES


def palette_row(word: int) -> int:
    """A tilemap word's palette field, 0 to 7."""
    return (word & PALETTE) >> PALETTE_SHIFT


def with_palette_row(word: int, row: int) -> int:
    """A tilemap word with its palette field made ``row``, 0 to 7."""
    return word & ~PALETTE | row << PALETTE_SHIFT


class Tiles:
    """One layer's tilemap words as pixels: its characters at ``base`` in
    ``vram``, ``depth`` bits a pixel (2 or 4), colored from ``cgram`` with
    a palette of ``1 << depth`` colors a palette number, the first at
    ``first``. Color 0 of every palette is transparent."""

    def __init__(
        self, vram: bytes, cgram: bytes, base: int, depth: int, first: int = 0
    ) -> None:
        if depth not in (2, 4):
            raise ValueError(f"no {depth}bpp characters: 2 or 4")
        self._vram = vram
        self._base = base
        self._depth = depth
        self._first = first
        self._bytes = depth * 8
        self._characters: dict[int, tuple[bytes, ...]] = {}
        self._tiles: dict[int, tuple[bytes, ...]] = {}
        self._colors: dict[int, frozenset[int]] = {}
        self._channels = _channel_tables(cgram, 1 << depth, first)

    def tile(self, entry: int) -> tuple[bytes, ...]:
        """A tilemap word's eight rows of pixels: its character, flipped and
        colored from its palette. The priority bit is not read."""
        rows = self._tiles.get(entry)
        if rows is None:
            rows = self._tiles[entry] = self._tile(entry)
        return rows

    def colors(self, entry: int) -> frozenset[int]:
        """The CGRAM entries a tilemap word draws with: its character's
        non-zero color indices in its palette. Flips and priority do not
        change them."""
        key = entry & (TILE_NUMBER | PALETTE)
        found = self._colors.get(key)
        if found is None:
            number = entry & TILE_NUMBER
            lines = self._characters.get(number) or self._character(number)
            start = self._first + palette_row(entry) * (1 << self._depth)
            found = self._colors[key] = frozenset(
                start + index for index in set(b"".join(lines)) if index
            )
        return found

    def address(self, entry: int) -> int:
        """The VRAM byte address of a tilemap word's character."""
        return character_address(self._base, entry, self._depth)

    def raw(self, entry: int) -> bytes:
        """A tilemap word's character as VRAM holds it, its bitplanes."""
        at = self.address(entry)
        return bytes(self._vram[(at + n) % VRAM_BYTES] for n in range(self._bytes))

    def row(self, entry: int) -> int:
        """The CGRAM row of sixteen a tilemap word's palette starts in."""
        return self._start(entry) // CGRAM_ROW

    def palette(self, entry: int) -> int:
        """A tilemap word's palette counted from CGRAM's first color in
        palettes of this layer's size: a row of sixteen for 4bpp, a group of
        four for 2bpp."""
        return self._start(entry) >> self._depth

    def _start(self, entry: int) -> int:
        """The CGRAM color a tilemap word's palette starts at."""
        return self._first + palette_row(entry) * (1 << self._depth)

    def _tile(self, entry: int) -> tuple[bytes, ...]:
        number = entry & TILE_NUMBER
        lines = self._characters.get(number) or self._character(number)
        if entry & H_FLIP:
            lines = tuple(line[::-1] for line in lines)
        if entry & V_FLIP:
            lines = lines[::-1]
        indices = b"".join(lines)
        pixels = bytearray(len(indices) * BYTES_PER_PIXEL)
        for position, table in enumerate(self._channels[palette_row(entry)]):
            pixels[position::BYTES_PER_PIXEL] = indices.translate(table)
        return tuple(
            bytes(pixels[at : at + _ROW_BYTES])
            for at in range(0, len(pixels), _ROW_BYTES)
        )

    def _character(self, number: int) -> tuple[bytes, ...]:
        """A character's eight rows of color indices."""
        at = (self._base + number * self._bytes) % VRAM_BYTES
        lines = character_rows(self._vram, at, self._depth)
        self._characters[number] = lines
        return lines


def _channel_tables(
    cgram: bytes, size: int, first: int
) -> tuple[tuple[bytes, ...], ...]:
    """Per palette number, one ``bytes.translate`` table per channel of a
    pixel: color index to that channel's byte. Index 0 is transparent in
    every palette."""
    palette = colors(cgram)
    tables = []
    for number in range(8):
        start = first + number * size
        opaque = palette[start + 1 : start + size]
        tables.append(
            tuple(
                bytes([0, *(color[position] for color in opaque)]).ljust(256, b"\0")
                for position in range(BYTES_PER_PIXEL)
            )
        )
    return tuple(tables)
