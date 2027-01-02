"""The kinds the ROM import reads, in the order a plan lists them: the one
place a kind is registered.

Qt-free.
"""

from __future__ import annotations

from shiny_egg.rom_import.cartridge_ram import CARTRIDGE_RAM
from shiny_egg.rom_import.code_tilemaps import CODE_TILEMAPS
from shiny_egg.rom_import.custom_tiles import CUSTOM_TILES
from shiny_egg.rom_import.graphics import GRAPHICS, TILEMAPS
from shiny_egg.rom_import.ground_tables import GROUND_TABLES
from shiny_egg.rom_import.kind import Kind
from shiny_egg.rom_import.layer1_changers import LAYER1_CHANGERS
from shiny_egg.rom_import.level_settings import LEVEL_SETTINGS
from shiny_egg.rom_import.levels import LEVELS
from shiny_egg.rom_import.palettes import PALETTES
from shiny_egg.rom_import.scroll_settings import SCROLL_SETTINGS
from shiny_egg.rom_import.sprite_graphics_changers import SPRITE_GRAPHICS_CHANGERS
from shiny_egg.rom_import.sprite_properties import SPRITE_PROPERTIES
from shiny_egg.rom_import.strings import STRINGS
from shiny_egg.rom_import.world_map import WORLD_MAP
from shiny_egg.rom_import.yoshi_game import YOSHI_GAME

#: Graphics and Tilemaps plan before Levels: the level data has the room the
#: compressed graphics leave (:func:`shiny_egg.rom_import.graphics.after_graphics`).
#: Level settings plans after Graphics: a graphics setting names the added
#: files the project declares once Graphics is applied. Custom tiles plans
#: after Levels: a tile a level of the project still places is kept. So do the
#: two kinds of changer, whose files are Graphics' too.
KINDS: tuple[Kind, ...] = (
    GRAPHICS,
    TILEMAPS,
    CODE_TILEMAPS,
    LEVELS,
    LEVEL_SETTINGS,
    CUSTOM_TILES,
    SPRITE_GRAPHICS_CHANGERS,
    LAYER1_CHANGERS,
    WORLD_MAP,
    PALETTES,
    STRINGS,
    SPRITE_PROPERTIES,
    GROUND_TABLES,
    YOSHI_GAME,
    SCROLL_SETTINGS,
    CARTRIDGE_RAM,
)
