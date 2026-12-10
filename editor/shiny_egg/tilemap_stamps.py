"""Tilemap words in hand, and what the Tilemap Editor's controls and flips do
to them.

What the editor draws with is always a :class:`Stamp`: a rectangle of
tilemap words, one cell of the layer each. A character picked or a word
picked up is a stamp of one; a rectangle grabbed or copied is a stamp of
its size. One material, so the palette row, priority and flip controls mean
the same thing whatever is held: the row and the priority are **set** on
every word, and a flip **mirrors** the stamp as a picture -- the words
change places across the axis and each one's own flip bit toggles, so a
stamp lays down as its mirror image rather than as tiles each mirrored in
its own corner. A selection on the layer is a mapping of cells to words,
mirrored as one picture (:func:`mirrored_words`) or flipped in place
(:func:`flipped_words`).

The word's fields are :mod:`shiny_egg.tiles`'. ``docs/editor/tilemap-editor.md``
is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass

from shiny_egg.tiles import (
    H_FLIP,
    PALETTE,
    PALETTE_SHIFT,
    PRIORITY,
    TILE_NUMBER,
    V_FLIP,
)

#: A cell of a layer: its column and row.
type Cell = tuple[int, int]

#: The bits a word's flags are, each set only where every word of a stamp
#: carries it (:func:`attributes`).
FLAGS = (PRIORITY, H_FLIP, V_FLIP)


def word_of(tile: int, row: int, flags: int = 0) -> int:
    """The word laying character ``tile`` under palette ``row`` with
    ``flags``, any of :data:`FLAGS`."""
    return tile & TILE_NUMBER | (row & 7) << PALETTE_SHIFT | flags


@dataclass(frozen=True)
class Stamp:
    """A rectangle of words, ``width`` by ``height`` cells, row by row from
    its top-left corner."""

    width: int
    height: int
    words: tuple[int, ...]

    def __post_init__(self) -> None:
        if self.width < 1 or self.height < 1:
            raise ValueError(f"a stamp of {self.width} by {self.height} cells")
        if len(self.words) != self.width * self.height:
            raise ValueError(
                f"{len(self.words)} words for a stamp of {self.width} by {self.height}"
            )

    @classmethod
    def single(cls, word: int) -> Stamp:
        return cls(1, 1, (word,))

    @classmethod
    def taken(
        cls, word: Callable[[Cell], int], left: int, top: int, width: int, height: int
    ) -> Stamp:
        """The rectangle of ``width`` by ``height`` cells from ``left``,
        ``top``, each cell's word as ``word`` reads it."""
        return cls(
            width,
            height,
            tuple(
                word((left + dx, top + dy))
                for dy in range(height)
                for dx in range(width)
            ),
        )

    @property
    def count(self) -> int:
        return len(self.words)

    def cells(self) -> Iterator[tuple[int, int, int]]:
        """``(dx, dy, word)`` of every cell, row by row."""
        for at, word in enumerate(self.words):
            yield at % self.width, at // self.width, word

    def placed(self, corner: Cell) -> dict[Cell, int]:
        """The stamp's words with its top-left corner at ``corner``."""
        x, y = corner
        return {(x + dx, y + dy): word for dx, dy, word in self.cells()}

    def tiled(self, origin: Cell, cell: Cell) -> int:
        """The word ``cell`` takes with the stamp repeated as a pattern, its
        top-left corner at ``origin``."""
        dx = (cell[0] - origin[0]) % self.width
        dy = (cell[1] - origin[1]) % self.height
        return self.words[dy * self.width + dx]

    def mapped(self, change: Callable[[int], int]) -> Stamp:
        return Stamp(self.width, self.height, tuple(map(change, self.words)))


def with_palette(stamp: Stamp, row: int) -> Stamp:
    """``stamp`` with every word under palette ``row``."""
    return stamp.mapped(lambda word: word & ~PALETTE | (row & 7) << PALETTE_SHIFT)


def with_flag(stamp: Stamp, flag: int, on: bool) -> Stamp:
    """``stamp`` with ``flag``, one of :data:`FLAGS`, set to ``on`` on every
    word."""
    return stamp.mapped(lambda word: word | flag if on else word & ~flag)


def _toggle(x: bool, y: bool) -> int:
    return (H_FLIP if x else 0) | (V_FLIP if y else 0)


def mirrored(stamp: Stamp, x: bool = False, y: bool = False) -> Stamp:
    """``stamp`` mirrored as a picture: its words change places across the
    axis and each one's own flip bit toggles."""
    toggle = _toggle(x, y)
    width, height = stamp.width, stamp.height
    return Stamp(
        width,
        height,
        tuple(
            stamp.words[
                (height - 1 - dy if y else dy) * width + (width - 1 - dx if x else dx)
            ]
            ^ toggle
            for dy in range(height)
            for dx in range(width)
        ),
    )


def flipped(stamp: Stamp, x: bool = False, y: bool = False) -> Stamp:
    """``stamp`` with each word's flip bit toggled where it stands."""
    toggle = _toggle(x, y)
    return stamp.mapped(lambda word: word ^ toggle)


def attributes(words: Iterable[int]) -> int:
    """One word standing for ``words``' attributes, as the controls show
    them: the first word's character and palette row, and each of
    :data:`FLAGS` only where every word carries it."""
    held = list(words)
    first = held[0]
    flags = 0
    for flag in FLAGS:
        if all(word & flag for word in held):
            flags |= flag
    return first & (TILE_NUMBER | PALETTE) | flags


def _bounds(words: Mapping[Cell, int]) -> tuple[int, int, int, int]:
    columns = [x for x, _ in words]
    rows = [y for _, y in words]
    return min(columns), min(rows), max(columns), max(rows)


def mirrored_words(
    words: Mapping[Cell, int], x: bool = False, y: bool = False
) -> dict[Cell, int]:
    """A rectangle of placed words mirrored as a picture within its own
    bounds: :func:`mirrored` over a selection rather than a hand."""
    left, top, right, bottom = _bounds(words)
    toggle = _toggle(x, y)
    return {
        (left + right - cx if x else cx, top + bottom - cy if y else cy): word ^ toggle
        for (cx, cy), word in words.items()
    }


def flipped_words(
    words: Mapping[Cell, int], x: bool = False, y: bool = False
) -> dict[Cell, int]:
    """Each word flipped where it stands: the bit toggled, nothing moved."""
    toggle = _toggle(x, y)
    return {at: word ^ toggle for at, word in words.items()}


def recolored_words(words: Mapping[Cell, int], row: int) -> dict[Cell, int]:
    """Each word under palette ``row``."""
    return {
        at: word & ~PALETTE | (row & 7) << PALETTE_SHIFT for at, word in words.items()
    }


def flagged_words(words: Mapping[Cell, int], flag: int, on: bool) -> dict[Cell, int]:
    """Each word with ``flag`` set to ``on``."""
    return {at: word | flag if on else word & ~flag for at, word in words.items()}
