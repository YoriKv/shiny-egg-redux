"""Patches: a build's own asar sources, assembled into its cartridge.

A **patch** is one file, ``<id>.asm``. Its metadata is a leading comment
header (:class:`PatchHeader`), so it is shared as one file with nothing beside
it to drift; a patch's tunables are ``!defines`` at its top.

**Assembled at the end of the main pass.** :func:`write_patch_dir` copies each
patch into the build's output directory with a list that ``incsrc``\\ s them in
order; the build puts that directory on the include path and hands asar
:data:`HOOK_DEFINE`, which switches on the framework's
``%YI_InsertIntegratedPatches()`` hook (``YI/Custom/Asar_Patches_YI.asm``).
There every label of the game is defined, so a patch says
``org CODE_179932+$1F``. Nothing is applied to the built file.

**No asar freespace finder.** Patch freespace is declared in the
disassembly with ``%PATCH_FREESPACE``. The cartridge's free bytes are ``$FF``
fills asar cannot tell from data, so asar's finder and its RATS tags go
unused: ``freecode``, ``freedata``, ``freespace`` and ``autoclean`` are
refused by name before asar runs (:func:`refuse_asar_freespace`).
New code goes between ``%patchcode()`` and ``%endpatchcode()``, which place it
in patch freespace (``YI/SNES_Macros_YI.asm``).
"""

from __future__ import annotations

import re
import shutil
import textwrap
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from yi_tools.asm_lex import unquoted
from yi_tools.features import ID_PATTERN

#: A patch's extension; the file's stem is its id.
SUFFIX = ".asm"

#: The define that switches the hook on, as asar is handed it.
HOOK_DEFINE = ("Define_Global_ApplyAsarPatches", "1")

#: Under a build's output directory: the patches as assembled, and the list
#: the hook includes. The directory is the include root.
GENERATED_DIR = ".patches"
LIST_FILE = "PatchList_YI.asm"

#: The asar directives that claim space asar would find for itself.
_ASAR_FREESPACE = re.compile(
    r"\b(freecode|freedata|freespace|autoclean)\b", re.IGNORECASE
)

_KEY = re.compile(r"^;\s*@(name|description|author|category)\b[ \t]*(.*?)\s*$")
_IMPORT = re.compile(r"^;\s*import:[ \t]*(.*?)\s*$")

#: The width a written header wraps a long description or note at.
HEADER_WIDTH = 100


class PatchError(Exception):
    """A patch that cannot be built: a bad id, a repeated one, or a directive
    the build refuses."""


@dataclass(frozen=True)
class PatchHeader:
    """What a patch's leading comment says about it. Every key is optional."""

    name: str = ""
    #: Every ``@description`` line, joined by spaces: a second continues it.
    description: str = ""
    author: str = ""
    category: str = ""
    #: The ``; import:`` notes an importer wrote, one a line.
    imports: tuple[str, ...] = ()


@dataclass(frozen=True)
class Patch:
    id: str
    path: Path
    source: str
    header: PatchHeader

    @property
    def name(self) -> str:
        """What a person reads: the header's name, or the id."""
        return self.header.name or self.id


def patch_id(path: Path) -> str:
    """``path``'s id, refused by name when it cannot be one."""
    if path.suffix != SUFFIX or not ID_PATTERN.match(path.stem):
        raise PatchError(
            f"{path.name} is not a patch file name: <id>{SUFFIX}, the id in "
            f"lowercase letters, digits, '-' and '_'"
        )
    return path.stem


def slug(text: str) -> str:
    """An id made of ``text``, for a patch named after an imported file."""
    made = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:64].rstrip("-")
    if not made:
        raise PatchError(f"{text!r} has nothing to make a patch id of")
    return made


def _header_lines(source: str) -> list[str]:
    """The leading run of comment lines: the header."""
    lines = []
    for line in source.split("\n"):
        if not line.lstrip().startswith(";"):
            break
        lines.append(line.strip())
    return lines


def read_header(source: str) -> PatchHeader:
    """The metadata in ``source``'s leading comment lines; other comment
    lines there are the patch's own and are skipped."""
    found: dict[str, list[str]] = {}
    imports: list[str] = []
    for line in _header_lines(source):
        if key := _KEY.match(line):
            found.setdefault(key[1], []).append(key[2])
        elif note := _IMPORT.match(line):
            imports.append(note[1])
    return PatchHeader(
        name=" ".join(found.get("name", ())).strip(),
        description=" ".join(p for p in found.get("description", ()) if p),
        author=" ".join(found.get("author", ())).strip(),
        category=" ".join(found.get("category", ())).strip(),
        imports=tuple(imports),
    )


def with_header(source: str, header: PatchHeader) -> str:
    """``source`` with its header's metadata lines replaced by ``header``'s,
    at the top; the header's other comment lines and the body are kept."""
    lines = source.split("\n")
    count = len(_header_lines(source))
    kept = [
        line
        for line in lines[:count]
        if not (_KEY.match(line.strip()) or _IMPORT.match(line.strip()))
    ]
    written: list[str] = []
    for key in ("name", "author", "category"):
        if value := getattr(header, key):
            written.append(f"; @{key} {value}")
    for part in _wrapped(header.description, len("; @description ")):
        written.append(f"; @description {part}")
    for note in header.imports:
        written.append(f"; import: {note}")
    if written and kept and kept[0].strip(";").strip():
        written.append(";")
    return "\n".join([*written, *kept, *lines[count:]])


def _wrapped(text: str, indent: int) -> list[str]:
    return textwrap.wrap(text, HEADER_WIDTH - indent) if text else []


def load_patch(path: Path) -> Patch:
    """The patch at ``path``, its header read."""
    source = path.read_text(encoding="utf-8")
    return Patch(patch_id(path), path, source, read_header(source))


def with_imports(source: str, notes: Iterable[str]) -> str:
    """``source`` with ``notes`` added to its header's ``; import:`` lines."""
    header = read_header(source)
    return with_header(source, replace(header, imports=(*header.imports, *notes)))


def freespace_lines(source: str) -> list[tuple[int, str]]:
    """``(line, directive)`` for each claim of asar freespace in ``source``."""
    return [
        (number, found[1].lower())
        for number, line in enumerate(source.split("\n"), start=1)
        for found in _ASAR_FREESPACE.finditer(unquoted(line))
    ]


def refuse_asar_freespace(patch: Patch) -> None:
    """Raise :class:`PatchError` when ``patch`` claims asar freespace."""
    if claims := freespace_lines(patch.source):
        where = ", ".join(f"{word} on line {line}" for line, word in claims)
        raise PatchError(
            f"patch {patch.id} uses {where}: the cartridge's free bytes are "
            f"fills asar cannot find; put new code between %patchcode() and "
            f"%endpatchcode()"
        )


def checked(paths: Sequence[Path]) -> tuple[Patch, ...]:
    """The patches at ``paths``, in order, refused by name for a bad or
    repeated id or a freespace directive."""
    loaded = tuple(load_patch(path) for path in paths)
    seen: set[str] = set()
    for patch in loaded:
        if patch.id in seen:
            raise PatchError(f"patch {patch.id} is named twice")
        seen.add(patch.id)
        refuse_asar_freespace(patch)
    return loaded


def hook_list(ids: Sequence[str]) -> str:
    """The list the hook includes: one ``incsrc`` per patch, in order."""
    lines = [
        "; Written by yi_tools/patches.py: the patches of this build, in order.",
        "",
    ]
    lines += [f'incsrc "{patch_id}{SUFFIX}"' for patch_id in ids]
    return "\n".join([*lines, ""])


def write_patch_dir(output_dir: Path, patches: Sequence[Patch]) -> Path | None:
    """Write ``patches`` and their list into ``output_dir``/
    :data:`GENERATED_DIR`, replacing what an earlier build left, and return
    that directory for the include path; ``None``, with nothing left there,
    for no patches."""
    root = output_dir / GENERATED_DIR
    shutil.rmtree(root, ignore_errors=True)
    if not patches:
        return None
    root.mkdir(parents=True)
    for patch in patches:
        (root / f"{patch.id}{SUFFIX}").write_text(
            patch.source, encoding="utf-8", newline="\n"
        )
    (root / LIST_FILE).write_text(
        hook_list([patch.id for patch in patches]), encoding="utf-8", newline="\n"
    )
    return root
