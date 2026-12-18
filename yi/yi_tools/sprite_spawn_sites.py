"""Where code spawns a normal sprite, and which ID, on both CPUs.

The other half of :mod:`yi_tools.sprite_id_sites`: that module finds where
code reads a slot's ID; this one where code gives a slot one. Both read the
source through :mod:`yi_tools.sprite_scan`. A site is

* **a spawn** -- a call of a 65816 spawn entry (a label named
  ``CODE_spawn_sprite...``), the ID in A, or a SuperFX ``IWT R15`` to
  ``CODE_gsu_spawn_sprite...``, the ID in R5. Only the
  ``CODE_spawn_sprite_init`` entries give the slot the state that runs the
  sprite's Init; the others start it alive (``CODE_spawn_sprite`` leaves its
  status as it was), its Init skipped, unless the code after the site
  stores an Init status into the slot or hands the slot to
  ``CODE_spr_state_init``. Code that then calls or branches to an Init row's
  routine by name runs that stock Init, not the row a replacement gives,
  except through :data:`INIT_MACRO`, which runs the row;
* **a morph** -- a store into a live slot's ID field
  (``!EXRAM_YI_Level_NorSpr_SpriteID``), outside the spawn entries, or a
  SuperFX store of a constant into the ID array. It keeps the slot's
  status, so Init runs only as after a spawn.

What the ID is, :func:`spawns` reads back from the site: a literal, the
entries of a ``dw`` table indexed there, or the spawning sprite's own ID
with a constant (or a table's entries) added, a family's arithmetic. A
sprite's own ID unchanged respawns what is already there and is no spawn of
anything. A store of zero clears a slot. Anything else -- an ID kept in a
field, passed on the stack, read from level data -- is **computed** and
names no ID, unless :data:`TRACED` gives its IDs, read by hand.

The 65816 walk goes back from the site through the instructions that leave
A alone, and through every branch, jump or call to a label it crosses; the
SuperFX one runs forward over each routine, a step per instruction
(:func:`yi_tools.sprite_scan.gsu_op`). Both read the source
text: a lead, which the emulator confirms for the sprites
``docs/yi/custom-sprites.md`` names.

Standard library only.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, replace

from yi_tools import asm_lex
from yi_tools.codegraph import NO_FALLTHROUGH, CodeGraph
from yi_tools.codegraph_gsu import SPLIT_DUAL
from yi_tools.custom_sprites import read_tables
from yi_tools.sprite_scan import (
    BRANCH_EQ,
    BRANCH_ORDER,
    KEEPS_FLAGS,
    Context,
    Found,
    build_context,
    gsu_op,
    gsu_register,
    label_lines,
    list_values,
    parse_op,
    reads_id,
    routine_spans,
)

#: What a site is.
SPAWN = "spawn"
MORPH = "morph"
#: The SuperFX register a ``CODE_gsu_spawn_sprite`` entry takes the ID in.
GSU_ID_REGISTER = 5
#: A spawn entry's name holds this.
SPAWN_NAME = "spawn_sprite"
#: An entry that runs the sprite's Init: its name holds this.
INIT_NAME = "spawn_sprite_init"
#: The pointer table of each ID's Init.
INIT_TABLE = "DATA_sprite_inits"
#: The slot status field, and the status that runs the sprite's Init.
STATUS_FIELD = "EXRAM_YI_Level_NorSpr_CurrentStatus"
INIT_STATUS = 0x02
#: The statuses ``DATA_sprite_state_routines`` sends to Init.
INIT_STATUSES = frozenset({0x02, 0x04})
#: The routines that run the Init row of the slot in X.
INIT_DISPATCH = ("CODE_spr_state_init", "CODE_spr_state_init_entry")
#: The macro of a site that calls an ID's stock Init by name, which a build
#: with a custom sprite in the ID sends to the ID's Init row
#: (``Features/CustomSpriteInit.asm``); ``_THEN_MAIN`` shares the prefix.
INIT_MACRO = "%CUSTOM_SPRITE_INIT"
#: The 65816 spawn entry that takes the slot in Y and keeps its status.
SPAWN_INTO = "CODE_spawn_sprite"
#: :attr:`Spawn.init` values: no Init, the Init row through the state
#: engine, or a stock Init routine the code names.
NO_INIT = ""
ROW_INIT = "row"
STOCK_INIT = "stock"
#: How :attr:`Spawn.said` words a site that runs a stock Init.
STOCK_INIT_SAID = "with the stock Init"
#: By label, the 65816 sites after which Init runs where the forward walk
#: (:func:`_init_after`) cannot see it, and which. Each must name exactly one
#: 65816 site that the walk says runs no Init, or :func:`spawns` raises.
#: ``CODE_02A0DF``: the locked door's Init makes itself a Door and branches
#: into the middle of ``CODE_init_door``.
INIT_BY_HAND: dict[str, str] = {"CODE_02A0DF": STOCK_INIT}
#: ``how`` for a site :data:`TRACED` gives the IDs of.
TRACED_HOW = "traced"

#: By label, the IDs a computed site gives, traced by hand
#: (``docs/yi/custom-sprites.md`` has where each comes from). The label must
#: name exactly one computed site, or :func:`spawns` raises. An ID past the
#: normal sprites' is no normal sprite and leaves the table:
#: ``CODE_0FBFEA`` is the retry screen's and the intro cutscene's spawn.
#: ``CODE_check_new_sprites``, the level loader, is not here: its IDs are the
#: placed records.
TRACED: dict[str, frozenset[int]] = {
    "CODE_01B2ED": frozenset({0x022, 0x023, 0x024, 0x025, 0x027, 0x028, 0x02A, 0x02B}),
    "CODE_03A27D": frozenset({0x0CB, 0x1A2}),
    "CODE_03F038": frozenset({0x115, 0x1A2}),
    "CODE_05827D": frozenset({0x022, 0x023, 0x024}),
    "CODE_05D613": frozenset({0x07B, 0x07C, 0x07D}),
    "CODE_07E411": frozenset({0x167, 0x168}),
    "CODE_0FBFEA": frozenset(range(0x22F, 0x245)),
    "CODE_11C4B2": frozenset({0x007, 0x009}),
    # The stock tiles of tag 7's page $5F, $5F00-$5F04.
    "CODE_0BD79A": frozenset(range(0x067, 0x06C)),
}

#: 65816 instructions that leave A as it was.
_KEEP_A = frozenset(
    """STA STX STY STZ LDX LDY CPX CPY CMP BIT PHA PHX PHY PHP PHB PHD PHK
    PLX PLY PLB PLP PLD SEP REP SEC CLC SEI CLI CLD SED CLV TAX TAY TXY TYX
    TXS TCD TCS INX INY DEX DEY NOP WDM""".split()
)
_CALLS = frozenset({"JSL", "JSR", "JML", "JMP"})
_PUSHES = frozenset("PHA PHX PHY PHP PHB PHD PHK PEA PEI PER".split())
_PULLS = frozenset("PLA PLX PLY PLP PLB PLD".split())
#: Data: code above it does not fall through into what follows.
_DATA = frozenset({"DB", "DW", "DL", "DD"})
_TABLE = re.compile(r"^([A-Za-z_]\w*)\s*,\s*[xyXY]$")


@dataclass(frozen=True)
class Spawn:
    """One site that gives a slot a sprite ID."""

    #: The label at or above the site, which names it.
    label: str
    file: str
    line: int
    #: ``65816`` or ``superfx``.
    cpu: str
    #: :data:`SPAWN` or :data:`MORPH`.
    kind: str
    #: How the ID is given: ``literal``, ``DATA_x``, ``own ID+1``,
    #: ``own ID+DATA_x``, or ``computed``.
    how: str
    #: The IDs it gives, for a literal or a table.
    ids: frozenset[int] = frozenset()
    #: Added to the spawning sprite's own ID, for family arithmetic.
    offsets: frozenset[int] = frozenset()
    #: Which Init runs: :data:`ROW_INIT`, the ID's Init row (a spawn
    #: through an Init entry, or an Init status stored after); :data:`STOCK_INIT`,
    #: a stock Init routine called by name; :data:`NO_INIT`, none.
    init: str = NO_INIT

    @property
    def said(self) -> str:
        """What the site is, as the generated table and ``yi bases`` say it:
        ``spawns (literal)``, ``spawns without Init (DATA_x)``, ``morphs
        (literal)``, ``morphs with Init (literal)``, ``spawns with the stock
        Init (literal)``."""
        verb = "morphs" if self.kind == MORPH else "spawns"
        if self.init == STOCK_INIT:
            verb += f" {STOCK_INIT_SAID}"
        elif self.init == ROW_INIT and self.kind == MORPH:
            verb += " with Init"
        elif self.init == NO_INIT and self.kind == SPAWN:
            verb += " without Init"
        return f"{verb} ({self.how})"


# ---------------------------------------------------------------------------
# What A holds at a 65816 site

#: A source of A's value: ``("k", values)`` constants, ``("own", None)`` the
#: slot's own ID, or ``("from", None)`` a value the walk cannot follow; each
#: with the set of numbers added after it, and the table that gave the
#: values or the offsets, or ``""``.
type _Source = tuple[str, frozenset[int] | None, frozenset[int], str]
#: An ``AND`` mask up to this leaves a few values the walk lists.
_MASKS = 0x3F
_INDIRECT = re.compile(r"^\(([A-Za-z_]\w*)\s*,\s*[xX]\)$")


def _shifted(sources: list[_Source], offsets: frozenset[int], table: str):
    return [
        (kind, values, frozenset(a + b for a in more for b in offsets), named or table)
        for kind, values, more, named in sources
    ]


def _before_push(statements: list[tuple[int, str]], index: int) -> int | None:
    """The index before the ``PHA`` a ``PLA`` at ``index + 1`` pulls, in its
    block; ``None`` where a label, a leave or another push is first."""
    balance = 0
    while index >= 0:
        statement = statements[index][1]
        index -= 1
        parsed = parse_op(statement)
        if statement.endswith(":") or parsed is None or parsed[0] in NO_FALLTHROUGH:
            return None
        if parsed[0] in _PULLS:
            balance += 1
        elif parsed[0] in _PUSHES:
            if balance == 0:
                return index if parsed[0] == "PHA" else None
            balance -= 1
    return None


def _before_if(statements: list[tuple[int, str]], index: int) -> int:
    """The index before the ``if`` an ``else`` at ``index + 1`` closes: the
    walk takes the ``else`` branch, the one the default build assembles."""
    depth = 0
    while index >= 0:
        word = statements[index][1].split()[0].lower()
        index -= 1
        if word == "endif":
            depth += 1
        elif word == "if":
            if depth == 0:
                return index
            depth -= 1
    return index


def _a_sources(
    ctx: Context,
    statements: list[tuple[int, str]],
    at: int,
    seen: frozenset[str] = frozenset(),
) -> list[_Source] | None:
    """Where A's value before ``statements[at]`` comes from, on every path
    back to its load; ``None`` where one path sets it some other way."""
    offsets = frozenset({0})
    table = ""
    found: list[_Source] = []
    crossed: list[str] = []
    index = at - 1
    while index >= 0:
        statement = statements[index][1]
        index -= 1
        if statement.endswith(":"):
            name = statement[:-1]
            crossed.append(name)
            if name in seen:
                continue
            if len(seen) >= 6:
                return None
            for other, (_, text) in enumerate(statements):
                parsed = parse_op(text)
                if (
                    parsed
                    and parsed[1] == name
                    and (
                        parsed[0] in BRANCH_EQ | BRANCH_ORDER | _CALLS | {"BRA", "BRL"}
                    )
                ):
                    more = _a_sources(ctx, statements, other, seen | {name})
                    if more is None:
                        return None
                    found += _shifted(more, offsets, table)
            continue
        parsed = parse_op(statement)
        if parsed is None:
            return None
        op, arg = parsed
        if op in ("IF", "ELSEIF", "ENDIF"):
            continue
        if op == "ELSE":
            index = _before_if(statements, index)
            continue
        if op == "PLA":
            index = _before_push(statements, index)
            if index is None:
                return None
            continue
        if op in NO_FALLTHROUGH or op in _DATA:
            if not found:
                found = _shifted(_dispatched(ctx, statements, crossed), offsets, table)
            return found
        if op == "LDA":
            if arg.startswith("#"):
                value = ctx.value(arg)
                if value is None:
                    return None
                return [*found, ("k", frozenset({value & 0xFFFF}), offsets, table)]
            if reads_id(ctx, arg):
                return [*found, ("own", None, offsets, table)]
            listed = _TABLE.match(arg)
            values = list_values(ctx, listed[1]) if listed else None
            if values:
                return [*found, ("k", frozenset(values), offsets, listed[1])]
        elif op in ("INC", "DEC") and arg in ("", "A"):
            step = 1 if op == "INC" else -1
            offsets = frozenset(o + step for o in offsets)
            continue
        elif op in ("ADC", "SBC"):
            sign = 1 if op == "ADC" else -1
            value = ctx.value(arg) if arg.startswith("#") else None
            if value is not None:
                offsets = frozenset(o + sign * value for o in offsets)
                continue
            listed = _TABLE.match(arg)
            values = list_values(ctx, listed[1]) if listed else None
            if values and not table:
                offsets = frozenset(o + sign * v for o in offsets for v in values)
                table = listed[1]
                continue
        elif op == "AND" and arg.startswith("#"):
            mask = ctx.value(arg)
            if mask is not None and mask <= _MASKS:
                masked = frozenset(v for v in range(mask + 1) if not v & ~mask)
                return [*found, ("k", masked, offsets, table or "masked")]
        elif op in _KEEP_A or op in BRANCH_EQ | BRANCH_ORDER:
            continue
        if offsets != {0}:
            return [*found, ("from", None, offsets, table)]
        return None
    return found


def _dispatched(
    ctx: Context, statements: list[tuple[int, str]], names: list[str]
) -> list[_Source]:
    """A on entry to a routine ``names`` label that no code falls or
    branches into: where it is a ``dw`` pointer table's entry called as
    ``JSR (table,x)`` after ``LDA ids,x``, the entry of ``ids`` at the same
    place."""
    found: list[_Source] = []
    for name in names:
        rec = ctx.graph.labels.get(name)
        sites = [] if rec is None else ctx.graph.ref_sites(name)
        for referrer in dict.fromkeys(site.label for site in sites):
            places = _places(ctx, referrer, rec.addr)
            if not places:
                continue
            for index, (_, text) in enumerate(statements):
                parsed = parse_op(text)
                called = _INDIRECT.match(parsed[1]) if parsed else None
                if not called or ctx.addr(called[1]) != ctx.addr(referrer):
                    continue
                ids = _loaded_list(ctx, statements, index)
                if ids is not None:
                    chosen = frozenset(ids[at] for at in places if at < len(ids))
                    found.append(("k", chosen, frozenset({0}), "a caller's table"))
    return found


def _places(ctx: Context, table: str, addr: int) -> list[int]:
    """Where in ``dw`` table ``table`` an entry names address ``addr``. The
    table runs to the next label at another address."""
    rec = ctx.graph.labels.get(table)
    if rec is None or not rec.file or not rec.line:
        return []
    entries: list[str] = []
    for line in ctx.lines(rec.file)[rec.line :]:
        code = asm_lex.code(line).strip()
        if not code:
            continue
        label, rest = asm_lex.split_label(code)
        if label and ctx.addr(label) != rec.addr:
            break
        if label:
            code = rest.strip()
            if not code:
                continue
        directive = asm_lex.directive(code)
        if directive is None or directive.mnemonic != "dw":
            break
        entries += [operand.written for operand in directive.operands()]
    return [at for at, entry in enumerate(entries) if ctx.addr(entry) == addr]


def _loaded_list(ctx: Context, statements, at: int) -> list[int] | None:
    """The ID list loaded into A by ``LDA ids,x`` shortly before
    ``statements[at]``, past instructions that leave A alone."""
    for index in range(at - 1, max(at - 8, -1), -1):
        parsed = parse_op(statements[index][1])
        if parsed is None:
            return None
        if parsed[0] == "LDA":
            listed = _TABLE.match(parsed[1])
            return list_values(ctx, listed[1]) if listed else None
        if parsed[0] not in _KEEP_A:
            return None
    return None


def _resolved(sources: list[_Source] | None) -> tuple[str, frozenset, frozenset]:
    """``how``, the IDs and the own-ID offsets ``sources`` give."""
    if not sources:
        return "computed", frozenset(), frozenset()
    ids: set[int] = set()
    offsets: set[int] = set()
    hows: list[str] = []
    for kind, values, added, table in sources:
        if kind == "k":
            ids |= {(v + o) & 0xFFFF for v in values for o in added}
            how = table or "literal"
        elif kind == "own":
            offsets |= added
            steps = "/".join(f"{o:+d}" for o in sorted(added) if o)
            how = f"own ID+{table}" if table else f"own ID{steps}"
        else:
            near = "/".join(f"${o & 0xFFFF:03X}" for o in sorted(added))
            how = f"computed from {near}"
        if how not in hows:
            hows.append(how)
    return ", ".join(hows), frozenset(ids), frozenset(offsets)


@dataclass(frozen=True)
class _Inits:
    """The addresses the 65816 walk tells an Init by."""

    #: The spawn entries that run Init, and :data:`SPAWN_INTO`.
    entries: frozenset[int]
    into: int
    #: :data:`INIT_DISPATCH`, and every Init row's routine.
    dispatch: frozenset[int]
    rows: frozenset[int]


#: 65816 instructions after which X or Y no longer holds what it did; a
#: pull gives back what its push saved.
_SETS_X = frozenset("LDX TAX TSX INX DEX".split())
_SETS_Y = frozenset("LDY TAY INY DEY".split())
_LEAVES = frozenset({"RTL", "RTS", "RTI"})
#: How far the walk goes: statements, and labels jumped to.
_WALK = 400


def _slot_registers(ctx, statements, index, kind, arg, inits) -> frozenset[str]:
    """The index registers holding the slot the site gives an ID to: Y after
    a spawn entry, and X too where a ``TXY`` just before hands
    :data:`SPAWN_INTO` the spawner's own slot; a morph's index."""
    if kind == MORPH:
        index_register = arg.rsplit(",", 1)[-1].strip().upper() if "," in arg else ""
        return frozenset({index_register} & {"X", "Y"})
    if ctx.addr(arg) != inits.into:
        return frozenset({"Y"})
    for back in range(index - 1, max(index - 6, -1), -1):
        parsed = parse_op(statements[back][1])
        if parsed is None or statements[back][1].endswith(":"):
            break
        if parsed[0] == "TXY":
            return frozenset({"X", "Y"})
        if parsed[0] in _SETS_X | _SETS_Y | {"TYX"}:
            break
    return frozenset({"Y"})


def _init_after(ctx, statements, index, slot, inits) -> str:
    """Which Init the code after ``statements[index]`` runs on the slot in
    the registers ``slot``: walking forward, through calls (taken to keep X
    and Y) and branches not taken, jumps to a label of the file, until the
    slot leaves the registers, the code leaves, or a store into the slot's
    status: an Init status, or the slot in X handed to
    :data:`INIT_DISPATCH` or :data:`INIT_MACRO`, runs its row; a call of or
    jump to an Init row's routine with the slot in X runs that stock Init."""
    labels = ctx.label_index(statements)
    held = set(slot)
    a: int | None = None
    seen: set[str] = set()
    pushed: list[str] = []
    at = index + 1
    for _ in range(_WALK):
        if at >= len(statements) or not (held or any(pushed)):
            return NO_INIT
        text = statements[at][1]
        at += 1
        if "X" in held and text.startswith(INIT_MACRO):
            return ROW_INIT
        parsed = parse_op(text)
        if text.endswith(":") or parsed is None:
            continue
        op, arg = parsed
        target = ctx.addr(arg.strip().removeprefix("#"))
        if "X" in held and target is not None:
            if target in inits.dispatch and (op in _CALLS or op == "LDA"):
                return ROW_INIT
            if target in inits.rows and (op in _CALLS or op in ("BRA", "BRL")):
                return STOCK_INIT
        if op in ("STA", "STZ") and STATUS_FIELD in arg:
            index_register = arg.rsplit(",", 1)[-1].strip().upper()
            if "," in arg and index_register in held:
                value = 0 if op == "STZ" else a
                return ROW_INIT if value in INIT_STATUSES else NO_INIT
            continue
        if op == "LDA":
            value = ctx.value(arg) if arg.startswith("#") else None
            a = None if value is None else value & 0xFFFF
        elif op not in _KEEP_A and op not in BRANCH_EQ | BRANCH_ORDER:
            a = None
        if op == "TYX":
            held = held | {"X"} if "Y" in held else held - {"X"}
        elif op == "TXY":
            held = held | {"Y"} if "X" in held else held - {"Y"}
        elif op in _SETS_X:
            held.discard("X")
        elif op in _SETS_Y:
            held.discard("Y")
        elif op in _PUSHES:
            pushed.append(op[2] if op in ("PHX", "PHY") and op[2] in held else "")
        elif op in _PULLS:
            saved = pushed.pop() if pushed else ""
            if op in ("PLX", "PLY"):
                held.discard(op[2])
                held |= {op[2]} if saved == op[2] else set()
        if op in _LEAVES:
            return NO_INIT
        if op in ("BRA", "BRL", "JMP", "JML"):
            name = arg.strip()
            if name not in labels or name in seen:
                return NO_INIT
            seen.add(name)
            at = labels[name] + 1
    return NO_INIT


def _sites_65816(
    ctx: Context, file: str, spans, labels, inits: _Inits
) -> Iterator[Spawn]:
    statements = ctx.file_statements(file)
    for index, (number, statement) in enumerate(statements):
        parsed = parse_op(statement)
        if parsed is None or not any(a <= number <= b for a, b in spans):
            continue
        op, arg = parsed
        named = _named(labels, file, number)
        if op in _CALLS and ctx.addr(arg) in ctx.spawns:
            kind = SPAWN
        elif op == "STA" and reads_id(ctx, arg) and SPAWN_NAME not in named:
            kind = MORPH
        else:
            continue
        how, ids, offsets = _resolved(_a_sources(ctx, statements, index))
        if kind == MORPH and ids == {0} and not offsets:
            continue
        if kind == SPAWN and ctx.addr(arg) in inits.entries:
            init = ROW_INIT
        else:
            slot = _slot_registers(ctx, statements, index, kind, arg, inits)
            init = _init_after(ctx, statements, index, slot, inits)
        yield Spawn(named, file, number, "65816", kind, how, ids, offsets, init)


def _named(labels, file: str, line: int) -> str:
    found = [name for at, name in labels.get(file, ()) if at <= line]
    return found[-1] if found else f"{file}:{line}"


# ---------------------------------------------------------------------------
# The SuperFX


#: SuperFX branches, each followed by one delay-slot instruction.
_GSU_BRANCHES = frozenset("BRA BGE BLT BNE BEQ BPL BMI BCC BCS BVC BVS".split())


def _merged(states: list[list]) -> list:
    """The registers where ``states`` meet: a value all agree on, the
    constants of any that differ only in them, else nothing known."""
    found = []
    for held in zip(*states, strict=True):
        if all(one == held[0] for one in held):
            found.append(held[0])
        elif all(one and one[0] in ("k", "kset") for one in held):
            values = set()
            for one in held:
                values |= {one[1]} if one[0] == "k" else set(one[1])
            found.append(("kset", frozenset(values)))
        else:
            found.append(None)
    return found


def _sites_gsu(ctx: Context, file: str, spans, labels, entries) -> Iterator[Spawn]:
    """One forward pass over each routine, the registers carried along
    forward branches (after their delay slot) and met at their label."""
    lines = ctx.lines(file)
    for first, last in spans:
        regs: list = [("arg", n, 0) for n in range(16)]
        sreg = dreg = 0
        pending = None
        out: defaultdict[int, Found] = defaultdict(Found)
        incoming: defaultdict[str, list[list]] = defaultdict(list)
        branch: tuple[str, bool] | None = None
        dead = linked = False
        held_spawns: list[Spawn] = []
        for number in range(first, last + 1):
            name, rest = asm_lex.split_label(asm_lex.code(lines[number - 1]).strip())
            if name:
                states = incoming.pop(name, [])
                if not dead:
                    states.append(regs)
                regs = _merged(states) if states else [None] * 16
                dead = False
            for op in SPLIT_DUAL.split(rest):
                found = re.match(r"^([A-Za-z][A-Za-z0-9]*)(?:\s+(.*))?$", op.strip())
                if not found:
                    continue
                mnemonic = found[1].upper()
                args = [a.strip() for a in (found[2] or "").split(",")]
                a0 = args[0] if args else None
                a1 = args[1] if len(args) > 1 else None
                if mnemonic in ("TO", "FROM", "WITH"):
                    n = gsu_register(a0)
                    if n is not None:
                        if mnemonic != "FROM":
                            dreg = n
                        if mnemonic != "TO":
                            sreg = n
                    continue
                if mnemonic not in ("ALT1", "ALT2", "ALT3", "CACHE"):
                    site = _gsu_site(ctx, mnemonic, a0, a1, regs, sreg, entries)
                    if site is not None:
                        kind, held = site
                        how, ids = _gsu_value(held)
                        named = _named(labels, file, number)
                        if kind == SPAWN or (ids and ids != {0}):
                            held_spawns.append(
                                Spawn(named, file, number, "superfx", kind, how, ids)
                            )
                    if _starts_init(mnemonic, a0, regs, sreg):
                        last_spawn = _last_spawn(held_spawns)
                        if last_spawn is not None:
                            held_spawns[last_spawn] = replace(
                                held_spawns[last_spawn], init=ROW_INIT
                            )
                    if mnemonic in _GSU_BRANCHES:
                        pending = None
                        branch = (a0 or "", mnemonic == "BRA")
                        continue
                    if mnemonic != "NOP":
                        near = _near(ctx, mnemonic, a0, regs, sreg, dreg)
                        status = _status_after(ctx, mnemonic, a0, a1, regs, sreg, dreg)
                        made = gsu_op(
                            ctx,
                            mnemonic,
                            a0,
                            a1,
                            number,
                            regs,
                            sreg,
                            dreg,
                            out,
                            pending,
                        )
                        if near is not None and regs[dreg] is None:
                            regs[dreg] = ("from", near)
                        if status is not None:
                            regs[status] = _STATUS
                        if made is not None or mnemonic not in KEEPS_FLAGS:
                            pending = made
                        sreg = dreg = 0
                jumps = mnemonic in ("JMP", "LJMP", "STOP") or (
                    mnemonic == "IWT" and gsu_register(a0) == 15 and not linked
                )
                linked = mnemonic == "LINK"
                if branch is not None and not jumps:
                    target, always = branch
                    incoming[target].append(list(regs))
                    dead = dead or always
                    branch = None
                elif jumps:
                    dead = True
        yield from held_spawns


#: A register holding the slot status field's address plus a slot offset.
_STATUS = ("status",)


def _status_after(ctx, mnemonic, a0, a1, regs, sreg, dreg) -> int | None:
    """The register this instruction leaves holding the status field's
    address: an ``IWT`` of it, or an ``ADD`` (of the slot offset) to it."""
    if mnemonic == "IWT" and (a1 or "").strip().startswith("#"):
        status = ctx.defines[STATUS_FIELD] & 0xFFFF
        if ctx.value(a1 or "") == status:
            return gsu_register(a0)
    if mnemonic == "ADD" and regs[sreg] == _STATUS:
        return dreg
    return None


def _starts_init(mnemonic, a0, regs, sreg) -> bool:
    """Whether this is a store of the Init status through the status field."""
    n = gsu_register(a0) if mnemonic == "STW" and a0 else None
    return n is not None and regs[n] == _STATUS and regs[sreg] == ("k", INIT_STATUS)


def _last_spawn(found: list[Spawn]) -> int | None:
    for index in range(len(found) - 1, -1, -1):
        if found[index].kind == SPAWN:
            return index
    return None


def _gsu_site(ctx, mnemonic, a0, a1, regs, sreg, entries):
    """``(kind, value)`` where this instruction spawns or morphs: an
    ``IWT R15`` to a spawn entry, and R5 then; a store into the ID array,
    and the register stored, unless it is the routine's own entry value,
    which a spawn entry stores."""
    if mnemonic == "IWT" and gsu_register(a0) == 15:
        target = (a1 or "").strip().removeprefix("#")
        if ctx.addr(target) in entries:
            return SPAWN, regs[GSU_ID_REGISTER]
        return None
    if mnemonic == "STW":
        address = regs[gsu_register(a0)] if gsu_register(a0) is not None else None
        held = regs[sreg]
        if address == ("p", 0) and not (held and held[0] == "arg"):
            return MORPH, held
    return None


def _near(ctx, mnemonic, a0, regs, sreg, dreg) -> int | None:
    """The constant an ``ADD`` into the ID register adds to a value the
    pass does not know: the first ID of a family."""
    if mnemonic != "ADD" or dreg != GSU_ID_REGISTER:
        return None
    n = gsu_register(a0)
    if n is not None:
        other = regs[n]
    else:
        number = ctx.value(a0 or "") if (a0 or "").startswith("#") else None
        other = None if number is None else ("k", number)
    for one in (regs[sreg], other):
        if one and one[0] == "k":
            return one[1] & 0xFFFF
    return None


def _gsu_value(held) -> tuple[str, frozenset[int]]:
    if held and held[0] == "k":
        return "literal", frozenset({held[1] & 0xFFFF})
    if held and held[0] == "kset":
        return "literal", frozenset(one & 0xFFFF for one in held[1])
    if held and held[0] == "from":
        return f"computed from ${held[1]:03X}", frozenset()
    return "computed", frozenset()


# ---------------------------------------------------------------------------
# The sites


def spawns(graph: CodeGraph, src_dir) -> tuple[Spawn, ...]:
    """Every site that spawns or morphs a normal sprite the build assembled,
    on both CPUs, in file and line order."""
    ctx = build_context(graph, src_dir)
    labels = label_lines(graph)
    routines = routine_spans(graph)
    entries = frozenset(
        rec.addr
        for name, rec in graph.labels.items()
        if name.startswith("CODE_gsu_" + SPAWN_NAME)
    )
    rows = read_tables(src_dir)[INIT_TABLE]
    inits = _Inits(
        frozenset(rec.addr for name, rec in graph.labels.items() if INIT_NAME in name),
        graph.labels[SPAWN_INTO].addr,
        frozenset(graph.labels[name].addr for name in INIT_DISPATCH),
        frozenset(graph.labels[name].addr for name in rows if name in graph.labels),
    )
    found: list[Spawn] = []
    for file in sorted(routines):
        spans = routines[file]
        if "/SuperFX/" in f"/{file}":
            found += _sites_gsu(ctx, file, spans, labels, entries)
        else:
            found += _sites_65816(ctx, file, spans, labels, inits)
    return traced(by_hand(tuple(found)))


def by_hand(found: tuple[Spawn, ...], table=INIT_BY_HAND) -> tuple[Spawn, ...]:
    """``found`` with each 65816 site ``table`` names given its Init.
    Raises :class:`ValueError` naming a label that names no 65816 site the
    walk says runs no Init, or more than one: the table no longer matches
    the code."""
    for label in table:
        named = [
            one
            for one in found
            if one.label == label and one.cpu == "65816" and one.init == NO_INIT
        ]
        if len(named) != 1:
            raise ValueError(
                f"the Init by hand at {label} names {len(named)} sites without "
                f"Init, not one: correct INIT_BY_HAND in yi_tools.sprite_spawn_sites"
            )
    return tuple(
        replace(one, init=table[one.label])
        if one.label in table and one.cpu == "65816" and one.init == NO_INIT
        else one
        for one in found
    )


def traced(found: tuple[Spawn, ...], table=TRACED) -> tuple[Spawn, ...]:
    """``found`` with each computed site ``table`` names given its traced
    IDs. Raises :class:`ValueError` naming a label that names no computed
    site, or more than one: the hand table no longer matches the code."""
    computed = [one for one in found if not one.ids and not one.offsets]
    for label in table:
        named = [one for one in computed if one.label == label]
        if len(named) != 1:
            raise ValueError(
                f"the traced spawn {label} names {len(named)} computed sites, "
                f"not one: correct TRACED in yi_tools.sprite_spawn_sites"
            )
    return tuple(
        replace(one, how=TRACED_HOW, ids=table[one.label])
        if one.label in table and not one.ids and not one.offsets
        else one
        for one in found
    )
