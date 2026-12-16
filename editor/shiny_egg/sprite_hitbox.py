"""What Project > Sprites says beside a sprite's Hitbox shape: whether its
code keeps the box the shape seeds.

The spawn copies the shape into the slot; some sprites' code then writes a
box of its own, and some never read the box, testing what touches them
their own way. :mod:`yi_tools.sprite_hitbox_table` holds what the code says
by ID (``docs/yi/sprite-state-engine.md`` §4.2). The tongue and other
sprites still read a box its code ignores, unless the collision word turns
both off, so the note reads that word too.

Qt-free.
"""

from __future__ import annotations

from shiny_egg import sprite_catalog
from shiny_egg.sprite_properties import COLLISION, fields
from yi_tools.custom_sprites import NORMAL_IDS, CustomSprite
from yi_tools.sprite_hitbox_table import NONE, OWN

#: The collision word's flags that let the tongue and other sprites read the
#: box: "Tongue passes through" (set: the tongue does not) and "Other
#: sprites collide with it".
(TONGUE_PASSES,) = (f for f in fields(COLLISION) if f.id == "tongue-passes")
(SPRITE_TARGET,) = (f for f in fields(COLLISION) if f.id == "sprite-target")

OWN_BOX = (
    "The sprite sets its own hitbox in play{}: this shape is only where it starts."
)
UNUSED = "Not used: the sprite checks for contact its own way."
ONLY_BY = "Used only by {}: the sprite checks for Yoshi its own way."
TONGUE = "the tongue"
SPRITES = "sprites that collide with it"


def note(sprite: int, word: int, patched: bool = False) -> str | None:
    """What to say beside sprite ``sprite``'s Hitbox shape, its collision
    word ``word`` as the window shows it, as the catalog has its custom
    sprite (:func:`note_of`). A clone says what its base's code does."""
    return note_of(sprite_catalog.stock(sprite), word, patched)


def code_of(sprite: int, custom: CustomSprite | None) -> int | None:
    """The stock sprite whose code sprite ``sprite`` runs where its custom
    sprite is ``custom``: :func:`shiny_egg.sprite_catalog.stock`'s rule for
    a custom sprite given, such as one not yet applied."""
    return sprite if custom is None else custom.base


def note_of(code: int | None, word: int, patched: bool = False) -> str | None:
    """What to say beside the Hitbox shape of a sprite running stock sprite
    ``code``'s code (:func:`code_of`), its collision word ``word``, or
    ``None`` when its code reads the box as seeded or the code is not known:
    a custom sprite with no base (``code`` ``None``), an ID a sprite patch
    gives code (``patched``), or one past the normal sprites."""
    if patched or code is None or code not in NORMAL_IDS:
        return None
    if code in OWN:
        size = OWN[code]
        return OWN_BOX.format("" if size is None else f", {size[0]}×{size[1]} px")
    if code not in NONE:
        return None
    readers = []
    if not TONGUE_PASSES.get(word):
        readers.append(TONGUE)
    if SPRITE_TARGET.get(word):
        readers.append(SPRITES)
    if not readers:
        return UNUSED
    return ONLY_BY.format(" and ".join(readers))


def unused(code: int | None, word: int, patched: bool = False) -> bool:
    """Whether nothing reads the box (:data:`UNUSED`): its code tests
    contact its own way, and neither the tongue nor other sprites read it."""
    return note_of(code, word, patched) == UNUSED
