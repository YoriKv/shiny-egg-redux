"""The current tab's level read and counted for Level > Statistics and the
Validation dock: one reading the two share, taken while either shows.

The main window keeps one :class:`ReportSource` and hands it each project's
workspace. While a view watches it, it follows the current tab, the workspace's
pending changes once they settle, the stage map and the nicknames. The records
are read off the UI thread (:func:`shiny_egg.stage_stats.read`, through a
:class:`~shiny_egg.ui.reader.Reader`); the coin counts need each level loaded,
which the pane's loader does with no tab
(:meth:`~shiny_egg.ui.level_pane.LevelPane.ask_count`), and the report says so
until their level's count lands. A count is kept for the stream, the part of
the patch set a picture depends on, the seed and the build it was taken of, so
a reading that changes one level counts that level again and no other, and a
rebuild counts every level again. ``docs/editor/statistics.md`` is the design.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import QObject, Signal

from shiny_egg.emu.protocol import patch_items
from shiny_egg.level_report import LevelReport, compose
from shiny_egg.level_stats import Measure, measure
from shiny_egg.nicknames import long_name
from shiny_egg.stage_stats import Reading, read
from shiny_egg.ui.level_loader import CountAsk
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import failure_text
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.workspace import Workspace

READING = "Reading the level..."
NO_LEVEL = "No level is open."
UNREAD = "Could not read the level: {reason}"

#: What a count is of: a level, its object stream, its sprite records and
#: spriteset, ``LevelPane.picture_patches``, seed, header mode and graphics,
#: how many builds had replaced the ROM (``LevelPane.builds``), and its Sprite
#: Graphics Changers.
type CountKey = tuple[int, bytes, tuple, int, tuple, int, int, object, int, tuple]


class ReportSource(QObject):
    """The report of ``pane``'s current level, read while a view
    :meth:`watch`\\ es it."""

    #: :attr:`status` or :attr:`report` changed.
    changed = Signal()

    def __init__(self, pane: LevelPane, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pane = pane
        self._workspace: Workspace | None = None
        self._reader = Reader(self)
        #: Follows the workspace, and reads it again once a burst of staging
        #: settles.
        self._following = WorkspaceFollower(self, self.refresh)
        #: The views showing the report.
        self._watchers: set[QObject] = set()
        #: The newest reading landed, and the count each of its levels wants.
        self.reading: Reading | None = None
        self._wanted: dict[int, CountKey] = {}
        #: Each count landed, by level: what it is of, and the measure or why
        #: it failed.
        self._counts: dict[int, tuple[CountKey, Measure | str]] = {}
        #: The count asked for each level and not landed yet.
        self._asked: dict[int, CountKey] = {}
        #: What the views say over the report: what is read, or why nothing.
        self.status = NO_LEVEL
        #: The reading as shown; ``None`` while there is nothing to show.
        self.report: LevelReport | None = None
        pane.level_changed.connect(self.stale)
        pane.stages_changed.connect(self.stale)
        pane.nicknames_changed.connect(self._compose)
        loader = pane.loader
        loader.counted.connect(self._land_count)
        loader.count_failed.connect(self._land_count)
        loader.count_dropped.connect(self._count_dropped)

    # -- the views ---------------------------------------------------------------

    def watch(self, view: QObject) -> None:
        """``view`` shows the report: the first view reads it again, the
        others show it as it stands."""
        first = not self._watchers
        self._watchers.add(view)
        if first:
            self.refresh()

    def unwatch(self, view: QObject) -> None:
        """``view`` no longer shows the report; with none, nothing is read."""
        self._watchers.discard(view)

    @property
    def busy(self) -> bool:
        """A reading or a count asked for has not landed yet."""
        return self._reader.reading or bool(self._asked)

    # -- following ---------------------------------------------------------------

    def set_workspace(self, workspace: Workspace | None) -> None:
        """Follow ``workspace``, or none, and forget what was read of the one
        before. The pane is given the workspace after, so it is read once
        the events of the moment are handled."""
        # Cleared first, so the counts the loader drops as it forgets them,
        # still heard here, ask nothing again; and the next workspace is
        # asked afresh.
        self._asked.clear()
        self._pane.loader.forget_counts()
        self._counts.clear()
        self._wanted = {}
        self.reading = None
        self._reader.forget()
        self._following.stop()
        self._workspace = workspace
        self._following.follow(workspace, changed=self.stale)
        self._show(NO_LEVEL, None)
        self.stale()

    def stale(self) -> None:
        """What the report shows changed: it is read again once the burst
        settles, while it is watched."""
        if self._watchers:
            self._following.later()

    def refresh(self) -> None:
        """Read the level again, while watched and with a workspace: a coming
        reading is cancelled, as this one replaces it."""
        self._following.cancel()
        if not self._watchers or self._workspace is None:
            return
        self._reread()

    def built(self) -> None:
        """A build landed: a budget that waited on it is read again with the
        rest."""
        self.stale()

    def recount(self) -> None:
        """Every level is counted again, as the sprite catalog changed: the
        loader's counts are dropped and the level read again."""
        # Cleared first, as in set_workspace: the counts dropped ask nothing.
        self._asked.clear()
        self._counts.clear()
        self._pane.loader.forget_counts()
        self.refresh()

    def close(self) -> None:
        """End the reader's thread, as the main window closes the project or
        itself. A reading asked after starts it again."""
        self._following.cancel()
        self._reader.close()

    # -- reading -----------------------------------------------------------------

    def _reread(self) -> None:
        level = self._pane.level
        if level is None:
            self._reader.forget()
            self.reading = None
            self._compose()
            return
        if self.reading is None or self.reading.level_id != level:
            self._show(READING, self.report)
        view, stages = self._workspace.view(), self._pane.stage_map
        patches = self._pane.patches
        self._reader.ask(
            lambda: read(view, stages, patches, level), self._landed, self._failed
        )

    def _landed(self, reading: Reading) -> None:
        self.reading = reading
        pane = self._pane
        patches = patch_items(pane.picture_patches)
        self._wanted = {
            level: (
                level,
                stream,
                reading.levels[level].placed,
                reading.levels[level].spriteset,
                patches,
                pane.seed(level),
                reading.levels[level].mode,
                reading.levels[level].graphics,
                pane.builds,
                reading.levels[level].changers,
            )
            for level, stream in reading.streams.items()
        }
        for level, key in self._wanted.items():
            counted = self._counts.get(level)
            if counted is not None and counted[0] == key:
                # A count still asked for is of what the level no longer is:
                # landing, it would take the place of this one.
                self._asked.pop(level, None)
            elif self._asked.get(level) != key:
                self._asked[level] = key
                measured = partial(
                    measure,
                    placed=key[2],
                    spriteset=key[3],
                    mode=key[6],
                    graphics=key[7],
                    changers=key[9],
                )
                pane.ask_count(level, key[1], measured, key)
        self._compose()

    def _failed(self, error: Exception) -> None:
        self.reading = None
        self._show(UNREAD.format(reason=failure_text(error, OSError)), None)

    def _land_count(self, ask: CountAsk, result: Measure | str) -> None:
        """A count landed, or why it failed."""
        if self._asked.get(ask.level) != ask.key:
            return
        del self._asked[ask.level]
        self._counts[ask.level] = (ask.key, result)
        self._compose()

    def _count_dropped(self, ask: CountAsk) -> None:
        """A count was dropped unanswered, as a build does: it is asked again
        with the next reading."""
        if self._asked.get(ask.level) == ask.key:
            del self._asked[ask.level]
            self.stale()

    # -- the report --------------------------------------------------------------

    def _measures(self) -> tuple[dict[int, Measure], dict[int, str]]:
        """The counts landed for the reading's levels as they stand: measures,
        and why the others failed."""
        measures: dict[int, Measure] = {}
        failures: dict[int, str] = {}
        for level, key in self._wanted.items():
            counted = self._counts.get(level)
            if counted is None or counted[0] != key:
                continue
            if isinstance(counted[1], Measure):
                measures[level] = counted[1]
            else:
                failures[level] = counted[1]
        return measures, failures

    def _compose(self) -> None:
        """The reading with the counts landed, named as the pane names levels
        now. A reading not landed, or failed, keeps what is said of it."""
        pane = self._pane
        if pane.level is None:
            self._show(NO_LEVEL, None)
            return
        if self.reading is None:
            self._show(self.status, None)
            return
        measures, failures = self._measures()
        stage_map, nicknames = pane.stage_map, pane.nicknames
        report = compose(self.reading, measures, failures, stage_map, nicknames)
        self._show(long_name(stage_map, nicknames, report.reading.level_id), report)

    def _show(self, status: str, report: LevelReport | None) -> None:
        self.status = status
        self.report = report
        self.changed.emit()
