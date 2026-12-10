"""The cartridge's name for each stage: the text its intro screen prints.

``DATA_level_name_string_ptrs`` holds a pointer per world-map slot, local to
its own bank. A name is ``$FF``, a column, the first line's glyphs, then
``$FE``, a row, a column and the next line's for each further line, and
``$FD``; a glyph is a byte of the font table ``Tables/Fonts/Main.txt``. A slot
no stage plays points at ``DATA_level_name_garbage_sentinel`` and has no name.

Qt-free.
"""

from __future__ import annotations

import re

from yi_tools.asm_text import FIRST_LINE, NAME_END, NEXT_LINE
from yi_tools.asm_text import NAME_POINTERS as POINTERS
from yi_tools.asm_text import NAME_SENTINEL as SENTINEL
from yi_tools.rom_map import rom_offset

NAME_LABELS = (POINTERS, SENTINEL)

#: What the cartridge's text starts with and the stage's label already says:
#: ``1 - 1:`` or ``Extra 1:``.
_PREFIX = re.compile(r"^(?:\d\s*-\s*\d|Extra\s*\d)\s*:\s*")


def name_at(image: bytes, at: int, characters: dict[int, str]) -> str:
    """The name whose bytes start at ``image[at]``, its lines joined by a
    space and its prefix taken off. A byte the font has no character for is
    left out."""
    text = []
    while (byte := image[at]) != NAME_END:
        at += 1
        if byte == FIRST_LINE:
            at += 1
        elif byte == NEXT_LINE:
            at += 2
            text.append(" ")
        else:
            text.append(characters.get(byte, ""))
    return _PREFIX.sub("", " ".join("".join(text).split()), count=1)


def stage_names(
    image: bytes, labels: dict[str, int], characters: dict[int, str], slots: int
) -> dict[int, str]:
    """The name of each of the first ``slots`` world-map slots that has one,
    from the addresses of :data:`NAME_LABELS` in ``labels``."""
    pointers = rom_offset(labels[POINTERS])
    bank = labels[POINTERS] & 0xFF0000
    names = {}
    for slot in range(slots):
        to = bank | int.from_bytes(image[pointers + 2 * slot :][:2], "little")
        if to != labels[SENTINEL]:
            names[slot] = name_at(image, rom_offset(to), characters)
    return names
