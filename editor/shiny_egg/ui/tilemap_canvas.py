"""The Tilemap Editor's two grids: the layer being edited, and the picker's
characters. Each is a :class:`~shiny_egg.ui.tile_sheet.TileSheet` that
hears the mouse in cells and wears the editor's marks.

:class:`EditSheet` turns presses into cells: a left press, each cell a drag
reaches and the release; a right click, or a right drag's start and the
cell it reaches once it is past a drag
(:func:`~shiny_egg.ui.picture_view.past_drag`); the cell under
the pointer. While the pan's hand is up (Space, or the middle button) it
takes no button, and the press goes on to its
:class:`~shiny_egg.ui.sheet_marks.MarkedArea`, whose
:class:`~shiny_egg.ui.picture_view.Panner` pans. A press on the area beside
the picture is ``away``. It paints, over the picture and its backdrop, the
selection's ants, a right drag's box, the hand's ghost and a ring, as
:class:`~shiny_egg.ui.sheet_marks.MarkedSheet` draws them.

What a gesture means is :class:`shiny_egg.tilemap_tools.Tools`'.
``docs/editor/tilemap-editor.md`` is the design.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, Qt, Signal
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

from shiny_egg.tilemap_stamps import Cell
from shiny_egg.tilemap_tools import Box
from shiny_egg.ui.canvas import HELD, PLACING
from shiny_egg.ui.device_pixels import Magnification
from shiny_egg.ui.picture_view import past_drag
from shiny_egg.ui.sheet_marks import MarkedSheet

#: How opaque the hand's ghost is drawn.
GHOST_OPACITY = 0.6


class EditSheet(MarkedSheet):
    """A picture cut in cells that hears the mouse in cells."""

    #: A left press: the cell, or ``None`` off the picture, and whether Alt
    #: was held.
    pressed = Signal(object, bool)
    #: A left drag reached a cell, which may be off the picture.
    dragged = Signal(object)
    released = Signal()
    #: A right press that did not travel: its cell, or ``None``.
    right_clicked = Signal(object)
    #: A right drag: the cell it was pressed on and the one it reached.
    grab_moved = Signal(object, object)
    grabbed = Signal(object, object)
    #: The cell under the pointer, or ``None`` off the picture.
    pointed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._backdrop: QColor | None = None
        self._left = False
        self._right: tuple[QPointF, Cell] | None = None
        self._grabbing = False
        self._reached: Cell | None = None
        self._pointed: Cell | None = None
        #: The marks, in cells.
        self.selection: Box | None = None
        self.band: Box | None = None
        self.ring: Box | None = None
        self.ghost: tuple[Cell, QImage] | None = None

    def set_backdrop(self, color: QColor | None) -> None:
        """What shows where the picture is transparent; nothing for
        ``None``."""
        self._backdrop = color
        self.picture_changed()

    def set_marks(
        self,
        selection: Box | None = None,
        band: Box | None = None,
        ghost: tuple[Cell, QImage] | None = None,
        ring: Box | None = None,
    ) -> None:
        self.selection, self.band, self.ghost, self.ring = selection, band, ghost, ring
        self.update()

    # -- cells --------------------------------------------------------------------

    @property
    def cell_size(self) -> tuple[int, int]:
        return self._cell

    def cell_at(self, at: QPointF) -> Cell:
        """The cell under a logical position, counted on past the picture's
        edges."""
        scale = self.magnification
        width, height = self._cell
        return scale.pixel(at.x()) // width, scale.pixel(at.y()) // height

    def _inside(self, cell: Cell) -> Cell | None:
        width, height = self._cell
        columns = self.image.width() // width
        rows = self.image.height() // height
        return cell if 0 <= cell[0] < columns and 0 <= cell[1] < rows else None

    # -- the mouse -----------------------------------------------------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        button = event.button()
        if (
            self._passive
            or self.image.isNull()
            or button
            not in (
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.RightButton,
            )
        ):
            event.ignore()
            return
        cell = self.cell_at(event.position())
        if button == Qt.MouseButton.LeftButton:
            self._left = True
            self._reached = cell
            alt = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            self.pressed.emit(self._inside(cell), alt)
        else:
            self._right = (event.position(), cell)
            self._grabbing = False
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        super().mouseMoveEvent(event)
        cell = self.cell_at(event.position())
        inside = self._inside(cell)
        if inside != self._pointed:
            self._pointed = inside
            self.pointed.emit(inside)
        if self._left and cell != self._reached:
            self._reached = cell
            self.dragged.emit(cell)
        if self._right is not None:
            start, first = self._right
            if past_drag(start, event.position()):
                self._grabbing = True
            if self._grabbing:
                self.grab_moved.emit(first, cell)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        button = event.button()
        if button == Qt.MouseButton.LeftButton and self._left:
            self._left = False
            self.released.emit()
        elif button == Qt.MouseButton.RightButton and self._right is not None:
            _, first = self._right
            self._right = None
            if self._grabbing:
                self.grabbed.emit(first, self.cell_at(event.position()))
            else:
                self.right_clicked.emit(self._inside(first))
        else:
            event.ignore()
            return
        event.accept()

    def leaveEvent(self, event) -> None:  # noqa: ANN001, N802 - Qt override
        super().leaveEvent(event)
        if self._pointed is not None:
            self._pointed = None
            self.pointed.emit(None)

    # -- painting ------------------------------------------------------------------

    def _paint_picture(self, painter: QPainter) -> None:
        if self._backdrop is not None:
            painter.fillRect(self.image.rect(), self._backdrop)
        super()._paint_picture(painter)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if self.image.isNull():
            return
        scale = self.magnification
        painter = QPainter(self)
        painter.scale(1 / scale.ratio, 1 / scale.ratio)
        if self.ghost is not None:
            (x, y), image = self.ghost
            width, height = self._cell
            left, wide = scale.span(x * width, image.width())
            top, tall = scale.span(y * height, image.height())
            painter.setOpacity(GHOST_OPACITY)
            painter.drawImage(QRect(left, top, wide, tall), image)
            painter.setOpacity(1)
            self.draw_ants(
                painter,
                scale,
                self._physical(scale, Box(x, y, 1, 1), image),
                PLACING,
            )
        for box, color in ((self.selection, HELD), (self.band, PLACING)):
            if box is not None:
                self.draw_ants(painter, scale, self._physical(scale, box), color)
        if self.ring is not None:
            self.draw_ring(painter, self._physical(scale, self.ring))
        painter.end()

    def _physical(
        self, scale: Magnification, box: Box, image: QImage | None = None
    ) -> QRect:
        """``box``'s outline in physical pixels, or the outline of ``image``
        laid at its corner."""
        width, height = self._cell
        wide = image.width() if image is not None else box.width * width
        tall = image.height() if image is not None else box.height * height
        return self.outline(scale, box.left * width, box.top * height, wide, tall)
