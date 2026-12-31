"""The parts of the Properties panel's pages: text that wraps to the
panel's width, a combo that narrows, a cell's two boxes on one row, a form
of rows with what goes under it, a number box that commits once, the boxes of
a hex number and of a level, the arrival states in a combo, and why what the
level's settings hold cannot be edited.
``docs/editor/editing.md`` has the panel."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QSpinBox,
    QStyle,
    QStyleOptionComboBox,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.edit import Level
from shiny_egg.exits import ARRIVALS, arrival_name
from shiny_egg.level_settings import feature_on
from shiny_egg.objects import MINI_BATTLES
from shiny_egg.workspace import Workspace

#: The least of a combo's current item it shows, in average characters.
NARROW_CHARACTERS = 4
#: Why the level's settings cannot be edited with Advanced level settings on.
NO_SETTINGS_TIP = "The project's level settings could not be read."


def settings_locked(workspace: Workspace | None, document: Level, off: str) -> str:
    """Why what ``document``'s level settings hold cannot be edited: ``off``
    with Advanced level settings off; ``""`` where it can be."""
    if not feature_on(workspace):
        return off
    return "" if document.carries_settings else NO_SETTINGS_TIP


class WrappedLabel(QLabel):
    """Text wrapped to the panel's width, to be selected and copied. A word
    wider than the panel does not widen it: it is cut at the edge, and the
    whole text heads the tooltip while it is."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        self._tip = ""
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt override
        super().setText(text)
        self._fit()
        self._show_tip()

    def setToolTip(self, tip: str) -> None:  # noqa: N802 - Qt override
        self._tip = tip
        self._show_tip()

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._fit()
        self._show_tip()

    def _fit(self) -> None:
        """Hold the text's height at this width as the least height. A form
        sizes a row from what it measured before the text changed, and the
        scroll area sizes the column from that: the text would be cut."""
        # QLabel's height for a width is never under its minimum.
        self.setMinimumHeight(0)
        # It answers -1 at no width, before the label is laid out.
        self.setMinimumHeight(max(0, self.heightForWidth(self.width())))

    def _show_tip(self) -> None:
        cut = super().minimumSizeHint().width() > self.width()
        whole = "\n\n".join(filter(None, (self.text(), self._tip)))
        super().setToolTip(whole if cut else self._tip)


class NarrowCombo(QComboBox):
    """A combo that asks for its longest item's width and takes down to a
    few characters', its current item elided."""

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        metrics = self.fontMetrics()
        text = QSize(metrics.averageCharWidth() * NARROW_CHARACTERS, metrics.height())
        size = self.style().sizeFromContents(
            QStyle.ContentsType.CT_ComboBox, option, text, self
        )
        return QSize(size.width(), super().minimumSizeHint().height())


def pair(across: QSpinBox, down: QSpinBox) -> QWidget:
    """A cell's two boxes on one row, the second named Y."""
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(across, 1)
    layout.addWidget(QLabel("Y"))
    layout.addWidget(down, 1)
    return row


def form_layout() -> QFormLayout:
    """Rows of a name and a field, a field too wide beside its name put
    under it: a cell's two boxes keep the panel as narrow as one box did."""
    form = QFormLayout()
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    return form


def column(form: QFormLayout, *under: QWidget) -> QVBoxLayout:
    """``form`` with ``under`` below it, the panel's width each."""
    laid = QVBoxLayout()
    laid.setContentsMargins(0, 0, 0, 0)
    laid.addLayout(form)
    for widget in under:
        laid.addWidget(widget)
    return laid


def spin_box(
    tip: str, commit: Callable[[], None], kind: Callable[[], QSpinBox] = QSpinBox
) -> QSpinBox:
    """A box of ``kind`` that calls ``commit`` with a value committed: on
    Enter, on leaving the box and on a step, not per key typed."""
    box = kind()
    box.setKeyboardTracking(False)
    box.setToolTip(tip)
    box.valueChanged.connect(lambda _value: commit())
    return box


def show_value(box: QSpinBox, value: int, lowest: int, highest: int) -> None:
    """Show ``value`` in ``box`` without committing it, and leave a box
    being typed in alone while its value stands."""
    box.blockSignals(True)
    if (box.minimum(), box.maximum()) != (lowest, highest):
        box.setRange(lowest, highest)
    if box.value() != value:
        box.setValue(value)
    box.blockSignals(False)


class HexBox(QSpinBox):
    """A number as the editor writes an ID: ``$`` and ``digits`` upper-case
    hex digits."""

    def __init__(self, digits: int) -> None:
        super().__init__()
        self._digits = digits
        self.setDisplayIntegerBase(16)
        self.setPrefix("$")

    def textFromValue(self, value: int) -> str:  # noqa: N802 - Qt override
        return f"{value:0{self._digits}X}"


#: A level-data ID as a tab names it.
LEVEL_DIGITS = 2


class LevelBox(HexBox):
    """A level-data ID. A step passes over the mini-battles' IDs, which are
    no level, between the cartridge's levels and those Additional level IDs
    adds; a typed one is refused where it is committed."""

    def __init__(self) -> None:
        super().__init__(LEVEL_DIGITS)

    def stepBy(self, steps: int) -> None:  # noqa: N802 - Qt override
        way = 1 if steps > 0 else -1
        value = self.value()
        for _ in range(abs(steps)):
            value += way
            while value in MINI_BATTLES:
                value += way
        self.setValue(max(self.minimum(), min(value, self.maximum())))


def fill_arrivals(box: QComboBox, arrival: int) -> None:
    """Offer every arrival state in ``box``, ``arrival`` chosen: one no
    shipped exit holds is offered by its byte."""
    box.clear()
    for value, name in ARRIVALS.items():
        box.addItem(name, value)
    if arrival not in ARRIVALS:
        box.addItem(arrival_name(arrival), arrival)
    box.setCurrentIndex(box.findData(arrival))
