"""The memory map as named in the source: every ``!define`` that names an address.

RAM, cart SRAM and the hardware registers have no labels in a symbol file; the
source names them with defines -- ``!RAM_YI_Global_FrameCounterLo = $000030``
-- under ``YI/Memory/`` and ``Global/HardwareRegisters/``. This evaluates them
as asar would and answers both ways: a define's address, and what is at an
address.

**Addresses are compared in one canonical spelling** (:func:`canonical`),
because the same byte has several: the WRAM low mirror (``$0394`` and
``$7E0394``), and the SuperFX's RAM bank (``$70:00AC``) which the 65816 reaches
through the ``$6000-$7FFF`` window (``$60AC``).
"""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from yi_tools import asm_expr
from yi_tools.asm_expr import ExpressionError

#: The files whose defines name memory, relative to the source root. A
#: directory means every ``.asm`` in it.
MEMORY_SOURCES = (
    "YI/Memory",
    "Global/HardwareRegisters/SNES.asm",
    "Global/HardwareRegisters/SuperFX_(SNES).asm",
)
#: Defines the memory files use but do not set: the cartridge's memory map,
#: which the build selects for the SuperFX mapper.
SUPPORT_SOURCES = ("Global/MemoryMap/SuperFXROM_Memory_Map.asm",)
#: What a define in those files is called when it names an address. The
#: register files also define each register's bit fields, which are values.
MEMORY_PREFIXES = ("RAM_", "EXRAM_", "REGISTER_")

#: Work RAM's first bank, whose first ``LOW_MIRROR`` bytes banks ``$00-$3F``
#: and ``$80-$BF`` mirror below that offset.
WRAM_BANK = 0x7E
LOW_MIRROR = 0x2000
#: The GSU's RAM bank, cart SRAM, which the 65816 also sees at ``$6000-$7FFF``.
GSU_RAM_BANK = 0x70
GSU_WINDOW = 0x6000

_DEFINE = re.compile(r"^\s*!([A-Za-z_]\w*)\s*#?=\s*(.+?)\s*$")


def canonical(addr: int) -> int:
    """The one spelling of the byte ``addr`` names.

    In banks ``$00-$3F`` and ``$80-$BF``: below ``$2000`` is the WRAM low
    mirror, spelled ``$7E``; ``$6000-$7FFF`` is the window onto the GSU's RAM
    bank, spelled ``$70``; the registers between are spelled in bank ``$00``.
    Every other address is its own spelling.
    """
    bank, offset = addr >> 16, addr & 0xFFFF
    if bank < 0x40 or 0x80 <= bank < 0xC0:
        if offset < LOW_MIRROR:
            return (WRAM_BANK << 16) | offset
        if offset < GSU_WINDOW:
            return offset
        if offset < 0x8000:
            return (GSU_RAM_BANK << 16) | (offset - GSU_WINDOW)
    return addr


def evaluate(
    text: str,
    defines: Mapping[str, int],
    labels: Mapping[str, int] | None = None,
) -> int:
    """The value of the asar expression ``text`` over ``!defines`` and
    ``labels`` (:mod:`yi_tools.asm_expr`); :class:`ExpressionError` for a
    name not among them, or an expression it cannot rule on."""
    found = labels or {}

    def resolve(name: str) -> int | None:
        if name.startswith("!"):
            return defines.get(name[1:])
        return found.get(name)

    return asm_expr.evaluate(text, resolve, strict=True)


@dataclass(frozen=True)
class MemoryDefine:
    #: Without the leading ``!``.
    name: str
    #: The value as asar computes it, or ``None`` when it cannot be evaluated.
    addr: int | None
    #: Source-root-relative path, forward slashes.
    file: str
    line: int


@dataclass
class MemoryMap:
    defines: dict[str, MemoryDefine] = field(default_factory=dict)
    #: Canonical address -> the defines there, in source order.
    by_addr: dict[int, list[str]] = field(default_factory=dict)
    _sorted: list[int] = field(default_factory=list)

    @classmethod
    def from_defines(cls, defines: dict[str, MemoryDefine]) -> MemoryMap:
        """The map of ``defines``, in source order, indexed by address."""
        out = cls(defines=defines)
        for define in defines.values():
            if define.addr is not None:
                out.by_addr.setdefault(canonical(define.addr), []).append(define.name)
        out._sorted = sorted(out.by_addr)
        return out

    def address_of(self, name: str) -> int | None:
        """The address ``!name`` (with or without the ``!``) evaluates to."""
        found = self.defines.get(name.removeprefix("!"))
        return None if found is None else found.addr

    def at(self, addr: int) -> tuple[list[str], int] | None:
        """The defines at ``addr``, or at the nearest address below it in the
        same bank, with the distance; ``None`` when the bank has none below."""
        key = canonical(addr)
        idx = bisect_right(self._sorted, key)
        if not idx or self._sorted[idx - 1] >> 16 != key >> 16:
            return None
        base = self._sorted[idx - 1]
        return self.by_addr[base], key - base


def define_files(src_dir: Path, sources: tuple[str, ...]) -> list[Path]:
    out: list[Path] = []
    for rel in sources:
        path = src_dir / rel
        if path.is_dir():
            out += sorted(p for p in path.iterdir() if p.suffix == ".asm")
        else:
            out.append(path)
    return out


def _read_defines(
    src_dir: Path, sources: tuple[str, ...]
) -> list[tuple[str, str, str, int]]:
    """``(name, text, file, line)`` per define of ``sources``, in source
    order. The files are read on threads: on a slow file system (a WSL
    mount of a Windows drive) opening each costs more than parsing it."""
    with ThreadPoolExecutor() as pool:
        files = pool.map(
            lambda p: _file_defines(p, src_dir), define_files(src_dir, sources)
        )
        return [define for found in files for define in found]


def _file_defines(path: Path, src_dir: Path) -> list[tuple[str, str, str, int]]:
    rel = path.relative_to(src_dir).as_posix()
    out = []
    for number, raw in enumerate(path.read_text(encoding="latin-1").split("\n"), 1):
        code = raw.split(";", 1)[0]
        m = _DEFINE.match(code)
        if m and not m.group(2).startswith('"'):
            out.append((m.group(1), m.group(2), rel, number))
    return out


def memory_map(
    src_dir: Path,
    labels: Mapping[str, int] | None = None,
    sources: tuple[str, ...] = MEMORY_SOURCES,
) -> MemoryMap:
    """Every memory define of ``sources`` under ``src_dir``, evaluated.

    ``labels`` resolves the defines written relative to a label -- the routines
    the reset copies into WRAM are named ``(YI_VBlankRt-YI_MainRAMCodeBlock)+...``
    -- and comes from the target's symbol file, so those are per target.
    Without it they are left unevaluated.
    """
    support = _read_defines(src_dir, SUPPORT_SOURCES)
    memory = _read_defines(src_dir, sources)
    values: dict[str, int] = {}
    pending = support + memory
    # A define may be written before the one it is relative to is set.
    while pending:
        left = []
        for entry in pending:
            try:
                values.setdefault(entry[0], evaluate(entry[1], values, labels))
            except ExpressionError:
                left.append(entry)
        if len(left) == len(pending):
            break
        pending = left
    defines: dict[str, MemoryDefine] = {}
    for name, _text, rel, line in memory:
        if name not in defines and name.startswith(MEMORY_PREFIXES):
            defines[name] = MemoryDefine(name, values.get(name), rel, line)
    return MemoryMap.from_defines(defines)
