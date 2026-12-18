"""Which normal sprites set their own hitbox, and which never read what the
hitbox decides, from the routines each one's code reaches.

The spawn seeds a slot's hitbox, a center offset and two half-extents, from
the shape its collision word names (``DATA_sprite_hitbox_shapes``); the
SuperFX pass ``FXCODE_098084`` turns them each frame into the box's center,
the distance to Yoshi, the side he is on and whom the box touches
(``docs/yi/sprite-state-engine.md`` §4.2). A sprite's own code is what its
four pointer rows reach, walked as :func:`yi_tools.closure.closure` walks,
never into the seeding routines; past another sprite's entry point (a morph
runs the new sprite's Init) its reads count and its writes do not. That
code then:

* **own** -- stores into the slot's hitbox (a 65816 store ``,x``, or a
  SuperFX store through a pointer into the hitbox words): the shape is only
  the starting one. The size is kept where every store of each half-extent
  is one positive constant;
* **none** -- reads neither the hitbox nor anything the pass derives from it
  (a 65816 ``,x`` read or a SuperFX read): what touches the sprite is its
  own code's test. The tongue and the sprite-vs-sprite pass still read the
  box when its collision word lets them, which the reader of this verdict
  checks;
* **undecided** -- would be *none*, but reaches code that reads the fields
  through ``,y`` or no index (another slot's, or its own through ``TXY``) or
  jumps through a pointer the walk cannot follow, or other code tests its
  ID, or code that spawns it is in no sprite's routines or reads other
  slots' fields: any of those may read its box.

Every other sprite reads the box as seeded. This is a reading of the source
text, like :mod:`yi_tools.sprite_id_sites`; ``uv run yi bases --write``
checks it in as :mod:`yi_tools.sprite_hitbox_table`.

Standard library only.
"""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from yi_tools.codegraph import CodeGraph
from yi_tools.custom_sprites import NORMAL_IDS, POINTER_TABLES, read_tables
from yi_tools.sprite_id_sites import OTHER_TEST, Scan
from yi_tools.sprite_id_sites import scan as id_scan
from yi_tools.sprite_scan import (
    INDEXED,
    Context,
    build_context,
    parse_op,
    routine_spans,
)
from yi_tools.symbols_memory import canonical

#: The slot's hitbox, as the spawn seeds it: the four words' defines.
HITBOX = (
    "EXRAM_YI_Level_NorSpr_HitboxXCenterOffsetLo",
    "EXRAM_YI_Level_NorSpr_HitboxYCenterOffsetLo",
    "EXRAM_YI_Level_NorSpr_HitboxHalfWidthLo",
    "EXRAM_YI_Level_NorSpr_HitboxHalfHeightLo",
)
#: The half-extents, whose constants make a size.
HALF_WIDTH, HALF_HEIGHT = HITBOX[2:]
#: What ``FXCODE_098084`` derives from it, by define and bytes: the box's
#: center, the distance to Yoshi, the side he is on, the delta to the
#: sprite it touches and who that is.
DERIVED = (
    ("EXRAM_YI_Level_NorSpr_HitboxXCenterLo", 4),
    ("EXRAM_YI_Level_NorSpr_XDistFromYoshiLo", 4),
    ("EXRAM_YI_Level_NorSpr_YoshiXSide", 2),
    ("EXRAM_YI_Level_NorSpr_CollXDeltaLo", 4),
    ("EXRAM_YI_Level_NorSpr_CurrentlyCollidingSlot", 1),
)
#: The table the seeding routines read: a routine that reads it seeds a
#: slot, a spawned one, and is left out of a sprite's own code.
SHAPES = "DATA_sprite_hitbox_shapes"
#: The spawn entries, which reach the seeding.
SPAWN_NAME = re.compile(r"spawn_sprite")

_STORES = frozenset({"STA", "STZ", "STX", "STY"})
_RMW = frozenset({"INC", "DEC", "ASL", "LSR", "ROL", "ROR", "TSB", "TRB"})
_LOADS = {"STA": "LDA", "STX": "LDX", "STY": "LDY"}
#: A jump or call through a pointer held in memory.
_POINTER_JUMP = re.compile(r"^(JMP|JML|JSR|JSL)(\.[bwl])?\s*[\[(]\s*\$", re.I)

#: Why an ID with no access of its own is undecided.
TOLD_BY_OTHERS = "other code tests its ID"
SPAWNED_BY_OTHERS = "spawned by code in no sprite's routines, or that reads other slots"

OWN = "own"
NONE = "none"
UNDECIDED = "undecided"


@dataclass(frozen=True)
class Access:
    """One line of a sprite's code that touches the hitbox or what follows
    from it."""

    #: ``write``, ``read`` (its own slot's), ``other`` (another index) or
    #: ``jump`` (through a pointer).
    kind: str
    label: str
    file: str
    line: int
    #: For a write: the define written, and the constant stored when one is.
    field: str = ""
    value: int | None = None


@dataclass(frozen=True)
class Verdict:
    """What the code says of one sprite's hitbox."""

    kind: str
    #: For :data:`OWN`, ``(width, height)`` in pixels when every store of
    #: each half-extent is one constant.
    size: tuple[int, int] | None = None
    #: The accesses behind it.
    accesses: tuple[Access, ...] = ()


@dataclass
class _Fields:
    """The bytes of the fields, by canonical address, and their defines."""

    hitbox: dict[int, str] = field(default_factory=dict)
    derived: dict[int, str] = field(default_factory=dict)

    def gsu(self, addr: int) -> str | None:
        offset = addr & 0xFFFF
        for table in (self.hitbox, self.derived):
            for at, name in table.items():
                if at & 0xFFFF == offset and at >> 16 == 0x70:
                    return name
        return None


def _fields(ctx: Context) -> _Fields:
    found = _Fields()
    for name in HITBOX:
        base = canonical(ctx.defines[name])
        for offset in range(2):
            found.hitbox[base + offset] = name
    for name, size in DERIVED:
        base = canonical(ctx.defines[name])
        for offset in range(size):
            found.derived[base + offset] = name
    return found


def _operand_field(ctx: Context, fields: _Fields, operand: str) -> tuple[str, str]:
    """The hitbox or derived define a 65816 operand names, and whether it is
    ``hitbox`` or ``derived``; ``("", "")`` for any other."""
    bare = INDEXED.sub("", operand.strip())
    if not bare or bare[0] in "#([":
        return "", ""
    number = ctx.value(bare)
    if number is None:
        return "", ""
    for addr in (canonical(number), canonical(number & 0xFFFF)):
        if addr in fields.hitbox:
            return fields.hitbox[addr], "hitbox"
        if addr in fields.derived:
            return fields.derived[addr], "derived"
    return "", ""


def _accesses_65816(
    ctx: Context, fields: _Fields, file: str, first: int, last: int, label: str
) -> list[Access]:
    found: list[Access] = []
    previous = ""
    for number, statement in ctx.file_statements(file):
        if number < first:
            continue
        if number > last:
            break
        if _POINTER_JUMP.match(statement):
            found.append(Access("jump", label, file, number))
        parsed = parse_op(statement)
        if parsed is None:
            previous = ""
            continue
        mnemonic, operand = parsed
        name, kind = _operand_field(ctx, fields, operand)
        if name:
            own = operand.replace(" ", "").lower().endswith(",x")
            writes = mnemonic in _STORES or mnemonic in _RMW
            if not own:
                found.append(Access("other", label, file, number, name))
            elif writes and kind == "hitbox":
                found.append(
                    Access(
                        "write",
                        label,
                        file,
                        number,
                        name,
                        _stored(mnemonic, previous, ctx),
                    )
                )
            elif not writes:
                found.append(Access("read", label, file, number, name))
        previous = statement
    return found


def _stored(mnemonic: str, previous: str, ctx: Context) -> int | None:
    """The constant a store writes: zero for ``STZ``, the immediate its
    register's load just before it set."""
    if mnemonic == "STZ":
        return 0
    if mnemonic not in _LOADS:
        return None
    parsed = parse_op(previous)
    if parsed is None or parsed[0] != _LOADS[mnemonic] or not parsed[1].startswith("#"):
        return None
    value = ctx.value(parsed[1])
    return None if value is None else value & 0xFFFF


def _accesses_gsu(graph: CodeGraph, fields: _Fields, rec) -> list[Access]:
    """A SuperFX routine's accesses, from what the graph credits it with: a
    pointer's constant base, as a 65816 ``,x`` operand is credited."""
    found: list[Access] = []
    for kind, names, addrs in (
        ("write", rec.writes, rec.writes_at),
        ("write", rec.rmw, rec.rmw_at),
        ("read", rec.reads, rec.reads_at),
    ):
        named = [graph.defines[name].addr for name in names if name in graph.defines]
        for addr in [*named, *addrs]:
            if addr is None:
                continue
            name = fields.gsu(addr)
            if name is None:
                continue
            if kind == "write" and name not in HITBOX:
                kind = "read"
            found.append(Access(kind, rec.name, rec.file or "", rec.line or 0, name))
    return found


def _seeders(graph: CodeGraph) -> set[int]:
    """The routines a sprite's code is not followed into: those that read
    :data:`SHAPES` and the spawn entries, which seed a spawned slot. A
    routine reads it when its tail does, as the walk credits a routine with
    its tail's accesses: every label from which the read runs is one."""
    found = {
        graph.labels[name].addr
        for name in (graph.tails_referencing(SHAPES) if SHAPES in graph.labels else ())
    }
    found |= {
        rec.addr
        for name, rec in graph.labels.items()
        if SPAWN_NAME.search(name) and "despawn" not in name
    }
    return found


def _walk(
    graph: CodeGraph, roots: Iterable[str], stop: set[int], foreign: set[int]
) -> tuple[list, list]:
    """The routines ``roots`` reach as :func:`yi_tools.closure.closure`
    walks, never into ``stop``: those reached without passing through
    ``foreign`` (another sprite's entry points), and those only through one."""
    seen: set[int] = set()
    held, later = _visit(graph, deque(roots), stop, foreign, seen)
    beyond, _ = _visit(graph, deque(later), stop, set(), seen)
    return held, beyond


def _visit(
    graph: CodeGraph, queue: deque, stop: set[int], foreign: set[int], seen: set[int]
):
    """The routines the walk from ``queue`` reaches, and the names in
    ``foreign`` it stopped at."""
    found: list = []
    stopped: list[str] = []
    while queue:
        name = queue.popleft()
        rec = graph.labels[name]
        if rec.addr in seen or rec.addr in stop:
            continue
        if rec.addr in foreign:
            stopped.append(name)
            continue
        seen.add(rec.addr)
        found.append(graph.declaration(name))
        queue.extend(rec.calls)
        queue.extend(r for r in rec.refs if graph.labels[r].code)
    return found, stopped


def classify(
    graph: CodeGraph,
    src_dir: Path,
    entries: Mapping[int, Iterable[str]],
    told: Iterable[int] = (),
    spawned: Mapping[int, Iterable[tuple[str, int]]] | None = None,
) -> dict[int, Verdict]:
    """Each ID's :class:`Verdict` from the routines its ``entries`` reach;
    an ID that reads the hitbox as seeded is absent.

    Code reached only through another ID's entry point (a morph runs the
    new sprite's Init) is read but sets no hitbox of the ID's. An ID that
    would be :data:`NONE` is :data:`UNDECIDED` where other code may read its
    box: it is in ``told``, the IDs other code tests, or a site in
    ``spawned`` (by ID, ``(file, line)`` of each site that spawns it) is in
    no sprite's code, or in code that reads another slot's fields."""
    ctx = build_context(graph, src_dir)
    fields = _fields(ctx)
    spans = routine_spans(graph)
    stop = _seeders(graph)
    named = {
        id: [name for name in dict.fromkeys(names) if name in graph.labels]
        for id, names in entries.items()
    }
    every = {graph.labels[name].addr for names in named.values() for name in names}
    cache: dict[int, list[Access]] = {}

    def accesses(rec) -> list[Access]:
        if rec.addr not in cache:
            if "/SuperFX/" in f"/{rec.file}":
                cache[rec.addr] = _accesses_gsu(graph, fields, rec)
            else:
                end = rec.end or next(
                    (
                        last
                        for first, last in spans.get(rec.file, ())
                        if first <= rec.line <= last
                    ),
                    rec.line,
                )
                cache[rec.addr] = _accesses_65816(
                    ctx, fields, rec.file, rec.line, end, rec.name
                )
        return cache[rec.addr]

    found: dict[int, list[Access]] = {}
    reached: dict[int, list[tuple[str, int, int]]] = {}
    for id, roots in named.items():
        own = {graph.labels[name].addr for name in roots}
        held, beyond = _walk(graph, roots, stop, every - own)
        made: list[Access] = []
        reached[id] = []
        for recs, foreign in ((held, False), (beyond, True)):
            for rec in recs:
                if not rec.file or not rec.line:
                    continue
                reached[id].append((rec.file, rec.line, rec.end or rec.line))
                for one in accesses(rec):
                    if foreign and one.kind == "write":
                        one = Access("read", one.label, one.file, one.line, one.field)
                    made.append(one)
        found[id] = list({(a.kind, a.file, a.line, a.field): a for a in made}.values())

    def spawners(file: str, line: int) -> set[int]:
        return {
            id
            for id, held in reached.items()
            if any(f == file and first <= line <= last for f, first, last in held)
        }

    looks = {
        id for id, made in found.items() if any(one.kind == "other" for one in made)
    }
    told = set(told)
    verdicts: dict[int, Verdict] = {}
    for id, made in found.items():
        kinds = {one.kind for one in made}
        if "write" in kinds:
            writes = tuple(one for one in made if one.kind == "write")
            verdicts[id] = Verdict(OWN, _size(writes), writes)
        elif "read" in kinds:
            continue
        elif kinds:
            verdicts[id] = Verdict(UNDECIDED, None, tuple(made))
        elif id in told:
            verdicts[id] = Verdict(
                UNDECIDED, None, (Access("told", TOLD_BY_OTHERS, "", 0),)
            )
        else:
            sites = list((spawned or {}).get(id, ()))
            by = [spawners(file, line) - {id} for file, line in sites]
            if any(not one or one & looks for one in by):
                verdicts[id] = Verdict(
                    UNDECIDED,
                    None,
                    (Access("spawned", SPAWNED_BY_OTHERS, "", 0),),
                )
            else:
                verdicts[id] = Verdict(NONE)
    return verdicts


def _size(writes: tuple[Access, ...]) -> tuple[int, int] | None:
    """The box the writes give, ``2 * half-extent`` each way, when each
    half-extent is written and every write of it is one constant."""
    halves = []
    for name in (HALF_WIDTH, HALF_HEIGHT):
        values = {one.value for one in writes if one.field == name}
        if len(values) != 1 or None in values:
            return None
        half = values.pop()
        if not 0 < half < 0x8000:
            return None
        halves.append(half)
    width, height = halves
    return 2 * width, 2 * height


def scan(
    graph: CodeGraph, src_dir: Path, ids: Scan | None = None
) -> dict[int, Verdict]:
    """Every normal sprite's :class:`Verdict`, from its four pointer rows in
    the tree ``src_dir``, and ``ids``, :func:`yi_tools.sprite_id_sites.scan`'s
    answer for it (made when not given)."""
    tables = read_tables(src_dir)
    entries = {id: [tables[label][id] for label in POINTER_TABLES] for id in NORMAL_IDS}
    ids = ids or id_scan(graph, src_dir)
    told = {
        id
        for id, held in ids.findings.items()
        if any(one.kind == OTHER_TEST for one in held)
    }
    spawned = {
        id: [(spawn.file, spawn.line) for spawn in held]
        for id, held in ids.spawned.items()
    }
    return classify(graph, src_dir, entries, told, spawned)
