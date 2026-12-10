"""Following a workspace: a window's listeners subscribed to one workspace at
a time, and the burst of changes an edit tells them coalesced.

A :class:`WorkspaceFollower` holds what each subscription of
:class:`~shiny_egg.workspace.Workspace` and its history answers, and calls it
as the window follows another workspace or none. Given ``settled``, it keeps a
single-shot, zero-interval timer that calls it once the events of the moment
are handled: an edit stages two files, and the window reads again once.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer

if TYPE_CHECKING:
    from collections.abc import Callable

    from shiny_egg.workspace import Workspace


class WorkspaceFollower(QObject):
    """One window's subscriptions to the workspace it follows, and its
    coalescing timer when given ``settled``."""

    def __init__(
        self, parent: QObject, settled: Callable[[], None] | None = None
    ) -> None:
        super().__init__(parent)
        self._stops: tuple[Callable[[], None], ...] = ()
        self._timer: QTimer | None = None
        if settled is not None:
            self._timer = QTimer(self)
            self._timer.setSingleShot(True)
            self._timer.setInterval(0)
            self._timer.timeout.connect(settled)

    def follow(
        self,
        workspace: Workspace | None,
        *,
        changed: Callable[[], None] | None = None,
        inputs_changed: Callable[[], None] | None = None,
        history_changed: Callable[[], None] | None = None,
    ) -> None:
        """Stop the listeners followed and subscribe these to ``workspace``:
        ``changed`` to its pending changes, ``inputs_changed`` to the disk,
        ``history_changed`` to its undo history. ``None`` follows nothing. A
        coming :meth:`later` still comes."""
        self._unsubscribe()
        if workspace is None:
            return
        stops = []
        if changed is not None:
            stops.append(workspace.on_changed(changed))
        if inputs_changed is not None:
            stops.append(workspace.on_inputs_changed(inputs_changed))
        if history_changed is not None:
            stops.append(workspace.history.on_changed(history_changed))
        self._stops = tuple(stops)

    def stop(self) -> None:
        """Follow nothing, and cancel a coming :meth:`later`."""
        self._unsubscribe()
        self.cancel()

    def later(self) -> None:
        """Call ``settled`` once the events of the moment are handled."""
        self._timer.start()

    def cancel(self) -> None:
        """A coming :meth:`later` does not come."""
        if self._timer is not None:
            self._timer.stop()

    @property
    def pending(self) -> bool:
        """A :meth:`later` is still to come."""
        return self._timer.isActive()

    def _unsubscribe(self) -> None:
        for stop in self._stops:
            stop()
        self._stops = ()
