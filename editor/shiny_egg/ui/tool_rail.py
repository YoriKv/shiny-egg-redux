"""The tool rail the editor window's two modes share: one column of
buttons over an editor's tool specs, whose order is the rail's.

The rail owns no tool: it says which button was pressed
(:attr:`ToolRail.tool_selected`) and is told which to show
(:meth:`ToolRail.set_tool`). Every face is drawn here, by
:func:`pixel_face` or :func:`tilemap_face`, in the palette's ink at the
screen's ratio, and drawn again when the theme or the screen changes: the
shapes as the shape they draw, and the pencil, the fill's bucket, the
eyedropper and the replace as a few strokes, the bundled icon font holding
none of them.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from enum import Enum
from typing import Protocol

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.pixel_tools import Tool as PixelTool
from shiny_egg.tilemap_tools import Tool as TilemapTool
from shiny_egg.ui.theme import follow_theme

#: A tool button's side, and the face drawn inside it.
BUTTON = 30
FACE = 20
#: The face's square, inside its margin.
INSET = 3
BOX = QRect(INSET, INSET, FACE - 2 * INSET, FACE - 2 * INSET)


class RailSpec(Protocol):
    """A tool as the rail shows it."""

    tool: Enum
    label: str
    tip: str
    key: str


#: Draws a tool's face with a painter already holding the ink's pen.
Draw = Callable[[QPainter, Enum, QColor], None]


class ToolRail(QWidget):
    """One column of tool buttons over ``specs``, exactly one of them down,
    each face drawn by ``draw``."""

    tool_selected = Signal(object)

    def __init__(
        self, specs: Sequence[RailSpec], draw: Draw, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._draw = draw
        self.buttons: dict[Enum, QToolButton] = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Maximum)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        for spec in specs:
            button = QToolButton()
            button.setToolTip(f"{spec.label} ({spec.key}). {spec.tip}")
            button.setText(spec.label)
            button.setAccessibleName(spec.label)
            button.setCheckable(True)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setFixedSize(BUTTON, BUTTON)
            button.setIconSize(QSize(FACE, FACE))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(
                lambda _=False, tool=spec.tool: self.tool_selected.emit(tool)
            )
            self._group.addButton(button)
            layout.addWidget(button)
            self.buttons[spec.tool] = button
        self._bake()
        follow_theme(self, self._bake, scale=True)

    @property
    def tool(self) -> Enum:
        return next(tool for tool, button in self.buttons.items() if button.isChecked())

    def set_tool(self, tool: Enum) -> None:
        """Show ``tool`` down, without announcing it."""
        self.buttons[tool].setChecked(True)

    def _bake(self) -> None:
        ink = self.palette().color(
            QPalette.ColorGroup.Active, QPalette.ColorRole.ButtonText
        )
        ratio = self.devicePixelRatioF()
        for tool, button in self.buttons.items():
            button.setIcon(QIcon(face(self._draw, tool, ink, ratio)))


def face(draw: Draw, tool: Enum, ink: QColor, ratio: float) -> QPixmap:
    """``tool``'s face as ``draw`` draws it, :data:`FACE` logical pixels
    square, in ``ink`` on nothing."""
    size = round(FACE * ratio)
    pixmap = QPixmap(size, size)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(ink, 2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    draw(painter, tool, ink)
    painter.end()
    return pixmap


def pixel_face(painter: QPainter, tool: Enum, ink: QColor) -> None:
    """A :class:`~shiny_egg.pixel_tools.Tool`'s face."""
    if tool in (PixelTool.RECT_FILLED, PixelTool.ELLIPSE_FILLED):
        painter.setBrush(ink)
    if tool is PixelTool.LINE:
        painter.drawLine(BOX.bottomLeft(), BOX.topRight())
    elif tool in (PixelTool.RECT, PixelTool.RECT_FILLED):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.drawRect(BOX)
    elif tool in (PixelTool.ELLIPSE, PixelTool.ELLIPSE_FILLED):
        painter.drawEllipse(QRectF(BOX))
    elif tool is PixelTool.SELECT:
        _marquee(painter)
    elif tool is PixelTool.PENCIL:
        _pencil(painter, ink)
    elif tool is PixelTool.FILL:
        _bucket(painter, ink)
    elif tool is PixelTool.REPLACE:
        _replace(painter, ink)
    else:
        _dropper(painter, ink)


def tilemap_face(painter: QPainter, tool: Enum, ink: QColor) -> None:
    """A :class:`~shiny_egg.tilemap_tools.Tool`'s face."""
    if tool is TilemapTool.SELECT:
        _marquee(painter)
    elif tool is TilemapTool.PENCIL:
        _pencil(painter, ink)
    elif tool is TilemapTool.FILL:
        _bucket(painter, ink)
    else:
        _replace(painter, ink)


def _marquee(painter: QPainter) -> None:
    """A dashed square."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    pen = painter.pen()
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    pen.setDashPattern([2, 2])
    painter.setPen(pen)
    painter.drawRect(BOX)


def _pencil(painter: QPainter, ink: QColor) -> None:
    """A pencil laid corner to corner, its point at the bottom left."""
    body = QPolygonF(
        [
            QPointF(7, 17),
            QPointF(3, 17),
            QPointF(3, 13),
            QPointF(13, 3),
            QPointF(17, 7),
        ]
    )
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPolygon(body)
    painter.setBrush(ink)
    painter.drawPolygon(QPolygonF([QPointF(3, 17), QPointF(3, 14), QPointF(6, 17)]))
    painter.drawLine(QPointF(11, 5), QPointF(15, 9))


def _bucket(painter: QPainter, ink: QColor) -> None:
    """A tipped bucket, and the drop it pours."""
    painter.save()
    painter.translate(9, 10)
    painter.rotate(-40)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(QRectF(-5, -4, 10, 9))
    painter.drawLine(QPointF(-5, -4), QPointF(5, -4))
    painter.restore()
    drop = QPainterPath(QPointF(16.5, 10))
    drop.cubicTo(QPointF(18.5, 13.5), QPointF(19, 16), QPointF(16.5, 16.5))
    drop.cubicTo(QPointF(14, 16), QPointF(14.5, 13.5), QPointF(16.5, 10))
    painter.setBrush(ink)
    painter.drawPath(drop)


def _dropper(painter: QPainter, ink: QColor) -> None:
    """An eyedropper corner to corner: its bulb at the top right, its tip at
    the bottom left."""
    painter.setBrush(ink)
    painter.drawEllipse(QPointF(14.5, 5.5), 3, 3)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawLine(QPointF(10, 7), QPointF(13, 10))
    painter.drawLine(QPointF(12, 8.5), QPointF(4.5, 16))
    painter.drawLine(QPointF(4.5, 16), QPointF(3.5, 17))


def _replace(painter: QPainter, ink: QColor) -> None:
    """An empty square at the top left, a filled one at the bottom right,
    and an arrow bending from the first to the second."""
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(QRectF(3, 3, 5, 5))
    painter.setBrush(ink)
    painter.drawRect(QRectF(12, 12, 5, 5))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPolyline(
        QPolygonF([QPointF(10.5, 5.5), QPointF(14.5, 5.5), QPointF(14.5, 9.5)])
    )
    painter.drawPolyline(
        QPolygonF([QPointF(12.5, 7.5), QPointF(14.5, 9.5), QPointF(16.5, 7.5)])
    )
