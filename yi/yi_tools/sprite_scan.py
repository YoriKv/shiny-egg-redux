"""The source reading the sprite-ID scans stand on, on both CPUs.

:mod:`yi_tools.sprite_id_sites` (which code tests a sprite's ID) and
:mod:`yi_tools.sprite_spawn_sites` (which code gives a slot one) both read
the source tree through a :class:`Context`: the defines' values, each file's
statements, its routines and labels, and the addresses of the ID field, the
thirteen per-ID tables and the spawn entries. Here are that context and the
readers of single instructions: a 65816 statement's mnemonic and operand,
whether an operand reads the slot's ID, a ``dw`` list's entries, and one
SuperFX instruction's effect on the registers (:func:`gsu_op`), the step of
both scans' forward pass over a SuperFX routine.

Standard library only.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from yi_tools import asm_data, asm_lex, codegraph_gsu
from yi_tools.codegraph import CodeGraph
from yi_tools.custom_sprites import POINTER_TABLES, TABLES
from yi_tools.symbols import preferred
from yi_tools.symbols_memory import (
    SUPPORT_SOURCES,
    ExpressionError,
    canonical,
    evaluate,
)

#: The define of the slot's sprite ID, as the 65816 reads it.
ID_FIELD = "EXRAM_YI_Level_NorSpr_SpriteID"
#: The two halves of the GSU's 40-slot ID array (16 ambient slots, then the
#: 24 normal ones at :data:`ID_FIELD`): a read through either, with the
#: slot's offset added, is an ID.
GSU_ID_ARRAYS = ("EXRAM_YI_Level_AmbSpr_SpriteID", ID_FIELD)

#: The files of the ID constants an immediate may name.
ID_CONSTANTS = (
    "YI/Constants/NormalSpriteIDs.asm",
    "YI/Constants/AmbientSpriteIDs.asm",
    "YI/Constants/SpecialSpriteIDs.asm",
    "YI/Constants/CutsceneSpriteIDs.asm",
)


@dataclass
class Found:
    """What one read of the ID led to, as it is classified."""

    eq: set[int] = field(default_factory=set)
    ranges: list[tuple[int, int]] = field(default_factory=list)
    bounds: list[int] = field(default_factory=list)
    use: str | None = None
    #: Compares against an entry register of a SuperFX routine:
    #: ``(register, offset, equality)``.
    args: list[tuple[int, int, bool]] = field(default_factory=list)
    lists: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# What the source says


@dataclass(frozen=True)
class Context:
    """The source tree as the scans read it, with each file's lines and
    statements kept once read."""

    graph: CodeGraph
    src_dir: Path
    defines: Mapping[str, int]
    #: :data:`ID_FIELD`'s address, and :data:`GSU_ID_ARRAYS`' GSU offsets.
    id_field: int
    id_arrays: frozenset[int]
    #: The addresses of the thirteen tables, and the four pointer tables'.
    tables: frozenset[int]
    pointers: frozenset[int]
    spawns: frozenset[int]
    texts: dict[str, list[str]] = field(default_factory=dict)
    parsed: dict[str, list[tuple[int, str]]] = field(default_factory=dict)
    indexes: dict[int, dict[str, int]] = field(default_factory=dict)

    def lines(self, file: str) -> list[str]:
        if file not in self.texts:
            text = (self.src_dir / file).read_text(encoding="utf-8", errors="replace")
            self.texts[file] = text.split("\n")
        return self.texts[file]

    def file_statements(self, file: str) -> list[tuple[int, str]]:
        """Every statement of ``file``, by line."""
        if file not in self.parsed:
            lines = self.lines(file)
            self.parsed[file] = list(_statements(lines, 1, len(lines)))
        return self.parsed[file]

    def label_index(self, statements: list[tuple[int, str]]) -> dict[str, int]:
        """Each label of ``statements`` and its index there."""
        key = id(statements)
        if key not in self.indexes:
            self.indexes[key] = {
                text[:-1]: index
                for index, (_, text) in enumerate(statements)
                if text.endswith(":")
            }
        return self.indexes[key]

    def value(self, text: str) -> int | None:
        written = text.strip().removeprefix("#")
        try:
            return evaluate(written, self.defines, {})
        except ExpressionError:
            return None

    def addr(self, name: str) -> int | None:
        found = self.graph.labels.get(name)
        return None if found is None else found.addr


def _defines(graph: CodeGraph, src_dir: Path) -> dict[str, int]:
    """The memory defines' values, the 65816's GSU window and every sprite ID."""
    found = {name: d.addr for name, d in graph.defines.items() if d.addr is not None}
    for rel in SUPPORT_SOURCES:
        for line in (src_dir / rel).read_text(encoding="utf-8").splitlines():
            assignment = asm_lex.assignment(asm_lex.code(line))
            if assignment and (number := asm_lex.number(assignment[1])) is not None:
                found.setdefault(assignment[0], number)
    for rel in ID_CONSTANTS:
        found.update(asm_data.defines((src_dir / rel).read_text(encoding="utf-8"), rel))
    return found


def build_context(graph: CodeGraph, src_dir: Path) -> Context:
    """The :class:`Context` of the tree ``src_dir`` the graph was built from."""
    addrs = {graph.labels[table.label].addr: table.label for table in TABLES}
    spawns = frozenset(
        rec.addr
        for name, rec in graph.labels.items()
        if "spawn_sprite" in name and "despawn" not in name
    )
    defines = _defines(graph, src_dir)
    return Context(
        graph,
        src_dir,
        defines,
        defines[ID_FIELD],
        frozenset(defines[name] & 0xFFFF for name in GSU_ID_ARRAYS),
        frozenset(addrs),
        frozenset(a for a, name in addrs.items() if name in POINTER_TABLES),
        spawns,
    )


def routine_spans(graph: CodeGraph) -> dict[str, list[tuple[int, int]]]:
    """Each scanned file's routines, as ``(first line, last line)``: the
    lines of a routine's first label to its end."""
    heads: dict[tuple[str, int], int] = {}
    for rec in graph.labels.values():
        if rec.file and rec.code and rec.line and rec.end:
            key = (rec.file, rec.end)
            heads[key] = min(heads.get(key, rec.line), rec.line)
    found: dict[str, list[tuple[int, int]]] = {}
    for (file, end), line in heads.items():
        found.setdefault(file, []).append((line, end))
    for spans in found.values():
        spans.sort()
    return found


def label_lines(graph: CodeGraph) -> dict[str, list[tuple[int, str]]]:
    """Each file's labels by line, one name per line, the preferred one."""
    by_line: dict[tuple[str, int], list[str]] = {}
    for name, rec in graph.labels.items():
        if rec.file and rec.line:
            by_line.setdefault((rec.file, rec.line), []).append(name)
    found: dict[str, list[tuple[int, str]]] = {}
    for (file, line), names in by_line.items():
        found.setdefault(file, []).append((line, preferred(names)))
    for lines in found.values():
        lines.sort()
    return found


def _statements(lines: list[str], first: int, last: int) -> Iterator[tuple[int, str]]:
    """Each statement of lines ``first`` to ``last``, by line: a label as
    ``NAME:``, then the line's instructions."""
    for number in range(first, last + 1):
        code = asm_lex.code(lines[number - 1]).strip()
        if not code:
            continue
        name, rest = asm_lex.split_label(code)
        if name:
            yield number, f"{name}:"
        for part in rest.split(" : "):
            if part.strip():
                yield number, part.strip()


# ---------------------------------------------------------------------------
# The 65816

_OP = re.compile(r"^([A-Za-z]{2,5})(?:\.([bwl]))?(?:\s+(.*))?$")
#: An operand's ``,x`` or ``,y`` index.
INDEXED = re.compile(r",\s*[xyXY]\s*$")
#: Branches on a compare's equality, and on its order (both CPUs').
BRANCH_EQ = frozenset({"BEQ", "BNE"})
BRANCH_ORDER = frozenset({"BCC", "BCS", "BMI", "BPL", "BLT", "BGE"})


def parse_op(statement: str) -> tuple[str, str] | None:
    """A 65816 statement's mnemonic, upper case, and operand; ``None`` for
    anything else."""
    found = _OP.match(statement)
    return None if found is None else (found[1].upper(), (found[3] or "").strip())


def reads_id(ctx: Context, operand: str) -> bool:
    """Whether a 65816 operand names the slot's ID, read through the window
    under a data bank in ``$00``-``$3F``."""
    bare = INDEXED.sub("", operand.strip())
    if not bare or bare[0] in "#([":
        return False
    number = ctx.value(bare)
    if number is None:
        return False
    return ctx.id_field in (canonical(number), canonical(number & 0xFFFF))


def dw_operands(ctx: Context, name: str) -> list[str] | None:
    """Each operand, as written, of the ``dw`` lines from label ``name`` to
    the next label or other line; ``None`` for a label with no place."""
    rec = ctx.graph.labels.get(name)
    if rec is None or not rec.file or not rec.line:
        return None
    found: list[str] = []
    for line in ctx.lines(rec.file)[rec.line :]:
        code = asm_lex.code(line).strip()
        if not code:
            continue
        if asm_lex.split_label(code)[0]:
            break
        directive = asm_lex.directive(code)
        if directive is None or directive.mnemonic != "dw":
            break
        found += [operand.written for operand in directive.operands()]
    return found


def list_values(ctx: Context, name: str) -> list[int] | None:
    """The words of the ID list at label ``name``: its ``dw`` lines up to the
    next label; ``None`` when one is not a number."""
    operands = dw_operands(ctx, name)
    if operands is None:
        return None
    values = [ctx.value(written) for written in operands]
    return None if None in values else values


# ---------------------------------------------------------------------------
# The SuperFX

#: SuperFX instructions that leave the flags a compare set.
KEEPS_FLAGS = frozenset(
    "IWT IBT MOVE NOP CACHE TO FROM WITH ALT1 ALT2 ALT3 LM LMS SM SMS".split()
)


def gsu_register(token: str | None) -> int | None:
    """The register ``token`` names, bare or as ``(Rn)``."""
    return codegraph_gsu.reg((token or "").strip().strip("()"))


def gsu_op(ctx, mnemonic, a0, a1, line, regs, sreg, dreg, out, pending):
    """One SuperFX instruction's effect on ``regs``, a read of the ID
    recorded in ``out`` by line; the compare it leaves pending, as
    ``(site, kind, payload)``.

    A register holds ``("k", n)`` a constant, ``("p", d)`` the ID array
    plus ``d`` and slot offsets, ``("id", o, line)`` the ID read at
    ``line`` less ``o``, ``("arg", r, d)`` the routine's entry value of
    register ``r`` plus ``d``, ``("rom", label)`` a ROM pointer and
    ``("list", label)`` an entry read through one; anything else ``None``.
    """
    if mnemonic in ("IWT", "IBT"):
        n = gsu_register(a0)
        if n is None:
            return None
        text = (a1 or "").strip()
        number = ctx.value(text) if text.startswith("#") else None
        if number is None:
            name = re.match(r"^#([A-Za-z_]\w*)$", text)
            regs[n] = ("rom", name[1]) if name else None
        elif number & 0xFFFF in ctx.id_arrays:
            regs[n] = ("p", 0)
        else:
            number &= 0xFFFF
            if mnemonic == "IBT" and number & 0x80 and number < 0x100:
                number |= 0xFF00
            regs[n] = ("k", number)
        return pending
    if mnemonic in ("MOVE", "MOVES"):
        d, s = gsu_register(a0), gsu_register(a1)
        if d is not None and d != 15:
            regs[d] = regs[s] if s is not None else None
        return None
    if mnemonic in ("GETB", "GETBH", "GETBL", "GETBS"):
        pointer = regs[14]
        regs[dreg] = ("list", pointer[1]) if pointer and pointer[0] == "rom" else None
        return None
    if mnemonic in ("ADD", "ADC", "SUB", "SBC", "CMP"):
        n = gsu_register(a0)
        source = regs[sreg]
        if n is not None:
            other = regs[n]
        else:
            number = ctx.value(a0 or "") if (a0 or "").startswith("#") else None
            other = None if number is None else ("k", number & 0xFFFF)
        result, compared = _arithmetic(mnemonic, source, other)
        if mnemonic != "CMP":
            regs[dreg] = result
        if result and result[0] == "table":
            out[result[1]].use = out[result[1]].use or "scaled"
        return compared
    if mnemonic in ("INC", "DEC"):
        n = gsu_register(a0)
        held = regs[n] if n is not None else None
        step = 1 if mnemonic == "INC" else -1
        if held and held[0] in ("p", "k"):
            regs[n] = (held[0], held[1] + step)
        elif held and held[0] == "arg":
            regs[n] = ("arg", held[1], held[2] + step)
        elif n is not None:
            regs[n] = None
        return None
    if mnemonic in ("LDW", "LDB"):
        n = gsu_register(a0)
        held = regs[n] if n is not None else None
        if mnemonic == "LDW" and held and held[0] == "p" and held[1] % 4 == 0:
            out.setdefault(line, Found())
            regs[dreg] = ("id", 0, line)
        else:
            regs[dreg] = None
        return None
    if mnemonic in ("STW", "STB", "SBK"):
        held = regs[dreg] if mnemonic != "SBK" else None
        if held and held[0] == "id":
            out[held[2]].use = out[held[2]].use or "stored"
        return None
    if mnemonic in ("LM", "LMS"):
        n = gsu_register(a0)
        if n is not None:
            regs[n] = None
        return None
    if mnemonic == "LINK":
        regs[11] = None
        return None
    if mnemonic == "PLOT":
        regs[1] = None
        return None
    if mnemonic in ("SM", "SMS", "STOP", "JMP", "LJMP", "LOOP", "ROMB", "RAMB"):
        if mnemonic == "LOOP":
            regs[12] = None
        return None
    held = regs[sreg]
    if held and held[0] == "id":
        out[held[2]].use = out[held[2]].use or f"{mnemonic} {a0 or ''}".strip()
    regs[dreg] = None
    return None


def _arithmetic(mnemonic: str, source, other):
    """The result of an ``ADD``/``SUB``/``CMP`` of ``source`` and ``other``,
    and the compare it leaves pending: ``(site, kind, payload)``."""
    if mnemonic in ("ADD", "ADC"):
        if source and source[0] == "p":
            extra = other[1] if other and other[0] == "k" else 0
            return ("p", source[1] + extra), None
        if other and other[0] == "p":
            extra = source[1] if source and source[0] == "k" else 0
            return ("p", other[1] + extra), None
        if source and other and source[0] == other[0] == "k":
            return ("k", (source[1] + other[1]) & 0xFFFF), None
        if source and source[0] == "id" and other and other[0] == "k":
            return ("id", source[1] - other[1], source[2]), None
        if source and source[0] == "id" and other == source:
            return ("table", source[2]), None
        return None, None
    if source and source[0] == "id":
        site = source[2]
        if other and other[0] == "k":
            value = source[1] + other[1]
            return ("id", value, site), (site, "k", value)
        if other and other[0] == "arg":
            return None, (site, "arg", (other[1], other[2] + source[1]))
        if other and other[0] == "list":
            return None, (site, "list", other[1])
        return None, (site, "other", None)
    if other and other[0] == "id" and source and source[0] == "k":
        return None, (other[2], "k", source[1] + other[1])
    if source and other and source[0] == other[0] == "k":
        return ("k", (source[1] - other[1]) & 0xFFFF), None
    return None, None
