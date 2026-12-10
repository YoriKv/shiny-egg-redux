"""Who shows each of bank ``$51``'s 300 message slots, as far as the code
says: a number the game writes, a bandit minigame, or a stage's hint block
(``docs/yi/superfx.md`` §3.18). Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping

from shiny_egg.stages import EXTRA_PLACE, WORLD_ONE_PLACES, slot_label
from yi_tools.level_data import SLOTS_PER_WORLD

#: A hint block's message is its world-map slot times this plus which of a
#: 2 x 2 pattern of cells it stands on (``YI_NorSpr0AD_MessageBox_Main``).
HINTS_PER_SLOT = 4
#: The bandit minigames' slots start here, one each by its number
#: (``!RAM_YI_Level_BanditMinigameLo`` halved).
BANDIT_SLOTS = 0x120
#: Each bandit minigame by its number, as ``DATA_bandit_minigame_init_ptrs``
#: and ``DATA_mini_battle_main_ptrs`` name its routines and its slot's title
#: card names the game. 0-2 and 11 share one main routine, their init
#: setting ``$1170`` to 3, 4 or 5 and 11's ``$10F2`` to 1; 3, 7 and 8 are
#: bare returns, and their slots show the retry prompt.
BANDIT_GAMES = (
    "Throwing Balloons (3)",
    "Throwing Balloons (4)",
    "Throwing Balloons (5)",
    "none",
    "Gather Coins",
    "Popping Balloons (left)",
    "Popping Balloons (right)",
    "none",
    "none",
    "Watermelon Seed",
    "Watermelon Seed, 2 players",
    "Throwing Balloons (3, second palette)",
)
#: The slots the game writes as numbers, not as a hint block's.
FIXED_SLOTS: Mapping[int, str] = {
    0x21: "Retry screen: Try this stage again?",
    0x22: "Intro cutscene, first",
    0x23: "Intro cutscene, second",
    0x24: "World 1 Kamek before the boss, odd column",
    0x26: "World 1 Kamek before the boss, even column",
    0x25: "Welcome To Yoshi's Island, after its fade-in",
    0x27: "1-2's Middle Ring, first touched",
    0x28: "Bonus game Flip Cards: title",
    0x29: "Bonus game Flip Cards: continue",
    0x2C: "1-1 and Welcome: baby Mario first lost",
    0x2D: "1-1: first Special Flower",
    0x2E: "Re-start from the Middle Ring screen",
    0x50: "World 2 Kamek before the boss, odd column",
    0x51: "World 2 Kamek before the boss, even column",
    0x58: "Bonus game Scratch and Match: title",
    0x80: "World 3 Kamek before the boss, odd column",
    0x81: "World 3 Kamek before the boss, even column",
    0x82: "Kamek: OH, MY!!!",
    0x88: "Bonus game Slot Machine: title",
    0xB0: "World 4 Kamek before the boss, odd column",
    0xB1: "World 4 Kamek before the boss, even column",
    0xB8: "Bonus game Roulette: title",
    0xE0: "World 5 Kamek before the boss, odd column",
    0xE1: "World 5 Kamek before the boss, even column",
    0xE8: "Bonus game Drawing Lots: title",
    0x110: "World 6 Kamek before the boss, odd column",
    0x116: "World 6 Kamek before the boss, even column",
    0x111: "Bowser's room: Kamek, or Baby Bowser",
    0x112: "Bowser's room: Kamek",
    0x113: "Baby Bowser's script",
    0x114: "Baby Bowser's script, and Bowser's room",
    0x115: "The ending: Kamek",
    0x118: "Bonus game Match Cards: title",
    0x11C: "1-1 hint block 2, with the egg throw set to hold",
}


def slot_owner(slot: int) -> str:
    """Who shows message slot ``slot``, as far as the code says: a number
    the game writes, a bandit minigame, or the hint block of a world-map
    slot that plays a stage; ``""`` for a slot nothing reaches."""
    if slot in FIXED_SLOTS:
        return FIXED_SLOTS[slot]
    if BANDIT_SLOTS <= slot < BANDIT_SLOTS + len(BANDIT_GAMES):
        number = slot - BANDIT_SLOTS
        return f"Bandit minigame {number}: {BANDIT_GAMES[number]}"
    place, cell = divmod(slot, HINTS_PER_SLOT)
    if place >= len(_STAGE_SLOTS) or not _STAGE_SLOTS[place]:
        return ""
    return f"{slot_label(place)} hint block {cell + 1}"


#: Whether each world-map slot plays a stage: places 0-8 of a world, and
#: world 1's two after its bonus tile.
_STAGE_SLOTS = tuple(
    slot % SLOTS_PER_WORLD <= EXTRA_PLACE or slot in WORLD_ONE_PLACES
    for slot in range(BANDIT_SLOTS // HINTS_PER_SLOT)
)
