"""One gradient of the palette catalog, its keyframes in a row of large
swatches, changed one by one or filled, cleared and reverted whole.

Project > Palettes' Edit Gradient buttons open it on an entry
(:meth:`GradientWindow.show_entry`); it follows the workspace as that window
does (:class:`~shiny_egg.ui.color_window.ColorWindow`). What the buttons do
to the keyframes is :mod:`shiny_egg.gradients`. ``docs/editor/palettes.md``
is the design.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from shiny_egg import gradients, palettes
from shiny_egg.palette_map import GRADIENT_KEYFRAMES
from shiny_egg.palettes import Entry, Swatch
from shiny_egg.ui.color_window import ColorWindow, entry_notes
from shiny_egg.ui.messages import button_row, heading, note, push_button
from shiny_egg.ui.swatch_grid import SwatchGrid
from shiny_egg.workspace import Workspace

#: A keyframe's side, in device-independent pixels.
KEYFRAME = 32


class GradientWindow(ColorWindow):
    """The gradient it was last asked for. Kept by the main window and given
    the workspace by :meth:`show_workspace`."""

    TITLE = "Gradient"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        #: The title asked for, and its entry while the colors read.
        self._title: str | None = None
        self.entry: Entry | None = None

        layout = QVBoxLayout(self)
        self.title_label = heading("")
        layout.addWidget(self.title_label)
        self.notes = note()
        layout.addWidget(self.notes)

        self.grid = SwatchGrid(GRADIENT_KEYFRAMES, cell=KEYFRAME)
        self.grid.picked.connect(lambda _index: self._sync())
        self.grid.activated.connect(lambda _index: self.change())
        self.first_end, self.last_end = note(), note()
        for end in (self.first_end, self.last_end):
            end.setWordWrap(False)
        row = QGridLayout()
        row.addWidget(self.grid, 0, 0, 1, 2)
        row.addWidget(self.first_end, 1, 0, Qt.AlignmentFlag.AlignLeft)
        row.addWidget(self.last_end, 1, 1, Qt.AlignmentFlag.AlignRight)
        centered = QHBoxLayout()
        centered.addLayout(row)
        centered.addStretch(1)
        layout.addLayout(centered)
        layout.addWidget(self.line)
        layout.addStretch(1)

        self.fill_button = push_button(
            "&Fill Gradient",
            self.fill,
            "Blend the black keyframes between each pair of other colors.\n"
            "Black keyframes count as empty; those before the first color and "
            "after the last stay black.",
        )
        self.clear_button = push_button(
            "C&lear", self.clear, "Make every keyframe black."
        )
        self.revert_button = push_button(
            "&Revert Gradient",
            self.revert,
            "Revert to the stock version of the gradient.",
        )
        layout.addLayout(
            button_row(
                self,
                (
                    self.change_button,
                    self.fill_button,
                    self.clear_button,
                    self.revert_button,
                ),
            )
        )

    # -- what is shown ---------------------------------------------------------

    def show_entry(self, title: str) -> None:
        """Turn to the gradient titled ``title``."""
        if title != self._title:
            self._title = title
            self.grid.select(-1)
        self.refresh()

    def _entered(self, workspace: Workspace) -> None:
        super()._entered(workspace)
        self._title = self.entry = None
        self.grid.set_rows(())

    def _enable(self, readable: bool) -> None:
        self.grid.setEnabled(readable)

    def _show_colors(self, changed: bool) -> None:
        if self._title is None:
            return
        entry = gradients.gradient(self._colors.families, self._title)
        if entry != self.entry:
            self.entry = entry
            self.title_label.setText(entry.title)
            self.notes.setText("\n".join(entry_notes(entry)))
            first, last = gradients.ends(entry)
            self.first_end.setText(first)
            self.last_end.setText(last)
            self.grid.set_columns(len(entry.offsets))
        self.grid.set_rows(
            palettes.entry_swatches(entry, self._colors.blob, self._colors.edited)
        )

    @property
    def swatch(self) -> Swatch | None:
        return self.grid.swatch

    def _sync_buttons(self, idle: bool) -> None:
        for button, changes in (
            (self.fill_button, self._filled),
            (self.clear_button, self._cleared),
            (self.revert_button, self._reverted),
        ):
            button.setEnabled(idle and self.entry is not None and bool(changes()))

    # -- the whole gradient ------------------------------------------------------

    def fill(self) -> None:
        """Blend the empty keyframes between the others."""
        self._edit(self._filled(), "Fill Gradient")

    def clear(self) -> None:
        """Every keyframe black."""
        self._edit(self._cleared(), "Clear Gradient")

    def revert(self) -> None:
        """The gradient's colors back to the stock file's."""
        self._edit(self._reverted(), "Revert Gradient")

    def _filled(self) -> dict[int, int]:
        return gradients.fill(self.entry, self._colors.blob)

    def _cleared(self) -> dict[int, int]:
        return gradients.clear(self.entry, self._colors.blob)

    def _reverted(self) -> dict[int, int]:
        return self._colors.reverted(self.entry.offsets)
