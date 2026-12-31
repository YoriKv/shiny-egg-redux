"""Import Image's Detail: distinct cells alike enough drawn by one of them,
so a picture with more cells than the layer's characters hold still fits.

Detail is a tolerance (:func:`tolerance`): at 100 nothing merges; below it,
two cells merge where their difference is within the tolerance, which grows
as Detail falls, and at 0 every cell merges with every other it can.

- **The difference** between two cells (:meth:`Likeness.distance`), under
  the orientation that makes it least, is the larger of the two ways of
  drawing one with the other's indexes: each cell's pixels in the colors of
  the rows its words draw it with, the summed
  :func:`~shiny_egg.graphics_png.redmean` between what it draws and what the
  other's indexes would draw there, averaged over its words and over its
  opaque pixels. Cells whose transparent pixels differ never merge.
- **The merges** (:func:`merges`) are agglomerative, the most alike first,
  a group measured by the cell standing for it, the one of its heaviest
  part (the most words); candidate pairs are pruned by a signature of each
  cell (its mean color and the contrast between its halves) compared with
  its neighbors in brightness. A merge's level is the largest difference
  up to it, so a tolerance cuts a prefix of them and a lower Detail never
  keeps more cells.
- **A group is drawn by its medoid** (:meth:`Likeness.groups`): the member
  that draws every member's words with the least total difference, among
  its heaviest members; never an average, which would blur and add colors.

Knows no project and imports only the standard library and shiny_egg's
Qt-free modules; ``docs/editor/image-import.md`` is the design.
"""

from __future__ import annotations

import heapq
import math
from bisect import bisect_right
from collections import Counter
from collections.abc import Mapping, Sequence

from shiny_egg.graphics_png import Color, redmean
from shiny_egg.image_import_pack import ORIENTATIONS, oriented
from shiny_egg.stoppable import checked, checkpoint

#: The most Detail, at which nothing merges.
LOSSLESS = 100
#: The mean :func:`~shiny_egg.graphics_png.redmean` a pixel may differ by,
#: at Detail 50; the tolerance grows with the square of
#: ``(100 - detail) / detail``.
TOLERANCE_AT_HALF = 1500
#: How many cells either side in order of brightness a cell's signature is
#: compared with, and how many of the nearest of them are measured.
WINDOW = 32
NEIGHBORS = 6
#: How many of a group's heaviest members are tried as its medoid.
MEDOID_TRIES = 8


def tolerance(detail: int) -> float:
    """The difference two cells may have and merge at ``detail``, 0 to
    100: none at 100, any at 0."""
    if detail == 0:
        return math.inf
    return TOLERANCE_AT_HALF * ((LOSSLESS - detail) / detail) ** 2


class Likeness:
    """How alike the distinct cells ``distinct`` are, each drawn by the
    words counted in ``uses`` (a row's value: how many words draw the cell
    with it), in ``rows``' colors by value. The cells are square, of one
    size."""

    def __init__(
        self,
        distinct: Sequence[bytes],
        uses: Sequence[Counter[int]],
        rows: Mapping[int, Sequence[Color]],
    ) -> None:
        self.count = len(distinct)
        #: A cell's pixels.
        self.area = len(distinct[0])
        self.uses = [tuple(sorted(counts.items())) for counts in uses]
        self.weights = [sum(counts.values()) for counts in uses]
        self._tables = {value: _table(colors) for value, colors in rows.items()}
        self._shifted = [
            int.from_bytes(bytes(index << 4 for index in pixels), "big")
            for pixels in checked(distinct)
        ]
        self._turned = [
            [
                int.from_bytes(oriented(pixels, h_flip, v_flip), "big")
                for h_flip, v_flip in ORIENTATIONS
            ]
            for pixels in checked(distinct)
        ]
        self._masks = [
            [_mask(oriented(pixels, h_flip, v_flip)) for h_flip, v_flip in ORIENTATIONS]
            for pixels in checked(distinct)
        ]
        self._opaque = [len(pixels) - pixels.count(0) for pixels in distinct]
        self._signatures = [
            _signature(pixels, rows[max(counts, key=lambda v: (counts[v], -v))])
            for pixels, counts in zip(checked(distinct), uses, strict=True)
        ]
        self._medoids: dict[tuple[int, ...], tuple[int, dict[int, int]]] = {}
        self.merges = _merged(self)
        self._levels = [level for level, _, _ in self.merges]

    def _sums(self, cell: int, other: int, turn: int) -> dict[int, int]:
        """The summed difference of ``cell``'s pixels from ``other``'s
        turned by ``turn`` (an :data:`ORIENTATIONS` index), by each row
        either draws with."""
        keys = (self._shifted[cell] | self._turned[other][turn]).to_bytes(
            self.area, "big"
        )
        return {
            value: sum(map(self._tables[value].__getitem__, keys))
            for value, _ in (*self.uses[cell], *self.uses[other])
        }

    def cost(self, cell: int, other: int, turn: int) -> int:
        """What drawing ``cell``'s words with ``other``'s indexes turned by
        ``turn`` differs by, summed over the words and the pixels; ``-1``
        where their transparent pixels differ."""
        if self._masks[cell][0] != self._masks[other][turn]:
            return -1
        sums = self._sums(cell, other, turn)
        return sum(sums[value] * count for value, count in self.uses[cell])

    def distance(self, one: int, other: int) -> tuple[float, int]:
        """How much ``one`` and ``other`` differ, under the orientation of
        ``other`` (an :data:`ORIENTATIONS` index) that differs least; the
        lowest index among equals. Only cells of one candidate class
        (:func:`_candidates`) are measured: some orientation gives them the
        same transparent pixels, and neither is the blank cell."""
        found = (math.inf, 0)
        opaque = self._opaque[one]
        for turn in range(len(ORIENTATIONS)):
            if self._masks[one][0] != self._masks[other][turn]:
                continue
            sums = self._sums(one, other, turn)
            mine = sum(sums[v] * n for v, n in self.uses[one]) / self.weights[one]
            theirs = sum(sums[v] * n for v, n in self.uses[other]) / self.weights[other]
            found = min(found, (max(mine, theirs) / opaque, turn))
        return found

    def within(self, limit: float) -> int:
        """How many of :attr:`merges` are within ``limit``: the first so
        many, leaving that many fewer groups than cells."""
        return bisect_right(self._levels, limit)

    def groups(self, merged: int) -> list[tuple[int, int]]:
        """Each cell as drawn once the first ``merged`` merges are made:
        the cell that draws it and that cell's orientation, an
        :data:`ORIENTATIONS` index, which makes it line up with this one."""
        parent = list(range(self.count))
        for _, one, other in self.merges[:merged]:
            parent[_root(parent, one)] = _root(parent, other)
        members: dict[int, list[int]] = {}
        for cell in range(self.count):
            members.setdefault(_root(parent, cell), []).append(cell)
        drawn = [(cell, 0) for cell in range(self.count)]
        for group in members.values():
            if len(group) < 2:
                continue
            medoid, turns = self._medoid(tuple(group))
            for cell in group:
                drawn[cell] = (medoid, turns[cell])
        return drawn

    def _medoid(self, group: tuple[int, ...]) -> tuple[int, dict[int, int]]:
        """The member of ``group`` that draws all their words with the
        least total cost, tried among the :data:`MEDOID_TRIES` heaviest,
        the lowest among equals; and each member's orientation of it."""
        held = self._medoids.get(group)
        if held is not None:
            return held
        tries = sorted(group, key=lambda cell: (-self.weights[cell], cell))
        best: tuple[float, int, dict[int, int]] | None = None
        for medoid in sorted(tries[:MEDOID_TRIES]):
            total, turns = 0, {}
            for cell in checked(group):
                if cell == medoid:
                    turns[cell] = 0
                    continue
                costs = [
                    (spent, turn)
                    for turn in range(len(ORIENTATIONS))
                    if (spent := self.cost(cell, medoid, turn)) >= 0
                ]
                spent, turns[cell] = min(costs)
                total += spent
                if best is not None and total >= best[0]:
                    break
            else:
                if best is None or total < best[0]:
                    best = (total, medoid, turns)
        assert best is not None
        found = self._medoids[group] = (best[1], best[2])
        return found


def _table(colors: Sequence[Color]) -> list[int]:
    """The difference of each two of ``colors`` by index, a 16x16 table
    read at ``first << 4 | second``; 0 past the row's colors."""
    out = [0] * 256
    for one, a in enumerate(colors):
        for other, b in enumerate(colors):
            out[one << 4 | other] = redmean(a, b)
    return out


def _mask(pixels: bytes) -> int:
    """Which of ``pixels`` are opaque, as bits."""
    return int.from_bytes(bytes(1 if index else 0 for index in pixels), "big")


def _signature(pixels: bytes, colors: Sequence[Color]) -> tuple[float, ...]:
    """What prunes the candidates, the same in every orientation: the mean
    red, green and blue of the opaque pixels in ``colors``, and the
    brightness between the top and bottom halves, the left and right, and
    the diagonals."""
    side = math.isqrt(len(pixels))
    half = side // 2
    sums = [[0, 0, 0, 0] for _ in range(4)]
    for at, index in enumerate(pixels):
        if index:
            quarter = sums[(at // side >= half) * 2 + (at % side >= half)]
            red, green, blue = colors[index]
            quarter[0] += red
            quarter[1] += green
            quarter[2] += blue
            quarter[3] += 1
    total = sum(quarter[3] for quarter in sums) or 1
    mean = [sum(quarter[c] for quarter in sums) / total for c in range(3)]
    light = [(2 * q[0] + 4 * q[1] + q[2]) / 7 / q[3] if q[3] else 0.0 for q in sums]
    return (
        *mean,
        abs(light[0] + light[1] - light[2] - light[3]) / 2,
        abs(light[0] + light[2] - light[1] - light[3]) / 2,
        abs(light[0] + light[3] - light[1] - light[2]) / 2,
    )


def _root(parent: list[int], cell: int) -> int:
    while parent[cell] != cell:
        parent[cell] = parent[parent[cell]]
        cell = parent[cell]
    return cell


def _candidates(likeness: Likeness) -> set[tuple[int, int]]:
    """The pairs of cells measured: those of the same transparent pixels in
    some orientation, each cell with its :data:`NEIGHBORS` nearest by
    signature among :data:`WINDOW` either side in order of brightness, and
    with the next in that order."""
    classes: dict[int, list[int]] = {}
    for cell in range(likeness.count):
        classes.setdefault(min(likeness._masks[cell]), []).append(cell)
    signatures = likeness._signatures
    pairs: set[tuple[int, int]] = set()
    for cells in classes.values():
        cells.sort(key=lambda cell: (sum(signatures[cell][:3]), cell))
        near: dict[int, list[tuple[float, int]]] = {cell: [] for cell in cells}
        for at, cell in enumerate(checked(cells)):
            mine = signatures[cell]
            for other in cells[at + 1 : at + 1 + WINDOW]:
                apart = sum(
                    (a - b) ** 2 for a, b in zip(mine, signatures[other], strict=True)
                )
                near[cell].append((apart, other))
                near[other].append((apart, cell))
            if at + 1 < len(cells):
                pairs.add(_pair(cell, cells[at + 1]))
        for cell, found in near.items():
            for _, other in sorted(found)[:NEIGHBORS]:
                pairs.add(_pair(cell, other))
    return pairs


def _pair(one: int, other: int) -> tuple[int, int]:
    return (one, other) if one < other else (other, one)


def _merged(likeness: Likeness) -> tuple[tuple[float, int, int], ...]:
    """Every merge, in order: its level and the two cells standing for the
    groups merged. A group is measured by the cell standing for it, which
    is the heavier group's when two merge (the lower cell among equals);
    a pair measured before either group changed is measured again."""
    count = likeness.count
    weights = list(likeness.weights)
    parent = list(range(count))
    standing = list(range(count))
    measured: dict[tuple[int, int], float] = {}

    def apart(one: int, other: int) -> float:
        pair = _pair(one, other)
        found = measured.get(pair)
        if found is None:
            found = measured[pair] = likeness.distance(*pair)[0]
        return found

    heap = [
        (apart(one, other), one, other)
        for one, other in checked(sorted(_candidates(likeness)))
    ]
    heapq.heapify(heap)
    merges = []
    level = 0.0
    while heap:
        checkpoint()
        found, one, other = heapq.heappop(heap)
        first, second = _root(parent, one), _root(parent, other)
        if first == second:
            continue
        if standing[first] != one or standing[second] != other:
            one, other = _pair(standing[first], standing[second])
            heapq.heappush(heap, (apart(one, other), one, other))
            continue
        level = max(level, found)
        merges.append((level, one, other))
        keep, gone = (
            (first, second)
            if (weights[first], -standing[first])
            >= (weights[second], -standing[second])
            else (second, first)
        )
        parent[gone] = keep
        weights[keep] += weights[gone]
    return tuple(merges)
