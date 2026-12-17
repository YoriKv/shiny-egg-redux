"""Machine-wide slots that cap the test modules running at once.

Every process that runs tests holds a slot while it runs one module's tests
(the root ``conftest.py``), so the runs of several agents interleave module by
module instead of multiplying. A slot is an OS advisory lock on one of
:func:`count` files in :func:`folder`; the OS drops a dead process's lock, so
nothing is ever stale. A waiter polls the slots every :data:`POLL` seconds,
holding a lock on a ``waiting-*`` file meanwhile; a process that comes for a
slot while another waits gives the waiter time to take it first, so a long
run's workers, which take a slot again as soon as they let one go, cannot
shut a shorter run out.

A run with workers also holds one of :func:`runs` **run slots** from before
it starts them until it ends (:func:`run_slots`): a worker waiting for a
module slot has the suite imported, so without it the memory in use grows
with the runs started, whatever the module slots allow.

A process that holds a slot marks its environment with :data:`HELD_ENV`, and a
run that starts with the mark set takes none: a test that runs a nested
pytest already holds the slot its child would wait for.
"""

from __future__ import annotations

import contextlib
import getpass
import os
import re
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from yi_tools.file_lock import try_lock, unlock

#: How many slots there are; ``0`` turns them off.
COUNT_ENV = "YI_TEST_SLOTS"
#: How many runs may have their workers up at the same time; ``0`` turns the gate off.
RUNS_ENV = "YI_TEST_RUNS"
#: Set in the environment of a process that holds a slot, and its children's.
HELD_ENV = "YI_TEST_SLOT_HELD"
#: How often a waiter tries the slots again, in seconds.
POLL = 0.25


def count(environ: dict[str, str] | os._Environ = os.environ) -> int:
    """The number of slots: ``$YI_TEST_SLOTS``, or half the logical CPUs and
    at least 2; ``0`` when this process's parent holds one."""
    return _number(environ, COUNT_ENV, max(2, (os.cpu_count() or 2) // 2))


def runs(environ: dict[str, str] | os._Environ = os.environ) -> int:
    """The number of run slots: ``$YI_TEST_RUNS``, or 2; ``0`` when this
    process's parent holds a slot."""
    return _number(environ, RUNS_ENV, 2)


def _number(environ: dict[str, str] | os._Environ, name: str, default: int) -> int:
    if environ.get(HELD_ENV):
        return 0
    value = environ.get(name, "").strip()
    if not value:
        return default
    if not value.isdigit():
        raise ValueError(f"{name}={value!r}: not a whole number of slots")
    return int(value)


def folder() -> Path:
    """The slot files' folder: one per user, under the system temp directory."""
    user = re.sub(r"[^\w.-]", "_", getpass.getuser())
    return Path(tempfile.gettempdir()) / f"yi-test-slots-{user}"


def run_slots() -> Slots:
    """The run slots, in a folder of their own. Holding one leaves the
    environment unmarked: the run's workers still take module slots."""
    return Slots(runs(), folder() / "runs", marks=False)


class Slots:
    """``total`` slots in ``where``, held one at a time by this process;
    holding one sets :data:`HELD_ENV` unless not ``marks``."""

    def __init__(
        self, total: int, where: Path | None = None, *, marks: bool = True
    ) -> None:
        self.total = total
        self.folder = folder() if where is None else where
        self.marks = marks
        #: Seconds spent waiting for a slot, in all.
        self.waited = 0.0
        self._fd: int | None = None

    @property
    def held(self) -> bool:
        return self._fd is not None

    def acquire(self, waiting: Callable[[], None] | None = None) -> None:
        """Hold a free slot, waiting for one first; a no-op when one is held or
        there are none. ``waiting`` is called once, when no slot is free."""
        if self._fd is not None or not self.total:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        start = time.monotonic()
        if self._others_wait():
            time.sleep(POLL * 1.5)
        fd = self._try_all()
        if fd is None:
            if waiting is not None:
                waiting()
            marker = self._mark_waiting()
            try:
                while (fd := self._try_all()) is None:
                    time.sleep(POLL)
            finally:
                _unmark(marker)
        self.waited += time.monotonic() - start
        self._fd = fd
        if self.marks:
            os.environ[HELD_ENV] = "1"

    def release(self) -> None:
        """Let the held slot go; a no-op when none is held."""
        if self._fd is None:
            return
        fd, self._fd = self._fd, None
        try:
            unlock(fd)
        finally:
            os.close(fd)

    def _mark_waiting(self) -> tuple[int, Path]:
        """A locked file that says this process waits, for as long as it does."""
        path = self.folder / f"waiting-{os.getpid()}-{id(self)}"
        fd = os.open(path, os.O_RDWR | os.O_CREAT)
        if not try_lock(fd):
            raise RuntimeError(f"{path} is locked by another process")
        return fd, path

    def _others_wait(self) -> bool:
        """Whether a live process waits for a slot; deletes a dead one's
        marker."""
        for path in self.folder.glob("waiting-*"):
            try:
                fd = os.open(path, os.O_RDWR)
            except FileNotFoundError:
                continue
            if not try_lock(fd):
                os.close(fd)
                return True
            _unmark((fd, path))
        return False

    def _try_all(self) -> int | None:
        for index in range(self.total):
            fd = os.open(self.folder / f"slot-{index}", os.O_RDWR | os.O_CREAT)
            if try_lock(fd):
                return fd
            os.close(fd)
        return None


def _unmark(marker: tuple[int, Path]) -> None:
    fd, path = marker
    unlock(fd)
    os.close(fd)
    # On Windows another process may hold the file open: it deletes it later.
    with contextlib.suppress(FileNotFoundError, PermissionError):
        path.unlink()
