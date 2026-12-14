"""The badges outlined sprites wear for their variant: an arrow, number or
letter at the bottom-right corner of the outline, so a sprite whose
behaviour follows its cell's parity says which it is
(:mod:`shiny_egg.sprite_variants`); and, in the same words, the prize a
winged cloud pops (:mod:`shiny_egg.sprite_spawns`). ``docs/editor/sprites.md``
"Variants" and "Stand-ins".

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable

from shiny_egg import sprite_catalog
from shiny_egg.badges import Badge, Corner, Face, Role, spelled
from shiny_egg.marks import Box
from shiny_egg.sprite_spawns import PRIZES
from shiny_egg.sprite_variants import variant
from shiny_egg.sprites import LevelSprite


def badges(outlined: Iterable[tuple[LevelSprite, Box]]) -> tuple[Badge, ...]:
    """A badge for each record of ``outlined``, a record and its outline
    box, that has a variant, at the box's bottom-right corner, and one for
    each winged cloud with a fixed prize (:data:`shiny_egg.sprite_spawns.PRIZES`),
    at that corner too or, beside a variant's, the top-right one; in the
    order given."""
    found = []
    for record, box in outlined:
        kind = variant(record)
        prize = PRIZES.get(sprite_catalog.stock(record.id))
        if kind is not None:
            found.append(Badge(box, Corner.BOTTOM_RIGHT, _face(kind.badge)))
        if prize is not None:
            corner = Corner.BOTTOM_RIGHT if kind is None else Corner.TOP_RIGHT
            found.append(Badge(box, corner, _face(prize.badge)))
    return tuple(found)


def _face(text: str) -> Face:
    return Face(spelled(text), Role.VARIANT)
