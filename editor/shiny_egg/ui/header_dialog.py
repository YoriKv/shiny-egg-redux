"""Level > Level Header: the current tab's level header, a row per field to
edit by name.

A :class:`~shiny_egg.ui.level_window.LevelWindow`, following the current tab
while it is shown: the canvas redraws behind it as a field changes. Undo, Redo
and Save are the main window's rows, added here so their keys work while this
window is the active one.

The rows, their names and the edit of a field are
:class:`~shiny_egg.ui.header_fields.HeaderFields`', which Level > Level
Graphics shares for the tileset fields. ``docs/editor/header.md`` is the
design.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QGroupBox,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import header_catalog
from shiny_egg.ui.header_fields import HeaderEditors, HeaderFields
from shiny_egg.ui.level_window import LevelWindow
from shiny_egg.ui.messages import NO_LEVEL_LOADED, close_box, confirm, note, raw_bytes
from shiny_egg.workspace import Workspace

TITLE = "Level Header"
PLAY_HINT = "The canvas does not show these: they change how the level plays."
#: The question's button that makes the change.
CHANGE = "Change"
#: The most of the screen's height the window starts out at.
SCREEN_SHARE = 0.85


class HeaderDialog(LevelWindow):
    """The current tab's header. Kept by the main window for its whole life
    and given each workspace by :meth:`set_workspace`."""

    TITLE = TITLE

    def __init__(self, editors: HeaderEditors, parent: QWidget | None = None) -> None:
        super().__init__(editors, parent)

        body = QWidget()
        self.nothing = QLabel(NO_LEVEL_LOADED)
        self.unread = note()
        self.unread.setVisible(False)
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
        self.fields = HeaderFields(
            editors,
            range(len(infos)),
            lambda index, label, cell: forms[infos[index].group].addRow(label, cell),
            lambda message, detail: self._ask(message, detail),
            # At once: a question declined puts its combo back.
            self._show_now,
            self,
        )
        #: Each field's row, in header order.
        self.rows = list(self.fields.rows.values())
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
        """Start as wide as the rows want, and as tall as they want or
        :data:`SCREEN_SHARE` of the screen allows."""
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
        self.resize(width, min(height, int(screen * SCREEN_SHARE)))

    def set_workspace(self, workspace: Workspace | None) -> None:
        """Read usage from ``workspace``'s project from here on; ``None``
        when no project is open."""
        self.fields.set_workspace(workspace)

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
            return
        self.unread.setText(unread)
        self.fields.show_document(document)
        self.raw.setText(document.header.hex(" ").upper())

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        # Closing ends the thread. Headers in flight are asked for again as
        # it next shows.
        self.fields.close()
        super().done(result)

    def _ask(self, message: str, detail: str) -> bool:
        """Whether to make a change that reads records differently: a method
        so a test can answer instead."""
        return confirm(self, message, detail, CHANGE)
