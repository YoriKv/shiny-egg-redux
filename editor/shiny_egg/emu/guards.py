"""The guards Debugging arms: standing breakpoints
(:meth:`yi_tools.emu.core.MesenCore.stand`) on what the cartridge's own code
never does, each a report's cause (:data:`shiny_egg.crash.GUARDED`).

- The SuperFX executing outside its code: its program's banks as the build
  placed them, through either half, the patches' SuperFX freespace
  included.
- The SuperFX writing past its RAM, into the mirrors only an address too
  high or the second RAM bank reaches; 128 KB of it leaves none.
- The SuperFX reading a bank its bus does not map, which answers 0.
- The 65816 executing work RAM other than the game's RAM code
  (:func:`shiny_egg.crash.ram_code`) and the core's own stubs.

The ranges come from the build's symbol files; the bus map is Mesen's
(``docs/yi/superfx.md``). ``docs/editor/test-debugging.md`` is the design.
Runs in the child only: importing this loads the emulator binding.
"""

from __future__ import annotations

from collections.abc import Iterable

from shiny_egg.crash import (
    SUPERFX_EXECUTE,
    SUPERFX_RAM_BANKS,
    SUPERFX_READ,
    SUPERFX_WRITE,
    ram_code,
)
from yi_tools.emu.core import STUB_RAM
from yi_tools.emu.structs import (
    BREAK_ON_EXECUTE,
    BREAK_ON_WRITE,
    Breakpoint,
    CpuType,
    MemoryType,
)
from yi_tools.superfx_exports import patch_freespace
from yi_tools.symbols import SymbolFile, SymbolTable, superfx_runs

#: ``BreakpointTypeFlags::Read``.
BREAK_ON_READ = 1
#: The SuperFX's bus: ROM in banks ``$00-$5F``, its RAM in
#: :data:`~shiny_egg.crash.SUPERFX_RAM_BANKS`, nothing else
#: (``Gsu::Gsu``'s mappings).
SUPERFX_ROM_BANKS = range(0x00, 0x60)
SUPERFX_BUS_END = 0x7FFFFF
#: Banks the SuperFX's program is assembled in: the ROM's 32 KB banks, below
#: the linear view its data runs are placed in.
PROGRAM_VIEW = 0x40
#: The bit that picks a 32 KB bank's high half, which its low half mirrors
#: on the SuperFX's bus.
LOW_HALF = 0x8000
#: Work RAM's last offset.
WORK_RAM_END = 0x1FFFF


def _breakpoint(
    cpu: CpuType, memory: MemoryType, kind: int, start: int, end: int
) -> Breakpoint:
    return Breakpoint(
        cpu_type=int(cpu),
        memory_type=int(memory),
        type=kind,
        start=start,
        end=end,
        enabled=True,
        ignore_dummy_operations=True,
    )


def _outside(spans: Iterable[tuple[int, int]], last: int) -> list[tuple[int, int]]:
    """``0`` to ``last`` but the inclusive ``spans``, as inclusive spans."""
    gaps, at = [], 0
    for start, end in sorted(spans):
        if start > at:
            gaps.append((at, start - 1))
        at = max(at, end + 1)
    if at <= last:
        gaps.append((at, last))
    return gaps


def superfx_code(superfx: SymbolFile) -> list[tuple[int, int]]:
    """The SuperFX program's code on its bus, as inclusive spans: the runs
    of its program banks with the low halves that mirror them, which the
    game also runs from, and the patches' freespace regions."""
    runs = [
        (run.base, run.base + run.end - run.start - 1)
        for run in superfx_runs(superfx)
        if run.base >> 16 < PROGRAM_VIEW
    ]
    mirrors = [(start & ~LOW_HALF, end & ~LOW_HALF) for start, end in runs]
    freespace = [(run.start, run.end - 1) for run in patch_freespace(superfx)]
    return runs + mirrors + freespace


def superfx_guards(superfx: SymbolFile, ram_size: int) -> dict[str, list[Breakpoint]]:
    """The SuperFX's guards by cause, for a cartridge with ``ram_size``
    bytes of SuperFX RAM."""
    gsu, bus = CpuType.GSU, MemoryType.GSU_MEMORY
    first_ram = SUPERFX_RAM_BANKS[0] << 16
    last_ram = SUPERFX_RAM_BANKS[-1] << 16 | 0xFFFF
    unmapped = _outside(
        [
            (SUPERFX_ROM_BANKS[0] << 16, SUPERFX_ROM_BANKS[-1] << 16 | 0xFFFF),
            (first_ram, last_ram),
        ],
        SUPERFX_BUS_END,
    )
    return {
        SUPERFX_EXECUTE: [
            _breakpoint(gsu, bus, BREAK_ON_EXECUTE, start, end)
            for start, end in _outside(superfx_code(superfx), SUPERFX_BUS_END)
        ],
        SUPERFX_WRITE: [
            _breakpoint(gsu, bus, BREAK_ON_WRITE, start, end)
            for start, end in _outside([(0, first_ram + ram_size - 1)], last_ram)
        ],
        SUPERFX_READ: [
            _breakpoint(gsu, bus, BREAK_ON_READ, start, end) for start, end in unmapped
        ],
    }


def ram_guard(symbols: SymbolTable) -> list[Breakpoint]:
    """The 65816's guard on work RAM: everywhere but the game's RAM code
    and the core's stubs, through every mirror."""
    allowed = [(start, start + length - 1) for start, length, _ in ram_code(symbols)]
    return [
        _breakpoint(
            CpuType.SNES, MemoryType.SNES_WORK_RAM, BREAK_ON_EXECUTE, start, end
        )
        for start, end in _outside([*allowed, STUB_RAM], WORK_RAM_END)
    ]
