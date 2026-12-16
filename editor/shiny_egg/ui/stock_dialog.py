"""The stock cartridge's image, built on a thread where it must be, with its
progress on screen: what File > Export BPS Patch... makes its patch against.

A :class:`~shiny_egg.ui.job_dialog.JobDialog` over
:func:`shiny_egg.stock_build.stock`, which reuses the build on disk while its
inputs are unchanged, so after the first time the dialog barely shows. A
failure stays on screen with the reason.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QDialogButtonBox, QWidget

from shiny_egg.build import BuildError
from shiny_egg.project import Project
from shiny_egg.stock_build import stock
from shiny_egg.ui.editor_settings_dialog import preferences as editor_preferences
from shiny_egg.ui.job_dialog import JobDialog


class StockDialog(JobDialog):
    refusal = BuildError

    def __init__(self, project: Project, parent: QWidget | None = None) -> None:
        super().__init__(
            QDialogButtonBox.StandardButton.Close,
            "Stock Cartridge",
            "Getting the original game ready. The first time, it is built first, "
            "which takes longer.",
            parent,
        )
        self._project = project
        #: How many assembler passes run at once, as Editor Settings says.
        self._workers = editor_preferences().build_processes

    def work(self, on_progress: Callable[[str], None]) -> bytes:
        return stock(self._project, on_progress, self._workers).image

    def show_failure(self, message: str, error: Exception) -> None:
        self._say(f"The original game could not be built.\n\n{message}")

    @classmethod
    def run(cls, project: Project, parent: QWidget | None = None) -> bytes | None:
        """The stock cartridge's image, or ``None`` if its build failed and
        the failure has been read."""
        return cls(project, parent).outcome_of_run()
