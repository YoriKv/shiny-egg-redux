"""Building a project's cartridge on a thread, with its progress on screen.

A :class:`~shiny_egg.ui.job_dialog.JobDialog`: the build cannot be dismissed
while it runs. A failure stays on screen with the reason, in a read-only box
that scrolls and can be copied from, and, when the assembler left one, its
log; a success closes the dialog and hands back the
:class:`~shiny_egg.build.Build`. Every build the window runs comes here,
and decodes the project's tracks whose file is not current first, with Qt's
decoder (:mod:`shiny_egg.ui.track_decoder`), on the build's thread.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.build import Build, BuildError, build
from shiny_egg.project import Project
from shiny_egg.ui.editor_settings_dialog import preferences as editor_preferences
from shiny_egg.ui.job_dialog import JobDialog
from shiny_egg.ui.messages import close_box
from shiny_egg.ui.track_decoder import decode

#: The least height of the box a failure's reason is shown in, in lines.
REASON_LINES = 14


class BuildDialog(JobDialog):
    refusal = BuildError

    def __init__(self, project: Project, parent: QWidget | None = None) -> None:
        super().__init__(
            QDialogButtonBox.StandardButton.Close,
            f"Building {project.name}",
            f"Building {project.name}'s cartridge.",
            parent,
        )
        self._project = project
        #: How many assembler passes run at once, as Editor Settings says.
        self._workers = editor_preferences().build_processes
        #: The assembler's log, once a build has failed and left one.
        self.log_path: Path | None = None

        #: Why a build failed: an assembler's message runs to many lines.
        self._reason = QPlainTextEdit()
        self._reason.setReadOnly(True)
        self._reason.setMinimumHeight(self.fontMetrics().lineSpacing() * REASON_LINES)
        self._reason.setVisible(False)
        layout = self.layout()
        layout.insertWidget(layout.indexOf(self._buttons), self._reason, 1)

        self._log_button = QPushButton("Show Log")
        self._log_button.setAutoDefault(False)
        self._log_button.clicked.connect(lambda: self.show_log(self.log_path))
        self._buttons.addButton(
            self._log_button, QDialogButtonBox.ButtonRole.ActionRole
        )
        # After it is added: the box shows the buttons it is given.
        self._log_button.setVisible(False)

    def work(self, on_progress: Callable[[str], None]) -> Build:
        return build(
            self._project,
            on_progress=on_progress,
            workers=self._workers,
            decode=decode,
        )

    def show_failure(self, message: str, error: Exception) -> None:
        self.log_path = error.log_path if isinstance(error, BuildError) else None
        self._reason.setPlainText(message)
        self._reason.setVisible(True)
        self._say("The cartridge could not be built.")
        self._log_button.setVisible(self.log_path is not None)

    def show_log(self, path: Path) -> None:
        LogDialog(path, self).exec()

    @classmethod
    def run(cls, project: Project, parent: QWidget | None = None) -> Build | None:
        """Build ``project``: the :class:`Build`, or ``None`` if it failed and
        the failure has been read."""
        return cls(project, parent).outcome_of_run()


class LogDialog(QDialog):
    """The assembler's whole output, read-only, in a fixed-pitch box."""

    def __init__(self, path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Build Log")
        self.resize(900, 560)
        view = QPlainTextEdit(path.read_text(encoding="utf-8", errors="replace"))
        view.setReadOnly(True)
        view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        buttons = close_box(self)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(str(path)))
        layout.addWidget(view)
        layout.addWidget(buttons)
