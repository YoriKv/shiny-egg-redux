"""Level > Statistics' report: each :class:`Finding` with its
:class:`Severity`, the :class:`Place` it is about and the :class:`Entry`
items it lists, and the checks of one
level (:func:`level_findings`) and of the level data's room
(:func:`budget_findings`). :mod:`shiny_egg.stage_stats` adds a stage's own.
Which of them a report shows is :func:`shown`; how many of each severity,
:func:`tally`.

A level's checks reuse what the editor says elsewhere: the placement caps
(:mod:`shiny_egg.sprite_caps`), the required needs
(:mod:`shiny_egg.sprite_neighbors`), the spriteset
(:func:`shiny_egg.list_filters.in_spriteset`) and the budget
(:mod:`shiny_egg.level_budget`). The Rotating Doors' reach is its own.
``docs/editor/statistics.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from enum import IntEnum

from shiny_egg import header, sprite_caps, sprite_catalog
from shiny_egg.asset_loading import SPRITE_SLOTS
from shiny_egg.level_budget import Budget, over_text
from shiny_egg.level_snapshot import screen_of
from shiny_egg.level_stats import (
    SPRITE_LIMIT,
    CoinCells,
    LevelStats,
    Remembered,
    Slot,
    value_name,
)
from shiny_egg.levels import label
from shiny_egg.sprite_catalog import info as sprite_info
from shiny_egg.sprite_neighbors import STOPS
from shiny_egg.stages import ROTATING_DOORS


class Severity(IntEnum):
    """How much a finding matters; a report lists the worst first."""

    #: The game breaks, or the build refuses the project.
    ERROR = 0
    #: Something is lost or wrong in play.
    WARNING = 1
    #: True and worth knowing, not a fault.
    NOTE = 2


@dataclass(frozen=True)
class Place:
    """Where a finding is: records of ``level`` by their stream indexes, the
    exit on a screen of it, or a cell of it; with none, the level itself."""

    level: int
    objects: tuple[int, ...] = ()
    sprites: tuple[int, ...] = ()
    exit: int | None = None
    cell: tuple[int, int] | None = None


@dataclass(frozen=True)
class Entry:
    """One item a finding lists, and where it is."""

    text: str
    place: Place


@dataclass(frozen=True)
class Finding:
    """One item of the report."""

    severity: Severity
    #: What it is about: a total, a level's name, an Item Memory table.
    subject: str
    #: The fact, lower-case and with no closing period; a sentence of its own,
    #: capitalized, in a finding with :attr:`items`.
    detail: str
    #: Where it is, in each level it touches; none for a total.
    places: tuple[Place, ...] = ()
    #: What it is about, an item each, listed under it.
    items: tuple[Entry, ...] = ()


def ordered(found: Iterable[Finding]) -> list[Finding]:
    """``found`` errors first, then warnings, then notes, each in its
    order."""
    return sorted(found, key=lambda item: item.severity)


def shown(found: Iterable[Finding], severities: Collection[Severity]) -> list[Finding]:
    """``found`` of the ``severities`` a report shows, in their order."""
    return [item for item in found if item.severity in severities]


def tally(found: Iterable[Finding]) -> dict[Severity, int]:
    """How many of ``found`` are of each severity, none included."""
    counts = dict.fromkeys(Severity, 0)
    for item in found:
        counts[item.severity] += 1
    return counts


#: The columns of a screen, and the rows, the Rotating Doors' center may be on
#: for every door to land on its screen: they circle it two cells away, and
#: fall. The door Yoshi enters takes the exit of the screen he is on, and its
#: warp is in the center's (``CODE_rotating_door_set_exit``).
DOORS_COLUMNS = range(3, 14)
DOORS_ROWS = range(0, 14)


def _doors_findings(stats: LevelStats, subject: str) -> list[Finding]:
    """Each Rotating Doors sprite too near an edge of its screen."""
    return [
        Finding(
            Severity.WARNING,
            subject,
            f"{sprite_info(item.id).name} at cell {item.x}, {item.y}: too close to"
            f" the edge of screen ${screen_of(item.x, item.y):02X}, so a door may"
            f" land on the next screen and take that screen's exit",
            (Place(stats.level, sprites=(index,)),),
        )
        for index, item in enumerate(stats.placed)
        if item.id == ROTATING_DOORS
        and (item.x % 16 not in DOORS_COLUMNS or item.y % 16 not in DOORS_ROWS)
    ]


def listed(parts: list[str]) -> str:
    """``parts`` as prose: ``A``, ``A and B``, ``A, B and C``."""
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


#: The subject of every finding of items on one item-memory bit.
SHARED = "Objects/sprites share item memory"
#: What every such finding says, a sentence of its own after the subject's.
SHARED_DETAIL = "Collecting one marks both as already collected on next load"


def entries(
    level: int, items: list[Remembered | CoinCells], level_name: str
) -> tuple[Entry, ...]:
    """An entry for each record on one item-memory bit of ``level`` and one
    for its coin cells, each said to be in ``level_name`` at its cell, the
    coin cells' at the first of them, as the status bar words a cell."""
    said = []
    for item in items:
        if isinstance(item, Remembered):
            what, cell = item.name, (item.x, item.y)
            place = records_place(level, (item,))
        else:
            what = f"{item.count} coin{'' if item.count == 1 else 's'}"
            cell, place = item.cell, Place(level, cell=item.cell)
        said.append(Entry(f"{what} in {level_name}, cell {cell[0]}, {cell[1]}", place))
    return tuple(said)


def records_place(level: int, records: Iterable[Remembered]) -> Place:
    """The place of ``records``, each in its stream, in ``level``."""
    held = list(records)
    return Place(
        level,
        objects=tuple(item.index for item in held if not item.sprite),
        sprites=tuple(item.index for item in held if item.sprite),
    )


def level_findings(
    stats: LevelStats,
    name: Callable[[int], str],
    across: Collection[Slot] = (),
) -> list[Finding]:
    """What is wrong within one level, ``name`` naming it; what needs it
    loaded waits for :attr:`LevelStats.measured`. The item-memory bits in
    ``across`` are shared with another level, whose finding lists this
    level's items too, so they have none here."""
    level = stats.level
    subject = name(level)
    said = []
    if stats.sprites > SPRITE_LIMIT:
        past = tuple(range(SPRITE_LIMIT, stats.sprites))
        said.append(
            Finding(
                Severity.ERROR,
                subject,
                f"{stats.sprites} sprites: the game handles {SPRITE_LIMIT}, and the"
                f" rest appear late or not at all",
                (Place(level, sprites=past),),
            )
        )
    said += _cap_findings(stats, subject)
    said += _doors_findings(stats, subject)
    for item in stats.empty_warps:
        said.append(
            Finding(
                Severity.WARNING,
                subject,
                f"the exit on screen ${item.screen:02X} leads to"
                f" {label(item.destination)}, an empty level",
                (Place(level, exit=item.screen),),
            )
        )
    if stats.missing_mode is not None:
        said.append(
            Finding(
                Severity.ERROR,
                subject,
                f"its Yoshi mode is ${stats.missing_mode:02X}, which the project"
                f" does not have, so the ROM cannot be built: choose another in"
                f" Level > Level Header",
                (Place(level),),
            )
        )
    measured = stats.measured
    if measured is None:
        return said
    stopped = measured.stopped
    if stopped is not None:
        why = (
            "which is outside the level"
            if measured.off_grid is not None
            else "where the level runs out of screen pages"
        )
        said.append(
            Finding(
                Severity.ERROR,
                subject,
                f"does not load in full: loading stops at object {stopped}, {why};"
                f" the counts cover only what loads",
                (Place(level, objects=(stopped,)),),
            )
        )
    spriteset = f"spriteset {value_name(header.SPRITE_TILESET, stats.spriteset)}"
    if stats.graphics is not None and any(
        file is not None for file in stats.graphics[SPRITE_SLOTS]
    ):
        spriteset += " as its Level Graphics change it"
    unloaded = f"its graphics are not in {spriteset}"
    if any(changer.loads_file for changer in stats.changers):
        unloaded = (
            f"its graphics are not loaded where it is, by {spriteset} or by a"
            f" Sprite Graphics Changer"
        )
    for id, indexes in sorted(measured.unloaded.items()):
        said.append(
            Finding(
                Severity.WARNING,
                subject,
                f"{_placed(id, len(indexes))}: {unloaded}, so it may show the"
                f" wrong graphics",
                (Place(level, sprites=indexes),),
            )
        )
    off_level = stats.off_level
    if off_level:
        said.append(
            Finding(
                Severity.NOTE,
                subject,
                f"{listed([item.name for item in off_level])}: on a screen outside"
                f" the level's area: it still appears there, but the player may"
                f" not reach it",
                (records_place(level, off_level),),
            )
        )
    unmet: dict[tuple[int, str], list[int]] = {}
    for index, need in measured.unmet:
        unmet.setdefault((stats.placed[index].id, need.missing), []).append(index)
    for (id, missing), indexes in unmet.items():
        # A generator's stop with no generator to stop does nothing.
        stop = sprite_catalog.stock(id) in STOPS
        said.append(
            Finding(
                Severity.NOTE if stop else Severity.WARNING,
                subject,
                f"{_placed(id, len(indexes))}: {missing}",
                (Place(level, sprites=tuple(indexes)),),
            )
        )
    said += _bit_findings(stats, subject, across)
    return said


def _placed(id: int, count: int) -> str:
    """Sprite ``id`` by name, with how many are placed past one."""
    name = sprite_info(id).name
    return name if count == 1 else f"{name}, {count} placed"


def _cap_findings(stats: LevelStats, subject: str) -> list[Finding]:
    """Each placement cap the level's sprites exceed, as Properties says it."""
    groups: dict[sprite_caps.Cap, list[int]] = {}
    for index, record in enumerate(stats.placed):
        found = sprite_caps.cap(record.id)
        if found is not None:
            groups.setdefault(found, []).append(index)
    counts = sprite_caps.counts(stats.placed)
    said = []
    for indexes in groups.values():
        ids = sorted({stats.placed[index].id for index in indexes})
        count = counts[ids[0]]
        if count.exceeded:
            names = listed([sprite_info(id).name for id in ids])
            said.append(
                Finding(
                    Severity.WARNING,
                    subject,
                    f"{names}: {count.said}",
                    (Place(stats.level, sprites=tuple(indexes)),),
                )
            )
    return said


def _bit_findings(
    stats: LevelStats, level_name: str, across: Collection[Slot]
) -> list[Finding]:
    """A red coin, flower or key on an item-memory bit another item of the
    level uses. A sprite reads its bit as its Init runs, a coin cell as it is
    stamped, so the item taken first hides the rest only once they spawn or
    the level loads again: a note while they are all on one screen, which
    shows them together, a warning across screens."""
    said = []
    for slot, items in sorted(stats.slots().items()):
        if slot in across:
            continue
        records = [item for item in items if isinstance(item, Remembered)]
        precious = [item for item in records if item.precious]
        shared = sum(item.count if isinstance(item, CoinCells) else 1 for item in items)
        if not precious or shared < 2:
            continue
        severity = Severity.NOTE if len(_screens(items)) == 1 else Severity.WARNING
        said.append(
            Finding(
                severity,
                SHARED,
                SHARED_DETAIL,
                items=entries(stats.level, items, level_name),
            )
        )
    return said


def _screens(items: Iterable[Remembered | CoinCells]) -> set[int]:
    """The screens ``items`` are on."""
    return {
        screen
        for item in items
        for screen in (
            item.screens
            if isinstance(item, CoinCells)
            else (screen_of(item.x, item.y),)
        )
    }


def budget_findings(
    level: int,
    found: Budget | None,
    name: Callable[[int], str],
    unpriced: bool = False,
) -> list[Finding]:
    """The level data past its room, which the build refuses: ``found`` is
    ``level``'s budget (:func:`shiny_egg.level_budget.budget`), ``unpriced``
    while it waits on a build."""
    if unpriced:
        return [
            Finding(
                Severity.NOTE,
                "Level data",
                "its space is measured by the next build: File > Build",
            )
        ]
    if found is None or not found.over:
        return []
    return [Finding(Severity.ERROR, name(level), over_text(found), (Place(level),))]
