"""What the windows beside the level share: Level > Level Header, Level
Graphics and Custom Tiles.

:class:`LevelWindow` is a non-modal window the main window keeps for its whole
life, following the pane's current tab while it shows. A change of the tab's
editor or of the level shows it again once the events of the moment are
handled, so a burst of them shows it once; hidden, it shows nothing, and it
catches up as it opens.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QWidget

from shiny_egg import APP_NAME
from shiny_egg.ui.messages import FEATURES, note
from shiny_egg.ui.workspace_follower import WorkspaceFollower

if TYPE_CHECKING:
    from PySide6.QtGui import QShowEvent

    from shiny_egg.ui.header_fields import HeaderEditors


class LevelWindow(QDialog):
    """A window that follows ``pane``'s current tab while it shows.

    A subclass names its :attr:`TITLE` and supplies :meth:`_show`; one that
    needs a feature builds :meth:`_feature_row`."""

    TITLE: str

    #: Project > Features was asked for, from the line saying the feature
    #: is off (:meth:`_feature_row`).
    features_requested = Signal()

    def __init__(self, pane: HeaderEditors, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {self.TITLE}")
        self.setModal(False)
        self._pane = pane
        #: Shows again once the events of the moment are handled: an edit
        #: stages two files, and a picture lands with its art.
        self._showing = WorkspaceFollower(self, self._show_now)
        pane.changed.connect(self._later)
        pane.level_changed.connect(self._later)

    def _feature_row(self, off: str) -> QHBoxLayout:
        """The row saying the feature is off, ``off``, with the button that
        asks for Project > Features: :attr:`feature_off` and
        :attr:`features_button`, which :meth:`_show` shows or hides."""
        self.feature_off = note(off)
        self.features_button = QPushButton(FEATURES)
        self.features_button.setAutoDefault(False)
        self.features_button.clicked.connect(self.features_requested)
        row = QHBoxLayout()
        row.addWidget(self.feature_off, 1)
        row.addWidget(self.features_button)
        return row

    def _later(self) -> None:
        """Show again once the events of the moment are handled, while the
        window is open."""
        if self.isVisible():
            self._showing.later()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._show_now()

    def _show_now(self) -> None:
        """Show now: a coming showing is cancelled, as this one replaces
        it."""
        self._showing.cancel()
        self._show()

    def _show(self) -> None:
        """Show the current tab's level; nothing is read while the window is
        hidden."""
        raise NotImplementedError
