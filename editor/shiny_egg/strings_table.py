"""Project > Strings' character table: what the markup of every kind of text
is spelled with, the stock one or a table file the project keeps.

- **The table in use** (:func:`read_codec`, :func:`read_font`): the
  project's :data:`TABLE`, an editor file no build reads, when it has one;
  else the stock table, ``Main.txt`` and the glyph tokens
  (:func:`shiny_egg.strings_font.stock_codec`). The source rows are read
  and written through ``Main.txt`` whatever the table, so the bytes stay
  right and no build needs it.
- **Reading a table file** (:func:`read_table`): native lines ``HEX=text``,
  the lines of other tools' dialects skipped and counted, anything else
  refused with its line number.
- **Writing one** (:func:`exported`): the project's table as it was
  loaded, or the stock one as a native file (:func:`table_text`), which
  reads back to the same table.
- **Changing it** (:func:`use_table`): one step of the workspace's history.

``docs/editor/strings.md`` is the design. Qt-free.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.project import STRINGS_TABLE
from shiny_egg.project_history import record_files
from shiny_egg.stages import FONT_TABLE
from shiny_egg.strings_font import (
    HEX_CONTROL,
    HEX_GLYPH,
    Codec,
    Font,
    TableEntry,
    font_of,
    stock_codec,
)
from shiny_egg.strings_kinds import KINDS
from shiny_egg.workspace import Reads, Workspace
from yi_tools import asm_text

#: The project's table, in the project folder.
TABLE = STRINGS_TABLE
#: The first line of a table this writes.
HEADER = "@mapchar table 1"
#: The lines of a native file that say nothing about the mapping.
_IGNORED = re.compile(r"@mapchar table 1|@table [\w.-]+")
_ENTRY = re.compile(r"([0-9A-Fa-f]+)=(.*)", re.S)
#: What a token's name may be: one word, no brackets, no repeat's ``*``.
_NAME = re.compile(r"[^\s\[\]*\\]+")
#: The first characters of other dialects' control entries, and the
#: brackets of their bookmark lines.
_CONTROLS = "/*$!@"
_BOOKMARKS = {"(": ")", "[": "]", "{": "}"}
#: The escapes text may hold, and what each is.
_ESCAPES = {"[": "[", "]": "]", "\\": "\\"}


class TableError(ValueError):
    """A table file that cannot be the character table."""


@dataclass(frozen=True)
class Loaded:
    """A table file as read: its table, and the lines of other dialects
    skipped."""

    codec: Codec
    skipped: int


def reserved_names() -> frozenset[str]:
    """The names a glyph token may not have: every kind's own tokens',
    in lower case."""
    return frozenset(token.name.lower() for kind in KINDS for token in kind.controls)


def _unescaped(text: str, where: str) -> str:
    out = []
    at = 0
    while at < len(text):
        if text[at] != "\\":
            out.append(text[at])
            at += 1
            continue
        escaped = text[at + 1 : at + 2]
        if escaped == "n":
            raise TableError(f"{where}: \\n is a line break, which the markup has not")
        if escaped not in _ESCAPES:
            raise TableError(
                f"{where}: \\{escaped} is no escape; the escapes are \\[, \\] and \\\\"
            )
        out.append(_ESCAPES[escaped])
        at += 2
    return "".join(out)


def _entry(key: str, text: str, comment: str, where: str) -> TableEntry:
    """The entry ``key=text``, ``comment`` the comment line above it."""
    if len(key) % 2:
        raise TableError(
            f"{where}: key {key} is not whole bytes: an odd count of digits"
        )
    data = bytes.fromhex(key)
    if asm_text.CONTROL in data:
        raise TableError(f"{where}: key {key} holds $FF, which starts a control word")
    if token := re.fullmatch(r"\[([^\[\]\\]*)\]", text):
        name = token[1]
        if not _NAME.fullmatch(name):
            raise TableError(
                f"{where}: [{name}] is no token name: one word, without * or \\"
            )
        if HEX_GLYPH.fullmatch(name) or HEX_CONTROL.fullmatch(name):
            raise TableError(f"{where}: [{name}] is how the markup writes a byte")
        if name.lower() in reserved_names():
            raise TableError(f"{where}: [{name}] is a control token of the markup")
        return TableEntry(data, text, comment)
    if re.search(r"(?<!\\)(?:\\\\)*[\[\]]", text):
        raise TableError(
            f"{where}: {text!r} holds [ or ] other than as one whole [name] token"
        )
    plain = _unescaped(text, where)
    if "[" in plain or "]" in plain:
        raise TableError(f"{where}: the markup cannot write [ or ] as a character")
    return TableEntry(data, plain)


def read_table(data: bytes, name: str) -> Loaded:
    """The table file ``name``'s bytes ``data`` as a table: UTF-8, its text
    composed (NFC). Blank lines, ``#`` comments and the native header are
    passed over; other dialects' control and bookmark lines are skipped and
    counted; an entry with no text is ignored. Anything else that is not
    ``HEX=text``, a key or a token name twice, and a token name the markup
    keeps raise, naming the line."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise TableError(
            f"{name} is not UTF-8 text: byte {error.start} is not; save it as UTF-8"
        ) from None
    text = unicodedata.normalize("NFC", text)
    entries: list[TableEntry] = []
    keys: dict[bytes, int] = {}
    names: dict[str, int] = {}
    skipped = 0
    comment = ""
    for number, line in enumerate(text.split("\n"), 1):
        line = line.removesuffix("\r")
        where = f"{name} line {number}"
        above, comment = comment, ""
        if not line.strip():
            continue
        if line.startswith("#"):
            comment = line[1:].removeprefix(" ")
            continue
        if _IGNORED.fullmatch(line):
            continue
        if line[0] in _CONTROLS or _BOOKMARKS.get(line[0]) == line[-1]:
            skipped += 1
            continue
        found = _ENTRY.fullmatch(line)
        if found is None:
            raise TableError(f"{where}: {line!r} is not HEX=text")
        if not found[2]:
            continue
        entry = _entry(found[1], found[2], above, where)
        if (first := keys.setdefault(entry.key, number)) != number:
            raise TableError(f"{where}: key {found[1]} is line {first}'s too")
        if entry.token is not None:
            lowered = entry.token.lower()
            if (first := names.setdefault(lowered, number)) != number:
                raise TableError(f"{where}: [{entry.token}] is line {first}'s too")
        entries.append(entry)
    if not entries:
        raise TableError(f"{name} maps no bytes")
    return Loaded(Codec(tuple(entries)), skipped)


def _escaped(text: str) -> str:
    return text.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


def table_text(codec: Codec) -> str:
    """``codec`` as a native table file: the header, then a ``HEX=text``
    line an entry, a token's description as the comment line above it."""
    lines = [HEADER]
    for entry in codec.entries:
        if entry.token is None:
            lines.append(f"{entry.key.hex().upper()}={_escaped(entry.text)}")
            continue
        if entry.description:
            lines.append(f"# {entry.description}")
        lines.append(f"{entry.key.hex().upper()}={entry.text}")
    return "\n".join(lines) + "\n"


def read_codec(read: Callable[[Path], bytes]) -> Codec:
    """The character table in use, each file as ``read`` gives it: the
    project's :data:`TABLE`, else the stock one."""
    data = read(TABLE)
    if not data:
        return stock_codec(read(FONT_TABLE).decode("utf-8"))
    return read_table(data, TABLE.as_posix()).codec


def read_font(read: Callable[[Path], bytes]) -> Font:
    """The font, each file as ``read`` gives it, spelled with the table in
    use."""
    return font_of(read, read_codec(read))


def exported(reads: Reads) -> bytes:
    """The table in use as a file: the project's bytes as they were loaded,
    else the stock table written by :func:`table_text`."""
    if data := reads.read_file(TABLE):
        return data
    return table_text(read_codec(reads.read_file)).encode("utf-8")


def custom(reads: Reads) -> bool:
    """Whether the project has a table of its own."""
    return bool(reads.read_file(TABLE))


def use_table(workspace: Workspace, data: bytes, label: str) -> bool:
    """Make the project's table ``data``, a table file's bytes as read,
    empty for the stock one, as one undo step called ``label``; none, and
    ``False``, when it already holds those bytes."""
    before = workspace.read_file(TABLE)
    if data == before:
        return False
    workspace.put(TABLE, data)
    record_files(workspace, {TABLE: before}, label)
    return True
