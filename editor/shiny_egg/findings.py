"""Level > Statistics' report: each :class:`Finding` with its
:class:`Severity` and the :class:`Place` it is about, and the checks of one
room (:func:`room_findings`) and of the level data's room
(:func:`budget_findings`). :mod:`shiny_egg.stage_stats` adds a stage's own.

A room's checks reuse what the editor says elsewhere: the placement caps
(:mod:`shiny_egg.sprite_caps`), the required needs
(:mod:`shiny_egg.sprite_neighbors`), the spriteset
(:func:`shiny_egg.list_filters.in_spriteset`) and the budget
(:mod:`shiny_egg.level_budget`). ``docs/editor/statistics.md`` is the
design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import IntEnum

from shiny_egg import header, sprite_caps, sprite_catalog
from shiny_egg.asset_loading import SPRITE_SLOTS
from shiny_egg.level_budget import Budget, over_text
from shiny_egg.level_stats import SPRITE_LIMIT, Remembered, RoomStats, value_name
from shiny_egg.levels import label
from shiny_egg.sprite_catalog import info as sprite_info
from shiny_egg.sprite_neighbors import STOPS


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
    """Where a finding is: records of ``level`` by their stream indexes, or
    the exit on a screen of it; with neither, the level itself."""

    level: int
    objects: tuple[int, ...] = ()
    sprites: tuple[int, ...] = ()
    exit: int | None = None


@dataclass(frozen=True)
class Finding:
    """One item of the report."""

    severity: Severity
    #: What it is about: a total, a room's name, an Item Memory table.
    subject: str
    #: The fact, lower-case and with no closing full stop.
    detail: str
    #: Where it is, in each level it touches; none for a total.
    places: tuple[Place, ...] = ()


def ordered(found: Iterable[Finding]) -> list[Finding]:
    """``found`` errors first, then warnings, then notes, each in its
    order."""
    return sorted(found, key=lambda item: item.severity)


def listed(parts: list[str]) -> str:
    """``parts`` as prose: ``A``, ``A and B``, ``A, B and C``."""
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def what(items: list[Remembered | int]) -> str:
    """The records and coin cells on one item-memory bit, in words."""
    parts = [item.name for item in items if isinstance(item, Remembered)]
    cells = sum(item for item in items if isinstance(item, int))
    if cells:
        parts.append(f"{cells} coin cell{'' if cells == 1 else 's'}")
    return listed(parts)


def records_place(level: int, records: Iterable[Remembered]) -> Place:
    """The place of ``records``, each in its stream, in ``level``."""
    held = list(records)
    return Place(
        level,
        objects=tuple(item.index for item in held if not item.sprite),
        sprites=tuple(item.index for item in held if item.sprite),
    )


def room_findings(room: RoomStats, name: Callable[[int], str]) -> list[Finding]:
    """What is wrong within one room, ``name`` naming it; what needs it
    loaded waits for :attr:`RoomStats.measured`."""
    level = room.level
    subject = name(level)
    said = []
    if room.sprites > SPRITE_LIMIT:
        past = tuple(range(SPRITE_LIMIT, room.sprites))
        said.append(
            Finding(
                Severity.ERROR,
                subject,
                f"{room.sprites} sprites: the game keeps {SPRITE_LIMIT}, and those"
                f" past it spawn again or not at all",
                (Place(level, sprites=past),),
            )
        )
    said += _cap_findings(room, subject)
    for item in room.empty_warps:
        said.append(
            Finding(
                Severity.WARNING,
                subject,
                f"the exit on screen ${item.screen:02X} warps to"
                f" {label(item.destination)}, a blank level",
                (Place(level, exit=item.screen),),
            )
        )
    measured = room.measured
    if measured is None:
        return said
    stopped = measured.stopped
    if stopped is not None:
        why = (
            "which runs off the grid"
            if measured.off_grid is not None
            else "where the level's pages run out"
        )
        said.append(
            Finding(
                Severity.ERROR,
                subject,
                f"does not load whole: the loader stops at object {stopped}, {why};"
                f" the counts are of what loads",
                (Place(level, objects=(stopped,)),),
            )
        )
    spriteset = f"spriteset {value_name(header.SPRITE_TILESET, room.spriteset)}"
    if room.graphics is not None and any(
        file is not None for file in room.graphics[SPRITE_SLOTS]
    ):
        spriteset += " as its Level Graphics change it"
    for id, indexes in sorted(measured.unloaded.items()):
        said.append(
            Finding(
                Severity.WARNING,
                subject,
                f"{_placed(id, len(indexes))}: its graphics are not in"
                f" {spriteset}, so it draws from the common page",
                (Place(level, sprites=indexes),),
            )
        )
    off_level = room.off_level
    if off_level:
        said.append(
            Finding(
                Severity.NOTE,
                subject,
                f"{listed([item.name for item in off_level])}: on a screen with no"
                f" page, off the level's terrain: it spawns there, and a play may"
                f" not reach it",
                (records_place(level, off_level),),
            )
        )
    unmet: dict[tuple[int, str], list[int]] = {}
    for index, need in measured.unmet:
        unmet.setdefault((room.placed[index].id, need.missing), []).append(index)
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
    said += _bit_findings(room, subject)
    return said


def _placed(id: int, count: int) -> str:
    """Sprite ``id`` by name, with how many are placed past one."""
    name = sprite_info(id).name
    return name if count == 1 else f"{name}, {count} placed"


def _cap_findings(room: RoomStats, subject: str) -> list[Finding]:
    """Each placement cap the room's sprites exceed, as Properties says it."""
    groups: dict[sprite_caps.Cap, list[int]] = {}
    for index, record in enumerate(room.placed):
        found = sprite_caps.cap(record.id)
        if found is not None:
            groups.setdefault(found, []).append(index)
    counts = sprite_caps.counts(room.placed)
    said = []
    for indexes in groups.values():
        ids = sorted({room.placed[index].id for index in indexes})
        count = counts[ids[0]]
        if count.exceeded:
            names = listed([sprite_info(id).name for id in ids])
            said.append(
                Finding(
                    Severity.WARNING,
                    subject,
                    f"{names}: {count.said}",
                    (Place(room.level, sprites=tuple(indexes)),),
                )
            )
    return said


def _bit_findings(room: RoomStats, subject: str) -> list[Finding]:
    """A red coin, flower or key on an item-memory bit another item of the
    room uses. A sprite reads its bit as its Init runs, a coin cell as it is
    stamped, so the item taken first hides the rest only once they spawn or
    the room loads again."""
    said = []
    for (page, column), items in sorted(room.slots().items()):
        records = [item for item in items if isinstance(item, Remembered)]
        precious = [item for item in records if item.precious]
        shared = sum(item if isinstance(item, int) else 1 for item in items)
        if not precious or shared < 2:
            continue
        where = f"page {page}, column {column}: {what(items)} share one item-memory bit"
        place = (records_place(room.level, precious),)
        if len(precious) > 1:
            said.append(
                Finding(
                    Severity.WARNING,
                    subject,
                    f"{where}: collecting one hides the others the next time they"
                    f" spawn or the room loads",
                    place,
                )
            )
            continue
        coins = all(item.coin for item in records if not item.precious)
        taken = "a coin there" if coins else "another item there"
        said.append(
            Finding(
                Severity.NOTE,
                subject,
                f"{where}: {taken} taken first hides the {precious[0].name} the"
                f" next time it spawns or the room loads",
                place,
            )
        )
    return said


def budget_findings(
    level: int, found: Budget | None, name: Callable[[int], str]
) -> list[Finding]:
    """The level data past its room, which the build refuses: ``found`` is
    ``level``'s budget (:func:`shiny_egg.level_budget.budget`)."""
    if found is None or not found.over:
        return []
    return [Finding(Severity.ERROR, name(level), over_text(found), (Place(level),))]
