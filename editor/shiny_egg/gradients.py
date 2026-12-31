"""What the gradient window does to a gradient: an entry of the palette
catalog whose colors are its keyframes
(:attr:`shiny_egg.palettes.Entry.is_gradient`), blended, cleared or put back.

Each operation answers the edits it makes, by blob offset, for
:func:`shiny_egg.palettes.edit`; none where it would change nothing.
``docs/editor/palettes.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from itertools import pairwise

from shiny_egg import boss_palettes, palette_map
from shiny_egg.palettes import Entry, Family
from shiny_egg.raster import bgr555, bgr555_word

#: The color :func:`fill` reads as an empty keyframe.
BLACK = 0


def gradient(families: Iterable[Family], title: str) -> Entry:
    """The gradient titled ``title``."""
    for family in families:
        for entry in family.entries:
            if entry.is_gradient and entry.title == title:
                return entry
    raise ValueError(f"no gradient is titled {title!r}")


def ends(entry: Entry) -> tuple[str, str]:
    """Where ``entry``'s first and last keyframes show: a level's gradient
    runs up from its bottom, the giant Baby Bowser's sky down the screen's
    lines (``FXCODE_09F572``)."""
    if entry.title == boss_palettes.BOWSER_SKY:
        return "Top of the screen", "Bottom"
    return "Bottom of the level", "Top"


def words(entry: Entry, blob: bytes) -> tuple[int, ...]:
    """``entry``'s keyframes as ``blob`` holds them."""
    return tuple(palette_map.word(blob, offset) for offset in entry.offsets)


def mixed(first: int, last: int, step: int, steps: int) -> int:
    """The color ``step`` of ``steps`` along from ``first`` to ``last``, each
    channel rounded to the nearest."""
    return bgr555_word(
        *(
            (2 * (a * (steps - step) + b * step) + steps) // (2 * steps)
            for a, b in zip(bgr555(first), bgr555(last), strict=True)
        )
    )


def filled(keys: Sequence[int]) -> tuple[int, ...]:
    """``keys`` with the black ones between two others made the blend of
    the nearest on each side; those outside the first and the last that are
    not black stay."""
    out = list(keys)
    held = [at for at, word in enumerate(keys) if word != BLACK]
    for first, last in pairwise(held):
        for at in range(first + 1, last):
            out[at] = mixed(keys[first], keys[last], at - first, last - first)
    return tuple(out)


def fill(entry: Entry, blob: bytes) -> dict[int, int]:
    """The edits that fill ``entry``'s empty keyframes (:func:`filled`)."""
    return _changes(entry, blob, filled(words(entry, blob)))


def clear(entry: Entry, blob: bytes) -> dict[int, int]:
    """The edits that make every keyframe of ``entry`` black."""
    return _changes(entry, blob, (BLACK,) * len(entry.offsets))


def _changes(entry: Entry, blob: bytes, wanted: Sequence[int]) -> dict[int, int]:
    return {
        offset: want
        for offset, have, want in zip(
            entry.offsets, words(entry, blob), wanted, strict=True
        )
        if want != have
    }
