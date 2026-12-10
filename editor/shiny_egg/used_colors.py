"""The CGRAM entries a selection of a level's records shows: what Project >
Palettes marks in its Level tab's grids.

An object shows the colors of the cells it stamped that no later record
stamped over, read from the snapshot's Layer 1; a sprite, the colors its
art carries. ``docs/editor/palettes.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Collection

from shiny_egg.edit import Level, PlacedSprite
from shiny_egg.level import cell_word, layer_1_tiles, map16_words
from shiny_egg.level_snapshot import LevelSnapshot
from shiny_egg.marks import shown_and_buried
from shiny_egg.sprite_art import SpriteArt


def object_colors(snapshot: LevelSnapshot, records: Collection[int]) -> frozenset[int]:
    """The CGRAM entries the object records at ``records``, indexes into
    ``snapshot.footprints``, show: those of every cell one of them stamped
    last. A record buried whole, or one the loader did not reach, shows
    none."""
    shown, _ = shown_and_buried(snapshot.footprints, records)
    tiles = layer_1_tiles(snapshot)
    used: set[int] = set()
    for word in {cell_word(snapshot, cell) for cell in shown}:
        for entry in map16_words(snapshot, word):
            used |= tiles.colors(entry)
    return frozenset(used)


def selection_colors(
    snapshot: LevelSnapshot,
    document: Level,
    selection: Collection[int],
    art: Callable[[PlacedSprite], SpriteArt | None],
) -> frozenset[int]:
    """The CGRAM entries the records of ``document`` whose uids are in
    ``selection`` show, ``snapshot`` its picture: its objects' by
    :func:`object_colors` and its sprites' by their ``art``. A
    sprite with no art yet shows none; an exit has no colors."""
    records = {index for index, uid in enumerate(document.uids) if uid in selection}
    used = set(object_colors(snapshot, records)) if records else set()
    for placed in document.sprites:
        if placed.uid in selection and (drawn := art(placed)) is not None:
            used |= drawn.colors
    return frozenset(used)
