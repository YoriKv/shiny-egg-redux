"""The Pixel Editor's picture: a sheet that hears the mouse in picture pixels
and wears the editor's marks.

:class:`PixelSheet` is a :class:`~shiny_egg.ui.sheet_marks.MarkedSheet`, so
it draws at the zoom box's zoom, whole in physical pixels, hatches color 0
where asked, and leaves the buttons to the pan while its hand is up. It
turns the mouse into pixels: a left press, each pixel a left drag reaches,
clamped to the picture so a stroke run off the edge keeps painting along it,
and the release; a right press, and each new pixel a right drag reaches as
another right press, which is how the eyedropper sweeps; a double-click; the
pixel under the pointer. A press beside the picture goes on to its
:class:`~shiny_egg.ui.sheet_marks.MarkedArea` as ``away``.

Over the picture it paints the hatch over the cells that take no paint, the
grid -- the layout's cells, and every pixel once a pixel is wide enough to
have edges -- the selection's ants, and the pen's color on the pixel under
the pointer.

What a gesture means is :class:`shiny_egg.pixel_tools.Tools`';
``docs/editor/pixel-editor.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from shiny_egg.pixel_tools import GridMode, Rect
from shiny_egg.ui.sheet_marks import MarkedSheet

#: The pixel lattice, drawn faintly, and the cells' lattice over it.
PIXEL_GRID = QColor(0x80, 0x80, 0x80, 0x50)
CELL_GRID = QColor(0x40, 0x80, 0xFF, 0xA0)
#: A pixel is a grid cell once it is this many physical pixels wide.
PIXEL_GRID_ZOOM = 4
#: The ring round the pen's target, so it shows on a pixel of its own color.
PREVIEW_RING = QColor(0xFF, 0xFF, 0xFF, 0xC0)
#: The two inks of the hatch over a cell that takes no paint, crossing:
#: half-transparent, so the picture still shows.
LOCKED_INKS = (
    (QColor(0, 0, 0, 0x90), Qt.BrushStyle.BDiagPattern),
    (QColor(0xFF, 0xFF, 0xFF, 0x70), Qt.BrushStyle.FDiagPattern),
)

type Pixel = tuple[int, int]


class PixelSheet(MarkedSheet):
    """A picture that hears the mouse in its own pixels."""

    #: A button went down on a pixel: ``x``, ``y``, the button.
    pressed = Signal(int, int, object)
    #: The left button is held and the pointer reached another pixel.
    dragged = Signal(int, int)
    #: The left button came up, on this pixel.
    released = Signal(int, int)
    #: A left double-click on this pixel; the release that follows is heard.
    double_clicked = Signal(int, int)
    #: The pointer is over this pixel, or ``(-1, -1)`` for none.
    pointed = Signal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._grid = GridMode.PIXELS
        self._marquee: Rect | None = None
        self._locked: tuple[Rect, ...] = ()
        self._preview: QColor | None = None
        self._pointed: Pixel | None = None
        self._left = False
        self._right = False
        self._last: Pixel | None = None
        self.setCursor(Qt.CursorShape.CrossCursor)

    # -- the marks -------------------------------------------------------------

    def set_grid(self, mode: GridMode) -> None:
        self._grid = mode
        self.update()

    @property
    def grid(self) -> GridMode:
        return self._grid

    def set_locked(self, rects: Sequence[Rect]) -> None:
        """Hatch ``rects``, picture pixels: cells that take no paint."""
        rects = tuple(rects)
        if rects != self._locked:
            self._locked = rects
            self.update()

    @property
    def locked(self) -> tuple[Rect, ...]:
        return self._locked

    def set_marquee(self, rect: Rect | None) -> None:
        """Ants round ``rect``, picture pixels, or none."""
        self._marquee = rect
        self.update()

    @property
    def marquee(self) -> Rect | None:
        return self._marquee

    def set_preview(self, color: QColor | None) -> None:
        """Show the pen's color on the pixel under the pointer, or not."""
        self._preview = color
        self.update()

    @property
    def preview(self) -> QColor | None:
        return self._preview

    # -- pixels ----------------------------------------------------------------

    def pixel_at(self, at: QPointF, clamp: bool = False) -> Pixel | None:
        """The picture pixel under a logical position: the draw's inverse.
        With ``clamp``, the nearest for a position off the picture."""
        if self.image.isNull():
            return None
        scale = self.magnification
        x, y = scale.pixel(at.x()), scale.pixel(at.y())
        width, height = self.image.width(), self.image.height()
        if clamp:
            return max(0, min(x, width - 1)), max(0, min(y, height - 1))
        return (x, y) if 0 <= x < width and 0 <= y < height else None

    # -- the mouse -------------------------------------------------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        button = event.button()
        pixel = None if self.passive else self.pixel_at(event.position())
        if pixel is None or button not in (
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.RightButton,
        ):
            event.ignore()
            return
        if button == Qt.MouseButton.LeftButton:
            self._left = True
        else:
            self._right = True
        self._last = pixel
        event.accept()
        self.pressed.emit(*pixel, button)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        pixel = None if self.passive else self.pixel_at(event.position())
        if pixel is None or event.button() != Qt.MouseButton.LeftButton:
            event.ignore()
            return
        # Qt delivers press, release, double-click, release: the double-click
        # stands in for the second press.
        self._left = True
        self._last = pixel
        event.accept()
        self.double_clicked.emit(*pixel)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        super().mouseMoveEvent(event)
        at = event.position()
        if self._left:
            pixel = self.pixel_at(at, clamp=True)
            if pixel != self._last:
                self._last = pixel
                self.dragged.emit(*pixel)
        elif self._right:
            pixel = self.pixel_at(at)
            if pixel is not None and pixel != self._last:
                self._last = pixel
                self.pressed.emit(*pixel, Qt.MouseButton.RightButton)
        self._point(self.pixel_at(at))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        button = event.button()
        if button == Qt.MouseButton.LeftButton and self._left:
            self._left = False
            self._last = None
            self.released.emit(*self.pixel_at(event.position(), clamp=True))
        elif button == Qt.MouseButton.RightButton and self._right:
            self._right = False
            self._last = None
        else:
            event.ignore()
            return
        event.accept()

    def leaveEvent(self, event) -> None:  # noqa: ANN001, N802 - Qt override
        super().leaveEvent(event)
        self._point(None)

    def _point(self, pixel: Pixel | None) -> None:
        if pixel == self._pointed:
            return
        self._pointed = pixel
        self.pointed.emit(*(pixel if pixel is not None else (-1, -1)))
        if self._preview is not None:
            self.update()

    # -- painting --------------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if self.image.isNull():
            return
        scale = self.magnification
        painter = QPainter(self)
        painter.scale(1 / scale.ratio, 1 / scale.ratio)
        for color, pattern in LOCKED_INKS if self._locked else ():
            brush = QBrush(color, pattern)
            for rect in self._locked:
                painter.fillRect(self.outline(scale, *rect).adjusted(0, 0, 1, 1), brush)
        if self._grid is not GridMode.NONE:
            self._paint_grid(painter)
        if self._marquee is not None:
            self.draw_ants(painter, scale, self.outline(scale, *self._marquee))
        if self._preview is not None and self._pointed is not None:
            box = self.outline(scale, *self._pointed, 1, 1)
            painter.fillRect(box.adjusted(0, 0, 1, 1), self._preview)
            painter.setPen(QPen(PREVIEW_RING, 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(box)
        painter.end()

    def _paint_grid(self, painter: QPainter) -> None:
        """The lattices, in physical pixels, each line on the first physical
        pixel of the picture pixel it starts."""
        scale = self.magnification
        width, height = self.image.width(), self.image.height()
        across, down = scale.end(width), scale.end(height)
        cell_width, cell_height = self._cell
        steps = [((cell_width, cell_height), CELL_GRID)]
        if self._grid is GridMode.PIXELS and scale.across >= PIXEL_GRID_ZOOM:
            steps.insert(0, ((1, 1), PIXEL_GRID))
        for (step_x, step_y), color in steps:
            painter.setPen(QPen(color, 1))
            for x in range(step_x, width, step_x):
                at = scale.start(x)
                painter.drawLine(at, 0, at, down - 1)
            for y in range(step_y, height, step_y):
                at = scale.start(y)
                painter.drawLine(0, at, across - 1, at)
