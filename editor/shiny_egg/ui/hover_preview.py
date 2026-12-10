"""The picture beside a list row the pointer rests on.

A frameless tooltip-type window, shown without taking focus: a tooltip is
text, sized to a string and hidden on a timer, and this is a picture that
stays while the pointer does. It sits beside the panel, left of it where
there is room and right of it where not, level with the pointer and inside
the panel's height, so it never covers the list it describes.

The picture is pixel art, drawn unsmoothed at the largest whole zoom that
fits :data:`PREVIEW_BOX` and never under 1:1, landed on whole device pixels
as the canvas lands its own (:mod:`shiny_egg.ui.device_pixels`). Only a
picture larger than the screen is shrunk, to fit it.
"""

from __future__ import annotations

from math import ceil

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

from shiny_egg.ui.device_pixels import Magnification

#: The box a picture is zoomed to fill, in logical pixels: a cell's glyph
#: or a small sprite is zoomed many times, a screen-wide object shown 1:1.
PREVIEW_BOX = 192

#: The room round the picture, inside the border.
PREVIEW_PADDING = 6

#: How long the pointer rests on a row with no picture before one is asked
#: for, in milliseconds: a pointer crossing the list asks for nothing.
REST_MS = 180


class HoverPreview(QWidget):
    """Shows a :class:`QImage` beside a rectangle; knows nothing of what it
    is a picture of."""

    def __init__(self, parent: QWidget | None = None) -> None:
        # A tool tip's window and not a popup's: a popup grabs the mouse.
        super().__init__(parent, Qt.WindowType.ToolTip)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._image = QImage()
        self._scale = Magnification(1, 1, 1.0)
        self._base = QColor(Qt.GlobalColor.black)

    @property
    def image(self) -> QImage:
        """What is on show; null when nothing is."""
        return self._image

    @property
    def scale(self) -> Magnification:
        """What the picture is drawn at."""
        return self._scale

    def set_base(self, color: QColor) -> None:
        """Show the picture's transparent pixels as ``color``."""
        self._base = QColor(color)
        self.update()

    def show_image(self, image: QImage, beside: QRect, at: QPoint) -> None:
        """Show ``image`` beside ``beside``, the panel in screen coordinates,
        level with ``at``, the pointer in screen coordinates. A null image
        hides it."""
        if image.isNull():
            self.hide()
            return
        screen = (
            QGuiApplication.screenAt(beside.center()) or QGuiApplication.primaryScreen()
        )
        area = screen.availableGeometry()
        side = PREVIEW_PADDING * 2
        self._image = image
        self._scale = fitted(
            image.width(),
            image.height(),
            screen.devicePixelRatio(),
            (area.width() - side, area.height() - side),
        )
        width = self._scale.extent(image.width()) + side
        height = self._scale.extent(image.height()) + side
        self.resize(width, height)
        lowest = max(beside.top(), beside.bottom() + 1 - height)
        top = min(max(beside.top(), at.y() - height // 2), lowest)
        top = max(area.top(), min(top, area.bottom() + 1 - height))
        self.move(beside_panel(beside, width, area), top)
        self.show()
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.fillRect(self.rect(), self._base)
        painter.setPen(self.palette().mid().color())
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        if self._image.isNull():
            return
        scale = self._scale
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        # In device pixels, so each picture pixel covers as many as the next.
        painter.scale(1 / scale.ratio, 1 / scale.ratio)
        corner = scale.physical(PREVIEW_PADDING)
        painter.drawImage(
            QRect(
                corner,
                corner,
                scale.end(self._image.width()),
                scale.end(self._image.height()),
            ),
            self._image,
        )


def fitted(
    width: int, height: int, ratio: float, room: tuple[int, int]
) -> Magnification:
    """What a ``width`` by ``height`` picture is drawn at on a screen of
    ``ratio``: the largest whole zoom that fits :data:`PREVIEW_BOX`, 1:1 at
    least; shrunk to ``room``, logical pixels, only where 1:1 overflows it."""
    zoom = max(1, min(PREVIEW_BOX // width, PREVIEW_BOX // height))
    scale = Magnification.of(zoom, ratio)
    if scale.extent(width) <= room[0] and scale.extent(height) <= room[1]:
        return scale
    per = max(ceil(width / (room[0] * ratio)), ceil(height / (room[1] * ratio)))
    return Magnification(1, per, ratio)


def beside_panel(panel: QRect, width: int, area: QRect) -> int:
    """The left edge of a popup ``width`` wide beside ``panel``: left of it,
    right of it where the left would leave ``area``, the screen, and held
    on the screen either way."""
    left = panel.left() - width
    if left < area.left():
        left = panel.right() + 1
    return max(area.left(), min(left, area.right() + 1 - width))
