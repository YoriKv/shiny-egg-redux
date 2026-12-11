"""The colors a level header's palette fields select, as the Level Header
window shows them under each field's combo.

A palette field's value is an entry of the palette catalogue
(:func:`shiny_egg.palettes.catalogue`), found by the family the field selects
and the value's place in it, never by offsets written here: BG1 Palette in
the World 6 family in World 6, BG2, BG3 and Sprite Palette in theirs, and
Background Color one backdrop color below ``$10`` and a gradient's keyframes
from it. The colors are the blob a caller reads as the document has it
(:class:`~shiny_egg.level_colors.WorkspaceColors`).
``docs/editor/header.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence

from shiny_egg import palette_map, palettes
from shiny_egg.header import (
    BACKGROUND_COLOR,
    BG1_PALETTE,
    BG2_PALETTE,
    BG3_PALETTE,
    GRADIENT_COLORS,
    SPRITE_PALETTE,
)
from shiny_egg.header_catalog import field
from shiny_egg.palettes import Entry, Family, Swatch

#: The fields that select colors, in header order.
FIELDS = (BACKGROUND_COLOR, BG1_PALETTE, BG2_PALETTE, BG3_PALETTE, SPRITE_PALETTE)

#: The catalogue's families each pointer field selects in, by field.
#: ``palettes`` names only some of these titles as constants.
BG1_FAMILY = "BG1 palettes"
BG1_WORLD_6_FAMILY = "BG1 palettes, World 6"
SPRITE_FAMILY = "Sprite palettes"
_POINTED = {
    BG1_PALETTE: BG1_FAMILY,
    BG2_PALETTE: palettes.BG2_FAMILY,
    BG3_PALETTE: palettes.BG3_FAMILY,
    SPRITE_PALETTE: SPRITE_FAMILY,
}


def entry(families: Sequence[Family], index: int, value: int, world: int) -> Entry:
    """The catalogue entry field ``index`` holding ``value`` selects in
    ``world``: a backdrop color its own one-color entry."""
    if index == BACKGROUND_COLOR:
        if value >= GRADIENT_COLORS:
            gradients = palettes.family(families, palettes.GRADIENT_FAMILY)
            return gradients.entries[value - GRADIENT_COLORS]
        backdrops = palettes.family(families, palettes.BACKDROP_FAMILY).entries[0]
        title = f"{field(BACKGROUND_COLOR).label} ${value:02X}"
        return Entry(title, ((backdrops.offsets[value],),), title)
    title = _POINTED[index]
    if index == BG1_PALETTE and world == palette_map.DARK_WORLD:
        title = BG1_WORLD_6_FAMILY
    return palettes.family(families, title).entries[value]


def swatches(
    families: Sequence[Family], blob: bytes, index: int, value: int, world: int
) -> tuple[tuple[Swatch, ...], ...]:
    """The colors field ``index`` holding ``value`` selects in ``world``, a
    row each of the entry's rows, as ``blob`` holds them."""
    return palettes.entry_swatches(entry(families, index, value, world), blob, {})
