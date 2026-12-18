"""The controls under Project > Title Screen's screen: Play and the
screen's zoom, and what changes only what the screen shows, the island's
angle, the tick, the sky's drift, the stars drawn and the overlays.
:class:`PreviewControls` lays them out in labeled rows and keeps the
numbers beside the sliders;
:class:`~shiny_egg.ui.title_preview.ScreenPreview` wires them.

``docs/editor/title-screen.md`` "The window" is the design.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import title_island, title_view
from shiny_egg.ui.canvas import ZOOM_STEPS
from shiny_egg.ui.picture_view import ZoomBox

#: Layer 3 X's values the Sky drift slider offers: the sky's width.
DRIFTS = 512


class PreviewControls(QWidget):
    """Play with the screen's zoom, Angle, Tick, Sky drift, Star count and
    what the screen shows over the picture, a row each."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()
        column.addLayout(form)
        column.addStretch(1)

        self.play = QPushButton("&Play")
        self.play.setCheckable(True)
        self.play.setAutoDefault(False)
        self.play.setToolTip(
            "Run the title a tick each four frames: the island turns by the idle "
            "turn step, the objects move, the band moves a tick and the sky drifts"
        )
        self.zoom = ZoomBox(ZOOM_STEPS)
        form.addRow(_row(self.play, self.zoom, stretch=True))

        self.angle = QSlider(Qt.Orientation.Horizontal)
        self.angle.setRange(0, title_view.ANGLES - 1)
        self.angle.setToolTip(
            "The island's angle: the world's start angle when the world or its "
            "start angle changes"
        )
        self.angle_box = QSpinBox()
        self.angle_box.setRange(0, title_view.ANGLES - 1)
        self.angle_box.setToolTip(self.angle.toolTip())
        self.angle.valueChanged.connect(self.angle_box.setValue)
        self.angle_box.valueChanged.connect(self.angle.setValue)
        angle_label = QLabel("&Angle")
        angle_label.setBuddy(self.angle_box)
        form.addRow(angle_label, _row(self.angle, self.angle_box))

        # The numbers as wide as the angle's box, so the sliders line up.
        number = self.angle_box.sizeHint().width()
        self.tick = QSlider(Qt.Orientation.Horizontal)
        self.tick.setRange(0, 0)
        self.tick_label = QLabel()
        self.tick_label.setMinimumWidth(number)
        form.addRow("Tick", _row(self.tick, self.tick_label))

        self.drift = QSlider(Qt.Orientation.Horizontal)
        self.drift.setRange(0, DRIFTS - 1)
        self.drift.setToolTip(
            "Layer 3 X, which the sky drifts by as the island turns: the bands "
            "scroll by their fractions of it"
        )
        self.drift_label = QLabel()
        self.drift_label.setMinimumWidth(number)
        form.addRow("Sky drift", _row(self.drift, self.drift_label))

        # Every letter of "Star count" is another control's mnemonic.
        self.star_count = QSpinBox()
        self.star_count.setRange(0, title_island.WORLDS)
        self.star_count.setToolTip(
            "Show worlds 1 to this count with their stars on the logo; it "
            "changes only the screen"
        )
        form.addRow("Star count", _row(self.star_count, stretch=True))

        self.stars_box = QCheckBox("&Stars")
        self.stars_box.setChecked(True)
        self.stars_box.setToolTip("Outline where each world's star lands on the logo")
        self.band_box = QCheckBox("Color &Band")
        self.band_box.setToolTip(
            "Draw the letters' color band as the game does at the tick the "
            "slider picks; off, their fill is the palette's color"
        )
        form.addRow("Show", _row(self.stars_box, self.band_box, stretch=True))

        self.tick.valueChanged.connect(self.show_numbers)
        self.drift.valueChanged.connect(self.show_numbers)
        self.show_numbers()

    def show_numbers(self) -> None:
        """The tick's and the drift's numbers beside their sliders."""
        self.tick_label.setText(str(self.tick.value()))
        self.drift_label.setText(str(self.drift.value()))

    def step_to(self, angle: int, tick: int, drift: int) -> None:
        """Show ``angle``, ``tick`` and ``drift`` without a signal."""
        for control, value in (
            (self.angle, angle),
            (self.angle_box, angle),
            (self.tick, tick),
            (self.drift, drift),
        ):
            control.blockSignals(True)
            control.setValue(value)
            control.blockSignals(False)
        self.show_numbers()


def _row(*widgets: QWidget, stretch: bool = False) -> QLayout:
    """``widgets`` side by side, the first taking the width unless
    ``stretch`` puts a stretch after them all."""
    row = QHBoxLayout()
    for at, widget in enumerate(widgets):
        row.addWidget(widget, 0 if stretch or at else 1)
    if stretch:
        row.addStretch(1)
    return row
