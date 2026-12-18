"""Undo and redo as a stack of whole documents.

A document here is immutable and its operations hand back the document they
were given when they had nothing to do, so identity is all this reads: a
document that is the one held is not a step. Every step carries the tick of
the :class:`Clock` it was committed by, so histories sharing a clock can be
walked in the order their steps were made. ``docs/editor/editing.md`` is the
design.

:class:`PagedHistory` is a window's own history of pages, a document and the
selection over it, where the selection may move with no step: the present
page is amended to carry the selection as it stands before each commit and
each walk, so an undo puts back the document and what was held over it
together: the editor window's, in each of its modes. :class:`Crossing`
walks two such histories sharing a clock as one.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import NamedTuple, Protocol

#: How many steps are kept. A step is a whole document, a level's records.
HISTORY_DEPTH = 200


def walked(back: bool, label: str) -> str:
    """What the status bar says once an undo (``back``) or a redo has crossed
    the step called ``label``."""
    return f"{'Undid' if back else 'Redid'} {label}"


def walks_first(first: int | None, second: int | None, back: bool) -> bool | None:
    """Whether an undo (``back``) or a redo walking two histories that share
    a :class:`Clock` crosses the first's step rather than the second's,
    given the tick each would cross next (``undo_at`` or ``redo_at``): the
    newer to undo, the older to redo. ``None`` with neither. Equal ticks
    are one step made in both (:meth:`Clock.together`): ``False``, the
    second's, whose label is the step's too, and the caller crosses both."""
    if first is None and second is None:
        return None
    if first is None or second is None:
        return second is None
    return first > second if back else first < second


class Clock:
    """Hands out increasing ticks: a step's tick says when it was made."""

    def __init__(self) -> None:
        self._now = 0
        #: Inside :meth:`together`: the tick handed out there, ``0`` before
        #: the first. ``None`` outside.
        self._held: int | None = None

    def tick(self) -> int:
        if self._held:
            return self._held
        self._now += 1
        if self._held is not None:
            self._held = self._now
        return self._now

    @contextmanager
    def together(self) -> Iterator[None]:
        """Every :meth:`tick` inside it hands out one tick, newer than any
        before: steps of several histories made inside are one step. It does
        not nest: a use inside another raises."""
        if self._held is not None:
            raise RuntimeError("a clock's ticks are already held together")
        self._held = 0
        try:
            yield
        finally:
            self._held = None


class _Step[T](NamedTuple):
    """The document on the far side of a step, what the step is called and
    the tick it was made at."""

    document: T
    label: str
    tick: int


class History[T]:
    def __init__(self, document: T, clock: Clock | None = None) -> None:
        """``clock`` ticks each step committed; one of its own when not
        given."""
        self._document = document
        self._clock = Clock() if clock is None else clock
        self._past: list[_Step[T]] = []
        self._future: list[_Step[T]] = []

    @property
    def document(self) -> T:
        """The document as it stands."""
        return self._document

    @property
    def can_undo(self) -> bool:
        return bool(self._past)

    @property
    def can_redo(self) -> bool:
        return bool(self._future)

    @property
    def undo_label(self) -> str:
        """What the next :meth:`undo` takes back; ``""`` with nothing to."""
        return self._past[-1].label if self._past else ""

    @property
    def redo_label(self) -> str:
        return self._future[-1].label if self._future else ""

    @property
    def depth(self) -> int:
        """How many steps :meth:`undo` can cross."""
        return len(self._past)

    @property
    def undo_at(self) -> int | None:
        """The tick of the step the next :meth:`undo` crosses; ``None`` with
        nothing to."""
        return self._past[-1].tick if self._past else None

    @property
    def redo_at(self) -> int | None:
        return self._future[-1].tick if self._future else None

    @property
    def redone(self) -> T | None:
        """The document the next :meth:`redo` makes the present; ``None``
        with nothing to redo."""
        return self._future[-1].document if self._future else None

    def commit(self, document: T, label: str) -> bool:
        """Make ``document`` the present, as the step ``label``. ``False``,
        and no step, when it is the document already held. A new step drops
        everything that could be redone."""
        if document is self._document:
            return False
        self._past.append(_Step(self._document, label, self._clock.tick()))
        del self._past[:-HISTORY_DEPTH]
        self._future.clear()
        self._document = document
        return True

    def amend(self, document: T) -> None:
        """Make ``document`` the present in place of the one held: the step
        that led here leads to it, and what could be redone still can."""
        self._document = document

    def rewrite(self, change: Callable[[T], T]) -> None:
        """Every document held, past, present and future, made
        ``change(document)``: the steps, their labels and ticks kept."""
        self._document = change(self._document)
        for steps in (self._past, self._future):
            steps[:] = [step._replace(document=change(step.document)) for step in steps]

    def undo(self) -> str | None:
        """Step back; the label of the step crossed, or ``None`` with no
        step to cross."""
        if not self._past:
            return None
        step = self._past.pop()
        self._future.append(step._replace(document=self._document))
        self._document = step.document
        return step.label

    def redo(self) -> str | None:
        if not self._future:
            return None
        step = self._future.pop()
        self._past.append(step._replace(document=self._document))
        self._document = step.document
        return step.label

    def discard_undo(self) -> None:
        """Drop the step the next :meth:`undo` would cross, without crossing
        it: the present stays, and the undo after it is the next."""
        self._past.pop()

    def drop(self, back: int) -> None:
        """Drop the step ``back`` steps behind the newest (0 is the one the
        next :meth:`undo` crosses) without crossing any: the present and
        every other step stay. The caller makes the documents agree across
        the gap, as :meth:`rewrite` can."""
        del self._past[len(self._past) - 1 - back]

    def discard_redo(self) -> None:
        """Drop the step the next :meth:`redo` would cross, without crossing
        it."""
        self._future.pop()


@dataclass(frozen=True)
class Page[D, S]:
    """What a :class:`PagedHistory` holds: a document, and the selection
    over it."""

    document: D
    selection: S


class PagedHistory[D, S]:
    """Undo and redo of :class:`Page`\\ s whose selection moves between steps.

    A step is :meth:`step`: the present page amended to carry the selection
    the step was made under (and, where the caller says, a document that
    differs from the one held only by what the history has not seen), then
    the new page committed. :meth:`walk` amends the present with the
    selection that stands, so the walk back finds it, and crosses a step."""

    def __init__(self, document: D, selection: S, clock: Clock | None = None) -> None:
        """``clock`` ticks each step, as :class:`History`'s does."""
        self._history: History[Page[D, S]] = History(Page(document, selection), clock)

    @property
    def page(self) -> Page[D, S]:
        return self._history.document

    @property
    def can_undo(self) -> bool:
        return self._history.can_undo

    @property
    def can_redo(self) -> bool:
        return self._history.can_redo

    @property
    def undo_label(self) -> str:
        return self._history.undo_label

    @property
    def redo_label(self) -> str:
        return self._history.redo_label

    @property
    def undo_at(self) -> int | None:
        return self._history.undo_at

    @property
    def redo_at(self) -> int | None:
        return self._history.redo_at

    def rewrite(self, change: Callable[[Page[D, S]], Page[D, S]]) -> None:
        """Every page held made ``change(page)``, the steps kept
        (:meth:`History.rewrite`)."""
        self._history.rewrite(change)

    def step(
        self,
        document: D,
        label: str,
        before: S,
        after: S,
        amended: D | None = None,
    ) -> bool:
        """Make ``Page(document, after)`` the present as the step ``label``,
        the present first amended to ``Page(amended, before)`` --
        ``amended`` by default the document held. No step, and ``False``,
        where the document is the one held and the selection did not move."""
        base = self.page.document if amended is None else amended
        if document is base and before == after:
            return False
        self._history.amend(Page(base, before))
        self._history.commit(Page(document, after), label)
        return True

    def walk(self, back: bool, now: S) -> str | None:
        """Undo (``back``) or redo, the present first amended to carry the
        selection ``now``; the label crossed, or ``None`` with no step. The
        page stepped onto is :attr:`page`."""
        self._history.amend(Page(self.page.document, now))
        return self._history.undo() if back else self._history.redo()


class Walked(Protocol):
    """What :class:`Crossing` reads of a history it walks."""

    @property
    def undo_at(self) -> int | None: ...

    @property
    def redo_at(self) -> int | None: ...

    @property
    def undo_label(self) -> str: ...

    @property
    def redo_label(self) -> str: ...


class Crossing[A: Walked, B: Walked]:
    """Two histories sharing a :class:`Clock`, read as one: the next undo
    crosses the newer of their steps, the next redo the older
    (:func:`walks_first`). It walks neither: :meth:`crossed` says which the
    caller walks. Where both steps carry one tick they are one step
    (:meth:`Clock.together`): :meth:`crossed` names the second, whose label
    is the step's, and the caller walks both."""

    def __init__(self, first: A, second: B) -> None:
        self.first = first
        self.second = second

    def crossed(self, back: bool) -> A | B | None:
        """The history an undo (``back``) or a redo crosses a step of;
        ``None`` with no step in either."""
        first, second = self.first, self.second
        at = (
            (first.undo_at, second.undo_at) if back else (first.redo_at, second.redo_at)
        )
        which = walks_first(*at, back)
        if which is None:
            return None
        return first if which else second

    @property
    def can_undo(self) -> bool:
        return self.crossed(True) is not None

    @property
    def can_redo(self) -> bool:
        return self.crossed(False) is not None

    @property
    def undo_label(self) -> str:
        crossed = self.crossed(True)
        return "" if crossed is None else crossed.undo_label

    @property
    def redo_label(self) -> str:
        crossed = self.crossed(False)
        return "" if crossed is None else crossed.redo_label
