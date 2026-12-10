"""What a placed sprite wears at the bottom-left corner of its outline while
Sprite Editing is on, whether selected or not: a red mark for a required
need the level does not meet (:mod:`shiny_egg.sprite_neighbors`), or an amber
``n/max`` for a placement cap its group exceeds (:mod:`shiny_egg.sprite_caps`).
One badge a sprite: the fault wins. A sprite on a pipe mouth, which pours out
copies of itself, is noted here too, and wears the generator's emblem
(:mod:`shiny_egg.generator_badges`).
``docs/editor/sprite-neighbors.md`` and ``docs/editor/sprite-caps.md``.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from shiny_egg.badges import Badge, Corner, Face, Role, Symbol
from shiny_egg.edit import PlacedSprite
from shiny_egg.level_snapshot import LevelSnapshot
from shiny_egg.marks import Box
from shiny_egg.sprite_caps import Count, counts
from shiny_egg.sprite_neighbors import Need, Surroundings, generates, needs

#: A required need the level does not meet.
WARNING = Face((Symbol.FAULT,), Role.WARNING)


@dataclass(frozen=True)
class Alert:
    """What one sprite record wears and says."""

    #: The first required need the level does not meet.
    missing: Need | None
    #: Its group's count, where that exceeds a placement cap.
    over: Count | None
    #: On a pipe mouth, a generator of copies of itself: it wears the
    #: generator's emblem, not a badge of its alert.
    generator: bool

    def face(self) -> Face | None:
        """What its badge shows: the fault, else the cap's count, else
        nothing."""
        if self.missing is not None:
            return WARNING
        if self.over is not None:
            return Face((self.over.badge,), Role.CAP)
        return None

    def said(self) -> str:
        """The fault in a few words, for the status line: the missing need,
        the cap exceeded, both; ``""`` for none."""
        parts = []
        if self.missing is not None:
            parts.append(self.missing.missing)
        if self.over is not None:
            parts.append(self.over.said)
        return "; ".join(parts)


def alerts(
    sprites: Sequence[PlacedSprite], terrain: LevelSnapshot | None
) -> dict[int, Alert]:
    """The alert of each record of ``sprites`` that has one, by uid, judged
    against ``terrain``, the last picture's snapshot, and the records
    themselves."""
    around = Surroundings(terrain, {placed.uid: placed.sprite for placed in sprites})
    by_id = counts(placed.sprite for placed in sprites)
    found = {}
    for placed in sprites:
        sprite = placed.sprite
        missing = next(
            (need for need in needs(sprite, around) if need.required and not need.met),
            None,
        )
        count = by_id.get(sprite.id)
        over = count if count is not None and count.exceeded else None
        generator = generates(sprite, around)
        if missing is not None or over is not None or generator:
            found[placed.uid] = Alert(missing, over, generator)
    return found


def badges(
    boxed: Iterable[tuple[int, Box]], found: Mapping[int, Alert]
) -> tuple[Badge, ...]:
    """The badge of each of ``boxed``, a record's uid and its outline box,
    that ``found`` gives an alert, inside the box's bottom-left corner.
    Handed after the variant badges, so the canvas lifts one above a
    variant's it would meet."""
    worn = []
    for uid, box in boxed:
        alert = found.get(uid)
        face = None if alert is None else alert.face()
        if face is not None:
            worn.append(Badge(box, Corner.BOTTOM_LEFT, face))
    return tuple(worn)
