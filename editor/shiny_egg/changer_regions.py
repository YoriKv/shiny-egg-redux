"""What reading the two kinds of changer for a level shares: their tables as
Save would leave them (:data:`sprite_rows`, :data:`layer1_rows`), and the
sweep of the camera past the ones a level places (:class:`Bands`), which
:mod:`shiny_egg.bg1_regions` and :mod:`shiny_egg.sprite_regions` make of their
words. ``docs/editor/rendering.md`` has the rule.

Below the level's model, which reads :mod:`shiny_egg.bg1_regions`: the kinds'
own models (:mod:`shiny_egg.sprite_graphics_changers`,
:mod:`shiny_egg.layer1_changers`) are above it. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from shiny_egg.level_snapshot import CELLS_TALL, CELLS_WIDE
from yi_tools import layer1_changer, sprite_graphics_changer
from yi_tools.changer_tables import ChangerError

if TYPE_CHECKING:
    from shiny_egg.workspace import Reads


class TableReader[T]:
    """Reads a kind of changer's table file as Save would leave it, by
    ``parse``: :class:`~yi_tools.changer_tables.ChangerError` for one
    that cannot be read, by the file's name and line. The last rows read are
    kept."""

    def __init__(self, file: PurePosixPath, parse: Callable[[str, str], T]) -> None:
        self._file, self._parse = Path(file), parse
        self._held: tuple[bytes, T] | None = None

    def __call__(self, reads: Reads) -> T:
        data = reads.read_file(self._file)
        held = self._held
        if held is not None and held[0] == data:
            return held[1]
        name = self._file.name
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ChangerError(f"{name}: {error}") from None
        rows = self._parse(text, name)
        self._held = data, rows
        return rows


#: Each kind's table, whatever the feature.
sprite_rows = TableReader(
    sprite_graphics_changer.TABLE_FILE, sprite_graphics_changer.parse
)
layer1_rows = TableReader(layer1_changer.TABLE_FILE, layer1_changer.parse)


class Bands[T]:
    """What is in effect at each cell of a level whose changers lie on
    ``cells``, entered at ``entrance``.

    The changers lie along one axis: vertical when they spread further down
    than across, else horizontal. From the entrance's position on it, the
    level's own hold out to the first changer on each side; past that, each
    changer's holds from it outward to the next. A subclass sweeps each of its
    words apart (:meth:`_swept`) and makes :attr:`bands` of them."""

    #: What is in effect at each row (vertical) or column.
    bands: tuple[T, ...]

    def __init__(
        self, cells: Iterable[tuple[int, int]], entrance: tuple[int, int]
    ) -> None:
        #: Whether the regions are bands of rows, not of columns.
        self.vertical = spread_down(cells)
        self._axis = 1 if self.vertical else 0
        self._start = entrance[self._axis]

    def _swept(
        self, placed: Iterable[tuple[tuple[int, int], int]], own: int
    ) -> list[int]:
        """The word in effect at each position along the axis, from
        ``placed``'s (cell, word) pairs in stream order, the level's ``own``
        at the entrance."""
        return swept(
            [(cell[self._axis], word) for cell, word in placed],
            own,
            self._start,
            CELLS_TALL if self.vertical else CELLS_WIDE,
        )

    def at(self, x: int, y: int) -> T:
        """What is in effect at cell ``x``, ``y``."""
        return self.bands[y if self.vertical else x]


def spread_down(cells: Iterable[tuple[int, int]]) -> bool:
    """Whether changers on ``cells`` lie along the rows: they spread further
    down than across."""
    cells = tuple(cells)
    if not cells:
        return False
    across, down = (max(axis) - min(axis) for axis in zip(*cells, strict=True))
    return down > across


def swept(
    placed: list[tuple[int, int]], header: int, start: int, length: int
) -> list[int]:
    """The value in effect at each position ``0 .. length - 1``, from
    ``placed``'s (position, value) pairs in stream order: ``header`` at
    ``start``. Up from it, each pair at or past ``start`` in ascending order
    takes every position at and past its own; down, each before ``start``
    in descending order every position at and before its own. Of two at one
    position, the later in the stream holds."""
    values = [header] * length
    up = sorted((pair for pair in placed if pair[0] >= start), key=lambda p: p[0])
    for position, value in up:
        values[position:] = [value] * (length - position)
    down = sorted((pair for pair in placed if pair[0] < start), key=lambda p: -p[0])
    for position, value in down:
        values[: position + 1] = [value] * (position + 1)
    return values
