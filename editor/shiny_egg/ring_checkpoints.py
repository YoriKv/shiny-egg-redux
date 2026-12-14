"""Each middle ring's own checkpoint, with Advanced level settings on: where
a restart after touching that ring enters
(``docs/yi/advanced-level-settings.md`` "The checkpoints").

A ring's checkpoint is stored in the records file of level settings
(:mod:`shiny_egg.level_settings`), in its level's entry, keyed by the ring's
cell. **Every ring has one**: :func:`checkpoints` gives each middle ring of a
level its stored checkpoint, else :func:`default`, one cell below it in its
own level. An open level's document carries its rings' checkpoints by the
ring's record (:class:`Target`, :func:`targets`), so an edit of the ring
carries its checkpoint along, and its tab writes them back by the ring's
cell (:func:`placed_checkpoints`). :func:`built_settings` is every level's
settings as a build and the preview are given them: a level with a ring an
entry of exactly its rings, a level without none, since the game looks a
touched ring up in its level's entry with no end bound.
:mod:`shiny_egg.ring_population` gives the rings the stock game's
checkpoints.

``docs/editor/world-map.md`` "Ring checkpoints" is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from shiny_egg import sprites
from shiny_egg.levels import Reader, read_sprites
from yi_tools.advanced_level_settings import (
    MAX_RINGS,
    ROWS,
    Checkpoint,
    LevelSettings,
    SettingsError,
    checked,
)

#: The Middle Ring's sprite ID.
MIDDLE_RING = 0x04F

type Cell = tuple[int, int]


@dataclass(frozen=True)
class Target:
    """Where a ring's checkpoint puts Yoshi: level ``level``, cell ``x``,
    ``y``, arrival state ``arrival``; the ring is whichever holds it."""

    level: int
    x: int
    y: int
    arrival: int = 0

    @classmethod
    def of(cls, checkpoint: Checkpoint) -> Target:
        return cls(checkpoint.level, checkpoint.x, checkpoint.y, checkpoint.arrival)

    def at(self, cell: Cell) -> Checkpoint:
        """This checkpoint for the ring on ``cell``."""
        return Checkpoint(*cell, self.level, self.x, self.y, self.arrival)


def rings(stream: bytes) -> tuple[Cell, ...]:
    """The cells of the middle rings a level's sprite stream places, in its
    order; none for a stream that does not parse, which says why when its
    level is opened."""
    try:
        placed = sprites.parse(stream).sprites
    except (sprites.StreamError, sprites.SpriteError):
        return ()
    return tuple((item.x, item.y) for item in placed if item.id == MIDDLE_RING)


def default(level: int, cell: Cell) -> Checkpoint:
    """A ring's checkpoint when none is stored: in its own level, at its X,
    one cell below it, held on the last row, placed."""
    x, y = cell
    return Checkpoint(x, y, level, x, min(y + 1, ROWS[-1]), 0)


def checkpoints(
    level: int, cells: Iterable[Cell], stored: Iterable[Checkpoint]
) -> tuple[Checkpoint, ...]:
    """The checkpoint of each ring of ``level`` on ``cells``: the one of
    ``stored`` on its cell, else :func:`default`."""
    by_ring = {(one.ring_x, one.ring_y): one for one in stored}
    return tuple(by_ring.get(cell) or default(level, cell) for cell in cells)


def targets(
    placed: Iterable[tuple[int, Cell]], stored: Iterable[Checkpoint]
) -> tuple[tuple[int, Target], ...]:
    """The stored checkpoint of each ring of ``placed``, a record's uid and
    its cell, by uid: the one of ``stored`` on its cell, for the first ring
    on that cell. A ring without one, and a stored one without a ring, are
    left out."""
    by_ring = {(one.ring_x, one.ring_y): one for one in stored}
    found = []
    for uid, cell in placed:
        one = by_ring.pop(cell, None)
        if one is not None:
            found.append((uid, Target.of(one)))
    return tuple(found)


def placed_checkpoints(
    level: int,
    placed: Iterable[tuple[int, Cell]],
    held: Mapping[int, Target],
) -> tuple[tuple[int, Checkpoint], ...]:
    """The checkpoint of each ring of ``level``, ``placed`` each a record's
    uid and its cell, with its uid: its target in ``held``, else
    :func:`default`. A ring on a cell an earlier one holds, or past
    :data:`~yi_tools.advanced_level_settings.MAX_RINGS`, has none: the build
    refuses the level (:func:`check_rings`), and the file keeps what it can
    hold."""
    found: list[tuple[int, Checkpoint]] = []
    seen: set[Cell] = set()
    for uid, cell in placed:
        if cell in seen or len(found) == MAX_RINGS:
            continue
        seen.add(cell)
        target = held.get(uid)
        found.append((uid, default(level, cell) if target is None else target.at(cell)))
    return tuple(found)


def check_rings(level: int, cells: tuple[Cell, ...]) -> None:
    """Refuse, by level, more middle rings than an entry holds, or two on
    one cell, which the game cannot tell apart."""
    if len(cells) > MAX_RINGS:
        raise SettingsError(
            f"level ${level:02X} places {len(cells)} middle rings; with "
            f"Advanced level settings a level places at most {MAX_RINGS}"
        )
    seen: set[Cell] = set()
    for x, y in cells:
        if (x, y) in seen:
            raise SettingsError(
                f"level ${level:02X} places two middle rings on cell {x}, {y}; "
                f"with Advanced level settings each ring needs a cell of its own"
            )
        seen.add((x, y))


def built_settings(
    read: Reader, levels: Iterable[int], settings: Mapping[int, LevelSettings]
) -> tuple[LevelSettings, ...]:
    """``settings``, the records file's, with each level's checkpoints made
    those of its rings as ``read`` has its sprite file: one for each of
    ``levels`` with a ring, none for any other level. Checked; a level of
    too many rings or two on one cell is refused by :func:`check_rings`."""
    found: dict[int, LevelSettings] = {}
    listed = set(levels)
    for level in sorted(listed | settings.keys()):
        held = settings.get(level, LevelSettings(level))
        cells = rings(read_sprites(read, level)) if level in listed else ()
        check_rings(level, cells)
        given = checkpoints(level, cells, held.checkpoints or ())
        one = replace(held, checkpoints=given or None)
        if one != LevelSettings(level):
            found[level] = one
    return checked(found.values())
