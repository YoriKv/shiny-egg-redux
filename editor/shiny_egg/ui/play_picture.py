"""The widget a test run's picture is painted on. It is handed a picture and
paints it: no emulator, no timer, no buttons.

- **Square pixels.** A SNES stretches its 256 columns across a 4:3 screen;
  the canvas does not, and a picture for judging a jump agrees with the
  canvas about what a block looks like.
- **Whole-number scaling in the screen's own pixels, nearest neighbor**, so
  every picture pixel covers as many physical pixels as the next on a display
  scaled by a fraction too, as the canvas's do. Below 1:1 the whole number
  would be zero, so a window smaller than a picture fits it instead.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

#: A picture's size before the first arrives; each carries its own.
FRAME_WIDTH = 256
FRAME_HEIGHT = 239

#: The scale the window opens at.
DEFAULT_SCALE = 2

#: Around the picture. Not a theme color: a surround that changes with the
#: palette reads as part of the game.
LETTERBOX = QColor(0, 0, 0)


def placement(
    width: int, height: int, across: int, down: int
) -> tuple[int, int, int, int]:
    """Where a ``width`` by ``height`` picture goes in an area ``across`` by
    ``down``, all in physical pixels: centered, at the largest whole scale
    that fits, or fitted keeping its shape where none does. ``(x, y, width,
    height)``."""
    scale = min(across // width, down // height)
    if scale >= 1:
        shown = width * scale, height * scale
    elif across * height <= down * width:
        shown = across, max(1, across * height // width)
    else:
        shown = max(1, down * width // height), down
    return (across - shown[0]) // 2, (down - shown[1]) // 2, *shown


class PlayPicture(QWidget):
    """One picture at a time, scaled by a whole number."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._image = QImage()
        # The image paints from these bytes without copying them, so they
        # are kept as long as it is.
        self._pixels: bytes | None = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(FRAME_WIDTH // 2, FRAME_HEIGHT // 2)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    @property
    def image(self) -> QImage:
        """The picture shown; null before the first."""
        return self._image

    def set_frame(self, pixels: bytes, width: int, height: int) -> None:
        """Show ``width * height`` little-endian ``0xAARRGGBB`` words: Qt's
        ``Format_RGB32``, so nothing is converted."""
        self._pixels = pixels
        self._image = QImage(pixels, width, height, QImage.Format.Format_RGB32)
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(FRAME_WIDTH * DEFAULT_SCALE, FRAME_HEIGHT * DEFAULT_SCALE)

    def frame_rect(self) -> QRectF:
        """Where the picture is painted, in logical pixels that land on
        whole physical ones (:func:`placement`)."""
        if self._image.isNull():
            return QRectF()
        ratio = self.devicePixelRatioF()
        x, y, width, height = placement(
            self._image.width(),
            self._image.height(),
            round(self.width() * ratio),
            round(self.height() * ratio),
        )
        return QRectF(x / ratio, y / ratio, width / ratio, height / ratio)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.fillRect(self.rect(), LETTERBOX)
        if not self._image.isNull():
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            painter.drawImage(self.frame_rect(), self._image)
