"""Pixel editing: the pictures the tools paint, their geometry, and a
rectangle of pixels on its own.

Two surfaces, one :class:`PixelSurface` to the tools:

- A :class:`Surface` is a file's picture exactly as
  :func:`shiny_egg.graphics.picture` hands it: ``width`` x ``height`` color
  indices, one byte a pixel, rows top to bottom, at the layout's width, and
  the number of colors the layout holds. It carries no palette: a palette is
  never a fact about a file (``docs/editor/graphics.md``).
- A :class:`TiledSurface` is a rectangle of 8x8 cells (:class:`Cell`), each
  drawing a **tile** -- a key into one store of 64-index pictures -- through
  its own flips and palette row, as an area of the level draws the graphics
  files' characters (:mod:`shiny_egg.layer_area`). The tile is kept once, so
  painting a pixel of one cell paints every cell that draws that tile. A cell
  with no tile shows pixels of its own and takes no paint. The store may
  hold tiles no cell draws: a surface laid out anew over other cells
  (:meth:`TiledSurface.rearranged`) keeps every tile it held.

The shape tools return **coordinates**, never pixels (:func:`line`,
:func:`rect_outline`, :func:`rect_filled`, :func:`ellipse_outline`,
:func:`ellipse_filled`, :func:`flood_fill`, :func:`matching`); the caller
pairs them with the pen and hands the pairs to :meth:`Surface.painted`.
That is what makes the selection one rule -- it clips the coordinates
before they reach the surface -- and keeps the fill's walk apart from the
write, so a fill of the color already there paints nothing and costs no
step.

**A surface is immutable, and every operation returns a new one or
``self``**, so :class:`shiny_egg.history.History` recognises a no-op by
identity. Qt-free; ``docs/editor/pixel-editor.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Protocol

from shiny_egg.graphics_png import Color, nearest_index

__all__ = [
    "Cell",
    "Coord",
    "PixelSurface",
    "Region",
    "Surface",
    "TiledSurface",
    "ellipse_filled",
    "ellipse_outline",
    "flood_fill",
    "line",
    "matched",
    "matching",
    "rect_filled",
    "rect_outline",
]

Coord = tuple[int, int]

#: A tiled surface's cell side in pixels, its pixels, and the colors of one
#: palette row: the level's 4bpp characters.
TILE_SIDE = 8
TILE_PIXELS = TILE_SIDE * TILE_SIDE
ROW_COLORS = 16


# -- the shapes ----------------------------------------------------------------


def line(x0: int, y0: int, x1: int, y1: int) -> list[Coord]:
    """Every pixel on the segment from ``(x0, y0)`` to ``(x1, y1)``, both
    ends included -- Bresenham's, which is also what joins one pencil sample
    to the next so a fast stroke leaves no gaps."""
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    pixels: list[Coord] = []
    while True:
        pixels.append((x0, y0))
        if x0 == x1 and y0 == y1:
            return pixels
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def _bounds(x0: int, y0: int, x1: int, y1: int) -> tuple[int, int, int, int]:
    """A drag's two corners as ``(left, top, right, bottom)``."""
    if x0 > x1:
        x0, x1 = x1, x0
    if y0 > y1:
        y0, y1 = y1, y0
    return x0, y0, x1, y1


def rect_outline(x0: int, y0: int, x1: int, y1: int) -> list[Coord]:
    """The one-pixel border of the rectangle the drag spans, corners in."""
    x0, y0, x1, y1 = _bounds(x0, y0, x1, y1)
    pixels: list[Coord] = []
    for x in range(x0, x1 + 1):
        pixels.append((x, y0))
        if y1 != y0:
            pixels.append((x, y1))
    for y in range(y0 + 1, y1):
        pixels.append((x0, y))
        if x1 != x0:
            pixels.append((x1, y))
    return pixels


def rect_filled(x0: int, y0: int, x1: int, y1: int) -> list[Coord]:
    """Every pixel inside and on the rectangle the drag spans."""
    x0, y0, x1, y1 = _bounds(x0, y0, x1, y1)
    return [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]


def ellipse_outline(x0: int, y0: int, x1: int, y1: int) -> list[Coord]:
    """The ellipse inscribed in the drag's box, one pixel thick.

    Zingl's integer bounding-box ellipse: it takes the box's corners rather
    than a centre and two radii, so an even or odd extent and a box one
    pixel thin all come out right without a fractional centre.
    """
    x0, y0, x1, y1 = _bounds(x0, y0, x1, y1)
    a = x1 - x0
    b = y1 - y0
    b1 = b & 1
    dx = 4 * (1 - a) * b * b
    dy = 4 * (b1 + 1) * a * a
    err = dx + dy + b1 * a * a
    y0 += (b + 1) // 2
    y1 = y0 - b1
    a8 = 8 * a * a
    b8 = 8 * b * b
    pixels: list[Coord] = []
    while x0 <= x1:
        pixels.append((x1, y0))
        pixels.append((x0, y0))
        pixels.append((x0, y1))
        pixels.append((x1, y1))
        e2 = 2 * err
        if e2 <= dy:
            y0 += 1
            y1 -= 1
            dy += a8
            err += dy
        if e2 >= dx or 2 * err > dy:
            x0 += 1
            x1 -= 1
            dx += b8
            err += dx
    # A flat ellipse stops the loop early; walk the tips it left.
    while y0 - y1 <= b:
        pixels.append((x0 - 1, y0))
        pixels.append((x1 + 1, y0))
        y0 += 1
        pixels.append((x0 - 1, y1))
        pixels.append((x1 + 1, y1))
        y1 -= 1
    return pixels


def ellipse_filled(x0: int, y0: int, x1: int, y1: int) -> list[Coord]:
    """The filled ellipse: each scanline from the outline's leftmost pixel
    on that row to its rightmost, so the fill sits exactly inside the same
    curve :func:`ellipse_outline` draws."""
    spans: dict[int, tuple[int, int]] = {}
    for x, y in ellipse_outline(x0, y0, x1, y1):
        lo, hi = spans.get(y, (x, x))
        spans[y] = (min(lo, x), max(hi, x))
    pixels: list[Coord] = []
    for y, (lo, hi) in spans.items():
        pixels.extend((x, y) for x in range(lo, hi + 1))
    return pixels


def flood_fill(
    surface: PixelSurface,
    x: int,
    y: int,
    bounds: tuple[int, int, int, int] | None = None,
) -> list[Coord]:
    """Every pixel of the 4-connected region of ``surface`` that shows the
    index under ``(x, y)``.

    A scanline seed fill -- spans rather than a pixel a call, so a flat
    region the size of the picture cannot blow the stack. It reads and
    returns; the caller paints, which is what lets a fill be one step and a
    fill in the color already there be none.

    ``bounds`` -- ``(left, top, right, bottom)``, inclusive -- confines the
    walk: a selection is the fill's edge, so a region that leaves the box and
    comes back does not drag the outside in, and a seed outside the box fills
    nothing.
    """
    w, h = surface.width, surface.height
    x0, y0, x1, y1 = bounds if bounds is not None else (0, 0, w - 1, h - 1)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w - 1, x1), min(h - 1, y1)
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return []
    picture = surface.pixels
    target = picture[y * w + x]
    visited = bytearray(w * h)
    pixels: list[Coord] = []
    stack: list[Coord] = [(x, y)]
    while stack:
        sx, sy = stack.pop()
        if visited[sy * w + sx]:
            continue
        line_at = sy * w
        left = sx
        while (
            left > x0
            and not visited[line_at + left - 1]
            and picture[line_at + left - 1] == target
        ):
            left -= 1
        right = sx
        while (
            right < x1
            and not visited[line_at + right + 1]
            and picture[line_at + right + 1] == target
        ):
            right += 1
        for px in range(left, right + 1):
            visited[line_at + px] = 1
            pixels.append((px, sy))
        for px in range(left, right + 1):
            for ny in (sy - 1, sy + 1):
                if (
                    y0 <= ny <= y1
                    and not visited[ny * w + px]
                    and picture[ny * w + px] == target
                ):
                    stack.append((px, ny))
    return pixels


def matching(
    surface: PixelSurface,
    index: int,
    bounds: tuple[int, int, int, int] | None = None,
) -> list[Coord]:
    """Every pixel of ``surface`` that shows ``index``, inside ``bounds`` --
    ``(left, top, right, bottom)``, inclusive -- where given."""
    w, h = surface.width, surface.height
    x0, y0, x1, y1 = bounds if bounds is not None else (0, 0, w - 1, h - 1)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w - 1, x1), min(h - 1, y1)
    picture = surface.pixels
    return [
        (x, y)
        for y in range(y0, y1 + 1)
        for x in range(x0, x1 + 1)
        if picture[y * w + x] == index
    ]


# -- a rectangle of pixels on its own ------------------------------------------


@dataclass(frozen=True)
class Region:
    """A ``width`` x ``height`` rectangle of color indices, row by row: what
    a selection lifts off the surface, and what a paste puts back."""

    width: int
    height: int
    pixels: bytes

    def __post_init__(self) -> None:
        if len(self.pixels) != self.width * self.height:
            raise ValueError(
                f"a {self.width}x{self.height} region is {self.width * self.height} "
                f"pixels, not {len(self.pixels)}"
            )

    def rows(self) -> list[bytes]:
        w = self.width
        return [self.pixels[y * w : (y + 1) * w] for y in range(self.height)]

    def flipped_h(self) -> Region:
        return Region(self.width, self.height, b"".join(r[::-1] for r in self.rows()))

    def flipped_v(self) -> Region:
        return Region(self.width, self.height, b"".join(reversed(self.rows())))

    def transposed(self) -> Region:
        rows = self.rows()
        return Region(
            self.height,
            self.width,
            bytes(rows[y][x] for x in range(self.width) for y in range(self.height)),
        )

    def rotated_cw(self) -> Region:
        return self.flipped_v().transposed()

    def rotated_ccw(self) -> Region:
        return self.flipped_h().transposed()


def matched(
    rows: Sequence[bytes], palette: Sequence[Color], color_0_drawn: bool = False
) -> Region:
    """A picture from anywhere, RGBA scanlines, as indices of ``palette``: a
    fully transparent pixel color 0, any other the nearest color by redmean
    from color 1 up, whatever color 0 is -- or from color 0 up where
    ``color_0_drawn``, color 0 being a color the game draws."""
    width = len(rows[0]) // 4
    first = 0 if color_0_drawn else 1
    nearest: dict[Color, int] = {}
    out = bytearray()
    for line in rows:
        for x in range(0, width * 4, 4):
            red, green, blue, alpha = line[x : x + 4]
            out.append(
                0
                if alpha == 0
                else nearest_index((red, green, blue), palette, nearest, first)
            )
    return Region(width, len(rows), bytes(out))


# -- the surface ---------------------------------------------------------------


@dataclass(frozen=True)
class Surface:
    """A file's picture: ``width`` x ``height`` indices below ``colors``."""

    width: int
    height: int
    colors: int
    pixels: bytes

    def __post_init__(self) -> None:
        if len(self.pixels) != self.width * self.height:
            raise ValueError(
                f"a {self.width}x{self.height} surface is "
                f"{self.width * self.height} pixels, not {len(self.pixels)}"
            )

    def contains(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def get(self, x: int, y: int) -> int:
        """The color index at ``(x, y)``."""
        return self.pixels[y * self.width + x]

    def region(self, x: int, y: int, width: int, height: int) -> Region:
        """The rectangle at ``(x, y)`` as its own picture; what falls outside
        the surface is index 0."""
        out = bytearray(width * height)
        left, right = max(x, 0), min(x + width, self.width)
        if left < right:
            for py in range(max(y, 0), min(y + height, self.height)):
                at = py * self.width
                to = (py - y) * width + left - x
                out[to : to + right - left] = self.pixels[at + left : at + right]
        return Region(width, height, bytes(out))

    def _check(self, index: int) -> None:
        if not 0 <= index < self.colors:
            raise ValueError(
                f"index {index} is past this picture's {self.colors} colors"
            )

    def painted(self, strokes: Iterable[tuple[int, int, int]]) -> Surface:
        """This surface with each ``(x, y, index)`` written; a pixel off the
        surface is left alone. ``self`` when nothing changed. An index past
        :attr:`colors` is a caller's mistake and raises."""
        out = bytearray(self.pixels)
        w = self.width
        for x, y, index in strokes:
            self._check(index)
            if 0 <= x < w and 0 <= y < self.height:
                out[y * w + x] = index
        return self._with(out)

    def filled(self, pixels: Iterable[Coord], index: int) -> Surface:
        """Every pixel of ``pixels`` painted ``index``."""
        self._check(index)
        return self.painted((x, y, index) for x, y in pixels)

    def cleared(self, x: int, y: int, width: int, height: int) -> Surface:
        """The rectangle at ``(x, y)`` painted index 0 -- what a cut leaves."""
        return self.blitted(Region(width, height, bytes(width * height)), x, y)

    def blitted(self, region: Region, x: int, y: int) -> Surface:
        """``region`` laid down with its top-left at ``(x, y)``, clipped to
        the surface -- what a floating selection writes when it lands. An
        index past :attr:`colors` raises, as in :meth:`painted`."""
        if region.pixels:
            self._check(max(region.pixels))
        out = bytearray(self.pixels)
        w = region.width
        left, right = max(x, 0), min(x + w, self.width)
        if left < right:
            for py in range(max(y, 0), min(y + region.height, self.height)):
                at = (py - y) * w + left - x
                to = py * self.width
                out[to + left : to + right] = region.pixels[at : at + right - left]
        return self._with(out)

    def _with(self, out: bytearray) -> Surface:
        if out == self.pixels:
            return self
        return Surface(self.width, self.height, self.colors, bytes(out))


# -- what the tools paint --------------------------------------------------------


class PixelSurface(Protocol):
    """What :class:`shiny_egg.pixel_tools.Tools` paints: a picture of color
    indices that hands back a new surface, or itself, for every write."""

    @property
    def width(self) -> int: ...

    @property
    def height(self) -> int: ...

    @property
    def colors(self) -> int: ...

    @property
    def pixels(self) -> bytes:
        """The picture's indices, one byte a pixel, row by row."""
        ...

    def contains(self, x: int, y: int) -> bool: ...

    def get(self, x: int, y: int) -> int: ...

    def region(self, x: int, y: int, width: int, height: int) -> Region: ...

    def painted(self, strokes: Iterable[tuple[int, int, int]]) -> PixelSurface: ...

    def filled(self, pixels: Iterable[Coord], index: int) -> PixelSurface: ...

    def cleared(self, x: int, y: int, width: int, height: int) -> PixelSurface: ...

    def blitted(self, region: Region, x: int, y: int) -> PixelSurface: ...


# -- the tiled surface -----------------------------------------------------------


def flipped(pixels: bytes, x_flip: bool, y_flip: bool) -> bytes:
    """A tile's 64 indices mirrored across, down, or both."""
    rows = [pixels[at : at + TILE_SIDE] for at in range(0, TILE_PIXELS, TILE_SIDE)]
    if x_flip:
        rows = [row[::-1] for row in rows]
    if y_flip:
        rows.reverse()
    return b"".join(rows)


@dataclass(frozen=True)
class Cell:
    """One 8x8 cell of a :class:`TiledSurface`: the tile it draws, through
    which flips and which palette row; or, with ``tile`` ``None``, ``own``
    pixels it shows and takes no paint on. ``own`` is held as a tile is,
    before the flips."""

    tile: Hashable | None
    row: int
    x_flip: bool = False
    y_flip: bool = False
    own: bytes = field(default=bytes(TILE_PIXELS), repr=False)

    def local(self, lx: int, ly: int) -> int:
        """The offset in the tile of the cell's pixel ``(lx, ly)``, the
        flips taken back off."""
        if self.x_flip:
            lx = TILE_SIDE - 1 - lx
        if self.y_flip:
            ly = TILE_SIDE - 1 - ly
        return ly * TILE_SIDE + lx


@dataclass(frozen=True, eq=False)
class TiledSurface:
    """``columns`` x ``rows`` cells drawn out of ``tiles``, by key, each
    index below ``colors``, the colors a palette row of a cell holds.
    ``tiles`` is never written: a write hands back a surface holding a new
    store with the changed tiles replaced, and the same ``cells``."""

    columns: int
    rows: int
    cells: tuple[Cell, ...]
    tiles: Mapping[Hashable, bytes]
    colors: int = ROW_COLORS

    def __eq__(self, other: object) -> bool:
        """Equal in every field; ``cells`` are compared only where they are
        not the one tuple, as they are across a surface's writes."""
        if not isinstance(other, TiledSurface):
            return NotImplemented
        return (
            (self.columns, self.rows, self.colors)
            == (other.columns, other.rows, other.colors)
            and (self.cells is other.cells or self.cells == other.cells)
            and self.tiles == other.tiles
        )

    def __post_init__(self) -> None:
        wanted = self.columns * self.rows
        if len(self.cells) != wanted:
            raise ValueError(
                f"a {self.columns}x{self.rows} surface is {wanted} cells, "
                f"not {len(self.cells)}"
            )

    @property
    def width(self) -> int:
        return self.columns * TILE_SIDE

    @property
    def height(self) -> int:
        return self.rows * TILE_SIDE

    def contains(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def cell_at(self, x: int, y: int) -> Cell:
        """The cell pixel ``(x, y)`` is in."""
        return self.cells[y // TILE_SIDE * self.columns + x // TILE_SIDE]

    def cell_pixels(self, n: int) -> bytes:
        """Cell ``n``'s 64 indices as drawn: its tile, or its own, flipped."""
        return self._drawn(self.cells[n])

    def _drawn(self, cell: Cell) -> bytes:
        held = cell.own if cell.tile is None else self.tiles[cell.tile]
        return flipped(held, cell.x_flip, cell.y_flip)

    def get(self, x: int, y: int) -> int:
        cell = self.cell_at(x, y)
        held = cell.own if cell.tile is None else self.tiles[cell.tile]
        return held[cell.local(x % TILE_SIDE, y % TILE_SIDE)]

    @cached_property
    def pixels(self) -> bytes:
        """The picture's indices alone, whatever row each cell draws them
        in."""
        return self._composed(self._drawn)

    def paletted(self) -> bytes:
        """The picture as ``row * colors + index`` a pixel: an indexed image
        over every row's colors in order."""
        return self._composed(self._paletted_drawer())

    def paletted_region(self, x: int, y: int, width: int, height: int) -> bytes:
        """The rectangle at ``(x, y)`` as :meth:`paletted` draws it, read
        from the cells under it alone; what falls outside the surface is
        0."""
        return self._cropped(x, y, width, height, self._paletted_drawer())

    def _paletted_drawer(self) -> Callable[[Cell], bytes]:
        """A cell's pixels as drawn, each ``row * colors + index``."""
        tables: dict[int, bytes] = {}

        def drawn(cell: Cell) -> bytes:
            table = tables.get(cell.row)
            if table is None:
                base = cell.row * self.colors
                table = tables[cell.row] = bytes((base + i) & 0xFF for i in range(256))
            return self._drawn(cell).translate(table)

        return drawn

    def _composed(self, drawn: Callable[[Cell], bytes]) -> bytes:
        """The cells' ``drawn`` pixels laid out, a scanline at a time; a cell
        drawn alike as another is drawn once."""
        found: dict[Cell, tuple[bytes, ...]] = {}
        lines: list[bytes] = []
        for top in range(0, len(self.cells), self.columns):
            strip = []
            for cell in self.cells[top : top + self.columns]:
                rows = found.get(cell)
                if rows is None:
                    pixels = drawn(cell)
                    rows = found[cell] = tuple(
                        pixels[at : at + TILE_SIDE]
                        for at in range(0, TILE_PIXELS, TILE_SIDE)
                    )
                strip.append(rows)
            lines += map(b"".join, zip(*strip, strict=True))
        return b"".join(lines)

    def region(self, x: int, y: int, width: int, height: int) -> Region:
        """The rectangle at ``(x, y)`` as its own picture, a cell row at a
        time; what falls outside the surface is index 0."""
        return Region(width, height, self._cropped(x, y, width, height, self._drawn))

    def _cropped(
        self, x: int, y: int, width: int, height: int, drawn: Callable[[Cell], bytes]
    ) -> bytes:
        """The rectangle at ``(x, y)`` of the cells' ``drawn`` pixels, 0
        off the surface."""
        out = bytearray(width * height)
        for n, left, top, right, bottom in self._cells_under(x, y, width, height):
            pixels = drawn(self.cells[n])
            cx, cy = n % self.columns * TILE_SIDE, n // self.columns * TILE_SIDE
            for py in range(top, bottom):
                at = (py - cy) * TILE_SIDE
                to = (py - y) * width + left - x
                out[to : to + right - left] = pixels[at + left - cx : at + right - cx]
        return bytes(out)

    def _cells_under(
        self, x: int, y: int, width: int, height: int
    ) -> Iterator[tuple[int, int, int, int, int]]:
        """Each cell the rectangle touches, and the part of the rectangle on
        it: the cell's number and ``left, top, right, bottom``, exclusive."""
        x0, y0 = max(x, 0), max(y, 0)
        x1, y1 = min(x + width, self.width), min(y + height, self.height)
        if x0 >= x1 or y0 >= y1:
            return
        for cy in range(y0 // TILE_SIDE, (y1 - 1) // TILE_SIDE + 1):
            for cx in range(x0 // TILE_SIDE, (x1 - 1) // TILE_SIDE + 1):
                yield (
                    cy * self.columns + cx,
                    max(cx * TILE_SIDE, x0),
                    max(cy * TILE_SIDE, y0),
                    min((cx + 1) * TILE_SIDE, x1),
                    min((cy + 1) * TILE_SIDE, y1),
                )

    def _check(self, index: int) -> None:
        if not 0 <= index < self.colors:
            raise ValueError(
                f"index {index} is past this picture's {self.colors} colors"
            )

    def painted(self, strokes: Iterable[tuple[int, int, int]]) -> TiledSurface:
        """This surface with each ``(x, y, index)`` written into the tile its
        cell draws, so every cell drawing that tile shows it. A pixel off the
        surface, or on a cell with no tile, is left alone; ``self`` when
        nothing changed. An index past :attr:`colors` raises."""
        changed: dict[Hashable, bytearray] = {}
        for x, y, index in strokes:
            self._check(index)
            if not self.contains(x, y):
                continue
            cell = self.cell_at(x, y)
            if cell.tile is None:
                continue
            tile = changed.get(cell.tile)
            if tile is None:
                tile = changed[cell.tile] = bytearray(self.tiles[cell.tile])
            tile[cell.local(x % TILE_SIDE, y % TILE_SIDE)] = index
        return self._with(changed)

    def filled(self, pixels: Iterable[Coord], index: int) -> TiledSurface:
        self._check(index)
        return self.painted((x, y, index) for x, y in pixels)

    def cleared(self, x: int, y: int, width: int, height: int) -> TiledSurface:
        return self.blitted(Region(width, height, bytes(width * height)), x, y)

    def blitted(self, region: Region, x: int, y: int) -> TiledSurface:
        """``region`` laid down with its top-left at ``(x, y)``, by the rules
        of :meth:`painted`, a cell row at a time. Where two cells of the
        region draw one tile, the later cell wins."""
        if region.pixels:
            self._check(max(region.pixels))
        changed: dict[Hashable, bytearray] = {}
        w = region.width
        for n, left, top, right, bottom in self._cells_under(x, y, w, region.height):
            cell = self.cells[n]
            if cell.tile is None:
                continue
            tile = changed.get(cell.tile)
            if tile is None:
                tile = changed[cell.tile] = bytearray(self.tiles[cell.tile])
            cx, cy = n % self.columns * TILE_SIDE, n // self.columns * TILE_SIDE
            lx0, lx1 = left - cx, right - cx
            if cell.x_flip:
                lx0, lx1 = TILE_SIDE - lx1, TILE_SIDE - lx0
            for py in range(top, bottom):
                at = (py - y) * w + left - x
                span = region.pixels[at : at + right - left]
                if cell.x_flip:
                    span = span[::-1]
                ly = py - cy
                if cell.y_flip:
                    ly = TILE_SIDE - 1 - ly
                tile[ly * TILE_SIDE + lx0 : ly * TILE_SIDE + lx1] = span
        return self._with(changed)

    def rearranged(
        self,
        columns: int,
        rows: int,
        cells: Sequence[Cell],
        colors: int,
        extra: Mapping[Hashable, bytes],
    ) -> TiledSurface:
        """The same tiles laid out as ``cells``, ``columns`` x ``rows`` of
        them at ``colors`` a row, the store extended by each tile of
        ``extra`` it does not hold: a tile held keeps its pixels, painted or
        not, whether ``cells`` draw it or not."""
        return TiledSurface(
            columns, rows, tuple(cells), {**extra, **self.tiles}, colors
        )

    def with_tiles(self, changed: Mapping[Hashable, bytes]) -> TiledSurface:
        """This surface with each tile of ``changed`` made those 64
        indices, every cell drawing it showing them; ``self`` when none
        moved. A key the store does not hold raises :class:`KeyError`."""
        return self._with(changed)

    def _with(self, changed: Mapping[Hashable, bytes | bytearray]) -> TiledSurface:
        moved = {
            key: bytes(tile) for key, tile in changed.items() if tile != self.tiles[key]
        }
        if not moved:
            return self
        return TiledSurface(
            self.columns, self.rows, self.cells, {**self.tiles, **moved}, self.colors
        )
