"""The port report: what a compile approximated, dropped or mapped, grouped
for the person reading it, instruments first."""

from __future__ import annotations

INSTRUMENT = "instrument"
SAMPLE = "sample"
VOLUME = "volume"
TIMING = "timing"
ECHO = "echo"
OTHER = "other"
#: The order the groups are listed in; within a group, the order met.
CATEGORIES = (INSTRUMENT, SAMPLE, VOLUME, TIMING, ECHO, OTHER)


class Report:
    def __init__(self) -> None:
        self._entries: list[tuple[str, str]] = []
        self._keys: set[str] = set()

    def add(self, category: str, message: str) -> None:
        self._entries.append((category, message))

    def once(self, key: str, category: str, message: str) -> None:
        """``message``, the first time ``key`` is reported."""
        if key not in self._keys:
            self._keys.add(key)
            self.add(category, message)

    def lines(self) -> tuple[str, ...]:
        return tuple(
            message
            for category in CATEGORIES
            for kind, message in self._entries
            if kind == category
        )
