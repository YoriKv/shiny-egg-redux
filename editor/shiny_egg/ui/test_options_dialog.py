"""Test > Test Options: the eggs and keys Test Level starts with, and the
worlds Test World Map unlocks.

The options are the person's, so they live in the preference store;
:func:`options` is how the Test menu reads them. Yoshi carries at most
:data:`~yi_tools.emu.game.INVENTORY_SLOTS` items, eggs and keys together, so
each spin box's maximum is what the other leaves. The dialog edits its own
copy and stores it on OK. ``docs/editor/test-level.md`` is the design.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.test_options import TestOptions
from shiny_egg.ui.messages import note, ok_cancel_box
from shiny_egg.ui.settings import load_int_setting, save_int_setting
from yi_tools.emu.game import INVENTORY_SLOTS
from yi_tools.level_data import WORLDS

TITLE = "Test Options"

EGGS_KEY = "test/eggs"
KEYS_KEY = "test/keys"
WORLDS_KEY = "test/worlds"
#: A stored number that does not read; :meth:`TestOptions.read` makes it the
#: shipped value.
_UNREAD = -1

NOTE = (
    f"Yoshi carries at most {INVENTORY_SLOTS} eggs and keys together, the "
    "keys on top. Test World Map opens every stage, Extra and bonus of the "
    "worlds unlocked; the later worlds stay closed."
)


def options() -> TestOptions:
    """The stored options, the shipped ones where a value does not read."""
    return TestOptions.read(
        load_int_setting(EGGS_KEY, _UNREAD),
        load_int_setting(KEYS_KEY, _UNREAD),
        load_int_setting(WORLDS_KEY, _UNREAD),
    )


def save(chosen: TestOptions) -> None:
    save_int_setting(EGGS_KEY, chosen.eggs)
    save_int_setting(KEYS_KEY, chosen.keys)
    save_int_setting(WORLDS_KEY, chosen.worlds)


def worlds_label(worlds: int) -> str:
    """How the combo box names unlocking worlds 1 to ``worlds``."""
    return "World 1" if worlds == 1 else f"Worlds 1\N{EN DASH}{worlds}"


class TestOptionsDialog(QDialog):
    """Two counts and a choice of worlds, stored on OK."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {TITLE}")
        stored = options()

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.eggs = QSpinBox()
        self.keys = QSpinBox()
        self.worlds = QComboBox()
        for worlds in range(1, WORLDS + 1):
            self.worlds.addItem(worlds_label(worlds), worlds)
        form.addRow("&Eggs:", self.eggs)
        form.addRow("&Keys:", self.keys)
        form.addRow("&Worlds unlocked:", self.worlds)
        layout.addLayout(form)
        layout.addWidget(note(NOTE))

        layout.addWidget(ok_cancel_box(self))

        self.eggs.setValue(stored.eggs)
        self.keys.setValue(stored.keys)
        self._limit()
        self.eggs.valueChanged.connect(self._limit)
        self.keys.valueChanged.connect(self._limit)
        self.worlds.setCurrentIndex(self.worlds.findData(stored.worlds))

    @property
    def shown(self) -> TestOptions:
        """The options on screen, which OK stores."""
        return TestOptions(
            self.eggs.value(), self.keys.value(), self.worlds.currentData()
        )

    def _limit(self) -> None:
        """Each count's maximum is what the other leaves of the trail."""
        self.eggs.setMaximum(INVENTORY_SLOTS - self.keys.value())
        self.keys.setMaximum(INVENTORY_SLOTS - self.eggs.value())

    def accept(self) -> None:
        """Store the options on screen, then close."""
        save(self.shown)
        super().accept()
