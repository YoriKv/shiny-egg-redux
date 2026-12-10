"""Panels > Status Log: the status bar's sentences read back, and the status
bar's button that opens them. ``docs/editor/status-bar.md`` is the design.

The window follows :class:`~shiny_egg.status_log.StatusLog` while it lives,
open or not. An error's line is in :func:`~shiny_egg.ui.theme.error_color`,
re-derived when the theme changes; a status keeps the palette's text color.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QGuiApplication, QPalette, QShowEvent, QTextCharFormat
from PySide6.QtWidgets import (
    QDialog,
    QPlainTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.status_log import Entry, Kind, StatusLog
from shiny_egg.ui.messages import button_row, push_button
from shiny_egg.ui.theme import error_color, follow_theme

TITLE = "Status Log"
#: The status bar button's face and tooltip.
BUTTON_TEXT = "Log"
BUTTON_TIP = "Status Log: what the status bar has said"
#: The tooltip while an error has arrived since the log was last opened.
UNSEEN_TIP = f"{BUTTON_TIP}. An error has been said since it was last opened."


class StatusLogWindow(QDialog):
    """The log, oldest first, kept scrolled to the newest while it is there."""

    def __init__(self, log: StatusLog, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._log = log
        self.setWindowTitle(f"{APP_NAME} - {TITLE}")
        self.setModal(False)
        self.lines = QPlainTextEdit()
        self.lines.setReadOnly(True)
        self.lines.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.copy_button = push_button(
            "&Copy", self.copy, "Copy every line, with its time, as plain text"
        )
        self.clear_button = push_button("C&lear", self.clear, "Empty the log")
        layout = QVBoxLayout(self)
        layout.addWidget(self.lines)
        layout.addLayout(button_row(self, [self.copy_button, self.clear_button]))
        self.resize(720, 420)
        self._fill()
        log.on_recorded(self._recorded)
        follow_theme(self.lines, self._fill)

    def _error_format(self) -> QTextCharFormat:
        made = QTextCharFormat()
        made.setForeground(error_color(self.lines.palette(), QPalette.ColorRole.Base))
        return made

    def _fill(self) -> None:
        """Every entry again, as the theme changed or the log was emptied."""
        self.lines.clear()
        error = self._error_format()
        for entry in self._log.entries:
            self._append(entry, error)
        self._scroll_to_end()

    def _append(self, entry: Entry, error: QTextCharFormat) -> None:
        """``entry`` as the last line: an error in ``error``'s color."""
        cursor = self.lines.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        if not self.lines.document().isEmpty():
            cursor.insertBlock()
        cursor.insertText(
            entry.line(),
            error if entry.kind is Kind.ERROR else QTextCharFormat(),
        )

    def _recorded(self, entry: Entry) -> None:
        """A new entry: appended, the oldest line dropped if the log let it
        go, and followed when the view was at the newest."""
        bar = self.lines.verticalScrollBar()
        following = bar.value() == bar.maximum()
        self._append(entry, self._error_format())
        document = self.lines.document()
        if document.blockCount() > len(self._log.entries):
            cursor = self.lines.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            cursor.movePosition(
                cursor.MoveOperation.NextBlock, cursor.MoveMode.KeepAnchor
            )
            cursor.removeSelectedText()
        if following:
            self._scroll_to_end()

    def _scroll_to_end(self) -> None:
        bar = self.lines.verticalScrollBar()
        bar.setValue(bar.maximum())

    def copy(self) -> None:
        """Every line on the system clipboard, as plain text."""
        QGuiApplication.clipboard().setText(self._log.text())

    def clear(self) -> None:
        self._log.clear()
        self._fill()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._scroll_to_end()


class StatusLogButton(QToolButton):
    """The status bar's way to the log, flat, in the error color while an
    error has arrived since the log was last opened."""

    #: The person asked for the log.
    opened = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setAutoRaise(True)
        self.setText(BUTTON_TEXT)
        self.setAccessibleName(TITLE)
        self.unseen = False
        self.clicked.connect(self.opened)
        self._paint()
        follow_theme(self, self._paint)

    def set_unseen(self, unseen: bool) -> None:
        if unseen != self.unseen:
            self.unseen = unseen
            self._paint()

    def _paint(self) -> None:
        """The face's color and the tooltip, for :attr:`unseen`. An unseen
        error sets the text roles over the application's palette; otherwise
        the button takes the palette as it is."""
        self.setToolTip(UNSEEN_TIP if self.unseen else BUTTON_TIP)
        palette = QPalette()
        if self.unseen:
            ink = error_color(palette, QPalette.ColorRole.Window)
            for role in (QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
                palette.setColor(role, ink)
        self.setPalette(palette)
