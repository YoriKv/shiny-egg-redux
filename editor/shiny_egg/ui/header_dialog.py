"""Level > Level Header: the current tab's level header, a row per field to
edit by name.

A :class:`~shiny_egg.ui.level_window.LevelWindow`, following the current tab
while it is shown: the canvas redraws behind it as a field changes. Undo, Redo
and Save are the main window's rows, added here so their keys work while this
window is the active one.

The rows, their names and the edit of a field are
:class:`~shiny_egg.ui.header_fields.HeaderFields`', which Level > Level
Graphics shares for the tileset fields. Under each palette field's combo, the
colors its value selects (:mod:`shiny_egg.header_swatches`), in the
document's colors: they follow the combo at once, and the workspace's
changes. ``docs/editor/header.md`` is the design.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QGroupBox,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import header_catalog, header_swatches
from shiny_egg.level_colors import WorkspaceColors
from shiny_egg.palette_map import ROW
from shiny_egg.ui.header_fields import HeaderEditors, HeaderFields
from shiny_egg.ui.level_window import LevelWindow
from shiny_egg.ui.messages import (
    NO_LEVEL_LOADED,
    close_box,
    confirm,
    failure_text,
    note,
    raw_bytes,
)
from shiny_egg.ui.swatch_grid import SwatchStrip
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.workspace import Workspace

TITLE = "Level Header"
PLAY_HINT = "The canvas does not show these: they change how the level plays."
#: The question's button that makes the change.
CHANGE = "Change"
#: The most of the screen's height the window starts out at, and the most
#: logical pixels: the rows scroll.
SCREEN_SHARE = 0.85
MAX_HEIGHT = 620
#: A palette swatch's side, in logical pixels: small, as the swatches are
#: there to recognize a palette, not to pick a color.
SWATCH = 12
COLORS_UNREAD = "The colors cannot be read, so none is shown: {reason}"


class HeaderDialog(LevelWindow):
    """The current tab's header. Kept by the main window for its whole life
    and given each workspace by :meth:`set_workspace`."""

    TITLE = TITLE

    def __init__(self, editors: HeaderEditors, parent: QWidget | None = None) -> None:
        super().__init__(editors, parent)
        self._workspace: Workspace | None = None
        #: The document's colors, read again once the workspace changed,
        #: and why they could not be.
        self._colors = WorkspaceColors()
        self._colors_stale = True
        self._colors_failure = ""
        self._palette_following = WorkspaceFollower(self)
        #: The palette fields' swatches, by field.
        self.swatches: dict[int, SwatchStrip] = {}

        body = QWidget()
        self.nothing = QLabel(NO_LEVEL_LOADED)
        self.unread = note()
        self.unread.setVisible(False)
        self.colors_unread = note()
        self.colors_unread.setVisible(False)
        self.header = QWidget()
        column = QVBoxLayout(self.header)
        column.setContentsMargins(0, 0, 0, 0)
        picture = QGroupBox("Picture")
        play = QGroupBox("Play")
        forms = {
            header_catalog.PICTURE: QFormLayout(picture),
            header_catalog.PLAY: QFormLayout(play),
        }
        play_hint = QLabel(PLAY_HINT)
        play_hint.setWordWrap(True)
        forms[header_catalog.PLAY].addRow(play_hint)
        infos = header_catalog.fields()

        def place(index: int, label: QLabel, cell: QWidget) -> None:
            if index in header_swatches.FIELDS:
                strip = SwatchStrip(ROW, cell=SWATCH)
                # Under the combo, above its detail.
                cell.layout().insertWidget(1, strip, 0, Qt.AlignmentFlag.AlignLeft)
                self.swatches[index] = strip
            forms[infos[index].group].addRow(label, cell)

        self.fields = HeaderFields(
            editors,
            range(len(infos)),
            place,
            lambda message, detail: self._ask(message, detail),
            # At once: a question declined puts its combo back.
            self._show_now,
            self,
        )
        #: Each field's row, in header order.
        self.rows = list(self.fields.rows.values())
        for index in self.swatches:
            # At once, before the edit's showing and the canvas's reload.
            self.fields.rows[index].combo.currentIndexChanged.connect(
                lambda _row: self._show_swatches()
            )
        self.raw = raw_bytes("The header's ten bytes, as the level's file holds them.")
        bytes_form = QFormLayout()
        bytes_form.addRow("Bytes", self.raw)
        column.addWidget(picture)
        column.addWidget(play)
        column.addLayout(bytes_form)

        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.nothing)
        layout.addWidget(self.unread)
        layout.addWidget(self.colors_unread)
        layout.addWidget(self.header)
        layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(body)
        outer = QVBoxLayout(self)
        outer.addWidget(scroll, 1)
        buttons = close_box(self)
        outer.addWidget(buttons)
        self._fit(scroll, buttons)
        self._show_now()

    def _fit(self, scroll: QScrollArea, buttons: QWidget) -> None:
        """Start as wide as the rows want, and as tall as they want, at most
        :data:`MAX_HEIGHT` and :data:`SCREEN_SHARE` of the screen."""
        rows = self.header.sizeHint()
        margins = self.layout().contentsMargins()
        spacing = self.layout().spacing()
        width = (
            rows.width()
            + scroll.verticalScrollBar().sizeHint().width()
            + margins.left()
            + margins.right()
        )
        height = (
            rows.height()
            + buttons.sizeHint().height()
            + spacing
            + margins.top()
            + margins.bottom()
        )
        screen = self.screen().availableGeometry().height()
        self.resize(width, min(height, MAX_HEIGHT, int(screen * SCREEN_SHARE)))

    def set_workspace(self, workspace: Workspace | None) -> None:
        """Read usage and colors from ``workspace``'s project from here on;
        ``None`` when no project is open."""
        self.fields.set_workspace(workspace)
        self._workspace = workspace
        self._colors.forget()
        self._colors_stale = True
        self._palette_following.follow(
            workspace,
            changed=self._palette_changed,
            inputs_changed=self._palette_changed,
        )

    def _palette_changed(self) -> None:
        """The workspace changed: the colors are read again as it next
        shows, parsed again only where a file reads otherwise."""
        self._colors_stale = True
        self._later()

    @property
    def reading(self) -> bool:
        """The saved headers are being read, or a showing is still to
        come."""
        return self.fields.reading or self._showing.pending

    # -- showing -------------------------------------------------------------

    def _show(self) -> None:
        """Show the current tab's header as its document has it. The rows
        are filled only while the window is shown."""
        editor = self._pane.editor
        document = None if editor is None else editor.document
        unread = self.fields.unread_text
        self.nothing.setVisible(document is None)
        self.header.setVisible(document is not None)
        self.unread.setVisible(document is not None and bool(unread))
        if document is None or not self.isVisible():
            self.colors_unread.setVisible(False)
            return
        self.unread.setText(unread)
        self.fields.show_document(document)
        self.raw.setText(document.header.hex(" ").upper())
        self._show_swatches()

    def _show_swatches(self) -> None:
        """Under each palette field's combo, the colors its value selects in
        the level's world, as the document has them."""
        colors = self._colors
        if self._colors_stale:
            self._colors_stale = False
            try:
                colors.read(self._workspace)
                problem = colors.problem
            except OSError as error:
                # A source file the project cannot read: said by name.
                colors.forget()
                problem = failure_text(error, OSError)
            self._colors_failure = (
                COLORS_UNREAD.format(reason=problem) if problem else ""
            )
        self.colors_unread.setText(self._colors_failure)
        self.colors_unread.setVisible(bool(self._colors_failure))
        shown = bool(colors.families) and not self._colors_failure
        world = self._pane.stage_map.world_of(self._pane.level)
        for index, strip in self.swatches.items():
            strip.setVisible(shown)
            if shown:
                value = self.fields.rows[index].combo.currentData()
                strip.set_rows(
                    header_swatches.swatches(
                        colors.families, colors.blob, index, value, world
                    )
                )

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        # Closing ends the thread. Headers in flight are asked for again as
        # it next shows.
        self.fields.close()
        super().done(result)

    def _ask(self, message: str, detail: str) -> bool:
        """Whether to make a change that reads records differently: a method
        so a test can answer instead."""
        return confirm(self, message, detail, CHANGE)
