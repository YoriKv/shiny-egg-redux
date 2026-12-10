"""The world map's level pictures as one sheet for the Pixel Editor: every
world's eight stages, Extra and bonus, each a 24 by 24 picture of a SuperFX
bitmap, six rows of ten.

**The tables are read as the source holds them**, never written (``docs/yi/
world-map.md`` §8 is what they mean): :data:`POINTERS` gives each world's
table of ``dl`` pointers, one a place, each a bitmap file's label plus an
offset into it; :data:`MODES` each world's ``CMODE`` bytes, whose bit 2
picks the high nibble; :data:`WORDS` each world's tilemap words, whose
palette field is the row a cleared place is drawn in. A pointer that names
no SuperFX bitmap, an offset whose picture runs past the bitmap's edge and a
place with no ``CMODE`` byte leave that picture unresolved: its cells take
no paint.

**A tile is an 8 by 8 block of a file's picture** as the ``CHUNKY`` layout
lays it, the low-nibble picture above the high: ``(file, x, y)``, its
top-left pixel. Two places naming the same bytes and nibble draw the same
tiles and so paint together.

``docs/editor/pixel-editor.md`` "Level icons" is the design. Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.graphics_layouts import CHUNKY
from shiny_egg.pixel_edit import TILE_SIDE, Cell, TiledSurface
from shiny_egg.stages import EXTRA_PLACE, slot_label
from shiny_egg.tilemap_rows import scene_colors
from shiny_egg.tilemaps import Sources
from shiny_egg.tiles import palette_row
from shiny_egg.world_map import map_scene
from yi_tools import asm_data, asm_lex
from yi_tools.level_data import SLOTS_PER_WORLD, WORLDS
from yi_tools.symbols_memory import ExpressionError, evaluate

#: A picture's side in pixels: ``CODE_08D995`` plots 24 rows of 24.
SIDE = 24
#: A picture's tiles across and down.
BLOCKS = SIDE // TILE_SIDE
#: The places of a world on the sheet: its stages, its Extra and its bonus.
PLACES = EXTRA_PLACE + 2
#: The sheet's tiles across and down.
COLUMNS = PLACES * BLOCKS
ROWS = WORLDS * BLOCKS

BANK08 = Path("YI/SuperFX/Banks/Bank08.asm")
BANK17 = Path("YI/Banks/Bank17.asm")
#: Each table a file, its pointer table's label and the label after it: a
#: ``dw`` run of one table label a world.
POINTERS = (BANK08, "DATA_08DA16", "DATA_08DA2E")
MODES = (BANK17, "DATA_17DBA3", "DATA_17DBAF")
WORDS = (BANK17, "DATA_17DC43", "DATA_17DC4F")
#: The palette row of a stage open and not cleared, the grey look:
#: ``CODE_17D6A2``'s.
UNCLEARED_ROW = 5
#: The ``CMODE`` bit that plots the high nibble.
HIGH_NIBBLE = 0x04
#: A pointer as the source writes it: a label, plus an offset.
_POINTER = re.compile(rf"({asm_lex.NAME.pattern})\s*(?:\+\s*(.+))?")

#: A tile: the file, and the top-left pixel of the block in its picture.
type TileKey = tuple[GraphicsFile, int, int]


@dataclass(frozen=True)
class Picture:
    """One place's picture: the slot, the palette row it is drawn in once
    cleared, and where it is -- the file and the top-left pixel in the
    file's picture, the high-nibble half lying below the low -- or why it
    cannot be found (``unresolved``)."""

    slot: int
    row: int
    file: GraphicsFile | None = None
    x: int = 0
    y: int = 0
    high: bool = False
    unresolved: str = ""

    @property
    def name(self) -> str:
        """The slot as :func:`~shiny_egg.stages.slot_label` names it."""
        return slot_label(self.slot)

    def key(self, column: int, row: int) -> TileKey | None:
        """The tile of block ``(column, row)`` of the picture."""
        if self.file is None:
            return None
        return self.file, self.x + column * TILE_SIDE, self.y + row * TILE_SIDE


@dataclass(frozen=True)
class LevelIcons:
    """The sheet: :data:`WORLDS` rows of :data:`PLACES` pictures, world by
    world, drawn under the colors of World ``world``'s map screen
    (``heading``): CGRAM, and each color's blob offset. ``uncleared`` draws
    the stages as the map does one open and not cleared, in
    :data:`UNCLEARED_ROW`; the Extra and the bonus have no such look."""

    world: int
    pictures: tuple[Picture, ...]
    cgram: bytes
    offsets: tuple[int | None, ...]
    heading: str
    uncleared: bool = False

    def drawn_row(self, picture: Picture) -> int:
        """The row the sheet draws ``picture`` in."""
        stage = picture.slot % SLOTS_PER_WORLD < EXTRA_PLACE
        return UNCLEARED_ROW if self.uncleared and stage else picture.row

    @property
    def cells(self) -> tuple[Cell, ...]:
        """The sheet's tiles row by row, each under its picture's row."""
        found = []
        for line in range(ROWS):
            for column in range(COLUMNS):
                picture = self.picture_at(column * TILE_SIDE, line * TILE_SIDE)
                found.append(
                    Cell(
                        picture.key(column % BLOCKS, line % BLOCKS),
                        self.drawn_row(picture),
                    )
                )
        return tuple(found)

    @property
    def keys(self) -> frozenset[TileKey]:
        """Every tile the sheet draws."""
        return frozenset(
            key
            for picture in self.pictures
            for row in range(BLOCKS)
            for column in range(BLOCKS)
            if (key := picture.key(column, row)) is not None
        )

    @property
    def files(self) -> tuple[GraphicsFile, ...]:
        """The files its pictures are in, by name."""
        found = {picture.file for picture in self.pictures if picture.file}
        return tuple(sorted(found, key=lambda file: file.name))

    def picture_at(self, x: int, y: int) -> Picture:
        """The picture sheet pixel ``(x, y)`` is in."""
        return self.pictures[y // SIDE * PLACES + x // SIDE]

    def row_for(self, file: GraphicsFile) -> int:
        """The row ``file``'s pictures are drawn in the most once cleared,
        the lower on a tie."""
        counts: dict[int, int] = {}
        for picture in self.pictures:
            if picture.file == file:
                counts[picture.row] = counts.get(picture.row, 0) + 1
        return min(counts, key=lambda row: (-counts[row], row))


def read(
    read_file: Callable[[Path], bytes],
    known: Sources,
    world: int,
    blob: bytes,
    uncleared: bool = False,
) -> LevelIcons:
    """The sheet as the source ``read_file`` gives reads, its files from
    ``known``'s graphics catalogue, under World ``world``'s map screen's
    colors, ``blob`` the palette blob, its stages in the grey look with
    ``uncleared``. A table that cannot be read raises
    :class:`ValueError` naming it."""
    scene = map_scene(known, world)
    colors = scene_colors(scene, known, blob)
    if colors is None:
        raise ValueError(f"{scene.screen}'s colors are not read")
    return LevelIcons(
        world,
        pictures(read_file, known.graphics),
        colors.cgram,
        colors.offsets,
        colors.name,
        uncleared,
    )


def pictures(
    read_file: Callable[[Path], bytes], files: Iterable[GraphicsFile]
) -> tuple[Picture, ...]:
    """Each world's :data:`PLACES` pictures, world by world, as the source
    ``read_file`` gives reads; a pointer is resolved into the SuperFX
    bitmaps among ``files``. Two pictures that overlap in a file without
    being the same raise :class:`ValueError` naming them: a tile would be
    two."""
    text = cache(lambda path: read_file(path).decode("utf-8"))
    bitmaps = {file.name: file for file in files if file.layout is CHUNKY}
    pointers = _per_world(text, POINTERS, "dl")
    modes = _per_world(text, MODES, "db")
    words = _per_world(text, WORDS, "dw")
    found = []
    for world in range(WORLDS):
        for place in range(PLACES):
            slot = world * SLOTS_PER_WORLD + place
            row = _row(words[world], place, WORDS)
            found.append(
                _picture(slot, row, pointers[world], modes[world], place, bitmaps)
            )
    _check_overlaps(found)
    return tuple(found)


def _per_world(
    text: Callable[[Path], str], table: tuple[Path, str, str], mnemonic: str
) -> list[list[str]]:
    """The operands of each world's table ``table`` names."""
    path, start, end = table
    name = path.as_posix()
    labels = asm_data.label_words(text(path), start, end, name)
    if len(labels) < WORLDS:
        raise asm_data.AsmDataError(
            f"{name}'s {start} names {len(labels)} tables, not one a world"
        )
    found = []
    for label in labels[:WORLDS]:
        operands = asm_lex.table(text(path), label, mnemonic)
        if operands is None:
            raise asm_data.AsmDataError(f"{name} has no label {label}")
        found.append(operands)
    return found


def _row(words: list[str], place: int, table: tuple[Path, str, str]) -> int:
    """The palette row of a place's tilemap word."""
    path, start, _ = table
    if place >= len(words) or (word := asm_lex.number(words[place])) is None:
        raise asm_data.AsmDataError(
            f"{path.as_posix()}'s {start} gives place {place} no tilemap word"
        )
    return palette_row(word)


def _picture(
    slot: int,
    row: int,
    pointers: list[str],
    modes: list[str],
    place: int,
    bitmaps: Mapping[str, GraphicsFile],
) -> Picture:
    """Slot ``slot``'s picture from its pointer and its ``CMODE`` byte."""
    if place >= len(pointers):
        return Picture(slot, row, unresolved="it has no pointer")
    written = pointers[place].strip()
    matched = _POINTER.fullmatch(written)
    file = None if matched is None else bitmaps.get(matched[1])
    if file is None:
        return Picture(slot, row, unresolved=f"{written} names no SuperFX bitmap")
    try:
        offset = 0 if matched[2] is None else evaluate(matched[2], {})
    except ExpressionError:
        return Picture(slot, row, unresolved=f"{written} is not an offset")
    mode = asm_lex.number(modes[place]) if place < len(modes) else None
    if mode is None:
        return Picture(slot, row, unresolved="it has no CMODE byte")
    width, height = file.shape
    half = height // 2
    x, y = offset % width, offset // width
    if offset < 0 or x + SIDE > width or y + SIDE > half:
        return Picture(slot, row, unresolved=f"{written} runs past {file.name}")
    high = bool(mode & HIGH_NIBBLE)
    return Picture(slot, row, file, x, y + half * high, high)


def _check_overlaps(found: list[Picture]) -> None:
    placed: dict[tuple[GraphicsFile, int, int], Picture] = {}
    for picture in found:
        if picture.file is None:
            continue
        at = (picture.file, picture.x, picture.y)
        for (file, x, y), other in placed.items():
            if (
                file == picture.file
                and (x, y) != at[1:]
                and abs(x - picture.x) < SIDE
                and abs(y - picture.y) < SIDE
            ):
                raise ValueError(
                    f"{picture.name}'s picture overlaps {other.name}'s in "
                    f"{file.name} without being the same"
                )
        placed.setdefault(at, picture)


def block(picture: bytes, width: int, x: int, y: int) -> bytes:
    """The 64 indices of the 8 by 8 block at ``(x, y)`` of a ``width``-wide
    ``picture``."""
    return b"".join(
        picture[(y + row) * width + x : (y + row) * width + x + TILE_SIDE]
        for row in range(TILE_SIDE)
    )


def with_blocks(
    picture: bytes, width: int, blocks: Mapping[tuple[int, int], bytes]
) -> bytes:
    """``picture`` with each block of ``blocks``, by top-left pixel,
    replaced."""
    out = bytearray(picture)
    for (x, y), pixels in blocks.items():
        for row in range(TILE_SIDE):
            at = (y + row) * width + x
            out[at : at + TILE_SIDE] = pixels[row * TILE_SIDE : (row + 1) * TILE_SIDE]
    return bytes(out)


def surface_of(
    icons: LevelIcons, picture: Callable[[GraphicsFile], bytes]
) -> TiledSurface:
    """The sheet as a surface, its tiles read from ``picture`` of each
    file."""
    picture = cache(picture)
    tiles = {
        (file, x, y): block(picture(file), file.shape[0], x, y)
        for file, x, y in icons.keys
    }
    return TiledSurface(COLUMNS, ROWS, icons.cells, tiles)


def changed_blocks(
    surface: TiledSurface, base: TiledSurface
) -> dict[GraphicsFile, dict[tuple[int, int], bytes]]:
    """Each file a tile of ``surface`` differs from ``base``'s in, and those
    blocks, by top-left pixel, as ``surface`` holds them."""
    found: dict[GraphicsFile, dict[tuple[int, int], bytes]] = {}
    for key, pixels in surface.tiles.items():
        if pixels != base.tiles[key]:
            file, x, y = key
            found.setdefault(file, {})[(x, y)] = pixels
    return found
