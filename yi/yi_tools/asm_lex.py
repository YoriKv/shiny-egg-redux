"""What a line of asar source is: the pieces every reader of the
disassembly's text splits it into.

- **Code**: a line before its comment (:func:`code`), a ``;`` inside double
  quotes being a character; also without its strings' contents
  (:func:`unquoted`).
- **A label**: a line that is one (:func:`label`), one that opens with one
  (:func:`split_label`), and the lines a label is declared on
  (:func:`label_lines`).
- **A data directive**, ``db``/``dw``/``dl``/``dd`` (:func:`directive`,
  :data:`WIDTHS`), and its comma-separated operands (:func:`operands`); the
  operands of the run of one directive's lines after a label
  (:func:`table`).
- **A number**, ``$`` hex or decimal (:func:`number`); **a define**, used
  (:func:`define`) or assigned (:func:`assignment`).
- **An ``incbin``** and its path (:func:`incbin`, :func:`incbins`).

The one line it writes is a ``db`` row of bytes (:func:`db_rows`).

They say what a line is and nothing of what may follow it: each reader keeps
its own rules for a run and its own errors. Standard library only.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

#: What a label is called: ``DATA_00B409``, ``CODE_x.loop``.
NAME = re.compile(r"[A-Za-z_][\w.]*")
#: The bytes each data directive emits a value.
WIDTHS = {"db": 1, "dw": 2, "dl": 3, "dd": 4}

_LABEL = re.compile(rf"\s*({NAME.pattern}):\s*")
_OPENING_LABEL = re.compile(rf"\s*({NAME.pattern}):")
_DIRECTIVE = re.compile(r"\s*(db|dw|dl|dd)\s+(\S.*?)\s*", re.IGNORECASE | re.DOTALL)
_NUMBER = re.compile(r"\$([0-9A-Fa-f]+)|([0-9]+)")
_DEFINE = re.compile(r"!(\w+)")
_ASSIGNMENT = re.compile(r"\s*!(\w+)\s*=\s*(.*?)\s*", re.DOTALL)
_MACRO_CALL = re.compile(r"\s*%(\w+)\([^)]*\)\s*")
_INCBIN = re.compile(r'\s*incbin\s+"([^"]+)"\s*', re.IGNORECASE)
_INCBIN_LINE = re.compile(r'^[ \t]*incbin[ \t]+"([^"]+)"', re.MULTILINE | re.IGNORECASE)


def code(line: str) -> str:
    """``line`` without its comment: up to the first ``;`` outside double
    quotes."""
    if '"' not in line:
        return line.split(";", 1)[0]
    quoted = False
    for at, character in enumerate(line):
        if character == '"':
            quoted = not quoted
        elif character == ";" and not quoted:
            return line[:at]
    return line


def unquoted(line: str) -> str:
    """``line`` without its comment or the contents of its strings, in
    double or single quotes, the quotes kept: a string reads as no
    statement."""
    out: list[str] = []
    quote = ""
    for char in line:
        if quote:
            if char == quote:
                quote = ""
                out.append(char)
            continue
        if char == ";":
            break
        if char in "\"'":
            quote = char
        out.append(char)
    return "".join(out)


def label(code: str) -> str | None:
    """The label ``code`` (a line's :func:`code`) declares when it is that
    and nothing else."""
    found = _LABEL.fullmatch(code)
    return None if found is None else found[1]


def split_label(code: str) -> tuple[str | None, str]:
    """The label ``code`` opens with, or ``None``, and the code after it."""
    found = _OPENING_LABEL.match(code)
    if found is None:
        return None, code
    return found[1], code[found.end() :]


def label_lines(text: str, name: str) -> list[int]:
    """Where each line of ``text`` that opens with label ``name`` starts."""
    return [
        found.start()
        for found in re.finditer(rf"^{re.escape(name)}:", text, re.MULTILINE)
    ]


def split(code: str, separator: str, base: int = 0) -> Iterator[tuple[str, int]]:
    """``code`` split at ``separator`` outside double quotes: each part and
    where it starts, counted from ``base``."""
    quoted = False
    start = 0
    for at, character in enumerate(code):
        if character == '"':
            quoted = not quoted
        elif character == separator and not quoted:
            yield code[start:at], base + start
            start = at + 1
    yield code[start:], base + start


@dataclass(frozen=True)
class Operand:
    """One operand as written, without the blanks around it, and where it is."""

    written: str
    start: int
    end: int


@dataclass(frozen=True)
class Directive:
    """A data directive: its mnemonic in lower case, and its operands' text
    and where that starts in the code."""

    mnemonic: str
    text: str
    start: int

    @property
    def width(self) -> int:
        return WIDTHS[self.mnemonic]

    def operands(self, base: int = 0) -> list[Operand]:
        """The operands, each placed from ``base`` plus where the code
        starts (:func:`operands`)."""
        return operands(self.text, base + self.start)


def directive(code: str) -> Directive | None:
    """The data directive ``code`` is, when it is one and has an operand."""
    found = _DIRECTIVE.fullmatch(code)
    if found is None:
        return None
    return Directive(found[1].lower(), found[2], found.start(2))


def operands(text: str, base: int = 0) -> list[Operand]:
    """``text`` split at commas outside double quotes, each operand placed
    from ``base``; an empty one is ``""``."""
    found = []
    for part, at in split(text, ",", base):
        written = part.strip()
        first = at + len(part) - len(part.lstrip())
        found.append(Operand(written, first, first + len(written)))
    return found


def number(written: str) -> int | None:
    """The number ``written`` is, ``$`` hex or decimal; ``None`` for anything
    else."""
    found = _NUMBER.fullmatch(written)
    if found is None:
        return None
    return int(found[1], 16) if found[1] else int(found[2])


def define(written: str) -> str | None:
    """The define ``written`` names, ``!Name``, without its ``!``."""
    found = _DEFINE.fullmatch(written)
    return None if found is None else found[1]


def assignment(code: str) -> tuple[str, str] | None:
    """The define ``code`` assigns, without its ``!``, and the value as
    written."""
    found = _ASSIGNMENT.fullmatch(code)
    return None if found is None else (found[1], found[2])


def incbin(code: str) -> str | None:
    """The path ``code`` ``incbin``\\ s, when it is that and nothing else."""
    found = _INCBIN.fullmatch(code)
    return None if found is None else found[1]


def incbins(text: str) -> Iterator[str]:
    """The path of each line of ``text`` that opens with an ``incbin``."""
    for found in _INCBIN_LINE.finditer(text):
        yield found[1]


def table(text: str, name: str, mnemonic: str) -> list[str] | None:
    """The operands of each ``mnemonic`` line after label ``name``'s first
    line, up to the first line that is neither one, blank nor a comment;
    ``None`` where ``text`` has no label ``name``. A label whose table is a
    call of a macro of ``text``, on its line or the next code line
    (``DATA_x: %Table()``), reads the macro's body instead."""
    found = label_lines(text, name)
    if not found:
        return None
    line_end = text.find("\n", found[0])
    if line_end < 0:
        return []
    first = code(text[found[0] : line_end]).split(":", 1)[1]
    if not first.strip():
        lines = (code(line) for line in text[line_end + 1 :].splitlines())
        first = next((line for line in lines if line.strip()), "")
    called = _MACRO_CALL.fullmatch(first)
    if called is not None:
        body = re.search(
            rf"^[ \t]*macro[ \t]+{re.escape(called[1])}[ \t]*\(", text, re.MULTILINE
        )
        if body is not None:
            line_end = text.find("\n", body.start())
    entries = []
    for line in text[line_end + 1 :].splitlines():
        stripped = code(line)
        if not stripped.strip():
            continue
        data = directive(stripped)
        if data is None or data.mnemonic != mnemonic:
            break
        entries += [operand.written for operand in data.operands()]
    return entries


#: The line above and below a file's head comment, as the source draws it.
RULE = ";" + "#" * 109


def db_rows(data: Sequence[int], width: int = 16) -> list[str]:
    """``data``, bytes, as tab-indented ``db $XX,...`` lines of ``width``."""
    return [
        "\tdb " + ",".join(f"${byte:02X}" for byte in data[at : at + width])
        for at in range(0, len(data), width)
    ]


def dw_rows(words: Sequence[int], width: int = 16) -> list[str]:
    """``words`` as tab-indented ``dw $XXXX,...`` lines of ``width``."""
    return [
        "\tdw " + ",".join(f"${word:04X}" for word in words[at : at + width])
        for at in range(0, len(words), width)
    ]
