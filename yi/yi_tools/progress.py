"""What a build says while it runs: a line for a person, and how far along the
whole job is.

A :class:`Progress` is the line itself, a ``str``, so a caller that only prints
takes it as one; :attr:`Progress.done` is the share of the job behind it.
A :class:`Meter` makes them for a job of several stages. A stage's weight is
about the seconds it takes, so the share moves at an even pace.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping


class Progress(str):
    """A line of progress. ``done`` is the share of the job finished, 0 to 1,
    or ``None`` when the job does not know."""

    __slots__ = ("done",)

    done: float | None

    def __new__(cls, text: str, done: float | None = None) -> Progress:
        made = super().__new__(cls, text)
        made.done = done
        return made


def share_of(line: str) -> float | None:
    """The share ``line`` carries; ``None`` for a plain line, which has none."""
    return getattr(line, "done", None)


#: What a job reports to: called with a :class:`Progress`, or a plain line.
type Say = Callable[[str], None]


class Meter:
    """Reports a job of ``stages``, each a name and its weight, in the order
    they run. The share reported never goes back."""

    def __init__(self, say: Say | None, stages: Mapping[str, float]) -> None:
        self._say = say
        self._total = sum(stages.values())
        self._spans: dict[str, tuple[float, float]] = {}
        at = 0.0
        for name, weight in stages.items():
            self._spans[name] = at, weight
            at += weight
        self._done = 0.0

    def at(self, stage: str, text: str, part: float = 0.0) -> None:
        """Say ``text`` with ``part`` (0 to 1) of ``stage`` finished and every
        stage before it."""
        start, weight = self._spans[stage]
        self._done = max(self._done, (start + weight * part) / self._total)
        if self._say:
            self._say(Progress(text, self._done))

    def within(self, stage: str) -> Say:
        """A reporter for a job that is ``stage`` of this one: its lines are
        passed on, its shares taken as parts of the stage."""

        def say(text: str) -> None:
            self.at(stage, text, share_of(text) or 0.0)

        return say
