"""Where a test run of a level starts, and the indicator the canvas draws
there.

A start is a cell of the level's grid: the X and Y of the exit record a run
enters through, which is the top of the two cells the player arrives in
(``docs/yi/level-canvas.md`` "The arrival"). It is testing state, kept per
project and level in the preference store as :func:`to_text` leaves it, never
in the level. The indicator is the player as the game draws him standing
there, captured from the person's ROM (:mod:`shiny_egg.emu.player`); until
that art has arrived, an outline round the two cells his body covers.
``docs/editor/canvas.md`` "The test start".

Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache

from shiny_egg.level import CELL_SIDE
from shiny_egg.level_snapshot import CELLS_TALL, CELLS_WIDE
from shiny_egg.raster import BYTES_PER_PIXEL, Raster
from shiny_egg.sprite_art import SpriteArt

Cell = tuple[int, int]

#: The cell the player's feet are in, from the start's cell: the player
#: entering through an exit at a cell is two cells tall, that cell the top.
FEET: Cell = (0, 1)


def arrival_point(cell: Cell) -> tuple[float, float]:
    """The picture pixel in the middle of the two cells a player arriving
    at ``cell`` stands in: where a view goes to show an arrival."""
    x, y = cell
    return (x + 0.5) * CELL_SIDE, (y + (FEET[1] + 1) / 2) * CELL_SIDE


#: The outline's color, drawn until the player's art has arrived.
OUTLINE = bytes((0xFF, 0x00, 0xFF, 0xFF))


@dataclass(frozen=True)
class Start:
    """A cell of the level's grid a test run enters at."""

    x: int
    y: int

    def __post_init__(self) -> None:
        if not (0 <= self.x < CELLS_WIDE and 0 <= self.y < CELLS_TALL):
            raise ValueError(
                f"a test start is a cell of the level's grid, "
                f"0-{CELLS_WIDE - 1} by 0-{CELLS_TALL - 1}, not ({self.x}, {self.y})"
            )

    @classmethod
    def standing_in(cls, cell: Cell) -> Start | None:
        """The start that has the player's feet in ``cell``; ``None`` where
        that start would leave the grid, as above the level's top row."""
        x, y = cell[0] - FEET[0], cell[1] - FEET[1]
        if not (0 <= x < CELLS_WIDE and 0 <= y < CELLS_TALL):
            return None
        return cls(x, y)

    @property
    def cell(self) -> Cell:
        return self.x, self.y

    @property
    def feet(self) -> Cell:
        """The cell the player's feet are in."""
        return self.x + FEET[0], self.y + FEET[1]

    def placed(self, art: SpriteArt | None) -> tuple[int, int, Raster]:
        """The indicator: the picture pixel of its top-left corner, and its
        picture. ``art`` is the player's, placed from the start's cell as the
        game draws him there; without it, the outline round the cells his
        body covers, the start's and the feet's."""
        x, y = self.x * CELL_SIDE, self.y * CELL_SIDE
        if art is None:
            return x, y, outline()
        return x + art.x, y + art.y, art.raster

    def covers(self, art: SpriteArt | None) -> frozenset[Cell]:
        """The cells of the grid the indicator is drawn over, with ``art``
        as :meth:`placed` takes it: the pointer is over it on any of them."""
        x, y, raster = self.placed(art)
        return frozenset(
            (column, row)
            for column in range(x // CELL_SIDE, (x + raster.width - 1) // CELL_SIDE + 1)
            for row in range(y // CELL_SIDE, (y + raster.height - 1) // CELL_SIDE + 1)
            if 0 <= column < CELLS_WIDE and 0 <= row < CELLS_TALL
        )


def to_text(start: Start | None) -> str:
    """``start`` as the preference store keeps it: ``34,92``, or ``""`` for
    none."""
    return "" if start is None else f"{start.x},{start.y}"


def from_text(text: str) -> Start | None:
    """A start as :func:`to_text` left it."""
    if not text:
        return None
    x, y = text.split(",")
    return Start(int(x), int(y))


@cache
def outline() -> Raster:
    """A pixel-wide :data:`OUTLINE` round the start's cell and the feet's.
    Shared: it is never written to."""
    width, height = CELL_SIDE, (FEET[1] + 1) * CELL_SIDE
    raster = Raster.blank(width, height)
    for y in range(height):
        for x in range(width):
            if x in (0, width - 1) or y in (0, height - 1):
                at = (y * width + x) * BYTES_PER_PIXEL
                raster.pixels[at : at + BYTES_PER_PIXEL] = OUTLINE
    return raster
