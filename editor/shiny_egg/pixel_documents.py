"""What the editor window's Pixels mode edits: a graphics file's picture,
an area of a layer drawn from the files, or the world map's level pictures.
Everything the window does differently for the three is here, behind
:class:`PixelDocument`.

- :class:`FileDocument` is one file's picture, a
  :class:`~shiny_egg.pixel_edit.Surface`, drawn under the one palette row the
  window's picker chooses, and saved as that file.
- :class:`AreaDocument` is an area of a layer -- a rectangle of a level's
  Layer 1, a level's Layer 2 or 3 whole, or a tilemap session's layer
  (:class:`~shiny_egg.layer_area.LayerArea`) -- a
  :class:`~shiny_egg.pixel_edit.TiledSurface` whose tiles are the files'
  characters, drawn under the layer's eight palettes: rows of sixteen, or a
  2bpp layer's groups of four. A Save writes each file a changed character
  is from. A tilemap session's document carries its earlier readings
  (:meth:`AreaDocument.read_again`), whose tiles the surface still holds.
- :class:`IconsDocument` is the world map's level pictures, every world's on
  one sheet (:mod:`shiny_egg.level_icons`), a
  :class:`~shiny_egg.pixel_edit.TiledSurface` whose tiles are blocks of the
  SuperFX bitmaps, drawn under the shown world's map screen's background
  rows. A Save writes each file a changed block is in.

A document reads its **base** -- the surface as a :class:`~shiny_egg.workspace.Reads`
has it -- and compares surfaces by equality, so "unsaved" and "changed
underneath" are one rule for all three. Qt-free; ``docs/editor/pixel-editor.md``
is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from shiny_egg import graphics, level_icons, palette_map, palettes
from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.graphics_pictures import palette_for
from shiny_egg.graphics_png import Color
from shiny_egg.graphics_rows import PaletteRow, cell_text, group_name, row_name
from shiny_egg.layer_area import (
    LayerArea,
    TileKey,
    changed_characters,
    painted_pictures,
    surface_of,
)
from shiny_egg.level import CELL_SIDE
from shiny_egg.level_colors import LevelCurrent
from shiny_egg.level_icons import LevelIcons
from shiny_egg.palettes import BACKGROUND_ROWS
from shiny_egg.pixel_edit import (
    ROW_COLORS,
    TILE_SIDE,
    PixelSurface,
    Surface,
    TiledSurface,
)
from shiny_egg.pixel_tools import Rect
from shiny_egg.workspace import Reads, Workspace


class PixelDocument(Protocol):
    """One thing the Pixel Editor edits."""

    #: How the title, the questions and the messages name it.
    @property
    def name(self) -> str: ...

    #: The file it is, for a file's picture; ``None`` for an area.
    @property
    def file(self) -> GraphicsFile | None: ...

    #: The cell a double-click with Select takes and the grid draws.
    @property
    def cell(self) -> tuple[int, int]: ...

    #: How many color indices a pixel holds.
    @property
    def colors(self) -> int: ...

    #: Whether the window offers a palette picker: a file's picture is drawn
    #: under the one row chosen; an area under its level's own rows.
    @property
    def picks_row(self) -> bool: ...

    #: Whether color index 0 is a color the game draws, so a pasted picture
    #: may match it: where a file it draws has
    #: :attr:`~shiny_egg.graphics_catalog.GraphicsFile.color_0_drawn`.
    @property
    def color_0_drawn(self) -> bool: ...

    def rows(
        self,
        current: LevelCurrent | None,
        blob: bytes,
        picked: Callable[[GraphicsFile], PaletteRow],
    ) -> list[PaletteRow]:
        """The rows it is drawn under, ``current`` the current level, ``blob``
        the palette blob as the workspace reads it (empty where it cannot be
        read) and ``picked`` the row the picker has chosen for a file."""
        ...

    def read(self, reads: Reads) -> PixelSurface:
        """The surface as ``reads`` has it; :class:`~shiny_egg.graphics.GraphicsError`
        for a file that cannot be read."""
        ...

    def paths(self) -> tuple[Path, ...]:
        """The overlay paths whose pending changes it is read from."""
        ...

    def saving(self, surface: PixelSurface, base: PixelSurface) -> tuple[Path, ...]:
        """The overlay paths a Save of ``surface`` over ``base`` writes."""
        ...

    def stage(
        self,
        workspace: Workspace,
        surface: PixelSurface,
        base: PixelSurface,
        rows: Sequence[PaletteRow],
    ) -> None:
        """Stage ``surface``, saved over ``base``, drawn under ``rows``."""
        ...

    def image(
        self, surface: PixelSurface, rows: Sequence[PaletteRow]
    ) -> tuple[bytes, list[Color]]:
        """``surface`` as one byte a pixel over a color table, drawn under
        ``rows``."""
        ...

    def picture(
        self, surface: PixelSurface, rect: Rect, rows: Sequence[PaletteRow]
    ) -> tuple[bytes, list[Color]]:
        """The rectangle ``rect`` of ``surface`` as :meth:`image` draws it,
        over its color table: what a copy shows any other program."""
        ...

    def row_at(self, surface: PixelSurface, x: int, y: int) -> int:
        """Which of the rows drawn pixel ``(x, y)`` is drawn in."""
        ...

    def locked(self, surface: PixelSurface) -> tuple[Rect, ...]:
        """The cells that take no paint."""
        ...

    def describe(
        self, surface: PixelSurface, x: int, y: int, rows: Sequence[PaletteRow]
    ) -> str:
        """The line under the picture for the pixel ``(x, y)``, its color as
        drawn under ``rows``."""
        ...


def cut(colors: Sequence[Color], count: int) -> tuple[Color, ...]:
    """``colors`` cut or padded with black to ``count``."""
    entries = [tuple(color) for color in colors][:count]
    return tuple(entries + [(0, 0, 0)] * (count - len(entries)))


def drawn_hex(row: PaletteRow, count: int, index: int) -> str:
    """Color ``index`` of ``row`` as ``#rrggbb``, the row :func:`cut` to
    ``count`` as a picture is drawn under it."""
    return palettes.hex_channels(*cut(row.colors, count)[index])


@dataclass(frozen=True)
class FileDocument:
    """A graphics file's picture."""

    file: GraphicsFile
    picks_row = True

    @property
    def name(self) -> str:
        return self.file.name

    @property
    def cell(self) -> tuple[int, int]:
        return self.file.layout.cell

    @property
    def colors(self) -> int:
        return self.file.colors

    @property
    def color_0_drawn(self) -> bool:
        return self.file.color_0_drawn

    def rows(
        self,
        current: LevelCurrent | None,
        blob: bytes,
        picked: Callable[[GraphicsFile], PaletteRow],
    ) -> list[PaletteRow]:
        return [picked(self.file)]

    def read(self, reads: Reads) -> Surface:
        width, height = self.file.shape
        return Surface(
            width, height, self.file.colors, graphics.picture(reads, self.file)
        )

    def paths(self) -> tuple[Path, ...]:
        return self.file.picture_relative, self.file.relative

    def saving(self, surface: Surface, base: Surface) -> tuple[Path, ...]:
        return self.paths()

    def stage(
        self,
        workspace: Workspace,
        surface: Surface,
        base: Surface,
        rows: Sequence[PaletteRow],
    ) -> None:
        (row,) = rows
        graphics.stage_picture(workspace, self.file, surface.pixels, row.colors)

    def image(
        self, surface: Surface, rows: Sequence[PaletteRow]
    ) -> tuple[bytes, list[Color]]:
        (row,) = rows
        return surface.pixels, palette_for(self.file, row.colors)

    def picture(
        self, surface: Surface, rect: Rect, rows: Sequence[PaletteRow]
    ) -> tuple[bytes, list[Color]]:
        (row,) = rows
        return surface.region(*rect).pixels, list(cut(row.colors, self.colors))

    def row_at(self, surface: Surface, x: int, y: int) -> int:
        return 0

    def locked(self, surface: Surface) -> tuple[Rect, ...]:
        return ()

    def describe(
        self, surface: Surface, x: int, y: int, rows: Sequence[PaletteRow]
    ) -> str:
        (row,) = rows
        file = self.file
        cell_width, cell_height = file.layout.cell
        columns = -(-file.shape[0] // cell_width)
        index = y // cell_height * columns + x // cell_width
        color = surface.get(x, y)
        return (
            f"{file.name}: {cell_text(file, index, False)}, pixel ({x}, {y}): "
            f"color {color} {drawn_hex(row, self.colors, color)}"
        )


class _TiledDocument:
    """What a document over a :class:`~shiny_egg.pixel_edit.TiledSurface`
    does alike: drawn as ``row * colors + index`` over its rows, each cell
    in its own row, a cell with no tile taking no paint."""

    colors: int

    def image(
        self, surface: TiledSurface, rows: Sequence[PaletteRow]
    ) -> tuple[bytes, list[Color]]:
        return surface.paletted(), self._table(rows)

    def picture(
        self, surface: TiledSurface, rect: Rect, rows: Sequence[PaletteRow]
    ) -> tuple[bytes, list[Color]]:
        return surface.paletted_region(*rect), self._table(rows)

    def _table(self, rows: Sequence[PaletteRow]) -> list[Color]:
        """Every row's colors in order, as many a row as a pixel holds."""
        return [c for row in rows for c in cut(row.colors, self.colors)]

    def row_at(self, surface: TiledSurface, x: int, y: int) -> int:
        return surface.cell_at(x, y).row

    def locked(self, surface: TiledSurface) -> tuple[Rect, ...]:
        columns = surface.columns
        return tuple(
            Rect(
                n % columns * TILE_SIDE, n // columns * TILE_SIDE, TILE_SIDE, TILE_SIDE
            )
            for n, cell in enumerate(surface.cells)
            if cell.tile is None
        )


def blob_words(
    cgram: bytes, offsets: Sequence[int | None] | None, blob: bytes
) -> list[int]:
    """Each color of ``cgram`` as the blob holds it at its offset, so a
    color edit follows; ``cgram``'s own where it has none, or ``blob`` is
    empty."""
    offsets = offsets or (None,) * (len(cgram) // 2)
    return [
        int.from_bytes(cgram[at * 2 : at * 2 + 2], "little")
        if offset is None or not blob
        else palette_map.word(blob, offset)
        for at, offset in enumerate(offsets)
    ]


def layer_rows(
    words: Sequence[int],
    offsets: Sequence[int | None] | None,
    size: int,
    first: int,
    heading: str,
) -> list[PaletteRow]:
    """A layer's eight palettes of ``size`` colors from palette ``first``:
    rows of sixteen, or a 2bpp layer's groups of four, each color with its
    blob offset."""
    offsets = offsets or (None,) * len(words)
    named = row_name if size == ROW_COLORS else group_name
    return [
        PaletteRow(
            named(palette),
            heading,
            tuple(
                palettes.rgb(word)
                for word in words[palette * size : (palette + 1) * size]
            ),
            tuple(offsets[palette * size : (palette + 1) * size]),
        )
        for palette in range(first, first + BACKGROUND_ROWS)
    ]


@dataclass(frozen=True)
class AreaDocument(_TiledDocument):
    """An area of a level's layer, its tiles the graphics files'
    characters. ``heading`` names the level, as the current level's colors
    are listed under. ``earlier`` are a tilemap session's readings before
    ``picked``, newest first: the surface's store holds their tiles too, so
    they are read, compared and saved with the area's."""

    picked: LayerArea
    heading: str
    earlier: tuple[LayerArea, ...] = ()
    file = None
    picks_row = False
    cell = (TILE_SIDE, TILE_SIDE)

    @property
    def name(self) -> str:
        return f"{self.heading}, {self.picked.label}"

    @property
    def colors(self) -> int:
        return self.picked.colors

    @property
    def color_0_drawn(self) -> bool:
        return any(file.color_0_drawn for file in self.files)

    @property
    def keys(self) -> frozenset[TileKey]:
        """Every tile the surface holds: the area's and its earlier
        readings'."""
        return self.picked.keys.union(*(area.keys for area in self.earlier))

    @property
    def files(self) -> tuple[GraphicsFile, ...]:
        """The files its tiles are from, by name."""
        return tuple(sorted({file for file, _ in self.keys}, key=lambda f: f.name))

    def read_again(self, picked: LayerArea, heading: str) -> AreaDocument:
        """The tilemap session's layer read again as ``picked``, under
        ``heading``: this document's readings kept as earlier ones, but
        those whose tiles ``picked`` draws every one of."""
        kept = tuple(
            area
            for area in (self.picked, *self.earlier)
            if not area.keys <= picked.keys
        )
        return AreaDocument(picked, heading, kept)

    def read(self, reads: Reads) -> TiledSurface:
        return surface_of(
            self.picked, lambda file: graphics.picture(reads, file), self.keys
        )

    def paths(self) -> tuple[Path, ...]:
        return _paths(self.files)

    def saving(self, surface: TiledSurface, base: TiledSurface) -> tuple[Path, ...]:
        return _paths(changed_characters(surface, base))

    def stage(
        self,
        workspace: Workspace,
        surface: TiledSurface,
        base: TiledSurface,
        rows: Sequence[PaletteRow],
    ) -> None:
        """Each file a character changed in, staged as its whole picture as
        the workspace reads it with those characters replaced
        (:func:`~shiny_egg.layer_area.painted_pictures`), under the row the
        area draws it with the most, as many colors as the layer's; a file
        only an earlier reading draws, under that reading's row as its
        CGRAM held it."""
        painted = painted_pictures(
            surface, base, lambda file: graphics.picture(workspace, file)
        )
        for file, pixels in painted.items():
            graphics.stage_picture(workspace, file, pixels, self._colors_of(file, rows))

    def _colors_of(self, file: GraphicsFile, rows: Sequence[PaletteRow]) -> tuple:
        if file in self.picked.files:
            return rows[self.picked.row_for(file)].colors
        area = next(area for area in self.earlier if file in area.files)
        drawn = layer_rows(
            blob_words(area.cgram, area.offsets, b""),
            area.offsets,
            area.colors,
            area.first,
            self.heading,
        )
        return drawn[area.row_for(file)].colors

    def rows(
        self,
        current: LevelCurrent | None,
        blob: bytes,
        picked: Callable[[GraphicsFile], PaletteRow],
    ) -> list[PaletteRow]:
        """The layer's eight palettes -- background rows of sixteen, or a
        2bpp layer's groups of four. A level's: the current level's colors,
        each with its blob offset, while it is that level and its colors
        are captured. Otherwise each color is the blob's at its offset, so
        a color edit follows, and the CGRAM the area was read with where it
        has none. No row is picked."""
        area = self.picked
        if (
            area.level is not None
            and current is not None
            and current.level == area.level
            and current.words is not None
        ):
            words, offsets = current.words, current.offsets
        else:
            words = blob_words(area.cgram, area.offsets, blob)
            offsets = area.offsets
        return layer_rows(words, offsets, area.colors, area.first, self.heading)

    def describe(
        self, surface: TiledSurface, x: int, y: int, rows: Sequence[PaletteRow]
    ) -> str:
        area = self.picked.area
        cell = surface.cell_at(x, y)
        if area is None:
            at = f"pixel ({x}, {y})"
        else:
            at = (
                f"cell (${area.x + x // CELL_SIDE:02X}, ${area.y + y // CELL_SIDE:02X})"
            )
        kind = "row" if self.picked.colors == ROW_COLORS else "palette"
        color = surface.get(x, y)
        shown = drawn_hex(rows[cell.row], self.colors, color)
        where = f"{at}, {kind} {cell.row}, color {color} {shown}"
        if cell.tile is None:
            return f"{where}: in no graphics file, so it cannot be painted"
        file, index = cell.tile
        return f"{where}: {file.name}, {cell_text(file, index, False)}"


@dataclass(frozen=True)
class IconsDocument(_TiledDocument):
    """The world map's level pictures, every world's on one sheet
    (:class:`~shiny_egg.level_icons.LevelIcons`), drawn under the shown
    world's map screen's eight background rows. A Save writes each file a
    changed block is in."""

    icons: LevelIcons
    file = None
    picks_row = False
    cell = (level_icons.SIDE, level_icons.SIDE)
    colors = ROW_COLORS
    color_0_drawn = False

    @property
    def name(self) -> str:
        look = ", uncleared" if self.icons.uncleared else ""
        return f"World map level icons{look}"

    def read(self, reads: Reads) -> TiledSurface:
        return level_icons.surface_of(
            self.icons, lambda file: graphics.picture(reads, file)
        )

    def paths(self) -> tuple[Path, ...]:
        return _paths(self.icons.files)

    def saving(self, surface: TiledSurface, base: TiledSurface) -> tuple[Path, ...]:
        return _paths(level_icons.changed_blocks(surface, base))

    def stage(
        self,
        workspace: Workspace,
        surface: TiledSurface,
        base: TiledSurface,
        rows: Sequence[PaletteRow],
    ) -> None:
        """Each file a block changed in, staged as its whole picture as the
        workspace reads it with those blocks replaced, under the row the
        sheet draws it in the most: the other nibble's picture and every
        byte outside the blocks stay."""
        for file, blocks in level_icons.changed_blocks(surface, base).items():
            pixels = level_icons.with_blocks(
                graphics.picture(workspace, file), file.shape[0], blocks
            )
            row = rows[self.icons.row_for(file)]
            graphics.stage_picture(workspace, file, pixels, row.colors)

    def rows(
        self,
        current: LevelCurrent | None,
        blob: bytes,
        picked: Callable[[GraphicsFile], PaletteRow],
    ) -> list[PaletteRow]:
        """The map screen's eight background rows, each color the blob's at
        its offset, so a color edit follows. No row is picked."""
        icons = self.icons
        words = blob_words(icons.cgram, icons.offsets, blob)
        return layer_rows(words, icons.offsets, ROW_COLORS, 0, icons.heading)

    def describe(
        self, surface: TiledSurface, x: int, y: int, rows: Sequence[PaletteRow]
    ) -> str:
        picture = self.icons.picture_at(x, y)
        px, py = x % level_icons.SIDE, y % level_icons.SIDE
        cell = surface.cell_at(x, y)
        color = surface.get(x, y)
        where = (
            f"{picture.name}, pixel ({px}, {py}), row {cell.row}, "
            f"color {color} {drawn_hex(rows[cell.row], self.colors, color)}"
        )
        if picture.file is None:
            return f"{where}: {picture.unresolved}, so it cannot be painted"
        nibble = "high" if picture.high else "low"
        half = picture.file.shape[1] // 2 if picture.high else 0
        return (
            f"{where}: {picture.file.name}, {nibble} nibble, pixel "
            f"({picture.x + px}, {picture.y - half + py})"
        )


def _paths(files: Iterable[GraphicsFile]) -> tuple[Path, ...]:
    """The picture and the raw form of each of ``files``."""
    return tuple(
        path for file in files for path in (file.picture_relative, file.relative)
    )
