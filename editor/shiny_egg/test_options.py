"""Test > Test Options: what Yoshi carries into Test Level, what the pause
screen holds in it and in Test World Map, whether its
tutorial messages are shown, how he throws eggs, how much of the world map
Test World Map opens, whether a run is debugged, keeps a SuperFX trace or
opens the debug free movement, and what the test window does with its run
when it loses focus. The person's, not a project's, so the
dialog keeps them in the preference store
(:mod:`shiny_egg.ui.test_options_dialog`).

Qt-free. ``docs/editor/test-level.md`` is the design.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from shiny_egg.play_request import Loadout
from yi_tools.emu.game import INVENTORY_SLOTS, NO_PAUSE_ITEMS, pause_items
from yi_tools.level_data import WORLDS


class Unfocused(StrEnum):
    """What the test window does with its run while it is not in front: the
    value is how the store keeps it."""

    NONE = "none"
    #: The run is silent.
    MUTE = "mute"
    #: The run is paused, and resumed when the window comes back.
    PAUSE = "pause"


@dataclass(frozen=True)
class TestOptions:
    """Green eggs and keys following Yoshi as a level's run begins, whether
    the run shows the game's automatic tutorial messages, the worlds a
    world map's run opens: 1 to ``worlds``, whether a run stops before
    every ``BRK``, ``COP``, ``WDM`` and ``STP`` and at the guards, whether
    it keeps the SuperFX's last instructions for a report, and the rest
    below."""

    eggs: int = 0
    keys: int = 0
    worlds: int = WORLDS
    #: A level's run begins with every automatic tutorial counted as shown
    #: (:func:`yi_tools.emu.game.skip_tutorials`).
    no_tutorials: bool = True
    #: Every run, of a level, the world map or the ROM, stops before every
    #: ``BRK``, ``COP``, ``WDM`` and ``STP`` and at the guards, at up to a
    #: tenth of the emulator's speed (``docs/editor/test-debugging.md``).
    debugging: bool = False
    #: Every run keeps the SuperFX's last instructions, and every report
    #: shows them, at a tenth to a fifth of the emulator's speed.
    superfx_trace: bool = False
    #: What the test window does with its run while it is not in front.
    unfocused: Unfocused = Unfocused.PAUSE
    #: Every run plays the cartridge's debug free movement and warp
    #: (:data:`yi_tools.emu.game.DEBUG_SWITCH`).
    free_movement: bool = False
    #: Eggs are thrown Hasty rather than Patient in a level's and the world
    #: map's run (:data:`yi_tools.emu.game.EGG_THROW`).
    hasty: bool = False
    #: How many of each item the pause screen holds in a level's and the
    #: world map's run, in ID order (:data:`yi_tools.emu.game.PAUSE_ITEM_IDS`).
    items: tuple[int, ...] = NO_PAUSE_ITEMS

    @classmethod
    def read(cls, eggs: int, keys: int, worlds: int) -> TestOptions:
        """Options from stored numbers: a carry Yoshi cannot hold is the
        shipped one, and so is a count of worlds the game lacks."""
        shipped = cls()
        if eggs < 0 or keys < 0 or eggs + keys > INVENTORY_SLOTS:
            eggs, keys = shipped.eggs, shipped.keys
        if not 1 <= worlds <= WORLDS:
            worlds = shipped.worlds
        return cls(eggs, keys, worlds)

    @property
    def loadout(self) -> Loadout:
        """What a level's run starts with."""
        return Loadout(self.eggs, self.keys, self.no_tutorials, self.hasty, self.items)

    def world_for(self, world: int) -> int:
        """The world a map's run opens on when ``world`` is asked: itself if
        it is unlocked, else the highest unlocked."""
        return min(world, self.worlds)


def items_from_text(stored: str) -> tuple[int, ...]:
    """:attr:`TestOptions.items` from ``stored`` (:func:`items_to_text`):
    none where it does not read as counts the pause screen holds."""
    try:
        counts = tuple(map(int, stored.split(",")))
        pause_items(counts)
    except ValueError:
        return NO_PAUSE_ITEMS
    return counts


def items_to_text(items: tuple[int, ...]) -> str:
    """``items`` as the store keeps them: the counts, a comma between."""
    return ",".join(map(str, items))
