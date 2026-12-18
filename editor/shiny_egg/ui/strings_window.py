"""Project > Strings: the messages, which message each slot shows, the
level names, the intro story, the ending, the credits, the file select's
text, the boot screens and the score rows, edited as text and drawn with the
game's font.

Three tabs over ``YI/SuperFX/Banks/Bank51.asm`` (:mod:`shiny_egg.strings`):
**Messages**, **Message Slots**, the 300 ids, who shows each and the body
each shows, picked in its cell, and **Level Names**, the stages by world and
the selected name's lines. Then **Intro Story**, **Ending Text** and
**Credits**, a document each, and **File Select**, **Boot Screens** and
**Score Rows**, each its bank file. Messages and the last six are body tabs
(``ui/strings_tab.py``) over a kind of text
(:mod:`shiny_egg.strings_kinds`). Under the tabs, the budget of the current
tab and the first problem of what is being typed. Under them, the character
table the markup is spelled with, and Load Table..., Export Table... and Use
Stock Table to change it (:mod:`shiny_egg.strings_table`).

A typed edit is kept when its field is left (focus out, or Return in a line
field), as one step of the workspace's history; one with a problem is not.
A key works the field out against the document as read, and the budget by
arithmetic; the document is made only as the edit is kept. Each tab's
editing side scrolls, so the window shrinks to a small minimum.
The window follows the workspace, reading the document again whenever it
reads otherwise. ``docs/editor/strings.md`` is the design.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, strings, strings_budget, strings_table
from shiny_egg.build import UnpricedUntilBuilt
from shiny_egg.level_budget import LevelData, read_level_data
from shiny_egg.project_history import TypingMarker
from shiny_egg.strings import DOCUMENT, SOURCES, Name, Text
from shiny_egg.strings_budget import Rooms, TextBudget
from shiny_egg.strings_font import Font, MarkupError
from shiny_egg.strings_kinds import (
    BOOT_SCREENS,
    CREDITS,
    ENDING,
    FILE_SELECT,
    INTRO,
    MESSAGES,
    SCORE_ROWS,
    Edit,
    Kind,
)
from shiny_egg.strings_slots import slot_owner
from shiny_egg.strings_table import TableError, read_font
from shiny_egg.text_search import holds_words
from shiny_egg.ui.button_cells import ButtonCells
from shiny_egg.ui.messages import (
    button_row,
    failure_text,
    filter_line,
    heading,
    note,
    push_button,
    warn,
)
from shiny_egg.ui.picked_cells import VALUE_ROLE, PickedCells
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.searchable_combo import SearchableComboBox, StillSpinBox
from shiny_egg.ui.settings import load_folder_setting, save_folder_setting
from shiny_egg.ui.strings_tab import LIST_WIDTH, TYPING, TextTab, pixmap, scrolled
from shiny_egg.ui.theme import follow_theme, paint_error
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace
from yi_tools import asm_text
from yi_tools.asm_text import NameLine, TextError
from yi_tools.features import EXPANDABLE_STRINGS
from yi_tools.level_layout import LayoutError

TITLE = "Strings"
NONE = "(none)"
NULL_SLOT = "(not a message: holds other data)"
#: The slots table's columns; the message is picked in its cell.
SLOT_COLUMNS = ("Id", "Shown by", "Message", "First line", "")
MESSAGE_COLUMN = SLOT_COLUMNS.index("Message")
FIRST_LINE_COLUMN = SLOT_COLUMNS.index("First line")
#: The last column: a button to edit the slot's message in Messages.
EDIT_COLUMN = len(SLOT_COLUMNS) - 1
EDIT = "Edit"
#: The Level Names tab's fields, as a marker names them.
NAMES = "Level Names"
#: The widest a text column is made, so the Edit column stays in view in a
#: small window; a cell cut short has its whole text as its tip.
TEXT_COLUMN_WIDTH = 200
#: A message cell's value for the empty message: a ``$0000`` slot's is
#: ``None``, so choosing ``(none)`` there writes the empty message.
EMPTY = ""
#: How wide the message picker is.
PICKER_SAMPLE = "Tutorial throwing eggs tap"
#: Where the folder of the last table loaded or exported is remembered.
TABLE_FOLDER_KEY = "strings/table-folder"
TABLE_FILTER = "Character tables (*.tbl);;All files (*)"
#: The name an exported table is offered under.
EXPORT_NAME = "strings-table.tbl"
STOCK_TABLE = "Character table: the stock one"


def _entries(count: int) -> str:
    return f"{count} {'entry' if count == 1 else 'entries'}"


class NameLineRow(QWidget):
    """One line of a level name: its text, its row and its column."""

    def __init__(self, first: bool) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.text = QLineEdit()
        self.row = StillSpinBox(0xFF)
        self.row.setPrefix("Row ")
        self.row.setEnabled(not first)
        self.column = StillSpinBox(0xFF)
        self.column.setPrefix("Column ")
        row.addWidget(self.text, 1)
        row.addWidget(self.row)
        row.addWidget(self.column)


class StringsWindow(ProjectWindow):
    """The project's text. Kept by the window and given the workspace by
    :meth:`show_workspace`."""

    TITLE = TITLE

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._document: bytes | None = None
        self._sources: tuple[bytes, ...] | None = None
        self.font_: Font | None = None
        self.text: Text | None = None
        #: The level data as read from disk, read again whenever the
        #: workspace says the disk changed; why it could not be, if not.
        self._levels: LevelData | None = None
        self._unread = ""
        #: The room each kind of text has, worked out at each refresh.
        self._rooms = Rooms(False, 0)
        #: Each body tab's sources as last read.
        self._read: dict[TextTab, tuple[bytes, ...]] = {}
        #: The slot of the name in the fields, and whether the fields are
        #: being filled, not typed in.
        self._name: Name | None = None
        self._filling = False
        #: Each field left with refused text, by the field's name (a body
        #: tab's kind, or :data:`NAMES`): its marker step in the project's
        #: history. At most one a field.
        self._markers: dict[str, TypingMarker] = {}
        #: The current tab, so leaving it can drop its refused text.
        self._current_tab = 0
        #: What was last done with a character table, said beside the one in
        #: use until the table changes otherwise; the table as last read.
        self._table_said = ""
        self._table: bytes | None = None

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.messages = self._body_tab(MESSAGES)
        self.slots_tab = self._slots_tab()
        self.tabs.addTab(self.slots_tab, "Message Slots")
        self._names_page = self._names_tab()
        self.tabs.addTab(self._names_page, NAMES)
        self.intro = self._body_tab(INTRO)
        self.ending = self._body_tab(ENDING)
        self.credits = self._body_tab(CREDITS)
        self.file_select = self._body_tab(FILE_SELECT)
        self.boot_screens = self._body_tab(BOOT_SCREENS)
        self.score_rows = self._body_tab(SCORE_ROWS)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.budget_line = QLabel()
        self.problem_line = note()
        self.problem_line.setForegroundRole(QPalette.ColorRole.WindowText)
        self.budget_line.setWordWrap(True)
        #: Whether the budget line shows the text over its room, or a room
        #: that could not be worked out: drawn in the error's ink.
        self._budget_over = False
        follow_theme(self, self._paint_inks)
        self._paint_inks()
        layout.addWidget(self.budget_line)
        layout.addWidget(self.problem_line)
        self.table_line = note()
        layout.addWidget(self.table_line)
        self.load_table_button = push_button(
            "&Load Table...",
            self.load_table,
            "Use a character table file (.tbl) in place of the stock one",
        )
        self.export_table_button = push_button(
            "E&xport Table...",
            self.export_table,
            "Save the character table in use as a .tbl file",
        )
        self.stock_table_button = push_button(
            "Use &Stock Table",
            self.use_stock_table,
            "Go back to the stock character table",
        )
        layout.addLayout(
            button_row(
                self,
                [
                    self.load_table_button,
                    self.export_table_button,
                    self.stock_table_button,
                ],
            )
        )
        self.resize(900, 700)

    # -- the tabs ---------------------------------------------------------------

    def _body_tab(self, kind: Kind) -> TextTab:
        """A tab of ``kind``'s bodies, whose budget the window works out."""
        tab = TextTab(kind, lambda edit: self._budget(tab, edit).problems)
        tab.typed.connect(lambda edit: self._typed(tab, edit))
        tab.kept.connect(lambda text, label: self._keep(tab, text, label))
        tab.refused.connect(lambda label: self._mark(tab.kind.name, label))
        tab.shown.connect(lambda: self._unmark(tab.kind.name))
        self.tabs.addTab(tab, kind.name)
        return tab

    def _body_tabs(self) -> tuple[TextTab, ...]:
        return (
            self.messages,
            self.intro,
            self.ending,
            self.credits,
            self.file_select,
            self.boot_screens,
            self.score_rows,
        )

    def _typed(self, tab: TextTab, edit: Edit) -> None:
        self._show_problems(list(edit.problems))
        if edit.model is not None:
            self._show_budget(tab, edit)
        if tab.as_read:
            self._unmark(tab.kind.name)

    def _keep(self, tab: TextTab, text: str, label: str) -> None:
        # The real step, if any, takes the marker's place.
        self._unmark(tab.kind.name)
        strings.apply(self._workspace, text, label, tab.kind.document)
        self.refresh()

    def select_message(self, label: str) -> None:
        """Select the message ``label`` names."""
        self.messages.select(self.text.message(label).label)

    def _slots_tab(self) -> QWidget:
        tab = QWidget()
        column = QVBoxLayout(tab)
        self.slot_table = QTableWidget(0, len(SLOT_COLUMNS))
        self.slot_table.setHorizontalHeaderLabels(list(SLOT_COLUMNS))
        self.slot_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.slot_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.slot_table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        rows = self.slot_table.verticalHeader()
        rows.setVisible(False)
        rows.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        rows.setDefaultSectionSize(self.slot_table.fontMetrics().height() + 8)
        self.slot_table.horizontalHeader().setSectionResizeMode(
            FIRST_LINE_COLUMN, QHeaderView.ResizeMode.Stretch
        )
        self.slot_table.horizontalHeaderItem(EDIT_COLUMN).setToolTip(
            "Edit the slot's message in Messages"
        )
        # Drawn, not a widget a row: 300 widgets would double the fill.
        self.slot_buttons = ButtonCells(self)
        self.slot_buttons.clicked.connect(self.edit_slot_message)
        self.slot_table.setItemDelegateForColumn(EDIT_COLUMN, self.slot_buttons)
        self.slot_table.horizontalHeaderItem(MESSAGE_COLUMN).setToolTip(
            "Double-click to choose the message the slot shows"
        )
        self.slot_cells = PickedCells(self._slot_picker, self)
        self.slot_cells.committed.connect(
            lambda row, _column, value: self._keep_slot(row, value or None)
        )
        self.slot_table.setItemDelegate(self.slot_cells)
        column.addWidget(self.slot_table, 1)
        return tab

    def _names_tab(self) -> QWidget:
        split = QSplitter()
        left = QWidget()
        column = QVBoxLayout(left)
        self.name_search = filter_line("Search")
        self.name_search.textChanged.connect(self._filter_names)
        self.name_tree = QTreeWidget()
        self.name_tree.setHeaderHidden(True)
        self.name_tree.currentItemChanged.connect(self._name_selected)
        column.addWidget(self.name_search)
        column.addWidget(self.name_tree, 1)
        split.addWidget(left)

        left.setMinimumWidth(LIST_WIDTH)
        right = QWidget()
        column = QVBoxLayout(right)
        self.name_title = heading("")
        self.name_title.setWordWrap(True)
        self._name_rows_box = QVBoxLayout()
        self.name_rows: list[NameLineRow] = []
        buttons = QHBoxLayout()
        self.add_line = QPushButton("Add Line")
        self.add_line.clicked.connect(self._add_name_line)
        self.remove_line = QPushButton("Remove Line")
        self.remove_line.clicked.connect(self._remove_name_line)
        for button in (self.add_line, self.remove_line):
            button.setAutoDefault(False)
            buttons.addWidget(button)
        buttons.addStretch(1)
        self.name_size = QLabel()
        self.name_preview = QLabel()
        self.name_preview.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        column.addWidget(self.name_title)
        column.addLayout(self._name_rows_box)
        column.addLayout(buttons)
        column.addWidget(self.name_size)
        column.addWidget(self.name_preview)
        column.addStretch(1)
        split.addWidget(scrolled(right))
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        return split

    # -- following the workspace ------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self._document = self._sources = self._table = None
        self._table_said = ""

    def _subscribe(self, workspace: Workspace) -> None:
        """The disk and the undo history too."""
        self._following.follow(
            workspace,
            changed=self.stale,
            inputs_changed=self._inputs_changed,
            history_changed=self._history_changed,
        )

    def _shown(self) -> None:
        self._read_levels()

    def _read_levels(self) -> None:
        """Read the level data from disk: at each show, and whenever the
        workspace says the disk changed (a save, the features), so the room
        is never worked out from a stale reading."""
        try:
            self._levels = read_level_data(self._workspace.project)
            self._unread = ""
        except (LayoutError, OSError, UnpricedUntilBuilt) as error:
            self._levels = None
            self._unread = failure_text(
                error, (LayoutError, OSError, UnpricedUntilBuilt)
            )

    def _inputs_changed(self) -> None:
        self._read_levels()
        self._following.later()

    def _built(self) -> None:
        """Level data that waited on the build is read again."""
        if self._levels is None:
            self._inputs_changed()

    def _leaving(self) -> None:
        """Every marker step goes, while the workspace is still known."""
        for field in list(self._markers):
            self._unmark(field)

    # -- refused text: a marker step a field -------------------------------------

    def _mark(self, field: str, label: str) -> None:
        """``field`` was left with refused text: one marker step for it in
        the project's history, newest, unless it has one."""
        if field in self._markers:
            return
        marker = TypingMarker(field)
        self._markers[field] = marker
        self._workspace.history.record(marker, label)

    def _unmark(self, field: str) -> None:
        """``field``'s refused text is gone: its marker goes with no trace."""
        marker = self._markers.pop(field, None)
        if marker is None:
            return
        history = self._workspace.history
        if history.holds(marker):
            history.remove(marker)

    def _history_changed(self) -> None:
        """A marker the history no longer holds was undone: its field is put
        back to what the document holds."""
        history = self._workspace.history
        for field, marker in list(self._markers.items()):
            if not history.holds(marker):
                del self._markers[field]
                self._revert(field)

    def _revert(self, field: str) -> None:
        if field == NAMES:
            self._show_name(self._name.slot)
            return
        next(tab for tab in self._body_tabs() if tab.kind.name == field).revert()

    def _tab_changed(self, index: int) -> None:
        """Leaving a tab drops the refused text it holds."""
        left = self.tabs.widget(self._current_tab)
        self._current_tab = index
        if isinstance(left, TextTab):
            field = left.kind.name
        elif left is self._names_page:
            field = NAMES
        else:
            field = None
        if field in self._markers:
            self._unmark(field)
            self._revert(field)
        self._show_budget()

    def _reread(self) -> None:
        """Read the document again where it changed, and show it."""
        read = self._workspace.read_file
        sources = tuple(read(path) for path in SOURCES)
        if sources != self._sources:
            self.font_ = read_font(read)
            self._sources = sources
            for tab in self._body_tabs():
                tab.set_font(self.font_)
            self._document = None
            self._read.clear()
            table = read(strings_table.TABLE)
            if table != self._table:
                self._table = table
                self._table_said = ""
            self._show_table()
        document = read(DOCUMENT)
        changed = document != self._document
        if changed:
            self._document = document
            self.text = strings.read_text(document.decode("utf-8"), self.font_.table)
        # The rooms are the banks' and the level data's: worked out as either
        # may have changed, and not per key.
        if self._levels is None:
            on = EXPANDABLE_STRINGS.id in self._workspace.project.feature_state
            self._rooms = Rooms(on, 0, self._unread, credits_problem=self._unread)
        else:
            changes = self._workspace.view().changes
            self._rooms = strings_budget.rooms(self._levels, changes)
        if changed:
            self._fill_slots()
            self._fill_names()
        for tab in self._body_tabs():
            data = tuple(read(path) for path in tab.kind.sources)
            if data != self._read.get(tab):
                self._read[tab] = data
                tab.fill(
                    {
                        path: one.decode("utf-8")
                        for path, one in zip(tab.kind.sources, data, strict=True)
                    }
                )
        self._show_budget()

    def _budget(
        self, tab: TextTab | None, edit: Edit | None = None, block: int | None = None
    ) -> TextBudget:
        """The budget of ``tab``'s kind, of ``edit`` when one is typed; with
        no tab, bank ``$51``'s, its text block ``block`` bytes when a name is
        typed. Without Expandable strings each home has its size; with it the
        intro story, the ending and the file select's and the boot screens'
        homes share bank ``$51``'s room, and the credits have their home and
        what bank ``$00``'s run leaves. A kind in its bank's rooms has the
        room of the selected body (:meth:`Rooms.room_budget`)."""
        rooms = self._rooms
        kind = None if tab is None else tab.kind
        if kind is None or kind is MESSAGES:
            if edit is not None:
                block = edit.used
            return rooms.shared_budget(
                rooms.shared_used(self.text.size if block is None else block)
            )
        reading = tab.reading
        if reading.rooms:
            room = reading.room_of(tab.key)
            used = reading.room_used(tab.key) if edit is None else edit.used
            return rooms.room_budget(
                self.text.size, room.name, room.what, room.size, used
            )
        used = reading.used if edit is None else edit.used
        if not rooms.expandable:
            return rooms.home_budget(used, reading.home, kind.what)
        if kind is CREDITS:
            sizes = (
                list(reading.sizes.values())
                if edit is None
                else reading.sizes_with(tab.key, edit.size)
            )
            return rooms.credits_budget(sizes, reading.home, kind.what)
        return rooms.shared_budget(
            rooms.shared_used(self.text.size, {kind.home.name: used})
        )

    def _tab_budget(self, edit: Edit | None, block: int | None) -> TextBudget:
        """The budget of the current tab, of ``edit`` or the text block's
        ``block`` bytes when one is typed."""
        tab = self.tabs.currentWidget()
        return self._budget(tab if isinstance(tab, TextTab) else None, edit, block)

    # -- message slots -------------------------------------------------------

    def _fill_slots(self) -> None:
        codec = self.font_.codec
        current = self.slot_table.currentRow()
        self.slot_table.setRowCount(len(self.text.slots))
        for slot in range(len(self.text.slots)):
            shown = self.text.shows(slot)
            cells = (
                f"${slot:03X}",
                slot_owner(slot),
                shown.title if shown else self._no_body(slot),
                strings.first_line(shown.items, codec) if shown else "",
                EDIT if shown else "",
            )
            for column, value in enumerate(cells):
                item = QTableWidgetItem(value)
                if column == EDIT_COLUMN:
                    item.setToolTip(f"Edit {shown.title} in Messages" if shown else "")
                else:
                    item.setToolTip(value)
                if column == MESSAGE_COLUMN:
                    item.setData(VALUE_ROLE, self._slot_value(slot))
                self.slot_table.setItem(slot, column, item)
        self.slot_table.resizeColumnsToContents()
        for column in (SLOT_COLUMNS.index("Shown by"), MESSAGE_COLUMN):
            if self.slot_table.columnWidth(column) > TEXT_COLUMN_WIDTH:
                self.slot_table.setColumnWidth(column, TEXT_COLUMN_WIDTH)
        self.slot_table.setCurrentCell(max(current, 0), 0)

    def _slot_value(self, slot: int) -> str | None:
        """The message cell's value: the body's label, :data:`EMPTY` for the
        empty message, ``None`` for a ``$0000`` slot, which is none of the
        choices."""
        if self.text.slots[slot] is None:
            return None
        shown = self.text.shows(slot)
        return shown.label if shown else EMPTY

    def _slot_picker(self, _row: int, column: int, parent: QWidget) -> QComboBox | None:
        """The message cell's picker: ``(none)`` and every body by title,
        searched as typed."""
        if column != MESSAGE_COLUMN:
            return None
        box = SearchableComboBox(PICKER_SAMPLE, parent)
        box.addItem(NONE, EMPTY)
        for message in self.text.messages:
            box.addItem(message.title, message.label)
        return box

    def _no_body(self, slot: int) -> str:
        """What a slot showing no body says: the empty message, or a
        ``$0000`` pointer, which is not one."""
        return NONE if self.text.slots[slot] is not None else NULL_SLOT

    def edit_slot(self, slot: int) -> None:
        """Open the picker in ``slot``'s message cell."""
        index = self.slot_table.model().index(slot, MESSAGE_COLUMN)
        self.slot_table.setCurrentIndex(index)
        self.slot_table.edit(index)

    def edit_slot_message(self, slot: int) -> None:
        """Show the message ``slot`` shows in Messages, the field focused.
        Records nothing."""
        self.tabs.setCurrentWidget(self.messages)
        self.messages.show_body(self.text.shows(slot).label)

    def show_slot(self, slot: int) -> None:
        """Show ``slot``'s row in Message Slots. Records nothing."""
        self.tabs.setCurrentWidget(self.slots_tab)
        self.slot_table.setCurrentCell(slot, 0)
        self.slot_table.scrollToItem(
            self.slot_table.item(slot, 0), QTableWidget.ScrollHint.PositionAtCenter
        )

    def _keep_slot(self, slot: int, label: str | None) -> None:
        """Have ``slot`` show the body ``label``, the empty message for
        ``None``: one step. A pointer's row is rewritten in place, so the
        text block keeps its size."""
        text = strings.with_slot(self._document.decode("utf-8"), slot, label)
        what = self.text.message(label).title if label else NONE
        strings.apply(self._workspace, text, f"Show {what} in message slot ${slot:03X}")
        self.refresh()

    # -- level names ---------------------------------------------------------

    def _name_text(self, name: Name) -> str:
        return " / ".join(
            self.font_.codec.plain(line.glyphs, "?").strip() for line in name.lines
        )

    def _fill_names(self) -> None:
        keep = self._name.slot if self._name else None
        self.name_tree.blockSignals(True)
        self.name_tree.clear()
        worlds: dict[int, QTreeWidgetItem] = {}
        chosen: QTreeWidgetItem | None = None
        for name in self.text.names:
            if name.world not in worlds:
                worlds[name.world] = QTreeWidgetItem([f"World {name.world}"])
                self.name_tree.addTopLevelItem(worlds[name.world])
            item = QTreeWidgetItem([f"{name.place}  {self._name_text(name)}"])
            item.setData(0, Qt.ItemDataRole.UserRole, name.slot)
            worlds[name.world].addChild(item)
            if chosen is None or name.slot == keep:
                chosen = item
        self.name_tree.expandAll()
        self.name_tree.blockSignals(False)
        self._filter_names()
        self.name_tree.setCurrentItem(chosen)
        self._show_name(chosen.data(0, Qt.ItemDataRole.UserRole))

    def _filter_names(self) -> None:
        query = self.name_search.text()
        for world in range(self.name_tree.topLevelItemCount()):
            parent = self.name_tree.topLevelItem(world)
            for row in range(parent.childCount()):
                item = parent.child(row)
                item.setHidden(not holds_words(item.text(0), query))

    def select_name(self, slot: int) -> None:
        for world in range(self.name_tree.topLevelItemCount()):
            parent = self.name_tree.topLevelItem(world)
            for row in range(parent.childCount()):
                if parent.child(row).data(0, Qt.ItemDataRole.UserRole) == slot:
                    self.name_tree.setCurrentItem(parent.child(row))
                    return
        raise KeyError(slot)

    def _name_selected(self, current: QTreeWidgetItem | None, _previous) -> None:
        if current is None:
            return
        slot = current.data(0, Qt.ItemDataRole.UserRole)
        if slot is not None:
            self._show_name(slot)

    def _show_name(self, slot: int) -> None:
        self._unmark(NAMES)
        name = next(one for one in self.text.names if one.slot == slot)
        self._name = name
        shared = (
            f", the same text as {', '.join(map(strings.slot_label, name.shared))}"
            if name.shared
            else ""
        )
        self.name_title.setText(f"{name.place} ({name.label}){shared}")
        self._set_name_rows(name.lines)

    def _set_name_rows(self, lines: tuple[NameLine, ...]) -> None:
        self._filling = True
        while len(self.name_rows) > len(lines):
            self.name_rows.pop().deleteLater()
        while len(self.name_rows) < len(lines):
            row = NameLineRow(first=not self.name_rows)
            row.text.textChanged.connect(self._name_typed)
            row.row.valueChanged.connect(self._name_typed)
            row.column.valueChanged.connect(self._name_typed)
            for edited in (row.text, row.row, row.column):
                edited.editingFinished.connect(self._keep_name)
            self._name_rows_box.addWidget(row)
            self.name_rows.append(row)
        for row, line in zip(self.name_rows, lines, strict=True):
            row.text.setText(self.font_.codec.spell(line.glyphs))
            row.row.setValue(line.row or 0)
            row.column.setValue(line.column)
        self.remove_line.setEnabled(len(lines) > 1)
        self._filling = False
        self._name_typed()

    def _name_lines(self) -> tuple[NameLine, ...]:
        """The lines the fields hold; :class:`MarkupError` for a character
        the font has not."""
        lines = []
        for index, row in enumerate(self.name_rows):
            glyphs = strings.name_glyphs(row.text.text(), self.font_.codec, index + 1)
            row_value = None if index == 0 else row.row.value()
            lines.append(NameLine(row_value, row.column.value(), glyphs))
        return tuple(lines)

    def _name_edit(self) -> tuple[tuple[NameLine, ...] | None, list[str], int | None]:
        """The lines the fields spell, their problems and the text block's
        bytes with them, worked out without making the document: the block
        as read, less the name's bytes as read, and the lines'."""
        try:
            lines = self._name_lines()
            size = len(asm_text.level_name_bytes(lines))
            problems = strings.name_problems(lines, self.font_)
        except (MarkupError, TextError) as error:
            return None, [str(error)], None
        self.name_preview.setPixmap(pixmap(strings.name_picture(lines, self.font_)))
        self.name_size.setText(f"{size} bytes")
        stock = len(asm_text.level_name_bytes(self._name.lines))
        used = self.text.size - stock + size
        return lines, problems + self._budget(None, block=used).problems, used

    def _name_typed(self) -> None:
        if self._filling:
            return
        _lines, problems, used = self._name_edit()
        self._show_problems(problems)
        if used is not None:
            self._show_budget(block=used)
        if self._name_as_read():
            self._unmark(NAMES)

    def _name_as_read(self) -> bool:
        """Whether the fields hold the name as the document has it."""
        if self._name_as_shown():
            return True
        try:
            return self._name_lines() == self._name.lines
        except MarkupError:
            return False

    def _name_as_shown(self) -> bool:
        """Whether the fields hold what they were filled with: what a
        character table need not read back to the name's bytes."""
        lines = self._name.lines
        return len(self.name_rows) == len(lines) and all(
            row.text.text() == self.font_.codec.spell(line.glyphs)
            and (index == 0 or row.row.value() == line.row)
            and row.column.value() == line.column
            for index, (row, line) in enumerate(zip(self.name_rows, lines, strict=True))
        )

    def _keep_name(self) -> None:
        if self._filling or self._name_as_shown():
            return
        lines, problems, _used = self._name_edit()
        if lines is None or problems:
            if not self._name_as_read():
                self._mark(NAMES, f"{TYPING} level name {self._name.place}")
            return
        self._unmark(NAMES)
        text = strings.with_name(
            self._document.decode("utf-8"), self._name.label, lines, self.font_
        )
        strings.apply(self._workspace, text, f"Edit level name {self._name.place}")
        self.refresh()

    def _add_name_line(self) -> None:
        lines = self._name_lines_or_shown()
        last = lines[-1]
        self._set_name_rows(
            (*lines, NameLine((last.row or 0) + 0x10, last.column, b""))
        )

    def _remove_name_line(self) -> None:
        lines = self._name_lines_or_shown()
        self._set_name_rows(lines[:-1])
        self._keep_name()

    def _name_lines_or_shown(self) -> tuple[NameLine, ...]:
        try:
            return self._name_lines()
        except MarkupError:
            return self._name.lines

    # -- the character table -------------------------------------------------

    def _show_table(self) -> None:
        """Say which character table is in use, and what was last done
        with one."""
        if strings_table.custom(self._workspace):
            used = (
                f"Character table: the project's own, "
                f"{_entries(len(self.font_.codec.entries))}"
            )
        else:
            used = STOCK_TABLE
        self.table_line.setText(
            f"{used}. {self._table_said}" if self._table_said else used
        )
        self.stock_table_button.setEnabled(strings_table.custom(self._workspace))

    def load_table(self) -> None:
        """Spell the text with a table file the person picks: one step. A
        file that cannot be the table changes nothing and says why."""
        chosen = self._choose_open(
            f"{APP_NAME} - Load Character Table", load_folder_setting(TABLE_FOLDER_KEY)
        )
        if chosen is None:
            return
        save_folder_setting(TABLE_FOLDER_KEY, chosen)
        try:
            data = chosen.read_bytes()
            loaded = strings_table.read_table(data, chosen.name)
        except (OSError, TableError) as error:
            self._warn(
                f"{chosen.name} was not loaded.",
                failure_text(error, (OSError, TableError)),
            )
            return
        # Kept as the person wrote it, comments and all.
        strings_table.use_table(
            self._workspace, data, f"Load character table {chosen.name}"
        )
        self.refresh()
        self._table_said = (
            f"Loaded {chosen.name}: {_entries(len(loaded.codec.entries))} read, "
            f"{quantity(loaded.skipped, 'line')} for other tools skipped."
        )
        self._show_table()

    def export_table(self) -> None:
        """Write the table in use where the person asks: the project's as it
        was loaded, the stock one as a native table."""
        chosen = self._choose_save(
            f"{APP_NAME} - Export Character Table",
            load_folder_setting(TABLE_FOLDER_KEY) / EXPORT_NAME,
        )
        if chosen is None:
            return
        try:
            chosen.write_bytes(strings_table.exported(self._workspace))
        except OSError as error:
            self._warn(f"{chosen.name} was not written.", str(error))
            return
        save_folder_setting(TABLE_FOLDER_KEY, chosen)
        self._table_said = f"Exported it to {chosen}."
        self._show_table()

    def use_stock_table(self) -> None:
        """Spell the text with the stock table again: one step."""
        strings_table.use_table(self._workspace, b"", "Use the stock character table")
        self.refresh()

    def _choose_open(self, title: str, start: Path) -> Path | None:
        """The table file to load, ``None`` if cancelled; a method so a test
        can answer."""
        chosen, _ = QFileDialog.getOpenFileName(self, title, str(start), TABLE_FILTER)
        return Path(chosen) if chosen else None

    def _choose_save(self, title: str, suggested: Path) -> Path | None:
        """Where to export the table, ``None`` if cancelled; a method so a
        test can answer."""
        chosen, _ = QFileDialog.getSaveFileName(
            self, title, str(suggested), TABLE_FILTER
        )
        return Path(chosen) if chosen else None

    def _warn(self, message: str, detail: str) -> None:
        """Say that something did not work; a method so a test can hear it."""
        warn(self, message, detail)

    # -- budget and problems -------------------------------------------------

    def _show_budget(
        self,
        tab: TextTab | None = None,
        edit: Edit | None = None,
        block: int | None = None,
    ) -> None:
        """The budget line: the current tab's, with ``edit`` or the text
        block's ``block`` bytes when one is being typed in it."""
        if self.text is None:
            return
        if tab is not None and tab is not self.tabs.currentWidget():
            return
        shown = self._tab_budget(edit, block)
        self.budget_line.setText(shown.problem or shown.text)
        over = bool(shown.problem or shown.over)
        if over != self._budget_over:
            self._budget_over = over
            self._paint_inks()

    def _paint_inks(self) -> None:
        """The problem line, and the budget line when over, in the theme's
        error ink: again whenever the theme changes."""
        paint_error(self.problem_line, True)
        paint_error(self.budget_line, self._budget_over)

    def _show_problems(self, problems: list[str]) -> None:
        self.problem_line.setText(problems[0] if problems else "")

    @property
    def problem(self) -> str:
        return self.problem_line.text()
