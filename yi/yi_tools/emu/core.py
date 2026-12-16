"""A ctypes binding to MesenCore, the emulator without its front end, headless.

One :class:`MesenCore` per process, ever: the library keeps its emulator in a
file-scope singleton (``_emu`` in ``InteropDLL/EmuApiWrapper.cpp``) that
``Release`` destroys, so a second core in one interpreter would share the
first or initialise a destroyed one. Several investigations run at once as several
processes, each with its own core and its own scratch folder.

The structures it passes the library, and the enums and constants of its
headers, are :mod:`yi_tools.emu.structs`.

The machine advances three ways, and they are not interchangeable:

- :meth:`MesenCore.run_frames` -- whole frames, stopping at the same point of
  the frame every time (the start of vertical blank), which is what makes
  reading per-frame state repeatable.
- :meth:`MesenCore.step` -- a count of instructions of one CPU.
- :meth:`MesenCore.call` -- one cartridge routine, entered with chosen
  registers, run to its return, with no frame boundary involved.

A core built with ``video`` or ``audio`` can also be played: it runs free
(:meth:`MesenCore.run_free`) at console speed, hands each picture its software
renderer draws to :meth:`MesenCore.capture_video`, and plays its sound once
:meth:`MesenCore.set_sound` lets it. A core built without either is headless
and silent: it opens no sound device, and nothing here changes for it.
"""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

from yi_tools.emu.frame import Frame, frame_from_savestate
from yi_tools.emu.structs import (
    BREAK_ON_EXECUTE,
    BREAK_ON_WRITE,
    BREAK_SOURCES,
    BUTTONS,
    CONTROLLER_SNES,
    DEBUGGER_FLAG_SNES,
    DEFAULT_FORMATS,
    EXPECTED_SIZES,
    FLAG_CONSOLE_MODE,
    FLAG_MAXIMUM_SPEED,
    NOTIFICATION_CALLBACK,
    NOTIFY_CODE_BREAK,
    NOTIFY_PPU_FRAME_DONE,
    NOTIFY_REFRESH_SOFTWARE_RENDERER,
    AddressCounters,
    AudioConfig,
    BreakEvent,
    Breakpoint,
    ControllerState,
    CpuState,
    CpuType,
    DebugConfig,
    GsuState,
    InstructionProgress,
    MemoryType,
    PpuState,
    PreferencesConfig,
    RendererFrame,
    SnesConfig,
    StackFrameInfo,
    StepType,
    TraceLoggerOptions,
    TraceRow,
    WriteLogEntry,
    memory_type,
)
from yi_tools.paths import REPOSITORY

#: Set to a library path to use that core instead of the development one.
LIBRARY_ENV_VAR = "YI_MESEN_CORE"

#: The committed cores, at the repository root, per platform; the frozen
#: editor carries its platform's at the same path in its bundle.
DEV_DIR_NAME = "mesen-cores"

#: Library filename per ``sys.platform`` family.
LIBRARY_NAMES = {
    "linux": "MesenCore.so",
    "darwin": "MesenCore.dylib",
    "win32": "MesenCore.dll",
}


class EmulatorUnavailable(RuntimeError):
    """No usable core, or a core that does not do what it was asked."""


#: A bound on what is believed to be a picture, not a format: reading the
#: wrong notification's parameter as a picture is a fault, so a picture of
#: implausible size is dropped and :meth:`MesenCore.capture_video` fails
#: when none arrives.
MAX_FRAME_DIMENSION = 4096
#: What a played core passes for its window where nothing reads one:
#: ``InitializeEmu`` builds no renderer and no sound when the handle is NULL.
PLACEHOLDER_WINDOW = 1
#: ``CreateWindowEx``'s parent for a message-only window.
HWND_MESSAGE = -3

#: The scanline vertical blank starts on, where the PPU counts a frame
#: (``SnesPpu::ProcessEndOfScanline``, ``_nmiScanline``) without overscan.
VBLANK_SCANLINE = 225
#: The last scanline of an NTSC frame.
LAST_SCANLINE = 261


class CallStopped(Exception):
    """A :meth:`MesenCore.call` or :meth:`MesenCore.call_cpu_only` reached one
    of its ``stops``."""

    def __init__(self, routine: int, address: int, state: CpuState) -> None:
        super().__init__(f"${routine:06X} reached ${address:06X}")
        self.address = address
        #: The registers at the stop, before its instruction runs.
        self.state = state
        #: From :meth:`MesenCore.call_cpu_only`: the run to the stop.
        self.run: CpuOnlyCall | None = None


class CoreBroke(Exception):
    """The 65816 reached a ``BRK``, ``COP``, ``WDM`` or ``STP`` with
    :meth:`MesenCore.watch_for_breaks` on, or a standing breakpoint
    (:meth:`MesenCore.stand`) was hit: the machine is stopped there, and
    whatever was running it stops here rather than at the end of its
    timeout."""

    def __init__(
        self, state: CpuState, instruction: str, report: object = None
    ) -> None:
        super().__init__(f"{instruction} with the 65816 at ${state.address:06X}")
        #: The 65816's registers at the stop: before the instruction for a
        #: break. A :meth:`call` puts the machine's own back before this
        #: reaches its caller, unless the stop is inside an instruction.
        self.state = state
        #: The instruction, or the standing breakpoints' cause.
        self.instruction = instruction
        #: What :attr:`MesenCore.on_break` made of the stopped machine.
        self.report = report


class CpuOnlyCall(NamedTuple):
    """What :meth:`MesenCore.call_cpu_only` returns."""

    #: The CPU state the routine returned with, or stopped with.
    state: CpuState
    #: The master clock at each pass through the ``mark`` address.
    marks: list[int]
    #: ``(bus address, master clock)`` per write into the ``log`` range, in
    #: order.
    writes: list[tuple[int, int]]


class Write(NamedTuple):
    """One write :meth:`MesenCore.run_to_write` stopped on."""

    #: The 24-bit address of the instruction that wrote.
    pc: int
    #: The watched range once that instruction has finished.
    data: bytes

    @property
    def value(self) -> int:
        """``data`` as one little-endian number."""
        return int.from_bytes(self.data, "little")


#: Each CPU's own bus, as a breakpoint names it.
_BUS = {
    CpuType.SNES: MemoryType.SNES_MEMORY,
    CpuType.SPC: MemoryType.SPC_MEMORY,
    CpuType.GSU: MemoryType.GSU_MEMORY,
}


def _execute_breakpoint(address: int, cpu: CpuType) -> Breakpoint:
    """An execute breakpoint at ``address`` on ``cpu``'s own bus."""
    return Breakpoint(
        cpu_type=int(cpu),
        memory_type=int(_BUS[cpu]),
        type=BREAK_ON_EXECUTE,
        start=address,
        end=address,
        enabled=True,
        ignore_dummy_operations=True,
    )


# -- calling a routine -------------------------------------------------------

#: Where :meth:`MesenCore.call` writes its stub: ``$7E:00E0``, in the 52 bytes
#: at ``$00CC-$00FF`` the game clears on each loading screen and uses for
#: nothing else (``yi/src/YI/Memory/WRAM_DirectPage.asm``).
CALL_STUB = 0x7E00E0
#: Where the stub returns to: the ``STP`` after its ``JSL``.
CALL_RETURN = CALL_STUB + 4
#: ``JSR offset : RTL``, for a routine that returns with ``RTS``. Low work RAM
#: is mirrored at ``$0000-$1FFF`` of banks ``$00-$3F`` and ``$80-$BF``, so the
#: stub reaches this through the routine's own bank and the ``JSR`` stays in it.
CALL_TRAMPOLINE = CALL_STUB + 8
#: Where :meth:`MesenCore.silence_interrupts` writes its own routine.
INTERRUPT_STUB = 0x7E00F0
#: ``$4200``: NMI enable, IRQ enables and automatic joypad reading.
INTERRUPT_ENABLE = 0x4200
#: Cycles a frame of the 65816 takes, near enough: the unit of a call budget.
FRAME_CYCLES = 47_000
#: How long a called routine may run, in console cycles, before it is hung.
CALL_BUDGET = 60 * FRAME_CYCLES
#: ``RunCpuOnly``'s mark address that never matches.
NO_MARK = 0xFFFFFFFF
#: ``RunCpuOnly``'s refusals: no SNES game is loaded; the debugger is not
#: stopped.
_CPU_ONLY_REFUSALS = {
    -2: "no SNES game is loaded",
    -3: "the machine is not stopped in the debugger",
}
#: Between polls.
POLL = 0.0001
#: How long a resume or a step may take to become execution before it is
#: asked for again: a request issued while a pause is in flight can be lost.
RESUME_CONFIRM = 0.025
#: The opcodes :meth:`MesenCore.watch_for_breaks` stops before, and the
#: ``DebugConfig`` switch of each.
BREAK_OPCODES = {0x00: "BRK", 0x02: "COP", 0x42: "WDM", 0xDB: "STP"}
BREAK_SETTINGS = tuple(
    f"snes_break_on_{name.lower()}" for name in BREAK_OPCODES.values()
)
#: How long a stop before one waits for the ``CodeBreak`` that says the
#: break stopped it: the notification follows the stop on the thread that
#: stopped, so it is in flight when the stop is first seen.
BREAK_NOTICE = 0.05
#: The most frames :meth:`MesenCore.call_stack` reads: Mesen keeps 511.
CALL_STACK_LIMIT = 512
#: How a kept trace (:meth:`MesenCore.keep_trace`) words an instruction.
TRACE_FORMAT = "[Disassembly][EffectiveAddress]"
#: ``BreakSource::Breakpoint``.
SOURCE_BREAKPOINT = 0
#: The first id a standing breakpoint gets (:meth:`MesenCore.stand`): above
#: the run-to breakpoints', which are 0.
STANDING_IDS = 0x10000
#: Work RAM the core's own stubs run in, from :data:`CALL_STUB` to the end
#: of the free bytes it is in, as first and last offset: a standing
#: breakpoint on execution in work RAM leaves it out.
STUB_RAM = (CALL_STUB & 0xFFFF, 0x00FF)


class _Stop(NamedTuple):
    """A ``CodeBreak`` as it arrived: why the machine stopped and the clock
    it stopped at, read on the thread that stopped it."""

    source: int
    breakpoint_id: int
    #: :attr:`MesenCore.ppu_clock` and the 65816's cycle count.
    clock: tuple[tuple[int, int, int], int]
    #: The access the breakpoint matched, on its CPU's bus.
    address: int


#: :attr:`MesenCore._stop` between a run's start and its stop's ``CodeBreak``.
_PENDING = _Stop(-2, 0, ((0, 0, 0), 0), 0)


def call_stub(address: int, returns: str = "rtl") -> bytes:
    """The bytes :meth:`MesenCore.call` writes at :data:`CALL_STUB`.

    ``rtl``: ``JSL address : STP``. ``rts``: the same ``JSL``, to
    :data:`CALL_TRAMPOLINE` in the routine's bank, then the trampoline,
    ``JSR address : RTL``. The ``STP`` is never reached by a call that returns;
    it stops the CPU if the machine is ever resumed from there.
    """
    if returns == "rtl":
        target = address
    elif returns == "rts":
        if not rts_reachable(address):
            raise ValueError(
                f"${address:06X} is in a bank without the low work-RAM mirror; "
                "an RTS from it cannot reach the stub"
            )
        target = (address & 0xFF0000) | (CALL_TRAMPOLINE & 0xFFFF)
    else:
        raise ValueError(f"returns must be 'rtl' or 'rts', not {returns!r}")
    stub = b"\x22" + target.to_bytes(3, "little") + b"\xdb"
    if returns == "rtl":
        return stub
    padding = bytes(CALL_TRAMPOLINE - CALL_STUB - len(stub))
    return stub + padding + b"\x20" + (address & 0xFFFF).to_bytes(2, "little") + b"\x6b"


def _hung(address: int, budget: int) -> str:
    """What a call that did not return within its budget raises."""
    return f"${address:06X} did not return within {budget} cycles"


def interrupt_stub(value: int) -> bytes:
    """``LDA #value : STA $4200 : RTL``, entered with an 8-bit accumulator."""
    return bytes(
        (0xA9, value & 0xFF, 0x8D, INTERRUPT_ENABLE & 0xFF, INTERRUPT_ENABLE >> 8, 0x6B)
    )


def rts_reachable(address: int) -> bool:
    """Whether a routine at ``address`` can ``RTS`` onto the stub: its bank
    must mirror low work RAM at ``$0000-$1FFF``."""
    bank = (address >> 16) & 0xFF
    return bank <= 0x3F or 0x80 <= bank <= 0xBF


# -- finding the library -------------------------------------------------------


#: The ``<os>`` of :func:`platform_dir` per ``sys.platform`` family.
_SYSTEMS = {"linux": "linux", "darwin": "macos", "win32": "windows"}


def _family() -> str:
    """This machine's key in :data:`LIBRARY_NAMES`, refused by name when it
    has none."""
    family = "linux" if sys.platform.startswith("linux") else sys.platform
    if family not in LIBRARY_NAMES:
        raise EmulatorUnavailable(f"no Mesen core is built for {sys.platform}")
    return family


def library_name() -> str:
    """The core's file name on this machine, e.g. ``MesenCore.so``."""
    return LIBRARY_NAMES[_family()]


def platform_dir() -> str:
    """``<os>-<arch>`` for this machine, e.g. ``linux-x64``."""
    machine = platform.machine().lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "x64"
    return f"{_SYSTEMS[_family()]}-{arch}"


def library_path() -> Path:
    """``$YI_MESEN_CORE``, else ``mesen-cores/<os>-<arch>/`` at the repository
    root; failing by name, with how to build one, when neither has a core."""
    override = os.environ.get(LIBRARY_ENV_VAR)
    if override:
        path = Path(override)
        if not path.is_file():
            raise EmulatorUnavailable(
                f"{LIBRARY_ENV_VAR} names {path}, which does not exist"
            )
        return path
    path = REPOSITORY / DEV_DIR_NAME / platform_dir() / library_name()
    if not path.is_file():
        raise EmulatorUnavailable(
            f"no Mesen core at {path}. Build one from a MesenCE checkout at the "
            "commit packaging/mesen-pin.json names: `uv run python "
            "packaging/build_mesen_core.py --source <checkout>` (or set "
            f"$MESEN_SOURCE), or set {LIBRARY_ENV_VAR} to a built library."
        )
    return path


def _own_window() -> int | None:
    """A message-only window of this process's own, on Windows; else ``None``.

    DirectSound takes the window handle a core is given and is silent, without
    an error, on one that does not exist; SDL, elsewhere, never reads it.
    Message-only (no broadcast reaches it, and nothing here pumps messages)
    and of the predefined ``STATIC`` class (no window procedure to keep
    alive). ``None`` when none could be made: quiet sound over no run."""
    if sys.platform != "win32":
        return None
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.CreateWindowExW.restype = ctypes.c_void_p
    user32.CreateWindowExW.argtypes = [
        ctypes.c_uint32,
        ctypes.c_wchar_p,
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        *(ctypes.c_int,) * 4,
        *(ctypes.c_void_p,) * 4,
    ]
    window = user32.CreateWindowExW(
        0, "STATIC", "yi_tools sound", 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None
    )
    return window or None


def _close_window(window: int) -> None:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.DestroyWindow.argtypes = [ctypes.c_void_p]
    user32.DestroyWindow(window)


def verify_memory_sizes(size_of: Callable[[MemoryType], int]) -> None:
    """Refuse a core whose ``MemoryType`` numbering is not this module's."""
    wrong = [
        f"{memory.name} is {size_of(memory)} bytes, expected {expected}"
        for memory, expected in EXPECTED_SIZES.items()
        if size_of(memory) != expected
    ]
    if wrong:
        raise EmulatorUnavailable(
            "this core numbers MemoryType differently than yi_tools.emu:\n  "
            + "\n  ".join(wrong)
        )


# -- the core --------------------------------------------------------------------


#: The layers :meth:`MesenCore.hide_layers` takes, and the setting of each.
_HIDEABLE = {
    "bg1": "hide_bg_layer1",
    "bg2": "hide_bg_layer2",
    "bg3": "hide_bg_layer3",
    "bg4": "hide_bg_layer4",
    "sprites": "hide_sprites",
}


class MesenCore:
    """One loaded, headless emulator core. Use as a context manager, or call
    :meth:`release`: the core's threads end there."""

    #: Set once a core has been made in this process. The library's emulator
    #: is created when the library loads and destroyed by ``Release``, so a
    #: second core in one process would initialise a destroyed emulator.
    _made = False

    def __init__(
        self, library: Path | None = None, *, video: bool = False, audio: bool = False
    ) -> None:
        """``video`` builds the software renderer, ``audio`` the sound
        manager, which opens the sound device and is fed nothing until
        :meth:`set_sound`; with neither the core is headless and opens no
        sound device. Either way the core has no key manager: buttons are
        :meth:`set_buttons`."""
        if MesenCore._made:
            raise EmulatorUnavailable(
                "a process gets one MesenCore: load another ROM into the same "
                "core, or run the other investigation as its own process"
            )
        path = Path(library) if library else library_path()
        try:
            # CDLL everywhere: __stdcall does not exist on x86-64.
            self._lib = ctypes.CDLL(str(path))
        except OSError as exc:
            raise EmulatorUnavailable(f"could not load {path}: {exc}") from exc
        self._bind()
        MesenCore._made = True
        #: The core's home folder, and where savestates and captures made
        #: through memory are staged: one per core, so processes share nothing.
        self.home = Path(tempfile.mkdtemp(prefix="yi-mesen-"))
        self._lib.InitDll()
        # NULL window handles build no renderer and no sound manager, so a
        # played core passes a window: its own on Windows, for DirectSound.
        self._video, self._audio = video, audio
        self._window = _own_window() if video or audio else None
        handle = (
            ctypes.c_void_p(self._window or PLACEHOLDER_WINDOW)
            if video or audio
            else None
        )
        self._lib.InitializeEmu(
            str(self.home).encode(), handle, handle, True, not audio, not video, True
        )
        if audio:
            # The core keeps the pointer and reads through it every frame.
            self._audio_device = ctypes.create_string_buffer(b"")
            self.set_sound(False)
        self._lib.SetPreferences(PreferencesConfig.quiet())
        #: What a picture and a frame's end are handed to
        #: (:meth:`capture_video`), from Mesen's threads.
        self._on_frame: Callable[[int, int, bytes], None] | None = None
        self._on_frame_done: Callable[[], None] | None = None
        self._first_frame = threading.Event()
        # Held until Release has joined every thread that could call it.
        self._trampoline = NOTIFICATION_CALLBACK(self._notified) if video else None
        self._listener = (
            self._lib.RegisterNotificationCallback(self._trampoline) if video else None
        )
        self._write_log_capacity = 0
        #: Whether the 65816 is stopped inside an instruction: true after a
        #: frame or scanline stop, or a stop on the GSU's clock.
        self._mid_instruction = False
        #: Whether :meth:`watch_for_breaks` is on, and the ``CodeBreak`` of
        #: the stop the machine stands at: :data:`_PENDING` from a run's start
        #: until it arrives, ``None`` once the machine is set by hand. Set on
        #: the thread that stopped, read on this one.
        self._watching_breaks = False
        self._stop: _Stop | None = None
        #: The standing breakpoints by cause, and each one's cause and
        #: breakpoint by id (:meth:`stand`).
        self._standing: dict[str, list[Breakpoint]] = {}
        self._standing_ids: dict[int, tuple[str, Breakpoint]] = {}
        self._next_standing_id = STANDING_IDS
        #: The CPUs whose last instructions are kept (:meth:`keep_trace`).
        self._traced: set[CpuType] = set()
        #: Called with the registers and the instruction when a stop before
        #: one is noticed, while the machine stands at it; what it returns is
        #: :attr:`CoreBroke.report`. The core reads nothing of the game
        #: itself.
        self.on_break: Callable[[CpuState, str], object] | None = None

    def _bind(self) -> None:
        lib, c = self._lib, ctypes

        def bind(name: str, restype, *argtypes) -> None:
            fn = getattr(lib, name)
            fn.restype = restype
            fn.argtypes = list(argtypes)

        bind("InitDll", None)
        bind(
            "InitializeEmu", None, c.c_char_p, c.c_void_p, c.c_void_p, *(c.c_bool,) * 4
        )
        bind("LoadRom", c.c_bool, c.c_char_p, c.c_char_p)
        bind("GetMesenVersion", c.c_uint32)
        bind("SetEmulationFlag", None, c.c_int32, c.c_bool)
        for name in (
            "Pause",
            "Resume",
            "Release",
            "InitializeDebugger",
            "ResetMemoryAccessCounts",
        ):
            bind(name, None)
        bind("IsPaused", c.c_bool)
        bind("Step", None, c.c_int32, c.c_int32, c.c_int32)
        bind("GetCpuState", None, c.c_void_p, c.c_int32)
        bind("SetCpuState", None, c.c_void_p, c.c_int32)
        bind("GetPpuState", None, c.c_void_p, c.c_int32)
        bind("SetTraceOptions", None, c.c_int32, TraceLoggerOptions)
        bind("StartLogTraceToFile", None, c.c_char_p)
        bind("StopLogTraceToFile", None)
        bind(
            "GetExecutionTrace", c.c_uint32, c.POINTER(TraceRow), c.c_uint32, c.c_uint32
        )
        bind("ClearExecutionTrace", None)
        bind(
            "GetMemoryAccessCounts", None, c.c_uint32, c.c_uint32, c.c_int32, c.c_void_p
        )
        bind("SetWriteLogRange", None, c.c_int32, c.c_uint32, c.c_uint32, c.c_uint32)
        bind("GetWriteLog", c.c_uint32, c.c_void_p, c.POINTER(c.c_uint32))
        bind(
            "RunCpuOnly",
            c.c_int32,
            c.c_void_p,
            c.c_uint32,
            c.c_uint32,
            c.c_uint64,
            c.c_uint32,
            c.c_uint32,
        )
        bind("GetCpuOnlyWrites", c.c_uint32, c.c_void_p, c.c_uint32)
        bind("GetCpuOnlyMarks", c.c_uint32, c.c_void_p, c.c_uint32)
        bind("GetMemorySize", c.c_uint32, c.c_int32)
        bind("GetMemoryState", None, c.c_int32, c.c_void_p)
        bind("GetMemoryValues", None, c.c_int32, c.c_uint32, c.c_uint32, c.c_void_p)
        bind("SetMemoryValues", None, c.c_int32, c.c_uint32, c.c_char_p, c.c_int32)
        bind("SaveStateFile", None, c.c_char_p)
        bind("LoadStateFile", None, c.c_char_p)
        bind("SetBreakpoints", None, c.c_void_p, c.c_uint32)
        bind("GetProgramCounter", c.c_uint32, c.c_int32, c.c_bool)
        bind("GetInstructionProgress", InstructionProgress, c.c_int32)
        bind("SetInputOverrides", None, c.c_uint32, ControllerState)
        bind("SetSnesConfig", None, SnesConfig)
        bind("SetPreferences", None, PreferencesConfig)
        bind("SetAudioConfig", None, AudioConfig)
        bind("HasControlDevice", c.c_bool, c.c_int32)
        bind("SetDebuggerFlag", None, c.c_int32, c.c_bool)
        bind("SetDebugConfig", None, DebugConfig)
        bind("GetCallstack", None, c.c_int32, c.c_void_p, c.c_void_p)
        bind("RegisterNotificationCallback", c.c_void_p, NOTIFICATION_CALLBACK)
        bind("UnregisterNotificationCallback", None, c.c_void_p)
        bind("WaveRecord", None, c.c_char_p)
        bind("WaveStop", None)
        bind("WaveIsRecording", c.c_bool)

    # -- lifecycle -----------------------------------------------------------------

    def __enter__(self) -> MesenCore:
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()

    @property
    def version(self) -> str:
        raw = self._lib.GetMesenVersion()
        return f"{(raw >> 16) & 0xFF}.{(raw >> 8) & 0xFF}.{raw & 0xFF}"

    def load_rom(self, rom: Path) -> None:
        """Power the cartridge on, stopped after its first instruction.

        The machine never runs on its own: pausing *before* the load, with
        ``ConsoleMode`` set so the load starts the debugger, makes the load
        break after one instruction (``Emulator::LoadRom``, ``needPause``).
        Everything after that is emulated time this process asked for, which
        is what makes two runs of a script identical.

        The SuperFX RAM is the cartridge's battery RAM, which the core keeps
        from the last ROM it unloaded: it is zeroed, as the first load finds
        it, so a load never sees what an earlier run of this core saved.

        The core reads the file itself and reports no short read, which a
        machine out of memory gives it: a mapped ROM that is not the file's
        bytes is refused.
        """
        self._load(Path(rom), "ROM")
        if self.dump(MemoryType.SNES_PRG_ROM) != Path(rom).read_bytes():
            raise EmulatorUnavailable(
                f"the core did not map {rom} as the file holds it: "
                f"the machine may be out of memory"
            )
        cartridge = MemoryType.GSU_WORK_RAM
        self.write(cartridge, 0, bytes(self.memory_size(cartridge)))
        if not self._lib.HasControlDevice(CONTROLLER_SNES):
            raise EmulatorUnavailable(
                "no SNES pad after configuring one: "
                "SnesConfig's layout is not this core's"
            )

    def load_spc(self, spc: Path) -> None:
        """Open the ``.spc`` at ``spc`` as a console of its own, stopped as
        :meth:`load_rom` stops: the SPC700 resumes from the file's registers
        over its audio RAM and DSP, and the 65816 runs a stub that stops at
        once, so the frames still count and only the sound processor does
        anything (``SnesConsole::LoadSpcFile``)."""
        self._load(Path(spc), ".spc")

    def _load(self, path: Path, what: str) -> None:
        if not path.is_file():
            raise EmulatorUnavailable(f"no {what} at {path}")
        self._lib.SetSnesConfig(SnesConfig.investigation())
        self._lib.SetEmulationFlag(FLAG_CONSOLE_MODE, True)
        # Not when a loaded machine is already stopped: with the debugger on,
        # Pause is a one-instruction step, and a load that samples the machine
        # while that step runs starts the new ROM running.
        if not self.paused:
            self._lib.Pause()
        if not self._lib.LoadRom(str(path.resolve()).encode(), b""):
            raise EmulatorUnavailable(f"the core refused to load {path}")
        self._mid_instruction = False
        # After LoadRom, never before: the load clears MaximumSpeed.
        self._lib.SetEmulationFlag(FLAG_MAXIMUM_SPEED, True)
        self._wait(lambda: self.paused, 2.0, "stop after its first instruction")
        verify_memory_sizes(self.memory_size)

    def release(self) -> None:
        """Stop and free the core, and remove its home folder. Safe twice."""
        if self._lib is None:
            return
        self._on_frame = self._on_frame_done = None
        if self._listener is not None:
            self._lib.UnregisterNotificationCallback(self._listener)
            self._listener = None
        self._lib.Release()
        # A thread already inside a notification keeps calling the callback
        # across the unregister: it is dropped only once Release has joined
        # them all.
        self._trampoline = None
        self._lib = None
        if self._window is not None:
            _close_window(self._window)
            self._window = None
        shutil.rmtree(self.home, ignore_errors=True)

    # -- running -------------------------------------------------------------------

    @property
    def paused(self) -> bool:
        return bool(self._lib.IsPaused())

    def halt(self, timeout: float = 2.0) -> None:
        """Stop the machine and wait until it is parked. With the debugger on,
        ``Pause`` is a one-instruction step: it is a request, not a stop."""
        if not self.paused:
            self._lib.Pause()
        self._wait(lambda: self.paused, timeout, "stop after a pause")

    def _wait(self, condition: Callable[[], bool], timeout: float, what: str) -> None:
        deadline = time.monotonic() + timeout
        while not condition():
            if time.monotonic() >= deadline:
                raise EmulatorUnavailable(
                    f"the core did not {what} within {timeout:g}s"
                )
            time.sleep(POLL)

    def _arm(self, ask: Callable[[], None], timeout: float, what: str) -> None:
        """Ask the core to run until it has; re-ask a lost request.

        Having run shows as the PPU's clock moving or the 65816 starting an
        instruction. The clock alone is not enough: the end of an instruction
        stopped on its last bus access takes no time at all, and asking again
        there would run the next instruction as well.
        """

        def clock() -> tuple[tuple[int, int, int], int]:
            return (self.ppu_clock(), self._instruction_start())

        # Running on executes the instruction a break may have stopped the
        # machine before: its break is over, and the next stop's is awaited.
        self._stop = _PENDING
        base = clock()
        deadline = time.monotonic() + timeout
        while True:
            ask()
            settle = time.monotonic() + RESUME_CONFIRM
            while time.monotonic() < settle:
                if clock() != base:
                    return
                time.sleep(POLL)
            if clock() != base:
                return
            if time.monotonic() >= deadline:
                raise EmulatorUnavailable(
                    f"the core did not start within {timeout:g}s of {what}"
                )

    def _step(self, cpu: CpuType, count: int, kind: StepType, timeout: float) -> None:
        self._arm(
            lambda: self._lib.Step(int(cpu), count, int(kind)), timeout, kind.name
        )
        self._wait(lambda: self.paused, timeout, f"stop after {kind.name}")
        self._mid_instruction = not (
            kind == StepType.INSTRUCTION and cpu == CpuType.SNES
        )
        self.raise_at_break()

    def finish_instruction(self, timeout: float = 10.0) -> None:
        """Bring the 65816 to an instruction boundary, if the stop left it
        inside one: by finishing that instruction and nothing more, which a
        DMA can make last more than a frame. On a boundary already, it does
        nothing. Stopping on a boundary is what lets the registers be set.

        A frame stop, a read or write breakpoint and a stop on the GSU's
        clock are inside an instruction; an execute breakpoint of the 65816,
        an instruction step, a :meth:`call` and a savestate load are not.
        """
        self.halt()
        if self._mid_instruction and not self._on_boundary():
            self._step(CpuType.SNES, 1, StepType.INSTRUCTION, timeout)
        self._mid_instruction = False

    def _instruction_start(self) -> int:
        """The 65816's cycle count when its current instruction began."""
        return int(self._lib.GetInstructionProgress(int(CpuType.SNES)).start_cycle)

    def _on_boundary(self) -> bool:
        """Whether the 65816 is stopped before the first cycle of an
        instruction. Only meaningful once an instruction has started since
        the last savestate load, which the debugger's record does not follow."""
        return self._instruction_start() == self.cycles()

    def ppu_clock(self) -> tuple[int, int, int]:
        """``(frame, scanline, hclock)``: a clock that moves whenever the console
        runs, whichever processor is busy."""
        p = self.ppu_state()
        return (p.frame_count, p.scanline, p.hclock)

    def ppu_state(self) -> PpuState:
        """The PPU as it stands: where it is drawing, and every register it
        holds, as the core decoded them when they were written."""
        state = PpuState()
        self._lib.GetPpuState(ctypes.addressof(state), int(CpuType.SNES))
        return state

    @property
    def frame(self) -> int:
        """The PPU's frame counter: frames completed since power-on. Restored
        with a savestate, like the rest of the machine."""
        return int(self.ppu_state().frame_count)

    def run_frames(self, count: int = 1, timeout: float = 60.0) -> None:
        """Run ``count`` frames and stop at the frame boundary.

        The boundary is the first dot of the scanline vertical blank starts on,
        where the PPU counts a frame and before the NMI handler has run: the
        game's work for the frame is done and the picture is complete. The
        65816 can be inside an instruction there (a DMA, a ``WAI``): see
        :meth:`finish_instruction`. ``PpuFrame`` steps count dots, not frames,
        so the bulk of the run is one such step and the end is found with
        scanline steps, until :attr:`frame` has moved by exactly ``count``.
        """
        if count <= 0:
            raise ValueError(f"run_frames: count must be positive, not {count}")
        self.halt()
        target = self.frame + count
        if count > 1:
            self._step(CpuType.SNES, count - 1, StepType.PPU_FRAME, timeout)
        while self.frame < target:
            self._step(
                CpuType.SNES, VBLANK_SCANLINE, StepType.SPECIFIC_SCANLINE, timeout
            )
        if self.frame != target:
            raise EmulatorUnavailable(f"ran to frame {self.frame}, not {target}")

    def run_to_scanline(self, scanline: int, timeout: float = 10.0) -> None:
        """Run to the next start of ``scanline``, 0 to 261, and stop: the
        registers there are those that draw it, a mid-frame write such as an
        IRQ's included. The 65816 can be inside an instruction there."""
        if not 0 <= scanline <= LAST_SCANLINE:
            raise ValueError(f"no scanline {scanline}: 0 to {LAST_SCANLINE}")
        self.halt()
        self._step(CpuType.SNES, scanline, StepType.SPECIFIC_SCANLINE, timeout)

    def run_until(
        self,
        condition: Callable[[], bool],
        max_frames: int,
        what: str = "the condition",
    ) -> int:
        """Run a frame at a time until ``condition()`` holds; return how many
        frames that took. Raises once ``max_frames`` have run without it."""
        for ran in range(max_frames + 1):
            if condition():
                return ran
            if ran < max_frames:
                self.run_frames(1)
        raise TimeoutError(
            f"{what} did not hold within {max_frames} frames (at frame {self.frame})"
        )

    def step(
        self, count: int = 1, cpu: CpuType = CpuType.SNES, timeout: float = 10.0
    ) -> None:
        """Execute ``count`` instructions of ``cpu`` and stop."""
        self.halt()
        self._step(cpu, count, StepType.INSTRUCTION, timeout)

    # -- stopping before a BRK, COP, WDM or STP --------------------------------

    def watch_for_breaks(self) -> None:
        """From now on, stop the machine before every ``BRK``, ``COP``,
        ``WDM`` and ``STP`` the 65816 is about to execute, and have every run
        that waits for the machine raise :class:`CoreBroke` there:
        :meth:`run_frames`, :meth:`step`, :meth:`call`, the ``run_to``
        family. A free run (:meth:`run_free`) stops there too, and
        :meth:`break_state` says so.

        Mesen's breaks on those instructions need its SNES debugger flag as
        well as their settings (``SnesDebugger::ProcessInstruction``), and
        the flag costs every instruction a few percent; the debugger itself
        already runs in every core (:meth:`load_rom`).

        Not seen: an instruction in :meth:`call_cpu_only`, which runs with
        the debugger detached, nor the first one at a program counter
        written while stopped: Mesen checks an instruction when it is
        reached by running."""
        config = DebugConfig()
        for name in BREAK_SETTINGS:
            setattr(config, name, True)
        self._lib.SetDebugConfig(config)
        self._lib.SetDebuggerFlag(DEBUGGER_FLAG_SNES, True)
        self._listen()
        self._watching_breaks = True

    def stop_watching_breaks(self) -> None:
        """Undo :meth:`watch_for_breaks`: the instructions execute as on a
        console, and nothing costs."""
        self._lib.SetDebugConfig(DebugConfig())
        self._lib.SetDebuggerFlag(DEBUGGER_FLAG_SNES, False)
        self._watching_breaks = False

    @property
    def watching_breaks(self) -> bool:
        return self._watching_breaks

    def _listen(self) -> None:
        """A stop is told by its ``CodeBreak``, so a core without video
        registers a listener for it."""
        if self._listener is None:
            self._trampoline = NOTIFICATION_CALLBACK(self._notified)
            self._listener = self._lib.RegisterNotificationCallback(self._trampoline)

    # -- standing breakpoints --------------------------------------------------

    def stand(self, cause: str, breakpoints: Sequence[Breakpoint]) -> None:
        """Keep ``breakpoints`` armed from now on, under ``cause``, in place
        of any kept under it already: through every run, a ``run_to``'s and a
        :meth:`call`'s included, whose own breakpoints are set beside them.
        A hit stops the machine there and raises :class:`CoreBroke` with
        ``cause`` as its instruction, as a watched ``BRK`` does
        (:meth:`watch_for_breaks`), in a run that waits for the machine or
        by :meth:`break_state` after a free one; :attr:`break_address` is the
        access it matched. Their ids are the core's: what is passed in is
        copied.

        A breakpoint costs every access of its CPU and memory a check while
        any is set, whether or not it matches: a caller that wants nothing
        paid stands none. Not seen in :meth:`call_cpu_only`."""
        self._standing.pop(cause, None)
        kept = []
        for given in breakpoints:
            breakpoint = Breakpoint.from_buffer_copy(bytes(given))
            breakpoint.id = self._next_standing_id
            self._next_standing_id += 1
            kept.append(breakpoint)
        self._standing[cause] = kept
        self._standing_ids = {
            b.id: (named, b) for named, group in self._standing.items() for b in group
        }
        self._listen()
        self._set_breakpoints(())

    def unstand(self, cause: str) -> None:
        """Disarm the standing breakpoints kept under ``cause``."""
        del self._standing[cause]
        self._standing_ids = {
            b.id: (named, b) for named, group in self._standing.items() for b in group
        }
        self._set_breakpoints(())

    @property
    def standing(self) -> tuple[str, ...]:
        """The causes standing breakpoints are kept under."""
        return tuple(self._standing)

    def _set_breakpoints(self, breakpoints: Sequence[Breakpoint]) -> None:
        """``breakpoints`` and the standing ones, as the core's whole set."""
        every = [*breakpoints, *(b for g in self._standing.values() for b in g)]
        if not every:
            self._lib.SetBreakpoints(None, 0)
            return
        self._lib.SetBreakpoints((Breakpoint * len(every))(*every), len(every))

    # -- what the machine stopped at -----------------------------------------------

    def _stop_clock(self) -> tuple[tuple[int, int, int], int]:
        return (self.ppu_clock(), self.cycles())

    def _cause(self, stop: _Stop) -> str | None:
        """The break ``stop`` was, or ``None`` for any other stop."""
        if stop.source == SOURCE_BREAKPOINT:
            standing = self._standing_ids.get(stop.breakpoint_id)
            return None if standing is None else standing[0]
        if self._watching_breaks:
            return BREAK_SOURCES.get(stop.source)
        return None

    def break_state(self) -> tuple[CpuState, str] | None:
        """The 65816's registers and what stopped the machine where it
        stands -- a watched instruction (``"BRK"``, ``"COP"``, ``"WDM"``,
        ``"STP"``, before it), or a standing breakpoint's cause -- else
        ``None``. Running on from there executes on.

        A stop is told by its ``CodeBreak``, which carries why and is sent
        on the core's thread, where it reads the clock it stopped at: the
        machine shows stopped before it lands, so it is waited for, and one
        that landed after the next run began reads another clock."""
        if not (self._watching_breaks or self._standing) or not self.paused:
            return None
        if self._stop is None:
            return None
        state = self.cpu_state()
        if state.address == CALL_RETURN:
            # The stub's own STP, where every :meth:`call` returns to.
            return None
        clock = (self.ppu_clock(), state.cycle_count)
        deadline = time.monotonic() + BREAK_NOTICE
        while (stop := self._stop) is _PENDING or stop.clock != clock:
            if stop is None or time.monotonic() >= deadline:
                return None
            time.sleep(POLL)
        cause = self._cause(stop)
        return None if cause is None else (state, cause)

    @property
    def break_address(self) -> int | None:
        """For a standing breakpoint's stop the machine stands at
        (:meth:`break_state`), the address of the access it matched on its
        CPU's bus: the instruction's for an execute breakpoint, the data's
        for a read or write. ``None`` at any other."""
        stop = self._stop
        if stop is None or stop.source != SOURCE_BREAKPOINT:
            return None
        return stop.address if stop.breakpoint_id in self._standing_ids else None

    def raise_at_break(self) -> None:
        """Raise :class:`CoreBroke` when the machine stands stopped by a
        watched instruction or a standing breakpoint (:meth:`break_state`),
        with what :attr:`on_break` read of it there."""
        stopped = self.break_state()
        if stopped is None:
            return
        state, instruction = stopped
        standing = self._standing_ids.get(self._stop.breakpoint_id)
        # Only a 65816 execute breakpoint and a watched instruction stop
        # between instructions.
        self._mid_instruction = standing is not None and (
            standing[1].cpu_type != CpuType.SNES or standing[1].type != BREAK_ON_EXECUTE
        )
        report = None if self.on_break is None else self.on_break(state, instruction)
        raise CoreBroke(state, instruction, report)

    def call_stack(self) -> list[StackFrameInfo]:
        """The debugger's call stack of the 65816, outermost first: every
        ``JSR``/``JSL`` and interrupt not yet returned from, as the
        debugger kept it while the machine ran attached. A run of
        :meth:`call_cpu_only` keeps none, and a stack the program unwinds by
        hand leaves frames behind."""
        frames = (StackFrameInfo * CALL_STACK_LIMIT)()
        size = ctypes.c_uint32(0)
        self._lib.GetCallstack(int(CpuType.SNES), frames, ctypes.byref(size))
        return list(frames[: size.value])

    # -- playing -------------------------------------------------------------------

    def run_free(self, timeout: float = 2.0) -> None:
        """Let the machine run until :meth:`halt`, as a console does: paced
        to the console's speed unless :meth:`set_maximum_speed` says
        otherwise. Where it stops then is wherever the halt lands, so nothing
        that must repeat runs this way."""
        self.halt()
        self._mid_instruction = True
        self._arm(self._lib.Resume, timeout, "a resume")

    def set_maximum_speed(self, unlimited: bool) -> None:
        """Run as fast as the host can, as :meth:`load_rom` leaves it, or at
        the console's speed: Mesen's frame limiter paces a free run then,
        with or without sound."""
        self._lib.SetEmulationFlag(FLAG_MAXIMUM_SPEED, unlimited)

    def set_sound(self, on: bool) -> None:
        """Feed the sound device what the machine plays, or feed it nothing.
        Off, the core's mixer stops the device and drops the samples it still
        holds as soon as the machine runs (``SoundMixer::PlayAudioBuffer``); a
        halt only pauses the device, and a volume of 0 only zeroes the new
        samples, so either would leave the last ones played when the machine
        next runs. A core without sound has nothing to set."""
        if self._audio:
            device = ctypes.cast(self._audio_device, ctypes.c_char_p)
            self._lib.SetAudioConfig(AudioConfig.playing(device, on))

    @contextmanager
    def recording_wave(self, path: Path) -> Iterator[Path]:
        """Write what the machine plays while the block runs to ``path``, a
        48 kHz 16-bit stereo WAV. The mixer makes the samples whether or not
        the core has a sound device, so a headless core records too."""
        path = Path(path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lib.WaveRecord(str(path).encode())
        if not self._lib.WaveIsRecording():
            raise EmulatorUnavailable(f"the core did not start recording {path}")
        try:
            yield path
        finally:
            self._lib.WaveStop()

    def capture_video(
        self,
        sink: Callable[[int, int, bytes], None],
        on_frame_done: Callable[[], None] | None = None,
        timeout: float = 5.0,
    ) -> None:
        """Have ``sink(width, height, pixels)`` called with every picture the
        renderer draws, ``0xAARRGGBB`` words, and ``on_frame_done()`` at the
        end of every emulated frame. Both run on Mesen's threads, the sink
        under a lock the renderer needs: latch and return. What they raise is
        dropped.

        The renderer draws whether or not the machine runs, so this waits for
        the first picture and fails without one: the only check that
        :data:`NOTIFY_REFRESH_SOFTWARE_RENDERER` is still that notification.
        """
        if not self._video:
            raise EmulatorUnavailable("this core was made without video")
        self._first_frame.clear()
        self._on_frame_done = on_frame_done
        self._on_frame = sink
        if not self._first_frame.wait(timeout):
            self._on_frame = self._on_frame_done = None
            raise EmulatorUnavailable(
                f"no picture within {timeout:g}s: notification "
                f"{NOTIFY_REFRESH_SOFTWARE_RENDERER} is not RefreshSoftwareRenderer "
                "in this core"
            )

    def _notified(self, kind: int, parameter: int) -> None:
        """Every notification, on the thread that sends it. Raises nothing:
        there is only C++ to raise into."""
        try:
            if kind == NOTIFY_CODE_BREAK and parameter:
                if self._watching_breaks or self._standing:
                    event = ctypes.cast(parameter, ctypes.POINTER(BreakEvent)).contents
                    # The machine is stopped on this thread until it returns.
                    self._stop = _Stop(
                        event.source,
                        event.breakpoint_id,
                        self._stop_clock(),
                        event.operation.address,
                    )
            elif kind == NOTIFY_PPU_FRAME_DONE:
                done = self._on_frame_done
                if done is not None:
                    done()
            elif kind == NOTIFY_REFRESH_SOFTWARE_RENDERER and parameter:
                sink = self._on_frame
                if sink is not None:
                    surface = ctypes.cast(
                        parameter, ctypes.POINTER(RendererFrame)
                    ).contents.frame
                    width, height = surface.width, surface.height
                    if (
                        surface.buffer
                        and 0 < width <= MAX_FRAME_DIMENSION
                        and 0 < height <= MAX_FRAME_DIMENSION
                    ):
                        pixels = ctypes.string_at(surface.buffer, width * height * 4)
                        self._first_frame.set()
                        sink(width, height, pixels)
        except Exception:  # noqa: BLE001, S110 - there is no caller to raise into
            pass

    # -- CPU and GSU state ---------------------------------------------------------

    def cpu_state(self) -> CpuState:
        state = CpuState()
        self._lib.GetCpuState(ctypes.addressof(state), int(CpuType.SNES))
        return state

    def set_cpu_state(self, state: CpuState) -> None:
        """Replace the 65816's registers. Only between instructions: inside
        one, the instruction would finish with registers it did not start
        with, so a stop inside one (after :meth:`run_frames`) raises; call
        :meth:`finish_instruction` first."""
        if self._mid_instruction:
            raise EmulatorUnavailable(
                "the 65816 is stopped inside an instruction; finish_instruction() first"
            )
        self._lib.SetCpuState(ctypes.addressof(state), int(CpuType.SNES))
        # The machine no longer stands where a break stopped it.
        self._stop = None

    def gsu_state(self) -> GsuState:
        state = GsuState()
        self._lib.GetCpuState(ctypes.addressof(state), int(CpuType.GSU))
        return state

    def instruction_address(self, cpu: CpuType) -> int:
        """Where ``cpu``'s current instruction is, on its own bus: the
        debugger's record, which for the GSU is the instruction it runs
        next, where :attr:`GsuState.address` is one past it."""
        return int(self._lib.GetProgramCounter(int(cpu), True))

    def set_gsu_state(self, state: GsuState) -> None:
        self._lib.SetCpuState(ctypes.addressof(state), int(CpuType.GSU))

    def cycles(self) -> int:
        return int(self.cpu_state().cycle_count)

    # -- memory --------------------------------------------------------------------

    def memory_size(self, memory: MemoryType | str) -> int:
        return int(self._lib.GetMemorySize(int(memory_type(memory))))

    def read(self, memory: MemoryType | str, address: int, length: int = 1) -> bytes:
        """``length`` bytes from ``address`` of ``memory``. On the buses the
        read has no side effects (the debugger's read)."""
        memory = memory_type(memory)
        self._check_range(memory, address, length)
        buffer = (ctypes.c_uint8 * length)()
        self._lib.GetMemoryValues(int(memory), address, address + length - 1, buffer)
        return bytes(buffer)

    def read_byte(self, memory: MemoryType | str, address: int) -> int:
        return self.read(memory, address, 1)[0]

    def read_word(self, memory: MemoryType | str, address: int) -> int:
        return int.from_bytes(self.read(memory, address, 2), "little")

    def write(
        self, memory: MemoryType | str, address: int, data: bytes | Sequence[int]
    ) -> None:
        """Write ``data`` at ``address`` of ``memory``, in one debugger call."""
        memory = memory_type(memory)
        data = bytes(data)
        self._check_range(memory, address, len(data))
        self._lib.SetMemoryValues(int(memory), address, data, len(data))

    def write_word(self, memory: MemoryType | str, address: int, value: int) -> None:
        self.write(memory, address, (value & 0xFFFF).to_bytes(2, "little"))

    def dump(self, memory: MemoryType | str) -> bytes:
        """The whole of ``memory``, in one call."""
        memory = memory_type(memory)
        size = self.memory_size(memory)
        buffer = (ctypes.c_uint8 * size)()
        self._lib.GetMemoryState(int(memory), buffer)
        return bytes(buffer)

    def _check_range(self, memory: MemoryType, address: int, length: int) -> None:
        size = self.memory_size(memory)
        if length < 0 or address < 0 or address + length > size:
            raise ValueError(
                f"${address:06X}+{length} is outside {memory.name} ({size} bytes)"
            )

    # -- savestates ----------------------------------------------------------------

    def save_state(self, path: Path) -> None:
        self.halt()
        self._lib.SaveStateFile(str(path).encode())
        # Saving waits for an instruction boundary, running to one if needed.
        self._mid_instruction = False
        if not Path(path).is_file():
            raise EmulatorUnavailable(f"the core wrote no savestate at {path}")

    def load_state(self, path: Path) -> None:
        if not Path(path).is_file():
            raise FileNotFoundError(path)
        self.halt()
        self._lib.LoadStateFile(str(path).encode())
        self.halt()
        # A state is saved between instructions, and loads as it was saved;
        # a break the machine stood at is not in it.
        self._mid_instruction = False
        self._stop = None

    def snapshot(self) -> bytes:
        """The whole machine as bytes, staged through the core's own folder."""
        path = self.home / "snapshot.mss"
        self.save_state(path)
        return path.read_bytes()

    def restore(self, snapshot: bytes) -> None:
        path = self.home / "restore.mss"
        path.write_bytes(snapshot)
        self.load_state(path)

    # -- frames --------------------------------------------------------------------

    def frame_image(self) -> Frame:
        """The PPU's picture as it stands: complete at a frame boundary, which
        is where :meth:`run_frames` stops. Read out of a savestate, the one
        export that hands the PPU's output buffer over without a window."""
        return frame_from_savestate(self.snapshot())

    def screenshot(self, path: Path) -> Frame:
        """Write :meth:`frame_image` to ``path`` as a PNG."""
        frame = self.frame_image()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(frame.png())
        return frame

    # -- input ---------------------------------------------------------------------

    def hide_layers(self, *layers: str) -> None:
        """Leave ``layers`` (``bg1`` to ``bg4``, ``sprites``) out of the
        frames drawn from here on; with none, show them all. The game's own
        registers are untouched: the PPU skips the layer when it draws."""
        config = SnesConfig.investigation()
        for layer in layers:
            if layer not in _HIDEABLE:
                raise ValueError(f"no layer {layer!r}: one of {', '.join(_HIDEABLE)}")
            setattr(config, _HIDEABLE[layer], True)
        self._lib.SetSnesConfig(config)

    def set_buttons(self, *held: str, port: int = 0) -> None:
        """Hold exactly ``held`` (names from :data:`BUTTONS`) from now on; no
        names releases everything. The override applies at every input poll."""
        unknown = set(held) - set(BUTTONS)
        if unknown:
            raise ValueError(
                f"unknown buttons {sorted(unknown)}; one of {', '.join(BUTTONS)}"
            )
        self._lib.SetInputOverrides(
            port, ControllerState(**{name: True for name in held})
        )

    # -- calling a routine ---------------------------------------------------------

    def call(
        self,
        address: int,
        *,
        a: int = 0,
        x: int = 0,
        y: int = 0,
        p: int = 0x30,
        d: int = 0x0000,
        dbr: int = 0x00,
        sp: int | None = None,
        returns: str = "rtl",
        budget: int = CALL_BUDGET,
        timeout: float = 30.0,
        stops: Sequence[int] = (),
    ) -> CpuState:
        """Run the routine at ``address`` to its return; return the CPU state
        it returned with. The registers are then put back, except the clock.

        The stub at :data:`CALL_STUB` calls the routine; the core runs it at
        full speed and stops on the instruction its return lands on, the way a
        debugger's step-out does, so the stop is exact and the run repeatable.
        The entry state is pinned, not inherited from wherever the machine was
        stopped: native mode, ``p`` (``$30`` = 8-bit A and X), ``d``, ``dbr``,
        ``a``/``x``/``y`` as given, the CPU running, and no latched NMI.
        Interrupts stay enabled unless :meth:`silence_interrupts` ran first.
        Memory changes stay.

        The stack is the exception. The call pushes below the machine's own
        stack pointer, where an interrupt would, so a game stopped inside its
        routines keeps every frame it has pushed and carries on afterwards.
        ``sp`` pins the stack pointer instead, for a routine whose result
        depends on it; whatever the game had pushed at and below it is then
        overwritten.

        ``budget`` is in console cycles: a routine still running past it is
        reported hung, however busy the host was. A routine that returns with
        the stack unbalanced never lands on the stub and is reported hung too.

        ``stops`` are addresses the routine must not reach: a path that never
        returns. Reaching one ends the call with :class:`CallStopped`, the
        machine left before that instruction with the registers put back and
        the registers there in its ``state``.
        """
        with self._calling(address, returns, a, x, y, p, d, dbr, sp) as saved:
            start = saved.cycle_count
            self._run_to_breakpoint(
                [_execute_breakpoint(at, CpuType.SNES) for at in (CALL_RETURN, *stops)],
                lambda: self.cycles() - start > budget,
                timeout,
                _hung(address, budget),
            )
            returned = self.cpu_state()
            if returned.address in stops:
                raise CallStopped(address, returned.address, returned)
            if returned.address != CALL_RETURN:
                raise EmulatorUnavailable(
                    f"${address:06X} stopped at ${returned.address:06X}, "
                    "not on its return"
                )
            return returned

    def call_cpu_only(
        self,
        address: int,
        *,
        a: int = 0,
        x: int = 0,
        y: int = 0,
        p: int = 0x30,
        d: int = 0x0000,
        dbr: int = 0x00,
        sp: int | None = None,
        returns: str = "rtl",
        budget: int = CALL_BUDGET,
        stops: Sequence[int] = (),
        mark: int | None = None,
        log: tuple[int, int] | None = None,
    ) -> CpuOnlyCall:
        """:meth:`call`, with the 65816 run alone on this thread and the
        debugger detached (``packaging/mesen-patches/0004-cpu-only-run``):
        several times faster on a long routine.

        Only the 65816 and its memory run. The PPU, the H-clock events (HDMA,
        DRAM refresh), the IRQ counters and the SuperFX do not advance, so no
        interrupt fires; the sound CPU catches up only when the routine
        touches its ports. The debugger sees nothing: no breakpoint, access
        counter, write log or trace. Afterwards the master clock has moved
        and the rest of the machine has not: read memory and restore a state,
        never run on. Safe for a routine that needs none of the above, such as
        the object loader.

        ``mark`` is a 65816 address whose every pass the result's ``marks``
        record, and ``log`` a range ``(start, end)`` of the 65816's bus whose
        every write its ``writes`` record. The entry state, the registers put
        back, ``stops`` (:class:`CallStopped`, with the run as its ``run``)
        and ``budget`` (:class:`TimeoutError`, as for a routine that executes
        ``STP``) are :meth:`call`'s.
        """
        addresses = (CALL_RETURN, *stops)
        start, end = log or (0, 0)
        with self._calling(address, returns, a, x, y, p, d, dbr, sp):
            reached = self._lib.RunCpuOnly(
                (ctypes.c_uint32 * len(addresses))(*addresses),
                len(addresses),
                NO_MARK if mark is None else mark,
                budget,
                start,
                end,
            )
            if reached in _CPU_ONLY_REFUSALS:
                raise EmulatorUnavailable(
                    f"the core refused a CPU-only run: {_CPU_ONLY_REFUSALS[reached]}"
                )
            if reached == -1:
                raise TimeoutError(_hung(address, budget))
            flat = self._cpu_only_log(self._lib.GetCpuOnlyWrites, 2)
            run = CpuOnlyCall(
                self.cpu_state(),
                self._cpu_only_log(self._lib.GetCpuOnlyMarks, 1),
                list(zip(flat[1::2], flat[::2], strict=True)),
            )
            if reached > 0:
                stopped = CallStopped(address, addresses[reached], run.state)
                stopped.run = run
                raise stopped
            return run

    def long_return(self) -> int:
        """Where the routine the 65816 is stopped at the entry of returns
        to, when a ``JSL`` called it: the address it pushed, its last
        byte's, plus one in its bank."""
        sp = self.cpu_state().sp
        pushed = int.from_bytes(self.read("wram", sp + 1, 3), "little")
        return pushed & 0xFF0000 | (pushed + 1) & 0xFFFF

    def step_out_cpu_only(
        self, *, budget: int = CALL_BUDGET, stops: Sequence[int] = ()
    ) -> CpuOnlyCall:
        """From the machine stopped at the entry of a routine a ``JSL``
        called, run it to its return by :meth:`call_cpu_only` and leave the
        machine there: what it wrote in work RAM and SuperFX RAM written into
        the machine as it stood at the entry, and the 65816 at the return
        address with the stack popped and the registers the routine returned
        with. Returns the run.

        The rest of the machine is the entry's: the PPU, the SuperFX, the
        sound CPU and the clock have not moved, and an interrupt the routine
        would have taken has not run. Fit for a routine that writes only work
        RAM and SuperFX RAM with interrupts off, such as the object loader in
        a level load. The bytes below the stack pointer are the call's, not
        the routine's own. ``budget`` and ``stops`` are :meth:`call_cpu_only`'s;
        at a stop the machine is left as it says.
        """
        self.finish_instruction()
        entry = self.cpu_state()
        returns_to = self.long_return()
        before = self.snapshot()
        stub = CALL_STUB & 0xFFFF
        replaced = self.read("wram", stub, len(call_stub(entry.address)))
        run = self.call_cpu_only(
            entry.address,
            a=entry.a,
            x=entry.x,
            y=entry.y,
            p=entry.ps,
            d=entry.d,
            dbr=entry.dbr,
            budget=budget,
            stops=stops,
        )
        wram, gsuram = self.dump("wram"), self.dump("gsuram")
        self.restore(before)
        self.write("wram", 0, wram)
        self.write("gsuram", 0, gsuram)
        self.write("wram", stub, replaced)
        returned = self.cpu_state()
        returned.address = returns_to
        returned.sp = entry.sp + 3
        for name in ("a", "x", "y", "ps", "d", "dbr"):
            setattr(returned, name, getattr(run.state, name))
        self.set_cpu_state(returned)
        return run

    @staticmethod
    def _cpu_only_log(read: Callable, width: int) -> list[int]:
        """One of ``RunCpuOnly``'s logs: asked for its count, then copied."""
        count = read(None, 0)
        values = (ctypes.c_uint64 * (count * width))()
        read(values, count)
        return list(values)

    @contextmanager
    def _calling(
        self,
        address: int,
        returns: str,
        a: int,
        x: int,
        y: int,
        p: int,
        d: int,
        dbr: int,
        sp: int | None,
    ) -> Iterator[CpuState]:
        """The stub written and the entry state set, for the block; then the
        registers put back, except the clock. Yields the state put back."""
        self.finish_instruction()
        self.write(
            MemoryType.SNES_WORK_RAM, CALL_STUB & 0xFFFF, call_stub(address, returns)
        )
        saved = self.cpu_state()
        entry = CpuState.from_buffer_copy(bytes(saved))
        entry.address = CALL_STUB
        entry.ps, entry.d, entry.dbr = p, d, dbr
        if sp is not None:
            entry.sp = sp
        entry.a, entry.x, entry.y = a, x, y
        entry.emulation_mode = False
        entry.stop_state = 0
        entry.nmi_flag_counter = 0
        entry.need_nmi = False
        entry.irq_source = 0
        self.set_cpu_state(entry)
        try:
            yield saved
        finally:
            # A standing breakpoint can stop it inside an instruction, where
            # registers cannot be set: they stay as they stopped.
            if not self._mid_instruction:
                restored = CpuState.from_buffer_copy(bytes(saved))
                restored.cycle_count = self.cycles()
                self.set_cpu_state(restored)

    def run_to(
        self, address: int, cpu: CpuType = CpuType.SNES, max_frames: int = 600
    ) -> int:
        """Run until ``cpu`` is about to execute ``address`` (on its own bus);
        return the frames that took. Stops before the instruction, mid-frame,
        on the exact cycle every time. Raises once ``max_frames`` have run."""
        first = self.frame
        self._run_to_breakpoint(
            [_execute_breakpoint(address, cpu)],
            lambda: self.frame - first > max_frames,
            max(60.0, max_frames / 10),
            f"${address:06X} was not reached within {max_frames} frames",
        )
        return self.frame - first

    def _frame_limit(self, frames: int) -> Breakpoint:
        """A breakpoint on any instruction once ``frames`` frame boundaries
        have passed."""
        limit = _execute_breakpoint(0, CpuType.SNES)
        limit.end = 0xFFFFFF
        limit.condition = f"frame >= {self.frame + frames}".encode()
        return limit

    def run_to_any(self, addresses: Sequence[int], max_frames: int) -> int | None:
        """Run until the 65816 is about to execute one of ``addresses`` and
        return it, or ``None`` once ``max_frames`` frame boundaries have
        passed: the machine is then before the first instruction after the
        last of them, the same one every run."""
        self._run_to_breakpoint(
            [
                *(_execute_breakpoint(a, CpuType.SNES) for a in addresses),
                self._frame_limit(max_frames),
            ],
            lambda: False,
            max(60.0, max_frames / 2),
            f"neither an address nor {max_frames} frames within the time allowed",
        )
        pc = self.cpu_state().address
        return pc if pc in addresses else None

    def run_to_write(
        self,
        memory: MemoryType | str,
        offset: int,
        length: int = 1,
        max_frames: int = 600,
    ) -> Write | None:
        """Run until the 65816 writes into ``[offset, offset+length)`` of one
        absolute memory, and return the writing instruction's address with the
        range as that instruction left it. A 16-bit store is one stop, and a
        debugger :meth:`write` is not a write. The machine stops before the
        next instruction. A DMA's write into VRAM stops it too, the address
        the instruction after the one that started the DMA.

        Returns ``None`` when ``max_frames`` frame boundaries pass without a
        write: the machine is then before the first instruction after the
        last of them, the same one every run.
        """
        memory = memory_type(memory)
        self._check_range(memory, offset, length)
        watch = Breakpoint(
            cpu_type=int(CpuType.SNES),
            memory_type=int(memory),
            type=BREAK_ON_WRITE,
            start=offset,
            end=offset + length - 1,
            enabled=True,
            ignore_dummy_operations=True,
        )

        def writes() -> int:
            return sum(
                c.write_count for c in self.access_counters(memory, offset, length)
            )

        before = writes()
        limit = self.frame + max_frames
        self._run_to_breakpoint(
            [watch, self._frame_limit(max_frames)],
            lambda: False,
            max(60.0, max_frames / 2),
            f"neither a write nor {max_frames} frames within the time allowed",
        )
        # The core counts a 65816 write before its breakpoint stops, and a
        # write into the PPU's memories (a DMA to VRAM) after: a stop before
        # the frame limit is the watch's either way.
        if writes() == before and self.frame >= limit:
            self._mid_instruction = False
            return None
        # The breakpoint stops before the byte lands.
        pc = int(self._lib.GetProgramCounter(int(CpuType.SNES), True))
        self.finish_instruction()
        return Write(pc, self.read(memory, offset, length))

    def _run_to_breakpoint(
        self,
        breakpoints: Sequence[Breakpoint],
        exhausted: Callable[[], bool],
        timeout: float,
        failure: str,
    ) -> None:
        """Resume with ``breakpoints`` set beside the standing ones until one
        is hit; on ``exhausted()`` or ``timeout`` seconds, stop and raise
        ``failure``. A standing one raises :class:`CoreBroke`."""
        self.halt()
        self._set_breakpoints(breakpoints)
        # Only an execute breakpoint of the 65816 stops between its instructions.
        self._mid_instruction = any(
            b.cpu_type != CpuType.SNES or b.type != BREAK_ON_EXECUTE
            for b in breakpoints
        )
        try:
            self._arm(self._lib.Resume, timeout, failure)
            deadline = time.monotonic() + timeout
            while not self.paused:
                if exhausted() or time.monotonic() > deadline:
                    self.halt()
                    raise TimeoutError(failure)
                time.sleep(POLL)
            self.raise_at_break()
        finally:
            self._set_breakpoints(())
            self.halt()

    def silence_interrupts(self) -> None:
        """Turn NMI, IRQ and auto-joypad off, by running ``STA $4200`` as code
        (a debugger write does not reach the register). An interrupt already
        latched is serviced here, before anything else is set up. Restoring a
        savestate puts the register back."""
        self.write(MemoryType.SNES_WORK_RAM, INTERRUPT_STUB & 0xFFFF, interrupt_stub(0))
        self.call(INTERRUPT_STUB)

    # -- observing -----------------------------------------------------------------

    def access_counters(
        self, memory: MemoryType | str, offset: int, length: int
    ) -> list[AddressCounters]:
        """Per address of an absolute memory: the master clock of its last
        read, write and execute, and their counts. Zeroed by a savestate load
        and by :meth:`reset_access_counters`."""
        memory = memory_type(memory)
        self._check_range(memory, offset, length)
        counters = (AddressCounters * length)()
        self._lib.GetMemoryAccessCounts(offset, length, int(memory), counters)
        return list(counters)

    def write_count(self, memory: MemoryType | str, address: int) -> int:
        return int(self.access_counters(memory, address, 1)[0].write_count)

    def reset_access_counters(self) -> None:
        self._lib.ResetMemoryAccessCounts()

    def set_write_log_range(
        self,
        memory: MemoryType | str,
        offset: int,
        length: int,
        capacity: int = 0x10000,
    ) -> None:
        """Log every write into ``[offset, offset+length)`` of one absolute
        memory, in order; :meth:`write_log` reads it. One range per core."""
        self._lib.SetWriteLogRange(int(memory_type(memory)), offset, length, capacity)
        self._write_log_capacity = capacity

    def write_log(self) -> list[tuple[int, int]]:
        """``(address, master clock)`` per logged write since the last reset.
        Raises if the run overflowed the capacity: a truncated log is not one."""
        if not self._write_log_capacity:
            raise EmulatorUnavailable("no write log range is registered")
        overflow = ctypes.c_uint32(0)
        entries = (WriteLogEntry * self._write_log_capacity)()
        count = self._lib.GetWriteLog(entries, ctypes.byref(overflow))
        if overflow.value:
            raise EmulatorUnavailable(
                f"the write log overflowed its {self._write_log_capacity} entries"
            )
        return [(e.address, e.master_clock) for e in entries[:count]]

    def keep_trace(self, cpu: CpuType, on: bool) -> None:
        """Keep ``cpu``'s last instructions in the trace logger's ring, in
        memory, while ``on`` (:meth:`last_instructions`): a cost on every
        instruction of that CPU. Not with :meth:`tracing` of the same CPU,
        which sets the logger's options and clears them after."""
        options = TraceLoggerOptions(enabled=on)
        options.format = TRACE_FORMAT.encode()
        self._lib.SetTraceOptions(int(cpu), options)
        if on:
            self._traced.add(cpu)
        else:
            self._traced.discard(cpu)

    def keeps_trace(self, cpu: CpuType) -> bool:
        """Whether :meth:`keep_trace` is on for ``cpu``."""
        return cpu in self._traced

    def last_instructions(self, cpu: CpuType, count: int) -> list[tuple[int, str]]:
        """``cpu``'s last ``count`` instructions the ring kept
        (:meth:`keep_trace`), oldest first: each one's address on its bus
        and its disassembly. Fewer when it has kept fewer."""
        rows = (TraceRow * count)()
        # The ring holds every CPU kept, newest first.
        read = self._lib.GetExecutionTrace(rows, 0, count)
        kept = [
            (row.pc, row.log[: row.log_size].decode("latin-1").strip())
            for row in rows[:read]
            if row.cpu == cpu
        ]
        return kept[::-1]

    def clear_trace(self) -> None:
        """Empty the ring :meth:`keep_trace` keeps."""
        self._lib.ClearExecutionTrace()

    @contextmanager
    def tracing(
        self,
        path: Path,
        cpus: Sequence[CpuType] = (CpuType.SNES,),
        condition: str = "",
    ) -> Iterator[Path]:
        """Log every executed instruction of ``cpus`` that ``condition`` holds
        for, to ``path``, for the duration of the block; rows land in execution
        order across the CPUs. See :mod:`yi_tools.emu.trace` for the format and
        for reading the file back."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        for cpu in cpus:
            options = TraceLoggerOptions(enabled=True)
            options.condition = condition.encode()
            options.format = DEFAULT_FORMATS[cpu].encode()
            self._lib.SetTraceOptions(int(cpu), options)
        self._lib.StartLogTraceToFile(str(path).encode())
        try:
            yield path
        finally:
            self._lib.StopLogTraceToFile()
            for cpu in cpus:
                self._lib.SetTraceOptions(int(cpu), TraceLoggerOptions(enabled=False))
