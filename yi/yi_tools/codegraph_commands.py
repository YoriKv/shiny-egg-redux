"""``yi symbol``, ``yi xref`` and ``yi closure``: the analysis commands.

Each reads the target's symbol files (built on demand into the output directory,
:func:`~yi_tools.symbol_build.ensure_symbols`) and its cached code graph
(:func:`~yi_tools.codegraph.load_graph`), for the build with the features its
``--feature`` names on (:func:`~yi_tools.symbol_build.symbols_dir`). Progress
goes to stderr, so the answer on stdout can be piped.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
import time
from collections.abc import Iterable
from pathlib import Path

from yi_tools.closure import bundle, closure
from yi_tools.codegraph import CodeGraph, Label, Site, is_memory, load_graph
from yi_tools.features import add_feature_argument, checked
from yi_tools.paths import add_tree_arguments
from yi_tools.rom_versions import DEFAULT_VERSION
from yi_tools.symbol_build import (
    ensure_symbols,
    list_sources,
    load_symbol_table,
    symbols_dir,
)
from yi_tools.symbols import (
    ADDRESS_GRAMMAR,
    SUPERFX_FOLDER,
    TARGET_GRAMMAR,
    Located,
    SymbolTable,
    format_address,
    format_offset,
    parse_address,
    parse_target,
    preferred,
)
from yi_tools.symbols_memory import MemoryMap, canonical

#: How many names a one-line summary shows before it says how many more.
BRIEF = 8

_NOTE = (
    "  note: one row per instruction whose operand names this address, under\n"
    "  the label it sits under, read under the direct page and data bank where\n"
    "  known (by DP/DBR), else at direct page $0000. An indexed access to a\n"
    "  table below it, a pointer, or an unknown direct page or data bank\n"
    "  reaches it without naming it."
)


def _say(message: str) -> None:
    print(f"> {message}", file=sys.stderr)


def command_graph(args: argparse.Namespace, features: Iterable[str] = ()) -> CodeGraph:
    """The code graph of the tree a command's ``--src``, ``--assets`` and
    ``--output-dir`` name, as built with ``features`` on, its symbols built
    first where they are stale. The graph is cached beside the symbols."""
    held = checked(features)
    # One walk of the source tree serves the staleness check and the cache key.
    sources = list_sources(args.src)
    main, superfx = ensure_symbols(
        DEFAULT_VERSION,
        args.src,
        args.assets,
        args.output_dir,
        _say,
        sources,
        features=held,
    )
    started = time.monotonic()
    graph = load_graph(
        DEFAULT_VERSION,
        main,
        superfx,
        args.src,
        symbols_dir(args.output_dir, held),
        _say,
        sources=sources,
    )
    seconds = time.monotonic() - started
    if seconds > 1:
        _say(f"code graph ready ({seconds:.1f}s)")
    return graph


def _symbol_table(args: argparse.Namespace) -> SymbolTable:
    return load_symbol_table(
        DEFAULT_VERSION,
        args.src,
        args.assets,
        args.output_dir,
        _say,
        features=args.feature,
    )


def _collapse(graph: CodeGraph, names) -> list[str]:
    """``names`` with the labels at one address shown once, by the name
    :func:`~yi_tools.symbols.preferred` picks among those listed."""
    by_addr: dict[int, list[str]] = {}
    for name in names:
        by_addr.setdefault(graph.labels[name].addr, []).append(name)
    return sorted(preferred(group) for group in by_addr.values())


def _rows(graph: CodeGraph, title: str, names) -> None:
    """``names`` a row each, the labels at one address once."""
    shown = _collapse(graph, names)
    print(f"  {title} ({len(shown)})")
    if not shown:
        print("    -")
        return
    width = max(len(n) for n in shown)
    for name in shown:
        rec = graph.labels[name]
        print(f"    {name:<{width}}  {format_address(rec.addr)}  {rec.where}".rstrip())


def _site_rows(graph: CodeGraph, title: str, sites: list[Site]) -> None:
    """``sites`` a row each: the label it sits under, that label's address,
    the instruction's line and what an access rests on (``by DBR $7E``)."""
    print(f"  {title} ({len(sites)})")
    if not sites:
        print("    -")
        return
    width = max(len(s.label) for s in sites)
    for site in sites:
        addr = format_address(graph.labels[site.label].addr)
        based = f"  (by {', '.join(site.based)})" if site.based else ""
        print(f"    {site.label:<{width}}  {addr}  {site.where}{based}")


def _site_labels(sites: list[Site]) -> list[str]:
    """The labels ``sites`` sit under, once each."""
    return sorted({s.label for s in sites})


def _brief(title: str, items: list[str]) -> None:
    if not items:
        return
    more = f", ... (+{len(items) - BRIEF})" if len(items) > BRIEF else ""
    print(f"  {title:<11}({len(items)}) {', '.join(items[:BRIEF])}{more}")


def _based(rec: Label, addr: int | None) -> str:
    """What ``rec``'s access to ``addr`` rests on, as a suffix: the direct
    page or data bank it was resolved by."""
    texts = rec.based.get(addr, ()) if addr is not None else ()
    return f"  (by {', '.join(texts)})" if texts else ""


def _define_rows(graph: CodeGraph, rec: Label, title: str, names, at: list[int]):
    """A label's memory accesses: by define, then by address where no define
    names the address."""
    memory = graph.memory()
    named = sorted(set(names))
    print(f"  {title} ({len(named)})")
    for name in named:
        addr = memory.address_of(name)
        shown = format_address(canonical(addr)) if addr is not None else "?"
        based = _based(rec, canonical(addr) if addr is not None else None)
        print(f"    !{name}  {shown}{based}")
    bare = [a for a in at if a not in memory.by_addr]
    if bare:
        print(f"  {title}, no define there ({len(bare)})")
        print("    " + "  ".join(format_address(a) + _based(rec, a) for a in bare))


def _runs_under(rec: Label) -> list[str]:
    """The direct page and data bank ``rec`` runs under, and the operands
    of its routine's tail that rest on one not known."""
    dp = f"${rec.dp:04X}" if rec.dp is not None else "unknown"
    dbr = f"${rec.dbr:02X}" if rec.dbr is not None else "unknown"
    lines = [f"  runs under  direct page {dp}, data bank {dbr}"]
    if rec.unknown_dp:
        lines.append(
            f"    {rec.unknown_dp} direct-page operand(s) under an unknown direct "
            "page, taken at $0000"
        )
    if rec.unknown_dbr:
        lines.append(
            f"    {rec.unknown_dbr} absolute operand(s) under an unknown data bank, "
            "taken in bank $00 (and $7E where no define names bank $00's)"
        )
    return lines


def _byte_at(addr: int) -> str:
    """The note on an address that mirrors another, naming that one."""
    same = canonical(addr)
    return f"  (the byte at {format_address(same)})" if same != addr else ""


def _named(memory: MemoryMap, addr: int) -> str | None:
    """The defines at ``addr``, or at the nearest below it in its bank as
    ``!name+$offset``; ``None`` when the bank has none below."""
    at = memory.at(addr)
    if at is None:
        return None
    names, offset = at
    suffix = f"+${offset:X}" if offset else ""
    return ", ".join(f"!{n}{suffix}" for n in names)


def _source(located: Located) -> str:
    """The source line that emitted the byte ``located`` names, as a suffix."""
    return f"  {located.source[0]}:{located.source[1]}" if located.source else ""


def _memory_target(graph: CodeGraph, query: str) -> tuple[str, int | None] | None:
    """A query naming memory: a define (with or without ``!``) or an address
    in RAM, SRAM or the registers."""
    name = query.removeprefix("!")
    if name in graph.defines:
        return f"!{name}", graph.defines[name].addr
    addr = parse_address(query)
    if addr is not None and is_memory(canonical(addr)):
        return format_address(canonical(addr)), addr
    return None


# --------------------------------------------------------------------------
# yi symbol


def run_symbol(args: argparse.Namespace) -> int:
    query = args.query
    if not query.startswith("!"):
        try:
            base, offset = parse_target(query)
        except ValueError as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        if isinstance(base, int):
            return _symbol_address(args, base + offset)
        if offset:
            return _symbol_offset(args, query)
    graph = command_graph(args, args.feature)
    name = query.removeprefix("!")
    if name in graph.defines:
        define = graph.defines[name]
        print(f"!{name}  {define.file}:{define.line}")
        if define.addr is None:
            print("  not evaluated")
            return 0
        print(f"  {format_address(define.addr)}{_byte_at(define.addr)}")
        return 0
    rec = graph.labels.get(query)
    if rec is None:
        print(
            f'error: "{query}" is neither a label, a memory define nor an address'
            f" -- try: yi xref --search {query}",
            file=sys.stderr,
        )
        return 1
    where = rec.where
    if not where and (alias := graph.declaration(query)).file:
        where = f"declared as {alias.name}  {alias.where}"
    print(query)
    print(f"  {format_address(rec.addr)}  {where}".rstrip())
    _brief("aliases", [n for n in graph.by_addr[rec.addr] if n != query])
    _brief("called by", _site_labels(graph.call_sites(query)))
    _brief("calls", rec.calls)
    _brief("reads", [f"!{d}" for d in rec.reads])
    _brief("writes", [f"!{d}" for d in rec.writes])
    print(f"\n  full detail: yi xref {query}")
    return 0


def _symbol_offset(args: argparse.Namespace, query: str) -> int:
    """Where a ``label+offset`` target is: its address, the label that owns
    that byte and the source line that emitted it."""
    table = _symbol_table(args)
    try:
        addr = table.resolve(query)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    label, offset = parse_target(query)
    located = table.label_at(addr)
    shown = f"{located}{_source(located)}" if located else "no label there"
    print(f"{label}{format_offset(offset)}")
    print(f"  {format_address(addr)}  {shown}")
    return 0


def _symbol_address(args: argparse.Namespace, addr: int) -> int:
    print(f"{format_address(addr)}{_byte_at(addr)}")
    if is_memory(canonical(addr)):
        graph = command_graph(args, args.feature)
        named = _named(graph.memory(), addr)
        parts = [named] if named is not None else []
        parts += graph.by_addr.get(addr, [])
        if not parts:
            print("  nothing named at or below it in its bank")
            return 1
        print(f"  {'  '.join(parts)}")
        return 0
    located = _symbol_table(args).label_at(addr)
    if located is None:
        print("  no label at or below it in its bank")
        return 1
    print(f"  {located}{_source(located)}")
    others = [n for n in located.aliases if n != located.name]
    if others:
        print(f"      aliases {', '.join(others)}")
    return 0


# --------------------------------------------------------------------------
# yi xref


def run_xref(args: argparse.Namespace) -> int:
    graph = command_graph(args, args.feature)
    if args.stats:
        return _xref_stats(graph)
    if args.search:
        rx = re.compile(args.search, re.IGNORECASE)
        hits = [n for n in graph.labels if rx.search(n)]
        defines = sorted(n for n in graph.defines if rx.search(n))
        _rows(graph, f"labels matching /{args.search}/", hits)
        print(f"  defines matching /{args.search}/ ({len(defines)})")
        for name in defines:
            d = graph.defines[name]
            addr = format_address(d.addr) if d.addr is not None else "?"
            print(f"    !{name}  {addr}  {d.file}:{d.line}")
        return 0
    asked = [k for k in ("readers", "writers") if getattr(args, k)]
    if asked:
        for key in asked:
            target = _memory_target(graph, getattr(args, key))
            if target is None:
                print(f"error: {getattr(args, key)} names no memory", file=sys.stderr)
                return 1
            _accessors(graph, *target, only=key)
        return 0
    if not args.name:
        print(
            "error: xref needs a label, a !define or an address, --search, "
            "--readers/--writers or --stats",
            file=sys.stderr,
        )
        return 1
    name = args.name
    addr = parse_address(name)
    if name not in graph.labels and addr is not None and not is_memory(canonical(addr)):
        there = graph.by_addr.get(addr, [])
        if not there:
            print(
                f"error: no label at {format_address(addr)} -- "
                f"yi symbol {name} names the one it falls inside",
                file=sys.stderr,
            )
            return 1
        name = preferred(there)
    if name in graph.labels:
        _xref_label(graph, name)
        return 0
    target = _memory_target(graph, name)
    if target is None:
        print(
            f'error: unknown symbol "{name}" -- try: yi xref --search {name}',
            file=sys.stderr,
        )
        return 1
    _accessors(graph, *target)
    return 0


def _xref_label(graph: CodeGraph, name: str) -> None:
    rec = graph.labels[name]
    span = f"{rec.where}-{rec.end}" if rec.file else "no source"
    print(f"  {name}  {format_address(rec.addr)}  {span}")
    aliases = [n for n in graph.by_addr[rec.addr] if n != name]
    if aliases:
        print(f"  aliases  {', '.join(aliases)}")
    _site_rows(graph, "called by", graph.call_sites(name))
    _rows(graph, "calls", rec.calls)
    _rows(graph, "refs", rec.refs)
    _site_rows(graph, "referenced by", graph.ref_sites(name))
    if rec.code and not (rec.file or "").startswith(SUPERFX_FOLDER):
        print("\n".join(_runs_under(rec)))
    _define_rows(graph, rec, "reads", rec.reads, rec.reads_at)
    _define_rows(graph, rec, "writes", rec.writes, rec.writes_at)
    _define_rows(graph, rec, "rmw", rec.rmw, rec.rmw_at)


def _accessors(
    graph: CodeGraph, shown: str, addr: int | None, only: str | None = None
) -> None:
    name = shown.removeprefix("!") if shown.startswith("!") else None
    head = format_address(canonical(addr)) if addr is not None else "not evaluated"
    where = ""
    if name:
        d = graph.defines[name]
        where = f"  {d.file}:{d.line}"
    print(f"  {shown}  {head}{where}")
    if addr is not None and not name:
        named = _named(graph.memory(), addr)
        if named is not None:
            print(f"  named  {named}")
    found = graph.accessors(addr, name)
    for kind, title in (
        ("read", "read by"),
        ("write", "written by"),
        ("rmw", "rmw by"),
    ):
        if (
            only == "readers"
            and kind == "write"
            or only == "writers"
            and kind == "read"
        ):
            continue
        _site_rows(graph, title, found[kind])
    print(_NOTE)


def _xref_stats(graph: CodeGraph) -> int:
    labels = graph.labels.values()
    print(f"  target          {graph.version}")
    print(f"  files scanned   {graph.files}")
    print(f"  labels          {len(graph.labels)}")
    print(f"    declared      {sum(1 for r in labels if r.file)}")
    print(f"    code          {sum(1 for r in labels if r.code)}")
    print(f"  memory defines  {len(graph.defines)}")
    print(f"  call edges      {sum(len(r.calls) for r in labels)}")
    print(f"  ref edges       {sum(len(r.refs) for r in labels)}")
    print(f"  read addresses  {len(graph.readers)}")
    print(f"  write addresses {len(graph.writers)}")
    ops = graph.operands
    print(
        f"  direct page     {ops['dp']} of {ops['dp'] + ops['dp?']} direct-page "
        "operands under a known one"
    )
    print(
        f"  data bank       {ops['dbr']} of {ops['dbr'] + ops['dbr?']} absolute "
        "operands under a known one"
    )
    print(f"  unresolved      {len(graph.unresolved)} call targets")
    for name in graph.unresolved:
        print(f"    {name}")
    top = sorted(
        (-len(graph.callers[addr]), preferred(graph.by_addr[addr]))
        for addr in graph.callers
    )[:15]
    print("\n  most-called")
    for count, name in ((-c, n) for c, n in top):
        print(f"    {count:>5}  {name}")
    return 0


# --------------------------------------------------------------------------
# yi closure


def run_closure(args: argparse.Namespace) -> int:
    graph = command_graph(args, args.feature)
    entry = args.label
    addr = parse_address(entry)
    if entry not in graph.labels and addr is not None and graph.by_addr.get(addr):
        entry = preferred(graph.by_addr[addr])
    if entry not in graph.labels:
        print(
            f'error: unknown label "{entry}" -- try: yi xref --search {entry}',
            file=sys.stderr,
        )
        return 1
    depth = args.depth if args.depth is not None else math.inf
    excludes = tuple(re.compile(x) for x in args.exclude)
    order, skipped = closure(graph, entry, depth, excludes, not args.no_refs)
    within = f" within depth {args.depth}" if args.depth is not None else ""
    print(f"  {entry}: {len(order)} routine(s) reachable{within}\n")
    width = max(len(n.name) for n in order)
    for node in order:
        rec = node.label
        print(
            f"    {node.depth:>2}  {node.name:<{width}}  "
            f"{format_address(rec.addr)}  {rec.where}".rstrip()
        )
    if skipped:
        print(f"\n  excluded ({len(skipped)}): {', '.join(skipped)}")
    if args.source or args.out:
        text = "\n".join(bundle(graph, order, args.src)) + "\n"
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(text, encoding="utf-8")
            print(f"\n  source written to {args.out}")
        else:
            print("\n" + text, end="")
    return 0


# --------------------------------------------------------------------------
# The parsers


#: What the analysis commands do with the assets root, the output and a feature.
_ASSETS = "assets root, for building the symbols"
_OUTPUT = "where the symbols and the graph cache live"
_FEATURE = "answer for a build with this feature on"


def add_analysis_commands(commands) -> None:
    """Register ``symbol``, ``xref`` and ``closure`` on the ``yi`` parser."""
    symbol = commands.add_parser(
        "symbol",
        help="a label's or define's address, or what is at an address",
        description=TARGET_GRAMMAR,
    )
    symbol.add_argument(
        "query", help="a label, a !define, an address like $00:8062, or LABEL+N"
    )
    add_tree_arguments(symbol, _ASSETS, _OUTPUT)
    add_feature_argument(symbol, _FEATURE)
    symbol.set_defaults(run=run_symbol)

    xref = commands.add_parser(
        "xref",
        help="a label's call and reference sites, callees and accesses; the "
        "instructions reading and writing memory",
        description=ADDRESS_GRAMMAR,
    )
    xref.add_argument("name", nargs="?", help="a label, a !define or an address")
    xref.add_argument("--search", metavar="REGEX", help="labels and defines matching")
    xref.add_argument(
        "--readers", metavar="NAME", help="the instructions reading a !define/address"
    )
    xref.add_argument(
        "--writers", metavar="NAME", help="the instructions writing a !define/address"
    )
    xref.add_argument("--stats", action="store_true", help="graph summary")
    add_tree_arguments(xref, _ASSETS, _OUTPUT)
    add_feature_argument(xref, _FEATURE)
    xref.set_defaults(run=run_xref)

    cl = commands.add_parser(
        "closure",
        help="a routine and everything it transitively calls",
        description=ADDRESS_GRAMMAR,
    )
    cl.add_argument("label", help="a label, or the address of one")
    cl.add_argument("--depth", type=int, help="limit the walk's depth")
    cl.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="REGEX",
        help="stop at labels matching; repeatable",
    )
    cl.add_argument(
        "--no-refs", action="store_true", help="follow calls only, not code refs"
    )
    cl.add_argument("--source", action="store_true", help="print each routine's source")
    cl.add_argument("--out", type=Path, help="write the source bundle to a file")
    add_tree_arguments(cl, _ASSETS, _OUTPUT)
    add_feature_argument(cl, _FEATURE)
    cl.set_defaults(run=run_closure)
