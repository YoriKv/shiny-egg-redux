"""Work read off the UI thread, and only the newest answer delivered.

A window that reads the disk for long enough to be felt (the memory map, the
Levels window's rows, the saved headers, the stages, a feature's price) asks
its :class:`Reader`: the reader runs a plain callable on a thread of its own
and hands the answer back on the UI thread. Only the newest asking is
answered: one superseded, or forgotten, is skipped when its turn on the
thread comes, or dropped when it lands if it was already running. A raised
exception is handed back too, to the failure callback the asker must give: a
thread has no caller to raise to.

The callable runs on the thread, so it touches no widget and no state the
UI thread changes: a workspace goes as its frozen view
(:meth:`shiny_egg.workspace.Workspace.view`). ``docs/editor/architecture.md``
"Threads and processes" is where it sits.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEventLoop, QObject, QThread, Signal, Slot


class _Worker(QObject):
    """Runs each job on the thread that is still wanted when its turn comes.
    Every exception is reported."""

    answered = Signal(int, object)
    failed = Signal(int, object)

    def __init__(self) -> None:
        super().__init__()
        #: The serial of the asking still wanted, ``0`` for none. Written on
        #: the UI thread and read on this one with no lock: one attribute's
        #: store and load are each atomic, and a job read as wanted just
        #: before it stops being so only runs to an answer dropped on landing.
        self.wanted = 0

    @Slot(int, object)
    def run(self, serial: int, job: Callable[[], object]) -> None:
        if serial != self.wanted:
            return
        try:
            result = job()
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self.failed.emit(serial, error)
        else:
            self.answered.emit(serial, result)


class Reader(QObject):
    """One thread, one job at a time, the newest asking answered.

    The thread starts at the first :meth:`ask` and ends at :meth:`close`,
    which its owner calls as it closes; a reader closed is asked again as
    new."""

    _ask = Signal(int, object)

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._thread: QThread | None = None
        self._worker: _Worker | None = None
        self._serial = 0
        #: The newest asking and where its answer goes, until it lands.
        self._waiting: (
            tuple[int, Callable[[object], None], Callable[[Exception], None]] | None
        ) = None
        #: The loop :meth:`wait_for` runs, quit when its asking is superseded.
        self._loop: QEventLoop | None = None

    @property
    def reading(self) -> bool:
        """An asking is not answered yet."""
        return self._waiting is not None

    def ask(
        self,
        job: Callable[[], object],
        done: Callable[[object], None],
        failed: Callable[[Exception], None],
    ) -> None:
        """Run ``job`` on the thread and hand its result to ``done``, or what
        it raised to ``failed``, on the UI thread, unless asked again or told
        to :meth:`forget` first."""
        if self._thread is None:
            # Held here: a worker nothing in Python holds is collected.
            self._worker = _Worker()
            self._thread = QThread(self)
            self._worker.moveToThread(self._thread)
            self._ask.connect(self._worker.run)
            self._worker.answered.connect(self._answered)
            self._worker.failed.connect(self._failed)
            self._thread.start()
        if self._loop is not None:
            self._loop.quit()
        self._serial += 1
        self._waiting = (self._serial, done, failed)
        self._worker.wanted = self._serial
        self._ask.emit(self._serial, job)

    def wait_for[T](self, job: Callable[[], T]) -> T:
        """Run ``job`` on the thread and wait for it, the UI thread's events
        handled meanwhile; what it returns, or raise what it raised. The
        caller keeps the person from asking for anything else while it
        waits."""
        answer: list[tuple[bool, object]] = []
        # A loop of its own that the answer quits: processEvents with
        # WaitForMoreEvents does not return on Windows once a posted answer
        # has been handled, so a loop around it waits forever.
        loop = QEventLoop()

        def land(entry: tuple[bool, object]) -> None:
            answer.append(entry)
            loop.quit()

        self.ask(
            job,
            lambda result: land((True, result)),
            lambda error: land((False, error)),
        )
        self._loop = loop
        try:
            loop.exec()
        finally:
            self._loop = None
        if not answer:
            raise RuntimeError("a reading waited for was superseded")
        ok, value = answer[0]
        if not ok:
            raise value
        return value

    def forget(self) -> None:
        """Answer nothing asked so far, and run none of it not yet begun."""
        self._waiting = None
        if self._worker is not None:
            self._worker.wanted = 0
        if self._loop is not None:
            self._loop.quit()

    def close(self) -> None:
        """End the thread, waiting for a job in flight, so it never outlives
        its owner. Nothing asked before is answered."""
        self.forget()
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
            self._thread = None
            self._worker = None

    def _landed(
        self, serial: int
    ) -> tuple[Callable[[object], None], Callable[[Exception], None]] | None:
        """Where the answer of ``serial`` goes; ``None`` for one superseded
        or forgotten."""
        if self._waiting is None or self._waiting[0] != serial:
            return None
        _, done, failed = self._waiting
        self._waiting = None
        return done, failed

    def _answered(self, serial: int, result: object) -> None:
        if (landed := self._landed(serial)) is not None:
            landed[0](result)

    def _failed(self, serial: int, error: Exception) -> None:
        if (landed := self._landed(serial)) is not None:
            landed[1](error)
