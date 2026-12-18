"""The title's two tile slots in the editor: what each offers, what the
title's scenes load and keep for them, and how they are said.

A slot (``yi_tools.advanced_title_screen_settings``) names an LZ2 file whose
2,048 raw bytes the title's load writes at the slot's VRAM word, on both
versions, with Advanced title screen settings on. The slots' table is
:data:`GRAPHICS`, which :func:`tile_slots` reads and :func:`set_tile_slot`
writes through ``yi_tools.advanced_title_screen_settings``, an edit as
``shiny_egg.title_tables`` has it. This module also reads the slots against
the graphics catalog:

- **What a slot offers** (:func:`fits`, :func:`offered`): the catalog's LZ2
  files of :data:`~yi_tools.advanced_title_screen_settings.SLOT_LENGTH` raw
  bytes, stock and added alike, but the Mode 7 sets, whose numbers the
  decompressor unpacks as Mode 7 characters.
- **What the title's scenes load** (:func:`loads`): with the feature on, each
  slot's file at its word (:attr:`~shiny_egg.tilemap_catalog.Scene.extra`),
  a file the catalog does not list left out, and both slots' ranges kept
  for them (:attr:`~shiny_egg.tilemap_catalog.Scene.reserved`); with it off,
  neither.
- **How a slot is said** (:func:`slot_text`, :func:`purpose`): by its
  characters on BG1 and BG2, from :data:`CHARACTER_BASE`.

``docs/editor/title-screen.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg import title_tables
from shiny_egg.graphics_catalog import LZ2_TABLE, GraphicsFile, Kind, by_slot
from shiny_egg.graphics_layouts import MODE7, PLANAR_2BPP
from shiny_egg.title_tables import FOLDER, Read, Texts
from shiny_egg.workspace import Reads
from yi_tools import advanced_title_screen_settings as title_settings
from yi_tools.added_graphics import LZ2
from yi_tools.advanced_title_screen_settings import (
    SLOT_LENGTH,
    SLOT_WORDS,
    STOCK,
    Slots,
)
from yi_tools.features import ADVANCED_TITLE_SCREEN_SETTINGS

#: The tile slots' table
#: (:data:`yi_tools.advanced_title_screen_settings.GRAPHICS_FILE`).
GRAPHICS = Path(*title_settings.GRAPHICS_FILE.parts)
assert GRAPHICS == FOLDER / "Graphics.asm"
#: The undo step of a slot's edit, formatted with its characters
#: (:func:`slot_range`).
TILE_SLOT_STEP = "Change Title Tiles {}"

#: BG1 and BG2's character base on the title, a VRAM word: their
#: ``DATA_scene_register_layout`` row's BG12NBA.
CHARACTER_BASE = 0x2000
#: A slot's characters are 2bpp, as the title's mode 0 reads them.
CHARACTER_WORDS = PLANAR_2BPP.tile_bytes // 2


@dataclass(frozen=True)
class Loads:
    """What the title's scenes load for the slots and keep for them: each
    file number with its VRAM word, and each slot's VRAM word with its byte
    length."""

    extra: tuple[tuple[int, int], ...] = ()
    reserved: tuple[tuple[int, int], ...] = ()


def characters(slot: int) -> tuple[int, int]:
    """Slot ``slot``'s first and last character on BG1 and BG2."""
    first = (SLOT_WORDS[slot] - CHARACTER_BASE) // CHARACTER_WORDS
    return first, first + SLOT_LENGTH // PLANAR_2BPP.tile_bytes - 1


def slot_range(slot: int) -> str:
    """Slot ``slot``'s characters: ``$100-$17F``."""
    first, last = characters(slot)
    return f"${first:03X}-${last:03X}"


def slot_text(slot: int) -> str:
    """Slot ``slot`` as a person reads it: ``Tiles $100-$17F``."""
    return f"Tiles {slot_range(slot)}"


def tile_slots(read_file: Read) -> Slots:
    """The LZ2 file each tile slot names, ``None`` for none, as
    :data:`GRAPHICS` reads (``docs/editor/title-screen.md``)."""
    text = read_file(GRAPHICS).decode("utf-8")
    return title_settings.parse(text, GRAPHICS.as_posix())


def set_tile_slot(read_file: Read, slot: int, number: int | None) -> Texts:
    """Tile slot ``slot`` (0 for the first) naming LZ2 file ``number``, or
    none for ``None``."""
    if not 0 <= slot < title_settings.SLOTS:
        raise ValueError(f"there is no tile slot {slot}")
    if number is not None:
        title_tables.fits("The file number", number, 1, LZ2.last)
    slots = list(tile_slots(read_file))
    slots[slot] = number
    text = read_file(GRAPHICS).decode("utf-8")
    return {GRAPHICS: title_settings.rewritten(text, slots)}


def fits(file: GraphicsFile) -> bool:
    """Whether a slot can name ``file``: an LZ2 file of the slot's length,
    not a Mode 7 set."""
    return (
        file.table == LZ2_TABLE
        and file.kind is Kind.LZ2
        and file.layout is not MODE7
        and file.size == SLOT_LENGTH
    )


def offered(files: Sequence[GraphicsFile]) -> tuple[GraphicsFile, ...]:
    """The files of ``files``, the catalog, a slot offers, in its
    order."""
    return tuple(one for one in files if fits(one))


def loads(
    slots: Slots, features: Sequence[str], files: Sequence[GraphicsFile]
) -> Loads:
    """What the title's scenes load for ``slots`` and keep for them, with
    ``features`` on and ``files`` the catalog: nothing without Advanced
    title screen settings."""
    if not ADVANCED_TITLE_SCREEN_SETTINGS.on(tuple(features)):
        return Loads()
    listed = by_slot(files)
    return Loads(
        tuple(
            (number, word)
            for number, word in zip(slots, SLOT_WORDS, strict=True)
            if number is not None and (LZ2_TABLE, number) in listed
        ),
        tuple((word, SLOT_LENGTH) for word in SLOT_WORDS),
    )


def loading(reads: Reads) -> Slots:
    """The slots a build of ``reads``' project loads, as ``reads`` has the
    table: none without Advanced title screen settings, whose table is
    then not read."""
    if not ADVANCED_TITLE_SCREEN_SETTINGS.on(reads.project.feature_state):
        return STOCK
    return tile_slots(reads.read_file)


def loads_in(reads: Reads, files: Sequence[GraphicsFile]) -> Loads:
    """:func:`loads` of the slots and features as ``reads`` has them
    (:func:`loading`)."""
    return loads(loading(reads), reads.project.feature_state, files)


def purpose(file: GraphicsFile, slots: Slots) -> str:
    """``file``'s purpose, and the slots of ``slots`` that name it as the
    title screen's extra tiles."""
    named = [
        slot_range(slot)
        for slot, number in enumerate(slots)
        if file.table == LZ2_TABLE and file.ids and number == file.ids[0]
    ]
    if not named:
        return file.purpose
    return f"{file.purpose}; the title screen's extra tiles {' and '.join(named)}"
