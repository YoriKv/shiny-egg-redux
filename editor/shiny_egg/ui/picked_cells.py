"""A table cell edited by picking from a list: an item delegate whose editor
is a combo the window makes, the pick handed on rather than written to the
table's model, so the window makes the project edit and refills the table
from the files. The World Map's table and Strings' Message Slots use it."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QModelIndex, QObject, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

#: A cell's value, as a picker offers it.
VALUE_ROLE = Qt.ItemDataRole.UserRole + 1


class PickedCells(QStyledItemDelegate):
    """A cell picked from a list: the window makes the picker
    (``make``), and the pick is handed on as ``committed(row, column,
    value)``, never written to the table's model. Choosing the cell's own
    value, or leaving the picker with Escape, hands on nothing."""

    committed = Signal(int, int, object)

    def __init__(
        self, make: Callable[[int, int, QWidget], QComboBox | None], parent: QObject
    ) -> None:
        super().__init__(parent)
        self._make = make

    def createEditor(  # noqa: N802 - Qt override
        self, parent: QWidget, option: QStyleOptionViewItem, index: QModelIndex
    ) -> QWidget | None:
        editor = self._make(index.row(), index.column(), parent)
        if editor is not None:
            editor.activated.connect(lambda _row: self._chosen(editor))
        return editor

    def _chosen(self, editor: QComboBox) -> None:
        self.commitData.emit(editor)
        self.closeEditor.emit(editor)

    def setEditorData(self, editor: QWidget, index: QModelIndex) -> None:  # noqa: N802 - Qt override
        at = editor.findData(index.data(VALUE_ROLE))
        editor.setCurrentIndex(at)

    def setModelData(self, editor: QWidget, model, index: QModelIndex) -> None:  # noqa: N802, ANN001 - Qt override
        value = editor.currentData()
        if value is not None and value != index.data(VALUE_ROLE):
            self.committed.emit(index.row(), index.column(), value)
