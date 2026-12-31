"""A run in an interpreter of its own that can be told to end.

An interpreter cannot be killed, so a long run asks whether it is still
wanted: :func:`checkpoint`, called in its outer loops or through
:func:`checked`, raises :class:`Stopped` once its flag is set, and does
nothing in a run that has none. :func:`answer` is what the interpreter runs,
and the flag it is handed is one byte of the asker's memory, read in place.

Standard library only: an interpreter imports it before anything else.
"""

from __future__ import annotations

import pickle
from collections.abc import Iterable, Iterator
from itertools import batched, chain

#: The flag of this interpreter's run; ``None`` in one that has none.
_flag: memoryview | None = None


class Stopped(Exception):
    """The run was told to end: its answer is wanted by no one."""


def checkpoint() -> None:
    """Raise :class:`Stopped` if this interpreter's run was told to end."""
    if _flag is not None and _flag[0]:
        raise Stopped


def checked[T](items: Iterable[T], every: int = 1) -> Iterator[T]:
    """``items``, with a :func:`checkpoint` before each ``every`` of them."""
    return chain.from_iterable(_batches(items, every))


def _batches[T](items: Iterable[T], every: int) -> Iterator[tuple[T, ...]]:
    for batch in batched(items, every, strict=False):
        checkpoint()
        yield batch


def answer(flag: memoryview, asked: bytes) -> object:
    """What the pickled ``(function, arguments)`` of ``asked`` returns, ended
    at its next :func:`checkpoint` once ``flag``'s byte is not 0. For an
    interpreter that runs one at a time."""
    global _flag
    _flag = flag
    try:
        checkpoint()
        function, arguments = pickle.loads(asked)  # noqa: S301 - this program's own
        return function(*arguments)
    finally:
        _flag = None
