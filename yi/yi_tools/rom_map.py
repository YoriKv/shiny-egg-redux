"""A built ROM read without running it: its labels, from the two symbol files
beside it, where a bus address lies in its image, and the banks the source
lays the image out in (:func:`banks`).

Loads no emulator core, so the editor's own process may use it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import NamedTuple

# At home in yi_tools.build; named here too for the callers that read a built
# ROM through this module.
from yi_tools.build import symbol_files as symbol_files
from yi_tools.level_data import is_level_file
from yi_tools.rom_versions import RomVersion
from yi_tools.symbols import SymbolFile, SymbolTable, free_runs, load_symbol_file

#: The bytes of a bank the source names in ``$00-$3F``, and of one it names in
#: ``$40-$5F``.
LOROM_BANK = 0x8000
WIDE_BANK = 0x10000


def symbols_beside(rom: Path) -> SymbolTable:
    """The labels of a built ROM, from the two symbol files beside it."""
    main, superfx = symbol_files(rom)
    return SymbolTable(load_symbol_file(main), load_symbol_file(superfx))


def labels_beside(
    rom: Path, names: Iterable[str], superfx: bool = False
) -> dict[str, int]:
    """The addresses of ``names``, labels of the main pass or of the
    ``superfx`` one, from that pass's symbol file beside ``rom``: its
    ``[labels]`` section alone, a fraction of the time :func:`symbols_beside`
    takes. A ``KeyError`` names a label it lacks."""
    wanted = set(names)
    found = labels_held_beside(rom, wanted, superfx)
    return {name: found[name] for name in wanted}


def labels_held_beside(
    rom: Path, names: Iterable[str], superfx: bool = False
) -> dict[str, int]:
    """:func:`labels_beside` of those of ``names`` the symbol file has."""
    wanted = set(names)
    text = symbol_files(rom)[superfx].read_text(encoding="latin-1")
    start = text.index("[labels]")
    end = text.find("\n[", start)
    found: dict[str, int] = {}
    for line in text[start:end].splitlines()[1:]:
        address, _, name = line.strip().partition(" ")
        if name in wanted and name not in found:
            found[name] = int(address.replace(":", ""), 16)
    return found


def rom_offset(address: int) -> int | None:
    """Where a bus address of this cartridge is in the ROM image, for either
    processor: banks ``$00-$3F`` hold 32 KB each at ``$8000``, banks
    ``$40-$5F`` the same image 64 KB at a time, and ``$80-$DF`` mirror both.
    ``None`` for an address that is not ROM."""
    bank, offset = (address >> 16) & 0x7F, address & 0xFFFF
    if bank < 0x40:
        return bank * LOROM_BANK + (offset & 0x7FFF) if offset >= 0x8000 else None
    if bank < 0x60:
        return (bank - 0x40) * WIDE_BANK + offset
    return None


def in_bank_of(address: int, offset: int) -> bool:
    """Whether image ``offset`` is in the bank the source names bus
    ``address``, a ROM address, in: 32 KB in ``$00-$3F``, 64 KB in
    ``$40-$5F``."""
    size = WIDE_BANK if (address >> 16) & 0x7F >= 0x40 else LOROM_BANK
    return rom_offset(address) // size == offset // size


#: The bytes a 16-bit index reaches past a pointer.
INDEX_REACH = 0x10000
#: The first bank past those ``$40-$5F`` name the image in.
_WIDE_END = 0x60


def carried_reach(address: int) -> int:
    """The bytes from bus ``address`` that the 65816 reads in image order
    through a long pointer and a 16-bit index (``[dp],y``): the sum carries
    into the bank byte, so up to :data:`INDEX_REACH`, while the next address
    is the next image byte. In ``$40-$5F`` ``$xx:FFFF`` carries to the next
    64 KB of the image, up to bank ``$5F``'s end; in ``$00-$3F`` it carries
    to ``$xx+1:0000``, which is not ROM, so the bank's end stops it. The
    level object stream is read so (``docs/yi/building.md``)."""
    bank, low = (address >> 16) & 0x7F, address & 0xFFFF
    if bank < 0x40:
        return INDEX_REACH - low
    return min(INDEX_REACH, ((_WIDE_END - bank) << 16) - low)


def bank_reach(address: int) -> int:
    """The bytes from bus ``address`` to its bank's last byte: what a reader
    whose index wraps inside the bank reaches in image order, as the
    SuperFX reads a sprite list (``ROMBR`` set once, a 16-bit ``R14``)."""
    return INDEX_REACH - (address & 0xFFFF)


def table(image: bytes, names: Mapping[str, int], start: str, end: str) -> bytes:
    """The bytes of ``image`` from label ``start`` up to label ``end``, by
    their addresses in ``names``."""
    at = rom_offset(names[start])
    return image[at : at + names[end] - names[start]]


def bus_address(offset: int) -> int:
    """The 65816's address of an image offset, in banks ``$00-$3F``: the
    inverse of :func:`rom_offset` for the 32 KB mapping."""
    return (offset >> 15) << 16 | 0x8000 | offset & 0x7FFF


def image_span(start: int, end: int) -> tuple[int, int]:
    """The image offsets of the bytes from bus address ``start`` up to
    ``end``, two labels around a run. ``end`` is one past the run, which in
    banks ``$00-$3F`` is no ROM address when the run ends its bank, so the
    run's last byte is what is mapped."""
    return rom_offset(start), rom_offset(end - 1) + 1


@dataclass(frozen=True)
class LevelRun:
    """A run of level files a build laid out back to back."""

    #: Its image span.
    start: int
    end: int
    #: The level files' labels at each offset of the run that has any,
    #: lowest first, each offset's sorted.
    files: tuple[tuple[str, ...], ...]


def level_runs(main: SymbolFile) -> list[LevelRun]:
    """The runs of level files a build laid out: each from its first level
    file's label to the next offset that no level file's label is at, lowest
    first."""
    at_offset: dict[int, list[str]] = {}
    for name, address in main.labels:
        offset = rom_offset(address)
        if offset is not None:
            files = at_offset.setdefault(offset, [])
            if is_level_file(name):
                files.append(name)
    runs: list[LevelRun] = []
    run: list[tuple[int, tuple[str, ...]]] = []
    for offset in sorted(at_offset):
        if at_offset[offset]:
            run.append((offset, tuple(sorted(at_offset[offset]))))
        elif run:
            runs.append(LevelRun(run[0][0], offset, tuple(files for _, files in run)))
            run = []
    if run:
        raise ValueError(f"the level files from image offset ${run[0][0]:X} run off it")
    return runs


class FreeSpan(NamedTuple):
    """A run of free bytes a pass labelled: its image span and its label."""

    start: int
    end: int
    name: str


def free_spans(main: SymbolFile, superfx: SymbolFile | None = None) -> list[FreeSpan]:
    """The runs of free bytes the main pass's symbol file labels, and the
    SuperFX pass's when given, lowest first: each from its claim, the claims
    of the SuperFX pass's runs read from the main pass's file
    (:func:`~yi_tools.symbols.free_runs`)."""
    runs = free_runs(main)
    if superfx is not None:
        runs += free_runs(superfx, claims=main)
    return sorted(FreeSpan(*image_span(run.start, run.end), run.name) for run in runs)


def rom_map_file(release: RomVersion) -> PurePosixPath:
    """The ROM map of ``release``, relative to the game folder."""
    return PurePosixPath("RomMap") / f"ROM_Map_{release.romid}.asm"


@dataclass(frozen=True)
class Bank:
    """One bank as the source names it: 32 KB at ``$8000`` in ``$00-$3F``,
    64 KB from ``$0000`` in ``$40-$5F``."""

    number: int
    #: Where it starts in the image.
    offset: int
    size: int

    @property
    def end(self) -> int:
        return self.offset + self.size

    def address(self, offset: int) -> int:
        """The bus address of an image offset inside this bank, as the source
        names it: the inverse of :func:`rom_offset`."""
        if self.size == LOROM_BANK:
            return bus_address(offset)
        return self.number << 16 | offset - self.offset


#: ``YI_LoadROMMap``, the macro that places every bank file.
_LOAD_ROM_MAP = re.compile(r"^macro YI_LoadROMMap\(\)$(.*?)^endmacro", re.M | re.S)
#: ``%YIBank<NN>Macros(!BANK_<S>, !BANK_<E>)``: the source's bank ``NN`` fills
#: the image's 32 KB banks ``S`` to ``E``.
_BANK_FILE = re.compile(
    r"^\s*%YIBank([0-9A-F]{2})Macros\(!BANK_([0-9A-F]{2}),\s*!BANK_([0-9A-F]{2})\)",
    re.M | re.I,
)


def banks(rom_map: str, size: int) -> tuple[Bank, ...]:
    """The banks of a ``size``-byte image, in image order, from the text of
    its ROM map (:func:`rom_map_file`).

    A bank file whose number is its first image bank is one 32 KB LoROM bank;
    any other fills its image banks as 64 KB banks numbered on from its own,
    so ``Bank57`` over ``$2E-$3F`` is ``$57-$5F``. The banks tile the image
    exactly and each starts where :func:`rom_offset` puts its first address,
    or this raises."""
    found = _LOAD_ROM_MAP.search(rom_map)
    if found is None:
        raise ValueError("the ROM map has no YI_LoadROMMap macro")
    made: list[Bank] = []
    for line in _BANK_FILE.finditer(found[1]):
        number, first, last = (int(part, 16) for part in line.groups())
        count = last - first + 1
        if number == first:
            if count != 1:
                raise ValueError(f"bank ${number:02X} fills {count} 32 KB banks")
            made.append(Bank(number, first * LOROM_BANK, LOROM_BANK))
            continue
        if count % 2:
            raise ValueError(f"bank ${number:02X} fills an odd {count} 32 KB banks")
        made.extend(
            Bank(number + step, (first + 2 * step) * LOROM_BANK, WIDE_BANK)
            for step in range(count // 2)
        )
    made.sort(key=lambda bank: bank.offset)
    reached = 0
    for bank in made:
        if bank.offset != reached:
            raise ValueError(f"bank ${bank.number:02X} starts at {bank.offset:#x}")
        first = bank.number << 16 | (0x8000 if bank.size == LOROM_BANK else 0)
        if rom_offset(first) != bank.offset:
            raise ValueError(f"bank ${bank.number:02X} is not where its addresses are")
        reached = bank.end
    if reached != size:
        raise ValueError(f"the banks cover {reached:#x} bytes of a {size:#x} image")
    return tuple(made)
