"""A table column of small push buttons drawn by a delegate rather than a
widget a cell, so a table of hundreds of rows fills as fast as one of text.
A row whose cell holds no text has no button."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QModelIndex, QRect, QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionButton,
    QStyleOptionViewItem,
)

#: The button's room around its text, and from the cell's edge.
PADDING = 12
MARGIN = 2


class ButtonCells(QStyledItemDelegate):
    """Each cell of the column a button showing the cell's text; ``clicked``
    with the row when one is pressed and released on it."""

    clicked = Signal(int)

    def __init__(self, parent=None) -> None:  # noqa: ANN001 - a QObject
        super().__init__(parent)
        #: The row pressed, while the mouse is down on its button.
        self._pressed: int | None = None

    def _button(self, option: QStyleOptionViewItem, index: QModelIndex):
        """The button's style option, or ``None`` for a cell with no text."""
        text = index.data(Qt.ItemDataRole.DisplayRole)
        if not text:
            return None
        button = QStyleOptionButton()
        button.text = text
        button.rect = QRect(option.rect).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        button.state = QStyle.StateFlag.State_Enabled
        if self._pressed == index.row():
            button.state |= QStyle.StateFlag.State_Sunken
        else:
            button.state |= QStyle.StateFlag.State_Raised
        return button

    def paint(  # noqa: D102 - Qt override
        self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        button = self._button(option, index)
        if button is None:
            return
        style = option.widget.style() if option.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_PushButton, button, painter)

    def sizeHint(  # noqa: N802 - Qt override
        self, option: QStyleOptionViewItem, index: QModelIndex
    ) -> QSize:
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        width = option.fontMetrics.horizontalAdvance(text) + 2 * (PADDING + MARGIN)
        return QSize(width, option.fontMetrics.height() + 2 * MARGIN)

    def editorEvent(  # noqa: N802 - Qt override
        self,
        event: QEvent,
        model,
        option: QStyleOptionViewItem,
        index: QModelIndex,  # noqa: ANN001
    ) -> bool:
        if not isinstance(event, QMouseEvent) or not index.data(
            Qt.ItemDataRole.DisplayRole
        ):
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        if event.type() == QEvent.Type.MouseButtonPress:
            self._pressed = index.row()
            return True
        if event.type() == QEvent.Type.MouseButtonRelease:
            pressed, self._pressed = self._pressed, None
            if pressed == index.row() and option.rect.contains(
                event.position().toPoint()
            ):
                self.clicked.emit(index.row())
            return True
        # A double click on the button is two clicks, not an edit.
        return event.type() == QEvent.Type.MouseButtonDblClick
