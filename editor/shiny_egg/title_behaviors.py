"""The title island's moving objects: a port of ``CODE_178919``, which runs
the 16 slots each tick, and the behaviors it dispatches through
``DATA_17890D``, in the cartridge's integer math, as a pure step.

``docs/yi/title-screen.md`` has what each behavior does to its record and
its slot. The state, :class:`Moving`, is the records as SuperFX RAM
``!EXRAM_YI_TitleScreen_ObjectRecords`` holds them and the slots as
``!RAM_YI_TitleScreen_ObjectSlots`` holds them, with Yoshi's facing base
(``!RAM_YI_TitleScreen_YoshiFacingBase``). :func:`start` is the state a
still draws at tick 0: the records :func:`~shiny_egg.title_island.shown`
gives and the slot list with the load's writes for cleared worlds.
:func:`step` is one tick at the angle the tick ends at. Yoshi's slot runs
only the idle title's state: Start's turn, the castle's explosion and the
final cinema's stork (behavior ``$0C``) are not run. The tables are read
from the source, never written.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from shiny_egg import title_island
from shiny_egg.title_island import (
    CIRCLE_BEHAVIOR,
    FLAG_BEHAVIOR,
    FRAMES_BEHAVIOR,
    SLOT,
    SMOKE_BEHAVIOR,
    YOSHI_BEHAVIOR,
    Record,
    TitleIsland,
)
from shiny_egg.title_tables import Read
from yi_tools import asm_data, asm_lex

BANK17 = Path("YI/Banks/Bank17.asm")
#: The 65816's cosine and sine tables' file.
BANK00 = Path("YI/Banks/Bank00.asm")
#: The files the tables are read from.
SOURCES = (BANK17, BANK00)
#: The slots ``CODE_178919`` runs.
SLOTS = 16
#: ``CODE_178933``: around the center at this radius, a step a tick.
CIRCLE_RADIUS = 0x40
#: ``CODE_1789A8``: around this point at this radius, four steps a tick.
FRAMES_CENTER = (0xB6, 0xF0)
FRAMES_RADIUS = 0x10
FRAMES_STEP = 4
FRAMES_COUNT = 8
#: ``CODE_17896A``: the smoke rises this much a tick, back to this height
#: every :data:`SMOKE_TICKS` ticks.
SMOKE_RISE = 2
SMOKE_HEIGHT = 0x1A
SMOKE_TICKS = 13
#: ``CODE_178A9E``: Yoshi's facing base is this less the start angle; his
#: type's index is the base plus the angle plus this, in eighths.
FACING = 0xC0
FACING_ROUND = 0x10

_SMOKE_X, _SMOKE_Y, _SMOKE_TYPES = "DATA_178943", "DATA_178950", "DATA_17895D"
_FRAME_TYPES, _YOSHI_TYPES = "DATA_1789A0", "DATA_178A56"
COSINE, SINE = "DATA_cosine_lut_8bit_radians", "DATA_sine_lut_8bit_radians"


@dataclass(frozen=True)
class Tables:
    """What the behaviors read: the smoke's drift and frames, the circling
    object's frames, Yoshi's types by facing, and the 65816's cosine and
    sine words, each 256 angles (the cosine runs on into the sine)."""

    smoke_x: bytes
    smoke_y: bytes
    smoke_types: bytes
    frame_types: bytes
    yoshi_types: bytes
    cos: tuple[int, ...]
    sin: tuple[int, ...]


def _between(text: str, start: str, end: str, name: str) -> bytes:
    return asm_data.run(text, start, end, name).data


def words_after(read_file: Read, label: str) -> tuple[int, ...]:
    """The unsigned words of the ``dw`` lines after ``label`` in
    :data:`BANK00`, up to the first line that is none, blank lines and
    comments passed over."""
    name = BANK00.as_posix()
    operands = asm_lex.table(read_file(BANK00).decode("utf-8"), label, "dw")
    if operands is None:
        raise ValueError(f"{name} has no {label}")
    words = []
    for written in operands:
        number = asm_lex.number(written)
        if number is None:
            raise ValueError(f"{name}: {label}'s {written} is not a word")
        words.append(number)
    return tuple(words)


def read_tables(read_file: Read) -> Tables:
    """The behaviors' tables, from banks ``$17`` and ``$00``."""
    text = read_file(BANK17).decode("utf-8")
    name = BANK17.as_posix()
    cos = words_after(read_file, COSINE)
    sin = words_after(read_file, SINE)
    tables = Tables(
        smoke_x=_between(text, _SMOKE_X, _SMOKE_Y, name),
        smoke_y=_between(text, _SMOKE_Y, _SMOKE_TYPES, name),
        smoke_types=_between(text, _SMOKE_TYPES, "CODE_17896A", name),
        frame_types=_between(text, _FRAME_TYPES, "CODE_1789A8", name),
        yoshi_types=_between(text, _YOSHI_TYPES, "CODE_178A9E", name)[:8],
        cos=(cos + sin)[:256],
        sin=sin[:256],
    )
    if (
        min(len(tables.smoke_x), len(tables.smoke_y), len(tables.smoke_types))
        < SMOKE_TICKS
        or len(tables.frame_types) < FRAMES_COUNT
        or len(tables.yoshi_types) < 8
        or len(tables.sin) < 256
    ):
        raise ValueError(f"{name} and {BANK00.as_posix()} lack the slots' tables")
    return tables


@dataclass(frozen=True)
class Moving:
    """The records (``!EXRAM_YI_TitleScreen_ObjectRecords``) and the 16
    slots (``!RAM_YI_TitleScreen_ObjectSlots``), four bytes each, and
    Yoshi's facing base (``!RAM_YI_TitleScreen_YoshiFacingBase``)."""

    records: bytes
    slots: bytes
    facing: int

    def placed(self) -> tuple[Record, ...]:
        """The records, as the plot draws them."""
        return tuple(
            Record.of(self.records[at : at + 4])
            for at in range(0, len(self.records), 4)
        )


def start(found: TitleIsland, world: int, final_cleared: bool = False) -> Moving:
    """World ``world``'s state at tick 0: the records as
    :func:`~shiny_egg.title_island.shown` draws them and the slots as the
    load leaves them, each cleared world's slot waving a flag (a byte store
    of :data:`~shiny_egg.title_island.FLAG_BEHAVIOR`, its byte 1 kept; for
    World 6 a word, byte 1 zeroed)."""
    records = title_island.shown(found, world, final_cleared)
    return from_records(
        tuple(one.record for one in records), found, world, final_cleared
    )


def from_records(
    records: tuple[Record, ...],
    found: TitleIsland,
    world: int,
    final_cleared: bool = False,
) -> Moving:
    """:func:`start` with ``records`` in place of the ones ``found`` gives:
    the flat island's as drawn, a drag included."""
    slots = bytearray()
    for slot in found.slot_list(world)[:SLOTS]:
        slots += bytes((slot.behavior, *slot.data))
    slots += bytes(SLOT * SLOTS - len(slots))
    if world == title_island.FINAL_WORLD:
        if final_cleared:
            at = SLOT * title_island.FINAL_WORLD
            slots[at : at + 2] = bytes((FLAG_BEHAVIOR, 0))
    else:
        for one in range(1, world):
            slots[SLOT * one] = FLAG_BEHAVIOR
    angle = found.angles[world - 1] & 0xFF
    return Moving(
        b"".join(one.bytes() for one in records), bytes(slots), (FACING - angle) & 0xFF
    )


def _toward(word: int, radius: int, base: int) -> int:
    """``CODE_1789D2``'s one axis: ``word`` (cosine or sine, signed 8.8)
    times ``radius``, rounded, plus ``base``, a byte."""
    size = (0x10000 - word if word & 0x8000 else word) & 0xFFFF
    if size >= 0x100:
        part = radius
    else:
        product = (size & 0xFF) * radius
        part = ((product >> 8) + (product >> 7 & 1)) & 0xFF
    if word & 0x8000:
        part = -part & 0xFF
    return (part + base) & 0xFF


def _circle(
    records: bytearray, at: int, tables: Tables, angle: int, radius: int, center
) -> None:
    records[at + 1] = _toward(tables.cos[angle], radius, center[0])
    records[at + 2] = _toward(tables.sin[angle], radius, center[1])


def step(state: Moving, tables: Tables, angle: int) -> Moving:
    """One tick of every slot, the last first, as ``CODE_178919`` runs
    them; ``angle`` is the island's angle the tick ends at, which Yoshi's
    type follows."""
    records = bytearray(state.records)
    slots = bytearray(state.slots)
    for index in reversed(range(SLOTS)):
        at, record = SLOT * index, SLOT * index
        behavior = slots[at]
        if not behavior:
            continue
        if slots[at + 3]:
            slots[at + 3] -= 1
        if behavior == CIRCLE_BEHAVIOR:
            slots[at + 1] = (slots[at + 1] + 1) & 0xFF
            _circle(records, record, tables, slots[at + 1], CIRCLE_RADIUS, (0, 0))
        elif behavior == SMOKE_BEHAVIOR:
            records[record + 3] = (records[record + 3] + SMOKE_RISE) & 0xFF
            phase = slots[at + 1] + 1
            if phase >= SMOKE_TICKS:
                phase = 0
                records[record + 3] = SMOKE_HEIGHT
            slots[at + 1] = phase
            records[record + 1] = (records[record + 1] + tables.smoke_x[phase]) & 0xFF
            records[record + 2] = (records[record + 2] + tables.smoke_y[phase]) & 0xFF
            records[record] = tables.smoke_types[phase]
        elif behavior == FRAMES_BEHAVIOR:
            frame = slots[at + 2] + 1
            if frame >= FRAMES_COUNT:
                frame = 0
            slots[at + 2] = frame
            records[record] = tables.frame_types[frame]
            slots[at + 1] = (slots[at + 1] + FRAMES_STEP) & 0xFF
            _circle(
                records, record, tables, slots[at + 1], FRAMES_RADIUS, FRAMES_CENTER
            )
        elif behavior == YOSHI_BEHAVIOR:
            facing = ((state.facing + angle) & 0xFF) + FACING_ROUND
            records[record] = tables.yoshi_types[(facing & 0xFF) >> 5]
        elif behavior == FLAG_BEHAVIOR:
            records[record] = (title_island.FLAG_TYPE + slots[at + 1]) & 0xFF
            slots[at + 1] = (slots[at + 1] + 1) & 3
        else:
            raise ValueError(
                f"slot {index}'s behavior ${behavior:02X} is not one the idle "
                f"title runs"
            )
    return Moving(bytes(records), bytes(slots), state.facing)


def stepped(state: Moving, tables: Tables, angle: int, ticks: int) -> Moving:
    """``state`` ``ticks`` ticks on, each ending at ``angle``: only Yoshi's
    type reads the angle, and only the tick's own."""
    for _ in range(ticks):
        state = step(state, tables, angle)
    return state
