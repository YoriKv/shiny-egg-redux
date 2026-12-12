"""Small buttons that open the levels that show a header value, one per
example (:func:`shiny_egg.header_guide.examples`), under a label, left to
right, wrapping to another line past a given width. ``docs/editor/header.md``
is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.levels import label
from shiny_egg.ui.messages import note

#: The label above the buttons.
TITLE = "Example Levels:"
#: A button's tooltip, and its stage when the level is in one.
OPEN_TIP = "Open level {level}"
STAGE_TIP = " ({stage})"
#: The gap between two buttons.
GAP = 3


class SampleLevels(QWidget):
    """The buttons of one value's examples under :data:`TITLE`; hidden when
    it has none. A click calls ``open_level`` with the level. With ``width``
    the buttons wrap to stay within it; without, they are one line."""

    def __init__(
        self,
        open_level: Callable[[int], object],
        width: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._open_level = open_level
        self._width = width
        #: The buttons, in order.
        self.buttons: list[QToolButton] = []
        #: The label above the buttons: one line, so its height is fixed.
        self.title = note(TITLE)
        self.title.setWordWrap(False)
        self._layout = QGridLayout()
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(GAP)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        column.addWidget(self.title)
        column.addLayout(self._layout)
        # The buttons from the left, not spread across the row.
        column.setAlignment(self._layout, Qt.AlignmentFlag.AlignLeft)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.set_samples(())

    def set_samples(self, samples: Sequence[tuple[int, str]]) -> None:
        """Show a button per ``(level, stage)`` of ``samples``, read as the
        level's ID, its stage in the tooltip; ``""`` for no stage."""
        for button in self.buttons:
            self._layout.removeWidget(button)
            button.hide()
            # Later: it may be the button whose click this follows.
            button.deleteLater()
        self.buttons = []
        for level, stage in samples:
            button = QToolButton()
            button.setText(label(level))
            tip = OPEN_TIP.format(level=label(level))
            button.setToolTip(tip + STAGE_TIP.format(stage=stage) if stage else tip)
            button.clicked.connect(lambda _=False, level=level: self._open_level(level))
            self.buttons.append(button)
        across = len(self.buttons)
        if self._width is not None and self.buttons:
            widest = max(button.sizeHint().width() for button in self.buttons)
            across = max(1, (self._width + GAP) // (widest + GAP))
        for number, button in enumerate(self.buttons):
            self._layout.addWidget(button, number // across, number % across)
        self.setVisible(bool(self.buttons))
        self.updateGeometry()
