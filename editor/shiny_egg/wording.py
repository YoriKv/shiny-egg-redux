"""How the editor words records and counts: in the status bar, the undo
steps' names and the panels."""

from __future__ import annotations

from collections.abc import Sequence

from shiny_egg import catalog, sprite_catalog
from shiny_egg.edit import Item
from shiny_egg.level import PAGE_MASK
from shiny_egg.sprites import LevelSprite

#: What is said of a sprite whose art is :attr:`SpriteArt.hidden`.
HIDDEN = "hidden until woken"
#: What the file beside a build with MSU-1 data is called.
DATA_FILE = "MSU-1 data file"


def plural(count: int, word: str) -> str:
    """``word`` as ``count`` of it reads: ``s`` added for any but one."""
    return word if count == 1 else f"{word}s"


def quantity(count: int, word: str) -> str:
    """``count`` and ``word``: ``1 level``, ``3 uses``."""
    return f"{count} {plural(count, word)}"


def page_text(byte: int) -> str:
    """The page of a screen whose screen-table byte is ``byte``, for the
    status bar: ``Page $05``, or ``No page``."""
    page = byte & PAGE_MASK
    return f"Page ${page:02X}" if page else "No page"


def bytes_used(used: int, room: int) -> str:
    """``used`` bytes against ``room`` in a status line, with what is free or
    over: ``12,345 / 20,000 bytes used, 7,655 bytes free``."""
    left = abs(room - used)
    said = "free" if used <= room else "over"
    return f"{used:,} / {room:,} bytes used, {left:,} {plural(left, 'byte')} {said}"


def noun(count: int) -> str:
    return plural(count, "Object")


def named(items: Sequence[Item]) -> str:
    """What a step on ``items`` calls them: ``Object``, ``Sprites``, or
    ``Objects and Sprites`` for both."""
    sprites = sum(isinstance(item, LevelSprite) for item in items)
    if sprites == 0:
        return noun(len(items))
    if sprites == len(items):
        return plural(sprites, "Sprite")
    return "Objects and Sprites"


def counted(items: Sequence[Item]) -> str:
    """``items`` counted for the status bar: ``3 objects``, ``1 sprite``,
    ``2 objects and 1 sprite``."""
    sprites = sum(isinstance(item, LevelSprite) for item in items)
    objects = len(items) - sprites
    parts = []
    if objects or not sprites:
        parts.append(quantity(objects, "object"))
    if sprites:
        parts.append(quantity(sprites, "sprite"))
    return " and ".join(parts)


def describe(item: Item) -> str:
    """An object or a sprite in a few words, for the status bar."""
    if isinstance(item, LevelSprite):
        return f"{sprite_catalog.info(item.id).name} (sprite ${item.id:03X})"
    name = catalog.info(item.extended, item.id).name
    if item.extended:
        return f"{name} (extended ${item.id:02X})"
    sizes = " x ".join(
        str(size) for size in (item.width, item.height) if size is not None
    )
    tile = "" if item.word is None else f", tile ${item.word:04X}"
    if item.pattern is not None:
        tile = f", pattern {item.pattern}"
    return f"{name} (${item.id:02X}), {sizes}{tile}"
