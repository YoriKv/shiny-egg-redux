"""What the object and sprite lists' hover pictures are made of.

A row's picture is the game's: an object loaded alone in an empty copy of the
current level, its Layer 1 cropped to the cells it stamped; a sprite captured
alone in that empty level, with what :data:`COMPANIONS` says it needs
stamped beside it. :class:`CatalogBasis` is what every picture is a
function of, so a picture is kept until it changes. ``docs/editor/editing.md``
"The lists' pictures" is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

from shiny_egg.edit import Level
from shiny_egg.invisible import invisible
from shiny_egg.level import CELL_SIDE, Layer1
from shiny_egg.level_snapshot import CELLS_TALL, CELLS_WIDE, LevelSnapshot, cell_of
from shiny_egg.objects import LevelObject, LevelStream, serialize
from shiny_egg.project import Project
from shiny_egg.raster import BYTES_PER_PIXEL, Raster
from shiny_egg.sprite_catalog import SPECIAL
from shiny_egg.sprites import LevelSprite, SpriteStream
from shiny_egg.sprites import serialize as serialize_sprites

#: Where the one record is placed: the middle of the level, so an object has
#: room to reach on every side and the capture's player, far up and left of
#: a sprite, stays in the level.
CELL = (CELLS_WIDE // 2, CELLS_TALL // 2)


@dataclass(frozen=True)
class Companion:
    """An object record a sprite needs stamped beside it to be drawn: as a
    click places it, ``dx``, ``dy`` cells from the sprite."""

    extended: bool
    id: int
    dx: int
    dy: int


#: What a sprite's picture needs stamped beside it, by sprite ID; nothing
#: for one not named. The Boo Guys carrying a bomb scan their row for a
#: marker tile and hang without one (``docs/yi/sprite-capture.md``): extended
#: object $0F's markers, where level $7A puts them round its records at
#: cells $2B and $31. The scan reads the one nine cells away; the two
#: behind it are inside the art key's window
#: (``shiny_egg.emu.art_session.ART_WINDOW``), so the art is not kept under the
#: key of the sprite alone, which hangs.
COMPANIONS: Mapping[int, tuple[Companion, ...]] = {
    0x105: tuple(Companion(True, 0x0F, dx, 0) for dx in (-9, 2, 4)),
    0x106: tuple(Companion(True, 0x0F, dx, 0) for dx in (-4, -2, 9)),
}


@dataclass(frozen=True)
class CatalogBasis:
    """The current tab's level as its pictures see it."""

    project: Project
    #: How many builds have replaced the project's ROM this session.
    builds: int
    level: int
    world: int
    header: bytes
    seed: int
    patches: Mapping[int, bytes]
    #: The document the header is read from, for its records' sizes; not
    #: part of the basis.
    document: Level = field(compare=False, repr=False)


def sprite_level(basis: CatalogBasis, id: int) -> bytes:
    """The level's header and the records :data:`COMPANIONS` gives sprite
    ``id``, about :data:`CELL`: none for most sprites."""
    x, y = CELL
    return _stream(
        basis,
        tuple(
            basis.document.new(companion.extended, companion.id).moved(
                x + companion.dx, y + companion.dy
            )
            for companion in COMPANIONS.get(id, ())
        ),
    )


def object_stream(basis: CatalogBasis, extended: bool, id: int) -> bytes:
    """The level's header and one record, the object as a click places it,
    at :data:`CELL`."""
    item = basis.document.new(extended, id).moved(*CELL)
    return _stream(basis, (item,))


def sprite_stream(id: int) -> bytes:
    """One record of sprite ``id`` at :data:`CELL`, and the terminator."""
    return serialize_sprites(SpriteStream((LevelSprite(id, *CELL),)))


def captured(id: int) -> bool:
    """Whether sprite ``id`` is captured at all: special sprites never are."""
    return id < SPECIAL


def _stream(basis: CatalogBasis, objects: tuple[LevelObject, ...]) -> bytes:
    return serialize(
        LevelStream(
            basis.header, objects, unsigned_widths=basis.document.unsigned_widths
        )
    )


def object_picture(snapshot: LevelSnapshot) -> Raster | None:
    """Layer 1 of a load of :func:`object_stream`, cropped to the cells its
    record stamped; ``None`` when it stamped none or the picture shows
    nothing of it (:func:`shiny_egg.invisible.invisible`)."""
    if not snapshot.footprints or not snapshot.footprints[0]:
        return None
    footprint = snapshot.footprints[0]
    layer = Layer1(snapshot)
    if invisible((footprint,), layer.draws):
        return None
    return cropped(layer.render(), footprint)


def cropped(raster: Raster, cells: Collection[int]) -> Raster:
    """The part of ``raster``, a level's picture, in the box round
    ``cells``, :func:`~shiny_egg.level_snapshot.cell_index` numbers."""
    xs, ys = zip(*map(cell_of, cells), strict=True)
    left, top = min(xs) * CELL_SIDE, min(ys) * CELL_SIDE
    width = (max(xs) + 1) * CELL_SIDE - left
    height = (max(ys) + 1) * CELL_SIDE - top
    stride, row = raster.stride, width * BYTES_PER_PIXEL
    pixels = bytearray()
    for y in range(top, top + height):
        at = y * stride + left * BYTES_PER_PIXEL
        pixels += raster.pixels[at : at + row]
    return Raster(width, height, pixels)
