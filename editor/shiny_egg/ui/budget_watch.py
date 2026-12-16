"""The error sentence said when an edit takes the current tab's level past
its room, as Save would leave the project. ``docs/editor/status-bar.md`` is
the design; :mod:`shiny_egg.level_budget` the arithmetic.

What it reads from disk (:class:`~shiny_egg.level_budget.LevelData`) is read
off the UI thread through a :class:`~shiny_egg.ui.reader.Reader` when a
workspace is set and when what the ROM is built from changes, a save and a
features switch included; until it lands nothing warns. A reading that needs
the room the compressed graphics leave before the build owed has priced them
(:class:`~shiny_egg.build.UnpricedUntilBuilt`) is read again once a build
lands (:meth:`BudgetWatch.built`). One the project refuses warns of nothing:
Project > Levels, Level > Statistics and the build say why. Per
change to the pending set, and on a tab switch, the budget is computed on the
UI thread from that and the pending changes.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QTabWidget

from shiny_egg.build import UnpricedUntilBuilt
from shiny_egg.level_budget import Budget, LevelData, budget, outgrown, read_level_data
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.workspace import Workspace
from yi_tools.level_layout import LayoutError


class BudgetWatch(QObject):
    """The budget of ``pane``'s current tab's level, and :attr:`warned` when
    an edit takes it from fitting to over."""

    #: An edit took the current level past its room: an error sentence.
    warned = Signal(str)

    def __init__(self, pane: QTabWidget, level: Callable[[], int | None]) -> None:
        """``level`` answers ``pane``'s current tab's level."""
        super().__init__(pane)
        self._level = level
        self._reader = Reader(self)
        self._workspace: Workspace | None = None
        # One look per burst of staging: an edit stages two files.
        self._following = WorkspaceFollower(self, lambda: self._look(edited=True))
        self._data: LevelData | None = None
        #: The reading waits on a build to price the compressed graphics.
        self._unpriced = False
        #: The current level's budget; ``None`` with no tab, no budget, or
        #: nothing read yet.
        self.budget: Budget | None = None
        #: The level last looked at and whether it was over: an edit warns
        #: only when it takes that same level from fitting to over.
        self._last: tuple[int, bool] | None = None
        pane.currentChanged.connect(lambda _index: self._look(edited=False))

    @property
    def reading(self) -> bool:
        """The level data is being read."""
        return self._reader.reading

    def set_workspace(self, workspace: Workspace | None) -> None:
        """Follow ``workspace``, or none, and read its level data."""
        self._following.stop()
        self._workspace = workspace
        self._data = None
        self._unpriced = False
        self._last = None
        self._reader.forget()
        if workspace is not None:
            self._following.follow(
                workspace, changed=self._following.later, inputs_changed=self._stale
            )
            self._read()
        self._look(edited=False)

    def end(self) -> None:
        """End the reading thread: the window is closing."""
        self._reader.close()

    def built(self) -> None:
        """A build landed: a reading that waited on one is read again."""
        if self._unpriced:
            self._stale()

    def _stale(self) -> None:
        """What the ROM is built from changed: nothing warns until the level
        data read again lands."""
        self._read()
        self._look(edited=False)

    def _read(self) -> None:
        """Drop the level data held and read it again."""
        self._data = None
        self._unpriced = False
        project = self._workspace.project
        self._reader.ask(lambda: read_level_data(project), self._landed, self._failed)

    def _landed(self, data: LevelData) -> None:
        self._data = data
        self._look(edited=False)

    def _failed(self, error: Exception) -> None:
        if not isinstance(error, (UnpricedUntilBuilt, LayoutError, OSError)):
            raise error
        self._data = None
        self._unpriced = isinstance(error, UnpricedUntilBuilt)
        self._look(edited=False)

    def _look(self, *, edited: bool) -> None:
        """The current level's budget; after an edit that took it from
        fitting to over, :attr:`warned` once."""
        level = self._level()
        found = None
        if level is not None and self._data is not None:
            found = budget(self._data, self._workspace.view().changes, level)
        self.budget = found
        if found is None:
            self._last = None
            return
        if edited and self._last == (level, False) and found.over:
            self.warned.emit(outgrown(level, found))
        self._last = (level, found.over)
