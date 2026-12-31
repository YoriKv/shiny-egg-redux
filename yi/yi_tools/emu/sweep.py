"""The coverage sweep: which bytes of the ROM, or of RAM, the game touches.

The sweep plays a fixed list of *units* (the front end, the maps, each of
the cartridge's level-data IDs, the bonus games, the mini-battles, the
scenes reached by game mode), each in a worker process with its own core,
and keeps per unit a *coverage map* of one :class:`Recording`: a byte per
ROM image byte (:data:`ROM`), or per byte of work RAM then SuperFX RAM
(:data:`MEMORY`), holding :data:`READ` where any processor or DMA read it,
:data:`EXECUTED` where one executed it, and in a memory map :data:`WRITTEN`
where one wrote it. The merge is their OR.
``docs/yi/investigating.md`` has what a unit plays and what the result means:
a byte read refutes "nothing uses it"; a byte never read only fails to refute
it.

The core's access counters are the source; a savestate load zeroes them, so a
unit reads them out (:func:`take`) before every load.
"""

from __future__ import annotations

import fnmatch
import json
import os
import time
import zlib
from bisect import bisect_right
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from multiprocessing import get_context
from pathlib import Path

from yi_tools.build_outputs import symbol_files
from yi_tools.level_data import (
    LEVEL_POINTERS,
    LEVELS,
    MINI_BATTLES,
    SLOTS,
    SLOTS_PER_WORLD,
    SPRITE_RECORD_LENGTH,
    SPRITE_TERMINATOR,
    decode_sprite_record,
    pointer_offset,
    record_offsets,
)
from yi_tools.rom_map import free_spans, in_bank_of, rom_offset
from yi_tools.symbols import (
    SymbolTable,
    format_offset,
    load_symbol_file,
    names_a_place,
    preferred,
)

#: Bits of a coverage map byte.
READ = 1
EXECUTED = 2
WRITTEN = 4

#: What a memory map covers, in order: each memory's name in the core, the bus
#: address of its first byte, and its size.
MEMORIES = (("wram", 0x7E0000, 0x20000), ("gsuram", 0x700000, 0x8000))

#: The bonus games, by the world whose map's bonus place plays each.
BONUS_GAMES = range(1, 7)
#: Game modes entered by writing the mode from a running level, with the
#: frames each runs: the death (no lives left: the game over) and the credits.
SCENES = {0x11: 1200, 0x1B: 20_000}
#: The units played through yi_tools.emu.progress: a goal's first clear and
#: a better score's, a file saved in World 6 then the title and the file
#: menus with it, a middle-ring restart, Baby Mario carried off, the giant
#: Baby Bowser, and his defeat through the ending and the credits.
PROGRESS = (
    "goal:first",
    "goal:score",
    "saved-file",
    "midring",
    "carry-off",
    "bowser:giant",
    "ending",
)
#: The slot whose goal the goal units clear (1-1), and the World 6 slot
#: whose clear saves the file the saved-file unit starts from (6-5).
GOAL_SLOT = 0x00
SAVE_SLOT = 0x40
#: Frames each progress unit plays on in the state it reached.
PROGRESS_FRAMES = 600

ENTRANCE_INDEXES = "YI_LevelDataPtrsAndEntranceData_DATA_level_entrance_indexes"
MAP_ENTRANCES = "YI_LevelDataPtrsAndEntranceData_DATA_map_level_entrances"
MIDWAY_ENTRANCES = "YI_LevelDataPtrsAndEntranceData_DATA_map_level_midway_entrances"
PROPERTIES = "DATA_object_property_table"
ENTRANCE_LENGTH = 4

#: Frames of play after each arrival in a level, and the arrivals a level
#: unit makes at most: its own entrances first, then cells of its sprites.
PLAY_FRAMES = 300
ENTRANCES_PER_LEVEL = 3
SPRITE_CELLS_PER_LEVEL = 3
#: Frames for the attract loop: the intro plays for some 12,600 frames, the
#: title some 4,300 before the intro comes round again.
ATTRACT_FRAMES = 18_000
#: Frames the title shows before the file menu is asked for.
ATTRACT_TITLE_FRAMES = 250
#: Frames between two looks at the game mode.
LOOK = 30
#: Frames of a bonus game or a mini-battle, and of a new game's opening.
GAME_FRAMES = 2400
OPENING_FRAMES = 6000

#: A level's input: (buttons, frames), repeated. Right with jumps, the
#: tongue, an egg aimed and thrown, a step back.
LEVEL_INPUT = (
    (("right",), 30),
    (("right", "b"), 18),
    (("right",), 20),
    (("y",), 6),
    ((), 6),
    (("a",), 4),
    ((), 12),
    (("a",), 4),
    ((), 10),
    (("right", "b"), 24),
    (("left",), 16),
    (("b",), 12),
    (("down",), 8),
)
#: A menu game's input: A presses with each direction between them.
MENU_INPUT = (
    (("a",), 3),
    ((), 40),
    (("right",), 3),
    ((), 20),
    (("a",), 3),
    ((), 40),
    (("down",), 3),
    ((), 20),
    (("b",), 3),
    ((), 30),
    (("left",), 3),
    ((), 20),
    (("up",), 3),
    ((), 20),
)


@dataclass(frozen=True)
class Arrival:
    """Where an exit or an entrance puts the player in a level: cell and the
    exit record's last byte."""

    x: int
    y: int
    state: int


#: Where a level without a shipped arrival or a sprite is entered.
FALLBACK = Arrival(0x08, 0x70, 0)


# -- the units -------------------------------------------------------------------


def units() -> list[str]:
    """Every unit's name, the costly level units last."""
    return [
        "attract",
        "file-select",
        "maps",
        *(f"bonus:{game}" for game in BONUS_GAMES),
        *(f"battle:${battle:02X}" for battle in MINI_BATTLES),
        *(f"scene:${mode:02X}" for mode in SCENES),
        *PROGRESS,
        *(f"level:${level:02X}" for level in LEVELS),
    ]


def select(names: Iterable[str], patterns: Iterable[str]) -> list[str]:
    """The names any of ``patterns`` (shell globs) matches; all without one."""
    patterns = list(patterns)
    return [
        name
        for name in names
        if not patterns or any(fnmatch.fnmatchcase(name, p) for p in patterns)
    ]


# -- what the ROM says about the levels -------------------------------------------


def level_arrivals(image: bytes, names: Mapping[str, int]) -> dict[int, list[Arrival]]:
    """Every arrival the shipped data names per destination ID: the map's
    entrances and middle rings, then every level's screen exits, in that
    order and without repeats. Mini-battle IDs keep their exits' bytes."""
    found: dict[int, dict[Arrival, None]] = {}

    def add(level: int, x: int, y: int, state: int) -> None:
        found.setdefault(level, {})[Arrival(x, y, state)] = None

    for label in (MAP_ENTRANCES, MIDWAY_ENTRANCES):
        at = rom_offset(names[label])
        end = rom_offset(names[_after(names, label)])
        for record in range(at, end, ENTRANCE_LENGTH):
            # The fourth byte is not an arrival state: the map enters in 0.
            level, x, y = image[record : record + 3]
            if level or x or y:
                add(level, x, y, 0)
    properties = _properties(image, names)
    for level in LEVELS:
        for exit_ in _exits(_stream(image, names, level, "obj"), properties):
            add(*exit_)
    return {level: list(arrivals) for level, arrivals in found.items()}


def level_worlds(image: bytes, names: Mapping[str, int]) -> dict[int, int]:
    """The world (1 to 6) each level is played in: its map slot's, or that of
    the first slot whose levels reach it by exits. World 6's levels load the
    dark BG1 tilesets and palettes, so a level is entered in its own world."""
    indexes = rom_offset(names[ENTRANCE_INDEXES])
    records = rom_offset(names[MAP_ENTRANCES])
    count = (records - indexes) // 2
    properties = _properties(image, names)
    worlds: dict[int, int] = {}
    waiting: list[int] = []
    for slot in range(min(count, SLOTS)):
        at = int.from_bytes(
            image[indexes + 2 * slot : indexes + 2 * slot + 2], "little"
        )
        if at or not slot:
            level = image[records + at]
            if level not in worlds:
                worlds[level] = slot // SLOTS_PER_WORLD + 1
                waiting.append(level)
    while waiting:
        level = waiting.pop(0)
        for destination, *_ in _exits(_stream(image, names, level, "obj"), properties):
            if destination in LEVELS and destination not in worlds:
                worlds[destination] = worlds[level]
                waiting.append(destination)
    return worlds


def _after(names: Mapping[str, int], label: str) -> str:
    """The label at the next address after ``label``'s: where its table ends."""
    at = names[label]
    return min((n for n in names if names[n] > at), key=lambda n: names[n])


def _properties(image: bytes, names: Mapping[str, int]) -> bytes:
    """The image's :data:`PROPERTIES`."""
    return image[rom_offset(names[PROPERTIES]) :][:0x100]


def _stream(image: bytes, names: Mapping[str, int], level: int, kind: str) -> bytes:
    """Level ``level``'s ``obj`` or ``spr`` stream, to the end of the image:
    the readers stop at its terminator."""
    row = pointer_offset(rom_offset(names[LEVEL_POINTERS]), level, kind)
    pointer = int.from_bytes(image[row : row + 3], "little")
    at = rom_offset(pointer)
    if at is None:
        raise ValueError(f"level ${level:02X}'s pointer ${pointer:06X} is not ROM")
    return image[at:]


#: The last entrance type ``DATA_04DB52`` has a player state for.
LAST_ENTRANCE_TYPE = 0x0A


def _exits(stream: bytes, properties: bytes) -> list[tuple[int, int, int, int]]:
    """``(destination, x, y, state)`` per screen exit of an object stream;
    none for a stream whose exits are junk, one of them entering a level by
    an entrance type the game has no player state for
    (``docs/yi/level-data-engine.md``)."""
    exits = []
    at = record_offsets(stream, properties)[1] + 1
    while stream[at] != 0xFF:
        exits.append(tuple(stream[at + 1 : at + 5]))
        at += 5
    if any(to in LEVELS and state > LAST_ENTRANCE_TYPE for to, _, _, state in exits):
        return []
    return exits  # type: ignore[return-value]


def sprite_cells(image: bytes, names: Mapping[str, int], level: int) -> list[Arrival]:
    """The cells of level ``level``'s sprites, in stream order."""
    stream = _stream(image, names, level, "spr")
    cells = []
    for at in range(0, len(stream), SPRITE_RECORD_LENGTH):
        raw = stream[at : at + SPRITE_RECORD_LENGTH]
        if raw[:2] == SPRITE_TERMINATOR:
            break
        _, x, y = decode_sprite_record(raw)
        cells.append(Arrival(x, y, 0))
    return cells


#: ``!Define_YI_NorSpr00D_GoalRing``.
GOAL_RING = 0x00D


def goal_ring(
    image: bytes, names: Mapping[str, int], slot: int
) -> tuple[int, Arrival] | None:
    """The level and cell of the first goal ring reached from map slot
    ``slot``: its level, then the levels its screen exits lead to, breadth
    first. ``None`` for a slot whose levels hold none (a castle, a fort)."""
    indexes = rom_offset(names[ENTRANCE_INDEXES])
    at = int.from_bytes(image[indexes + 2 * slot : indexes + 2 * slot + 2], "little")
    first = image[rom_offset(names[MAP_ENTRANCES]) + at]
    properties = _properties(image, names)
    seen, waiting = {first}, [first]
    while waiting:
        level = waiting.pop(0)
        stream = _stream(image, names, level, "spr")
        for record in range(0, len(stream), SPRITE_RECORD_LENGTH):
            raw = stream[record : record + SPRITE_RECORD_LENGTH]
            if raw[:2] == SPRITE_TERMINATOR:
                break
            sprite, x, y = decode_sprite_record(raw)
            if sprite == GOAL_RING:
                return level, Arrival(x, y, 0)
        for destination, *_ in _exits(_stream(image, names, level, "obj"), properties):
            if destination in LEVELS and destination not in seen:
                seen.add(destination)
                waiting.append(destination)
    return None


def spread(cells: list[Arrival], count: int) -> list[Arrival]:
    """``count`` of ``cells`` spread across the level from left to right."""
    ordered = sorted(cells, key=lambda cell: (cell.x, cell.y))
    if len(ordered) <= count:
        return ordered
    return [ordered[(2 * i + 1) * len(ordered) // (2 * count)] for i in range(count)]


# -- coverage maps --------------------------------------------------------------


def _counted(core, memory: str, size: int) -> bytes:
    """A memory map byte per address of ``memory`` since the counters were
    last zeroed."""
    from yi_tools.emu.coverage import counters

    return bytes(
        (c.read_count != 0) * READ
        | (c.exec_count != 0) * EXECUTED
        | (c.write_count != 0) * WRITTEN
        for c in counters(core, memory, size)
    )


def take(core) -> bytes:
    """The ROM coverage map of everything since the counters were last zeroed."""
    from yi_tools.emu.coverage import counters

    return bytes(
        (c.read_count != 0) | (c.exec_count != 0) << 1
        for c in counters(core, "rom", core.memory_size("rom"))
    )


def take_memory(core) -> bytes:
    """The memory coverage map since the counters were last zeroed: work RAM,
    then SuperFX RAM, read, executed and written."""
    out = bytearray()
    for name, _, size in MEMORIES:
        if core.memory_size(name) != size:
            raise RuntimeError(
                f"the core's {name} is {core.memory_size(name):#x} bytes, "
                f"not the {size:#x} a memory map holds"
            )
        out += _counted(core, name, size)
    return bytes(out)


def coverage_offset(address: int) -> int:
    """The memory map offset of a work-RAM (``$7E``-``$7F``) or SuperFX-RAM
    (``$70:0000``-``$7FFF``) bus address."""
    at = 0
    for _, base, size in MEMORIES:
        if base <= address < base + size:
            return at + address - base
        at += size
    raise ValueError(
        f"${address:06X} is in neither work RAM ($7E0000-$7FFFFF) nor "
        f"SuperFX RAM ($700000-$707FFF)"
    )


def coverage_address(offset: int) -> int:
    """The bus address of a memory map offset."""
    at = 0
    for _, base, size in MEMORIES:
        if offset < at + size:
            return base + offset - at
        at += size
    raise ValueError(f"{offset:#x} is past a memory map's {at:#x} bytes")


@dataclass(frozen=True)
class Recording:
    """What a sweep records per unit: its maps' file suffix, how one is taken
    from a core, and the file that keeps what each unit did."""

    suffix: str
    take: Callable[[object], bytes]
    record: str


ROM = Recording(".cov", take, "units.json")
MEMORY = Recording(".mem", take_memory, "units-memory.json")
RECORDINGS = {"rom": ROM, "memory": MEMORY}


def merge(maps: Iterable[bytes]) -> bytes:
    """The OR of coverage maps of one size."""
    total = 0
    size = None
    for one in maps:
        if size is None:
            size = len(one)
        elif len(one) != size:
            raise ValueError(f"coverage maps of {size} and {len(one)} bytes")
        total |= int.from_bytes(one, "little")
    if size is None:
        raise ValueError("no coverage maps to merge")
    return total.to_bytes(size, "little")


def save_map(path: Path, coverage: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(zlib.compress(coverage, 9))


def load_map(path: Path) -> bytes:
    return zlib.decompress(path.read_bytes())


def counts(coverage: bytes, start: int, end: int) -> tuple[int, int, int]:
    """Bytes of ``[start, end)`` read, executed, and either."""
    part = coverage[start:end]
    read = sum(1 for b in part if b & READ)
    executed = sum(1 for b in part if b & EXECUTED)
    return read, executed, sum(1 for b in part if b)


def memory_counts(coverage: bytes, start: int, end: int) -> tuple[int, int, int]:
    """Bytes of ``[start, end)`` read, executed, and written (none in a ROM map)."""
    part = coverage[start:end]
    return (
        sum(1 for b in part if b & READ),
        sum(1 for b in part if b & EXECUTED),
        sum(1 for b in part if b & WRITTEN),
    )


#: A coverage map byte to 0 where it is neither read nor executed.
_UNREAD = bytes(int(bool(b & (READ | EXECUTED))) for b in range(256))


def untouched_runs(coverage: bytes, start: int = 0, end: int | None = None):
    """``(start, end)`` of each run of bytes neither read nor executed;
    a memory map's writes do not count."""
    end = len(coverage) if end is None else end
    coverage = coverage[:end].translate(_UNREAD)
    at = start
    while at < end:
        first = coverage.find(b"\x00", at, end)
        if first < 0:
            return
        stop = first
        while stop < end and not coverage[stop]:
            stop += 1
        yield first, stop
        at = stop


# -- a worker's machine ---------------------------------------------------------


class Machine:
    """One worker's core, the ROM's facts, and the states its units start
    from: the intro's first frame, and 1-1 running. ``recording`` is what each
    unit's map records."""

    def __init__(self, rom: Path, recording: Recording = ROM) -> None:
        from yi_tools.emu import game
        from yi_tools.emu.core import MesenCore
        from yi_tools.rom_map import symbols_beside

        self.rom = rom
        self.recording = recording
        self.symbols: SymbolTable = symbols_beside(rom)
        self.image = rom.read_bytes()
        self.arrivals = level_arrivals(self.image, self.symbols.names)
        self.worlds = level_worlds(self.image, self.symbols.names)
        self.core = MesenCore()
        self.core.__enter__()
        self.core.load_rom(rom)
        game.boot(self.core)
        self.booted = self.core.snapshot()
        self.core.load_rom(rom)
        game.enter_level(self.core, 0)
        self.core.run_frames(30)
        self.in_level = self.core.snapshot()

    def close(self) -> None:
        self.core.__exit__(None, None, None)


@dataclass
class Played:
    """What one unit did: its coverage map, frames run and notes."""

    coverage: bytes
    frames: int
    notes: list[str]


class _Unit:
    """The run of one unit: restores and reads the counters out before each."""

    def __init__(self, machine: Machine) -> None:
        self.machine = machine
        self.core = machine.core
        self.maps: list[bytes] = []
        self.notes: list[str] = []
        self.frames = 0
        self._started = self.core.frame
        self._counting = False
        #: The game modes seen at the end of each step, in order.
        self.modes: dict[int, None] = {}

    def start(self, state: bytes | None) -> None:
        """Begin a stretch: from ``state``, or from power-on without one."""
        self.flush()
        if state is None:
            self.core.load_rom(self.machine.rom)
        else:
            self.core.restore(state)
        self.core.set_buttons()
        self.core.reset_access_counters()
        self._started = self.core.frame
        self._counting = True

    def flush(self) -> None:
        """Keep what the counters hold since the stretch began, if one has."""
        if self._counting:
            self.maps.append(self.machine.recording.take(self.core))
            self.frames += self.core.frame - self._started
            self._started = self.core.frame

    def run(self, frames: int) -> None:
        """``frames`` frames, noting the game mode every :data:`LOOK` of them."""
        from yi_tools.emu import game

        left = frames
        while left > 0:
            step = min(LOOK, left)
            self.core.run_frames(step)
            self.modes[game.game_mode(self.core)] = None
            left -= step

    def play(self, frames: int, pattern=LEVEL_INPUT) -> None:
        """``frames`` frames of ``pattern``'s input, repeated."""
        left = frames
        while left > 0:
            for buttons, length in pattern:
                step = min(length, left)
                self.core.set_buttons(*buttons)
                self.run(step)
                left -= step
                if not left:
                    break
        self.core.set_buttons()

    def press(self, buttons: str, wait: int = 20) -> None:
        self.core.set_buttons(*buttons.split("+"))
        self.run(3)
        self.core.set_buttons()
        self.run(wait)

    def finish(self) -> Played:
        self.flush()
        modes = " ".join(f"{mode:02X}" for mode in self.modes)
        return Played(merge(self.maps), self.frames, [*self.notes, f"modes {modes}"])


def play_unit(machine: Machine, name: str) -> Played:
    from yi_tools.emu import game

    unit = _Unit(machine)
    core = unit.core
    kind, _, value = name.partition(":")
    number = int(value.lstrip("$"), 16) if value.startswith("$") else None
    if kind == "attract":
        # The intro, the title, and the intro again: the attract loop.
        unit.start(None)
        unit.run(ATTRACT_FRAMES)
    elif kind == "file-select":
        unit.start(None)
        game.boot_to_title(core)
        unit.run(ATTRACT_TITLE_FRAMES)
        unit.press("start", 120)
        for step in ("right",) * 4:
            unit.press(step, 40)
        unit.press("a", 90)  # Copy: the copy menu
        unit.press("down", 40)
        unit.press("a", 90)  # its Erase: the erase menu
        unit.press("a", 90)  # its Menu: the file menu again
        for step in ("left",) * 4:
            unit.press(step, 40)
        unit.press("a", 60)  # a new game: its cutscene, then on
        unit.run(OPENING_FRAMES)
    elif kind == "maps":
        unit.start(None)
        game.enter_level(core, 0)
        unit.play(120)
        unit.press("start", 60)  # the pause screen
        unit.press("start", 60)
        for world in range(1, 7):
            game.enter_map(core, world, 6)
            unit.run(120)
            if world == 1:
                for step in ("right",) * 11 + ("a", "a", "a", "left", "a"):
                    unit.press(step, 40)
                unit.press("a", 60)
                for step in ("up", "right", "a"):  # the world tabs
                    unit.press(step, 60)
                unit.press("down", 60)
    elif kind == "bonus":
        # The map's bonus place, chosen with the pad: world N plays bonus
        # game N - 1 (!RAM_YI_Level_CurrentBonusGame twice that).
        unit.start(machine.booted)
        game.enter_map(core, int(value), 6)
        unit.run(60)
        for step in ("down", "right", "right", "right", "a"):
            unit.press(step, 24)
        unit.play(GAME_FRAMES, MENU_INPUT)
    elif kind == "battle":
        unit.start(machine.in_level)
        shipped = machine.arrivals.get(number, [])
        arrival = shipped[0] if shipped else Arrival(0x08, 0x08, 0x00)
        if not shipped:
            unit.notes.append("no shipped exit: returns to level $00")
        game.leave_for(core, number, arrival.x, arrival.y, arrival.state)
        unit.play(GAME_FRAMES, LEVEL_INPUT + MENU_INPUT)
    elif name in PROGRESS:
        _play_progress(unit, name)
    elif kind == "scene":
        unit.start(machine.in_level)
        game.set_game_mode(core, number)
        unit.run(SCENES[number])
    elif kind == "level":
        _play_level(unit, number)
    else:
        raise ValueError(f"no unit {name!r}")
    return unit.finish()


def _play_progress(unit: _Unit, name: str) -> None:
    """A :data:`PROGRESS` unit: from power-on, through the helpers of
    :mod:`yi_tools.emu.progress`, then :data:`PROGRESS_FRAMES` frames on."""
    from yi_tools.emu import game, progress

    machine, core = unit.machine, unit.core
    symbols = machine.symbols
    unit.start(None)
    if name.startswith("goal:"):
        game.enter_level(core, GOAL_SLOT)
        if name == "goal:score":
            progress.cleared(core, GOAL_SLOT, 0)
        level, ring = goal_ring(machine.image, symbols.names, GOAL_SLOT)
        progress.touch_goal(core, level, ring.x, ring.y)
        unit.modes.update(dict.fromkeys(progress.play_clear(core)))
        unit.run(PROGRESS_FRAMES)
    elif name == "saved-file":
        game.enter_level(core, SAVE_SLOT)
        level, ring = goal_ring(machine.image, symbols.names, SAVE_SLOT)
        progress.touch_goal(core, level, ring.x, ring.y)
        progress.play_clear(core)
        saved = progress.save_data(core)
        unit.start(None)
        progress.keep_save_data(core, saved)
        game.boot_to_title(core)
        unit.run(ATTRACT_TITLE_FRAMES)
        unit.press("start", 120)
        for step in ("right",) * 4:
            unit.press(step, 40)
        unit.press("a", 90)  # Copy: the copy menu, a file to copy
        for step in ("left",) * 4:
            unit.press(step, 40)
        unit.press("a", 90)  # file 1
        unit.press("right", 40)
        unit.press("a", 90)  # onto file 2
        unit.press("a", 120)  # copied
        for step in ("right",) * 4 + ("down",):
            unit.press(step, 40)
        unit.press("a", 90)  # Erase: the erase menu
        for step in ("left",) * 4:
            unit.press(step, 40)
        unit.press("a", 90)  # file 1
        unit.press("a", 90)  # its question
        unit.press("b", 90)
        unit.run(PROGRESS_FRAMES)
    elif name == "midring":
        game.enter_level(core, GOAL_SLOT)
        progress.to_midring_prompt(core, symbols, 1)
        progress.restart_from_midring(core)
        unit.play(PROGRESS_FRAMES)
    elif name == "carry-off":
        game.enter_level(core, GOAL_SLOT)
        progress.lose_baby_mario(core, symbols)
        unit.run(PROGRESS_FRAMES)
    else:
        game.enter_level(core, GOAL_SLOT)
        progress.meet_baby_bowser(core)
        progress.grow_baby_bowser(core)
        if name == "bowser:giant":
            unit.play(GAME_FRAMES)
        else:
            unit.modes.update(dict.fromkeys(progress.defeat_baby_bowser(core)))
            unit.modes.update(dict.fromkeys(progress.play_ending(core)))


def _play_level(unit: _Unit, level: int) -> None:
    """Every arrival of the level in turn, each from the last while the level
    runs, each followed by play."""
    from yi_tools.emu import game

    machine, core = unit.machine, unit.core
    own = machine.arrivals.get(level, [])[:ENTRANCES_PER_LEVEL]
    cells = [
        cell
        for cell in spread(
            sprite_cells(machine.image, machine.symbols.names, level),
            SPRITE_CELLS_PER_LEVEL,
        )
        if all(abs(cell.x - a.x) > 16 for a in own)
    ]
    if not own and not cells:
        unit.notes.append("no shipped arrival and no sprite: entered at a fixed cell")
        cells = [FALLBACK]
    elif not own:
        unit.notes.append("no shipped arrival: entered at sprite cells")
    world = machine.worlds.get(level, 1)
    unit.start(machine.in_level)
    for arrival in own + cells:
        if game.game_mode(core) != game.MODE_RUN_LEVEL:
            unit.start(machine.in_level)
        game.set_world(core, world)
        try:
            game.enter_through_exit(core, level, arrival.x, arrival.y, arrival.state)
        except TimeoutError:
            unit.notes.append(
                f"({arrival.x},{arrival.y}) state {arrival.state}: no control, "
                f"game mode ${game.game_mode(core):02X}"
            )
            continue
        unit.play(PLAY_FRAMES)


# -- the driver -----------------------------------------------------------------

_machine: Machine | None = None


def _worker_start(rom: str, recording: str) -> None:
    global _machine
    _machine = Machine(Path(rom), RECORDINGS[recording])


def _worker_play(name: str, out: str) -> tuple[str, int, list[str]]:
    if _machine is None:
        raise RuntimeError("the worker has no machine")
    played = play_unit(_machine, name)
    save_map(unit_path(Path(out), name, _machine.recording), played.coverage)
    return name, played.frames, played.notes


def unit_path(out: Path, name: str, recording: Recording) -> Path:
    stem = name.replace(":", "_").replace("$", "")
    return out / "units" / (stem + recording.suffix)


def elapsed(seconds: float) -> str:
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes}:{seconds:02d}"


def sweep(
    rom: Path,
    out: Path,
    names: list[str],
    workers: int,
    recording: Recording = ROM,
) -> dict[str, dict]:
    """Play ``names`` over ``workers`` processes, each unit's map written to
    :func:`unit_path`; returns what each did, also kept in ``out`` under the
    recording's record file. A worker that fails ends the sweep with its error."""
    record_path = out / recording.record
    record = json.loads(record_path.read_text()) if record_path.is_file() else {}
    out.mkdir(parents=True, exist_ok=True)
    if not names:
        return record
    key = next(k for k, v in RECORDINGS.items() if v is recording)
    started = time.monotonic()
    context = get_context("spawn")
    with ProcessPoolExecutor(
        max_workers=min(workers, len(names)),
        mp_context=context,
        initializer=_worker_start,
        initargs=(str(rom), key),
    ) as pool:
        futures = [pool.submit(_worker_play, name, str(out)) for name in names]
        for done, future in enumerate(as_completed(futures), 1):
            name, frames, notes = future.result()
            record[name] = {"frames": frames, "notes": notes}
            record_path.write_text(json.dumps(record, indent=1, sort_keys=True))
            print(
                f"[{done}/{len(names)} {elapsed(time.monotonic() - started)}] "
                f"{name}: {frames} frames" + "".join(f"; {note}" for note in notes),
                flush=True,
            )
    return record


def merged(out: Path, names: Iterable[str], recording: Recording = ROM) -> bytes:
    """The merged map of every unit of ``names`` played into ``out``."""
    paths = [unit_path(out, name, recording) for name in names]
    missing = [path.name for path in paths if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"units not played into {out}: {', '.join(missing)}")
    return merge(load_map(path) for path in paths)


# -- reading the result ---------------------------------------------------------


class Labels:
    """Image offsets named by the nearest label at or below them in their
    bank."""

    def __init__(self, symbols: SymbolTable) -> None:
        located: dict[int, tuple[int, str]] = {}
        for address, every in symbols.by_addr.items():
            names = [n for n in every if names_a_place(n)]
            offset = rom_offset(address)
            if names and offset is not None and offset not in located:
                located[offset] = (address, preferred(names))
        self.offsets = sorted(located)
        self.names = located

    def name(self, offset: int) -> str:
        index = bisect_right(self.offsets, offset)
        if not index:
            return f"${offset:06X}"
        base = self.offsets[index - 1]
        address, name = self.names[base]
        if not in_bank_of(address, offset):
            return f"${offset:06X}"
        return name + (format_offset(offset - base) if offset > base else "")


def free_offsets(rom: Path) -> list[tuple[int, int]]:
    """The image ranges of the build's labelled free-byte runs, both passes'."""
    main, superfx = (load_symbol_file(path) for path in symbol_files(rom))
    return [(span.start, span.end) for span in free_spans(main, superfx)]


def unread_leads(
    coverage: bytes, free: list[tuple[int, int]], minimum: int
) -> list[tuple[int, int]]:
    """Runs of at least ``minimum`` bytes neither read nor executed, with the
    labelled free runs cut out of them."""
    leads = []
    for start, end in untouched_runs(coverage):
        pieces = [(start, end)]
        for free_start, free_end in free:
            pieces = [
                part
                for a, b in pieces
                for part in ((a, min(b, free_start)), (max(a, free_end), b))
                if part[1] > part[0]
            ]
        leads += [(a, b) for a, b in pieces if b - a >= minimum]
    return leads


def default_workers() -> int:
    return max(1, min(8, (os.cpu_count() or 2) // 2))
