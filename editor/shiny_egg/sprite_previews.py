"""What Project > Sprites draws beside a sprite's properties, read through
the workspace: the colors of the eight sprite palette rows a sprite's
Palette row picks among (:func:`palette_rows`). The hitbox and the graphics
file need nothing beyond :mod:`shiny_egg.sprite_properties` and
:mod:`shiny_egg.custom_sprite_choices`.

``docs/editor/sprites-window.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from shiny_egg import palette_map, palettes
from shiny_egg.header import ITEM_MEMORY
from shiny_egg.palette_map import COLORS, ROW

#: The level header the rows are shown under, where no level is: every
#: field 0, in world 1, with green Yoshi.
PLAIN_HEADER = (0,) * (ITEM_MEMORY + 1)
WORLD = 1
YOSHI = 0
#: The sprite rows, CGRAM's second half.
ROWS = 8
FIRST_ENTRY = COLORS // 2


def palette_rows(read: Callable[[Path], bytes]) -> tuple[tuple[int, ...], ...]:
    """The eight sprite palette rows as :data:`PLAIN_HEADER`'s load leaves
    them, each sixteen BGR555 colors, black where nothing writes one: rows
    0-4 are every level's, row 5 is Yoshi's color and rows 6 and 7 follow
    the level header's sprite palette."""
    tables = palette_map.read_tables(read)
    blob = palettes.read_blob(read)
    offsets = palette_map.modelled(PLAIN_HEADER, WORLD, YOSHI, tables)
    return tuple(
        tuple(
            0 if offset is None else palette_map.word(blob, offset)
            for offset in offsets[
                FIRST_ENTRY + row * ROW : FIRST_ENTRY + (row + 1) * ROW
            ]
        )
        for row in range(ROWS)
    )
