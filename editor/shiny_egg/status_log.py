"""The status bar's sentences, kept for the session so the person can read
them back: ``docs/editor/status-bar.md`` is the design.

Nothing is written to disk. The newest :data:`LIMIT` are kept, the oldest
dropped first.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

#: How many sentences the log keeps.
LIMIT = 1000


class Kind(Enum):
    """What a sentence is: a status, or an error, where the editor refused,
    took back or corrected what the person did, or failed to do what was
    asked."""

    STATUS = "status"
    ERROR = "error"


@dataclass(frozen=True)
class Entry:
    time: datetime
    kind: Kind
    text: str

    @property
    def clock(self) -> str:
        """The time it was said, to the second."""
        return self.time.strftime("%H:%M:%S")

    def line(self) -> str:
        """The entry as plain text: its time, then ``Error:`` before an
        error's text, so the kind survives without color."""
        marker = "Error: " if self.kind is Kind.ERROR else ""
        return f"{self.clock}  {marker}{self.text}"


class StatusLog:
    """The sentences said this session, oldest first."""

    def __init__(self, limit: int = LIMIT) -> None:
        self._entries: deque[Entry] = deque(maxlen=limit)
        self._recorded: list[Callable[[Entry], None]] = []

    @property
    def entries(self) -> tuple[Entry, ...]:
        return tuple(self._entries)

    def record(self, text: str, kind: Kind) -> Entry:
        """Keep ``text``, said now, dropping the oldest past the limit."""
        entry = Entry(datetime.now(), kind, text)
        self._entries.append(entry)
        for listener in self._recorded:
            listener(entry)
        return entry

    def clear(self) -> None:
        self._entries.clear()

    def on_recorded(self, listener: Callable[[Entry], None]) -> None:
        """Call ``listener`` with each entry as it is recorded."""
        self._recorded.append(listener)

    def text(self) -> str:
        """Every entry as plain text, a line each (:meth:`Entry.line`)."""
        return "".join(f"{entry.line()}\n" for entry in self._entries)
