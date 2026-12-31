"""A palette file (``.pal``) of a level's colors: its 256 CGRAM colors in
order, three bytes each, 8-bit red, green and blue. ``docs/editor/palettes.md``
is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence

from shiny_egg.palette_map import COLORS
from shiny_egg.palettes import MAX_COLOR, Swatch, color, rgb

#: A color's bytes, and the file's.
CHANNELS = 3
SIZE = CHANNELS * COLORS


class PalError(ValueError):
    """A file that is no palette file, in words for the person."""


def encode(words: Sequence[int]) -> bytes:
    """The palette file of CGRAM's colors ``words``."""
    if len(words) != COLORS:
        raise ValueError(f"{len(words)} colors are not CGRAM's {COLORS}")
    return bytes(channel for word in words for channel in rgb(word))


def decode(data: bytes) -> tuple[int, ...]:
    """The colors of the palette file ``data``, each the nearest the game
    has."""
    if len(data) != SIZE:
        raise PalError(
            f"The file is {len(data):,} bytes. A palette file of {COLORS} colors "
            f"is {SIZE} bytes."
        )
    return tuple(color(*data[at : at + CHANNELS]) for at in range(0, SIZE, CHANNELS))


def changes(
    shown: Sequence[Swatch], words: Sequence[int]
) -> tuple[dict[int, int], int]:
    """The edits that make the colors ``shown`` ``words``, by blob offset,
    and how many differ and have no source to edit. Where two of CGRAM's
    entries show one color of the blob, the one that differs is taken."""
    edits: dict[int, int] = {}
    unsourced = 0
    for swatch, word in zip(shown, words, strict=True):
        if word == swatch.word & MAX_COLOR:
            continue
        if swatch.offset is None:
            unsourced += 1
        else:
            edits[swatch.offset] = word
    return edits, unsourced
