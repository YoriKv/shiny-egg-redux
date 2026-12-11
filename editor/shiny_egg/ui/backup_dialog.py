"""Automatic project backups in the window: the timer, the backup taken off
the UI thread, and File > Backup Settings.

The model, which files and when one is kept, is :mod:`shiny_egg.backup`.
The preferences are the person's, so they live in the preference store;
:func:`preferences` is how they are read. ``docs/editor/backups.md`` is the
design.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, backup
from shiny_egg.backup import Preferences, Taken
from shiny_egg.project import Project
from shiny_egg.ui.messages import (
    button_row,
    failure_text,
    note,
    ok_cancel_box,
    push_button,
    show_folder,
    warn,
)
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.settings import (
    load_bool_setting,
    load_int_setting,
    save_bool_setting,
    save_int_setting,
)
from shiny_egg.workspace import Workspace

TITLE = "Backup Settings"

ENABLED_KEY = "backups/enabled"
INTERVAL_KEY = "backups/interval"
KEEP_KEY = "backups/keep"


def preferences() -> Preferences:
    """The stored preferences, the defaults where a value is absent."""
    shipped = Preferences()
    return Preferences.read(
        load_bool_setting(ENABLED_KEY, shipped.enabled),
        load_int_setting(INTERVAL_KEY, shipped.interval),
        load_int_setting(KEEP_KEY, shipped.keep),
    )


def save(chosen: Preferences) -> None:
    save_bool_setting(ENABLED_KEY, chosen.enabled)
    save_int_setting(INTERVAL_KEY, chosen.interval)
    save_int_setting(KEEP_KEY, chosen.keep)


class Backups(QObject):
    """Backs up the workspace followed every interval while backups are on,
    on a reader's thread. A tick whose content is the last backup's writes
    nothing. A backup that fails is said through :attr:`warned` and the next
    tick tries again."""

    #: A backup failed, in words for the status bar.
    warned = Signal(str)

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.tick)
        self._reader = Reader(self)
        self._workspace: Workspace | None = None
        #: The digest of the last backup's content; ``None`` until a tick
        #: has read or written one for this workspace.
        self._digest: str | None = None

    @property
    def running(self) -> bool:
        """The timer runs."""
        return self._timer.isActive()

    @property
    def reading(self) -> bool:
        """A backup is on its way."""
        return self._reader.reading

    def follow(self, workspace: Workspace) -> None:
        """Back up ``workspace``, as the preferences say."""
        self._workspace = workspace
        self._digest = None
        self.restart()

    def restart(self) -> None:
        """Run the timer afresh at the stored interval, or stop it when
        backups are off or no workspace is followed."""
        self._timer.stop()
        chosen = preferences()
        if self._workspace is not None and chosen.enabled:
            self._timer.start(chosen.interval * 60_000)

    def close(self) -> None:
        """Follow no workspace: the timer stopped, and a backup on its way
        waited for and not heard."""
        self._timer.stop()
        self._workspace = None
        self._digest = None
        self._reader.close()

    def tick(self) -> None:
        """Take a backup now, unless one is still on its way."""
        if self._workspace is None or self._reader.reading:
            return
        view = self._workspace.view()
        now = datetime.now()
        keep = timedelta(minutes=preferences().keep)
        last = self._digest
        name = view.project.name
        self._reader.ask(
            lambda: backup.take(view, now, keep, last),
            self._taken,
            lambda error: self.warned.emit(
                f"{name} could not be backed up: {failure_text(error, OSError)}"
            ),
        )

    def _taken(self, taken: Taken) -> None:
        self._digest = taken.digest


class BackupDialog(QDialog):
    """Backups on or off, how often and how long they are kept, stored on
    OK; and where ``project``'s are."""

    def __init__(self, project: Project | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {TITLE}")
        stored = preferences()
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.enabled = QCheckBox("&Back up the open project automatically")
        self.interval = QSpinBox()
        self.interval.setRange(*backup.INTERVAL_RANGE)
        self.interval.setSuffix(" min")
        self.keep = QSpinBox()
        self.keep.setRange(*backup.KEEP_RANGE)
        self.keep.setSuffix(" min")
        form.addRow(self.enabled)
        form.addRow("&Every:", self.interval)
        form.addRow("&Keep for:", self.keep)
        layout.addLayout(form)
        layout.addWidget(
            note(
                "A backup is taken only when the project changed since the last "
                "one, unsaved changes included; the newest is always kept."
            )
        )
        self.where = note()
        layout.addWidget(self.where)
        if project is None:
            self.where.setText(
                f"Each project's backups are in its own folder in "
                f"{backup.backups_root()}."
            )
            self.reveal = None
        else:
            folder = backup.backup_folder(project.name)
            count = len(backup.backups(folder))
            self.where.setText(
                f"{project.name}'s backups are in {folder}: "
                f"{count} backup{'' if count == 1 else 's'}."
            )
            self.reveal = push_button(
                "Open Backups &Folder",
                lambda: show_folder(
                    folder,
                    "backups folder",
                    lambda message, detail: warn(self, message, detail),
                ),
            )
            layout.addLayout(button_row(None, [self.reveal]))
        layout.addWidget(ok_cancel_box(self))

        self.enabled.toggled.connect(self.interval.setEnabled)
        self.enabled.toggled.connect(self.keep.setEnabled)
        self.enabled.setChecked(stored.enabled)
        self.interval.setEnabled(stored.enabled)
        self.keep.setEnabled(stored.enabled)
        self.interval.setValue(stored.interval)
        self.keep.setValue(stored.keep)

    @property
    def shown(self) -> Preferences:
        """The preferences on screen, which OK stores."""
        return Preferences(
            self.enabled.isChecked(), self.interval.value(), self.keep.value()
        )

    def accept(self) -> None:
        """Store the preferences on screen, then close."""
        save(self.shown)
        super().accept()
