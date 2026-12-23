"""How the editor words counts, sizes and lists, in any window. Its own
imports are the standard library's alone, so a headless module takes its
words from here at no cost; records are worded in
:mod:`shiny_egg.record_wording`."""

from __future__ import annotations

from collections.abc import Sequence

#: What the file beside a build with MSU-1 data is called.
DATA_FILE = "MSU-1 data file"


def plural(count: int, word: str) -> str:
    """``word`` as ``count`` of it reads: ``s`` added for any but one."""
    return word if count == 1 else f"{word}s"


def quantity(count: int, word: str) -> str:
    """``count`` and ``word``: ``1 level``, ``3 uses``."""
    return f"{count} {plural(count, word)}"


def and_list(names: Sequence[str]) -> str:
    """``names`` in a sentence: ``A``, ``A and B``, ``A, B and C``."""
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def bytes_used(used: int, room: int) -> str:
    """``used`` bytes against ``room`` in a status line, with what is free or
    over: ``12,345 / 20,000 bytes used, 7,655 bytes free``."""
    left = abs(room - used)
    said = "free" if used <= room else "over"
    return f"{used:,} / {room:,} bytes used, {left:,} {plural(left, 'byte')} {said}"
