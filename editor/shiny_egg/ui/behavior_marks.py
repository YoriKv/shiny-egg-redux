"""A sprite's behaviour marks (:mod:`shiny_egg.sprite_behavior`) as the
canvas draws them: one look per kind, in :data:`~shiny_egg.ui.canvas.BEHAVIOUR`.

- a zone: a dashed rectangle over a faint wash, with no bottom edge when it
  runs to the level's bottom;
- an extent: a line with a stop across each end;
- a ring: a dashed circle;
- a ghost: a hollow box.

Each has a short label hung inside its top-left corner, with the mark's
width as its room, so it is left out where the zoom gives it none.
``docs/editor/sprite-behavior.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from math import cos, pi, sin

from shiny_egg.marks import Edge, boxed
from shiny_egg.sprite_behavior import Extent, Ghost, Mark, Ring, Zone
from shiny_egg.ui.canvas import (
    BEHAVIOUR,
    BEHAVIOUR_FILL,
    LINE,
    Label,
    Segment,
    Tint,
)
from shiny_egg.ui.canvas import Mark as Drawn

#: How far an extent's end stop reaches either side of its line, in picture
#: pixels.
STOP = 4
#: The straight pieces a ring is drawn in.
RING_SIDES = 64


@dataclass(frozen=True)
class Drawing:
    """What the canvas is handed for some behaviour marks."""

    marks: tuple[Drawn, ...] = ()
    tints: tuple[Tint, ...] = ()
    labels: tuple[Label, ...] = ()


def _dashed(edges: tuple[Edge, ...] = (), segments: tuple[Segment, ...] = ()):
    return (
        Drawn(edges, LINE, segments=segments),
        Drawn(edges, BEHAVIOUR, dashed=True, segments=segments),
    )


def drawing(marks: Iterable[Mark]) -> Drawing:
    """``marks`` as lines, washes and labels."""
    drawn: list[Drawn] = []
    tints: list[Tint] = []
    labels: list[Label] = []
    for mark in marks:
        if isinstance(mark, Zone):
            x, y, width, height = mark.box
            edges = boxed(mark.box)
            if mark.open_below:
                edges = tuple(edge for edge in edges if edge.side != "bottom")
            drawn += _dashed(edges)
            tints.append(Tint((mark.box,), BEHAVIOUR_FILL))
            labels.append(Label((x, y), mark.label, room=width, key=mark))
        elif isinstance(mark, Extent):
            (x0, y0), (x1, y1) = mark.start, mark.end
            across = y0 == y1
            stops = tuple(
                Segment((x, y - STOP), (x, y + STOP))
                if across
                else Segment((x - STOP, y), (x + STOP, y))
                for x, y in (mark.start, mark.end)
            )
            line = Segment((x0, y0), (x1, y1))
            drawn.append(Drawn((), BEHAVIOUR, segments=(line, *stops), cased=True))
            corner = (x0, y0 + STOP) if across else (x0 + STOP, y0)
            room = x1 - x0 if across else y1 - y0
            labels.append(Label(corner, mark.label, room=room, key=mark))
        elif isinstance(mark, Ring):
            (cx, cy), r = mark.centre, mark.radius
            points = [
                (
                    cx + r * cos(2 * pi * i / RING_SIDES),
                    cy + r * sin(2 * pi * i / RING_SIDES),
                )
                for i in range(RING_SIDES + 1)
            ]
            sides = tuple(
                Segment(a, b) for a, b in zip(points, points[1:], strict=False)
            )
            drawn += _dashed(segments=sides)
            labels.append(Label((cx - r, cy - r), mark.label, room=2 * r, key=mark))
        elif isinstance(mark, Ghost):
            x, y, width, _ = mark.box
            drawn.append(Drawn(boxed(mark.box), BEHAVIOUR, cased=True))
            labels.append(Label((x, y), mark.label, room=width, key=mark))
        else:
            raise TypeError(f"no drawing for {mark!r}")
    return Drawing(tuple(drawn), tuple(tints), tuple(labels))
