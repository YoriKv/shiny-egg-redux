"""Yoshi's walk on the title island after a world is cleared, as the source
holds it.

**The document** is ``YI/Tables/TitleScreen/YoshiWalks.asm`` (:data:`PATH`):
a list of points a world, each ``db flags, x, y, height`` on a line under
the world's label, bit 7 of the flags on a list's last point. The offsets
ahead of the lists are the labels' differences, so a list grows and shrinks
by its lines alone. It is read with ``asm_data.run``; a point is changed in place with
``asm_data.rewritten`` and added or deleted as its line. An edit answers the
texts it changes, as ``shiny_egg.title_tables`` has it;
``title_screen.reverted`` puts the walks back with the rest of the island.

World n's walk starts where its title stands Yoshi (:func:`start`), and
each step is walked as ``CODE_178E42`` sets it up: the point less Yoshi's
place, a signed byte on each axis, so a step of more than 127 an axis goes
the other way around the island. The edits refuse such a step; :func:`wraps`
finds one an edit of Yoshi's position made. The walks hold at most
:data:`MOST_POINTS` points together: past them the lists cross bank
``$13``'s end.

``docs/editor/title-screen.md`` is the design and ``docs/yi/title-screen.md``
(Between worlds) the game's side. Qt-free.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from shiny_egg import title_island as island
from shiny_egg.title_island import TitleIsland, row
from shiny_egg.title_tables import (
    FOLDER,
    Read,
    Texts,
    fits,
    opened,
    own_line,
    signed_byte,
)
from yi_tools import asm_data, asm_lex

PATH = FOLDER / "YoshiWalks.asm"
LABEL = "DATA_title_yoshi_walks"
OFFSETS = "DATA_title_yoshi_walk_offsets"
#: Each world's list's label, Worlds 1-6.
WORLD_LABELS = tuple(
    f"DATA_title_yoshi_walk_world{world}" for world in range(1, island.WORLDS + 1)
)
POINT = 4
#: Bit 7 of a point's flags ends its list; the other bits are not read.
LAST = 0x80
#: The points the six walks hold together: the stock 45 and the 423 bytes of
#: bank ``$13``'s patch freespace after them, to the bank's last byte.
MOST_POINTS = 150
#: The worlds whose walk ends where the next world's title stands Yoshi:
#: after walk 5 he rises off the island and walk 6 has no next title.
MEETS_NEXT = frozenset({1, 2, 3, 4})
#: How far Yoshi moves a tick along a step's longest axis.
SPEED = 2

# The undo steps.
MOVE_STEP = "Move World {}'s Walk Point"
HEIGHT_STEP = "Change World {}'s Walk Point Height"
ADD_STEP = "Add World {}'s Walk Point"
REMOVE_STEP = "Remove World {}'s Walk Point"


@dataclass(frozen=True)
class Point:
    """A point of a walk, or where one starts: signed x, y and height, as an
    object record's (:class:`title_island.Record`), so
    :func:`title_island.map_point` places it."""

    x: int
    y: int
    height: int

    def bytes(self, last: bool) -> bytes:
        return bytes(
            (LAST if last else 0, self.x & 0xFF, self.y & 0xFF, self.height & 0xFF)
        )


# -- reading ----------------------------------------------------------------------

_OFFSETS = re.compile(
    rf"^{OFFSETS}:[^\n]*\n"
    + "".join(
        rf"\s*dw\s+{label}\s*-\s*{LABEL}\s*(?:;[^\n]*)?\n" for label in WORLD_LABELS
    ),
    re.MULTILINE,
)


def _offsets_named(text: str) -> None:
    """The offsets must be the six lists' labels less the table's, in order."""
    if _OFFSETS.search(text) is None:
        raise ValueError(
            f"{PATH.as_posix()}: {OFFSETS} is not the six worlds' labels less "
            f"{LABEL}, in order"
        )


def _parse(text: str) -> tuple[tuple[Point, ...], ...]:
    name = PATH.as_posix()
    _offsets_named(text)
    run = asm_data.run(text, LABEL, None, name)
    starts = []
    for label in WORLD_LABELS:
        if label not in run.labels:
            raise ValueError(f"{name} has no {label}")
        starts.append(run.labels[label])
    if starts[0] != 0 or starts != sorted(starts) or len(run.data) % POINT:
        raise ValueError(f"{name}: the six lists are not whole points, in order")
    walks = []
    for world, (first, end) in enumerate(
        zip(starts, [*starts[1:], len(run.data)], strict=True), 1
    ):
        if first % POINT:
            raise ValueError(f"{name}: World {world}'s label is not at a point")
        data = run.data[first:end]
        if not data:
            raise ValueError(f"{name}: World {world}'s walk has no point")
        flags = data[::POINT]
        if not flags[-1] & LAST or any(flag & LAST for flag in flags[:-1]):
            raise ValueError(
                f"{name}: World {world}'s walk is not ended by its last point "
                f"alone (bit 7 of its flags)"
            )
        walks.append(
            tuple(
                Point(
                    signed_byte(data[at + 1]),
                    signed_byte(data[at + 2]),
                    signed_byte(data[at + 3]),
                )
                for at in range(0, len(data), POINT)
            )
        )
    return tuple(walks)


def read(read_file: Read) -> tuple[tuple[Point, ...], ...]:
    """Each world's walk, Worlds 1-6, the file as ``read_file`` gives it."""
    return _parse(read_file(PATH).decode("utf-8"))


def walk(read_file: Read, world: int) -> tuple[Point, ...]:
    return read(read_file)[row(world)]


# -- what the walk is -------------------------------------------------------------


def start(found: TitleIsland, world: int) -> Point:
    """Where world ``world``'s walk starts: the world's Yoshi position, at
    height 0."""
    yoshi = found.yoshi(world)
    return Point(yoshi.x, yoshi.y, yoshi.height)


def next_position(found: TitleIsland, world: int) -> tuple[int, int] | None:
    """Where the island after world ``world``'s walk stands Yoshi: World
    ``world + 1``'s position, for World 5 the night island's, where he comes
    down; ``None`` after World 6's, which has no next title."""
    row(world)
    if world == island.WORLDS:
        return None
    return found.yoshis[world]


def ends_apart(found: TitleIsland, points: tuple[Point, ...], world: int) -> bool:
    """Whether world ``world``'s walk, one of :data:`MEETS_NEXT`, ends
    elsewhere than the next title stands Yoshi: there he shows at his
    position, not where he stopped."""
    if world not in MEETS_NEXT:
        return False
    last = points[-1]
    return (last.x, last.y, last.height) != (*next_position(found, world), 0)


def _step(before: Point, point: Point) -> tuple[tuple[str, int], ...]:
    return (
        ("x", point.x - before.x),
        ("y", point.y - before.y),
        ("height", point.height - before.height),
    )


def wraps(begin: Point, points: tuple[Point, ...]) -> tuple[int, ...]:
    """The points whose step from the one before (the first's from
    ``begin``) is more than a signed byte an axis, which Yoshi walks the
    other way around the island."""
    return tuple(
        index
        for index, (before, point) in enumerate(
            zip((begin, *points), points, strict=False)
        )
        if any(not -128 <= d <= 127 for _, d in _step(before, point))
    )


def ticks(begin: Point, points: tuple[Point, ...]) -> int:
    """The ticks the walk takes: each step half its longest axis, rounded
    up, and a step of none one tick."""
    total = 0
    for before, point in zip((begin, *points), points, strict=False):
        longest = max(abs(((d + 128) & 0xFF) - 128) for _, d in _step(before, point))
        total += max(1, -(-longest // SPEED))
    return total


# -- edits ------------------------------------------------------------------------


def _checked_point(point: Point) -> None:
    for name, value in (("X", point.x), ("Y", point.y), ("Height", point.height)):
        fits(name, value, -128, 127)


def _walkable(
    found: TitleIsland, world: int, points: tuple[Point, ...], indexes
) -> None:
    """Each step into the points at ``indexes`` of world ``world``'s walk
    ``points`` within a signed byte an axis, else refused naming it."""
    every = (start(found, world), *points)
    for index in sorted(set(indexes)):
        if not 0 <= index < len(points):
            continue
        for axis, d in _step(every[index], every[index + 1]):
            if not -128 <= d <= 127:
                source = (
                    f"World {world}'s Yoshi position"
                    if index == 0
                    else f"point {index}"
                )
                raise ValueError(
                    f"the step from {source} to World {world}'s walk point "
                    f"{index + 1} is {d} in {axis}: a step is -128 to 127 on each "
                    "axis, or Yoshi walks the other way around the island"
                )


#: What a point whose line holds more is refused as.
_POINT_LINE = "a walk point"


def _at(run: asm_data.Run, world: int, index: int) -> int:
    return run.labels[WORLD_LABELS[row(world)]] + index * POINT


def _existing(points: tuple[Point, ...], world: int, index: int) -> None:
    if not 0 <= index < len(points):
        raise ValueError(f"World {world}'s walk has no point {index + 1}")


def _set(read_file: Read, world: int, index: int, **changes: int) -> Texts:
    """World ``world``'s walk point ``index`` with ``changes``."""
    points = walk(read_file, world)
    _existing(points, world, index)
    point = replace(points[index], **changes)
    _checked_point(point)
    changed = (*points[:index], point, *points[index + 1 :])
    _walkable(island.read(read_file), world, changed, (index, index + 1))
    text, run = opened(read_file, PATH, LABEL)
    at = _at(run, world, index)
    data = point.bytes(index == len(points) - 1)
    numbers = {at + offset: byte for offset, byte in enumerate(data)}
    return {PATH: asm_data.rewritten(text, LABEL, None, numbers, PATH.as_posix())}


def move_point(read_file: Read, world: int, index: int, x: int, y: int) -> Texts:
    """World ``world``'s walk point ``index`` at ``x``, ``y``."""
    return _set(read_file, world, index, x=x, y=y)


def set_height(read_file: Read, world: int, index: int, height: int) -> Texts:
    """World ``world``'s walk point ``index`` at ``height``."""
    return _set(read_file, world, index, height=height)


def add_point(read_file: Read, world: int, after: int | None = None) -> Texts:
    """A point added to world ``world``'s walk after point ``after``, by
    default the last: after the last a copy of it, which becomes the last
    (as the World Map's walk adds one), and after another the middle of
    its step to the next, rounded down."""
    walks = read(read_file)
    points = walks[row(world)]
    if after is None:
        after = len(points) - 1
    _existing(points, world, after)
    if sum(map(len, walks)) >= MOST_POINTS:
        raise ValueError(f"the walks hold at most {MOST_POINTS} points together")
    if after == len(points) - 1:
        point = points[after]
    else:
        here, there = points[after], points[after + 1]
        point = Point(
            (here.x + there.x) // 2,
            (here.y + there.y) // 2,
            (here.height + there.height) // 2,
        )
    changed = (*points[: after + 1], point, *points[after + 1 :])
    _walkable(island.read(read_file), world, changed, (after + 1, after + 2))
    text, run = opened(read_file, PATH, LABEL)
    last = after == len(points) - 1
    if last:
        at = _at(run, world, after)
        text = asm_data.rewritten(text, LABEL, None, {at: 0}, PATH.as_posix())
        run = asm_data.run(text, LABEL, None, PATH.as_posix())
    at = _at(run, world, after)
    _start, end = own_line(text, run, at, POINT, _POINT_LINE, PATH.as_posix())
    line = asm_lex.db_rows(point.bytes(last))[0] + "\n"
    return {PATH: text[:end] + line + text[end:]}


def remove_point(read_file: Read, world: int, index: int) -> Texts:
    """World ``world``'s walk point ``index`` taken out; the last taken out
    makes the one before it the last. A walk keeps one point."""
    points = walk(read_file, world)
    _existing(points, world, index)
    if len(points) == 1:
        raise ValueError(f"World {world}'s walk keeps at least one point")
    changed = (*points[:index], *points[index + 1 :])
    _walkable(island.read(read_file), world, changed, (index,))
    text, run = opened(read_file, PATH, LABEL)
    if index == len(points) - 1:
        at = _at(run, world, index - 1)
        text = asm_data.rewritten(text, LABEL, None, {at: LAST}, PATH.as_posix())
        run = asm_data.run(text, LABEL, None, PATH.as_posix())
    at = _at(run, world, index)
    begin, end = own_line(text, run, at, POINT, _POINT_LINE, PATH.as_posix())
    return {PATH: text[:begin] + text[end:]}
