"""The title screen as the cartridge draws it at an angle and a tick: the
Mode 7 island in perspective, the objects the SuperFX plots over it, and the
top with its band and ripple.

A port of what the game computes each tick, exact where the game is integer
math:

- :func:`matrix` is ``FXCODE_08C745``: the Mode 7 matrix of each line below
  the main screen's split, from the angle, the sine and cosine
  (``DATA_08AB98``, ``DATA_08AC18``) and the perspective ramp
  (``DATA_08D011``). :func:`plane_picture` samples the plane with it as the
  PPU does.
- :func:`projected` is ``FXCODE_08C7CA``'s first two passes: each record
  rotated by the angle, its depth through ``DATA_08D0F1``, its point on the
  plot, and the sort that orders the plot. :func:`objects_picture` is its
  third pass, the plot, into the SuperFX's bitmap, shown through the OAM grid
  ``DATA_178674``.
- :func:`frame` lays them with the top (``title_screen``) in the OBJ
  priorities the main-screen split gives.

The tables are read from the source (:func:`read_plane_tables`) and never
written. :data:`STILL_INPUTS` are the title's table files :func:`still`
reads, which its caller keys a still on. ``docs/yi/title-screen.md`` has the
game's side and ``docs/editor/title-screen.md`` the design. Qt-free.
"""

from __future__ import annotations

import re
from array import array
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cache
from itertools import repeat
from operator import add
from pathlib import Path

from shiny_egg import title_island, title_pictures, title_scene, title_screen
from shiny_egg.palette_map import WORD
from shiny_egg.raster import BYTES_PER_PIXEL, TRANSPARENT, Raster, colors
from shiny_egg.tilemap_layers import composite
from shiny_egg.tilemaps import Sources
from shiny_egg.title_island import YOSHI, Record
from shiny_egg.title_pictures import OBJECT_PALETTE, Descriptor
from shiny_egg.title_tables import Read
from shiny_egg.workspace import Reads
from yi_tools import asm_data

#: The SuperFX bank: the trigonometry, the ramp and the depth table.
BANK = Path("YI/SuperFX/Banks/Bank08.asm")
#: The cosine (65 words) runs into the sine (256), so the cosine of an angle
#: past a quarter turn reads the sine table: one run, both tables in it.
TRIG, SINE, TRIG_END = "DATA_08AB98", "DATA_08AC18", "DATA_08AE18"
RAMP, RAMP_END = "DATA_08D011", "DATA_08D0F1"
DEPTH, DEPTH_END = "DATA_08D0F1", "CODE_08D2F1"
#: The OAM grid the plot shows through, and its size bits.
GRID_FILE = Path("YI/Banks/Bank17.asm")
GRID, GRID_END = "DATA_178674", "DATA_178714"
SIZES, SIZES_END = "DATA_178714", "DATA_17871E"

ANGLES = 256
#: ``FXCODE_08C745``'s immediates: the scale of the sine and cosine, and the
#: stretch of B and D.
MATRIX_SCALE = title_island.SCALE
STRETCH = 0x300
#: The screen, and the line the matrix's buffer starts again at: the HDMA
#: tables of channels 7 and 6 (``DATA_17801B``, ``DATA_178027``) are two
#: blocks of ``$70`` lines from the same buffer.
WIDTH, LINES = 256, 224
SPLIT = 0x70
#: ``CODE_gm_load_title_screen``'s Mode 7 center and Layer 1's scroll, which
#: the sky's last band writes to M7HOFS and M7VOFS; M7SEL is 0, so the
#: 1024-pixel plane wraps.
CENTER_X, CENTER_Y = 0x80, 0x100
H_SCROLL, V_SCROLL = 0, 0x60
PLANE_SIDE = 1024
PLANE_CELLS = PLANE_SIDE // 8
#: The PPU draws screen line ``y`` with ``y + 1``.
LINE_BASE = 1

#: ``FXCODE_08C7CA``'s immediates: the rounding of the rotation, the plot's
#: center column, the y factor and its offset.
ROUND = 0x80
PLOT_X = 0x70
PLOT_Y_FACTOR = 0x06E4
PLOT_Y_OFFSET = -0x140
#: The scale word each record's plot reads
#: (``!EXRAM_YI_TitleScreen_ObjectScales``), which the load sets to
#: ``$100`` for every record and only the castle's explosion changes; a
#: scale of 1 or less draws nothing.
SCALE = 0x100
#: The plot's bitmap: 4bpp characters in columns of 160 lines
#: (``FXCODE_08C701`` clears 28 of them), placed on the screen through the
#: grid at this offset.
BITMAP_COLUMN = 20
BITMAP_WIDTH, BITMAP_HEIGHT = 224, 160
BITMAP_X, BITMAP_Y = 16, 40
#: The bytes the bitmap spans: up to the last character a point's x and y
#: bytes address.
BITMAP_SIZE = ((0xFF >> 3) * BITMAP_COLUMN + (0xFF >> 3) + 1) * 64
#: The OAM sizes: OBSEL's small and large (``DATA_00C210``).
SMALL, LARGE = 16, 32


def _signed(value: int) -> int:
    value &= 0xFFFF
    return value - 0x10000 if value & 0x8000 else value


def _words(data: bytes) -> tuple[int, ...]:
    return tuple(
        _signed(int.from_bytes(data[at : at + 2], "little"))
        for at in range(0, len(data), 2)
    )


def _mid(one: int, other: int) -> int:
    """The SuperFX's ``LMULT`` kept as bits 8 to 23, signed."""
    return _signed((_signed(one) * _signed(other)) >> 8)


@dataclass(frozen=True)
class PlaneTables:
    """What the matrix and the projection read: the cosine and sine of each
    angle as the code indexes them, the ramp a line, the depth a key."""

    cos: tuple[int, ...]
    sin: tuple[int, ...]
    ramp: tuple[int, ...]
    depth: tuple[int, ...]


def read_plane_tables(read_file: Read) -> PlaneTables:
    """The tables, from the SuperFX bank."""
    text = read_file(BANK).decode("utf-8")
    name = BANK.as_posix()
    trig = asm_data.run(text, TRIG, TRIG_END, name)
    sine = trig.labels[SINE] // 2
    words = _words(trig.data)
    ramp = _words(asm_data.run(text, RAMP, RAMP_END, name).data)
    depth = _words(asm_data.run(text, DEPTH, DEPTH_END, name).data)
    if len(words) < sine + ANGLES or len(ramp) != LINES - SPLIT or len(depth) != 0x100:
        raise ValueError(
            f"{name}: {TRIG}, {RAMP} and {DEPTH} do not hold the "
            f"{ANGLES} angles, {LINES - SPLIT} lines and 256 depths they need"
        )
    return PlaneTables(
        cos=words[:ANGLES],
        sin=words[sine : sine + ANGLES],
        ramp=ramp,
        depth=depth,
    )


# -- the plane --------------------------------------------------------------------


def matrix(tables: PlaneTables, angle: int) -> tuple[tuple[int, int, int, int], ...]:
    """A, B, C and D for each line from :data:`SPLIT` down, as
    ``FXCODE_08C745`` leaves them for HDMA at ``angle``."""
    cos = _mid(tables.cos[angle & 0xFF], MATRIX_SCALE)
    sin = _mid(tables.sin[angle & 0xFF], MATRIX_SCALE)
    lines = []
    for ramp in tables.ramp:
        a = _mid(ramp, cos)
        c = _mid(ramp, sin)
        lines.append((a, _mid(c, STRETCH), _signed(-c), _mid(a, STRETCH)))
    return tuple(lines)


def _clip(value: int) -> int:
    """The PPU's ten-bit offset from the center, sign at bit 13."""
    return (value | ~0x3FF) if value & 0x2000 else (value & 0x3FF)


def _steps(start: int, step: int) -> Iterable[int]:
    """``start``, then :data:`WIDTH` - 1 more ``step`` apart."""
    return range(start, start + step * WIDTH, step) if step else repeat(start, WIDTH)


def plane_picture(
    island: Raster,
    origin: tuple[int, int],
    lines: Sequence[tuple[int, int, int, int]],
    first: int,
) -> Raster:
    """The plane on screen lines ``first`` to the last, :data:`WIDTH` wide:
    ``island`` at plane pixel ``origin``, clear elsewhere (the load fills
    the rest of the map with an empty character), sampled through
    ``lines`` (:func:`matrix`) as the PPU does, nearest pixel, the plane
    wrapping."""
    left, top = origin
    stride = island.stride
    # The whole plane, a pixel a word, the island the only part not clear.
    shown = min(island.width, PLANE_SIDE - left) * BYTES_PER_PIXEL
    plane = bytearray(PLANE_SIDE * PLANE_SIDE * BYTES_PER_PIXEL)
    for row in range(min(island.height, PLANE_SIDE - top)):
        at = ((top + row) * PLANE_SIDE + left) * BYTES_PER_PIXEL
        plane[at : at + shown] = island.pixels[row * stride : row * stride + shown]
    sample = memoryview(plane).cast("I").__getitem__
    values: list[int] = []
    h = _clip(H_SCROLL - CENTER_X)
    v = _clip(V_SCROLL - CENTER_Y)
    mask = PLANE_SIDE - 1
    for line in range(first, LINES):
        a, b, c, d = lines[line - SPLIT]
        y = line + LINE_BASE
        plane_x = ((a * h) & ~63) + ((b * v) & ~63) + ((b * y) & ~63) + (CENTER_X << 8)
        plane_y = ((c * h) & ~63) + ((d * v) & ~63) + ((d * y) & ~63) + (CENTER_Y << 8)
        xs = [at >> 8 & mask for at in _steps(plane_x, a)]
        ys = [(at >> 8 & mask) * PLANE_SIDE for at in _steps(plane_y, c)]
        values += map(sample, map(add, ys, xs, strict=True))
    out = bytearray(array("I", values))
    return Raster(WIDTH, LINES - first, out)


# -- the objects ------------------------------------------------------------------


@dataclass(frozen=True)
class Point:
    """A record as the projection leaves it: its index, its point on the
    plot's bitmap and its sort key, the larger plotted first."""

    index: int
    x: int
    y: int
    key: int


def _byte(value: int) -> int:
    value &= 0xFF
    return value - 0x100 if value & 0x80 else value


def _point(
    tables: PlaneTables, index: int, record: Record, cos: int, sin: int
) -> Point:
    x, y, height = record.x, record.y, record.height
    across = _byte((y * sin + x * cos + ROUND) >> 8)
    depth = _byte((y * cos - x * sin + ROUND) >> 8)
    ramp = tables.depth[depth + 0x80]
    key, lift = depth + 0x80, height
    if height < 0:
        key, lift = height & 0xFF, height + 1
    scaled = _signed((across * 0x100 * ramp) >> 16)
    plot_x = (((scaled + 0x20) >> 6) + PLOT_X) & 0xFF
    product = PLOT_Y_FACTOR * ramp
    plot_y = ((product >> 16) + (product >> 15 & 1) + PLOT_Y_OFFSET - lift) & 0xFF
    return Point(index, plot_x, plot_y, key)


def _sorted(keys: list[int], indexes: list[int]) -> None:
    """The plot's order, in place: ``FXCODE_08C7CA``'s quicksort, larger
    keys first, its pivot the key halfway between the bounds and its stack
    of bounds as the code keeps them."""
    stack = [(0, len(keys) - 1)]
    while stack:
        low, high = stack.pop()
        left, right = low, high
        pivot = keys[(low + high) // 2]
        while True:
            while keys[left] > pivot:
                left += 1
            while keys[right] < pivot:
                right -= 1
            if right < left:
                break
            keys[left], keys[right] = keys[right], keys[left]
            indexes[left], indexes[right] = indexes[right], indexes[left]
            left += 1
            right -= 1
            if right < left:
                break
        if low < right:
            stack.append((low, right))
        if left < high:
            stack.append((left, high))


def projected(
    tables: PlaneTables, records: Sequence[Record], angle: int
) -> tuple[Point, ...]:
    """``records`` at ``angle``, in the order the plot draws them: each
    record's point and key as ``FXCODE_08C7CA`` computes them, sorted as it
    sorts them. Records of type 0 are kept: the plot skips them."""
    cos, sin = tables.cos[angle & 0xFF], tables.sin[angle & 0xFF]
    points = [
        _point(tables, index, record, cos, sin) for index, record in enumerate(records)
    ]
    keys = [point.key for point in points]
    if keys[YOSHI] == 0:
        raise ValueError(
            "Yoshi's depth key is 0 at this angle: the cartridge then plots a "
            "record past the list"
        )
    # Yoshi sorts a key below his depth, ahead of equal keys.
    keys[YOSHI] -= 1
    indexes = list(range(len(points)))
    _sorted(keys, indexes)
    return tuple(points[index] for index in indexes)


class Bitmap:
    """The plot's bitmap as the SuperFX addresses it: a nibble a pixel, a
    point's x and y bytes placing it in character ``(x / 8) * 20 + y / 8``
    of 4bpp columns 160 lines tall, so a line past 159 lands at the top of
    the next column and a column past 27 lands past the bitmap."""

    def __init__(self) -> None:
        self.pixels = bytearray(BITMAP_SIZE)
        #: Each pixel's record, its index plus 1; 0 where none is.
        self.owners = bytearray(len(self.pixels))

    def pixel(self, x: int, y: int) -> int:
        """The nibble at bitmap pixel ``x``, ``y``."""
        return self.pixels[_at(x, y)]


#: :func:`_at` in two parts that add up: the part of each x byte and of each
#: y byte.
_COLUMNS = tuple((x >> 3) * BITMAP_COLUMN * 64 + (x & 7) for x in range(0x100))
_ROWS = tuple((y >> 3) * 64 + (y & 7) * 8 for y in range(0x100))


def _at(x: int, y: int) -> int:
    """The bitmap's index of the pixel at the bytes ``x``, ``y``:
    ``((x >> 3) * 20 + (y >> 3)) << 6 | (y & 7) << 3 | (x & 7)``."""
    return _COLUMNS[x & 0xFF] + _ROWS[y & 0xFF]


def _scaled(byte: int, scale: int) -> tuple[int, int]:
    """``FMULT`` of ``byte`` in the high byte by ``scale``: the result and
    the carry it leaves."""
    product = _signed(byte << 8) * scale
    return _signed(product >> 16), product >> 15 & 1


def _plot(
    bitmap: Bitmap,
    descriptor: Descriptor,
    texels: bytes,
    x: int,
    y: int,
    scale: int,
    owner: int,
) -> None:
    """``descriptor`` plotted at the point ``x``, ``y`` at ``scale``, as
    ``FXCODE_08C7CA``'s third pass does it, register for register: each
    row from the bottom up, a texel each ``step`` of a texel's 256ths across
    and up, columns read from the layer's width down to 0 unless flipped."""
    pixels, owners = bitmap.pixels, bitmap.owners
    columns, rows_at = _COLUMNS, _ROWS
    step = 0x10000 // scale
    drop, carry = _scaled(descriptor.drop, scale)
    row_y = y + drop + carry
    rows = ROUND
    for number, layer in enumerate(descriptor.layers):
        width = layer.width
        if number and width & 0x80:
            return
        end = width << 8 | (ROUND if number == 0 else 0)
        half, _ = _scaled((width + 1) >> 1, scale)
        left = x - half
        rows = (rows + (layer.height << 8)) & 0xFFFF
        base = layer.texture
        shift = 4 if layer.high else 0
        eraser = layer.flipped and base == 0
        # Each row reads the same columns: each texel's column and the
        # bitmap's part of its x.
        reads = []
        plot_x = left
        if layer.flipped and not eraser:
            across = ROUND
            while True:
                reads.append((across >> 8 & 0xFF, columns[plot_x & 0xFF]))
                across = (across + step) & 0xFFFF
                plot_x += 1
                if (end - across) & 0x8000:
                    break
        else:
            across = end
            while True:
                reads.append((across >> 8 & 0xFF, columns[plot_x & 0xFF]))
                across = (across - step) & 0xFFFF
                plot_x += 1
                if across & 0x8000:
                    break
        while True:
            line = (rows & 0xFF00) + base
            row_at = rows_at[row_y & 0xFF]
            if eraser:
                for column, x_at in reads:
                    if texels[(line + column) & 0xFFFF] & 0x0F:
                        at = x_at + row_at
                        pixels[at] = owners[at] = 0
            else:
                for column, x_at in reads:
                    nibble = texels[(line + column) & 0xFFFF] >> shift & 0x0F
                    if nibble:
                        at = x_at + row_at
                        pixels[at] = nibble
                        owners[at] = owner
            rows = (rows - step) & 0xFFFF
            row_y -= 1
            if rows & 0x8000:
                break


def plotted(
    descriptors: Sequence[Descriptor],
    texels: bytes,
    records: Sequence[Record],
    points: Sequence[Point],
    scales: Sequence[int] | None = None,
) -> Bitmap:
    """The bitmap the plot leaves: each record of ``points`` (in their
    order, :func:`projected`) of a type other than 0 drawn at its point,
    at its scale (``scales`` by record, :data:`SCALE` each without), one of
    1 or less drawing nothing."""
    bitmap = Bitmap()
    for point in points:
        kind = records[point.index].type
        scale = SCALE if scales is None else scales[point.index]
        if kind == 0 or scale >> 1 == 0:
            continue
        _plot(
            bitmap,
            descriptors[kind - 1],
            texels,
            point.x,
            point.y,
            scale,
            point.index + 1,
        )
    return bitmap


# -- the screen -------------------------------------------------------------------


def read_grid(read_file: Read) -> bytes:
    """A byte a screen pixel: 0 where the OAM grid ``DATA_178674`` does not
    show the bitmap, else 1 plus the OBJ priority of the entry that shows
    it, the first entry in front. Each entry's size is its bit of
    ``DATA_178714``."""
    text = read_file(GRID_FILE).decode("utf-8")
    name = GRID_FILE.as_posix()
    entries = asm_data.run(text, GRID, GRID_END, name).data
    sizes = int.from_bytes(asm_data.run(text, SIZES, SIZES_END, name).data, "little")
    mask = bytearray(WIDTH * LINES)
    for number in range(len(entries) // 4):
        left, top, _, attributes = entries[4 * number : 4 * number + 4]
        bits = sizes >> 2 * number
        if bits & 1:
            raise ValueError(f"{name}: {GRID} entry {number} sets X's ninth bit")
        side = LARGE if bits & 2 else SMALL
        shown = 1 + (attributes >> 4 & 3)
        for y in range(top, min(top + side, LINES)):
            for x in range(left, min(left + side, WIDTH)):
                if not mask[y * WIDTH + x]:
                    mask[y * WIDTH + x] = shown
    return bytes(mask)


def objects_picture(
    bitmap: Bitmap, grid: bytes, palette: Sequence[bytes]
) -> dict[int, Raster]:
    """The OBJ layer by priority: ``bitmap`` at :data:`BITMAP_X`,
    :data:`BITMAP_Y` where ``grid`` (:func:`read_grid`) shows it, nibble
    ``n`` CGRAM ``240 + n`` of ``palette``."""
    found: dict[int, Raster] = {}
    shown = palette[OBJECT_PALETTE + 1 : OBJECT_PALETTE + 16]
    inks = array("I", b"".join((TRANSPARENT, *shown)))
    pixels = bitmap.pixels
    runs = [range(*run.span()) for run in _INKED.finditer(pixels)]
    for priority, places in _places(grid):
        layer = None
        for run in runs:
            for index in run:
                at = places[index]
                if at >= 0:
                    if layer is None:
                        layer = array("I", bytes(WIDTH * LINES * BYTES_PER_PIXEL))
                    layer[at] = inks[pixels[index]]
        if layer is not None:
            found[priority] = Raster(WIDTH, LINES, bytearray(layer))
    return found


#: A run of bitmap pixels that are not 0.
_INKED = re.compile(rb"[^\x00]+")


@cache
def _places(grid: bytes) -> tuple[tuple[int, tuple[int, ...]], ...]:
    """Where :func:`objects_picture` puts each bitmap pixel through
    ``grid``, by each OBJ priority the grid shows: the screen pixel of each
    bitmap pixel at that priority, -1 where the grid does not show it
    there."""
    found: dict[int, list[int]] = {}
    for y in range(BITMAP_Y, BITMAP_Y + BITMAP_HEIGHT):
        row = y * WIDTH
        for x in range(BITMAP_X, BITMAP_X + BITMAP_WIDTH):
            shown = grid[row + x]
            if shown:
                places = found.get(shown - 1)
                if places is None:
                    places = found[shown - 1] = [-1] * BITMAP_SIZE
                places[_at(x - BITMAP_X, y - BITMAP_Y)] = row + x
    return tuple((priority, tuple(places)) for priority, places in found.items())


@dataclass(frozen=True)
class Still:
    """What a frame draws from that no angle, tick or drift changes: the top,
    the flat island and its plane pixel, the line Mode 7 starts at, the
    tables, the descriptors and textures, the screen's colors and the
    grid."""

    top: title_screen.Top
    island: Raster
    origin: tuple[int, int]
    first: int
    tables: PlaneTables
    descriptors: tuple[Descriptor, ...]
    texels: bytes
    palette: tuple[bytes, ...]
    grid: bytes


#: The title's table files :func:`still` reads: the versions, which pick the
#: version's scene, and the sky bands, the stars and the color band, which
#: the top reads (``title_screen.top``).
STILL_INPUTS: tuple[Path, ...] = (
    title_island.VERSIONS,
    title_scene.BANDS,
    title_scene.STARS_FILE,
    title_scene.BAND_FILE,
)


def still(
    reads: Reads,
    known: Sources,
    world: int,
    blob: bytes,
    descriptors: Sequence[Descriptor],
) -> Still:
    """World ``world``'s :class:`Still` under its colors (``blob``, the
    palette blob), as ``reads`` has the files."""
    read_file = reads.read_file
    shown = title_screen.version(read_file, world)
    island = title_screen.pieces(known, shown)[title_screen.Piece.ISLAND]
    word = island.shown.address // WORD
    return Still(
        top=title_screen.top(reads, known, shown, blob),
        island=title_screen.island_picture(reads, known, shown, blob),
        origin=(word % PLANE_CELLS * 8, word // PLANE_CELLS * 8),
        first=title_scene.read_split(read_file),
        tables=read_plane_tables(read_file),
        descriptors=tuple(descriptors),
        texels=title_pictures.textures(reads, known.graphics),
        palette=colors(title_screen.screen_cgram(known, shown, blob)),
        grid=read_grid(read_file),
    )


def _lines(raster: Raster, start: int, end: int) -> Raster:
    return Raster(
        raster.width,
        end - start,
        raster.pixels[start * raster.stride : end * raster.stride],
    )


def frame(
    still: Still,
    records: Sequence[Record],
    angle: int,
    drift: int,
    tick: int | None,
    gradient: Sequence[int] = (),
    stars: int = 0,
) -> Raster:
    """The screen, :data:`WIDTH` by :data:`LINES`, at ``angle``, the sky at
    Layer 3 X ``drift``, the band at ``tick`` (``None``: off, the fill the
    palette's color) and worlds 1 to ``stars`` starred: the top down to
    Mode 7's first line, the plane below it, and the objects ``records``
    place, each OBJ priority in its place in Mode 0's order above and Mode
    7's below."""
    first = still.first
    behind, front = title_screen.top_layers(
        still.top, drift, first, tick, gradient, stars
    )
    lines = matrix(still.tables, angle)
    plane = plane_picture(still.island, still.origin, lines, first)
    points = projected(still.tables, records, angle)
    bitmap = plotted(still.descriptors, still.texels, records, points)
    objects = objects_picture(bitmap, still.grid, still.palette)
    above = {p: _lines(layer, 0, first) for p, layer in objects.items()}
    below = {p: _lines(layer, first, LINES) for p, layer in objects.items()}

    def obj(layers: dict[int, Raster], priority: int) -> list[Raster]:
        return [layers[priority]] if priority in layers else []

    top = composite(
        still.top.backdrop,
        (
            *obj(above, 0),
            *obj(above, 1),
            *behind,
            *obj(above, 2),
            *front,
            *obj(above, 3),
        ),
    )
    bottom = composite(
        still.top.backdrop,
        (*obj(below, 0), plane, *obj(below, 1), *obj(below, 2), *obj(below, 3)),
    )
    return Raster(WIDTH, LINES, top.pixels + bottom.pixels)


def object_at(
    still: Still, records: Sequence[Record], angle: int, x: int, y: int
) -> int | None:
    """The record whose plotted pixel shows at screen pixel ``x``, ``y`` of
    :func:`frame` at ``angle``, whatever layer is in front of it; ``None``
    where no object's is."""
    if not (0 <= x < WIDTH and 0 <= y < LINES) or not still.grid[y * WIDTH + x]:
        return None
    points = projected(still.tables, records, angle)
    bitmap = plotted(still.descriptors, still.texels, records, points)
    owner = bitmap.owners[_at(x - BITMAP_X, y - BITMAP_Y)]
    return owner - 1 if owner else None
