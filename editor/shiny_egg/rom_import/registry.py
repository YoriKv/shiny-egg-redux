"""The kinds the ROM import reads, in the order a plan lists them: the one
place a kind is registered.

Qt-free.
"""

from __future__ import annotations

from shiny_egg.rom_import.graphics import GRAPHICS, TILEMAPS
from shiny_egg.rom_import.kind import Kind
from shiny_egg.rom_import.levels import LEVELS
from shiny_egg.rom_import.palettes import PALETTES
from shiny_egg.rom_import.strings import STRINGS
from shiny_egg.rom_import.world_map import WORLD_MAP

#: Graphics and Tilemaps plan before Levels: the level data has the room the
#: compressed graphics leave (:func:`shiny_egg.rom_import.graphics.after_graphics`).
KINDS: tuple[Kind, ...] = (
    GRAPHICS,
    TILEMAPS,
    LEVELS,
    WORLD_MAP,
    PALETTES,
    STRINGS,
)
