"""What the editor lays over a level to inform rather than to stand for a
record, as data: a **badge**, which the level canvas paints as a vector shape
at the screen's resolution (``shiny_egg.ui.canvas``). A sprite's variant and
prize (:mod:`shiny_egg.variant_badges`), its alert
(:mod:`shiny_egg.sprite_alerts`), a generator's emblem
(:mod:`shiny_egg.generator_badges`), a warp's arrival and a world-map landmark
are each one. ``docs/editor/canvas.md`` "Badges" is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from enum import Enum

from shiny_egg.marks import Box


class Corner(Enum):
    """Where in its box a badge sits: inside a corner, or on the middle."""

    TOP_LEFT = "top-left"
    BOTTOM_LEFT = "bottom-left"
    BOTTOM_RIGHT = "bottom-right"
    TOP_RIGHT = "top-right"
    MIDDLE = "middle"


class Shape(Enum):
    """How a badge is drawn, and what it does where the canvas shrinks the
    level."""

    #: Its content on a rounded box of its role's fill, inside a corner of
    #: its box; left out where the canvas shrinks the level.
    PILL = "pill"
    #: One symbol in its role's colour round a dark halo, on the middle of
    #: its box; kept where the canvas shrinks the level, larger than the box,
    #: so it stays findable.
    MARKER = "marker"
    #: One symbol on a disc of its role's fill, inside a corner of its box,
    #: sized in picture pixels: part of the level, it scales with it at
    #: every zoom, shrunk included.
    EMBLEM = "emblem"


class Role(Enum):
    """What a badge tells, which its colours say."""

    #: A variant, or a winged cloud's prize.
    VARIANT = "variant"
    #: A sprite that spawns others.
    GENERATOR = "generator"
    #: A required need the level does not meet.
    WARNING = "warning"
    #: A placement cap exceeded.
    CAP = "cap"
    #: Where a slot's entrance puts Yoshi.
    ENTRANCE = "entrance"
    #: Where a checkpoint page puts Yoshi.
    CHECKPOINT = "checkpoint"
    #: Where a warp lands.
    ARRIVAL = "arrival"


class Symbol(Enum):
    """A mark a badge draws as a shape rather than as a letter: from the
    icon font, or painted."""

    FAULT = "fault"
    FLAG = "flag"
    ARRIVAL = "arrival"
    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"
    UP_LEFT = "up-left"
    UP_RIGHT = "up-right"
    DOWN_LEFT = "down-left"
    DOWN_RIGHT = "down-right"
    CLOCKWISE = "clockwise"
    ANTICLOCKWISE = "anticlockwise"
    #: Waves going out both ways from a dot: it sends things out. Painted
    #: by the canvas, not taken from the icon font.
    EMITS = "emits"


#: A run of a badge's content: letters and digits, or a symbol.
type Part = str | Symbol

#: The arrows a variant's text is written with, as the symbols drawn for
#: them.
ARROWS: dict[str, Symbol] = {
    "\N{UPWARDS ARROW}": Symbol.UP,
    "\N{DOWNWARDS ARROW}": Symbol.DOWN,
    "\N{LEFTWARDS ARROW}": Symbol.LEFT,
    "\N{RIGHTWARDS ARROW}": Symbol.RIGHT,
    "\N{NORTH WEST ARROW}": Symbol.UP_LEFT,
    "\N{NORTH EAST ARROW}": Symbol.UP_RIGHT,
    "\N{SOUTH WEST ARROW}": Symbol.DOWN_LEFT,
    "\N{SOUTH EAST ARROW}": Symbol.DOWN_RIGHT,
    "\N{CLOCKWISE OPEN CIRCLE ARROW}": Symbol.CLOCKWISE,
    "\N{ANTICLOCKWISE OPEN CIRCLE ARROW}": Symbol.ANTICLOCKWISE,
}


def spelled(text: str) -> tuple[Part, ...]:
    """``text`` as a badge's content: each of its :data:`ARROWS` a symbol,
    the runs of other characters between them text."""
    parts: list[Part] = []
    run = ""
    for character in text:
        symbol = ARROWS.get(character)
        if symbol is None:
            run += character
            continue
        if run:
            parts.append(run)
            run = ""
        parts.append(symbol)
    if run:
        parts.append(run)
    return tuple(parts)


@dataclass(frozen=True)
class Face:
    """What a badge shows: its content and its colour role."""

    content: tuple[Part, ...]
    role: Role


@dataclass(frozen=True)
class Badge:
    """``face`` at ``corner`` of ``box``, picture pixels, drawn as
    ``shape``. ``key`` names what it is of, for a hit and for a label that
    hangs beside it; ``None`` for one never hit."""

    box: Box
    corner: Corner
    face: Face
    shape: Shape = Shape.PILL
    key: Hashable = None
