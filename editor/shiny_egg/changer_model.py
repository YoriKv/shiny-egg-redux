"""What the two kinds of changer share: the Sprite Graphics Changers
(:mod:`shiny_egg.sprite_graphics_changers`) and the Graphic/Palette Changers
(:mod:`shiny_egg.layer1_changers`), command sprites whose table row has a word
a graphics slot and one for the palette. Each word is a number, or keeps what
is there, or puts back the level's own.

Here are those words as a person reads them, the file a number names, the
tileset a row's files are. Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from shiny_egg.graphics_catalog import GraphicsFile, by_slot, catalogue_in, table_of
from shiny_egg.level_graphics import file_name
from yi_tools.changer_tables import KEEP, OWN

if TYPE_CHECKING:
    from shiny_egg.workspace import Reads

#: What a slot's word that is no file does, as a person reads it, and the
#: palette's that is no number.
KEEP_SAID = "Keep the current file"
OWN_SAID = "The level's own file"
KEEP_PALETTE_SAID = "Keep the current palette"
OWN_PALETTE_SAID = "The level's own palette"


def file_of(reads: Reads, lz16: bool, number: int) -> GraphicsFile | None:
    """The LZ16 or LZ2 file ``number`` names; ``None`` for one the catalog
    lacks."""
    return by_slot(catalogue_in(reads)).get((table_of(lz16), number))


def said(word: int, file: GraphicsFile | None) -> str:
    """What a slot's ``word`` does, in a person's words; ``file`` is the one
    it names, ``None`` for one the catalog lacks."""
    if word == KEEP:
        return KEEP_SAID
    if word == OWN:
        return OWN_SAID
    return f"${word:02X}" if file is None else f"{file.name}  {file.purpose}"


def said_short(lz16: bool, word: int) -> str:
    """:func:`said` with a file by its type and number alone: ``LZ16 $4E``."""
    if word in (KEEP, OWN):
        return said(word, None)
    return file_name(lz16, word)


def palette_said(word: int) -> str:
    """What the palette's ``word`` puts in effect: ``$05``."""
    if word == KEEP:
        return KEEP_PALETTE_SAID
    return OWN_PALETTE_SAID if word == OWN else f"${word:02X}"


def tileset_of(files: tuple[int, ...], held: Sequence[tuple[int, ...]]) -> int | None:
    """The lowest of the tilesets ``held`` whose files are ``files``; ``None``
    for none."""
    return next((number for number, one in enumerate(held) if one == files), None)
