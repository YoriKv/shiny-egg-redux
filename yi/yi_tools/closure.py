"""A routine and everything it reaches, as one bundle.

:func:`closure` walks the call graph breadth-first from one label; each address
is visited once, so a routine reached under two names appears once. Refs are
followed too when they name code, which is what carries a walk from the 65816
across the SuperFX trampoline (``LDA.w #FXCODE_x`` before the ``JSL``) and
into a dispatch table's entries; a data table is neither listed nor entered.
:func:`bundle` then prints each routine's source under a one-line marker.
"""

from __future__ import annotations

import math
import re
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from yi_tools.codegraph import CodeGraph, Label
from yi_tools.symbols import format_address


@dataclass(frozen=True)
class Reached:
    #: The name shown: the one the walk arrived by, or for a label no line
    #: declares (``FXCODE_*``), an alias that has a declaration.
    name: str
    depth: int
    label: Label


def closure(
    graph: CodeGraph,
    entry: str,
    depth: float = math.inf,
    excludes: tuple[re.Pattern[str], ...] = (),
    follow_refs: bool = True,
) -> tuple[list[Reached], list[str]]:
    """Every routine ``entry`` reaches within ``depth``, in walk order, and the
    names ``excludes`` stopped the walk at."""
    order: list[Reached] = []
    skipped: list[str] = []
    seen: set[int] = set()
    queue: deque[tuple[str, int]] = deque([(entry, 0)])
    while queue:
        name, level = queue.popleft()
        rec = graph.labels[name]
        if rec.addr in seen:
            continue
        seen.add(rec.addr)
        if any(rx.search(name) for rx in excludes):
            skipped.append(name)
            continue
        shown = graph.declaration(name)
        order.append(Reached(shown.name, level, shown))
        if level >= depth:
            continue
        targets = list(rec.calls)
        if follow_refs:
            targets += [r for r in rec.refs if graph.labels[r].code]
        for target in targets:
            if graph.labels[target].addr not in seen:
                queue.append((target, level + 1))
    return order, skipped


def routine_source(label: Label, src_dir: Path) -> list[str]:
    """The lines from the label's declaration to the end of its routine."""
    if label.file is None:
        return []
    lines = (src_dir / label.file).read_text(encoding="latin-1").split("\n")
    return lines[label.line - 1 : label.end]


def bundle(graph: CodeGraph, order: list[Reached], src_dir: Path) -> list[str]:
    """The routines' source, each under a marker naming its depth, address and
    place, and a line of what it calls and touches."""
    out: list[str] = []
    memory = graph.memory()
    for node in order:
        rec = node.label
        where = rec.where or "no source"
        out.append(
            f"; ==== [{node.depth}] {node.name}  {format_address(rec.addr)}  "
            f"{where} ===="
        )
        aliases = [n for n in graph.by_addr[rec.addr] if n != node.name]

        def touched(names: list[str], at: list[int]) -> list[str]:
            bare = [format_address(a) for a in at if a not in memory.by_addr]
            return [f"!{d}" for d in names] + bare

        for title, items in (
            ("aliases", aliases),
            ("calls", rec.calls),
            ("reads", touched(rec.reads, rec.reads_at)),
            ("writes", touched(rec.writes, rec.writes_at)),
            ("rmw", touched(rec.rmw, rec.rmw_at)),
        ):
            if items:
                out.append(f";   {title}: {', '.join(items)}")
        out += routine_source(rec, src_dir) or ["; (no source)"]
        out.append("")
    return out
