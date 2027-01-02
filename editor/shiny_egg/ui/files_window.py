"""What Project > Graphics and Project > Tilemaps share around their own
files: a non-modal window per project that follows its workspace, a list of
files on the left and the one selected on the right.

:class:`FilesWindow` owns the list's column: the filter, the switches for the
files the project holds and the ones the current level loads, the table and
the note under it. It reads the catalog off the UI thread through a
:class:`~shiny_egg.ui.reader.Reader`, follows the workspace's edits and the
pane's level switches through a
:class:`~shiny_egg.ui.level_current.ColorFollower`, and sweeps the overlay
for edits made outside whenever the window is activated. A file whose
pending changes in the workspace moved -- an edit staged, an undo, a save --
has its status read again immediately. A window supplies its catalog, which
rows a filter keeps, what the current level loads, a file's status and
paths, and what shows on the right.

**The selection an act takes is the rows shown** (:attr:`FilesWindow.selected`):
a hidden row is never part of it, however it came to be selected -- Qt's
Select All selects hidden rows, and a switch flipped after a selection
hides rows already selected.

**The footer measures the room** the compressed graphics and tilemaps need
(:func:`shiny_egg.graphics.room`), off the UI thread, and only while the
overlay holds a file of either kind (:func:`shiny_egg.graphics.room_stamps`):
again when those stamps move, at a catalog read, after anything tells the
workspace its inputs changed (a write here, a save) and at a sweep. Its
line is the bytes used against the room (:func:`shiny_egg.graphics_rows.room_text`),
and with MSU-1 data on the added files' bytes in its data file, which the run
does not hold (:func:`shiny_egg.graphics.in_data_file`);
over the room it says the build is refused, in the error's ink, and its
tooltip what to do about it. Before the build owed has filled the compile
cache it says the room is known after that build
(:class:`~shiny_egg.build.UnpricedUntilBuilt`), and measures again once a
build lands (:meth:`FilesWindow.built`).

Both put the overlay's buttons in one
row along the foot (:func:`~shiny_egg.ui.messages.button_row`): Copy to
Project Overlay, Open Folder, the window's own, Delete, Revert, then Close
at the right. :meth:`FilesWindow._sync_buttons` offers those and Add,
Duplicate and Description alike in both, and
:meth:`FilesWindow.describe_file` describes an added file. Delete asks
once for the selection (:meth:`FilesWindow._ask_delete`), naming the files
the game loads, and says every file it could not delete in one message
(:meth:`FilesWindow._refusals`). Delete needs Expandable graphics: with it off,
:meth:`FilesWindow._expandable` says so and offers Project > Features
(:attr:`FilesWindow.features_requested`).
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from PySide6.QtCore import QEvent, QItemSelectionModel, Signal
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import added_files, graphics
from shiny_egg.added_files import AddedKind
from shiny_egg.build import BuildError, UnpricedUntilBuilt
from shiny_egg.graphics import GraphicsError, State, Status, changed_outside
from shiny_egg.graphics_catalog import ADDED_PURPOSE
from shiny_egg.graphics_rows import ROOM, room_text, room_tip
from shiny_egg.level_colors import LevelCurrent, WorkspaceColors
from shiny_egg.project import ASSETS_NAME, Project, ProjectError
from shiny_egg.ui.file_list import file_table, list_width
from shiny_egg.ui.graphics_asks import DescribeDialog, DuplicateDialog
from shiny_egg.ui.level_current import ColorFollower
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import (
    FEATURES,
    answered,
    came_forward,
    choose,
    failure_text,
    filter_line,
    note,
    show_folder,
)
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.theme import follow_theme, paint_error
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.features import EXPANDABLE_GRAPHICS
from yi_tools.packed import Room

HELD_ONLY = "Only files this project changed or added"
#: The overlay's buttons, which both windows name alike.
COPY_TO_OVERLAY = "&Copy to Project Overlay"
OPEN_FOLDER = "Open &Folder"
REVERT = "&Revert"
REVERT_TIP = "Revert to the stock version of the file."
DELETE = "De&lete"
#: Delete's button in its question.
DELETE_ACTION = "Delete"
#: Delete's tooltip with nothing selected, and on a selection it takes none
#: of: one file, and several.
NONE_TO_DELETE = "Select the files to delete."
NOT_DELETABLE = "{name} cannot be deleted: {reason}."
#: Said after where to switch Expandable graphics on, when what was asked
#: needs it.
PACKS = "With it on, each build repacks the compressed graphics."
#: Asked when Delete finds Expandable graphics off.
DELETE_NEEDED = (
    f"Deleting a file needs {EXPANDABLE_GRAPHICS.name}, which is off in this project."
)
DELETE_NEEDED_DETAIL = (
    f"Turn it on in Project > Features, then delete the file. {PACKS}"
)
NONE_DELETABLE = (
    "None of the selected files can be deleted: each has a fixed place in "
    "the game, so blanking it frees no space."
)
#: The added-file buttons' words, alike in both windows.
ONE_TO_DUPLICATE = "Select one file to duplicate it."
NOT_DUPLICABLE = "{name} cannot be duplicated: {reason}."
DESCRIBE_FILE = "De&scription..."
NOT_DESCRIBABLE = (
    "{name} is one of the game's own files: its description cannot be changed."
)
#: Said by Copy to Project Overlay and Revert on a file the project added.
NO_STOCK = "{name} was added by this project, so it has no original. Delete removes it."
#: Said on the right with nothing selected, and for a file not read.
NONE_SELECTED = "Select a file to see it."
UNREADABLE = "{name} cannot be shown: {reason}"
#: What reading or writing a file may be refused with, as a message.
REFUSALS = (GraphicsError, ProjectError, OSError)
#: The footer's words: measuring, a measure refused, and nothing to measure;
#: its tooltip ends in :data:`NOT_SHOWN` when the build would refuse them.
PRICING = f"{ROOM}: measuring..."
UNPRICED = "Whether the graphics fit could not be measured: {reason}"
NO_EDITS = f"{ROOM}: unchanged"
#: Said while the measure waits on the build owed to fill its cache.
UNBUILT = f"{ROOM}: known after the next build"
UNBUILT_TIP = "Measured by the next File > Build."
NOT_SHOWN = "Until they fit, the levels show the graphics from the last build."
#: What measuring the room may be refused with, as a message.
PRICE_REFUSALS = (GraphicsError, ProjectError, OSError, BuildError)
#: The window's size to begin with, in pixels.
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 760
#: A path with no change held, told apart from one held as ``None``.
_UNHELD = object()


class FilesWindow(ProjectWindow):
    """A project's files of one kind. Kept by the main window and given the
    workspace by :meth:`show_workspace`; closing it ends its threads.

    The workspace's pending changes reach it through the
    :class:`~shiny_egg.ui.level_current.ColorFollower`, and the window's own
    follower hears the disk alone: :meth:`refresh` runs as the window shows.
    A subclass names its texts and its table in the class attributes below,
    builds its right side and hands it to :meth:`_place`, and supplies the
    hooks that raise :class:`NotImplementedError` here."""

    HINT: str
    READING: str
    UNREAD: str
    LEVEL_ONLY: str
    LEVEL_ONLY_TIP: str
    #: What a reading may be refused with, as a message.
    REFUSALS: tuple[type[Exception], ...] = REFUSALS
    COLUMNS: tuple[str, ...]
    #: The column that takes the stretch, and those narrowed to a sample.
    STRETCH: int
    NARROWED: dict[int, str]
    STATUS_COLUMN: int
    SELECTION: QAbstractItemView.SelectionMode
    #: A sample a column: what the list opens wide enough for.
    SAMPLES: tuple[str, ...]
    #: The overlay's folder of the files, under ``assets``, and what Open
    #: Folder calls it.
    FOLDER: PurePosixPath
    FOLDER_NAME: str
    #: What the added-file dialogs call a file, and the tooltips of Revert,
    #: Duplicate and Description where each is offered.
    NOUN: str
    REVERT_TIP: str = REVERT_TIP
    DUPLICATE_TIP: str
    ONE_TO_DESCRIBE: str
    DESCRIBE_TIP: str
    #: Asked when Duplicate finds Expandable graphics off.
    FEATURE_NEEDED: str
    FEATURE_DETAIL: str
    #: What Delete's question says deleting does, to a stock file and to an
    #: added one.
    BLANKS: str
    TAKES_AWAY: str
    #: The overlay files the catalog reads as the workspace has them: a
    #: change staged to one reads the catalog again (:meth:`_changed`).
    CATALOGUE_INPUTS: tuple[Path, ...] = ()
    #: The buttons :meth:`_sync_buttons` offers, which a window makes.
    copy_button: QPushButton
    folder_button: QPushButton
    revert_button: QPushButton
    add_button: QPushButton
    duplicate_button: QPushButton
    describe_button: QPushButton

    #: Project > Features was asked for, from the message saying what was
    #: asked needs Expandable graphics (:meth:`_expandable`).
    features_requested = Signal()

    def __init__(self, pane: LevelPane, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pane = pane
        self._reader = self._reader_for()
        self.files: tuple[Any, ...] = ()
        self.statuses: dict[Path, Status] = {}
        #: The workspace's pending changes to the files' paths, at the last
        #: look.
        self._staged: dict[Path, bytes | None] = {}
        #: :attr:`CATALOGUE_INPUTS` as the last reading asked for read them,
        #: and whether a change to one was pending at the last look.
        self._inputs: tuple[bytes, ...] = ()
        self._inputs_pending = False
        #: The files the current level loads, or ``None`` with no current level
        #: or no catalog yet.
        self._level_set: frozenset | None = None
        #: The file to select, and the line to say, once the catalog being
        #: read lands: after an add, a duplicate or a delete.
        self._landing: tuple[str | None, str] | None = None

        layout = QVBoxLayout(self)
        layout.addWidget(note(self.HINT))
        self._split = QSplitter()
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        #: The filter's row, for a window's own pickers beside it.
        self.narrowing = QHBoxLayout()
        self.filter = filter_line("Filter by name or purpose")
        self.filter.textChanged.connect(self._narrow)
        self.narrowing.addWidget(self.filter, 1)
        column.addLayout(self.narrowing)
        self.held_only = QCheckBox(HELD_ONLY)
        self.held_only.toggled.connect(self._narrow)
        column.addWidget(self.held_only)
        self.level_only = QCheckBox(self.LEVEL_ONLY)
        self.level_only.setToolTip(self.LEVEL_ONLY_TIP)
        self.level_only.setEnabled(False)
        self.level_only.toggled.connect(self._narrow)
        column.addWidget(self.level_only)
        self.model = QStandardItemModel(0, len(self.COLUMNS), self)
        self.model.setHorizontalHeaderLabels(list(self.COLUMNS))
        self.table = file_table(self.model, self.STRETCH, self.NARROWED, self.SELECTION)
        self.table.selectionModel().selectionChanged.connect(self._selection_changed)
        column.addWidget(self.table, 1)
        self.list_note = note()
        column.addWidget(self.list_note)
        self._split.addWidget(left)
        layout.addWidget(self._split, 1)
        self.footer = QLabel()
        self.footer.setWordWrap(True)
        layout.addWidget(self.footer)
        #: Whether the footer says the build is refused: drawn in the error's
        #: ink.
        self._footer_error = False
        follow_theme(self, self._paint_footer)
        self._paint_footer()
        #: The overlay's files the footer last measured with
        #: (:func:`shiny_egg.graphics.room_stamps`), ``None`` before a measure.
        self._room_stamps: dict[Path, graphics.Stamp] | None = None
        self._pricer = self._reader_for()
        #: Said over the right side when the palette sources cannot be read.
        self.colors_note = note()
        self.colors_note.setVisible(False)

        #: The workspace, the palette sources as it reads them and the current
        #: level as they color it, read again once a burst of staging has
        #: settled or the level changed, while the window is open.
        self._follower = ColorFollower(
            pane, self.colors_note, self._colors_changed, self.isVisible, self
        )
        self.resize(WINDOW_WIDTH, WINDOW_HEIGHT)

    def _place(self, right: QWidget) -> None:
        """Put ``right`` beside the list, which opens as wide as its
        samples."""
        self._split.addWidget(right)
        self._split.setStretchFactor(1, 1)
        listed = list_width(self.table, self.SAMPLES)
        self._split.setSizes([listed, WINDOW_WIDTH - listed])

    # -- the workspace ---------------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self._room_stamps = None
        self.files = ()
        self.statuses = {}
        self._staged = {}
        self._inputs, self._inputs_pending = (), False
        self._forget()
        self.model.setRowCount(0)

    def _subscribe(self, workspace: Workspace) -> None:
        """Its edits reach the colors' follower; the disk under it, which a
        save or a write here moves, the footer's measure."""
        self._follower.follow(workspace, self._changed)
        self._following.follow(workspace, inputs_changed=self._reprice)

    def _leaving(self) -> None:
        self._follower.leave()

    def _reread(self) -> None:
        """The colors and the current level, then the catalog."""
        self._read_colors()
        self.reload()

    @property
    def _colors(self) -> WorkspaceColors:
        return self._follower.colors

    @property
    def _level_current(self) -> LevelCurrent | None:
        return self._follower.level_current

    @property
    def project(self) -> Project:
        return self._workspace.project

    @property
    def reading(self) -> bool:
        """The catalog asked for has not landed yet."""
        return self._reader.reading

    def reload(self) -> None:
        """Read the catalog and every status again, off the UI thread."""
        self.list_note.setText(self.READING)
        view = self._workspace.view()
        self._inputs = tuple(view.read_file(path) for path in self.CATALOGUE_INPUTS)
        self._inputs_pending = any(
            path in view.changes for path in self.CATALOGUE_INPUTS
        )
        self._reader.ask(lambda: self._reading(view), self._read, self._unread)

    @property
    def pricing(self) -> bool:
        """The footer's measure asked for has not landed yet."""
        return self._pricer.reading

    def _changed(self) -> None:
        """The workspace changed: where a catalog input reads otherwise
        than the last reading's, as a file staged as added, or one undone,
        makes it, the catalog is read again; else a file whose pending
        changes moved has its status read again immediately, and the filter and
        the switches are applied again, as a status decides the held switch;
        the colors are read again once the burst settles."""
        if not (self.files or self.reading):
            return
        if self._catalogue_moved():
            self.reload()
            return
        if self.reading:
            return
        now = self._staged_now()
        # ``None`` staged, the stock file put back, is a change held.
        moved = {
            path
            for path in {*now, *self._staged}
            if now.get(path, _UNHELD) != self._staged.get(path, _UNHELD)
        }
        if not moved:
            return
        self._staged = now
        # A save writes the overlay: not an edit made outside.
        self._restamp()
        self._restatus(
            [
                file
                for file in self.files
                if any(path in moved for path in self._paths_of(file))
            ]
        )
        self._narrow()

    def _catalogue_moved(self) -> bool:
        """Whether a catalog input reads otherwise than the last reading
        asked for read it: compared only while a change to one is, or was at
        the last look, pending, so another change costs no read."""
        view = self._workspace.view()
        pending = any(path in view.changes for path in self.CATALOGUE_INPUTS)
        was, self._inputs_pending = self._inputs_pending, pending
        if not (pending or was):
            return False
        now = tuple(view.read_file(path) for path in self.CATALOGUE_INPUTS)
        return now != self._inputs

    def _staged_now(self) -> dict[Path, bytes | None]:
        """The workspace's pending changes to the files' paths."""
        changes = self._workspace.view().changes
        return {
            path: changes[path]
            for file in self.files
            for path in self._paths_of(file)
            if path in changes
        }

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt override
        """Coming back to the window sweeps the overlay for edits made
        outside."""
        super().changeEvent(event)
        if came_forward(self, event):
            self.sweep()

    # -- the list --------------------------------------------------------------

    def _unread(self, error: Exception) -> None:
        self.list_note.setText(
            self.UNREAD.format(reason=failure_text(error, self.REFUSALS))
        )

    def _fill(
        self, rows: Sequence[list[QStandardItem]], kept: Collection[Path]
    ) -> None:
        """The table a row a file, of :attr:`files`; those in ``kept`` selected
        again, unheard."""
        selection = self.table.selectionModel()
        selection.blockSignals(True)
        self.model.setRowCount(0)
        for row in rows:
            self.model.appendRow(row)
        for row, file in enumerate(self.files):
            if file.relative in kept:
                selection.select(
                    self.model.index(row, 0),
                    QItemSelectionModel.SelectionFlag.Select
                    | QItemSelectionModel.SelectionFlag.Rows,
                )
        selection.blockSignals(False)
        self.list_note.setText("")

    def _narrow(self) -> None:
        """Hide the rows the filter and the switches leave out, and unselect
        them."""
        query = self.filter.text()
        held_only = self.held_only.isChecked()
        level = self._level_set if self.level_only.isChecked() else None
        selection = self.table.selectionModel()
        for row, file in enumerate(self.files):
            hidden = (
                not self._matches(file, query)
                or (held_only and self.statuses[file.relative].state is State.STOCK)
                or (level is not None and file not in level)
            )
            self.table.setRowHidden(row, hidden)
            if hidden and selection.isRowSelected(row):
                selection.select(
                    self.model.index(row, 0),
                    QItemSelectionModel.SelectionFlag.Deselect
                    | QItemSelectionModel.SelectionFlag.Rows,
                )
        self._selection_changed()

    @property
    def selected(self) -> list[Any]:
        """The selected files the filter and the switches show, in list
        order: what every act on the selection takes."""
        rows = sorted(
            index.row()
            for index in self.table.selectionModel().selectedRows()
            if not self.table.isRowHidden(index.row())
        )
        return [self.files[row] for row in rows if row < len(self.files)]

    @property
    def current(self) -> Any | None:
        """The one file selected, or ``None`` with none or several."""
        chosen = self.selected
        return chosen[0] if len(chosen) == 1 else None

    def select(self, *names: str) -> None:
        """Select the files called ``names``, and only them, the first
        scrolled to."""
        selection = self.table.selectionModel()
        selection.clearSelection()
        for row, file in enumerate(self.files):
            if file.name in names:
                index = self.model.index(row, 0)
                if not selection.hasSelection():
                    self.table.scrollTo(index)
                selection.select(
                    index,
                    QItemSelectionModel.SelectionFlag.Select
                    | QItemSelectionModel.SelectionFlag.Rows,
                )

    @property
    def shown_rows(self) -> list[str]:
        """The names of the files the filter leaves showing."""
        return [
            file.name
            for row, file in enumerate(self.files)
            if not self.table.isRowHidden(row)
        ]

    def _restatus(self, files: Sequence[Any]) -> None:
        """Read ``files``' statuses again and show them."""
        index = {file.relative: row for row, file in enumerate(self.files)}
        for file in files:
            held = self._status(file)
            self.statuses[file.relative] = held
            cell = self.model.item(index[file.relative], self.STATUS_COLUMN)
            cell.setText(self._status_text(held))
            cell.setToolTip(self._status_text(held))

    # -- the current level -------------------------------------------------------

    def _read_colors(self) -> None:
        """The palette catalog as the workspace reads it, and the current
        level, its header and colors as they stand, staged edits included."""
        self._follower.read()
        self._level_uses()

    def _level_uses(self) -> None:
        """Which files the current level's header loads: none with no current
        level or no catalog yet, and then the switch is disabled."""
        current = self._level_current
        self._level_set = None if current is None else self._loads(current)
        self.level_only.setEnabled(self._level_set is not None)

    def _colors_changed(self, moved: bool) -> None:
        """The follower read the current level and the colors again: the
        switch and the right side follow, recolored whether or not they
        moved, for a staged file redrawn."""
        before = self._level_set
        self._level_uses()
        if self.level_only.isChecked() and self._level_set != before:
            self._narrow()
        else:
            self._recolor()

    # -- edits made outside --------------------------------------------------------

    def sweep(self) -> None:
        """Compare the overlay's stamps with the last sweep's: read again the
        files that moved, and say which; the footer measures again where
        what it measures moved."""
        if not self.files or self.reading:
            return
        self._reprice()
        files = self._moved()
        if files is None:
            return
        self._restatus(files)
        if files:
            self.list_note.setText(
                changed_outside(
                    [
                        (file.name, self._status_text(self.statuses[file.relative]))
                        for file in files
                    ]
                )
            )
        self._narrow()
        self._swept()

    # -- the footer ----------------------------------------------------------------

    def _reprice(self) -> None:
        """Measure the room again where the overlay's files it prices moved
        since the last measure."""
        if self._room_stamps is None:
            return
        if graphics.room_stamps(self.project) != self._room_stamps:
            self._measure()

    def _measure(self) -> None:
        """Measure whether the compressed graphics and tilemaps fit, off the
        UI thread, while the overlay holds a file of either; else say it
        holds none. Two windows' measures run one at a time:
        :func:`shiny_egg.build.hold_tree` holds the merged tree for each."""
        self._room_stamps = graphics.room_stamps(self.project)
        if not self._room_stamps:
            self._pricer.forget()
            self._show_footer(NO_EDITS)
            return
        self._show_footer(PRICING)
        project = self.project
        self._pricer.ask(
            lambda: (graphics.room(project), graphics.in_data_file(project)),
            lambda measured: self._show_room(*measured),
            self._unpriced,
        )

    def _show_room(self, room: Room, in_file: int | None) -> None:
        self._show_footer(
            room_text(room, in_file),
            f"{room_tip(room)} {NOT_SHOWN}" if room.over > 0 else "",
            error=room.over > 0,
        )

    def _unpriced(self, error: Exception) -> None:
        """The measure was refused: its reason, or that it waits on a build."""
        if isinstance(error, UnpricedUntilBuilt):
            self._show_footer(UNBUILT, UNBUILT_TIP)
            return
        self._show_footer(
            UNPRICED.format(reason=failure_text(error, PRICE_REFUSALS)), NOT_SHOWN
        )

    def _built(self) -> None:
        """A footer that waited on the build measures again."""
        if self.footer.text() == UNBUILT:
            self._measure()

    def _show_footer(self, text: str, tip: str = "", *, error: bool = False) -> None:
        """The footer's line and its tooltip, in the error's ink when
        ``error``: the build would be refused."""
        self.footer.setText(text)
        self.footer.setToolTip(tip)
        if error != self._footer_error:
            self._footer_error = error
            self._paint_footer()

    def _paint_footer(self) -> None:
        """Again whenever the theme changes."""
        paint_error(self.footer, self._footer_error)

    # -- the overlay's buttons -------------------------------------------------------

    def _sync_buttons(self) -> None:
        """Offer Copy to Project Overlay while a selected file is stock,
        Revert while one is :meth:`_revertible`, Open Folder and Add with a
        project open, Duplicate on one readable file :meth:`_not_duplicable`
        takes, and Description on one added file; each tooltip says why
        not. A window offers its own buttons after."""
        chosen = self.selected
        states = [self.statuses[file.relative].state for file in chosen]
        one = len(chosen) == 1
        self.copy_button.setEnabled(State.STOCK in states)
        self.folder_button.setEnabled(self._workspace is not None)
        self.revert_button.setEnabled(any(self._revertible(file) for file in chosen))
        added = [file for file in chosen if file.added]
        no_stock = NO_STOCK.format(name=added[0].name) if added else ""
        self.copy_button.setToolTip(no_stock)
        self.revert_button.setToolTip(no_stock or self.REVERT_TIP)
        self.add_button.setEnabled(self._workspace is not None)
        if not one:
            duplicable = ONE_TO_DUPLICATE
        elif reason := self._not_duplicable(chosen[0]):
            duplicable = NOT_DUPLICABLE.format(name=chosen[0].name, reason=reason)
        elif states[0] is State.UNREADABLE:
            duplicable = UNREADABLE.format(
                name=chosen[0].name, reason=self.statuses[chosen[0].relative].reason
            )
        else:
            duplicable = self.DUPLICATE_TIP
        self.duplicate_button.setEnabled(duplicable == self.DUPLICATE_TIP)
        self.duplicate_button.setToolTip(duplicable)
        if not one:
            describable = self.ONE_TO_DESCRIBE
        elif not chosen[0].added:
            describable = NOT_DESCRIBABLE.format(name=chosen[0].name)
        else:
            describable = self.DESCRIBE_TIP
        self.describe_button.setEnabled(describable == self.DESCRIBE_TIP)
        self.describe_button.setToolTip(describable)

    def _revertible(self, file: Any) -> bool:
        """Whether Revert takes ``file``: one the overlay holds, and not one
        the project added, which has no stock file to go back to."""
        return self.statuses[file.relative].state is not State.STOCK and not file.added

    def _sync_delete(
        self,
        button: QPushButton,
        chosen: Sequence[Any],
        tip: str,
        not_deletable: Callable[[Any], str | None],
    ) -> None:
        """Offer Delete, ``button``, while a file of ``chosen`` can be
        deleted, ``not_deletable`` saying why one cannot: ``tip`` as its
        tooltip, else why it is not offered."""
        button.setEnabled(any(not_deletable(file) is None for file in chosen))
        if not chosen:
            deleting = NONE_TO_DELETE
        elif button.isEnabled():
            deleting = tip
        elif len(chosen) == 1:
            deleting = NOT_DELETABLE.format(
                name=chosen[0].name, reason=not_deletable(chosen[0])
            )
        else:
            deleting = NONE_DELETABLE
        button.setToolTip(deleting)

    def overlay_folder(self) -> Path:
        """The folder Open Folder shows: the one selected file's in the
        overlay, else the overlay's ``assets`` folder of the files."""
        file = self.current
        if file is not None:
            return (self.project.overlay / self._paths_of(file)[0]).parent
        return self.project.overlay / ASSETS_NAME / self.FOLDER

    def open_folder(self) -> None:
        """Show :meth:`overlay_folder` in the desktop's file browser, made
        first if missing."""
        show_folder(self.overlay_folder(), self.FOLDER_NAME, self._warn)

    def _wrote(self, files: Sequence[Any], said: str) -> None:
        """The one refresh after a write here: the rows touched, the sweep's
        stamps, the list and the footer, said in ``said``, and the ROM's
        currency asked again; nothing where no file was written."""
        if not files:
            return
        self._restatus(files)
        self._restamp()
        self.list_note.setText(said)
        self._narrow()
        self._workspace.inputs_changed()

    # -- files the project adds -------------------------------------------------

    def _land(self, name: str | None, said: str, file: Any | None) -> None:
        """The one refresh after an add, a duplicate, a description or a
        delete: the catalog read again, ``name``'s row selected and
        ``said`` said once it lands (:meth:`_landed`), whatever would hide
        ``file`` cleared (:meth:`_reveal_added`), and the ROM's currency
        asked again."""
        if file is not None:
            self._reveal_added(file)
        self._landing = (name, said)
        self.reload()
        self._workspace.inputs_changed()

    def _landed(self) -> None:
        """The catalog landed: select the file and say the line
        :meth:`_land` asked for."""
        if self._landing is None:
            return
        name, said = self._landing
        self._landing = None
        if name is not None:
            self.select(name)
        self.list_note.setText(said)

    def describe_file(self) -> None:
        """Give the one added file selected the description asked for, its
        current one offered (:meth:`_describe`)."""
        file = self.current
        held = file.purpose if file.purpose != ADDED_PURPOSE else ""
        dialog = DescribeDialog(file.name, held, self, self.NOUN)
        description = self._ask(dialog, lambda: dialog.chosen_description)
        if description is None:
            return
        try:
            made = self._describe(file, description)
        except REFUSALS as error:
            self._refused(file, "described", error)
            return
        self._land(made.name, f"Described {made.name}.", made)

    def duplicate_file(self) -> None:
        """Add a copy of the one file selected, as the workspace reads it,
        under a number and with a description asked for."""
        source = self.current
        if not self._expandable(self.FEATURE_NEEDED, self.FEATURE_DETAIL):
            return
        try:
            kind = self._kind_of(source)
            free = added_files.free_numbers(self.project, kind)
        except self.REFUSALS as error:
            self._refused(source, "duplicated", error)
            return
        dialog = DuplicateDialog(source.name, kind, free, self, self.NOUN)
        chosen = self._ask(
            dialog, lambda: (dialog.chosen_number, dialog.chosen_description)
        )
        if chosen is None:
            return
        try:
            made = self._duplicate(source, *chosen)
        except self.REFUSALS as error:
            self._refused(source, "duplicated", error)
            return
        self._land(made.name, f"Duplicated {source.name} into {made.name}.", made)

    def _neighbor(self, files: Sequence[Any]) -> str | None:
        """The row shown after the last of ``files``, else the one before
        the first, none of them: where the list lands once they are
        gone."""
        rows = {self.files.index(file) for file in files}
        shown = [
            row
            for row in range(len(self.files))
            if not self.table.isRowHidden(row) and row not in rows
        ]
        after = [row for row in shown if row > max(rows)]
        before = [row for row in shown if row < min(rows)]
        if after:
            return self.files[after[0]].name
        return self.files[before[-1]].name if before else None

    # -- asking --------------------------------------------------------------------

    def _ask[T](self, dialog, answer: Callable[[], T]) -> T | None:  # noqa: ANN001
        """Ask ``dialog`` and hand back ``answer()`` where it was accepted; a
        method so a test can answer."""
        return answered(dialog, answer)

    def _choose(self, message: str, detail: str, actions: Sequence[str]) -> int | None:
        """Which of ``actions`` was taken, ``None`` for Cancel; a method so a
        test can answer."""
        return choose(self, message, detail, actions)

    def _expandable(self, message: str, detail: str) -> bool:
        """Whether the project has Expandable graphics on; otherwise say
        ``message`` and ``detail`` -- what needs it, and where to switch it
        on -- and offer Project > Features, as Level > Level Graphics does
        (:attr:`features_requested`)."""
        if EXPANDABLE_GRAPHICS.id in self.project.feature_state:
            return True
        if self._choose(message, detail, [FEATURES]) == 0:
            self.features_requested.emit()
        return False

    def _ask_delete(self, files: Sequence[Any]) -> bool:
        """Ask once before deleting ``files``, Cancel the default: how many,
        by name each the game loads, with its purpose (one :meth:`_unused`
        needs no naming), and what deleting does (:attr:`BLANKS`,
        :attr:`TAKES_AWAY`)."""
        one = len(files) == 1
        message = f"Delete {files[0].name if one else quantity(len(files), 'file')}?"
        loaded = [file for file in files if not self._unused(file)]
        if not loaded:
            lead = f"Nothing in the game loads {'it' if one else 'them'}."
        else:
            if one:
                said = "The game loads it"
            elif len(loaded) == len(files):
                said = "The game loads each of them"
            else:
                said = f"The game loads {len(loaded)} of them"
            named = "\n".join(f"{file.name}: {file.purpose}" for file in loaded)
            lead = f"{said}, and will show {'it' if one else 'them'} blank:\n{named}"
        after = " ".join(
            text
            for text, wanted in (
                (self.BLANKS, not all(file.added for file in files)),
                (self.TAKES_AWAY, any(file.added for file in files)),
            )
            if wanted
        )
        return self._confirm(message, f"{lead}\n\n{after}", DELETE_ACTION)

    def _delete_added(
        self, files: Sequence[Any], refused: list[tuple[str, str]]
    ) -> list[Any]:
        """Take away each file of ``files`` the project added
        (:meth:`_take_away`): those gone. One that cannot be is added to
        ``refused``, as :meth:`_refusals` says them."""
        gone = []
        for file in files:
            if not file.added:
                continue
            try:
                self._take_away(file)
            except self.REFUSALS as error:
                refused.append((file.name, failure_text(error, self.REFUSALS)))
            else:
                gone.append(file)
        return gone

    def _refusals(self, verb: str, refused: Sequence[tuple[str, str]]) -> None:
        """Say in one message each file that could not be ``verb``: a name
        and its reason, which names the file again; nothing where none was
        refused."""
        if not refused:
            return
        if len(refused) == 1:
            ((name, reason),) = refused
            self._warn(f"{name} could not be {verb}.", reason)
            return
        self._warn(
            f"{quantity(len(refused), 'file')} could not be {verb}.",
            "\n".join(reason for _, reason in refused),
        )

    def _refused(self, file: Any, verb: str, error: Exception) -> None:
        """Say that ``file`` could not be ``verb``, and why."""
        self._warn(
            f"{file.name} could not be {verb}.", failure_text(error, self.REFUSALS)
        )

    # -- what a window supplies ------------------------------------------------------

    def _forget(self) -> None:
        """Drop what was read of the workspace before."""
        raise NotImplementedError

    def _reading(self, view: WorkspaceView) -> object:
        """The catalog, read on the reader's thread from ``view``, the
        workspace as it stood on the UI thread."""
        raise NotImplementedError

    def _read(self, reading: Any) -> None:
        """The catalog landed: fill the list."""
        raise NotImplementedError

    def _matches(self, file: Any, query: str) -> bool:
        """Whether the filter keeps ``file``."""
        raise NotImplementedError

    def _loads(self, current: LevelCurrent) -> frozenset | None:
        """The files ``current`` loads; ``None`` with no catalog yet."""
        raise NotImplementedError

    def _status(self, file: Any) -> Status:
        raise NotImplementedError

    def _reveal_added(self, file: Any) -> None:
        """Clear what would hide ``file``, newly added or described, from the
        list: the filter, the level switch."""
        raise NotImplementedError

    def _not_duplicable(self, file: Any) -> str | None:
        """Why Duplicate does not take ``file``, ``None`` where it does."""
        raise NotImplementedError

    def _kind_of(self, file: Any) -> AddedKind:
        """The kind of added file a copy of ``file`` is."""
        raise NotImplementedError

    def _duplicate(self, file: Any, number: int, description: str) -> Any:
        """Add a copy of ``file`` under ``number``: the file made."""
        raise NotImplementedError

    def _take_away(self, file: Any) -> None:
        """Delete ``file``, which the project added, and what is pending of
        it."""
        raise NotImplementedError

    def _describe(self, file: Any, description: str) -> Any:
        """Give the added ``file`` ``description``, straight to disk: the
        file as the catalog now lists it."""
        raise NotImplementedError

    def _unused(self, file: Any) -> bool:
        """Whether nothing in the game loads ``file``: Delete's question
        does not name it."""
        raise NotImplementedError

    def _paths_of(self, file: Any) -> tuple[Path, ...]:
        """The overlay paths whose pending changes are ``file``'s, the one
        Open Folder shows first."""
        return (file.relative,)

    def _restamp(self) -> None:
        """Take the overlay's stamps again, after a save wrote them."""
        raise NotImplementedError

    def _status_text(self, status: Status) -> str:
        return str(status)

    def _selection_changed(self) -> None:
        """The selection, or what the filter leaves of it, changed."""
        raise NotImplementedError

    def _recolor(self) -> None:
        """Draw the file shown again in the colors as they now stand."""
        raise NotImplementedError

    def _moved(self) -> list | None:
        """The files the overlay's stamps say moved since the last sweep,
        the stamps kept; ``None`` where nothing moved."""
        raise NotImplementedError

    def _swept(self) -> None:
        """What else follows a sweep that found a move."""


def names(files: Sequence[Any]) -> str:
    """``files`` named: one by name, a few listed, many counted."""
    if len(files) <= 3:
        return ", ".join(file.name for file in files)
    return quantity(len(files), "file")
