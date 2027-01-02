"""The fields of Project > Yoshi: a form of numbers (:class:`ValuesForm`) and
the ground tables, a row per ground type (:class:`GroundTables`).

Each shows the numbers it is given beside the original game's, with a Reset
wherever they differ, and says what was typed for the window to make a step of
(:mod:`shiny_egg.ui.yoshi_window`). A ground type's column that holds one number
on every slope is one field, which sets them all; one that varies says so,
and is changed slope by slope under the row's Slopes arrow.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import yoshi_modes as model
from shiny_egg.ui.messages import (
    SectionHeader,
    disclosure,
    note,
    push_button,
    section,
)
from shiny_egg.ui.searchable_combo import StillSpinBox
from yi_tools.yoshi_modes import (
    GROUND_TYPES,
    SLOPES,
    TABLES,
    Tables,
    Unit,
    Value,
)

RESET = "Reset"
RESET_TIP = "Reset to the original game's: {number}"
RESET_ROW_TIP = "Reset this ground to the original game's numbers, on every slope."
#: A column that is not one number: its lowest and highest.
VARIES = "{low} to {high}, by slope"
VARIES_TIP = "This differs from slope to slope. Open Slopes to change it."
SLOPES_TEXT = "Slopes"
SLOPES_TIP = "Show this ground's numbers for each slope."
FROM_FLAT = "Use Flat for Every Slope"
FROM_FLAT_TIP = "Give every slope of this ground the numbers flat ground has."
#: What a number counts, after it in its field.
SUFFIXES = {
    Unit.FRAMES: " frames",
}


def _keep_place(button: QPushButton) -> QPushButton:
    """``button``, its room kept while it is hidden."""
    policy = button.sizePolicy()
    policy.setRetainSizeWhenHidden(True)
    button.setSizePolicy(policy)
    return button


class ValuesForm(QWidget):
    """A field for each of ``values``, under its group's heading, in the
    order of :data:`shiny_egg.yoshi_modes.TIPS`."""

    #: A number typed or reset: its place in ``values``, and it.
    typed = Signal(int, int)

    def __init__(self, values: Sequence[Value]) -> None:
        super().__init__()
        self._values = tuple(values)
        self._stock: tuple[int, ...] = ()
        #: Each value's widgets, by its id.
        self.boxes: dict[str, StillSpinBox] = {}
        self.meanings: dict[str, QLabel] = {}
        self.resets: dict[str, QPushButton] = {}
        column = QVBoxLayout(self)
        order = list(model.TIPS)
        forms: dict[str, QFormLayout] = {}
        for value in sorted(self._values, key=lambda one: order.index(one.id)):
            if value.group not in forms:
                forms[value.group] = section(column, value.group)
            forms[value.group].addRow(value.name, self._row(value))
        column.addStretch(1)

    def _row(self, value: Value) -> QHBoxLayout:
        at = self._values.index(value)
        box = StillSpinBox(value.high, model.TIPS[value.id], value.low)
        box.setSuffix(SUFFIXES.get(value.unit, ""))
        box.valueChanged.connect(lambda number: self.typed.emit(at, number))
        reset = _keep_place(
            push_button(RESET, lambda: self.typed.emit(at, self._stock[at]))
        )
        self.boxes[value.id] = box
        self.meanings[value.id] = note()
        self.resets[value.id] = reset
        row = QHBoxLayout()
        row.addWidget(box)
        row.addWidget(self.meanings[value.id], 1)
        row.addWidget(reset)
        return row

    def show_numbers(self, numbers: tuple[int, ...], stock: tuple[int, ...]) -> None:
        """Show ``numbers`` beside the original game's, ``stock``."""
        self._stock = stock
        for value, number, original in zip(self._values, numbers, stock, strict=True):
            self.boxes[value.id].show_value(number)
            self.meanings[value.id].setText(model.meaning(value, number))
            self.resets[value.id].setVisible(number != original)
            self.resets[value.id].setToolTip(RESET_TIP.format(number=original))


class GroundRow:
    """One ground type of one table: its fields, laid in ``grid`` at ``line``
    and, under it, its slopes', made when first opened."""

    def __init__(
        self,
        tables: GroundTables,
        table: int,
        ground: int,
        grid: QGridLayout,
        line: int,
    ) -> None:
        self._tables = tables
        self._table = table
        self._ground = ground
        held = TABLES[table]
        self.slopes = QWidget()
        self.toggle = disclosure(SLOPES_TEXT, SLOPES_TIP, self.slopes)
        self.toggle.toggled.connect(self._opened)
        self.reset = _keep_place(push_button(RESET, self._reset, RESET_ROW_TIP))
        grid.addWidget(QLabel(GROUND_TYPES[ground].capitalize()), line, 0)
        #: Each column's field over every slope, and what stands in its place
        #: while the column varies.
        self.boxes: list[StillSpinBox] = []
        self.varies: list[QLabel] = []
        for column in range(len(held.columns)):
            box = self._box(column, range(SLOPES))
            words = note()
            words.setWordWrap(False)
            words.setToolTip(VARIES_TIP)
            cell = QVBoxLayout()
            cell.addWidget(box)
            cell.addWidget(words)
            grid.addLayout(cell, line, column + 1)
            self.boxes.append(box)
            self.varies.append(words)
        end = len(held.columns) + 1
        grid.addWidget(self.toggle, line, end)
        grid.addWidget(self.reset, line, end + 1)
        grid.addWidget(self.slopes, line + 1, 1, 1, end + 1)
        #: Each slope's fields, by slope and column.
        self.slope_boxes: dict[tuple[int, int], StillSpinBox] = {}

    def _box(self, column: int, slopes: Sequence[int]) -> StillSpinBox:
        low, high = TABLES[self._table].limits[column]
        box = StillSpinBox(high, lowest=low)
        box.valueChanged.connect(
            lambda number: self._typed({(slope, column): number for slope in slopes})
        )
        return box

    def _typed(self, changed: dict[tuple[int, int], int]) -> None:
        self._tables.typed.emit(self._table, self._ground, changed)

    def _opened(self, shown: bool) -> None:
        if shown and not self.slope_boxes:
            self._lay_slopes()
            self._show_slopes()

    def _lay_slopes(self) -> None:
        grid = QGridLayout(self.slopes)
        columns = TABLES[self._table].columns
        for column, name in enumerate(columns):
            grid.addWidget(QLabel(name), 0, column + 1)
        for line, slope in enumerate((*model.REACHED, *model.UNREACHED), 1):
            grid.addWidget(QLabel(model.slope_name(slope)), line, 0)
            for column in range(len(columns)):
                box = self._box(column, (slope,))
                self.slope_boxes[slope, column] = box
                grid.addWidget(box, line, column + 1)
        self.from_flat = push_button(FROM_FLAT, self._level, FROM_FLAT_TIP)
        grid.addWidget(self.from_flat, SLOPES + 1, 1, 1, len(columns))
        grid.setColumnStretch(len(columns) + 1, 1)

    def show(self, tables: Tables, stock: Tables) -> None:
        """Show ``tables``' numbers beside the original game's, ``stock``."""
        self._held, self._stock = tables, stock
        held, numbers = TABLES[self._table], tables[self._table]
        for column, (box, words) in enumerate(
            zip(self.boxes, self.varies, strict=True)
        ):
            found = model.cells(held, numbers, self._ground, column)
            one = model.uniform(held, numbers, self._ground, column)
            if one:
                box.show_value(found[0])
                box.setToolTip(model.pixels(found[0]))
            words.setText(VARIES.format(low=min(found), high=max(found)))
            box.setVisible(one)
            words.setVisible(not one)
        self.reset.setVisible(self._row(tables) != self._row(stock))
        self._show_slopes()

    def _row(self, tables: Tables) -> dict[tuple[int, int], int]:
        return model.ground_row(tables, self._table, self._ground)

    def _show_slopes(self) -> None:
        row = self._row(self._held)
        for cell, box in self.slope_boxes.items():
            box.show_value(row[cell])
            box.setToolTip(model.pixels(row[cell]))

    def _reset(self) -> None:
        self._typed(self._row(self._stock))

    def _level(self) -> None:
        row = self._row(self._held)
        self._typed({(slope, column): row[model.FLAT, column] for slope, column in row})


class GroundTables(QWidget):
    """Every ground table, each a headed grid."""

    #: Numbers typed or reset: the table, the ground type, and the numbers by
    #: slope and column.
    typed = Signal(int, int, object)

    def __init__(self) -> None:
        super().__init__()
        #: Each ground type's row, by table and ground type.
        self.rows: dict[tuple[int, int], GroundRow] = {}
        column = QVBoxLayout(self)
        for table, held in enumerate(TABLES):
            column.addWidget(SectionHeader(held.name))
            column.addWidget(note(model.TABLE_TIPS[held.id]))
            grid = QGridLayout()
            for at, name in enumerate(held.columns):
                grid.addWidget(QLabel(name), 0, at + 1)
            for ground in range(held.types):
                self.rows[table, ground] = GroundRow(
                    self, table, ground, grid, 1 + 2 * ground
                )
            grid.setColumnStretch(len(held.columns) + 3, 1)
            grid.setAlignment(Qt.AlignmentFlag.AlignTop)
            column.addLayout(grid)
        column.addStretch(1)

    def show_tables(self, tables: Tables, stock: Tables) -> None:
        """Show ``tables`` beside the original game's, ``stock``."""
        for row in self.rows.values():
            row.show(tables, stock)
