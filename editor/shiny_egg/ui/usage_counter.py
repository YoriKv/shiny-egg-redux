"""The current level's usage as a window last counted it: which palettes
each file is drawn with in the level's picture, counted on a reader's
thread. Project > Graphics and Level > Level Graphics both keep one.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from PySide6.QtCore import QObject

from shiny_egg import graphics, graphics_source
from shiny_egg.asset_loading import Loading
from shiny_egg.graphics import GraphicsError, GraphicsFile
from shiny_egg.graphics_rows import NO_USAGE
from shiny_egg.graphics_source import Usage, VramFiles
from shiny_egg.level_colors import LevelCurrent
from shiny_egg.level_settings import Graphics
from shiny_egg.sprite_art import InEffect
from shiny_egg.sprite_regions import as_setting
from shiny_egg.ui.level_tab import LevelTab
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.workspace import WorkspaceView


class UsageCounter(QObject):
    """The current level's usage (:func:`graphics_source.level_usage`) as a
    window last counted it, and the level it was counted in.

    :meth:`later` calls the owner's ``settled`` once the events of the
    moment are handled, a picture and its art's parts arriving in bursts;
    there the owner checks its own guard and asks :meth:`count`, whose job
    runs on the owner's ``reader``. A count that lands calls ``landed`` with
    whether it moved, one that raises ``failed``. The last count stays until
    the next lands."""

    def __init__(
        self,
        parent: QObject,
        reader: Reader,
        settled: Callable[[], None],
        landed: Callable[[bool], None],
        failed: Callable[[Exception], None],
    ) -> None:
        super().__init__(parent)
        self._reader = reader
        self._timer = WorkspaceFollower(self, settled)
        self._landed = landed
        self._failed = failed
        self._counted: tuple[int, Usage] | None = None

    def later(self) -> None:
        """Call ``settled`` once the events of the moment are handled."""
        self._timer.later()

    @property
    def pending(self) -> bool:
        """A :meth:`later` is still to come."""
        return self._timer.pending

    def count(self, level: int, job: Callable[[], Usage]) -> None:
        """Run ``job``, a count of ``level`` (:func:`usage_job`), on the
        reader."""
        self._reader.ask(job, lambda found: self._land(level, found), self._failed)

    def _land(self, level: int, found: Usage) -> None:
        counted = (level, found)
        moved = counted != self._counted
        self._counted = counted
        self._landed(moved)

    @property
    def level(self) -> int | None:
        """The level the usage was counted in; ``None`` before a count."""
        return None if self._counted is None else self._counted[0]

    def used(self, file: GraphicsFile, level: int | None) -> Mapping[int, int]:
        """The palettes ``file`` is drawn with in ``level``; none where the
        count is of another level."""
        if self._counted is None or self._counted[0] != level:
            return NO_USAGE
        return self._counted[1].get(file, NO_USAGE)

    def forget(self) -> None:
        """Drop the count, as for another workspace."""
        self._counted = None


def usage_job(
    tab: LevelTab,
    current: LevelCurrent,
    files: Sequence[GraphicsFile],
    read: Loading,
    view: WorkspaceView,
    changed: Mapping[int, InEffect],
) -> Callable[[], Usage]:
    """The count of the current level's usage for a reader's thread: its
    characters gathered here, from ``tab``'s picture of ``current``, and their
    files found there in ``files`` as ``view`` reads them, those of a sprite
    past a Sprite Graphics Changer in its files too, ``changed``
    (:meth:`~shiny_egg.ui.level_pane.LevelPane.past_changers`)."""
    characters = graphics_source.level_characters(
        tab.snapshot, tab.editor.document, tab.editor.art_plan.art
    )

    def vram(graphics: Graphics | None) -> VramFiles:
        return VramFiles.of_level(
            files, read, current.fields, current.world, graphics=graphics
        )

    return lambda: graphics_source.usage(
        characters,
        vram(current.graphics),
        lambda file: _raw_or_nothing(view, file),
        [
            vram(as_setting(current.graphics, six))
            for six in sorted({one.files for one in changed.values()})
        ],
    )


def _raw_or_nothing(view: WorkspaceView, file: GraphicsFile) -> bytes:
    """``file``'s bytes as ``view`` reads them; none for one it cannot read,
    which the list says is unreadable, so no character counts for it."""
    try:
        return graphics.raw(view, file)
    except GraphicsError:
        return b""
