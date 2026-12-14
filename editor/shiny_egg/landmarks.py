"""Where the game puts Yoshi into a level: each slot's entrance, and each
used checkpoint page's re-entry, as a **landmark** on the level canvas; with
Advanced level settings on, each middle ring's own checkpoint
(:mod:`shiny_egg.ring_checkpoints`) in place of the pages, which its level's
document carries (:func:`ring_marks`).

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

from collections.abc import Collection, Iterable
from dataclasses import dataclass, replace

from shiny_egg import world_map
from shiny_egg.badges import Badge, Corner, Face, Role, Shape, Symbol
from shiny_egg.exits import arrival_name
from shiny_egg.level import CELL_SIDE
from shiny_egg.level_settings import CHECKPOINT_LABEL
from shiny_egg.level_snapshot import drawn_row
from shiny_egg.marks import Box
from shiny_egg.ring_checkpoints import Target
from shiny_egg.stages import slot_label
from shiny_egg.world_map import Read, Texts, WorldMap
from yi_tools.advanced_level_settings import ROWS, Checkpoint

#: The files a landmark is read from: when neither reads otherwise, the
#: landmarks are the same.
SOURCES = (world_map.ENTRANCES_FILE, world_map.LEVEL_IDS)
#: The largest X or Y a record's byte holds.
CELL_MAX = 0xFF
#: The largest Y a ring's checkpoint holds.
RING_ROW_MAX = ROWS[-1]
#: A slot's entrance is a green flag and a checkpoint's re-entry, a page's
#: or a ring's, a violet one (``shiny_egg.ui.canvas.BADGE_COLORS``).
ENTRANCE = Face((Symbol.FLAG,), Role.ENTRANCE)
CHECKPOINT = Face((Symbol.FLAG,), Role.CHECKPOINT)


#: A middle ring of the level: its record's uid and its cell.
type Ring = tuple[int, int, int]


@dataclass(frozen=True)
class LandmarkKey:
    """Which landmark: a slot's entrance (``page`` ``None``), its
    checkpoint page ``page``, or the checkpoint of the middle ring whose
    record's uid is ``ring`` (``slot`` ``None``)."""

    slot: int | None
    page: int | None = None
    ring: int | None = None


@dataclass(frozen=True)
class Landmark:
    """Where slot ``slot``'s entrance, or its checkpoint page ``page``, puts
    Yoshi: level ``level``, cell ``x``, ``y``, the top of the two he stands
    in, as a screen exit's landing is. ``state`` is a checkpoint's arrival
    state. An entrance's is its level's ``map_arrival``, ``None`` for the
    level intro; ``arrival_set`` says whether one can be set, which needs
    the project's Advanced level settings. A ring's checkpoint has no slot
    and its ``ring``, of the level it lands in: where it lands is ``x``,
    ``y`` and ``state``."""

    slot: int | None
    page: int | None
    level: int
    x: int
    y: int
    state: int = 0
    map_arrival: int | None = None
    arrival_set: bool = False
    ring: Ring | None = None

    @property
    def key(self) -> LandmarkKey:
        return LandmarkKey(
            self.slot, self.page, None if self.ring is None else self.ring[0]
        )

    @property
    def is_entrance(self) -> bool:
        return self.page is None and self.ring is None

    @property
    def is_ring(self) -> bool:
        return self.ring is not None

    @property
    def kind(self) -> str:
        """``Entrance``, ``Checkpoint, Page N`` as the World Map window
        numbers its pages, or ``Ring Checkpoint``."""
        if self.is_ring:
            return "Ring Checkpoint"
        return "Entrance" if self.is_entrance else f"Checkpoint, Page {self.page}"

    @property
    def stage(self) -> str:
        """The slot's name; for a ring's checkpoint, the ring's cell."""
        if self.is_ring:
            _uid, x, y = self.ring
            return f"Ring {x}, {y}"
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
        if self.is_ring:
            return self.stage, "Ring"
        if self.is_entrance:
            return self.stage, self.stage
        return f"{self.stage} Page {self.page}", f"{self.stage}:{self.page}"

    def described(self) -> str:
        """In a sentence, for the status bar."""
        where = f"cell {self.x}, {self.y}"
        if self.is_ring:
            return f"The checkpoint of {self.stage}, {where}: " + arrival_name(
                self.state
            )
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
        it, or a ring's checkpoint's."""
        if self.is_ring:
            return CHECKPOINT_LABEL
        made = world_map.ENTRANCE_STEP if self.is_entrance else world_map.MIDWAY_STEP
        return made.format(self.stage)

    @property
    def row_max(self) -> int:
        """The largest Y its record holds: a byte's, or a ring checkpoint's
        row."""
        return RING_ROW_MAX if self.is_ring else CELL_MAX

    def moved(self, dx: int, dy: int) -> Landmark:
        """This landmark ``dx``, ``dy`` cells along, held inside what its
        record's X and Y hold."""
        return replace(
            self,
            x=max(0, min(CELL_MAX, self.x + dx)),
            y=max(0, min(self.row_max, self.y + dy)),
        )


def landmarks(
    found: WorldMap, arrivals: dict[int, int] | None = None, pages: bool = True
) -> tuple[Landmark, ...]:
    """Every slot's entrance and used checkpoint pages, by slot, the
    entrance first; without ``pages``, the entrances alone, as with the
    rings' own checkpoints. ``arrivals`` are the map arrivals by level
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
        for page, midway in enumerate(found.midways_of(slot) if pages else ()):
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


def ring_marks(
    level: int, placed: Iterable[tuple[int, Checkpoint]]
) -> tuple[Landmark, ...]:
    """The checkpoint of each middle ring of ``level``, ``placed`` each its
    record's uid and checkpoint (:meth:`shiny_egg.edit.Level.ring_checkpoints`),
    as a landmark: those that land in ``level`` itself. One a stored entry
    sends into another level is drawn nowhere."""
    return tuple(
        Landmark(
            None,
            None,
            one.level,
            one.x,
            one.y,
            one.arrival,
            ring=(uid, one.ring_x, one.ring_y),
        )
        for uid, one in placed
        if one.level == level
    )


def target_of(mark: Landmark) -> Target:
    """Where a ring's landmark ``mark`` puts Yoshi."""
    return Target(mark.level, mark.x, mark.y, mark.state)


def ring_links(
    selected: Collection[int], chosen: Landmark | None, marks: Iterable[Landmark]
) -> tuple[tuple[int, Landmark], ...]:
    """The middle rings to link to their checkpoint's landmark among
    ``marks``, each its record's uid: the ring of ``chosen``, a ring's
    checkpoint selected, or the one ring ``selected`` alone."""
    if chosen is not None:
        return ((chosen.ring[0], chosen),) if chosen.is_ring else ()
    if len(selected) != 1:
        return ()
    (uid,) = selected
    return tuple((uid, mark) for mark in marks if mark.is_ring and mark.ring[0] == uid)
