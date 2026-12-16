"""Project > Files: the source files each build step includes, beside the
files the project's overlay holds, joined by a curve from each overlaid file
in the trees to its row in the overlay's list.

Left, **Source**: a tree a build step, its title a row of its own, holding
the include tree from the entry every pass assembles; a file shows under
every file that includes it (:mod:`shiny_egg.source_files`). The files no
step includes follow under their own title. A file the overlay holds is in
bold with a mark in the theme's link color. **Copy to Project Overlay** writes the
selected stock files into the overlay at once and selects them on the
right.

Right, **Project overlay**: the overlay's source files, a row each with its
state, as Save would leave them. A double-click opens one on disk in the
desktop's application for it; **Revert**, once asked, stages the stock file
put back; **Open Folder** shows the selected file's folder in the overlay.
Under it, **Game data**: a row per kind of file the overlay holds under
``assets``, with the button that opens the window editing that kind
(:attr:`SourceFilesWindow.window_requested`).

Between them, :class:`Gutter` draws the curves (:meth:`SourceFilesWindow.connectors`).
Selecting a file on either side selects it on the other.

The reading is off the UI thread, again as the workspace's pending changes
settle, as its inputs change on disk, and when the window is activated and
the overlay's stamps moved since the last reading (an edit made outside).
``docs/editor/files.md`` is the design.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from PySide6.QtCore import (
    QEvent,
    QItemSelection,
    QItemSelectionModel,
    QModelIndex,
    QPoint,
    QPointF,
    Qt,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QIcon,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
    QShortcut,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGridLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.project import ASSETS_NAME, ProjectError
from shiny_egg.source_files import (
    Kind,
    Listing,
    Node,
    OverlayFile,
    copy_to_overlay,
    read,
    revert,
    stamps,
)
from shiny_egg.ui.file_list import cells, file_table
from shiny_egg.ui.files_window import COPY_TO_OVERLAY, OPEN_FOLDER, REVERT, REVERT_TIP
from shiny_egg.ui.messages import (
    button_row,
    confirm,
    failure_text,
    heading,
    note,
    push_button,
    show_folder,
    warn,
)
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.theme import follow_theme
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace
from yi_tools.includes import IncludeError

TITLE = "Files"
HINT = (
    "The game's source files the build uses, and the project's overlay: the "
    "build uses the overlay's copy of a file instead of the original. Copy a "
    "file to the overlay to edit it in your own editor."
)
READING = "Reading..."
UNREAD = "The source files could not be read: {reason}"
UNINCLUDED = "Not included by the build"
HELD_TIP = "The project's overlay has its own copy of this file."
#: Open and close the current row's whole branch.
EXPAND_ALL_KEY = "Alt+Right"
COLLAPSE_ALL_KEY = "Alt+Left"
TREE_TIP = (
    f"{EXPAND_ALL_KEY} expands a row and everything under it, "
    f"{COLLAPSE_ALL_KEY} collapses it."
)
COLUMNS = ("File", "Status")
GAME_DATA = "Game data"
#: Each kind's button: the window that edits it, or the overlay's folder.
KIND_BUTTONS = {
    Kind.GRAPHICS: "Graphics...",
    Kind.TILEMAPS: "Tilemaps...",
    Kind.LEVELS: "Levels...",
    Kind.OTHER: "Open Folder",
}
COPY_TIP = "Copy the original file into the project's overlay to edit it there"
FOLDER_TIP = "Open the selected file's folder in the overlay, or the overlay's folder"
#: What reading or writing may be refused with, as a message.
REFUSALS = (ProjectError, IncludeError, OSError)
#: The gutter's width, in pixels.
GUTTER_WIDTH = 48
#: How opaque a faint connector is, of 255.
FAINT = 90
#: The mark's side, in pixels.
MARK_SIZE = 8
WINDOW_WIDTH = 1100
WINDOW_HEIGHT = 720

#: The item data role a tree row keeps its file's path in.
PATH_ROLE = Qt.ItemDataRole.UserRole + 1


@dataclass(frozen=True)
class Connector:
    """A curve the gutter draws: from a tree row, ``left``, to the overlay's
    row of ``path``, ``right``, both in the gutter's coordinates."""

    path: PurePosixPath
    left: int
    right: int
    #: The tree row is an ancestor standing in for a collapsed one, or an end
    #: is outside its list.
    faint: bool
    selected: bool


def clamped(y: int, top: int, bottom: int) -> tuple[int, bool]:
    """``y`` inside ``top`` to ``bottom``, and whether it was moved there."""
    if y < top:
        return top, True
    if y > bottom:
        return bottom, True
    return y, False


def names(paths: list[PurePosixPath]) -> str:
    """``paths`` named: one by name, a few listed, many counted."""
    if len(paths) <= 3:
        return ", ".join(path.name for path in paths)
    return quantity(len(paths), "file")


class Gutter(QWidget):
    """The strip between the trees and the overlay's list, where the
    connectors are drawn; it follows the theme."""

    def __init__(self, window: SourceFilesWindow) -> None:
        super().__init__()
        self._window = window
        self.setFixedWidth(GUTTER_WIDTH)
        follow_theme(self, self.update)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        found = self._window.connectors()
        if not found:
            return
        palette = self.palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()
        # The selected drawn over the others.
        for connector in sorted(found, key=lambda one: one.selected):
            color = QColor(
                palette.color(
                    QPalette.ColorRole.Highlight
                    if connector.selected
                    else QPalette.ColorRole.Mid
                )
            )
            if connector.faint:
                color.setAlpha(FAINT)
            painter.setPen(QPen(color, 2 if connector.selected else 1.5))
            curve = QPainterPath(QPointF(0, connector.left))
            curve.cubicTo(
                QPointF(width / 2, connector.left),
                QPointF(width / 2, connector.right),
                QPointF(width, connector.right),
            )
            painter.drawPath(curve)
        painter.end()


class SourceFilesWindow(ProjectWindow):
    """The project's source files and its overlay. Kept by the main window
    and given the workspace by :meth:`show_workspace`."""

    TITLE = TITLE

    #: The window editing a kind of game data was asked for: its
    #: :class:`~shiny_egg.source_files.Kind`.
    window_requested = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._reader = self._reader_for()
        self.listing: Listing | None = None
        #: The tree's rows of each file, by path.
        self._rows: dict[PurePosixPath, list[QStandardItem]] = {}
        #: The files the overlay's list shows, in its order.
        self.overlay_files: tuple[OverlayFile, ...] = ()
        #: The files to select on the right once the next reading lands, and
        #: what to say then.
        self._select_after: list[PurePosixPath] = []
        self._said = ""
        #: Selecting on one side selects on the other: not back again.
        self._linking = False
        self.asset_buttons: dict[Kind, QPushButton] = {}

        layout = QVBoxLayout(self)
        layout.addWidget(note(HINT))
        self.split = QSplitter()
        self.split.setChildrenCollapsible(False)

        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(heading("Source"))
        self.tree_model = QStandardItemModel(self)
        self.tree = QTreeView()
        self.tree.setModel(self.tree_model)
        self.tree.setHeaderHidden(True)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setUniformRowHeights(True)
        self.tree.setToolTip(TREE_TIP)
        for key, slot in (
            (EXPAND_ALL_KEY, self.expand_all),
            (COLLAPSE_ALL_KEY, self.collapse_all),
        ):
            QShortcut(key, self.tree, slot).setContext(
                Qt.ShortcutContext.WidgetShortcut
            )
        column.addWidget(self.tree, 1)
        self.copy_button = push_button(COPY_TO_OVERLAY, self.copy_to_overlay, COPY_TIP)
        column.addLayout(button_row(None, (self.copy_button,)))
        self.note = note()
        column.addWidget(self.note)
        self.split.addWidget(left)

        self.gutter = Gutter(self)
        self.split.addWidget(self.gutter)

        right = QWidget()
        column = QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(heading("Project overlay"))
        self.table_model = QStandardItemModel(0, len(COLUMNS), self)
        self.table_model.setHorizontalHeaderLabels(list(COLUMNS))
        self.table = file_table(
            self.table_model, 0, {}, QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.table.doubleClicked.connect(self._double_clicked)
        column.addWidget(self.table, 1)
        self.game_data = QWidget()
        data = QVBoxLayout(self.game_data)
        data.setContentsMargins(0, 0, 0, 0)
        data.addWidget(heading(GAME_DATA))
        self._data_rows = QGridLayout()
        data.addLayout(self._data_rows)
        self.game_data.hide()
        column.addWidget(self.game_data)
        self.revert_button = push_button(REVERT, self.revert, REVERT_TIP)
        self.folder_button = push_button(OPEN_FOLDER, self.open_folder, FOLDER_TIP)
        column.addLayout(button_row(None, (self.revert_button, self.folder_button)))
        self.split.addWidget(right)
        self.split.setStretchFactor(0, 3)
        self.split.setStretchFactor(2, 2)
        layout.addWidget(self.split, 1)
        layout.addLayout(button_row(self, ()))

        self.tree.selectionModel().selectionChanged.connect(self._tree_selected)
        self.table.selectionModel().selectionChanged.connect(self._table_selected)
        for view in (self.tree, self.table):
            view.verticalScrollBar().valueChanged.connect(self.gutter.update)
            view.viewport().installEventFilter(self)
        self.tree.expanded.connect(self.gutter.update)
        self.tree.collapsed.connect(self.gutter.update)
        self.split.splitterMoved.connect(self.gutter.update)
        follow_theme(self, self._paint_marks)
        self._sync_buttons()
        self.resize(WINDOW_WIDTH, WINDOW_HEIGHT)

    # -- following -------------------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self.listing = None
        self.overlay_files = ()
        self._rows = {}
        self.tree_model.clear()
        self.table_model.setRowCount(0)
        self._show_assets()

    def _subscribe(self, workspace: Workspace) -> None:
        """The disk too: a write, here or elsewhere, and a save."""
        self._following.follow(workspace, changed=self.stale, inputs_changed=self.stale)

    @property
    def reading(self) -> bool:
        """The reading asked for has not landed yet."""
        return self._reader.reading

    def _reread(self) -> None:
        """Read the source files and the overlay again, off the UI thread."""
        self.note.setText(READING)
        view = self._workspace.view()
        self._reader.ask(lambda: read(view), self._read, self._unread)

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt override
        """Coming back to the window reads again where the overlay's files
        moved: an edit made outside, a file added by hand."""
        super().changeEvent(event)
        # Not once hidden: the activation its showing queued can arrive
        # after a close.
        if (
            event.type() == QEvent.Type.ActivationChange
            and self.isVisible()
            and self.isActiveWindow()
            and self.listing is not None
            and not self.reading
            and stamps(self._workspace.project) != self.listing.stamps
        ):
            self.refresh()

    def eventFilter(self, watched, event: QEvent) -> bool:  # noqa: N802
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.gutter.update()
        return False

    def _unread(self, error: Exception) -> None:
        self.note.setText(UNREAD.format(reason=failure_text(error, REFUSALS)))

    # -- the reading -------------------------------------------------------------

    def _read(self, listing: Listing) -> None:
        first = self.listing is None
        expanded = set() if first else self._expanded_keys()
        chosen = self._selected_keys()
        kept = set(self.selected_overlay)
        self.listing = listing
        self._linking = True
        try:
            self._fill_tree(listing)
            self._fill_table(listing)
            if first:
                self._expand_first()
            else:
                self._expand(expanded)
            if self._select_after:
                kept = set(self._select_after)
                chosen = set()
            self._select_keys(chosen)
            self._select_rows(kept)
            if self._select_after:
                self._select_tree(self._select_after)
        finally:
            self._linking = False
        self._select_after = []
        self._show_assets()
        self.note.setText(self._said)
        self._said = ""
        self._sync_buttons()
        self.gutter.update()

    def _fill_tree(self, listing: Listing) -> None:
        held = listing.held
        bold = QFont(self.tree.font())
        bold.setBold(True)
        mark = self._mark()
        self._rows = {}
        self.tree_model.clear()

        def title(text: str, key: str) -> QStandardItem:
            item = QStandardItem(text)
            item.setFont(bold)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            item.setData(key, Qt.ItemDataRole.UserRole)
            self.tree_model.appendRow(item)
            return item

        def row(path: PurePosixPath) -> QStandardItem:
            item = QStandardItem(str(path))
            item.setEditable(False)
            item.setData(path, PATH_ROLE)
            item.setData(str(path), Qt.ItemDataRole.UserRole)
            if path in held:
                item.setFont(bold)
                item.setIcon(mark)
                item.setToolTip(f"{path}\n{HELD_TIP}")
            else:
                item.setToolTip(str(path))
            self._rows.setdefault(path, []).append(item)
            return item

        def add(parent: QStandardItem, node: Node) -> None:
            item = row(node.path)
            parent.appendRow(item)
            for child in node.children:
                add(item, child)

        for tree in listing.steps:
            add(title(tree.step.title, f"step:{tree.step.id}"), tree.root)
        alone = title(UNINCLUDED, "unincluded")
        for path in listing.unincluded:
            alone.appendRow(row(path))

    def _fill_table(self, listing: Listing) -> None:
        self.overlay_files = listing.overlay
        self.table_model.setRowCount(0)
        for file in listing.overlay:
            self.table_model.appendRow(cells((str(file.path), file.status)))

    def _show_assets(self) -> None:
        """A row per kind of game data the overlay holds, with its button;
        none, and the section hidden, with none held."""
        while self._data_rows.count():
            widget = self._data_rows.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        self.asset_buttons = {}
        summaries = () if self.listing is None else self.listing.assets
        for at, summary in enumerate(summaries):
            label = QLabel(f"{summary.kind.value}: {quantity(summary.count, 'file')}")
            button = QPushButton(KIND_BUTTONS[summary.kind])
            button.setAutoDefault(False)
            button.clicked.connect(
                lambda _=False, kind=summary.kind: self._asset_asked(kind)
            )
            self._data_rows.addWidget(label, at, 0)
            self._data_rows.addWidget(button, at, 1)
            self.asset_buttons[summary.kind] = button
        self._data_rows.setColumnStretch(0, 1)
        self.game_data.setVisible(bool(summaries))

    def _asset_asked(self, kind: Kind) -> None:
        if kind is Kind.OTHER:
            self._show_folder(self._workspace.project.overlay / ASSETS_NAME)
        else:
            self.window_requested.emit(kind)

    # -- the marks -------------------------------------------------------------

    def _mark(self) -> QIcon:
        """The overlay's mark, a dot in the theme's link color."""
        pixmap = QPixmap(MARK_SIZE, MARK_SIZE)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.palette().color(QPalette.ColorRole.Link))
        painter.drawEllipse(0, 0, MARK_SIZE, MARK_SIZE)
        painter.end()
        return QIcon(pixmap)

    def _paint_marks(self) -> None:
        """Again whenever the theme changes."""
        if self.listing is None:
            return
        mark = self._mark()
        for path in self.listing.held:
            for item in self._rows.get(path, ()):
                item.setIcon(mark)
        self.gutter.update()

    # -- the expansion and the selection, kept across a reading ---------------

    def _key(self, index: QModelIndex) -> tuple[str, ...]:
        """Where a tree row is: its own and its ancestors' keys, from the top."""
        found = []
        while index.isValid():
            found.append(index.data(Qt.ItemDataRole.UserRole))
            index = index.parent()
        return tuple(reversed(found))

    def _indexes(self, top: QModelIndex | None = None) -> list[QModelIndex]:
        """Every tree row under ``top``, the whole tree's without one, parents
        before their children."""
        found: list[QModelIndex] = []
        pending = [top or QModelIndex()]
        while pending:
            parent = pending.pop(0)
            for row in range(self.tree_model.rowCount(parent)):
                index = self.tree_model.index(row, 0, parent)
                found.append(index)
                pending.append(index)
        return found

    def _expanded_keys(self) -> set[tuple[str, ...]]:
        return {
            self._key(index) for index in self._indexes() if self.tree.isExpanded(index)
        }

    def _expand(self, keys: set[tuple[str, ...]]) -> None:
        for index in self._indexes():
            if self._key(index) in keys:
                self.tree.expand(index)

    def expand_all(self) -> None:
        """Open the current row's whole branch: a title's is its section. The
        whole tree, with no current row."""
        current = self.tree.currentIndex()
        if current.isValid():
            self.tree.expandRecursively(current)
        else:
            self.tree.expandAll()
        self.gutter.update()

    def collapse_all(self) -> None:
        """Close the current row's whole branch, or the whole tree."""
        current = self.tree.currentIndex()
        if current.isValid():
            for index in (current, *self._indexes(current)):
                self.tree.collapse(index)
        else:
            self.tree.collapseAll()
        self.gutter.update()

    def _expand_first(self) -> None:
        """The steps open, and every branch down to a file the overlay holds."""
        for row in range(self.tree_model.rowCount() - 1):
            self.tree.expand(self.tree_model.index(row, 0))
        for path in self.listing.held:
            for item in self._rows.get(path, ()):
                parent = item.parent()
                while parent is not None:
                    self.tree.expand(parent.index())
                    parent = parent.parent()

    def _selected_keys(self) -> set[tuple[str, ...]]:
        return {self._key(index) for index in self.tree.selectionModel().selectedRows()}

    def _select_keys(self, keys: set[tuple[str, ...]]) -> None:
        selection = QItemSelection()
        for index in self._indexes():
            if self._key(index) in keys:
                selection.select(index, index)
        self.tree.selectionModel().select(
            selection, QItemSelectionModel.SelectionFlag.ClearAndSelect
        )

    # -- the selection -----------------------------------------------------------

    @property
    def selected_files(self) -> list[PurePosixPath]:
        """The files selected in the tree, each once, in the tree's order."""
        found = dict.fromkeys(
            index.data(PATH_ROLE)
            for index in sorted(
                self.tree.selectionModel().selectedRows(),
                key=lambda index: self.tree.visualRect(index).top(),
            )
            if index.data(PATH_ROLE) is not None
        )
        return list(found)

    @property
    def selected_overlay(self) -> list[PurePosixPath]:
        """The overlay's files selected on the right, in its order."""
        rows = sorted(
            index.row() for index in self.table.selectionModel().selectedRows()
        )
        return [self.overlay_files[row].path for row in rows]

    def select_overlay(self, *paths: PurePosixPath) -> None:
        """Select ``paths`` on the right, and only them; the tree follows."""
        self._select_rows(set(paths))

    def _select_rows(self, paths: set[PurePosixPath]) -> None:
        selection = QItemSelection()
        for row, file in enumerate(self.overlay_files):
            if file.path in paths:
                selection.select(
                    self.table_model.index(row, 0),
                    self.table_model.index(row, len(COLUMNS) - 1),
                )
        self.table.selectionModel().select(
            selection, QItemSelectionModel.SelectionFlag.ClearAndSelect
        )

    def _select_tree(self, paths: list[PurePosixPath]) -> None:
        """Select every tree row of ``paths``, and only them, the first
        scrolled to."""
        selection = QItemSelection()
        first = None
        for path in paths:
            for item in self._rows.get(path, ()):
                index = item.index()
                first = first or index
                selection.select(index, index)
        self.tree.selectionModel().select(
            selection, QItemSelectionModel.SelectionFlag.ClearAndSelect
        )
        if first is not None:
            self.tree.scrollTo(first)

    def _tree_selected(self) -> None:
        if not self._linking:
            self._linking = True
            try:
                held = self.listing.held if self.listing is not None else frozenset()
                self._select_rows(
                    {path for path in self.selected_files if path in held}
                )
            finally:
                self._linking = False
        self._sync_buttons()
        self.gutter.update()

    def _table_selected(self) -> None:
        if not self._linking:
            self._linking = True
            try:
                self._select_tree(self.selected_overlay)
            finally:
                self._linking = False
        self._sync_buttons()
        self.gutter.update()

    # -- the connectors ----------------------------------------------------------

    def connectors(self) -> list[Connector]:
        """Every curve the gutter draws: one from each tree row of a file the
        overlay holds, or from its nearest shown ancestor where it is inside
        a collapsed branch (faint), to the file's row on the right; an end
        outside its list's view held at the list's edge (faint)."""
        if self.listing is None:
            return []
        rows = {file.path: row for row, file in enumerate(self.overlay_files)}
        chosen = set(self.selected_overlay)
        tree_top, tree_bottom = self._span(self.tree)
        table_top, table_bottom = self._span(self.table)
        found: dict[tuple, Connector] = {}
        for path, row in rows.items():
            right = self._y(
                self.table, self.table.visualRect(self.table_model.index(row, 0))
            )
            right, right_out = clamped(right, table_top, table_bottom)
            for item in self._rows.get(path, ()):
                shown, hidden = self._standing(item.index())
                left = self._y(self.tree, self.tree.visualRect(shown))
                left, left_out = clamped(left, tree_top, tree_bottom)
                key = (self._key(shown), path)
                if key not in found:
                    found[key] = Connector(
                        path,
                        left,
                        right,
                        hidden or left_out or right_out,
                        path in chosen,
                    )
        return list(found.values())

    def _standing(self, index: QModelIndex) -> tuple[QModelIndex, bool]:
        """The row standing for ``index``: itself, or the topmost collapsed
        ancestor hiding it; and whether it is an ancestor."""
        chain = []
        parent = index.parent()
        while parent.isValid():
            chain.append(parent)
            parent = parent.parent()
        for ancestor in reversed(chain):
            if not self.tree.isExpanded(ancestor):
                return ancestor, True
        return index, False

    def _y(self, view: QAbstractItemView, rect) -> int:
        """The middle of ``rect``, a row of ``view``, in the gutter's
        coordinates."""
        point = view.viewport().mapTo(self, QPoint(0, rect.center().y()))
        return self.gutter.mapFrom(self, point).y()

    def _span(self, view: QAbstractItemView) -> tuple[int, int]:
        """The top and bottom of ``view``'s rows, in the gutter's
        coordinates."""
        viewport = view.viewport()
        top = self.gutter.mapFrom(self, viewport.mapTo(self, QPoint(0, 0))).y()
        return top, top + viewport.height() - 1

    # -- the buttons -------------------------------------------------------------

    def _sync_buttons(self) -> None:
        """Copy to Project Overlay while a selected tree file is stock, Revert
        while a file is selected on the right, Open Folder with a project
        open."""
        held = self.listing.held if self.listing is not None else frozenset()
        self.copy_button.setEnabled(
            any(path not in held for path in self.selected_files)
        )
        self.revert_button.setEnabled(bool(self.selected_overlay))
        self.folder_button.setEnabled(self.listing is not None)

    def copy_to_overlay(self) -> None:
        """Write each selected stock file into the overlay now, then select
        them on the right."""
        held = self.listing.held
        chosen = [path for path in self.selected_files if path not in held]
        if not chosen:
            return
        try:
            copy_to_overlay(self._workspace.project, chosen)
        except REFUSALS as error:
            self._warn(
                f"{names(chosen)} could not be copied.", failure_text(error, REFUSALS)
            )
            return
        self._select_after = chosen
        self._said = f"Copied to the overlay: {names(chosen)}."
        self._workspace.inputs_changed()

    def revert(self) -> None:
        """Stage the overlay's copy of each selected file taken away, once
        asked."""
        chosen = [
            file
            for file in self.overlay_files
            if file.path in set(self.selected_overlay)
        ]
        if not chosen:
            return
        paths = [file.path for file in chosen]
        detail = "The original file is used again once the project is saved."
        added = [file.path for file in chosen if file.added]
        if added:
            own = "is" if len(added) == 1 else "are"
            detail += (
                f" {names(added)} {own} new in this project, with no original: "
                f"reverting removes {'it' if len(added) == 1 else 'them'}."
            )
        if not self._confirm(f"Revert {names(paths)}?", detail, "Revert"):
            return
        self._said = f"Reverted {names(paths)}."
        revert(self._workspace, paths)

    def overlay_folder(self) -> Path:
        """The folder Open Folder shows: the one selected file's in the
        overlay, else the overlay."""
        overlay = self._workspace.project.overlay
        chosen = self.selected_overlay
        if len(chosen) == 1:
            return (overlay / Path(*chosen[0].parts)).parent
        return overlay

    def open_folder(self) -> None:
        self._show_folder(self.overlay_folder())

    def _double_clicked(self, index: QModelIndex) -> None:
        """Open the file on disk in the desktop's application for it."""
        file = self.overlay_files[index.row()]
        path = self._workspace.project.overlay / Path(*file.path.parts)
        if not path.is_file():
            self.note.setText(f"{file.path.name} is not saved yet.")
            return
        if not self._open(path):
            self._warn(f"{file.path.name} could not be opened.", str(path))

    # -- asking ----------------------------------------------------------------

    def _confirm(self, message: str, detail: str, action: str) -> bool:
        """Ask before losing work; a method so a test can answer."""
        return confirm(self, message, detail, action)

    def _warn(self, message: str, detail: str) -> None:
        """Say a refusal; a method so a test can hear it."""
        warn(self, message, detail)

    def _open(self, path: Path) -> bool:
        """Open ``path`` with the desktop's application for it; a method so a
        test can stand in."""
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _show_folder(self, folder: Path) -> None:
        """Show ``folder`` in the desktop's file browser; a method so a test
        can stand in."""
        show_folder(folder, "overlay folder", self._warn)
