"""The geometry of what is drawn over a level: outlines traced round cells,
corners filled, what lies under a point, and which edge of a box a pointer
is on.

Whole numbers in and out, so all of it is tested without a display.
``docs/editor/editing.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from enum import Flag, auto
from typing import Literal

Side = Literal["top", "bottom", "left", "right"]

#: A box as x, y, width and height.
Box = tuple[int, int, int, int]


@dataclass(frozen=True)
class Edge:
    """A straight run of an outline. ``x`` and ``y`` are where it starts, on
    the grid's lines; it runs ``length`` to the right for a top or a bottom
    edge and down for a left or a right one. ``side`` is which side of the
    shape it closes, so a drawer can keep the line inside the shape."""

    x: int
    y: int
    length: int
    side: Side


@dataclass(frozen=True)
class Wedge:
    """A filled corner of ``box``: a right triangle whose legs run along the
    box's edges from the corner ``right`` and ``bottom`` name. Its size is
    the drawer's to choose, in the screen's pixels."""

    box: Box
    right: bool = False
    bottom: bool = False


def traced(cells: Iterable[tuple[int, int]], scale: int = 1) -> tuple[Edge, ...]:
    """The outline of a set of cells, holes included: every side of a cell
    that no other cell of the set shares, joined into runs and multiplied by
    ``scale``."""
    held = set(cells)
    runs: list[Edge] = []
    for side, (dx, dy), along in (
        ("top", (0, -1), 0),
        ("bottom", (0, 1), 0),
        ("left", (-1, 0), 1),
        ("right", (1, 0), 1),
    ):
        # A side by the line it lies on, then its place along that line.
        open_sides = sorted(
            (cell[1 - along] + (side in ("bottom", "right")), cell[along])
            for cell in held
            if (cell[0] + dx, cell[1] + dy) not in held
        )
        start = None
        for index, (line, at) in enumerate(open_sides):
            if start is None:
                start = at
            following = open_sides[index + 1] if index + 1 < len(open_sides) else None
            if following != (line, at + 1):
                x, y = (start, line) if along == 0 else (line, start)
                runs.append(Edge(x * scale, y * scale, (at + 1 - start) * scale, side))
                start = None
    return tuple(runs)


def rows(cells: Iterable[tuple[int, int]], scale: int = 1) -> tuple[Box, ...]:
    """A set of cells as boxes one cell tall, each a run of cells side by
    side, multiplied by ``scale``."""
    boxes: list[Box] = []
    for x, y in sorted(cells, key=lambda cell: (cell[1], cell[0])):
        if boxes and boxes[-1][1] == y and boxes[-1][0] + boxes[-1][2] == x:
            boxes[-1] = (boxes[-1][0], y, boxes[-1][2] + 1, 1)
        else:
            boxes.append((x, y, 1, 1))
    return tuple(tuple(part * scale for part in box) for box in boxes)


def last_stamped[T](footprints: Sequence[Iterable[T]]) -> dict[T, int]:
    """Each cell of ``footprints``, every record's cells in the order they
    were stamped, and the index of the record that stamped it last."""
    last: dict[T, int] = {}
    for index, cells in enumerate(footprints):
        for cell in cells:
            last[cell] = index
    return last


def shown_and_buried[T](
    footprints: Sequence[Iterable[T]], records: Collection[int]
) -> tuple[set[T], set[T]]:
    """Of the cells ``records`` stamped, the ones one of them stamped last
    and the ones a later record stamped over. ``footprints`` is every
    record's cells in the order they were stamped, ``records`` indexes into
    it."""
    last = last_stamped(footprints)
    shown, buried = set(), set()
    for cell, index in last.items():
        if index in records:
            shown.add(cell)
    for index in records:
        if index < len(footprints):
            buried.update(cell for cell in footprints[index] if cell not in shown)
    return shown, buried


def boxed(box: Box) -> tuple[Edge, ...]:
    """The four edges of ``box``."""
    x, y, width, height = box
    return (
        Edge(x, y, width, "top"),
        Edge(x, y + height, width, "bottom"),
        Edge(x, y, height, "left"),
        Edge(x + width, y, height, "right"),
    )


def bounds(cells: Collection[tuple[int, int]]) -> Box:
    """The smallest box holding every cell of a set that has one."""
    left = min(x for x, _ in cells)
    top = min(y for _, y in cells)
    return (
        left,
        top,
        max(x for x, _ in cells) - left + 1,
        max(y for _, y in cells) - top + 1,
    )


def spanned(a: tuple[int, int], b: tuple[int, int]) -> Box:
    """The box with ``a`` and ``b`` at opposite corners, both inside it."""
    left, top = min(a[0], b[0]), min(a[1], b[1])
    return left, top, abs(a[0] - b[0]) + 1, abs(a[1] - b[1]) + 1


def overlapping(a: Box, b: Box) -> bool:
    """Whether two boxes share a pixel."""
    return (
        a[0] < b[0] + b[2]
        and b[0] < a[0] + a[2]
        and a[1] < b[1] + b[3]
        and b[1] < a[1] + a[3]
    )


def moved(box: Box, by: tuple[int, int]) -> Box:
    """``box`` moved ``by``, across and down, in its own units."""
    x, y, width, height = box
    return x + by[0], y + by[1], width, height


def middle(box: Box) -> tuple[float, float]:
    """The point at the centre of ``box``."""
    x, y, width, height = box
    return x + width / 2, y + height / 2


def touching(cells: Iterable[tuple[int, int]], box: Box) -> bool:
    """Whether any cell of the set is inside ``box``."""
    x, y, width, height = box
    return any(x <= cx < x + width and y <= cy < y + height for cx, cy in cells)


def next_in_stack[T](stack: Sequence[T], selected: Collection[T]) -> T:
    """What a click on ``stack``, everything under a point from the top down,
    takes: the top when nothing there is selected, else the one under the
    first selected, round to the top again."""
    for index, thing in enumerate(stack):
        if thing in selected:
            return stack[(index + 1) % len(stack)]
    return stack[0]


class Grip(Flag):
    """The edges of a box a pointer can pull."""

    LEFT = auto()
    RIGHT = auto()
    TOP = auto()
    BOTTOM = auto()


def reaching(box: Box, grip: Grip, reach: tuple[int, int]) -> Box:
    """``box`` with the edges ``grip`` holds moved ``reach``, across and
    down. An edge pulled through the other comes out the far side."""
    left, top, width, height = box
    right, bottom = left + width - 1, top + height - 1
    across, down = reach
    if grip & Grip.RIGHT:
        right += across
    elif grip & Grip.LEFT:
        left += across
    if grip & Grip.BOTTOM:
        bottom += down
    elif grip & Grip.TOP:
        top += down
    return spanned((left, top), (right, bottom))


#: How near an edge the pointer has to be, in pixels of the screen.
GRIP_REACH = 6


def grip_at(
    point: tuple[int, int],
    box: Box,
    across: bool,
    down: bool,
    scale: float,
    most: int,
) -> Grip:
    """Which edges of ``box`` the picture pixel ``point`` is on: its left and
    right ones when ``across``, its top and bottom ones when ``down``. Both
    of a corner's. ``scale`` is screen pixels a picture pixel, and the reach
    is never over ``most`` picture pixels nor a quarter of the box, so a small
    box keeps a middle to be dragged by."""
    x, y, width, height = box
    reach = max(1, min(most, round(GRIP_REACH / scale)))
    px, py = point
    grip = Grip(0)
    if across and y - reach <= py < y + height + reach:
        near = min(reach, max(1, width // 4))
        if abs(px - (x + width - 1)) < near:
            grip |= Grip.RIGHT
        elif abs(px - x) < near:
            grip |= Grip.LEFT
    if down and x - reach <= px < x + width + reach:
        near = min(reach, max(1, height // 4))
        if abs(py - (y + height - 1)) < near:
            grip |= Grip.BOTTOM
        elif abs(py - y) < near:
            grip |= Grip.TOP
    return grip
