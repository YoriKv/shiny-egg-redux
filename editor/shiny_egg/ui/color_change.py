"""One color of the palette blob changed through the color dialog: what
Project > Palettes' Change and the Pixel Editor's pens share.

The dialog recolors nothing while a button is held: its color is staged,
without a step, when a mouse button is released inside it or a typed value
is committed, so the canvas follows the pick. OK records one step on the
project's history, "Change Color" unless the caller names another; Cancel
puts the blob's file back as it was.
``docs/editor/palettes.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QColorDialog,
    QDialog,
    QLineEdit,
    QWidget,
)

from shiny_egg import palette_map, palettes
from shiny_egg.palettes import DOCUMENT
from shiny_egg.workspace import Workspace

#: The step OK records.
CHANGE_COLOR = "Change Color"


class ColorChange(QObject):
    """The color dialog over one blob offset at a time, parented to
    ``parent``; ``ended`` hears it close, OK or Cancel. OK's step is
    called ``label``."""

    def __init__(
        self, parent: QWidget, ended: Callable[[], None], label: str = CHANGE_COLOR
    ) -> None:
        super().__init__(parent)
        self._parent = parent
        self._ended = ended
        self._label = label
        #: The dialog up, while it is.
        self.dialog: QColorDialog | None = None
        self._workspace: Workspace | None = None
        #: The blob offset changed and the document before the pick.
        self._picking: tuple[int, bytes] | None = None
        #: The color the pick last staged, or started on.
        self._staged: int | None = None

    def start(self, workspace: Workspace, offset: int, word: int) -> None:
        """Put the color dialog up for the color ``word`` at blob ``offset``
        of ``workspace``'s document. One pick at a time: asking while the
        dialog is up is a caller's mistake."""
        if self.dialog is not None:
            raise RuntimeError("a color is already being changed")
        self._workspace = workspace
        self._picking = offset, workspace.read_file(DOCUMENT)
        self._staged = word
        dialog = QColorDialog(QColor(*palettes.rgb(word)), self._parent)
        dialog.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
        dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        # The non-native dialog's widgets are made with it: a release over
        # any of them ends a drag or a click.
        for widget in (dialog, *dialog.findChildren(QWidget)):
            widget.installEventFilter(self)
        for field in dialog.findChildren(QAbstractSpinBox) + dialog.findChildren(
            QLineEdit
        ):
            field.editingFinished.connect(self._stage_current)
        dialog.finished.connect(self._finished)
        self.dialog = dialog
        dialog.open()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        """A mouse button released inside the color dialog stages its
        color once the widget has taken the release."""
        if event.type() is QEvent.Type.MouseButtonRelease and self.dialog is not None:
            QTimer.singleShot(0, self._stage_current)
        return False

    def _stage_current(self) -> None:
        """Stage the dialog's color, 15-bit, when it is not the one the
        pick last staged."""
        dialog = self.dialog
        if dialog is None:
            return
        current = dialog.currentColor()
        word = palettes.color(current.red(), current.green(), current.blue())
        if word != self._staged:
            self._staged = word
            palettes.stage(self._workspace, {self._picking[0]: word})

    def _finished(self, result: int) -> None:
        dialog, self.dialog = self.dialog, None
        workspace, self._workspace = self._workspace, None
        offset, before = self._picking
        self._picking = None
        self._staged = None
        if result == QDialog.DialogCode.Accepted:
            chosen = dialog.selectedColor()
            word = palettes.color(chosen.red(), chosen.green(), chosen.blue())
            now = palettes.blob(workspace.read_file(DOCUMENT).decode("utf-8"))
            if palette_map.word(now, offset) != word:
                palettes.stage(workspace, {offset: word})
            palettes.record(workspace, before, self._label)
        else:
            workspace.put(DOCUMENT, before)
        dialog.deleteLater()
        self._ended()
