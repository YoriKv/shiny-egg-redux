"""Advanced level Yoshi settings, told in a built image: the feature
(:data:`yi_tools.features.ADVANCED_LEVEL_YOSHI_SETTINGS`) with which a build
adds Yoshi modes (:mod:`yi_tools.yoshi_modes`) and a level names the one it is
played in (:attr:`yi_tools.advanced_level_settings.LevelSettings.yoshi_mode`).

It is built on Advanced level settings: a level's mode is an entry of that
feature's list, which its routine finds. :func:`identify` tells it, and
:func:`check_reads` refuses a build whose patches broke a read of a number.
``docs/yi/yoshi-movement.md`` "Yoshi modes" has the code. Standard library
only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from yi_tools import advanced_level_settings
from yi_tools.advanced_level_settings import ARRIVAL_KEEP, FIND, Routine
from yi_tools.features import ADVANCED_LEVEL_SETTINGS, ADVANCED_LEVEL_YOSHI_SETTINGS
from yi_tools.patches import PatchError
from yi_tools.rom_map import rom_offset
from yi_tools.sites import (
    JML,
    JSL,
    LDA_LONG_X,
    CannotLocate,
    Holding,
    Hook,
    Identified,
    Site,
    Step,
    agreed,
    hook_ranges,
    hooked,
    listed,
)
from yi_tools.yoshi_modes import BUILT, VALUES, VALUES_FILE, Value

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

# JSL.l CODE_copy_division_lookup_to_sram
ENTER_LEVEL = Hook(Site("CODE_01B12D", 0x00), 4)
# JSL.l CODE_dma_init_gen_purpose, the last
LOAD_DEFAULT = Hook(Site("CODE_clear_basic_states", 0x42), 4, JML)
#: Each hook and the routine it calls, as Advanced level settings'
#: (:data:`yi_tools.advanced_level_settings.HOOKS`).
HOOKS: tuple[tuple[Hook, Routine], ...] = (
    (ENTER_LEVEL, Routine("CODE_YoshiModes_EnterLevel", 14)),
    # Its own 11 bytes, then CODE_YoshiModes_LoadLevel's 17,
    # CODE_YoshiModes_Load's 23 and the default mode's header.
    (LOAD_DEFAULT, Routine("CODE_YoshiModes_LoadDefault", 79)),
)
#: ``CODE_AdvancedLevelSettings_MapArrivalKeep`` with the level's mode loaded
#: at its end, longer than Advanced level settings alone has it.
KEEP = Routine("CODE_AdvancedLevelSettings_MapArrivalKeep", 27)
#: The SuperFX side: the bytes of bank ``$0B`` a build with the feature on
#: assembles otherwise, by label, offset and length
#: (``YI/SuperFX/Banks/Bank0B.asm``).
SITES = (
    ("CODE_0BB4A6", 0x0A, 2),  # the Mole's jump into the gravity
    ("CODE_0BC908", 0x04, 1),
    ("CODE_0BC91A", 0x00, 25),  # the ground pound's fall
    ("CODE_0BCA2D", 0x0C, 1),
    ("CODE_0BCA2D", 0x14, 1),
    ("CODE_0BCA50", 0x17, 1),
    ("CODE_0BCA50", 0x19, 9),  # the jump out of water
    ("CODE_0BCA76", 0x05, 1),
    ("CODE_0BCA76", 0x0C, 1),
    ("CODE_0BCA84", 0x08, 23),  # the rise in water
    ("CODE_0BCB43", 0x06, 1),
    ("CODE_0BCB7F", 0x0C, 32),  # the fall into water
    ("CODE_0BCD11", 0x0A, 2),  # the jump into it on a platform
    ("CODE_0BCD52", 0x00, 264),  # a jump to the flutter and gravity
    ("CODE_0BE090", 0x1F, 1),
    ("CODE_0BE090", 0x21, 53),  # the jump's speeds
    # The flutter and gravity (YI/SuperFX/Routines/YoshiAirborne.asm), first
    # in the bank's patch freespace, right after stock's last routine.
    ("CODE_0BF3AB", 0x0C, 280),
)
#: Where the mode's numbers are in the GSU's RAM, a word each in
#: :data:`~yi_tools.yoshi_modes.VALUES`' order (``!EXRAM_YI_YoshiMode_*``).
_MODE_RAM = 0x8000


@dataclass(frozen=True)
class Read:
    """The ``LM Rn, (word)`` that loads a mode's number with the feature on."""

    value: Value
    #: Its offset from the label of :attr:`Value.operand`.
    at: int

    @property
    def held(self) -> bytes:
        """Its four bytes: the register is the immediate's."""
        word = _MODE_RAM + 2 * VALUES.index(self.value)
        register = self.value.operand.opcode & 0x0F
        return bytes((0x3D, 0xF0 | register)) + word.to_bytes(2, "little")


#: The offsets that are not the immediate's: another ``LM`` before it, and an
#: instruction before it a byte shorter.
_MOVED = {"extended_flutter_end_speed": 0x09, "water_jump_speed": 0x1C}
#: The read of each of a mode's numbers.
READS = tuple(Read(value, _MOVED.get(value.id, value.operand.at)) for value in VALUES)
#: ``CODE_YoshiModes_LoadLevel``'s ``JSL.l CODE_AdvancedLevelSettings_Find``,
#: after its ``LDA.w #!AdvancedLevelSettings_Tag_YoshiMode``, and
#: ``CODE_YoshiModes_Load``'s ``LDA.l YI_YoshiModes,x``, from
#: ``CODE_YoshiModes_LoadDefault``, whose routine's range both are in.
FINDER = Step("CODE_YoshiModes_LoadDefault", 0x0E, JSL)
MODES_READ = Step("CODE_YoshiModes_LoadDefault", 0x20, LDA_LONG_X)
#: How a disagreement names the other readers of Find.
_FINDERS = f"{ADVANCED_LEVEL_SETTINGS.name}' routines"


def check_reads(
    image: bytes, labels: Mapping[str, int], patches: Sequence[str]
) -> None:
    """Raise :class:`~yi_tools.patches.PatchError` when one of ``patches``, the
    ids applied to ``image``, a build with the feature on whose SuperFX labels
    are ``labels``, wrote over a part of one of :data:`READS`: a patch made for
    the cartridge's shorter immediate, which leaves a broken instruction.

    A read is replaced whole when its first and last bytes both changed. The
    two between do not count: a jump put there may hold one of them by chance.
    """
    broken = []
    for read in READS:
        operand = read.value.operand
        start = rom_offset(labels[operand.label]) + read.at
        found = image[start : start + len(read.held)]
        whole = found[0] != read.held[0] and found[-1] != read.held[-1]
        if found != read.held and not whole:
            offset = f"+${operand.at:X}" if operand.at else ""
            broken.append(f"{read.value.name} ({operand.label}{offset})")
    if not broken:
        return
    feature = ADVANCED_LEVEL_YOSHI_SETTINGS.name
    raise PatchError(
        f"a patch writes over part of the code that loads {', '.join(broken)}. "
        f"With {feature} on, that number is read from the level's Yoshi mode by a "
        "longer instruction, which the patch breaks. Applied patches: "
        f"{', '.join(patches)}. Take the write out of the patch and set the number "
        f"in {VALUES_FILE} (Project > Yoshi in the editor), or build with {feature} "
        "off."
    )


def identify(rom: Rom) -> Identified:
    """Whether ``rom`` holds the feature: both hooks their opcode to their
    routine, and that routine's ``JSL`` to the Find of Advanced level
    settings, which the image must hold too. Its own: the hooks, the routines,
    the default mode's header and :data:`SITES`. Its place, whose bytes its
    reader claims: :data:`yi_tools.yoshi_modes.BUILT`."""
    hooks = tuple(hook for hook, _ in HOOKS)
    found = hooked(rom, hooks, ADVANCED_LEVEL_YOSHI_SETTINGS.name)
    if found is not None:
        return found
    sites = hook_ranges(rom, hooks)
    ranges = list(sites)
    try:
        find = advanced_level_settings.identify(rom).place(FIND.name)
        for hook, routine in (*HOOKS, (ARRIVAL_KEEP, KEEP)):
            start = rom.offset(rom.hook(hook.site, hook.opcode))
            ranges.append((start, start + routine.length))
        load = rom.hook(LOAD_DEFAULT.site, LOAD_DEFAULT.opcode)
        named = rom.step_operand(load, FINDER)
        agreed(listed(((find, _FINDERS), (named, str(FINDER)))), FIND.name)
        modes = rom.step_operand(load, MODES_READ)
        ranges.append((rom.offset(modes), rom.offset(modes) + 2))
        for label, at, length in SITES:
            start = rom.stock_offset(label) + at
            ranges.append((start, start + length))
    except CannotLocate as error:
        return Identified(Holding.PARTLY, str(error), sites, sites)
    return Identified(Holding.HELD, "", sites, tuple(ranges), {BUILT: modes})
