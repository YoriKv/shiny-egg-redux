"""Where the world map puts Yoshi into a level: each slot's entrance, and
each used checkpoint page's re-entry, as a **landmark** on the level canvas.

A landmark is read from the entrance and midway tables through
:func:`shiny_egg.world_map.read`, as the workspace would save them, and
edited through :func:`~shiny_egg.world_map.set_entrance` and
:func:`~shiny_egg.world_map.set_midway`: the World Map window's records and
edits, seen from the level they lead into. An entrance also carries its
level's map arrival (:func:`shiny_egg.level_settings.map_arrivals`), which
the records file keeps by level, not by slot. ``docs/editor/world-map.md``
"On the level canvas" is the design. Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from shiny_egg import world_map
from shiny_egg.badges import Badge, Corner, Face, Role, Shape, Symbol
from shiny_egg.exits import arrival_name
from shiny_egg.level import CELL_SIDE
from shiny_egg.level_snapshot import drawn_row
from shiny_egg.marks import Box
from shiny_egg.stages import slot_label
from shiny_egg.world_map import Read, Texts, WorldMap

#: The files a landmark is read from: when neither reads otherwise, the
#: landmarks are the same.
SOURCES = (world_map.ENTRANCES_FILE, world_map.LEVEL_IDS)
#: The largest X or Y a record's byte holds.
CELL_MAX = 0xFF
#: A slot's entrance is a green flag and a checkpoint's re-entry a violet
#: one (``shiny_egg.ui.canvas.BADGE_COLORS``).
ENTRANCE = Face((Symbol.FLAG,), Role.ENTRANCE)
CHECKPOINT = Face((Symbol.FLAG,), Role.CHECKPOINT)


@dataclass(frozen=True)
class LandmarkKey:
    """Which landmark: a slot's entrance (``page`` ``None``), or its
    checkpoint page ``page``."""

    slot: int
    page: int | None = None


@dataclass(frozen=True)
class Landmark:
    """Where slot ``slot``'s entrance, or its checkpoint page ``page``, puts
    Yoshi: level ``level``, cell ``x``, ``y``, the top of the two he stands
    in, as a screen exit's landing is. ``state`` is a checkpoint's arrival
    state. An entrance's is its level's ``map_arrival``, ``None`` for the
    level intro; ``arrival_set`` says whether one can be set, which needs
    the project's Advanced level settings."""

    slot: int
    page: int | None
    level: int
    x: int
    y: int
    state: int = 0
    map_arrival: int | None = None
    arrival_set: bool = False

    @property
    def key(self) -> LandmarkKey:
        return LandmarkKey(self.slot, self.page)

    @property
    def is_entrance(self) -> bool:
        return self.page is None

    @property
    def kind(self) -> str:
        """``Entrance``, or ``Checkpoint, Page N`` as the World Map window
        numbers its pages."""
        return "Entrance" if self.is_entrance else f"Checkpoint, Page {self.page}"

    @property
    def stage(self) -> str:
        return slot_label(self.slot)

    @property
    def cell(self) -> tuple[int, int]:
        """The cell its marker covers, held on the level's last row."""
        return self.x, drawn_row(self.y)

    def box(self) -> Box:
        """What its marker covers, in picture pixels."""
        x, y = self.cell
        return x * CELL_SIDE, y * CELL_SIDE, CELL_SIDE, CELL_SIDE

    def covers(self, cell: tuple[int, int]) -> bool:
        return cell == self.cell

    def badge(self) -> Badge:
        """Its marker, a flag on its cell, keyed as its label is."""
        face = ENTRANCE if self.is_entrance else CHECKPOINT
        return Badge(
            self.box(), Corner.MIDDLE, face, Shape.MARKER, ("landmark", self.key)
        )

    def label(self) -> tuple[str, str]:
        """What the canvas writes beside its marker, and the short form."""
        if self.is_entrance:
            return self.stage, self.stage
        return f"{self.stage} Page {self.page}", f"{self.stage}:{self.page}"

    def described(self) -> str:
        """In a sentence, for the status bar."""
        where = f"cell {self.x}, {self.y}"
        if self.is_entrance:
            said = f"{self.stage}'s entrance from the world map, {where}"
            if self.map_arrival is None:
                return said
            return f"{said}: {arrival_name(self.map_arrival)}"
        return (
            f"{self.stage}'s checkpoint, page {self.page}, {where}: "
            f"{arrival_name(self.state)}"
        )

    @property
    def step(self) -> str:
        """The undo step an edit of it is, as the World Map window names
        it."""
        made = world_map.ENTRANCE_STEP if self.is_entrance else world_map.MIDWAY_STEP
        return made.format(self.stage)

    def moved(self, dx: int, dy: int) -> Landmark:
        """This landmark ``dx``, ``dy`` cells along, held inside what a
        record's X and Y bytes hold."""
        return replace(
            self,
            x=max(0, min(CELL_MAX, self.x + dx)),
            y=max(0, min(CELL_MAX, self.y + dy)),
        )


def landmarks(
    found: WorldMap, arrivals: dict[int, int] | None = None
) -> tuple[Landmark, ...]:
    """Every slot's entrance and used checkpoint pages, by slot, the
    entrance first. ``arrivals`` are the map arrivals by level
    (:func:`shiny_egg.level_settings.map_arrivals`), ``None`` where none can
    be set."""
    marks = []
    for slot in range(world_map.SLOTS):
        entrance = found.entrance(slot)
        if entrance is not None:
            marks.append(
                Landmark(
                    slot,
                    None,
                    entrance.plays,
                    entrance.x,
                    entrance.y,
                    map_arrival=(arrivals or {}).get(entrance.plays),
                    arrival_set=arrivals is not None,
                )
            )
        for page, midway in enumerate(found.midways_of(slot)):
            if midway.used:
                marks.append(
                    Landmark(slot, page, midway.plays, midway.x, midway.y, midway.state)
                )
    return tuple(marks)


def into(marks: tuple[Landmark, ...], level: int) -> tuple[Landmark, ...]:
    """Those of ``marks`` that put Yoshi into ``level``."""
    return tuple(mark for mark in marks if mark.level == level)


def edited(read_file: Read, after: Landmark) -> Texts:
    """The files with the record ``after`` is of made to hold its cell and
    state, the record's other bytes as they are."""
    found = world_map.read(read_file)
    if after.is_entrance:
        entrance = found.entrance(after.slot)
        return world_map.set_entrance(
            read_file, after.slot, replace(entrance, x=after.x, y=after.y)
        )
    midway = found.midways_of(after.slot)[after.page]
    return world_map.set_midway(
        read_file,
        after.slot,
        after.page,
        replace(midway, x=after.x, y=after.y, state=after.state),
    )
