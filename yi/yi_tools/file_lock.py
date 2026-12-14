"""A non-blocking OS advisory lock on an open file, which the OS lets go of
when its process dies: the one way :mod:`yi_tools.slots` and the editor's
session copies tell a live holder from a dead one.

It locks the file's first byte on Windows (``msvcrt.locking``) and the whole
file elsewhere (``flock``). Two processes on one machine agree; a WSL process
and a Windows one on the same NTFS file do not, which is why
:mod:`yi_tools.build_lock` uses a file created exclusively instead.

Standard library only.
"""

from __future__ import annotations

import os

if os.name == "nt":
    import msvcrt

    def try_lock(fd: int) -> bool:
        """Lock the open file ``fd``; ``False`` when another holds it."""
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def unlock(fd: int) -> None:
        """Let go of the lock :func:`try_lock` took on ``fd``."""
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def try_lock(fd: int) -> bool:
        """Lock the open file ``fd``; ``False`` when another holds it."""
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True

    def unlock(fd: int) -> None:
        """Let go of the lock :func:`try_lock` took on ``fd``."""
        fcntl.flock(fd, fcntl.LOCK_UN)
