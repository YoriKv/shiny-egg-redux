"""Asking for the cartridge image and extracting the game data from it.

The image is judged the moment it is chosen (:func:`shiny_egg.setup.check_cart`),
so one that cannot be used is refused by name before anything is written and
Extract stays disabled. The extraction is a
:class:`~shiny_egg.ui.job_dialog.JobDialog` job: it cannot be dismissed while
it runs, a failure stays up with the reason, and a success closes the dialog.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, setup
from shiny_egg.project import TARGET
from shiny_egg.setup import SetupError
from shiny_egg.ui.job_dialog import JobDialog
from shiny_egg.ui.settings import load_folder_setting, save_folder_setting

#: The folder the last cartridge image was chosen from.
CART_FOLDER_KEY = "cartridge/folder"

#: The file choosers' filter, for a cartridge image read or written.
ROM_FILTER = "SNES ROM images (*.sfc *.smc);;All files (*)"


class ExtractDialog(JobDialog):
    """``dismiss`` labels the way out: **Quit** before the window shows, where
    there is no editor behind the dialog to go back to."""

    refusal = SetupError

    def __init__(self, parent: QWidget | None, dismiss: str) -> None:
        super().__init__(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            "Game Data",
            None,
            parent,
        )
        self._cart: Path | None = None

        explanation = QLabel(
            f"{APP_NAME} builds Yoshi's Island from its disassembly. The game's "
            f"graphics, levels and music are not distributed with it: they are "
            f"extracted from your own cartridge image.\n\n"
            f"Choose an unmodified image of the {TARGET.label} release, with "
            f"or without a copier header. It is read, never written, and is "
            f"needed only this once."
        )
        explanation.setWordWrap(True)

        self._path = QLineEdit()
        self._path.setReadOnly(True)
        self._path.setPlaceholderText("No cartridge image chosen")
        self._browse = QPushButton("Choose...")
        self._browse.setAutoDefault(False)
        self._browse.clicked.connect(self._choose)
        chooser = QHBoxLayout()
        chooser.addWidget(self._path, 1)
        chooser.addWidget(self._browse)

        self._extract = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        self._extract.setText("Extract")
        self._extract.setEnabled(False)
        self._buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(dismiss)
        self._buttons.accepted.connect(self._start)
        self._progress.setVisible(False)

        layout = QVBoxLayout(self)
        layout.addWidget(explanation)
        layout.addLayout(chooser)
        layout.addWidget(self._status)
        layout.addWidget(self._progress)
        layout.addWidget(self._buttons)

    def _choose(self) -> None:
        chosen = self._pick(load_folder_setting(CART_FOLDER_KEY))
        if chosen is None:
            return
        save_folder_setting(CART_FOLDER_KEY, chosen)
        self.set_cart(chosen)

    def _pick(self, folder: Path) -> Path | None:
        """The image to use, or ``None`` if the chooser was cancelled. A
        method so the tests can replace it."""
        chosen, _ = QFileDialog.getOpenFileName(
            self, f"{APP_NAME} - Cartridge Image", str(folder), ROM_FILTER
        )
        return Path(chosen) if chosen else None

    def set_cart(self, cart: Path) -> None:
        """Take ``cart`` as the choice, saying at once whether it will do."""
        self._path.setText(str(cart))
        try:
            setup.check_cart(cart)
        except SetupError as error:
            self._cart = None
            self._say(str(error))
        else:
            self._cart = cart
            self._say(f"{cart.name} is {TARGET.label}. Ready to extract.")
        self._extract.setEnabled(self._cart is not None)

    def _start(self) -> None:
        # Return reaches here without passing the disabled button.
        if self._cart is not None and not self.running:
            self.start()

    def _busy(self, busy: bool) -> None:
        super()._busy(busy)
        self._browse.setEnabled(not busy)

    def work(self, on_progress: Callable[[str], None]) -> object:
        return setup.extract_assets(self._cart, on_progress)

    def show_failure(self, message: str, error: Exception) -> None:
        self._say(f"The game data could not be extracted.\n\n{message}")

    @classmethod
    def run(cls, parent: QWidget | None, dismiss: str) -> bool:
        """Ask and extract. ``False`` if dismissed without an extraction."""
        return cls(parent, dismiss).exec() == QDialog.DialogCode.Accepted
