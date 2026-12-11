"""A :class:`~shiny_egg.crash.CrashReport` read off a stopped core: before a
``BRK``, ``COP``, ``WDM`` or ``STP``
(:meth:`yi_tools.emu.core.MesenCore.watch_for_breaks`), at a guard's
standing breakpoint (:meth:`~yi_tools.emu.core.MesenCore.stand`), or halted
in a hang or with the SuperFX still running.

Runs in the child only: importing this loads the emulator binding.
"""

from __future__ import annotations

from dataclasses import replace

from shiny_egg.crash import (
    MAX_CALLS,
    MAX_STACK,
    SFR_BITS,
    SIGNED,
    STACK_PAGE,
    SUPERFX_RAM_BANKS,
    TRACE_LENGTH,
    Call,
    CrashReport,
    SuperFX,
    Traced,
)
from yi_tools import rom_map
from yi_tools.emu import game
from yi_tools.emu.core import MesenCore
from yi_tools.emu.structs import (
    FRAME_IRQ,
    FRAME_NMI,
    CpuState,
    CpuType,
    GsuState,
    MemoryType,
)


class Hung(Exception):
    """The game's loop stopped while the machine ran on: the run is halted
    and :attr:`report` read off it."""

    def __init__(self, report: CrashReport) -> None:
        super().__init__(report.title)
        self.report = report


#: The last 65816 address of bank ``$00``, which the stack pointer indexes.
BANK_END = 0xFFFF
INTERRUPTS = {FRAME_NMI: "NMI", FRAME_IRQ: "IRQ"}


def read_report(
    core: MesenCore, state: CpuState, cause: str, stalled: int = 0
) -> CrashReport:
    """What ``core``, stopped at ``state`` by ``cause``, shows: the byte
    after the opcode and the stack read off the 65816's bus, as code and the
    stack may be anywhere it reaches; the call chain the debugger kept; the
    game's state from work RAM."""
    bus = MemoryType.SNES_MEMORY
    address = state.address
    following = (address & 0xFF0000) | ((address + 1) & 0xFFFF)
    top = STACK_PAGE[1]
    start = min(state.sp + 1, BANK_END)
    length = max(0, min(top - state.sp, MAX_STACK))
    world = core.read_word(MemoryType.SNES_WORK_RAM, game.CURRENT_WORLD)
    superfx = read_superfx(core)
    calls = tuple(
        Call(frame.source, frame.target, INTERRUPTS.get(frame.flags, ""))
        for frame in core.call_stack()[-MAX_CALLS:]
    )
    return CrashReport(
        cause=cause,
        address=address,
        signature=core.read_byte(bus, following) if cause in SIGNED else None,
        a=state.a,
        x=state.x,
        y=state.y,
        d=state.d,
        db=state.dbr,
        sp=state.sp,
        ps=state.ps,
        emulation=bool(state.emulation_mode),
        game_mode=game.game_mode(core),
        world=world // 2 + 1,
        slot=core.read_byte(MemoryType.SNES_WORK_RAM, game.LEVEL_FROM_MAP),
        stack=core.read(bus, start, length) if length else b"",
        stack_at=start,
        stack_complete=length == max(0, top - state.sp),
        calls=calls,
        stalled=stalled,
        superfx=superfx,
        access=core.break_address,
        rom_held=(
            superfx.running and superfx.ron and rom_map.rom_offset(address) is not None
        ),
    )


def superfx_registers(gsu: GsuState, pc: int) -> SuperFX:
    """The SuperFX of ``gsu``, its next instruction at ``pc``
    (:meth:`~yi_tools.emu.core.MesenCore.instruction_address`): registers
    only, as RAM Watch shows them."""
    return SuperFX(
        r=tuple(gsu.r),
        sfr=_sfr(gsu),
        pbr=gsu.program_bank,
        rombr=gsu.rom_bank,
        rambr=gsu.ram_bank,
        ron=bool(gsu.gsu_rom_access),
        ran=bool(gsu.gsu_ram_access),
        pc=pc,
    )


def read_superfx(core: MesenCore) -> SuperFX:
    """The SuperFX as the debugger sees it, with the RAM it executed since
    the access counters were last reset, and its last instructions when the
    core keeps them."""
    trace = ()
    if core.keeps_trace(CpuType.GSU):
        trace = tuple(
            Traced(pc, text)
            for pc, text in core.last_instructions(CpuType.GSU, TRACE_LENGTH)
        )
    executed = core.access_counters(
        MemoryType.GSU_WORK_RAM, 0, core.memory_size(MemoryType.GSU_WORK_RAM)
    )
    runs: list[list[int]] = []
    for offset, counters in enumerate(executed):
        if not counters.exec_count:
            continue
        if runs and runs[-1][1] == offset - 1:
            runs[-1][1] = offset
        else:
            runs.append([offset, offset])
    bank = SUPERFX_RAM_BANKS[0] << 16
    return replace(
        superfx_registers(core.gsu_state(), core.instruction_address(CpuType.GSU)),
        ram_executed=tuple((bank | a, bank | b) for a, b in runs),
        trace=trace,
    )


#: The words :data:`SFR_BITS` spells, as :class:`GsuFlags` names them.
_FLAG_FIELDS = {
    "ROM read pending": "rom_read_pending",
    "ALT1": "alt1",
    "ALT2": "alt2",
    "immediate low": "imm_low",
    "immediate high": "imm_high",
    "IRQ": "irq",
}


def _sfr(gsu: GsuState) -> int:
    """The SFR as the hardware lays its bits out."""
    return sum(
        1 << bit
        for bit, word in SFR_BITS
        if getattr(gsu.sfr, _FLAG_FIELDS.get(word, word))
    )
