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
from pathlib import Path

#: How many slots there are; ``0`` turns them off.
COUNT_ENV = "YI_TEST_SLOTS"
#: Set in the environment of a process that holds a slot, and its children's.
HELD_ENV = "YI_TEST_SLOT_HELD"
#: How often a waiter tries the slots again, in seconds.
POLL = 0.25

if os.name == "nt":
    import msvcrt

    def _try_lock(fd: int) -> bool:
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def _unlock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _try_lock(fd: int) -> bool:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True

    def _unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


def count(environ: dict[str, str] | os._Environ = os.environ) -> int:
    """The number of slots: ``$YI_TEST_SLOTS``, or half the logical CPUs and
    at least 2; ``0`` when this process's parent holds one."""
    if environ.get(HELD_ENV):
        return 0
    value = environ.get(COUNT_ENV, "").strip()
    if not value:
        return max(2, (os.cpu_count() or 2) // 2)
    if not value.isdigit():
        raise ValueError(f"{COUNT_ENV}={value!r}: not a whole number of slots")
    return int(value)


def folder() -> Path:
    """The slot files' folder: one per user, under the system temp directory."""
    user = re.sub(r"[^\w.-]", "_", getpass.getuser())
    return Path(tempfile.gettempdir()) / f"yi-test-slots-{user}"


class Slots:
    """``total`` slots in ``where``, held one at a time by this process."""

    def __init__(self, total: int, where: Path | None = None) -> None:
        self.total = total
        self.folder = folder() if where is None else where
        #: Seconds spent waiting for a slot, in all.
        self.waited = 0.0
        self._fd: int | None = None

    @property
    def held(self) -> bool:
        return self._fd is not None

    def acquire(self) -> None:
        """Hold a free slot, waiting for one first; a no-op when one is held or
        there are none."""
        if self._fd is not None or not self.total:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        start = time.monotonic()
        if self._others_wait():
            time.sleep(POLL * 1.5)
        fd = self._try_all()
        if fd is None:
            marker = self._mark_waiting()
            try:
                while (fd := self._try_all()) is None:
                    time.sleep(POLL)
            finally:
                _unmark(marker)
        self.waited += time.monotonic() - start
        self._fd = fd
        os.environ[HELD_ENV] = "1"

    def release(self) -> None:
        """Let the held slot go; a no-op when none is held."""
        if self._fd is None:
            return
        fd, self._fd = self._fd, None
        try:
            _unlock(fd)
        finally:
            os.close(fd)

    def _mark_waiting(self) -> tuple[int, Path]:
        """A locked file that says this process waits, for as long as it does."""
        path = self.folder / f"waiting-{os.getpid()}-{id(self)}"
        fd = os.open(path, os.O_RDWR | os.O_CREAT)
        if not _try_lock(fd):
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
            if not _try_lock(fd):
                os.close(fd)
                return True
            _unmark((fd, path))
        return False

    def _try_all(self) -> int | None:
        for index in range(self.total):
            fd = os.open(self.folder / f"slot-{index}", os.O_RDWR | os.O_CREAT)
            if _try_lock(fd):
                return fd
            os.close(fd)
        return None


def _unmark(marker: tuple[int, Path]) -> None:
    fd, path = marker
    _unlock(fd)
    os.close(fd)
    # On Windows another process may hold the file open: it deletes it later.
    with contextlib.suppress(FileNotFoundError, PermissionError):
        path.unlink()
