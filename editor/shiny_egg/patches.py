"""A project's patches: its own asar files, assembled into its cartridge.

A patch is one file, ``<project>/patches/<id>.asm``, beside the overlay and
not in it: the file is the patch, its leading comment header the metadata
(:mod:`yi_tools.patches`). Which apply, and in what order, is the project's
manifest (:attr:`~shiny_egg.project.Project.patch_state`): ``order`` the
display and apply order, ``enabled`` the subset on, so a toggle never
reorders. A file dropped into the folder by hand is a patch, listed after
the ordered ones alphabetically, and off; a manifest entry whose file has gone
is skipped (:func:`listed`).

**The catalog** is the checkout's ``YI/Custom/Patches/``, read through the
project's roots (:func:`catalog`). Adding one copies it into the project, on.

**An import is converted to asm on the way in** (:mod:`yi_tools.patch_import`),
against the stock cartridge (:mod:`shiny_egg.stock_build`), and arrives off,
its notes in its header and handed back. An ``.ips`` whose offsets do not
tell whether it counts a copier header (:func:`asks_header`) is converted
only with the person's answer.

**A level, game-mode or sprite patch** (:data:`yi_tools.patches.KINDS`) is
made from its kind's template (:data:`TEMPLATES`) with the targets it is
for, a sprite patch's for its custom sprite or the stock sprite it patches
(:func:`shiny_egg.sprite_template.body`), and retargeted by rewriting its
header (:func:`retarget`). What the build would
refuse of a patch on its own is read with it (:attr:`ProjectPatch.problem`).

**Conflicts are the last build's** (:func:`last_build`): the cartridge on
disk's main symbol file, read for bytes two patches wrote, or a patch and a
sprite's rows, current while the project applies exactly what that
build recorded applying and has the custom sprites it was built with
(:func:`as_built`).

Qt-free.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from shiny_egg import custom_sprites, sprite_catalog, sprite_template
from shiny_egg.levels import level_ids
from shiny_egg.nicknames import Nicknames, id_label
from shiny_egg.project import TARGET, Project
from shiny_egg.wording import ids
from yi_tools.build_outputs import symbol_files
from yi_tools.custom_sprites import (
    CHANGER_ENTRIES,
    NORMAL_IDS,
    STUB,
    file_name,
    slot,
    stand_in,
    with_stand_ins,
    written,
)
from yi_tools.custom_sprites import read as read_sprite
from yi_tools.patch_conflicts import PatchConflict, find_conflicts
from yi_tools.patch_formats import PatchFormatError, ips_header, read_ips
from yi_tools.patch_import import Imported, import_asm, import_bps, import_ips
from yi_tools.patches import (
    GAME_MODES_FILE,
    GAMEMODE,
    ID_PATTERN,
    LEVEL,
    NEW_SPECIAL_SPRITE_IDS,
    SPECIAL_SPRITE_IDS,
    SPRITE,
    SUFFIX,
    Patch,
    PatchError,
    PatchHeader,
    check,
    declared,
    game_mode_names,
    read_header,
    read_source,
    slug,
    with_header,
)
from yi_tools.paths import FROZEN, GAME_FOLDER, SRC_DIR
from yi_tools.symbols import SymbolTable, load_symbol_file

if TYPE_CHECKING:
    # The stock build merges as a project's build does, and the build reads
    # this module.
    from shiny_egg.stock_build import Stock

#: The catalog's folder under the game's source root.
CATALOG_FOLDER = Path("Custom", "Patches")

#: The category a catalog patch without ``@category`` is listed under.
UNCATEGORISED = "Other"

#: What each importable suffix is converted by.
IMPORTABLE = (".asm", ".ips", ".bps")


def _labels_hint(frozen: bool) -> str:
    """Where a patch's author finds what lives where: the checkout's command,
    and in the frozen editor the source it ships."""
    if frozen:
        return f"The game's source, where every label is defined, is in\n; {SRC_DIR}"
    return "`uv run yi symbol <label or address>` says what lives where."


#: What a new patch opens as: comments that say how a patch is written, and
#: nothing that assembles until the person writes some.
TEMPLATE = f"""\
;
; An asar patch, assembled at the end of the project's main pass, where every
; label of the game is in scope. Name what you change by its label:
;
;     org CODE_179932+$1F
;         db $EA,$EA
;
; New code goes in patch freespace, between %patchcode() and %endpatchcode(),
; reached by a hijack. A label a patch defines is global: prefix it.
;
;     org CODE_179932
;         JSL MyPatch_Main
;     %patchcode()
;     MyPatch_Main:
;         ...
;         RTL
;     %endpatchcode()
;
; SuperFX code goes between %patchfx() and %endpatchfx(), which assemble it
; as GSU code in a SuperFX bank; the GSU program's labels are in scope too.
;
; The catalog's Example patch, under Examples, works through all of this.
;
; {_labels_hint(FROZEN)}
; Patches apply top to bottom, and a later patch's writes win.
; asar's freecode, freedata, freespace and autoclean are refused: the
; cartridge's free bytes are fills asar cannot find.
"""

#: What a level or game-mode patch's template says of every entry point.
_CONTRACT = f"""\
; Each entry point is called by JSL with A, X and Y 8-bit, the data bank this
; code's own and D $0000, and returns by RTL. It may change A, X, Y and the
; flags; it keeps D and the stack. Delete one you do not need, but keep one.
;
; This file is placed in patch freespace, in a namespace of its own: its code
; needs no org or %patchcode(), and its labels are its own. A hijack
; elsewhere goes between pushpc : org <label> and pullpc.
;
; {_labels_hint(FROZEN)}
"""

#: What each kind of patch opens as, by its header key; ``""`` for a plain
#: patch. A typed patch's entry points each return immediately.
TEMPLATES: dict[str, str] = {
    "": TEMPLATE,
    LEVEL: f"""\
;
; Level code: the game calls this patch's entry points in each level its @level
; line names, every patch on one level in apply order.
;
; init: once at the end of each load of the level, before its first main:.
; main: each frame of the level, before the player and the sprites act; not
;       while the game is paused.
;
{_CONTRACT}
init:
\tRTL

main:
\tRTL
""",
    GAMEMODE: f"""\
;
; Game-mode code: the game calls this patch's entry points in each game mode
; its @gamemode line names, every patch on one mode in apply order.
;
; init: on the first frame of the mode, before its main:.
; main: each frame of the mode, before the game's own handler.
; end:  each frame of the mode, after the game's own handler.
; Mode $0F runs through the pause: its patches run while paused.
;
{_CONTRACT}
init:
\tRTL

main:
\tRTL

end:
\tRTL
""",
}

#: A sprite patch's template for a sprite with no base; a clone's hands
#: over to its base (:func:`shiny_egg.sprite_template.body`).
TEMPLATES[SPRITE] = sprite_template.CONTRACT + sprite_template.SELF_DRAWN

#: What a person calls each kind, by its header key.
KIND_NAMES = {
    "": "Patch",
    LEVEL: "Level code",
    GAMEMODE: "Game-mode code",
    SPRITE: "Sprite code",
}


@dataclass(frozen=True)
class ProjectPatch:
    """One file of the project's patches folder, as listed."""

    id: str
    path: Path
    #: Whether the next build applies it.
    enabled: bool
    header: PatchHeader
    #: The entry points the file declares, for a level or game-mode patch.
    entries: tuple[str, ...] = ()
    #: Why the build would refuse it, its header or its body; ``""`` for
    #: nothing.
    problem: str = ""

    @property
    def name(self) -> str:
        """What a person reads: the header's name, or the id."""
        return self.header.name or self.id


def _row(patch_id: str, path: Path, on: bool, source: str) -> ProjectPatch:
    """The patch ``source`` at ``path``, with what the build would refuse of
    it alone: a header edited by hand is read here, so one the build cannot
    read is the row's problem and not the list's."""
    try:
        header = read_header(source)
    except PatchError as error:
        return ProjectPatch(patch_id, path, on, PatchHeader(), problem=str(error))
    entries = declared(source) if header.kind else ()
    try:
        check(Patch(patch_id, path, source, header))
    except PatchError as error:
        return ProjectPatch(patch_id, path, on, header, entries, str(error))
    return ProjectPatch(patch_id, path, on, header, entries)


def _files(project: Project) -> dict[str, Path]:
    """Each patch file in the project's folder, by id."""
    folder = project.patches_dir
    if not folder.is_dir():
        return {}
    return {
        path.stem: path
        for path in sorted(folder.glob(f"*{SUFFIX}"))
        if ID_PATTERN.match(path.stem)
    }


def strays(project: Project) -> list[str]:
    """The names of the ``.asm`` files in the patches folder that cannot be
    patches: their stem is no id, so nothing lists or builds them."""
    folder = project.patches_dir
    if not folder.is_dir():
        return []
    return sorted(
        path.name
        for path in folder.glob(f"*{SUFFIX}")
        if not ID_PATTERN.match(path.stem)
    )


def listed(project: Project) -> tuple[ProjectPatch, ...]:
    """Every patch of ``project``, in apply order: the manifest's order,
    skipping an id whose file has gone, then each file the manifest does not
    list, alphabetically."""
    order, enabled = project.patch_state
    found = _files(project)
    ids = [i for i in order if i in found]
    ids += [i for i in found if i not in order]
    on = set(enabled)
    return tuple(_listed_row(i, found[i], i in on) for i in ids)


def _listed_row(patch_id: str, path: Path, on: bool) -> ProjectPatch:
    """The file at ``path`` as :func:`_row`; one that is not UTF-8 is the
    row's problem too, its header and entry points unread."""
    try:
        source = read_source(path)
    except PatchError as error:
        return ProjectPatch(patch_id, path, on, PatchHeader(), problem=str(error))
    return _row(patch_id, path, on, source)


def enabled(project: Project) -> tuple[ProjectPatch, ...]:
    """The patches the next build applies, in apply order."""
    return tuple(patch for patch in listed(project) if patch.enabled)


#: What a build applied: each patch's id and the SHA-256 of its file, in
#: apply order, as the build state records it.
Applied = tuple[tuple[str, str], ...]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def applied(paths: Iterable[Path]) -> Applied:
    """What a build of the patches at ``paths`` applies, as the build state
    records it."""
    return tuple((path.stem, digest(path)) for path in paths)


def built(project: Project) -> Applied | None:
    """What the cartridge on disk was built applying; ``None`` for a build
    state that does not say."""
    held = project.build_state.get("patches")
    if not isinstance(held, list):
        return None
    return tuple((patch_id, sha) for patch_id, sha in held)


# -- changing the folder and the manifest ------------------------------------


def _path(project: Project, patch_id: str) -> Path:
    return project.patches_dir / f"{patch_id}{SUFFIX}"


def _unique(project: Project, wanted: str) -> str:
    """``wanted``, or it numbered, so no file of the folder is overwritten."""
    candidate, number = wanted, 1
    while _path(project, candidate).exists():
        number += 1
        tail = f"-{number}"
        candidate = f"{wanted[: 64 - len(tail)]}{tail}"
    return candidate


def add(project: Project, patch_id: str, source: str, on: bool = False) -> ProjectPatch:
    """Write ``source`` as a new patch at the end of the order, under
    ``patch_id`` or that numbered where the folder already holds one."""
    patch_id = _unique(project, patch_id)
    project.patches_dir.mkdir(parents=True, exist_ok=True)
    path = _path(project, patch_id)
    path.write_text(source, encoding="utf-8", newline="\n")
    order, enabled_ids = project.patch_state
    project.set_patch_state(
        [*order, patch_id], [*enabled_ids, patch_id] if on else enabled_ids
    )
    return _row(patch_id, path, on, source)


def new(
    project: Project,
    name: str,
    kind: str = "",
    targets: Sequence[int] = (),
    on: bool = False,
) -> ProjectPatch:
    """A new patch called ``name`` from its kind's template
    (:data:`TEMPLATES`), off unless ``on``: a plain patch, or a level,
    game-mode or sprite patch for ``targets``. A sprite patch's is made for
    its custom sprite, whose file must be readable, or for the stock sprite's
    stand-in where no custom sprite holds the ID, as none holds a special
    sprite's (:func:`yi_tools.custom_sprites.stand_in`,
    :func:`shiny_egg.sprite_template.body`)."""
    header = PatchHeader(name=name, kind=kind, targets=tuple(targets))
    template = TEMPLATES[kind]
    if kind == SPRITE:
        (target,) = targets
        path = project.sprites_dir / file_name(target)
        sprite = read_sprite(path) if path.exists() else stand_in(target)
        template = sprite_template.body(project, sprite)
    return add(project, slug(name), with_header(template, header), on=on)


def retarget(project: Project, patch_id: str, targets: Sequence[int]) -> None:
    """Make the level or game-mode patch ``patch_id`` for ``targets``, in
    that order, by rewriting its header; the rest of the file is kept."""
    path = _path(project, patch_id)
    source = read_source(path)
    header = replace(read_header(source), targets=tuple(targets))
    path.write_text(with_header(source, header), encoding="utf-8", newline="\n")


def foreign_levels(patch: ProjectPatch, levels: Iterable[int]) -> tuple[int, ...]:
    """The levels a level patch names that are not among ``levels``, the
    project's: its code never runs there."""
    if patch.header.kind != LEVEL:
        return ()
    held = set(levels)
    return tuple(level for level in patch.header.targets if level not in held)


def foreign_sprite(patch: ProjectPatch, ids: Iterable[int]) -> bool:
    """Whether a sprite patch names a stub that is none of ``ids``, the
    project's custom sprites: a build with it on is refused."""
    return (
        patch.header.kind == SPRITE
        and patch.header.targets[0] not in set(ids)
        and slot(patch.header.targets[0]).kind == STUB
    )


def changer_sprite(patch: ProjectPatch) -> bool:
    """Whether a sprite patch names one of the project's Sprite Graphics
    Changers or Graphic/Palette Changers whose row keeps a patch from it
    (:func:`shiny_egg.sprite_catalog.takes_patch`): a build with it on is
    refused."""
    return patch.header.kind == SPRITE and not sprite_catalog.takes_patch(
        patch.header.targets[0]
    )


def custom_ids(project: Project) -> frozenset[int]:
    """The IDs of the project's custom sprites whose files can be read."""
    return frozenset(sprite.id for sprite in custom_sprites.readable(project))


def game_modes(project: Project) -> dict[int, str]:
    """Each game mode's short description, read from the checkout's source
    (:func:`yi_tools.patches.game_mode_names`)."""
    path = project.source / GAME_MODES_FILE
    return game_mode_names(path.read_text(encoding="utf-8"))


#: A level offered as a target that the project does not have, or a stub no
#: custom sprite holds: its mark.
NOT_IN_PROJECT = "(not in this project)"
#: A custom sprite offered as a target: its mark.
CUSTOM_MARK = "(custom)"


def sprite_named(id: int) -> str:
    """Sprite ``id`` as a list names it, by the catalog
    (:func:`shiny_egg.sprite_catalog.named`), and a new command sprite the
    catalog lacks as ``$1F5  Command sprite $1F5``."""
    if id in NEW_SPECIAL_SPRITE_IDS and id not in sprite_catalog.offered():
        return f"${id:03X}  Command sprite ${id:03X}"
    return sprite_catalog.named(id)


def target_choices(
    project: Project, kind: str, held: Iterable[int] = ()
) -> tuple[tuple[int, str], ...]:
    """The targets a ``kind`` patch may name, each as a person reads it,
    ascending: the project's levels nicknamed, every game mode described, or
    the project's custom sprites, every stock sprite and every special
    sprite, new ones included, named as :func:`sprite_named` names them, a
    custom sprite marked :data:`CUSTOM_MARK`. A changer that takes no patch
    (:func:`changer_sprite`) is not offered. A level, stub or changer of ``held``, what
    the patch names now, is offered even so, so it can be dropped."""
    if kind == SPRITE:
        ours = custom_ids(project)
        offered = (
            ours
            | {id for id in NORMAL_IDS if slot(id).kind != STUB}
            | {id for id in SPECIAL_SPRITE_IDS if sprite_catalog.takes_patch(id)}
        )
        return tuple(
            (
                id,
                f"{sprite_named(id)}  {CUSTOM_MARK}"
                if id in ours
                else sprite_named(id)
                if id in offered or not sprite_catalog.takes_patch(id)
                else f"{sprite_named(id)}  {NOT_IN_PROJECT}",
            )
            for id in sorted(offered | set(held))
        )
    if kind == GAMEMODE:
        return tuple(
            (mode, f"${mode:02X}  {said}") for mode, said in game_modes(project).items()
        )
    ours = set(level_ids(project))
    nicknames = project.nicknames
    return tuple(
        (
            level,
            id_label(nicknames, level)
            + ("" if level in ours else f"  {NOT_IN_PROJECT}"),
        )
        for level in sorted(ours | set(held))
    )


#: How many targets a row names before it counts the rest.
SHOWN_TARGETS = 3


def targets_text(header: PatchHeader, nicknames: Nicknames) -> str:
    """What a row says a level, game-mode or sprite patch is for: ``Level
    $3A  Ice cave``, ``Game modes $0F, $10``, ``Levels $01, $02, $03 and 2
    more``, ``Sprite $04D  Snifit Two``; a level is nicknamed only where it
    is the one target, a sprite named by the catalog. ``""`` for a plain
    patch."""
    if not (kind := header.kind):
        return ""
    targets = header.targets
    if kind == SPRITE:
        return f"Sprite {sprite_named(targets[0])}"
    what = "Level" if kind == LEVEL else "Game mode"
    if len(targets) == 1:
        one = targets[0]
        named = id_label(nicknames, one) if kind == LEVEL else f"${one:02X}"
        return f"{what} {named}"
    shown = ids(targets[:SHOWN_TARGETS])
    rest = len(targets) - SHOWN_TARGETS
    return f"{what}s {shown}" + (f" and {rest} more" if rest > 0 else "")


def entry_list(entries: Iterable[str]) -> str:
    """Entry points as a person reads them, each as its label: ``init:,
    main:``."""
    return ", ".join(f"{entry}:" for entry in entries)


def entries_text(patch: ProjectPatch) -> str:
    """What the pane says of a level, game-mode or sprite patch's entry
    points."""
    if not patch.entries:
        return "Declares no entry point."
    return f"Entry points: {entry_list(patch.entries)}"


def remove(project: Project, patch_id: str) -> None:
    """Delete the patch's file and drop it from the manifest."""
    _path(project, patch_id).unlink(missing_ok=True)
    order, enabled_ids = project.patch_state
    project.set_patch_state(
        [i for i in order if i != patch_id], [i for i in enabled_ids if i != patch_id]
    )


def set_enabled(project: Project, patch_id: str, on: bool) -> None:
    """Turn one patch on or off, its place kept. A file the manifest did
    not list yet is written into the order where it is listed."""
    order = [patch.id for patch in listed(project)]
    _, enabled_ids = project.patch_state
    now = [i for i in enabled_ids if i != patch_id]
    project.set_patch_state(order, [*now, patch_id] if on else now)


def reorder(project: Project, order: Sequence[str]) -> None:
    """Set the apply order to ``order``; a patch it leaves out keeps its
    place after it."""
    _, enabled_ids = project.patch_state
    held = [patch.id for patch in listed(project)]
    project.set_patch_state([*order, *(i for i in held if i not in order)], enabled_ids)


# -- the catalog ---------------------------------------------------------------


@dataclass(frozen=True)
class CatalogPatch:
    id: str
    path: Path
    header: PatchHeader

    @property
    def name(self) -> str:
        return self.header.name or self.id

    @property
    def category(self) -> str:
        return self.header.category or UNCATEGORISED


def catalog(project: Project) -> dict[str, tuple[CatalogPatch, ...]]:
    """The checkout's patches, by category, the categories and each one's
    patches by name."""
    folder = project.roots[GAME_FOLDER] / CATALOG_FOLDER
    found = [
        CatalogPatch(path.stem, path, read_header(read_source(path)))
        for path in sorted(folder.glob(f"*{SUFFIX}"))
        if ID_PATTERN.match(path.stem)
    ]
    grouped: dict[str, list[CatalogPatch]] = {}
    for patch in sorted(found, key=lambda p: p.name.lower()):
        grouped.setdefault(patch.category, []).append(patch)
    return {category: tuple(grouped[category]) for category in sorted(grouped)}


def has(project: Project, patch_id: str) -> bool:
    """Whether the project holds a patch of this id: a catalog patch it does
    is already added."""
    return _path(project, patch_id).is_file()


def add_from_catalog(project: Project, patch: CatalogPatch) -> ProjectPatch:
    """Copy ``patch`` into the project under its own id, on. A project that
    holds that id already has it added: refused."""
    if has(project, patch.id):
        raise PatchError(f"{project.name} already has the patch {patch.id}")
    return add(project, patch.id, read_source(patch.path), on=True)


# -- imports -------------------------------------------------------------------


@dataclass(frozen=True)
class Arrived:
    """An imported file, now one of the project's patches."""

    patch: ProjectPatch
    #: What the conversion did or could not do, also in its header.
    notes: tuple[str, ...]


def asks_header(path: Path) -> bool:
    """Whether importing ``path`` needs the person to say if it was made for
    a ROM with a copier header: an ``.ips`` whose offsets do not tell. One
    that cannot be read or will not convert asks nothing: its import says
    why by name."""
    if path.suffix.lower() != ".ips":
        return False
    try:
        return ips_header(read_ips(path.read_bytes()), TARGET.size) is None
    except PatchFormatError, OSError:
        return False


def import_file(
    project: Project, path: Path, stock: Stock, headered: bool | None = None
) -> Arrived:
    """Convert the ``.asm``, ``.ips`` or ``.bps`` at ``path`` against the
    stock cartridge and add it, off, named after the file where its header
    names nothing. ``headered`` is the answer for an ``.ips`` that
    :func:`asks_header`. Refused by name for a file that is none of them or
    will not convert."""
    kind = path.suffix.lower()
    try:
        if kind == ".asm":
            done = import_asm(read_source(path), stock.symbols, stock.superfx)
        elif kind == ".ips":
            done = import_ips(
                path.read_bytes(), stock.image, stock.symbols, stock.superfx, headered
            )
        elif kind == ".bps":
            done = import_bps(
                path.read_bytes(), stock.image, stock.symbols, stock.superfx
            )
        else:
            raise PatchError(
                f"{path.name} is not a patch to import: {', '.join(IMPORTABLE)}"
            )
    except PatchFormatError as error:
        raise PatchError(f"{path.name}: {error}") from None
    return Arrived(add(project, slug(path.stem), _named(done, path)), done.notes)


def _named(done: Imported, path: Path) -> str:
    header = read_header(done.source)
    if header.name:
        return done.source
    return with_header(done.source, replace(header, name=path.stem))


# -- the last build's conflicts --------------------------------------------------


def as_built(project: Project, rows: Iterable[ProjectPatch] | None = None) -> bool:
    """Whether the project applies exactly what the cartridge on disk was
    built applying: the same patches, in the same order, each file unchanged,
    and the same custom sprites' files. ``rows`` is :func:`listed`, where
    already read."""
    rows = listed(project) if rows is None else rows
    return built(project) == applied(
        row.path for row in rows if row.enabled
    ) and custom_sprites.built(project) == custom_sprites.digests(project)


@dataclass(frozen=True)
class ConflictReport:
    """What the cartridge on disk's build says about its patches; it describes
    the project while :func:`as_built`."""

    conflicts: tuple[PatchConflict, ...]

    def involving(self, patch_id: str) -> tuple[PatchConflict, ...]:
        return tuple(c for c in self.conflicts if patch_id in c.patches)

    @property
    def in_conflict(self) -> frozenset[str]:
        return frozenset(i for c in self.conflicts for i in c.patches)


def last_build(project: Project) -> ConflictReport | None:
    """The conflicts of the cartridge on disk, read from its main symbol
    file; ``None`` without one. A patch whose file changed since the build
    is measured without its source, each statement one byte, and is no
    sprite patch standing in for a stock sprite
    (:func:`yi_tools.custom_sprites.with_stand_ins`)."""
    main = symbol_files(project.rom)[0]
    if not main.is_file():
        return None
    record = built(project)
    now = {patch.id: patch for patch in listed(project)}
    sources = {
        patch_id: read_source(now[patch_id].path)
        for patch_id, sha in record or ()
        if patch_id in now and digest(now[patch_id].path) == sha
    }
    symbols = load_symbol_file(main)
    # A cartridge built before Custom sprites had the changers holds it
    # without their block.
    feature_on = any(name == CHANGER_ENTRIES["main"] for name, _ in symbols.labels)
    sprites = with_stand_ins(
        custom_sprites.as_built(project), (now[i] for i in sources)
    )
    others = (
        written(
            sprites,
            SymbolTable(
                symbols, load_symbol_file(symbol_files(project.rom)[1])
            ).resolve,
            feature_on,
        )
        if sprites or feature_on
        else {}
    )
    return ConflictReport(find_conflicts(symbols, sources, others))
