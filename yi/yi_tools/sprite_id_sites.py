"""Where the code reads a normal sprite's ID out of its slot, and what it does
with it, on both CPUs.

A sprite in another sprite's ID is that sprite wherever the game reads the
thirteen per-ID tables, and itself wherever code reads the slot's ID
(``!EXRAM_YI_Level_NorSpr_SpriteID``) and acts on the number:
``docs/yi/custom-sprites.md`` has what that decides. :func:`sites` finds every
such read the build assembled and classifies what follows it:

* **tests** -- the IDs it tells apart from the rest: a compare against a
  constant followed by an equality branch, two ordering compares as the range
  between them (``CMP #lo : BCC : CMP #hi : BCS``), ``SEC : SBC #first :
  CMP #count`` as the range from ``first``, ``SEC : SBC #first`` indexing a
  ``dw`` table as the range of its rows, a compare against each entry of
  an ID list (``CMP.w DATA_x,y`` in a loop, or a SuperFX ``GETB``/``GETBH``
  walk of one), and on the SuperFX a compare against a register the caller set,
  resolved through the 65816 sites that launch the routine
  (:func:`_entry_values`);
* **bounds** -- a lone ordering compare, which splits the IDs in two;
* **use** -- what a read that tests nothing does: ``table`` reads one of the
  thirteen tables, ``dispatch`` one of the four pointer tables, ``spawn``
  spawns a sprite of the same ID; ``index from $x`` indexes a family's table
  by the ID less the family's first, and ``stored`` or an instruction keeps or
  uses the number some other way.

The 65816 side follows the accumulator (or X or Y) through the instructions
after the read, in source order, until something else is loaded or control
leaves, and from a compare's branch to its label, where the ID is still
held. The SuperFX side runs a forward constant propagation over each routine
(as :func:`yi_tools.codegraph_gsu.track_gsu_indirect` does for addresses): a
register holding a constant, a pointer into the 40-slot ID array
(:data:`yi_tools.sprite_scan.GSU_ID_ARRAYS` plus slot offsets), the ID less a
constant, or the routine's entry value of a register. Both are a reading of
the source text (:mod:`yi_tools.sprite_scan`): the classification is a lead
the emulator confirms, which it has for the bases
``docs/yi/custom-sprites.md`` names.

Standard library only.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path

from yi_tools import asm_lex
from yi_tools.closure import closure
from yi_tools.codegraph import NO_FALLTHROUGH, CodeGraph
from yi_tools.codegraph_gsu import SPLIT_DUAL, split_op
from yi_tools.custom_sprites import NORMAL_IDS, POINTER_TABLES, read_tables
from yi_tools.sprite_scan import (
    BRANCH_EQ,
    BRANCH_ORDER,
    INDEXED,
    KEEPS_FLAGS,
    Context,
    Found,
    build_context,
    dw_operands,
    gsu_op,
    gsu_register,
    label_lines,
    list_values,
    parse_op,
    reads_id,
    routine_spans,
)
from yi_tools.sprite_spawn_sites import Spawn, spawns

#: What a read that tests nothing may do with the ID and change nothing a
#: copy of the thirteen rows does not.
HARMLESS = frozenset({"table", "dispatch", "spawn"})
#: How far past its family's first ID an index whose table cannot be sized
#: is taken to reach.
FAMILY_REACH = 0x20
_LOADS = {"LDA": "A", "LDX": "X", "LDY": "Y"}
_COMPARES = {"A": "CMP", "X": "CPX", "Y": "CPY"}


@dataclass(frozen=True)
class Site:
    """One read of a slot's sprite ID."""

    #: The label at or above the read, which names the site.
    label: str
    file: str
    line: int
    #: The IDs it tells apart from the rest.
    tests: frozenset[int] = frozenset()
    #: Its lone ordering compares: each splits the IDs below from those at
    #: and above.
    bounds: tuple[int, ...] = ()
    #: What it does with the ID besides, or ``None``.
    use: str | None = None

    @property
    def harmless(self) -> bool:
        """Whether it changes nothing for a sprite another's rows were copied
        into: it tests nothing and only reads the per-ID tables or respawns
        the ID."""
        return not self.tests and not self.bounds and self.use in HARMLESS | {None}


# ---------------------------------------------------------------------------
# The 65816


def _classify_65816(
    ctx: Context,
    statements: list[tuple[int, str]],
    start: int,
    reg: str,
    offset: int = 0,
    seen: set[int] | None = None,
) -> Found:
    """What follows a read of the ID into ``reg``, from ``statements[start]``
    on with ``offset`` already taken from it. A branch after a compare is
    followed to its label, where the ID is still held."""
    seen = set() if seen is None else seen
    seen.add(start)
    after = statements[start : start + 24]
    found = Found()
    tested = False
    at = 0
    targets: list[str] = []

    def next_op(start: int) -> tuple[int, str]:
        while start < len(after) and after[start][1].endswith(":"):
            start += 1
        if start >= len(after):
            return start, ""
        parsed = parse_op(after[start][1])
        return start, parsed[0] if parsed else ""

    while at < len(after):
        statement = after[at][1]
        at += 1
        if statement.endswith(":"):
            continue
        parsed = parse_op(statement)
        if parsed is None:
            found.use = statement
            break
        op, arg = parsed
        if tested and op != _COMPARES[reg] and op not in BRANCH_EQ | BRANCH_ORDER:
            break
        if op in ("SEC", "CLC", "REP", "SEP", "PHP", "PHA", "PHX", "PHY"):
            continue
        if op in ("TXY", "TYX") and reg == "A":
            continue
        if op == _COMPARES[reg]:
            if not arg.startswith("#"):
                table = re.match(r"^([A-Za-z_]\w*)\s*,\s*[xy]$", arg)
                if table:
                    found.lists.append(table[1])
                    tested = True
                    break
                found.use = statement
                break
            number = ctx.value(arg)
            if number is None:
                found.use = statement
                break
            number &= 0xFFFF
            at, following = next_op(at)
            if following in BRANCH_EQ | BRANCH_ORDER:
                targets.append(parse_op(after[at][1])[1])
            if following in BRANCH_EQ or following in ("RTS", "RTL"):
                found.eq.add((offset + number) & 0xFFFF)
            elif following in BRANCH_ORDER:
                if offset:
                    found.ranges.append((offset, offset + number))
                else:
                    found.bounds.append(number)
            else:
                found.use = statement
                break
            tested = True
            at += 1
            continue
        if op in BRANCH_EQ and reg == "A" and not tested:
            found.eq.add(offset)
            tested = True
            continue
        if op in BRANCH_EQ | BRANCH_ORDER:
            if tested:
                targets.append(arg)
            continue
        if op == "SBC" and reg == "A" and arg.startswith("#"):
            number = ctx.value(arg)
            if number is None:
                found.use = statement
                break
            offset += number & 0xFFFF
            continue
        if offset:
            if op == "ORA":
                found.eq.add(offset)
                tested = True
                break
            count = _family_rows(ctx, after[at - 1 : at + 4])
            if count:
                found.ranges.append((offset, offset + count))
            else:
                found.use = f"index from ${offset:03X}"
            break
        if op == "ASL" and reg == "A":
            found.use = _scaled(ctx, after[at : at + 4])
            break
        if op in ("JSL", "JSR"):
            found.use = "spawn" if ctx.addr(arg) in ctx.spawns else statement
            break
        if op in NO_FALLTHROUGH or _LOADS.get(op) == reg:
            break
        if op.startswith("LD") or op in ("INC", "DEC") and reg == "A":
            continue
        if op in ("INX", "DEX", "INY", "DEY") and op[2] != reg:
            continue
        found.use = "stored" if op.startswith("ST") else statement
        break
    if len(found.bounds) > 1:
        bounds = sorted(set(found.bounds))
        found.ranges += list(zip(bounds, bounds[1:], strict=False))
        found.bounds = []
    for target in targets:
        index = ctx.label_index(statements).get(target)
        if index is None or index + 1 in seen:
            continue
        more = _classify_65816(ctx, statements, index + 1, reg, offset, seen)
        found.eq |= more.eq
        found.ranges += more.ranges
        found.bounds += more.bounds
        found.lists += more.lists
    return found


def _family_rows(ctx: Context, after: list[tuple[int, str]]) -> int | None:
    """How many rows the family table an ID less its first indexes has:
    the entries of the ``dw`` table the next few instructions index (a
    ``LDA``, ``JSR`` or ``JMP`` through it), or ``None``."""
    for _, statement in after:
        parsed = parse_op(statement)
        if parsed is None or parsed[0] not in ("LDA", "JSR", "JMP", "JML"):
            continue
        operand = INDEXED.sub("", parsed[1].strip("()")).rstrip(")")
        if re.fullmatch(r"[A-Za-z_]\w*", operand) and ctx.addr(operand) is not None:
            count = _row_count(ctx, operand)
            if count:
                return count
    return None


def _row_count(ctx: Context, name: str) -> int:
    """The ``dw`` entries from label ``name`` to the next label."""
    return len(dw_operands(ctx, name) or ())


def _scaled(ctx: Context, after: list[tuple[int, str]]) -> str:
    """What the ID times two indexes: one of the thirteen tables, a pointer
    table (times three), or a family's table from its first ID."""
    statements = [s for _, s in after]
    if statements:
        first = parse_op(statements[0])
        if first and first[0] == "ADC" and reads_id(ctx, first[1]):
            return "dispatch"
    for statement in statements:
        parsed = parse_op(statement)
        if parsed is None or parsed[0] not in ("LDA", "JMP", "JSR", "ORA", "AND"):
            continue
        operand = parsed[1].strip("()")
        operand = INDEXED.sub("", operand).rstrip(")")
        found = re.match(r"^([A-Za-z_]\w*)\s*(.*)$", operand)
        if not found:
            continue
        name, rest = found[1], found[2].strip()
        if rest:
            # DATA_x-(!Define*$02): the table holds rows from that ID on.
            moved = ctx.value(rest.lstrip("-").strip())
            if rest.startswith("-") and moved is not None:
                return f"index from ${moved // 2:03X}"
            return f"indexes {operand}"
        if ctx.addr(name) in ctx.tables:
            return "table"
        return f"indexes {name}"
    return "scaled"


def _sites_65816(ctx: Context, file: str, spans) -> Iterator[tuple]:
    statements = ctx.file_statements(file)
    seen: set[int] = set()
    for index, (number, statement) in enumerate(statements):
        parsed = parse_op(statement)
        if parsed is None or parsed[0] not in _LOADS or number in seen:
            continue
        if not any(first <= number <= last for first, last in spans):
            continue
        if not reads_id(ctx, parsed[1]):
            continue
        seen.add(number)
        yield number, _classify_65816(ctx, statements, index + 1, _LOADS[parsed[0]])


# ---------------------------------------------------------------------------
# The SuperFX


def _record(out: dict[int, Found], pending, equality: bool) -> None:
    site, kind, payload = pending
    found = out[site]
    if kind == "k":
        if equality:
            found.eq.add(payload & 0xFFFF)
        else:
            found.bounds.append(payload & 0xFFFF)
    elif kind == "arg":
        found.args.append((payload[0], payload[1], equality))
    elif kind == "list":
        found.lists.append(payload)


def _sites_gsu(ctx: Context, file: str, spans) -> Iterator[tuple[int, Found, int]]:
    lines = ctx.lines(file)
    seen: set[int] = set()
    for first, last in spans:
        found = _scan_gsu_lines(ctx, lines, first, last)
        for number, what in found.items():
            if number not in seen:
                seen.add(number)
                yield number, what, first


def _scan_gsu_lines(ctx: Context, lines: list[str], first: int, last: int):
    """Each read of the ID in one routine's lines -> what it led to, the
    registers carried through :func:`yi_tools.sprite_scan.gsu_op`."""
    regs: list = [("arg", n, 0) for n in range(16)]
    out: dict[int, Found] = {}
    pending = None
    sreg = dreg = 0
    for number in range(first, last + 1):
        code = asm_lex.code(lines[number - 1]).strip()
        _, rest = asm_lex.split_label(code)
        if not rest.strip():
            continue
        for op in SPLIT_DUAL.split(rest):
            parsed = split_op(op)
            if parsed is None:
                continue
            mnemonic, args = parsed
            a0 = args[0] if args else None
            a1 = args[1] if len(args) > 1 else None
            if mnemonic in BRANCH_EQ | BRANCH_ORDER:
                if pending:
                    _record(out, pending, mnemonic in BRANCH_EQ)
                pending = None
                continue
            if mnemonic not in KEEPS_FLAGS and pending:
                site, kind, payload = pending
                if kind == "k":
                    out[site].use = out[site].use or f"index from ${payload:03X}"
                elif kind == "other":
                    out[site].use = out[site].use or "compared with a value not known"
                pending = None
            if mnemonic in ("TO", "FROM", "WITH"):
                n = gsu_register(a0)
                if n is not None:
                    if mnemonic != "FROM":
                        dreg = n
                    if mnemonic != "TO":
                        sreg = n
                continue
            if mnemonic in ("ALT1", "ALT2", "ALT3", "NOP", "CACHE"):
                continue
            made = gsu_op(ctx, mnemonic, a0, a1, number, regs, sreg, dreg, out, pending)
            if made is not None or mnemonic not in KEEPS_FLAGS:
                pending = made
            sreg = dreg = 0
    if pending:
        site, kind, payload = pending
        if kind == "k":
            out[site].use = out[site].use or f"index from ${payload:03X}"
    return out


# ---------------------------------------------------------------------------
# What a compare's other side holds


def _a_values(
    ctx: Context, statements: list[tuple[int, str]], at: int, depth: int = 0
) -> set[int] | None:
    """The values the accumulator may hold before ``statements[at]``: the
    ``LDA #`` immediates that reach it back through the instructions that
    leave A alone, a label's fall-through, and the branches, jumps and calls
    to the label; ``None`` when one path sets A some other way."""
    found: set[int] = set()
    index = at - 1
    while index >= 0:
        statement = statements[index][1]
        if statement.endswith(":"):
            name = statement[:-1]
            if depth < 3:
                for other, (_, text) in enumerate(statements):
                    parsed = parse_op(text)
                    if parsed and parsed[0] in ("BRA", "BRL", "JMP", "JSR", "JSL"):
                        if parsed[1] == name:
                            more = _a_values(ctx, statements, other, depth + 1)
                            if more is None:
                                return None
                            found |= more
            index -= 1
            continue
        parsed = parse_op(statement)
        if parsed is None:
            return None
        op, arg = parsed
        if op in NO_FALLTHROUGH:
            return found
        if op == "LDA":
            number = ctx.value(arg) if arg.startswith("#") else None
            if number is None:
                return None
            return found | {number & 0xFFFF}
        if op.startswith(("ST", "LDX", "LDY", "CP", "PH", "SE", "RE", "CL")) or op in (
            BRANCH_EQ | BRANCH_ORDER | {"TAX", "TAY", "INX", "DEX", "INY", "DEY"}
        ):
            index -= 1
            continue
        return None
    return found


def _entry_values(
    ctx: Context, file: str, first: int, site_line: int, register: int
) -> list[set[int] | None]:
    """For each 65816 site that launches the SuperFX routine at lines
    ``first`` to ``site_line`` of ``file``, the values it gives
    ``register``: what A holds where it stores to that register before the
    launch."""
    named = re.compile(rf"!REGISTER_SuperFX_R{register}_\w+$")
    entries = [
        name
        for name, rec in ctx.graph.labels.items()
        if name.startswith("FXCODE_")
        and (decl := ctx.graph.declaration(name)).file == file
        and decl.line is not None
        and first <= decl.line <= site_line
    ]
    found: list[set[int] | None] = []
    for entry in entries:
        for referrer in ctx.graph.labels[entry].referenced_by:
            rec = ctx.graph.labels[referrer]
            if not rec.file or not rec.line or not rec.end:
                continue
            statements = ctx.file_statements(rec.file)
            launch = next(
                (
                    i
                    for i, (n, s) in enumerate(statements)
                    if rec.line <= n <= rec.end
                    and s.replace(" ", "").endswith(f"#{entry}")
                ),
                None,
            )
            if launch is None:
                continue
            store = next(
                (
                    i
                    for i in range(launch - 1, max(launch - 16, -1), -1)
                    if (p := parse_op(statements[i][1]))
                    and p[0] == "STA"
                    and named.search(p[1])
                ),
                None,
            )
            found.append(None if store is None else _a_values(ctx, statements, store))
    return found


# ---------------------------------------------------------------------------
# The sites


def sites(graph: CodeGraph, src_dir: Path) -> tuple[Site, ...]:
    """Every read of a normal sprite's slot ID the build assembled, on both
    CPUs, in file and line order."""
    ctx = build_context(graph, src_dir)
    labels = label_lines(graph)
    routines = routine_spans(graph)
    made: list[tuple[Site, tuple[int, int]]] = []
    for file in sorted(routines):
        spans = routines[file]
        if f"/{'SuperFX'}/" in f"/{file}":
            for number, found, first in _sites_gsu(ctx, file, spans):
                _resolve_args(ctx, file, first, number, found)
                span = next(s for s in spans if s[0] <= number <= s[1])
                made.append((_site(ctx, labels, file, number, found), span))
        else:
            for number, found in _sites_65816(ctx, file, spans):
                span = next(s for s in spans if s[0] <= number <= s[1])
                made.append((_site(ctx, labels, file, number, found), span))
    return tuple(_refined(made))


def _resolve_args(ctx: Context, file: str, first: int, line: int, found: Found):
    """Turn ``found``'s compares against the routine's entry registers into
    tests, per launching site."""
    if not found.args:
        return
    registers = sorted({register for register, _, _ in found.args})
    values = {r: _entry_values(ctx, file, first, line, r) for r in registers}
    launches = {len(v) for v in values.values()}
    if not launches or launches == {0} or len(launches) != 1:
        found.use = found.use or "compared with a caller's value not resolved"
        return
    for index in range(launches.pop()):
        given = {r: values[r][index] for r in registers}
        if any(v is None for v in given.values()):
            found.use = found.use or "compared with a caller's value not resolved"
            continue
        for chosen in product(*(sorted(given[r]) for r in registers)):
            value = dict(zip(registers, chosen, strict=True))
            bounds = sorted(
                {
                    (value[register] + offset) & 0xFFFF
                    for register, offset, equality in found.args
                    if not equality
                }
            )
            found.eq |= {
                (value[register] + offset) & 0xFFFF
                for register, offset, equality in found.args
                if equality
            }
            found.ranges += list(zip(bounds, bounds[1:], strict=False))


def _site(ctx, labels, file: str, line: int, found: Found) -> Site:
    tests = set(found.eq)
    for low, high in found.ranges:
        tests |= set(range(low, high))
    for name in found.lists:
        values = list_values(ctx, name)
        if values is None:
            found.use = found.use or f"compared with {name}, not read"
        else:
            tests |= set(values)
    bounds = sorted(set(found.bounds))
    if len(bounds) > 1:
        for low, high in zip(bounds, bounds[1:], strict=False):
            tests |= set(range(low, high))
        bounds = []
    named = [name for at, name in labels.get(file, ()) if at <= line]
    return Site(
        named[-1] if named else f"{file}:{line}",
        file,
        line,
        frozenset(tests),
        tuple(bounds),
        found.use,
    )


def _refined(made: list[tuple[Site, tuple[int, int]]]) -> Iterator[Site]:
    """The sites, a lone bound dropped where another read in its routine
    already tests the IDs on both sides of it: the split is inside a
    tested range, under that read's branch."""
    by_routine: dict[tuple[str, tuple[int, int]], set[int]] = {}
    for site, span in made:
        by_routine.setdefault((site.file, span), set()).update(site.tests)
    for site, span in made:
        tested = by_routine[(site.file, span)]
        kept = tuple(b for b in site.bounds if not {b - 1, b} <= tested)
        if kept != site.bounds:
            site = Site(site.label, site.file, site.line, site.tests, kept, site.use)
        yield site


# ---------------------------------------------------------------------------
# What that says about each sprite

#: Why a sprite is not a base, as :mod:`yi_tools.sprite_bases_table` keeps
#: it: code tells its ID apart in its own routines or elsewhere, its own
#: routines read its ID some other way, it draws with dynamic tiles.
OWN_TEST = "own-test"
OTHER_TEST = "other-test"
OWN_READ = "own-read"
DYNTILES = "dyntiles"
#: The allocators of a dynamic-tile slot (graphics-assets §5.8).
DYNTILE_ALLOCATORS = ("CODE_03AD74", "CODE_03AE60")


@dataclass(frozen=True)
class Finding:
    """One reason against a sprite, and the site or routine it is at."""

    kind: str
    label: str
    file: str = ""
    line: int = 0


@dataclass(frozen=True)
class Scan:
    """The code's answer for every normal sprite."""

    #: By ID, the findings against it; an ID with none is clean.
    findings: dict[int, tuple[Finding, ...]]
    #: Each lone bound and the site of it.
    splits: tuple[tuple[int, Site], ...]
    #: By ID, the sites that spawn it or morph a slot into it
    #: (:mod:`yi_tools.sprite_spawn_sites`); an ID none spawns is absent.
    spawned: dict[int, tuple[Spawn, ...]] = field(default_factory=dict)
    #: The spawn sites whose ID the scan cannot read.
    computed: tuple[Spawn, ...] = ()


def _reached(graph: CodeGraph, names: Iterable[str]) -> list:
    found = []
    for name in names:
        if name in graph.labels:
            found += [one.label for one in closure(graph, name)[0]]
    return found


def _family(site: Site) -> int | None:
    """The first ID of the family a site indexes from, when that is its use."""
    found = re.fullmatch(r"index from \$([0-9A-F]+)", site.use or "")
    return None if found is None else int(found[1], 16)


def scan(graph: CodeGraph, src_dir: Path) -> Scan:
    """Every normal sprite's findings, from :func:`sites` and the routines
    its four pointer rows reach (:func:`yi_tools.closure.closure`) in the
    tree ``src_dir``, and the sites that spawn it
    (:func:`yi_tools.sprite_spawn_sites.spawns`), a family's arithmetic
    resolved through the sprites whose routines reach it."""
    found = sites(graph, src_dir)
    given = spawns(graph, src_dir)
    spawned: dict[int, list[Spawn]] = {}
    for spawn in given:
        for id in sorted(spawn.ids):
            spawned.setdefault(id, []).append(spawn)
    tables = read_tables(src_dir)
    allocators = {graph.labels[name].addr for name in DYNTILE_ALLOCATORS}
    cache: dict[str, list] = {}
    findings: dict[int, tuple[Finding, ...]] = {}
    for id in NORMAL_IDS:
        reached = []
        for label in POINTER_TABLES:
            name = tables[label][id]
            if name not in cache:
                cache[name] = _reached(graph, [name])
            reached += cache[name]
        spans = [(rec.file, rec.line, rec.end) for rec in reached if rec.file]

        def own(site: Site | Spawn, spans=spans) -> bool:
            return any(
                file == site.file and line <= site.line <= end
                for file, line, end in spans
            )

        against: list[Finding] = []
        for site in found:
            if id in site.tests:
                kind = OWN_TEST if own(site) else OTHER_TEST
                against.append(Finding(kind, site.label, site.file, site.line))
            elif not site.harmless and not site.tests and own(site):
                first = _family(site)
                if first is None or first <= id < first + FAMILY_REACH:
                    against.append(Finding(OWN_READ, site.label, site.file, site.line))
        for spawn in given:
            if own(spawn):
                for offset in sorted(spawn.offsets - {0}):
                    spawned.setdefault(id + offset, []).append(spawn)
        for rec in reached:
            if rec.addr in allocators:
                against.append(
                    Finding(DYNTILES, rec.name, rec.file or "", rec.line or 0)
                )
                break
        findings[id] = tuple(against)
    splits = tuple((bound, site) for site in found for bound in site.bounds)
    return Scan(
        findings,
        splits,
        {id: tuple(held) for id, held in sorted(spawned.items()) if id in NORMAL_IDS},
        tuple(spawn for spawn in given if not spawn.ids and not spawn.offsets),
    )
