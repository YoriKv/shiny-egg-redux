"""Which labelled routines ran: the core's execute counters, read by label.

The core counts every executed byte of the ROM, whichever processor ran it.
Between :func:`start` and :func:`labels_run`, a label's count is how many
times the instruction at the label was executed, so a label inside a routine
counts the passes through it and a label nothing reached is absent. A SuperFX
label counts twice its passes: the core counts an opcode as it is prefetched
and again as it runs. Code the
game runs from work RAM (the block at ``!RAM_YI_Global_MainRAMCodeBlock``)
is counted against RAM and is not listed; :func:`copied_from` names an
address in it.

A savestate load zeroes the counters, as :func:`start` does.
"""

from __future__ import annotations

from collections.abc import Iterator

from yi_tools.emu.core import MesenCore
from yi_tools.emu.structs import AddressCounters, MemoryType

# At home in the core-free yi_tools.rom_map; named here too for the callers
# that read them from this module.
from yi_tools.rom_map import bus_address as bus_address
from yi_tools.rom_map import rom_offset as rom_offset
from yi_tools.rom_map import symbols_beside as symbols_beside
from yi_tools.symbols import SymbolTable

#: Counters read per call: one bank of the image.
_CHUNK = 0x8000

#: The reset copies the ROM from this label to the end of its bank into work
#: RAM bank ``$7E`` at the same 16-bit address (``!RAM_YI_Global_MainRAMCodeBlock``):
#: the NMI and IRQ handlers and the DMA queue run from the copy.
RAM_CODE_BLOCK = "YI_MainRAMCodeBlock"
_RAM_CODE_BANK = 0x7E0000


def copied_from(symbols: SymbolTable, address: int) -> int:
    """The ROM address of the instruction at 65816 ``address``: for one in
    the work-RAM copy of :data:`RAM_CODE_BLOCK`, the byte it was copied
    from, which the labels name; any other address is itself."""
    block = symbols.resolve(RAM_CODE_BLOCK)
    copy = _RAM_CODE_BANK | block & 0xFFFF
    if copy <= address <= _RAM_CODE_BANK | 0xFFFF:
        return block + address - copy
    return address


def start(core: MesenCore) -> None:
    """Count from here."""
    core.reset_access_counters()


def counters(
    core: MesenCore, memory: MemoryType | str, size: int
) -> Iterator[AddressCounters]:
    """The access counters of ``memory``'s first ``size`` bytes, in address
    order, read :data:`_CHUNK` at a time."""
    for at in range(0, size, _CHUNK):
        yield from core.access_counters(memory, at, min(_CHUNK, size - at))


def labels_run(core: MesenCore, symbols: SymbolTable) -> dict[str, int]:
    """Every label executed since :func:`start`, with its count, in address
    order. Labels sharing an address are one entry, under the name
    :func:`yi_tools.symbols.preferred` picks."""
    size = core.memory_size(MemoryType.SNES_PRG_ROM)
    counts = [c.exec_count for c in counters(core, MemoryType.SNES_PRG_ROM, size)]
    ran: dict[str, int] = {}
    for address in sorted(symbols.by_addr):
        offset = rom_offset(address)
        if offset is not None and offset < size and counts[offset]:
            ran[symbols.label_at(address).name] = counts[offset]
    return ran
