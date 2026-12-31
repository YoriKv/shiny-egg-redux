"""What the cartridge stopped at, and how it reads: a ``BRK``, ``COP``,
``WDM`` or ``STP`` it reached, a hang, its game loop stopped while frames go
on, the SuperFX still running, or a guard Debugging arms: the SuperFX outside
its code, its RAM or the banks it maps, the 65816 running work RAM that is
not the game's RAM code.

The registers, the stack, the call chain and the game's state are read off
the stopped machine (:mod:`shiny_egg.emu.crash_reading`). This module is the
report, its text, what crosses the pipe, the labels for its addresses, and
which reports the editor shows in a window. Qt-free and core-free: both
processes import it. ``docs/editor/test-debugging.md`` is the design.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from yi_tools import rom_map
from yi_tools.build_outputs import symbol_files
from yi_tools.patches import GENERATED_DIR, SUFFIX
from yi_tools.symbols import SymbolTable, names_a_place

#: The 65816's status bits, high to low: upper case where set.
STATUS_FLAGS = "NVMXDIZC"
#: The page a 65816 stack lives in, and so the last byte a dump reaches.
STACK_PAGE = (0x0100, 0x01FF)
#: The most bytes of stack a report carries: what had been pushed and not
#: pulled, short in a healthy program and long in a runaway.
MAX_STACK = 64
#: The most frames of the call chain a report carries, the innermost.
MAX_CALLS = 8
#: How far past a label an address is still named after it: nothing farther
#: is, so an address in the middle of data is not put down to the routine
#: before it.
LABEL_REACH = 0x200
#: How far below an address the statement that emitted it is looked for:
#: an instruction's length, with room for a short ``db`` run.
STATEMENT_REACH = 0x10
#: A report's cause when the game's loop stopped and the machine did not.
HANG = "hang"
#: A report's cause when the SuperFX ran through frame after frame.
SUPERFX_RUNNING = "superfx running"
#: The causes of the guards Debugging arms (``emu/guards.py``): each is the
#: standing breakpoints' cause in the core.
SUPERFX_EXECUTE = "superfx execute"
SUPERFX_WRITE = "superfx write"
SUPERFX_READ = "superfx read"
RAM_EXECUTE = "ram execute"
#: The causes the SuperFX stands accused of: their place is its program
#: counter, not the 65816's.
SUPERFX_CAUSES = (SUPERFX_RUNNING, SUPERFX_EXECUTE, SUPERFX_WRITE, SUPERFX_READ)
#: What a guard's headline says the processor did.
GUARDED = {
    SUPERFX_EXECUTE: "executed outside its code",
    SUPERFX_WRITE: "wrote outside its RAM",
    SUPERFX_READ: "read an unmapped bank",
    RAM_EXECUTE: "executed work RAM outside the game's RAM code",
}
#: The SuperFX's RAM banks on its own bus.
SUPERFX_RAM_BANKS = (0x70, 0x71)
#: The SFR's bits the report spells out, by bit number, as words.
SFR_BITS = (
    (1, "zero"),
    (2, "carry"),
    (3, "sign"),
    (4, "overflow"),
    (5, "running"),
    (6, "ROM read pending"),
    (8, "ALT1"),
    (9, "ALT2"),
    (10, "immediate low"),
    (11, "immediate high"),
    (12, "prefix"),
    (15, "IRQ"),
)
#: The SuperFX instructions a report carries when the trace is on: a few
#: screens of a routine, enough to see how it got where it stopped.
TRACE_LENGTH = 64
#: The SFR's GO bit.
SFR_RUNNING = 1 << 5
#: The instructions that carry a byte after the opcode the 65816 skips.
SIGNED = ("BRK", "COP", "WDM")
#: What that byte is, said where it is shown.
SIGNATURE_MEANING = (
    "The 65816 skips the byte after the opcode. Whoever wrote the "
    "instruction chose its value; the game never reads it."
)


def _hex(value: int, digits: int = 2) -> str:
    return f"${value:0{digits}X}"


def bus_address(address: int) -> str:
    """``$BB:AAAA``."""
    return f"${address >> 16:02X}:{address & 0xFFFF:04X}"


@dataclass(frozen=True)
class Call:
    """A frame of the call chain: the ``JSR``/``JSL`` at :attr:`source`, or
    the interrupt taken there, and where it went; each address's label as
    :func:`named` gives it."""

    source: int
    target: int
    #: ``"NMI"`` or ``"IRQ"`` for a frame an interrupt pushed, else ``""``.
    interrupt: str = ""
    source_label: str = ""
    target_label: str = ""

    def as_text(self) -> str:
        how = self.interrupt or "call"
        return (
            f"{_place(self.source, self.source_label)} -> "
            f"{_place(self.target, self.target_label)}"
            + (f" ({how})" if self.interrupt else "")
        )


def _place(address: int, label: str) -> str:
    return f"{bus_address(address)} ({label})" if label else bus_address(address)


@dataclass(frozen=True)
class Traced:
    """One instruction of the SuperFX trace: where, as Mesen disassembled
    it, and its label as :func:`named` gives it."""

    pc: int
    text: str
    label: str = ""

    def as_text(self) -> str:
        label = f"  {self.label}" if self.label else ""
        return f"{bus_address(self.pc)}  {self.text}{label}"


#: What the hardware makes of a register, for those it gives a role
#: (``docs/yi/superfx.md``).
SUPERFX_ROLES = {
    0: "default source and destination",
    1: "PLOT x",
    2: "PLOT y",
    4: "LMULT low word",
    6: "FMULT and LMULT multiplier",
    7: "MERGE high byte",
    8: "MERGE low byte",
    11: "LINK return address",
    12: "LOOP counter",
    13: "LOOP target",
    14: "GETB address",
    15: "program counter",
}


@dataclass(frozen=True)
class SuperFX:
    """The SuperFX as a stop, or RAM Watch, found it: its registers, read
    off the debugger, which sees them while it runs."""

    #: R0-R15.
    r: tuple[int, ...]
    sfr: int
    pbr: int
    rombr: int
    rambr: int
    #: SCMR's RON and RAN: whether it holds the ROM bus and the RAM bus.
    ron: bool
    ran: bool
    #: The instruction it runs next, on its own bus.
    pc: int
    #: Its RAM it executed since the run began, as first and last bus
    #: address of each run of bytes.
    ram_executed: tuple[tuple[int, int], ...] = ()
    #: Its last instructions, newest last, when the trace is on.
    trace: tuple[Traced, ...] = ()
    label: str = ""
    label_offset: int = 0

    @property
    def running(self) -> bool:
        return bool(self.sfr & SFR_RUNNING)

    @property
    def in_ram(self) -> bool:
        return self.pc >> 16 in SUPERFX_RAM_BANKS

    @property
    def where(self) -> str:
        """Its program counter, with the label or the memory it is in."""
        if self.in_ram:
            return f"{bus_address(self.pc)} (in SuperFX RAM)"
        if not self.label:
            return bus_address(self.pc)
        offset = f"+{_hex(self.label_offset)}" if self.label_offset else ""
        return f"{bus_address(self.pc)} ({self.label}{offset})"

    def flags(self) -> str:
        return ", ".join(name for bit, name in SFR_BITS if self.sfr >> bit & 1)

    @property
    def waits_for(self) -> str:
        """The bus it runs without, which its next access of that memory
        waits for: ``""`` when stopped or holding both."""
        if not self.running:
            return ""
        lacking = [
            name for name, held in (("ROM", self.ron), ("RAM", self.ran)) if not held
        ]
        return " and ".join(lacking)

    def heading(self) -> str:
        state = "running" if self.running else "stopped"
        return f"SuperFX: {state} at {self.where}"

    def lines(self) -> list[str]:
        rows = [
            f"R{n:<2} {_hex(value, 4)}  {SUPERFX_ROLES.get(n, '')}".rstrip()
            for n, value in enumerate(self.r)
        ]
        sfr = self.flags()
        rows.append(f"SFR {_hex(self.sfr, 4)}" + (f"  {sfr}" if sfr else ""))
        bus = ", ".join(
            f"{name} bus {'held (' + bit + ')' if held else 'not held'}"
            for name, bit, held in (("ROM", "RON", self.ron), ("RAM", "RAN", self.ran))
        )
        rows.append(
            f"PBR {_hex(self.pbr)}   ROMBR {_hex(self.rombr)}   "
            f"RAMBR {_hex(self.rambr)}   {bus}"
        )
        if self.waits_for:
            rows.append(
                f"It waits for the {self.waits_for} bus at its next access there."
            )
        if self.ram_executed:
            runs = ", ".join(
                bus_address(a) if a == b else f"{bus_address(a)}-{bus_address(b)}"
                for a, b in self.ram_executed
            )
            rows.append(f"It executed its RAM this run: {runs}.")
        return rows

    def trace_heading(self) -> str:
        return f"SuperFX trace ({len(self.trace)} instructions, newest last)"

    def as_dict(self) -> dict[str, Any]:
        fields = dict(vars(self))
        fields["trace"] = [vars(line) for line in self.trace]
        return fields

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SuperFX:
        return cls(
            **{
                **data,
                "r": tuple(data["r"]),
                "ram_executed": tuple(map(tuple, data["ram_executed"])),
                "trace": tuple(Traced(**line) for line in data["trace"]),
            }
        )


@dataclass(frozen=True)
class CrashReport:
    """Where the cartridge stopped, as the machine stood: before the
    instruction for a break, wherever the halt landed for a hang. Every
    field is read off the stopped machine but :attr:`label`, the calls'
    labels and :attr:`during`, which the editor adds."""

    #: ``"BRK"``, ``"COP"``, ``"WDM"``, ``"STP"``, :data:`HANG`,
    #: :data:`SUPERFX_RUNNING` or a guard's (:data:`GUARDED`).
    cause: str
    #: The 65816's program counter, bank included: a break's instruction.
    address: int
    #: The byte after the opcode of a :data:`SIGNED` instruction, else
    #: ``None``.
    signature: int | None
    a: int
    x: int
    y: int
    d: int
    #: The data bank.
    db: int
    #: The stack pointer, before the instruction pushed anything.
    sp: int
    ps: int
    emulation: bool
    #: ``!RAM_YI_Global_CurrentGameMode``.
    game_mode: int
    #: The world, 1 to 6, and the world-map slot: the game keeps no
    #: level-data ID of the current level.
    world: int
    slot: int
    #: The stack from :attr:`stack_at` upward, at most :data:`MAX_STACK`
    #: bytes, and whether that is all of it up to the page's top.
    stack: bytes
    stack_at: int
    stack_complete: bool
    #: The innermost :data:`MAX_CALLS` frames of the debugger's call stack,
    #: outermost first.
    calls: tuple[Call, ...] = ()
    #: For a hang, the frames run without the game's loop going round; for
    #: :data:`SUPERFX_RUNNING`, the frames the SuperFX ran through.
    stalled: int = 0
    #: The SuperFX as the stop found it.
    superfx: SuperFX | None = None
    #: For a read or write guard, the address the access was at.
    access: int | None = None
    #: Whether the SuperFX held the ROM bus with the 65816 in ROM, which
    #: then reads fixed values (``docs/yi/superfx.md``).
    rom_held: bool = False
    label: str = ""
    label_offset: int = 0
    #: The patch whose statement emitted the bytes at :attr:`address`, by
    #: its file's name, and that statement's line; ``""`` and 0 for the
    #: game's own bytes and for RAM.
    patch: str = ""
    patch_line: int = 0
    #: What the editor was doing when the cartridge stopped.
    during: str = ""

    @property
    def where(self) -> str:
        """The 65816's address, ``$BB:AAAA``, with its label when it has
        one."""
        if not self.label:
            return bus_address(self.address)
        offset = f"+{_hex(self.label_offset)}" if self.label_offset else ""
        return f"{bus_address(self.address)} ({self.label}{offset})"

    @property
    def place(self) -> int:
        """The address the report is about: the SuperFX's program counter
        for a cause of its own, else the 65816's."""
        if self.cause in SUPERFX_CAUSES:
            return self.superfx.pc
        return self.address

    @property
    def headline(self) -> str:
        if self.cause == HANG:
            return f"hang at {self.where}"
        if self.cause == SUPERFX_RUNNING:
            return f"SuperFX still running at {self.superfx.where}"
        if self.cause in GUARDED:
            return f"{self._processor} {GUARDED[self.cause]} at {self._guarded_at}"
        if self.signature is None:
            return f"{self.cause} at {self.where}"
        return f"{self.cause} {_hex(self.signature)} at {self.where}"

    @property
    def _processor(self) -> str:
        return "SuperFX" if self.cause in SUPERFX_CAUSES else "65816"

    @property
    def _guarded_at(self) -> str:
        if self.access is not None and self.cause in (SUPERFX_WRITE, SUPERFX_READ):
            return bus_address(self.access)
        if self.cause in SUPERFX_CAUSES:
            return self.superfx.where
        return self.where

    @property
    def title(self) -> str:
        """The headline as a sentence."""
        if self.cause == HANG:
            return f"The game hung at {self.where}."
        if self.cause == SUPERFX_RUNNING:
            return f"The SuperFX is still running at {self.superfx.where}."
        if self.cause in GUARDED:
            return f"The {self.headline}."
        return f"The cartridge reached {self.headline}."

    @property
    def implicates_superfx(self) -> bool:
        """Whether the SuperFX had a hand in it: its own cause, or running
        at the stop. Its section is open from the start then."""
        return self.cause in SUPERFX_CAUSES or bool(
            self.superfx and self.superfx.running
        )

    def flags(self) -> str:
        """The status byte as letters, set ones in upper case."""
        return "".join(
            letter if self.ps & (0x80 >> bit) else letter.lower()
            for bit, letter in enumerate(STATUS_FLAGS)
        )

    @property
    def stack_note(self) -> str:
        """Which way the stack pointer has left its page, if it has."""
        low, high = STACK_PAGE
        if self.sp < low:
            return f"below {_hex(low, 4)}: the stack has run out of its page"
        if self.sp >= high:
            return "at the top of its page: nothing is pushed"
        return ""

    def registers(self) -> list[str]:
        return [
            f"A  {_hex(self.a, 4)}   X  {_hex(self.x, 4)}   Y  {_hex(self.y, 4)}",
            f"D  {_hex(self.d, 4)}   B  {_hex(self.db)}     S  {_hex(self.sp, 4)}",
            f"P  {_hex(self.ps)}  {self.flags()}"
            + ("  (emulation mode)" if self.emulation else ""),
        ]

    def game(self) -> list[str]:
        place = f"world {self.world}, map slot {_hex(self.slot)}"
        return [f"Game mode  {_hex(self.game_mode)}   {place}"]

    def patch_note(self) -> str:
        """Which patch's line it is, when it is one's."""
        if not self.patch:
            return ""
        return f"In patch {self.patch}, line {self.patch_line}."

    def cause_note(self) -> str:
        """What stopped, in a sentence or two."""
        return " ".join(
            part for part in (self._what_stopped(), self._rom_note()) if part
        )

    def _what_stopped(self) -> str:
        if self.cause == HANG:
            running = self.superfx is not None and self.superfx.running
            return (
                f"The game's main loop did not complete in {self.stalled} frames "
                "while the console kept running."
                + (
                    f" The SuperFX was running at {self.superfx.where}."
                    if running
                    else ""
                )
            )
        if self.cause == SUPERFX_RUNNING:
            return (
                f"The SuperFX ran through {self.stalled} frames without stopping, "
                f"and the 65816 waits at {self.where}."
            )
        if self.cause in (SUPERFX_WRITE, SUPERFX_READ):
            return f"The instruction at {self.superfx.where} made the access."
        if self.cause == SUPERFX_EXECUTE:
            return "SuperFX code lives only in the SuperFX banks and in patches."
        if self.cause == RAM_EXECUTE:
            return "The game only runs work RAM code that it copied there itself."
        if self.cause == "STP":
            return "STP stops the 65816 until a reset."
        return f"{self.cause} ${self.signature:02X}: {SIGNATURE_MEANING}"

    def _rom_note(self) -> str:
        if not self.rom_held:
            return ""
        return (
            "The SuperFX held the ROM bus, so the 65816 read fixed values "
            "there and not the cartridge's bytes."
        )

    def calls_heading(self) -> str:
        return f"Calls ({len(self.calls)}, innermost last)"

    def stack_heading(self) -> str:
        if not self.stack:
            return f"Stack: empty, {self.stack_note}"
        end = self.stack_at + len(self.stack) - 1
        span = f"Stack {_hex(self.stack_at, 4)}-{_hex(end, 4)} ({len(self.stack)} bytes"
        span += ")" if self.stack_complete else ", cut short)"
        note = self.stack_note
        return f"{span}: {note}" if note else span

    def stack_rows(self, per_row: int = 8) -> list[str]:
        return [
            f"{_hex(self.stack_at + start, 4)}: "
            + " ".join(f"{byte:02X}" for byte in self.stack[start : start + per_row])
            for start in range(0, len(self.stack), per_row)
        ]

    def as_text(self) -> str:
        """The whole report, for Copy."""
        lines = [self.title]
        if self.during:
            lines.append(f"While {self.during}")
        if self.patch:
            lines.append(self.patch_note())
        lines += [self.cause_note(), "", *self.registers(), "", *self.game()]
        if self.calls:
            lines += ["", self.calls_heading()]
            lines += [f"  {call.as_text()}" for call in self.calls]
        lines += ["", self.stack_heading()]
        lines += [f"  {row}" for row in self.stack_rows()]
        if self.superfx is not None:
            lines += ["", self.superfx.heading()]
            lines += [f"  {row}" for row in self.superfx.lines()]
            if self.superfx.trace:
                lines += ["", self.superfx.trace_heading()]
                lines += [f"  {line.as_text()}" for line in self.superfx.trace]
        return "\n".join(lines)

    # -- the pipe -------------------------------------------------------------

    def as_dict(self) -> dict[str, Any]:
        fields = dict(vars(self))
        fields["stack"] = self.stack.hex()
        fields["calls"] = [vars(call) for call in self.calls]
        if self.superfx is not None:
            fields["superfx"] = self.superfx.as_dict()
        return fields

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CrashReport:
        superfx = data["superfx"]
        if superfx is not None:
            superfx = SuperFX.from_dict(superfx)
        return cls(
            **{
                **data,
                "stack": bytes.fromhex(data["stack"]),
                "calls": tuple(Call(**call) for call in data["calls"]),
                "superfx": superfx,
            }
        )

    def about(self, during: str) -> CrashReport:
        return replace(self, during=during)


#: The game's code that runs from work RAM: the label it is copied from,
#: the label past its end or its length, the work RAM offset the label's
#: byte lands at, and how many bytes from the label the copy skips. The main
#: block lands where ``!RAM_YI_Global_MainRAMCodeBlock`` puts it, its own
#: offset in bank ``$7E``; ``CODE_008062``'s loop copies the interrupt
#: trampolines' 16 bytes after the label to ``$0101``
#: (``docs/yi/engine-core.md``).
RAM_CODE = (
    ("YI_MainRAMCodeBlock", "ROMBANK00_END", None, 0),
    ("YI_ROMHeaderVectorRAMCodeBlock", 16, 0x0100, 1),
)
#: Work RAM's bank, and the low 8 KB the 65816's system banks mirror.
WRAM_BANK = 0x7E
LOW_MIRROR = 0x2000


def ram_code(symbols: SymbolTable) -> tuple[tuple[int, int, int], ...]:
    """The game's RAM code as ``(work RAM offset, length, ROM origin)``."""
    found = []
    for label, end, lands, skipped in RAM_CODE:
        origin = symbols.names[label] + skipped
        length = end if isinstance(end, int) else symbols.names[end] - origin
        start = (origin & 0xFFFF) if lands is None else lands + skipped
        found.append((start, length, origin))
    return tuple(found)


def _work_ram(address: int) -> int | None:
    """The work RAM offset the 65816 reaches at ``address``, or ``None``."""
    bank, offset = address >> 16, address & 0xFFFF
    if bank in (WRAM_BANK, WRAM_BANK + 1):
        return (bank - WRAM_BANK) << 16 | offset
    if (bank & 0x7F) < 0x40 and offset < LOW_MIRROR:
        return offset
    return None


def _origin(symbols: SymbolTable, address: int) -> int:
    """Where the code at ``address`` was copied from, when it is the game's
    RAM code; else ``address``."""
    offset = _work_ram(address)
    if offset is None:
        return address
    for start, length, origin in ram_code(symbols):
        if start <= offset < start + length:
            return origin + offset - start
    return address


def superfx_rom(pc: int) -> int:
    """The SuperFX's ``pc`` as the symbol files place it: banks ``$00-$3F``
    show their 32 KB at ``$0000`` as well as at ``$8000``."""
    if pc >> 16 < 0x40 and pc & 0xFFFF < 0x8000:
        return pc | 0x8000
    return pc


def _label(symbols: SymbolTable, address: int) -> tuple[str, int] | None:
    found = symbols.label_at(_origin(symbols, address), names_a_place)
    if found is None or found.offset > LABEL_REACH:
        return None
    return found.name, found.offset


def _call_label(symbols: SymbolTable, address: int) -> str:
    found = _label(symbols, address)
    if found is None:
        return ""
    name, offset = found
    return f"{name}+{_hex(offset)}" if offset else name


def _superfx_named(superfx: SuperFX, symbols: SymbolTable) -> SuperFX:
    trace = tuple(
        replace(line, label=_call_label(symbols, superfx_rom(line.pc)))
        for line in superfx.trace
    )
    superfx = replace(superfx, trace=trace)
    if superfx.in_ram:
        return superfx
    found = _label(symbols, superfx_rom(superfx.pc))
    if found is None:
        return superfx
    return replace(superfx, label=found[0], label_offset=found[1])


def named(report: CrashReport, symbols: SymbolTable) -> CrashReport:
    """``report`` with the labels its addresses are in, from ``symbols``:
    the nearest place-naming label at or below each in its bank, within
    :data:`LABEL_REACH`; none past it. The game's RAM code is named after
    where it was copied from, and the SuperFX's addresses as its bus
    mirrors them."""
    found = _label(symbols, report.address)
    calls = tuple(
        replace(
            call,
            source_label=_call_label(symbols, call.source),
            target_label=_call_label(symbols, call.target),
        )
        for call in report.calls
    )
    superfx = report.superfx and _superfx_named(report.superfx, symbols)
    place = report.place
    if report.cause in SUPERFX_CAUSES:
        place = superfx_rom(place)
    patch, line = _patch_at(symbols, _origin(symbols, place))
    report = replace(report, calls=calls, patch=patch, patch_line=line, superfx=superfx)
    if found is None:
        return report
    return replace(report, label=found[0], label_offset=found[1])


def _patch_at(symbols: SymbolTable, address: int) -> tuple[str, int]:
    """The patch file and line of the statement that emitted ``address``:
    the nearest one at or below it within :data:`STATEMENT_REACH`, when it
    is in the build's patch directory (``docs/yi/patches.md``, the
    conflicts' attribution); ``("", 0)`` else."""
    for back in range(STATEMENT_REACH):
        found = symbols.lines.get(address - back)
        if found is None:
            continue
        path, line = found
        folder, _, name = path.rpartition("/")
        if folder.rpartition("/")[2] != GENERATED_DIR or not name.endswith(SUFFIX):
            return "", 0
        return name, line
    return "", 0


def named_from(report: CrashReport, rom: Path) -> CrashReport:
    """:func:`named` from the symbol files a build left beside ``rom``."""
    return named(report, _symbols_beside(rom))


def superfx_named_from(superfx: SuperFX, rom: Path) -> SuperFX:
    """``superfx`` named as :func:`named_from` names a report's."""
    return _superfx_named(superfx, _symbols_beside(rom))


def _symbols_beside(rom: Path) -> SymbolTable:
    files = symbol_files(rom)
    return _symbols(rom, tuple(f.stat().st_mtime_ns for f in files))


@lru_cache(maxsize=1)
def _symbols(rom: Path, stamps: tuple[int, ...]) -> SymbolTable:
    """The labels beside ``rom`` as built when its symbol files had
    ``stamps``: read once per build, since they are megabytes, and only the
    latest build's kept."""
    return rom_map.symbols_beside(rom)


class Shown:
    """Which addresses a window was shown for: a render repeats what it
    met on every redraw, so a window is shown once per address until the
    ROM is opened again (:meth:`clear`)."""

    def __init__(self) -> None:
        self._addresses: set[int] = set()

    def first(self, report: CrashReport) -> bool:
        """Whether ``report`` is the first at its place; it is noted."""
        if report.place in self._addresses:
            return False
        self._addresses.add(report.place)
        return True

    def clear(self) -> None:
        self._addresses.clear()
