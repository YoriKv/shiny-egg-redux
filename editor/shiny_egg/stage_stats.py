"""Level > Statistics' stages: the rooms a play of a stage is counted in,
their totals, and what the totals and the item memory mean for a perfect
score, as an itemized report.

**A stage's rooms** (:func:`play_rooms`) are those of its
:class:`~shiny_egg.stages.Stage` a play entered from the world map reaches,
from its entry and its middle-ring starts. The game clears the item memory
only on entering from the map (``CODE_01AFA4``), so those rooms are one
session of it: two of them that share an Item Memory value share a table,
and two items on one bit are one item to the game.

:func:`read` reads a level and each stage it is played in from the
workspace, off the UI thread. ``docs/editor/statistics.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace

from shiny_egg import header
from shiny_egg.build import UnpricedUntilBuilt
from shiny_egg.findings import (
    Finding,
    Place,
    Severity,
    listed,
    ordered,
    records_place,
    room_findings,
    what,
)
from shiny_egg.level_budget import Budget, budget, read_level_data
from shiny_egg.level_settings import LevelSettingsError, every_loaded_graphics
from shiny_egg.level_stats import (
    FLOWERS_NEEDED,
    RED_COINS_NEEDED,
    STAR_CAP,
    START_STARS,
    Measure,
    Remembered,
    RoomStats,
    Slot,
    file_bytes,
    room_stats,
    value_name,
)
from shiny_egg.levels import blank_level, level_ids, read_objects, read_sprites
from shiny_egg.preview import MIDWAY_INDEXES, MIDWAYS, patched
from shiny_egg.project_audio import music_names
from shiny_egg.stages import (
    DOOR_WARPS,
    DOOR_WARPS_END,
    HEADER_BITS,
    HEADER_BITS_END,
    PROPERTIES,
    PROPERTIES_END,
    Stage,
    StageMap,
    door_warps,
    exits_of,
    holds_doors,
    midway_levels,
)
from shiny_egg.workspace import WorkspaceView
from yi_tools.rom_map import labels_beside, table

#: What a reading needs from the built ROM.
LABELS = (
    PROPERTIES,
    PROPERTIES_END,
    HEADER_BITS,
    HEADER_BITS_END,
    *MIDWAY_INDEXES.symbols,
    *MIDWAYS.symbols,
    DOOR_WARPS,
    DOOR_WARPS_END,
)


class Unbuilt(Exception):
    """The project has no built ROM to read the tables from."""


def _distances(
    stage: Stage, exits: Callable[[int], Iterable[int]], starts: Iterable[int]
) -> dict[int, int]:
    """Each room of ``stage`` by the fewest warps from ``starts``."""
    allowed = set(stage.rooms)
    found: dict[int, int] = {}
    waiting: deque[int] = deque()
    for start in starts:
        if start in allowed and start not in found:
            found[start] = 0
            waiting.append(start)
    while waiting:
        room = waiting.popleft()
        for destination in exits(room):
            if destination in allowed and destination not in found:
                found[destination] = found[room] + 1
                waiting.append(destination)
    return found


def play_rooms(
    stage: Stage,
    stage_map: StageMap,
    exits: Callable[[int], Iterable[int]],
    restarts: Callable[[Stage], Iterable[int]],
) -> tuple[int, ...]:
    """The rooms of ``stage`` a play of it is counted in, in its order: each
    room it reaches by ``exits`` from its entry and its middle-ring
    ``restarts`` in no more warps than any other stage of ``stage_map``
    reaches it. A room is in another stage's rooms when one of its exits
    leads there, as a shared bonus room's exit back to each stage that
    enters it does, though the play never takes it; the stage whose start is
    nearer is the one the room is played in, and a tie counts it in each."""
    mine = _distances(stage, exits, (stage.entry, *restarts(stage)))
    held = set(mine)
    theirs = [
        _distances(other, exits, (other.entry, *restarts(other)))
        for other in stage_map.stages
        if other is not stage and held & set(other.rooms)
    ]
    return tuple(
        room
        for room in stage.rooms
        if room in mine
        and all(mine[room] <= found.get(room, mine[room]) for found in theirs)
    )


# -- a stage ------------------------------------------------------------------


@dataclass(frozen=True)
class Totals:
    red_coins: int
    flowers: int
    #: The stars a play can hold at the goal, :data:`START_STARS` included,
    #: before the cap.
    stars: int
    #: ``None`` while a room is not measured.
    coins: int | None
    #: A room gives stars past any count: the cap can be reached.
    endless_stars: bool = False


def totals(rooms: Iterable[RoomStats]) -> Totals:
    held = list(rooms)
    coins = [room.coins for room in held]
    return Totals(
        sum(room.red_coins for room in held),
        sum(room.flowers for room in held),
        START_STARS + sum(room.stars for room in held),
        None if None in coins else sum(coins),
        any(room.endless_stars for room in held),
    )


def score_findings(found: Totals, routes: bool = False) -> list[Finding]:
    """What the totals mean for a perfect score. A stage with ``routes``
    counts every route's rooms, so its totals over what counts are not
    said."""
    said = []
    for subject, have, needed, over in (
        ("Red coins", found.red_coins, RED_COINS_NEEDED, "only {needed} count"),
        (
            "Flowers",
            found.flowers,
            FLOWERS_NEEDED,
            "each past the fifth gives a 1-up",
        ),
    ):
        if have < needed:
            said.append(
                Finding(
                    Severity.WARNING,
                    subject,
                    f"{have} of {needed}: {needed - have} short of a perfect score",
                )
            )
        elif have > needed and not routes:
            said.append(
                Finding(
                    Severity.NOTE,
                    subject,
                    f"{have} of {needed}: {have - needed} over,"
                    f" {over.format(needed=needed)}",
                )
            )
    if routes:
        said.append(
            Finding(
                Severity.NOTE,
                "Totals",
                "the Rotating Doors make alternative routes: the totals count every"
                " route's rooms",
            )
        )
    if found.stars < STAR_CAP and not found.endless_stars:
        said.append(
            Finding(
                Severity.WARNING,
                "Stars",
                f"at most {found.stars} of {STAR_CAP} at the goal, the"
                f" {START_STARS} a play starts with included",
            )
        )
    return said


def memory_findings(
    rooms: Iterable[RoomStats],
    name: Callable[[int], str],
    routes: bool = False,
    failed: Collection[int] = frozenset(),
) -> list[Finding]:
    """What sharing an Item Memory value does to rooms of one stage: a red
    coin, flower or key on a bit another of the rooms uses, collected in one
    room and so gone from the other. A play of a stage with ``routes`` visits
    some of its rooms, so these are notes there. A value waits for every
    room of it to be measured; one whose room is in ``failed``, which cannot
    be loaded, says so."""
    said = []
    by_value: dict[int, list[RoomStats]] = {}
    for room in rooms:
        by_value.setdefault(room.item_memory, []).append(room)
    severity = Severity.NOTE if routes else Severity.WARNING
    for value, sharing in sorted(by_value.items()):
        if len(sharing) < 2:
            continue
        subject = f"Item Memory {value_name(header.ITEM_MEMORY, value)}"
        lost = [room for room in sharing if room.level in failed]
        for room in lost:
            others = listed(
                [name(other.level) for other in sharing if other is not room]
            )
            said.append(
                Finding(
                    Severity.NOTE,
                    subject,
                    f"not checked: {name(room.level)} cannot be loaded, so its items"
                    f" are not compared with {others}'s",
                    (Place(room.level),),
                )
            )
        if lost or any(room.measured is None for room in sharing):
            continue
        uses: dict[Slot, dict[int, list[Remembered | int]]] = {}
        for room in sharing:
            for slot, items in room.slots().items():
                uses.setdefault(slot, {})[room.level] = items
        for (page, column), held in sorted(uses.items()):
            precious = {
                level: [
                    item
                    for item in items
                    if isinstance(item, Remembered) and item.precious
                ]
                for level, items in sorted(held.items())
            }
            if len(held) < 2 or not any(precious.values()):
                continue
            whose = listed(
                [
                    f"{name(level)}'s {what(items)}"
                    for level, items in sorted(held.items())
                ]
            )
            said.append(
                Finding(
                    severity,
                    subject,
                    f"page {page}, column {column}: {whose} share one bit; whichever"
                    f" is collected first, the others are gone when their room is"
                    f" entered",
                    tuple(
                        records_place(level, items)
                        for level, items in precious.items()
                        if items
                    ),
                )
            )
    return said


@dataclass(frozen=True)
class StageStats:
    stage: Stage
    rooms: tuple[RoomStats, ...]

    @property
    def totals(self) -> Totals:
        return totals(self.rooms)

    @property
    def routes(self) -> bool:
        """A room places the Rotating Doors: the rooms are alternative
        routes, and a play visits some of them."""
        return any(room.doors for room in self.rooms)

    def findings(
        self, name: Callable[[int], str], failed: Collection[int] = frozenset()
    ) -> list[Finding]:
        """Every finding of the stage, worst first, ``name`` naming a level
        and ``failed`` the rooms that cannot be loaded. A stage played
        before the world map has no score to find about."""
        routes = self.routes
        said = [] if self.stage.opening else score_findings(self.totals, routes)
        said += memory_findings(self.rooms, name, routes, failed)
        if any(
            room.measured is None and room.level not in failed for room in self.rooms
        ):
            said.append(
                Finding(
                    Severity.NOTE, "Item Memory", "found once every room is counted"
                )
            )
        for room in self.rooms:
            said += room_findings(room, name)
        return ordered(said)


# -- reading ------------------------------------------------------------------


@dataclass(frozen=True)
class Reading:
    """The current level and each stage it is played in, read from the
    project as Save would leave it."""

    level: int
    #: Every room the reading counts, the level's own among them.
    rooms: Mapping[int, RoomStats]
    #: Each stage the level is played in, with the rooms a play of it is
    #: counted in (:func:`play_rooms`); none for a level in no stage.
    stages: tuple[tuple[Stage, tuple[int, ...]], ...] = ()
    #: Each room's object stream as Save would leave it: what its
    #: :class:`Measure` is taken of.
    streams: Mapping[int, bytes] = field(default_factory=dict)
    #: The level's level-data budget (:func:`shiny_egg.level_budget.budget`);
    #: ``None`` too while it waits on a build
    #: (:class:`~shiny_egg.build.UnpricedUntilBuilt`).
    budget: Budget | None = None
    #: Each music setting's name, as the header's combo reads it
    #: (:func:`shiny_egg.project_audio.music_names`).
    music: Mapping[int, str] = field(default_factory=dict)

    @property
    def room(self) -> RoomStats:
        return self.rooms[self.level]

    def stage_stats(self) -> tuple[StageStats, ...]:
        return tuple(
            StageStats(stage, tuple(self.rooms[room] for room in rooms))
            for stage, rooms in self.stages
        )

    def joined(self, measures: Mapping[int, Measure]) -> Reading:
        """The reading with ``measures`` joined to the rooms they are of."""
        return Reading(
            self.level,
            {
                level: _with(room, measures.get(level))
                for level, room in self.rooms.items()
            },
            self.stages,
            self.streams,
            self.budget,
            self.music,
        )


def _with(room: RoomStats, measured: Measure | None) -> RoomStats:
    if measured is None:
        return room
    return replace(room, measured=measured)


def read(
    view: WorkspaceView,
    stage_map: StageMap,
    patches: Mapping[int, bytes],
    level: int,
) -> Reading:
    """``level`` and each stage it is played in, from ``view``, with the
    level's budget; run off the UI thread. The tables are its built ROM's
    with the patch set ``patches`` laid over it, as a load that carries the
    set holds them. A project not built yet raises :class:`Unbuilt`."""
    project = view.project
    if not project.built:
        raise Unbuilt("the project is not built yet")
    rom = project.rom
    image = patched(rom.read_bytes(), 0, patches)
    names = labels_beside(rom, LABELS)
    properties = table(image, names, PROPERTIES, PROPERTIES_END)
    bits = table(image, names, HEADER_BITS, HEADER_BITS_END)
    doors = door_warps(table(image, names, DOOR_WARPS, DOOR_WARPS_END))
    indexes = table(image, names, *MIDWAY_INDEXES.symbols)
    records = table(image, names, *MIDWAYS.symbols)
    files: dict[int, tuple[bytes, bytes]] = {}

    def files_of(room: int) -> tuple[bytes, bytes]:
        if room not in files:
            files[room] = (
                read_objects(view.read_file, room),
                read_sprites(view.read_file, room),
            )
        return files[room]

    def exits(room: int) -> tuple[int, ...]:
        stream, sprite_stream = files_of(room)
        found = exits_of(stream, properties)
        return found + doors if holds_doors(sprite_stream) else found

    played = []
    for stage in stage_map.stages_of(level):
        rooms = play_rooms(
            stage,
            stage_map,
            exits,
            lambda other: midway_levels(indexes, records, other.slot),
        )
        if level in rooms:
            played.append((stage, rooms))
    counted = {level, *(room for _, rooms in played for room in rooms)}
    listed_levels = set(level_ids(project))
    blank = {
        destination
        for room in counted
        for destination in exits_of(files_of(room)[0], properties)
        if destination not in listed_levels or blank_level(view.read_file, destination)
    }
    try:
        settings = every_loaded_graphics(view)
    except LevelSettingsError:
        # Laid over no level: the level pane's gather says why.
        settings = {}
    try:
        found = budget(read_level_data(project), view.changes, level)
    except UnpricedUntilBuilt:
        # Known once the build owed has priced the compressed graphics, as
        # the status bar's budget says; the window reads again as it lands.
        found = None
    return Reading(
        level,
        {
            room: room_stats(
                room,
                *files_of(room),
                properties,
                bits,
                file_bytes(view, room),
                blank,
                graphics=settings.get(room),
            )
            for room in sorted(counted)
        },
        tuple(played),
        {room: files_of(room)[0] for room in counted},
        found,
        music_names(project),
    )
