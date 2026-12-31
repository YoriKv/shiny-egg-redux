"""What the windows that edit the palette blob's colors share, Project >
Palettes and the gradient window: the colors read as the workspace has them
beside the stock ones (:class:`~shiny_egg.level_colors.EditedColors`), one
selected color with its line, and Change, Revert Color, copy and paste of it,
each one step of the project's history. ``docs/editor/palettes.md`` is the
design.
"""

from __future__ import annotations

from collections.abc import Mapping

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QColorDialog, QLabel, QWidget

from shiny_egg import palettes
from shiny_egg.level_colors import EditedColors
from shiny_egg.palettes import Entry, Swatch
from shiny_egg.ui import color_clipboard
from shiny_egg.ui.color_change import ColorChange
from shiny_egg.ui.keys import window_keys
from shiny_egg.ui.messages import push_button
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.workspace import Workspace

NO_COLOR = "The clipboard has no color. Copy a swatch, or text such as #ff8000."


def entry_notes(entry: Entry) -> list[str]:
    """What selects ``entry``, where its title does not say, and the entries
    it shares colors with, a line each."""
    notes = []
    if entry.selected_by != entry.title:
        notes.append(f"Selected by {entry.selected_by}.")
    if entry.shares:
        notes.append(f"Shares colors with {', '.join(entry.shares)}.")
    return notes


class ColorWindow(ProjectWindow):
    """A window over the colors of the blob. A subclass places :attr:`line`
    and :attr:`change_button`, and supplies :attr:`swatch`,
    :meth:`_show_colors`, :meth:`_enable` and :meth:`_sync_buttons`."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._colors = EditedColors()
        #: Change's color dialog, which refreshes the window as it closes.
        self._color_change = ColorChange(self, self.refresh)
        self.line = QLabel()
        self.line.setWordWrap(True)
        self.line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.change_button = push_button("&Change...", self.change)
        standard = QKeySequence.StandardKey
        window_keys(
            self,
            (
                ("Copy Color", standard.Copy, self.copy_color),
                ("Paste Color", standard.Paste, self.paste_color),
            ),
        )

    # -- what a window supplies ------------------------------------------------

    @property
    def swatch(self) -> Swatch | None:
        """The selected color."""
        raise NotImplementedError

    def _show_colors(self, changed: bool) -> None:
        """Show the colors read, ``changed`` since last shown or not."""
        raise NotImplementedError

    def _enable(self, readable: bool) -> None:
        """Offer the colors, or none while they do not read."""
        raise NotImplementedError

    def _sync_buttons(self, idle: bool) -> None:
        """Enable the window's own buttons; ``idle`` while the colors read
        and no color dialog is up."""
        raise NotImplementedError

    # -- the colors --------------------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self._colors.enter(workspace)

    def _reread(self) -> None:
        """Read the files again where they changed, and show them."""
        changed = self._colors.read(self._workspace)
        self._enable(self._readable)
        if self._readable:
            self._show_colors(changed)
        self._sync()

    @property
    def _readable(self) -> bool:
        return self._colors.tables is not None

    def _sync(self) -> None:
        self.line.setText(
            palettes.line(self.swatch)
            if self._readable
            else f"The colors cannot be read: {self._colors.problem}"
        )
        idle = self._idle
        self.change_button.setEnabled(idle and self.swatch is not None)
        self._sync_buttons(idle)

    @property
    def _idle(self) -> bool:
        return self._readable and self.color_dialog is None

    # -- the selected color ----------------------------------------------------

    @property
    def color_dialog(self) -> QColorDialog | None:
        """The color dialog Change put up, while it is."""
        return self._color_change.dialog

    def change(self) -> None:
        """Put the color dialog up for the selected color
        (:class:`~shiny_egg.ui.color_change.ColorChange`)."""
        swatch = self.swatch
        if swatch is None or not self._idle:
            return
        self._color_change.start(self._workspace, swatch.offset, swatch.word)
        self._sync()

    def copy_color(self) -> None:
        """Copy the selected color."""
        if self.swatch is not None and self._idle:
            color_clipboard.put(self.swatch.word)

    def paste_color(self) -> None:
        """Make the selected color the clipboard's; one with no color is
        said."""
        swatch = self.swatch
        if swatch is None or not self._idle:
            return
        word = color_clipboard.taken()
        if word is None:
            self.line.setText(NO_COLOR)
            return
        self._edit({swatch.offset: word}, "Paste Color")

    def _edit(self, changes: Mapping[int, int], label: str) -> None:
        """Make ``changes`` as one step, and show them."""
        palettes.edit(self._workspace, changes, label)
        self.refresh()
