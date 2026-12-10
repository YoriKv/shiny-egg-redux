"""Test > Test Options: what Yoshi carries into Test Level, whether its
tutorial messages are shown, and how much of the world map Test World Map
opens. The person's, not a project's, so the dialog keeps them in the
preference store (:mod:`shiny_egg.ui.test_options_dialog`).

Qt-free. ``docs/editor/test-level.md`` is the design.
"""

from __future__ import annotations

from dataclasses import dataclass

from yi_tools.emu.game import INVENTORY_SLOTS
from yi_tools.level_data import WORLDS


@dataclass(frozen=True)
class TestOptions:
    """Green eggs and keys following Yoshi as a level's run begins, whether
    the run shows the game's automatic tutorial messages, and the worlds a
    world map's run opens: 1 to ``worlds``."""

    eggs: int = 0
    keys: int = 0
    worlds: int = WORLDS
    #: A level's run begins with every automatic tutorial counted as shown
    #: (:func:`yi_tools.emu.game.skip_tutorials`).
    no_tutorials: bool = True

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

    def world_for(self, world: int) -> int:
        """The world a map's run opens on when ``world`` is asked: itself if
        it is unlocked, else the highest unlocked."""
        return min(world, self.worlds)
