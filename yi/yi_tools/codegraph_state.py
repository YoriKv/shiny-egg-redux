"""The direct page and data bank each line of 65816 code runs under, where the
source determines them (:mod:`yi_tools.codegraph`).

A routine's code is followed from each of its entries with both registers
unknown at entry, line by line and along its branches, through what sets them:

* ``PLB`` takes the byte on top of the stack: one ``PHK`` pushed (the routine's
  bank), one ``PHA``/``PHX``/``PHY`` pushed after an immediate load, one
  ``PEA`` pushed, or one ``PHB`` pushed (the data bank then);
* ``PLD`` takes two such bytes; ``TCD`` takes A after a 16-bit immediate load;
* ``MVN``/``MVP``, ``TCS``/``TXS``, ``PLP``, a store through a stack-relative
  operand and a pull of more than the routine pushed make what they touch
  unknown, and a return with the stack not as the entry found it leaves
  everything unknown: it need not go back to the caller.

A call carries on with what the callee leaves: its own *summary*, the data
bank and direct page at its returns (unchanged, a constant, or unknown) and
whether it leaves the stack as it found it, worked out for every routine until
none changes. A routine's value at entry is the one every call, jump and
branch into it passes; one that any pointer, table or define names, or that
nothing enters, is entered unknown. What is not determined is unknown, never
guessed.

The width of a pushed register comes from the immediate that loaded it
(``LDA.b``/``LDA.w``) or from ``REP``/``SEP``. Interrupt handlers are taken to
leave both registers as they found them.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field

#: A value as the routine's entry left it: the data bank or direct page the
#: entry was given.
ENTRY = "entry"
#: Before any path reaches it.
BOTTOM = "bottom"

#: The data bank or direct page: a number, :data:`ENTRY`, or ``None``.
Value = int | str | None
#: A byte on the stack: a number, ``None``, or a byte of an entry value:
#: ``("dbr",)``, ``("dp", 0)`` (low) or ``("dp", 1)`` (high).
Byte = int | tuple | None

RETURNS = frozenset("RTS RTL RTI".split())
CALLS = frozenset("JSR JSL".split())
JUMPS = frozenset("JMP JML BRA BRL".split())
CONDITIONAL = frozenset("BCC BCS BEQ BNE BMI BPL BVC BVS".split())
#: What makes a register unknown, by register.
_WRITES_A = frozenset("LDA PLA TXA TYA TDC TSC XBA ADC SBC AND ORA EOR MVN MVP".split())
_WRITES_X = frozenset("LDX PLX TAX TYX TSX INX DEX MVN MVP".split())
_WRITES_Y = frozenset("LDY PLY TAY TXY INY DEY MVN MVP".split())
#: Shifts and steps of A when written without an operand or with ``A``.
_ACCUMULATOR_OPS = frozenset("INC DEC ASL LSR ROL ROR".split())
#: What writes memory: through a stack-relative operand, the stack.
_STORES = frozenset("STA STZ STX STY INC DEC ASL LSR ROL ROR TSB TRB".split())
_STACK_RELATIVE = re.compile(r",\s*[sS]\s*\)?(?:\s*,\s*[yY])?\s*$")


@dataclass(frozen=True)
class Op:
    """One instruction line: its mnemonic (upper case), width suffix
    (``b``, ``w``, ``l`` or ``""``), operand, and for a call, jump or branch
    the label it goes to (``None`` when it is not one label)."""

    mnem: str
    width: str
    operand: str
    target: str | None = None


#: A line that emits code the analysis cannot follow (a macro's).
OPAQUE = Op("?", "", "")


@dataclass
class Block:
    """A routine: its program bank, one :class:`Op` (or ``None``) per line,
    and the labels each line declares, by index into ``ops``."""

    bank: int
    ops: list[Op | None]
    labels: dict[int, list[str]]


@dataclass(frozen=True)
class Summary:
    """What a routine leaves at its returns: each register :data:`ENTRY`
    (as it found it), a number, ``None`` or :data:`BOTTOM` (no return yet),
    and whether every return finds the stack as it was at entry."""

    dbr: Value = BOTTOM
    dp: Value = BOTTOM
    balanced: bool = True


_UNKNOWN_EXIT = Summary(None, None, False)


@dataclass
class _State:
    dbr: Value
    dp: Value
    #: A, X and Y as ``(low, high)`` bytes.
    a: tuple = (None, None)
    x: tuple = (None, None)
    y: tuple = (None, None)
    #: 8 or 16, or ``None``.
    m: int | None = None
    xw: int | None = None
    #: From the entry, last pushed last; ``None`` once unknown.
    stack: tuple | None = ()

    def key(self) -> tuple:
        return (self.dbr, self.dp, self.a, self.x, self.y, self.m, self.xw, self.stack)

    def copy(self) -> _State:
        return _State(*self.key())


def _join(a, b):
    return a if a == b else None


def _join_states(a: _State, b: _State) -> _State:
    if a.stack is not None and b.stack is not None and len(a.stack) == len(b.stack):
        stack = tuple(_join(p, q) for p, q in zip(a.stack, b.stack, strict=True))
    else:
        stack = None
    return _State(
        _join(a.dbr, b.dbr),
        _join(a.dp, b.dp),
        (_join(a.a[0], b.a[0]), _join(a.a[1], b.a[1])),
        (_join(a.x[0], b.x[0]), _join(a.x[1], b.x[1])),
        (_join(a.y[0], b.y[0]), _join(a.y[1], b.y[1])),
        _join(a.m, b.m),
        _join(a.xw, b.xw),
        stack,
    )


def join_value(a: Value, b: Value) -> Value:
    """Two paths' values: :data:`BOTTOM` is no path, a disagreement unknown."""
    if a == BOTTOM:
        return b
    if b == BOTTOM:
        return a
    return _join(a, b)


def _join_summary(a: Summary, b: Summary) -> Summary:
    return Summary(
        join_value(a.dbr, b.dbr), join_value(a.dp, b.dp), a.balanced and b.balanced
    )


def _apply(summary: Value, before: Value) -> Value:
    return before if summary == ENTRY else summary


@dataclass
class _Pass:
    """One entry's walk: per line index the ``(dbr, dp)`` it runs under,
    relative to the entry, what it leaves at its returns, and the calls,
    jumps and branches it makes out of the routine."""

    states: dict[int, tuple[Value, Value]] = field(default_factory=dict)
    exit: Summary = field(default_factory=Summary)
    #: ``(target label, dbr, dp)``.
    sites: list[tuple[str, Value, Value]] = field(default_factory=list)
    #: The labels whose summaries it read.
    consulted: set[str] = field(default_factory=set)


class _Walker:
    """Walks one routine from one entry, given the summaries known so far."""

    def __init__(
        self,
        block: Block,
        local: dict[str, int],
        summary: Callable[[str], Summary],
        value: Callable[[str], int | None],
    ) -> None:
        self.block = block
        self.local = local
        self.summary = summary
        self.value = value

    def walk(self, entry: int) -> _Pass:
        out = _Pass()
        ops = self.block.ops
        start = _State(ENTRY, ENTRY)
        at: dict[int, _State] = {entry: start}
        seen: dict[int, tuple] = {}
        work = [entry]
        while work:
            i = work.pop()
            state = at[i]
            key = state.key()
            if seen.get(i) == key:
                continue
            seen[i] = key
            out.states[i] = (state.dbr, state.dp)
            for j, after in self._step(i, ops[i], state.copy(), out):
                if j >= len(ops):
                    continue
                at[j] = after if j not in at else _join_states(at[j], after)
                if seen.get(j) != at[j].key():
                    work.append(j)
        return out

    def _leave(self, out: _Pass, state: _State, summary: Summary) -> None:
        """A path out of the routine: a return (``summary`` is the entry's
        own) or a jump into a routine that returns for it."""
        if summary.dbr == BOTTOM:
            return
        balanced = summary.balanced and state.stack == ()
        out.exit = _join_summary(
            out.exit,
            Summary(
                _apply(summary.dbr, state.dbr), _apply(summary.dp, state.dp), balanced
            ),
        )

    def _step(self, i: int, op: Op | None, s: _State, out: _Pass):
        """``(next line index, state)`` per successor of line ``i``."""
        if op is None:
            return [(i + 1, s)]
        if op is OPAQUE:
            return [(i + 1, _State(None, None, stack=None))]
        mnem = op.mnem
        if mnem in RETURNS:
            # Only with the stack as the entry found it does a return go back
            # to the caller: otherwise it pulls what the routine pushed.
            returns = s.stack == ()
            self._leave(out, s, Summary(ENTRY, ENTRY) if returns else _UNKNOWN_EXIT)
            return []
        if mnem in CALLS:
            after = self._call(op, s, out)
            return [] if after is None else [(i + 1, after)]
        if mnem in JUMPS or mnem in CONDITIONAL:
            nexts = [(i + 1, s.copy())] if mnem in CONDITIONAL else []
            if op.target is not None and op.target in self.local:
                nexts.append((self.local[op.target], s))
            elif op.target is not None:
                out.sites.append((op.target, s.dbr, s.dp))
                out.consulted.add(op.target)
                self._leave(out, s, self.summary(op.target))
            else:
                self._leave(out, s, _UNKNOWN_EXIT)
            return nexts
        if mnem == "STP":
            return []
        self._effect(op, s)
        return [(i + 1, s)]

    def _call(self, op: Op, s: _State, out: _Pass) -> _State | None:
        """The state after a call returns; ``None`` while the callee has no
        return."""
        if op.target is None:
            summary = _UNKNOWN_EXIT
        else:
            out.sites.append((op.target, s.dbr, s.dp))
            out.consulted.add(op.target)
            summary = self.summary(op.target)
        if summary.dbr == BOTTOM:
            return None
        return _State(
            _apply(summary.dbr, s.dbr),
            _apply(summary.dp, s.dp),
            stack=s.stack if summary.balanced else None,
        )

    def _immediate(self, op: Op, flag: int | None) -> tuple[tuple, int | None]:
        """A register's ``(low, high)`` after an immediate load, and the
        register width the load's suffix says."""
        width = {"b": 8, "w": 16}.get(op.width, flag)
        number = self.value(op.operand[1:])
        if number is None or width is None:
            return (None, None), width
        if width == 8:
            return (number & 0xFF, None), width
        return (number & 0xFF, (number >> 8) & 0xFF), width

    def _push_register(self, s: _State, reg: tuple, width: int | None) -> None:
        if s.stack is None or width is None:
            s.stack = None
        elif width == 8:
            s.stack = (*s.stack, reg[0])
        else:
            s.stack = (*s.stack, reg[1], reg[0])

    def _pull(self, s: _State, count: int) -> list[Byte]:
        """``count`` bytes off the stack, first pulled first; unknown past
        what the routine pushed."""
        if s.stack is None or len(s.stack) < count:
            s.stack = None
            return [None] * count
        pulled = list(reversed(s.stack[-count:]))
        s.stack = s.stack[:-count]
        return pulled

    def _effect(self, op: Op, s: _State) -> None:
        mnem, operand = op.mnem, op.operand
        immediate = operand.startswith("#")
        if mnem == "LDA" and immediate:
            s.a, s.m = self._immediate(op, s.m)
            return
        if mnem == "LDX" and immediate:
            s.x, s.xw = self._immediate(op, s.xw)
            return
        if mnem == "LDY" and immediate:
            s.y, s.xw = self._immediate(op, s.xw)
            return
        if mnem in ("REP", "SEP"):
            bits = self.value(operand[1:]) if immediate else None
            if bits is None:
                s.m = s.xw = None
                return
            width = 16 if mnem == "REP" else 8
            if bits & 0x20:
                s.m = width
            if bits & 0x10:
                s.xw = width
                if width == 8:
                    s.x, s.y = (s.x[0], 0), (s.y[0], 0)
            return
        if mnem == "PHK":
            self._push(s, [self.block.bank])
        elif mnem == "PHB":
            self._push(s, [("dbr",) if s.dbr == ENTRY else s.dbr])
        elif mnem == "PHD":
            if s.dp == ENTRY:
                self._push(s, [("dp", 1), ("dp", 0)])
            elif s.dp is None:
                self._push(s, [None, None])
            else:
                self._push(s, [s.dp >> 8, s.dp & 0xFF])
        elif mnem == "PHA":
            self._push_register(s, s.a, s.m)
        elif mnem == "PHX":
            self._push_register(s, s.x, s.xw)
        elif mnem == "PHY":
            self._push_register(s, s.y, s.xw)
        elif mnem == "PHP":
            self._push(s, [None])
        elif mnem in ("PEA", "PEI", "PER"):
            number = self.value(operand.lstrip("#")) if mnem == "PEA" else None
            if number is None:
                self._push(s, [None, None])
            else:
                self._push(s, [(number >> 8) & 0xFF, number & 0xFF])
        elif mnem == "PLB":
            (byte,) = self._pull(s, 1)
            s.dbr = (
                ENTRY if byte == ("dbr",) else byte if isinstance(byte, int) else None
            )
        elif mnem == "PLD":
            low, high = self._pull(s, 2)
            if (low, high) == (("dp", 0), ("dp", 1)):
                s.dp = ENTRY
            elif isinstance(low, int) and isinstance(high, int):
                s.dp = high << 8 | low
            else:
                s.dp = None
        elif mnem == "PLP":
            self._pull(s, 1)
            s.m = s.xw = None
        elif mnem in ("PLA", "PLX", "PLY"):
            width = s.m if mnem == "PLA" else s.xw
            if width is None:
                s.stack = None
            else:
                self._pull(s, width // 8)
        elif mnem == "TCD":
            low, high = s.a
            s.dp = high << 8 | low if low is not None and high is not None else None
        elif mnem in ("TCS", "TXS"):
            s.stack = None
        elif mnem in _STORES and _STACK_RELATIVE.search(operand):
            s.stack = None
        elif mnem == "XCE":
            s.m = s.xw = None
        if mnem in ("MVN", "MVP"):
            s.dbr = None
        if mnem in _WRITES_A or (
            mnem in _ACCUMULATOR_OPS and operand.upper() in ("", "A")
        ):
            s.a = (None, None)
        if mnem in _WRITES_X:
            s.x = (None, None)
        if mnem in _WRITES_Y:
            s.y = (None, None)

    def _push(self, s: _State, data: list[Byte]) -> None:
        s.stack = None if s.stack is None else (*s.stack, *data)


@dataclass
class Resolved:
    """Per block and line index, the ``(dbr, dp)`` it runs under, each a
    number or ``None``."""

    lines: dict[int, dict[int, tuple[int | None, int | None]]]


def resolve(
    blocks: list[Block],
    addresses: dict[str, int],
    referenced: set[int],
    value: Callable[[str], int | None],
) -> Resolved:
    """The direct page and data bank under every line of ``blocks``.

    ``addresses`` is every label's address (labels at one address are one
    place); ``referenced`` the addresses some operand, table or define names
    other than as the label a call, jump or branch goes to: those are entered
    unknown. ``value`` evaluates an immediate's expression, or ``None``."""
    where: dict[str, tuple[int, int]] = {}
    for b, block in enumerate(blocks):
        for i, names in block.labels.items():
            for name in names:
                where[name] = (b, i)
    entered_by: dict[int, set[int]] = {}
    for b, block in enumerate(blocks):
        for op in block.ops:
            if op is None or op.target is None or op.target not in addresses:
                continue
            target = where.get(op.target)
            if op.mnem in CALLS or target is None or target[0] != b:
                entered_by.setdefault(addresses[op.target], set()).add(b)
    # A routine is entered at its first label, and at every other one a call,
    # or a jump or branch from another routine, goes to, or something names.
    entries: dict[tuple[int, int], int] = {}
    for b, block in enumerate(blocks):
        first = min(block.labels)
        for i, names in block.labels.items():
            known = [addresses[n] for n in names if n in addresses]
            if known and (
                i == first or known[0] in entered_by or known[0] in referenced
            ):
                entries[(b, i)] = known[0]
    entry_addrs = set(entries.values())
    opaque = {
        b
        for b, block in enumerate(blocks)
        if any(
            op is not None
            and (op.mnem in CONDITIONAL or op.mnem in ("BRA", "BRL"))
            and op.target is None
            for op in block.ops
        )
    }
    # What a routine not walked goes to is entered from somewhere unknown.
    from_opaque = {
        addresses[op.target]
        for b in opaque
        for op in blocks[b].ops
        if op is not None and op.target in addresses
    }

    summaries: dict[int, Summary] = {}
    walked = {addr for (b, _), addr in entries.items() if b not in opaque}

    def summary(name: str) -> Summary:
        """What a call to ``name`` leaves; unknown for code not walked."""
        addr = addresses.get(name)
        if addr not in walked:
            return _UNKNOWN_EXIT
        return summaries.get(addr, Summary())

    local = [
        {n: i for i, names in block.labels.items() for n in names} for block in blocks
    ]
    walkers = [
        _Walker(block, local[b], summary, value) for b, block in enumerate(blocks)
    ]
    passes: dict[tuple[int, int], _Pass] = {}
    dependents: dict[int, set[tuple[int, int]]] = {}
    work = [key for key in entries if key[0] not in opaque]
    queued = set(work)
    while work:
        key = work.pop()
        queued.discard(key)
        found = walkers[key[0]].walk(key[1])
        passes[key] = found
        for name in found.consulted:
            if name in addresses:
                dependents.setdefault(addresses[name], set()).add(key)
        addr = entries[key]
        merged = _join_summary(summaries.get(addr, Summary()), found.exit)
        if merged != summaries.get(addr, Summary()):
            summaries[addr] = merged
            for other in dependents.get(addr, ()):
                if other not in queued:
                    queued.add(other)
                    work.append(other)

    # What each entry is entered with: every site's agreement, resolved
    # through the entry of the routine the site is in.
    sites_into: dict[int, list[tuple[tuple[int, int], Value, Value]]] = {}
    for key, found in passes.items():
        for name, dbr, dp in found.sites:
            if name in addresses:
                sites_into.setdefault(addresses[name], []).append((key, dbr, dp))
    entered: dict[int, tuple[Value, Value]] = {}
    for addr in entry_addrs:
        if addr in referenced or addr in from_opaque or addr not in sites_into:
            entered[addr] = (None, None)
        else:
            entered[addr] = (BOTTOM, BOTTOM)

    def through(v: Value, inherited: Value) -> Value:
        return inherited if v == ENTRY else v

    changed = True
    while changed:
        changed = False
        for addr, sites in sites_into.items():
            if addr not in entered or entered[addr] == (None, None):
                continue
            dbr: Value = BOTTOM
            dp: Value = BOTTOM
            for key, site_dbr, site_dp in sites:
                outer = entered[entries[key]]
                dbr = join_value(dbr, through(site_dbr, outer[0]))
                dp = join_value(dp, through(site_dp, outer[1]))
            if (dbr, dp) != entered[addr]:
                entered[addr] = (dbr, dp)
                changed = True

    def known(v: Value) -> int | None:
        return v if isinstance(v, int) else None

    lines: dict[int, dict[int, tuple[int | None, int | None]]] = {}
    for key, found in passes.items():
        inherited = entered[entries[key]]
        joined = lines.setdefault(key[0], {})
        for i, (dbr, dp) in found.states.items():
            here = (through(dbr, inherited[0]), through(dp, inherited[1]))
            if i in joined:
                was = joined[i]
                here = (join_value(was[0], here[0]), join_value(was[1], here[1]))
            joined[i] = here
    out = {
        b: {i: (known(dbr), known(dp)) for i, (dbr, dp) in rows.items()}
        for b, rows in lines.items()
    }
    return Resolved(out)
