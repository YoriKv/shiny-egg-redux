"""The whole of a :class:`~shiny_egg.ui.canvas.CanvasView`'s picture, small.

The part in view is outlined, and a press or a drag on the minimap moves the
view there. It knows nothing of levels or the emulator: it follows one view's
picture, drawn over the canvas's base color, and its scroll, and is handed
another with :meth:`Minimap.set_view`.
``docs/editor/canvas.md`` is the design.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import (
    QImage,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QResizeEvent,
)
from PySide6.QtWidgets import QWidget

from shiny_egg.ui.canvas import HELD, LINE, SURROUND, CanvasView

#: A dash and a gap of the outline, in physical pixels.
_DASH = 3


class Minimap(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._view: CanvasView | None = None
        #: The picture scaled to :attr:`thumbnail_rect`, made when first
        #: painted after the picture or the widget's size changed.
        self._thumbnail: QImage | None = None
        self._pressed = False
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(256, 128)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(64, 32)

    # -- the view followed -----------------------------------------------------

    @property
    def view(self) -> CanvasView | None:
        return self._view

    def set_view(self, view: CanvasView | None) -> None:
        """Follow ``view``, and let go of the one before."""
        if self._view is not None:
            self._view.viewed.disconnect(self._viewed)
            self._view.canvas.picture_changed.disconnect(self._picture_changed)
        self._view = view
        if view is not None:
            view.viewed.connect(self._viewed)
            view.canvas.picture_changed.connect(self._picture_changed)
        self._picture_changed()

    def _viewed(self) -> None:
        self.update()

    def _picture_changed(self) -> None:
        self._thumbnail = None
        self.update()

    def _image(self) -> QImage | None:
        return None if self._view is None else self._view.canvas.image

    # -- where the picture is --------------------------------------------------

    @property
    def thumbnail_rect(self) -> QRect:
        """Where the picture is drawn: as large as fits, its shape kept,
        centered. Empty with no picture."""
        image = self._image()
        if image is None:
            return QRect()
        scale = min(self.width() / image.width(), self.height() / image.height())
        width, height = round(image.width() * scale), round(image.height() * scale)
        return QRect(
            (self.width() - width) // 2, (self.height() - height) // 2, width, height
        )

    def to_picture(self, pos: QPointF) -> tuple[float, float]:
        """The picture pixel under ``pos``, a position in this widget, held
        inside the picture."""
        image = self._image()
        rect = self.thumbnail_rect
        x = (pos.x() - rect.x()) * image.width() / rect.width()
        y = (pos.y() - rect.y()) * image.height() / rect.height()
        return (
            max(0.0, min(float(image.width()), x)),
            max(0.0, min(float(image.height()), y)),
        )

    def outline(self) -> QRectF:
        """The view's part of the picture, in this widget's logical pixels;
        it may reach past the thumbnail, and past the widget."""
        image = self._image()
        rect = self.thumbnail_rect
        seen = self._view.visible_pixels()
        across = rect.width() / image.width()
        down = rect.height() / image.height()
        return QRectF(
            rect.x() + seen.x() * across,
            rect.y() + seen.y() * down,
            seen.width() * across,
            seen.height() * down,
        )

    # -- the pointer -----------------------------------------------------------

    def press_at(self, pos: QPointF, button: Qt.MouseButton) -> None:
        """A button went down at ``pos``: a left one centers the view on the
        picture pixel there."""
        if button != Qt.MouseButton.LeftButton or self._image() is None:
            return
        self._pressed = True
        self._view.centre_on(self.to_picture(pos))

    def move_to(self, pos: QPointF) -> None:
        """The pointer is at ``pos``: with the left button held, the view
        follows it."""
        if self._pressed and self._image() is not None:
            self._view.centre_on(self.to_picture(pos))

    def release_at(self, button: Qt.MouseButton) -> None:
        if button == Qt.MouseButton.LeftButton:
            self._pressed = False

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        self.press_at(event.position(), event.button())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        self.move_to(event.position())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        self.release_at(event.button())

    # -- the draw --------------------------------------------------------------

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        self._thumbnail = None
        super().resizeEvent(event)

    def _scaled(self, rect: QRect, ratio: float) -> QImage:
        """The picture at ``rect``'s size on a screen of ``ratio``, smoothed:
        a miniature, not pixel art."""
        if self._thumbnail is None or self._thumbnail.devicePixelRatio() != ratio:
            self._thumbnail = self._image().scaled(
                round(rect.width() * ratio),
                round(rect.height() * ratio),
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._thumbnail.setDevicePixelRatio(ratio)
        return self._thumbnail

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.fillRect(self.rect(), SURROUND)
        if self._image() is None:
            painter.end()
            return
        rect = self.thumbnail_rect
        painter.fillRect(rect, self._view.canvas.base)
        painter.drawImage(rect.topLeft(), self._scaled(rect, self.devicePixelRatioF()))
        self._draw_outline(painter)
        painter.end()

    def _draw_outline(self, painter: QPainter) -> None:
        """A black line with white dashes over it, which shows on any
        picture, on whole physical pixels. It is the whole view: a side of
        the view that is off the minimap is not drawn."""
        ratio = self.devicePixelRatioF()
        outline = self.outline()
        left = round(outline.left() * ratio)
        top = round(outline.top() * ratio)
        right = round(outline.right() * ratio) - 1
        bottom = round(outline.bottom() * ratio) - 1
        painter.scale(1 / ratio, 1 / ratio)
        for color, dashed in ((LINE, False), (HELD, True)):
            pen = QPen(color, 1)
            if dashed:
                pen.setDashPattern((_DASH, _DASH))
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            painter.setPen(pen)
            painter.drawRect(left, top, right - left, bottom - top)
