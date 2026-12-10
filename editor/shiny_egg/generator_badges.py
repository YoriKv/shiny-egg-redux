"""The emblem a generator wears: a sprite that spawns others rather than
being a thing itself (:func:`shiny_egg.sprite_spawns.is_generator`), or one
that pours out copies of itself from a pipe mouth
(:attr:`shiny_egg.sprite_alerts.Alert.generator`). It sits inside the
top-left corner of the record's cell, so it is there whether the record
draws art, a stand-in or nothing. A generator's stop wears none: its
stand-in's red cross says it. ``docs/editor/sprites.md`` "Generators".

Qt-free.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable

from shiny_egg.badges import Badge, Corner, Face, Role, Shape, Symbol
from shiny_egg.edit import PlacedSprite
from shiny_egg.sprite_plane import covers
from shiny_egg.sprite_spawns import is_generator

#: The emblem: waves going out from a dot, on the generators' blue.
EMBLEM = Face((Symbol.EMITS,), Role.GENERATOR)


def badges(
    sprites: Iterable[PlacedSprite], piped: Collection[int]
) -> tuple[Badge, ...]:
    """The emblem of each of ``sprites`` that is a generator, or whose uid
    is in ``piped``, the sprites on a pipe mouth, inside the top-left corner
    of its cell, keyed by :func:`key`; in the order given."""
    return tuple(
        Badge(
            covers(placed.sprite, None),
            Corner.TOP_LEFT,
            EMBLEM,
            Shape.EMBLEM,
            key(placed.uid),
        )
        for placed in sprites
        if placed.uid in piped or is_generator(placed.sprite)
    )


def key(uid: int) -> tuple[str, int]:
    """The key of sprite ``uid``'s emblem: its outline's tag hangs right of
    it."""
    return ("emblem", uid)
