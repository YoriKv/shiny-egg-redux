"""A grid of colors, painted: the Palettes window's swatches.

Rows of :class:`~shiny_egg.palettes.Swatch` in a fixed number of columns
that never reflow, so CGRAM's sixteen stay a row however narrow the window.
A swatch with no source is drawn hatched and cannot be picked; one the
project has edited carries a corner mark, top right; one the window marks
(what the level's selection uses) another, top left. The grid owns no
palette: what a pick means is its window's. Only the chrome (lines,
outline, marks) follows the theme, read from the palette each paint; a
swatch is its own color. A subclass may say otherwise whether a swatch is
picked (:meth:`SwatchGrid.pickable`), as the Pixel Editor's pens do, every
one of which is. :class:`SwatchStrip` is one only to look at, as the Level
Header window's.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPalette,
    QPen,
    QPolygon,
)
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from shiny_egg.palettes import Swatch, rgb, tip

#: A swatch's side, in device-independent pixels.
CELL = 22
#: The diagonals' spacing in a swatch with no source, and their two inks:
#: half-transparent, so the color still shows.
HATCH_STEP = 4
HATCH_INKS = (QColor(0, 0, 0, 130), QColor(255, 255, 255, 130))
#: The side of an edited swatch's corner mark, and of a marked one's.
MARK = 7


class SwatchGrid(QWidget):
    """Rows of swatches, each row from the first column."""

    #: The selected swatch's index changed: ``-1`` for none.
    picked = Signal(int)
    #: Change was asked of a swatch, by double-click or Return.
    activated = Signal(int)

    def __init__(
        self, columns: int, parent: QWidget | None = None, *, cell: int = CELL
    ) -> None:
        super().__init__(parent)
        self._columns = columns
        #: A swatch's side, :data:`CELL` unless another is asked for.
        self._cell = cell
        self._swatches: tuple[Swatch, ...] = ()
        #: Each swatch's row and column.
        self._cells: tuple[tuple[int, int], ...] = ()
        self._rows = 0
        self._selected = -1
        self._marked: frozenset[int] = frozenset()
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    # -- what is shown ---------------------------------------------------------

    def set_rows(self, rows: Sequence[Sequence[Swatch]]) -> None:
        """Show ``rows``. The selection stays on its index while that
        swatch has a source, and is dropped otherwise."""
        if any(len(row) > self._columns for row in rows):
            raise ValueError(f"a row is longer than the grid's {self._columns}")
        self._swatches = tuple(swatch for row in rows for swatch in row)
        self._cells = tuple(
            (number, column)
            for number, row in enumerate(rows)
            for column in range(len(row))
        )
        self._rows = len(rows)
        if not self.pickable(self._selected):
            self.select(-1)
        self._marked = frozenset(
            index for index in self._marked if index < len(self._swatches)
        )
        self.updateGeometry()
        self.update()

    def set_columns(self, columns: int) -> None:
        """Show nothing, in ``columns`` columns, until :meth:`set_rows`."""
        self._columns = columns
        self.set_rows(())

    @property
    def swatches(self) -> tuple[Swatch, ...]:
        return self._swatches

    @property
    def selected(self) -> int:
        return self._selected

    @property
    def swatch(self) -> Swatch | None:
        """The selected swatch."""
        return self._swatches[self._selected] if self._selected >= 0 else None

    @property
    def marked(self) -> frozenset[int]:
        return self._marked

    def set_marked(self, indices: Iterable[int]) -> None:
        """Mark the swatches at ``indices``, apart from the selection; kept
        across :meth:`set_rows` while still in range."""
        marked = frozenset(indices)
        if any(not 0 <= index < len(self._swatches) for index in marked):
            raise ValueError(f"a mark is past the grid's {len(self._swatches)}")
        if marked != self._marked:
            self._marked = marked
            self.update()

    def select(self, index: int) -> None:
        """Select ``index``; one with no source, or none, clears it."""
        wanted = index if self.pickable(index) else -1
        if wanted == self._selected:
            return
        self._selected = wanted
        self.update()
        self.picked.emit(wanted)

    def pickable(self, index: int) -> bool:
        """Whether swatch ``index`` can be picked: one with a source."""
        return 0 <= index < len(self._swatches) and (
            self._swatches[index].offset is not None
        )

    # -- where things are ------------------------------------------------------

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        cell = self._cell
        return QSize(self._columns * cell + 1, max(1, self._rows) * cell + 1)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return self.sizeHint()

    def rect_of(self, index: int) -> QRect:
        row, column = self._cells[index]
        cell = self._cell
        return QRect(column * cell, row * cell, cell, cell)

    def index_at(self, point: QPoint) -> int:
        """The swatch under ``point``, or ``-1``."""
        cell = (point.y() // self._cell, point.x() // self._cell)
        if point.x() < 0 or point.y() < 0:
            return -1
        try:
            return self._cells.index(cell)
        except ValueError:
            return -1

    # -- gestures --------------------------------------------------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() is Qt.MouseButton.LeftButton:
            self.select(self.index_at(event.position().toPoint()))
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        index = self.index_at(event.position().toPoint())
        if event.button() is Qt.MouseButton.LeftButton and self.pickable(index):
            self.select(index)
            self.activated.emit(index)
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        index = self.index_at(event.position().toPoint())
        text = tip(self._swatches[index]) if index >= 0 else ""
        QToolTip.showText(event.globalPosition().toPoint(), text, self)
        super().mouseMoveEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        key = event.key()
        steps = {
            Qt.Key.Key_Left: (0, -1),
            Qt.Key.Key_Right: (0, 1),
            Qt.Key.Key_Up: (-1, 0),
            Qt.Key.Key_Down: (1, 0),
        }
        if key in steps and self._swatches:
            self._step(*steps[key])
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._selected >= 0:
                self.activated.emit(self._selected)
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    def _step(self, rows: int, columns: int) -> None:
        """Move the selection a swatch that way, over those with no source;
        from none, to the first that has one."""
        if self._selected < 0:
            pickable = (i for i in range(len(self._swatches)) if self.pickable(i))
            self.select(next(pickable, -1))
            return
        row, column = self._cells[self._selected]
        while True:
            row, column = row + rows, column + columns
            if not (0 <= row < self._rows and 0 <= column < self._columns):
                return
            if (row, column) in self._cells:
                index = self._cells.index((row, column))
                if self.pickable(index):
                    self.select(index)
                    return

    # -- painting --------------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        chrome = self.palette()
        for index, swatch in enumerate(self._swatches):
            where = self.rect_of(index)
            painter.fillRect(where, QColor(*rgb(swatch.word)))
            if not self.pickable(index):
                _hatch(painter, where)
            if swatch.edited:
                corner = where.topRight() + QPoint(1, 0)
                painter.setPen(QPen(chrome.base().color(), 1))
                painter.setBrush(chrome.highlight().color())
                painter.drawPolygon(
                    QPolygon(
                        [corner - QPoint(MARK, 0), corner, corner + QPoint(0, MARK)]
                    )
                )
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(chrome.mid().color(), 1))
            painter.drawRect(where)
        if self._selected >= 0:
            draw_rings(painter, self.rect_of(self._selected), chrome)
        # Over the rings, which would hide it: light, with a dark edge, to
        # read on any color, whichever of the text and the ground is light.
        light, dark = sorted(
            (chrome.text().color(), chrome.base().color()),
            key=lambda color: -color.lightness(),
        )
        painter.setPen(QPen(dark, 1))
        painter.setBrush(light)
        for index in self._marked:
            corner = self.rect_of(index).topLeft()
            painter.drawPolygon(
                QPolygon([corner, corner + QPoint(MARK, 0), corner + QPoint(0, MARK)])
            )


class SwatchStrip(SwatchGrid):
    """Swatches to look at: no selection, no focus, no Change; each still
    says what it is in its tooltip."""

    def __init__(
        self, columns: int, parent: QWidget | None = None, *, cell: int
    ) -> None:
        super().__init__(columns, parent, cell=cell)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        event.ignore()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        event.ignore()


def draw_rings(painter: QPainter, where: QRect, chrome: QPalette) -> None:
    """Ring ``where`` as the one selected: two rings, the text's color and
    the ground's, as one alone disappears into a swatch of its color."""
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(chrome.text().color(), 2))
    painter.drawRect(where.adjusted(1, 1, -1, -1))
    painter.setPen(QPen(chrome.base().color(), 1))
    painter.drawRect(where.adjusted(3, 3, -3, -3))


def _hatch(painter: QPainter, where: QRect) -> None:
    """Rule ``where`` with diagonals: no source, not editable."""
    painter.save()
    painter.setClipRect(where)
    for shift, ink in enumerate(HATCH_INKS):
        painter.setPen(QPen(ink, 1))
        for start in range(0, where.width() + where.height(), HATCH_STEP):
            painter.drawLine(
                where.left() + start + shift,
                where.top(),
                where.left() + shift,
                where.top() + start,
            )
    painter.restore()
