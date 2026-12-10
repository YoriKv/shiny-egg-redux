"""Mode 7's plane in VRAM, and a Mode 7 map drawn from it.

Mode 7 reads VRAM's two lanes apart: the map in the low byte of each word,
a 128 by 128 plane of a byte a cell, row by row; the characters in the high
byte, 256 of 64 pixels, each pixel a byte of 8-bit color. A character set
is unpacked into the high lane (:func:`write_characters`); a map file is
copied into the low lane a row at a time, :data:`PLANE` words apart
(:func:`write_map`). :class:`Mode7Layer` draws a map's cells from there, as
:class:`shiny_egg.background.Layer` draws a tilemap's words.
``docs/yi/mode7.md`` has the game's side.

Qt-free.
"""

from __future__ import annotations

from shiny_egg.raster import BYTES_PER_PIXEL, Raster, colors
from shiny_egg.tiles import CHARACTER_SIDE, VRAM_BYTES

#: The plane's cells a row, and a word's bytes.
PLANE = 128
WORD = 2
#: The characters the high lane holds, and the pixels of one.
CHARACTERS = 256
PIXELS = CHARACTER_SIDE * CHARACTER_SIDE


def write_characters(image: bytearray, destination: int, lane: bytes) -> None:
    """``lane``, a pixel a byte, into the high bytes of ``image``'s words
    from word ``destination`` on, wrapping at VRAM's end."""
    start = destination * WORD + 1
    for at, pixel in enumerate(lane):
        image[(start + at * WORD) % VRAM_BYTES] = pixel


def write_map(image: bytearray, address: int, data: bytes, wide: int) -> None:
    """``data``, a map ``wide`` cells a row, into the low bytes of
    ``image``'s words from byte ``address``, a row every :data:`PLANE`
    words."""
    for index, value in enumerate(data):
        row, column = divmod(index, wide)
        image[(address + (row * PLANE + column) * WORD) % VRAM_BYTES] = value


class Mode7Layer:
    """A Mode 7 map ``wide`` by ``tall`` cells at byte ``address`` of
    ``vram``'s low lane, each cell a character of the high lane colored
    straight from ``cgram``, color 0 transparent. Mode 7 has no flips and
    no priority a cell: everything is drawn at once."""

    def __init__(
        self, vram: bytes, cgram: bytes, address: int, size: tuple[int, int]
    ) -> None:
        self._vram = vram
        self._address = address
        self._wide, self._tall = size
        palette = colors(cgram)
        self._pixels = (bytes(BYTES_PER_PIXEL),) + palette[1:CHARACTERS]
        self._cells: dict[int, tuple[bytes, ...]] = {}

    @property
    def size(self) -> tuple[int, int]:
        """The map in pixels."""
        return self._wide * CHARACTER_SIDE, self._tall * CHARACTER_SIDE

    def value(self, column: int, row: int) -> int:
        """The character the cell at ``column``, ``row`` names."""
        return self._vram[(self._address + (row * PLANE + column) * WORD) % VRAM_BYTES]

    def values(self, row: int) -> tuple[int, ...]:
        """A row of the map's cells."""
        return tuple(self.value(column, row) for column in range(self._wide))

    def characters(self) -> tuple[tuple[int, ...], ...]:
        """The map's cells, row by row."""
        return tuple(self.values(row) for row in range(self._tall))

    def indices(self, number: int) -> bytes:
        """Character ``number``'s 64 pixels, row by row, as CGRAM entries."""
        start = number * PIXELS * WORD + 1
        return bytes(
            self._vram[(start + at * WORD) % VRAM_BYTES] for at in range(PIXELS)
        )

    def cell(self, number: int) -> tuple[bytes, ...]:
        """Character ``number``'s eight rows of pixels."""
        rows = self._cells.get(number)
        if rows is None:
            pixels = b"".join(self._pixels[index] for index in self.indices(number))
            span = CHARACTER_SIDE * BYTES_PER_PIXEL
            rows = self._cells[number] = tuple(
                pixels[at : at + span] for at in range(0, len(pixels), span)
            )
        return rows

    def render(self, priority: bool | None = None) -> Raster:
        """The whole map. Every cell is drawn with ``priority`` ``None`` or
        clear, none with it set: Mode 7 draws its plane at one priority."""
        width, height = self.size
        raster = Raster.blank(width, height)
        if priority:
            return raster
        pixels, stride = raster.pixels, raster.stride
        for row in range(self._tall):
            cells = [self.cell(number) for number in self.values(row)]
            at = row * CHARACTER_SIDE * stride
            for strip in zip(*cells, strict=True):
                pixels[at : at + stride] = b"".join(strip)
                at += stride
        return raster
