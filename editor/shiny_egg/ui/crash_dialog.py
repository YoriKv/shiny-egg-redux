"""The window where the cartridge stopping is shown: the report of
:mod:`shiny_egg.crash`, its calls, stack, SuperFX section and trace behind
disclosures, and Copy.
In a test run it asks what to do with the stopped run; a render's and an
entry's only tell. ``docs/editor/test-debugging.md`` is the design."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.crash import CrashReport
from shiny_egg.ui.messages import heading, note
from shiny_egg.ui.play_controller import AT_BREAK, HUNG

#: What :meth:`CrashDialog.ask` answers besides ``None``, which is stopping.
CONTINUE = "continue"
RESTART = "restart"


class CrashDialog(QDialog):
    """``report`` shown, with the choices ``how`` leaves a run
    (:attr:`~shiny_egg.ui.play_controller.PlayController.broke`): at a
    break Continue and Stop Run, hung Restart and Stop Run, otherwise
    Close. Closing is stopping."""

    def __init__(
        self, report: CrashReport, how: str | None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.report = report
        self._chosen: str | None = None
        self.setWindowTitle(f"{report.cause.upper()} - {APP_NAME}")
        fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        layout = QVBoxLayout(self)
        layout.addWidget(heading(report.title))
        if report.during:
            layout.addWidget(QLabel(f"While {report.during}."))
        if report.patch:
            layout.addWidget(QLabel(report.patch_note()))
        layout.addWidget(note(report.cause_note()))
        if how == AT_BREAK:
            layout.addWidget(
                note(
                    "The run is stopped before it. Continue executes it, and "
                    "the cartridge's own vector takes it from there."
                )
            )
        state = QLabel("\n".join([*report.registers(), "", *report.game()]))
        state.setFont(fixed)
        state.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(state)

        self.calls_toggle, self.calls = self._disclosed(
            layout,
            report.calls_heading(),
            [call.as_text() for call in report.calls],
            fixed,
        )
        self.stack_toggle, self.stack = self._disclosed(
            layout, report.stack_heading(), report.stack_rows(), fixed
        )
        self.superfx_toggle = self.superfx = None
        self.trace_toggle = self.trace = None
        superfx = report.superfx
        if superfx is not None:
            # Open from the start when it had a hand in the stop; else shut,
            # so a plain 65816 report leads with its own state.
            self.superfx_toggle, self.superfx = self._disclosed(
                layout, superfx.heading(), superfx.lines(), fixed
            )
            self.superfx_toggle.setChecked(report.implicates_superfx)
            if superfx.trace:
                self.trace_toggle, self.trace = self._disclosed(
                    layout,
                    superfx.trace_heading(),
                    [line.as_text() for line in superfx.trace],
                    fixed,
                )

        Role = QDialogButtonBox.ButtonRole
        self.buttons = QDialogButtonBox()
        self.copy_button = self.buttons.addButton("&Copy", Role.ActionRole)
        self.copy_button.clicked.connect(self.copy)
        self.continue_button = self.restart_button = self.stop_button = None
        if how == AT_BREAK:
            self.continue_button = self._choice("C&ontinue", CONTINUE)
        if how == HUNG:
            self.restart_button = self._choice("&Restart", RESTART)
        if how in (AT_BREAK, HUNG):
            self.stop_button = self.buttons.addButton("&Stop Run", Role.RejectRole)
            (self.continue_button or self.restart_button).setDefault(True)
        else:
            self.buttons.addButton(QDialogButtonBox.StandardButton.Close)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    def _choice(self, text: str, chosen: str) -> QPushButton:
        button = self.buttons.addButton(text, QDialogButtonBox.ButtonRole.AcceptRole)
        button.clicked.connect(lambda: self._choose(chosen))
        return button

    def _choose(self, chosen: str) -> None:
        self._chosen = chosen
        self.accept()

    def _disclosed(
        self, layout: QVBoxLayout, title: str, rows: list[str], font
    ) -> tuple[QToolButton, QLabel]:
        """A heading that shows ``rows`` below it when pressed, hidden at
        first; disabled when there are none."""
        toggle = QToolButton()
        toggle.setText(title)
        toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toggle.setCheckable(True)
        toggle.setAutoRaise(True)
        toggle.setArrowType(Qt.ArrowType.RightArrow)
        toggle.setEnabled(bool(rows))
        body = QLabel("\n".join(rows))
        body.setFont(font)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setVisible(False)

        def show(shown: bool) -> None:
            body.setVisible(shown)
            toggle.setArrowType(
                Qt.ArrowType.DownArrow if shown else Qt.ArrowType.RightArrow
            )
            self.adjustSize()

        toggle.toggled.connect(show)
        layout.addWidget(toggle)
        layout.addWidget(body)
        return toggle, body

    def ask(self) -> str | None:
        """Show the dialog until it is answered: :data:`CONTINUE`,
        :data:`RESTART`, or ``None`` for Stop Run, Close and closing."""
        self.exec()
        return self._chosen

    def copy(self) -> None:
        """The whole report onto the clipboard, as text."""
        QGuiApplication.clipboard().setText(self.report.as_text())
