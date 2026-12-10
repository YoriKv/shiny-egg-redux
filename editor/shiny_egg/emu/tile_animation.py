"""Every animated tile strip on its first frame, for a level's picture.

The game's tile animator writes one step of the level's animation into VRAM
each frame, so the VRAM of a capture holds whichever step it stopped on. A
picture pins it instead: from the warm state, the game's own priming routine
runs from a chosen start and one animator step follows it, and VRAM is then
every strip's first frame. What each handler reads, and so why the start is
what it is, is in the comment blocks of ``DATA_tile_animation_ptrs``'s
handlers in ``yi/src/YI/Banks/Bank00.asm``.
"""

from __future__ import annotations

from yi_tools.emu import ram
from yi_tools.emu.core import MesenCore
from yi_tools.symbols import SymbolTable

#: The routine the level load primes the strips with: 32 animator steps.
PRIME = "CODE_init_tileset_animation"
#: The animator, one step: it returns with ``RTS``.
STEP = "CODE_animate_bg_tilesets"
#: The frame counter the animator's default slots and most handlers read.
COUNTER = ram.gsuram("EXRAM_YI_Global_SpriteFrameCounterLo")
#: Nonzero, the animator does not advance
#: ``!RAM_YI_Level_TilesetAnimationTickLo``: it stays at the value
#: :data:`STARTS` gives it. Every level's load holds it at 1 already.
FREEZE = ram.gsuram("EXRAM_YI_Level_FreezeSpritesFlagLo")
#: The handlers' own words, each by its define, and the value a step starts
#: it from: each handler that advances its words before it draws reaches
#: its first frame on the step, and every other stays on its first frame
#: throughout. ``Frame2Lo`` is two before its wrap to 0 and ``Frame3Lo`` one
#: before 0; ``Tick2Lo`` and ``Tick3Lo`` are one before their threshold of 6.
STARTS = (
    (ram.wram("RAM_YI_Level_TilesetAnimationFrameLo"), 0x0000),
    (ram.wram("RAM_YI_Level_TilesetAnimationFrame2Lo"), 0x000E),
    (ram.wram("RAM_YI_Level_TilesetAnimationFrame3Lo"), 0xFFFF),
    (ram.wram("RAM_YI_Level_TilesetAnimationTickLo"), 0x0000),
    (ram.wram("RAM_YI_Level_TilesetAnimationTick2Lo"), 0x0005),
    (ram.wram("RAM_YI_Level_TilesetAnimationTick3Lo"), 0x0005),
)
#: The counter the priming starts from: its last eight steps are counter
#: values 0 to 7, the default slots' frame 0 (bits 1-2 the slot, 3-4 the
#: frame), and every handler that reads only the counter draws its first
#: frame on them except the smiley clouds, whose frame is bits 2-3.
PRIMED_FROM = 7
#: The counter of the step after the priming: the clouds' frame 0, which
#: rewrites only the coin slot of the default slots, on its own frame 0.
STEPPED_AT = 0
#: The animator's entry state: the direct page at ``!REGISTER_DMAEnable``,
#: whence it addresses the DMA registers, and a 16-bit accumulator with
#: 8-bit index registers.
DIRECT_PAGE = 0x420B
P_A16_X8 = 0x10


def first_frames(core: MesenCore, symbols: SymbolTable) -> bytes:
    """VRAM with every strip the level's animation writes on its first
    frame, from the machine stopped at a level's capture point. The machine
    is left changed: restore it.

    The animator's DMA lands only in forced blank, which every level's
    capture point is in; one that is not raises."""
    if not core.ppu_state().forced_blank:
        raise RuntimeError(
            "the capture point is not in forced blank: VRAM would refuse "
            "the tile animation's writes"
        )
    core.silence_interrupts()
    _start(core, PRIMED_FROM)
    core.call(symbols.names[PRIME])
    _start(core, STEPPED_AT)
    core.call(
        symbols.names[STEP],
        returns="rts",
        d=DIRECT_PAGE,
        dbr=0,
        p=P_A16_X8,
    )
    return core.dump("vram")


def _start(core: MesenCore, counter: int) -> None:
    """The counter, the freeze flag and the handlers' words a step starts
    from."""
    core.write_word("gsuram", COUNTER, counter)
    core.write_word("gsuram", FREEZE, 1)
    for address, value in STARTS:
        core.write_word("wram", address, value)
