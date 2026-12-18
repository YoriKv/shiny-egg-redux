"""Project > Strings' budgets: each kind of text against the room it has,
by Expandable strings' state (:func:`rooms`, :class:`Rooms`). The text
block, and with the feature the text of every home it moves after bank
``$51``'s tail (:data:`yi_tools.strings_layout.TAIL_HOMES`), against the
bytes the cartridge gives the block and the free bytes after it, less what
Expandable levels places there; without it each home against its size;
with it the credits against their home and what bank ``$00``'s run leaves.
A score row has its own length either way.

``docs/editor/strings.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from shiny_egg.level_budget import LevelData
from shiny_egg.wording import bytes_used
from yi_tools.level_layout import (
    TEXT_BANK,
    Claim,
    LayoutError,
    arrange,
    leaving,
    tail_name,
)
from yi_tools.strings_layout import CREDITS_POOL, TAIL_HOMES

#: The names of the homes Expandable strings moves after bank ``$51``'s tail.
MOVED = frozenset(home.name for home in TAIL_HOMES)

#: What the budget line calls bank ``$51``'s room.
SHARED = "Text in bank $51"
#: What the problem of a kind without Expandable strings adds.
FEATURE_HINT = "; Expandable strings would give it room"


@dataclass(frozen=True)
class TextBudget:
    """A kind of text's bytes against the bytes it may take."""

    used: int
    room: int
    #: Why the room could not be worked out; ``""`` when it was.
    problem: str = ""
    #: What the bytes are, for the budget line.
    what: str = SHARED
    #: What the problem of these bytes over the room adds.
    hint: str = ""

    @property
    def over(self) -> int:
        return max(self.used - self.room, 0)

    @property
    def text(self) -> str:
        return f"{self.what}: {bytes_used(self.used, self.room)}"

    @property
    def problems(self) -> list[str]:
        """Why an edit of these bytes is refused: the room could not be
        worked out, or they are over it."""
        if self.problem:
            return [self.problem]
        if not self.over:
            return []
        subject = "The text" if self.what == SHARED else self.what
        return [
            f"{subject} would be {self.over:,} bytes over the {self.room:,} it "
            f"has{self.hint}"
        ]


def most(low: int, high: int, fits: Callable[[int], bool]) -> int | None:
    """The largest of ``low`` to ``high`` that ``fits`` answers yes to, which
    a smaller one does too; ``None`` when ``low`` does not fit."""
    if not fits(low):
        return None
    while low < high:
        middle = (low + high + 1) // 2
        if fits(middle):
            low = middle
        else:
            high = middle - 1
    return low


def room(stock: int, tail: int, fits: Callable[[int], bool] | None) -> int:
    """The most bytes the text in bank ``$51`` may take: the text block's
    ``stock`` size and, of the ``tail`` after it, the most ``fits`` still
    answers yes to (Expandable levels' plan placing every level file); all
    of it with no ``fits``."""
    if fits is None:
        return stock + tail
    found = most(-stock, tail, fits)
    return 0 if found is None else stock + found


@dataclass(frozen=True)
class Rooms:
    """The room each kind of text has as the project stands: worked out as
    the text or the level data may have changed (:func:`rooms`), and a
    kind's budget of what is typed by arithmetic."""

    #: Whether the next build has Expandable strings.
    expandable: bool
    #: Bank ``$51``'s room: the text block's, and with Expandable strings the
    #: intro story's and the ending's with it.
    shared: int
    #: Why it could not be worked out; ``""`` when it was.
    problem: str = ""
    #: With Expandable strings, the bytes of :data:`CREDITS_POOL`'s run the
    #: credits pages that leave home may take, and why they could not be
    #: worked out.
    credits_left: int = 0
    credits_problem: str = ""
    #: With Expandable strings, the bytes of each home it moves after bank
    #: ``$51``'s tail as they stand, by the home's name, which share bank
    #: ``$51``'s room with the text block.
    moved: Mapping[str, int] = field(default_factory=dict)

    def shared_used(self, block: int, typed: Mapping[str, int] | None = None) -> int:
        """The bytes in bank ``$51``'s room: the text block's ``block``, and
        with Expandable strings each moved home's, as it stands unless
        ``typed`` gives it by name."""
        if not self.expandable:
            return block
        return block + sum({**self.moved, **(typed or {})}.values())

    def shared_budget(self, used: int) -> TextBudget:
        """The budget of bank ``$51``'s text of ``used`` bytes."""
        return TextBudget(used, self.shared, self.problem)

    def home_budget(self, used: int, home: int, what: str) -> TextBudget:
        """The budget of a kind of ``used`` bytes, ``what``, in a home of
        ``home`` bytes and nothing else: without Expandable strings."""
        return TextBudget(used, home, what=what, hint=FEATURE_HINT)

    def room_budget(
        self, block: int, name: str, what: str, size: int, used: int
    ) -> TextBudget:
        """The budget of the room ``name``, ``what``, of ``size`` bytes, which
        holds ``used``, the text block being ``block`` bytes: a home
        Expandable strings moves counts against its size without the feature
        and against bank ``$51``'s room with it; any other room, a score
        row, against its size."""
        if name not in MOVED:
            return TextBudget(used, size, what=what)
        if not self.expandable:
            return self.home_budget(used, size, what)
        return self.shared_budget(self.shared_used(block, {name: used}))

    def credits_budget(self, sizes: Sequence[int], home: int, what: str) -> TextBudget:
        """The budget, with Expandable strings, of the credits pages of
        ``sizes`` from a home of ``home`` bytes: the home and what the run
        leaves, less the bytes the home is left with once the pages that
        leave it have (:func:`yi_tools.level_layout.leaving`)."""
        gone = leaving(sizes, home)
        unused = home - (sum(sizes) - sum(sizes[at] for at in gone)) if gone else 0
        room = home + self.credits_left - unused
        return TextBudget(sum(sizes), room, self.credits_problem, what)


def rooms(levels: LevelData, changes: Mapping[Path, bytes | None]) -> Rooms:
    """The rooms of the text from ``levels``, with Expandable levels the plan
    of its level data, and ``changes``, the pending files
    (``Workspace.view().changes``). The tails' rooms are
    :meth:`LevelData.rooms`', as the level budget's are; with Expandable
    strings the claim the text makes is :meth:`LevelData.claim`'s, and bank
    ``$51``'s room and the credits' are each worked out with the other's
    claim as it stands."""
    stock = levels.stock_text
    tail = levels.tail_rooms[tail_name(TEXT_BANK)]
    size = levels.sizer(changes)
    claim = levels.claim(changes)
    on = levels.scenes is not None
    stand = {}
    if on:
        sizes = levels.scenes.sizes(changes)
        stand = {"moved": {home.name: sizes.used(home) for home in TAIL_HOMES}}
    if not levels.expandable:
        left = 0
        if on:
            run = arrange(levels.pools, {}, size, False).region(CREDITS_POOL)
            left = max(run.free, 0)
        return Rooms(on, room(stock, tail, None), credits_left=left, **stand)
    pools = Claim(pools=claim.pools)
    shared = room(stock, tail, lambda taken: _fits(levels, size, taken, pools))
    left = 0
    if on:
        growth = levels.text_growth(changes)
        run = {pool.name: pool for pool in levels.pools}[CREDITS_POOL]

        def credits_fit(taken: int) -> bool:
            moved = {CREDITS_POOL: taken} if taken else {}
            return _fits(levels, size, growth, Claim(claim.tail, moved))

        left = most(0, run.room, credits_fit) or 0
    problem = "" if shared else "The level data leaves no room for the text in bank $51"
    return Rooms(on, shared, problem, left, **stand)


def _fits(levels: LevelData, size, growth: int, claim: Claim) -> bool:
    """Whether Expandable levels' plan places every level file with the text
    block ``growth`` bytes over the cartridge's and ``claim`` taken."""
    try:
        arrange(
            levels.pools,
            levels.rooms(growth, claim),
            size,
            True,
            claim,
            levels.after,
            added=levels.added,
        )
    except LayoutError:
        return False
    return True
