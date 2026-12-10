"""Which source files each build step reads: the include graph, found by
interpreting the source just far enough.

Every pass assembles :data:`yi_tools.build.ENTRY`, a dispatcher on
``FileType``, and reaches the rest through ``incsrc``: plainly, through a path
built of defines and macro arguments, and from inside macro bodies that run
only when called (every bank is one). So a file's includes are not its
``incsrc`` lines: this runs each pass of :data:`yi_tools.build.PASSES` over
the statements that decide them -- defines, macro definitions and calls,
conditionals, loops, ``incsrc`` and ``includeonce`` -- with the defines the
build gives it, and records where each include lands.

- **A condition it cannot rule on takes every arm**, each from the state
  before it; a define the arms leave differently is unknown after them. A
  condition is ruled on by :func:`yi_tools.asm_expr.evaluate`; a define
  that cannot be reduced is unknown. A value is never guessed.
- **An include is an edge from the file its ``incsrc`` line is in**, which is
  where asar resolves it from, wherever the line runs: beside that file, then
  in asar's working directory (the game folder), then in the source's
  defaults on the include path (:data:`yi_tools.paths.DEFAULTS`). An include
  that lands on no file of the source -- one a build writes, or a path left
  unknown -- is left out.
- **A file on the include stack is not entered again**, nor a macro on the
  call stack, nor an ``includeonce`` file a second time; the edge is kept.
- **Each file is parsed once** into the statements that matter, which every
  pass then runs.

A :class:`Step` is a build step a person recognises, with its passes; its
:class:`Graph` is the union of theirs. Paths are :class:`PurePosixPath`\\ s
from the source root (``YI/Banks/Bank06.asm``), as an editor project's
overlay names them, and a :class:`Source` reads them, so a reader can lay a
project's files over the checkout's. ``docs/yi/includes.md`` is the design.

Standard library only.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol

from yi_tools.asm_expr import evaluate
from yi_tools.asm_lex import code
from yi_tools.build import ENTRY, PASSES, Pass
from yi_tools.paths import DEFAULTS, GAME_FOLDER
from yi_tools.rom_versions import DEFAULT_VERSION, version


class IncludeError(Exception):
    """A source file whose blocks do not nest: what asar would refuse too."""


class Source(Protocol):
    """Where the source files are read from."""

    def read(self, path: PurePosixPath) -> str | None:
        """The file at ``path``, from the source root; ``None`` for no such
        file."""


class DiskSource:
    """The source files of a source root on disk, such as the checkout's."""

    def __init__(self, src_dir: Path) -> None:
        self._root = src_dir

    def read(self, path: PurePosixPath) -> str | None:  # noqa: D102
        found = self._root.joinpath(*path.parts)
        if not found.is_file():
            return None
        # Latin-1 reads every byte: asar reads bytes, and a comment may hold
        # any.
        return found.read_bytes().decode("latin-1")


#: The pass's entry, from the source root.
ROOT = PurePosixPath(posixpath.normpath(f"{GAME_FOLDER}/{ENTRY}"))
_GAME = PurePosixPath(GAME_FOLDER)
_DEFAULTS = _GAME / DEFAULTS

#: Each step's words, by :attr:`yi_tools.build.Pass.step`.
TITLES = {
    "init": "Lay down the ROM",
    "superfx": "The SuperFX program",
    "sound": "The sound",
    "game": "The game",
    "finalize": "Finalize",
    "checksum": "Checksum",
}


@dataclass(frozen=True)
class Step:
    """A build step, and the passes it runs."""

    #: As the command line names it.
    id: str
    title: str
    passes: tuple[Pass, ...]


def _steps() -> tuple[Step, ...]:
    grouped: dict[str, list[Pass]] = {}
    for one in PASSES:
        grouped.setdefault(one.step, []).append(one)
    return tuple(
        Step(step, TITLES[step], tuple(passes)) for step, passes in grouped.items()
    )


#: The steps, in build order.
STEPS = _steps()


@dataclass(frozen=True)
class Graph:
    """What a pass, or a step's passes, reached from :attr:`root`: each
    including file's includes, in order of first inclusion, none twice."""

    root: PurePosixPath
    children: Mapping[PurePosixPath, tuple[PurePosixPath, ...]]

    @property
    def files(self) -> frozenset[PurePosixPath]:
        """Every file reached, the root included."""
        return frozenset(
            {
                self.root,
                *self.children,
                *(c for cs in self.children.values() for c in cs),
            }
        )


def union(graphs: Iterable[Graph]) -> Graph:
    """``graphs``, of one root, as one: each file's includes merged in the
    order first seen."""
    graphs = tuple(graphs)
    merged: dict[PurePosixPath, dict[PurePosixPath, None]] = {}
    for graph in graphs:
        for parent, children in graph.children.items():
            merged.setdefault(parent, {}).update(dict.fromkeys(children))
    return Graph(graphs[0].root, {p: tuple(cs) for p, cs in merged.items()})


def steps(
    source: Source, defines: Sequence[tuple[str, str]] = ()
) -> tuple[tuple[Step, Graph], ...]:
    """Every step with its graph, read from ``source`` with a build's own
    ``defines`` (a build's features':
    :func:`yi_tools.features.build_defines`) beside each pass's."""
    files = _Files(source)
    romid = version(DEFAULT_VERSION).romid
    return tuple(
        (
            step,
            union(
                _Run(files, {**dict(one.defines(romid)), **dict(defines)}).graph()
                for one in step.passes
            ),
        )
        for step in STEPS
    )


def graph(source: Source, defines: Mapping[str, str]) -> Graph:
    """What one pass given ``defines``, all of them, reaches of ``source``."""
    return _Run(_Files(source), defines).graph()


# -- the statements ------------------------------------------------------------

#: A line that may be a statement that matters: everything else is skipped
#: before it is split.
_CANDIDATE = re.compile(
    r"^[ \t]*(?:[!%<]|(?:if|elseif|else|endif|while|endwhile|for|endfor|macro"
    r"|endmacro|incsrc|includeonce)\b)[^\n]*",
    re.MULTILINE | re.IGNORECASE,
)
_ASSIGN = re.compile(r"!(\S+?)\s*(\?=|:=|#=|\+=|=)\s*(.*)", re.DOTALL)
_CALL = re.compile(r"%(\S+?)\((.*)\)", re.DOTALL)
_MACRO = re.compile(r"macro\s+(\S+?)\s*\((.*)\)", re.IGNORECASE | re.DOTALL)
_ARGUMENT = re.compile(r"<([A-Za-z_]\w*)>")
_NAME = re.compile(r"\w+")


@dataclass(frozen=True)
class _Assign:
    name: str
    operator: str
    value: str


@dataclass(frozen=True)
class _Include:
    written: str
    file: PurePosixPath


@dataclass(frozen=True)
class _Once:
    file: PurePosixPath


@dataclass(frozen=True)
class _Call:
    written: str


@dataclass(frozen=True)
class _Dynamic:
    """A line that opens with a macro argument: what it is is known only
    once the argument is."""

    written: str
    file: PurePosixPath


@dataclass(frozen=True)
class _If:
    #: Each arm's condition, ``None`` for ``else``, and its statements.
    arms: tuple[tuple[str | None, tuple], ...]


@dataclass(frozen=True)
class _Loop:
    #: ``None`` for a ``for`` loop.
    condition: str | None
    body: tuple


@dataclass(frozen=True, eq=False)
class _Macro:
    name: str
    parameters: tuple[str, ...]
    body: tuple
    file: PurePosixPath


def _head(line: str) -> str:
    found = re.match(r"[A-Za-z]+", line)
    return found[0].lower() if found else ""


def _single(line: str, file: PurePosixPath) -> object | None:
    """The one-line statement ``line`` is, or ``None``."""
    if line.startswith("!"):
        found = _ASSIGN.fullmatch(line)
        return None if found is None else _Assign(*found.groups())
    if line.startswith("%"):
        return _Call(line) if _CALL.fullmatch(line) else None
    if line.startswith("<"):
        return _Dynamic(line, file)
    head = _head(line)
    if head == "incsrc":
        return _Include(line[len(head) :].strip(), file)
    if head == "includeonce":
        return _Once(file)
    return None


class _Block:
    """A block being parsed: its kind, where it opened, and its statements,
    an ``if``'s by arm."""

    def __init__(self, kind: str, number: int, held: object = None) -> None:
        self.kind = kind
        self.number = number
        self.held = held
        self.body: list = []
        #: An ``if``'s arms: each condition, ``None`` for ``else``, and its
        #: statements.
        self.arms: list[tuple[str | None, list]] = []

    @property
    def statements(self) -> list:
        """Where the next statement goes."""
        return self.arms[-1][1] if self.kind == "if" else self.body


def parse(text: str, file: PurePosixPath) -> tuple:
    """``text``, the file at ``file``, as the statements that decide its
    includes, blocks nested. A block that does not nest raises
    :class:`IncludeError`, naming the line."""
    blocks = [_Block("file", 0)]
    for found in _CANDIDATE.finditer(text):
        line = code(found[0]).strip()
        if not line:
            continue
        head = _head(line)
        block = blocks[-1]
        if head in ("if", "while", "for", "macro"):
            number = text.count("\n", 0, found.start()) + 1
            opened = _Block(head, number)
            if head == "if":
                opened.arms.append((line[2:].strip(), []))
            elif head == "while":
                opened.held = line[5:].strip()
            elif head == "macro":
                declared = _MACRO.fullmatch(line)
                if declared is None:
                    raise IncludeError(f"{file}:{number}: a macro asar would refuse")
                opened.held = (
                    declared[1],
                    tuple(p.strip() for p in declared[2].split(",") if p.strip()),
                )
            blocks.append(opened)
        elif head in ("elseif", "else", "endif", "endwhile", "endfor", "endmacro"):
            wanted = "if" if head in ("elseif", "else", "endif") else head[3:]
            if block.kind != wanted:
                number = text.count("\n", 0, found.start()) + 1
                raise IncludeError(f"{file}:{number}: {head} without its {wanted}")
            if head == "elseif":
                block.arms.append((line[6:].strip(), []))
            elif head == "else":
                block.arms.append((None, []))
            else:
                blocks.pop()
                blocks[-1].statements.append(_closed(block, file))
        else:
            statement = _single(line, file)
            if statement is not None:
                block.statements.append(statement)
    if len(blocks) != 1:
        raise IncludeError(
            f"{file}:{blocks[-1].number}: {blocks[-1].kind} is never closed"
        )
    return tuple(blocks[0].body)


def _closed(block: _Block, file: PurePosixPath) -> object:
    """The statement ``block`` is, closed."""
    if block.kind == "if":
        return _If(tuple((condition, tuple(arm)) for condition, arm in block.arms))
    if block.kind == "macro":
        name, parameters = block.held
        return _Macro(name, parameters, tuple(block.body), file)
    return _Loop(block.held, tuple(block.body))


# -- the interpreter --------------------------------------------------------------


class _Unknown:
    """A define whose value, or whether it is defined, is not known."""

    def __repr__(self) -> str:
        return "UNKNOWN"


UNKNOWN = _Unknown()
#: A define or macro not defined, in an undo log.
_ABSENT = object()
#: How deep a define's value may hold others before it is taken as unknown.
_DEPTH = 32


class _Files:
    """Each source file read and parsed once, for every pass."""

    def __init__(self, source: Source) -> None:
        self._source = source
        self._parsed: dict[PurePosixPath, tuple | None] = {}

    def statements(self, path: PurePosixPath) -> tuple | None:
        """The statements of the file at ``path``; ``None`` for no such file."""
        if path not in self._parsed:
            text = self._source.read(path)
            self._parsed[path] = None if text is None else parse(text, path)
        return self._parsed[path]


class _Run:
    """One pass interpreted: its defines, its macros, and the includes it
    reached."""

    def __init__(self, files: _Files, defines: Mapping[str, str]) -> None:
        self._files = files
        #: By name: the value as written, or :data:`UNKNOWN`.
        self._defines: dict[str, str | _Unknown] = dict(defines)
        #: By name: each definition the macro may have.
        self._macros: dict[str, tuple[_Macro, ...]] = {}
        #: Each including file's includes, an ordered set.
        self._edges: dict[PurePosixPath, dict[PurePosixPath, None]] = {}
        self._including: list[PurePosixPath] = []
        self._calling: list[_Macro] = []
        self._once: set[PurePosixPath] = set()
        #: An undo log per arm being taken: each name changed, and what it
        #: was before the arm.
        self._logs: list[dict[tuple[str, str], object]] = []

    def graph(self) -> Graph:
        self._enter(ROOT)
        return Graph(ROOT, {p: tuple(cs) for p, cs in self._edges.items()})

    # -- the state, undoable ---------------------------------------------------

    def _get(self, key: tuple[str, str]) -> object:
        table = self._defines if key[0] == "!" else self._macros
        return table.get(key[1], _ABSENT)

    def _put(self, key: tuple[str, str], value: object) -> None:
        if self._logs and key not in self._logs[-1]:
            self._logs[-1][key] = self._get(key)
        self._restore(key, value)

    def _restore(self, key: tuple[str, str], value: object) -> None:
        table = self._defines if key[0] == "!" else self._macros
        if value is _ABSENT:
            table.pop(key[1], None)
        else:
            table[key[1]] = value

    def _fork(self, arms: Sequence[Callable[[], None]], fallthrough: bool) -> None:
        """Take every one of ``arms`` from the state before them, and, with
        ``fallthrough``, none; then keep what every way leaves alike, and
        make the rest unknown (a macro, every definition it may have)."""
        outcomes: list[dict[tuple[str, str], object]] = []
        for arm in arms:
            self._logs.append({})
            arm()
            log = self._logs.pop()
            outcomes.append({key: self._get(key) for key in log})
            for key, before in log.items():
                self._restore(key, before)
        if fallthrough:
            outcomes.append({})
        for key in {key for outcome in outcomes for key in outcome}:
            before = self._get(key)
            ways = [outcome.get(key, before) for outcome in outcomes]
            if key[0] == "%":
                merged = tuple(
                    dict.fromkeys(m for way in ways if way is not _ABSENT for m in way)
                )
            else:
                merged = ways[0] if all(way == ways[0] for way in ways) else UNKNOWN
            if merged is not before:
                self._put(key, merged)

    # -- the text --------------------------------------------------------------

    def _expand(self, text: str, depth: int = 0) -> str | None:
        """``text`` with every define in it replaced, as asar does as it
        reads a line; ``None`` where one is not known."""
        if "!" not in text:
            return text
        if depth > _DEPTH:
            return None
        out: list[str] = []
        at = 0
        while (mark := text.find("!", at)) >= 0:
            if mark > 0 and text[mark - 1] == "\\":
                out.append(text[at : mark - 1] + "!")
                at = mark + 1
                continue
            out.append(text[at:mark])
            if text.startswith("{", mark + 1):
                close, nested = mark + 2, 1
                while close < len(text) and nested:
                    nested += {"{": 1, "}": -1}.get(text[close], 0)
                    close += 1
                if nested:
                    return None
                name = self._expand(text[mark + 2 : close - 1], depth + 1)
                at = close
            else:
                found = _NAME.match(text, mark + 1)
                if found is None:
                    out.append("!")
                    at = mark + 1
                    continue
                name, at = found[0], found.end()
            if name is None or not _NAME.fullmatch(name):
                return None
            value = self._defines.get(name)
            if not isinstance(value, str):
                return None
            value = self._expand(value, depth + 1)
            if value is None:
                return None
            out.append(value)
        out.append(text[at:])
        return "".join(out)

    def _defined(self, name: str) -> int | None:
        value = self._defines.get(name, _ABSENT)
        if value is _ABSENT:
            return 0
        return None if value is UNKNOWN else 1

    def _line(self, written: str, frame: Mapping[str, str | None]) -> str | None:
        """``written`` with the macro's arguments in it, then its defines."""
        argued = _substitute(written, frame)
        return None if argued is None else self._expand(argued)

    def _condition(self, written: str, frame: Mapping[str, str | None]) -> int | None:
        line = self._line(written, frame)
        return None if line is None else evaluate(line, defined=self._defined)

    # -- the statements --------------------------------------------------------

    def _enter(self, path: PurePosixPath) -> None:
        statements = self._files.statements(path)
        if statements is None:
            return
        self._including.append(path)
        try:
            self._run(statements, {})
        finally:
            self._including.pop()

    def _run(self, statements: Sequence, frame: Mapping[str, str | None]) -> None:
        for statement in statements:
            kind = type(statement)
            if kind is _Assign:
                self._assign(statement, frame)
            elif kind is _If:
                self._if(statement, frame)
            elif kind is _Include:
                self._include(statement, frame)
            elif kind is _Call:
                self._call(statement.written, frame)
            elif kind is _Macro:
                self._put(("%", statement.name), (statement,))
            elif kind is _Loop:
                self._loop(statement, frame)
            elif kind is _Once:
                self._once.add(statement.file)
            elif kind is _Dynamic:
                line = _substitute(statement.written, frame)
                found = None if line is None else _single(line, statement.file)
                if found is not None and not isinstance(found, _Dynamic):
                    self._run((found,), {})

    def _assign(self, statement: _Assign, frame: Mapping[str, str | None]) -> None:
        name = self._line(statement.name, frame)
        if name is None or not _NAME.fullmatch(name):
            return
        value = _substitute(statement.value, frame)
        held = self._defines.get(name, _ABSENT)
        operator = statement.operator
        if operator == "?=":
            if held is _ABSENT:
                self._put(("!", name), UNKNOWN if value is None else value)
            elif held is UNKNOWN:
                self._put(("!", name), UNKNOWN)
            return
        if value is None:
            self._put(("!", name), UNKNOWN)
        elif operator == "=":
            self._put(("!", name), value)
        elif operator == "+=":
            self._put(
                ("!", name),
                value
                if held is _ABSENT
                else (UNKNOWN if held is UNKNOWN else held + value),
            )
        else:
            expanded = self._expand(value)
            if expanded is None:
                self._put(("!", name), UNKNOWN)
            elif operator == ":=":
                self._put(("!", name), expanded)
            else:
                number = evaluate(expanded, defined=self._defined)
                self._put(("!", name), UNKNOWN if number is None else str(number))

    def _if(self, statement: _If, frame: Mapping[str, str | None]) -> None:
        taken: list[tuple] = []
        ruled = False
        for condition, body in statement.arms:
            value = 1 if condition is None else self._condition(condition, frame)
            if value == 0:
                continue
            taken.append(body)
            if value is not None:
                ruled = True
                break
        if ruled and len(taken) == 1:
            self._run(taken[0], frame)
        elif taken:
            self._fork(
                [lambda body=body: self._run(body, frame) for body in taken],
                fallthrough=not ruled,
            )

    def _loop(self, statement: _Loop, frame: Mapping[str, str | None]) -> None:
        if statement.condition is not None:
            if self._condition(statement.condition, frame) == 0:
                return
        self._fork([lambda: self._run(statement.body, frame)], fallthrough=True)

    def _include(self, statement: _Include, frame: Mapping[str, str | None]) -> None:
        line = self._line(statement.written, frame)
        if line is None:
            return
        target = self._resolve(line.replace('"', "").strip(), statement.file)
        if target is None:
            return
        self._edges.setdefault(statement.file, {})[target] = None
        if target in self._including or target in self._once:
            return
        self._enter(target)

    def _resolve(self, written: str, file: PurePosixPath) -> PurePosixPath | None:
        """Where asar finds ``written``, included from ``file``: beside it,
        in the game folder, then in the source's defaults."""
        written = written.replace("\\", "/")
        if not written or written.startswith("/") or ":" in written:
            return None
        for base in (file.parent, _GAME, _DEFAULTS):
            joined = posixpath.normpath(f"{base}/{written}")
            if joined == ".." or joined.startswith("../"):
                continue
            path = PurePosixPath(joined)
            if self._files.statements(path) is not None:
                return path
        return None

    def _call(self, written: str, frame: Mapping[str, str | None]) -> None:
        argued = _substitute(written, frame)
        found = None if argued is None else _CALL.fullmatch(argued)
        if found is None:
            return
        name = self._expand(found[1])
        if name is None:
            return
        arguments = tuple(
            self._expand(argument.strip()) for argument in _arguments(found[2])
        )
        if arguments == ("",):
            arguments = ()
        runnable = [
            macro
            for macro in self._macros.get(name, ())
            if macro not in self._calling and len(macro.parameters) == len(arguments)
        ]
        if not runnable:
            return
        calls = [lambda macro=macro: self._body(macro, arguments) for macro in runnable]
        if len(calls) == 1:
            calls[0]()
        else:
            self._fork(calls, fallthrough=False)

    def _body(self, macro: _Macro, arguments: tuple[str | None, ...]) -> None:
        self._calling.append(macro)
        try:
            self._run(macro.body, dict(zip(macro.parameters, arguments, strict=True)))
        finally:
            self._calling.pop()


def _substitute(written: str, frame: Mapping[str, str | None]) -> str | None:
    """``written`` with each ``<name>`` of ``frame``, a macro's arguments,
    replaced; ``None`` where one is not known."""
    if not frame or "<" not in written:
        return written
    unknown = False

    def argument(found: re.Match) -> str:
        nonlocal unknown
        if found[1] not in frame:
            return found[0]
        value = frame[found[1]]
        if value is None:
            unknown = True
            return ""
        return value

    replaced = _ARGUMENT.sub(argument, written)
    return None if unknown else replaced


def _arguments(text: str) -> list[str]:
    """A call's arguments, split at the commas outside quotes and
    parentheses."""
    found: list[str] = []
    depth, quoted, start = 0, False, 0
    for at, character in enumerate(text):
        if character == '"':
            quoted = not quoted
        elif quoted:
            continue
        elif character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
        elif character == "," and depth == 0:
            found.append(text[start:at])
            start = at + 1
    found.append(text[start:])
    return found
