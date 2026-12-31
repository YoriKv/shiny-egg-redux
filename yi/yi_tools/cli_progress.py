"""Progress as the ``yi`` commands print it: ``> line``, one a line."""

from __future__ import annotations

import sys


class Printed:
    """Prints each progress line it is called with, on stderr when
    ``stderr``. A line said again with only a larger share done
    (:class:`yi_tools.progress.Progress`) is printed once."""

    def __init__(self, *, stderr: bool = False) -> None:
        self._stderr = stderr
        self._last: str | None = None

    def __call__(self, line: str) -> None:
        if line != self._last:
            self._last = line
            print(f"> {line}", file=sys.stderr if self._stderr else sys.stdout)
