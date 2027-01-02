"""The current level read off the pane, and what every window drawn in its
colors does with them. The current level is the currently open one: the
level in the pane's current tab.

:func:`level_current` is that level as a
:class:`~shiny_egg.level_colors.LevelCurrent`, its CGRAM as the tab's capture
has it, each color the blob's where :func:`shiny_egg.palettes.level_swatches`
traces it, headed as :func:`shiny_egg.nicknames.heading` heads it.
:class:`ColorFollower` follows a workspace and the pane, reads both again
once a burst of staging has settled, the level changed or a nickname did,
shows the note about unreadable sources, and tells its window.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QMetaObject, QObject
from PySide6.QtWidgets import QLabel

from shiny_egg import nicknames, palettes, raster
from shiny_egg.header import fields
from shiny_egg.level_colors import LevelCurrent, WorkspaceColors
from shiny_egg.level_settings import shown_graphics, shown_tilemaps
from shiny_egg.preview import PALETTE_BLOB
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.workspace import Workspace


def level_current(
    pane: LevelPane, colors: WorkspaceColors, workspace: Workspace | None
) -> LevelCurrent | None:
    """The pane's current tab's level, its graphics and tilemaps settings as
    ``workspace`` holds them, or ``None`` with no tab or one whose level is
    not read yet: a tab just opened is current before its first load reads
    it, and the picture's landing announces the level again."""
    tab = pane.tab
    document = None if tab is None else tab.editor.document
    if document is None:
        return None
    stages = pane.stage_map
    world = stages.world_of(tab.level)
    snapshot = tab.snapshot
    words = offsets = None
    if snapshot is not None:
        cgram = snapshot.cgram
        words = raster.words(cgram)
        offsets = (None,) * len(words)
        captured = pane.drawn_data(tab.level, PALETTE_BLOB)
        if captured is not None and colors.tables is not None:
            swatches = palettes.level_swatches(
                document.header,
                document.header_bits,
                world,
                captured,
                cgram,
                colors.blob,
                colors.tables,
                {},
            )
            words = tuple(swatch.word for swatch in swatches)
            offsets = tuple(swatch.offset for swatch in swatches)
    return LevelCurrent(
        tab.level,
        nicknames.heading(stages, pane.nicknames, tab.level),
        tuple(fields(document.header, document.header_bits)),
        world,
        words,
        offsets,
        shown_graphics(workspace, tab.level),
        shown_tilemaps(workspace, tab.level),
    )


class ColorFollower(QObject):
    """The palette sources and the current level for one window, read again
    as its workspace and the pane change.

    A workspace change calls ``heard`` (given to :meth:`follow`) immediately and
    starts a single-shot 0 ms timer, so a burst of staging is read once; the
    pane's level switch and a nickname set or removed read immediately. The
    pane is heard only while a workspace is followed. Any of them reads
    nothing while ``active()`` is false (the window hidden, or nothing open
    in it), and otherwise calls ``changed(moved)`` after the read, ``moved``
    saying whether the blob, the problem or the current level differ from
    before it. Each read sets ``note``'s text and shows it only with a
    problem.
    """

    def __init__(
        self,
        pane: LevelPane,
        note: QLabel,
        changed: Callable[[bool], None],
        active: Callable[[], bool],
        parent: QObject,
    ) -> None:
        super().__init__(parent)
        self._pane = pane
        self._note = note
        self._changed = changed
        self._active = active
        self._heard: Callable[[], None] | None = None
        self._following = WorkspaceFollower(self, self._settled)
        self.workspace: Workspace | None = None
        self.colors = WorkspaceColors()
        self.level_current: LevelCurrent | None = None
        #: The pane's connections while a workspace is followed.
        self._connections: list[QMetaObject.Connection] = []

    def follow(self, workspace: Workspace, heard: Callable[[], None]) -> None:
        """Leave the workspace followed and follow ``workspace``, its colors
        read afresh at the next :meth:`read`."""
        self.leave()
        self.workspace = workspace
        self.colors.forget()
        self._heard = heard
        self._following.follow(workspace, changed=self.workspace_changed)
        pane = self._pane
        self._connections = [
            signal.connect(self._settled)
            for signal in (pane.level_changed, pane.nicknames_changed)
        ]

    def leave(self) -> None:
        """Follow no workspace, and hear nothing of the pane."""
        for connection in self._connections:
            QObject.disconnect(connection)
        self._connections = []
        self._following.stop()
        self.workspace = None
        self._heard = None

    def workspace_changed(self) -> None:
        """What a change of the workspace does: ``heard`` now, the read once
        the burst settles."""
        self._heard()
        self._following.later()

    def read(self) -> bool:
        """Read the colors and the current level now and show the note;
        whether they moved."""
        colors = self.colors
        before = (colors.blob, colors.problem, self.level_current)
        colors.read(self.workspace)
        self.level_current = level_current(self._pane, colors, self.workspace)
        self._note.setText(colors.note)
        self._note.setVisible(bool(colors.problem))
        return (colors.blob, colors.problem, self.level_current) != before

    def _settled(self) -> None:
        if not self._active():
            return
        self._following.cancel()
        self._changed(self.read())
