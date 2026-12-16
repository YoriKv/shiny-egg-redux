"""The picture a sprite's spit-out word names (``DATA_sprite_spit_graphic_table``),
drawn as the game draws it un-rotated at scale 1, for Project > Sprites.

A word names a 16×16 or 32×32 block of the SuperFX bitmap bank ``$54`` --
the graphics files ``DATA_540000`` and ``DATA_548000``, one after the other
-- and which nibble of its bytes the picture is (:func:`source`).
``docs/yi/graphics-assets.md`` "The spit-out picture" has the decode.
The game draws it in the sprite's own palette row, the one its priority
word (``DATA_sprite_priority_attr_table``) names, and flipped when the
sprite faces right; the picture here is the unflipped one. Index 0 is
transparent.

The bitmap reads as Save would leave it, through a
:class:`~shiny_egg.workspace.Reads`, so an edited bitmap counts. Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from shiny_egg import graphics
from shiny_egg.graphics_catalog import GraphicsFile, catalogue
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.raster import TRANSPARENT, Raster, rgb
from shiny_egg.workspace import Reads

#: The two halves of bank ``$54``, by their catalogue names, in bank order.
FILES = ("DATA_540000", "DATA_548000")
#: Each half's length: 32 KB.
HALF = 0x8000
#: Bank ``$54``'s rows and their length: the plotter addresses a texel as
#: ``row << 8 | column``.
ROW = 0x100
#: The bit that makes the picture 32×32 rather than 16×16.
LARGE = 0x8000
SMALL_SIDE = 16
LARGE_SIDE = 32
#: The bit that takes each texel from its byte's high nibble.
HIGH_NIBBLE = 0x0200


@dataclass(frozen=True)
class Source:
    """Where a word's picture is in bank ``$54``: its side, the byte
    column and row of its top-left texel, and the nibble."""

    side: int
    column: int
    row: int
    high: bool

    @property
    def offset(self) -> int:
        """The top-left texel's byte within the bank."""
        return self.row * ROW + self.column


def source(word: int) -> Source | None:
    """Where ``word``'s picture is, or ``None`` for 0, which names none:
    ``CODE_spit_picture_plot_setup`` packs the word into the plotter's source address.
    Bits 0-3 are the column in 8-byte steps and bit 7 adds 128; bits 4-6
    are the row in 8-row steps, bit 8 adds 64 and bit 10 adds 128; bit 9
    takes the high nibble; bit 15 makes the picture 32×32. Bits 11-14 are
    not read."""
    if word == 0:
        return None
    return Source(
        side=LARGE_SIDE if word & LARGE else SMALL_SIDE,
        column=(word & 0x000F) * 8 + (word & 0x0080),
        row=(word & 0x0070) >> 1 | (word & 0x0100) >> 2 | (word & 0x0400) >> 3,
        high=bool(word & HIGH_NIBBLE),
    )


def texels(bank: bytes, found: Source) -> bytes:
    """``found``'s picture out of ``bank``, bank ``$54``'s 64 KB: its color
    indices row by row. A block past a row's end runs into the next row,
    and past the bank's end wraps to its start, as the plotter's 16-bit
    address does."""
    shift = 4 if found.high else 0
    return bytes(
        bank[(found.offset + y * ROW + x) & 0xFFFF] >> shift & 0x0F
        for y in range(found.side)
        for x in range(found.side)
    )


def bitmap_files(reads: Reads) -> tuple[GraphicsFile, GraphicsFile]:
    """The two halves of bank ``$54`` in ``reads``' project's catalogue.
    :class:`GraphicsError` naming the one that is missing."""
    named = {one.name: one for one in catalogue(reads.project)}
    missing = [name for name in FILES if name not in named]
    if missing:
        raise GraphicsError(
            f"the spit-out picture sheet {', '.join(missing)} is missing from "
            f"{reads.project.name}'s assets"
        )
    first, second = (named[name] for name in FILES)
    return first, second


def bank(reads: Reads) -> bytes:
    """Bank ``$54`` as a build would load it from ``reads``. :class:`GraphicsError`
    naming a half that cannot be read or is not 32 KB."""
    found = []
    for file in bitmap_files(reads):
        try:
            data = graphics.raw(reads, file)
        except OSError as error:
            raise GraphicsError(f"{file.name} ({file.path}): {error}") from None
        if len(data) != HALF:
            raise GraphicsError(
                f"{file.name} ({file.path}) is {len(data):,} bytes, not {HALF:,}"
            )
        found.append(data)
    return b"".join(found)


def picture(reads: Reads, word: int, colors: Sequence[int]) -> Raster | None:
    """``word``'s picture drawn in ``colors``, sixteen BGR555 words, index 0
    transparent: unflipped, un-rotated, at scale 1. ``None`` for a word
    that names none."""
    found = source(word)
    if found is None:
        return None
    indices = texels(bank(reads), found)
    pixels = (TRANSPARENT, *(bytes((*rgb(color), 0xFF)) for color in colors[1:]))
    return Raster(
        found.side, found.side, bytearray(b"".join(pixels[i] for i in indices))
    )
