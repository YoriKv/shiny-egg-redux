"""Literal data in assembly text: the bytes a run of ``db``/``dw``/``dl``/``dd``
lines emits between two labels, and its values rewritten in place.

A run is the lines after its start label up to its end label, or to the end
of the text when it has none: a table file holds its run and nothing after
it, its end label being in the bank that includes it. Inside it a
line is blank, a comment, a label (which :attr:`Run.labels` places) or one
data directive of numbers, ``$`` hex or decimal, or ``!Name`` defines the
caller gives the values of (:func:`defines` reads a constants file); anything
else -- a label expression, an ``incbin``, a conditional, a macro call, two
statements on a line -- is not bytes on its own, and raises naming the line.
:func:`rewritten` changes numbers and nothing else of the text, and
:func:`with_define` a constants file's. A line is read by
:mod:`yi_tools.asm_lex`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from yi_tools import asm_lex


class AsmDataError(ValueError):
    """A run that cannot be read or written as literal data."""


@dataclass(frozen=True)
class Value:
    """One number of a data line."""

    #: Its first byte, counted from the run's.
    offset: int
    width: int
    number: int
    #: Where it is written in the text.
    start: int
    end: int
    #: Written in ``$`` hex, not decimal.
    hex: bool
    #: The define it is written as, without its ``!``; ``None`` for a number.
    define: str | None = None


@dataclass(frozen=True)
class Run:
    """What a run emits."""

    data: bytes
    #: Each label inside the run at the offset of the byte after it; the
    #: start label is at 0.
    labels: Mapping[str, int]
    values: tuple[Value, ...]
    #: Where its lines are in the text: from the line after the start label
    #: to the end label's line, or to the end of the text.
    lines: tuple[int, int]


def run(
    text: str,
    start: str,
    end: str | None,
    name: str = "the text",
    defines: Mapping[str, int] | None = None,
) -> Run:
    """The run of ``text`` from label ``start`` to label ``end``, or to the
    end of the text when ``end`` is ``None``. ``name`` names the text in an
    error. A value written ``!Name`` is ``defines``' number for ``Name``; one
    it does not hold raises."""
    data = bytearray()
    labels = {start: 0}
    values: list[Value] = []
    at, number = _after_label(text, start, name)
    first = at
    for line in text[at:].splitlines(keepends=True):
        number += 1
        code = asm_lex.code(line)
        if not code.strip():
            at += len(line)
            continue
        if (label := asm_lex.label(code)) is not None:
            if label == end:
                return Run(bytes(data), labels, tuple(values), (first, at))
            labels[label] = len(data)
            at += len(line)
            continue
        directive = asm_lex.directive(code)
        if directive is None:
            raise AsmDataError(
                f"{name} line {number}: {line.strip()!r} is not literal data"
            )
        for operand in directive.operands(at):
            written = operand.written
            literal = asm_lex.number(written)
            define = asm_lex.define(written)
            if literal is not None:
                value = literal
            elif define is not None and defines is not None and define in defines:
                value = defines[define]
            else:
                raise AsmDataError(f"{name} line {number}: {written!r} is not a number")
            if value >= 1 << 8 * directive.width:
                raise AsmDataError(
                    f"{name} line {number}: {written} does not fit a "
                    f"{directive.mnemonic} value"
                )
            values.append(
                Value(
                    len(data),
                    directive.width,
                    value,
                    operand.start,
                    operand.end,
                    literal is not None and written.startswith("$"),
                    define,
                )
            )
            data += value.to_bytes(directive.width, "little")
        at += len(line)
    if end is None:
        return Run(bytes(data), labels, tuple(values), (first, at))
    raise AsmDataError(f"{name} has no label {end} after {start}")


def rewritten(
    text: str,
    start: str,
    end: str | None,
    numbers: Mapping[int, int],
    name: str = "the text",
    defines: Mapping[str, int] | None = None,
) -> str:
    """``text`` with the value of the run from ``start`` to ``end`` (as
    :func:`run` reads it) whose first byte is at each key of ``numbers``
    made that number, written as the value was: ``$`` and hex digits of the
    directive's width, or decimal; one written as a define (``defines``, as
    :func:`run` reads them) in ``$`` hex. An unchanged value keeps its token.
    Every other character stays."""
    values = {
        value.offset: value for value in run(text, start, end, name, defines).values
    }
    edits = []
    for offset, number in numbers.items():
        value = values.get(offset)
        if value is None:
            raise AsmDataError(
                f"no value of {name} starts {offset:#x} bytes into {start}"
            )
        if not 0 <= number < 1 << 8 * value.width:
            raise AsmDataError(
                f"{number:#x} does not fit the {value.width}-byte value "
                f"{offset:#x} bytes into {start} in {name}"
            )
        if number != value.number:
            written = (
                f"${number:0{2 * value.width}X}"
                if value.hex or value.define is not None
                else str(number)
            )
            edits.append((value.start, value.end, written))
    for first, last, written in sorted(edits, reverse=True):
        text = text[:first] + written + text[last:]
    return text


def label_words(
    text: str, start: str, end: str | None, name: str = "the text"
) -> list[str]:
    """The labels a run of ``dw`` lines of labels names, from label
    ``start`` to label ``end`` (or the end of the text, ``None``), in order:
    a pointer table. Any other line but a blank, a comment or a label raises
    naming it."""
    found: list[str] = []
    at, number = _after_label(text, start, name)
    for line in text[at:].splitlines():
        number += 1
        code = asm_lex.code(line)
        if not code.strip():
            continue
        if (label := asm_lex.label(code)) is not None:
            if label == end:
                return found
            continue
        directive = asm_lex.directive(code)
        if directive is None or directive.mnemonic != "dw":
            raise AsmDataError(f"{name} line {number}: {line.strip()!r} is not dw")
        for operand in directive.operands():
            written = operand.written
            if not asm_lex.NAME.fullmatch(written):
                raise AsmDataError(f"{name} line {number}: {written!r} is not a label")
            found.append(written)
    if end is None:
        return found
    raise AsmDataError(f"{name} has no label {end} after {start}")


def defines(text: str, name: str = "the text") -> dict[str, int]:
    """The defines of a constants file, a line each ``!Name = $NN`` or
    decimal, by name without the ``!``. Blank and comment lines are skipped;
    any other line raises naming it."""
    found = {}
    for number, line in enumerate(text.splitlines(), 1):
        code = asm_lex.code(line)
        if not code.strip():
            continue
        assignment = asm_lex.assignment(code)
        value = None if assignment is None else asm_lex.number(assignment[1])
        if assignment is None or value is None:
            raise AsmDataError(
                f"{name} line {number}: {line.strip()!r} is not a define of a number"
            )
        found[assignment[0]] = value
    return found


def with_define(
    text: str, define: str, number: int, digits: int, name: str = "the text"
) -> str:
    """``text`` with the line of ``define``, named without its ``!``, giving it
    ``number``: in ``$`` hex of ``digits`` digits, a negative one in two's
    complement, or in decimal where the line has a decimal number. Every other
    character stays. A ``text`` that does not define it on one line alone
    raises, naming both."""
    found = list(
        re.finditer(
            rf"^[ \t]*!{re.escape(define)}[ \t]*=[ \t]*([^\s;]+)", text, re.MULTILINE
        )
    )
    if len(found) != 1:
        raise AsmDataError(f"{name} does not define !{define} once")
    (line,) = found
    written = (
        str(number)
        if line[1].isdecimal()
        else f"${number & (1 << 4 * digits) - 1:0{digits}X}"
    )
    return text[: line.start(1)] + written + text[line.end(1) :]


def _after_label(text: str, label: str, name: str) -> tuple[int, int]:
    """Where the line after label ``label``'s starts in ``text``, and the
    label's line number."""
    found = asm_lex.label_lines(text, label)
    if not found:
        raise AsmDataError(f"{name} has no label {label}")
    if len(found) > 1:
        lines = ", ".join(str(text.count("\n", 0, at) + 1) for at in found)
        raise AsmDataError(f"{name} has label {label} on lines {lines}")
    number = text.count("\n", 0, found[0]) + 1
    newline = text.find("\n", found[0])
    if newline < 0:
        raise AsmDataError(f"{name} ends at label {label}")
    if asm_lex.code(text[found[0] + len(label) + 1 : newline]).strip():
        raise AsmDataError(f"{name} line {number}: code follows label {label}")
    return newline + 1, number
