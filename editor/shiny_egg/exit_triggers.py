"""Which level records start a screen exit: what the canvas links a screen's
exit to and the lists' Starts an exit switch keeps.
``docs/yi/level-data-engine.md`` "What takes a screen exit" is where each
entry is from; ``docs/editor/exits.md`` "Links" the design.

Qt-free.
"""

from __future__ import annotations

from shiny_egg import catalog, sprite_catalog
from shiny_egg.edit import Item
from shiny_egg.objects import LevelObject
from shiny_egg.sprites import LevelSprite

#: The objects that stamp a pipe mouth the player enters an exit by, as
#: ``(extended, id)``: the enterable vertical pipe, the double-ended pipes
#: and the sewage pipe entrances. Not extended ``$88``, the sewage pipe
#: hole: its door-bit page ``$18`` has no reader and takes no exit. Not
#: extended ``$E0``: its key-painted mouths carry the player through the
#: pipe inside the level.
OBJECTS: frozenset[tuple[bool, int]] = frozenset(
    {
        (False, 0x3C),
        (False, 0xA5),
        (False, 0xA6),
        *((True, id) for id in range(0x6D, 0x71)),
    }
)

#: The sprites the player takes the exit of the screen by: the doors, the
#: pipe and side entrances, the teleport, and the winged cloud that pops a
#: door, the one record of that door.
SPRITES: frozenset[int] = frozenset(
    {0x001, 0x012, 0x04E, 0x093, 0x0CA, 0x131, 0x042, 0x0D1, 0x0D0, 0x147}
    | {0x084, 0x0C2}
)

#: The catalog's category of a pipe.
PIPE_CATEGORY = "pipe"


def sprite_triggers(id: int) -> bool:
    """Whether sprite ``id`` starts the exit of the screen it is on: one of
    :data:`SPRITES`, or a clone of one (:func:`shiny_egg.sprite_catalog.stock`)."""
    return sprite_catalog.stock(id) in SPRITES


def triggers(item: Item) -> bool:
    """Whether record ``item`` starts the exit of the screen it is on."""
    if isinstance(item, LevelSprite):
        return sprite_triggers(item.id)
    return (item.extended, item.id) in OBJECTS


def hosts(item: LevelObject) -> bool:
    """Whether object ``item`` is a pipe that starts no exit itself, such as
    the unenterable vertical pipe: an entrance sprite in its cells is what
    makes it one."""
    info = catalog.info(item.extended, item.id)
    return info.category == PIPE_CATEGORY and not triggers(item)
