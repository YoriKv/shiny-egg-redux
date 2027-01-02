"""The Exits Map: the warps between the levels of one stage, each level a
grid of its screens.

What is mapped (:func:`map_of`) is the stage the current level is shown
under, its levels and every level the live warp index reaches from them (the
**mapped** levels, ``ExitMap.mapped``); a level no stage reaches maps what it
reaches itself. A level outside them that warps in is a **stub**. Each warp
from a mapped level or a stub into one is an :class:`Edge`, from its exit's
screen to the screen it lands on; the Rotating Doors' warps are edges too,
from the screen the doors are on.

A **layout** places every node, in map units; a position a person dragged a
node to overrides it (:class:`MapState`), kept per stage in the project
folder's :data:`EXIT_MAP_FILE`, outside the workspace and its undo.
:class:`PlacedMap` is the geometry the dock paints and what is under a
point. ``docs/editor/exits-map.md`` is the design.

Qt-free.
"""

from __future__ import annotations

import json
import math
import re
from collections import deque
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum, StrEnum
from pathlib import Path

from shiny_egg.exits import described as exit_described
from shiny_egg.exits import doors_described, landing_described
from shiny_egg.level_snapshot import SCREENS_TALL, SCREENS_WIDE, screen_of
from shiny_egg.marks import Box
from shiny_egg.nicknames import LevelNames, Nicknames, long_name, short_name
from shiny_egg.objects import ScreenExit
from shiny_egg.project import ProjectError, json_bytes, write_atomic
from shiny_egg.stages import Stage, StageMap
from shiny_egg.warps import Warp, WarpIndex, WarpKey
from shiny_egg.wording import quantity

#: A screen of a mapped level's grid, in map units: the old editor's half-size cell.
CELL = 10
GRID_WIDTH = SCREENS_WIDE * CELL
GRID_HEIGHT = SCREENS_TALL * CELL
#: A mapped level's title, over its grid.
TITLE_HEIGHT = 14
MAPPED_WIDTH = GRID_WIDTH
MAPPED_HEIGHT = TITLE_HEIGHT + GRID_HEIGHT
STUB_WIDTH = 110
STUB_HEIGHT = 18
#: Between two layers of a layout, which the edges cross, and between two
#: nodes of one layer.
LAYER_GAP = 60
NODE_GAP = 26
#: Around the whole map.
MARGIN = 8
#: How far an edge's handles reach from its ends at least.
BEND = 24
#: Ends nearer than this, or in one level, bow out by at least
#: :data:`LOOP` rather than run straight.
NEAR = 2 * CELL
LOOP = 3 * CELL

#: The file in the project folder the map's layouts and positions are kept
#: in, beside ``project.json``.
EXIT_MAP_FILE = "exit-map.json"
#: Its layout: a file of another is refused.
FORMAT_VERSION = 1

type Point = tuple[float, float]


class Layout(StrEnum):
    """How a map's nodes are placed, by the name the file keeps."""

    COLUMNS = "columns"
    ROWS = "rows"
    GRID = "grid"

    @property
    def label(self) -> str:
        return self.value.capitalize()


# -- what is mapped ------------------------------------------------------------


@dataclass(frozen=True)
class Edge:
    """A warp from a mapped level or a stub into a mapped level."""

    warp: Warp
    #: One of the Rotating Doors' warps: shown, never selected.
    door: bool = False

    @property
    def source(self) -> int:
        return self.warp.source

    @property
    def screen(self) -> int:
        """The screen it leaves from."""
        return self.warp.exit.screen

    @property
    def destination(self) -> int:
        return self.warp.destination

    @property
    def landing(self) -> int:
        """The screen it lands on, as its arrival marker is held."""
        return screen_of(*self.warp.cell)


class Kind(Enum):
    """What an exit cell is filled as."""

    WARP = "warp"
    BATTLE = "mini-battle"


@dataclass(frozen=True)
class ExitMap:
    #: The root first, then the stage's levels, then what they reach.
    mapped: tuple[int, ...]
    #: The levels outside the mapped ones that warp into one, ascending.
    stubs: tuple[int, ...]
    #: Every warp, then every door warp, from a mapped level or a stub, in
    #: the index's order: those into a mapped level are drawn.
    edges: tuple[Edge, ...]
    #: The mapped levels' mini-battle exits.
    battles: tuple[Warp, ...]

    @property
    def root(self) -> int:
        return self.mapped[0]

    @property
    def nodes(self) -> tuple[int, ...]:
        """The mapped levels, then the stubs: the order they are drawn in."""
        return self.mapped + self.stubs

    def is_mapped(self, level: int) -> bool:
        return level in self.mapped

    def lines(self) -> tuple[Edge, ...]:
        """The edges drawn: those into a mapped level."""
        return tuple(edge for edge in self.edges if edge.destination in self.mapped)

    def exit_cells(self, level: int) -> dict[int, Kind]:
        """The screens of mapped level ``level`` an exit leaves from, a mini-battle's
        filled as one."""
        cells = {edge.screen: Kind.WARP for edge in self.edges if edge.source == level}
        for battle in self.battles:
            if battle.source == level:
                cells[battle.exit.screen] = Kind.BATTLE
        return cells

    def landings(self, level: int) -> dict[int, tuple[Edge, ...]]:
        """The screens of mapped level ``level`` a warp lands on, and the edges that
        land there."""
        found: dict[int, list[Edge]] = {}
        for edge in self.edges:
            if edge.destination == level:
                found.setdefault(edge.landing, []).append(edge)
        return {screen: tuple(edges) for screen, edges in found.items()}

    def exit_on(self, level: int, screen: int) -> ScreenExit | None:
        """Mapped level ``level``'s screen exit on ``screen``, a warp or a
        mini-battle; ``None`` where only the doors leave."""
        for edge in self.edges:
            if edge.source == level and edge.screen == screen and not edge.door:
                return edge.warp.exit
        for battle in self.battles:
            if battle.source == level and battle.exit.screen == screen:
                return battle.exit
        return None

    def edge(self, key: WarpKey) -> Edge | None:
        """The drawn edge of the screen exit ``key`` names; never a door's."""
        for edge in self.lines():
            if edge.warp.key == key and not edge.door:
                return edge
        return None


def map_of(index: WarpIndex, levels: Sequence[int], listed: Collection[int]) -> ExitMap:
    """The map of ``levels``, the first its root, and every level of
    ``listed`` ``index`` reaches from them, by warps and the doors' warps."""
    every = (
        *(Edge(warp) for warp in index.warps),
        *(Edge(warp, door=True) for warp in index.doors),
    )
    leaving: dict[int, list[Edge]] = {}
    for edge in every:
        leaving.setdefault(edge.source, []).append(edge)
    found = dict.fromkeys(levels)
    waiting = deque(found)
    while waiting:
        for edge in leaving.get(waiting.popleft(), ()):
            if edge.destination in listed and edge.destination not in found:
                found[edge.destination] = None
                waiting.append(edge.destination)
    stubs = {
        edge.source
        for edge in every
        if edge.destination in found and edge.source not in found
    }
    nodes = found.keys() | stubs
    return ExitMap(
        tuple(found),
        tuple(sorted(stubs)),
        tuple(edge for edge in every if edge.source in nodes),
        tuple(warp for warp in index.battles if warp.source in found),
    )


def subject(stage_map: StageMap, level: int) -> tuple[Stage | None, tuple[int, ...]]:
    """What is mapped for ``level`` as the current level: the stage it is shown
    under and its levels, or none and the level alone."""
    held = stage_map.stages_of(level)
    if held:
        return held[0], held[0].levels
    return None, (level,)


def heading(
    stage: Stage | None,
    level: int,
    exit_map: ExitMap,
    stage_map: StageMap,
    nicknames: Nicknames,
) -> str:
    """The line over the map: the stage, or the level no stage reaches by
    its long name, and its levels counted."""
    if stage is None:
        name = long_name(stage_map, nicknames, level)
    else:
        name = f"{stage.label} {stage.name}" if stage.name else stage.label
    return f"{name} - {quantity(len(exit_map.mapped), 'level')}"


# -- the layouts ---------------------------------------------------------------


def node_size(exit_map: ExitMap, level: int) -> tuple[int, int]:
    if exit_map.is_mapped(level):
        return MAPPED_WIDTH, MAPPED_HEIGHT
    return STUB_WIDTH, STUB_HEIGHT


def depths(exit_map: ExitMap) -> dict[int, int]:
    """Each mapped level's hops from the root, breadth first by the edges in
    order; a level the root does not reach (a middle ring's) starts again at 0."""
    found: dict[int, int] = {}
    leaving: dict[int, list[int]] = {}
    for edge in exit_map.lines():
        leaving.setdefault(edge.source, []).append(edge.destination)
    for start in exit_map.mapped:
        if start in found:
            continue
        found[start] = 0
        waiting = deque([start])
        while waiting:
            level = waiting.popleft()
            for destination in leaving.get(level, ()):
                if destination not in found:
                    found[destination] = found[level] + 1
                    waiting.append(destination)
    return found


def _cell_middle(corner: tuple[int, int], screen: int) -> tuple[float, float]:
    """The middle of ``screen`` of a level whose top-left is ``corner``."""
    x, y = corner
    column, row = screen % SCREENS_WIDE, screen // SCREENS_WIDE
    return x + (column + 0.5) * CELL, y + TITLE_HEIGHT + (row + 0.5) * CELL


def _layered(exit_map: ExitMap, across: bool) -> dict[int, tuple[int, int]]:
    """Layers by hop depth, left to right when ``across``, else top to
    bottom, the stubs a layer of their own before the mapped levels'. In a
    layer, each node is centered on the cells that feed it on nodes already placed
    (a stub on where it lands), then pushed on past the one before."""
    axis = 0 if across else 1
    depth = depths(exit_map)
    lead = 1 if exit_map.stubs else 0
    layers: dict[int, list[int]] = {}
    for level in exit_map.mapped:
        layers.setdefault(depth[level] + lead, []).append(level)
    if lead:
        layers[0] = list(exit_map.stubs)
    starts = {}
    at = MARGIN
    for layer in sorted(layers):
        starts[layer] = at
        at += node_size(exit_map, layers[layer][0])[axis] + LAYER_GAP
    placed: dict[int, tuple[int, int]] = {}
    lines = exit_map.lines()
    # The stubs' layer last: they sit by what they feed.
    for layer in sorted(layers, key=lambda layer: (bool(lead) and not layer, layer)):
        wants = []
        for level in layers[layer]:
            if exit_map.is_mapped(level):
                pulls = [
                    _cell_middle(placed[edge.source], edge.screen)
                    for edge in lines
                    if edge.destination == level
                    and edge.source in placed
                    and exit_map.is_mapped(edge.source)
                ]
            else:
                pulls = [
                    _cell_middle(placed[edge.destination], edge.landing)
                    for edge in lines
                    if edge.source == level
                ]
            cross = node_size(exit_map, level)[1 - axis]
            want = (
                round(sum(pull[1 - axis] for pull in pulls) / len(pulls) - cross / 2)
                if pulls
                else MARGIN
            )
            wants.append((want, level))
        cursor = MARGIN
        for want, level in sorted(wants, key=lambda pair: pair[0]):
            along = max(want, cursor)
            placed[level] = (starts[layer], along) if across else (along, starts[layer])
            cursor = along + node_size(exit_map, level)[1 - axis] + NODE_GAP
    return placed


def columns(exit_map: ExitMap) -> dict[int, tuple[int, int]]:
    """A column per hop from the root, the stubs a column before them."""
    return _layered(exit_map, across=True)


def rows(exit_map: ExitMap) -> dict[int, tuple[int, int]]:
    """:func:`columns` transposed: a row per hop, top to bottom."""
    return _layered(exit_map, across=False)


def grid(exit_map: ExitMap) -> dict[int, tuple[int, int]]:
    """The mapped levels in their order in a grid as near square as their count
    allows, the stubs a column before it."""
    placed = {
        stub: (MARGIN, MARGIN + at * (STUB_HEIGHT + NODE_GAP))
        for at, stub in enumerate(exit_map.stubs)
    }
    left = MARGIN + (STUB_WIDTH + LAYER_GAP if exit_map.stubs else 0)
    across = math.ceil(math.sqrt(len(exit_map.mapped)))
    for at, level in enumerate(exit_map.mapped):
        row, column = divmod(at, across)
        placed[level] = (
            left + column * (MAPPED_WIDTH + LAYER_GAP),
            MARGIN + row * (MAPPED_HEIGHT + NODE_GAP),
        )
    return placed


LAYOUTS = {Layout.COLUMNS: columns, Layout.ROWS: rows, Layout.GRID: grid}


# -- placed --------------------------------------------------------------------


class Target(Enum):
    """What a point of the map is on."""

    EXIT = "exit"
    LANDING = "landing"
    SCREEN = "screen"
    TITLE = "title"
    STUB = "stub"


@dataclass(frozen=True)
class Hit:
    target: Target
    level: int
    #: The screen of a mapped level's grid; ``None`` on a title or a stub.
    screen: int | None = None
    #: On an exit cell, the screen exit there; ``None`` where only the
    #: doors leave.
    exit: ScreenExit | None = None
    #: On an exit cell the edges that leave it, on a landing those that land.
    edges: tuple[Edge, ...] = ()

    @property
    def arrival(self) -> WarpKey | None:
        """On a landing, the first screen exit that lands there, whose
        arrival marker a click selects; ``None`` for the doors' alone."""
        if self.target is not Target.LANDING:
            return None
        return next((edge.warp.key for edge in self.edges if not edge.door), None)


@dataclass(frozen=True)
class PlacedMap:
    """A map with every node placed: its geometry, in map units."""

    map: ExitMap
    layout: Layout
    positions: Mapping[int, tuple[int, int]]

    def box(self, level: int) -> Box:
        return (*self.positions[level], *node_size(self.map, level))

    def title_box(self, level: int) -> Box:
        x, y = self.positions[level]
        return x, y, MAPPED_WIDTH, TITLE_HEIGHT

    def grid_box(self, level: int) -> Box:
        x, y = self.positions[level]
        return x, y + TITLE_HEIGHT, GRID_WIDTH, GRID_HEIGHT

    def cell_box(self, level: int, screen: int) -> Box:
        x, y = self.positions[level]
        column, row = screen % SCREENS_WIDE, screen // SCREENS_WIDE
        return x + column * CELL, y + TITLE_HEIGHT + row * CELL, CELL, CELL

    def extent(self) -> tuple[int, int]:
        """The map's width and height: every node and the margin past it."""
        boxes = [self.box(level) for level in self.map.nodes]
        return (
            max(x + width for x, _, width, _ in boxes) + MARGIN,
            max(y + height for _, y, _, height in boxes) + MARGIN,
        )

    def ends(self, edge: Edge) -> tuple[Point, Point]:
        """Where ``edge`` starts, the middle of its exit's cell or of the
        stub's side that faces where it lands, and ends, the middle of the
        screen it lands on."""
        end = _cell_middle(self.positions[edge.destination], edge.landing)
        if self.map.is_mapped(edge.source):
            return _cell_middle(self.positions[edge.source], edge.screen), end
        x, y, width, height = self.box(edge.source)
        middle_x, middle_y = x + width / 2, y + height / 2
        dx, dy = end[0] - middle_x, end[1] - middle_y
        if abs(dx) >= abs(dy):
            return (middle_x + math.copysign(width / 2, dx), middle_y), end
        return (middle_x, middle_y + math.copysign(height / 2, dy)), end

    def curve(self, edge: Edge) -> tuple[Point, Point, Point, Point]:
        """``edge`` as a cubic: its ends and two handles. The handles run
        along the axis the ends are further apart on, toward the other end;
        a warp within one level, or ends nearer than :data:`NEAR`, bows out
        to one side of the line between them instead."""
        (ax, ay), (bx, by) = self.ends(edge)
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if edge.source == edge.destination or length < NEAR:
            if length < 1:
                return (
                    (ax, ay),
                    (ax - LOOP / 2, ay - LOOP),
                    (bx + LOOP / 2, by - LOOP),
                    (bx, by),
                )
            # Square to the line, on its upper side (its left when level).
            nx, ny = dy / length, -dx / length
            if ny > 0 or (ny == 0 and nx > 0):
                nx, ny = -nx, -ny
            reach = max(LOOP, length / 2)
            return (
                (ax, ay),
                (ax + nx * reach, ay + ny * reach),
                (bx + nx * reach, by + ny * reach),
                (bx, by),
            )
        if abs(dx) >= abs(dy):
            reach = math.copysign(max(BEND, abs(dx) / 2), dx)
            return (ax, ay), (ax + reach, ay), (bx - reach, by), (bx, by)
        reach = math.copysign(max(BEND, abs(dy) / 2), dy)
        return (ax, ay), (ax, ay + reach), (bx, by - reach), (bx, by)

    def at(self, point: Point) -> Hit | None:
        """What is at ``point``: the node drawn last first."""
        px, py = point
        for level in reversed(self.map.nodes):
            x, y, width, height = self.box(level)
            if not (x <= px < x + width and y <= py < y + height):
                continue
            if not self.map.is_mapped(level):
                return Hit(Target.STUB, level)
            if py < y + TITLE_HEIGHT:
                return Hit(Target.TITLE, level)
            screen = int((py - y - TITLE_HEIGHT) // CELL) * SCREENS_WIDE + int(
                (px - x) // CELL
            )
            if screen in self.map.exit_cells(level):
                leaving = tuple(
                    edge
                    for edge in self.map.edges
                    if edge.source == level and edge.screen == screen
                )
                return Hit(
                    Target.EXIT, level, screen, self.map.exit_on(level, screen), leaving
                )
            landing = self.map.landings(level).get(screen)
            if landing:
                return Hit(Target.LANDING, level, screen, edges=landing)
            return Hit(Target.SCREEN, level, screen)
        return None

    def moved(self, level: int, x: float, y: float) -> PlacedMap:
        """The map with ``level`` at ``x``, ``y``, held at 0 on the left and
        the top."""
        corner = (max(0, round(x)), max(0, round(y)))
        return replace(self, positions={**self.positions, level: corner})


def placed(exit_map: ExitMap, state: MapState) -> PlacedMap:
    """``exit_map`` laid out as ``state`` says: its layout, under the
    positions it holds for the nodes mapped."""
    laid = LAYOUTS[state.layout](exit_map)
    for level, corner in state.positions.items():
        if level in laid:
            laid[level] = corner
    return PlacedMap(exit_map, state.layout, laid)


def described(hit: Hit, stage_map: StageMap, nicknames: Nicknames) -> str:
    """What ``hit`` is on, for the status bar, each level by its nickname
    when it has one."""
    level = hit.level
    names = LevelNames(stage_map, nicknames)
    match hit.target:
        case Target.EXIT:
            parts = [] if hit.exit is None else [exit_described(hit.exit, names)]
            doors = [edge.destination for edge in hit.edges if edge.door]
            if doors:
                parts.append(doors_described(hit.screen, doors, names))
            return "; ".join(parts)
        case Target.LANDING:
            return landing_described(
                hit.screen,
                [(edge.source, edge.warp.exit) for edge in hit.edges],
                names,
            )
        case Target.SCREEN:
            name = short_name(stage_map, nicknames, level)
            return f"Screen ${hit.screen:02X} of {name}"
        case Target.TITLE:
            return long_name(stage_map, nicknames, level)
        case Target.STUB:
            name = long_name(stage_map, nicknames, level)
            return f"{name}, which warps in from outside"


# -- kept per stage ------------------------------------------------------------


@dataclass(frozen=True)
class MapState:
    """How one stage's map is laid out: its layout, and where a person
    dragged nodes to."""

    layout: Layout = Layout.COLUMNS
    positions: Mapping[int, tuple[int, int]] = field(default_factory=dict)


def state_key(stage: Stage | None, level: int) -> str:
    """What a map's state is kept under: ``slot 0A`` for a stage, ``level
    DC`` for the level no stage reaches."""
    return f"slot {stage.slot:02X}" if stage is not None else f"level {level:02X}"


_KEY = re.compile(r"(slot|level) [0-9A-F]{2}")
_LEVEL = re.compile(r"[0-9A-F]{2}")


def read_states(folder: Path) -> dict[str, MapState]:
    """The states kept in project folder ``folder``; none without the file.
    :class:`~shiny_egg.project.ProjectError` names the file and what is
    wrong with it."""
    path = folder / EXIT_MAP_FILE
    where = f"{folder.name}/{EXIT_MAP_FILE}"
    if not path.is_file():
        return {}
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProjectError(f"{where} cannot be read: {error}") from error
    if not isinstance(found, dict) or set(found) != {"format", "maps"}:
        raise ProjectError(f'{where} does not hold {{"format": ..., "maps": ...}}')
    if found["format"] != FORMAT_VERSION or type(found["format"]) is not int:
        raise ProjectError(
            f"{where} is format {found['format']!r}; this Shiny Egg reads format"
            f" {FORMAT_VERSION}"
        )
    maps = found["maps"]
    if not isinstance(maps, dict):
        raise ProjectError(f"{where} does not hold its maps as an object")
    return {key: _state(where, key, held) for key, held in maps.items()}


def _state(where: str, key: str, held: object) -> MapState:
    """The state ``held`` under ``key``, checked."""
    if not _KEY.fullmatch(key):
        raise ProjectError(f'{where} has a map "{key}", not "slot NN" or "level NN"')
    if not isinstance(held, dict) or set(held) != {"layout", "positions"}:
        raise ProjectError(
            f'{where}: map "{key}" does not hold {{"layout": ..., "positions": ...}}'
        )
    if held["layout"] not in tuple(Layout):
        raise ProjectError(
            f'{where}: map "{key}" has the layout {held["layout"]!r}, not one of'
            f" {', '.join(Layout)}"
        )
    positions = held["positions"]
    if not isinstance(positions, dict) or not all(
        _LEVEL.fullmatch(level)
        and isinstance(corner, list)
        and len(corner) == 2
        and all(type(part) is int and part >= 0 for part in corner)
        for level, corner in positions.items()
    ):
        raise ProjectError(
            f'{where}: map "{key}" does not hold its positions as'
            ' {"3A": [x, y], ...}, whole numbers from 0'
        )
    return MapState(
        Layout(held["layout"]),
        {int(level, 16): tuple(corner) for level, corner in positions.items()},
    )


def write_states(folder: Path, states: Mapping[str, MapState]) -> None:
    """Keep ``states`` in project folder ``folder``, written atomically."""
    write_atomic(
        folder / EXIT_MAP_FILE,
        json_bytes(
            {
                "format": FORMAT_VERSION,
                "maps": {
                    key: {
                        "layout": state.layout.value,
                        "positions": {
                            f"{level:02X}": list(corner)
                            for level, corner in sorted(state.positions.items())
                        },
                    }
                    for key, state in sorted(states.items())
                },
            }
        ),
    )
