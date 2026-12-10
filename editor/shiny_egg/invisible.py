"""Which object records the level's picture shows nothing of, and their
glyphs.

An object is stamped into Layer 1, the one plane objects write, and the
loader says which cells each record wrote (:attr:`LevelSnapshot.footprints`).
A record is **invisible** when none of the cells it wrote last has an opaque
pixel in the Layer 1 picture, or when it wrote none: an eraser's screen a
later record draws in does not show the eraser. A record later records wrote
over entirely is judged on all its cells, which show the later words.
``docs/editor/objects.md`` "Invisible objects".

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence

from shiny_egg.edit import Level
from shiny_egg.glyphs import object_glyph
from shiny_egg.level import CELL_SIDE
from shiny_egg.level_snapshot import drawn_row
from shiny_egg.marks import last_stamped
from shiny_egg.sprite_plane import Piece


def invisible(
    footprints: Sequence[Collection[int]], drawn: Callable[[int], bool]
) -> frozenset[int]:
    """The records, by index in stream order, none of whose cells draws an
    opaque pixel of Layer 1 by ``drawn``, a cell's
    (:meth:`shiny_egg.level.Layer1.draws`): of the cells in ``footprints``,
    those it stamped last, or all of them when later records stamped over
    every one. A record past the footprints, which a load that stopped off
    the grid did not reach, is not judged."""
    shown: list[list[int]] = [[] for _ in footprints]
    for index, record in last_stamped(footprints).items():
        shown[record].append(index)
    return frozenset(
        record
        for record, cells in enumerate(footprints)
        if not any(map(drawn, shown[record] or cells))
    )


def glyphs(document: Level, records: Collection[int]) -> tuple[Piece, ...]:
    """A glyph at the cell each of ``records``, uids, names, in stream
    order: its ID drawn whole, and the shape alone for the shrunk level."""
    return tuple(
        Piece(
            index,
            placed.object.x * CELL_SIDE,
            drawn_row(placed.object.y) * CELL_SIDE,
            object_glyph(placed.object.extended, placed.object.id),
            object_glyph(placed.object.extended, placed.object.id, digits=False),
            mark=True,
        )
        for index, placed in enumerate(document.placed)
        if placed.uid in records
    )
