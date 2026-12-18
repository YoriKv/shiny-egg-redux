"""Project > Levels: how much ROM each level takes, and deleting, reverting
and duplicating levels.

A search field over a table of :func:`shiny_egg.level_usage.usage`'s rows,
with the project's totals under it. The search keeps the rows whose cells
hold every word typed between them (:func:`shiny_egg.text_search.holds_words`),
and Ctrl+F gives it the keyboard; a row it hides is not selected, so Delete
and Revert act on rows shown, while Delete All is every level.

Deleting and reverting stage files in the workspace like any edit, as a step
of the project's history, and the open tabs of the levels changed follow them
(``LevelPane.follow_files``); nothing here writes the project. A deleted
level is both its files of no bytes, which only a build with Expandable
levels places: with the feature off, Delete and Delete All delete nothing,
say it is needed and offer Project > Features (:attr:`features_requested`).
Duplicate asks for the level to write the copy into with the editor's level
picker (:class:`TargetPicker`), then opens it; Level > Duplicate Level runs
the same steps (:func:`duplicate_asking`) from the current tab.

The table follows the workspace: every change to what is pending reads the
rows again, once the change has settled (a deletion stages two files a
level). The rows are read off the UI thread from the workspace's view
(:class:`~shiny_egg.ui.reader.Reader`), and the table keeps its last rows
until the newest reading lands, which keeps the selection. A reading that
waits on the build owed to measure the compressed graphics
(:class:`~shiny_egg.build.UnpricedUntilBuilt`) says so and is read again once
a build lands. Each showing
(Project > Levels) instead selects the level of the editor's current tab
once its reading lands, and scrolls it to the middle, unless the search
hides it.

The Nickname column is the editor's own name for a level, edited in place and
written to the project at once through ``rename`` (the pane's
``set_nickname``): not a staged change and no undo step. A reading that lands
while a nickname is being edited waits for the edit to end.
``docs/editor/levels-window.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence

from PySide6.QtCore import (
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QSortFilterProxyModel,
    Qt,
    QTimer,
    Signal,
    SignalInstance,
)
from PySide6.QtGui import QKeySequence, QShortcut, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.build import UnpricedUntilBuilt
from shiny_egg.level_settings import LevelSettingsError
from shiny_egg.level_usage import (
    LevelRow,
    Usage,
    delete,
    duplicate,
    duplicate_refusal,
    has_edits,
    restore,
    usage,
)
from shiny_egg.levels import blank_level, label
from shiny_egg.nicknames import Nicknames, short_name
from shiny_egg.stages import StageMap
from shiny_egg.text_search import holds_words
from shiny_egg.ui.level_picker import LevelPicker
from shiny_egg.ui.messages import (
    FEATURES,
    close_box,
    confirm,
    failure_text,
    filter_line,
    note,
    ok_cancel_box,
    warn,
)
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.theme import follow_theme, paint_error
from shiny_egg.wording import bytes_used, quantity
from shiny_egg.workspace import Workspace
from yi_tools.features import EXPANDABLE_LEVELS

TITLE = "Levels"
HINT = (
    "Every level in the project and the ROM space it uses, unsaved changes "
    "included. Double-click a level to open it, or its nickname to rename its "
    "tab. A deleted level takes no space; Save writes the changes made here."
)
#: Asked when Delete or Delete All finds Expandable levels off.
FEATURE_NEEDED = f"Deleting a level needs {EXPANDABLE_LEVELS.name} turned on."
FEATURE_DETAIL = (
    "Turn it on in Project > Features, then delete the level. A deleted level "
    f"is left empty, which works only with {EXPANDABLE_LEVELS.name} on."
)
#: Revert's tooltip.
REVERT_TIP = "Revert to the stock version of the level."
READING = "Reading the levels..."
UNREAD = "Could not read the levels: {reason}"
#: Said while the room the compressed graphics leave waits on a build.
UNBUILT = (
    "Build the project (File > Build) to list the levels: the build measures "
    "how much space the graphics leave for level data."
)
COLUMNS = (
    "Level",
    "Stage",
    "Nickname",
    "Objects",
    "Sprites",
    "Total",
    "State",
    "Home",
    "Moved to",
)
#: The one column edited in place.
NICKNAME = 2
SIZE_COLUMNS = (3, 4, 5)
#: Where each cell keeps what it sorts by.
SORT_ROLE = Qt.ItemDataRole.UserRole


def totals(found: Usage) -> str:
    """The totals line: the bytes used against the room, and the problem
    of placing them on a line of its own."""
    line = bytes_used(found.used, found.room)
    return f"{line}\n{found.problem}" if found.problem else line


def named(levels: Sequence[int]) -> str:
    return ", ".join(label(level) for level in sorted(levels))


def level_name(stage_map: StageMap, nicknames: Nicknames, level: int) -> str:
    """``level`` as a question names it: its ID, then its nickname or its
    name in ``stage_map``; the ID alone for a level with no nickname that no
    stage reaches, whose name is its ID."""
    if not nicknames.get(level) and not stage_map.stages_of(level):
        return label(level)
    return f"{label(level)} {short_name(stage_map, nicknames, level)}"


class TargetPicker(QDialog):
    """Asks, with the editor's level picker, for the level a duplicate of
    ``source`` is written into. A level :func:`duplicate_refusal` refuses,
    ``source`` among them, says why and cannot be taken."""

    TITLE = "Duplicate Level"

    def __init__(
        self,
        workspace: Workspace,
        stage_map: StageMap,
        nicknames: Nicknames,
        source: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.TITLE)
        self._workspace = workspace
        self._source = source
        #: The level chosen and not refused, or ``None``.
        self.target: int | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(f"Duplicate level {level_name(stage_map, nicknames, source)} into:")
        )
        self.picker = LevelPicker()
        self.picker.set_stage_map(stage_map, nicknames)
        self.picker.chosen.connect(self.choose)
        layout.addWidget(self.picker)
        self.reason = note()
        layout.addWidget(self.reason)
        buttons = ok_cancel_box(self, "Duplicate")
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setEnabled(False)
        layout.addWidget(buttons)

    def choose(self, level: int) -> None:
        """``level`` was picked: taken, or what refuses it said."""
        refused = duplicate_refusal(self._workspace, self._source, level)
        self.target = None if refused else level
        self.reason.setText(refused)
        self.ok.setEnabled(not refused)

    @classmethod
    def run(
        cls,
        parent: QWidget,
        workspace: Workspace,
        stage_map: StageMap,
        nicknames: Nicknames,
        source: int,
    ) -> int | None:
        """The level picked, or ``None`` once cancelled."""
        dialog = cls(workspace, stage_map, nicknames, source, parent)
        return dialog.target if dialog.exec() == QDialog.DialogCode.Accepted else None


def duplicate_asking(
    workspace: Workspace,
    stage_map: StageMap,
    nicknames: Nicknames,
    source: int,
    choose: Callable[[int], int | None],
    ask: Callable[[str, str, str], bool],
    refuse: Callable[[str, str], None],
) -> int | None:
    """Duplicate ``source`` into the level ``choose`` answers, once ``ask``
    has agreed to replace a target that is not blank, Cancel
    the default; the target, or ``None`` when nothing was staged. A blank
    source, and a records file that cannot be read, ``refuse`` says why.
    The caller has the target's tab follow and opens it."""
    source_name = level_name(stage_map, nicknames, source)
    refused = duplicate_refusal(workspace, source, None)
    if refused:
        refuse(f"Level {source_name} cannot be duplicated.", refused)
        return None
    target = choose(source)
    if target is None:
        return None
    target_name = level_name(stage_map, nicknames, target)
    if not blank_level(workspace.read_file, target):
        lost = (
            "and its edits, saved and unsaved, are lost"
            if has_edits(workspace, target)
            else "as the original game has them"
        )
        if not ask(
            f"Duplicate level {source_name} into level {target_name}?",
            f"Level {target_name}'s objects, sprites and Level Graphics are "
            f"replaced by level {source_name}'s, {lost}. Undo reverses it.",
            "Duplicate",
        ):
            return None
    try:
        duplicate(workspace, source, target)
    except LevelSettingsError as error:
        refuse(f"Level {source_name} cannot be duplicated.", str(error))
        return None
    return target


def _cells(row: LevelRow, nickname: str) -> list[QStandardItem]:
    shown = (
        (label(row.level), row.level),
        (row.name, row.name),
        (nickname, nickname),
        (f"{row.objects:,}", row.objects),
        (f"{row.sprites:,}", row.sprites),
        (f"{row.total:,}", row.total),
        (row.state.value, row.state.value),
        (", ".join(row.home), ", ".join(row.home)),
        (", ".join(row.moved), ", ".join(row.moved)),
    )
    cells = []
    for column, (text, key) in enumerate(shown):
        cell = QStandardItem(text)
        cell.setData(key, SORT_ROLE)
        cell.setEditable(column == NICKNAME)
        if column in SIZE_COLUMNS:
            cell.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
        cells.append(cell)
    return cells


class _Found(QSortFilterProxyModel):
    """The rows whose cells' text holds every word of :attr:`query` between
    them, sorted by ``SORT_ROLE``.

    A row whose nickname is being committed stays until :meth:`settle`: the
    view still holds its editor, and taking the row from under it would have
    Qt commit the editor a second time."""

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self.query = ""
        #: The source row being committed, kept whatever it holds.
        self._committing: int | None = None
        #: A commit changed a row the filter has not looked at again.
        self._unsettled = False
        self.setSortRole(SORT_ROLE)

    def set_query(self, query: str) -> None:
        self.beginFilterChange()
        self.query = query
        self._unsettled = False
        self.endFilterChange()

    def settle(self) -> None:
        """Filter again the row a commit changed, its editor gone."""
        if self._unsettled:
            self.set_query(self.query)

    def setData(  # noqa: N802 - Qt override
        self,
        index: QModelIndex | QPersistentModelIndex,
        value: object,
        role: int = Qt.ItemDataRole.EditRole,
    ) -> bool:
        self._committing = self.mapToSource(index).row()
        self._unsettled = True
        try:
            return super().setData(index, value, role)
        finally:
            self._committing = None

    def filterAcceptsRow(  # noqa: N802 - Qt override
        self, row: int, parent: QModelIndex | QPersistentModelIndex
    ) -> bool:
        if row == self._committing:
            return True
        model = self.sourceModel()
        text = "\n".join(
            model.index(row, column, parent).data() or ""
            for column in range(model.columnCount(parent))
        )
        return holds_words(text, self.query)


class LevelsDialog(ProjectWindow):
    """The open project's levels. Kept by the window and given the
    workspace by :meth:`show_workspace`."""

    TITLE = TITLE

    #: Project > Features was chosen where Delete found Expandable levels off.
    features_requested = Signal()

    def __init__(
        self,
        stages: Callable[[], StageMap],
        open_level: Callable[[int], None],
        follow: Callable[[Iterable[int]], None],
        nicknames: Callable[[], Mapping[int, str]],
        rename: Callable[[int, str], str],
        current: Callable[[], int | None],
        parent: QWidget | None = None,
        stages_changed: SignalInstance | None = None,
    ) -> None:
        """``stages`` is the project's stage map as it stands, ``open_level``
        opens a level in the editor, ``follow`` has the open tabs of levels
        follow their files, ``nicknames`` is the project's nicknames as they
        stand, ``rename`` records a level's nickname, answering it as
        kept, ``current`` is the level of the editor's current tab,
        ``None`` with none open, and ``stages_changed`` says the stage map
        changed."""
        super().__init__(parent)
        if stages_changed is not None:
            self._listen(stages_changed, self.stale)
        self._stages = stages
        self._open_level = open_level
        self._follow = follow
        self._nicknames = nicknames
        self._rename = rename
        self._current = current
        #: The level the coming reading selects and scrolls to: the current
        #: tab's as the window was last shown.
        self._jump: int | None = None
        #: The table is being filled: a cell set is no edit.
        self._filling = False
        #: A reading that landed while a nickname was being edited, shown
        #: once the edit ends.
        self._held: Callable[[], None] | None = None
        self.usage: Usage | None = None
        #: The last reading waited on a build (:data:`UNBUILT`).
        self._unbuilt = False
        self._reader = self._reader_for()

        layout = QVBoxLayout(self)
        hint = QLabel(HINT)
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.search = filter_line("Search")
        self.search.textChanged.connect(self._search)
        layout.addWidget(self.search)
        QShortcut(QKeySequence.StandardKey.Find, self, self._find)

        self._model = QStandardItemModel(0, len(COLUMNS), self)
        self._model.setHorizontalHeaderLabels(list(COLUMNS))
        self._sorted = _Found(self)
        self._sorted.setSourceModel(self._model)
        self.table = QTableView()
        self.table.setModel(self._sorted)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.table.doubleClicked.connect(self._double_clicked)
        self._model.itemChanged.connect(self._renamed)
        # Queued: the view leaves its editing state after its own slot.
        self.table.itemDelegate().closeEditor.connect(
            lambda: QTimer.singleShot(0, self._release)
        )
        self.table.selectionModel().selectionChanged.connect(self._sync)
        layout.addWidget(self.table, 1)
        self.totals = QLabel()
        self.totals.setWordWrap(True)
        #: Whether the totals are over the room or have a problem: drawn in
        #: the error's ink.
        self._totals_error = False
        follow_theme(self, self._paint_totals)
        self._paint_totals()
        layout.addWidget(self.totals)

        buttons = close_box(self)
        self.delete_button = QPushButton("&Delete")
        self.delete_all_button = QPushButton("Delete &All")
        self.revert_button = QPushButton("&Revert")
        self.revert_button.setToolTip(REVERT_TIP)
        self.duplicate_button = QPushButton("D&uplicate...")
        for button, act in (
            (self.delete_button, self.delete_selected),
            (self.delete_all_button, self.delete_all),
            (self.revert_button, self.revert_selected),
            (self.duplicate_button, self.duplicate_selected),
        ):
            buttons.addButton(button, QDialogButtonBox.ButtonRole.ActionRole)
            button.setAutoDefault(False)
            button.clicked.connect(act)
        layout.addWidget(buttons)

        self.resize(760, 640)

    # -- what is shown ---------------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self.usage = None
        self._model.removeRows(0, self._model.rowCount())

    def _shown(self) -> None:
        self._jump = self._current()

    @property
    def reading(self) -> bool:
        """A reading asked for has not landed yet."""
        return self._reader.reading

    def _reread(self) -> None:
        """Read the rows and the totals again; they replace the table's,
        keeping the selection, when they land."""
        if self.usage is None:
            self._show_totals(READING, False)
        view, stages = self._workspace.view(), self._stages()
        self._reader.ask(lambda: usage(view, stages), self._show, self._failed)

    @property
    def editing(self) -> bool:
        """A nickname is being edited."""
        return self.table.state() == QAbstractItemView.State.EditingState

    def _land(self, show: Callable[[], None]) -> None:
        """Show a reading now, or once the nickname being edited is."""
        if self.editing:
            self._held = show
        else:
            self._held = None
            show()

    def _release(self) -> None:
        """An edit ended: filter again the row it changed, and show the
        reading that waited for it."""
        if self.editing:
            return
        self._sorted.settle()
        self._sync()
        if self._held is not None:
            show, self._held = self._held, None
            show()

    def _show(self, found: Usage) -> None:
        self._land(lambda: self._fill(found))

    def _fill(self, found: Usage) -> None:
        kept = set(self.selected())
        self.usage = found
        self._unbuilt = False
        nicknames = self._nicknames()
        self._filling = True
        try:
            self._model.removeRows(0, self._model.rowCount())
            for row in found.rows:
                self._model.appendRow(_cells(row, nicknames.get(row.level, "")))
        finally:
            self._filling = False
        self._show_totals(totals(found), found.free < 0 or bool(found.problem))
        jump, self._jump = self._jump, None
        if jump is None or not self._jump_to(jump):
            self.select_levels(kept)
        self._sync()

    def _jump_to(self, level: int) -> bool:
        """Select ``level``'s row alone, make it current and scroll it to the
        middle; ``False`` when the search hides it."""
        for row in range(self._sorted.rowCount()):
            if self._level_at(row) == level:
                chosen = self.table.selectionModel()
                index = self._sorted.index(row, 0)
                chosen.setCurrentIndex(
                    index,
                    chosen.SelectionFlag.ClearAndSelect | chosen.SelectionFlag.Rows,
                )
                self.table.scrollTo(
                    index, QAbstractItemView.ScrollHint.PositionAtCenter
                )
                return True
        return False

    def _show_totals(self, text: str, error: bool) -> None:
        """The line under the table, in the error's ink when ``error``."""
        self.totals.setText(text)
        if error != self._totals_error:
            self._totals_error = error
            self._paint_totals()

    def _paint_totals(self) -> None:
        """Again whenever the theme changes."""
        paint_error(self.totals, self._totals_error)

    def _failed(self, error: Exception) -> None:
        """The rows could not be read: none is shown, and the totals say
        why."""
        self._land(lambda: self._unread(error))

    def _unread(self, error: Exception) -> None:
        self.usage = None
        self._jump = None
        self._model.removeRows(0, self._model.rowCount())
        self._unbuilt = isinstance(error, UnpricedUntilBuilt)
        self._show_totals(
            UNBUILT
            if self._unbuilt
            else UNREAD.format(reason=failure_text(error, OSError)),
            False,
        )
        self._sync()

    def _built(self) -> None:
        """Rows that waited on the build are read again."""
        if self._unbuilt:
            self.refresh()

    def _search(self, query: str) -> None:
        """Show the rows holding every word of ``query``; a row hidden is
        no longer selected."""
        self._sorted.set_query(query)
        self._sync()

    def _find(self) -> None:
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()

    def _level_at(self, row: int) -> int:
        return self._sorted.index(row, 0).data(SORT_ROLE)

    def selected(self) -> list[int]:
        """The selected levels, in the table's order: shown ones alone."""
        rows = sorted(
            index.row() for index in self.table.selectionModel().selectedRows()
        )
        return [self._level_at(row) for row in rows]

    def select_levels(self, levels: Iterable[int]) -> None:
        """Select ``levels``' rows alone."""
        wanted = set(levels)
        chosen = self.table.selectionModel()
        chosen.clearSelection()
        for row in range(self._sorted.rowCount()):
            if self._level_at(row) in wanted:
                chosen.select(
                    self._sorted.index(row, 0),
                    chosen.SelectionFlag.Select | chosen.SelectionFlag.Rows,
                )

    def _sync(self) -> None:
        """Each button enabled while it has something to act on, with
        Expandable levels on or off."""
        rows = len(self.table.selectionModel().selectedRows())
        picked = rows > 0
        self.delete_button.setEnabled(picked)
        self.revert_button.setEnabled(picked)
        self.duplicate_button.setEnabled(rows == 1)
        self.delete_all_button.setEnabled(
            self.usage is not None and bool(self.usage.rows)
        )

    def _double_clicked(self, index: QModelIndex) -> None:
        """Open the level, but from its nickname, which a double-click
        edits."""
        if index.column() != NICKNAME:
            self._open_level(self._level_at(index.row()))

    def _renamed(self, cell: QStandardItem) -> None:
        """A nickname was edited: record it, and show it as kept."""
        if self._filling or cell.column() != NICKNAME:
            return
        level = self._model.item(cell.row(), 0).data(SORT_ROLE)
        try:
            name = self._rename(level, cell.text())
        except OSError as error:
            warn(
                self,
                f"Could not save the nickname of level {label(level)}.",
                failure_text(error, OSError),
            )
            name = self._nicknames().get(level, "")
        self._filling = True
        try:
            cell.setText(name)
            cell.setData(name, SORT_ROLE)
        finally:
            self._filling = False

    # -- deleting and restoring ------------------------------------------------

    def _edited(self, levels: Iterable[int]) -> list[int]:
        return [level for level in levels if has_edits(self._workspace, level)]

    def _expandable(self) -> bool:
        """Whether the project has Expandable levels on; otherwise say it is
        needed and offer Project > Features (:attr:`features_requested`)."""
        if self.usage.expandable:
            return True
        if self._confirm(FEATURE_NEEDED, FEATURE_DETAIL, FEATURES):
            self.features_requested.emit()
        return False

    def delete_selected(self) -> None:
        """Blank the selected levels, asking first when that loses edits."""
        if self._expandable():
            self._change_selected("Delete", "deleting", delete)

    def delete_all(self) -> None:
        """Blank every level of the project, the search's hidden ones too,
        once asked."""
        if not self._expandable():
            return
        levels = [row.level for row in self.usage.rows]
        edited = self._edited(levels)
        if not self._confirm(
            f"Delete all {len(levels)} levels?",
            (
                f"{len(edited)} of them have edits of their own, which deleting loses."
                if edited
                else "None of them has edits of its own."
            )
            + " Revert puts a level back as it is in the original game.",
            "Delete All",
        ):
            return
        self._apply(delete, levels)

    def revert_selected(self) -> None:
        """Put the selected levels back to the cartridge's, asking first
        when that loses edits."""
        self._change_selected("Revert", "reverting", restore)

    def _change_selected(
        self,
        verb: str,
        doing: str,
        change: Callable[[Workspace, list[int]], None],
    ) -> None:
        """Stage ``change`` to the selected levels, asking first, as
        ``verb``, when that loses edits."""
        levels = self.selected()
        edited = self._edited(levels)
        if edited and not self._confirm(
            f"{verb} {quantity(len(levels), 'level')}?",
            f"Levels {named(edited)} have edits of their own, which {doing} loses.",
            verb,
        ):
            return
        self._apply(change, levels)

    def _apply(
        self, change: Callable[[Workspace, list[int]], None], levels: list[int]
    ) -> None:
        """Stage ``change`` to ``levels``, then have their open tabs follow
        it."""
        change(self._workspace, levels)
        self._follow(levels)
        self.refresh()

    def duplicate_selected(self) -> None:
        """Duplicate the selected level into the one asked for, asking
        first when that replaces a level that is not blank, then open it."""
        (source,) = self.selected()
        target = duplicate_asking(
            self._workspace,
            self._stages(),
            self._nicknames(),
            source,
            self._choose_target,
            self._confirm,
            self._refuse,
        )
        if target is not None:
            self._follow([target])
            self._open_level(target)
            self.refresh()

    def _choose_target(self, source: int) -> int | None:
        """The level to duplicate ``source`` into; a method so a test can
        answer."""
        return TargetPicker.run(
            self, self._workspace, self._stages(), self._nicknames(), source
        )

    def _refuse(self, message: str, detail: str) -> None:
        """Say why nothing was done; a method so a test can see it."""
        warn(self, message, detail)

    def _confirm(self, message: str, detail: str, action: str) -> bool:
        """Ask before losing work, or whether to open Project > Features; a
        method so a test can answer."""
        return confirm(self, message, detail, action)
