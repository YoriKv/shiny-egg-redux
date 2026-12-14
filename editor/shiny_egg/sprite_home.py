"""The level a sprite's portrait is taken in, whatever level is current: its
home, a level whose sprite set loads the sprite's graphics file.

**A sprite's file** is the one :func:`~shiny_egg.list_filters.sprite_file`
reads: a custom sprite's own, else its base's row, else its own row of
``DATA_sprite_gfx_file_table``. Its home is, in order:

- among the levels whose six spriteset files hold that file, the lowest one
  that places the sprite, else the lowest;
- where the file does not tell (the common page, no file, or no level loads
  it), the lowest level that places the sprite, else the lowest level;
- none for a sprite never captured
  (:func:`~shiny_egg.catalog_preview.captured`): its picture is its glyph.

:func:`home_for` is the rule for a file given, a draft's
(:func:`file_of`).

:func:`spritesets` reads each level's six files from its header as Save
would leave it, under its graphics setting, with no load; :func:`empty_level`
is the document a portrait's basis is made of. ``docs/editor/editing.md``
"Sprite portraits" is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from shiny_egg import sprite_catalog
from shiny_egg.asset_loading import loading
from shiny_egg.catalog_preview import captured
from shiny_egg.custom_sprite_choices import Census
from shiny_egg.edit import Level
from shiny_egg.header import MODE_FIELD, SPRITE_TILESET, fields
from shiny_egg.level_settings import (
    Graphics,
    LevelSettingsError,
    every_loaded_graphics,
)
from shiny_egg.levels import Reader, blank_level, read_objects
from shiny_egg.list_filters import (
    COMMON_ANYWAY,
    COMMON_PAGE,
    sprite_file,
    spriteset_row,
)
from shiny_egg.palette_map import BANK10
from shiny_egg.preview import SPRITE_GFX_FILE
from shiny_egg.stages import HEADER_BITS, HEADER_BITS_END
from shiny_egg.workspace import Reads
from yi_tools import asm_data
from yi_tools.level_data import BLANK_OBJECTS, BLANK_SPRITES, HEADER_LENGTH


@dataclass(frozen=True)
class Source:
    """The tables a level's sprite set is read by, as the source has them."""

    #: ``DATA_header_bit_length``.
    header_bits: bytes
    #: ``DATA_sprite_gfx_file_table``.
    sprite_files: bytes
    #: ``DATA_spriteset_files``.
    spriteset_files: bytes
    #: Each level's graphics setting a load lays over its header's files.
    graphics: Mapping[int, Graphics]

    @classmethod
    def read(cls, reads: Reads) -> Source:
        """The tables as ``reads`` has them. A settings file that cannot be
        read lays no setting over any level, as
        :func:`~shiny_egg.level_settings.shown_graphics` reads it."""
        try:
            graphics = every_loaded_graphics(reads)
        except LevelSettingsError:
            graphics = {}
        return cls(
            asm_data.run(
                reads.read_file(BANK10).decode("utf-8"),
                HEADER_BITS,
                HEADER_BITS_END,
                BANK10.as_posix(),
            ).data,
            SPRITE_GFX_FILE.data(reads.read_file),
            b"".join(map(bytes, loading(reads.project).rows["sprites"])),
            graphics,
        )


def spritesets(source: Source, read: Reader, levels: Iterable[int]) -> dict[int, bytes]:
    """The six graphics files each of ``levels`` loads for its sprites, by
    level, its header as ``read`` has its object file; a blank level is left
    out."""
    found = {}
    for level in levels:
        if blank_level(read, level):
            continue
        values = fields(read_objects(read, level)[:HEADER_LENGTH], source.header_bits)
        found[level] = spriteset_row(
            source.spriteset_files,
            values[SPRITE_TILESET],
            values[MODE_FIELD],
            source.graphics.get(level),
        )
    return found


def empty_level(source: Source, read: Reader, level: int, properties: bytes) -> Level:
    """``level``'s empty copy as a document: its header as ``read`` has its
    object file, and no records. ``properties`` is the built ROM's
    ``DATA_object_property_table``."""
    header = read_objects(read, level)[:HEADER_LENGTH]
    return Level.read(
        level,
        header + BLANK_OBJECTS[HEADER_LENGTH:],
        properties,
        source.header_bits,
        BLANK_SPRITES,
        sprite_files=source.sprite_files,
        spriteset_files=source.spriteset_files,
    )


def home(
    id: int, sets: Mapping[int, bytes], sprite_files: bytes, placed: Census
) -> int | None:
    """The level sprite ``id`` is pictured in, among ``sets``
    (:func:`spritesets`); ``sprite_files`` is ``DATA_sprite_gfx_file_table``
    and ``placed`` the levels that place a sprite. ``None`` for a sprite
    never captured, and with no level."""
    return home_for(id, sprite_file(sprite_files, id), sets, placed)


def file_of(id: int, word: int) -> int | None:
    """The graphics file sprite ``id`` draws from when its row of
    ``DATA_sprite_gfx_file_table`` is ``word``, as the build writes it (a
    custom sprite's ``graphics``, a clone's base's): ``None`` for a sprite
    drawn from the common page whatever its row says
    (:func:`~shiny_egg.list_filters.sprite_file`)."""
    if sprite_catalog.stock(id) in COMMON_ANYWAY:
        return None
    return word & 0xFF


def home_for(
    id: int, file: int | None, sets: Mapping[int, bytes], placed: Census
) -> int | None:
    """:func:`home`'s rule for sprite ``id`` drawing from graphics file
    ``file`` (``None`` where no file tells), whatever its row says: a
    draft's home."""
    if not captured(id) or not sets:
        return None
    holding = (
        ()
        if file is None or file == COMMON_PAGE
        else sorted(level for level, files in sets.items() if file in files)
    )
    among = holding or sorted(sets)
    placing = set(placed(id))
    return next((level for level in among if level in placing), among[0])


def homes(
    ids: Iterable[int], sets: Mapping[int, bytes], sprite_files: bytes, placed: Census
) -> dict[int, int]:
    """:func:`home` of each of ``ids`` that has one."""
    found = {}
    for id in ids:
        level = home(id, sets, sprite_files, placed)
        if level is not None:
            found[id] = level
    return found
