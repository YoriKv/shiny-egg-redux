"""What a sprite needs beside it to work, whether the level has it, and where.

Some sprites only do their job with something else placed for them: a
line-guided platform rides a line guide, a generator's stop ends a generator
of its kind. :func:`needs` answers it for one record over the level's Layer 1
cells (the snapshot of the picture shown) and its other sprite records.

Every rule is a routine of the cartridge that looks at the neighbour, ported
from its probe: which cells relative to the record, which tile, collision tag
or sprite ID, and what the sprite does without it. A need is **required**
when the sprite fails without it, and **optional** when placing it so only
adds a behaviour. ``docs/editor/sprite-neighbors.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from shiny_egg import sprite_catalog
from shiny_egg.collision import ICE, PIPE, cell_tag
from shiny_egg.level import cell_word
from shiny_egg.level_snapshot import CELLS_TALL, LevelSnapshot, cell_index
from shiny_egg.sprites import LevelSprite

Cell = tuple[int, int]


@dataclass(frozen=True)
class Need:
    """One thing a sprite needs beside it, judged for one record."""

    #: What is needed, as a phrase that starts a sentence.
    text: str
    #: What is wrong without it, to follow the sprite's name in the status
    #: bar.
    missing: str
    #: The sprite fails without it; else placing it so only adds a behaviour.
    required: bool
    met: bool
    #: Met: the cells that meet it. Unmet: the cells that were looked at.
    cells: tuple[Cell, ...] = ()
    #: Met by records: their keys in :attr:`Surroundings.sprites`, nearest
    #: first.
    records: tuple[int, ...] = ()

    @property
    def line(self) -> str:
        """The need as Properties lists it: met or missing, or for an
        optional one, used or not."""
        if self.required:
            state = "Met" if self.met else "Missing"
        else:
            state = "Used" if self.met else "Not used"
        return f"{state}: {self.text}"


@dataclass(frozen=True)
class Surroundings:
    """What a record's needs are judged against: the Layer 1 cells of the
    last picture, ``None`` before the first, and the level's sprite records
    by a key of the caller's."""

    terrain: LevelSnapshot | None
    sprites: Mapping[int, LevelSprite]

    def word(self, x: int, y: int) -> int:
        return cell_word(self.terrain, cell_index(x, y))

    def tag(self, x: int, y: int) -> int:
        return cell_tag(self.terrain, self.word(x, y))


@dataclass(frozen=True)
class _Rule:
    ids: frozenset[int]
    text: str
    missing: str
    required: bool
    #: Met, the cells that meet it or were looked at, and the records that
    #: meet it.
    judge: Callable[
        [LevelSprite, Surroundings], tuple[bool, tuple[Cell, ...], tuple[int, ...]]
    ]
    #: It reads Layer 1's cells, which there are none of before a picture.
    terrain: bool


# -- the probes ----------------------------------------------------------------

#: The Map16 page of the line guides' tiles (objects ``$CE``-``$D2``), the
#: one ``CODE_0B8C44`` follows.
LINE_GUIDE_PAGE = 0x87
#: The two pipe-mouth words ``CODE_0EB8AE`` takes beside the pipe tag.
PIPE_MOUTHS = frozenset((0x79F1, 0x79F2))


def _line_guide(sprite: LevelSprite, around: Surroundings):
    """``CODE_0B89E9`` reads the cell under the platform's middle, its own
    at spawn, through the probe points ``CODE_03AF23`` keeps; off a guide it
    falls through everything until that cell is one. So the first page-$87
    cell at or below it in its column."""
    column = tuple((sprite.x, y) for y in range(sprite.y, CELLS_TALL))
    for cell in column:
        if around.word(*cell) >> 8 == LINE_GUIDE_PAGE:
            return True, (cell,), ()
    return False, column, ()


def _pipe_mouth(sprite: LevelSprite, around: Surroundings):
    """``CODE_0EB8AE`` probes the record's own cell: a pipe-tag page or one
    of the two mouth words."""
    cell = (sprite.x, sprite.y)
    met = around.word(*cell) in PIPE_MOUTHS or around.tag(*cell) == PIPE
    return met, (cell,), ()


def _ice_block(sprite: LevelSprite, around: Surroundings):
    """``CODE_init_ice_block_snap`` probes the middle of the record's own
    cell for the ice tag."""
    cell = (sprite.x, sprite.y)
    return around.tag(*cell) == ICE, (cell,), ()


def _placed(*ids: int):
    """Met by any record of ``ids`` in the level, wherever it is: the
    nearest first."""
    wanted = frozenset(ids)

    def judge(sprite: LevelSprite, around: Surroundings):
        found = sorted(
            (
                max(abs(other.x - sprite.x), abs(other.y - sprite.y)),
                key,
            )
            for key, other in around.sprites.items()
            if sprite_catalog.stock(other.id) in wanted
        )
        records = tuple(key for _, key in found)
        return bool(records), (), records

    return judge


def _names(ids: tuple[int, ...]) -> str:
    return " or ".join(sprite_catalog.info(id).name for id in ids)


# -- the table -----------------------------------------------------------------

#: The line-guided platforms and the spiral platform.
LINE_GUIDED = frozenset(range(0x185, 0x190))
#: The Shy Guy, the Lantern Ghost and the Boo Guy: on a pipe mouth, a
#: generator of copies of itself.
PIPE_GENERATORS = frozenset((0x01E, 0x133, 0x19A))
#: Sprites whose Init runs ``CODE_init_ice_block_snap`` on every spawn from
#: the stream, at their own cell: the watermelons, the Egg Plant, the
#: Bumpty, the Spring Ball, and the Shy Guy and the Lantern Ghost off a pipe.
ICE_SNAPPERS = frozenset((0x005, 0x007, 0x009, 0x01E, 0x06F, 0x0F4, 0x133, 0x184))
#: The hidden winged cloud only a Chomp Rock or a Snowball opens.
ROCK_CLOUD = 0x067
ROCKS = (0x09E, 0x0DC)
#: Each generator's stop and the generators whose flag its Init clears,
#: which their Main reads every frame and removes itself without.
STOPS = {
    0x1D8: (0x1D7,),
    0x1DA: (0x1F4,),
    0x1DD: (0x1DC, 0x1DE),
    0x1DF: (0x1DC, 0x1DE),
    0x1E6: (0x1E5,),
    0x1E8: (0x1E7,),
    0x1EA: (0x1E9,),
    0x1EC: (0x1EB,),
    0x1EE: (0x1ED,),
    0x1F1: (0x1F0,),
}


def _rules() -> tuple[_Rule, ...]:
    rules = [
        _Rule(
            LINE_GUIDED,
            "A line guide at or below it in its column, to fall onto and ride",
            "no line guide at or below it, so it falls",
            True,
            _line_guide,
            True,
        ),
        _Rule(
            PIPE_GENERATORS,
            "A pipe mouth on its cell, to come out of again and again",
            "not on a pipe mouth, so only one comes out",
            False,
            _pipe_mouth,
            True,
        ),
        _Rule(
            ICE_SNAPPERS,
            "An ice block on its cell, to start frozen in",
            "not on an ice block",
            False,
            _ice_block,
            True,
        ),
        _Rule(
            frozenset((ROCK_CLOUD,)),
            f"A {_names(ROCKS)} in the level, to roll into it: nothing else opens it",
            f"no {_names(ROCKS)} in the level, so it never opens",
            True,
            _placed(*ROCKS),
            False,
        ),
    ]
    for stop, generators in STOPS.items():
        rules.append(
            _Rule(
                frozenset((stop,)),
                f"A {_names(generators)} in the level, which it stops",
                f"no {_names(generators)} in the level, so it stops nothing",
                True,
                _placed(*generators),
                False,
            )
        )
    return tuple(rules)


RULES = _rules()


def needs(sprite: LevelSprite, around: Surroundings) -> tuple[Need, ...]:
    """What ``sprite`` needs beside it, each judged against ``around``.
    Before the first picture the needs of terrain are left out."""
    found = []
    for rule in RULES:
        if sprite_catalog.stock(sprite.id) not in rule.ids or (
            rule.terrain and around.terrain is None
        ):
            continue
        met, cells, records = rule.judge(sprite, around)
        found.append(Need(rule.text, rule.missing, rule.required, met, cells, records))
    return tuple(found)


def generates(sprite: LevelSprite, around: Surroundings) -> bool:
    """Whether ``sprite`` is one of :data:`PIPE_GENERATORS` on a pipe mouth,
    and so pours out copies of itself; ``False`` before the first
    picture."""
    if sprite_catalog.stock(sprite.id) not in PIPE_GENERATORS or around.terrain is None:
        return False
    return _pipe_mouth(sprite, around)[0]


def summary(id: int) -> str:
    """Sprite ``id``'s needs as the sprite list's hover says them, a line
    each for what it needs and what it can use; ``""`` for none."""
    lines = []
    id = sprite_catalog.stock(id)
    for required, lead in ((True, "Needs"), (False, "Can use")):
        texts = [
            rule.text[0].lower() + rule.text[1:]
            for rule in RULES
            if id in rule.ids and rule.required is required
        ]
        if texts:
            lines.append(f"{lead}: {'; '.join(texts)}")
    return "\n".join(lines)
