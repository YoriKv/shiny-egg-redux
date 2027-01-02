"""What stands in for a record the level picture shows nothing of.

A sprite the cartridge drew nothing for, or an object whose stamp draws no
pixel, is still in the level and still does something, so it is drawn as a
**glyph**: a cell-sized shape with the record's ID in it, which says "a
record is here, this is its number, and this is not what it looks like".
A sprite's kind (:class:`shiny_egg.sprite_catalog.SpriteKind`) is said by a round
or cornered shape with its own color, so they are told apart small and over
busy art. An object's is the whole cell, a square, half transparent: where it
stands the level draws nothing, and what is behind it shows through.
``docs/editor/sprites.md`` "Drawing", ``docs/editor/objects.md``
"Invisible objects".

Some sprites with no art are drawn by what they do instead: an entrance by
an arrow the way Yoshi goes in, the teleport by a portal (:data:`ENTRANCES`),
and a generator or its stop by the art of what it spawns, :func:`framed`
(``docs/editor/sprites.md`` "Stand-ins").

Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache, lru_cache

from shiny_egg import sprite_catalog
from shiny_egg.level import CELL_SIDE
from shiny_egg.raster import BYTES_PER_PIXEL, Raster, faded
from shiny_egg.sprite_catalog import SpriteKind

#: What each character of a shape is: left out, the dark line around it, the
#: fill. Outside is transparent, so a circle reads as a circle over the level.
OUTSIDE = "."
OUTLINE = "#"
FILL = "o"

OUTLINE_COLOR = bytes((0x10, 0x10, 0x10, 0xFF))
#: The ID, white on each fill.
TEXT_COLOR = bytes((0xFF, 0xFF, 0xFF, 0xFF))


#: The teleport's spiral, white: its own character, as no other shape has
#: one.
ARROW = "w"


def _shape(*rows: str, marks: str = OUTSIDE + OUTLINE + FILL) -> tuple[str, ...]:
    """A cell-sized mask, checked at import: written as art, the one form a
    16 by 16 picture can be reviewed in, with the characters ``marks``."""
    if len(rows) != CELL_SIDE or any(len(row) != CELL_SIDE for row in rows):
        raise ValueError(f"a shape is {CELL_SIDE} x {CELL_SIDE}")
    if not set("".join(rows)) <= set(marks):
        raise ValueError(f"a shape is written with {', '.join(map(repr, marks))} only")
    return rows


#: A sprite, round: it stands where a sprite stands.
CIRCLE = _shape(
    "......####......",
    "....##oooo##....",
    "...#oooooooo#...",
    "..#oooooooooo#..",
    ".#oooooooooooo#.",
    ".#oooooooooooo#.",
    "#oooooooooooooo#",
    "#oooooooooooooo#",
    "#oooooooooooooo#",
    "#oooooooooooooo#",
    ".#oooooooooooo#.",
    ".#oooooooooooo#.",
    "..#oooooooooo#..",
    "...#oooooooo#...",
    "....##oooo##....",
    "......####......",
)

#: A generator, square: what is at the cell is the machinery, and what it
#: makes turns up elsewhere.
SQUARE = _shape(
    "################",
    *("#oooooooooooooo#",) * 14,
    "################",
)

#: A command, cornered off as a sign is: an instruction recorded at a cell.
OCTAGON = _shape(
    "....########....",
    "...#oooooooo#...",
    "..#oooooooooo#..",
    ".#oooooooooooo#.",
    *("#oooooooooooooo#",) * 8,
    ".#oooooooooooo#.",
    "..#oooooooooo#..",
    "...#oooooooo#...",
    "....########....",
)

#: Each kind's shape and fill: amber for a sprite with no art, a gap in what
#: was drawn; blue and purple for the two that have nothing of their own.
GLYPHS = {
    SpriteKind.SPRITE: (CIRCLE, bytes((0xC0, 0x60, 0x00, 0xFF))),
    SpriteKind.GENERATOR: (SQUARE, bytes((0x20, 0x50, 0xC0, 0xFF))),
    SpriteKind.COMMAND: (OCTAGON, bytes((0x70, 0x20, 0xB0, 0xFF))),
}

#: An object's fill, by whether it is extended: green for a standard one and
#: pink for an extended one, apart from the sprites'. Its shape is the square.
OBJECT_FILLS = {
    False: bytes((0x20, 0x90, 0x30, 0xFF)),
    True: bytes((0xD0, 0x30, 0x90, 0xFF)),
}
#: An object's glyph is half transparent, outline and digits with it.
OBJECT_ALPHA = 0x80

#: Where each digit's top-left pixel goes, by how many there are. A digit is
#: 3 by 5: a sprite's ID is three of them, which is what fits a cell, and an
#: object's two; 3 wide with a column between, and 5 rows, as near centered as
#: whole pixels go.
DIGIT_ORIGINS = {3: ((3, 6), (7, 6), (11, 6)), 2: ((5, 6), (9, 6))}

_FONT = {
    "0": ("###", "#.#", "#.#", "#.#", "###"),
    "1": (".#.", "##.", ".#.", ".#.", "###"),
    "2": ("##.", "..#", ".#.", "#..", "###"),
    "3": ("##.", "..#", ".#.", "..#", "##."),
    "4": ("#.#", "#.#", "###", "..#", "..#"),
    "5": ("###", "#..", "##.", "..#", "##."),
    "6": (".##", "#..", "###", "#.#", "###"),
    "7": ("###", "..#", ".#.", ".#.", ".#."),
    "8": ("###", "#.#", "###", "#.#", "###"),
    "9": ("###", "#.#", "###", "..#", "##."),
    "A": (".#.", "#.#", "###", "#.#", "#.#"),
    "B": ("##.", "#.#", "##.", "#.#", "##."),
    "C": (".##", "#..", "#..", "#..", ".##"),
    "D": ("##.", "#.#", "#.#", "#.#", "##."),
    "E": ("###", "#..", "##.", "#..", "###"),
    "F": ("###", "#..", "##.", "#..", "#.."),
}


def _drawn(shape: tuple[str, ...], fill: bytes, text: str, alpha: int = 0xFF) -> Raster:
    """``shape`` filled with ``fill``, ``text`` in it, transparent outside,
    the whole of it at ``alpha``."""
    colors = {
        OUTSIDE: bytes(BYTES_PER_PIXEL),
        OUTLINE: faded(OUTLINE_COLOR, alpha),
        FILL: faded(fill, alpha),
    }
    ink = faded(TEXT_COLOR, alpha)
    grid = [[colors[character] for character in row] for row in shape]
    origins = DIGIT_ORIGINS[len(text)] if text else ()
    for digit, (left, top) in zip(text, origins, strict=True):
        for dy, row in enumerate(_FONT[digit]):
            for dx, character in enumerate(row):
                if character == "#":
                    grid[top + dy][left + dx] = ink
    return Raster(CELL_SIDE, CELL_SIDE, bytearray(b"".join(b"".join(r) for r in grid)))


def glyph(kind: SpriteKind, id: int, digits: bool = True) -> Raster:
    """Sprite ``id``'s glyph, a cell's size, transparent outside its shape;
    without ``digits``, the shape alone."""
    shape, fill = GLYPHS[kind]
    return _drawn(shape, fill, f"{id:03X}" if digits else "")


@cache
def object_glyph(extended: bool, id: int, digits: bool = True) -> Raster:
    """Object ``id``'s glyph, its ID written as the properties panel writes
    it; without ``digits``, the shape alone. Shared: it is never written
    to."""
    return _drawn(
        SQUARE, OBJECT_FILLS[extended], f"{id:02X}" if digits else "", OBJECT_ALPHA
    )


#: A sprite that takes the screen's exit and draws nothing: an arrow the way
#: Yoshi goes into it, its whole shape.
_INTO_RIGHT = (
    "........#.......",
    "........##......",
    "........#o#.....",
    "........#oo#....",
    "#########ooo#...",
    "#oooooooooooo#..",
    "#ooooooooooooo#.",
    "#oooooooooooooo#",
    "#oooooooooooooo#",
    "#ooooooooooooo#.",
    "#oooooooooooo#..",
    "#########ooo#...",
    "........#oo#....",
    "........#o#.....",
    "........##......",
    "........#.......",
)
INTO_RIGHT = _shape(*_INTO_RIGHT)
INTO_LEFT = _shape(*(row[::-1] for row in _INTO_RIGHT))
INTO_DOWN = _shape(*("".join(column) for column in zip(*_INTO_RIGHT, strict=True)))
#: The teleport: a disc with a white spiral in it, wound out from the middle.
PORTAL = _shape(
    "......####......",
    "....##oooo##....",
    "...#oooooooo#...",
    "..#oowwwwwwoo#..",
    ".#oowoooooowoo#.",
    ".#owoowwwwoowo#.",
    "#oowowoooowowoo#",
    "#oowowowwowowoo#",
    "#oowowoowowowoo#",
    "#oowoowwoowowoo#",
    ".#oowoooowoowo#.",
    ".#ooowwwwoowoo#.",
    "..#ooooooowoo#..",
    "...#oooowwoo#...",
    "....##oooo##....",
    "......####......",
    marks=OUTSIDE + OUTLINE + FILL + ARROW,
)
#: The screen exits' stand-ins are teal: apart from the three kinds' amber,
#: blue and purple, the objects' green and pink, and the canvas's badges'
#: colors (``shiny_egg.ui.canvas.BADGE_COLORS``).
EXIT_FILL = bytes((0x10, 0xA0, 0xB0, 0xFF))
#: The alpha of an exit that is taken only while something else runs.
DORMANT_ALPHA = 0x80


@dataclass(frozen=True)
class StandIn:
    """What a sprite with no art is drawn as in place of its numbered
    glyph, and what that says it does."""

    shape: tuple[str, ...]
    words: str
    alpha: int = 0xFF


#: Sprite ID to its stand-in. ``docs/yi/level-data-engine.md`` "What takes a
#: screen exit" has each entrance's routine; the other sprites that take an
#: exit, the doors and the winged cloud, are drawn by their art.
ENTRANCES: dict[int, StandIn] = {
    0x042: StandIn(INTO_DOWN, "An exit Yoshi takes pressing down on it"),
    0x0D1: StandIn(
        INTO_DOWN,
        "An exit Yoshi takes pressing down on it, only while the ! switch is active",
        DORMANT_ALPHA,
    ),
    0x0D0: StandIn(
        INTO_RIGHT,
        "An exit Yoshi takes pressing right into it, or left where the tile"
        " to its right is solid",
    ),
    0x147: StandIn(
        INTO_LEFT,
        "An exit Yoshi takes pressing left into it, or right where the tile"
        " to its left is solid",
    ),
    0x084: StandIn(PORTAL, "An exit Yoshi takes touching it"),
}


def sprite_glyph(id: int, digits: bool = True) -> Raster:
    """What stands in for sprite ``id`` where it has no art: its
    :data:`ENTRANCES` stand-in, a clone its base's
    (:func:`shiny_egg.sprite_catalog.stock`), else its kind's :func:`glyph`.
    Shared: it is never written to."""
    found = ENTRANCES.get(sprite_catalog.stock(id))
    if found is None:
        return _kind_glyph(sprite_catalog.info(id).kind, id, digits)
    return _stand_in(found)


@cache
def _kind_glyph(kind: SpriteKind, id: int, digits: bool) -> Raster:
    return glyph(kind, id, digits)


@cache
def _stand_in(found: StandIn) -> Raster:
    colors = {
        OUTSIDE: bytes(BYTES_PER_PIXEL),
        OUTLINE: faded(OUTLINE_COLOR, found.alpha),
        FILL: faded(EXIT_FILL, found.alpha),
        ARROW: faded(TEXT_COLOR, found.alpha),
    }
    pixels = b"".join(colors[character] for row in found.shape for character in row)
    return Raster(CELL_SIDE, CELL_SIDE, bytearray(pixels))


#: The red of the cross a generator's stop wears over its generator's
#: picture.
CROSS_COLOR = bytes((0xE0, 0x20, 0x20, 0xFF))
#: The room inside a framed picture's edge that the art is fitted into.
FRAME_INSET = 2


#: How many framed pictures are kept: a level's generators' and stops',
#: over a few tabs.
FRAMED_KEPT = 64


def framed(art: Raster | None, crossed: bool) -> Raster:
    """A generator's picture: its kind's square, ``art`` fitted inside it
    and centered, whole and never enlarged; ``crossed``, a red diagonal cross
    over it all, for a stop. Without ``art``, the frame alone. Kept, as the
    overlay is laid again on every edit: shared, it is never written to."""
    if art is None:
        return _framed(None, crossed)
    return _framed((art.width, art.height, bytes(art.pixels)), crossed)


@lru_cache(maxsize=FRAMED_KEPT)
def _framed(art: tuple[int, int, bytes] | None, crossed: bool) -> Raster:
    shape, fill = GLYPHS[SpriteKind.GENERATOR]
    picture = _drawn(shape, fill, "")
    pixels = picture.pixels
    if art is not None:
        _fit(Raster(art[0], art[1], bytearray(art[2])), pixels)
    if crossed:
        for at in range(CELL_SIDE):
            # Two pixels thick, inward at each end.
            thick = (0, 1) if at < CELL_SIDE // 2 else (-1, 0)
            for x in {at + d for d in thick} | {CELL_SIDE - 1 - at - d for d in thick}:
                start = (at * CELL_SIDE + x) * BYTES_PER_PIXEL
                pixels[start : start + BYTES_PER_PIXEL] = CROSS_COLOR
    return picture


def _fit(art: Raster, pixels: bytearray) -> None:
    """``art``'s drawn part, shrunk to fit inside :data:`FRAME_INSET` by
    nearest pixels, centered and painted over ``pixels``, a cell's."""
    drawn = [
        (x, y)
        for y in range(art.height)
        for x in range(art.width)
        if art.pixels[(y * art.width + x) * BYTES_PER_PIXEL + 3]
    ]
    if not drawn:
        return
    xs, ys = zip(*drawn, strict=True)
    left, top = min(xs), min(ys)
    width, height = max(xs) - left + 1, max(ys) - top + 1
    room = CELL_SIDE - 2 * FRAME_INSET
    scale = min(1.0, room / width, room / height)
    wide, tall = max(1, round(width * scale)), max(1, round(height * scale))
    across, down = (CELL_SIDE - wide) // 2, (CELL_SIDE - tall) // 2
    for ty in range(tall):
        sy = top + min(height - 1, int(ty / scale))
        for tx in range(wide):
            sx = left + min(width - 1, int(tx / scale))
            source = (sy * art.width + sx) * BYTES_PER_PIXEL
            alpha = art.pixels[source + 3]
            if not alpha:
                continue
            target = ((down + ty) * CELL_SIDE + across + tx) * BYTES_PER_PIXEL
            under = pixels[target : target + BYTES_PER_PIXEL]
            pixels[target : target + BYTES_PER_PIXEL] = bytes(
                art.pixels[source + c] + under[c] * (0xFF - alpha) // 0xFF
                for c in range(BYTES_PER_PIXEL)
            )
