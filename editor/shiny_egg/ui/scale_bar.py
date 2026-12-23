"""A stretch of memory painted to scale: runs as rectangles along one bar.

The bar is drawn back to front: a flat ground for everything that is no run,
then each run over it, never narrower than :data:`MINIMUM_WIDTH`, so a run a
hairline at any honest scale still has a color. What is under the cursor is
found off the *offset* the point stands for, not off the painted rectangles,
which round. A subclass says which runs it has and how one is painted.

The ground and the outline are derived from the palette at paint time, so a
theme switch needs nothing but the repaint Qt already sends. A bar may go on
past the end of its memory (:meth:`ScaleBar._memory`), over the window's own
background.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from PySide6.QtCore import QRect, QSize, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPalette
from PySide6.QtWidgets import QSizePolicy, QWidget

#: How tall one bar is, in device-independent pixels.
BAR_HEIGHT = 26

#: The narrowest a run is painted.
MINIMUM_WIDTH = 3

#: How far the ground sits from the surface toward the text: a shape rather
#: than a background, with no hue of its own.
GROUND_GREY = 0.22


def blended(base: QColor, toward: QColor, amount: float) -> QColor:
    """``base`` moved ``amount`` of the way to ``toward``."""
    return QColor.fromRgbF(
        *(
            one + (other - one) * amount
            for one, other in zip(base.getRgbF()[:3], toward.getRgbF()[:3], strict=True)
        )
    )


def ground(palette: QPalette) -> QColor:
    """The flat tone of everything that is no run: the surface seen from a
    little way off, so it reads on the light theme and the dark one."""
    return blended(
        palette.color(QPalette.ColorRole.Base),
        palette.color(QPalette.ColorRole.WindowText),
        GROUND_GREY,
    )


class ScaleBar(QWidget):
    """Runs of one stretch of memory, painted to scale.

    A subclass answers :meth:`_extent`, :meth:`_spans`, :meth:`_describe` and
    :meth:`_paint_run`, and may draw over the runs in :meth:`_paint_over`.
    """

    #: The offset under the cursor, from the bar's left edge, or ``None`` when
    #: the cursor left the bar.
    hovered = Signal(object)
    #: The offset clicked.
    clicked = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(BAR_HEIGHT)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(480, BAR_HEIGHT)

    # -- what a subclass says --------------------------------------------------

    def _extent(self) -> int:
        """How many bytes the whole bar stands for."""
        raise NotImplementedError

    def _memory(self) -> int:
        """How many of those bytes are memory, from the left: the rest has no
        ground and no outline."""
        return self._extent()

    def _spans(self) -> Iterable[tuple[Any, int, int]]:
        """Every run as ``(run, start, end)``, offsets from the bar's left
        edge, in order."""
        raise NotImplementedError

    def _describe(self, at: int) -> str:
        """One line about the byte at offset ``at``, for its tooltip."""
        raise NotImplementedError

    def _paint_run(
        self, painter: QPainter, run: Any, box: QRect, palette: QPalette
    ) -> None:
        """Paint ``run`` into ``box``, over the ground."""
        raise NotImplementedError

    def _paint_over(self, painter: QPainter, palette: QPalette) -> None:
        """Draw what sits over every run and under the bar's own outline."""

    # -- the bar -----------------------------------------------------------------

    def offset_at(self, x: int) -> int:
        """The offset a point along the bar stands for."""
        extent = self._extent()
        return max(min(int(x * extent / max(self.width(), 1)), extent - 1), 0)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        palette = self.palette()
        area = self.rect()
        memory = QRect(area)
        memory.setWidth(round(self._memory() * area.width() / self._extent()))
        painter.fillRect(memory, ground(palette))
        for run, box in self._boxes(area):
            self._paint_run(painter, run, box, palette)
        self._paint_over(painter, palette)
        painter.setPen(ground(palette).darker(140))
        painter.drawRect(memory.adjusted(0, 0, -1, -1))

    def _boxes(self, area: QRect) -> list[tuple[Any, QRect]]:
        """Every run and the rectangle it gets, in order. Both edges are
        rounded from the run's own offsets, so neighbours share an edge, and
        a run narrower than :data:`MINIMUM_WIDTH` is widened rather than
        dropped."""
        extent = self._extent()
        made = []
        for run, start, end in self._spans():
            left = round(start * area.width() / extent)
            right = round(end * area.width() / extent)
            width = max(right - left, MINIMUM_WIDTH)
            # Widened inward at the bar's end, where it would be clipped.
            left = min(left, area.width() - width)
            made.append((run, QRect(left, area.top(), width, area.height())))
        return made

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        at = self.offset_at(event.position().toPoint().x())
        self.setToolTip(self._describe(at))
        self.hovered.emit(at)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        self.clicked.emit(self.offset_at(event.position().toPoint().x()))

    def leaveEvent(self, event) -> None:  # noqa: N802, ANN001 - Qt override
        self.hovered.emit(None)
        super().leaveEvent(event)
