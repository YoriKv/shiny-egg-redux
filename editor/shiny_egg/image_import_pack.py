"""Import Image's packer: the distinct cells of a layer laid in its
character sheets so that 16x16 cells share characters where they can.

A tilemap word's tile ``N`` draws the cell ``N``, ``N+1``, ``N+16``,
``N+17`` (``docs/yi/layer-characters.md``), so cells may overlap in the
16-wide sheet: a cell at ``N`` and one at ``N+1`` share a column of two
characters, one at ``N+16`` a row of two, one at ``N+17`` one character.
The layer's files are one run of tile numbers, every window of it a
possible cell; a window at column 15 runs on into the next row, as the
hardware's sum does, and none starts in the last row, whose ``N+16`` is
past the layer's characters.

:func:`pack` is the whole packer. It lays cells greedily, the one that
costs the fewest new characters first: each cell may be stored in any of
its four orientations, the word's flips putting it right, and a cell that
shares nothing takes the first free 2x2 window. Where that leaves a cell
out and a block of its own for every cell would not, blocks are used; where
blocks do not fit either and it leaves out few, the laying is planned again
by ruin and recreate (:meth:`_Sheet.planned`). An 8x8 cell is one
character, and shares nothing: each distinct cell takes the lowest free
tile number (:func:`_characters_laid`).
Knows no project and imports only the standard library and shiny_egg's
Qt-free modules; ``docs/editor/image-import.md`` is the design.
"""

from __future__ import annotations

import heapq
import random
from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from math import isqrt
from typing import TYPE_CHECKING

from shiny_egg.graphics_layouts import CHARACTER_SIDE, COLUMNS
from shiny_egg.stoppable import checked, checkpoint

if TYPE_CHECKING:
    from shiny_egg.image_import import LayerSpec

#: A level layer's cell's side in pixels: a tilemap word draws 2x2
#: characters. A layer of 8x8 cells draws one.
CELL = 2 * CHARACTER_SIDE
#: Where each of a cell's characters lies from its top-left one in the
#: sheet: top-left, top-right, bottom-left, bottom-right.
CORNERS = (0, 1, COLUMNS, COLUMNS + 1)
#: The ways a cell may be stored, as a word's h-flip and v-flip.
ORIENTATIONS = ((False, False), (True, False), (False, True), (True, True))
#: A character slot no character is in yet, and one that may not be written.
_FREE = -1
_RESERVED = -2
#: What a window costs that cannot take the cell.
_NEVER = 5
#: What a cell sharing nothing costs: a window of its own.
_ALONE = 4
#: The most of its cells the greedy laying may leave out for the cells to
#: be planned again: past it a few steps cannot make room, and fit's search
#: is spared the time.
PLAN_SHORT = 0.1
#: The steps of ruin and recreate a plan takes at most.
PLAN_STEPS = 400


def h_flipped(pixels: bytes) -> bytes:
    """``pixels``, a square cell's, row-major, mirrored across."""
    side = isqrt(len(pixels))
    return b"".join(pixels[y : y + side][::-1] for y in range(0, len(pixels), side))


def v_flipped(pixels: bytes) -> bytes:
    """``pixels``, a square cell's, row-major, mirrored down."""
    side = isqrt(len(pixels))
    return b"".join(pixels[y : y + side] for y in range(len(pixels) - side, -1, -side))


def oriented(pixels: bytes, h_flip: bool, v_flip: bool) -> bytes:
    """``pixels``, a square cell's, flipped as a word with these flips draws
    them."""
    if h_flip:
        pixels = h_flipped(pixels)
    return v_flipped(pixels) if v_flip else pixels


@dataclass(frozen=True)
class Laid:
    """The distinct cells laid in the layer's files: each file's bytes at
    its full length, unused characters 0; each cell's tile number, its
    top-left character; the flips it is stored with, which the words that
    draw it add to theirs; the characters written, and the tile numbers
    they were written at, in order."""

    sheets: tuple[bytes, ...]
    tiles: tuple[int, ...]
    flips: tuple[tuple[bool, bool], ...]
    characters: int
    written: tuple[int, ...]


@dataclass(frozen=True)
class TooMany:
    """The cells do not fit the layer's characters: how many they took laid
    in a sheet long enough."""

    needed: int


def pack(
    distinct: Sequence[bytes], spec: LayerSpec, reserved: Collection[int] = ()
) -> Laid | TooMany:
    """``distinct``, each a cell's pixels, laid in ``spec``'s files with
    characters shared where cells overlap, never writing a tile number of
    ``reserved`` nor reading one for a cell. Where the shared laying leaves
    a cell out and a 2x2 block of its own for each would not, blocks; where
    blocks do not fit either and it leaves out few, it is planned again
    (:meth:`_Sheet.planned`). A layer of 8x8 cells takes
    :func:`_characters_laid`. Deterministic."""
    first, length, blocked = _span(spec, reserved)
    if spec.cell == CHARACTER_SIDE:
        return _characters_laid(distinct, spec, first, length, blocked)
    characters, shapes = _shapes(distinct)
    slots, at = min(
        (_laid(shapes, length, blocked, roomy) for roomy in (False, True)),
        key=lambda laid: (laid[1].count(None), sum(slot >= 0 for slot in laid[0])),
    )
    if None in at:
        blocks = _blocks(len(distinct), length, blocked)
        if blocks is not None:
            at = [(place, 0) for place in blocks]
            slots = [_RESERVED if n in blocked else _FREE for n in range(length)]
            for cell, (place, _) in enumerate(at):
                for corner, character in zip(CORNERS, shapes[cell][0][1], strict=True):
                    slots[place + corner] = character
        elif at.count(None) <= PLAN_SHORT * len(distinct):
            slots, at = _Sheet(shapes, slots, at).planned()
    if None in at:
        room = length + _ALONE * len(distinct) + 2 * COLUMNS
        spilled, _ = _laid(shapes, room - room % COLUMNS, blocked, False)
        return TooMany(sum(slot >= 0 for slot in spilled))
    written = tuple(first + n for n, slot in enumerate(slots) if slot >= 0)
    return Laid(
        _sheets(slots, characters, spec),
        tuple(first + place for place, _ in at),
        tuple(
            ORIENTATIONS[shapes[cell][choice][0]] for cell, (_, choice) in enumerate(at)
        ),
        len(written),
        written,
    )


def _characters_laid(
    distinct: Sequence[bytes],
    spec: LayerSpec,
    first: int,
    length: int,
    blocked: frozenset[int],
) -> Laid | TooMany:
    """``distinct``, each an 8x8 cell's pixels and so a character, at the
    lowest free tile numbers of the run in order, as stored: the cut has
    already made a cell flipped another's that one."""
    free = [n for n in range(length) if n not in blocked]
    if len(distinct) > len(free):
        return TooMany(len(distinct))
    slots = [_FREE] * length
    for cell, place in enumerate(free[: len(distinct)]):
        slots[place] = cell
    written = tuple(first + place for place in free[: len(distinct)])
    return Laid(
        _sheets(slots, distinct, spec),
        written,
        ((False, False),) * len(distinct),
        len(distinct),
        written,
    )


def blocks_held(spec: LayerSpec, reserved: Collection[int] = ()) -> int:
    """How many cells :func:`pack` holds whatever they are: a 2x2 block
    each, clear of ``reserved``; for 8x8 cells, a tile number each."""
    _, length, blocked = _span(spec, reserved)
    if spec.cell == CHARACTER_SIDE:
        return length - len(blocked)
    return len(_free_blocks(length, blocked))


def _span(
    spec: LayerSpec, reserved: Collection[int]
) -> tuple[int, int, frozenset[int]]:
    """The first tile number of ``spec``'s files, how many follow it, the
    files one run of tile numbers, and the slots of that run ``reserved``
    holds, counted from its first."""
    first = spec.sheets[0][0]
    end = first
    for start, count in spec.sheets:
        if start != end:
            raise ValueError(f"{spec.name}'s files are not one run of tile numbers")
        end += count
    length = end - first
    blocked = frozenset(tile - first for tile in reserved if 0 <= tile - first < length)
    return first, length, blocked


type _Quad = tuple[int, int, int, int]


def _shapes(
    distinct: Sequence[bytes],
) -> tuple[list[bytes], list[list[tuple[int, _Quad]]]]:
    """Every character the cells draw, and each cell's orientations as its
    four characters' numbers: ``(orientation, characters)``, an orientation
    a :data:`ORIENTATIONS` index, those drawing the same characters once."""
    numbers: dict[bytes, int] = {}
    characters: list[bytes] = []
    shapes = []
    for pixels in checked(distinct):
        ways: list[tuple[int, _Quad]] = []
        for choice, (h_flip, v_flip) in enumerate(ORIENTATIONS):
            turned = oriented(pixels, h_flip, v_flip)
            quad = []
            for top, left in ((0, 0), (0, 8), (8, 0), (8, 8)):
                character = b"".join(
                    turned[(top + y) * CELL + left : (top + y) * CELL + left + 8]
                    for y in range(CHARACTER_SIDE)
                )
                number = numbers.get(character)
                if number is None:
                    number = numbers[character] = len(characters)
                    characters.append(character)
                quad.append(number)
            if all(quad != held for _, held in ways):
                ways.append((choice, (quad[0], quad[1], quad[2], quad[3])))
        shapes.append(ways)
    return characters, shapes


def _laid(
    shapes: Sequence[Sequence[tuple[int, _Quad]]],
    length: int,
    blocked: frozenset[int],
    roomy: bool,
) -> tuple[list[int], list[tuple[int, int] | None]]:
    """The cells laid in ``length`` slots greedily: the cell that costs
    the fewest new characters goes first, its window and orientation the
    cheapest, the lowest place among equals; a cell sharing nothing takes
    the first free window, or, ``roomy``, the free window with the most
    free slots around it, where the cells sharing with it find room on
    every side. Each slot's character (or :data:`_FREE`), and each cell's
    place and orientation index, ``None`` where none was left."""
    last = length - COLUMNS - 2
    slots = [_RESERVED if n in blocked else _FREE for n in range(length)]
    where: dict[int, list[int]] = defaultdict(list)
    holders: dict[int, list[tuple[int, int, int]]] = defaultdict(list)
    shares: defaultdict[int, int] = defaultdict(int)
    for cell, ways in enumerate(shapes):
        for way, (_, quad) in enumerate(ways):
            for corner, character in enumerate(quad):
                holders[character].append((cell, way, corner))
                shares[character] += 1
    # The cells whose characters most others draw go first, so the cells
    # sharing with them find their windows still free.
    rank = sorted(
        range(len(shapes)),
        key=lambda cell: (
            -sum(shares[c] for _, quad in shapes[cell] for c in quad),
            cell,
        ),
    )
    order = {cell: n for n, cell in enumerate(rank)}
    best: list[tuple[int, int, int]] = [(_ALONE, 0, 0)] * len(shapes)
    at: list[tuple[int, int] | None] = [None] * len(shapes)
    heap = [(_ALONE, order[cell], cell) for cell in range(len(shapes))]
    heapq.heapify(heap)
    fresh = 0

    def cost(place: int, quad: _Quad) -> int:
        spent = 0
        for corner, character in zip(CORNERS, quad, strict=True):
            held = slots[place + corner]
            if held == _FREE:
                spent += 1
            elif held != character:
                return _NEVER
        return spent

    def cheapest(cell: int) -> tuple[int, int, int]:
        found = (_ALONE, 0, 0)
        for way, (_, quad) in enumerate(shapes[cell]):
            for corner, character in enumerate(quad):
                for slot in where.get(character, ()):
                    place = slot - CORNERS[corner]
                    if 0 <= place <= last:
                        spent = cost(place, quad)
                        if spent < _ALONE and (spent, place, way) < found:
                            found = (spent, place, way)
        return found

    while heap:
        checkpoint()
        spent, _, cell = heapq.heappop(heap)
        if at[cell] is not None:
            continue
        held, place, way = best[cell]
        if held < _ALONE:
            now = cost(place, shapes[cell][way][1])
            if now == _NEVER:
                best[cell] = cheapest(cell)
                heapq.heappush(heap, (best[cell][0], order[cell], cell))
                continue
            if now > spent:
                best[cell] = (now, place, way)
                heapq.heappush(heap, (now, order[cell], cell))
                continue
        else:
            while fresh <= last and any(
                slots[fresh + corner] != _FREE for corner in CORNERS
            ):
                fresh += 1
            if fresh > last:
                continue
            place, way = fresh, 0
            if roomy:
                place = max(
                    (
                        start
                        for start in range(fresh, last + 1)
                        if all(slots[start + corner] == _FREE for corner in CORNERS)
                    ),
                    key=lambda start: (_room(slots, start), -start),
                )
        at[cell] = (place, way)
        for corner, character in zip(CORNERS, shapes[cell][way][1], strict=True):
            slot = place + corner
            if slots[slot] != _FREE:
                continue
            slots[slot] = character
            where[character].append(slot)
            for other, other_way, other_corner in holders[character]:
                if at[other] is not None:
                    continue
                start = slot - CORNERS[other_corner]
                if not 0 <= start <= last:
                    continue
                found = cost(start, shapes[other][other_way][1])
                if found < _ALONE and (found, start, other_way) < best[other]:
                    best[other] = (found, start, other_way)
                    heapq.heappush(heap, (found, order[other], other))
    return slots, at


class _Sheet:
    """A laying being planned again: each slot's character, how many laid
    cells read it, the slots holding each character, and each cell's place
    and orientation index, ``None`` where it is left out."""

    def __init__(
        self,
        shapes: Sequence[Sequence[tuple[int, _Quad]]],
        slots: Sequence[int],
        at: Sequence[tuple[int, int] | None],
    ) -> None:
        self.shapes = shapes
        self.slots = [_RESERVED if slot == _RESERVED else _FREE for slot in slots]
        self.last = len(slots) - COLUMNS - 2
        self.reads = [0] * len(slots)
        self.where: defaultdict[int, set[int]] = defaultdict(set)
        self.at: list[tuple[int, int] | None] = [None] * len(shapes)
        self.used = 0
        for cell, held in enumerate(at):
            if held is not None:
                self.put(cell, *held)

    def put(self, cell: int, place: int, way: int) -> None:
        for corner, character in zip(CORNERS, self.shapes[cell][way][1], strict=True):
            slot = place + corner
            if not self.reads[slot]:
                self.slots[slot] = character
                self.where[character].add(slot)
                self.used += 1
            self.reads[slot] += 1
        self.at[cell] = (place, way)

    def take(self, cell: int) -> None:
        held = self.at[cell]
        assert held is not None
        for corner in CORNERS:
            slot = held[0] + corner
            self.reads[slot] -= 1
            if not self.reads[slot]:
                self.where[self.slots[slot]].discard(slot)
                self.slots[slot] = _FREE
                self.used -= 1
        self.at[cell] = None

    def cheapest(self, cell: int) -> tuple[int, int, int] | None:
        """Where ``cell`` costs the fewest new characters: that cost, its
        place and orientation index, the lowest among equals; one sharing
        nothing the first free window; ``None`` where there is none."""
        found = (_ALONE, -1, 0)
        slots = self.slots
        for way, (_, quad) in enumerate(self.shapes[cell]):
            for corner, character in enumerate(quad):
                for slot in self.where[character]:
                    place = slot - CORNERS[corner]
                    if 0 <= place <= self.last:
                        spent = 0
                        for offset, wanted in zip(CORNERS, quad, strict=True):
                            held = slots[place + offset]
                            if held == _FREE:
                                spent += 1
                            elif held != wanted:
                                break
                        else:
                            if (spent, place, way) < found:
                                found = (spent, place, way)
        if found[1] >= 0:
            return found
        return next(
            (
                (_ALONE, place, 0)
                for place in range(self.last + 1)
                if all(slots[place + corner] == _FREE for corner in CORNERS)
            ),
            None,
        )

    def planned(self) -> tuple[list[int], list[tuple[int, int] | None]]:
        """The laying improved by ruin and recreate until every cell is laid
        or :data:`PLAN_STEPS` have run: each step takes out the cells near a
        slot, or a few anywhere, and lays them and every cell left out again,
        the cheapest first, keeping the result unless it leaves more out or,
        as many, uses more characters. Seeded, so deterministic; never
        worse than where it starts."""
        count = len(self.shapes)
        noise = random.Random(0)
        for _ in range(PLAN_STEPS):
            before = (self.at.count(None), self.used)
            if not before[0]:
                break
            if noise.random() < 0.5:
                row, column = divmod(noise.randrange(len(self.slots)), COLUMNS)
                rows, columns = noise.randint(0, 2), noise.randint(1, 5)
                gone = [
                    cell
                    for cell, held in enumerate(self.at)
                    if held is not None
                    and abs(held[0] // COLUMNS - row) <= rows
                    and abs(held[0] % COLUMNS - column) <= columns
                ]
            else:
                picked = noise.sample(range(count), min(count, noise.randint(2, 8)))
                gone = [cell for cell in picked if self.at[cell] is not None]
            undo: list[tuple[int, tuple[int, int] | None]] = []
            for cell in gone:
                undo.append((cell, self.at[cell]))
                self.take(cell)
            pending = sorted({*gone, *(c for c in range(count) if self.at[c] is None)})
            noise.shuffle(pending)
            while pending:
                checkpoint()
                options = [
                    (found, at)
                    for at, cell in enumerate(pending)
                    if (found := self.cheapest(cell)) is not None
                ]
                if not options:
                    break
                (_, place, way), at = min(
                    options, key=lambda option: (option[0][0], option[1])
                )
                cell = pending.pop(at)
                self.put(cell, place, way)
                undo.append((cell, None))
            if (self.at.count(None), self.used) > before:
                for cell, held in reversed(undo):
                    if held is None:
                        self.take(cell)
                    else:
                        self.put(cell, *held)
        return self.slots, self.at


def _room(slots: Sequence[int], place: int) -> int:
    """The free slots in the 4x4 square around the window at ``place``."""
    return sum(
        slots[at] == _FREE
        for row in (-COLUMNS, 0, COLUMNS, 2 * COLUMNS)
        for column in (-1, 0, 1, 2)
        if 0 <= (at := place + row + column) < len(slots)
    )


def _blocks(count: int, length: int, blocked: frozenset[int]) -> list[int] | None:
    """``count`` 2x2 blocks clear of ``blocked``, at even columns of pairs of
    character rows, in order; ``None`` where there are fewer."""
    found = _free_blocks(length, blocked)
    return found[:count] if len(found) >= count else None


def _free_blocks(length: int, blocked: frozenset[int]) -> list[int]:
    """Every 2x2 block clear of ``blocked``, at even columns of pairs of
    character rows, in order."""
    return [
        place
        for row in range(0, length // COLUMNS - 1, 2)
        for place in range(row * COLUMNS, row * COLUMNS + COLUMNS, 2)
        if not any(place + corner in blocked for corner in CORNERS)
    ]


def _sheets(
    slots: Sequence[int], characters: Sequence[bytes], spec: LayerSpec
) -> tuple[bytes, ...]:
    """Each of ``spec``'s files, its slots' characters encoded, 0 where
    free."""
    blank = bytes(CHARACTER_SIDE * CHARACTER_SIDE)
    side = COLUMNS * CHARACTER_SIDE
    out = []
    start = 0
    for _, count in spec.sheets:
        picture = bytearray(side * (count // COLUMNS) * CHARACTER_SIDE)
        for n in range(count):
            slot = slots[start + n]
            character = characters[slot] if slot >= 0 else blank
            top = n // COLUMNS * CHARACTER_SIDE
            left = n % COLUMNS * CHARACTER_SIDE
            for y in range(CHARACTER_SIDE):
                at = (top + y) * side + left
                picture[at : at + CHARACTER_SIDE] = character[
                    y * CHARACTER_SIDE : (y + 1) * CHARACTER_SIDE
                ]
        out.append(spec.layout.encode(bytes(picture), spec.sheet_length(count)))
        start += count
    return tuple(out)
