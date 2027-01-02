"""What each sprite and object record is to Level > Statistics: the one
table of which IDs are red coins, flowers, stars, coins, middle rings, keys,
locked doors, winged clouds and egg sources, which the item memory
remembers, and which give stars past any count.

Several sprites carry what the parity of their cell picks: such a sprite
has a role per variant, by the index :mod:`shiny_egg.sprite_variants` gives
the record. ``docs/yi/item-memory.md`` names the routine behind each entry
and marks the ones taken from the disassembly's names alone.

Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from shiny_egg import sprite_catalog, sprite_variants
from shiny_egg.objects import LevelObject
from shiny_egg.sprites import LevelSprite


class Kind(Enum):
    """A thing a level designer counts, beside what it is worth."""

    MIDDLE_RING = "middle ring"
    KEY = "key"
    LOCKED_DOOR = "locked door"
    WINGED_CLOUD = "winged cloud"
    EGG_SOURCE = "egg source"


@dataclass(frozen=True)
class Role:
    """What one record yields toward the score, and what it is."""

    red_coins: int = 0
    flowers: int = 0
    #: The most stars it gives: each star adds ten to
    #: ``!RAM_YI_Level_StarsPendingAutoIncreaseLo``.
    stars: int = 0
    #: It gives stars without a bound, or a bound not traced: a stage that
    #: holds one can reach the star cap.
    endless_stars: bool = False
    coins: int = 0
    kinds: frozenset[Kind] = field(default_factory=frozenset)
    #: Its Init reads the item memory at its cell and it is gone when the
    #: bit is set, or it sets the bit when collected.
    remembered: bool = False
    #: It is a red coin, a flower or a key: the item memory losing it loses
    #: a point or the way on.
    precious: bool = False


NOTHING = Role()


def _of(
    *kinds: Kind, remembered: bool = False, endless_stars: bool = False, **gains: int
) -> Role:
    precious = bool(gains.get("red_coins") or gains.get("flowers"))
    return Role(
        kinds=frozenset(kinds),
        remembered=remembered,
        precious=precious or Kind.KEY in kinds,
        endless_stars=endless_stars,
        **gains,
    )


_RED_COIN = _of(red_coins=1, remembered=True)
_FLOWER = _of(flowers=1, remembered=True)
_KEY = _of(Kind.KEY, remembered=True)
_CLOUD = Kind.WINGED_CLOUD

#: Sprite ID to its role, or to a role per variant
#: (:data:`shiny_egg.sprite_variants.VARIANTS`), by its index.
SPRITES: dict[int, Role | tuple[Role, ...]] = {
    # Keys and what carries one.
    0x003: _of(Kind.KEY, remembered=True),  # Crate With Key
    0x027: _KEY,
    0x179: _of(Kind.KEY),  # Baron Von Zeppelin carrying a Key
    # Locked doors and the keyhole cork.
    0x04E: _of(Kind.LOCKED_DOOR, remembered=True),
    0x131: _of(Kind.LOCKED_DOOR, remembered=True),
    0x1A4: _of(Kind.LOCKED_DOOR, remembered=True),
    # The middle ring: ten stars.
    0x04F: _of(Kind.MIDDLE_RING, stars=10, remembered=True),
    # Red coins, plain and carried.
    0x065: _RED_COIN,
    # A flashing egg, placed or from its block, is a red coin once thrown
    # at something or carried to the goal.
    0x022: _RED_COIN,
    0x05B: _RED_COIN,  # Red Coin Bandit
    # Flyguy: stars (five, coins past thirty), a red coin, a 1-up, a 1-up.
    0x08D: (
        _of(stars=5, remembered=True),
        _RED_COIN,
        _of(remembered=True),
        _of(remembered=True),
    ),
    # Fly Guy on an even column carries a red coin; on an odd one he is a
    # Whirly Guy, whose coins are yellow and unremembered.
    0x12C: (_RED_COIN, NOTHING),
    # The reward for clearing a room: a red coin, a key, a flower, a door.
    0x161: (_RED_COIN, _KEY, _FLOWER, _of(remembered=True)),
    # Flowers.
    0x0FA: _FLOWER,
    0x110: _FLOWER,
    # Stars, each source giving coins instead past the cap.
    0x1A2: _of(stars=1),
    0x004: _of(stars=1),  # the star item: a star one time in eight
    0x10E: _of(stars=6),  # Crate With 6 Stars
    # Baron Von Zeppelin carrying a Crate With 6 Stars.
    0x17E: _of(stars=6, remembered=True),
    # A Red Egg breaks into two stars.
    0x023: _of(stars=2),
    0x0A0: _of(stars=8),  # Tulip: spits eight, stars while under the cap
    # Dr Freezegood: nothing, six stars, a 1-up, a Tackling Bumpty.
    0x01C: (NOTHING, _of(stars=6), NOTHING, NOTHING),
    # Burt: three stars a Burt, two Burts or one.
    0x0E7: (_of(stars=6), _of(stars=3)),
    # Flower Pot: a key, six stars, six coins, nothing.
    0x0DA: (
        _KEY,
        _of(stars=6, remembered=True),
        _of(coins=6, remembered=True),
        NOTHING,
    ),
    # Big Boo: stars, how many not traced.
    0x071: _of(endless_stars=True),
    # Coins placed as sprites.
    0x1AF: _of(coins=1, remembered=True),
    # Winged clouds, by what they pop.
    0x0B6: _of(_CLOUD, coins=8, remembered=True),
    0x0B7: _of(_CLOUD, remembered=True),  # a bubbled 1-up
    0x0B8: _of(_CLOUD, flowers=1, remembered=True),
    0x0B9: _of(_CLOUD),
    0x0BA: _of(_CLOUD),
    0x0BB: _of(_CLOUD),
    0x0BC: _of(_CLOUD),
    0x0BD: _of(_CLOUD, coins=1, remembered=True),
    0x0BE: _of(_CLOUD, remembered=True),
    0x0BF: _of(_CLOUD, Kind.KEY, remembered=True),
    0x0C0: _of(_CLOUD, stars=3, remembered=True),
    0x0C1: _of(_CLOUD, stars=5, remembered=True),
    0x0C2: _of(_CLOUD),
    0x0C3: _of(_CLOUD),
    0x0C4: _of(_CLOUD),
    0x0C5: _of(_CLOUD),
    0x0C6: _of(_CLOUD),
    0x0C7: _of(_CLOUD),
    0x0C8: _of(_CLOUD),
    0x0C9: _of(_CLOUD),
    0x0CB: _of(_CLOUD, stars=1),  # a coin, a star or a 1-up, at random
    0x0CC: _of(_CLOUD, remembered=True),
    # The hidden winged cloud: a 1-up cloud, a 5-star cloud, a red-switch
    # cloud, a 5-star cloud.
    0x0B5: (
        _of(_CLOUD, remembered=True),
        _of(_CLOUD, stars=5, remembered=True),
        _of(_CLOUD, remembered=True),
        _of(_CLOUD, stars=5, remembered=True),
    ),
    # The rock-revealed winged cloud: a 5-star, sunflower, flower or
    # bubbled 1-up cloud.
    0x067: (
        _of(_CLOUD, stars=5, remembered=True),
        _of(_CLOUD, remembered=True),
        _of(_CLOUD, flowers=1, remembered=True),
        _of(_CLOUD, remembered=True),
    ),
    # Egg sources.
    0x068: _of(Kind.EGG_SOURCE, red_coins=1, remembered=True),
    # The Red Egg Block becomes a Red Egg: two stars.
    0x069: _of(Kind.EGG_SOURCE, stars=2),
    0x06A: _of(Kind.EGG_SOURCE),
    0x06B: _of(Kind.EGG_SOURCE),
    0x0F4: _of(Kind.EGG_SOURCE),
}

#: Extended object ID to its role. Coins stamped into Layer 1 are counted
#: from the loaded level's cells instead (:mod:`shiny_egg.level_stats`).
EXTENDED_OBJECTS: dict[int, Role] = {
    0x16: _of(red_coins=1, remembered=True),  # Hidden red coin on a stake
    # Special coin: cell $A400, which the game collects as a red coin.
    0x17: _of(red_coins=1, remembered=True),
    0xC4: _of(Kind.EGG_SOURCE),  # Egg block
}


def sprite_role(record: LevelSprite) -> Role:
    """What ``record`` is to the statistics."""
    held = SPRITES.get(sprite_catalog.stock(record.id), NOTHING)
    if isinstance(held, tuple):
        return held[sprite_variants.variant(record).index]
    return held


def object_role(record: LevelObject) -> Role:
    """What ``record`` is to the statistics: a standard object is nothing
    here."""
    return EXTENDED_OBJECTS.get(record.id, NOTHING) if record.extended else NOTHING
