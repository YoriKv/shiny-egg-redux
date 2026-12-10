"""A level's sprites as positioned pictures, and what each one covers.

Each record is drawn by its art (:class:`shiny_egg.sprite_art.SpriteArt`),
placed at its cell's top-left pixel plus the art's offset, or by its
:mod:`glyph <shiny_egg.glyphs>` on its cell when it has none. Two passes, in
record order each: every record's art the level shows, then every glyph and
every hidden art, at half alpha, so a later record is over an earlier one
and a mark of what the level's picture does not show is over all art.
``docs/editor/sprites.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from shiny_egg.glyphs import framed, sprite_glyph
from shiny_egg.level import CELL_SIDE
from shiny_egg.marks import Box
from shiny_egg.raster import Raster, faded
from shiny_egg.sprite_art import SpriteArt
from shiny_egg.sprite_neighbors import STOPS
from shiny_egg.sprite_spawns import pictured
from shiny_egg.sprites import LevelSprite

#: Where a pixel's alpha is among its bytes.
ALPHA = 3
#: The alpha hidden art is painted at: half.
HIDDEN_ALPHA = 0x80

#: A record and the art the game drew for it, ``None`` where it drew none.
type Drawn = tuple[LevelSprite, SpriteArt | None]


@dataclass(frozen=True)
class Piece:
    """One record's picture, its top-left at picture pixel ``x``, ``y``."""

    #: The record's index in the sequence it was made from.
    record: int
    x: int
    y: int
    raster: Raster
    #: What is painted in the raster's place where the canvas shrinks the
    #: level: a glyph's shape without its digits, which are legible only
    #: whole. ``None``: the raster, shrunk with the level.
    shrunk: Raster | None = None
    #: A mark of what the game does not show, a glyph or hidden art, and
    #: not the game's picture.
    mark: bool = False


def placed(sprite: LevelSprite, art: SpriteArt | None) -> tuple[int, int]:
    """Where ``sprite``'s picture has its top-left pixel: its cell's, moved
    by its art's offset."""
    left, top = sprite.x * CELL_SIDE, sprite.y * CELL_SIDE
    if art is None:
        return left, top
    return left + art.x, top + art.y


def covers(sprite: LevelSprite, art: SpriteArt | None) -> Box:
    """What ``sprite`` covers in picture pixels, its outline and what a
    marquee catches: the box round its cell and its art. Art may be drawn
    far from the record's cell, which is where the record is."""
    left, top = sprite.x * CELL_SIDE, sprite.y * CELL_SIDE
    if art is None:
        return left, top, CELL_SIDE, CELL_SIDE
    x, y = placed(sprite, art)
    right = max(left + CELL_SIDE, x + art.raster.width)
    bottom = max(top + CELL_SIDE, y + art.raster.height)
    left, top = min(left, x), min(top, y)
    return left, top, right - left, bottom - top


def ghosted(raster: Raster) -> Raster:
    """``raster`` at :data:`HIDDEN_ALPHA`, premultiplied: what hidden art is
    painted as. The canvas paints it over the level, so it blends once."""
    return Raster(
        raster.width, raster.height, bytearray(faded(raster.pixels, HIDDEN_ALPHA))
    )


def stand_in(id: int, pictures: Mapping[int, Raster]) -> tuple[Raster, Raster]:
    """What sprite ``id`` is drawn by where it has no art, and what is
    painted where the canvas shrinks the level: a generator, or its stop,
    by the art in ``pictures`` of what it spawns, framed, once that has
    arrived; else its :func:`~shiny_egg.glyphs.sprite_glyph`."""
    spawned = pictured(id)
    art = None if spawned is None else pictures.get(spawned)
    if art is not None:
        crossed = id in STOPS
        return framed(art, crossed), framed(None, crossed)
    return sprite_glyph(id), sprite_glyph(id, digits=False)


def pieces(
    drawn: Sequence[Drawn], pictures: Mapping[int, Raster] | None = None
) -> tuple[Piece, ...]:
    """``drawn`` as pictures in the order they are painted: the art the
    level shows in record order, then in record order the glyphs and the
    hidden art, ghosted: both mark what the level's picture does not
    show. ``pictures`` is each sprite's art alone, by ID, that a generator
    is drawn by (:func:`stand_in`)."""
    art = []
    marks = []
    for index, (sprite, found) in enumerate(drawn):
        x, y = placed(sprite, found)
        if found is None:
            raster, shrunk = stand_in(sprite.id, pictures or {})
            marks.append(Piece(index, x, y, raster, shrunk, mark=True))
        elif found.hidden:
            marks.append(Piece(index, x, y, ghosted(found.raster), mark=True))
        else:
            art.append(Piece(index, x, y, found.raster))
    return (*art, *marks)


def under(drawn: Sequence[Drawn], x: int, y: int) -> list[int]:
    """The records at picture pixel ``x``, ``y``, as indexes into
    ``drawn``, the one painted last first: one whose cell holds it, or a
    pixel of whose picture is there. A sprite's art is mostly transparent
    round it, and a click there means what is under it."""
    found = []
    for piece in reversed(pieces(drawn)):
        sprite, _ = drawn[piece.record]
        across, down = x - piece.x, y - piece.y
        raster = piece.raster
        if (
            sprite.x * CELL_SIDE <= x < (sprite.x + 1) * CELL_SIDE
            and sprite.y * CELL_SIDE <= y < (sprite.y + 1) * CELL_SIDE
        ) or (
            0 <= across < raster.width
            and 0 <= down < raster.height
            and raster.pixel(across, down)[ALPHA]
        ):
            found.append(piece.record)
    return found
