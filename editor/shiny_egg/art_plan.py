"""Which sprite records of a level still need their art, and in what order.

A record's art costs a run of the cartridge, seconds for a level's worth, so
it is asked for in parts of :data:`ART_PART` records, those nearest where the
person is looking first. :class:`ArtPlan` keeps, per uid, what the game last
drew and for which record over which objects; a record needs asking when it
has none, when it has changed since, or when the objects or the seed under it
have, or when a Sprite Graphics Changer puts other files in the sprite slots
or another sprite palette in effect at its cell. A sprite whose custom sprite
file or sprite patches changed since the build (:attr:`ArtPlan.withheld`) is
drawn by its glyph, never by what the ROM draws in its ID.
``docs/editor/sprites.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from shiny_egg.edit import PlacedSprite
from shiny_egg.level import CELL_SIDE
from shiny_egg.sprite_art import NO_CHANGES, InEffect, SpriteArt
from shiny_egg.sprites import LevelSprite

#: How many records one request asks the art of.
ART_PART = 8

#: What art is drawn over: the object stream the picture was loaded from and
#: the seed of its decorations.
type Basis = tuple[bytes, int]


@dataclass(frozen=True)
class Known:
    """What the game drew for a record, the record as it was then, and what
    it was drawn over: ``None`` once a new ROM has outdated it."""

    sprite: LevelSprite
    art: SpriteArt | None
    basis: Basis | None
    #: What a changer put in effect there, ``None`` for the level's own.
    changed: InEffect | None = None


class ArtPlan:
    """One level's sprite art, by uid, and what is still to ask.

    ``changed`` throughout is what is in effect at each record where a changer
    makes it other than the level's own, by uid
    (:func:`shiny_egg.sprite_regions.past_changers`)."""

    def __init__(self, withheld: frozenset[int] = frozenset()) -> None:
        #: The sprite IDs the ROM does not draw as the project has them:
        #: those whose custom sprite file or sprite patches changed since the
        #: build (:func:`shiny_egg.custom_sprites.unbuilt`). Their records
        #: have no art.
        self.withheld = withheld
        self._known: dict[int, Known] = {}
        #: The basis of the last plan and the records it was made for: one
        #: not among them as it is now is what an edit since changed.
        self._planned: tuple[
            Basis | None, dict[int, tuple[LevelSprite, InEffect | None]]
        ] = (None, {})

    def art(self, placed: PlacedSprite) -> SpriteArt | None:
        """What ``placed`` is drawn by: the last art the game drew for its
        uid while that held the same sprite ID, even on another cell;
        ``None`` draws its glyph. An undo hands a uid out again, and Change
        Sprite keeps it, so art of another ID is never this record's. A
        record of a :attr:`withheld` ID has none."""
        known = self._known.get(placed.uid)
        if (
            known is None
            or known.sprite.id != placed.sprite.id
            or placed.sprite.id in self.withheld
        ):
            return None
        return known.art

    def needed(
        self,
        sprites: Sequence[PlacedSprite],
        basis: Basis,
        changed: Mapping[int, InEffect] = NO_CHANGES,
    ) -> list[int]:
        """The uids of ``sprites`` whose art is not of them as they are, over
        ``basis`` with ``changed``, in stream order."""
        return [
            placed.uid
            for placed in sprites
            if (known := self._known.get(placed.uid)) is None
            or known.sprite != placed.sprite
            or known.basis != basis
            or known.changed != changed.get(placed.uid)
        ]

    def part(
        self,
        sprites: Sequence[PlacedSprite],
        basis: Basis,
        centre: tuple[float, float] | None,
        changed: Mapping[int, InEffect] = NO_CHANGES,
    ) -> tuple[int, ...]:
        """The next :data:`ART_PART` records to ask, as indexes into
        ``sprites``, nearest picture pixel ``centre`` first, or in stream
        order without one. Those an edit changed or added over this same
        basis, or put another file or palette in effect at, go in a part of
        their own, as the person is looking at them."""
        needed = set(self.needed(sprites, basis, changed))
        before, planned = self._planned
        now = {
            placed.uid: (placed.sprite, changed.get(placed.uid)) for placed in sprites
        }
        self._planned = basis, now

        def edited(index: int) -> bool:
            uid = sprites[index].uid
            return before == basis and planned.get(uid) != now[uid]

        def distance(index: int) -> float:
            if centre is None:
                return 0
            sprite = sprites[index].sprite
            across = (sprite.x + 0.5) * CELL_SIDE - centre[0]
            down = (sprite.y + 0.5) * CELL_SIDE - centre[1]
            return across * across + down * down

        indexes = [
            index for index, placed in enumerate(sprites) if placed.uid in needed
        ]
        # What an edit changed goes alone, so its art is not kept waiting
        # for a part's worth of others.
        indexes = [index for index in indexes if edited(index)] or indexes
        indexes.sort(key=distance)
        return tuple(indexes[:ART_PART])

    def took(
        self,
        sent: Sequence[PlacedSprite],
        art: Sequence[SpriteArt | None],
        basis: Basis,
        changed: Mapping[int, InEffect] = NO_CHANGES,
    ) -> bool:
        """Keep what the game drew over ``basis`` with ``changed`` for the first
        records of ``sent``, one an entry of ``art``: a part may be answered short, and
        the records it did not reach stay needed. Whether any of them is
        drawn by other art than before: most parts after an edit bring back
        what is already shown."""
        if not 1 <= len(art) <= len(sent):
            raise ValueError(
                f"art for {len(art)} sprite records arrived for a part of {len(sent)}"
            )
        redrawn = False
        for placed, found in zip(sent, art, strict=False):
            redrawn = redrawn or self.art(placed) != found
            self._known[placed.uid] = Known(
                placed.sprite, found, basis, changed.get(placed.uid)
            )
        return redrawn

    def give_up(
        self,
        sprites: Sequence[PlacedSprite],
        basis: Basis,
        changed: Mapping[int, InEffect] = NO_CHANGES,
    ) -> None:
        """Ask nothing more for ``sprites`` as they are over ``basis``: each
        keeps what it is drawn by now. An edit of one, or new objects, asks
        again."""
        for uid in self.needed(sprites, basis, changed):
            placed = next(placed for placed in sprites if placed.uid == uid)
            self._known[uid] = Known(
                placed.sprite, self.art(placed), basis, changed.get(uid)
            )

    def outdate(self) -> None:
        """A new ROM: every record needs asking again, each drawn by its last
        art meanwhile."""
        self._known = {
            uid: Known(known.sprite, known.art, None, known.changed)
            for uid, known in self._known.items()
        }
