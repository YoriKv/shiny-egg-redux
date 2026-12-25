"""A walk of points drawn over a picture: a box on each point, a solid line
through them in order and a dashed hop to or from somewhere else, each over a
dark casing so it shows on any picture, the selected point in the ants.

The World Map window draws a stage's Yoshi walk points so
(``docs/editor/world-map.md``), and the level canvas an autoscroll track's
checkpoints (``docs/editor/autoscroll.md``).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from PySide6.QtGui import QColor

from shiny_egg.marks import Box, boxed
from shiny_egg.ui.canvas import Mark, Segment, ants

#: A walk's points, line and hop.
WALK_COLOR = QColor(0x28, 0xE0, 0xFF)

type Point = tuple[int, int]


def cased(marks: Sequence[Mark]) -> list[Mark]:
    """``marks`` each over a dark casing."""
    return [replace(mark, cased=True) for mark in marks]


def middle(pixel: Point) -> tuple[float, float]:
    """The middle of picture pixel ``pixel``, where a line through it runs."""
    return pixel[0] + 0.5, pixel[1] + 0.5


def point_box(pixel: Point, side: int) -> Box:
    """The box of a point's mark: ``side`` pixels each side of ``pixel``."""
    x, y = pixel
    return x - side, y - side, 2 * side + 1, 2 * side + 1


def walk_line(points: Sequence[Point]) -> tuple[Segment, ...]:
    """The segments from each of ``points`` to the next."""
    return tuple(
        Segment(middle(a), middle(b)) for a, b in zip(points, points[1:], strict=False)
    )


def line_marks(line: tuple[Segment, ...]) -> list[Mark]:
    """``line`` solid; nothing for no segments."""
    return [Mark((), WALK_COLOR, segments=line, cased=True)] if line else []


def hop_mark(start: Point, end: Point) -> Mark:
    """A dashed line from ``start`` to ``end``."""
    return Mark(
        (),
        WALK_COLOR,
        dashed=True,
        segments=(Segment(middle(start), middle(end)),),
        cased=True,
    )


def box_mark(box: Box) -> Mark:
    """The outline of ``box`` in the walk's color."""
    return Mark(boxed(box), WALK_COLOR, cased=True)


def point_marks(pixel: Point, side: int, selected: bool) -> list[Mark]:
    """A point's box, ``side`` pixels each side of ``pixel``: in the ants
    while ``selected``."""
    box = point_box(pixel, side)
    return cased(ants(boxed(box))) if selected else [box_mark(box)]
