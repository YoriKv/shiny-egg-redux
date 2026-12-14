"""The MML compiler: an AddmusicK package (``#amk``) or an AddMusicY song
compiled into this driver's sequence form, a :class:`~yi_tools.sequence.Compiled`
with a port report of what was approximated, dropped or mapped.

Ported from shiny-egg's ``mml-compile.ts`` (GPL-3.0, by the same author). The
text passes are :mod:`.text`; the layer both dialects share :mod:`.core`;
the dialects :mod:`.amk` and :mod:`.amy`; what the driver and layout allow
:mod:`.target`, and what AddmusicK constructs without a command here become
:mod:`.gaps`. ``docs/yi/audio-compiler.md`` has the design.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

import re
from pathlib import Path

from yi_tools.mml import report
from yi_tools.mml.amk import AmkCompiler
from yi_tools.mml.amy import AmyCompiler
from yi_tools.mml.core import Reader
from yi_tools.mml.scanner import MmlError
from yi_tools.mml.target import CUSTOM, STOCK, Target
from yi_tools.mml.text import amk_preprocess, amy_macros, replace_names, strip_comments
from yi_tools.sequence import Compiled, strip_echo

__all__ = [
    "CUSTOM",
    "STOCK",
    "Compiled",
    "MmlError",
    "TARGETS",
    "Target",
    "compile_as",
    "compile_file",
    "compile_mml",
    "detect_dialect",
    "strip_echo",
]

COMPILERS = {"amk": AmkCompiler, "amy": AmyCompiler}
#: The targets a person picks by name.
TARGETS = {"stock": STOCK, "custom": CUSTOM}

_AMK_VERSION = re.compile(r"^\s*#amk\s*=?\s*\d+", re.IGNORECASE | re.MULTILINE)
_OLD_ADDMUSIC = re.compile(r"^\s*#(am4|amm)\b", re.IGNORECASE | re.MULTILINE)
_AMY_MARKS = (
    (re.compile(r"#patterns\s*\{", re.IGNORECASE), "#patterns block"),
    (re.compile(r"#tracks\s*\{", re.IGNORECASE), "#tracks block"),
    (re.compile(r"#local_samples\s*\{", re.IGNORECASE), "#local_samples block"),
    (re.compile(r"#(default|fg_set)\b", re.IGNORECASE), "#default or #fg_set rows"),
    (re.compile(r"~[mnpuxz]\b"), "a ~ command"),
    (re.compile(r"\bs\d+\s*,\s*[tvwyxp]"), "an s fade"),
    (re.compile(r"!print\b"), "!print"),
    (re.compile(r"%[a-z_]+\s*\("), "a % macro"),
    (re.compile(r"\?[a-z_]\w*\s*=\s*:", re.IGNORECASE), "a ?variable"),
)
_AMK_MARKS = (
    (re.compile(r"#spc\s*\{", re.IGNORECASE), "#spc block"),
    (re.compile(r"#samples\s*\{", re.IGNORECASE), "#samples block"),
    (re.compile(r"\(![0-9a-z]+\)", re.IGNORECASE), "a remote code"),
    (re.compile(r"\[\["), "a superloop"),
    (re.compile(r"#option\b", re.IGNORECASE), "#option"),
)


def detect_dialect(text: str) -> tuple[str | None, tuple[str, ...]]:
    """``amk``, ``amy`` or ``None`` for ``text``, and why. ``#amk`` (and the
    older ``#am4``/``#amm``) decide it; AddMusicY has no such line, so its
    blocks and commands are looked for, then AddmusicK's."""
    text = text.removeprefix("\ufeff")
    if _AMK_VERSION.search(text):
        return "amk", ("#amk",)
    if _OLD_ADDMUSIC.search(text):
        return "amk", ("#am4 or #amm, an older Addmusic",)
    for dialect, marks in (("amy", _AMY_MARKS), ("amk", _AMK_MARKS)):
        found = tuple(why for pattern, why in marks if pattern.search(text))
        if found:
            return dialect, found
    return None, ("no #amk line and nothing only one dialect writes",)


def compile_as(
    dialect: str, text: str, read: Reader, file: str = "<mml>", target: Target = STOCK
) -> Compiled:
    """``text`` compiled as ``dialect``. ``read`` returns a package file's
    bytes by its package-relative path, ``None`` when it has none; ``file``
    names ``text`` in errors."""
    source = strip_comments(text.removeprefix("﻿").replace("\r\n", "\n"))
    notes: list[str] = []
    if dialect == "amk":
        source, notes = amk_preprocess(source, file)
        source = replace_names(source, "amk", file)
    else:
        source = amy_macros(replace_names(source, "amy", file), file)
    compiler = COMPILERS[dialect](file, read, target)
    for message in notes:
        compiler.note(report.OTHER, message)
    compiler.src = source
    compiler.run()
    return compiler.finish()


def compile_mml(
    text: str, read: Reader, file: str = "<mml>", target: Target = STOCK
) -> Compiled:
    """``text`` compiled in the dialect :func:`detect_dialect` finds."""
    dialect, reasons = detect_dialect(text)
    if dialect is None:
        raise MmlError(
            file,
            1,
            1,
            f"cannot tell the MML dialect ({'; '.join(reasons)}): add #amk 2 for "
            "AddmusicK, or use AddMusicY's blocks",
        )
    return compile_as(dialect, text, read, file, target)


def compile_file(
    path: Path, target: Target = STOCK, library: Path | None = None
) -> Compiled:
    """The song at ``path``, its samples read from the folder it is in; a
    sample the folder lacks is looked for by its file name in ``library``,
    a folder of shared samples such as SMW's."""
    package = path.parent

    def read(relative: str) -> bytes | None:
        for found in (
            package / relative,
            library / Path(relative).name if library else None,
        ):
            if found is not None and found.is_file():
                return found.read_bytes()
        return None

    text = path.read_text(encoding="utf-8", errors="replace")
    return compile_mml(text, read, path.name, target)
