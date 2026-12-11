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

**Conflicts are the last build's** (:func:`last_build`): the cartridge on
disk's main symbol file, read for bytes two patches wrote, current while the
project applies exactly what that build recorded applying.

Qt-free.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from shiny_egg.project import TARGET, Project
from yi_tools.build import symbol_files
from yi_tools.patch_conflicts import PatchConflict, find_conflicts
from yi_tools.patch_formats import PatchFormatError, ips_header, read_ips
from yi_tools.patch_import import Imported, import_asm, import_bps, import_ips
from yi_tools.patches import (
    ID_PATTERN,
    SUFFIX,
    PatchError,
    PatchHeader,
    read_header,
    slug,
    with_header,
)
from yi_tools.paths import FROZEN, GAME_FOLDER, SRC_DIR
from yi_tools.symbols import load_symbol_file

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


@dataclass(frozen=True)
class ProjectPatch:
    """One file of the project's patches folder, as listed."""

    id: str
    path: Path
    #: Whether the next build applies it.
    enabled: bool
    header: PatchHeader

    @property
    def name(self) -> str:
        """What a person reads: the header's name, or the id."""
        return self.header.name or self.id


def _read(path: Path) -> str:
    """The text of the patch at ``path``, refused by name when it is not
    UTF-8: a patch file is put in the folder from anywhere."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise PatchError(f"{path.name} is not UTF-8 text: {error}") from None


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
    return tuple(
        ProjectPatch(i, found[i], i in on, read_header(_read(found[i]))) for i in ids
    )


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
    return ProjectPatch(patch_id, path, on, read_header(source))


def new(project: Project, name: str) -> ProjectPatch:
    """A new patch called ``name`` from :data:`TEMPLATE`, off."""
    return add(project, slug(name), with_header(TEMPLATE, PatchHeader(name=name)))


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
        CatalogPatch(path.stem, path, read_header(_read(path)))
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
    return add(project, patch.id, _read(patch.path), on=True)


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
    except (PatchFormatError, OSError):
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
            done = import_asm(_read(path), stock.symbols, stock.superfx)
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


@dataclass(frozen=True)
class ConflictReport:
    """What the cartridge on disk's build says about its patches."""

    conflicts: tuple[PatchConflict, ...]
    #: Whether the project applies exactly what that build did: the same
    #: patches, in the same order, each file unchanged.
    current: bool

    def involving(self, patch_id: str) -> tuple[PatchConflict, ...]:
        return tuple(c for c in self.conflicts if patch_id in c.patches)

    @property
    def in_conflict(self) -> frozenset[str]:
        return frozenset(i for c in self.conflicts for i in c.patches)


def last_build(project: Project) -> ConflictReport | None:
    """The conflicts of the cartridge on disk, read from its main symbol
    file; ``None`` without one. A patch whose file changed since the build
    is measured without its source, each statement one byte."""
    main = symbol_files(project.rom)[0]
    if not main.is_file():
        return None
    record = built(project)
    now = {patch.id: patch for patch in listed(project)}
    sources = {
        patch_id: _read(now[patch_id].path)
        for patch_id, sha in record or ()
        if patch_id in now and digest(now[patch_id].path) == sha
    }
    return ConflictReport(
        conflicts=find_conflicts(load_symbol_file(main), sources),
        current=record == applied(patch.path for patch in enabled(project)),
    )
