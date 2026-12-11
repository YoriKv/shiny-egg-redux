"""Test > Test Options: the eggs and keys Test Level starts with, whether its
tutorial messages are shown, the worlds Test World Map unlocks, Debugging
and the SuperFX trace.

The options are the person's, so they live in the preference store;
:func:`options` is how the Test menu reads them. Yoshi carries at most
:data:`~yi_tools.emu.game.INVENTORY_SLOTS` items, eggs and keys together, so
each spin box's maximum is what the other leaves. The dialog edits its own
copy and stores it on OK. ``docs/editor/test-level.md`` is the design.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtWidgets import (
    QCheckBox,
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
from shiny_egg.ui.settings import (
    load_bool_setting,
    load_int_setting,
    save_bool_setting,
    save_int_setting,
)
from yi_tools.emu.game import INVENTORY_SLOTS
from yi_tools.level_data import WORLDS

TITLE = "Test Options"

EGGS_KEY = "test/eggs"
KEYS_KEY = "test/keys"
WORLDS_KEY = "test/worlds"
NO_TUTORIALS_KEY = "test/no-tutorials"
DEBUGGING_KEY = "test/debugging"
SUPERFX_TRACE_KEY = "test/superfx-trace"
#: A stored number that does not read; :meth:`TestOptions.read` makes it the
#: shipped value.
_UNREAD = -1

NOTE = (
    f"Yoshi carries at most {INVENTORY_SLOTS} eggs and keys together, the "
    "keys on top. Disabled tutorial messages are the ones the game shows on "
    "its own the first time Baby Mario is lost, a flower is collected or a "
    "middle ring is passed; hint blocks still show theirs. Test World Map "
    "opens every stage, Extra and bonus of the worlds unlocked; the later "
    "worlds stay closed."
)
DEBUGGING_TIP = (
    "Stop the run at every BRK, COP, WDM and STP the cartridge reaches, and "
    "where the SuperFX runs outside its code, writes outside its RAM or reads "
    "an unmapped bank, or the 65816 runs work RAM the game never runs; show "
    "where, the registers, the calls and the stack: how a patch's mistake "
    "shows itself. Costs up to a tenth of the emulator's speed."
)
SUPERFX_TRACE_TIP = (
    "Keep the SuperFX's last instructions and show them in every report of "
    "a stop. Costs a tenth to a fifth of the emulator's speed."
)


def options() -> TestOptions:
    """The stored options, the shipped ones where a value does not read."""
    counts = TestOptions.read(
        load_int_setting(EGGS_KEY, _UNREAD),
        load_int_setting(KEYS_KEY, _UNREAD),
        load_int_setting(WORLDS_KEY, _UNREAD),
    )
    shipped = TestOptions()
    return replace(
        counts,
        no_tutorials=load_bool_setting(NO_TUTORIALS_KEY, shipped.no_tutorials),
        debugging=load_bool_setting(DEBUGGING_KEY, shipped.debugging),
        superfx_trace=load_bool_setting(SUPERFX_TRACE_KEY, shipped.superfx_trace),
    )


def save(chosen: TestOptions) -> None:
    save_int_setting(EGGS_KEY, chosen.eggs)
    save_int_setting(KEYS_KEY, chosen.keys)
    save_int_setting(WORLDS_KEY, chosen.worlds)
    save_bool_setting(NO_TUTORIALS_KEY, chosen.no_tutorials)
    save_bool_setting(DEBUGGING_KEY, chosen.debugging)
    save_bool_setting(SUPERFX_TRACE_KEY, chosen.superfx_trace)


def worlds_label(worlds: int) -> str:
    """How the combo box names unlocking worlds 1 to ``worlds``."""
    return "World 1" if worlds == 1 else f"Worlds 1\N{EN DASH}{worlds}"


class TestOptionsDialog(QDialog):
    """Two counts, a switch, a choice of worlds, Debugging and the SuperFX
    trace, stored on OK."""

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
        self.no_tutorials = QCheckBox("&Disable tutorial messages")
        form.addRow(self.no_tutorials)
        form.addRow("&Worlds unlocked:", self.worlds)
        self.debugging = QCheckBox("De&bugging")
        self.debugging.setToolTip(DEBUGGING_TIP)
        form.addRow(self.debugging)
        self.superfx_trace = QCheckBox("SuperFX &trace")
        self.superfx_trace.setToolTip(SUPERFX_TRACE_TIP)
        form.addRow(self.superfx_trace)
        layout.addLayout(form)
        layout.addWidget(note(NOTE))
        layout.addWidget(note(DEBUGGING_TIP))
        layout.addWidget(note(SUPERFX_TRACE_TIP))

        layout.addWidget(ok_cancel_box(self))

        self.eggs.setValue(stored.eggs)
        self.keys.setValue(stored.keys)
        self._limit()
        self.eggs.valueChanged.connect(self._limit)
        self.keys.valueChanged.connect(self._limit)
        self.no_tutorials.setChecked(stored.no_tutorials)
        self.worlds.setCurrentIndex(self.worlds.findData(stored.worlds))
        self.debugging.setChecked(stored.debugging)
        self.superfx_trace.setChecked(stored.superfx_trace)

    @property
    def shown(self) -> TestOptions:
        """The options on screen, which OK stores."""
        return TestOptions(
            self.eggs.value(),
            self.keys.value(),
            self.worlds.currentData(),
            self.no_tutorials.isChecked(),
            self.debugging.isChecked(),
            self.superfx_trace.isChecked(),
        )

    def _limit(self) -> None:
        """Each count's maximum is what the other leaves of the trail."""
        self.eggs.setMaximum(INVENTORY_SLOTS - self.keys.value())
        self.keys.setMaximum(INVENTORY_SLOTS - self.eggs.value())

    def accept(self) -> None:
        """Store the options on screen, then close."""
        save(self.shown)
        super().accept()
