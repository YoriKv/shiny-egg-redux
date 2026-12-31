"""A decoded picture as something Qt can paint.

Decoding is Qt-free (``docs/editor/rendering.md``); this is the wrapping.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QColor, QImage, QPixmap

from shiny_egg.background import Background, Blend
from shiny_egg.level import CELL_SIDE, SCREEN_SIDE
from shiny_egg.play_start import Start
from shiny_egg.raster import Raster, rgb
from shiny_egg.sprite_art import SpriteArt
from shiny_egg.sprite_plane import Piece
from shiny_egg.ui.canvas import Backdrop, Plane, Stack


class Group(Enum):
    """What View shows or hides of a level, a canvas group each."""

    LAYER_1 = "layer-1"
    LAYER_2 = "layer-2"
    LAYER_3 = "layer-3"
    BACKGROUND_COLOR = "background-color"
    SPRITES = "sprites"
    #: The collision overlay, over the level's planes and under its
    #: overlay, so what is drawn over it and the outlines stay readable.
    COLLISION = "collision"

    @property
    def shown_by_default(self) -> bool:
        """Whether the group shows until the person hides it: all but the
        collision overlay."""
        return self is not Group.COLLISION


#: The grid's color until the person picks another.
GRID_COLOR = QColor(255, 255, 255)
#: The alphas of a grid line, one physical pixel wide, in any color: a
#: screen's, and a cell's, fainter so the screens stand out among them.
SCREEN_ALPHA = 110
CELL_ALPHA = 48


class Grid(Enum):
    """What View > Grid draws over a level. ``value`` is what is stored."""

    OFF = "off"
    SCREENS = "screens"
    #: The cells and the screens over them.
    CELLS = "cells"

    def lattices(self, color: QColor) -> tuple[tuple[int, QColor], ...]:
        """The canvas's lattices for this setting, fine to coarse, in
        ``color``'s red, green and blue: the screens' at
        :data:`SCREEN_ALPHA`, the cells' at :data:`CELL_ALPHA`."""
        screens = ((SCREEN_SIDE, _at_alpha(color, SCREEN_ALPHA)),)
        if self is Grid.CELLS:
            return ((CELL_SIDE, _at_alpha(color, CELL_ALPHA)), *screens)
        return screens if self is Grid.SCREENS else ()


def _at_alpha(color: QColor, alpha: int) -> QColor:
    return QColor(color.red(), color.green(), color.blue(), alpha)


_LAYERS = {2: Group.LAYER_2, 3: Group.LAYER_3}

#: The test start's group: the editor's own drawing, which no View row hides.
TEST_START = "test-start"


def backdrop(cgram: bytes) -> QColor:
    """CGRAM's color 0, what shows where a tile is transparent."""
    return QColor(*rgb(int.from_bytes(cgram[:2], "little")))


def raster_to_image(raster: Raster) -> QImage:
    """``raster`` as an image over the same bytes: nothing is copied, a pixel
    written to the raster afterwards is the image's, and the image keeps the
    bytes alive.

    The premultiplied format, which paints without a conversion: a raster's
    alpha is 0 or 255 and its transparent pixels are all zero, so straight
    and premultiplied are the same bytes, and a faded glyph's or hidden
    art's are written premultiplied.
    """
    return QImage(
        raster.pixels,
        raster.width,
        raster.height,
        raster.stride,
        QImage.Format.Format_RGBA8888_Premultiplied,
    )


def enlarged(image: QImage, times: int) -> QPixmap:
    """``image`` with each pixel a square of ``times`` a side."""
    return QPixmap.fromImage(
        image.scaled(
            image.width() * times,
            image.height() * times,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
    )


def indexed_to_image(
    pixels: bytes, width: int, height: int, colors: Sequence[tuple[int, int, int]]
) -> QImage:
    """A picture of color indices, one a byte, as an indexed image drawn
    under ``colors``: the colors ride on the image, so a repaint on every
    pointer move composes no color per pixel. A copy, owning its bytes."""
    image = QImage(pixels, width, height, width, QImage.Format.Format_Indexed8)
    image.setColorTable([QColor(*color).rgb() for color in colors])
    return image.copy()


def black_image(width: int, height: int) -> QImage:
    """A black picture, shown before the real one arrives."""
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.black)
    return image


def png_bytes(image: QImage) -> bytes:
    """``image`` encoded as a PNG."""
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError(f"Qt did not encode a {image.width()}x{image.height()} PNG")
    return buffer.data().data()


def level_stack(
    layer_1: Raster, background: Background, collision: Raster | None
) -> Stack:
    """A level as the canvas paints it: Layer 1 the picture, each plane of
    Layers 2 and 3 a strip with its bottom on the level's, from its left
    edge across, and the backdrop behind them; ``collision``, where there
    is one, over every plane."""
    if isinstance(background.backdrop, Raster):
        fill = raster_to_image(background.backdrop)
    else:
        red, green, blue, _ = background.backdrop
        fill = QColor(red, green, blue)

    def planes(of: tuple) -> tuple[Plane, ...]:
        return tuple(
            Plane(
                raster_to_image(plane.raster),
                _LAYERS[plane.layer],
                strip=True,
                subtract=plane.blend is Blend.SUBTRACT,
            )
            for plane in of
        )

    over = planes(background.over)
    if collision is not None:
        over = (
            *over,
            Plane(raster_to_image(collision), Group.COLLISION, editor=True),
        )
    return Stack(
        Plane(raster_to_image(layer_1), Group.LAYER_1),
        planes(background.under),
        over,
        Backdrop(fill, Group.BACKGROUND_COLOR),
    )


def overlay_planes(pieces: tuple[Piece, ...], group: Group) -> tuple[Plane, ...]:
    """Pieces as the canvas's overlay, in ``group``: each an image at its
    pixel, in the order they are painted, over every plane of the level.
    A level's sprites are in :attr:`Group.SPRITES`; the glyphs of its
    invisible objects in :attr:`Group.LAYER_1`, the objects' plane. A
    piece that marks what the game does not show is the editor's own."""
    return tuple(
        Plane(
            raster_to_image(piece.raster),
            group,
            at=(piece.x, piece.y),
            shrunk=None if piece.shrunk is None else raster_to_image(piece.shrunk),
            editor=piece.mark,
        )
        for piece in pieces
    )


def start_plane(start: Start, player: SpriteArt | None) -> Plane:
    """The test start's indicator as the canvas's overlay, in
    :data:`TEST_START`: the ``player``'s art, or the outline without it."""
    x, y, raster = start.placed(player)
    return Plane(raster_to_image(raster), TEST_START, at=(x, y), editor=True)
