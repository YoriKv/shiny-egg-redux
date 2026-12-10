"""How much ROM each level takes, and deleting, restoring and reverting
levels.

The rows of Project > Levels: every level :func:`shiny_egg.levels.level_ids`
lists, from the project as Save would leave it (``Workspace.read_file``), so
a staged change shows at once. A level's bytes are its own two files'; its
home is the run its files are in (:func:`yi_tools.level_layout.home_runs`),
and with Expandable levels on the build's own planner says whether it moves
to another run or a tail. The sizes and the totals are
:mod:`shiny_egg.level_budget`'s, which the status bar's budget reads too.

**Deleting a level stages its two files as no bytes**, a blank level
(:func:`shiny_egg.levels.blank_level`), which only a build with Expandable
levels places, so with the feature off :func:`delete` raises
:class:`LevelsLocked`. **Restoring one stages its stock files back**, and
Level > Revert Level (:func:`revert`) is that for one level, with the feature
on or off, but a stock file of no bytes. Each is one step of the project's
history (``Workspace.history``). ``docs/editor/levels-window.md`` is the
design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath

from shiny_egg.level_budget import TEXT_DOCUMENTS, read_level_data, totals
from shiny_egg.levels import LEVEL_FOLDER, expandable, level_files, level_ids
from shiny_egg.project_history import FileContent, FilesChange, stock
from shiny_egg.stages import StageMap
from shiny_egg.workspace import Reads, Workspace
from yi_tools.features import EXPANDABLE_LEVELS
from yi_tools.level_layout import Plan, tail_name


class State(Enum):
    STOCK = "Stock"
    EDITED = "Edited"
    #: Blank: its object file is no bytes.
    DELETED = "Deleted"


class LevelsLocked(Exception):
    """What only a build with Expandable levels places, with it off: a
    level file of no bytes."""


@dataclass(frozen=True)
class LevelRow:
    level: int
    #: Its name in the stage map, as a tab without a nickname is called.
    name: str
    objects: int
    sprites: int
    state: State
    #: The runs its files are in, by name; empty for a file of no run.
    home: tuple[str, ...]
    #: Where the plan moves its files to, another run by its name and a tail
    #: by its bank's: Expandable levels only.
    moved: tuple[str, ...] = ()

    @property
    def total(self) -> int:
        return self.objects + self.sprites


@dataclass(frozen=True)
class Usage:
    rows: tuple[LevelRow, ...]
    #: Whether the next build has Expandable levels.
    expandable: bool
    #: The bytes of every level file the next build places, the blank stream
    #: included.
    used: int
    #: The room the runs have, and with Expandable levels the tails.
    room: int
    #: Why Expandable levels' plan cannot place the level data; ``""`` when it
    #: can, and always with the feature off.
    problem: str = ""

    @property
    def free(self) -> int:
        """The bytes left; below zero, the bytes over."""
        return self.room - self.used


def usage(workspace: Reads, stages: StageMap) -> Usage:
    """Every listed level's row, and the totals, as Save would leave the
    project. Only the files the project holds, saved or staged, are read.
    Run off the UI thread on the workspace's view."""
    project = workspace.project
    data = read_level_data(project)
    folder = project.overlay / LEVEL_FOLDER
    saved = {path.name for path in folder.iterdir()} if folder.is_dir() else set()

    def touched(path: Path) -> bool:
        return workspace.pending(path) or path.name in saved

    changes = {
        path: workspace.read_file(path)
        for path in (LEVEL_FOLDER / name for name in data.saved)
        if workspace.pending(path)
    }
    for document in TEXT_DOCUMENTS:
        if workspace.pending(document):
            changes[document] = workspace.read_file(document)
    size = data.sizer(changes)
    found = totals(data, changes)
    placed = moved_to(found.plan) if found.plan is not None else {}
    rows = []
    for level in level_ids(project):
        paths = level_files(level)
        names = [path.stem for path in paths]
        objects, sprites = (size(PurePosixPath(*path.parts[1:])) for path in paths)
        if not objects:
            state = State.DELETED
        elif any(
            touched(path) and workspace.read_file(path) != stock(project, path)
            for path in paths
        ):
            state = State.EDITED
        else:
            state = State.STOCK
        rows.append(
            LevelRow(
                level,
                stages.short_name(level),
                objects,
                sprites,
                state,
                tuple(
                    dict.fromkeys(
                        data.homes[name] for name in names if name in data.homes
                    )
                ),
                tuple(
                    dict.fromkeys(
                        where for name in names for where in placed.get(name, ())
                    )
                ),
            )
        )
    return Usage(tuple(rows), data.expandable, found.used, found.room, found.problem)


def moved_to(plan: Plan) -> dict[str, tuple[str, ...]]:
    """Where each file :attr:`~yi_tools.level_layout.Plan.moved` lies, by
    label: another run by its name, a tail by its bank's. A file after the
    compressed graphics is in the bank it starts in, and an object file that
    crosses into the next is in both."""
    found: dict[str, tuple[str, ...]] = {}
    moved = set(plan.moved)
    for region in plan.regions:
        for index, entry in enumerate(region.entries):
            if entry.label not in moved:
                continue
            if not region.starts:
                found[entry.label] = (region.name,)
                continue
            start = region.starts[index]
            last = start + plan.sizes[entry.label] - 1
            found[entry.label] = tuple(
                tail_name(f"Bank{bank:02X}")
                for bank in range(start >> 16, (last >> 16) + 1)
            )
    return found


def has_edits(workspace: Workspace, level: int) -> bool:
    """Whether ``level``'s files, as Save would leave them, hold edits of the
    person's own: a file that differs from its stock file and is not blank.
    Deleting or restoring the level loses them."""
    project = workspace.project
    return any(
        (data := workspace.read_file(path)) and data != stock(project, path)
        for path in level_files(level)
    )


def differs_from_stock(workspace: Workspace, level: int) -> bool:
    """Whether a file of ``level``, as Save would leave it, is other than its
    stock file, a blank one included: what :func:`revert` puts back."""
    project = workspace.project
    return any(
        workspace.read_file(path) != stock(project, path) for path in level_files(level)
    )


def delete(workspace: Workspace, levels: Iterable[int]) -> None:
    """Stage each of ``levels`` blank, both its files as no bytes, one step
    called "Delete Level" or "Delete Levels". With Expandable levels off it
    raises :class:`LevelsLocked`, and nothing is staged."""
    if not expandable(workspace.project):
        raise LevelsLocked(
            f"Deleting a level needs {EXPANDABLE_LEVELS.name} on: switch it on "
            "in Project > Features."
        )
    levels = tuple(levels)
    before = _contents(workspace, levels)
    for path in before:
        workspace.put(path, b"")
    _record(workspace, levels, before, "Delete")


def restore(workspace: Workspace, levels: Iterable[int]) -> None:
    """Stage each of ``levels`` back to the cartridge's: both its files as
    their stock files, one step called "Restore Level" or "Restore Levels"."""
    _put_back(workspace, tuple(levels), "Restore")


def revert(workspace: Workspace, level: int) -> None:
    """:func:`restore` of ``level`` alone, as Level > Revert Level: one step
    called "Revert Level"."""
    _put_back(workspace, (level,), "Revert")


def _put_back(workspace: Workspace, levels: tuple[int, ...], verb: str) -> None:
    """Stage both files of each of ``levels`` as their stock files, one step
    called ``verb``. A stock file of no bytes, as the empty slots' are,
    raises :class:`LevelsLocked` with Expandable levels off: only that
    feature's build places one. A level with no stock file is one the
    editor never makes, and raises."""
    project = workspace.project
    stocks = {
        path: stock(project, path) for level in levels for path in level_files(level)
    }
    for path, data in stocks.items():
        if data is None:
            raise ValueError(f"{path.as_posix()} has no stock file to restore")
        if not data and not expandable(project):
            raise LevelsLocked(
                f"{path.name} is blank in the cartridge: putting it back "
                "needs Expandable levels on"
            )
    before = _contents(workspace, levels)
    for path, data in stocks.items():
        workspace.put(path, data)
    _record(workspace, levels, before, verb)


def _contents(workspace: Workspace, levels: tuple[int, ...]) -> dict[Path, bytes]:
    """Both files of each of ``levels`` as Save would leave them."""
    return {
        path: workspace.read_file(path)
        for level in levels
        for path in level_files(level)
    }


def _record(
    workspace: Workspace,
    levels: tuple[int, ...],
    before: dict[Path, bytes],
    verb: str,
) -> None:
    """One step of the project's history called ``verb`` and the levels'
    count, of the files that changed from ``before``; none when none did."""
    files = tuple(
        FileContent(path, data, after)
        for path, data in before.items()
        if (after := workspace.read_file(path)) != data
    )
    if files:
        changed = tuple(
            level
            for level in levels
            if any(item.path in level_files(level) for item in files)
        )
        noun = "Level" if len(levels) == 1 else "Levels"
        workspace.history.record(FilesChange(files, changed), f"{verb} {noun}")
