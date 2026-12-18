"""Advanced title screen settings: each world's title version, and two extra
tile slots (``YI/Features/AdvancedTitleScreenSettings.asm``,
``docs/yi/title-screen.md``).

**The versions**: a hook in ``CODE_load_title_screen_gfx`` and its routine,
``CODE_AdvancedTitle_SetVersion``, which sets the final-world flag from the
world's row of :data:`TABLE`, ``DATA_title_versions``.

**The tile slots**: a second hook there, over the title's scene program's
``LDY : JMP``, and its routine, ``CODE_AdvancedTitle_LoadGraphics``, which
runs the program and then, for each slot of :data:`GRAPHICS_TABLE`
(:data:`GRAPHICS_FILE`) that names a file, the slot's own one-entry program
(:data:`PROGRAMS`, in bank ``$00``): the slot's LZ2 file to
:data:`SLOT_WORDS`. A slot is a file number or ``None``, which the table
writes ``$00``. :func:`parse` reads the table's text, :func:`rewritten`
changes it, :func:`read` is the file as a source tree holds it, and
:func:`check` refuses, by slot, what the build cannot load.

:func:`identify` tells the feature in an image, and :func:`slots_in` reads a
held image's slots.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from functools import cache
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from yi_tools import asm_data
from yi_tools.added_graphics import LZ2, AddedFile
from yi_tools.advanced_level_settings import SettingsError
from yi_tools.features import ADVANCED_TITLE_SCREEN_SETTINGS, EXPANDABLE_GRAPHICS
from yi_tools.level_data import WORLDS
from yi_tools.packed import Packed, run_layout
from yi_tools.paths import GAME_FOLDER
from yi_tools.sites import (
    JML,
    JSL,
    CannotLocate,
    Holding,
    Hook,
    Identified,
    Site,
    hook_ranges,
    hooked,
)
from yi_tools.unused_assets import LZ2_TABLE

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

_NAME = ADVANCED_TITLE_SCREEN_SETTINGS.name

# -- the versions -------------------------------------------------------------------

#: The versions' hook: a ``JSL`` in place of ``LDA.b #$68 : STA.b $10``,
#: after the routine's ``PHB : PHK : PLB``.
HOOK = Hook(Site("CODE_load_title_screen_gfx", 3), 4)
TABLE = "DATA_title_versions"
#: Where in the routine the ``LDA.l`` operand that names the table is.
TABLE_OPERAND = 14


def routine_code(table: int) -> bytes:
    """``CODE_AdvancedTitle_SetVersion`` as the build assembles it, reading
    the table at bus address ``table``."""
    return (
        bytes((0xE2, 0x10, 0xAD, 0x18, 0x02, 0x4A, 0x2C, 0x1A, 0x01, 0x10, 0x01))
        + bytes((0x3A, 0xAA, 0xBF))
        + table.to_bytes(3, "little")
        + bytes((0x8D, 0x16, 0x02, 0xA9, 0x68, 0x85, 0x10, 0x6B))
    )


ROUTINE_LENGTH = len(routine_code(0))

# -- the tile slots -----------------------------------------------------------------

#: The table file, relative to a source root, and its label.
GRAPHICS_FILE = PurePosixPath(GAME_FOLDER, "Tables/TitleScreen/Graphics.asm")
GRAPHICS_TABLE = "DATA_title_graphics"
SLOTS = 2
#: The VRAM word each slot's file starts at: BG1 and BG2's characters
#: ``$100``-``$17F`` and ``$180``-``$1FF`` (character base ``$2000``).
SLOT_WORDS = (0x2800, 0x2C00)
#: A slot's file is 128 2bpp characters. LZ2 ``$00`` is 4,096 bytes, never a
#: slot's, so the table writes no file as ``$00``.
SLOT_LENGTH = 0x800
NONE = 0x00

type Slots = tuple[int | None, ...]

#: The stock table: no file in either slot.
STOCK: Slots = (None,) * SLOTS


class TitleSettingsError(SettingsError):
    """A title screen setting the build cannot carry, or a table file that
    cannot be read, named."""


def parse(text: str, name: str = "the text") -> Slots:
    """The slots :data:`GRAPHICS_TABLE` in ``text`` names, ``None`` for
    ``$00``; :class:`TitleSettingsError` for a table that is not two bytes."""
    try:
        data = asm_data.run(text, GRAPHICS_TABLE, None, name).data
    except asm_data.AsmDataError as error:
        raise TitleSettingsError(str(error)) from None
    if len(data) != SLOTS:
        raise TitleSettingsError(
            f"{name}'s {GRAPHICS_TABLE} is {len(data)} bytes, not one a slot ({SLOTS})"
        )
    return tuple(None if file == NONE else file for file in data)


def rewritten(text: str, slots: Sequence[int | None]) -> str:
    """``text`` with :data:`GRAPHICS_TABLE` naming ``slots``, ``None`` as
    ``$00``; every other character stays."""
    if len(slots) != SLOTS:
        raise ValueError(f"{len(slots)} slots; the title has {SLOTS}")
    return asm_data.rewritten(
        text,
        GRAPHICS_TABLE,
        None,
        {slot: NONE if file is None else file for slot, file in enumerate(slots)},
    )


def read(src_dir: Path) -> Slots:
    """The slots :data:`GRAPHICS_FILE` of the source root ``src_dir`` names."""
    path = src_dir / GRAPHICS_FILE
    return parse(path.read_text(encoding="utf-8"), str(path))


def stock_lengths(
    src_dir: Path, assets_dir: Path, features: Sequence[str]
) -> Callable[[int], int]:
    """The raw length of a stock LZ2 file by number, as a build of
    ``src_dir`` with ``features`` lays the LZ2 table out
    (:func:`yi_tools.packed.run_layout`: a removed file's row names its
    stand-in) and ``assets_dir`` holds the raw file."""

    @cache
    def rows() -> tuple[dict[str, PurePosixPath], tuple[str | int, ...]]:
        layout = run_layout(src_dir, features)
        by_label = {label: one for one, labels in layout.streams for label in labels}
        return by_label, layout.tables[LZ2_TABLE]

    def length(number: int) -> int:
        by_label, table = rows()
        relative = Packed.of(by_label[table[number]]).raw_relative
        return (assets_dir / relative).stat().st_size

    return length


def check(
    slots: Sequence[int | None],
    features: Iterable[str],
    declared: Iterable[AddedFile],
    stock_length: Callable[[int], int],
) -> None:
    """Refuses, by slot, a file the title's load cannot put in a slot: a
    number past the added LZ2 files' (``$FF``); an added number without
    Expandable graphics among ``features``, or one ``declared`` does not
    hold; and a file whose raw length (``stock_length`` for a stock number,
    the declaration's for an added one) is not :data:`SLOT_LENGTH`."""
    expandable = EXPANDABLE_GRAPHICS.on(tuple(features))
    added = {one.number: one for one in declared if one.kind == LZ2}
    for slot, file in enumerate(slots, 1):
        if file is None:
            continue
        where = f"title tile slot {slot}"
        if file > LZ2.last:
            raise TitleSettingsError(
                f"{where} names LZ2 ${file:02X}, which is no graphics file a "
                f"tile slot loads"
            )
        if file < LZ2.first:
            name, length = f"LZ2 ${file:02X}", stock_length(file)
        elif not expandable:
            raise TitleSettingsError(
                f"{where} names {LZ2.file_name(file)}, which only a build with "
                f"{EXPANDABLE_GRAPHICS.name} on carries"
            )
        elif file not in added:
            raise TitleSettingsError(
                f"{where} names {LZ2.file_name(file)}, which the project does "
                f"not declare"
            )
        else:
            name, length = LZ2.file_name(file), added[file].length
        if length != SLOT_LENGTH:
            raise TitleSettingsError(
                f"{where} names {name}, {length:,} bytes; a tile slot loads a "
                f"file of {SLOT_LENGTH:,}"
            )


# -- identifying the feature in an image --------------------------------------------

#: The tile slots' hook: a ``JML`` in place of ``LDY.w #$004F :
#: JMP.w CODE_load_compressed_gfx_files``, after the ``REP.b #$10``.
GRAPHICS_HOOK = Hook(Site("CODE_load_title_screen_gfx", 0x19), 6, JML)
#: The routine each slot's program runs through, and the table the programs'
#: offsets count from.
LOADER = "CODE_load_compressed_gfx_files_l"
LAYOUT = "DATA_scene_gfx_layout"
#: The slots' programs (``DATA_AdvancedTitle_SlotPrograms``), slot 2's
#: :data:`PROGRAM_BYTES` after slot 1's: an LZ2 entry naming direct page
#: ``$11`` or ``$12``, the slot's VRAM word, the end.
PROGRAMS = "DATA_AdvancedTitle_SlotPrograms"
PROGRAM_BYTES = 4
PROGRAMS_CODE = b"".join(
    bytes((0xF1 + slot,)) + word.to_bytes(2, "little") + b"\xff"
    for slot, word in enumerate(SLOT_WORDS)
)
#: Where in ``CODE_AdvancedTitle_LoadGraphics`` the operands are: the first
#: ``LDA.l`` of the table's, and slot 1's program's ``LDY``.
GRAPHICS_OPERAND = 8
PROGRAM_OPERAND = 18


def graphics_code(loader: int, table: int, program: int) -> bytes:
    """``CODE_AdvancedTitle_LoadGraphics`` as the build assembles it: its
    ``JSL``\\ s to ``loader``, reading the table at bus address ``table``,
    slot 1's program ``program`` bytes into :data:`LAYOUT`."""
    jsl = bytes((JSL,)) + loader.to_bytes(3, "little")

    def slot(index: int) -> bytes:
        offset = program + index * PROGRAM_BYTES
        return (
            bytes((0xAF,))
            + (table + index).to_bytes(3, "little")
            + bytes((0xF0, 0x0B, 0x85, 0x11 + index, 0xC2, 0x10, 0xA0))
            + offset.to_bytes(2, "little")
            + jsl
        )

    return bytes((0xA0, 0x4F, 0x00)) + jsl + slot(0) + slot(1) + bytes((0xAB, 0x6B))


GRAPHICS_LENGTH = len(graphics_code(0, 0, 0))


def slots_in(rom: Rom, found: Identified) -> Slots:
    """The slots a held image's table names, ``found`` its :func:`identify`;
    :class:`CannotLocate` saying why for an image that does not hold it."""
    data = rom.read(found.place(GRAPHICS_TABLE), SLOTS)
    return tuple(None if file == NONE else file for file in data)


def identify(rom: Rom) -> Identified:
    """Whether ``rom`` holds the feature: both hooks, at the ``JSL``'s
    target ``CODE_AdvancedTitle_SetVersion``, at the ``JML``'s
    ``CODE_AdvancedTitle_LoadGraphics`` running :data:`LOADER`, and the
    programs it names. Its own: the hooks, the routines, the tables and the
    programs. Its places: :data:`TABLE` and :data:`GRAPHICS_TABLE`. An image
    with one hook and not the other holds part of it."""
    both = (HOOK, GRAPHICS_HOOK)
    found = hooked(rom, both, _NAME)
    if found is not None:
        return found
    sites = hook_ranges(rom, both)
    try:
        routine = rom.hook(HOOK.site, JSL)
        code = rom.read(routine, ROUTINE_LENGTH)
        table = int.from_bytes(code[TABLE_OPERAND : TABLE_OPERAND + 3], "little")
        if code != routine_code(table):
            raise CannotLocate(
                f"the code at ${routine:06X}, which the JSL at {HOOK.site} calls, "
                f"is not CODE_AdvancedTitle_SetVersion"
            )
        rom.read(table, WORLDS)
        start, first = rom.offset(routine), rom.offset(table)
        ranges = [*sites, (start, start + ROUTINE_LENGTH), (first, first + WORLDS)]
        places = {TABLE: table, GRAPHICS_TABLE: _tile_slots(rom, ranges)}
    except CannotLocate as error:
        return Identified(Holding.PARTLY, str(error), sites, sites)
    return Identified(Holding.HELD, "", sites, tuple(ranges), places)


def _tile_slots(rom: Rom, ranges: list[tuple[int, int]]) -> int:
    """The tile slots' table in an image whose :data:`GRAPHICS_HOOK` holds
    its ``JML``: the routine and the programs checked, their ranges and the
    table's added to ``ranges``. :class:`CannotLocate` naming what differs."""
    routine = rom.hook(GRAPHICS_HOOK.site, JML)
    code = rom.read(routine, GRAPHICS_LENGTH)
    table, program = (
        int.from_bytes(code[at : at + width], "little")
        for at, width in ((GRAPHICS_OPERAND, 3), (PROGRAM_OPERAND, 2))
    )
    if code != graphics_code(rom.address(LOADER), table, program):
        raise CannotLocate(
            f"the code at ${routine:06X}, which the JML at {GRAPHICS_HOOK.site} "
            f"reaches, is not CODE_AdvancedTitle_LoadGraphics"
        )
    programs = rom.address(LAYOUT) + program
    if rom.read(programs, len(PROGRAMS_CODE)) != PROGRAMS_CODE:
        raise CannotLocate(
            f"the bytes at ${programs:06X}, which CODE_AdvancedTitle_LoadGraphics "
            f"runs, are not the tile slots' programs"
        )
    rom.read(table, SLOTS)
    for address, length in (
        (routine, GRAPHICS_LENGTH),
        (programs, len(PROGRAMS_CODE)),
        (table, SLOTS),
    ):
        start = rom.offset(address)
        ranges.append((start, start + length))
    return table
