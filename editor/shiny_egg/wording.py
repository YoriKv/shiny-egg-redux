"""How the editor words counts, sizes and lists, in any window. Its own
imports are the standard library's alone, so a headless module takes its
words from here at no cost; records are worded in
:mod:`shiny_egg.record_wording`."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

#: What the file beside a build with MSU-1 data is called.
DATA_FILE = "MSU-1 data file"


def plural(count: int, word: str) -> str:
    """``word`` as ``count`` of it reads: ``s`` added for any but one."""
    return word if count == 1 else f"{word}s"


def quantity(count: int, word: str) -> str:
    """``count`` and ``word``: ``1 level``, ``3 uses``, ``12,345 bytes``."""
    return f"{count:,} {plural(count, word)}"


def and_list(names: Sequence[str]) -> str:
    """``names`` in a sentence: ``A``, ``A and B``, ``A, B and C``."""
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def ids(numbers: Iterable[int], digits: int = 2) -> str:
    """``numbers`` in order, each in at least ``digits`` hex digits:
    ``$00, $2B``."""
    return ", ".join(f"${number:0{digits}X}" for number in numbers)


#: The most levels :func:`levels_named` names one by one.
LEVELS_NAMED = 12


def levels_named(levels: Sequence[int]) -> str:
    """``levels`` in a sentence by ID, those past :data:`LEVELS_NAMED`
    counted: ``level $30``, ``levels $30 and $C5``."""
    shown = [f"${level:02X}" for level in levels[:LEVELS_NAMED]]
    if len(levels) > LEVELS_NAMED:
        shown.append(f"{len(levels) - LEVELS_NAMED} more")
    return f"{plural(len(levels), 'level')} {and_list(shown)}"


def bytes_used(used: int, room: int) -> str:
    """``used`` bytes against ``room`` in a status line, with what is free or
    over: ``12,345 / 20,000 bytes used, 7,655 bytes free``."""
    left = abs(room - used)
    said = "free" if used <= room else "over"
    return f"{used:,} / {room:,} bytes used, {left:,} {plural(left, 'byte')} {said}"
