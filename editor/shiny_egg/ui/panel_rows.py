"""The parts of the Properties panel's pages: text that wraps to the
panel's width, a combo that narrows, a cell's two boxes on one row, a form
of rows with what goes under it, and a number box that commits once.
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

#: The least of a combo's current item it shows, in average characters.
NARROW_CHARACTERS = 4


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
