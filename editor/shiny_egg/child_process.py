"""A child process of this same program: how it is started, its stderr
drained and its tail kept, and how it ended, in words. The emulator's
workers (:mod:`shiny_egg.emu.supervisor`) and Import Image's engine
(:mod:`shiny_egg.image_import_child`) each run in one.

Standard library only: a child imports it before deciding anything else.
"""

from __future__ import annotations

import logging
import signal
import subprocess
import sys
import threading
from collections import deque
from collections.abc import Sequence

_log = logging.getLogger(__name__)

#: Seconds a child gets to exit once its input is closed.
CLOSE_GRACE = 2.0
#: Lines of the child's stderr kept for the error that reports its death.
STDERR_TAIL = 20

#: Windows reports a native fault as its NTSTATUS, not as a signal.
_WINDOWS_FAULTS = {
    0xC0000005: "access violation",
    0xC000001D: "illegal instruction",
    0xC0000094: "integer divide by zero",
    0xC00000FD: "stack overflow",
    0xC0000374: "heap corruption",
    0xC0000409: "stack buffer overrun",
}


def describe_exit(code: int) -> str:
    """An exit status in words: the signal or the fault by name."""
    if code < 0:
        try:
            return f"killed by {signal.Signals(-code).name}"
        except ValueError:
            return f"killed by signal {-code}"
    code &= 0xFFFFFFFF
    if code in _WINDOWS_FAULTS:
        return f"{_WINDOWS_FAULTS[code]} (0x{code:08X})"
    if code >= 0xC0000000:
        return f"native fault 0x{code:08X}"
    return f"exit code {code}"


def program_command(flag: str) -> list[str]:
    """How this program starts as the child ``flag`` names
    (``shiny_egg/__main__.py`` reads it): a frozen build is its own
    interpreter."""
    if getattr(sys, "frozen", False):
        return [sys.executable, flag]
    return [sys.executable, "-m", "shiny_egg", flag]


class ChildProcess:
    """One child process, its pipes, and the tail of its stderr; ``noun``
    names it in the log."""

    def __init__(self, command: Sequence[str], noun: str) -> None:
        self.noun = noun
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.tail: deque[str] = deque(maxlen=STDERR_TAIL)
        self._drain = threading.Thread(target=self._read_stderr, daemon=True)
        self._drain.start()

    def _read_stderr(self) -> None:
        # Drained as it comes: a child blocked on a full stderr pipe would
        # look hung.
        for line in self.process.stderr:
            text = line.decode(errors="replace").rstrip()
            self.tail.append(text)
            _log.debug("%s: %s", self.noun, text)

    def close(self) -> None:
        """Let the child end by itself: closing its input ends its loop."""
        try:
            self.process.stdin.close()
            self.process.wait(CLOSE_GRACE)
        except (OSError, subprocess.TimeoutExpired):
            pass
        self.stop()

    def said(self) -> str:
        """The end of the child's stderr, as the tail of a sentence."""
        return f"; its stderr ended: {' | '.join(self.tail)}" if self.tail else ""

    def stop(self) -> str:
        """End the child if it is running; return how it ended. Killed before
        its pipes are closed: a thread blocked reading one holds its lock."""
        if self.process.poll() is None:
            self.process.kill()
        code = self.process.wait()
        self._drain.join(CLOSE_GRACE)
        for pipe in (self.process.stdin, self.process.stdout, self.process.stderr):
            try:
                pipe.close()
            except OSError:
                pass
        return describe_exit(code)
