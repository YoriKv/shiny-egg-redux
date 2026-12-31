"""Level > Statistics' stages: the levels a play of a stage is counted in,
their totals, and what the totals and the item memory mean for a perfect
score, as an itemized report.

**A stage's levels** (:func:`play_levels`) are those of its
:class:`~shiny_egg.stages.Stage` a play entered from the world map reaches,
from its entry and its middle-ring starts. The game clears the item memory
only on entering from the map (``CODE_01AFA4``), so those levels are one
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

from shiny_egg.build import UnpricedUntilBuilt
from shiny_egg.findings import (
    SHARED,
    SHARED_DETAIL,
    Finding,
    Severity,
    entries,
    level_findings,
    ordered,
)
from shiny_egg.level_budget import Budget, budget, read_level_data
from shiny_egg.level_settings import (
    LevelSettingsError,
    every_loaded_doors,
    every_loaded_graphics,
    every_loaded_music,
)
from shiny_egg.level_stats import (
    FLOWERS_NEEDED,
    RED_COINS_NEEDED,
    STAR_CAP,
    START_STARS,
    CoinCells,
    LevelStats,
    Measure,
    Remembered,
    Slot,
    file_bytes,
    stats_of,
)
from shiny_egg.levels import blank_level, level_ids, read_objects, read_sprites
from shiny_egg.preview import MIDWAY_INDEXES, MIDWAYS, patched
from shiny_egg.project_audio import music_names
from shiny_egg.sprite_regions import shown_rows
from shiny_egg.stages import (
    DOOR_WARPS,
    DOOR_WARPS_END,
    HEADER_BITS,
    HEADER_BITS_END,
    PROPERTIES,
    PROPERTIES_END,
    Stage,
    StageMap,
    exits_of,
    leads_to,
    midway_levels,
)
from shiny_egg.workspace import WorkspaceView
from shiny_egg.yoshi_modes import missing_modes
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
    """Each level of ``stage`` by the fewest warps from ``starts``."""
    allowed = set(stage.levels)
    found: dict[int, int] = {}
    waiting: deque[int] = deque()
    for start in starts:
        if start in allowed and start not in found:
            found[start] = 0
            waiting.append(start)
    while waiting:
        level = waiting.popleft()
        for destination in exits(level):
            if destination in allowed and destination not in found:
                found[destination] = found[level] + 1
                waiting.append(destination)
    return found


def play_levels(
    stage: Stage,
    stage_map: StageMap,
    exits: Callable[[int], Iterable[int]],
    restarts: Callable[[Stage], Iterable[int]],
) -> tuple[int, ...]:
    """The levels of ``stage`` a play of it is counted in, in its order: each
    level it reaches by ``exits`` from its entry and its middle-ring
    ``restarts`` in no more warps than any other stage of ``stage_map``
    reaches it. A level is in another stage's levels when one of its exits
    leads there, as a shared bonus level's exit back to each stage that
    enters it does, though the play never takes it; the stage whose start is
    nearer is the one the level is played in, and a tie counts it in each."""
    mine = _distances(stage, exits, (stage.entry, *restarts(stage)))
    held = set(mine)
    theirs = [
        _distances(other, exits, (other.entry, *restarts(other)))
        for other in stage_map.stages
        if other is not stage and held & set(other.levels)
    ]
    return tuple(
        level
        for level in stage.levels
        if level in mine
        and all(mine[level] <= found.get(level, mine[level]) for found in theirs)
    )


# -- a stage ------------------------------------------------------------------


@dataclass(frozen=True)
class Totals:
    red_coins: int
    flowers: int
    #: The stars a play can hold at the goal, :data:`START_STARS` included,
    #: before the cap.
    stars: int
    #: ``None`` while a level is not measured.
    coins: int | None
    #: A level gives stars past any count: the cap can be reached.
    endless_stars: bool = False


def totals(levels: Iterable[LevelStats]) -> Totals:
    held = list(levels)
    coins = [stats.coins for stats in held]
    return Totals(
        sum(stats.red_coins for stats in held),
        sum(stats.flowers for stats in held),
        START_STARS + sum(stats.stars for stats in held),
        None if None in coins else sum(coins),
        any(stats.endless_stars for stats in held),
    )


def score_findings(found: Totals, routes: bool = False) -> list[Finding]:
    """What the totals mean for a perfect score. A stage with ``routes``
    counts every route's levels, so its totals over what counts are not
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
                " route's levels",
            )
        )
    if found.stars < STAR_CAP and not found.endless_stars:
        said.append(
            Finding(
                Severity.WARNING,
                "Stars",
                f"at most {found.stars} of {STAR_CAP} at the goal, including the"
                f" {START_STARS} you start with",
            )
        )
    return said


def memory_findings(
    levels: Iterable[LevelStats],
    name: Callable[[int], str],
    failed: Collection[int] = frozenset(),
) -> list[Finding]:
    """What sharing an Item Memory value does to levels of one stage: a red
    coin, flower or key on a bit another of the levels uses, collected in one
    level and so gone from the other. A value waits for every
    level of it to be measured. A level in ``failed`` cannot be loaded, so it
    is left out: those are the boss levels, which hold nothing to collect."""
    return [
        Finding(
            Severity.WARNING,
            SHARED,
            SHARED_DETAIL,
            items=tuple(
                entry
                for level, items in sorted(held.items())
                for entry in entries(level, items, name(level))
            ),
        )
        for _, held in across(levels, failed)
    ]


def across(
    levels: Iterable[LevelStats], failed: Collection[int] = frozenset()
) -> list[tuple[Slot, dict[int, list[Remembered | CoinCells]]]]:
    """Each item-memory bit that levels sharing an Item Memory value both
    use, a red coin, flower or key among its items: the bit, and each
    level's items on it. :func:`memory_findings` has when it is known."""
    found = []
    by_value: dict[int, list[LevelStats]] = {}
    for stats in levels:
        if stats.level not in failed:
            by_value.setdefault(stats.item_memory, []).append(stats)
    for _, sharing in sorted(by_value.items()):
        if len(sharing) < 2 or any(stats.measured is None for stats in sharing):
            continue
        uses: dict[Slot, dict[int, list[Remembered | CoinCells]]] = {}
        for stats in sharing:
            for slot, items in stats.slots().items():
                uses.setdefault(slot, {})[stats.level] = items
        for slot, held in sorted(uses.items()):
            if len(held) >= 2 and any(
                isinstance(item, Remembered) and item.precious
                for items in held.values()
                for item in items
            ):
                found.append((slot, held))
    return found


@dataclass(frozen=True)
class StageStats:
    stage: Stage
    levels: tuple[LevelStats, ...]

    @property
    def totals(self) -> Totals:
        return totals(self.levels)

    @property
    def routes(self) -> bool:
        """A level places the Rotating Doors: the levels are alternative
        routes, and a play visits some of them."""
        return any(stats.doors for stats in self.levels)

    def findings(
        self, name: Callable[[int], str], failed: Collection[int] = frozenset()
    ) -> list[Finding]:
        """Every finding of the stage, worst first, ``name`` naming a level
        and ``failed`` the levels that cannot be loaded. A stage played
        before the world map has no score to find about."""
        routes = self.routes
        said = [] if self.stage.opening else score_findings(self.totals, routes)
        said += memory_findings(self.levels, name, failed)
        # A bit levels share is one finding, theirs: not a level's own too.
        theirs: dict[int, set[Slot]] = {}
        for slot, held in across(self.levels, failed):
            for level in held:
                theirs.setdefault(level, set()).add(slot)
        for stats in self.levels:
            said += level_findings(stats, name, theirs.get(stats.level, ()))
        return ordered(said)

    def checking(self, failed: Collection[int] = frozenset()) -> bool:
        """A level is still to be measured, so the item memory and what
        needs a level loaded are not checked yet; ``failed`` as in
        :meth:`findings`."""
        return any(
            stats.measured is None and stats.level not in failed
            for stats in self.levels
        )


# -- reading ------------------------------------------------------------------


@dataclass(frozen=True)
class Reading:
    """The current level and each stage it is played in, read from the
    project as Save would leave it."""

    level_id: int
    #: Every level the reading counts, the current level among them.
    levels: Mapping[int, LevelStats]
    #: Each stage the level is played in, with the levels a play of it is
    #: counted in (:func:`play_levels`); none for a level in no stage.
    stages: tuple[tuple[Stage, tuple[int, ...]], ...] = ()
    #: Each level's object stream as Save would leave it: what its
    #: :class:`Measure` is taken of.
    streams: Mapping[int, bytes] = field(default_factory=dict)
    #: The level's level-data budget (:func:`shiny_egg.level_budget.budget`);
    #: ``None`` too while it is :attr:`unpriced`.
    budget: Budget | None = None
    #: Each music setting's name, as the header's combo reads it
    #: (:func:`shiny_egg.project_audio.music_names`).
    music: Mapping[int, str] = field(default_factory=dict)
    #: The budget waits on a build (:class:`~shiny_egg.build.UnpricedUntilBuilt`).
    unpriced: bool = False

    @property
    def level(self) -> LevelStats:
        """The current level's."""
        return self.levels[self.level_id]

    def stage_stats(self) -> tuple[StageStats, ...]:
        return tuple(
            StageStats(stage, tuple(self.levels[level] for level in levels))
            for stage, levels in self.stages
        )

    def joined(self, measures: Mapping[int, Measure]) -> Reading:
        """The reading with ``measures`` joined to the levels they are of."""
        return Reading(
            self.level_id,
            {
                level: _with(stats, measures.get(level))
                for level, stats in self.levels.items()
            },
            self.stages,
            self.streams,
            self.budget,
            self.music,
            self.unpriced,
        )


def _with(stats: LevelStats, measured: Measure | None) -> LevelStats:
    if measured is None:
        return stats
    return replace(stats, measured=measured)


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
    doors = table(image, names, DOOR_WARPS, DOOR_WARPS_END)
    own_doors = every_loaded_doors(view)
    indexes = table(image, names, *MIDWAY_INDEXES.symbols)
    records = table(image, names, *MIDWAYS.symbols)
    files: dict[int, tuple[bytes, bytes]] = {}

    def files_of(wanted: int) -> tuple[bytes, bytes]:
        if wanted not in files:
            files[wanted] = (
                read_objects(view.read_file, wanted),
                read_sprites(view.read_file, wanted),
            )
        return files[wanted]

    def exits(wanted: int) -> tuple[int, ...]:
        return leads_to(*files_of(wanted), properties, own_doors.get(wanted, doors))

    played = []
    for stage in stage_map.stages_of(level):
        levels = play_levels(
            stage,
            stage_map,
            exits,
            lambda other: midway_levels(indexes, records, other.slot),
        )
        if level in levels:
            played.append((stage, levels))
    counted = {level, *(each for _, levels in played for each in levels)}
    listed_levels = set(level_ids(project))
    blank = {
        destination
        for each in counted
        for destination in exits_of(files_of(each)[0], properties)
        if destination not in listed_levels or blank_level(view.read_file, destination)
    }
    try:
        settings = every_loaded_graphics(view)
        music = every_loaded_music(view)
        missing = missing_modes(view)
    except LevelSettingsError:
        # Laid over no level: the level pane's gather says why.
        settings, music, missing = {}, {}, {}
    changers = shown_rows(view)
    unpriced = False
    try:
        found = budget(read_level_data(project), view.changes, level)
    except UnpricedUntilBuilt:
        # Known once the build owed has priced the compressed graphics; the
        # window reads again as it lands.
        found = None
        unpriced = True
    return Reading(
        level,
        {
            each: stats_of(
                each,
                *files_of(each),
                properties,
                bits,
                file_bytes(view, each),
                blank,
                graphics=settings.get(each),
                music=music.get(each),
                missing_mode=missing.get(each),
                changers=changers,
            )
            for each in sorted(counted)
        },
        tuple(played),
        {each: files_of(each)[0] for each in counted},
        found,
        music_names(project),
        unpriced,
    )
