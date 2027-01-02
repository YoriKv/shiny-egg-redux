"""Screen exits as a person reads them: the arrival states and the
mini-battles by name, and an exit in words. ``docs/editor/exits.md`` is the
design; ``docs/yi/level-data-engine.md`` the format and where each name is
from.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence

from shiny_egg.nicknames import LevelNames
from shiny_egg.objects import MINI_BATTLES, ScreenExit

#: The player's state on arriving through a warp, by its byte: every value
#: a shipped exit holds. Another is the game's to make of.
ARRIVALS = {
    0x00: "Placed",
    0x01: "Skis in",
    0x02: "Out of a pipe, right",
    0x03: "Out of a pipe, left",
    0x04: "Out of a pipe, down",
    0x05: "Out of a pipe, up",
    0x06: "Walks in, right",
    0x07: "Walks in, left",
    0x08: "Walks in, down",
    0x09: "Jumps in high",
    0x0A: "Flung in, to the moon",
}

#: Each of :data:`~shiny_egg.objects.MINI_BATTLES` by name, from the
#: routines ``DATA_bandit_minigame_init_ptrs`` names and the title cards the
#: game shows for it. The empty ones' routines return immediately.
BATTLE_NAMES = dict(
    zip(
        MINI_BATTLES,
        (
            "Throwing Balloons 1",
            "Throwing Balloons 2",
            "Throwing Balloons 3",
            "Empty",
            "Gather Coins",
            "Popping Balloons, left",
            "Popping Balloons, right",
            "Empty",
            "Empty",
            "Watermelon Seed Spitting",
            "Watermelon Seed Spitting, 2 players",
            "Throwing Balloons, 2 players",
        ),
        strict=True,
    )
)


def arrival_name(arrival: int) -> str:
    """An arrival state by name, or ``$NN`` for one no exit ships with."""
    return ARRIVALS.get(arrival, f"${arrival:02X}")


def battle_name(battle: int) -> str:
    """A mini-battle by name and ID: ``Gather Coins $E2``."""
    return f"{BATTLE_NAMES[battle]} ${battle:02X}"


def leads_to(item: ScreenExit, names: LevelNames) -> str:
    """Where ``item`` leads, as a tab names a level (``1-3 $0C``, or its
    nickname) or as :func:`battle_name` names a mini-battle."""
    if item.is_battle:
        return battle_name(item.battle_id)
    return names.short(item.destination)


def leads_to_briefly(item: ScreenExit, names: LevelNames) -> str:
    """Where ``item`` leads in as few characters as still tell it apart:
    :meth:`LevelNames.brief`, or a mini-battle's ID."""
    if item.is_battle:
        return f"${item.battle_id:02X}"
    return names.brief(item.destination)


def label_text(item: ScreenExit, names: LevelNames) -> tuple[str, str]:
    """What the canvas writes in the corner of ``item``'s screen, and what
    it writes there with too little room for that."""
    return f"> {leads_to(item, names)}", f"> {leads_to_briefly(item, names)}"


def arrival_text(source: int, names: LevelNames) -> tuple[str, str]:
    """What the canvas writes beside the landing of a warp from level
    ``source``, named as an exit's label names a level, and its short
    form."""
    return f"< {names.short(source)}", f"< {names.brief(source)}"


def arrives(source: int, item: ScreenExit, names: LevelNames) -> str:
    """A warp from level ``source`` in a sentence, seen from where it lands,
    for the status bar."""
    return (
        f"Arrives from {names.short(source)}, screen ${item.screen:02X}:"
        f" {arrival_name(item.arrival)}"
    )


def described(item: ScreenExit, names: LevelNames) -> str:
    """``item`` in a sentence, for the status bar."""
    return f"Exit on screen ${item.screen:02X} to {leads_to(item, names)}"


def doors_described(screen: int, levels: Sequence[int], names: LevelNames) -> str:
    """The Rotating Doors on ``screen``, leading to ``levels``, in a
    sentence, for the status bar."""
    named = ", ".join(names.short(level) for level in levels)
    return f"Rotating Doors on screen ${screen:02X} to {named}"


def landing_described(
    screen: int, arrivals: Sequence[tuple[int, ScreenExit]], names: LevelNames
) -> str:
    """The warps that land on ``screen``, each a source level and its exit,
    in a sentence, for the status bar."""
    each = "; ".join(arrives(source, item, names) for source, item in arrivals)
    return f"Screen ${screen:02X}: {each}"
