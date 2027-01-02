"""What the sprites are called, and what kind each is: the bundled
metadata, with the open project's custom sprites over it.

``resources/sprite-metadata.json`` was seeded from the disassembly's sprite
constants and is hand-maintained from then on, the source of truth: per
sprite a name, a description, a :class:`SpriteKind` and, for a normal
sprite, a :class:`SpritePicture`. Keys are the ID as three hex digits.
``docs/editor/sprites.md`` "The catalog".

**The open project's custom sprites** (:mod:`shiny_egg.custom_sprites`) are
laid over it by :func:`use_custom`, which the main window calls when a
project opens and whenever Project > Sprites changes them: :func:`info` then
gives a custom sprite's name and description, and the bundled entry again
once the project has none in that ID: a custom sprite in a stock sprite's ID
hides that sprite's entry while the project has it. **Its nicknames**
(:func:`use_nicknames`) rename the bundled entries :func:`info` gives; a
custom sprite's own name wins, and :func:`bundled` is always the stock
name. **Which new command sprites have code** (:func:`use_coded`) or are
Sprite Graphics Changers (:func:`use_changers`), which :func:`bundled` names
so, decides whether :func:`offered` lists them. **Every table the editor
keys by a sprite's ID reads it through** :func:`stock`, the one resolver: a
clone is its base, a custom sprite that keeps its own rows is itself, one
with no base is no stock sprite (``None``), and any other ID is itself.

Qt-free.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from enum import Enum
from functools import cache
from types import MappingProxyType

from shiny_egg import resources
from yi_tools.custom_sprites import CustomSprite
from yi_tools.level_data import FIRST_SPECIAL_SPRITE
from yi_tools.patches import NEW_SPECIAL_SPRITE_IDS

#: The first ID the spawn loop hands to the special-sprite table rather than
#: the normal one (``CODE_check_newspr_xoffset``'s ``SBC #$01BA``).
SPECIAL = FIRST_SPECIAL_SPRITE
#: The IDs past the stock special sprites, which no stock sprite has: each is
#: a command sprite of the project's own while an enabled sprite patch gives
#: it code (``docs/yi/patches.md``). The build's range, which
#: :data:`yi_tools.patches.SPECIAL_SPRITE_IDS` stops short of.
NEW_COMMANDS = NEW_SPECIAL_SPRITE_IDS
#: Every sprite ID a record can hold.
IDS = range(NEW_COMMANDS.stop)
#: What a new command sprite is called with no nickname, and what it is.
NEW_COMMAND_NAME = "Command sprite {}"
NEW_COMMAND_DESCRIPTION = "A command sprite of your own: a sprite patch gives it code."


class SpriteKind(Enum):
    """What a record is to an editor."""

    #: A normal sprite: something with a picture of its own.
    SPRITE = "sprite"
    #: A special sprite that spawns others while it runs.
    GENERATOR = "generator"
    #: A special sprite that places nothing: a graphic or palette changer, a
    #: scroll controller, a generator's stop, a trigger.
    COMMAND = "command"


class SpritePicture(Enum):
    """Whether a normal sprite's picture alone, captured in one level, may be
    used in another: one that, as its load leaves it, holds the same bytes at
    the VRAM addresses the picture drew from and the same colors in the
    CGRAM entries it drew with, and loads the sprite's own graphics file
    (its ``DATA_sprite_gfx_file_table`` entry) in the same spriteset slots,
    or in none, as the first."""

    #: Not so: another such level draws it otherwise, or not at all, or it
    #: draws with bytes or colors the game writes as it runs, which no
    #: level's load holds.
    LEVEL = "level"
    #: Found on the background layers, not drawn from OAM: kept per level.
    LAYER = "layer"
    #: It draws nothing alone in any level.
    NONE = "none"
    #: So, its characters at VRAM ``$B800``-``$BFFF`` excepted: those are the
    #: SuperFX's dynamic tiles, whose bytes are the sprite's own in every
    #: level.
    DYNAMIC = "dynamic"
    #: So: every character it draws is one the level's load holds.
    FILES = "files"


@dataclass(frozen=True)
class SpriteInfo:
    name: str
    description: str
    kind: SpriteKind
    #: ``None`` for a special sprite, which is never pictured alone.
    picture: SpritePicture | None = None


#: What a Sprite Graphics Changer is (:mod:`shiny_egg.sprite_graphics_changers`),
#: the first or a clone.
CHANGER = SpriteInfo(
    "Sprite Graphics Changer",
    "Changes the sprite graphics when the camera reaches it.\n"
    "• Loads other graphics files for the sprites that appear after it\n"
    "• Loads another sprite palette",
    SpriteKind.COMMAND,
)


@cache
def _catalog() -> dict[int, SpriteInfo]:
    stored = json.loads(resources.read_bytes("sprite-metadata.json"))
    return {
        int(key, 16): SpriteInfo(
            entry["name"],
            entry["description"],
            SpriteKind(entry["kind"]),
            SpritePicture(entry["picture"]) if "picture" in entry else None,
        )
        for key, entry in stored["sprites"].items()
    }


#: The open project's custom sprites, by ID (:func:`use_custom`).
_custom: Mapping[int, CustomSprite] = MappingProxyType({})
#: The open project's sprite nicknames, by ID (:func:`use_nicknames`).
_nicknames: Mapping[int, str] = MappingProxyType({})
#: The new command sprites an enabled sprite patch gives code (:func:`use_coded`).
_coded: frozenset[int] = frozenset()
#: The new command sprites that are Sprite Graphics Changers
#: (:func:`use_changers`).
_changers: frozenset[int] = frozenset()
#: The IDs a sprite patch may not have (:func:`use_changers`).
_unpatched: frozenset[int] = frozenset()


def use_custom(sprites: Iterable[CustomSprite]) -> None:
    """Make ``sprites`` the custom sprites the catalog and :func:`stock`
    know: the open project's, or none once it closes. What follows holds for
    :func:`use_nicknames` and :func:`use_coded` too, which are swapped with
    it.

    Off the UI thread, only Level > Statistics reads the catalog: its
    records (its :class:`~shiny_egg.ui.reader.Reader`) and its counts'
    measures (the loader's :class:`~shiny_egg.ui.level_loader.CountAsk`).
    The swap itself is one assignment, so a reader sees one catalog or the
    other per call; what must not land is a reading or a count that read
    both. A project opening or closing closes that window before it swaps
    (``MainWindow._close_windows``), which drops the reading and the
    counts. Project > Sprites and Project > Patches swap while that window
    may be open and counting, and build only once closed, so each of their
    swaps drops the loader's counts, the running one's answer included, and
    has Statistics read again (``MainWindow._custom_sprites_changed``): what
    lands after was read under the new catalog alone. The build that
    follows drops the counts once more (``LevelLoader.rom_replaced``) and
    keys the next ones by it. No cache keyed by a sprite's ID holds what
    the custom sprites decide."""
    global _custom
    _custom = MappingProxyType({sprite.id: sprite for sprite in sprites})


def use_nicknames(names: Mapping[int, str]) -> None:
    """Make ``names`` the nicknames :func:`info` gives a sprite with no
    custom sprite: the open project's, or none once it closes. Swapped as
    :func:`use_custom` swaps, and by the same callers, so its docstring's
    argument holds for both."""
    global _nicknames
    _nicknames = MappingProxyType(dict(names))


def use_coded(ids: Iterable[int]) -> None:
    """Make ``ids`` the new command sprites (:data:`NEW_COMMANDS`) that have
    code: the open project's, or none once it closes. Swapped as
    :func:`use_custom` swaps, and by the same callers."""
    global _coded
    _coded = frozenset(ids)


def use_changers(ids: Iterable[int], unpatched: Iterable[int]) -> None:
    """Make ``ids`` the Sprite Graphics Changers, and ``unpatched`` the IDs
    whose row in either changers' table keeps a sprite patch from them: the open
    project's, or none once it closes. Swapped as :func:`use_custom` swaps, and
    by the same callers."""
    global _changers, _unpatched
    _changers, _unpatched = frozenset(ids), frozenset(unpatched)


def changers() -> frozenset[int]:
    """The new command sprites that are Sprite Graphics Changers."""
    return _changers


def unpatched() -> frozenset[int]:
    """The command sprites a sprite patch may not have."""
    return _unpatched


def takes_patch(id: int) -> bool:
    """Whether a sprite patch may give command sprite ``id`` code: its row does
    not make it a Sprite Graphics Changer that loads files or a palette, or a
    clone, nor a Graphic/Palette Changer with files or a palette of its own."""
    return id not in _unpatched


def coded() -> frozenset[int]:
    """The new command sprites an enabled sprite patch gives code."""
    return _coded


def nicknames() -> Mapping[int, str]:
    """The open project's sprite nicknames, by ID."""
    return _nicknames


def nickname(id: int) -> str | None:
    """The open project's nickname of sprite ``id``, or ``None``."""
    return _nicknames.get(id)


def custom(id: int) -> CustomSprite | None:
    """The open project's custom sprite in ID ``id``, or ``None``."""
    return _custom.get(id)


def customs() -> Mapping[int, CustomSprite]:
    """The open project's custom sprites, by ID."""
    return _custom


def stock(id: int) -> int | None:
    """The stock sprite whose entries in the editor's per-ID tables sprite
    ``id`` has: a clone's base, itself for a custom sprite that keeps its
    own rows, ``None`` for a custom sprite with no base, whose code is its
    own, and ``id`` itself for any other."""
    sprite = _custom.get(id)
    if sprite is None:
        return id
    return sprite.base


def info(id: int) -> SpriteInfo:
    """What is known of sprite ``id``: a custom sprite's name and
    description, else the bundled entry's under the project's nickname for
    it where it has one."""
    sprite = _custom.get(id)
    if sprite is not None:
        base = None if sprite.base is None else _catalog().get(sprite.base)
        return SpriteInfo(
            sprite.name,
            sprite.description,
            SpriteKind.SPRITE,
            # A clone is pictured as its base is; code of its own draws
            # what nobody has measured.
            SpritePicture.LEVEL if base is None else base.picture,
        )
    found = bundled(id)
    name = _nicknames.get(id)
    return found if name is None else replace(found, name=name)


def bundled(id: int) -> SpriteInfo:
    """The bundled entry of sprite ``id``, whatever custom sprite the
    project has there: the stock sprite a level places in that ID without
    one. The metadata holds every stock ID; a new command sprite
    (:data:`NEW_COMMANDS`) is a Sprite Graphics Changer (:data:`CHANGER`) or
    named by its ID."""
    if id in _changers:
        return CHANGER
    if id in NEW_COMMANDS:
        return SpriteInfo(
            NEW_COMMAND_NAME.format(f"${id:03X}"),
            NEW_COMMAND_DESCRIPTION,
            SpriteKind.COMMAND,
        )
    return _catalog()[id]


def offered() -> tuple[int, ...]:
    """Every sprite that may be added, ascending: the bundled ones, the
    open project's custom sprites, and the new command sprites it gives
    code or makes Sprite Graphics Changers."""
    return tuple(sorted({*_catalog(), *_custom, *_coded, *_changers}))


def named(id: int) -> str:
    """Sprite ``id`` as a list names it: ``$ID  Name``."""
    return f"${id:03X}  {info(id).name}"
