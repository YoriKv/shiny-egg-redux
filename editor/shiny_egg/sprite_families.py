"""Which setting of its sprite a record's ID is.

A sprite record holds an ID and a cell and nothing else, so a sprite with a
setting spends a run of IDs on it: the IDs share their routines, and the
routine reads the ID for the setting (``SpriteID - first``, a compare, or an
Init stub per ID storing an index). Such a run is a :class:`Family`, and
changing the setting is rewriting the record's ID to another member's. This
is the one table of them, each checked against the routine that reads the
ID; ``docs/yi/sprite-families.md`` cites the routine of each. The cell's
parity is the other place a setting lives (:mod:`shiny_egg.sprite_variants`).

:mod:`shiny_egg.object_families` is the same for objects, of the same
:class:`Family`.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace

from shiny_egg import sprite_catalog
from shiny_egg.sprites import LevelSprite

#: How a member the game crashes on is said, after its words.
CRASHES = "crashes the game"


@dataclass(frozen=True)
class Member:
    """One ID of a family, and what it sets in a level designer's words."""

    id: int
    words: str
    #: The game crashes on it.
    crashes: bool = False

    def said(self) -> str:
        """Its words, and that it crashes the game if it does."""
        return f"{self.words}: {CRASHES}" if self.crashes else self.words


@dataclass(frozen=True)
class Family:
    """A run of IDs one routine reads as a setting: what the thing is, the
    setting's name (the panel's row), and its members in the order of the
    value the routine makes of the ID. A ``numbered`` family's members are
    the numbers 0 to n-1 in order, so the panel shows a number box in place
    of the choice."""

    name: str
    parameter: str
    members: tuple[Member, ...]
    numbered: bool = False

    def __post_init__(self) -> None:
        ids = [member.id for member in self.members]
        words = [member.words for member in self.members]
        if len(self.members) < 2:
            raise ValueError(f"{self.name}: a family has two members or more")
        if len(set(ids)) != len(ids) or len(set(words)) != len(words):
            raise ValueError(f"{self.name}: a member's ID or words repeat")

    def index(self, id: int) -> int:
        """Which member ``id`` is."""
        return next(at for at, member in enumerate(self.members) if member.id == id)


def _family(
    name: str,
    parameter: str,
    *members: tuple[int, str] | Member,
    numbered: bool = False,
) -> Family:
    return Family(
        name,
        parameter,
        tuple(each if isinstance(each, Member) else Member(*each) for each in members),
        numbered,
    )


def by_id(families: Iterable[Family]) -> dict[int, Family]:
    """Each member's ID to its family; an ID in two families raises."""
    found: dict[int, Family] = {}
    for each in families:
        for member in each.members:
            if member.id in found:
                raise ValueError(
                    f"${member.id:03X} is in both {found[member.id].name} and"
                    f" {each.name}"
                )
            found[member.id] = each
    return found


_GREEN_RED = ("green", "red")

#: The families. ``docs/yi/sprite-families.md`` cites the routine that reads
#: the ID for each.
FAMILIES: tuple[Family, ...] = (
    _family(
        "Graphic/Palette Changer",
        "Index",
        *((0x1BA + index, str(index)) for index in range(16)),
        numbered=True,
    ),
    _family(
        "Falling Stone",
        "Size",
        (0x137, "3 wide, 6 tall"),
        (0x138, "3 wide, 3 tall"),
        (0x139, "3 wide, 9 tall"),
        (0x13A, "6 wide, 3 tall"),
    ),
    _family("Donut Lift", "Size", (0x117, "small"), (0x118, "large")),
    _family(
        "Egg Block",
        "Gives",
        (0x068, "flashing eggs"),
        (0x069, "red eggs"),
        (0x06A, "yellow eggs"),
    ),
    _family(
        "Bullet Bill Shooter",
        "Color",
        (0x078, "red"),
        (0x079, "yellow"),
        (0x07A, "green"),
    ),
    _family("Arrow Wheel", "Color", (0x11E, "brown"), (0x11F, "blue")),
    _family(
        "Rotating Platform Switch",
        "Color",
        *zip((0x15C, 0x15D), _GREEN_RED, strict=True),
    ),
    _family("Spiked Platform", "Color", *zip((0x15F, 0x160), _GREEN_RED, strict=True)),
    _family(
        "Circling Raven",
        "Circling",
        (0x135, "one way"),
        (0x136, "turns back at times"),
    ),
    _family("Hiding Bandit", "Side", (0x0A3, "left"), (0x0A4, "right")),
    _family(
        "Boo Guys Carrying Bomb",
        "Direction",
        (0x105, "to the left"),
        (0x106, "to the right"),
    ),
    _family("Rotating Mace", "Balls", (0x101, "one"), (0x102, "two")),
    _family(
        "Tap-Tap",
        "Kind",
        (0x109, "bronze"),
        (0x10A, "silver"),
        (0x10B, "silver, hopping"),
    ),
    _family("Mini Raven", "Count", (0x03A, "three"), (0x03B, "one")),
    _family("Boo Blah", "Carries", (0x0E2, "nothing"), (0x0E3, "a Piro Dangle")),
    _family("Koopa Shell", "Color", *zip((0x167, 0x168), _GREEN_RED, strict=True)),
    _family("Naked Koopa", "Color", *zip((0x169, 0x16A), _GREEN_RED, strict=True)),
    _family("Koopa", "Color", *zip((0x16B, 0x16C), _GREEN_RED, strict=True)),
    _family(
        "Line-Guided Platform",
        "Kind",
        (0x185, "green, moving, left"),
        (0x186, "green, moving, right"),
        (0x187, "yellow, moving, left"),
        (0x188, "yellow, moving, right"),
        (0x189, "green, waits, left"),
        (0x18A, "green, waits, right"),
        (0x18B, "yellow, waits, left"),
        (0x18C, "yellow, waits, right"),
        (0x18D, "red, waits, left"),
        (0x18E, "red, waits, right"),
    ),
    _family(
        "Morph Bubble",
        "Morph",
        (0x0AF, "car"),
        (0x0B0, "mole"),
        (0x0B1, "helicopter"),
        (0x0B2, "train"),
        (0x0B4, "submarine"),
    ),
    _family(
        "Winged Cloud",
        "Contents",
        (0x0B6, "8 coins"),
        (0x0B7, "a bubbled 1-up"),
        (0x0B8, "a flower"),
        (0x0B9, "a POW"),
        (0x0BA, "stairs"),
        (0x0BB, "a platform"),
        (0x0BC, "a Bandit"),
        (0x0BD, "a coin"),
        (0x0BE, "a 1-up"),
        (0x0BF, "a key"),
        (0x0C0, "3 stars"),
        (0x0C1, "5 stars"),
        (0x0C2, "a door"),
        (0x0C3, "lowers the ground"),
        (0x0C4, "a watermelon"),
        (0x0C5, "a fire watermelon"),
        (0x0C6, "an icy watermelon"),
        (0x0C7, "a 3-leaf sunflower"),
        (0x0C8, "a 6-leaf sunflower"),
        Member(0x0C9, "nothing", crashes=True),
        (0x0CB, "a coin, a star or a 1-up, at random"),
        (0x0CC, "a red switch"),
    ),
    _family(
        "Baron Von Zeppelin",
        "Payload",
        (0x173, "a Shy Guy"),
        (0x174, "a Needlenose"),
        (0x175, "a bomb"),
        (0x176, "a Bandit"),
        (0x177, "a large spring ball"),
        (0x178, "a bubbled 1-up"),
        (0x179, "a key"),
        (0x17A, "coins"),
        (0x17B, "a watermelon"),
        (0x17C, "a fire watermelon"),
        (0x17D, "an icy watermelon"),
        (0x17E, "a crate with 6 stars"),
        (0x0CD, "a giant egg"),
    ),
    _family(
        "Arrow Cloud",
        "Direction",
        (0x149, "up"),
        (0x14A, "up-right"),
        (0x14B, "right"),
        (0x14C, "down-right"),
        (0x14D, "down"),
        (0x14E, "down-left"),
        (0x14F, "left"),
        (0x150, "up-left"),
    ),
    _family(
        "Bucket",
        "Contents",
        (0x021, "nothing"),
        (0x122, "a Bandit"),
        (0x123, "coins"),
    ),
    _family(
        "Watermelon",
        "Kind",
        (0x005, "icy"),
        (0x007, "plain"),
        (0x009, "fire"),
    ),
    _family(
        "Wooden Board",
        "Turning",
        (0x05E, "turned by Yoshi"),
        (0x05F, "turns by itself"),
    ),
    _family("Lava Bubble", "Kind", (0x080, "straight"), (0x081, "following")),
    _family("Piranha Plant", "Facing", (0x054, "upside down"), (0x066, "upright")),
    _family("Blow Hard", "Facing", (0x04C, "upside down"), (0x0F8, "upright")),
    _family("Flamer Guy", "Kind", (0x0EC, "jumps"), (0x0ED, "runs")),
    _family(
        "Flopsy Fish",
        "Kind",
        (0x141, "swims and jumps"),
        (0x142, "jumps in three times"),
    ),
)

_BY_ID = by_id(FAMILIES)


def family(record: LevelSprite) -> tuple[Family, int] | None:
    """The family ``record`` is a member of and which member, or ``None``
    for a sprite in none. A custom sprite is in none, a clone too: its
    base's members are other IDs, which switching would make it."""
    if sprite_catalog.custom(record.id) is not None:
        return None
    found = _BY_ID.get(record.id)
    return None if found is None else (found, found.index(record.id))


def switched(record: LevelSprite, index: int) -> LevelSprite:
    """``record`` as its family's member ``index``, at the same cell."""
    found, _ = family(record)
    return replace(record, id=found.members[index].id)
