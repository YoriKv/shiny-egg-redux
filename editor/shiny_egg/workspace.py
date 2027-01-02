"""The open project and the changes to it not yet saved.

A :class:`Workspace` holds the **pending changes** as overlay files and the
editor's own (:data:`shiny_egg.project.Changes`): an editor stages into it,
reads a file as Save would leave it, and Save writes some or all of it. Three
kinds of listener hear of it, as plain callables: the pending set changed,
something the ROM is built from changed on disk, and a save succeeded; each
subscription answers the callable that ends it. Each notice finds the
workspace and the disk as they now are: a save tells the disk's listeners,
then the pending set's, then the save's.
It also holds the project's undo history and the clock every level's
history ticks by (:mod:`shiny_egg.project_history`), which a save leaves
alone.

What is read off the UI thread reads a :class:`WorkspaceView`, the project
and a copy of the pending changes as they stood when it was taken: the
workspace itself is changed on the UI thread.

``docs/editor/project-overlay.md`` "Saving" is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Protocol, Self

from shiny_egg.history import Clock
from shiny_egg.project import Project, ProjectError
from shiny_egg.project_history import ProjectHistory, stock


def _as_saved(
    project: Project, pending: Mapping[Path, bytes | None], relative: Path
) -> bytes:
    """An overlay file as Save would leave it: the bytes held for it, the
    stock file when it waits to be put back, or what the project has on
    disk."""
    if relative not in pending:
        return project.read(relative)
    held = pending[relative]
    return project.stock(relative) if held is None else held


def _holds(
    project: Project, pending: Mapping[Path, bytes | None], relative: Path
) -> bool:
    """The project holds a copy of the file as Save would leave it."""
    if relative in pending:
        return pending[relative] is not None
    return project.kept(relative).is_file()


class Reads(Protocol):
    """What reads a project as Save would leave it: a :class:`Workspace`, or
    its :class:`WorkspaceView` off the UI thread."""

    @property
    def project(self) -> Project: ...

    def pending(self, relative: Path) -> bool: ...

    def read_file(self, relative: Path) -> bytes: ...

    def holds(self, relative: Path) -> bool: ...


@dataclass(frozen=True, eq=False)
class WorkspaceView:
    """A workspace as it stood when taken, read as the workspace is read.
    Nothing changes it, so another thread may read it."""

    project: Project
    #: A copy of the pending changes.
    changes: Mapping[Path, bytes | None]

    @classmethod
    def of(cls, project: Project, pending: Mapping[Path, bytes | None]) -> Self:
        """``project`` with a copy of ``pending``, the changes not saved."""
        return cls(project, MappingProxyType(dict(pending)))

    def pending(self, relative: Path) -> bool:
        """A change to the file at ``relative`` was held."""
        return relative in self.changes

    def read_file(self, relative: Path) -> bytes:
        """An overlay file as Save would have left it when this was taken."""
        return _as_saved(self.project, self.changes, relative)

    def holds(self, relative: Path) -> bool:
        """The overlay would have held a copy of the file after Save."""
        return _holds(self.project, self.changes, relative)


def saved(project: Project) -> WorkspaceView:
    """``project`` as it is saved, with nothing pending: what reads the disk
    alone, as a build does."""
    return WorkspaceView.of(project, {})


class Workspace:
    """The open project and the changes to it not yet saved."""

    def __init__(self, project: Project) -> None:
        self._project = project
        self._pending: dict[Path, bytes | None] = {}
        #: Each pending file's bytes on disk, read when first compared and
        #: kept until the disk changes (:meth:`inputs_changed`).
        self._on_disk: dict[Path, bytes] = {}
        self._changed: list[Callable[[], None]] = []
        self._inputs: list[Callable[[], None]] = []
        self._saved: list[Callable[[], None]] = []
        #: Raised before the listeners of either kind of change are told:
        #: what is derived from the files as Save would leave them is kept
        #: by it, whatever the listeners' order.
        self.revision = 0
        #: What every history of this project ticks by, and the project's own.
        self.clock = Clock()
        self.history = ProjectHistory(self.clock)

    @property
    def project(self) -> Project:
        return self._project

    @property
    def unsaved(self) -> bool:
        """Any change is pending."""
        return bool(self._pending)

    def unsaved_file(self, relative: Path) -> bool:
        """The file at ``relative`` as Save would leave it differs from the
        one on disk."""
        if relative not in self._pending:
            return False
        if relative not in self._on_disk:
            self._on_disk[relative] = self._project.read(relative)
        return self.read_file(relative) != self._on_disk[relative]

    def pending(self, relative: Path) -> bool:
        """A change to the file at ``relative`` is held."""
        return relative in self._pending

    def read_file(self, relative: Path) -> bytes:
        """An overlay file as Save would leave it: the bytes held for it, the
        stock file when it waits to be put back, or what the project has on
        disk."""
        return _as_saved(self._project, self._pending, relative)

    def holds(self, relative: Path) -> bool:
        """The overlay holds a copy of the file as Save would leave it: one
        is staged, or none is staged and one is on disk."""
        return _holds(self._project, self._pending, relative)

    def view(self) -> WorkspaceView:
        """The workspace as it stands, for a reading off the UI thread."""
        return WorkspaceView.of(self._project, self._pending)

    def stage(self, relative: Path, data: bytes | None) -> None:
        """Hold a change to one overlay file until Save: its new bytes, or
        ``None`` to put the stock file back."""
        self._pending[relative] = data
        self._tell(self._changed)

    def unstage(self, relative: Path) -> None:
        """Hold no change to an overlay file: it is as it was saved."""
        if relative in self._pending:
            del self._pending[relative]
            self._tell(self._changed)

    def put(self, relative: Path, data: bytes) -> None:
        """Make the file at ``relative`` read as ``data``: the stock file put
        back when ``data`` is it, no change held when it is what is saved,
        else ``data`` staged."""
        project = self._project
        if data == stock(project, relative):
            if project.kept(relative).is_file():
                self.stage(relative, None)
            else:
                self.unstage(relative)
        elif project.read(relative) == data:
            self.unstage(relative)
        else:
            self.stage(relative, data)

    def save(self, paths: Iterable[Path] | None = None) -> None:
        """Write the pending changes, or only those of ``paths``, and hold
        them no longer. A :class:`ProjectError` or ``OSError`` leaves them
        pending. The disk's listeners are told first, so a pending-set
        listener finds every cache of the disk already dropped; the save's
        last."""
        chosen = (
            dict(self._pending)
            if paths is None
            else {relative: self._pending[relative] for relative in paths}
        )
        self._project.save(chosen)
        for relative in chosen:
            del self._pending[relative]
        self.inputs_changed()
        self._tell(self._changed)
        for listener in tuple(self._saved):
            listener()

    def save_staged(self, paths: Iterable[Path], stage: Callable[[], None]) -> None:
        """A window's own Save of a document: ``stage``, which stages
        changes to ``paths`` alone, then those of ``paths`` it left pending
        written. A :class:`ProjectError` or ``OSError`` puts the pending
        changes of ``paths`` back as they stood before ``stage`` and is
        raised."""
        paths = tuple(paths)
        before = {
            relative: self._pending[relative]
            for relative in paths
            if relative in self._pending
        }
        try:
            stage()
            written = [relative for relative in paths if relative in self._pending]
            if written:
                self.save(written)
        except ProjectError, OSError:
            for relative in paths:
                if relative in before:
                    self._pending[relative] = before[relative]
                else:
                    self._pending.pop(relative, None)
            self._tell(self._changed)
            raise

    def inputs_changed(self) -> None:
        """Something the ROM is built from changed on disk: a save says so
        itself, anything else that writes the project calls this."""
        self._on_disk.clear()
        self._tell(self._inputs)

    def on_changed(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` whenever the pending changes change; the
        callable answered stops it."""
        return self._listen(self._changed, listener)

    def on_inputs_changed(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` whenever :meth:`inputs_changed` is; the callable
        answered stops it."""
        return self._listen(self._inputs, listener)

    def on_saved(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` after every :meth:`save` that succeeds; the
        callable answered stops it."""
        return self._listen(self._saved, listener)

    @staticmethod
    def _listen(
        listeners: list[Callable[[], None]], listener: Callable[[], None]
    ) -> Callable[[], None]:
        listeners.append(listener)
        return lambda: listeners.remove(listener)

    def _tell(self, listeners: list[Callable[[], None]]) -> None:
        self.revision += 1
        # A copy: a listener may stop another as it is told.
        for listener in tuple(listeners):
            listener()
