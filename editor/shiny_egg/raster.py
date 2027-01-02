"""A picture as RGBA bytes, and CGRAM read as the colors it is drawn with.

What every decoder in the editor returns and ``shiny_egg.ui`` wraps in an
image. Qt-free. ``docs/editor/rendering.md`` has the format and why.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache

BYTES_PER_PIXEL = 4
#: A pixel nothing was drawn on: every channel zero, alpha included.
TRANSPARENT = bytes(BYTES_PER_PIXEL)


@dataclass(frozen=True)
class Raster:
    """Rows top to bottom, four bytes a pixel in the order red, green, blue,
    alpha, no padding between rows. Alpha is 0 or 255, but for a glyph or
    hidden sprite art drawn :func:`faded`, whose colors are premultiplied."""

    width: int
    height: int
    #: Mutable, so the renderer writes its rows into it.
    pixels: bytearray

    @classmethod
    def blank(cls, width: int, height: int) -> Raster:
        """A transparent picture."""
        return cls(width, height, bytearray(width * height * BYTES_PER_PIXEL))

    @property
    def stride(self) -> int:
        """Bytes per row."""
        return self.width * BYTES_PER_PIXEL

    def pixel(self, x: int, y: int) -> bytes:
        """The four bytes of one pixel."""
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError(
                f"pixel ({x}, {y}) is outside {self.width} x {self.height}"
            )
        at = (y * self.width + x) * BYTES_PER_PIXEL
        return bytes(self.pixels[at : at + BYTES_PER_PIXEL])


def lay_cell(raster: Raster, left: int, top: int, rows: Iterable[bytes]) -> None:
    """Write one cell into ``raster``, its top-left corner at pixel (``left``,
    ``top``): ``rows``, its rows of pixels."""
    pixels, stride = raster.pixels, raster.stride
    at = top * stride + left * BYTES_PER_PIXEL
    for line in rows:
        pixels[at : at + len(line)] = line
        at += stride


def lay_cells(
    raster: Raster, top: int, cells: Iterable[tuple[bytes, ...] | None]
) -> None:
    """Write a row of square cells into ``raster`` from its left edge, their
    tops on pixel row ``top``: each cell its rows of pixels, or ``None`` for
    one that draws nothing, whose pixels are left as they are. Each run of
    neighboring cells is written a pixel row at a time."""
    pixels, stride = raster.pixels, raster.stride
    origin = top * stride
    width = 0
    run: list[tuple[bytes, ...]] = []
    for x, cell in enumerate((*cells, None)):
        if cell is not None:
            width = len(cell[0])
            run.append(cell)
        elif run:
            at = origin + (x - len(run)) * width
            span = len(run) * width
            for strip in zip(*run, strict=True):
                pixels[at : at + span] = b"".join(strip)
                at += stride
            run = []


@cache
def _scaled(alpha: int) -> bytes:
    """Each byte value scaled by ``alpha`` / 255, rounded down: a table for
    :meth:`bytes.translate`."""
    return bytes(value * alpha // 0xFF for value in range(0x100))


def faded(pixels: bytes, alpha: int) -> bytes:
    """Opaque or transparent ``pixels`` at ``alpha``, premultiplied: every
    byte scaled by ``alpha`` / 255, as the canvas paints a raster's bytes."""
    return bytes(pixels).translate(_scaled(alpha))


def channel(five_bits: int) -> int:
    """A 5-bit channel as eight bits, its top bits replicated so ``$1F``
    reaches ``$FF``."""
    return five_bits << 3 | five_bits >> 2


def five_bits(eight_bits: int) -> int:
    """An 8-bit channel as the nearest 5-bit one: :func:`channel`'s
    inverse."""
    return (eight_bits * 31 + 127) // 255


def bgr555(word: int) -> tuple[int, int, int]:
    """A BGR555 color's 5-bit red, green and blue."""
    return word & 0x1F, word >> 5 & 0x1F, word >> 10 & 0x1F


def bgr555_word(red: int, green: int, blue: int) -> int:
    """5-bit red, green and blue as a BGR555 color: :func:`bgr555`'s inverse."""
    return red | green << 5 | blue << 10


def rgb(word: int) -> tuple[int, int, int]:
    """A BGR555 color as 8-bit red, green and blue."""
    red, green, blue = bgr555(word)
    return channel(red), channel(green), channel(blue)


def words(data: bytes) -> tuple[int, ...]:
    """``data`` as little-endian words."""
    return tuple(
        int.from_bytes(data[at : at + 2], "little") for at in range(0, len(data), 2)
    )


def colors(cgram: bytes) -> tuple[bytes, ...]:
    """CGRAM as opaque pixels, one per two-byte color."""
    return tuple(
        bytes((*rgb(word), 0xFF))
        for word in (cgram[at] | cgram[at + 1] << 8 for at in range(0, len(cgram), 2))
    )
