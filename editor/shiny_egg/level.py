"""Layer 1 of a level, from a :class:`LevelSnapshot` to a :class:`Raster`.

Nothing here parses the cartridge: the game's loader chose every cell, tile
and color before the snapshot was taken. ``docs/yi/level-canvas.md`` "From a
cell to pixels" is the pipeline; ``docs/editor/rendering.md`` the design.
"""

from __future__ import annotations

import struct
from collections.abc import Sequence

from shiny_egg.level_snapshot import (
    CELLS_TALL,
    CELLS_WIDE,
    SCREEN_CELLS,
    LevelSnapshot,
    cell_of,
    screen_cell,
    screen_of,
)
from shiny_egg.raster import Raster, lay_cells
from shiny_egg.tiles import Tiles

#: A cell's side in pixels, a screen's, and a character's.
CELL_SIDE = 16
SCREEN_SIDE = SCREEN_CELLS * CELL_SIDE
#: The level in pixels.
WIDTH = CELLS_WIDE * CELL_SIDE
HEIGHT = CELLS_TALL * CELL_SIDE

#: Where BG1's characters start in VRAM. The address of a character wraps at
#: the end of VRAM.
CHARACTER_BASE = 0xE000

#: The page bits of a screen-table byte. Zero is the page of every screen
#: that has none.
PAGE_MASK = 0x3F
#: Bytes of one row of one page: 16 cells of two.
_PAGE_ROW = SCREEN_CELLS * 2
_PAGE = SCREEN_CELLS * _PAGE_ROW

#: One page of ``!RAM_YI_Level_LevelDataBuffer``: 16 rows of 16 cell words.
PAGE_WORDS = struct.Struct(f"<{SCREEN_CELLS * SCREEN_CELLS}H")


def page_offset(screens: bytes, x: int, y: int) -> int:
    """Where cell ``x``, ``y``'s word lies in the level's tilemap, through
    the screen table ``screens``: in its screen's page, row by row."""
    page = screens[screen_of(x, y)] & PAGE_MASK
    return page * _PAGE + y % SCREEN_CELLS * _PAGE_ROW + x % SCREEN_CELLS * 2


def cell_at(x: int, y: int) -> tuple[int, int]:
    """The cell the level's pixel ``x``, ``y`` is in."""
    return x // CELL_SIDE, y // CELL_SIDE


def screen_corner(screen: int) -> tuple[int, int]:
    """The picture pixel at ``screen``'s top-left corner."""
    x, y = screen_cell(screen)
    return x * CELL_SIDE, y * CELL_SIDE


def screen_box(screen: int) -> tuple[int, int, int, int]:
    """``screen`` in picture pixels, as x, y, width and height."""
    return (*screen_corner(screen), SCREEN_SIDE, SCREEN_SIDE)


def cell_box(cell: tuple[int, int]) -> tuple[int, int, int, int]:
    """``cell`` in picture pixels, as x, y, width and height."""
    x, y = cell
    return x * CELL_SIDE, y * CELL_SIDE, CELL_SIDE, CELL_SIDE


def used_screens(snapshot: LevelSnapshot) -> tuple[int, ...]:
    """The screens the level has a page for, as row × 16 + column."""
    return tuple(
        screen for screen, byte in enumerate(snapshot.screens) if byte & PAGE_MASK
    )


def placed_words(snapshot: LevelSnapshot) -> frozenset[int]:
    """Every cell word the level places: each word of its used screens'
    pages."""
    pages = {snapshot.screens[screen] & PAGE_MASK for screen in used_screens(snapshot)}
    words: set[int] = set()
    for page in pages:
        words.update(PAGE_WORDS.unpack_from(snapshot.tilemap, page * _PAGE))
    return frozenset(words)


def cell_row(snapshot: LevelSnapshot, y: int) -> bytes:
    """One row of the level's cells, two bytes each, through the screen
    table."""
    screens, tilemap = snapshot.screens, snapshot.tilemap
    return b"".join(
        tilemap[at : at + _PAGE_ROW]
        for at in (
            page_offset(screens, x, y) for x in range(0, CELLS_WIDE, SCREEN_CELLS)
        )
    )


class Layer1:
    """One snapshot's Layer 1. Each cell word is decoded once, on first use."""

    def __init__(self, snapshot: LevelSnapshot) -> None:
        self._snapshot = snapshot
        self._tiles = layer_1_tiles(snapshot)
        #: Each cell word's rows of pixels, ``None`` for one that draws
        #: nothing.
        self._cells: dict[int, tuple[bytes, ...] | None] = {}

    def render(self) -> Raster:
        """The whole level, 4096 by 2048 pixels. Color 0 is transparent.
        Only the cells that draw something are written: most of a level's
        grid is screens it does not use, which the blank raster already
        is."""
        raster = Raster.blank(WIDTH, HEIGHT)
        unpack = struct.Struct(f"<{CELLS_WIDE}H").unpack
        cells = self._cells
        for row in range(CELLS_TALL):
            words = unpack(cell_row(self._snapshot, row))
            lay_cells(
                raster,
                row * CELL_SIDE,
                [cells[word] if word in cells else self._cell(word) for word in words],
            )
        return raster

    def draws(self, cell: int) -> bool:
        """Whether the cell at ``cell``, a
        :func:`~shiny_egg.level_snapshot.cell_index` number, draws any opaque
        pixel."""
        word = cell_word(self._snapshot, cell)
        cells = self._cells
        return (cells[word] if word in cells else self._cell(word)) is not None

    def _cell(self, word: int) -> tuple[bytes, ...] | None:
        """A cell word's sixteen rows of pixels; ``None`` where every pixel
        is transparent."""
        rows = cell_rows(self._tiles, map16_words(self._snapshot, word))
        drawn = rows if any(row.count(0) != len(row) for row in rows) else None
        self._cells[word] = drawn
        return drawn


def cell_rows(tiles: Tiles, words: Sequence[int]) -> tuple[bytes, ...]:
    """A Map16 tile's sixteen rows of pixels from its four tilemap words,
    upper left, upper right, lower left, lower right, drawn by ``tiles``."""
    upper_left, upper_right, lower_left, lower_right = map(tiles.tile, words)
    return tuple(
        left + right
        for pair in ((upper_left, upper_right), (lower_left, lower_right))
        for left, right in zip(*pair, strict=True)
    )


def layer_1_tiles(snapshot: LevelSnapshot) -> Tiles:
    """Layer 1's characters and colors: 4bpp at :data:`CHARACTER_BASE`, its
    palettes from CGRAM's first."""
    return Tiles(snapshot.vram, snapshot.cgram, CHARACTER_BASE, 4)


def cell_word(snapshot: LevelSnapshot, cell: int) -> int:
    """The word the level holds at ``cell``, a
    :func:`~shiny_egg.level_snapshot.cell_index` number, through the screen
    table."""
    at = page_offset(snapshot.screens, *cell_of(cell))
    return int.from_bytes(snapshot.tilemap[at : at + 2], "little")


def map16_words(snapshot: LevelSnapshot, word: int) -> tuple[int, int, int, int]:
    """A cell word's four tilemap words through the snapshot's Map16 tables:
    upper left, upper right, lower left, lower right."""
    page, tile = word >> 8, word & 0xFF
    if page * 2 + 2 > len(snapshot.map16_offsets):
        raise ValueError(f"cell word ${word:04X} names a Map16 page the table lacks")
    (offset,) = struct.unpack_from("<H", snapshot.map16_offsets, page * 2)
    at = offset + tile * 8
    if at + 8 > len(snapshot.map16_tiles):
        raise ValueError(f"cell word ${word:04X} is past the end of the Map16 tiles")
    return struct.unpack_from("<4H", snapshot.map16_tiles, at)
