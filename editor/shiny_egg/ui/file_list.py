"""What the tables of a row an item share: the Graphics and Tilemaps windows'
lists of files, the World Map's levels and the Title Screen's objects and
points. The table, its read-only cells, how wide and how tall it opens, and
its one selected row.

The table elides on the right and never wraps; one column, the purpose,
takes the stretch, some are narrowed to a sample and elide (the whole text is
the tooltip), and the rest fit their contents. Qt fits a column again when a
cell changes and not when a row is added, so :func:`file_table` asks for it
once a burst of added rows has settled.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView

#: What a cell takes past its text: Qt's margins either side.
CELL_PADDING = 16
#: The Graphics list's lines while it reads and when it cannot, which Level >
#: Level Graphics says too.
GRAPHICS_READING = "Reading the graphics files..."
GRAPHICS_UNREAD = "The graphics files could not be read: {reason}"
#: The palette pickers' widths, by a typical entry, the popup widening to its
#: longest: Graphics' a level row the current level draws the file with,
#: Tilemaps' its Automatic.
ROW_SAMPLE = "Row $F, background · 128 tiles here"
PALETTE_SAMPLE = "Automatic (BG3 Palette $13)"


def file_table(
    model: QStandardItemModel,
    stretch: int,
    narrowed: Mapping[int, str],
    selection: QAbstractItemView.SelectionMode,
) -> QTableView:
    """A table over ``model``, a row a file: column ``stretch`` takes the
    width left, each of ``narrowed`` opens as wide as its sample and elides,
    the rest fit their contents."""
    table = QTableView()
    table.setModel(model)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(selection)
    table.setTextElideMode(Qt.TextElideMode.ElideRight)
    table.setWordWrap(False)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(table.fontMetrics().height() + 6)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    for column, sample in narrowed.items():
        header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
        table.setColumnWidth(column, text_width(table, sample))
    fit = QTimer(table)
    fit.setSingleShot(True)
    fit.setInterval(0)
    fit.timeout.connect(header.resizeSections)
    model.rowsInserted.connect(fit.start)
    return table


def show_rows(table: QTableView, rows: int) -> None:
    """Make ``table`` at least tall enough for its header and ``rows`` rows."""
    table.setMinimumHeight(
        table.horizontalHeader().sizeHint().height()
        + rows * table.verticalHeader().defaultSectionSize()
        + 2 * table.frameWidth()
    )


def show_selected(table: QTableView, row: int | None) -> None:
    """Select ``row`` and scroll to it, or select nothing."""
    if row is None:
        table.clearSelection()
        return
    table.selectRow(row)
    table.scrollTo(table.model().index(row, 0))


def selected_row(table: QTableView) -> int | None:
    """The selected row of a single-selection ``table``, or ``None``."""
    rows = table.selectionModel().selectedRows()
    return rows[0].row() if rows else None


def text_width(table: QTableView, text: str) -> int:
    """How wide a cell of ``text`` is drawn."""
    return table.fontMetrics().horizontalAdvance(text) + CELL_PADDING


def list_width(table: QTableView, samples: Sequence[str]) -> int:
    """How wide the list opens: a sample a column, the scroll bar and the
    frame."""
    return (
        sum(text_width(table, text) for text in samples)
        + table.verticalScrollBar().sizeHint().width()
        + 2 * table.frameWidth()
        + 8
    )


def cells(texts: Sequence[str], right: Collection[int] = ()) -> list[QStandardItem]:
    """A row of read-only cells, each its text as its tooltip; the columns
    ``right`` aligned right."""
    found = []
    for column, text in enumerate(texts):
        cell = QStandardItem(text)
        cell.setEditable(False)
        cell.setToolTip(text)
        if column in right:
            cell.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
        found.append(cell)
    return found
