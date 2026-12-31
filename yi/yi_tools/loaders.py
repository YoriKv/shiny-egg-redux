"""The code that passes a graphics or tilemap file number itself: every
caller of the decompressors, resolved to the file numbers it can pass.

The decompressors (:data:`DECOMPRESSORS`) take a file number in a register:
``CODE_00B753`` and ``CODE_00B756`` an LZ2 number in A,
``CODE_decompress_gfx_file`` a number in A for the format X's bit 15 picks;
``CODE_AddedGraphics_LZ2Source``, which gives the decoder an LZ2 file's stream,
the number times three in X; and a routine that indexes ``DATA_06F95E`` or
``DATA_06FC79`` itself (:data:`POINTER_TABLES`) holds the number times three in
X. :func:`resolve` finds every such site and walks the source backwards from it
to where the register is set:

- **an immediate** (``LDA.w #$0020``), which is one number;
- **a table** (``LDA.w DATA_10E5F6,x``) of one directive, read an entry at a
  time, which is every entry of it;
- anything else (RAM, a computation, a value a call returns, a table of
  records or one the routine steps through, a routine only a pointer table
  enters) is **unresolved**, said by what it is and never guessed.

The walk follows the code as it runs backwards: through fall-through,
through every branch and jump to a label, through ``TAX``-style transfers
and a ``PHA`` ... ``PLA`` pair, across a ``STA $00 : ASL : ADC $00`` that
triples a number into an offset, and out of a routine's entry into each of
its callers, where the register was set before the ``JSR``. Both arms of a
conditional are walked. A site inside the decompressors themselves is not a
caller. A table is its label's run of data, to the next label.

**Branch conditions are not evaluated**: a table whose entries a comparison
sends to two sites is listed whole at each, so ``DATA_0DF19B``'s pointer
offsets show as LZ2 numbers past the table at ``CODE_00B753``, and one of
its numbers, a multiple of three, as an LZ2 file it never offsets to.

Each :class:`Loader` is one routine passing numbers one way to one
decompressor: the routine of the statement that sets the number, said by the
label it starts at, one something calls, jumps to or points at, or one
nothing falls or branches into. A value that names no file where it is
passed (past a table's end, an offset no multiple of three) is kept apart in
:attr:`Loader.not_files`, never dropped. The pointer tables are adjacent, so
an offset past ``DATA_06F95E``'s end is an LZ16 file.

Text only: it reads the source as written, needs no build, and is what both
the ``yi loaders`` command and the editor's catalogues read. Standard
library only.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from yi_tools import asm_lex
from yi_tools.packed import POINTER_TABLES
from yi_tools.paths import GAME_FOLDER, SRC_DIR

#: The folders of the game folder whose ``.asm`` files hold 65816 code.
CODE_FOLDERS = ("Banks", "Routines", "Features")

#: The LZ2 and LZ16 pointer tables (``DATA_06F95E``, ``DATA_06FC79``), each
#: a ``dl`` a file, three bytes.
LZ2_TABLE, LZ16_TABLE = POINTER_TABLES
#: The decompressors' entries: the register each takes the number in, X the
#: number times three, and the pointer table it indexes; ``None`` where X's bit
#: 15 picks it.
DECOMPRESSORS: dict[str, tuple[str, str | None]] = {
    "CODE_00B753": ("A", LZ2_TABLE),
    "CODE_00B756": ("A", LZ2_TABLE),
    "CODE_decompress_gfx_file": ("A", None),
    "CODE_AddedGraphics_LZ2Source": ("X", LZ2_TABLE),
}
#: How :class:`Loader.how` says each way of passing a number.
IMMEDIATE = "immediate"
UNRESOLVED = "unresolved"

#: The 65816's mnemonics.
OPCODES = frozenset(
    "ADC AND ASL BCC BCS BEQ BIT BMI BNE BPL BRA BRK BRL BVC BVS CLC CLD CLI CLV "
    "CMP COP CPX CPY DEC DEX DEY EOR INC INX INY JML JMP JSL JSR LDA LDX LDY LSR "
    "MVN MVP NOP ORA PEA PEI PER PHA PHB PHD PHK PHP PHX PHY PLA PLB PLD PLP PLX "
    "PLY REP ROL ROR RTI RTL RTS SBC SEC SED SEI SEP STA STP STX STY STZ TAX TAY "
    "TCD TCS TDC TRB TSB TSC TSX TXA TXS TXY TYA TYX WAI WDM XBA XCE".split()
)
BRANCHES = frozenset("BCC BCS BEQ BMI BNE BPL BRA BRL BVC BVS".split())
JUMPS = frozenset("JMP JML".split())
CALLS = frozenset("JSR JSL".split())
#: After these, control does not reach the next statement.
ENDS_FLOW = frozenset("BRA BRL JMP JML RTS RTL RTI STP".split())
#: Statements that end a run of code: what follows is not reached from them.
NOT_CODE = frozenset(
    "db dw dl dd incbin incsrc org base pushpc pullpc fill fillbyte skip "
    "warnpc align".split()
)
CONDITIONALS = frozenset("if elseif else endif".split())

#: What each register's load, and each transfer into it, is called.
LOADS = {"LDA": "A", "LDX": "X", "LDY": "Y"}
TRANSFERS = {
    "TAX": ("X", "A"),
    "TAY": ("Y", "A"),
    "TXA": ("A", "X"),
    "TYA": ("A", "Y"),
    "TXY": ("Y", "X"),
    "TYX": ("X", "Y"),
}
#: What else writes each register, so a walk that meets it stops.
CLOBBERS = {
    "A": frozenset(
        "ADC AND ASL DEC EOR INC LSR ORA PLA ROL ROR SBC TDC TSC XBA".split()
    ),
    "X": frozenset("DEX INX PLX TSX".split()),
    "Y": frozenset("DEY INY PLY".split()),
}

_OPERAND_TABLE = re.compile(
    r"(?P<label>[A-Za-z_][\w.]*)\s*(?P<offset>[+-]\s*(?:\$[0-9A-Fa-f]+|\d+))?"
    r"\s*(?:,\s*(?P<index>[xyXY]))?"
)
_IMMEDIATE = re.compile(r"#(\$[0-9A-Fa-f]+|\d+)")
_ADDRESS_NAME = re.compile(r"(?:CODE|DATA)_[0-9A-F]{6}")
_IDENT = re.compile(r"(?<![!\w.$#])([A-Za-z_][\w.]*)")
_ANONYMOUS = re.compile(r"\s*([+-]+):")


class LoadersError(ValueError):
    """Source the resolver cannot read: a decompressor or pointer table it
    does not find."""


class Statement(NamedTuple):
    """One statement of a source file: the labels declared on it, and its
    mnemonic (upper case for an instruction, lower for a directive, ``%``
    for a macro call) with its size suffix and operand."""

    file: PurePosixPath
    line: int
    labels: tuple[str, ...]
    op: str
    size: str
    operand: str

    @property
    def where(self) -> str:
        return f"{self.file.as_posix()}:{self.line}"


@dataclass(frozen=True)
class Loader:
    """One routine passing file numbers one way to one decompressor."""

    #: The entry label above where the number is set.
    routine: str
    #: The decompressor it reaches (:data:`DECOMPRESSORS`), or the pointer
    #: table it indexes itself (:data:`POINTER_TABLES`).
    site: str
    #: :data:`IMMEDIATE`, the label of the table it reads, or
    #: :data:`UNRESOLVED`.
    how: str
    #: The files, each its pointer table (``None`` where X's bit 15 picks
    #: it) and number.
    files: tuple[tuple[str | None, int], ...] = ()
    #: Values passed that name no file there, as passed.
    not_files: tuple[int, ...] = ()
    #: For an unresolved one, what the number comes from.
    reason: str = ""
    #: Where the number is set, ``Banks/Bank0F.asm:9050`` (the first, when
    #: several statements set it).
    where: str = ""

    @property
    def resolved(self) -> bool:
        return self.how != UNRESOLVED

    @property
    def numbers(self) -> tuple[int, ...]:
        return tuple(number for _, number in self.files)


@dataclass(frozen=True)
class _State:
    """What the walk tracks: the register holding the number (``S`` for the
    stack, under ``depth`` pushes), whether it holds the number times three
    (an offset into a pointer table), and whether an ``AND #$00FF`` keeps
    its low byte."""

    register: str
    tripled: bool
    masked: bool = False
    depth: int = 0


@dataclass(frozen=True)
class _Origin:
    """Where a walk ends: the statement that sets the register (or the entry
    nothing reaches), the state there, and an immediate's value, a table
    read's label and offset, or why it is unresolved."""

    at: int
    state: _State
    value: int | None = None
    table: str = ""
    offset: int = 0
    reason: str = ""


@dataclass
class Program:
    """The statements of every file, with the control flow between them."""

    statements: list[Statement] = field(default_factory=list)
    #: Each statement's predecessors by fall-through.
    falls_from: list[tuple[int, ...]] = field(default_factory=list)
    #: Each label's statements (a label in both arms of a conditional has
    #: two).
    labels: dict[str, list[int]] = field(default_factory=lambda: defaultdict(list))
    #: Each label's branches, jumps and calls, by statement.
    reached_by: dict[str, list[int]] = field(default_factory=lambda: defaultdict(list))
    #: Each label's mentions in a data directive.
    pointed_by: dict[str, list[int]] = field(default_factory=lambda: defaultdict(list))
    #: Each statement's routine: the statement its routine starts at.
    routine_of: list[int] = field(default_factory=list)

    def aliases(self, label: str) -> tuple[str, ...]:
        """``label`` and every label declared on its statement."""
        at = self.labels.get(label)
        if not at:
            raise LoadersError(f"the source declares no {label}")
        return self.statements[at[0]].labels

    def name(self, at: int) -> str:
        """How statement ``at``'s labels are said: the first descriptive one,
        else the first."""
        labels = self.statements[at].labels
        named = [one for one in labels if not _ADDRESS_NAME.fullmatch(one)]
        return (named or list(labels))[0]


def source_files(src_dir: Path = SRC_DIR) -> tuple[PurePosixPath, ...]:
    """The files :func:`resolve` reads, relative to the game folder of the
    source root ``src_dir``: every ``.asm`` of :data:`CODE_FOLDERS`."""
    game = src_dir / GAME_FOLDER
    return tuple(
        PurePosixPath(path.relative_to(game).as_posix())
        for folder in CODE_FOLDERS
        for path in sorted((game / folder).glob("*.asm"))
    )


def read_sources(src_dir: Path = SRC_DIR) -> dict[PurePosixPath, str]:
    """:func:`source_files`' texts."""
    game = src_dir / GAME_FOLDER
    return {
        relative: (game / relative).read_text(encoding="utf-8", errors="replace")
        for relative in source_files(src_dir)
    }


# -- reading the text ----------------------------------------------------------


def _statements(file: PurePosixPath, text: str) -> Iterable[Statement]:
    pending: list[str] = []
    lines = text.splitlines()
    for number, line in enumerate(lines, 1):
        rest = line.split(";", 1)[0] if '"' not in line else asm_lex.code(line)
        if not rest or rest.isspace():
            continue
        if ":" in rest or rest[0] not in " \t":
            rest = _take_labels(rest, pending)
            parts = [part for part, _ in asm_lex.split(rest, ":")]
        else:
            parts = [rest]
        for part in parts:
            part = part.strip()
            if not part:
                continue
            word, _, operand = part.partition(" ")
            if word[0] == "%":
                op, size, operand = "%", "", part
            else:
                op, _, size = word.partition(".")
                upper = op.upper()
                op = upper if upper in OPCODES else op.lower()
            yield Statement(
                file, number, tuple(pending), op, size.lower(), operand.strip()
            )
            pending = []
    if pending:
        yield Statement(file, len(lines), tuple(pending), "", "", "")


def _take_labels(code: str, pending: list[str]) -> str:
    """``code`` after the labels it opens with, each added to ``pending``."""
    while True:
        if anonymous := _ANONYMOUS.match(code):
            pending.append(anonymous[1])
            code = code[anonymous.end() :]
            continue
        label, after = asm_lex.split_label(code)
        if label is None:
            return code
        pending.append(label)
        code = after


def _falls_through(statement: Statement) -> bool:
    return statement.op not in ENDS_FLOW and statement.op not in NOT_CODE


def program(texts: Mapping[PurePosixPath, str]) -> Program:
    """``texts`` (:func:`read_sources`) as statements and control flow."""
    found = Program()
    for file, text in texts.items():
        start = len(found.statements)
        found.statements.extend(_statements(file, text))
        _flow(found, start)
    for at, statement in enumerate(found.statements):
        for label in statement.labels:
            found.labels[label].append(at)
    anonymous = _anonymous(found)
    for at, statement in enumerate(found.statements):
        if statement.op in BRANCHES or statement.op in JUMPS or statement.op in CALLS:
            target = anonymous.get(at) or _target(statement.operand)
            if target:
                found.reached_by[target].append(at)
        elif statement.op in ("dw", "dl"):
            for operand in asm_lex.operands(statement.operand):
                if _IDENT.fullmatch(operand.written):
                    found.pointed_by[operand.written].append(at)
    _routines(found)
    return found


def _target(operand: str) -> str | None:
    found = _IDENT.fullmatch(operand.strip())
    return found[1] if found else None


def _anonymous(found: Program) -> dict[int, str]:
    """Each branch to an anonymous label (``+``, ``-``), by statement, with
    a name made for the statement it reaches, also added to its labels."""
    names: dict[int, str] = {}
    statements = found.statements
    for at, statement in enumerate(statements):
        written = statement.operand.strip()
        if statement.op not in BRANCHES or not re.fullmatch(r"[+-]+", written):
            continue
        step = 1 if written[0] == "+" else -1
        reach = at + step if step > 0 else at
        while 0 <= reach < len(statements) and statements[reach].file == statement.file:
            if written in statements[reach].labels:
                name = f"{written}@{statements[reach].where}"
                names[at] = name
                found.labels[name].append(reach)
                break
            reach += step
    return names


def _flow(found: Program, start: int) -> None:
    """The fall-through predecessors of the statements from ``start``, one
    file's, both arms of each conditional reaching what follows it. An ``if``
    keeps what falls into it, so a label written just above one continues
    the code before it."""
    live: set[int] = set()
    frames: list[tuple[set[int], set[int], bool]] = []
    for at in range(start, len(found.statements)):
        statement = found.statements[at]
        if statement.op in CONDITIONALS:
            if statement.op == "if":
                frames.append((set(live), set(), False))
                found.falls_from.append(tuple(sorted(live)))
                continue
            if not frames:
                raise LoadersError(f"{statement.where}: {statement.op} outside an if")
            else:
                entry, ends, closed = frames.pop()
                ends |= live
                if statement.op == "endif":
                    live = ends if closed else ends | entry
                    found.falls_from.append(())
                    continue
                frames.append((entry, ends, closed or statement.op == "else"))
                live = set(entry)
            found.falls_from.append(())
            continue
        found.falls_from.append(tuple(live) if len(live) < 2 else tuple(sorted(live)))
        live = {at} if _falls_through(statement) else set()


def _routines(found: Program) -> None:
    """Each statement's routine: one starts at a label something calls,
    jumps to or points at, or at one nothing falls or branches into from
    the routine above."""
    entered = set(found.pointed_by)
    for label, by in found.reached_by.items():
        if any(found.statements[one].op not in BRANCHES for one in by):
            entered.add(label)
    current = 0
    targets: set[str] = set()
    for at, statement in enumerate(found.statements):
        if statement.labels:
            labels = set(statement.labels)
            continued = found.falls_from[at] or targets & labels
            if labels & entered or not continued:
                current, targets = at, set()
        found.routine_of.append(current)
        if statement.op in BRANCHES:
            targets.add(statement.operand.strip())


# -- the walk ------------------------------------------------------------------

#: Read-modify-write ops, which change A only when they name no memory.
_SHIFTS = frozenset("ASL LSR ROL ROR INC DEC".split())


def _immediate(operand: str) -> int | None:
    found = _IMMEDIATE.fullmatch(operand.strip())
    return None if found is None else asm_lex.number(found[1])


def _offset(written: str | None) -> int:
    if not written:
        return 0
    written = written.replace(" ", "")
    value = asm_lex.number(written[1:])
    if value is None:
        raise LoadersError(f"an offset {written} is not a number")
    return -value if written[0] == "-" else value


def _effect(found: Program, at: int, state: _State) -> _State | _Origin | int | None:
    """What statement ``at`` does to ``state``, walked backwards over: the
    state before it, an origin where it sets the register, the statement a
    tripling it ends starts at, or ``None`` when it leaves the state as it
    is."""
    statement = found.statements[at]
    op, register, operand = statement.op, state.register, statement.operand.strip()
    if register == "S":
        return _stacked(statement, at, state)
    if op == PULLS.get(register):
        return replace(state, register="S", depth=0)
    if LOADS.get(op) == register:
        return _load(found, at, state)
    if op in TRANSFERS and TRANSFERS[op][0] == register:
        return replace(state, register=TRANSFERS[op][1])
    if op in CALLS:
        return _Origin(at, state, reason=f"returned by {operand}")
    if op == "%":
        return _Origin(at, state, reason=f"set in the macro {operand}")
    if op in ("MVN", "MVP"):
        return _Origin(at, state, reason="set by a block move")
    if register == "A" and op == "AND" and _immediate(operand) == 0x00FF:
        return replace(state, masked=True)
    if register == "A" and op == "ADC" and state.tripled:
        start = _tripling(found, at)
        if start is not None:
            return start
    if op in _SHIFTS and operand and operand.upper() != "A":
        return None
    if op in CLOBBERS[register]:
        return _Origin(
            at, state, reason=f"computed ({op} {operand})".replace(" )", ")")
        )
    return None


#: The pull of each register, and the push of each.
PULLS = {"A": "PLA", "X": "PLX", "Y": "PLY"}
PUSHES = {"PHA": "A", "PHX": "X", "PHY": "Y"}
#: Other pushes and pulls, which move what is under them.
OTHER_PUSHES = frozenset("PHB PHD PHK PHP PEA PEI PER".split())
OTHER_PULLS = frozenset("PLB PLD PLP".split())


def _stacked(statement: Statement, at: int, state: _State) -> _State | _Origin | None:
    """What ``statement`` does to a number on the stack, walked backwards
    over: a pull puts one more push above it, a push takes one off, and the
    push that puts it there names the register it was in."""
    op = statement.op
    if op in PULLS.values() or op in OTHER_PULLS:
        return replace(state, depth=state.depth + 1)
    if op in PUSHES or op in OTHER_PUSHES:
        if state.depth:
            return replace(state, depth=state.depth - 1)
        if op in PUSHES:
            return replace(state, register=PUSHES[op])
        return _Origin(at, state, reason=f"pushed by {op}")
    if op in ("TCS", "TXS"):
        return _Origin(at, state, reason=f"on a stack {op} moves")
    return None


def _tripling(found: Program, at: int) -> int | None:
    """Where ``STA t : ASL : [CLC :] ADC t`` starts, for the ``ADC t`` at
    ``at``: before it, A held the number its result triples."""
    operand = found.statements[at].operand.replace(" ", "")
    back = at - 1
    ops = []
    while back >= 0 and len(ops) < 3:
        ops.append(found.statements[back].op)
        if ops[-1] == "STA":
            break
        back -= 1
    if ops not in (["ASL", "STA"], ["CLC", "ASL", "STA"]):
        return None
    if found.statements[back].operand.replace(" ", "") != operand:
        return None
    if any(found.statements[one].labels for one in range(back + 1, at + 1)):
        return None
    return back


def _load(found: Program, at: int, state: _State) -> _Origin:
    operand = found.statements[at].operand.strip()
    value = _immediate(operand)
    if value is not None:
        return _Origin(at, state, value=value)
    table = _OPERAND_TABLE.fullmatch(operand)
    if table and table["label"] in found.labels:
        return _Origin(at, state, table=table["label"], offset=_offset(table["offset"]))
    return _Origin(at, state, reason=f"reads {operand}")


def _walk(found: Program, at: int, state: _State) -> list[_Origin]:
    """Every origin of the register ``state`` names just before statement
    ``at`` runs."""
    origins: list[_Origin] = []
    seen: set[tuple[int, _State]] = set()
    pending = [(at, state)]
    while pending:
        at, state = pending.pop()
        if (at, state) in seen:
            continue
        seen.add((at, state))
        jumped = [
            by
            for label in found.statements[at].labels
            for by in found.reached_by.get(label, ())
        ]
        if not found.falls_from[at] and not jumped:
            origins.append(_Origin(at, state, reason=_entered(found, at)))
            continue
        pending += [(by, state) for by in jumped]
        for by in found.falls_from[at]:
            effect = _effect(found, by, state)
            if effect is None:
                pending.append((by, state))
            elif isinstance(effect, _Origin):
                origins.append(effect)
            elif isinstance(effect, int):
                pending.append((effect, replace(state, tripled=False)))
            else:
                pending.append((by, effect))
    return origins


def _entered(found: Program, at: int) -> str:
    """Why a walk that reaches statement ``at`` with nothing before it ends
    there."""
    labels = found.statements[at].labels
    tables = sorted(
        {
            found.name(found.routine_of[by])
            for label in labels
            for by in found.pointed_by.get(label, ())
        }
    )
    if tables:
        return f"passed in to {found.name(at)}, entered through {', '.join(tables)}"
    if labels:
        return f"passed in to {found.name(at)}, which nothing reaches"
    return "passed in to unlabelled code nothing reaches"


# -- the sites -----------------------------------------------------------------


def _table_run(found: Program, label: str) -> list[tuple[str, str]]:
    """The directive and operand of each value of the data run at
    ``label``: its statements up to the next that is labelled or not
    data."""
    at = found.labels[label][0]
    values: list[tuple[str, str]] = []
    while at < len(found.statements):
        statement = found.statements[at]
        if values and statement.labels or statement.op not in asm_lex.WIDTHS:
            break
        values += [
            (statement.op, one.written) for one in asm_lex.operands(statement.operand)
        ]
        at += 1
    return values


def _wide(found: Program, at: int, register: str) -> bool:
    """Whether ``register`` is 16 bits wide at statement ``at``: the last
    ``REP``/``SEP`` of its flag above it in its routine says, and a routine
    that sets neither is taken as 16-bit."""
    flag = 0x20 if register == "A" else 0x10
    for back in range(at - 1, found.routine_of[at] - 1, -1):
        statement = found.statements[back]
        if statement.op in ("REP", "SEP"):
            value = _immediate(statement.operand)
            if value is not None and value & flag:
                return statement.op == "REP"
    return True


def _steps(found: Program, at: int, index: str) -> bool:
    """Whether the routine of statement ``at`` steps index register
    ``index`` by ``INX``/``INY``: walks a table rather than picking an
    entry of it."""
    ops = {"x": ("INX", "DEX"), "y": ("INY", "DEY")}[index.lower()]
    start = found.routine_of[at]
    end = start
    while end < len(found.statements) and found.routine_of[end] == start:
        end += 1
    return any(found.statements[one].op in ops for one in range(start, end))


def _table_values(found: Program, origin: _Origin) -> tuple[list[int], str]:
    """Every entry of the table ``origin`` reads, or why none is listed."""
    statement = found.statements[origin.at]
    label = origin.table
    index = _OPERAND_TABLE.fullmatch(statement.operand.strip())["index"]
    if index is None:
        return [], f"reads {statement.operand.strip()}, unindexed"
    if _steps(found, origin.at, index):
        return [], f"steps through {label}"
    run = _table_run(found, label)
    widths = {directive for directive, _ in run}
    numbers = [asm_lex.number(written) for _, written in run]
    if len(widths) != 1 or None in numbers:
        return [], f"reads a field of {label}'s records"
    width = asm_lex.WIDTHS[widths.pop()]
    wide = _wide(found, origin.at, LOADS[statement.op])
    read = 1 if origin.state.masked or not wide else 2
    if (read, width) == (2, 1):
        return [], f"reads words of {label}, a table of bytes"
    if origin.offset % width or (read, width) not in ((1, 1), (2, 2), (1, 2)):
        return [], f"reads {label} inside its {width}-byte entries"
    if (read, width) == (1, 2) and not origin.state.masked:
        return [], f"reads the low bytes of {label} with A 8-bit"
    mask = 0xFF if read == 1 else 0xFFFF
    return [number & mask for number in numbers if number is not None], ""


@dataclass(frozen=True)
class _Tables:
    """The pointer tables' lengths, in files."""

    lz2: int
    lz16: int


def _pointer_tables(found: Program) -> _Tables:
    """The pointer tables' lengths; ``DATA_06FC79`` must follow
    ``DATA_06F95E``, for an offset past the first to name a file of the
    second."""
    lengths = {}
    for label in POINTER_TABLES:
        run = _table_run(found, found.aliases(label)[0])
        if {directive for directive, _ in run} != {"dl"}:
            raise LoadersError(f"{label} is not a table of dl pointers")
        lengths[label] = len(run)
    after = found.labels[LZ2_TABLE][0] + 1
    while not found.statements[after].labels:
        after += 1
    if LZ16_TABLE not in found.statements[after].labels:
        raise LoadersError(f"{LZ16_TABLE} does not follow {LZ2_TABLE}")
    return _Tables(lengths[LZ2_TABLE], lengths[LZ16_TABLE])


def _files(
    values: Iterable[int], state: _State, site: str, tables: _Tables
) -> tuple[list[tuple[str | None, int]], list[int]]:
    """``values``, passed to ``site`` in ``state``'s form: the files they
    name, and those that name none. An offset into ``DATA_06F95E`` past its
    end is into ``DATA_06FC79``, which follows it."""
    table = site if site in POINTER_TABLES else DECOMPRESSORS[site][1]
    files: list[tuple[str | None, int]] = []
    none: list[int] = []
    for value in values:
        if state.tripled and value % 3:
            none.append(value)
            continue
        number = value // 3 if state.tripled else value
        if table is None:
            files.append((None, number))
        elif table == LZ2_TABLE and number < tables.lz2:
            files.append((LZ2_TABLE, number))
        elif site == LZ2_TABLE and number < tables.lz2 + tables.lz16:
            files.append((LZ16_TABLE, number - tables.lz2))
        elif table == LZ16_TABLE and number < tables.lz16:
            files.append((LZ16_TABLE, number))
        else:
            none.append(value)
    return files, none


def _sites(found: Program) -> list[tuple[int, str, _State]]:
    """Every site that takes a file number: each call or jump to a
    decompressor and each read of a pointer table indexed by X, with what
    it reaches and the form the number has there."""
    entries: dict[str, tuple[str, str, str | None]] = {}
    for name, (register, table) in DECOMPRESSORS.items():
        for alias in found.aliases(name):
            entries[alias] = (name, register, table)
    tables = {
        alias: table for table in POINTER_TABLES for alias in found.aliases(table)
    }
    inside = _inside(found, entries)
    sites = []
    for at, statement in enumerate(found.statements):
        if found.routine_of[at] in inside:
            continue
        if statement.op in CALLS or statement.op in JUMPS:
            target = _target(statement.operand)
            if target in entries:
                name, register, table = entries[target]
                # CODE_decompress_gfx_file keeps A's low byte.
                state = _State(register, register == "X", masked=table is None)
                sites.append((at, name, state))
        elif statement.op == "LDA":
            operand = _OPERAND_TABLE.fullmatch(statement.operand.strip())
            if (
                operand
                and operand["label"] in tables
                and not operand["offset"]
                and (operand["index"] or "").lower() == "x"
            ):
                table = tables[operand["label"]]
                sites.append((at, table, _State("X", True)))
    return sites


def _inside(found: Program, entries: Iterable[str]) -> set[int]:
    """The routines that are the decompressors: those their entries are in,
    and those only they call, jump or branch to or point at -- a hook's code
    that a decompressor jumps to, and the rest of the decompressor that the
    hook jumps back to, among them. What falls into a routine is not
    counted."""
    inside = {found.routine_of[found.labels[alias][0]] for alias in entries}
    entered_by = {}
    for at, routine in enumerate(found.routine_of):
        if routine != at or at in inside:
            continue
        entered_by[at] = {
            found.routine_of[by]
            for label in found.statements[at].labels
            for by in (
                *found.reached_by.get(label, ()),
                *found.pointed_by.get(label, ()),
            )
        } - {at}
    grown = True
    while grown:
        more = {at for at, by in entered_by.items() if by and by <= inside}
        grown = bool(more)
        inside |= more
        for at in more:
            del entered_by[at]
    return inside


def resolve(texts: Mapping[PurePosixPath, str]) -> tuple[Loader, ...]:
    """Every caller of the decompressors in ``texts`` (:func:`read_sources`)
    with the file numbers it can pass: a :class:`Loader` per routine,
    decompressor and way, ordered by routine."""
    found = program(texts)
    tables = _pointer_tables(found)
    grouped: dict[tuple[str, str, str, str], tuple[list, list, str]] = {}
    for at, site, state in _sites(found):
        for origin in _walk(found, at, state):
            routine = found.name(found.routine_of[origin.at])
            if origin.value is not None:
                mask = 0xFF if origin.state.masked else 0xFFFF
                how, reason, values = IMMEDIATE, "", [origin.value & mask]
            elif origin.table:
                values, reason = _table_values(found, origin)
                how = UNRESOLVED if reason else origin.table
            else:
                how, reason, values = UNRESOLVED, origin.reason, []
            files, none = _files(values, origin.state, site, tables)
            where = found.statements[origin.at].where
            one = grouped.setdefault((routine, site, how, reason), ([], [], where))
            one[0].extend(files)
            one[1].extend(none)
    loaders = [
        Loader(
            routine,
            site,
            how,
            tuple(sorted(set(files), key=lambda file: (file[0] or "", file[1]))),
            tuple(sorted(set(none))),
            reason,
            where,
        )
        for (routine, site, how, reason), (files, none, where) in grouped.items()
    ]
    return tuple(
        sorted(loaders, key=lambda one: (one.routine, one.site, one.how, one.reason))
    )


# -- the command ---------------------------------------------------------------

#: How a file's pointer table is said.
TABLE_NAMES = {LZ2_TABLE: "LZ2", LZ16_TABLE: "LZ16", None: "file"}


def describe(loader: Loader) -> str:
    """``loader`` in a line: its routine, site, way and numbers."""
    if loader.resolved:
        how = "immediate" if loader.how == IMMEDIATE else f"table {loader.how}"
        files = ", ".join(
            f"{TABLE_NAMES[table]} ${number:02X}" for table, number in loader.files
        )
    else:
        how, files = "unresolved", loader.reason
    line = f"{loader.routine:<40} {loader.site:<26} {how:<36} {files}"
    if loader.not_files:
        line += "; no file: " + ", ".join(f"${one:04X}" for one in loader.not_files)
    return f"{line}  ({loader.where})"


def run_loaders(args) -> int:
    """``yi loaders``: every caller of the decompressors, resolved."""
    try:
        loaders = resolve(read_sources(args.src))
    except LoadersError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    for one in loaders:
        print(describe(one))
    resolved = [one for one in loaders if one.resolved]
    immediates = sum(one.how == IMMEDIATE for one in resolved)
    print(
        f"{len(loaders)} loaders: {len(resolved)} resolved "
        f"({immediates} by immediate, {len(resolved) - immediates} by table), "
        f"{len(loaders) - len(resolved)} unresolved"
    )
    return 0


def add_loaders_command(commands) -> None:
    """Register ``loaders`` on the ``yi`` parser."""
    found = commands.add_parser(
        "loaders",
        help="every caller of the graphics and tilemap decompressors, "
        "with the file numbers it passes",
    )
    found.add_argument(
        "--src",
        type=Path,
        default=SRC_DIR,
        help="source root holding YI/ and Global/ (default yi/src)",
    )
    found.set_defaults(run=run_loaders)
