"""A long job on a thread, with what it is doing on screen.

What the build and the extraction have in common: many seconds of blocking
work that says what it is doing and can fail with something the person has to
read. A job whose lines carry their share of it
(:class:`yi_tools.progress.Progress`) moves the bar to that share, never back;
one whose lines do not leaves the bar busy. The job runs on a :class:`QThread`; the
dialog repaints, shows its last progress line, and **cannot be dismissed while
it runs**: nothing stops either job part-way with anything usable left behind,
and a dialog gone with its thread still running would read as "cancelled"
while the job went on writing. A success closes the dialog with the result in
:attr:`JobDialog.outcome`; a failure stays up, worded by the subclass.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.ui.messages import failure_text
from yi_tools.progress import Say

#: The dialog's least width, in average characters of its font.
STATUS_COLUMNS = 72
#: The bar's steps, for a job that says how far along it is.
STEPS = 1000


class _Worker(QObject):
    """Runs the job off the UI thread and reports by signal. Every exception
    is reported: a thread has no caller to raise to."""

    #: The line as the job said it: a ``str`` signal would drop its share.
    progress = Signal(object)
    done = Signal(object)
    failed = Signal(object)

    def __init__(self, work: Callable[[Say], object]) -> None:
        super().__init__()
        self._work = work

    def run(self) -> None:
        try:
            result = self._work(self.progress.emit)
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self.failed.emit(error)
        else:
            self.done.emit(result)


class JobDialog(QDialog):
    """A modal that owns one job and the thread it runs on.

    Given a ``lead``, the dialog lays it out over :attr:`_status`,
    :attr:`_progress` and :attr:`_buttons`; without one, the subclass lays
    them out among its own widgets. A subclass gives :meth:`work`,
    :attr:`refusal` and :meth:`show_failure`.
    """

    #: What the job raises to refuse. Its message is shown as it is; anything
    #: else is a bug, shown with its type rather than lost on the thread.
    refusal: type[Exception]

    def __init__(
        self,
        buttons: QDialogButtonBox.StandardButton,
        title: str,
        lead: str | None,
        parent: QWidget | None,
    ) -> None:
        super().__init__(parent)
        self.setModal(True)
        self.setWindowTitle(f"{APP_NAME} - {title}")
        self._thread: QThread | None = None
        self._worker: _Worker | None = None
        #: What the job returned, once it has succeeded.
        self.outcome: object | None = None

        self._status = QLabel()
        self._status.setWordWrap(True)
        # Wide enough for a progress line: a wrapped label alone asks for
        # almost no width, and the dialog would be sized by its title.
        self.setMinimumWidth(self.fontMetrics().averageCharWidth() * STATUS_COLUMNS)
        self._progress = QProgressBar()
        # The bar is beside its line, which says what the share is of.
        self._progress.setTextVisible(False)
        self._buttons = QDialogButtonBox(buttons)
        self._buttons.rejected.connect(self.reject)
        if lead is not None:
            self._status.setText("Starting...")
            self._lead = QLabel(lead)
            self._lead.setWordWrap(True)
            layout = QVBoxLayout(self)
            layout.addWidget(self._lead)
            layout.addWidget(self._status)
            layout.addWidget(self._progress)
            layout.addWidget(self._buttons)

    def work(self, on_progress: Say) -> object:
        """The job. Runs on the thread, so it touches no widget."""
        raise NotImplementedError

    def show_failure(self, message: str, error: Exception) -> None:
        """Word a failure on screen."""
        raise NotImplementedError

    @property
    def running(self) -> bool:
        return self._thread is not None

    def start(self) -> None:
        """Begin; separate from construction so a test can look first."""
        self._worker = _Worker(self.work)
        self._thread = QThread(self)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._hear)
        self._worker.done.connect(self._done)
        self._worker.failed.connect(self._failed)
        self._progress.setRange(0, 0)  # busy, until the job says how far
        self._busy(True)
        self._thread.start()

    def outcome_of_run(self) -> object | None:
        """Start, wait, and answer the outcome; ``None`` once a failure has
        been read."""
        self.start()
        accepted = self.exec() == QDialog.DialogCode.Accepted
        return self.outcome if accepted else None

    def _hear(self, line: str) -> None:
        """Show a line of the job's, and the share of the job it carries. A
        line without one leaves the bar as it is."""
        done = getattr(line, "done", None)
        if done is not None:
            reached = max(self._progress.value(), round(done * STEPS))
            self._progress.setRange(0, STEPS)
            self._progress.setValue(reached)
        self._say(line)

    def _say(self, text: str) -> None:
        """Show ``text`` as the status, growing to fit it. The dialog never
        shrinks back, so it does not jump about between lines."""
        self._status.setText(text)
        self.layout().activate()
        self.resize(self.size().expandedTo(self.sizeHint()))

    def _busy(self, busy: bool) -> None:
        self._progress.setVisible(busy)
        self._buttons.setEnabled(not busy)

    def _stop(self) -> None:
        """Wind the thread up and wait for it, so it never outlives this."""
        self._thread.quit()
        self._thread.wait()
        self._thread = None
        self._worker = None

    def _done(self, result: object) -> None:
        self.outcome = result
        self._stop()
        self.accept()

    def _failed(self, error: Exception) -> None:
        self._stop()
        self._busy(False)
        self.show_failure(failure_text(error, self.refusal), error)

    def reject(self) -> None:  # noqa: D102 - Qt override
        # Escape, the dismiss button and the window's own close all end here;
        # QDialog's closeEvent ignores the close while the dialog is still up.
        if not self.running:
            super().reject()
