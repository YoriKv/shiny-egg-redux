"""Where the person has been in a project, for Back and Forward.

A :class:`Trail` is a browser's history over places: a list with a cursor in
it. A new visit drops whatever was forward of the cursor; Back and Forward
move the cursor and visit nothing. It is not the undo history: undo takes
back a change to a level, this a change of where the person looks.
``docs/editor/canvas.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

#: How many places a trail keeps; the oldest goes first.
TRAIL_DEPTH = 100

#: A view of a level: the zoom, and the picture pixel in the middle.
type Look = tuple[float, float, float]


@dataclass(frozen=True)
class Place:
    """A level and the view of it; ``look`` is ``None`` while not known, as
    for a level that has not yet opened."""

    level: int
    look: Look | None = None


class Trail:
    def __init__(self, depth: int = TRAIL_DEPTH) -> None:
        self._places: list[Place] = []
        #: The index of the place the person is at; ``-1`` with none.
        self._at = -1
        self._depth = depth

    @property
    def places(self) -> tuple[Place, ...]:
        """Every place, oldest first."""
        return tuple(self._places)

    @property
    def current(self) -> Place | None:
        return self._places[self._at] if self._at >= 0 else None

    @property
    def can_go_back(self) -> bool:
        return self._at > 0

    @property
    def can_go_forward(self) -> bool:
        return self._at < len(self._places) - 1

    def visit(self, place: Place) -> None:
        """Go to ``place``: what was forward of the current place is dropped.
        The place the person is already at is no visit."""
        if place == self.current:
            return
        del self._places[self._at + 1 :]
        self._places.append(place)
        del self._places[: -self._depth]
        self._at = len(self._places) - 1

    def update(self, place: Place) -> None:
        """Make ``place`` the current one, in its stead: the view of where
        the person is, as it is now."""
        self._places[self._at] = place

    def back(self) -> Place | None:
        """The place before the current one, now current; ``None`` with
        none."""
        if not self.can_go_back:
            return None
        self._at -= 1
        return self._places[self._at]

    def forward(self) -> Place | None:
        """The place after the current one, now current; ``None`` with
        none."""
        if not self.can_go_forward:
            return None
        self._at += 1
        return self._places[self._at]

    def retain(self, keep: Callable[[Place], bool]) -> None:
        """Drop every place ``keep`` refuses, and a place left beside its
        twin. A dropped current place leaves the one before it current, or
        the first."""
        kept: list[Place] = []
        at = -1
        for index, place in enumerate(self._places):
            if keep(place) and (not kept or kept[-1] != place):
                kept.append(place)
            if index == self._at:
                at = len(kept) - 1
        self._places = kept
        self._at = max(at, 0) if kept else -1

    def clear(self) -> None:
        self._places.clear()
        self._at = -1
