"""One build at a time per output directory, across processes.

A build deletes and rewrites the ROM and its symbol files in place, so two
builds into one directory corrupt each other. :func:`build_lock` holds
:data:`LOCK_NAME` in the output directory for the length of a build: a file
created exclusively, which excludes between a WSL and a Windows process on
the same NTFS folder, where byte-range locks do not agree. A second caller
waits for it.

The holder refreshes the file's modification time every :data:`HEARTBEAT`
seconds. A waiter that sees neither that nor the file itself change for
:data:`ABANDONED` seconds of its own clock takes the holder for dead and
deletes the file; no clock is compared across processes, since WSL's runs
apart from Windows'. :data:`ABANDONED` outlasts any one asar pass, so a pass
left running by a killed holder has ended by then. Waiters delete an
abandoned lock one at a time, under ``<lock>.break``.

Held again by the thread that holds it, it is a no-op: :func:`build_rom`
holds it around :func:`assemble`, which holds it for its other callers.
"""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from yi_tools.asar import AsarError

#: The lock's name in the output directory: build output, never an input.
LOCK_NAME = ".build.lock"

#: How often the holder refreshes the lock, in seconds.
HEARTBEAT = 5.0
#: How long a lock may go unrefreshed before a waiter deletes it, in seconds.
ABANDONED = 120.0
#: How often a waiter looks again, in seconds.
POLL = 0.5

_held = threading.local()


class BuildLockError(AsarError):
    """The lock could not be held as a build needs it."""


@contextmanager
def build_lock(
    output_dir: Path, on_progress: Callable[[str], None] | None = None
) -> Iterator[int]:
    """Hold ``output_dir``'s build lock for the block, waiting for another
    holder first (saying so through ``on_progress``). Yields the lock's
    creation time in nanoseconds, on the filesystem's clock: the moment
    before which the build has read nothing."""
    output_dir = output_dir.resolve()
    held: dict[Path, int] = _held.__dict__.setdefault("dirs", {})
    if output_dir in held:
        yield held[output_dir]
        return
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / LOCK_NAME
    text = f"pid {os.getpid()} on {_host()}\n{uuid.uuid4().hex}\n"
    stamp = _acquire(path, text, on_progress)
    held[output_dir] = stamp
    stop = threading.Event()
    beat = threading.Thread(target=_heartbeat, args=(path, stop), daemon=True)
    beat.start()
    try:
        yield stamp
    finally:
        stop.set()
        beat.join()
        del held[output_dir]
        _release(path, text)


def _acquire(path: Path, text: str, say: Callable[[str], None] | None) -> int:
    """Create the lock holding ``text``, waiting for it first; its mtime."""
    watched: tuple[tuple[int, int], float] | None = None
    broken: tuple[int, int] | None = None
    told = False
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            pass
        else:
            try:
                os.write(fd, text.encode())
            finally:
                os.close(fd)
            return path.stat().st_mtime_ns
        seen = _observe(path)
        if seen is None:
            continue
        if say and not told:
            holder = _holder(path)
            say(f"waiting for the build already running in {path.parent} ({holder})")
            told = True
        now = time.monotonic()
        if watched is None or watched[0] != seen:
            watched = (seen, now)
        elif now - watched[1] >= ABANDONED:
            if seen == broken:
                raise BuildLockError(
                    f"{path} has not changed in {ABANDONED:.0f} s, and "
                    f"{path.name}.break beside it is left by a process that "
                    f"died deleting it -- delete both and build again"
                )
            _break(path, seen, say)
            broken, watched = seen, None
            continue
        time.sleep(POLL)


def _host() -> str:
    return f"{socket.gethostname()} ({sys.platform})"


def _observe(path: Path) -> tuple[int, int] | None:
    """The lock's modification time and file id, or ``None`` once it is
    gone. A stat, never a read: on Windows an open file cannot be deleted."""
    try:
        found = path.stat()
    except FileNotFoundError:
        return None
    return found.st_mtime_ns, found.st_ino


def _holder(path: Path) -> str:
    """Who holds the lock, as it says; for messages only."""
    try:
        said = path.read_text(encoding="utf-8").partition("\n")[0]
    except OSError:
        return "a build ending"
    return said or "a build starting"


def _break(
    path: Path, seen: tuple[int, int], say: Callable[[str], None] | None
) -> None:
    """Delete the lock if it is still as ``seen``, one waiter at a time."""
    breaker = path.with_name(f"{path.name}.break")
    try:
        fd = os.open(breaker, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return
    os.close(fd)
    try:
        if _observe(path) == seen:
            holder = _holder(path)
            _unlink(path)
            if say:
                say(
                    f"deleted {path}: its holder, {holder}, has not refreshed it "
                    f"in {ABANDONED:.0f} s"
                )
    finally:
        _unlink(breaker)


def _unlink(path: Path) -> None:
    """Delete ``path``, waiting out a Windows process that has it open to
    read who holds it."""
    for _ in range(20):
        try:
            path.unlink()
            return
        except PermissionError:
            time.sleep(0.05)
    path.unlink()


def _heartbeat(path: Path, stop: threading.Event) -> None:
    while not stop.wait(HEARTBEAT):
        try:
            os.utime(path)
        except FileNotFoundError:
            # Taken from this build: the release says so.
            return
        except PermissionError:
            # A Windows waiter reading who holds it; the next beat lands.
            continue


def _release(path: Path, text: str) -> None:
    try:
        held = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        held = None
    if held != text:
        raise BuildLockError(
            f"{path} was deleted while this build held it, so another build may "
            f"have written into the same files -- build again"
        )
    _unlink(path)
