"""Every SuperFX job a span of frames issues.

The 65816 starts a SuperFX routine through one of four trampolines the game
keeps in work RAM (``YI_BeginSuperFXProcessingRt`` and the three after it),
each of which stores the routine's address to R15 once. :func:`capture` stops
on those stores, so a job is one call of a trampoline, whatever the routine
does to resume itself.
"""

from __future__ import annotations

from dataclasses import dataclass

from yi_tools.emu.core import MesenCore
from yi_tools.emu.game import SUPERFX_CALL
from yi_tools.symbols import SymbolTable

#: ``STX PBR : STA R15``: the store that starts a job, once per trampoline.
_START = bytes((0x8E, 0x34, 0x30, 0x8D, 0x1E, 0x30))
#: The trampolines end before this offset of the block at ``SUPERFX_CALL``.
_BLOCK = 0x100
#: The second trampoline pushes the data bank before its store.
_PUSHES_BANK = 1


@dataclass(frozen=True)
class Job:
    frame: int
    #: The SuperFX routine: its address and the label it is, or is inside.
    routine: int
    label: str
    #: The 65816 routine that called the trampoline.
    caller: str
    #: R0-R15 as the routine starts, and as the trampoline returns.
    entry: tuple[int, ...]
    result: tuple[int, ...] | None


def capture(
    core: MesenCore, symbols: SymbolTable, frames: int, results: bool = False
) -> list[Job]:
    """Run ``frames`` frames and return the jobs issued, in order. With
    ``results``, each job also carries the registers its trampoline returns
    with, which costs a second stop per job."""
    block = core.read("bus", SUPERFX_CALL, _BLOCK)
    stores = [
        SUPERFX_CALL + at + 3 for at in range(_BLOCK) if block.startswith(_START, at)
    ]
    if len(stores) != 4:
        raise ValueError(
            f"{len(stores)} SuperFX trampolines at ${SUPERFX_CALL:06X}, not 4: "
            "the game has not copied them to RAM yet, or this is not a known build"
        )
    last = core.frame + frames
    found: list[Job] = []
    while (store := core.run_to_any(stores, last - core.frame)) is not None:
        cpu = core.cpu_state()
        pushed = _PUSHES_BANK if stores.index(store) == 1 else 0
        back = int.from_bytes(core.read("bus", cpu.sp + 1 + pushed, 3), "little")
        routine = ((cpu.x & 0xFF) << 16) | cpu.a
        frame = core.frame
        entry = (*core.gsu_state().r[:15], cpu.a)
        result = None
        if results:
            core.run_to(back + 1)
            result = tuple(core.gsu_state().r)
        else:
            core.step()
        found.append(
            Job(
                frame,
                routine,
                str(symbols.label_at(routine)),
                str(symbols.label_at(back)),
                entry,
                result,
            )
        )
    return found
