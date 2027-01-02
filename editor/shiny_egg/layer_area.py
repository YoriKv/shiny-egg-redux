"""A layer as the graphics files' characters it draws, for the editor
window's Pixels mode to paint and write back: a picked rectangle of a
level's Layer 1, the whole tilemap of a level's Layer 2 or 3, or a tilemap
session's layer.

Three readers of one :class:`LayerArea`. :func:`read_area` takes an
:class:`Area`, a rectangle of Layer 1's 16 by 16 cells held within the
level, each cell's word (:func:`shiny_egg.level.cell_word`) through the
Map16 tables (:func:`shiny_egg.level.map16_words`, upper left, upper right,
lower left, lower right, as :class:`shiny_egg.level.Layer1` lays them) to
four tilemap words. :func:`read_layer` takes a level's Layer 2 or 3, and
:func:`read_tilemap` any :class:`~shiny_egg.background.Layer`, as
:meth:`~shiny_egg.background.Layer.characters` lays its words out to be
drawn. From there one route: each word gives a cell its flips, its palette
and its character, at the layer's depth. A character's file is the one
:func:`shiny_egg.graphics_source.character_file` finds over the load's
:class:`~shiny_egg.graphics_source.VramFiles`, the route From Selected
Object takes; a character with no file, or at an offset not on a character
of it, keeps the pixels the VRAM holds and takes no paint. The cells are the
layer as it stood when it was read; the tiles, ``(file, index)``, are read
from the files (:func:`surface_of`), and a write goes back to them by that
key (:func:`changed_characters`, :func:`with_characters`,
:func:`painted_pictures`). No tilemap word is ever written. A tilemap
session reads its layer again as the words or the layer on view change: the
surface is laid out anew over the new cells, its store extended by the
tiles it did not hold (:func:`new_tiles`), so a tile painted keeps its paint
wherever it is drawn next, or nowhere.

A Mode 7 map (:class:`~shiny_egg.mode7.Mode7Layer`) is read the same way
with its own cells: each a character of the high lane, never flipped, its
file the Mode 7 file :class:`~shiny_egg.graphics_source.VramFiles` says
unpacked it there, its index that file's character and its row the one the
unpack ORs into it (:attr:`~shiny_egg.graphics_catalog.GraphicsFile.rows`,
0 for most): sixteen colors a row over the scene's CGRAM, so a pixel of
color ``index`` draws CGRAM ``row * 16 + index``.

Qt-free; ``docs/editor/pixel-editor.md`` "A layer area" is the design.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cache

from shiny_egg.background import Layer, shown_layers
from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.graphics_layouts import (
    COLUMNS,
    MODE7_PIXELS,
    PLANAR_2BPP,
    PLANAR_4BPP,
    mode7_lane,
)
from shiny_egg.graphics_source import VramFiles, character_file
from shiny_egg.level import cell_word, layer_1_tiles, map16_words
from shiny_egg.level_snapshot import CELLS_TALL, CELLS_WIDE, LevelSnapshot, cell_index
from shiny_egg.mode7 import Mode7Layer
from shiny_egg.pixel_edit import TILE_SIDE, Cell, TiledSurface
from shiny_egg.ppu import Registers
from shiny_egg.tiles import H_FLIP, V_FLIP, Tiles, palette_row

#: A tile of an area: the file a character is from, and its index there.
type TileKey = tuple[GraphicsFile, int]

#: The characters of a Layer 1 cell across and down.
PER_CELL = 2
#: A character's layout, by its bytes.
LAYOUTS = {layout.tile_bytes: layout for layout in (PLANAR_2BPP, PLANAR_4BPP)}


@dataclass(frozen=True)
class Area:
    """A rectangle of Layer 1's cells: its top-left cell and its size."""

    x: int
    y: int
    width: int
    height: int

    @classmethod
    def spanning(cls, a: tuple[int, int], b: tuple[int, int]) -> Area:
        """The cells with ``a`` and ``b`` at opposite corners, each held
        within the level."""
        (ax, ay), (bx, by) = (_held(*a), _held(*b))
        return cls(min(ax, bx), min(ay, by), abs(ax - bx) + 1, abs(ay - by) + 1)

    @property
    def columns(self) -> int:
        """Its characters across."""
        return self.width * PER_CELL

    @property
    def rows(self) -> int:
        """Its characters down."""
        return self.height * PER_CELL

    def describe(self) -> str:
        if (self.width, self.height) == (1, 1):
            return f"cell (${self.x:02X}, ${self.y:02X})"
        return f"{self.width}x{self.height} cells from (${self.x:02X}, ${self.y:02X})"


def _held(x: int, y: int) -> tuple[int, int]:
    return max(0, min(x, CELLS_WIDE - 1)), max(0, min(y, CELLS_TALL - 1))


def files_of(keys: Iterable[TileKey]) -> tuple[GraphicsFile, ...]:
    """The files ``keys``' tiles are from, by name."""
    return tuple(sorted({file for file, _ in keys}, key=lambda f: f.name))


@dataclass(frozen=True)
class LayerArea:
    """A layer as a reader read it: how it is named (``label``), its
    ``columns`` characters across, those characters as
    :class:`~shiny_egg.pixel_edit.Cell`\\ s row by row, each tile a
    :data:`TileKey` or none and each row one of the layer's eight palettes,
    the CGRAM it was drawn with, its bits a pixel, and the palette its
    palette 0 is, counted in palettes of its size from CGRAM's first color.

    Its colors' sources: ``level``, the level whose colors it is drawn
    in while it is the current level; else ``offsets``, each CGRAM
    color's blob offset, ``None`` for one with no source, or none at all.
    ``area`` is Layer 1's pick, where its cells are in the level."""

    label: str
    columns: int
    cells: tuple[Cell, ...]
    cgram: bytes
    depth: int = 4
    first: int = 0
    level: int | None = None
    offsets: tuple[int | None, ...] | None = None
    area: Area | None = None

    @property
    def rows(self) -> int:
        """Its characters down."""
        return len(self.cells) // self.columns

    @property
    def colors(self) -> int:
        """The colors a palette of the layer holds."""
        return 1 << self.depth

    @property
    def keys(self) -> frozenset[TileKey]:
        """Every tile the area draws."""
        return frozenset(cell.tile for cell in self.cells if cell.tile is not None)

    @property
    def files(self) -> tuple[GraphicsFile, ...]:
        """The files its tiles are from, by name."""
        return files_of(self.keys)

    def row_for(self, file: GraphicsFile) -> int:
        """The palette row the area draws ``file`` with the most, counted a
        cell at a time, the lower on a tie."""
        rows = Counter(
            cell.row
            for cell in self.cells
            if cell.tile is not None and cell.tile[0] == file
        )
        return min(rows, key=lambda row: (-rows[row], row))


def read_area(
    snapshot: LevelSnapshot,
    area: Area,
    vram: VramFiles,
    file_bytes: Callable[[GraphicsFile], bytes],
) -> LayerArea:
    """``area`` of Layer 1 of the level ``snapshot`` is a picture of, its
    characters' files found in ``vram`` and checked against ``file_bytes``,
    each file's bytes as the level was loaded with it."""
    words: list[list[int]] = [[] for _ in range(area.rows)]
    for y in range(area.y, area.y + area.height):
        for x in range(area.x, area.x + area.width):
            entries = map16_words(snapshot, cell_word(snapshot, cell_index(x, y)))
            for n, entry in enumerate(entries):
                words[(y - area.y) * PER_CELL + n // PER_CELL].append(entry)
    return LayerArea(
        f"Layer 1, {area.describe()}",
        area.columns,
        _cells(layer_1_tiles(snapshot), words, vram, file_bytes),
        snapshot.cgram,
        level=snapshot.level,
        area=area,
    )


def tilemap_layers(snapshot: LevelSnapshot) -> tuple[int, ...]:
    """Layers 2 and 3 where the level ``snapshot`` is a picture of shows
    them with a tilemap (:func:`shiny_egg.background.shown_layers`)."""
    registers = Registers.decode(snapshot.registers)
    return tuple(layer for layer, _ in shown_layers(snapshot, registers))


def read_layer(
    snapshot: LevelSnapshot,
    layer: int,
    vram: VramFiles,
    file_bytes: Callable[[GraphicsFile], bytes],
) -> LayerArea:
    """The whole of Layer 2 or 3 of the level ``snapshot`` is a picture of,
    as :func:`read_tilemap` reads a layer. A layer the level does not show
    with a tilemap (:func:`shiny_egg.background.shown_layers`) raises."""
    registers = Registers.decode(snapshot.registers)
    depths = dict(shown_layers(snapshot, registers))
    if layer not in depths:
        raise ValueError(f"level ${snapshot.level:02X} shows no Layer {layer} tilemap")
    plane = Layer.of(snapshot, registers, layer, depths[layer])
    read = read_tilemap(
        plane, depths[layer], f"Layer {layer}", vram, file_bytes, snapshot.cgram
    )
    return replace(read, level=snapshot.level)


def read_tilemap(
    plane: Layer | Mode7Layer,
    depth: int,
    label: str,
    vram: VramFiles,
    file_bytes: Callable[[GraphicsFile], bytes],
    cgram: bytes,
    offsets: Sequence[int | None] | None = None,
) -> LayerArea:
    """The whole of ``plane``, ``depth`` bits a pixel, as it is drawn
    (:meth:`~shiny_egg.background.Layer.characters`), its characters' files
    found in ``vram`` and checked against ``file_bytes``; named ``label``,
    drawn under ``cgram``, each of whose colors' blob offset is
    ``offsets``. A Mode 7 map is read by its own cells
    (:func:`_mode7_cells`), sixteen colors a row from CGRAM's first."""
    offsets = None if offsets is None else tuple(offsets)
    if isinstance(plane, Mode7Layer):
        values = plane.characters()
        return LayerArea(
            label,
            len(values[0]),
            _mode7_cells(plane, values, vram, file_bytes),
            cgram,
            offsets=offsets,
        )
    words = plane.characters()
    return LayerArea(
        label,
        len(words[0]),
        _cells(plane.tiles, words, vram, file_bytes),
        cgram,
        depth,
        plane.tiles.palette(0),
        offsets=offsets,
    )


def character_source(
    plane: Layer | Mode7Layer,
    number: int,
    vram: VramFiles,
    file_bytes: Callable[[GraphicsFile], bytes],
) -> GraphicsFile | None:
    """The graphics file ``plane``'s character ``number`` is drawn from, as
    :func:`read_tilemap` finds a cell's, or ``None`` where it has none."""
    if isinstance(plane, Mode7Layer):
        cell = _mode7_cell(plane, number, vram, file_bytes, {})
    else:
        cell = _cell(plane.tiles, number, vram, file_bytes)
    return None if cell.tile is None else cell.tile[0]


#: The colors of a row a Mode 7 cell's pixel is counted in.
MODE7_ROW = 16


def _mode7_cells(
    plane: Mode7Layer,
    values: Sequence[Sequence[int]],
    vram: VramFiles,
    file_bytes: Callable[[GraphicsFile], bytes],
) -> tuple[Cell, ...]:
    """The cells of a Mode 7 map's characters ``values``, row by row: each
    character's file and index where a Mode 7 file unpacked it there and
    VRAM still holds that file's pixels, under the row the unpack ORs in;
    else its own pixels, under its first pixel's row."""
    file_bytes = cache(file_bytes)
    lanes: dict[GraphicsFile, bytes] = {}
    found: dict[int, Cell] = {}
    cells = []
    for row in values:
        for number in row:
            cell = found.get(number)
            if cell is None:
                cell = found[number] = _mode7_cell(
                    plane, number, vram, file_bytes, lanes
                )
            cells.append(cell)
    return tuple(cells)


def _mode7_cell(
    plane: Mode7Layer,
    number: int,
    vram: VramFiles,
    file_bytes: Callable[[GraphicsFile], bytes],
    lanes: dict[GraphicsFile, bytes],
) -> Cell:
    pixels = plane.indices(number)
    held = vram.file_at(number * MODE7_PIXELS * 2 + 1)
    if held is not None and held[1] % MODE7_PIXELS == 0:
        file, offset = held
        lane = lanes.get(file)
        if lane is None:
            lane = lanes[file] = mode7_lane(file_bytes(file), file.rows)
        if lane[offset : offset + MODE7_PIXELS] == pixels:
            index = offset // MODE7_PIXELS
            row = file.rows[index] >> 4 if file.rows else 0
            return Cell((file, index), row)
    return Cell(
        None,
        pixels[0] // MODE7_ROW,
        own=bytes(pixel % MODE7_ROW for pixel in pixels),
    )


def _cells(
    tiles: Tiles,
    words: Sequence[Sequence[int]],
    vram: VramFiles,
    file_bytes: Callable[[GraphicsFile], bytes],
) -> tuple[Cell, ...]:
    """The cells of tilemap ``words`` laid out row by row as drawn, drawn
    from ``tiles``."""
    file_bytes = cache(file_bytes)
    found: dict[int, Cell] = {}
    cells: list[Cell] = []
    for row in words:
        for entry in row:
            cell = found.get(entry)
            if cell is None:
                cell = found[entry] = _cell(tiles, entry, vram, file_bytes)
            cells.append(cell)
    return tuple(cells)


def _cell(
    tiles: Tiles,
    entry: int,
    vram: VramFiles,
    file_bytes: Callable[[GraphicsFile], bytes],
) -> Cell:
    """The cell a tilemap word draws, in the layer's palette it names: its
    file's character, or its own pixels where it has none on a character's
    boundary."""
    data = tiles.raw(entry)
    held = character_file(vram, tiles.address(entry), data, file_bytes)
    flips = {"x_flip": bool(entry & H_FLIP), "y_flip": bool(entry & V_FLIP)}
    row = palette_row(entry)
    if held is not None and held[1] % len(data) == 0:
        file, offset = held
        return Cell((file, offset // len(data)), row, **flips)
    return Cell(None, row, **flips, own=_indices(data))


def _indices(data: bytes) -> bytes:
    """A character's 64 color indices, row by row."""
    picture = LAYOUTS[len(data)].decode(data)
    width = len(picture) // TILE_SIDE
    return b"".join(
        picture[y * width : y * width + TILE_SIDE] for y in range(TILE_SIDE)
    )


def character(picture: bytes, index: int) -> bytes:
    """Character ``index`` of a planar file's ``picture``, its 64 indices."""
    left, top = _corner(index)
    width = COLUMNS * TILE_SIDE
    return b"".join(
        picture[(top + y) * width + left : (top + y) * width + left + TILE_SIDE]
        for y in range(TILE_SIDE)
    )


def with_characters(picture: bytes, characters: Mapping[int, bytes]) -> bytes:
    """A planar file's ``picture`` with each character of ``characters``, by
    index, replaced."""
    out = bytearray(picture)
    width = COLUMNS * TILE_SIDE
    for index, pixels in characters.items():
        left, top = _corner(index)
        for y in range(TILE_SIDE):
            at = (top + y) * width + left
            out[at : at + TILE_SIDE] = pixels[y * TILE_SIDE : (y + 1) * TILE_SIDE]
    return bytes(out)


def _corner(index: int) -> tuple[int, int]:
    return index % COLUMNS * TILE_SIDE, index // COLUMNS * TILE_SIDE


def surface_of(
    picked: LayerArea,
    picture: Callable[[GraphicsFile], bytes],
    keys: Iterable[TileKey] = (),
) -> TiledSurface:
    """``picked`` as a surface, its tiles and those of ``keys`` read from
    ``picture`` of each file."""
    tiles = new_tiles({*picked.keys, *keys}, {}, picture)
    return TiledSurface(picked.columns, picked.rows, picked.cells, tiles, picked.colors)


def new_tiles(
    keys: Iterable[TileKey],
    held: Mapping[TileKey, bytes],
    picture: Callable[[GraphicsFile], bytes],
) -> dict[TileKey, bytes]:
    """Each tile of ``keys`` ``held`` does not hold, read from ``picture``
    of its file: what a surface laid out anew over other cells adds to its
    store (:meth:`~shiny_egg.pixel_edit.TiledSurface.rearranged`)."""
    picture = cache(picture)
    return {
        (file, index): character(picture(file), index)
        for file, index in keys
        if (file, index) not in held
    }


def painted_pictures(
    surface: TiledSurface,
    base: TiledSurface,
    picture: Callable[[GraphicsFile], bytes],
) -> dict[GraphicsFile, bytes]:
    """Each file a tile of ``surface`` differs from ``base``'s in, as its
    whole picture -- ``picture`` of it -- with those characters replaced:
    what a save of ``surface`` stages, and what the tiles draw before
    it."""
    return {
        file: with_characters(picture(file), characters)
        for file, characters in changed_characters(surface, base).items()
    }


def changed_characters(
    surface: TiledSurface, base: TiledSurface
) -> dict[GraphicsFile, dict[int, bytes]]:
    """Each file a tile of ``surface`` differs from ``base``'s in, and those
    characters, by index, as ``surface`` holds them."""
    found: dict[GraphicsFile, dict[int, bytes]] = {}
    for key, pixels in surface.tiles.items():
        if pixels != base.tiles[key]:
            file, index = key
            found.setdefault(file, {})[index] = pixels
    return found
