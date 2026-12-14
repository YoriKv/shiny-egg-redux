"""What the object and sprite lists' switches keep: what a level has the
graphics for, and what it already uses.

**An object is in the tileset** when the catalog lists the level's BG1
tileset for it (:meth:`shiny_egg.catalog.ObjectInfo.in_tileset`).

**A sprite is in the spriteset** when its graphics row (:func:`sprite_file`)
names no file, so it draws from the common page, or names one of the six
files of the level's ``DATA_spriteset_files`` row, with its graphics
setting's sprite slots over it
(:func:`shiny_egg.asset_loading.level_sprite_files`). A sprite past the
table, a generator or a command, draws nothing of a spriteset's and always
is. A custom sprite's row is the one its build writes, read before that
build too.

Both read the document's header as it stands, so they follow a header edit.
``docs/editor/objects.md`` and ``docs/editor/sprites.md`` have the rules.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence

from shiny_egg import sprite_catalog
from shiny_egg.asset_loading import level_sprite_files
from shiny_egg.edit import Level
from shiny_egg.header import BG1_TILESET, MODE_FIELD, SPRITE_TILESET

#: The graphics files a ``DATA_spriteset_files`` row loads.
SPRITESET_FILES = 6
#: The ``DATA_sprite_gfx_file_table`` file of a sprite on the common page.
COMMON_PAGE = 0
#: Sprites that draw right from the common page though their table entry
#: names a file: Prince Froggy ``$045`` names ``$70``, which no stock room of
#: his loads, and is drawn with OBJ tile base 0 in 3-4's ``$BF``.
COMMON_ANYWAY = frozenset({0x045})


def bg1_tileset(document: Level) -> int:
    """The document's BG1 tileset."""
    return document.field(BG1_TILESET)


def spriteset(document: Level, graphics: Sequence[int | None] | None) -> bytes:
    """The graphics files the document's spriteset loads, under the level's
    graphics setting ``graphics``
    (:func:`shiny_egg.level_settings.loaded_graphics`)."""
    return spriteset_row(
        document.spriteset_files,
        document.field(SPRITE_TILESET),
        document.field(MODE_FIELD),
        graphics,
    )


def spriteset_row(
    spriteset_files: bytes,
    row: int,
    mode: int,
    graphics: Sequence[int | None] | None,
) -> bytes:
    """The graphics files spriteset ``row`` of ``DATA_spriteset_files``
    loads in a level of ``mode`` under its graphics setting ``graphics``."""
    at = row * SPRITESET_FILES
    return level_sprite_files(
        spriteset_files[at : at + SPRITESET_FILES], mode, graphics
    )


def sprite_file(sprite_files: bytes, id: int) -> int | None:
    """The graphics file sprite ``id`` draws from, as the build of the
    project's custom sprites writes its row of ``sprite_files``,
    ``DATA_sprite_gfx_file_table`` as a built ROM holds it, whose high bytes
    the game does not read: a custom sprite's ``graphics``, else a clone's
    base's row, else its own. ``None`` for a sprite drawn from the common
    page whatever its row says, and for one past the table."""
    if id * 2 >= len(sprite_files):
        return None
    if sprite_catalog.stock(id) in COMMON_ANYWAY:
        return None
    custom = sprite_catalog.custom(id)
    if custom is not None and custom.graphics is not None:
        return custom.graphics
    if custom is not None and custom.clones is not None:
        return sprite_files[custom.clones * 2]
    return sprite_files[id * 2]


def in_spriteset(sprite_files: bytes, files: bytes, id: int) -> bool:
    """Whether sprite ``id``'s graphics are on the common page or among
    ``files``, a :func:`spriteset`; ``sprite_files`` is
    ``DATA_sprite_gfx_file_table`` (:func:`sprite_file`)."""
    file = sprite_file(sprite_files, id)
    return file is None or file == COMMON_PAGE or file in files


def used_objects(document: Level) -> frozenset[tuple[bool, int]]:
    """Each object the document places, as extended-or-not and ID."""
    return frozenset((p.object.extended, p.object.id) for p in document.placed)


def used_sprites(document: Level) -> frozenset[int]:
    """Each sprite ID the document places."""
    return frozenset(p.sprite.id for p in document.sprites)
