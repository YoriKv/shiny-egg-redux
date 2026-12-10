"""What Project > Files shows: the source files each build step includes, as
trees, those no step includes, and the files the project's overlay holds.

:func:`read` reads the project **as Save would leave it**: the include graph
(:mod:`yi_tools.includes`) runs over each source file as the workspace reads
it, so an overlaid file's own includes and a file the overlay adds are
followed, with the project's features as a build has them. The overlay's
source files are listed with their state; its game data under ``assets/`` is
summarised a kind at a time, for the window that edits that kind.

:func:`copy_to_overlay` writes stock files into the overlay at once;
:func:`revert` stages them put back.

Qt-free; ``docs/editor/files.md`` is the design.
"""

from __future__ import annotations

import enum
import os
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from shiny_egg.build import GRAPHICS_FOLDER, TILEMAPS_FOLDER
from shiny_egg.project import ASSETS_NAME, Project, Stamp, file_stamps
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.features import build_defines
from yi_tools.includes import Graph, Step, steps
from yi_tools.level_data import LEVEL_FOLDER
from yi_tools.paths import GAME_FOLDER, GLOBAL_FOLDER

#: The source roots, as the overlay names them.
SOURCE_ROOTS = (GAME_FOLDER, GLOBAL_FOLDER)
#: What the overlay holds a graphics file's picture as, beside its raw form.
_PICTURE = ".png"
_RAW = ".bin"


class Kind(enum.Enum):
    """A kind of game data the overlay holds, by its folder under ``assets``."""

    GRAPHICS = "Graphics"
    TILEMAPS = "Tilemaps"
    LEVELS = "Level data"
    #: Anything else under ``assets``.
    OTHER = "Other game data"


#: Each kind's folder, relative to the overlay; :attr:`Kind.OTHER` is the rest.
KIND_FOLDERS = {
    Kind.GRAPHICS: GRAPHICS_FOLDER,
    Kind.TILEMAPS: TILEMAPS_FOLDER,
    Kind.LEVELS: Path(ASSETS_NAME, LEVEL_FOLDER),
}


@dataclass(frozen=True)
class Node:
    """A file in a step's tree, and the files it includes."""

    path: PurePosixPath
    children: tuple[Node, ...]


@dataclass(frozen=True)
class StepTree:
    step: Step
    #: The step's root, the entry every pass assembles.
    root: Node


@dataclass(frozen=True)
class OverlayFile:
    """A source file the overlay holds as Save would leave it."""

    path: PurePosixPath
    #: The checkout has no such file: the project added it.
    added: bool
    #: A pending change to it differs from the file on disk, or it is not on
    #: disk yet.
    unsaved: bool

    @property
    def status(self) -> str:
        """As the window says it."""
        said = [
            word
            for word, on in (("added", self.added), ("unsaved", self.unsaved))
            if on
        ]
        return ", ".join(said) or "saved"


@dataclass(frozen=True)
class AssetSummary:
    """How many files of one kind of game data the overlay holds."""

    kind: Kind
    count: int


@dataclass(frozen=True)
class Listing:
    """The project's source files as one reading found them."""

    steps: tuple[StepTree, ...]
    #: Every source file, stock or the overlay's, no step includes, sorted.
    unincluded: tuple[PurePosixPath, ...]
    #: The overlay's source files, sorted.
    overlay: tuple[OverlayFile, ...]
    #: A summary per kind of game data the overlay holds, in :class:`Kind`'s
    #: order.
    assets: tuple[AssetSummary, ...]
    #: The overlay's files under the source roots and ``assets``, by absolute
    #: path, as they stood when read: a later sweep that differs read again.
    stamps: Mapping[Path, Stamp]

    @property
    def held(self) -> frozenset[PurePosixPath]:
        """The source files the overlay holds."""
        return frozenset(file.path for file in self.overlay)


def stamps(project: Project) -> dict[Path, Stamp]:
    """The stamps of every file the overlay holds under the source roots and
    ``assets``: one listing, so a sweep on every activation stays cheap."""
    return file_stamps(project.overlay / root for root in (*SOURCE_ROOTS, ASSETS_NAME))


class _Saved:
    """The source files as ``view`` reads them, for the include graph."""

    def __init__(self, view: WorkspaceView, present: frozenset[PurePosixPath]) -> None:
        self._view = view
        self._present = present

    def read(self, path: PurePosixPath) -> str | None:
        if path not in self._present:
            return None
        return self._view.read_file(Path(*path.parts)).decode("latin-1")


def read(view: WorkspaceView) -> Listing:
    """The steps' trees, the files no step includes, the overlay's source
    files and its game data, as Save would leave ``view``'s project: the
    window's reading, run on its reader's thread."""
    project = view.project
    stock = {
        path
        for root in SOURCE_ROOTS
        for path in _files(project.source / root, PurePosixPath(root))
    }
    found = stamps(project)
    on_disk = {
        PurePosixPath(path.relative_to(project.overlay).as_posix()) for path in found
    }
    changes = {
        PurePosixPath(relative.as_posix()): held
        for relative, held in view.changes.items()
    }
    held = {
        path for path in on_disk | changes.keys() if changes.get(path, b"") is not None
    }
    sources = {path for path in held if path.parts[0] in SOURCE_ROOTS}
    present = frozenset(stock | sources)
    graphs = steps(_Saved(view, present), build_defines(project.feature_state))
    reached = {path for _, graph in graphs for path in graph.files}
    return Listing(
        tuple(StepTree(step, _unfold(graph, graph.root, ())) for step, graph in graphs),
        tuple(sorted(present - reached)),
        tuple(
            OverlayFile(
                path,
                path not in stock,
                path in changes
                and (
                    path not in on_disk
                    or (project.overlay / path).read_bytes() != changes[path]
                ),
            )
            for path in sorted(sources)
        ),
        summarise(path for path in held if path.parts[0] == ASSETS_NAME),
        found,
    )


def summarise(paths: Iterable[PurePosixPath]) -> tuple[AssetSummary, ...]:
    """How many files of each kind ``paths``, the overlay's game data, hold:
    a graphics file held as its picture and its raw form is one file."""
    counted: dict[Kind, set[PurePosixPath]] = {}
    for path in paths:
        kind = next(
            (
                kind
                for kind, folder in KIND_FOLDERS.items()
                if Path(*path.parts).is_relative_to(folder)
            ),
            Kind.OTHER,
        )
        file = path.with_suffix(_RAW) if path.suffix == _PICTURE else path
        counted.setdefault(kind, set()).add(file)
    return tuple(
        AssetSummary(kind, len(counted[kind])) for kind in Kind if kind in counted
    )


def _files(folder: Path, named: PurePosixPath) -> Iterable[PurePosixPath]:
    """Every file under ``folder``, named from ``named``."""
    for directory, _, names in os.walk(folder):
        within = Path(directory).relative_to(folder)
        for name in names:
            yield named.joinpath(*within.parts, name)


def _unfold(
    graph: Graph, path: PurePosixPath, above: tuple[PurePosixPath, ...]
) -> Node:
    """``path`` and what it includes, as a tree: a file under every file that
    includes it, but never under itself."""
    return Node(
        path,
        tuple(
            _unfold(graph, child, (*above, path))
            for child in graph.children.get(path, ())
            if child not in above and child != path
        ),
    )


def copy_to_overlay(project: Project, paths: Sequence[PurePosixPath]) -> None:
    """Write the stock file of each of ``paths`` into the overlay, unchanged,
    in one save: so it can be opened from the file explorer before it is
    edited. A path the overlay already holds is the caller's to leave out."""
    project.save(
        {Path(*path.parts): project.stock(Path(*path.parts)) for path in paths}
    )


def revert(workspace: Workspace, paths: Sequence[PurePosixPath]) -> None:
    """Take the overlay's copy of each of ``paths`` away, staged until the
    project is saved: the stock file put back for one on disk, the change
    dropped for one only staged. A file the project added is so removed."""
    overlay = workspace.project.overlay
    for path in paths:
        relative = Path(*path.parts)
        if (overlay / relative).is_file():
            workspace.stage(relative, None)
        else:
            workspace.unstage(relative)
