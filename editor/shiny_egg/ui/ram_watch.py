"""The test window's RAM Watch: RAM watched by name or address, 8 or 16
bits, rows of bytes from a chosen address, and the SuperFX's registers, each
read with every picture shown. Read-only, through the core's side-effect-free
read; while the panel is hidden nothing is read, and the SuperFX only while
its tab is in front. ``docs/editor/test-debugging.md`` is the design."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDockWidget,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.play_request import Pumped, Read
from shiny_egg.ram_places import ROW_BYTES, ROWS, NotAPlace, Place, place, rows, value

#: The watch table's columns.
COLUMNS = ("Place", "Address", "Value")
#: Under the SuperFX's registers.
SUPERFX_NOTE = (
    "Where the SuperFX last stopped, read at the end of each frame or while paused."
)


class RamWatch(QDockWidget):
    """Watches, a viewer and the SuperFX; :attr:`reads_changed` says what
    to read with each picture, and :meth:`show_reads` takes what was read."""

    #: The ranges to read with each picture, the watches' then the
    #: viewer's, none while hidden; and whether to read the SuperFX.
    reads_changed = Signal(object, bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("RAM Watch", parent)
        self.setObjectName("ram-watch")
        fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        #: Each watch: what was typed, the place, and whether 16-bit.
        self._watches: list[tuple[str, Place, bool]] = []
        self._start: Place | None = None

        tabs = QTabWidget()
        watch = QWidget()
        column = QVBoxLayout(watch)
        line = QHBoxLayout()
        self.watch_entry = QLineEdit()
        self.watch_entry.setPlaceholderText("RAM define or address")
        self.watch_entry.returnPressed.connect(self.add_watch)
        self.width_choice = QComboBox()
        self.width_choice.setToolTip(
            "How much to read at the address: one byte or two."
        )
        self.width_choice.addItem("8-bit", False)
        self.width_choice.addItem("16-bit", True)
        add = QPushButton("&Add")
        add.clicked.connect(self.add_watch)
        for widget in (self.watch_entry, self.width_choice, add):
            line.addWidget(widget)
        column.addLayout(line)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setFont(fixed)
        column.addWidget(self.table)
        remove = QPushButton("&Remove")
        remove.clicked.connect(self.remove_watch)
        column.addWidget(remove, alignment=Qt.AlignmentFlag.AlignRight)
        tabs.addTab(watch, "&Watch")

        viewer = QWidget()
        column = QVBoxLayout(viewer)
        self.start_entry = QLineEdit()
        self.start_entry.setPlaceholderText("Start: RAM define or address")
        self.start_entry.returnPressed.connect(self.view)
        column.addWidget(self.start_entry)
        self.bytes = QLabel()
        self.bytes.setFont(fixed)
        self.bytes.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.bytes.setAlignment(Qt.AlignmentFlag.AlignTop)
        column.addWidget(self.bytes, 1)
        tabs.addTab(viewer, "&Viewer")

        self._superfx_tab = QWidget()
        column = QVBoxLayout(self._superfx_tab)
        #: :meth:`~shiny_egg.crash.SuperFX.heading` and
        #: :meth:`~shiny_egg.crash.SuperFX.lines`, as a crash report has them.
        self.superfx_heading = QLabel()
        self.superfx = QLabel()
        for label in (self.superfx_heading, self.superfx):
            label.setFont(fixed)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            column.addWidget(label)
        self.superfx.setAlignment(Qt.AlignmentFlag.AlignTop)
        column.setStretchFactor(self.superfx, 1)
        note = QLabel(SUPERFX_NOTE)
        note.setWordWrap(True)
        column.addWidget(note)
        tabs.addTab(self._superfx_tab, "&SuperFX")
        self.tabs = tabs

        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.addWidget(tabs)
        self.said = QLabel()
        self.said.setWordWrap(True)
        layout.addWidget(self.said)
        self.setWidget(holder)
        self.visibilityChanged.connect(lambda _: self._changed())
        tabs.currentChanged.connect(lambda _: self._changed())

    def add_watch(self) -> None:
        """Watch what the entry names, at the width chosen."""
        typed = self.watch_entry.text().strip()
        try:
            found = place(typed)
        except NotAPlace as wrong:
            self.said.setText(str(wrong))
            return
        self.said.clear()
        wide = self.width_choice.currentData()
        self._watches.append((typed, found, wide))
        row = self.table.rowCount()
        self.table.insertRow(row)
        address = f"${found.address >> 16:02X}:{found.address & 0xFFFF:04X}"
        for at, text in enumerate((typed, address, "")):
            self.table.setItem(row, at, QTableWidgetItem(text))
        self.watch_entry.clear()
        self._changed()

    def remove_watch(self) -> None:
        """Stop watching the selected rows."""
        for row in sorted({index.row() for index in self.table.selectedIndexes()})[
            ::-1
        ]:
            del self._watches[row]
            self.table.removeRow(row)
        self._changed()

    def view(self) -> None:
        """Show the bytes from where the start entry names."""
        try:
            self._start = place(self.start_entry.text())
        except NotAPlace as wrong:
            self.said.setText(str(wrong))
            return
        self.said.clear()
        self._changed()

    def reads(self) -> tuple[Read, ...]:
        """What to read with each picture: nothing while hidden."""
        if not self.isVisible():
            return ()
        watched = tuple(
            found.read(2 if wide else 1) for _, found, wide in self._watches
        )
        if self._start is None:
            return watched
        return (*watched, self._start.read(ROW_BYTES * ROWS))

    def reads_superfx(self) -> bool:
        """Whether to read the SuperFX: only while its tab is shown."""
        return self.isVisible() and self.tabs.currentWidget() is self._superfx_tab

    def show_reads(self, pumped: Pumped) -> None:
        """What the reads of :meth:`reads` found, in their order, and the
        SuperFX when read. A pump asked before the last change may answer
        the set before: reads that do not match are dropped."""
        superfx = pumped.superfx
        if superfx is not None:
            self.superfx_heading.setText(superfx.heading())
            self.superfx.setText("\n".join(superfx.lines()))
        read = pumped.reads
        expected = self.reads()
        if len(read) != len(expected):
            return
        for row, ((_, _, wide), got) in enumerate(
            zip(self._watches, read, strict=False)
        ):
            self.table.item(row, 2).setText(value(got, wide))
        if self._start is not None:
            self.bytes.setText("\n".join(rows(self._start, read[-1])))

    def _changed(self) -> None:
        self.reads_changed.emit(self.reads(), self.reads_superfx())
