"""File > Editor Settings: Test Level prepared in the background or not, and
how many assembler passes a build runs at once.

The model, the defaults and the range, is :mod:`shiny_egg.editor_settings`.
The preferences are the person's, so they live in the preference store;
:func:`preferences` is how they are read. ``docs/editor/editor-settings.md``
is the design.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.editor_settings import BUILD_PROCESSES_RANGE, Preferences
from shiny_egg.ui.messages import ok_cancel_box
from shiny_egg.ui.settings import (
    load_bool_setting,
    load_int_setting,
    save_bool_setting,
    save_int_setting,
)

TITLE = "Editor Settings"

PREPARE_AHEAD_KEY = "test/prepare-ahead"
BUILD_PROCESSES_KEY = "build/processes"

PREPARE_AHEAD_TIP = (
    "On, the editor keeps a second emulator running from the first level "
    "opened and readies a run after every edit, so Test Level starts at once. "
    "Off saves about 265 MB of memory and about a third of the processor time "
    "spent while editing, and Test Level takes a second or two longer to start."
)
BUILD_PROCESSES_TIP = (
    "How many assembler passes a build runs at once. Fewer keeps a build to "
    "fewer processor cores and less memory, and makes it a few seconds longer."
)


def preferences() -> Preferences:
    """The stored preferences, the defaults where a value is absent."""
    shipped = Preferences()
    return Preferences.read(
        load_bool_setting(PREPARE_AHEAD_KEY, shipped.prepare_ahead),
        load_int_setting(BUILD_PROCESSES_KEY, shipped.build_processes),
    )


def save(chosen: Preferences) -> None:
    save_bool_setting(PREPARE_AHEAD_KEY, chosen.prepare_ahead)
    save_int_setting(BUILD_PROCESSES_KEY, chosen.build_processes)


class EditorSettingsDialog(QDialog):
    """Test Level prepared in the background, and the build's processes,
    stored on OK."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {TITLE}")
        stored = preferences()
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.prepare_ahead = QCheckBox("&Prepare Test Level in the background")
        self.prepare_ahead.setToolTip(PREPARE_AHEAD_TIP)
        self.build_processes = QSpinBox()
        self.build_processes.setRange(*BUILD_PROCESSES_RANGE)
        self.build_processes.setToolTip(BUILD_PROCESSES_TIP)
        form.addRow(self.prepare_ahead)
        form.addRow("&Build processes:", self.build_processes)
        form.labelForField(self.build_processes).setToolTip(BUILD_PROCESSES_TIP)
        layout.addLayout(form)
        layout.addWidget(ok_cancel_box(self))

        self.prepare_ahead.setChecked(stored.prepare_ahead)
        self.build_processes.setValue(stored.build_processes)

    @property
    def shown(self) -> Preferences:
        """The preferences on screen, which OK stores."""
        return Preferences(self.prepare_ahead.isChecked(), self.build_processes.value())

    def accept(self) -> None:
        """Store the preferences on screen, then close."""
        save(self.shown)
        super().accept()
