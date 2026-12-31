"""What the two kinds of changer share, command sprites that load a table row's
files and palette into a level: the Sprite Graphics Changers
(:mod:`yi_tools.sprite_graphics_changer`) and the Graphic/Palette Changers
(:mod:`yi_tools.layer1_changer`). Their words that are no number, the reader
and writer of a table file, the words of an image, and where in an image a
table lies.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from typing import TYPE_CHECKING

from yi_tools.patches import SPRITE, Patch
from yi_tools.sites import JSL, CannotLocate, Hook, Step

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

#: A word that is no number: keep the slot's file or the palette there is, and
#: put back the level's own.
KEEP = 0xFFFF
OWN = 0xFFFE


class ChangerError(ValueError):
    """A changer the build cannot carry, or a table file that cannot be
    read, named."""


def spelled(id: int) -> str:
    """A sprite's ID as the files and messages write it: ``$04D``."""
    return f"${id:03X}"


def patched_ids(patches: Iterable[Patch]) -> frozenset[int]:
    """The IDs the sprite patches among ``patches`` give code."""
    return frozenset(
        patch.header.targets[0] for patch in patches if patch.header.kind == SPRITE
    )


# -- the table file -----------------------------------------------------------------


def write_table(
    header: str, table: str, first: int, rows: Iterable[Sequence[int]]
) -> str:
    """A table file: the comment ``header``, the label ``table`` and a line
    for each of ``rows``, from command sprite ``first`` up."""
    lines = [
        f"\tdw {','.join(f'${word:04X}' for word in row)}\t; {spelled(first + at)}\n"
        for at, row in enumerate(rows)
    ]
    return f"{header}{table}:\n{''.join(lines)}"


def parse_table(
    text: str, name: str, table: str, first: int, words: int
) -> list[tuple[int, ...]]:
    """The rows of a table file: comment and blank lines, the label, then
    lines of ``words`` words as :func:`write_table` writes them.
    :class:`ChangerError` by line for any other."""
    line_of = re.compile(
        rf"^\tdw (\$[0-9A-F]{{4}}(?:,\$[0-9A-F]{{4}}){{{words - 1}}})"
        rf"\t; \$([0-9A-F]{{3}})$",
        re.ASCII,
    )
    rows: list[tuple[int, ...]] = []
    labeled = False
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith(";"):
            continue
        if not labeled and line == f"{table}:":
            labeled = True
            continue
        given = line_of.match(line) if labeled else None
        if given is None or int(given[2], 16) != first + len(rows):
            raise ChangerError(
                f"{name} line {number} is not the line of {table} that "
                f"yi_tools writes there: {line.strip()!r}"
            )
        rows.append(tuple(int(word[1:], 16) for word in given[1].split(",")))
    return rows


# -- the image's bytes ----------------------------------------------------------------


def to_bytes(rows: Iterable[Sequence[int]]) -> bytes:
    """``rows``' words as an image holds them."""
    return b"".join(word.to_bytes(2, "little") for row in rows for word in row)


def from_bytes(found: bytes, words: int) -> list[tuple[int, ...]]:
    """The rows of ``words`` words that ``found`` holds."""
    held = [
        int.from_bytes(found[at : at + 2], "little") for at in range(0, len(found), 2)
    ]
    return [tuple(held[at : at + words]) for at in range(0, len(held), words)]


# -- finding a table in an image ------------------------------------------------------


def located_table(
    rom: Rom,
    hook: Hook,
    table_read: Step,
    before: int,
    code_limit: int,
    length: int,
    from_data: Callable[[bytes], object],
) -> tuple[int, tuple[int, int]]:
    """The address of an image's table of ``length`` bytes, and the range of
    the code and table ``hook`` leads to: the table lies ``before`` past the
    operand of ``table_read``, within ``code_limit`` of the code's start, and
    ends the block. :class:`CannotLocate` for other code there, or for a table
    ``from_data`` refuses."""
    start = rom.hook(hook.site, JSL)
    table = rom.step_operand(start, table_read) + before
    if not 0 < table - start < code_limit:
        raise CannotLocate(
            f"{table_read} reads ${table:06X}, which is not after the code at "
            f"${start:06X}"
        )
    try:
        from_data(rom.read(table, length))
    except ChangerError as error:
        raise CannotLocate(str(error)) from None
    return table, (rom.offset(start), rom.offset(table) + length)
