"""A world's map band with the Yoshis the game stands at its stages drawn over
it, as the sprites the map's draw writes at rest.

Each stage is drawn as one of two kinds (:class:`Yoshis`): its standing Yoshi
in the look its table word gives, or the Yoshi carrying Baby Mario that a
level on it puts there, in the slot's Path Yoshi palette. Both are OAM entries
as ``CODE_17C05C`` and ``CODE_17BFA4`` write them, read from the tables of a
:class:`~shiny_egg.world_map.WorldMap`, their characters from VRAM as the
map's load leaves it and their colors from the screen's CGRAM, all as
``reads`` and the blob have them (:func:`shiny_egg.world_map.map_layers`).
They sit between the layers as Mode 1 puts each priority.

``docs/yi/world-map.md`` §5 has the entries; ``docs/editor/world-map.md``
"A world's map band" the design. Qt-free.
"""

from __future__ import annotations

import enum
from collections.abc import Sequence
from dataclasses import dataclass

from shiny_egg import palettes
from shiny_egg.palette_map import ROW
from shiny_egg.raster import BYTES_PER_PIXEL, TRANSPARENT, Raster
from shiny_egg.sprite_compose import OBJ_COLORS, OamPiece, compose
from shiny_egg.stages import slot_label
from shiny_egg.tilemap_layers import composite
from shiny_egg.tilemaps import Sources
from shiny_egg.workspace import Reads
from shiny_egg.world_map import (
    STANDING_YOSHI_WORDS,
    MapLayers,
    WorldMap,
    band,
    map_layers,
)
from shiny_egg.world_map_rows import path_yoshi_palettes, stage_slots


class Yoshis(enum.Enum):
    """What each stage of the band shows."""

    #: Its standing Yoshi, as the map draws one at a stage it is not on.
    STANDING = "standing"
    #: The Yoshi carrying Baby Mario, as the map draws him at the cursor's
    #: stage, in that slot's Path Yoshi palette.
    PATH = "path"


# The map's OBJ setting, OBSEL $03 (CODE_gm20_prepare_overworld): sizes 8 and
# 16, characters from VRAM word $6000, the second table $1000 words on.
OBJ_SIZES = 0
LOW_TABLE = 0x6000 * 2
HIGH_TABLE = (0x6000 + 0x1000) * 2
#: OAM attribute bits ``vhoopppN``: the priority.
PRIORITY_SHIFT = 4
PRIORITIES = 4
#: The OBJ colors the carried Yoshi's palette is copied to: row 4's colors
#: 13 to 15 (``CODE_17C6EC``).
PATH_COLORS = OBJ_COLORS + 4 * ROW + 13

#: The digit over each place's sign, by place: ``DATA_17BEFA``.
DIGITS = (0x390F, 0x391F, 0x392F, 0x393F, 0x393B, 0x393C, 0x393D, 0x393E)
#: A standing Yoshi's sign: ``CODE_17C05C``'s.
STANDING_SIGN = 0x3B6E
#: The carried Yoshi's pieces at frame 0 of their cycle (``DATA_17BF1A``,
#: ``DATA_17BF12`` and the tile below it) and his sign (``CODE_17BFA4``).
BABY_MARIO = 0x2D4A
PATH_TOP = 0x2901
PATH_BOTTOM = 0x2910
PATH_SIGN = 0x3D6E


@dataclass(frozen=True)
class Piece:
    """One OAM entry, its top-left pixel a dot-relative offset: what the
    map's draw writes for a stage, the tile word's high byte its attributes."""

    dx: int
    dy: int
    word: int
    large: bool


def standing_pieces(word: int, place: int) -> tuple[Piece, ...]:
    """A standing Yoshi at rest, front first: its body in the look of tile
    word ``word``, the digit of ``place`` and its sign (``CODE_17C05C``, the
    animation's frame 0, which adds nothing)."""
    return (
        Piece(-8, 4, word, True),
        Piece(1, -6, DIGITS[place], False),
        Piece(-3, -9, STANDING_SIGN, True),
    )


def path_pieces(place: int) -> tuple[Piece, ...]:
    """The Yoshi carrying Baby Mario at rest, front first: Baby Mario, the
    Yoshi's top and bottom, the digit of ``place`` and the sign
    (``CODE_17BFA4``, the cycle's frame 0)."""
    return (
        Piece(-8, -3, BABY_MARIO, True),
        Piece(0, -4, PATH_TOP, True),
        Piece(-8, 4, PATH_BOTTOM, True),
        Piece(12, 5, DIGITS[place], False),
        Piece(8, 2, PATH_SIGN, True),
    )


@dataclass(frozen=True)
class Drawn:
    """A stage's pieces, front first, placed on the 512 by 256 map, and the
    CGRAM they are colored from."""

    pieces: tuple[tuple[int, int, Piece], ...]
    cgram: bytes


def stages_drawn(
    found: WorldMap,
    world: int,
    shown: Yoshis,
    cgram: bytes,
    path_palettes: Sequence[Sequence[int]],
) -> tuple[Drawn, ...]:
    """Every stage of world ``world``, place 0 first and in front, as
    ``shown`` draws it at its dot under ``cgram``, the screen's; a carried
    Yoshi's colors his slot's of ``path_palettes``, a path Yoshi palette's
    words by number. A slot's path Yoshi color past them raises, naming
    it."""
    drawn = []
    for place, slot in enumerate(stage_slots(world)):
        x, y = found.dot(slot)
        if shown is Yoshis.STANDING:
            look = found.standing_yoshi(slot)
            pieces = standing_pieces(STANDING_YOSHI_WORDS[look], place)
            colors = cgram
        else:
            pieces = path_pieces(place)
            colors = _path_cgram(found, slot, cgram, path_palettes)
        drawn.append(
            Drawn(tuple((x + one.dx, y + one.dy, one) for one in pieces), colors)
        )
    return tuple(drawn)


def _path_cgram(
    found: WorldMap, slot: int, cgram: bytes, path_palettes: Sequence[Sequence[int]]
) -> bytes:
    color = found.path_yoshi_color(slot)
    if color is None or color >= len(path_palettes):
        raise ValueError(
            f"{slot_label(slot)}'s path Yoshi color {color} is none of the "
            f"{len(path_palettes)} palettes"
        )
    words = b"".join(word.to_bytes(2, "little") for word in path_palettes[color])
    at = PATH_COLORS * 2
    return cgram[:at] + words + cgram[at + len(words) :]


def sprite_planes(
    stages: Sequence[Drawn], vram: bytes, width: int, height: int
) -> tuple[Raster, ...]:
    """The sprites of ``stages`` on a ``width`` by ``height`` picture, a
    plane per priority 0 to 3: as the PPU resolves them, the first entry's
    opaque pixel in front whatever its priority, and that pixel then laid
    at its own priority among the layers."""
    winner = Raster.blank(width, height)
    priority = bytearray(width * height)
    for stage in reversed(stages):
        for x, y, piece in reversed(stage.pieces):
            entry = OamPiece(x, y, piece.word & 0xFF, piece.word >> 8, piece.large)
            made = compose([entry], vram, stage.cgram, OBJ_SIZES, LOW_TABLE, HIGH_TABLE)
            if made is not None:
                _paint(winner, priority, made, entry.attributes >> PRIORITY_SHIFT & 3)
    planes = tuple(Raster.blank(width, height) for _ in range(PRIORITIES))
    for at, level in enumerate(priority):
        start = at * BYTES_PER_PIXEL
        pixel = winner.pixels[start : start + BYTES_PER_PIXEL]
        if pixel != TRANSPARENT:
            planes[level].pixels[start : start + BYTES_PER_PIXEL] = pixel
    return planes


def _paint(
    onto: Raster,
    priority: bytearray,
    made: tuple[int, int, Raster, object, object],
    level: int,
) -> None:
    """Lay a composed entry's opaque pixels over ``onto``, clipped to it,
    marking each with ``level``."""
    left, top, raster = made[0], made[1], made[2]
    for row in range(raster.height):
        y = top + row
        if not 0 <= y < onto.height:
            continue
        for column in range(raster.width):
            x = left + column
            if not 0 <= x < onto.width:
                continue
            source = (row * raster.width + column) * BYTES_PER_PIXEL
            pixel = raster.pixels[source : source + BYTES_PER_PIXEL]
            if pixel != TRANSPARENT:
                at = y * onto.width + x
                onto.pixels[at * BYTES_PER_PIXEL : (at + 1) * BYTES_PER_PIXEL] = pixel
                priority[at] = level


def with_yoshis(layers: MapLayers, stages: Sequence[Drawn]) -> Raster:
    """The 512 by 256 map, ``stages``' sprites among its layers in Mode 1's
    order with BG3 not raised, front to back: priority 3, BG1's high words,
    BG2's, priority 2, BG1's low words, BG2's, priority 1, BG3's high words,
    priority 0, BG3's low (``docs/yi/world-map.md`` §6)."""
    width, height = layers.drawn[1].size
    sprites = sprite_planes(stages, layers.vram, width, height)
    drawn = layers.drawn
    return composite(
        layers.backdrop,
        [
            drawn[3].render(False),
            sprites[0],
            drawn[3].render(True),
            sprites[1],
            drawn[2].render(False),
            drawn[1].render(False),
            sprites[2],
            drawn[2].render(True),
            drawn[1].render(True),
            sprites[3],
        ],
    )


def yoshis_picture(
    reads: Reads,
    known: Sources,
    world: int,
    blob: bytes,
    found: WorldMap,
    shown: Yoshis,
) -> Raster:
    """World ``world``'s map band (:func:`shiny_egg.world_map.map_picture`)
    with each of its stages' Yoshis drawn as ``shown`` says, from the
    tables of ``found`` and the graphics and colors as ``reads`` and
    ``blob`` have them; the path Yoshi palettes the palette catalogue's, of
    ``blob``."""
    layers = map_layers(reads, known, world, blob)
    families = palettes.catalogue(known.tables)
    stages = stages_drawn(
        found, world, shown, layers.cgram, path_yoshi_palettes(families, blob)
    )
    return band(with_yoshis(layers, stages))
