"""The graphics files and the palette a changer puts in a level: a Sprite
Graphics Changer's laid in a machine for the capture of a record past it, and
a Graphic/Palette Changer's read for Layer 1's picture.

Runs in the child only. The bytes are the mapped ROM's, so a patch set's
picture is what a slot gets, and the MSU-1 data file's for a file it holds.
**A file the ROM was built without** (an added file not built yet) is in no
slot: its slot is blank, and :func:`lay` answers it.
``docs/editor/emulator-worker.md`` (BG1 variants, sprite art) is the design.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from shiny_egg.added_rows import row_at
from shiny_egg.run_layout import Refused
from shiny_egg.sprite_art import InEffect
from shiny_egg.sprite_regions import SLOTS_AT
from yi_tools import layer1_changer, lz2, lz16, rom_map
from yi_tools.added_graphics import (
    LZ2,
    LZ16,
    ROW_BYTES,
    AddedKind,
    in_part,
)
from yi_tools.emu import ram
from yi_tools.emu.core import MesenCore
from yi_tools.msu import FILE_ROW, msu_path
from yi_tools.sprite_graphics_changer import SLOT_LENGTH, SLOTS

#: The file in each slot, as a sprite's spawn finds its own.
FILES_AT = ram.gsuram("EXRAM_YI_Level_SpritesetFile1")
SPRITE_FILES = "DATA_sprite_gfx_file_table"
#: The header's Sprite Palette, as the level's routines find it.
PALETTE_AT = ram.wram("RAM_YI_Level_LevelHeaderSpritePaletteLo")
#: Each palette's place in the blob, and the blob: row 14's colors, then row
#: 15's, color 0 of neither.
PALETTES = "DATA_sprite_palette_ptrs"
BLOB = "DATA_master_palette_rom_blob"
COLORS_LENGTH = 15 * 2
#: CGRAM's mirror, and the colors a fade starts from after it.
MIRROR = ram.gsuram("EXRAM_YI_Global_PaletteMirror")
FADE_BASE = 0x2D6C
#: Color 1 of rows 14 and 15, in bytes.
ROWS_AT = (0xE1 * 2, 0xF1 * 2)

#: Each BG1 palette's place in the blob, World 6's dark ones aside, which no
#: changer reads.
BG1_PALETTES = "DATA_bg1_palette_ptrs"
#: The runs of colors a BG1 palette is, as ``CODE_init_palette_spr`` copies
#: them: the first's number, its place from the palette's in bytes, and how
#: many.
BG1_RUNS = (
    (0x41, 0, 15),
    (0x51, 30, 15),
    (0x1C, 60, 4),
    (0x2C, 68, 4),
    (0x3C, 76, 4),
)


def lay(
    core: MesenCore, names: Mapping[str, int], rom: Path, changed: InEffect
) -> frozenset[int]:
    """Put ``changed``'s files, a slot's each, and its palette in the machine of
    ``core`` as it stands, but where it holds them; ``rom`` is the ROM the core
    loaded. The files the ROM was built without."""
    files = changed.files
    held = core.read("gsuram", FILES_AT, SLOTS)
    absent = set()
    for slot, (file, was) in enumerate(zip(files, held, strict=True)):
        if file == was:
            continue
        characters = _characters(core, names, rom, LZ16, file, SLOT_LENGTH)
        if characters is None:
            absent.add(file)
            characters = bytes(SLOT_LENGTH)
        core.write("vram", SLOTS_AT + slot * SLOT_LENGTH, characters)
    core.write("gsuram", FILES_AT, files)
    _lay_palette(core, names, changed.palette)
    return frozenset(absent)


def _lay_palette(core: MesenCore, names: Mapping[str, int], palette: int) -> None:
    """Make sprite palette ``palette`` the machine's as
    ``CODE_SpriteGraphicsChanger_Main`` does, and in CGRAM, where the
    mirror goes by the next frame."""
    if core.read_word("wram", PALETTE_AT) == palette:
        return
    core.write_word("wram", PALETTE_AT, palette)
    offset = core.read_word("rom", rom_map.rom_offset(names[PALETTES]) + 2 * palette)
    blob = rom_map.rom_offset(names[BLOB]) + offset
    for row, at in enumerate(ROWS_AT):
        colors = core.read("rom", blob + row * COLORS_LENGTH, COLORS_LENGTH)
        core.write("cgram", at, colors)
        for mirror in (MIRROR, FADE_BASE):
            core.write("gsuram", mirror + at, colors)


def own_file(core: MesenCore, names: Mapping[str, int], sprite: int) -> int:
    """The file ``sprite``'s graphics are in, as the mapped ROM has it."""
    at = rom_map.rom_offset(names[SPRITE_FILES]) + 2 * sprite
    return core.read("rom", at, 1)[0]


def layer1_file(
    core: MesenCore, names: Mapping[str, int], rom: Path, file: int
) -> bytes:
    """The characters a Layer 1 slot takes of LZ2 file ``file``, as the mapped
    ROM has it; blank for one the ROM was built without."""
    length = layer1_changer.SLOT_LENGTH
    return _characters(core, names, rom, LZ2, file, length) or bytes(length)


def bg1_colors(
    core: MesenCore, names: Mapping[str, int], cgram: bytes, palette: int
) -> bytes:
    """``cgram`` with BG1 palette ``palette`` written over the machine's as a
    changer writes it: in the palette mirror, so a color the mirror has
    already stays as the picture shows it."""
    at = rom_map.rom_offset(names[BG1_PALETTES]) + 2 * palette
    start = rom_map.rom_offset(names[BLOB]) + core.read_word("rom", at)
    changed = bytearray(cgram)
    for number, offset, count in BG1_RUNS:
        first, length = 2 * number, 2 * count
        new = core.read("rom", start + offset, length)
        old = core.read("gsuram", MIRROR + first, length)
        for by in range(length):
            if new[by] != old[by]:
                changed[first + by] = new[by]
    return bytes(changed)


def _characters(
    core: MesenCore,
    names: Mapping[str, int],
    rom: Path,
    kind: AddedKind,
    file: int,
    length: int,
) -> bytes | None:
    """The ``length`` bytes of ``kind``'s file ``file`` a slot takes, its
    first; ``None`` for an added file the ROM was built without."""
    at = row_at(names, kind, file)
    if at is None:
        return None
    row = int.from_bytes(core.read("rom", rom_map.rom_offset(at), ROW_BYTES), "little")
    if file >= kind.first and row == names[kind.gap]:
        return None
    try:
        if row & FILE_ROW:
            raw = in_part(msu_path(rom).read_bytes(), row)
        else:
            stream = core.dump("rom")[rom_map.rom_offset(row) :]
            if kind is LZ16:
                raw, _ = lz16.decode(stream, length // lz16.ROW_BYTES)
            else:
                raw, _ = lz2.decode(stream, length)
    except ValueError as error:
        raise Refused(f"{_called(kind, file)} cannot be read: {error}") from None
    if len(raw) < length:
        raise Refused(
            f"{_called(kind, file)} has {len(raw):,} bytes, and the slot takes "
            f"{length:,}"
        )
    return raw[:length]


def _called(kind: AddedKind, file: int) -> str:
    """The file by its type and number."""
    return f"{kind.format} {kind.spelled(file)}"
