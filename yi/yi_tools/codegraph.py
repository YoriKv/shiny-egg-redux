"""A call graph and memory-access index over the source, for one target.

Grep answers "who calls X" and "what writes Y" with every comment and every
label that merely contains the name. This answers them from the opcodes, for
the target a symbol-emitting build assembled (:mod:`yi_tools.symbols`).

**A node is a label the symbol files carry**, with its address and the line
that declares it. Labels are grouped into routines the way the source is
written: a label continues the routine above it when control falls through
into it, when it shares an address, or when a branch inside the routine
targets it; a return, an unconditional jump, a SuperFX write to ``R15`` or a
data directive ends one. Each label is credited with what the lines from its
declaration to the end of its routine do:

* **calls** -- ``JSL``/``JSR`` to a label, and ``JML``/``JMP`` and the
  SuperFX's ``IWT R15, #label`` to one outside the routine (inside it, they
  are its control flow), and the table a SuperFX ``TO R15 : ADD R15`` jumps
  into (:func:`inline_tables`). A SuperFX jump after ``FROM R15`` saved the
  return address does not end the routine (:func:`saves_return`);
* **refs** -- every other label an operand names: ``LDA.w #FXCODE_0A8000``
  before a ``JSL`` through the SuperFX trampoline, a ``dw`` table's entries;
* **reads / writes / rmw** -- memory, by the ``!define`` an operand names and by
  the address it evaluates to (:func:`~yi_tools.symbols_memory.canonical`). An
  indirect operand (``STA [$00],y``) is a read of the pointer, never a write of
  it. On the SuperFX, ``LM``/``SM`` and their short forms, and ``LDW``/``STW``
  and friends through a register an ``IWT``/``IBT`` constant reached
  (:func:`track_gsu_indirect`).

A label declared inside asar's ``namespace`` is read under the name the symbol
files give it (:func:`in_namespace`).

**Only what this target assembled is read.** The addr-to-line mapping of the
symbol files says which lines emitted bytes, so an ``if`` arm that emitted
nothing while its sibling did is skipped -- labels declared in both arms of a
version conditional resolve to the one that assembled.

The graph is cached beside the symbol files (:func:`cache_path`), keyed on
their contents.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from bisect import bisect_right
from collections.abc import Callable, Iterable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from yi_tools import asm_lex
from yi_tools.build import output_path
from yi_tools.codegraph_gsu import (
    BRANCH_OPS,
    DATA_DIRECTIVES,
    HEX_ONLY,
    SPLIT_DUAL,
    GsuAccess,
    reg,
    track_gsu_indirect,
)
from yi_tools.paths import BUILD_DIR, GAME_FOLDER, GLOBAL_FOLDER, SRC_DIR
from yi_tools.symbols import (
    SUPERFX_FOLDER,
    SymbolFile,
    SymbolTable,
    load_symbol_file,
    preferred,
    superfx_on_bus,
)
from yi_tools.symbols_memory import (
    GSU_RAM_BANK,
    GSU_WINDOW,
    LOW_MIRROR,
    MEMORY_SOURCES,
    SUPPORT_SOURCES,
    WRAM_BANK,
    ExpressionError,
    MemoryDefine,
    MemoryMap,
    canonical,
    define_files,
    evaluate,
    memory_map,
)

#: The modules that decide what a graph holds: the cache is keyed on their
#: bytes, so a change to the analysis or to how a symbol file is read rebuilds
#: it with no version to remember.
ANALYSIS_MODULES = (
    "asm_expr",
    "codegraph",
    "codegraph_gsu",
    "symbols",
    "symbols_memory",
)

#: Under the source root, the folders scanned and the ones skipped: the SPC700
#: programs are assembled into blobs with no symbol file.
SCAN_FOLDERS = (GAME_FOLDER, GLOBAL_FOLDER)
SKIP_FOLDERS = (f"{GAME_FOLDER}/SPC700",)

CALL_OPS = frozenset("JSL JSR JML JMP".split())
READ_OPS = frozenset("LDA LDX LDY CMP CPX CPY BIT AND ORA EOR ADC SBC PEI".split())
WRITE_OPS = frozenset("STA STX STY STZ".split())
RMW_OPS = frozenset("INC DEC ASL LSR ROL ROR TSB TRB".split())
NO_FALLTHROUGH = frozenset("RTS RTL RTI JMP JML BRA BRL".split())
#: Directives that end a routine: the bytes after them are not code.
FLOW_BREAK_DIRECTIVES = DATA_DIRECTIVES | {"INCBIN", "ORG"}
#: Every mnemonic of the two CPUs. A line starting with one emits bytes, which
#: is what decides whether an ``if`` arm the build did not map was skipped.
INSTRUCTIONS = frozenset(
    "ADC AND ASL BCC BCS BEQ BIT BMI BNE BPL BRA BRK BRL BVC BVS CLC CLD CLI CLV "
    "CMP COP CPX CPY DEC DEX DEY EOR INC INX INY JML JMP JSL JSR LDA LDX LDY LSR "
    "MVN MVP NOP ORA PEA PEI PER PHA PHB PHD PHK PHP PHX PHY PLA PLB PLD PLP PLX "
    "PLY REP ROL ROR RTI RTL RTS SBC SEC SED SEI SEP STA STP STX STY STZ TAX TAY "
    "TCD TCS TDC TRB TSB TSC TSX TXA TXS TXY TYA TYX WAI WDM XBA XCE "
    "ADD ALT1 ALT2 ALT3 ASR BGE BIC BLT CACHE CMODE COLOR DIV2 FMULT FROM GETB "
    "GETBH GETBL GETBS GETC HIB IBT IWT LDB LDW LEA LINK LJMP LM LMS LMULT LOB "
    "LOOP MERGE MOVE MOVES MULT NOT OR PLOT RAMB ROMB RPIX SBK SEX SM SMS STB STOP "
    "STW SUB SWAP TO UMULT WITH XOR".split()
)

_LABEL_LINE = re.compile(r"^([A-Za-z_]\w*)\s*:(?!:)\s*(.*)$")
_OP = re.compile(r"^([A-Za-z][A-Za-z0-9]*)(?:\.([bwlBWL]))?(?:\s+(.*))?$")
_IDENT = re.compile(r"(?<![!\w.$])([A-Za-z_][\w.]*)")
_DEFINE_REF = re.compile(r"!([A-Za-z_]\w*)")
_INDEX = re.compile(r",\s*[xysXYS]\s*$")
_PAREN = re.compile(r"\((.*)\)")
_CONDITIONAL = re.compile(r"^(if|elseif|else|endif)\b", re.IGNORECASE)
_NAMESPACE = re.compile(r"^\s*namespace\s+(\w+)\s*$", re.IGNORECASE)
_SAVE_PC = re.compile(r"\bFROM\s+R15\b", re.IGNORECASE)
_TO_R15 = re.compile(r"^TO\s+R15$", re.IGNORECASE)
_ADD_R15 = re.compile(r"^ADD\s+R15\b", re.IGNORECASE)


def is_memory(addr: int) -> bool:
    """Whether a canonical address is RAM, cart SRAM or a register, rather
    than ROM -- the addresses the access index keeps."""
    bank = addr >> 16
    return GSU_RAM_BANK <= bank <= 0x7F or (
        bank == 0 and LOW_MIRROR <= addr < GSU_WINDOW
    )


# --------------------------------------------------------------------------
# The record


@dataclass
class Label:
    name: str
    addr: int
    #: Source-root-relative file and the declaration's line, or ``None`` for a
    #: label no scanned line declares (``FXCODE_*``, set by a macro).
    file: str | None = None
    line: int | None = None
    #: Last line of the routine the label opens or continues.
    end: int | None = None
    #: Whether any instruction (not only data) follows it in its routine.
    code: bool = False
    calls: list[str] = field(default_factory=list)
    called_by: list[str] = field(default_factory=list)
    refs: list[str] = field(default_factory=list)
    referenced_by: list[str] = field(default_factory=list)
    #: Define names, without ``!``.
    reads: list[str] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    rmw: list[str] = field(default_factory=list)
    #: Canonical memory addresses.
    reads_at: list[int] = field(default_factory=list)
    writes_at: list[int] = field(default_factory=list)
    rmw_at: list[int] = field(default_factory=list)

    @property
    def where(self) -> str:
        return f"{self.file}:{self.line}" if self.file else ""


_LIST_FIELDS = (
    "calls",
    "called_by",
    "refs",
    "referenced_by",
    "reads",
    "writes",
    "rmw",
    "reads_at",
    "writes_at",
    "rmw_at",
)


@dataclass
class CodeGraph:
    version: str
    labels: dict[str, Label] = field(default_factory=dict)
    #: Address -> every label there, sorted.
    by_addr: dict[int, list[str]] = field(default_factory=dict)
    defines: dict[str, MemoryDefine] = field(default_factory=dict)
    #: Canonical address -> the labels whose routines access it that way.
    readers: dict[int, list[str]] = field(default_factory=dict)
    writers: dict[int, list[str]] = field(default_factory=dict)
    rmw_by: dict[int, list[str]] = field(default_factory=dict)
    #: Call operands that look like labels but are in neither symbol file.
    unresolved: list[str] = field(default_factory=list)
    files: int = 0
    _memory: MemoryMap | None = field(
        default=None, init=False, repr=False, compare=False
    )

    def memory(self) -> MemoryMap:
        """:attr:`defines` as a map, made on the first call: the defines are
        set when the graph is built or loaded, and never changed after."""
        if self._memory is None:
            self._memory = MemoryMap.from_defines(self.defines)
        return self._memory

    def declaration(self, name: str) -> Label:
        """Label ``name``, or for one no line declares (``FXCODE_*``) the
        alias at its address that has a declaration, if any."""
        rec = self.labels[name]
        if rec.file:
            return rec
        declared = [n for n in self.by_addr[rec.addr] if self.labels[n].file]
        return self.labels[preferred(declared)] if declared else rec

    def accessors(self, addr: int) -> dict[str, list[str]]:
        """``read``, ``write`` and ``rmw`` -> the labels accessing ``addr``."""
        key = canonical(addr)
        return {
            "read": self.readers.get(key, []),
            "write": self.writers.get(key, []),
            "rmw": self.rmw_by.get(key, []),
        }

    def to_json(self) -> dict:
        labels = {}
        for name, rec in self.labels.items():
            row: dict = {"a": rec.addr}
            if rec.file:
                row["f"], row["l"], row["e"] = rec.file, rec.line, rec.end
            if rec.code:
                row["c"] = 1
            for key in _LIST_FIELDS:
                if value := getattr(rec, key):
                    row[key] = value
            labels[name] = row
        return {
            "version": self.version,
            "labels": labels,
            "defines": {n: [d.addr, d.file, d.line] for n, d in self.defines.items()},
            "unresolved": self.unresolved,
            "files": self.files,
        }

    @classmethod
    def from_json(cls, data: dict) -> CodeGraph:
        g = cls(
            version=data["version"], unresolved=data["unresolved"], files=data["files"]
        )
        for name, row in data["labels"].items():
            rec = Label(
                name,
                row["a"],
                row.get("f"),
                row.get("l"),
                row.get("e"),
                bool(row.get("c")),
            )
            for key in _LIST_FIELDS:
                if key in row:
                    setattr(rec, key, row[key])
            g.labels[name] = rec
        g.defines = {
            n: MemoryDefine(n, a, f, ln) for n, (a, f, ln) in data["defines"].items()
        }
        g.index()
        return g

    def index(self) -> None:
        """Derive :attr:`by_addr` and the access index from the labels."""
        self.by_addr = {}
        indexes: dict[str, dict[int, set[str]]] = {"r": {}, "w": {}, "m": {}}
        for name, rec in self.labels.items():
            self.by_addr.setdefault(rec.addr, []).append(name)
            for kind, addrs in (
                ("r", rec.reads_at),
                ("w", rec.writes_at),
                ("m", rec.rmw_at),
            ):
                for a in addrs:
                    indexes[kind].setdefault(a, set()).add(name)
        for names in self.by_addr.values():
            names.sort()
        self.readers = {a: sorted(n) for a, n in indexes["r"].items()}
        self.writers = {a: sorted(n) for a, n in indexes["w"].items()}
        self.rmw_by = {a: sorted(n) for a, n in indexes["m"].items()}


# --------------------------------------------------------------------------
# Lexing


def first_word(body: str) -> str:
    m = _OP.match(body)
    return m.group(1).upper() if m else ""


def emits_bytes(body: str) -> bool:
    word = first_word(body)
    return word in INSTRUCTIONS or word in DATA_DIRECTIVES


def live_lines(codes: list[str], mapped: set[int]) -> list[bool]:
    """Per 1-based line (index 0 unused), whether the target assembled it.

    An ``if``/``elseif``/``else`` arm is skipped when it emits bytes but none
    of its lines are in the build's addr-to-line mapping, or when a sibling arm
    has mapped lines and it has none. Everything else is kept, including the
    whole of a file the mapping never mentions.
    """
    n = len(codes)
    live = [True] * (n + 1)
    if not mapped:
        return live
    mapped_before = [0] * (n + 2)
    emitting_before = [0] * (n + 2)
    for i in range(1, n + 1):
        mapped_before[i + 1] = mapped_before[i] + (i in mapped)
        emitting_before[i + 1] = emitting_before[i] + emits_bytes(codes[i - 1].strip())

    def count(prefix: list[int], start: int, end: int) -> int:
        """Lines strictly between ``start`` and ``end``."""
        return prefix[end] - prefix[start + 1] if end > start + 1 else 0

    #: Open chains: each a list of arm starts.
    stack: list[list[int]] = []
    chains: list[list[tuple[int, int]]] = []
    for i, code in enumerate(codes, 1):
        m = _CONDITIONAL.match(code.strip())
        if not m:
            continue
        word = m.group(1).lower()
        if word == "if":
            stack.append([i])
        elif not stack:
            continue
        elif word in ("elseif", "else"):
            stack[-1].append(i)
        else:
            starts = stack.pop()
            ends = starts[1:] + [i]
            chains.append(list(zip(starts, ends, strict=True)))
    for arms in chains:
        has = [count(mapped_before, s, e) > 0 for s, e in arms]
        for (s, e), arm_mapped in zip(arms, has, strict=True):
            emitting = count(emitting_before, s, e) > 0
            if not arm_mapped and (any(has) or emitting):
                for j in range(s, e):
                    live[j] = False
    return live


# --------------------------------------------------------------------------
# One line's facts


def is_control_transfer(body: str) -> bool:
    """An unconditional transfer in SuperFX idiom: a write to ``R15`` (the PC),
    ``JMP``/``LJMP Rn``, or ``STOP``. A dual-issue ``X : Y`` is judged by X."""
    if re.match(r"^(MOVE|IWT|LM|LMS|TO|WITH)\s+R15\b", body, re.IGNORECASE):
        return True
    if re.match(r"^L?JMP\s+R\d+\b", body, re.IGNORECASE):
        return True
    return bool(re.match(r"^STOP\b", body, re.IGNORECASE))


@dataclass
class Facts:
    calls: set[str] = field(default_factory=set)
    #: ``JMP``/``JML`` and ``IWT R15`` targets: calls unless inside the routine.
    jumps: set[str] = field(default_factory=set)
    refs: set[str] = field(default_factory=set)
    reads: set[str] = field(default_factory=set)
    writes: set[str] = field(default_factory=set)
    rmw: set[str] = field(default_factory=set)
    reads_at: set[int] = field(default_factory=set)
    writes_at: set[int] = field(default_factory=set)
    rmw_at: set[int] = field(default_factory=set)
    code: bool = False

    def add(self, kind: str, names: Iterable[str], addrs: Iterable[int]) -> None:
        """Credit an access of ``kind`` (``r``, ``w`` or ``m``) to ``names``
        and ``addrs``."""
        if kind == "r":
            self.reads.update(names)
            self.reads_at.update(addrs)
        elif kind == "w":
            self.writes.update(names)
            self.writes_at.update(addrs)
        elif kind == "m":
            self.rmw.update(names)
            self.rmw_at.update(addrs)
        else:
            raise ValueError(f"no access kind {kind!r}")

    def update(self, other: Facts) -> None:
        self.calls |= other.calls
        self.jumps |= other.jumps
        self.refs |= other.refs
        self.reads |= other.reads
        self.writes |= other.writes
        self.rmw |= other.rmw
        self.reads_at |= other.reads_at
        self.writes_at |= other.writes_at
        self.rmw_at |= other.rmw_at
        self.code = self.code or other.code

    def copy(self) -> Facts:
        out = Facts()
        out.update(self)
        return out


class _Analyser:
    """Turns instruction lines into :class:`Facts` against one target's
    labels and memory map."""

    def __init__(self, names: dict[str, int], memory: MemoryMap) -> None:
        self.names = names
        self.memory = memory
        self.values = {
            n: d.addr for n, d in memory.defines.items() if d.addr is not None
        }
        self.unresolved: set[str] = set()
        self._cache: dict[tuple[str, str], tuple[list[int], list[str], bool]] = {}

    def _define_names(self, addrs: Iterable[int]) -> set[str]:
        out: set[str] = set()
        for a in addrs:
            out.update(self.memory.by_addr.get(a, ()))
        return out

    def operand(self, operand: str, width: str) -> tuple[list[int], list[str], bool]:
        """The memory addresses a 65816 operand touches, the defines it names,
        and whether it is indirect (the address is a pointer's)."""
        key = (operand, width)
        if key in self._cache:
            return self._cache[key]
        inner = _INDEX.sub("", operand.strip())
        indirect = inner[:1] in "(["
        if indirect:
            inner = _INDEX.sub("", inner.strip("()[] \t"))
        defines = [d for d in _DEFINE_REF.findall(inner) if d in self.memory.defines]
        addrs: list[int] = []
        try:
            value = evaluate(inner, self.values, self.names)
        except ExpressionError:
            value = None
            for d in defines:
                if (a := self.memory.defines[d].addr) is not None:
                    addrs.append(canonical(a))
        if value is not None:
            literal = HEX_ONLY.match(inner.strip())
            if not literal:
                addrs = [canonical(value & 0xFFFFFF)]
            else:
                digits = len(literal.group(1))
                w = width or ("b" if digits <= 2 else "w" if digits <= 4 else "l")
                if w == "b":
                    addrs = [canonical(value & 0xFF)]
                elif w == "w":
                    # The data bank is not known here: bank $00's reading, and
                    # WRAM's unless a define names the first.
                    low = canonical(value & 0xFFFF)
                    addrs = [low]
                    if low not in self.memory.by_addr:
                        addrs = sorted({low, (WRAM_BANK << 16) | (value & 0xFFFF)})
                else:
                    addrs = [canonical(value & 0xFFFFFF)]
        addrs = [a for a in addrs if is_memory(a)]
        result = (addrs, defines, indirect)
        self._cache[key] = result
        return result

    def line(self, body: str, gsu: bool) -> Facts | None:
        if not body or body[0] in "%!":
            return None
        if gsu and SPLIT_DUAL.search(body):
            out = Facts()
            for op in SPLIT_DUAL.split(body):
                if found := self.line(op.strip(), gsu):
                    out.update(found)
            return out
        m = _OP.match(body)
        if not m:
            return None
        mnem = m.group(1).upper()
        width = (m.group(2) or "").lower()
        operand = (m.group(3) or "").strip()
        facts = Facts(code=mnem in INSTRUCTIONS)
        target: str | None = None

        def access(kind: str) -> None:
            if not operand or operand.startswith("#"):
                return
            addrs, defines, indirect = self.operand(operand, width)
            if indirect:
                kind = "r"
            facts.add(kind, set(defines) | self._define_names(addrs), addrs)

        if mnem in CALL_OPS and not gsu:
            target = self._call_target(operand)
            if target:
                (facts.jumps if mnem in ("JMP", "JML") else facts.calls).add(target)
            if "!" in operand or operand.startswith(("(", "[")):
                # Through a pointer or a RAM trampoline: a read of it.
                access("r")
        elif gsu and mnem == "IWT" and reg(operand.split(",")[0]) == 15:
            value = (
                operand.split(",", 1)[1].strip().lstrip("#") if "," in operand else ""
            )
            target = self._call_target(value)
            if target:
                facts.jumps.add(target)
        elif gsu and mnem in ("LM", "LMS", "SM", "SMS"):
            self._gsu_static(operand, facts, "r" if mnem in ("LM", "LMS") else "w")
        elif not gsu and mnem in READ_OPS:
            access("r")
        elif not gsu and mnem in WRITE_OPS:
            access("w")
        elif not gsu and mnem in RMW_OPS:
            access("m")
        for ref in _IDENT.findall(operand):
            if ref != target and ref in self.names:
                facts.refs.add(ref)
        return facts

    def _call_target(self, operand: str) -> str | None:
        m = _IDENT.search(operand)
        if not m:
            return None
        name = m.group(1)
        if name in self.names:
            return name
        if re.match(r"^(CODE|DATA|ADDR|UNK|FXCODE|FXDATA|YI)_", name):
            self.unresolved.add(name)
        return None

    def _gsu_static(self, operand: str, facts: Facts, kind: str) -> None:
        m = _PAREN.search(operand)
        if not m:
            return
        try:
            offset = evaluate(m.group(1), self.values, self.names) & 0xFFFF
        except ExpressionError:
            return
        addr = (GSU_RAM_BANK << 16) | offset
        names = self._define_names([addr]) | {
            d for d in _DEFINE_REF.findall(m.group(1)) if d in self.memory.defines
        }
        facts.add(kind, names, [addr])

    def gsu_indirect(self, accesses: list[GsuAccess]) -> Facts:
        out = Facts()
        for acc in accesses:
            addr = (GSU_RAM_BANK << 16) | acc.addr
            out.add(acc.kind, self._define_names([addr]), [addr])
        return out


# --------------------------------------------------------------------------
# Building


def in_namespace(code: str, space: str, names: Mapping[str, int]) -> str:
    """``code`` from inside asar's ``namespace space``, with every name it
    declares or uses spelled as the symbol files do: ``Init`` is
    ``<space>_Init`` when that label exists, and a name the namespace does not
    hold is a global one, as asar resolves it."""

    def qualify(m: re.Match[str]) -> str:
        name = f"{space}_{m.group(1)}"
        return name if name in names else m.group(1)

    return _IDENT.sub(qualify, code)


def _source_files(src_dir: Path, sources: Iterable[str]) -> list[Path]:
    """The files of ``src_dir`` the graph scans, folder by folder of
    :data:`SCAN_FOLDERS`, out of ``sources``, its
    :func:`~yi_tools.symbol_build.list_sources` listing."""
    asm = [name for name in sources if name.endswith(".asm")]
    out: list[Path] = []
    for folder in SCAN_FOLDERS:
        out += sorted(
            src_dir / name
            for name in asm
            if name.startswith(folder + "/")
            and not any(name.startswith(skip + "/") for skip in SKIP_FOLDERS)
        )
    return out


def saves_return(bodies: list[str], number: int) -> bool:
    """Whether the SuperFX transfer on line ``number`` (1-based; ``bodies``
    0-based) is a call: ``FROM R15 : ADD #n : SMS (x), R0`` in the lines just
    above it keeps the address to come back to, as ``LINK`` does."""
    return any(
        _SAVE_PC.search(body) for body in bodies[max(0, number - 4) : number - 1]
    )


def _breaks_flow(bodies: list[str], start: int, stop: int) -> bool:
    """Whether control cannot fall from line ``start`` through to line ``stop``
    (1-based; ``bodies`` 0-based): a return or unconditional transfer, or a
    data directive, anywhere from ``start`` up to the line before ``stop``. A
    SuperFX transfer after its return address was saved
    (:func:`saves_return`) comes back, so it is no break."""
    for i in range(start, stop):
        body = bodies[i - 1]
        word = first_word(body)
        if word in FLOW_BREAK_DIRECTIVES or word in NO_FALLTHROUGH:
            return True
        if is_control_transfer(body) and not saves_return(bodies, i):
            return True
    return False


def inline_tables(bodies: list[str], entries: list[tuple[int, str]]) -> dict[int, str]:
    """SuperFX jumps into the bytes after them: line (1-based) -> the label
    those bytes start at. ``TO R15`` then ``ADD R15`` adds R0 to the PC, which
    lands in the table that follows, a row of ``IWT R15`` instructions spelled
    ``db $FF : dw CODE_x : NOP``. ``entries`` is the file's declared labels,
    ``(line, name)`` in line order."""
    out: dict[int, str] = {}
    lines = [number for number, _ in entries]
    for number, body in enumerate(bodies, 1):
        if not _TO_R15.match(body):
            continue
        after = next(
            (n for n in range(number + 1, len(bodies) + 1) if bodies[n - 1]), 0
        )
        if not after or not _ADD_R15.match(bodies[after - 1]):
            continue
        k = bisect_right(lines, after)
        if k < len(entries):
            out[after] = entries[k][1]
    return out


def build_graph(
    version_id: str,
    main: SymbolFile,
    superfx: SymbolFile,
    src_dir: Path,
    on_progress: Callable[[str], None] | None,
    sources: Mapping[str, float],
) -> CodeGraph:
    """The graph of ``src_dir`` as the target the two symbol files describe.
    ``sources`` is the tree's :func:`~yi_tools.symbol_build.list_sources`
    listing."""
    say = on_progress or (lambda _message: None)
    table = SymbolTable(main, superfx)
    memory = memory_map(src_dir, table.names)
    analyser = _Analyser(table.names, memory)

    # file (lower-case) -> line -> address, for both passes.
    mapped: dict[str, dict[int, int]] = {}
    for part in (main, superfx_on_bus(superfx)):
        for addr, index, line in part.lines:
            mapped.setdefault(part.files[index].lower(), {}).setdefault(line, addr)

    files = _source_files(src_dir, sources)
    say(f"code graph for {version_id}: {len(table.names)} labels, {len(files)} files")

    # Each label's declaration: the live one, and of several live, the one
    # whose next mapped line is at the label's address.
    decls: dict[str, list[tuple[str, int]]] = {}
    scanned: list[tuple[str, list[str], dict[int, list[str]], bool]] = []
    for path in files:
        rel = path.relative_to(src_dir).as_posix()
        raw = path.read_text(encoding="latin-1").split("\n")
        codes = [asm_lex.code(line).rstrip() for line in raw]
        live = live_lines(codes, set(mapped.get(rel.lower(), {})))
        bodies: list[str] = []
        labels_on: dict[int, list[str]] = {}
        space = ""
        for number, code in enumerate(codes, 1):
            if not live[number]:
                bodies.append("")
                continue
            if found := _NAMESPACE.match(code):
                space = "" if found.group(1).lower() == "off" else found.group(1)
                bodies.append("")
                continue
            if space:
                code = in_namespace(code, space, table.names)
            m = _LABEL_LINE.match(code)
            if m:
                labels_on.setdefault(number, []).append(m.group(1))
                if m.group(1) in table.names:
                    decls.setdefault(m.group(1), []).append((rel, number))
                bodies.append(m.group(2).strip())
            else:
                bodies.append(code.strip())
        scanned.append((rel, bodies, labels_on, rel.startswith(SUPERFX_FOLDER)))

    chosen: dict[str, tuple[str, int]] = {}
    for name, places in decls.items():
        if len(places) > 1:
            for rel, number in places:
                lines = mapped.get(rel.lower(), {})
                after = sorted(ln for ln in lines if ln >= number)
                if after and lines[after[0]] == table.names[name]:
                    chosen[name] = (rel, number)
                    break
        chosen.setdefault(name, places[0])

    graph = CodeGraph(version=version_id, files=len(files))
    for name, addr in table.names.items():
        graph.labels[name] = Label(name, addr)
    facts_of: dict[str, Facts] = {}
    members_of: dict[str, set[str]] = {}

    for rel, bodies, labels_on, gsu in scanned:
        entries = sorted(
            (number, name)
            for number, names in labels_on.items()
            for name in names
            if chosen.get(name) == (rel, number)
        )
        if not entries:
            continue
        branch_targets: dict[str, list[int]] = {}
        for number, body in enumerate(bodies, 1):
            if body and first_word(body) in BRANCH_OPS:
                m = _OP.match(body)
                t = _IDENT.search((m.group(3) or "") if m else "")
                if t:
                    branch_targets.setdefault(t.group(1), []).append(number)

        tables = inline_tables(bodies, entries) if gsu else {}
        blocks: list[list[tuple[int, str]]] = [[entries[0]]]
        for prev, here in zip(entries, entries[1:], strict=False):
            same = table.names[prev[1]] == table.names[here[1]]
            first = blocks[-1][0][0]
            if (
                same
                or prev[0] == here[0]
                or not _breaks_flow(bodies, prev[0], here[0])
                or any(first < ln < here[0] for ln in branch_targets.get(here[1], ()))
            ):
                blocks[-1].append(here)
            else:
                blocks.append([here])

        for bi, block in enumerate(blocks):
            start = block[0][0]
            end = blocks[bi + 1][0][0] - 1 if bi + 1 < len(blocks) else len(bodies)
            while end > start and not bodies[end - 1]:
                end -= 1
            indirect: dict[int, list[GsuAccess]] = {}
            if gsu:
                local = {
                    n: number - start
                    for number, names in labels_on.items()
                    if start <= number <= end
                    for n in names
                }
                indirect = track_gsu_indirect(
                    bodies[start - 1 : end], local, analyser.values
                )
            accum = Facts()
            starts = sorted({number for number, _ in block}, reverse=True)
            snaps: dict[int, Facts] = {}
            for number in range(end, start - 1, -1):
                found = analyser.line(bodies[number - 1], gsu)
                if found:
                    accum.update(found)
                if number in tables:
                    accum.jumps.add(tables[number])
                if number - start in indirect:
                    accum.update(analyser.gsu_indirect(indirect[number - start]))
                if starts and starts[0] == number:
                    snaps[number] = accum.copy()
                    starts.pop(0)
            members = {name for _, name in block}
            by_addr: dict[int, Facts] = {}
            for number, name in block:
                by_addr.setdefault(table.names[name], Facts()).update(snaps[number])
            for number, name in block:
                rec = graph.labels[name]
                rec.file, rec.line, rec.end = rel, number, end
                facts = by_addr[table.names[name]].copy()
                # A jump within the routine is its control flow, not a call;
                # a JSR into its own middle is one, but not to itself.
                facts.calls |= facts.jumps - members
                facts.calls -= set(table.by_addr[table.names[name]])
                members_of[name] = members
                facts_of[name] = facts

    for name, facts in facts_of.items():
        rec = graph.labels[name]
        rec.code = facts.code
        rec.calls = sorted(facts.calls)
        rec.refs = sorted(facts.refs - facts.calls - members_of[name])
        rec.reads, rec.writes, rec.rmw = (
            sorted(facts.reads),
            sorted(facts.writes),
            sorted(facts.rmw),
        )
        rec.reads_at = sorted(facts.reads_at)
        rec.writes_at = sorted(facts.writes_at)
        rec.rmw_at = sorted(facts.rmw_at)
    for name, rec in graph.labels.items():
        for callee in rec.calls:
            graph.labels[callee].called_by.append(name)
        for ref in rec.refs:
            graph.labels[ref].referenced_by.append(name)

    # Labels at one address are one place: each answers with every edge of all.
    for names in table.by_addr.values():
        if len(names) < 2:
            continue
        recs = [graph.labels[n] for n in names]
        code = any(r.code for r in recs)
        for key in _LIST_FIELDS:
            merged = sorted({x for r in recs for x in getattr(r, key)} - set(names))
            for r in recs:
                setattr(r, key, merged)
        for r in recs:
            r.code = code
    for rec in graph.labels.values():
        rec.called_by.sort()
        rec.referenced_by.sort()

    graph.defines = memory.defines
    graph.unresolved = sorted(analyser.unresolved)
    graph.index()
    return graph


# --------------------------------------------------------------------------
# Cache


def cache_path(version_id: str, output_dir: Path = BUILD_DIR) -> Path:
    rom = output_path(version_id, output_dir)
    return rom.with_name(f"{rom.stem}.graph.json")


def _inputs(src_dir: Path, sources: Mapping[str, float]) -> list[Path]:
    """Every file :func:`build_graph` reads under ``src_dir``: the scanned
    sources and the files :func:`memory_map` evaluates the defines of."""
    defines = define_files(src_dir, MEMORY_SOURCES + SUPPORT_SOURCES)
    return sorted(set(_source_files(src_dir, sources)).union(defines))


def _key(src_dir: Path, sources: Mapping[str, float], *paths: Path) -> str:
    """What the graph is built from: :data:`ANALYSIS_MODULES`, the source
    root, each file of it the build reads (its name and bytes, out of
    ``sources``, the tree's listing) and the symbol files ``paths``. The files
    are read on threads, as :func:`memory_map` does."""
    digest = hashlib.sha1(f"{src_dir.resolve()}|".encode())
    for module in ANALYSIS_MODULES:
        digest.update(Path(__file__).with_name(f"{module}.py").read_bytes())
    inputs = _inputs(src_dir, sources)
    with ThreadPoolExecutor() as pool:
        for path, data in zip(inputs, pool.map(Path.read_bytes, inputs), strict=True):
            name = path.relative_to(src_dir).as_posix()
            digest.update(f"{name}|{len(data)}|".encode())
            digest.update(data)
    for path in paths:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def load_graph(
    version_id: str,
    main_path: Path,
    superfx_path: Path,
    src_dir: Path = SRC_DIR,
    output_dir: Path = BUILD_DIR,
    on_progress: Callable[[str], None] | None = None,
    *,
    sources: Mapping[str, float],
) -> CodeGraph:
    """The target's graph from the cache, or built and cached when anything
    it is built from (:func:`_key`) has changed since. ``sources`` is
    ``src_dir``'s :func:`~yi_tools.symbol_build.list_sources` listing."""
    say = on_progress or (lambda _message: None)
    key = _key(src_dir, sources, main_path, superfx_path)
    cache = cache_path(version_id, output_dir)
    if cache.is_file():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("key") == key:
            return CodeGraph.from_json(data["graph"])
        say(f"code graph cache for {version_id} is stale -- rebuilding it")
    graph = build_graph(
        version_id,
        load_symbol_file(main_path),
        load_symbol_file(superfx_path),
        src_dir,
        on_progress,
        sources,
    )
    # Written aside and moved into place: another query may be reading it.
    fd, part = tempfile.mkstemp(prefix=f".{cache.name}.", dir=cache.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump({"key": key, "graph": graph.to_json()}, file)
    os.replace(part, cache)
    return graph
