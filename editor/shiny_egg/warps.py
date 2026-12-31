"""Every warp in a project, and each seen from the level it lands in.

A **warp** is a screen exit that leads to a level (a mini-battle's return is
not one). The index is each level's exits as the project would be saved:
the files on disk under the workspace's staged changes, which every tab's
edits are staged into as they are made. A level's tab shows each warp into
it as an **arrival marker**, a badge on the cell it lands on, held on the
level's last row as an object off the grid is. :func:`relanded` writes a
landing changed from another level into the source's object file.
``docs/editor/exits.md`` "Arrivals" is the design.

The index also holds what the Exits Map draws beside the warps
(``docs/editor/exits-map.md``): each level's mini-battles, and the Rotating
Doors' warps from each level that places them, the level's own or the
game's, which no marker shows.

Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from shiny_egg.badges import Badge, Corner, Face, Role, Shape, Symbol
from shiny_egg.level import cell_box
from shiny_egg.level_snapshot import drawn_row
from shiny_egg.marks import Box
from shiny_egg.objects import ScreenExit, StreamError, parse, serialize
from shiny_egg.project_levels import ProjectLevels
from shiny_egg.stages import door_exits

#: A warp's marker by its source level and the screen its exit is on: one
#: exit a screen, so this names it while its landing or arrival changes.
type WarpKey = tuple[int, int]

#: An arrival marker's face: an arrow into a doorway, in the screen exits'
#: labels' orange.
ARRIVAL = Face((Symbol.ARRIVAL,), Role.ARRIVAL)


@dataclass(frozen=True)
class Warp:
    """A warp exit of level ``source``; in :attr:`WarpIndex.battles` a
    mini-battle, and in :attr:`WarpIndex.doors` one of the Rotating Doors'
    warps, on the screen the doors are on."""

    source: int
    exit: ScreenExit

    @property
    def key(self) -> WarpKey:
        return self.source, self.exit.screen

    @property
    def destination(self) -> int:
        return self.exit.destination

    @property
    def cell(self) -> tuple[int, int]:
        """The cell its marker covers: the landing cell, held on the level's
        last row."""
        x, y = self.exit.landing
        return x, drawn_row(y)

    def box(self) -> Box:
        """What its marker covers, in picture pixels."""
        return cell_box(self.cell)

    def covers(self, cell: tuple[int, int]) -> bool:
        return cell == self.cell

    def badge(self) -> Badge:
        """Its marker, on its cell, keyed as its label is."""
        return Badge(
            self.box(), Corner.MIDDLE, ARRIVAL, Shape.MARKER, ("arrival", self.key)
        )


@dataclass(frozen=True)
class WarpIndex:
    """Every warp of a project, by source level ascending and each level's
    exits in file order."""

    warps: tuple[Warp, ...] = ()
    #: Every mini-battle exit, in the same order.
    battles: tuple[Warp, ...] = ()
    #: The Rotating Doors' warps from each level that places the doors, by
    #: level and screen ascending, each screen's in the table's order.
    doors: tuple[Warp, ...] = ()

    def into(self, level: int) -> tuple[Warp, ...]:
        """The warps that lead to ``level``, its own included."""
        return tuple(warp for warp in self.warps if warp.destination == level)


def index_warps(files: ProjectLevels) -> WarpIndex:
    """Every warp in ``files``' levels, their mini-battles and the Rotating
    Doors' warps; none while the project is not built, as no object stream
    can be read without its property table."""
    properties = files.properties()
    if properties is None:
        return WarpIndex()
    files.check_stock()
    exits = [
        Warp(level, item)
        for level in files.levels()
        for item in files.exits(level, properties)
    ]
    doors = [
        (level, screen) for level in files.levels() for screen in files.doors(level)
    ]
    table = files.door_warps() if doors else b""
    own = files.own_door_warps() if doors else {}
    return WarpIndex(
        tuple(warp for warp in exits if not warp.exit.is_battle),
        tuple(warp for warp in exits if warp.exit.is_battle),
        tuple(
            Warp(level, item)
            for level, screen in doors
            for item in door_exits(own.get(level, table), screen)
        ),
    )


def moved_landing(item: ScreenExit, dx: int, dy: int) -> ScreenExit | None:
    """``item`` landing ``dx``, ``dy`` cells from where it does; ``None``
    past what its X and Y bytes hold."""
    x, y = item.landing
    x, y = x + dx, y + dy
    if not (0 <= x <= 0xFF and 0 <= y <= 0xFF):
        return None
    return item.with_cell(x, y)


def relanded(
    stream: bytes, properties: bytes, before: ScreenExit, after: ScreenExit
) -> bytes | None:
    """The object file ``stream``, read with ``properties``, with its exit
    ``before`` made ``after``; ``None`` when it has no exit equal to
    ``before``. How widths read does not move a byte, so the default is
    kept, as :func:`shiny_egg.stages.exits_in` keeps it."""
    try:
        level = parse(stream, properties)
    except StreamError:
        return None
    if before not in level.exits:
        return None
    exits = tuple(after if item == before else item for item in level.exits)
    return serialize(replace(level, exits=exits))
