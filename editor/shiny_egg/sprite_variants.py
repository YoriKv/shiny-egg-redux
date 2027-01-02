"""Which variant of its sprite a record is, by the parity of its cell.

A record's cell is all it holds besides its ID, and the game spawns it at
the cell's pixel, sixteen to a cell, so bit 4 of the position is the cell's
parity. Many sprites' Init or Main test that bit and face, move, carry or
look otherwise by it: a one-cell nudge changes the variant. This is the one
table of them, each entry checked against the routine that reads the
parity; ``docs/yi/sprite-variants.md`` cites the routine of each.

:class:`Selector` is which parities pick the variant and how they make its
index; :data:`VARIANTS` what each index is, in a level designer's words and
as the badge the canvas wears it as. :mod:`shiny_egg.stat_roles` keys its
roles by the same index.

Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from shiny_egg import sprite_catalog
from shiny_egg.sprites import LevelSprite
from yi_tools.layer1_changer import IDS as LAYER_1_CHANGERS


class Selector(Enum):
    """The parities that pick a variant: the column's, the row's, or both,
    as ``x + 2 * y`` of their low bits."""

    X = "X"
    Y = "Y"
    XY = "XY"

    @property
    def count(self) -> int:
        """How many variants it picks between."""
        return 4 if self is Selector.XY else 2

    def index(self, x: int, y: int) -> int:
        """The variant cell ``x``, ``y`` picks."""
        if self is Selector.X:
            return x & 1
        if self is Selector.Y:
            return y & 1
        return (x & 1) + 2 * (y & 1)

    def parity(self, x: int, y: int) -> str:
        """The parities of cell ``x``, ``y`` that pick it, in words: ``odd
        X``, ``even X, odd Y``."""
        words = {"X": f"{_parity(x)} X", "Y": f"{_parity(y)} Y"}
        return ", ".join(words[axis] for axis in self.value)


def _parity(value: int) -> str:
    return "odd" if value & 1 else "even"


#: The badges' arrows: which way a variant faces, moves or points first.
LEFT, RIGHT, UP, DOWN = (
    "\N{LEFTWARDS ARROW}",
    "\N{RIGHTWARDS ARROW}",
    "\N{UPWARDS ARROW}",
    "\N{DOWNWARDS ARROW}",
)
UP_LEFT, UP_RIGHT = "\N{NORTH WEST ARROW}", "\N{NORTH EAST ARROW}"
DOWN_LEFT, DOWN_RIGHT = "\N{SOUTH WEST ARROW}", "\N{SOUTH EAST ARROW}"
CLOCKWISE = "\N{CLOCKWISE OPEN CIRCLE ARROW}"
ANTICLOCKWISE = "\N{ANTICLOCKWISE OPEN CIRCLE ARROW}"


@dataclass(frozen=True)
class Kind:
    """One variant as an entry lists it: its words, and its badge, an arrow
    for a direction, a number for a count, else a letter or two."""

    words: str
    badge: str
    #: It spawns other sprites rather than being one: its Init sets it up as
    #: a generator (:func:`shiny_egg.sprite_spawns.is_generator`).
    generator: bool = False


@dataclass(frozen=True)
class Entry:
    """A sprite's variants, by the index ``selector`` makes."""

    selector: Selector
    kinds: tuple[Kind, ...]

    def __post_init__(self) -> None:
        if len(self.kinds) != self.selector.count:
            raise ValueError(
                f"{self.selector.value} picks {self.selector.count} variants,"
                f" not {len(self.kinds)}"
            )


@dataclass(frozen=True)
class Variant:
    """The variant a record is: its index, what it is, and the parities of
    its cell that pick it."""

    index: int
    words: str
    badge: str
    selector: Selector
    #: ``odd X``, ``even X, odd Y``.
    parity: str
    #: It is its sprite's generator form (:attr:`Kind.generator`).
    generator: bool = False

    def described(self) -> str:
        """``faces left (odd X)``."""
        return f"{self.words} ({self.parity})"


def _entry(selector: Selector, *kinds: tuple[str, str] | Kind) -> Entry:
    return Entry(
        selector,
        tuple(each if isinstance(each, Kind) else Kind(*each) for each in kinds),
    )


def _generator(words: str, badge: str) -> Kind:
    """A variant in which the sprite is a generator of its kind."""
    return Kind(words, badge, generator=True)


X, Y, XY = Selector.X, Selector.Y, Selector.XY

#: The Shy Guy family's colors, OBJ palettes 0, 1, 2 and 4 as the levels
#: that place them draw them.
_SHY_GUY_COLORS = _entry(
    XY, ("green", "G"), ("red", "R"), ("yellow", "Y"), ("pink", "P")
)


_RIGHT_LEFT = (("moves right first", RIGHT), ("moves left first", LEFT))
_DOWN_UP = (("moves down first", DOWN), ("moves up first", UP))
_TURNS = (("turns clockwise", CLOCKWISE), ("turns counterclockwise", ANTICLOCKWISE))
_MORPH_BUBBLE = _entry(
    XY,
    ("inside a winged cloud", "0"),
    ("a bare bubble", "1"),
    ("a cloud shown only while the red switch runs", "2"),
    ("a bare bubble, drifting sideways", "3"),
)
_FLOPSY_JUMPS = (
    ("comes in from the left, swims right", RIGHT),
    ("comes in from the right, swims left", LEFT),
)
_SINGLE_GOONIE = (
    ("one Goonie, ambushing from the right", "0"),
    ("one Goonie, ambushing from the left", "1"),
)
_BOO_BLAH = _entry(X, ("on the floor", "0"), ("on the ceiling, upside down", "1"))

#: Sprite ID to its variants. ``docs/yi/sprite-variants.md`` cites the
#: routine that reads the parity for each.
VARIANTS: dict[int, Entry] = {
    # Colors.
    0x01E: _SHY_GUY_COLORS,
    0x0F2: _SHY_GUY_COLORS,
    0x0F3: _SHY_GUY_COLORS,
    0x124: _SHY_GUY_COLORS,
    0x192: _SHY_GUY_COLORS,
    0x133: _entry(
        XY, ("orange", "OR"), ("green", "GN"), ("gray", "GY"), ("brown", "BN")
    ),
    # Which way it points, faces or moves first.
    0x197: _entry(
        XY,
        ("points up", UP),
        ("points right", RIGHT),
        ("points left", LEFT),
        ("points down", DOWN),
    ),
    0x198: _entry(
        XY,
        ("points up-left", UP_LEFT),
        ("points up-right", UP_RIGHT),
        ("points down-left", DOWN_LEFT),
        ("points down-right", DOWN_RIGHT),
    ),
    0x089: _entry(Y, *_RIGHT_LEFT),
    0x08A: _entry(X, *_DOWN_UP),
    0x0EA: _entry(X, *_DOWN_UP),
    0x0EB: _entry(X, *_RIGHT_LEFT),
    0x12F: _entry(
        X,
        ("starts at the left end, moves right", RIGHT),
        ("starts at the right end, moves left", LEFT),
    ),
    0x130: _entry(
        X,
        ("starts at the top, falls", DOWN),
        ("starts at the bottom, rises", UP),
    ),
    0x16E: _entry(X, *_RIGHT_LEFT),
    0x16F: _entry(X, *_DOWN_UP),
    0x13E: _entry(X, ("rises first", UP), ("dips first", DOWN)),
    0x152: _entry(
        X,
        ("starts above, moves down", DOWN),
        ("starts below, moves up", UP),
    ),
    0x165: _entry(X, ("swings right first", RIGHT), ("swings left first", LEFT)),
    0x182: _entry(X, ("flies right first", RIGHT), ("flies left first", LEFT)),
    0x183: _entry(
        X,
        ("starts left, flies right", RIGHT),
        ("starts right, flies left", LEFT),
    ),
    0x13F: _entry(
        X,
        ("starts left, swims right", RIGHT),
        ("starts right, swims left", LEFT),
    ),
    0x140: _entry(
        X,
        ("starts left, swims right", RIGHT),
        ("starts right, swims left", LEFT),
    ),
    0x141: _entry(X, ("swims right first", RIGHT), ("swims left first", LEFT)),
    0x142: _entry(X, *_FLOPSY_JUMPS),
    0x144: _entry(
        X, ("bats Yoshi to the right", RIGHT), ("bats Yoshi to the left", LEFT)
    ),
    0x155: _entry(
        X,
        ("comes in from the left as the camera moves left", RIGHT),
        ("comes in from the right as the camera moves right", LEFT),
    ),
    0x0BA: _entry(X, ("stairs climb right", RIGHT), ("stairs climb left", LEFT)),
    0x0BB: _entry(
        X, ("platform extends right", RIGHT), ("platform extends left", LEFT)
    ),
    # Which way it turns.
    0x064: _entry(
        XY,
        ("turns clockwise, wide ring", CLOCKWISE + "W"),
        ("turns counterclockwise, wide ring", ANTICLOCKWISE + "W"),
        ("turns clockwise, small ring", CLOCKWISE + "S"),
        ("turns counterclockwise, small ring", ANTICLOCKWISE + "S"),
    ),
    0x15E: _entry(X, *_TURNS),
    0x101: _entry(X, *_TURNS),
    0x102: _entry(X, *_TURNS),
    0x1A0: _entry(X, *_TURNS),
    0x1A1: _entry(X, *_TURNS),
    0x135: _entry(
        X,
        ("circles counterclockwise", ANTICLOCKWISE),
        ("circles clockwise", CLOCKWISE),
    ),
    0x136: _entry(
        X,
        ("circles counterclockwise first", ANTICLOCKWISE),
        ("circles clockwise first", CLOCKWISE),
    ),
    # What it carries, drops or gives.
    0x08D: _entry(
        XY, ("5 stars", "5"), ("a red coin", "C"), ("a 1-up", "1"), ("a 1-up", "1")
    ),
    0x12C: _entry(X, ("a Fly Guy carrying a red coin", "C"), ("a Whirly Guy", "W")),
    0x0B5: _entry(
        XY,
        ("a 1-up cloud", "1"),
        ("a 5-star cloud", "5"),
        ("a red switch cloud", "S"),
        ("a 5-star cloud", "5"),
    ),
    0x067: _entry(
        XY,
        ("a 5-star cloud", "5"),
        ("a 6-leaf sunflower cloud", "V6"),
        ("a flower cloud", "F"),
        ("a bubbled 1-up cloud", "1"),
    ),
    0x161: _entry(
        XY, ("a red coin", "C"), ("a key", "K"), ("a flower", "F"), ("a door", "D")
    ),
    0x0DA: _entry(
        XY, ("a key", "K"), ("6 stars", "6"), ("6 coins", "C"), ("nothing", "0")
    ),
    0x1AB: _entry(X, ("pops a coin", "C"), ("pops a red switch", "S")),
    0x1A7: _entry(Y, ("throws bombs", "B"), ("throws needlenoses", "N")),
    0x0F4: _entry(X, ("spits green eggs", "E"), ("spits needlenoses", "N")),
    0x09F: _entry(X, ("1 spit a cycle", "1"), ("3 spits a cycle", "3")),
    0x0AD: _entry(
        XY,
        ("shows its stage's hint 1", "1"),
        ("shows its stage's hint 2", "2"),
        ("shows its stage's hint 3", "3"),
        ("shows its stage's hint 4", "4"),
    ),
    # Which of two or four forms it takes: on an odd row, or for the
    # balloon an odd column, the Init sets it up as a generator.
    0x0E6: _entry(
        XY,
        ("flies left", LEFT),
        ("flies right", RIGHT),
        _generator("generator, Gustys fly in from the left", "G" + RIGHT),
        _generator("generator, Gustys fly in from the right", "G" + LEFT),
    ),
    0x052: _entry(
        X,
        ("one balloon", "1"),
        _generator("generator, balloons rise from below", "G"),
    ),
    0x0E8: _entry(
        XY,
        *_SINGLE_GOONIE,
        _generator("generator, Goonies fly in from the left", "G" + RIGHT),
        _generator("generator, Goonies fly in from the right", "G" + LEFT),
    ),
    0x153: _entry(X, *_SINGLE_GOONIE),
    0x0AF: _MORPH_BUBBLE,
    0x0B0: _MORPH_BUBBLE,
    0x0B1: _MORPH_BUBBLE,
    0x0B2: _MORPH_BUBBLE,
    0x0B4: _MORPH_BUBBLE,
    0x0BE: _entry(X, ("stays in place", "0"), ("drifts sideways", "1")),
    0x157: _entry(
        X, ("hides in the wall between throws", "0"), ("stays out, throwing", "1")
    ),
    0x19C: _entry(
        X, ("hovers, swinging about its cell", "0"), ("patrols wall to wall", "1")
    ),
    0x030: _entry(X, ("walks", "0"), ("carries a green egg", "E")),
    0x031: _entry(X, ("in a pot", "0"), ("walks, no pot", "1")),
    0x032: _entry(X, ("peeks out forever", "0"), ("hops out and back", "1")),
    0x181: _entry(X, ("never spits bubbles", "0"), ("spits bubbles", "1")),
    0x104: _entry(X, ("leaps right first", RIGHT), ("leaps left first", LEFT)),
    0x145: _entry(
        X,
        ("drops when Yoshi is 6 cells near", "6"),
        ("drops when Yoshi is 3 cells near", "3"),
    ),
    0x146: _entry(
        X,
        ("drops when Yoshi is 6 cells near", "6"),
        ("drops when Yoshi is 3 cells near", "3"),
    ),
    0x12B: _entry(X, ("walks", "0"), ("runs", "1")),
    0x0DF: _entry(X, ("patrols, turning at walls", "0"), ("homes in on Yoshi", "1")),
    0x090: _entry(X, ("reaches down 66 px", "0"), ("reaches down 98 px", "1")),
    0x11B: _entry(X, ("one Lakitu", "1"), ("two Lakitus", "2")),
    0x166: _entry(X, ("one Thunder Lakitu", "1"), ("two Thunder Lakitus", "2")),
    0x0E7: _entry(X, ("two Burts", "2"), ("one Burt", "1")),
    0x0E0: _entry(X, ("rises 3 flaps a cycle", "3"), ("rises 6 flaps a cycle", "6")),
    0x0E2: _BOO_BLAH,
    0x0E3: _BOO_BLAH,
    0x045: _entry(
        XY,
        ("the fight in his stomach", "F"),
        ("the scene before the fight", "B"),
        ("the fight in his stomach", "F"),
        ("the scene after the fight", "A"),
    ),
    0x0A5: _entry(X, ("Nep-Enut, blue", "B"), ("Gargantua Blargg, red", "R")),
    0x170: _entry(X, ("swims back and forth", "1"), ("stays in place", "0")),
    0x156: _entry(
        X,
        ("stays one piece", "1"),
        ("grows to three pieces, except on a pipe", "3"),
    ),
    0x15B: _entry(
        X, ("dances with the first row", "1"), ("dances with the second row", "2")
    ),
    0x125: _entry(X, ("the ending's Kamek", "E"), ("chases Yoshi", "C")),
    0x08B: _entry(
        X,
        ("falls, swells on the ground", "0"),
        ("drifts away from Yoshi as it swells", "1"),
    ),
    # Which dance the trigger starts.
    0x1E2: _entry(
        XY,
        ("starts dance 1", "1"),
        ("starts dance 2", "2"),
        ("starts dance 3", "3"),
        ("starts dance 4", "4"),
    ),
    # Which part of Layer 1 a Graphic/Palette Changer changes.
    **{
        id: _entry(
            X, ("changes the BG1 tileset", "T"), ("changes the BG1 palette", "P")
        )
        for id in LAYER_1_CHANGERS
    },
    0x01C: _entry(
        XY,
        ("gives nothing", "0"),
        ("gives up to 6 stars", "6"),
        ("gives a 1-up", "1"),
        ("becomes a Tackling Bumpty", "B"),
    ),
}


def variant(record: LevelSprite) -> Variant | None:
    """The variant ``record`` is, or ``None`` for a sprite that has none; a
    clone's is its base's (:func:`shiny_egg.sprite_catalog.stock`)."""
    entry = VARIANTS.get(sprite_catalog.stock(record.id))
    if entry is None:
        return None
    selector = entry.selector
    index = selector.index(record.x, record.y)
    kind = entry.kinds[index]
    return Variant(
        index,
        kind.words,
        kind.badge,
        selector,
        selector.parity(record.x, record.y),
        kind.generator,
    )
