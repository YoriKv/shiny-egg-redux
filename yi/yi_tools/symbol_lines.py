"""The addr-to-line mapping of a WLA symbol file, brought to the true lines.

asar writes, for each statement that emitted bytes, the statement's 1-based
line in its file -- but one less when the statement is textually inside a
macro definition, between ``macro`` and ``endmacro`` in that same file. A file
``incsrc``\\ ed from inside a macro is not inside one: only the line's own
file counts. Every bank of the game is a macro body; a patch, a memory map and
the generated level layout mostly are not.

:func:`correct_lines` rewrites a symbol file the build has just written so
that each entry is the true line, and every reader takes the number as
written. An entry ``w`` becomes ``w + 1`` when line ``w + 1`` of its file is a
macro-body line, and stays ``w`` otherwise. That is unambiguous: a line outside
a macro whose next line is in a body is the ``macro`` line itself, which emits
nothing.

On Windows asar also writes each source path lowercased. The same rewrite
spells every path as the tree on disk does (:func:`true_case`).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

#: A ``[source files]`` row of a symbol file: its index and its path.
SOURCE_FILE = re.compile(r"^([0-9A-Fa-f]+)\s+[0-9A-Fa-f]+\s+(.+?)\s*$")
_LINE = re.compile(
    r"^(\s*[0-9A-Fa-f]{2}:[0-9A-Fa-f]{4}\s+([0-9A-Fa-f]+):)([0-9A-Fa-f]+)(.*)$",
    re.DOTALL,
)


def macro_body(lines: Sequence[str]) -> set[int]:
    """The 1-based numbers of ``lines`` strictly between a line whose first
    word, comment left out, is ``macro`` and the next whose first word is
    ``endmacro``."""
    body: set[int] = set()
    inside = False
    for number, line in enumerate(lines, start=1):
        words = _code(line).split()
        head = words[0].lower() if words else ""
        if head == "endmacro":
            inside = False
        elif inside:
            body.add(number)
        elif head == "macro":
            inside = True
    return body


def correct_lines(path: Path, asar_dir: Path) -> None:
    """Rewrite the symbol file at ``path`` so every addr-to-line entry is its
    statement's true 1-based line. ``asar_dir`` is the directory asar ran in,
    which its source paths are spelled from; each is rewritten in the case
    the tree on disk has. Everything else in the file is kept byte for byte.
    A source file the file names that is not there raises: asar has just read
    it."""
    text = path.read_bytes().decode("latin-1")
    rows = text.splitlines(keepends=True)
    files: dict[int, str] = {}
    listings: dict[Path, dict[str, str]] = {}
    section = ""
    mapping: list[int] = []
    for index, row in enumerate(rows):
        stripped = row.strip()
        if stripped.startswith("["):
            section = stripped.lower()
        elif section == "[source files]" and (m := SOURCE_FILE.match(stripped)):
            spelled = true_case(asar_dir, m[2], listings)
            files[int(m[1], 16)] = spelled
            rows[index] = row.replace(m[2], spelled)
        elif section == "[addr-to-line mapping]" and _LINE.match(row):
            mapping.append(index)

    bodies: dict[int, set[int]] = {}
    for index in mapping:
        m = _LINE.match(rows[index])
        assert m is not None
        file = int(m[2], 16)
        if file not in bodies:
            source = (asar_dir / files[file]).read_bytes().decode("latin-1")
            bodies[file] = macro_body(source.split("\n"))
        written = int(m[3], 16)
        if written + 1 in bodies[file]:
            digits = f"{written + 1:0{len(m[3])}x}"
            rows[index] = m[1] + digits + m[4]
    path.write_bytes("".join(rows).encode("latin-1"))


def true_case(root: Path, written: str, listings: dict[Path, dict[str, str]]) -> str:
    """``written``, a path from ``root`` with either separator, each part
    spelled as the directory holding it spells it. ``listings`` keeps each
    directory read, by lowercased name. A part no directory holds raises:
    asar has just read the file."""
    parts = re.split(r"([/\\])", written)
    folder = root
    for index in range(0, len(parts), 2):
        part = parts[index]
        if part not in ("", ".", ".."):
            if folder not in listings:
                listings[folder] = {
                    entry.name.lower(): entry.name for entry in folder.iterdir()
                }
            if part.lower() not in listings[folder]:
                raise FileNotFoundError(root / written)
            parts[index] = part = listings[folder][part.lower()]
        folder = folder / part
    return "".join(parts)


def _code(line: str) -> str:
    """``line`` without its ``;`` comment, quoted strings respected."""
    quote = ""
    for index, char in enumerate(line):
        if quote:
            if char == quote:
                quote = ""
        elif char == ";":
            return line[:index]
        elif char in "\"'":
            quote = char
    return line
