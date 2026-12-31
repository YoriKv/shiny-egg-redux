"""What Project > Sprites draws beside a sprite's properties, read through
the workspace (:func:`sprite_colors`): the colors of the eight sprite palette
rows a sprite's Palette row picks among, and of each Sprite Palette and BG1
Palette a level's header or a changer may name. The hitbox and the graphics
file need nothing beyond :mod:`shiny_egg.sprite_properties` and
:mod:`shiny_egg.custom_sprite_choices`.

``docs/editor/sprites-window.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg import palette_map, palettes
from shiny_egg.header import BG1_PALETTE, ITEM_MEMORY, SPRITE_PALETTE
from shiny_egg.palette_map import BG1, BG1_TAIL, COLORS, ROW

#: The level header the rows are shown under, where no level is: every
#: field 0, in world 1, with green Yoshi.
PLAIN_HEADER = (0,) * (ITEM_MEMORY + 1)
WORLD = 1
YOSHI = 0
#: The sprite rows, CGRAM's second half.
ROWS = 8
FIRST_ENTRY = COLORS // 2


#: The rows a level header's Sprite Palette writes, from the first, but for
#: color 0 of each.
PALETTE_ROWS = (6, 7)
#: The CGRAM row Layer 1's tiles are drawn under where their own is not known,
#: one of the two a BG1 Palette fills.
LAYER1_ROW = 4


@dataclass(frozen=True)
class SpriteColors:
    """The game's sprite colors, each a BGR555 word."""

    #: The eight sprite palette rows as :data:`PLAIN_HEADER`'s load leaves
    #: them, sixteen colors each, black where nothing writes one: rows 0-4 are
    #: every level's, row 5 is Yoshi's color and rows 6 and 7 follow the level
    #: header's sprite palette.
    rows: tuple[tuple[int, ...], ...]
    #: Each Sprite Palette: colors 1-15 of rows 6 and 7.
    palettes: tuple[tuple[tuple[int, ...], ...], ...]
    #: Each BG1 Palette, outside World 6: the colors it puts in each CGRAM row,
    #: by the row.
    layer1: tuple[dict[int, tuple[int, ...]], ...]
    #: The width of each field of a level's header
    #: (:data:`shiny_egg.level_snapshot.LevelSnapshot.header_bits`).
    header_bits: bytes


def sprite_colors(read: Callable[[Path], bytes]) -> SpriteColors:
    """The colors and widths the files ``read`` answers hold."""
    tables = palette_map.read_tables(read)
    blob = palettes.read_blob(read)

    def rows(header: Sequence[int]) -> tuple[tuple[int, ...], ...]:
        offsets = palette_map.modelled(header, WORLD, YOSHI, tables)
        return tuple(
            tuple(
                0 if offset is None else palette_map.word(blob, offset)
                for offset in offsets[
                    FIRST_ENTRY + row * ROW : FIRST_ENTRY + (row + 1) * ROW
                ]
            )
            for row in range(ROWS)
        )

    def palette(value: int) -> tuple[tuple[int, ...], ...]:
        header = list(PLAIN_HEADER)
        header[SPRITE_PALETTE] = value
        held = rows(header)
        return tuple(held[row][1:] for row in PALETTE_ROWS)

    filled: dict[int, list[int]] = {}
    writes = palette_map.level_writes(PLAIN_HEADER, tables)
    for entry, write in sorted(palette_map.last_writes(writes).items()):
        if write.slot in (BG1, BG1_TAIL):
            filled.setdefault(entry // ROW, []).append(entry)

    def layer1(value: int) -> dict[int, tuple[int, ...]]:
        header = list(PLAIN_HEADER)
        header[BG1_PALETTE] = value
        offsets = palette_map.modelled(header, WORLD, YOSHI, tables)
        return {
            row: tuple(palette_map.word(blob, offsets[entry]) for entry in entries)
            for row, entries in filled.items()
        }

    return SpriteColors(
        rows(PLAIN_HEADER),
        tuple(palette(value) for value in range(len(tables.sprite))),
        tuple(layer1(value) for value in range(len(tables.bg1))),
        tables.header_bits,
    )
