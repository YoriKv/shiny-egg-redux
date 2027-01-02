"""Bank ``$51``'s text as source rows and as bytes: the message bodies, the
level names, and the two pointer tables that name them.

``YI/SuperFX/Banks/Bank51.asm`` writes the text with ``table
"Tables/Fonts/Main.txt"``: a quoted character is its font byte, a ``db $XX``
a glyph byte the table has no character for, and asar reads ``!name`` inside
quotes as a define, so a ``!`` that would start one is written ``\\!``.

- **A message** (``docs/yi/superfx.md`` §3.18) is glyph bytes and control
  words ``$XXFF`` (bytes ``$FF``, ``$XX``), ended by ``$FFFF``. Control
  ``$60`` draws a picture and is followed by :data:`PICTURE_PARAMETERS`
  bytes. :func:`message` reads one, :func:`message_bytes` writes its bytes and
  :func:`message_rows` its canonical source rows.
- **A level name** (§3.17) is ``$FF``, a column, the first line's glyphs, then
  ``$FE``, a row, a column and the glyphs of each further line, ended by
  ``$FD``: :func:`level_name`, :func:`level_name_bytes`,
  :func:`level_name_rows`.
- **A body** is the data rows under a run of label lines, up to the next
  label (:func:`body`); :func:`body_rewritten` replaces them and nothing else.
- **A pointer table** is ``dw <label>`` rows, ``$0000`` for none
  (:func:`pointers`); :func:`pointer_rewritten` changes one entry.
- **The text block** runs from :data:`MESSAGE_POINTERS` to the end of
  :data:`NAME_SENTINEL`'s body: :func:`block_size` is its bytes, what the
  bank's free bytes after it give way to.

Standard library only.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from yi_tools import asm_lex

#: The file, within the game folder.
TEXT_FILE = PurePosixPath("SuperFX/Banks/Bank51.asm")
#: The font table the file names, within the game folder.
FONT_FILE = PurePosixPath("Tables/Fonts/Main.txt")

MESSAGE_POINTERS = "DATA_message_box_text_ptrs"
NAME_POINTERS = "DATA_level_name_string_ptrs"
#: What every level-name slot no stage plays points at; never edited.
NAME_SENTINEL = "DATA_level_name_garbage_sentinel"

#: A control word's low byte; its high byte is the command.
CONTROL = 0xFF
#: The command that ends a message.
END = 0xFF
#: The command that draws a picture, and the bytes that follow it.
PICTURE = 0x60
PICTURE_PARAMETERS = 7

#: A level name's codes: the first line, each further line, the end.
FIRST_LINE = 0xFF
NEXT_LINE = 0xFE
NAME_END = 0xFD

#: The directives the text is written in.
_TEXT_DIRECTIVES = ("db", "dw")
_LABEL_START = re.compile(rf"^({asm_lex.NAME.pattern}):", re.M)
#: What may follow ``!`` to make asar read a define.
_DEFINE_START = re.compile(r"[A-Za-z0-9_{]")


class TextError(ValueError):
    """Text that cannot be read or written as this bank's formats."""


# -- the font -------------------------------------------------------------------


def font(table: str) -> dict[str, int]:
    """The byte of each character of an asar ``table`` file's text, a
    ``<character>=<HH>`` a line."""
    found = {}
    for number, line in enumerate(table.splitlines(), 1):
        if not line:
            continue
        character, _, code = line.rpartition("=")
        if len(character) != 1 or not re.fullmatch(r"[0-9A-Fa-f]{2}", code):
            raise TextError(f"font table line {number}: {line!r} is not <char>=<HH>")
        found[character] = int(code, 16)
    return found


def characters(table: Mapping[str, int]) -> dict[int, str]:
    """``table`` (:func:`font`) the other way around: each byte's character."""
    return {code: character for character, code in table.items()}


# -- source rows -----------------------------------------------------------------


def _text_directive(code: str) -> asm_lex.Directive | None:
    """The ``db`` or ``dw`` statement ``code`` is."""
    directive = asm_lex.directive(code)
    if directive is None or directive.mnemonic not in _TEXT_DIRECTIVES:
        return None
    return directive


def _statements(
    code: str, base: int, where: str
) -> list[tuple[asm_lex.Directive, list[asm_lex.Operand]]]:
    """The data statements of a line's code: directive and values, each
    value placed from ``base``. Anything else raises naming ``where``."""
    found = []
    for part, at in asm_lex.split(code, ":", base):
        directive = _text_directive(part)
        if directive is None:
            raise TextError(f"{where}: {part.strip()!r} is not db or dw")
        values = directive.operands(at)
        if any(not value.written for value in values):
            raise TextError(f"{where}: an empty value in {part.strip()!r}")
        found.append((directive, values))
    return found


def _string(written: str, table: Mapping[str, int], where: str) -> bytes:
    """A quoted string's bytes through ``table``."""
    inner = written[1:-1]
    out = bytearray()
    at = 0
    while at < len(inner):
        character = inner[at]
        if character == "\\":
            if inner[at + 1 : at + 2] != "!":
                raise TextError(f"{where}: {written} has a \\ that is not \\!")
            character = "!"
            at += 1
        if character not in table:
            raise TextError(f"{where}: the font has no {character!r} in {written}")
        out.append(table[character])
        at += 1
    return bytes(out)


def _number(written: str, width: int, where: str) -> int:
    value = asm_lex.number(written)
    if value is None:
        raise TextError(f"{where}: {written!r} is not a number")
    if value >= 1 << 8 * width:
        raise TextError(f"{where}: {written} does not fit {width} byte(s)")
    return value


def _line_bytes(code: str, table: Mapping[str, int], where: str) -> bytes:
    out = bytearray()
    for directive, values in _statements(code, 0, where):
        width = directive.width
        for value in values:
            if value.written.startswith('"'):
                if width != 1 or not value.written.endswith('"'):
                    raise TextError(f"{where}: a string outside db: {value.written}")
                out += _string(value.written, table, where)
            else:
                out += _number(value.written, width, where).to_bytes(width, "little")
    return bytes(out)


def _label_line(text: str, label: str, where: str = str(TEXT_FILE)) -> int:
    """The offset of ``label``'s line, which must be the only one."""
    found = asm_lex.label_lines(text, label)
    if len(found) != 1:
        raise TextError(f"{where} has label {label} {len(found)} times")
    return found[0]


def _lines(text: str, at: int) -> Iterator[tuple[int, str, int]]:
    """Each line of ``text`` from offset ``at``: offset, line without its
    newline, and its number."""
    number = text.count("\n", 0, at) + 1
    while at < len(text):
        end = text.find("\n", at)
        end = len(text) if end < 0 else end
        yield at, text[at:end], number
        at, number = end + 1, number + 1


@dataclass(frozen=True)
class Body:
    """The data rows under a run of label lines."""

    #: The labels of the run, in order.
    labels: tuple[str, ...]
    #: Where its first data row starts in the text, and where the line after
    #: its last one starts: what :func:`body_rewritten` replaces.
    start: int
    end: int
    data: bytes


def body(
    text: str,
    label: str,
    table: Mapping[str, int],
    where: str = str(TEXT_FILE),
    empty: bool = False,
) -> Body:
    """The body ``label`` heads in ``text``, the file ``where``'s text, its
    strings read through ``table`` (:func:`font`). A label with no rows under
    it is a body of no bytes when ``empty`` says one may be, starting at the
    line after its labels; else :class:`TextError`."""
    at = _label_line(text, label, where)
    # The run of label lines ``label`` is in: back to its first.
    while at > 0:
        previous = text.rfind("\n", 0, at - 1) + 1
        if asm_lex.label(asm_lex.code(text[previous : at - 1])) is None:
            break
        at = previous
    labels: list[str] = []
    data = bytearray()
    start = end = after = None
    for offset, line, number in _lines(text, at):
        code = asm_lex.code(line)
        if (found := asm_lex.label(code)) is not None:
            # A pad's label, with no rows, ends at the next label.
            if start is not None or (empty and after is not None):
                break
            labels.append(found)
            continue
        if after is None:
            after = offset
        if not code.strip():
            continue
        if _text_directive(code) is None:
            # The statement after the last body, ``cleartable``.
            break
        if start is None:
            start = offset
        end = offset + len(line) + 1
        data += _line_bytes(code, table, f"{where} line {number}")
    if start is None or end is None:
        if empty and after is not None:
            return Body(tuple(labels), after, after, b"")
        raise TextError(f"{where}: {label} heads no data")
    return Body(tuple(labels), start, min(end, len(text)), bytes(data))


def body_rewritten(text: str, found: Body, rows: Sequence[str]) -> str:
    """``text`` with ``found``'s data rows made ``rows``; every other
    character stays."""
    ending = "\n" if text[found.end - 1 : found.end] == "\n" else ""
    return text[: found.start] + "\n".join(rows) + ending + text[found.end :]


@dataclass(frozen=True)
class Pointer:
    """One entry of a pointer table: the label it names, ``None`` for
    ``$0000``, and where it is written."""

    target: str | None
    start: int
    end: int


def pointers(text: str, label: str, where: str = str(TEXT_FILE)) -> tuple[Pointer, ...]:
    """The entries of the ``dw`` table ``label`` heads in ``text``, the file
    ``where``'s text, up to the next label or the first statement after its
    rows that is no data."""
    found = []
    began = False
    for offset, line, number in _lines(text, _label_line(text, label, where)):
        code = asm_lex.code(line)
        if asm_lex.label(code) is not None:
            if began:
                break
            continue
        if not code.strip():
            continue
        if began and _text_directive(code) is None:
            break
        began = True
        at = f"{where} line {number}"
        for directive, values in _statements(code, offset, at):
            if directive.mnemonic != "dw":
                raise TextError(f"{at}: {label} holds a {directive.mnemonic} row")
            for value in values:
                if asm_lex.NAME.fullmatch(value.written):
                    target = value.written
                elif _number(value.written, 2, at) == 0:
                    target = None
                else:
                    raise TextError(f"{at}: {value.written} is no label")
                found.append(Pointer(target, value.start, value.end))
    return tuple(found)


def pointer_rewritten(text: str, label: str, index: int, target: str | None) -> str:
    """``text`` with entry ``index`` of the table ``label`` heads naming
    ``target``, ``$0000`` for ``None``; every other character stays."""
    entry = pointers(text, label)[index]
    return text[: entry.start] + (target or "$0000") + text[entry.end :]


def block_size(text: str) -> int:
    """The bytes the text block emits: from :data:`MESSAGE_POINTERS` to the
    end of :data:`NAME_SENTINEL`'s body, a pointer to a label two."""
    size = 0
    passed = False
    for _offset, line, number in _lines(text, _label_line(text, MESSAGE_POINTERS)):
        code = asm_lex.code(line)
        if (label := asm_lex.label(code)) is not None:
            passed = passed or label == NAME_SENTINEL
            continue
        if not code.strip():
            continue
        if _text_directive(code) is None:
            if not passed:
                raise TextError(
                    f"{TEXT_FILE} line {number}: {code.strip()!r} is inside the text"
                )
            return size
        for directive, values in _statements(code, 0, f"{TEXT_FILE} line {number}"):
            for value in values:
                if value.written.startswith('"'):
                    size += len(value.written) - 2 - value.written.count("\\")
                else:
                    size += directive.width
    raise TextError(f"{TEXT_FILE} ends inside the text")


# -- writing rows -----------------------------------------------------------------


def quoted(data: bytes, names: Mapping[int, str]) -> list[str]:
    """``db`` values for glyph bytes: runs the font spells in quotes, any
    other byte ``$XX``."""
    values: list[str] = []
    run: list[str] = []

    def close() -> None:
        if run:
            written = "".join(run)
            escaped = "".join(
                "\\!"
                if character == "!" and _DEFINE_START.match(written, at + 1)
                else character
                for at, character in enumerate(written)
            )
            values.append(f'"{escaped}"')
            run.clear()

    for byte in data:
        if byte in names:
            run.append(names[byte])
        else:
            close()
            values.append(f"${byte:02X}")
    close()
    return values


def close_run(rows: list[str], run: bytearray, names: Mapping[int, str]) -> None:
    """Add the glyphs of ``run``, if any, to ``rows`` as a ``db`` row
    (:func:`quoted`), and empty it."""
    if run:
        rows.append("\tdb " + ",".join(quoted(bytes(run), names)))
        run.clear()


def bodies(
    text: str, first: str, last: str | None, table: Mapping[str, int], where: str
) -> list[Body]:
    """Every body from the one ``first`` heads through the one ``last``
    heads, in the file's order; ``last``'s may be of no bytes (an end
    label). With ``last`` ``None`` the bodies run to the end of the text: a
    table file's."""
    found = [body(text, first, table, where)]
    while last is None or last not in found[-1].labels:
        match = _LABEL_START.search(text, found[-1].end)
        if match is None:
            if last is None:
                return found
            raise TextError(f"{where}: no {last} after {first}")
        found.append(body(text, match[1], table, where, empty=True))
    return found


def _db(values: Sequence[str]) -> str:
    return "db " + (",".join(values) if values else '""')


def _dw(words: Sequence[int]) -> str:
    return "dw " + ",".join(f"${word:04X}" for word in words)


# -- messages -------------------------------------------------------------------


@dataclass(frozen=True)
class Glyph:
    code: int


@dataclass(frozen=True)
class Control:
    """A control word ``$XXFF``, by its command ``$XX``."""

    command: int

    @property
    def word(self) -> int:
        return self.command << 8 | CONTROL


@dataclass(frozen=True)
class Picture:
    """Control ``$60`` and the bytes that place its picture."""

    parameters: bytes


type Item = Glyph | Control | Picture

#: The commands that start a line of the window: rows 1-4, the next row,
#: and the four ``DATA_09B0E1`` sends to one handler, ``CODE_09B70C``, which
#: clears the incoming line and moves to it.
LINE_COMMANDS = frozenset({0x05, 0x06, 0x07, 0x08, 0x09, 0x0B, 0x0C, 0x0D, 0x0E})
#: The commands a canonical row starts at when anything comes before them:
#: a line, a clear, a wait, a scroll, a prompt.
_ROW_COMMANDS = LINE_COMMANDS | {0x00, 0x01, 0x02, 0x03, 0x04, 0x0A, 0x0F}
_ROW_COMMANDS |= {0x10, 0x11, 0x12, 0x13, 0x14, 0x50, 0x51, 0x52}


def message(data: bytes) -> tuple[Item, ...]:
    """The message ``data`` holds: its items, the ``$FFFF`` that ends it
    left out. Bytes past that end, or none, raise."""
    items: list[Item] = []
    at = 0
    while at < len(data):
        if data[at] != CONTROL:
            items.append(Glyph(data[at]))
            at += 1
            continue
        if at + 1 >= len(data):
            raise TextError(f"a message ends inside a control word at byte {at}")
        command = data[at + 1]
        at += 2
        if command == END:
            if at != len(data):
                raise TextError(f"{len(data) - at} byte(s) follow a message's end")
            return tuple(items)
        if command == PICTURE:
            parameters = data[at : at + PICTURE_PARAMETERS]
            if len(parameters) != PICTURE_PARAMETERS:
                raise TextError("a message ends inside a picture's parameters")
            items.append(Picture(parameters))
            at += PICTURE_PARAMETERS
        else:
            items.append(Control(command))
    raise TextError("a message has no $FFFF end")


def message_bytes(items: Sequence[Item]) -> bytes:
    """``items``' bytes, then ``$FFFF``."""
    out = bytearray()
    for item in items:
        match item:
            case Glyph(code):
                if code == CONTROL:
                    raise TextError("glyph $FF cannot be written: it starts a control")
                out.append(code)
            case Control(command):
                if command in (END, PICTURE):
                    raise TextError(f"control ${command:02X} is not a plain control")
                out += bytes((CONTROL, command))
            case Picture(parameters):
                if len(parameters) != PICTURE_PARAMETERS:
                    raise TextError(
                        f"a picture takes {PICTURE_PARAMETERS} bytes, not "
                        f"{len(parameters)}"
                    )
                out += bytes((CONTROL, PICTURE)) + parameters
    return bytes(out + bytes((CONTROL, END)))


def message_rows(items: Sequence[Item], names: Mapping[int, str]) -> list[str]:
    """The canonical source rows of ``items`` and their ``$FFFF``, a glyph
    spelled through ``names`` (:func:`characters`): a row starts at each
    line, wait, scroll, clear and prompt, a run of one control word stays
    on one row, a picture has its row, and ``$FFFF`` ends the last ``dw``."""
    rows: list[list[tuple[str, list]]] = []
    closed = True

    def start() -> list[tuple[str, list]]:
        nonlocal closed
        rows.append([])
        closed = False
        return rows[-1]

    for item in items:
        row = rows[-1] if rows and not closed else None
        match item:
            case Glyph(code):
                row = row if row is not None else start()
                if not row or row[-1][0] != "db":
                    row.append(("db", []))
                row[-1][1].append(code)
            case Control(command):
                last = row[-1] if row else None
                repeat = (
                    last is not None
                    and last[0] == "dw"
                    and last[1][-1] == item.word
                    and command not in LINE_COMMANDS
                )
                if row is None or (row and command in _ROW_COMMANDS and not repeat):
                    row = start()
                if not row or row[-1][0] != "dw":
                    row.append(("dw", []))
                row[-1][1].append(item.word)
            case Picture(parameters):
                start().extend(
                    [("dw", [PICTURE << 8 | CONTROL]), ("db", list(parameters))]
                )
                closed = True
    end = END << 8 | CONTROL
    if rows and not closed and rows[-1][-1][0] == "dw":
        rows[-1][-1][1].append(end)
    else:
        rows.append([("dw", [end])])
    out = []
    for row in rows:
        first = row[0]
        if (
            first[0] == "dw"
            and first[1][0] >> 8 in LINE_COMMANDS
            and all(kind == "dw" for kind, _ in row)
            and first[1][-1] != end
        ):
            row = [*row, ("db", [])]
        out.append(
            "\t"
            + " : ".join(
                _dw(values) if kind == "dw" else _db(quoted(bytes(values), names))
                for kind, values in row
            )
        )
    return out


# -- level names ------------------------------------------------------------------


@dataclass(frozen=True)
class NameLine:
    """One line of a level name: its row, ``None`` for the first line, which
    has none; its column; its glyphs."""

    row: int | None
    column: int
    glyphs: bytes


def level_name(data: bytes) -> tuple[NameLine, ...]:
    """The lines ``data`` holds, its ``$FD`` end left out."""
    if not data or data[0] != FIRST_LINE:
        raise TextError("a level name does not start with $FF")
    lines: list[NameLine] = []
    at = 0
    while at < len(data):
        code = data[at]
        if code == NAME_END:
            if at + 1 != len(data):
                raise TextError(f"{len(data) - at - 1} byte(s) follow a name's end")
            return tuple(lines)
        if code == FIRST_LINE and not lines:
            row, at = None, at + 1
        elif code == NEXT_LINE and lines:
            row, at = data[at + 1], at + 2
        else:
            raise TextError(f"a level name has ${code:02X} at byte {at}")
        column = data[at]
        at += 1
        glyphs = bytearray()
        while at < len(data) and data[at] not in (NAME_END, NEXT_LINE, FIRST_LINE):
            glyphs.append(data[at])
            at += 1
        lines.append(NameLine(row, column, bytes(glyphs)))
    raise TextError("a level name has no $FD end")


def level_name_bytes(lines: Sequence[NameLine]) -> bytes:
    """``lines``' bytes, then ``$FD``."""
    out = bytearray()
    for index, line in enumerate(lines):
        if (line.row is None) != (index == 0):
            raise TextError("only a level name's first line has no row")
        if set(line.glyphs) & {NAME_END, NEXT_LINE, FIRST_LINE}:
            raise TextError("$FD-$FF are a level name's codes, not glyphs")
        out += (
            bytes((FIRST_LINE, line.column))
            if line.row is None
            else bytes((NEXT_LINE, line.row, line.column))
        )
        out += line.glyphs
    return bytes(out + bytes((NAME_END,)))


def level_name_rows(lines: Sequence[NameLine], names: Mapping[int, str]) -> list[str]:
    """The canonical source rows of ``lines`` and their ``$FD``: a ``db``
    each line, codes in ``$`` hex, glyphs through ``names``."""
    rows = []
    for line in lines:
        codes = (
            [FIRST_LINE, line.column]
            if line.row is None
            else [NEXT_LINE, line.row, line.column]
        )
        rows.append(
            "\t" + _db([f"${code:02X}" for code in codes] + quoted(line.glyphs, names))
        )
    rows.append(f"\tdb ${NAME_END:02X}")
    return rows
