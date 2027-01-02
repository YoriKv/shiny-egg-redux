"""The small pictures Project > Sprites draws beside a sprite's
properties: its hitbox with its portrait (:class:`HitboxView`) and a
palette row's colors (:class:`Swatches`); and a :class:`Spinner` over a
picture while its new one is on its way. The spit-out picture is a plain
label. The graphics file is a
:class:`~shiny_egg.ui.tile_sheet.SheetView`.

``docs/editor/sprites-window.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Sequence
from math import ceil

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QHideEvent,
    QImage,
    QPainter,
    QPaintEvent,
    QPalette,
    QPen,
    QShowEvent,
)
from PySide6.QtWidgets import QWidget

from shiny_egg.raster import bgr555
from shiny_egg.sprite_properties import Shape

#: The most the hitbox view's side grows to, in logical pixels: it is as
#: big as its drawing.
HITBOX_SIDE = 96
#: The space around the drawing.
MARGIN = 2
#: The most the hitbox view enlarges a game pixel.
HITBOX_ZOOM = 2
#: A sprite's cell: its position is the cell's top left.
CELL = 16
HITBOX_INK = QColor(0xFF, 0x30, 0x30)
#: The box's fill alpha, and an unused box's fill and line alphas.
BOX_FILL = 60
UNUSED_FILL = 20
UNUSED_INK = 140
#: A swatch's side, in logical pixels.
SWATCH = 10
#: The spinner's side and its gap from its picture's corner, in logical
#: pixels; how long a turn's step lasts; the arc's sweep and one step's
#: turn, in degrees.
SPINNER_SIDE = 14
SPINNER_GAP = 2
SPINNER_STEP_MS = 80
SPINNER_SWEEP = 270
SPINNER_TURN = 30


def color_of(word: int) -> QColor:
    """A BGR555 color as Qt's."""
    red, green, blue = bgr555(word)
    return QColor(red * 255 // 31, green * 255 // 31, blue * 255 // 31)


class Spinner(QWidget):
    """A small arc turning in the top-right corner of the fixed-size
    widget it is put on, while :meth:`spin` says so: a new picture is on
    its way. It turns only while it shows."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFixedSize(SPINNER_SIDE, SPINNER_SIDE)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(SPINNER_STEP_MS)
        self._timer.timeout.connect(self.step)
        # In the top-right corner of its picture, whose size is fixed.
        self.move(parent.width() - SPINNER_SIDE - SPINNER_GAP, SPINNER_GAP)
        self.hide()

    @property
    def turning(self) -> bool:
        return self._timer.isActive()

    def spin(self, on: bool) -> None:
        """Show and turn, or hide."""
        self.setVisible(on)

    def step(self) -> None:
        self._angle = (self._angle + SPINNER_TURN) % 360
        self.update()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._timer.start()

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802 - Qt override
        super().hideEvent(event)
        self._timer.stop()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(self.palette().color(QPalette.ColorRole.PlaceholderText), 2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        arc = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        # Qt's angles are sixteenths of a degree, counterclockwise.
        painter.drawArc(arc, -self._angle * 16, SPINNER_SWEEP * 16)
        painter.end()


class HitboxView(QWidget):
    """A hitbox shape drawn to scale with the sprite's portrait: the
    sprite's 16×16 cell dotted, the portrait at its offset from the cell
    (centered on it for a glyph, which has none), the box in red where the
    shape puts its middle from the cell's top left. The zoom fits the union
    of the three, centered, and the view is as big as that drawing."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(HITBOX_SIDE, HITBOX_SIDE)
        self.image: QImage | None = None
        self.offset: tuple[int, int] | None = None
        self.shape: Shape | None = None
        #: Nothing reads the box: drawn dashed and faint.
        self.unused = False

    def show_shape(
        self,
        image: QImage | None,
        offset: tuple[int, int] | None,
        shape: Shape | None,
        unused: bool = False,
    ) -> None:
        """Show ``shape`` with ``image``, its top-left ``offset`` pixels from
        the cell's top left; ``None`` centers it on the cell. A box nothing
        reads (``unused``) is drawn dashed and faint."""
        self.image, self.offset, self.shape = image, offset, shape
        self.unused = unused
        reach, zoom = self._fit()
        self.setFixedSize(
            ceil(reach.width() * zoom) + 2 * MARGIN,
            ceil(reach.height() * zoom) + 2 * MARGIN,
        )
        self.setToolTip(
            ""
            if shape is None
            else (
                f"{shape.width}×{shape.height} px, its middle {shape.x}, {shape.y} "
                "px from the sprite's top left."
            )
        )
        self.update()

    def _picture(self) -> QRectF | None:
        """The portrait's place, in game pixels from the cell's top left."""
        if self.image is None:
            return None
        width, height = self.image.width(), self.image.height()
        if self.offset is None:
            return QRectF((CELL - width) / 2, (CELL - height) / 2, width, height)
        return QRectF(self.offset[0], self.offset[1], width, height)

    def _box(self) -> QRectF | None:
        shape = self.shape
        if shape is None:
            return None
        return QRectF(
            shape.x - shape.half_width,
            shape.y - shape.half_height,
            shape.width,
            shape.height,
        )

    def _fit(self) -> tuple[QRectF, float]:
        """The union of the cell, the picture and the box, in game pixels
        from the cell's top left, and the zoom that fits it in
        :data:`HITBOX_SIDE`."""
        reach = QRectF(0, 0, CELL, CELL)
        for one in (self._picture(), self._box()):
            if one is not None:
                reach = reach.united(one)
        side = max(reach.width(), reach.height())
        return reach, min(HITBOX_ZOOM, (HITBOX_SIDE - 2 * MARGIN) / side)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        cell = QRectF(0, 0, CELL, CELL)
        picture, box = self._picture(), self._box()
        reach, zoom = self._fit()
        middle = reach.center()

        def placed(rect: QRectF) -> QRectF:
            """``rect`` in game pixels as the view's logical pixels."""
            return QRectF(
                self.width() / 2 + (rect.left() - middle.x()) * zoom,
                self.height() / 2 + (rect.top() - middle.y()) * zoom,
                rect.width() * zoom,
                rect.height() * zoom,
            )

        if picture is not None:
            painter.drawImage(placed(picture), self.image)
        faint = self.palette().color(QPalette.ColorRole.PlaceholderText)
        painter.setPen(QPen(faint, 1, Qt.PenStyle.DotLine))
        painter.drawRect(placed(cell))
        if box is not None:
            shown = placed(box)
            ink = QColor(HITBOX_INK)
            fill = QColor(HITBOX_INK)
            fill.setAlpha(UNUSED_FILL if self.unused else BOX_FILL)
            painter.fillRect(shown, fill)
            if self.unused:
                ink.setAlpha(UNUSED_INK)
            line = Qt.PenStyle.DashLine if self.unused else Qt.PenStyle.SolidLine
            painter.setPen(QPen(ink, 1, line))
            painter.drawRect(shown)
        painter.end()


class Swatches(QWidget):
    """A row of colors, a square each."""

    def __init__(self) -> None:
        super().__init__()
        self.colors: tuple[int, ...] = ()

    def show_colors(self, colors: Sequence[int], tip: str) -> None:
        self.colors = tuple(colors)
        self.setFixedSize(SWATCH * len(self.colors), SWATCH)
        self.setToolTip(tip)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        for at, word in enumerate(self.colors):
            painter.fillRect(at * SWATCH, 0, SWATCH, SWATCH, color_of(word))
        painter.end()
