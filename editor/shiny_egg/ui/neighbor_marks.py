"""A sprite's needs (:mod:`shiny_egg.sprite_neighbors`) as the canvas draws
them: a met need is a link from the sprite to what meets it, those cells or
that record ringed in the link's orange; an unmet required need rings the
cells where it was looked for in :data:`~shiny_egg.ui.canvas.WARNING`. An
unmet optional need, and one looked for in no cell, draws nothing.
``docs/editor/sprite-neighbors.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from shiny_egg.level import CELL_SIDE
from shiny_egg.marks import Box, boxed, middle, traced
from shiny_egg.sprite_neighbors import Need
from shiny_egg.ui.canvas import LINK, WARNING, Mark, Segment, ants, linked


def need_marks(
    box: Box, needs: Iterable[Need], record_box: Callable[[int], Box]
) -> list[Mark]:
    """The marks of ``needs``, those of the sprite whose outline is ``box``;
    ``record_box`` gives the outline of a record that meets one."""
    segments: list[Segment] = []
    rings: list[Mark] = []
    start = middle(box)
    for need in needs:
        if need.met:
            boxes = [
                (x * CELL_SIDE, y * CELL_SIDE, CELL_SIDE, CELL_SIDE)
                for x, y in need.cells
            ]
            boxes += (record_box(key) for key in need.records)
            for target in boxes:
                segments.append(Segment(start, middle(target)))
                rings += ants(boxed(target), LINK)
        elif need.required and need.cells:
            rings += ants(traced(set(need.cells), CELL_SIDE), WARNING)
    return [*linked(tuple(segments)), *rings] if segments else rings
