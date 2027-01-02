"""File > Editor Settings: the person's preferences, shown in titled
sections, each a form, and stored on OK. Each control's tip says what its
setting trades.

The model, the defaults and the range, is :mod:`shiny_egg.editor_settings`.
The preferences are the person's, so they live in the preference store;
:func:`preferences` is how they are read. ``docs/editor/editor-settings.md``
is the design.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.editor_settings import (
    BUILD_PROCESSES_RANGE,
    Preferences,
    ThumbnailSize,
)
from shiny_egg.ui.messages import SettingsDialog, section, settings_box
from shiny_egg.ui.settings import (
    load_bool_setting,
    load_enum_setting,
    load_int_setting,
    save_bool_setting,
    save_enum_setting,
    save_int_setting,
)

TITLE = "Editor Settings"

PREPARE_AHEAD_KEY = "test/prepare-ahead"
BUILD_PROCESSES_KEY = "build/processes"
WHEEL_ZOOMS_KEY = "mouse/wheel-zooms"
THUMBNAIL_SIZE_KEY = "lists/thumbnail-size"
WHEEL_STEPS_POPUP_KEY = "mouse/wheel-steps-dropdowns"
WHEEL_TURNS_DROPDOWNS_KEY = "mouse/wheel-turns-dropdowns"
SWAP_SHIFT_CTRL_KEY = "level-canvas/swap-shift-ctrl"
#: Also written by the startup notice's checkbox
#: (:mod:`shiny_egg.ui.update_check`).
CHECK_UPDATES_KEY = "updates/check-on-startup"

PREPARE_AHEAD_TIP = (
    "Get the test ready after every edit, in a second emulator.\n"
    "• On: Test Level starts right away\n"
    "• Off: saves about 265 MB of memory and a third of the processor time used "
    "while editing, but Test Level takes a second or two longer"
)
BUILD_PROCESSES_TIP = (
    "How many assemblers a build runs at the same time.\n"
    "Fewer use less memory and fewer processor cores, but a build takes a few "
    "seconds longer."
)
WHEEL_ZOOMS_TIP = (
    "In the level canvas, the World Map, the Exits Map, and the Pixel and Tilemap "
    "Editors:\n"
    "• On: the wheel zooms at the pointer, Ctrl + wheel scrolls\n"
    "• Off: the wheel scrolls, Ctrl + wheel zooms\n"
    "Either way, Shift + wheel scrolls sideways, and tile lists and previews always "
    "scroll."
)
WHEEL_STEPS_POPUP_TIP = (
    "With the pointer over an open dropdown:\n"
    "• On: the wheel moves the highlight one option at a time\n"
    "• Off: the wheel scrolls the list"
)
WHEEL_TURNS_DROPDOWNS_TIP = (
    "With the pointer over a closed dropdown:\n"
    "• On: the wheel chooses the previous or next option; on the level picker, this "
    "opens a level\n"
    "• Off: the wheel scrolls the area around it\n"
    "Dropdowns of actions, such as the Strings tab's tokens, never change this way."
)
SWAP_SHIFT_CTRL_TIP = (
    "On the level canvas:\n"
    "• On: Ctrl adds to the selection, Shift keeps a move to one axis\n"
    "• Off: Shift adds to the selection, Ctrl keeps a move to one axis\n"
    "The key that keeps a move to one axis also moves an autoscroller with its "
    "whole track.\n"
    "Other uses of Shift and Ctrl stay the same."
)
THUMBNAIL_SIZE_TIP = (
    "The pictures in the object and sprite lists.\n"
    "• None: names only, which saves processor time; hover over a row to see its "
    "picture\n"
    "• Large: twice the size of Normal"
)
CHECK_UPDATES_TIP = (
    "Ask GitHub for the newest release each time the editor starts.\n"
    "• On: tells you if it is newer than yours; nothing about you or your projects "
    "is sent\n"
    "• Off: only Help > Check for Updates asks"
)


def preferences() -> Preferences:
    """The stored preferences, the defaults where a value is absent."""
    shipped = Preferences()
    return Preferences.read(
        load_bool_setting(PREPARE_AHEAD_KEY, shipped.prepare_ahead),
        load_int_setting(BUILD_PROCESSES_KEY, shipped.build_processes),
        load_bool_setting(WHEEL_ZOOMS_KEY, shipped.wheel_zooms),
        load_enum_setting(THUMBNAIL_SIZE_KEY, shipped.thumbnail_size),
        load_bool_setting(WHEEL_STEPS_POPUP_KEY, shipped.wheel_steps_popup),
        load_bool_setting(WHEEL_TURNS_DROPDOWNS_KEY, shipped.wheel_turns_dropdowns),
        load_bool_setting(SWAP_SHIFT_CTRL_KEY, shipped.swap_shift_ctrl),
        load_bool_setting(CHECK_UPDATES_KEY, shipped.check_updates),
    )


def save(chosen: Preferences) -> None:
    save_bool_setting(PREPARE_AHEAD_KEY, chosen.prepare_ahead)
    save_int_setting(BUILD_PROCESSES_KEY, chosen.build_processes)
    save_bool_setting(WHEEL_ZOOMS_KEY, chosen.wheel_zooms)
    save_enum_setting(THUMBNAIL_SIZE_KEY, chosen.thumbnail_size)
    save_bool_setting(WHEEL_STEPS_POPUP_KEY, chosen.wheel_steps_popup)
    save_bool_setting(WHEEL_TURNS_DROPDOWNS_KEY, chosen.wheel_turns_dropdowns)
    save_bool_setting(SWAP_SHIFT_CTRL_KEY, chosen.swap_shift_ctrl)
    save_bool_setting(CHECK_UPDATES_KEY, chosen.check_updates)


class EditorSettingsDialog(SettingsDialog):
    """The stored preferences, a headed section of rows per subject, stored
    on OK. A new setting is a row in its section's form."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {TITLE}")
        self._column = QVBoxLayout(self)

        mouse = self._section("Mouse")
        self.wheel_zooms = QCheckBox("Zoom with scroll &wheel")
        self.wheel_zooms.setToolTip(WHEEL_ZOOMS_TIP)
        mouse.addRow(self.wheel_zooms)
        self.wheel_steps_popup = QCheckBox(
            "Scroll wheel steps through an open &dropdown"
        )
        self.wheel_steps_popup.setToolTip(WHEEL_STEPS_POPUP_TIP)
        mouse.addRow(self.wheel_steps_popup)
        self.wheel_turns_dropdowns = QCheckBox(
            "Scroll wheel steps through a &closed dropdown on hover"
        )
        self.wheel_turns_dropdowns.setToolTip(WHEEL_TURNS_DROPDOWNS_TIP)
        mouse.addRow(self.wheel_turns_dropdowns)

        level_canvas = self._section("Level Canvas")
        self.swap_shift_ctrl = QCheckBox(
            "Swap &Shift and Ctrl for selecting and moving"
        )
        self.swap_shift_ctrl.setToolTip(SWAP_SHIFT_CTRL_TIP)
        level_canvas.addRow(self.swap_shift_ctrl)

        lists = self._section("Object and Sprite Lists")
        self.thumbnail_size = QComboBox()
        for size in ThumbnailSize:
            self.thumbnail_size.addItem(size.name.title())
        self.thumbnail_size.setToolTip(THUMBNAIL_SIZE_TIP)
        lists.addRow("&Thumbnails:", self.thumbnail_size)
        lists.labelForField(self.thumbnail_size).setToolTip(THUMBNAIL_SIZE_TIP)

        test_level = self._section("Test Level")
        self.prepare_ahead = QCheckBox("&Prepare Test Level in the background")
        self.prepare_ahead.setToolTip(PREPARE_AHEAD_TIP)
        test_level.addRow(self.prepare_ahead)

        build = self._section("Build")
        self.build_processes = QSpinBox()
        self.build_processes.setRange(*BUILD_PROCESSES_RANGE)
        self.build_processes.setToolTip(BUILD_PROCESSES_TIP)
        build.addRow("&Build processes:", self.build_processes)
        build.labelForField(self.build_processes).setToolTip(BUILD_PROCESSES_TIP)

        updates = self._section("Updates")
        self.check_updates = QCheckBox("Check for &updates on startup")
        self.check_updates.setToolTip(CHECK_UPDATES_TIP)
        updates.addRow(self.check_updates)

        self._column.addWidget(settings_box(self))
        self._show(preferences())

    def _show(self, chosen: Preferences) -> None:
        """Put ``chosen`` on screen."""
        self.prepare_ahead.setChecked(chosen.prepare_ahead)
        self.build_processes.setValue(chosen.build_processes)
        self.wheel_zooms.setChecked(chosen.wheel_zooms)
        self.wheel_steps_popup.setChecked(chosen.wheel_steps_popup)
        self.wheel_turns_dropdowns.setChecked(chosen.wheel_turns_dropdowns)
        self.swap_shift_ctrl.setChecked(chosen.swap_shift_ctrl)
        self.check_updates.setChecked(chosen.check_updates)
        self.thumbnail_size.setCurrentIndex(
            list(ThumbnailSize).index(chosen.thumbnail_size)
        )

    def _reset(self) -> None:
        self._show(Preferences())

    @property
    def shown(self) -> Preferences:
        """The preferences on screen, which OK stores."""
        return Preferences(
            self.prepare_ahead.isChecked(),
            self.build_processes.value(),
            self.wheel_zooms.isChecked(),
            list(ThumbnailSize)[self.thumbnail_size.currentIndex()],
            self.wheel_steps_popup.isChecked(),
            self.wheel_turns_dropdowns.isChecked(),
            self.swap_shift_ctrl.isChecked(),
            self.check_updates.isChecked(),
        )

    def accept(self) -> None:
        """Store the preferences on screen, then close."""
        save(self.shown)
        super().accept()

    def _section(self, title: str) -> QFormLayout:
        """A headed section below the sections so far, and its form."""
        return section(self._column, title)
