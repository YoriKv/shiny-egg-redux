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
    "On, the editor keeps a second emulator running and gets the test ready "
    "after every edit, so Test Level starts right away. Off saves about 265 MB "
    "of memory and about a third of the processor time used while editing, "
    "but Test Level takes a second or two longer to start."
)
BUILD_PROCESSES_TIP = (
    "How many assembler processes a build runs in parallel. Fewer uses fewer "
    "processor cores and less memory, but the build takes a few seconds longer."
)
WHEEL_ZOOMS_TIP = (
    "On, the wheel zooms the level canvas and the other editing views (the "
    "World Map, the Exits Map, the Pixel and Tilemap Editors) at the pointer, "
    "and Ctrl + wheel scrolls. Off, the reverse. Tile lists and previews "
    "always scroll. Shift + wheel scrolls sideways either way."
)
WHEEL_STEPS_POPUP_TIP = (
    "On, a notch of the wheel over an open dropdown moves its highlight one "
    "option, as Up and Down do. Off, the wheel scrolls the dropdown's list. "
    "A closed dropdown is the same either way."
)
WHEEL_TURNS_DROPDOWNS_TIP = (
    "On, a notch of the wheel over a closed dropdown chooses its previous or "
    "next option, as Up and Down do; over the level picker, that opens a "
    "level. Off, the wheel scrolls the area around the dropdown. Dropdowns of "
    "actions, such as the Strings tab's tokens, never change this way."
)
SWAP_SHIFT_CTRL_TIP = (
    "On, on the level canvas, Ctrl + click and Ctrl + drag add to the "
    "selection, and Shift + drag keeps a move to one axis or, like Shift + "
    "arrow keys, takes an autoscroller's whole track along. Off, the reverse. "
    "Every other use of Shift and Ctrl keeps its key."
)
THUMBNAIL_SIZE_TIP = (
    "The picture beside each name in the object and sprite lists. Large is "
    "twice Normal's size. None shows names only and saves the processor time "
    "spent drawing the pictures; hover over a row to still see its picture."
)
CHECK_UPDATES_TIP = (
    "On, the editor asks GitHub for the newest release each time it starts, "
    "and tells you if it is newer than yours. Nothing about you or your "
    "projects is sent. Off, only Help > Check for Updates asks."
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
