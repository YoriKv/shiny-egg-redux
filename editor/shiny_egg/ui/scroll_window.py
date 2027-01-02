"""BG Scroll Settings: how fast the layers behind a level scroll.

The cartridge's settings beside the selected one's nickname and rates, two a
layer (:class:`~shiny_egg.ui.scroll_fields.RateRow`), with the levels that use
it and what the game does with it besides. Each edit is one step of the
project's history (:mod:`shiny_egg.scroll_settings`,
:func:`~shiny_egg.project_history.nickname_scroll`). Opened from Project > BG
Scroll Settings on the setting last selected, and from the Edit button of
Level > Level Header's scroll rate row on the one the level holds.

``docs/editor/scroll-settings.md`` is the design.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import header_catalog
from shiny_egg import scroll_settings as model
from shiny_egg.header import SCROLL_RATE, fields, position
from shiny_egg.header_guide import usage
from shiny_egg.palette_map import header_bits
from shiny_egg.project import NICKNAME_LENGTH
from shiny_egg.project_history import edit_files, nickname_scroll
from shiny_egg.ui.header_fields import SCROLL_UNREAD
from shiny_egg.ui.level_headers import READING, UNREAD_NAME, LevelHeaders, OpenLevels
from shiny_egg.ui.messages import (
    button_row,
    heading,
    note,
    push_button,
    scrolled,
    section,
)
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.scroll_fields import NicknameLine, RateRow
from shiny_egg.wording import levels_named
from yi_tools.scroll_settings import (
    SETTINGS,
    TABLES,
    ScrollSettingsError,
    Setting,
    Settings,
)

if TYPE_CHECKING:
    from shiny_egg.workspace import Workspace

TITLE = "BG Scroll Settings"
ABOUT = (
    "A change acts on every level that uses the setting. X is across, Y is up and down."
)
USED_BY = "Used by {levels}."
UNUSED = "No level uses this setting. Choose it in Level > Level Header."
BG4_SAID = (
    "No level shows BG4. Its X rate moves the lower band of BG3 under BG3 tileset $14."
)
COLUMNS = ("Setting", "Nickname", "Levels")
#: The undo steps.
CHANGE_STEP = "Change {name} Scroll Rate"
NICKNAME_STEP = "Change Scroll Setting Nickname"
RESET_STEP = "Reset Scroll Setting"
#: The window's size to begin with, in average characters and lines.
START_CHARACTERS, START_LINES = 170, 48


class ScrollWindow(ProjectWindow):
    """The project's BG scroll settings. ``editors`` is the level pane, whose
    open tabs hold levels' headers."""

    TITLE = TITLE

    def __init__(self, editors: OpenLevels, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        #: The settings as last read; ``None`` while they cannot be.
        self.settings: Settings | None = None
        self._stock: Settings = ()
        self._nicknames: dict[int, str] = {}
        #: The names of the settings whose rates are edited.
        self._renamed: dict[int, str] = {}
        self._bits = b""
        #: The header fields of every level, and the levels each setting is
        #: used by; ``None`` while the headers are read.
        self._fields: dict[int, tuple[int, ...]] | None = None
        self._used: dict[int, tuple[int, ...]] | None = None
        #: The setting the nickname field shows.
        self._named: int | None = None
        self._levels = LevelHeaders(editors, self._reader_for(), self.stale, self)

        self.list = QTreeWidget()
        self.list.setHeaderLabels(COLUMNS)
        self.list.setRootIsDecorated(False)
        self.list.setUniformRowHeights(True)
        for number in range(SETTINGS):
            row = QTreeWidgetItem()
            row.setData(0, Qt.ItemDataRole.UserRole, number)
            row.setTextAlignment(
                2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.list.addTopLevelItem(row)
        header = self.list.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.list.setCurrentItem(self.list.topLevelItem(0))
        self.list.currentItemChanged.connect(lambda *_: self._show_setting())

        self.page = self._page()
        self.line = note()
        top = QHBoxLayout()
        top.addWidget(self.list, 2)
        top.addWidget(scrolled(self.page), 3)
        layout = QVBoxLayout(self)
        layout.addLayout(top, 1)
        layout.addWidget(self.line)
        layout.addLayout(button_row(self, ()))
        metrics = self.fontMetrics()
        self.resize(
            START_CHARACTERS * metrics.averageCharWidth(),
            START_LINES * metrics.lineSpacing(),
        )

    def _page(self) -> QWidget:
        """The selected setting's fields."""
        page = QWidget()
        column = QVBoxLayout(page)
        self.heading = heading("")
        self.used = note()
        self.nickname = NicknameLine()
        self.nickname.setMaxLength(NICKNAME_LENGTH)
        self.nickname.setToolTip(
            "Your own name for this setting, shown with it in Level > Level "
            "Header. Empty is none."
        )
        self.nickname.editingFinished.connect(self._nickname_typed)
        form = QFormLayout()
        form.addRow("Nickname", self.nickname)
        column.addWidget(self.heading)
        column.addWidget(self.used)
        column.addLayout(form)
        column.addWidget(note(ABOUT))
        #: Each rate's row, by its place in a setting.
        self.rows: list[RateRow] = []
        forms: dict[str, QFormLayout] = {}
        for at, table in enumerate(TABLES):
            if table.layer not in forms:
                forms[table.layer] = section(column, table.layer)
            row = RateRow(table, self)
            row.typed.connect(lambda rate, at=at: self._rate_typed(at, rate))
            forms[table.layer].addRow(table.axis, row.line)
            self.rows.append(row)
        column.addWidget(note(BG4_SAID))
        self.notes = note()
        column.addWidget(self.notes)
        column.addStretch(1)
        self.reset_button = push_button(
            "&Reset to Stock",
            self.reset_setting,
            "Reset every rate of this setting to the original game's.",
        )
        column.addLayout(button_row(None, (self.reset_button,)))
        return page

    # -- showing -------------------------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self._stock = model.stock(workspace.project)
        self._bits = header_bits(workspace.read_file)
        self._named = None
        self._levels.set_workspace(workspace)

    def _leaving(self) -> None:
        self._levels.set_workspace(None)

    def _subscribe(self, workspace: Workspace) -> None:
        # A nickname is a step of the history and no change of a file.
        self._following.follow(
            workspace, changed=self.stale, history_changed=self.stale
        )

    @property
    def number(self) -> int:
        """The selected setting."""
        return self.list.currentItem().data(0, Qt.ItemDataRole.UserRole)

    def select(self, number: int) -> None:
        """Select setting ``number``."""
        item = self.list.topLevelItem(number)
        self.list.setCurrentItem(item)
        self.list.scrollToItem(item)

    def _reread(self) -> None:
        try:
            self.settings = model.read(self._workspace)
            self._renamed = model.edited_names(self._workspace)
            self.line.setText("")
        except ScrollSettingsError as error:
            self.settings = None
            self._renamed = {}
            self.line.setText(SCROLL_UNREAD.format(error=error))
        self._nicknames = self._workspace.project.scroll_nicknames
        headers = self._levels.held()
        if headers is None:
            self._fields = self._used = None
        else:
            self._fields = {
                level: fields(header, self._bits) for level, header in headers.items()
            }
            self._used = usage(headers, self._bits)[SCROLL_RATE]
        self.page.setEnabled(self.settings is not None)
        self._show_list()
        self._show_setting()

    def _show_list(self) -> None:
        for number in range(SETTINGS):
            row = self.list.topLevelItem(number)
            row.setText(0, self._name(number))
            row.setText(1, self._nicknames.get(number, ""))
            row.setText(
                2, "" if self._used is None else str(len(self._used.get(number, ())))
            )

    def _name(self, number: int) -> str:
        """Setting ``number`` as the header's row names it without its
        nickname."""
        info = header_catalog.field(SCROLL_RATE)
        width = position(SCROLL_RATE, self._bits)[1]
        return self._levels.value_text(
            info, number, width, self._used, renamed=self._renamed
        )

    def _show_setting(self) -> None:
        """The selected setting's nickname, rates and levels."""
        number = self.number
        self.heading.setText(self._name(number))
        typing = self.nickname.hasFocus() and self.nickname.isModified()
        if number != self._named or not typing:
            self._named = number
            self.nickname.setText(self._nicknames.get(number, ""))
        levels = () if self._used is None else self._used.get(number, ())
        if self._used is None:
            self.used.setText(READING if self._levels.unread is None else UNREAD_NAME)
        elif levels:
            self.used.setText(USED_BY.format(levels=levels_named(levels)))
        else:
            self.used.setText(UNUSED)
        said = model.notes(number, {level: self._fields[level] for level in levels})
        self.notes.setText("\n".join(said))
        self.notes.setVisible(bool(said))
        if self.settings is None:
            return
        held, original = self.settings[number], self._stock[number]
        for row, rate, stock in zip(self.rows, held, original, strict=True):
            row.show_rate(rate, stock)
        self.reset_button.setEnabled(held != original)

    # -- the edits -----------------------------------------------------------------

    def _change(self, setting: Setting, label: str) -> None:
        """Make the selected setting ``setting``, one step called
        ``label``."""
        edit_files(
            self._workspace,
            model.with_setting(self._workspace, self.number, setting),
            label,
        )
        self.refresh()

    def _rate_typed(self, at: int, rate: int) -> None:
        held = list(self.settings[self.number])
        held[at] = rate
        self._change(Setting(*held), CHANGE_STEP.format(name=TABLES[at].name))

    def _nickname_typed(self) -> None:
        """Keep the nickname typed for the setting the field shows."""
        if not self.nickname.isModified():
            return
        self.nickname.setModified(False)
        nickname_scroll(
            self._workspace, self._named, self.nickname.text(), NICKNAME_STEP
        )
        self.refresh()

    def reset_setting(self) -> None:
        """The selected setting's rates back to the original game's. Its
        nickname stays."""
        self._change(self._stock[self.number], RESET_STEP)
