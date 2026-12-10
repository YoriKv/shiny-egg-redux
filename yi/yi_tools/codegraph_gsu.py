"""The SuperFX register tracker: GSU RAM accesses through a pointer register.

The GSU reaches its RAM through a register far more often than through a
literal (``IWT R0, #$0F62 ; ADD R1 ; LDW (R0)``), so a graph that only read
operands would miss most of what the SuperFX program touches.
:func:`track_gsu_indirect` follows the constants that reach a pointer register
through one routine -- the static approximation of the dominant idiom, as
assuming a direct page of ``$0000`` is on the 65816.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from yi_tools.symbols_memory import ExpressionError, evaluate

#: Branches of both CPUs: the 65816's and the SuperFX's ``BLT``/``BGE``.
BRANCH_OPS = frozenset("BRA BRL BCC BCS BEQ BNE BMI BPL BVC BVS BLT BGE".split())
DATA_DIRECTIVES = frozenset("DB DW DL DD".split())

_GSU_REG = re.compile(r"^R(\d{1,2})$", re.IGNORECASE)
#: A ``$``-prefixed hex literal, and the ``X : Y`` of a SuperFX dual issue;
#: :mod:`yi_tools.codegraph` reads both too.
HEX_ONLY = re.compile(r"^\$([0-9A-Fa-f]+)$")
SPLIT_DUAL = re.compile(r"\s:\s")


@dataclass(frozen=True)
class GsuAccess:
    kind: str  # 'r' | 'w'
    #: The GSU RAM offset the pointer held: its constant base when an unknown
    #: index was added, as a 65816 ``,x`` operand is credited to its base.
    addr: int
    indexed: bool


def reg(token: str | None) -> int | None:
    if token is None:
        return None
    m = _GSU_REG.match(token.strip())
    if not m:
        return None
    n = int(m.group(1))
    return n if n <= 15 else None


def _imm(token: str | None, defines: Mapping[str, int]) -> int | None:
    """A numeric immediate, or one over ``!defines``
    (``#!EXRAM_x&$00FFFF``); a label-based one (a ROM pointer) is unknown."""
    if not token:
        return None
    t = token.strip()
    if not t.startswith("#"):
        return None
    t = t[1:]
    if m := HEX_ONLY.match(t):
        return int(m.group(1), 16)
    if t.isdigit():
        return int(t)
    if "!" in t:
        try:
            return evaluate(t, defines)
        except ExpressionError:
            return None
    return None


def _split_op(op: str) -> tuple[str, list[str]] | None:
    m = re.match(r"^([A-Za-z][A-Za-z0-9]*)(?:\s+(.*))?$", op.strip())
    if not m:
        return None
    return m.group(1).upper(), [a.strip() for a in (m.group(2) or "").split(",")]


#: SuperFX instructions that change no register the tracker follows.
_GSU_NO_REGISTER_EFFECT = frozenset(
    "BLT BGE JMP LJMP CMP STOP NOP CACHE ROMB RAMB COLOR CMODE GETC".split()
)


def track_gsu_indirect(
    bodies: list[str],
    label_index: dict[str, int],
    defines: Mapping[str, int],
) -> dict[int, list[GsuAccess]]:
    """The GSU register-indirect RAM accesses in one routine's lines.

    A forward constant propagation: ``IWT``/``IBT`` set a register, and
    ``ADD``/``ADC``/``SUB``/``SBC``/``INC``/``DEC``/``MOVE`` carry it through
    the ``TO``/``FROM``/``WITH`` prefixes; an unknown register added to a known
    one keeps the known base, flagged indexed. ``LDW``/``LDB (Rn)`` is then a
    read of Rn, ``STW``/``STB (Rn)`` a write, and ``SBK`` a write of the last
    RAM address touched. Any other instruction forgets its destination.

    Loops (``IWT R13, #label`` or ``MOVE R13, R15`` with ``LOOP``, or a
    backward branch to a label in ``label_index``, name -> index into
    ``bodies``): a register set before a loop and advanced inside it by a
    register (a stride) reads as its loop-entry base, indexed; one walked by
    ``INC``/``DEC`` or an immediate keeps the arithmetic, exact for the first
    iteration. Both halves of a dual-issue ``X : Y`` line run, in order.

    ``defines`` (name -> value) resolves an immediate spelled over defines.

    Returns index into ``bodies`` -> the accesses on that line.
    """
    out: dict[int, list[GsuAccess]] = {}
    regs: list[tuple[int, bool] | None] = [None] * 16
    defined: list[int] = [-1] * 16

    loops: list[tuple[int, int]] = []
    r13: int | None = None
    for i, body in enumerate(bodies):
        for op in SPLIT_DUAL.split(body):
            parsed = _split_op(op)
            if parsed is None:
                continue
            mnem, args = parsed
            if mnem == "IWT" and reg(args[0]) == 13 and len(args) > 1:
                m = re.match(r"^#([A-Za-z_]\w*)", args[1])
                r13 = label_index.get(m.group(1)) if m else None
            elif (
                mnem in ("MOVE", "MOVES")
                and reg(args[0]) == 13
                and len(args) > 1
                and reg(args[1]) == 15
            ):
                r13 = i + 1
            elif mnem == "LOOP":
                if r13 is not None and r13 <= i:
                    loops.append((r13, i))
            elif mnem in BRANCH_OPS:
                m = re.match(r"^([A-Za-z_]\w*)", args[0])
                target = label_index.get(m.group(1)) if m else None
                if target is not None and target <= i:
                    loops.append((target, i))

    def enclosing(defined_at: int, i: int) -> int | None:
        best = None
        for start, end in loops:
            if (
                start <= i <= end
                and defined_at < start
                and (best is None or start < best)
            ):
                best = start
        return best

    entry: dict[tuple[int, int], tuple[int, bool]] = {}

    def modify(n: int, i: int, old, new, kind: str) -> None:
        start = enclosing(defined[n], i) if old else None
        if start is not None:
            base = entry.setdefault((start, n), old)
            regs[n] = (base[0], True) if kind == "stride" else new
            return
        regs[n] = new
        defined[n] = i

    def add(a, b):
        if a and b:
            return ((a[0] + b[0]) & 0xFFFF, a[1] or b[1])
        known = a or b
        return (known[0], True) if known else None

    def forget(n: int, i: int) -> None:
        regs[n] = None
        defined[n] = i

    sreg = dreg = 0
    last_ram: tuple[int, bool] | None = None

    def emit(i: int, kind: str, value) -> None:
        if value:
            out.setdefault(i, []).append(GsuAccess(kind, value[0] & 0xFFFF, value[1]))

    for i, body in enumerate(bodies):
        if not body or body[0] in "%!":
            continue
        for op in SPLIT_DUAL.split(body):
            parsed = _split_op(op)
            if parsed is None:
                continue
            mnem, args = parsed
            a0 = args[0] if args else None
            a1 = args[1] if len(args) > 1 else None
            if mnem in ("TO", "FROM", "WITH"):
                n = reg(a0)
                if n is not None:
                    if mnem != "FROM":
                        dreg = n
                    if mnem != "TO":
                        sreg = n
                continue
            if mnem in ("ALT1", "ALT2", "ALT3"):
                continue
            if mnem in ("IWT", "IBT"):
                n = reg(a0)
                if n is not None:
                    v = _imm(a1, defines)
                    if v is None:
                        regs[n] = None
                    else:
                        v &= 0xFFFF
                        if mnem == "IBT" and v & 0x80 and v < 0x100:
                            v |= 0xFF00
                        regs[n] = (v, False)
                    defined[n] = i
            elif mnem in ("MOVE", "MOVES"):
                d, s = reg(a0), reg(a1)
                if d is not None and d != 15:
                    regs[d] = regs[s] if s is not None else None
                    defined[d] = i
            elif mnem in ("ADD", "ADC"):
                n, v = reg(a0), _imm(a0, defines)
                if n is not None:
                    modify(dreg, i, regs[dreg], add(regs[sreg], regs[n]), "stride")
                elif v is not None:
                    src = regs[sreg]
                    modify(
                        dreg,
                        i,
                        regs[dreg],
                        ((src[0] + v) & 0xFFFF, src[1]) if src else None,
                        "walk",
                    )
                else:
                    forget(dreg, i)
            elif mnem in ("SUB", "SBC"):
                n, v = reg(a0), _imm(a0, defines)
                src = regs[sreg]
                if v is not None:
                    modify(
                        dreg,
                        i,
                        regs[dreg],
                        ((src[0] - v) & 0xFFFF, src[1]) if src else None,
                        "walk",
                    )
                elif (
                    n is not None and src and regs[n] and not regs[n][1] and not src[1]
                ):
                    modify(
                        dreg,
                        i,
                        regs[dreg],
                        ((src[0] - regs[n][0]) & 0xFFFF, False),
                        "stride",
                    )
                else:
                    forget(dreg, i)
            elif mnem in ("INC", "DEC"):
                n = reg(a0)
                if n is not None and regs[n]:
                    step = 1 if mnem == "INC" else -1
                    modify(
                        n,
                        i,
                        regs[n],
                        ((regs[n][0] + step) & 0xFFFF, regs[n][1]),
                        "walk",
                    )
                sreg = dreg = 0
                continue
            elif mnem in ("LDW", "LDB"):
                n = reg((a0 or "").strip("()"))
                value = regs[n] if n is not None else None
                emit(i, "r", value)
                last_ram = value
                forget(dreg, i)
            elif mnem in ("STW", "STB"):
                n = reg((a0 or "").strip("()"))
                value = regs[n] if n is not None else None
                emit(i, "w", value)
                last_ram = value
            elif mnem in ("LM", "LMS", "SM", "SMS"):
                m = re.search(r"\(\s*\$([0-9A-Fa-f]+)\s*\)", op)
                last_ram = (int(m.group(1), 16) & 0xFFFF, False) if m else None
                if mnem in ("LM", "LMS"):
                    n = reg(a0)
                    if n is not None:
                        forget(n, i)
            elif mnem == "SBK":
                emit(i, "w", last_ram)
            elif mnem == "LINK":
                forget(11, i)
            elif mnem == "LOOP":
                if regs[12]:
                    modify(
                        12,
                        i,
                        regs[12],
                        ((regs[12][0] - 1) & 0xFFFF, regs[12][1]),
                        "stride",
                    )
            elif mnem == "PLOT":
                forget(1, i)
            elif mnem == "LMULT":
                forget(dreg, i)
                forget(4, i)
            elif mnem in BRANCH_OPS or mnem in _GSU_NO_REGISTER_EFFECT:
                pass
            elif mnem in DATA_DIRECTIVES or mnem in (
                "INCBIN",
                "ORG",
                "IF",
                "ELSE",
                "ELSEIF",
                "ENDIF",
            ):
                continue
            else:
                forget(dreg, i)
            sreg = dreg = 0
    return out
