"""The status bar's level-data budget: how many bytes the current tab's level
may still grow by, as Save would leave the project, and the error sentence
said when an edit takes it past its room. ``docs/editor/status-bar.md`` is
the design; :mod:`shiny_egg.level_budget` the arithmetic.

What it reads from disk (:class:`~shiny_egg.level_budget.LevelData`) is read
off the UI thread through a :class:`~shiny_egg.ui.reader.Reader` when a
workspace is set and when what the ROM is built from changes, a save and a
features switch included; until it lands nothing shows or warns. A reading
that needs the room the compressed graphics leave before the build owed has
priced them (:class:`~shiny_egg.build.UnpricedUntilBuilt`) says so, and is
read again once a build lands (:meth:`BudgetLabel.built`). Per change to the
pending set, and on a tab switch, the budget is computed on the UI thread
from that and the pending changes.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QTabWidget

from shiny_egg.build import UnpricedUntilBuilt
from shiny_egg.level_budget import Budget, LevelData, budget, outgrown, read_level_data
from shiny_egg.ui.messages import failure_text
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.theme import follow_theme, paint_error
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.workspace import Workspace
from yi_tools.level_layout import LayoutError

TIP = (
    "The bytes the current level may still grow by before its part of the ROM "
    "is full: its bank's run, or with Expandable levels all the level data. "
    "Project > Features turns on Expandable levels, and Project > Levels "
    "deletes levels to make room."
)
#: Shown, in the error color, when the level data could not be read.
UNREAD = "Level data unread"
#: Shown while the room the compressed graphics leave waits on a build.
UNPRICED = "Level data: room known after the next build"
UNPRICED_TIP = (
    "The compressed graphics share their room with the level data, and are "
    "measured by the project's next build: File > Build."
)


class BudgetLabel(QLabel):
    """The budget of ``pane``'s current tab's level; blank with no tab, no
    budget, or nothing read yet."""

    #: An edit took the current level past its room: an error sentence.
    warned = Signal(str)

    def __init__(self, pane: QTabWidget, level: Callable[[], int | None]) -> None:
        """``level`` answers ``pane``'s current tab's level."""
        super().__init__()
        self._level = level
        self._reader = Reader(self)
        self._workspace: Workspace | None = None
        # One showing per burst of staging: an edit stages two files.
        self._following = WorkspaceFollower(self, lambda: self._show(edited=True))
        self._data: LevelData | None = None
        #: Why the level data could not be read, while it could not.
        self._unread: str | None = None
        #: The reading waits on a build to price the compressed graphics.
        self._unpriced = False
        #: What is shown.
        self.budget: Budget | None = None
        #: The level last shown and whether it was over: an edit warns only
        #: when it takes that same level from fitting to over.
        self._last: tuple[int, bool] | None = None
        pane.currentChanged.connect(lambda _index: self._show(edited=False))
        follow_theme(self, self._paint)
        self._paint()

    @property
    def reading(self) -> bool:
        """The level data is being read."""
        return self._reader.reading

    def set_workspace(self, workspace: Workspace | None) -> None:
        """Follow ``workspace``, or none, and read its level data."""
        self._following.stop()
        self._workspace = workspace
        self._data = None
        self._unread = None
        self._unpriced = False
        self._last = None
        self._reader.forget()
        if workspace is not None:
            self._following.follow(
                workspace, changed=self._following.later, inputs_changed=self._stale
            )
            self._read()
        self._show(edited=False)

    def end(self) -> None:
        """End the reading thread: the window is closing."""
        self._reader.close()

    def built(self) -> None:
        """A build landed: a reading that waited on one is read again."""
        if self._unpriced:
            self._stale()

    def _stale(self) -> None:
        """What the ROM is built from changed: nothing shows or warns until
        the level data read again lands."""
        self._read()
        self._show(edited=False)

    def _read(self) -> None:
        """Drop the level data held and read it again."""
        self._data = None
        self._unread = None
        self._unpriced = False
        project = self._workspace.project
        self._reader.ask(lambda: read_level_data(project), self._landed, self._failed)

    def _landed(self, data: LevelData) -> None:
        self._data = data
        self._unread = None
        self._show(edited=False)

    def _failed(self, error: Exception) -> None:
        self._data = None
        if isinstance(error, UnpricedUntilBuilt):
            self._unpriced = True
        else:
            self._unread = failure_text(error, (LayoutError, OSError))
        self._show(edited=False)

    def _show(self, *, edited: bool) -> None:
        """The current level's budget; after an edit that took it from
        fitting to over, :attr:`warned` once."""
        level = self._level()
        found = None
        if level is not None and self._data is not None:
            found = budget(self._data, self._workspace.view().changes, level)
        self.budget = found
        if found is None:
            self._last = None
        else:
            if edited and self._last == (level, False) and found.over:
                self.warned.emit(outgrown(level, found))
            self._last = (level, found.over)
        self._paint()

    def _paint(self) -> None:
        """The text, its color and the tooltip for what is shown."""
        tab = self._level() is not None
        unread = self._unread is not None and tab
        if unread:
            self.setText(UNREAD)
            self.setToolTip(f"The level data could not be read: {self._unread}")
        elif self._unpriced and tab:
            self.setText(UNPRICED)
            self.setToolTip(UNPRICED_TIP)
        else:
            self.setText("" if self.budget is None else self.budget.text)
            self.setToolTip(TIP)
        paint_error(self, unread or (self.budget is not None and self.budget.over))
