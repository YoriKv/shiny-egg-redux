"""Which of a build's patches wrote the same cartridge bytes.

Two patches that write the same bytes assemble without a word, and the later
one wins. The main pass's WLA symbol file records every write: its
addr-to-line mapping names the file and line of each statement that emitted
bytes, and each patch is its own file in the build's patch directory
(:data:`yi_tools.patches.GENERATED_DIR`), so a write is attributed to a patch
with no extra build. A patch writing over the game is the point of a patch
and no conflict; only a byte two or more patches wrote is.

**How far a statement reached is measured against the patch's source**, since
the mapping holds only where each statement began: to the next statement the
build emitted, when that is the same patch's, later in the same bank, and
nothing between them moves the program counter (:func:`_reaches`). Whatever
is uncertain counts one byte: a missed overlap is better than a false one.

**A custom sprite's rows** (:mod:`yi_tools.custom_sprites`) are written by
the build and not by a patch's file, so the caller names them: each sprite
one writer, before every patch, as the rows are written in their tables and
the patches after the game. A patch that writes one of them is in conflict
with the sprite; a sprite is never in conflict with itself.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from yi_tools import asm_lex
from yi_tools.patches import GENERATED_DIR, SUFFIX
from yi_tools.symbol_lines import macro_body
from yi_tools.symbols import SymbolFile, SymbolTable, names_a_place

#: A patch's file in the build's patch directory, as the symbol file names it.
_PATCH_FILE = re.compile(
    rf"(?:^|/){re.escape(GENERATED_DIR)}/([^/]+){re.escape(SUFFIX)}$"
)

#: A statement that moves the program counter without emitting where it
#: stands, or brings in lines that are not this file's. ``%`` before a name is
#: a macro call, which a binary literal never is.
_MOVES = re.compile(
    r"\b(?:org|base|skip|pushpc|pullpc|pad|align|fill|fillbyte|incsrc|incbin"
    r"|struct|endstruct|spcblock|endspcblock|arch|macro|endmacro|warnpc)\b"
    r"|%[A-Za-z_]",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PatchConflict:
    """One run of bytes the same two or more patches wrote."""

    #: The patches that wrote it, in apply order: the last one's bytes are
    #: what the cartridge holds. A custom sprite's name is
    #: :func:`yi_tools.custom_sprites.writer`'s, before them.
    patches: tuple[str, ...]
    #: The bus address of its first byte.
    start: int
    length: int
    #: The nearest label at or below it, plus an offset.
    place: str


@dataclass(frozen=True)
class _Mapped:
    addr: int
    file: str
    line: int


def find_conflicts(
    main: SymbolFile,
    sources: Mapping[str, str],
    others: Mapping[str, Iterable[int]] | None = None,
) -> tuple[PatchConflict, ...]:
    """The conflicts between the patches the build of ``main``, its main
    symbol file, assembled. ``sources`` is each patch's source as assembled,
    by id; a patch without one has each statement counted as one byte.
    ``others`` are the build's other writers by name, each with the bus
    addresses it wrote (:func:`yi_tools.custom_sprites.written`), ranked
    before the patches."""
    mapped = [
        _Mapped(addr, main.files[index], line) for addr, index, line in main.lines
    ]
    applied: list[str] = []
    shapes: dict[str, _Source | None] = {}
    writers: dict[int, list[str]] = {}
    for name, addrs in (others or {}).items():
        applied.append(name)
        for addr in addrs:
            who = writers.setdefault(addr, [])
            if name not in who:
                who.append(name)
    for index, here in enumerate(mapped):
        found = _PATCH_FILE.search(here.file)
        if found is None:
            continue
        patch_id = found[1]
        if patch_id not in shapes:
            applied.append(patch_id)
            held = sources.get(patch_id)
            shapes[patch_id] = None if held is None else _Source(held)
        after = mapped[index + 1] if index + 1 < len(mapped) else None
        for addr in range(
            here.addr, here.addr + _reaches(here, after, shapes[patch_id])
        ):
            who = writers.setdefault(addr, [])
            if patch_id not in who:
                who.append(patch_id)

    rank = {patch_id: index for index, patch_id in enumerate(applied)}
    runs: list[tuple[tuple[str, ...], int, int]] = []
    for addr in sorted(a for a, who in writers.items() if len(who) > 1):
        who = tuple(sorted(writers[addr], key=rank.__getitem__))
        if runs and runs[-1][0] == who and runs[-1][1] + runs[-1][2] == addr:
            runs[-1] = (who, runs[-1][1], runs[-1][2] + 1)
        else:
            runs.append((who, addr, 1))
    table = SymbolTable(main)
    return tuple(
        PatchConflict(who, start, length, _place(table, start))
        for who, start, length in runs
    )


def _place(table: SymbolTable, addr: int) -> str:
    """``addr`` by the nearest label at or below it in its bank."""
    located = table.label_at(addr, names_a_place)
    return f"${addr:06X}" if located is None else str(located)


class _Source:
    """A patch's source, read for what moves the program counter."""

    def __init__(self, text: str) -> None:
        self.lines = text.split("\n")
        #: The lines strictly inside a macro definition.
        self.macro_body = macro_body(self.lines)

    def moves(self, number: int, skip_first: bool = False) -> bool:
        """Whether line ``number`` holds anything that moves the program
        counter; with ``skip_first``, past its first statement, which is what
        a line opens with (``org X : db $80``) before what it emits."""
        if not 0 < number <= len(self.lines):
            return True
        segments = [
            s for s in asm_lex.unquoted(self.lines[number - 1]).split(":") if s.strip()
        ]
        if skip_first:
            segments = segments[1:]
        return any(_MOVES.search(segment) for segment in segments)

    def data_length(self, number: int) -> int | None:
        """The bytes line ``number`` wrote, when it is one data list, alone
        or after an ``org`` or a label; ``None`` when the line does not say.
        A macro body's line never says: an argument in it may stand for any
        number of values."""
        if not 0 < number <= len(self.lines) or number in self.macro_body:
            return None
        segments = [
            s for s in asm_lex.unquoted(self.lines[number - 1]).split(":") if s.strip()
        ]
        if len(segments) == 2 and _OPENER.match(segments[0]):
            segments = segments[1:]
        found = asm_lex.directive(segments[0]) if len(segments) == 1 else None
        # Its length is what it says only for numbers or names, no strings.
        if found is None or any(quote in found.text for quote in "\"'"):
            return None
        return found.width * len(found.text.split(","))


#: What a line may open with before its data: an ``org``, or a label.
_OPENER = re.compile(r"^\s*(?:org\b.*|[A-Za-z_][A-Za-z0-9_]*)\s*$", re.IGNORECASE)


def _reaches(here: _Mapped, after: _Mapped | None, source: _Source | None) -> int:
    """How many bytes the statement at ``here`` wrote: as many as its line
    says, when that is a data list (:meth:`_Source.data_length`); otherwise
    the distance to ``after``, the next statement the build emitted, when
    that is the same file's, higher in the same bank, and nothing on the rest
    of ``here``'s line, between the two or anywhere on ``after``'s line moves
    the program counter. Two entries on one line of a macro body are the
    macro run twice, and nothing says where. Anything else is one byte."""
    if source is None:
        return 1
    first = here.line
    if (said := source.data_length(first)) is not None:
        return said
    if (
        after is None
        or after.file != here.file
        or after.addr <= here.addr
        or after.addr >> 16 != here.addr >> 16
    ):
        return 1
    last = after.line
    if last < first or (last == first and first in source.macro_body):
        return 1
    if source.moves(first, skip_first=True):
        return 1
    if last > first and (
        any(source.moves(n) for n in range(first + 1, last)) or source.moves(last)
    ):
        return 1
    return after.addr - here.addr
