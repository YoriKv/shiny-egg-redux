"""The fields of the BG Scroll Settings window: the nickname
(:class:`NicknameLine`), and a row for one rate (:class:`RateRow`), its mode,
its part of the camera's speed, its word as the cartridge holds it, and what it
comes to.

A row shows the rate it is given and says what was chosen or typed, for the
window to make a step of (:mod:`shiny_egg.ui.scroll_window`).
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtWidgets import QDoubleSpinBox, QHBoxLayout, QLineEdit

from shiny_egg import scroll_settings as model
from shiny_egg.scroll_settings import Mode
from shiny_egg.ui.keys import asks_undo
from shiny_egg.ui.messages import note
from shiny_egg.ui.searchable_combo import (
    StillPlainComboBox,
    StillSpin,
    StillSpinBox,
)
from yi_tools.scroll_settings import Table

MULTIPLIER_TIP = (
    "How far the layer moves for each pixel the camera does: 1 moves with the "
    "camera, 0.5 at half its speed.{negative}"
)
NEGATIVE_TIP = " Below 0 it moves the other way."
WORD_TIP = "The same rate as the cartridge holds it: $0100 is 1."
MODE_TIPS = {
    Mode.STILL: "The layer stays where it is as the camera moves.",
    Mode.RATE: "The layer moves at a part of the camera's speed.",
    Mode.FOLLOW: "The layer is at the camera's own height.",
}
#: The rates each axis can be typed as, 0 being Still: on Y the top bit is
#: Follows Camera's.
LIMITS = {"X": (-0x8000, 0x7FFF), "Y": (0, 0x7FFF)}
DECIMALS = 3
STEP = 1 / 16


class NicknameLine(QLineEdit):
    """A line whose Undo and Redo are its own only while it holds text not
    committed (``isModified``): otherwise the window's."""

    def event(self, event: QEvent) -> bool:
        if asks_undo(event) and not self.isModified():
            event.ignore()
            return True
        return super().event(event)


class MultiplierBox(StillSpin, QDoubleSpinBox):
    """A rate as a part of the camera's speed, committed and turned by the
    wheel as a :class:`~shiny_egg.ui.searchable_combo.StillSpinBox` is."""

    def __init__(self, lowest: float, highest: float, tip: str) -> None:
        super().__init__()
        self.setDecimals(DECIMALS)
        # As wide on either axis, so the rows line up.
        self.setRange(-highest, highest)
        self.setMinimumWidth(self.sizeHint().width())
        self.setRange(lowest, highest)
        self.setSingleStep(STEP)
        self.hold_still(tip)


class WordBox(StillSpinBox):
    """A rate's word in hex, ``$0080``."""

    def __init__(self, tip: str) -> None:
        super().__init__(0xFFFF, tip)
        self.setDisplayIntegerBase(16)
        self.setPrefix("$")

    def textFromValue(self, value: int) -> str:  # noqa: N802 - Qt override
        return f"{value:04X}"

    def show_value(self, value: int, highest: int = 0xFFFF) -> None:
        """Show ``value`` without committing it, ``highest`` the most that
        can be typed."""
        self.blockSignals(True)
        self.setMaximum(highest)
        self.setValue(value)
        self.blockSignals(False)


class RateRow(QObject):
    """One rate's fields, laid in :attr:`line`."""

    #: A rate chosen or typed.
    typed = Signal(int)

    def __init__(self, table: Table, parent: QObject) -> None:
        super().__init__(parent)
        self._axis = axis = table.axis
        self._rate = self._original = 0
        modes = model.MODES[axis]
        self.mode = StillPlainComboBox()
        # As wide on either axis, so the rows line up.
        self.mode.addItems([mode.value for mode in Mode])
        self.mode.setMinimumWidth(self.mode.sizeHint().width())
        self.mode.clear()
        for at, mode in enumerate(modes):
            self.mode.addItem(mode.value, mode)
            self.mode.setItemData(at, MODE_TIPS[mode], Qt.ItemDataRole.ToolTipRole)
        lowest, highest = LIMITS[axis]
        self.multiplier = MultiplierBox(
            model.multiplier(lowest & 0xFFFF),
            model.multiplier(highest),
            MULTIPLIER_TIP.format(negative=NEGATIVE_TIP if axis == "X" else ""),
        )
        self.word = WordBox(WORD_TIP)
        self.meaning = note()
        self.meaning.setWordWrap(False)
        self.mode.activated.connect(self._mode_chosen)
        self.multiplier.valueChanged.connect(
            lambda number: self.typed.emit(model.from_multiplier(number))
        )
        self.word.valueChanged.connect(self.typed)
        self.line = QHBoxLayout()
        self.line.addWidget(self.mode)
        self.line.addWidget(self.multiplier)
        self.line.addWidget(self.word)
        self.line.addWidget(self.meaning, 1)

    def show_rate(self, rate: int, original: int) -> None:
        """Show ``rate``; ``original`` is the original game's."""
        self._rate, self._original = rate, original
        mode = model.mode(self._axis, rate)
        self.mode.setCurrentIndex(model.MODES[self._axis].index(mode))
        typed = mode is Mode.RATE
        self.multiplier.setEnabled(typed)
        self.word.setEnabled(typed)
        self.multiplier.show_value(
            1 if mode is Mode.FOLLOW else model.multiplier(rate),
        )
        self.word.show_value(rate, 0x7FFF if typed and self._axis == "Y" else 0xFFFF)
        said = model.across(rate) if self._axis == "X" else model.down(rate)
        self.meaning.setText(
            "Stays where it is" if mode is Mode.STILL else f"Scrolls {said}"
        )

    def _mode_chosen(self, at: int) -> None:
        wanted = self.mode.itemData(at)
        if wanted is not model.mode(self._axis, self._rate):
            self.typed.emit(model.in_mode(self._axis, wanted, self._original))
