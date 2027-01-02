"""The project's own undo history: changes made to levels from outside their
tabs.

Deleting and restoring levels (:mod:`shiny_egg.level_usage`) is a
:class:`FilesChange`, each file's content before and after; an arrival
marker's edit of a warp in another level is a :class:`LandingChange`, the
exit before and after; a BG scroll setting's nickname, in ``project.json``, is
a :class:`ScrollNicknameChange`. Each is recorded by content, so it outlives a
save, and is applied only while what it starts from is still there. A
:class:`TypingMarker` is a field's refused text: a step that changes no file,
whose undo puts the field back, removed with no trace when the text goes. The
:class:`ProjectHistory` shares the workspace's :class:`~shiny_egg.history.Clock`
with every tab's history, so one Undo walks both newest first; an editor's
staged files become one step through :func:`record_files`.
``docs/editor/editing.md`` "Undo" is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from shiny_egg.history import Clock, History
from shiny_egg.levels import level_files
from shiny_egg.objects import ScreenExit
from shiny_egg.project import Project, nickname

if TYPE_CHECKING:
    from shiny_egg.workspace import Workspace


class FileContent(NamedTuple):
    """An overlay file's content as Save would leave it, before and after:
    ``None`` for no file, which only a file with no stock one can be (an
    added graphics file, :func:`content`)."""

    path: Path
    before: bytes | None
    after: bytes | None


@dataclass(frozen=True)
class FilesChange:
    """Overlay files rewritten, and the levels they are of."""

    files: tuple[FileContent, ...]
    levels: tuple[int, ...]

    def inverse(self) -> FilesChange:
        return FilesChange(
            tuple(FileContent(f.path, f.after, f.before) for f in self.files),
            self.levels,
        )

    def moved(self, read: Callable[[Path], bytes]) -> Moved:
        """What keeps the change from being made, the files as ``read``
        gives them (a :class:`FileNotFoundError` for no file): each file
        that no longer reads as it did before, and the levels of
        :attr:`levels` those are files of, in order. Nothing moved, it can
        be made."""
        paths = tuple(
            item.path for item in self.files if _read(read, item.path) != item.before
        )
        levels = tuple(
            sorted(
                {
                    level
                    for level in self.levels
                    if any(path in level_files(level) for path in paths)
                }
            )
        )
        return Moved(paths, levels)


class Moved(NamedTuple):
    """The files a :class:`FilesChange` finds otherwise than it left them,
    and the levels among its own they are files of; a file of no level, as
    the palettes' ``MasterPalette.asm``, is in :attr:`paths` alone."""

    paths: tuple[Path, ...]
    levels: tuple[int, ...]


@dataclass(frozen=True)
class LandingChange:
    """The exit ``before`` of ``level`` made ``after``, on the same screen:
    a warp's landing or arrival state."""

    level: int
    before: ScreenExit
    after: ScreenExit

    def __post_init__(self) -> None:
        if self.before.screen != self.after.screen:
            raise ValueError(f"a landing change keeps its exit on {self.before}")

    def inverse(self) -> LandingChange:
        return LandingChange(self.level, self.after, self.before)


@dataclass(frozen=True)
class ScrollNicknameChange:
    """BG scroll setting ``setting``'s nickname ``before`` made ``after``,
    ``""`` for none. It is written to ``project.json`` as it is made, undone
    and redone, so it leaves nothing for Save."""

    setting: int
    before: str
    after: str

    def inverse(self) -> ScrollNicknameChange:
        return ScrollNicknameChange(self.setting, self.after, self.before)

    def applies(self, project: Project) -> bool:
        """Whether the setting still has the nickname the change starts
        from."""
        return project.scroll_nicknames.get(self.setting, "") == self.before

    def apply(self, project: Project) -> None:
        project.set_scroll_nickname(self.setting, self.after)


@dataclass(frozen=True, eq=False)
class TypingMarker:
    """Text left in a window's ``field`` that was refused, so not kept: a
    step that changes no file and makes nothing pending. Undoing it removes
    it, and its window puts the field back to what the document holds; the
    window removes it, from wherever it sits, when the text goes. Compared
    by identity: each refusal is its own."""

    field: str

    def inverse(self) -> TypingMarker:
        return self


type Change = FilesChange | LandingChange | ScrollNicknameChange | TypingMarker


class ProjectHistory:
    """Undo and redo of :data:`Change` records. Its document is the tuple of
    changes applied that can still be undone: committing one appends it, so
    the last is what the next undo crosses."""

    def __init__(self, clock: Clock) -> None:
        self._history: History[tuple[Change, ...]] = History((), clock)
        self._changed: list[Callable[[], None]] = []

    @property
    def can_undo(self) -> bool:
        return self._history.can_undo

    @property
    def can_redo(self) -> bool:
        return self._history.can_redo

    @property
    def undo_label(self) -> str:
        return self._history.undo_label

    @property
    def redo_label(self) -> str:
        return self._history.redo_label

    @property
    def undo_at(self) -> int | None:
        return self._history.undo_at

    @property
    def redo_at(self) -> int | None:
        return self._history.redo_at

    def record(self, change: Change, label: str) -> None:
        """``change``, already made, as the step ``label``."""
        self._history.commit((*self._history.document, change), label)
        self._tell()

    def peek_undo(self) -> Change:
        """The change the next :meth:`undo` crosses: its inverse is what to
        apply."""
        return self._history.document[-1]

    def peek_redo(self) -> Change:
        """The change the next :meth:`redo` crosses, to apply as it is."""
        return self._history.redone[-1]

    def undo(self) -> str:
        """Step back over the change :meth:`peek_undo` gave, applied by the
        caller; the step's label. A :class:`TypingMarker` is removed, with
        nothing to redo."""
        change = self.peek_undo()
        if isinstance(change, TypingMarker):
            label = self.undo_label
            self.remove(change)
            return label
        label = self._history.undo()
        self._tell()
        return label

    def holds(self, marker: TypingMarker) -> bool:
        """Whether ``marker`` is a step the history can still undo."""
        return any(change is marker for change in self._history.document)

    def remove(self, marker: TypingMarker) -> None:
        """Take ``marker``'s step out from wherever it sits, the steps
        before and after it kept in order and redo untouched. Markers are
        only ever behind the present: undoing one removes it."""
        changes = self._history.document
        at = next(index for index, change in enumerate(changes) if change is marker)
        self._history.rewrite(
            lambda held: tuple(change for change in held if change is not marker)
        )
        # Each change after the marker is one newer step; an old step past
        # the history's depth is no longer there to drop.
        back = len(changes) - 1 - at
        if back < self._history.depth:
            self._history.drop(back)
        self._tell()

    def redo(self) -> str:
        label = self._history.redo()
        self._tell()
        return label

    def discard_undo(self) -> None:
        """Drop the step the next undo would cross: its change stays made,
        and can no longer be undone."""
        self._history.discard_undo()
        self._history.amend(self._history.document[:-1])
        self._tell()

    def discard_redo(self) -> None:
        self._history.discard_redo()
        self._tell()

    def on_changed(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` whenever a step is recorded, crossed or
        dropped; what to call to stop."""
        self._changed.append(listener)
        return lambda: self._changed.remove(listener)

    def _tell(self) -> None:
        for listener in self._changed:
            listener()


def stock(project: Project, relative: Path) -> bytes | None:
    """The stock file of an overlay path or an editor file
    (:meth:`Project.stock <shiny_egg.project.Project.stock>`), or ``None``
    for none."""
    try:
        return project.stock(relative)
    except FileNotFoundError:
        return None


def apply_files(workspace: Workspace, change: FilesChange) -> None:
    """Make ``change`` in ``workspace``'s files: each put as it leaves it
    (:func:`put_content`). An undo applies :meth:`ProjectHistory.peek_undo`'s
    inverse, a redo :meth:`ProjectHistory.peek_redo`, then crosses the
    step."""
    for item in change.files:
        put_content(workspace, item.path, item.after)


def content(workspace: Workspace, path: Path) -> bytes | None:
    """The file at ``path`` as Save would leave it, ``None`` for no file: a
    file with no stock one that the overlay does not hold."""
    return _read(workspace.read_file, path)


def _read(read: Callable[[Path], bytes], path: Path) -> bytes | None:
    try:
        return read(path)
    except FileNotFoundError:
        return None


def put_content(workspace: Workspace, path: Path, data: bytes | None) -> None:
    """Make the file at ``path`` read as ``data``, :meth:`Workspace.put
    <shiny_egg.workspace.Workspace.put>` for a file with a stock one; for
    one without, ``None`` is no file, and a change is held only where it
    differs from the disk."""
    project = workspace.project
    if stock(project, path) is not None:
        if data is None:
            raise ValueError(f"{path.as_posix()} has a stock file; it is never gone")
        workspace.put(path, data)
        return
    kept = project.kept(path)
    if data == (kept.read_bytes() if kept.is_file() else None):
        workspace.unstage(path)
    else:
        workspace.stage(path, data)


def record_files(
    workspace: Workspace,
    before: Mapping[Path, bytes | None],
    label: str,
    levels: Iterable[int] = (),
) -> None:
    """One step called ``label`` of the files that read otherwise than
    ``before``, each file's content before the edit (:func:`content`, so
    ``None`` for no file); none when none does. ``levels`` are the levels
    whose files are among them, whose open tabs an undo or a redo makes
    anew (``LevelPane.follow_files``)."""
    files = tuple(
        FileContent(path, data, after)
        for path, data in before.items()
        if (after := content(workspace, path)) != data
    )
    if files:
        workspace.history.record(FilesChange(files, tuple(levels)), label)


def edit_files(workspace: Workspace, changes: Mapping[Path, str], label: str) -> None:
    """Stage ``changes`` in ``workspace`` as one undo step called ``label``;
    none when no file reads otherwise."""
    before = {path: workspace.read_file(path) for path in changes}
    for path, text in changes.items():
        workspace.put(path, text.encode("utf-8"))
    record_files(workspace, before, label)


def nickname_scroll(workspace: Workspace, setting: int, text: str, label: str) -> None:
    """Make ``text`` BG scroll setting ``setting``'s nickname, blank for none,
    as one undo step called ``label``; none when it has it already."""
    project = workspace.project
    change = ScrollNicknameChange(
        setting, project.scroll_nicknames.get(setting, ""), nickname(text)
    )
    if change.before != change.after:
        change.apply(project)
        workspace.history.record(change, label)
