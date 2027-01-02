"""What Project > Patches and Project > Sprites share: a dialog over
files of the project's own folder that writes through as it is used, so
there is no OK and Cancel, and that reads the folder again whenever it is
activated, since its files are edited outside it.

The modals it asks with are methods, so a test replaces them: whether to go
on (:meth:`WriteThroughDialog._confirm`), opening a file in the system's
editor for it (:meth:`WriteThroughDialog._open`) and saying what failed
(:meth:`WriteThroughDialog._alert`).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QDialog

from shiny_egg.ui.messages import came_forward, confirm, open_file, warn

#: A row the build would refuse: its title's mark.
PROBLEM_MARK = "(will not build)"


class WriteThroughDialog(QDialog):
    """A dialog over a folder of files, read again on activation while it
    shows."""

    def refill(self) -> None:
        """Read the folder from disk and draw it."""
        raise NotImplementedError

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt override
        # Edited outside: activated again, the dialog reads them.
        if came_forward(self, event):
            self.refill()
        super().changeEvent(event)

    def _confirm(self, message: str, detail: str, action: str) -> bool:
        return confirm(self, message, detail, action)

    def _open(self, path: Path) -> bool:
        return open_file(path)

    def _alert(self, message: str, detail: str) -> None:
        warn(self, message, detail)
