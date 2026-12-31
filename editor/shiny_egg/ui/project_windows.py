"""The project windows the main window keeps: Project > Levels, Palettes,
Graphics and the others, and the two editors. Each is made the first time it
is asked for, by its class, given the workspace each time it is shown, and
closed with the project; it is kept, closed, for the next project.

:class:`ProjectWindow` is the workspace lifecycle most of them share: the
workspace followed, its changes read again once they settle while the window
shows, the signals of objects that outlive it heard only while it shows a
workspace, and the window's readers forgotten as it leaves a workspace and
closed with it. The modals it asks with are its methods, so a test
replaces them.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, TypeVar

from PySide6.QtCore import QMetaObject, QObject, SignalInstance
from PySide6.QtWidgets import QDialog, QFileDialog, QWidget

from shiny_egg import APP_NAME
from shiny_egg.ui.messages import confirm, warn
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.workspace_follower import WorkspaceFollower

if TYPE_CHECKING:
    from collections.abc import Callable

    from shiny_egg.workspace import Workspace

W = TypeVar("W", bound=QWidget)


class ProjectWindow(QDialog):
    """A non-modal window that shows the workspace it is given by
    :meth:`show_workspace` and follows its changes until it is given another
    or closes.

    A subclass names its :attr:`TITLE`, makes its readers with
    :meth:`_reader_for`, and supplies :meth:`_reread`; the other hooks do
    nothing here. It declares once, with :meth:`_listen`, the signals of
    objects that outlive it it hears: connected as it enters a workspace and
    dropped as it leaves one, so a window that left its workspace hears
    nothing."""

    TITLE: str
    #: The files :meth:`_choose_open` and :meth:`_choose_save` offer, where a
    #: window asks for one.
    FILE_FILTER: str

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {self.TITLE}")
        self.setModal(False)
        self._workspace: Workspace | None = None
        #: Every reader the window keeps: forgotten when it leaves a
        #: workspace, closed with it.
        self._readers: list[Reader] = []
        #: Follows the workspace shown, and reads it again once a burst of
        #: staging settles.
        self._following = WorkspaceFollower(self, self.refresh)
        #: The signals heard while a workspace is shown, with their slots,
        #: and their connections while it is.
        self._listened: list[tuple[SignalInstance, Callable[..., object]]] = []
        self._connections: list[QMetaObject.Connection] = []

    def _listen(self, signal: SignalInstance, slot: Callable[..., object]) -> None:
        """Hear ``signal`` in ``slot`` while a workspace is shown."""
        self._listened.append((signal, slot))

    def _reader_for(self) -> Reader:
        """A reader of the window's own, kept with the others."""
        reader = Reader(self)
        self._readers.append(reader)
        return reader

    def show_workspace(self, workspace: Workspace) -> None:
        """Show ``workspace``, following its changes until it is closed or
        given another."""
        if workspace is not self._workspace:
            self._leave()
            self._workspace = workspace
            self._entered(workspace)
            self._subscribe(workspace)
            self._connections = [
                signal.connect(slot) for signal, slot in self._listened
            ]
        self._shown()
        self.refresh()

    def stale(self) -> None:
        """What the window shows changed: it is read again once the burst
        settles, while the window shows."""
        if self.isVisible():
            self._following.later()

    def refresh(self) -> None:
        """Read the workspace again, and show it: a coming reading is
        cancelled, as this one replaces it."""
        self._following.cancel()
        self._reread()

    def built(self) -> None:
        """A build landed: the window reads again what waited on one
        (:meth:`_built`). Asked only of a window that shows a workspace
        (:meth:`ProjectWindows.shown`)."""
        self._built()

    def done(self, result: int) -> None:
        """Close, with the project or by the person, once what is pending
        is settled (a window's ``reject`` asks first): hidden, its own hide
        handlers and a field's last commit running with the workspace still
        shown; then it follows and hears nothing, forgets the workspace and
        ends its threads; then Qt's ``finished``, ``accepted`` or
        ``rejected``. It is given the workspace again as it next shows."""
        self.hide()
        self._leave()
        for reader in self._readers:
            reader.close()
        super().done(result)

    def _leave(self) -> None:
        """Stop following the workspace shown, and forget any reading of it."""
        self._leaving()
        self._following.stop()
        for connection in self._connections:
            QObject.disconnect(connection)
        self._connections = []
        self._workspace = None
        for reader in self._readers:
            reader.forget()

    # -- asking ----------------------------------------------------------------

    def _confirm(self, message: str, detail: str, action: str) -> bool:
        """Ask before going on; ``True`` for the button ``action``."""
        return confirm(self, message, detail, action)

    def _warn(self, message: str, detail: str) -> None:
        """Say that something did not work."""
        warn(self, message, detail)

    def _choose_open(self, title: str, start: Path) -> Path | None:
        """The file to read, ``None`` if canceled."""
        chosen, _ = QFileDialog.getOpenFileName(
            self, title, str(start), self.FILE_FILTER
        )
        return Path(chosen) if chosen else None

    def _choose_save(self, title: str, suggested: Path) -> Path | None:
        """Where to write, ``None`` if canceled."""
        chosen, _ = QFileDialog.getSaveFileName(
            self, title, str(suggested), self.FILE_FILTER
        )
        return Path(chosen) if chosen else None

    # -- what a window supplies and may add -------------------------------------

    def _reread(self) -> None:
        """Read the workspace again, and show it."""
        raise NotImplementedError

    def _entered(self, workspace: Workspace) -> None:
        """A new ``workspace`` is shown, before it is followed: drop what was
        read of the one before."""

    def _subscribe(self, workspace: Workspace) -> None:
        """Subscribe to ``workspace``: its pending changes make the window
        :meth:`stale`."""
        self._following.follow(workspace, changed=self.stale)

    def _shown(self) -> None:
        """What each showing reads before :meth:`refresh`."""

    def _leaving(self) -> None:
        """What leaving the workspace drops besides, while it is still
        followed."""

    def _built(self) -> None:
        """What a build landing reads again: what waited on it
        (:class:`~shiny_egg.build.UnpricedUntilBuilt`)."""


class ProjectWindows:
    """The kept windows, one of each class, in the order they were made."""

    def __init__(self, workspace: Callable[[], Workspace | None]) -> None:
        """``workspace`` answers the open project's workspace."""
        self._workspace = workspace
        self._kept: dict[type[QWidget], QWidget] = {}

    def get(self, kind: type[W]) -> W | None:
        """The kept window of ``kind``, or ``None`` if none was made."""
        return self._kept.get(kind)

    def window(self, kind: type[W], make: Callable[[], W]) -> W:
        """The kept window of ``kind``, made by ``make`` if there is none."""
        kept = self._kept.get(kind)
        if kept is None:
            kept = self._kept[kind] = make()
        return kept

    def show(self, kind: type[W], make: Callable[[], W]) -> W:
        """:meth:`window`, given the workspace (its ``show_workspace``)."""
        kept = self.window(kind, make)
        kept.show_workspace(self._workspace())
        return kept

    def shown(self, kind: type[W]) -> W | None:
        """The kept window of ``kind`` while it is shown, or ``None``: a
        closed window has left its workspace, and is told nothing until it
        is shown again and reads it."""
        kept = self._kept.get(kind)
        return kept if kept is not None and kept.isVisible() else None

    def built(self) -> None:
        """A build landed: told to every shown window
        (:meth:`ProjectWindow.built`)."""
        for kept in self._kept.values():
            if isinstance(kept, ProjectWindow) and kept.isVisible():
                kept.built()

    def close(self) -> None:
        """Close every kept window, as the project it read is replaced or
        closed."""
        for kept in self._kept.values():
            kept.close()
