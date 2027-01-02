"""What the editors' sheets share over :class:`~shiny_egg.ui.tile_sheet.TileSheet`:
leaving the buttons to the pan while its hand is up, and the marks drawn
over the picture -- a selection's ants and a ring.

:class:`MarkedSheet` is the editor window's Tiles
(:class:`~shiny_egg.ui.tilemap_canvas.EditSheet`) and Pixels
(:class:`~shiny_egg.ui.pixel_canvas.PixelSheet`) sheets' base. Every mark is given in
picture pixels and drawn in physical ones, on the edges of the pixels it
outlines (:meth:`MarkedSheet.outline`). :class:`MarkedArea` scrolls one, its
:class:`~shiny_egg.ui.picture_view.Panner` leaving the sheet passive while
the hand is up; a press beside the picture is ``away``, and
:meth:`MarkedArea.middle` is where a paste with nowhere else to land goes.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import QComboBox, QWidget

from shiny_egg.ui.canvas import HELD, LINE, dashed_pen
from shiny_egg.ui.device_pixels import Magnification
from shiny_egg.ui.tile_sheet import SheetArea, TileSheet


class MarkedSheet(TileSheet):
    """A sheet that takes the mouse when the pan's hand is down, and draws
    marks over its picture."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._passive = False

    def set_passive(self, passive: bool) -> None:
        """The pan's hand is up: leave the buttons to it."""
        self._passive = passive

    @property
    def passive(self) -> bool:
        return self._passive

    @staticmethod
    def outline(
        scale: Magnification, left: int, top: int, width: int, height: int
    ) -> QRect:
        """The outline of a rectangle of picture pixels, in physical pixels:
        its first and last physical rows and columns."""
        x, across = scale.span(left, width)
        y, down = scale.span(top, height)
        return QRect(x, y, across - 1, down - 1)

    @staticmethod
    def draw_ants(
        painter: QPainter, scale: Magnification, rect: QRect, color: QColor = HELD
    ) -> None:
        """Ants around ``rect``, physical pixels: a black line with dashes of
        ``color``."""
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(LINE, 1))
        painter.drawRect(rect)
        painter.setPen(dashed_pen(color, scale))
        painter.drawRect(rect)

    @staticmethod
    def draw_ring(painter: QPainter, rect: QRect) -> None:
        """Two rings around ``rect``, physical pixels: black outside, white
        in."""
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(LINE, 1))
        painter.drawRect(rect)
        painter.setPen(QPen(HELD, 1))
        painter.drawRect(rect.adjusted(1, 1, -1, -1))


class MarkedArea(SheetArea):
    """Scrolls a :class:`MarkedSheet`, its pan leaving the sheet passive while
    the hand is up; a left or right press beside the picture is ``away``."""

    #: A press beside the picture, with its button.
    away = Signal(object)

    def __init__(
        self, sheet: MarkedSheet, zooms: QComboBox, parent: QWidget | None = None
    ) -> None:
        super().__init__(sheet, zooms, parent, sheet.set_passive)

    def middle(self) -> QPointF:
        """The viewport's center, in the sheet's coordinates."""
        viewport = self.viewport()
        return QPointF(self.widget().mapFrom(viewport, viewport.rect().center()))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self.panner.press(event):
            return
        if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            self.away.emit(event.button())
            event.accept()
            return
        super().mousePressEvent(event)
