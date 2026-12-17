"""A picture as a level layer's characters and tilemap: the engine of Import
Image, pixels and settings in, the layer's graphics files, its tilemap file
and a report out. It knows no project: :mod:`shiny_egg.image_import_level`
gives it a level's colors and takes its files.

- A :class:`Picture` arrives as RGBA, read by the dialog; :func:`scaled`
  and :func:`placed` set it on the layer, cell-aligned, scaled and repeated as
  :class:`Settings` say, alpha made binary; :func:`aligned` is the cell an
  :class:`Alignment` puts it at.
- :func:`matched` gives each 16x16 cell the one :class:`Row` that draws it
  best, and each pixel that row's nearest color, dithered or not;
  :func:`made_rows` makes the rows' colors from the picture first.
- :func:`cut` keeps each distinct cell once, flips included; below full
  Detail, cells alike enough are drawn by one
  (:mod:`shiny_egg.image_import_detail`); :func:`pack` lays them in the
  layer's sheets, sharing characters where cells overlap
  (:mod:`shiny_egg.image_import_pack`); :func:`tilemap` is the words that
  name them.
- :func:`convert` is the whole run, a :class:`Result`, lowering Detail
  until the cells fit where :class:`Settings` ask; :func:`convert_drawn`
  draws its layer too, the dialog's :data:`Engine`.

A :class:`LayerSpec` carries everything that differs between layers, so
Layer 3 is another value. ``docs/editor/image-import.md`` is the design,
``docs/yi/layer-characters.md`` the cartridge's rules. It imports only the
standard library and shiny_egg's Qt-free modules that know no project.
"""

from __future__ import annotations

import struct
import sys
from array import array
from collections import Counter
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from typing import NamedTuple

from shiny_egg import raster
from shiny_egg.graphics_layouts import PLANAR_2BPP, PLANAR_4BPP, Layout
from shiny_egg.graphics_png import Color, redmean
from shiny_egg.image_import_detail import LOSSLESS, Likeness, tolerance
from shiny_egg.image_import_pack import (
    CELL,
    ORIENTATIONS,
    Laid,
    TooMany,
    blocks_held,
    oriented,
    pack,
)
from shiny_egg.tiles import H_FLIP, PALETTE_SHIFT, PRIORITY, V_FLIP

#: A cell's pixels, one color index a byte, row-major.
type CellPixels = bytes

#: The 4x4 ordered-dither matrix, by row then column.
BAYER = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)
#: How far apart, in 8-bit steps, dithering moves a channel from its least
#: to its most: wide enough to cross between neighboring colors of a row.
DITHER_SPREAD = 48
#: :data:`BAYER` as the offset each position adds to every channel.
_OFFSETS = tuple(round(((m + 0.5) / 16 - 0.5) * DITHER_SPREAD) for m in BAYER)
_PAD = DITHER_SPREAD
#: An 8-bit channel, offset by :data:`_PAD`, as the nearest 5-bit one,
#: clamped: the console shows 15-bit colors, so matching is at that grain.
_FIVE = tuple(
    raster.five_bits(min(max(value - _PAD, 0), 255)) for value in range(256 + 2 * _PAD)
)
#: A 5-bit channel as eight bits, as the console's colors are read.
_EIGHT = tuple(raster.channel(five) for five in range(32))
#: Alpha at or past this is opaque once scaled.
_OPAQUE = 128
#: The most rounds of fitting the rows' colors to their cells and giving
#: each cell the row that then draws it best: the assignment mostly settles
#: in two or three.
MAKE_ROUNDS = 4
#: The most k-means passes refining a row's colors after the median cut.
REFINE_PASSES = 8


@dataclass(frozen=True)
class Picture:
    """Pixels as RGBA, four bytes a pixel, rows top to bottom."""

    width: int
    height: int
    rgba: bytes


@dataclass(frozen=True)
class LayerSpec:
    """What a layer the engine fills is: its size in cells, the layout of
    its characters, the colors of a row a cell may draw besides transparent
    0, and the tile numbers its own characters take, an ordered tuple of
    graphics files, each ``(first_tile, count)``."""

    name: str
    cells_wide: int
    cells_high: int
    layout: Layout
    colors: int
    sheets: tuple[tuple[int, int], ...]

    @property
    def width(self) -> int:
        return self.cells_wide * CELL

    @property
    def height(self) -> int:
        return self.cells_high * CELL

    @property
    def row_length(self) -> int:
        """The colors of a row, transparent 0 included."""
        return self.colors + 1

    @property
    def characters(self) -> int:
        """The characters the layer's files hold."""
        return sum(count for _, count in self.sheets)

    def sheet_length(self, count: int) -> int:
        """The bytes of a file of ``count`` characters."""
        return count * self.layout.tile_bytes

    def held(self, tiles: Collection[int]) -> frozenset[int]:
        """Those of ``tiles`` that are the layer's own tile numbers."""
        return frozenset(
            tile
            for tile in tiles
            if any(first <= tile < first + count for first, count in self.sheets)
        )


#: Layer 2: 32x64 cells of 4bpp characters, 15 colors of a row, its two
#: LZ16 slots at tiles ``$280`` and ``$300``.
LAYER2 = LayerSpec("Layer 2", 32, 64, PLANAR_4BPP, 15, ((0x280, 128), (0x300, 128)))
#: Layer 2 with Layer 3's two slots as 128 characters more, 64 a slot at
#: tiles ``$380`` and ``$3C0``, where a level with Layer 3 off lets BG2 read
#: them (``docs/yi/layer-characters.md``).
LAYER2_LAYER3 = replace(LAYER2, sheets=(*LAYER2.sheets, (0x380, 64), (0x3C0, 64)))
#: Layer 3: 32x32 cells of 2bpp characters, 3 colors of a row, its two LZ2
#: slots at tiles ``$100`` and ``$180``.
LAYER3 = LayerSpec("Layer 3", 32, 32, PLANAR_2BPP, 3, ((0x100, 128), (0x180, 128)))


@dataclass(frozen=True)
class Settings:
    """Where and how the picture sits: its top-left cell, the size in
    pixels it is scaled to (``None``, its own), and whether it repeats
    across the layer's width and down its height from its place, whether
    it is dithered, whether the rows' colors are made from it
    (:func:`made_rows`) rather than matched as given, its Detail (0 to
    100: at 100 only identical cells share; below, cells within
    :func:`~shiny_egg.image_import_detail.tolerance` of each other are
    drawn by one), whether Detail is lowered until the cells fit where
    they do not at the Detail asked, and whether the tilemap's words set
    their priority bit, which puts a Layer 3 cell in front of every other
    layer."""

    left: int = 0
    top: int = 0
    width: int | None = None
    height: int | None = None
    repeat_across: bool = False
    repeat_down: bool = False
    dither: bool = False
    make_palette: bool = False
    detail: int = LOSSLESS
    fit: bool = False
    front: bool = False


@dataclass(frozen=True)
class Row:
    """A palette a cell may draw with: the 3 palette bits of its tilemap
    word, and its colors by index, 0 transparent and never drawn."""

    value: int
    colors: tuple[Color, ...]


@dataclass(frozen=True)
class Cell:
    """A cell as matched: its row's value, its pixels' indexes (0 for
    transparent), and the summed :func:`~shiny_egg.graphics_png.redmean`
    error of its opaque pixels."""

    value: int
    pixels: CellPixels
    error: int


#: A tilemap word before its tile number is known: the distinct cell it
#: draws, h-flip, v-flip and the row's value.
type Word = tuple[int, bool, bool, int]


@dataclass(frozen=True)
class Report:
    """What a conversion made: the distinct cells (a blank one included),
    the characters they take (laid in a sheet long enough where they do not
    fit) and the layer has free of the reserved, whether they fit, the
    Detail they were made at, and the mean
    :func:`~shiny_egg.graphics_png.redmean` error of an opaque pixel from
    the picture as drawn."""

    distinct: int
    characters: int
    available: int
    fits: bool
    detail: int
    error: float


@dataclass(frozen=True)
class Result:
    """A conversion: its report, and where it fits the layer's files and
    tilemap (``None`` where it does not); the matched layer, a color index
    a pixel and a row's value a cell, row-major, and the rows, for a
    preview."""

    report: Report
    sheets: tuple[bytes, ...] | None
    tilemap: bytes | None
    canvas: bytes
    values: tuple[int, ...]
    rows: tuple[Row, ...]
    spec: LayerSpec

    @property
    def fits(self) -> bool:
        return self.report.fits


# -- the picture ------------------------------------------------------------------


def scaled(picture: Picture, width: int, height: int) -> Picture:
    """``picture`` at ``width`` by ``height``: each axis averaged over the
    pixels a new one covers when shrinking, the nearest when growing, the
    colors weighed by alpha. Alpha below half is transparent after, and the
    rest opaque."""
    source_width = picture.width
    data = picture.rgba
    # Premultiplied channels, one list each: red, green, blue, alpha.
    lines = [
        [
            [
                data[at + c] * data[at + 3] if c < 3 else data[at + 3]
                for at in range(start, start + source_width * 4, 4)
            ]
            for c in range(4)
        ]
        for start in range(0, len(data), source_width * 4)
    ]
    across = _spans(source_width, width)
    down = _spans(picture.height, height)
    narrowed = [[_averaged(channel, across) for channel in line] for line in lines]
    out = bytearray(width * height * 4)
    at = 0
    for start, end in down:
        block = narrowed[start:end]
        count = end - start
        sums = (
            [
                [
                    sum(column)
                    for column in zip(*(line[c] for line in block), strict=True)
                ]
                for c in range(4)
            ]
            if count > 1
            else [block[0][c] for c in range(4)]
        )
        for x in range(width):
            alpha = sums[3][x] / count
            if alpha >= _OPAQUE:
                weight = sums[3][x]
                out[at : at + 4] = bytes(
                    (
                        round(sums[0][x] / weight),
                        round(sums[1][x] / weight),
                        round(sums[2][x] / weight),
                        255,
                    )
                )
            at += 4
    return Picture(width, height, bytes(out))


def _spans(source: int, size: int) -> list[tuple[int, int]]:
    """The source pixels each of ``size`` covers along an axis of
    ``source``: one when growing, the block when shrinking."""
    return [
        (start, max(start + 1, (n + 1) * source // size))
        for n in range(size)
        for start in (n * source // size,)
    ]


def _averaged(channel: list[float], spans: list[tuple[int, int]]) -> list[float]:
    return [
        channel[start] if end - start == 1 else sum(channel[start:end]) / (end - start)
        for start, end in spans
    ]


def placed(picture: Picture, spec: LayerSpec, settings: Settings) -> Picture:
    """The whole layer of ``spec`` with ``picture`` set on it as
    ``settings`` say, transparent where it is not: scaled, its top-left at
    the cell ``settings.left``, ``settings.top``, and repeated across the
    whole width or down the whole height, in step with that place."""
    width, height = placed_size(picture, settings)
    picture = scaled(picture, width, height)
    xs = copies(settings.left * CELL, width, spec.width, settings.repeat_across)
    ys = copies(settings.top * CELL, height, spec.height, settings.repeat_down)
    stride = spec.width * 4
    out = bytearray(spec.height * stride)
    source = picture.rgba
    for y0 in ys:
        for y in range(max(0, -y0), min(height, spec.height - y0)):
            line = source[y * width * 4 : (y + 1) * width * 4]
            row = (y0 + y) * stride
            for x0 in xs:
                first, last = max(0, -x0), min(width, spec.width - x0)
                if first < last:
                    at = row + (x0 + first) * 4
                    out[at : at + (last - first) * 4] = line[first * 4 : last * 4]
    return Picture(spec.width, spec.height, bytes(out))


def placed_size(picture: Picture, settings: Settings) -> tuple[int, int]:
    """The size ``picture`` is scaled to as ``settings`` say."""
    return settings.width or picture.width, settings.height or picture.height


def copies(start: int, size: int, total: int, repeat: bool) -> list[int]:
    """Where copies of something ``size`` long start along an axis
    ``total`` long: ``start`` alone, or every step of ``size`` from it both
    ways."""
    if not repeat:
        return [start]
    first = start - (start + size - 1) // size * size
    return list(range(first, total, size))


class Alignment(Enum):
    """Where on the layer a picture is aligned: its place across and its
    place down, each 0 for the start, 1 the middle and 2 the end."""

    TOP_LEFT = (0, 0)
    TOP_CENTER = (1, 0)
    TOP_RIGHT = (2, 0)
    MIDDLE_LEFT = (0, 1)
    MIDDLE_CENTER = (1, 1)
    MIDDLE_RIGHT = (2, 1)
    BOTTOM_LEFT = (0, 2)
    BOTTOM_CENTER = (1, 2)
    BOTTOM_RIGHT = (2, 2)


def aligned(
    alignment: Alignment, spec: LayerSpec, width: int, height: int
) -> tuple[int, int]:
    """The left and top cell at which a picture ``width`` by ``height``
    pixels sits on ``spec``'s layer as ``alignment`` says: the cell at or
    before the pixel place, so the picture stays inside the layer and an
    end alignment may leave a gap of under a cell; on an axis where it is
    at least as long as the layer, 0."""
    across, down = alignment.value
    return (
        _offset(across, spec.width, width),
        _offset(down, spec.height, height),
    )


def _offset(place: int, layer: int, size: int) -> int:
    room = max(0, layer - size)
    return (0, room // 2, room)[place] // CELL


# -- color ------------------------------------------------------------------------


def matched(canvas: Picture, rows: Sequence[Row], dither: bool) -> list[Cell]:
    """Each 16x16 cell of ``canvas``, row-major: the one of ``rows`` whose
    nearest colors differ least from its opaque pixels in total, the lowest
    value among equals, and each pixel the nearest color of that row
    (indexes 1 up; transparent pixels 0). Colors are compared at the
    console's 15 bits. With ``dither``, each pixel is moved by the 4x4
    Bayer matrix at its place in the layer before it is matched; the row is
    chosen undithered. A fully transparent cell takes the lowest value."""
    return _matched(_read(canvas), rows, dither)


class _Read(NamedTuple):
    """A cell of the canvas as matching reads it: its top-left pixel, its
    pixels' RGBA values, each one's 15-bit color (-1 for transparent), and
    how many pixels have each 15-bit color."""

    left: int
    top: int
    pixels: list[int]
    keys: list[int]
    counts: Counter[int]


def _read(canvas: Picture) -> list[_Read]:
    """Each 16x16 cell of ``canvas``, row-major."""
    width = canvas.width
    values = array("I")
    values.frombytes(canvas.rgba)
    if sys.byteorder == "big":
        values.byteswap()
    cells = []
    for top in range(0, canvas.height, CELL):
        for left in range(0, width, CELL):
            pixels = [
                values[at]
                for y in range(top, top + CELL)
                for at in range(y * width + left, y * width + left + CELL)
            ]
            keys = [_key(value) if value >= 0x80000000 else -1 for value in pixels]
            counts = Counter(key for key in keys if key >= 0)
            cells.append(_Read(left, top, pixels, keys, counts))
    return cells


def _matched(read: Sequence[_Read], rows: Sequence[Row], dither: bool) -> list[Cell]:
    order = sorted(rows, key=_value)
    nearest = [_Nearest(row) for row in order]
    cells = []
    blank = bytes(CELL * CELL)
    for left, top, pixels, keys, counts in read:
        if not counts:
            cells.append(Cell(order[0].value, blank, 0))
            continue
        best = _best(counts, nearest)
        chosen = nearest[best]
        if dither:
            indexes, error = _dithered(pixels, keys, chosen, left, top)
        else:
            indexes = bytes(chosen.index(key) if key >= 0 else 0 for key in keys)
            error = _error(counts, chosen)
        cells.append(Cell(order[best].value, indexes, error))
    return cells


def _error(counts: Counter[int], nearest: _Nearest) -> int:
    """The summed error of ``counts``' pixels in ``nearest``'s row."""
    return sum(nearest.error(key) * count for key, count in counts.items())


def _best(counts: Counter[int], nearest: Sequence[_Nearest]) -> int:
    """Which of ``nearest`` draws ``counts``' pixels with the least error,
    the first among equals."""
    errors = [_error(counts, one) for one in nearest]
    return min(range(len(nearest)), key=errors.__getitem__)


def _value(row: Row) -> int:
    return row.value


def _key(value: int) -> int:
    """An opaque RGBA value as its 15-bit color."""
    return (
        _FIVE[(value & 0xFF) + _PAD] << 10
        | _FIVE[(value >> 8 & 0xFF) + _PAD] << 5
        | _FIVE[(value >> 16 & 0xFF) + _PAD]
    )


def _dithered(
    pixels: list[int], keys: list[int], chosen: _Nearest, left: int, top: int
) -> tuple[bytes, int]:
    """A cell's indexes in ``chosen``'s row, each opaque pixel moved by
    :data:`BAYER` at its place first, and their error from the pixels as
    they were."""
    out = bytearray(len(pixels))
    error = 0
    for at, value in enumerate(pixels):
        key = keys[at]
        if key < 0:
            continue
        x, y = left + at % CELL, top + at // CELL
        offset = _OFFSETS[(y & 3) << 2 | (x & 3)] + _PAD
        moved = (
            _FIVE[(value & 0xFF) + offset] << 10
            | _FIVE[(value >> 8 & 0xFF) + offset] << 5
            | _FIVE[(value >> 16 & 0xFF) + offset]
        )
        index = chosen.index(moved)
        out[at] = index
        error += chosen.distance(key, index)
    return bytes(out), error


class _Nearest:
    """A row's nearest color to each 15-bit color, worked out once."""

    def __init__(self, row: Row) -> None:
        self.colors = row.colors
        self._found: dict[int, tuple[int, int]] = {}

    def _find(self, key: int) -> tuple[int, int]:
        found = self._found.get(key)
        if found is None:
            color = _color(key)
            found = min(
                (
                    (redmean(color, self.colors[n]), n)
                    for n in range(1, len(self.colors))
                ),
            )
            found = self._found[key] = (found[1], found[0])
        return found

    def index(self, key: int) -> int:
        return self._find(key)[0]

    def error(self, key: int) -> int:
        return self._find(key)[1]

    def distance(self, key: int, index: int) -> int:
        return redmean(_color(key), self.colors[index])


def _color(key: int) -> Color:
    return _EIGHT[key >> 10], _EIGHT[key >> 5 & 0x1F], _EIGHT[key & 0x1F]


# -- a palette made ---------------------------------------------------------------


def made_rows(canvas: Picture, spec: LayerSpec, rows: Sequence[Row]) -> tuple[Row, ...]:
    """``rows``, by value, with colors made to draw ``canvas``: each cell
    that draws a pixel is given a row by a median cut of the cells' mean
    colors, each row's colors are reduced from its cells' pixels, and each
    cell is given the row that then draws it best, until that settles or
    :data:`MAKE_ROUNDS` have run. A row whose cells have no more colors
    than ``spec.colors`` gets them exactly; one with more, a median cut
    refined by k-means (:data:`REFINE_PASSES`), by
    :func:`~shiny_egg.graphics_png.redmean`. Every color is a 15-bit one,
    each kept at an index of the row already holding it, and an index left
    over keeps the row's color, as does color 0 and a row no cell takes.
    Deterministic."""
    return _made(_read(canvas), spec, rows)


def _made(
    read: Sequence[_Read], spec: LayerSpec, rows: Sequence[Row]
) -> tuple[Row, ...]:
    order = sorted(rows, key=_value)
    drawn = [cell.counts for cell in read if cell.counts]
    if not drawn:
        return tuple(order)
    assignment = _split(drawn, len(order))
    made = order
    for _ in range(MAKE_ROUNDS):
        merged: list[Counter[int]] = [Counter() for _ in order]
        for counts, at in zip(drawn, assignment, strict=True):
            merged[at].update(counts)
        made = [
            _fitted(counts, row, spec.colors) if counts else row
            for counts, row in zip(merged, order, strict=True)
        ]
        nearest = [_Nearest(row) for row in made]
        again = [_best(counts, nearest) for counts in drawn]
        if again == assignment:
            break
        assignment = again
    return tuple(made)


def _split(drawn: Sequence[Counter[int]], count: int) -> list[int]:
    """A group of ``count`` for each of ``drawn``'s cells: a median cut of
    their mean colors, each weighed by its pixels, the group whose means
    spread widest split at the weighted median of that channel, the lower
    half first, until there are ``count`` groups or none can be split."""
    means = []
    for counts in drawn:
        total = sum(counts.values())
        means.append(
            (
                tuple(
                    sum((key >> shift & 0x1F) * n for key, n in counts.items())
                    * 64
                    // total
                    for shift in (10, 5, 0)
                ),
                total,
            )
        )
    groups = [list(range(len(drawn)))]
    while len(groups) < count:
        widest = None
        for at, group in enumerate(groups):
            spread = max(
                (
                    max(means[cell][0][channel] for cell in group)
                    - min(means[cell][0][channel] for cell in group),
                    -channel,
                )
                for channel in range(3)
            )
            if spread[0] > 0 and (widest is None or spread[0] > widest[0]):
                widest = (spread[0], -spread[1], at)
        if widest is None:
            break
        _, channel, at = widest
        group = sorted(groups[at], key=lambda cell: (means[cell][0][channel], cell))
        cut_at = _halved([means[cell][1] for cell in group])
        groups[at : at + 1] = [group[:cut_at], group[cut_at:]]
    assignment = [0] * len(drawn)
    for at, group in enumerate(groups):
        for cell in group:
            assignment[cell] = at
    return assignment


def _halved(weights: Sequence[int]) -> int:
    """Where a run of two or more, weighing ``weights``, is cut at its
    weighted median: the first index past it, so neither half is empty."""
    half = sum(weights) / 2
    held = 0
    for at, weight in enumerate(weights[:-1], 1):
        held += weight
        if held >= half:
            return at
    return len(weights) - 1


def _fitted(counts: Counter[int], row: Row, colors: int) -> Row:
    """``row`` with colors that draw ``counts``' pixels: exactly where
    they have no more than ``colors``, else reduced (:func:`_reduced`)."""
    found = (
        [_color(key) for key in sorted(counts)]
        if len(counts) <= colors
        else _reduced(counts, colors)
    )
    return Row(row.value, _placed(found, row.colors))


def _placed(found: Sequence[Color], given: Sequence[Color]) -> tuple[Color, ...]:
    """``given`` with ``found`` among its colors past 0: each one it holds
    already kept at the first index holding it, the others at the lowest
    indexes left, the rest of ``given`` kept."""
    out = list(given)
    free = list(range(1, len(given)))
    rest = []
    for color in found:
        at = next((n for n in free if given[n] == color), None)
        if at is None:
            rest.append(color)
        else:
            free.remove(at)
    for color, at in zip(rest, free, strict=False):
        out[at] = color
    return tuple(out)


def _reduced(counts: Counter[int], colors: int) -> list[Color]:
    """``colors`` 15-bit colors that draw ``counts``' pixels: a median cut
    of the colors weighed by their pixels, then k-means passes by
    :func:`~shiny_egg.graphics_png.redmean`, each center the nearest 15-bit
    color to its pixels' mean."""
    items = sorted((*_color(key), count) for key, count in counts.items())
    boxes = [items]
    while len(boxes) < colors:
        widest = None
        for at, box in enumerate(boxes):
            if len(box) < 2:
                continue
            spread, channel = max(
                (max(one[c] for one in box) - min(one[c] for one in box), -c)
                for c in range(3)
            )
            if widest is None or spread > widest[0]:
                widest = (spread, -channel, at)
        if widest is None:
            break
        _, channel, at = widest
        box = sorted(boxes[at], key=lambda one: (one[channel], one))
        cut_at = _halved([one[3] for one in box])
        boxes[at : at + 1] = [box[:cut_at], box[cut_at:]]
    centers = [_mean(box) for box in boxes]
    for _ in range(REFINE_PASSES):
        sums = [[0, 0, 0, 0] for _ in centers]
        for red, green, blue, count in items:
            best, least = 0, -1
            for at, (r, g, b) in enumerate(centers):
                # graphics_png.redmean, inlined for speed.
                mean = (red + r) >> 1
                dr, dg, db = red - r, green - g, blue - b
                distance = (
                    ((512 + mean) * dr * dr >> 8)
                    + 4 * dg * dg
                    + ((767 - mean) * db * db >> 8)
                )
                if least < 0 or distance < least:
                    best, least = at, distance
            held = sums[best]
            held[0] += red * count
            held[1] += green * count
            held[2] += blue * count
            held[3] += count
        moved = [
            _averaged_color(held[:3], held[3]) if held[3] else center
            for held, center in zip(sums, centers, strict=True)
        ]
        if moved == centers:
            break
        centers = moved
    return centers


def _mean(box: Sequence[tuple[int, int, int, int]]) -> Color:
    """The 15-bit color nearest the mean of ``box``'s colors, each
    ``(red, green, blue, count)``, weighed by count."""
    return _averaged_color(
        [sum(one[c] * one[3] for one in box) for c in range(3)],
        sum(one[3] for one in box),
    )


def _averaged_color(sums: Sequence[int], total: int) -> Color:
    """The 15-bit color nearest channels summed to ``sums`` over ``total``
    pixels."""
    red, green, blue = (
        _EIGHT[_FIVE[(2 * value + total) // (2 * total) + _PAD]] for value in sums
    )
    return red, green, blue


# -- characters -------------------------------------------------------------------


def cut(cells: Sequence[Cell]) -> tuple[list[CellPixels], list[Word]]:
    """The distinct cells of ``cells``, each kept once in the orientation
    first seen, and a word a cell: which it draws and how it is flipped,
    with its row's value. Two cells are one when one is the other flipped
    either way or both; the row is not part of it."""
    distinct: list[CellPixels] = []
    held: dict[CellPixels, int] = {}
    words: list[Word] = []
    for cell in cells:
        pixels = cell.pixels
        for h_flip, v_flip in ORIENTATIONS:
            stored = oriented(pixels, h_flip, v_flip)
            if stored in held:
                words.append((held[stored], h_flip, v_flip, cell.value))
                break
        else:
            held[pixels] = len(distinct)
            distinct.append(pixels)
            words.append((held[pixels], False, False, cell.value))
    return distinct, words


def tilemap(
    words: Sequence[Word], tiles: Sequence[int], spec: LayerSpec, front: bool = False
) -> bytes:
    """The layer's tilemap file: a little-endian word a cell, row-major,
    ``vhopppcc cccccccc``, priority 1 where ``front``, else 0."""
    return struct.pack(
        f"<{len(words)}H",
        *(
            tiles[cell]
            | value << PALETTE_SHIFT
            | front * PRIORITY
            | h_flip * H_FLIP
            | v_flip * V_FLIP
            for cell, h_flip, v_flip, value in words
        ),
    )


# -- the whole run ----------------------------------------------------------------


def convert(
    picture: Picture,
    spec: LayerSpec,
    rows: Sequence[Row],
    settings: Settings,
    reserved: Collection[int] = frozenset(),
) -> Result:
    """``picture`` made ``spec``'s layer under ``rows`` as ``settings``
    say, or under rows made from it (:func:`made_rows`) where they ask, at
    ``settings.detail``; where the cells do not fit then and
    ``settings.fit`` asks, at the highest Detail below it at which they
    do, or 0. No character is laid at a tile number of ``reserved``, which
    the layer's count of characters leaves out. Past the layer's characters
    the result says so and holds no files."""
    canvas = placed(picture, spec, settings)
    read = _read(canvas)
    if settings.make_palette:
        rows = _made(read, spec, rows)
    reserved = spec.held(reserved)
    attempts = _Attempts(
        _matched(read, rows, settings.dither), read, rows, spec, reserved
    )
    made = attempts.at(settings.detail)
    if settings.fit and not isinstance(made.packed, Laid):
        made = attempts.fitted(settings.detail)
    cells, distinct, words, packed = made.cells, made.distinct, made.words, made.packed
    opaque = sum(CELL * CELL - cell.pixels.count(0) for cell in cells)
    fits = isinstance(packed, Laid)
    report = Report(
        len(distinct),
        packed.characters if fits else packed.needed,
        spec.characters - len(reserved),
        fits,
        made.detail,
        sum(cell.error for cell in cells) / opaque if opaque else 0.0,
    )
    return Result(
        report,
        packed.sheets if fits else None,
        tilemap(_stored(words, packed.flips), packed.tiles, spec, settings.front)
        if fits
        else None,
        _indexed(cells, spec),
        tuple(cell.value for cell in cells),
        tuple(rows),
        spec,
    )


class _Attempt(NamedTuple):
    """The layer made at one Detail: its cells as drawn, the distinct ones
    and the words naming them, and how they pack."""

    detail: int
    cells: list[Cell]
    distinct: list[CellPixels]
    words: list[Word]
    packed: Laid | TooMany


class _Attempts:
    """The matched ``cells`` made at any Detail, packed clear of
    ``reserved``, each set of merges made
    once, the likeness of the distinct cells worked out the first time a
    Detail below :data:`~shiny_egg.image_import_detail.LOSSLESS` is
    asked."""

    def __init__(
        self,
        cells: list[Cell],
        read: Sequence[_Read],
        rows: Sequence[Row],
        spec: LayerSpec,
        reserved: frozenset[int],
    ) -> None:
        self.cells, self.read, self.spec = cells, read, spec
        self.reserved = reserved
        self.rows = {row.value: row.colors for row in rows}
        self.distinct, self.words = cut(cells)
        self._likeness: Likeness | None = None
        self._made: dict[int, _Attempt] = {}
        self._redrawn_cells: dict[tuple[int, int, int], Cell] = {}
        self._errors: dict[tuple[int, int, int], int] = {}

    @property
    def likeness(self) -> Likeness:
        if self._likeness is None:
            uses = [Counter() for _ in self.distinct]
            for cell, _, _, value in self.words:
                uses[cell][value] += 1
            self._likeness = Likeness(self.distinct, uses, self.rows)
        return self._likeness

    def _merged(self, detail: int) -> int:
        """How many merges ``detail`` makes."""
        if detail == LOSSLESS:
            return 0
        return self.likeness.within(tolerance(detail))

    def at(self, detail: int) -> _Attempt:
        merged = self._merged(detail)
        made = self._made.get(merged)
        if made is None:
            made = self._made[merged] = self._make(merged)
        return made._replace(detail=detail)

    def fits(self, detail: int) -> bool:
        """Whether the cells fit at ``detail``: without packing them where
        they are no more than the packer's blocks hold."""
        merged = self._merged(detail)
        if len(self.distinct) - merged <= blocks_held(self.spec, self.reserved):
            return True
        return isinstance(self.at(detail).packed, Laid)

    def _make(self, merged: int) -> _Attempt:
        if merged == 0:
            cells, distinct, words = self.cells, self.distinct, self.words
        else:
            cells = self._redrawn(self.likeness.groups(merged))
            distinct, words = cut(cells)
        return _Attempt(
            LOSSLESS, cells, distinct, words, pack(distinct, self.spec, self.reserved)
        )

    def _redrawn(self, drawn: Sequence[tuple[int, int]]) -> list[Cell]:
        """The matched cells, each whose distinct cell another draws drawn
        by that one as its word flips it, its error from the picture."""
        out = []
        for at, (cell, (number, h_flip, v_flip, value)) in enumerate(
            zip(self.cells, self.words, strict=True)
        ):
            by, turn = drawn[number]
            if by == number:
                out.append(cell)
                continue
            key = (at, by, turn)
            made = self._redrawn_cells.get(key)
            if made is None:
                pixels = oriented(
                    oriented(self.distinct[by], *ORIENTATIONS[turn]), h_flip, v_flip
                )
                made = self._redrawn_cells[key] = Cell(
                    value, pixels, self._error(self.read[at].keys, pixels, value)
                )
            out.append(made)
        return out

    def _error(self, keys: Sequence[int], pixels: CellPixels, value: int) -> int:
        """The summed error of drawing the picture's 15-bit colors ``keys``
        with ``pixels`` in row ``value``'s colors."""
        errors, colors = self._errors, self.rows[value]
        total = 0
        for key, index in zip(keys, pixels, strict=True):
            if key >= 0:
                found = errors.get((key, value, index))
                if found is None:
                    found = errors[key, value, index] = redmean(
                        _color(key), colors[index]
                    )
                total += found
        return total

    def fitted(self, below: int) -> _Attempt:
        """The highest Detail under ``below`` whose cells fit, or 0 where
        none does: a lower Detail never keeps more cells, so a search by
        halves."""
        if not self.fits(0):
            return self.at(0)
        bottom, top = 0, below
        while top - bottom > 1:
            middle = (bottom + top) // 2
            if self.fits(middle):
                bottom = middle
            else:
                top = middle
        return self.at(bottom)


def _stored(words: Sequence[Word], flips: Sequence[tuple[bool, bool]]) -> list[Word]:
    """``words`` with the flips each cell is stored with added to theirs."""
    return [
        (cell, h_flip != flips[cell][0], v_flip != flips[cell][1], value)
        for cell, h_flip, v_flip, value in words
    ]


def _indexed(cells: Sequence[Cell], spec: LayerSpec) -> bytes:
    """The cells' pixels laid back into the layer, row-major."""
    out = bytearray(spec.width * spec.height)
    for number, cell in enumerate(cells):
        left = number % spec.cells_wide * CELL
        top = number // spec.cells_wide * CELL
        for y in range(CELL):
            at = (top + y) * spec.width + left
            out[at : at + CELL] = cell.pixels[y * CELL : (y + 1) * CELL]
    return bytes(out)


def rendered(result: Result) -> Picture:
    """``result``'s layer as the game draws it: each cell's indexes in its
    row's colors, index 0 transparent."""
    spec = result.spec
    colors = {
        row.value: [b"\0\0\0\0"] + [bytes((*color, 255)) for color in row.colors[1:]]
        for row in result.rows
    }
    width = spec.width
    canvas = result.canvas
    lines = []
    for y in range(spec.height):
        start = y * width
        cell_row = y // CELL * spec.cells_wide
        line = []
        for column in range(spec.cells_wide):
            table = colors[result.values[cell_row + column]]
            at = start + column * CELL
            line.extend(table[index] for index in canvas[at : at + CELL])
        lines.append(b"".join(line))
    return Picture(width, spec.height, b"".join(lines))


#: What runs the engine for the dialog: :func:`convert`'s arguments in, the
#: result and its layer drawn out. :func:`convert_drawn` runs it here,
#: :class:`shiny_egg.image_import_child.Converter` in a child process.
type Engine = Callable[
    [Picture, LayerSpec, Sequence[Row], Settings, Collection[int]],
    tuple[Result, Picture],
]


def convert_drawn(
    picture: Picture,
    spec: LayerSpec,
    rows: Sequence[Row],
    settings: Settings,
    reserved: Collection[int] = frozenset(),
) -> tuple[Result, Picture]:
    """:func:`convert`'s run, and the layer it makes as the game draws it
    (:func:`rendered`)."""
    result = convert(picture, spec, rows, settings, reserved)
    return result, rendered(result)
