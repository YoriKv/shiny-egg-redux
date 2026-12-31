"""What a level load comes back as: the machine's own picture of the level.

The emulator worker (:mod:`shiny_egg.emu`) fills one; the renderer
(:mod:`shiny_egg.level`) draws it. It holds bytes and nothing that needs a
core, so the editor's process can name it without the native library.
``docs/yi/level-canvas.md`` says what each part is.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

#: A level's grid, in screens, and a screen's, in cells.
SCREENS_WIDE = 16
SCREENS_TALL = 8
SCREEN_CELLS = 16
#: The level in cells.
CELLS_WIDE = SCREENS_WIDE * SCREEN_CELLS
CELLS_TALL = SCREENS_TALL * SCREEN_CELLS


def cell_index(x: int, y: int) -> int:
    """A cell of the level as one number, as :attr:`LevelSnapshot.footprints`
    holds them: ``x`` 0-255 across, ``y`` 0-127 down."""
    return y * CELLS_WIDE + x


def cell_of(index: int) -> tuple[int, int]:
    """A :func:`cell_index` number as x and y."""
    return index % CELLS_WIDE, index // CELLS_WIDE


def drawn_row(y: int) -> int:
    """The row a record naming row ``y`` is drawn and picked on: its own,
    held on the level's last row when it names one past it (a record off
    the grid)."""
    return min(y, CELLS_TALL - 1)


def shifted(
    cells: Iterable[tuple[int, int]], by: tuple[int, int]
) -> set[tuple[int, int]]:
    """``cells`` moved ``by`` cells, those it takes off the level dropped."""
    dx, dy = by
    return {
        (x + dx, y + dy)
        for x, y in cells
        if 0 <= x + dx < CELLS_WIDE and 0 <= y + dy < CELLS_TALL
    }


def screen_of(x: int, y: int) -> int:
    """The screen cell ``x``, ``y`` is on, as row × 16 + column."""
    return y // SCREEN_CELLS * SCREENS_WIDE + x // SCREEN_CELLS


def screen_cell(screen: int) -> tuple[int, int]:
    """The top-left cell of ``screen``."""
    return screen % SCREENS_WIDE * SCREEN_CELLS, screen // SCREENS_WIDE * SCREEN_CELLS


@dataclass(frozen=True)
class LevelTables:
    """The ROM-wide tables a level's files are read into a document by
    (:meth:`shiny_egg.edit.Level.read`), as :class:`LevelSnapshot` has
    them: a level the worker does not draw is answered with these alone."""

    object_properties: bytes
    header_bits: bytes
    sprite_files: bytes
    spriteset_files: bytes


@dataclass(frozen=True)
class LevelSnapshot:
    #: The level-data ID that was loaded.
    level: int
    #: ``!RAM_YI_Level_LevelDataBuffer``: 64 pages of 256 two-byte cells.
    tilemap: bytes
    #: ``!EXRAM_YI_Level_ScreenIDTable``: a byte per screen, its page in bits 0-5.
    screens: bytes
    vram: bytes
    cgram: bytes
    #: ``DATA_4C32A4``: the offset of each Map16 page in :attr:`map16_tiles`.
    map16_offsets: bytes
    #: ``DATA_4C33F2``: four tilemap words per Map16 tile.
    map16_tiles: bytes
    #: ``DATA_object_property_table``: the record length of each standard object.
    object_properties: bytes
    #: ``DATA_header_bit_length``: the bits of each field of a level's header,
    #: in the order they are packed.
    header_bits: bytes
    #: ``DATA_sprite_gfx_file_table``: a word per sprite ID, the graphics
    #: file it draws from in its low byte, ``$00`` for the common page.
    sprite_files: bytes
    #: ``DATA_spriteset_files``: the six graphics files of each spriteset.
    spriteset_files: bytes
    #: ``DATA_bg_type_table``: three bytes of collision a Map16 page
    #: (``docs/yi/superfx.md`` §3.3.2).
    bg_types: bytes
    #: ``DATA_slope_panels_table``: 128 bytes a slope, the surface of each of
    #: its cell's columns.
    slope_panels: bytes
    #: ``DATA_0AEBBC``: a pipe mouth's entry bits, a byte per tile of page
    #: ``$7D``.
    pipe_entries: bytes
    #: ``DATA_04FB6E`` to ``DATA_04FC6E``: the BG2 X, BG2 Y, BG3 X and BG3 Y
    #: scroll rates of each BG scroll setting (:func:`shiny_egg.parallax.rates`).
    scroll_rates: bytes
    #: The PPU's registers for the level's picture, as the frame's last
    #: line left them, in :class:`shiny_egg.ppu.Registers`' block.
    registers: bytes
    #: The fixed color HDMA channels 1 and 2 write to COLDATA, a line at a
    #: time: ``!RAM_YI_Level_BGGradientBlueTable``, a byte a line, then
    #: ``!RAM_YI_Level_BGGradientGreenRedTable``, two. Empty when the level
    #: does not arm those channels: its backdrop is flat.
    gradient: bytes
    #: Whether BG3's tilemap in :attr:`vram` is one the level's load put
    #: there. Where it is not, it is the previous scene's
    #: (``docs/yi/bg23-rendering.md`` §1).
    bg3_tilemap_loaded: bool
    #: The cells each record of the object stream stamped, in stream order, as
    #: :func:`cell_index` numbers. A record that stamped nothing has an empty
    #: tuple. Only the records before the one the loader stopped at, when
    #: :attr:`off_grid` or :attr:`pages_spent` is set.
    footprints: tuple[tuple[int, ...], ...]
    #: The cell the level was entered at, as an exit record names it:
    #: column and row, in cells. The camera starts there.
    entrance: tuple[int, int]
    #: The index of the record that ran off the grid, or ``None``. The loader
    #: stops there, so the picture is of the records before it.
    off_grid: int | None = None
    #: The index of the record the loader stopped at because the level had
    #: used up its screen pages, or ``None``: where the pages ran out, not
    #: what spent them. At most one of this and :attr:`off_grid` is set
    #: (``yi_tools.emu.objects.PagesSpent``).
    pages_spent: int | None = None
    #: What a Graphic/Palette Changer puts in effect, of what the load asked
    #: for: the characters a Layer 1 slot takes of each LZ2 file, by number.
    layer1_files: dict[int, bytes] = field(default_factory=dict)
    #: :attr:`cgram` with the colors of another BG1 palette, by its index.
    palette_cgrams: dict[int, bytes] = field(default_factory=dict)
    #: :attr:`vram` as the level's tile animation leaves it with the header's
    #: BG1 Tileset another, by its index: those that change the animation.
    tileset_vrams: dict[int, bytes] = field(default_factory=dict)

    @property
    def tables(self) -> LevelTables:
        return LevelTables(
            self.object_properties,
            self.header_bits,
            self.sprite_files,
            self.spriteset_files,
        )
