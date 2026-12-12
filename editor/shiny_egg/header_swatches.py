"""The colors a level header's Background Color selects, as the Level Header
window shows them under its combo.

A value below ``$10`` is one backdrop color, its own one-color entry; from
``$10`` it is a gradient, an entry of the palette catalogue
(:func:`shiny_egg.palettes.catalogue`) found by its place in the family, never
by offsets written here. The colors are the blob a caller reads as the
document has it (:class:`~shiny_egg.level_colors.WorkspaceColors`).
``docs/editor/header.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence

from shiny_egg import palettes
from shiny_egg.header import BACKGROUND_COLOR, GRADIENT_COLORS
from shiny_egg.header_catalog import field
from shiny_egg.palettes import Entry, Family, Swatch


def entry(families: Sequence[Family], value: int) -> Entry:
    """The catalogue entry Background Color ``value`` selects: a backdrop
    color its own one-color entry, a gradient its keyframes."""
    if value >= GRADIENT_COLORS:
        gradients = palettes.family(families, palettes.GRADIENT_FAMILY)
        return gradients.entries[value - GRADIENT_COLORS]
    backdrops = palettes.family(families, palettes.BACKDROP_FAMILY).entries[0]
    title = f"{field(BACKGROUND_COLOR).label} ${value:02X}"
    return Entry(title, ((backdrops.offsets[value],),), title)


def swatches(
    families: Sequence[Family], blob: bytes, value: int
) -> tuple[tuple[Swatch, ...], ...]:
    """The colors Background Color ``value`` selects, a row each of the
    entry's rows, as ``blob`` holds them."""
    return palettes.entry_swatches(entry(families, value), blob, {})
