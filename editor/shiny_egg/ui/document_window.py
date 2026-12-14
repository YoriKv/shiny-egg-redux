"""The editor window's base (:class:`~shiny_egg.ui.editor_window.EditorWindow`):
a non-modal window holding documents of its own, with its own undo and its
own Save.

:class:`DocumentWindow` registers the window's keys
(:func:`~shiny_egg.ui.keys.window_keys`), makes the Undo and Redo
buttons and the Save button left of Close, keeps them with the title's
modified marker as the history stands, writes through
:meth:`~shiny_egg.workspace.Workspace.save_staged` saying a failure in a box,
shows the level pane's standing asset refusal above the foot while it follows
a workspace (:meth:`DocumentWindow._refusal_line`), so a save past the
streams' room is said where it was made, and reads the workspace through the subclass's
:class:`~shiny_egg.ui.level_current.ColorFollower` (``self._follower``).
Everything else -- opening, saving's staging, settling, the workspace
followed -- is the editor window's own. ``docs/editor/tilemap-editor.md`` is
the design.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QMetaObject, QObject, Qt
from PySide6.QtGui import QAction, QPalette
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QWidget

from shiny_egg.level_colors import LevelCurrent, WorkspaceColors
from shiny_egg.project import Project, ProjectError
from shiny_egg.ui.keys import Keys, window_keys
from shiny_egg.ui.level_current import ColorFollower
from shiny_egg.ui.messages import (
    Choice,
    ask_to_save,
    close_box,
    note,
    push_button,
    warn,
)
from shiny_egg.ui.preview_set import PreviewSet
from shiny_egg.ui.theme import follow_theme, paint_error
from shiny_egg.workspace import Workspace

#: The refusal line: the level pane's asset set refused, by a save in this
#: window or in any other.
REFUSED = (
    "The project's edited graphics and tilemaps are not shown on the level or "
    "in a test run, and a build refuses them: {reason}"
)


class History(Protocol):
    """What the buttons read of an undo history."""

    @property
    def can_undo(self) -> bool: ...

    @property
    def can_redo(self) -> bool: ...

    @property
    def undo_label(self) -> str: ...

    @property
    def redo_label(self) -> str: ...


class DocumentWindow(QDialog):
    """A non-modal editor window over a document of its own. A subclass sets
    ``self._follower`` and ``self.said`` and defines ``undo``, ``redo``,
    ``save`` and ``settle``."""

    _follower: ColorFollower
    said: QLabel

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setModal(False)
        #: The window's own Save is under way: the workspace changes it
        #: makes are not heard as changes underneath.
        self._saving = False
        self.key_actions: dict[str, QAction] = {}

    def _window_keys(
        self, keys: Iterable[tuple[str, Keys, Callable[[], None]]]
    ) -> None:
        """Register each ``(text, keys, slot)`` as a window shortcut, in
        :attr:`key_actions` under each of its keys."""
        self.key_actions.update(window_keys(self, keys))

    def _history_buttons(self) -> tuple[QPushButton, QPushButton]:
        """The Undo and Redo buttons, for the subclass to lay out."""
        self.undo_button = _quiet(push_button("&Undo", self.undo))
        self.redo_button = _quiet(push_button("&Redo", self.redo))
        return self.undo_button, self.redo_button

    def _refusal_line(self, previews: PreviewSet) -> QLabel:
        """The line above the foot saying ``previews``' asset refusal in the
        error's ink, shown while it stands; heard from
        :meth:`_hear_refusal` to :meth:`_stop_refusal`."""
        self._previews = previews
        self._refusal: QMetaObject.Connection | None = None
        self.refusal_line = note()
        # Parented before it is shown, which would make it a window.
        self.refusal_line.setParent(self)
        self.refusal_line.setForegroundRole(QPalette.ColorRole.WindowText)
        follow_theme(self, lambda: paint_error(self.refusal_line, True))
        paint_error(self.refusal_line, True)
        self._show_refusal(previews.asset_refusal)
        return self.refusal_line

    def _hear_refusal(self) -> None:
        """Show the refusal standing now, and follow it."""
        self._refusal = self._previews.refusal_changed.connect(self._show_refusal)
        self._show_refusal(self._previews.asset_refusal)

    def _stop_refusal(self) -> None:
        """Stop following the refusal: a closed window hears nothing."""
        if self._refusal is not None:
            QObject.disconnect(self._refusal)
            self._refusal = None

    def _show_refusal(self, reason: str) -> None:
        self.refusal_line.setText(REFUSED.format(reason=reason) if reason else "")
        self.refusal_line.setVisible(bool(reason))

    def _closing_row(self, save_tip: str) -> QHBoxLayout:
        """The window's foot: the Save button left of Close."""
        self.save_button = _quiet(push_button("&Save", self.save, save_tip))
        self.save_button.setEnabled(False)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.save_button)
        row.addWidget(close_box(self))
        return row

    def _sync_history(self, history: History, unsaved: bool) -> None:
        """The buttons, their steps as tooltips, and the title's modified
        marker, as ``history`` and the document stand."""
        self.undo_button.setEnabled(history.can_undo)
        self.redo_button.setEnabled(history.can_redo)
        self.undo_button.setToolTip(
            f"Undo {history.undo_label}" if history.can_undo else ""
        )
        self.redo_button.setToolTip(
            f"Redo {history.redo_label}" if history.can_redo else ""
        )
        self.save_button.setEnabled(unsaved)
        self.setWindowModified(unsaved)

    def _save_staged(
        self, paths: Iterable[Path], stage: Callable[[], None], names: str
    ) -> bool:
        """Write ``paths`` once ``stage`` has staged them. ``False``, having
        said why in a box once the save is over, when they could not be."""
        failure = None
        self._saving = True
        try:
            self._workspace.save_staged(paths, stage)
        except (ProjectError, OSError) as error:
            failure = str(error)
        finally:
            self._saving = False
        if failure is not None:
            self._warn(f"{names} could not be saved.", failure)
            return False
        return True

    @property
    def _workspace(self) -> Workspace | None:
        return self._follower.workspace

    @property
    def _colors(self) -> WorkspaceColors:
        return self._follower.colors

    @property
    def _level_current(self) -> LevelCurrent | None:
        return self._follower.level_current

    @property
    def project(self) -> Project:
        return self._workspace.project

    def reject(self) -> None:  # noqa: D102 - Qt override: Close and the close box
        if self.settle():
            super().reject()

    def _say(self, text: str) -> None:
        self.said.setText(text)

    # -- modals, one method each so tests can replace them ---------------------

    def _warn(self, message: str, detail: str) -> None:
        warn(self, message, detail)

    def _ask_to_save(self, message: str, detail: str) -> Choice:
        return ask_to_save(self, message, detail)


def _quiet(button: QPushButton) -> QPushButton:
    """``button``, never taking the focus."""
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return button
