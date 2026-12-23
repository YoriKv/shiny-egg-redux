"""Automatic project backups in the window: the short-term ones on a timer,
the long-term ones when the project is saved or opened, both taken off the UI
thread, and File > Backup Settings.

The model, which files, when a backup is due and which are kept, is
:mod:`shiny_egg.backup`. The preferences are the person's, so they live in
the preference store; :func:`preferences` is how they are read.
``docs/editor/backups.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, backup
from shiny_egg.backup import Preferences, Term
from shiny_egg.project import Project
from shiny_egg.ui.messages import (
    SettingsDialog,
    button_row,
    failure_text,
    note,
    push_button,
    section,
    settings_box,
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
from shiny_egg.workspace import Workspace, WorkspaceView, saved

TITLE = "Backup Settings"

ENABLED_KEY = "backups/enabled"
SHORT_INTERVAL_KEY = "backups/short_interval"
SHORT_COUNT_KEY = "backups/short_count"
LONG_INTERVAL_KEY = "backups/long_interval"
LONG_COUNT_KEY = "backups/long_count"

NOTE = (
    "A short-term backup is made on a timer and includes unsaved changes. A "
    "long-term backup is made from the saved project, when it is saved or "
    "opened. Each is made only if the project has changed since that kind's "
    "last backup."
)


def preferences() -> Preferences:
    """The stored preferences, the defaults where a value is absent."""
    shipped = Preferences()
    return Preferences.read(
        load_bool_setting(ENABLED_KEY, shipped.enabled),
        load_int_setting(SHORT_INTERVAL_KEY, shipped.short_interval),
        load_int_setting(SHORT_COUNT_KEY, shipped.short_count),
        load_int_setting(LONG_INTERVAL_KEY, shipped.long_interval),
        load_int_setting(LONG_COUNT_KEY, shipped.long_count),
    )


def save(chosen: Preferences) -> None:
    save_bool_setting(ENABLED_KEY, chosen.enabled)
    save_int_setting(SHORT_INTERVAL_KEY, chosen.short_interval)
    save_int_setting(SHORT_COUNT_KEY, chosen.short_count)
    save_int_setting(LONG_INTERVAL_KEY, chosen.long_interval)
    save_int_setting(LONG_COUNT_KEY, chosen.long_count)


class Backups(QObject):
    """Backs up the workspace followed, on a reader's thread, as the stored
    preferences say: in the short term every interval, unsaved changes
    included, and in the long term after each save and when it is followed,
    as saved. An asking that comes while a backup is on its way is skipped.
    A backup that fails is said through :attr:`warned`; the next asking
    tries again."""

    #: A backup failed, in words for the status bar.
    warned = Signal(str)

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.tick)
        self._reader = Reader(self)
        self._workspace: Workspace | None = None
        #: Ends the hearing of the followed workspace's saves.
        self._unfollow: Callable[[], None] | None = None

    @property
    def running(self) -> bool:
        """The short term's timer runs."""
        return self._timer.isActive()

    @property
    def reading(self) -> bool:
        """A backup is on its way."""
        return self._reader.reading

    def follow(self, workspace: Workspace) -> None:
        """Back up ``workspace`` from now on, and in the long term now."""
        self.close()
        self._workspace = workspace
        self._unfollow = workspace.on_saved(self._check_long_term)
        self.restart()
        self._check_long_term()

    def keep_before_writing(self, project: Project) -> None:
        """Follow no workspace, and take a long-term backup of ``project`` as
        saved, here and now, its interval not waited for: the editor is about
        to write to it as it opens, and the project as it was must be in a
        backup. The :meth:`follow` that comes next finds its interval not
        passed."""
        self.close()
        chosen = preferences()
        if not chosen.enabled:
            return
        try:
            backup.take(saved(project), datetime.now(), chosen.long_term, waits=False)
        except OSError as error:
            self._warn(project.name, error)

    def restart(self) -> None:
        """Run the timer afresh at the stored short-term interval, or stop it
        when backups are off or no workspace is followed."""
        self._timer.stop()
        chosen = preferences()
        if self._workspace is not None and chosen.enabled:
            self._timer.start(chosen.short_interval * 60_000)

    def close(self) -> None:
        """Follow no workspace: the timer stopped, and a backup on its way
        waited for and not heard."""
        self._timer.stop()
        if self._unfollow is not None:
            self._unfollow()
            self._unfollow = None
        self._workspace = None
        # The next backup reads and prunes the same folder, and the project
        # may be written to next.
        self._reader.wait_and_close()

    def tick(self) -> None:
        """Take a short-term backup of the workspace as Save would leave it,
        now: the timer is its interval."""
        self._take(self._workspace.view(), preferences().short_term, waits=False)

    def _check_long_term(self) -> None:
        """Take a long-term backup of the saved project, once its interval
        has passed."""
        chosen = preferences()
        if chosen.enabled:
            project = self._workspace.project
            self._take(saved(project), chosen.long_term, waits=True)

    def _take(self, view: WorkspaceView, term: Term, *, waits: bool) -> None:
        """Back ``view`` up in ``term``, unless one is still on its way."""
        if self._reader.reading:
            return
        now = datetime.now()
        name = view.project.name
        self._reader.ask(
            lambda: backup.take(view, now, term, waits=waits),
            lambda _taken: None,
            lambda error: self._warn(name, error),
        )

    def _warn(self, name: str, error: Exception) -> None:
        self.warned.emit(
            f"{name} could not be backed up: {failure_text(error, OSError)}"
        )


class BackupDialog(SettingsDialog):
    """Backups on or off, and each term's interval and count, stored on OK;
    and a way to ``project``'s folder of them."""

    def __init__(self, project: Project | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {TITLE}")
        layout = QVBoxLayout(self)
        self.enabled = QCheckBox("&Back up the open project automatically")
        layout.addWidget(self.enabled)
        self.short_interval, self.short_count = self._term(
            layout,
            "Short term",
            backup.SHORT_INTERVAL_RANGE,
            " min",
            "&Every:",
            backup.SHORT_COUNT_RANGE,
            "&Keep:",
        )
        self.long_interval, self.long_count = self._term(
            layout,
            "Long term",
            backup.LONG_INTERVAL_RANGE,
            " h",
            "E&very:",
            backup.LONG_COUNT_RANGE,
            "Kee&p:",
        )
        layout.addWidget(note(NOTE))
        if project is None:
            self.reveal = None
        else:
            folder = backup.backup_folder(project.name)
            self.reveal = push_button(
                "Open Backups &Folder",
                lambda: show_folder(
                    folder,
                    "backups folder",
                    lambda message, detail: warn(self, message, detail),
                ),
            )
            layout.addLayout(button_row(None, [self.reveal]))
        layout.addWidget(settings_box(self))

        for spin in self._spins:
            self.enabled.toggled.connect(spin.setEnabled)
        self._show(preferences())

    @staticmethod
    def _term(
        layout: QVBoxLayout,
        title: str,
        interval_range: tuple[int, int],
        unit: str,
        interval_label: str,
        count_range: tuple[int, int],
        count_label: str,
    ) -> tuple[QSpinBox, QSpinBox]:
        """A headed section of one term's interval and count."""
        form = section(layout, title)
        interval = QSpinBox()
        interval.setRange(*interval_range)
        interval.setSuffix(unit)
        count = QSpinBox()
        count.setRange(*count_range)
        count.setSuffix(" newest")
        form.addRow(interval_label, interval)
        form.addRow(count_label, count)
        return interval, count

    @property
    def _spins(self) -> tuple[QSpinBox, ...]:
        return (
            self.short_interval,
            self.short_count,
            self.long_interval,
            self.long_count,
        )

    def _show(self, chosen: Preferences) -> None:
        """Put ``chosen`` on screen, the numbers enabled with backups."""
        self.enabled.setChecked(chosen.enabled)
        for spin in self._spins:
            spin.setEnabled(chosen.enabled)
        self.short_interval.setValue(chosen.short_interval)
        self.short_count.setValue(chosen.short_count)
        self.long_interval.setValue(chosen.long_interval)
        self.long_count.setValue(chosen.long_count)

    def _reset(self) -> None:
        self._show(Preferences())

    @property
    def shown(self) -> Preferences:
        """The preferences on screen, which OK stores."""
        return Preferences(
            self.enabled.isChecked(),
            self.short_interval.value(),
            self.short_count.value(),
            self.long_interval.value(),
            self.long_count.value(),
        )

    def accept(self) -> None:
        """Store the preferences on screen, then close."""
        save(self.shown)
        super().accept()
