"""The sound engine run in the emulator: audio RAM written as an upload
would leave it, a song or sound started as the game starts one, and the DSP
register writes the engine makes, read back from an SPC700 trace.

**Starting.** A song starts through ``!RAM_YI_Global_PlayMusicLo``, which the
NMI sends to APU port 0 (``CODE_play_music_track``); :data:`STOP` there stops
the song playing. A sound starts through
``!RAM_YI_Global_PlaySoundHighPriorityLo``, which goes to port 3. Audio RAM
is written while the music is stopped, so the engine reads nothing half
written.

**The DSP writes** are the stores to the DSP address and data ports
(``$F2``, ``$F3``) in the engine's code (:func:`store_sites`), traced with the
registers each store reads: a trace row's registers are the values at the
instruction's fetch, which a store does not change. Each write carries the
pass of the engine's main loop (``CODE_spc_main_loop_top``) it fell in; the
loop flushes the DSP shadows once a pass and waits for timer 0.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

import re
import tempfile
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from yi_tools import audio
from yi_tools.emu import ram, trace
from yi_tools.emu.core import MesenCore
from yi_tools.emu.structs import CpuType

PLAY_MUSIC = ram.wram("RAM_YI_Global_PlayMusicLo")
PLAY_SOUND = ram.wram("RAM_YI_Global_PlaySoundHighPriorityLo")
#: Port 0's command that stops the song (``CODE_music_stop_and_unmute``).
STOP = 0xF0
#: The engine's main loop waits here for timer 0 and pushes the count it
#: read, ``PUSH Y`` five bytes on: the timer ticks since the last pass, one
#: unless the pass ran long.
TIMER_WAIT = "CODE_spc_wait_timer0_tick"
TIMER_READ_OFFSET = 5
#: DSP registers by name, for reading writes back.
KON = 0x4C
KOF = 0x5C
FLG = 0x6C
EON = 0x4D
EDL = 0x7D
ESA = 0x6D
#: Voice ``v``'s register ``n`` is ``v * $10 + n``.
VOL_L, VOL_R, ADSR1, ADSR2, GAIN = 0x00, 0x01, 0x05, 0x06, 0x07
#: The FIR coefficients, C0-C7.
FIR = tuple(0x0F + 0x10 * n for n in range(8))
#: The chunk kinds whose bytes are the engine's code.
CODE_KINDS = ("engine code", "SFX data and code")

#: Store opcodes whose operand ends in the port: ``MOV !abs,A/X/Y``.
_ABSOLUTE = {0xC5, 0xC9, 0xCC}
#: ``MOV dp,A/X/Y``.
_DIRECT = {0xC4, 0xD8, 0xCB}
#: ``MOV dp,#imm`` and ``MOV dp,dp``: the port is the second operand byte.
_TWO_OPERANDS = {0x8F, 0xFA}
_PORTS = (0xF2, 0xF3)
_STORE = re.compile(r"^MOV !?\$(?:00)?F([23]),\s*(A|X|Y|#\$([0-9A-Fa-f]{2}))$")


class SoundRunError(RuntimeError):
    """A run the engine did not make as it should."""


@dataclass(frozen=True)
class DspWrite:
    #: Timer 0's ticks, the engine's clock, from the recording's start.
    tick: int
    register: int
    value: int


@dataclass(frozen=True)
class Recording:
    writes: tuple[DspWrite, ...]
    #: The SPC700's program counter at the end of each frame.
    pcs: tuple[int, ...]

    def values(self, register: int) -> list[int]:
        """Each value ``register`` was written, a repeat of the last left out."""
        out: list[int] = []
        for write in self.writes:
            if write.register == register and (not out or out[-1] != write.value):
                out.append(write.value)
        return out

    def key_ons(self) -> Counter:
        """How often each voice was keyed on."""
        found: Counter = Counter()
        for write in self.writes:
            if write.register == KON:
                for voice in range(8):
                    if write.value >> voice & 1:
                        found[voice] += 1
        return found

    def of(self, register: int) -> list[DspWrite]:
        return [w for w in self.writes if w.register == register]


def code_ranges(tables: audio.Tables) -> list[tuple[int, int]]:
    """The ARAM runs of the engine's code."""
    engine = tables.engine
    return [
        (chunk.dest, chunk.end)
        for chunk in engine.chunks
        if tables.kind(engine, chunk) in CODE_KINDS
    ]


def store_sites(memory: bytes, ranges: Iterable[tuple[int, int]]) -> list[int]:
    """The address of each store-shaped instruction to ``$F2`` or ``$F3`` in
    ``memory``'s ``ranges``. Data bytes may look like one; the trace keeps
    only the rows that disassemble as a store to a port."""
    sites = []
    for start, end in ranges:
        for at in range(start, end - 1):
            op = memory[at]
            if op in _ABSOLUTE and memory[at + 1] in _PORTS and memory[at + 2] == 0:
                sites.append(at)
            elif op in _DIRECT and memory[at + 1] in _PORTS:
                sites.append(at)
            elif op in _TWO_OPERANDS and memory[at + 2] in _PORTS:
                sites.append(at)
    return sites


def stop_music(core: MesenCore, frames: int = 4) -> None:
    core.write("wram", PLAY_MUSIC, bytes((STOP,)))
    core.run_frames(frames)


#: The game's queue of sounds for the NMI to send, its length first.
SOUND_QUEUE = ram.wram("RAM_YI_Global_SoundQueueSizeLo")


def hush(core: MesenCore) -> None:
    """Drop the songs and sounds the game asked for this frame, at a frame
    boundary, before the NMI sends them: a scene that asks for some every
    frame (a boss fight) leaves the engine to what a test sends it."""
    for address in (PLAY_MUSIC, PLAY_SOUND, SOUND_QUEUE):
        core.write("wram", address, bytes(2))


def start_song(core: MesenCore, song: int) -> None:
    """Song ``song`` started as the game starts one; nothing is run."""
    core.write("wram", PLAY_MUSIC, bytes((song,)))


def start_sound(core: MesenCore, sound: int) -> None:
    core.write("wram", PLAY_SOUND, bytes((sound,)))


#: Where the engine takes a song and a sound it was sent.
SONG_TAKEN = "CODE_music_load_song"
SOUND_TAKEN = "CODE_sfx_dispatch_with_priority"
#: The engine's two clocks: each timer tick adds to them, and a carry out of
#: one is a pass over the sound effects (``!ARAM_SPC_SubTickAccum``) or over
#: the song (``!ARAM_SPC_TempoAccum``). No song start resets them.
CLOCKS = (0x43, 0x51)


def take_in_step(core: MesenCore, engine_labels: Mapping[str, int], label: str) -> None:
    """Run until the engine takes what it was sent (:data:`SONG_TAKEN` or
    :data:`SOUND_TAKEN`) and zero its clocks there. The clocks carry the run
    before, so two builds would otherwise step the same song on other timer
    ticks."""
    core.run_to(engine_labels[label] & 0xFFFF, CpuType.SPC)
    for clock in CLOCKS:
        core.write("aram", clock, b"\x00")


def write_aram(core: MesenCore, writes: Iterable[tuple[int, bytes]]) -> None:
    """Each ``(address, data)`` into audio RAM."""
    for address, data in writes:
        core.write("aram", address, data)


def resident_writes(
    tables: audio.Tables, route: Sequence[int]
) -> list[tuple[int, bytes]]:
    """What ``route``'s uploads leave in audio RAM besides the engine's own
    bytes, as runs: what a level's ARAM is written with to stand for that
    route over a running engine."""
    aram, _ = audio.residency(tables, route)
    engine = tables.engine.block
    return [
        (start, bytes(aram.memory[start:end]))
        for start, end, writer in aram.runs()
        if writer is not None and writer != engine
    ]


def record(
    core: MesenCore,
    frames: int,
    engine_labels: Mapping[str, int],
    sites: Sequence[int],
    before_first_frame=None,
    before_each_frame=None,
) -> Recording:
    """The DSP writes of the next ``frames`` frames; ``before_first_frame``
    runs once the trace is on, to start a song in it, and
    ``before_each_frame`` at each frame boundary after, before the NMI sends
    the game's requests (:func:`hush`)."""
    timer = (engine_labels[TIMER_WAIT] + TIMER_READ_OFFSET) & 0xFFFF
    condition = " || ".join(f"pc == {at}" for at in (timer, *sites))
    pcs = []
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "spc.log"
        with core.tracing(path, (CpuType.SPC,), condition):
            if before_first_frame is not None:
                before_first_frame()
            for _ in range(frames):
                if before_each_frame is not None:
                    before_each_frame()
                core.run_frames(1)
                pcs.append(core.instruction_address(CpuType.SPC))
        lines = path.read_text().splitlines()
    return Recording(tuple(_writes(lines, timer, set(sites))), tuple(pcs))


def _writes(lines: Iterable[str], timer: int, sites: set[int]) -> Iterable[DspWrite]:
    tick, register = 0, None
    for row in trace.rows(lines):
        if row.pc == timer:
            tick += row.registers["Y"]
            continue
        if row.pc not in sites:
            continue
        store = _STORE.match(row.instruction)
        if store is None:
            continue
        port, source, immediate = store.groups()
        if immediate is not None:
            value = int(immediate, 16)
        else:
            value = row.registers[source]
        if port == "2":
            register = value & 0x7F
        elif register is not None:
            yield DspWrite(tick, register, value)


#: The world-map slot of 1-1, whose header names music setting ``$00``.
LEVEL_SLOT = 0
LEVEL_SETTING = 0x00


def play_laid_out(
    core: MesenCore,
    rom: Path,
    tables: audio.Tables,
    engine_labels: Mapping[str, int],
    writes: Iterable[tuple[int, bytes]],
    song: int,
    frames: int,
    wave: Path | None = None,
) -> Recording:
    """A custom-audio build at ``rom`` taken into 1-1, its music stopped,
    ``writes`` (a layout for setting :data:`LEVEL_SETTING`) put in audio RAM,
    and song ``song`` played for ``frames`` frames: its DSP writes, and its
    sound in ``wave`` when one is named. Raises when the SPC700 leaves the
    engine's code."""
    from yi_tools.emu import game

    core.load_rom(rom)
    game.enter_level(core, LEVEL_SLOT)
    stop_music(core)
    write_aram(core, writes)
    ranges = code_ranges(tables)
    sites = store_sites(core.read("aram", 0, audio.ARAM_SIZE), ranges)

    def start() -> None:
        start_song(core, song)

    if wave is None:
        played = record(core, frames, engine_labels, sites, start)
    else:
        with core.recording_wave(wave):
            played = record(core, frames, engine_labels, sites, start)
    check_pcs(played, ranges)
    return played


def check_pcs(recording: Recording, ranges: Sequence[tuple[int, int]]) -> None:
    """Raise when a frame ended with the SPC700 outside the engine's code."""
    for frame, pc in enumerate(recording.pcs):
        if not any(start <= pc < end for start, end in ranges):
            raise SoundRunError(
                f"frame {frame}: the SPC700 is at ${pc:04X}, outside the engine's code"
            )
