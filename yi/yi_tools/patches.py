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

**A level or game-mode patch** says ``@level`` or ``@gamemode`` in its header
with the targets it is for (:data:`KINDS`), and the game calls its ``init:``,
``main:`` and ``end:`` labels (:data:`ENTRIES`, :func:`declared`). It is read
in a namespace of its own (:func:`namespace`) inside patch freespace
(:func:`hook_list`); :mod:`yi_tools.patch_hooks` derives the calls.

**A sprite patch** says ``@sprite`` and one sprite's ID, a custom sprite's
or a stock sprite's: its ``init:``, ``main:``, ``headbop:`` and ``riding:``
labels are that ID's rows of the four pointer tables, which
:mod:`yi_tools.custom_sprites` derives. A special sprite's
(:data:`SPECIAL_SPRITE_IDS`, the stock ones and :data:`NEW_SPECIAL_SPRITE_IDS`)
has ``init:`` and ``main:`` only, each reached through the build's bridge in
bank ``$03``. It is read as a level patch is, with no hook
between the game and it.
"""

from __future__ import annotations

import re
import shutil
import textwrap
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from yi_tools.asm_lex import unquoted
from yi_tools.features import ADDITIONAL_LEVEL_IDS, ID_PATTERN
from yi_tools.level_data import ANY_LEVEL, FIRST_SPECIAL_SPRITE, built_levels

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

#: A patch freespace block's own macros: a level or game-mode patch is read
#: inside one already, so its own fails.
_BLOCK = re.compile(r"%(end)?patch(code|data|fx)(_in)?\s*\(", re.IGNORECASE)

_KEY = re.compile(
    r"^;\s*@(name|description|author|category|level|gamemode|sprite)\b[ \t]*(.*?)\s*$"
)
_IMPORT = re.compile(r"^;\s*import:[ \t]*(.*?)\s*$")

#: The width a written header wraps a long description or note at.
HEADER_WIDTH = 100


class PatchError(Exception):
    """A patch that cannot be built: a bad id, a repeated one, a directive
    the build refuses, or a header it cannot read."""


#: The kinds of patch the game calls, by their header key: what a target is,
#: and the targets there are. A level patch may name a level only a build
#: with Additional level IDs has, which the build refuses without it
#: (:func:`check_built`).
LEVEL = "level"
GAMEMODE = "gamemode"
SPRITE = "sprite"
KINDS: dict[str, tuple[str, Sequence[int]]] = {
    LEVEL: ("level-data ID", ANY_LEVEL),
    GAMEMODE: ("game mode", range(0x00, 0x45)),
    SPRITE: ("sprite ID", range(0x200)),
}
#: The special sprites' IDs, the last of a sprite patch's: each has an Init
#: and a Main only (``docs/yi/custom-sprites.md``). A sprite record's ID is
#: nine bits, so ``$1FF`` is the last.
SPECIAL_SPRITE_IDS = range(FIRST_SPECIAL_SPRITE, 0x200)
#: The special IDs past the stock tables, with no stock sprite: a sprite
#: patch's code is all they have.
NEW_SPECIAL_SPRITE_IDS = range(0x1F5, 0x200)
#: The hex digits a target of each kind is written with.
TARGET_DIGITS = {LEVEL: 2, GAMEMODE: 2, SPRITE: 3}
#: The kinds that name one target only.
ONE_TARGET = frozenset({SPRITE})
#: The kinds the game calls through a hook (:mod:`yi_tools.patch_hooks`); a
#: sprite patch's labels are its ID's rows instead.
HOOKED = (LEVEL, GAMEMODE)

#: Every entry point: a level's and a game mode's in the order the game
#: reaches them in a frame, ``init`` once as its target begins, ``main``
#: before the game's own code each frame, ``end`` after it; then a sprite's
#: other two, ``headbop`` when the player bops it and ``riding`` while it
#: rides on Yoshi.
ENTRIES = ("init", "main", "end", "headbop", "riding")
#: The entry points each kind has: a level has no ``end``.
KIND_ENTRIES: dict[str, tuple[str, ...]] = {
    LEVEL: ("init", "main"),
    GAMEMODE: ("init", "main", "end"),
    SPRITE: ("init", "main", "headbop", "riding"),
}
#: The entry points of a sprite patch for a special sprite.
SPECIAL_ENTRIES = ("init", "main")


def kind_entries(header: PatchHeader) -> tuple[str, ...]:
    """The entry points a patch with ``header`` may declare: its kind's, a
    special sprite's two for a sprite patch naming one."""
    if header.kind == SPRITE and header.targets[0] in SPECIAL_SPRITE_IDS:
        return SPECIAL_ENTRIES
    return KIND_ENTRIES[header.kind]


#: An entry point is declared by a label at the start of a line. A textual
#: reading: a label inside a false ``if`` is still declared here.
_ENTRY = re.compile(rf"^({'|'.join(ENTRIES)}):", re.MULTILINE)

#: The game modes' defines, under the source root: each line's comment says
#: what its mode does (:func:`game_mode_names`).
GAME_MODES_FILE = Path("YI", "Constants", "GameModes.asm")
_GAME_MODE = re.compile(
    r"^!Define_YI_GameMode([0-9A-F]{2})\w*\s*=\s*\$00\1\s*;\s*(.*)$", re.MULTILINE
)
_ASIDE = re.compile(r"\s*\([^()]*\)")
_CLAUSE = re.compile(r":\s|\.\s|\.$|\s--\s|;")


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
    #: :data:`LEVEL`, :data:`GAMEMODE` or :data:`SPRITE` for a patch the
    #: game calls, and the
    #: targets it names, in the header's order; ``""`` and none otherwise.
    kind: str = ""
    targets: tuple[int, ...] = ()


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

    @property
    def entries(self) -> tuple[str, ...]:
        """The entry points a level, game-mode or sprite patch declares."""
        return declared(self.source)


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
    lines there are the patch's own and are skipped. A second line of a
    kind's key continues the first. :class:`PatchError` for a header naming
    two kinds, a target that is malformed, out of its kind's range or named
    twice, or a second target of a kind that names one."""
    found: dict[str, list[str]] = {}
    imports: list[str] = []
    for line in _header_lines(source):
        if key := _KEY.match(line):
            found.setdefault(key[1], []).append(key[2])
        elif note := _IMPORT.match(line):
            imports.append(note[1])
    kinds = [kind for kind in KINDS if kind in found]
    if len(kinds) > 1:
        raise PatchError(
            f"the header says both @{kinds[0]} and @{kinds[1]}: a patch is "
            f"called for one kind of target"
        )
    kind = kinds[0] if kinds else ""
    return PatchHeader(
        name=" ".join(found.get("name", ())).strip(),
        description=" ".join(p for p in found.get("description", ()) if p),
        author=" ".join(found.get("author", ())).strip(),
        category=" ".join(found.get("category", ())).strip(),
        imports=tuple(imports),
        kind=kind,
        targets=_targets(kind, ",".join(found[kind])) if kind else (),
    )


def _spans(valid: Sequence[int], digits: int) -> str:
    """The ascending numbers ``valid`` as runs: ``$00-$DD, $EA-$FF``."""
    runs: list[list[int]] = []
    for number in valid:
        if runs and number == runs[-1][1] + 1:
            runs[-1][1] = number
        else:
            runs.append([number, number])
    return ", ".join(f"${first:0{digits}X}-${last:0{digits}X}" for first, last in runs)


def _targets(kind: str, text: str) -> tuple[int, ...]:
    """The targets ``@<kind>`` names in ``text``, refused by name."""
    what, valid = KINDS[kind]
    digits = TARGET_DIGITS[kind]
    spelling = re.compile(rf"^\$([0-9A-Fa-f]{{{digits}}})$")
    targets: list[int] = []
    for part in (one.strip() for one in text.split(",")):
        if not (spelled := spelling.match(part)):
            raise PatchError(
                f"@{kind} {text.strip()!r}: {part!r} is not a {what}, "
                f"{'two' if digits == 2 else 'three'} hex digits after '$'"
            )
        target = int(spelled[1], 16)
        if target not in valid:
            raise PatchError(
                f"@{kind} names ${target:0{digits}X}, which is no {what}: "
                f"{what}s are {_spans(valid, digits)}"
            )
        if target in targets:
            raise PatchError(f"@{kind} names ${target:0{digits}X} twice")
        targets.append(target)
    if kind in ONE_TARGET and len(targets) > 1:
        raise PatchError(f"@{kind} names {len(targets)} IDs: a sprite patch is one's")
    return tuple(targets)


def declared(source: str) -> tuple[str, ...]:
    """The entry points ``source`` declares, in :data:`ENTRIES` order."""
    found = set(_ENTRY.findall(source))
    return tuple(entry for entry in ENTRIES if entry in found)


def game_mode_names(source: str) -> dict[int, str]:
    """Each game mode's short description in :data:`GAME_MODES_FILE`'s
    ``source``: its define's comment up to the first clause's end, asides in
    parentheses left out. :class:`PatchError` for a mode the file does not
    describe so."""
    names: dict[int, str] = {}
    for found in _GAME_MODE.finditer(source):
        text = found[2]
        while (shorter := _ASIDE.sub("", text)) != text:
            text = shorter
        names[int(found[1], 16)] = _CLAUSE.split(text, maxsplit=1)[0].strip()
    _, modes = KINDS[GAMEMODE]
    if missing := [mode for mode in modes if not names.get(mode)]:
        raise PatchError(
            f"{GAME_MODES_FILE.as_posix()} describes no game mode "
            f"${missing[0]:02X} on its define's line"
        )
    return {mode: names[mode] for mode in modes}


def namespace(patch_id: str) -> str:
    """The namespace a level or game-mode patch is read in: a label ``x`` it
    defines is ``<namespace>_x`` to everything else."""
    return f"Patch_{patch_id.replace('-', '_')}"


def entry_label(patch_id: str, entry: str) -> str:
    """The label the game calls ``patch_id``'s entry point ``entry`` by."""
    return f"{namespace(patch_id)}_{entry}"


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
    if header.kind:
        digits = TARGET_DIGITS[header.kind]
        named = ", ".join(f"${target:0{digits}X}" for target in header.targets)
        written.append(f"; @{header.kind} {named}")
    for part in _wrapped(header.description, len("; @description ")):
        written.append(f"; @description {part}")
    for note in header.imports:
        written.append(f"; import: {note}")
    if written and kept and kept[0].strip(";").strip():
        written.append(";")
    return "\n".join([*written, *kept, *lines[count:]])


def _wrapped(text: str, indent: int) -> list[str]:
    return textwrap.wrap(text, HEADER_WIDTH - indent) if text else []


def read_source(path: Path) -> str:
    """The text of the patch at ``path``; :class:`PatchError` naming the file
    when it is not UTF-8: a patch file is put in a folder from anywhere."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise PatchError(f"{path.name} is not UTF-8 text: {error}") from None


def load_patch(path: Path) -> Patch:
    """The patch at ``path``, its header read; :class:`PatchError` naming
    the file for one that is not UTF-8 or a header :func:`read_header`
    refuses."""
    source = read_source(path)
    try:
        header = read_header(source)
    except PatchError as error:
        raise PatchError(f"patch {path.name}: {error}") from None
    return Patch(patch_id(path), path, source, header)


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


def check(patch: Patch) -> None:
    """Raise :class:`PatchError` for what the build refuses in ``patch`` on
    its own: a freespace directive, or a level or game-mode patch that opens
    a patch freespace block of its own, or declares no entry point or one
    its kind does not have."""
    refuse_asar_freespace(patch)
    if not (kind := patch.header.kind):
        return
    if blocks := [
        number
        for number, line in enumerate(patch.source.split("\n"), start=1)
        if _BLOCK.search(unquoted(line))
    ]:
        raise PatchError(
            f"patch {patch.path.name} opens or closes a patch freespace block on "
            f"line {', '.join(map(str, blocks))}: a @{kind} patch is placed in "
            f"one already, so its code needs none"
        )
    has = kind_entries(patch.header)
    if foreign := [entry for entry in patch.entries if entry not in has]:
        whose = (
            f"@{kind} patch for special sprite ${patch.header.targets[0]:03X}"
            if has is SPECIAL_ENTRIES
            else f"@{kind} patch"
        )
        raise PatchError(
            f"patch {patch.path.name} declares {foreign[0]}:, which a {whose} "
            f"does not have: its entry points are "
            f"{', '.join(f'{entry}:' for entry in has)}"
        )
    if not patch.entries:
        raise PatchError(
            f"patch {patch.path.name} says @{kind} but declares none of "
            f"{', '.join(f'{entry}:' for entry in has)} at the start of a "
            f"line, so the game would never call it"
        )


def check_built(patches: Iterable[Patch], features: Iterable[str]) -> None:
    """Refuses, by patch, a level patch naming a level a build with
    ``features`` on does not have
    (:func:`yi_tools.level_data.built_levels`)."""
    have = set(built_levels(features))
    for patch in patches:
        if patch.header.kind != LEVEL:
            continue
        if missing := [level for level in patch.header.targets if level not in have]:
            raise PatchError(
                f"patch {patch.id} is for levels "
                f"{', '.join(f'${level:02X}' for level in missing)}, which only a "
                f"build with {ADDITIONAL_LEVEL_IDS.name} has"
            )


def checked(paths: Sequence[Path]) -> tuple[Patch, ...]:
    """The patches at ``paths``, in order, refused by name for a bad or
    repeated id, a header :func:`read_header` refuses, what :func:`check`
    refuses, or two level or game-mode patches whose namespaces are one."""
    loaded = tuple(load_patch(path) for path in paths)
    seen: set[str] = set()
    spaces: dict[str, str] = {}
    for patch in loaded:
        if patch.id in seen:
            raise PatchError(f"patch {patch.id} is named twice")
        seen.add(patch.id)
        check(patch)
        if not patch.header.kind:
            continue
        space = namespace(patch.id)
        if space in spaces:
            raise PatchError(
                f"patches {spaces[space]} and {patch.id} are both read in "
                f"namespace {space}: rename one"
            )
        spaces[space] = patch.id
    return loaded


#: A sprite routine runs with the data bank its own bank, and reads the
#: slot tables at $6000-$7FFF of it, which banks $00-$3F alone map to the
#: SuperFX RAM (docs/yi/custom-sprites.md).
_LOW_BANK = (
    "assert !PatchBlockBank < $40, \"A sprite patch's code must be in banks "
    '$00-$3F, and the default patch freespace is in bank $", '
    'hex(!PatchBlockBank, 2), "."'
)


def hook_list(patches: Sequence[Patch]) -> str:
    """The list the hook includes: one ``incsrc`` per patch, in order. A
    level, game-mode or sprite patch is read in its own namespace, nested so
    its own ``namespace off`` cannot end ours, inside a block of the default
    patch freespace, which for a sprite patch must be in banks $00-$3F."""
    lines = [
        "; Written by yi_tools/patches.py: the patches of this build, in order.",
        "",
    ]
    for patch in patches:
        included = f'incsrc "{patch.id}{SUFFIX}"'
        if not patch.header.kind:
            lines.append(included)
            continue
        lines += [
            "namespace nested on",
            f"namespace {namespace(patch.id)}",
            "%patchcode()",
            *([_LOW_BANK] if patch.header.kind == SPRITE else []),
            included,
            "%endpatchcode()",
            "namespace off",
            "namespace nested off",
        ]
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
    (root / LIST_FILE).write_text(hook_list(patches), encoding="utf-8", newline="\n")
    return root
