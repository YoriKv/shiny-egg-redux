"""The title screen's table files, ``YI/Tables/TitleScreen/``: what
``title_island``, ``title_walk``, ``title_scene`` and ``title_tiles`` share
to read them and to rewrite them.

An edit is a function of the files as they read (:data:`Read`) that answers
the texts it changes (:data:`Texts`), staged as one step by
``project_history.edit_files``. A value out of range raises naming the field
(:func:`fits`); a define is rewritten on its own line (:func:`with_defines`);
a record or a point added or deleted as its line must be a line of its own
(:func:`own_line`).

``docs/editor/title-screen.md`` is the design. Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from pathlib import Path

from shiny_egg.preview import TABLES_DIR
from yi_tools import asm_data, asm_lex

type Read = Callable[[Path], bytes]
#: An edit: each file it changes, as its new text.
type Texts = dict[Path, str]

FOLDER = TABLES_DIR / "TitleScreen"


def signed_byte(byte: int) -> int:
    """``byte`` read as a signed byte."""
    return byte - 0x100 if byte & 0x80 else byte


def fits(name: str, value: int, low: int, high: int, rule: str = "") -> None:
    """Refuses ``value`` outside ``low`` to ``high``, naming the field
    ``name`` and the ``rule``, if one is given."""
    if not low <= value <= high:
        why = f", {rule}" if rule else ""
        raise ValueError(f"{name} is {low} to {high}{why}, not {value}")


def assignments(text: str) -> dict[str, int | None]:
    """The ``!Name = value`` lines of a table file, by name."""
    found = {}
    for line in text.splitlines():
        assignment = asm_lex.assignment(asm_lex.code(line))
        if assignment is not None:
            found[assignment[0]] = asm_lex.number(assignment[1])
    return found


def with_defines(
    read_file: Read, path: Path, values: Mapping[str, tuple[str, int]]
) -> Texts:
    """``path`` with each define's line given its value, a ``$`` number
    of its digits or a decimal one for none (``values``: name to digits,
    value)."""
    text = read_file(path).decode("utf-8")
    for name, (digits, value) in values.items():
        pattern = re.compile(rf"^(!{name}\s*=\s*)(\S+)", re.MULTILINE)
        if len(pattern.findall(text)) != 1:
            raise ValueError(f"{path.as_posix()} does not define !{name} once")
        written = f"${value:0{digits}X}" if digits else str(value)
        text = pattern.sub(lambda found, written=written: found[1] + written, text)
    return {path: text}


def opened(read_file: Read, path: Path, label: str) -> tuple[str, asm_data.Run]:
    """``path``'s text and its run from ``label`` to the file's end, its
    defines resolved."""
    text = read_file(path).decode("utf-8")
    return text, asm_data.run(text, label, None, path.as_posix(), assignments(text))


def own_line(
    text: str, run: asm_data.Run, at: int, count: int, what: str, name: str
) -> tuple[int, int]:
    """Where the line of the ``count`` bytes at byte ``at`` of ``run``
    starts and ends in ``text``: a line holding those bytes and nothing
    else, else ``what`` is refused, naming the file ``name``."""
    values = [value for value in run.values if at <= value.offset < at + count]
    start = text.rindex("\n", 0, values[0].start) + 1
    end = text.index("\n", values[0].start) + 1
    if [value for value in run.values if start <= value.start < end] != values:
        raise ValueError(f"{name}: {what} is not a line of its own")
    return start, end
