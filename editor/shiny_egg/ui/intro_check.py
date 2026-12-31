"""The check of the level intro on a project's own numbers: when one of the
five settings it runs on changes, by an edit, an undo, a redo or a reset, the
canvas's emulator enters 1-1 on them (:meth:`LevelLoader.check_intro`), and a
Yoshi who misses the entrance is said, once per change.

The main window keeps it, so it hears an undo made with Project > Yoshi
closed, and answers a check that window did not wait for. It needs a built
ROM: with none, the check waits for the next build. ``docs/editor/yoshi.md``
is the design.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QObject, Signal

from shiny_egg.level_intro import (
    NEAR,
    ORIGINAL,
    Miss,
    Missed,
    changed_settings,
    intro_numbers,
)
from shiny_egg.ui.level_loader import LevelLoader
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.wording import and_list
from shiny_egg.workspace import Workspace
from shiny_egg.yoshi_modes import FILES, read, read_game
from yi_tools.yoshi_modes import YoshiModesError

MESSAGE = "Yoshi does not land at the entrance with these settings."
HOW = {
    Miss.DIED: "In 1-1 he goes off the screen and dies as the level starts.",
    Miss.AIRBORNE: "In 1-1 he is still in the air when the player gets control.",
}
AWAY = "In 1-1 he lands {pixels} pixels to the {side} of the entrance."
#: He is above or below the entrance rather than beside it.
AWAY_BESIDE = "In 1-1 he does not land on the entrance's ground."
WHY = (
    "A level entered from the world map starts with Yoshi jumping onto its "
    "entrance, so levels will start this way in the game. Changed from the "
    "original game: {settings}."
)


class IntroCheck(QObject):
    """Follows one workspace's numbers for the intro, and has ``loader``
    check them as they change."""

    #: A change misses the entrance: a message and its detail.
    missed = Signal(str, str)

    def __init__(self, loader: LevelLoader, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._loader = loader
        self._workspace: Workspace | None = None
        #: The numbers last seen, and the pending files they were read from.
        self._numbers: tuple[int, ...] | None = None
        self._files: tuple[object, ...] | None = None
        #: The numbers wait for a ROM to be checked in.
        self._owed = False
        self._following = WorkspaceFollower(self, self._look)
        loader.intro_checked.connect(self._checked)

    def follow(self, workspace: Workspace | None) -> None:
        """Check ``workspace``'s changes from now on, its numbers as they
        stand not being one; ``None`` checks nothing."""
        self._following.stop()
        self._loader.forget_intro()
        self._workspace = workspace
        self._owed = False
        self._numbers = self._files = None
        if workspace is not None:
            self._files = self._pending()
            self._numbers = self._read()
            self._following.follow(
                workspace, changed=self._following.later, inputs_changed=self._reopen
            )

    def built(self) -> None:
        """A build landed: a check that waited for a ROM is asked."""
        if self._owed:
            self._ask()

    def _pending(self) -> tuple[object, ...]:
        """What is held for the files the numbers are in, with no read of the
        disk: every edit of the project asks."""
        held = self._workspace
        return tuple(
            held.read_file(path) if held.pending(path) else None for path in FILES
        )

    def _reopen(self) -> None:
        """The files on disk may have changed."""
        self._files = None
        self._following.later()

    def _look(self) -> None:
        files = self._pending()
        if files == self._files:
            return
        self._files = files
        numbers = self._read()
        # Files that cannot be read are said by Project > Yoshi and the build.
        if numbers is None or numbers == self._numbers:
            return
        self._numbers = numbers
        self._loader.forget_intro()
        self._ask()

    def _read(self) -> tuple[int, ...] | None:
        try:
            return intro_numbers(
                read(self._workspace).default.values, read_game(self._workspace).tables
            )
        except YoshiModesError:
            return None

    def _ask(self) -> None:
        """Have the numbers checked; the original game's land."""
        self._owed = False
        if self._numbers == ORIGINAL:
            return
        project = self._workspace.project
        if project.rom.is_file():
            self._loader.check_intro(project, self._numbers)
        else:
            self._owed = True

    def _checked(self, numbers: Sequence[int], found: Missed | None) -> None:
        if found is not None:
            self.missed.emit(MESSAGE, detail(numbers, found))


def detail(numbers: Sequence[int], found: Missed) -> str:
    """What happened on ``numbers``, and which of them are the cause."""
    how = HOW.get(found.how)
    if how is None:
        side = "right" if found.right > 0 else "left"
        how = (
            AWAY.format(pixels=abs(found.right), side=side)
            if abs(found.right) > NEAR
            else AWAY_BESIDE
        )
    return f"{how}\n\n{WHY.format(settings=and_list(changed_settings(numbers)))}"
