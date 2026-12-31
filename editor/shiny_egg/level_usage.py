"""How much ROM each level takes, and deleting, reverting and duplicating
levels.

The rows of Project > Levels: every level :func:`shiny_egg.levels.level_ids`
lists, from the project as Save would leave it (``Workspace.read_file``), so
a staged change shows at once. A level's bytes are its own two files'; its
home is the run its files are in (:func:`yi_tools.level_layout.home_runs`),
and with Expandable levels on the build's own planner says whether it moves
to another run or a tail. The sizes and the totals are
:mod:`shiny_egg.level_budget`'s, which a level's budget reads too.

**Deleting a level stages its two files as no bytes**, a blank level
(:func:`shiny_egg.levels.blank_level`), and takes away the exits of its
Rotating Doors, which nothing would show; only a build with Expandable levels
places a blank level, so with the feature off :func:`delete` raises
:class:`LevelsLocked`. **Reverting one stages its stock files back** and takes
away its added music ID, its own pause menu items setting, its Yoshi mode and
the exits of its Rotating Doors (:data:`~shiny_egg.level_settings.FILE_FIELDS`),
its header's music, that music ID's rule, the default mode and the game's exits
applying again, and Level > Revert Level (:func:`revert`) is that for one
level, with the feature on or off, but a stock file of no bytes. **Duplicating
one** (:func:`duplicate`) stages another level's two files, graphics setting,
music, pause menu items, Yoshi mode and Rotating Doors' exits over a target's,
as far as the next build reads the target's files. Each is one step of the
project's history (``Workspace.history``).
``docs/editor/levels-window.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath

from shiny_egg.level_budget import TEXT_DOCUMENTS, read_level_data, totals
from shiny_egg.level_settings import (
    RECORDS,
    holds_file_settings,
    with_duplicated,
    without_doors,
    without_file_settings,
)
from shiny_egg.levels import (
    LEVEL_FOLDER,
    blank_level,
    expandable,
    label,
    level_files,
    level_ids,
    reading_feature,
    unread_names,
)
from shiny_egg.project_history import record_files, stock
from shiny_egg.stages import StageMap
from shiny_egg.workspace import Reads, Workspace
from yi_tools.features import EXPANDABLE_LEVELS
from yi_tools.level_layout import Plan, tail_name

#: The undo step :func:`duplicate` records.
DUPLICATE_LABEL = "Duplicate Level"


class State(Enum):
    STOCK = "Stock"
    EDITED = "Edited"
    #: Blank: its object file is no bytes.
    DELETED = "Deleted"


class LevelsLocked(Exception):
    """What only a build with Expandable levels places, with it off: a
    level file of no bytes."""


class DuplicateRefused(ValueError):
    """A duplicate of nothing, onto its own level, or that the next build
    would not carry: why, by the levels' IDs."""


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
    """Whether ``level``, as Save would leave it, holds edits of the
    person's own: a file that differs from its stock file and is not blank,
    or a setting that goes with its files
    (:data:`~shiny_egg.level_settings.FILE_FIELDS`)."""
    project = workspace.project
    return holds_file_settings(workspace, level) or any(
        (data := workspace.read_file(path)) and data != stock(project, path)
        for path in level_files(level)
    )


def differs_from_stock(workspace: Workspace, level: int) -> bool:
    """Whether a file of ``level``, as Save would leave it, is other than its
    stock file, a blank one included, or it has one of
    :data:`~shiny_egg.level_settings.FILE_FIELDS`: what :func:`revert`
    puts back."""
    project = workspace.project
    return holds_file_settings(workspace, level) or any(
        workspace.read_file(path) != stock(project, path) for path in level_files(level)
    )


def delete(workspace: Workspace, levels: Iterable[int]) -> None:
    """Stage each of ``levels`` blank, both its files as no bytes, with none
    of its Rotating Doors' exits in the level settings, one step
    called "Delete Level" or "Delete Levels". With Expandable levels off it
    raises :class:`LevelsLocked`, and nothing is staged."""
    if not expandable(workspace.project):
        raise LevelsLocked(
            f"Deleting a level needs {EXPANDABLE_LEVELS.name} on: switch it on "
            "in Project > Features."
        )
    levels = tuple(levels)
    before = _contents(workspace, levels)
    changed = [lv for lv in levels if any(before[path] for path in level_files(lv))]
    for path in before:
        workspace.put(path, b"")
    settled = [lv for lv in levels if holds_file_settings(workspace, lv, ("doors",))]
    if settled:
        before[RECORDS] = workspace.read_file(RECORDS)
    for level in settled:
        workspace.put(RECORDS, without_doors(workspace, level))
    _record(workspace, levels, changed, before, "Delete")


def restore(workspace: Workspace, levels: Iterable[int]) -> None:
    """Stage each of ``levels`` back to the cartridge's: both its files as
    their stock files, and none of
    :data:`~shiny_egg.level_settings.FILE_FIELDS`, one step called "Revert
    Level" or "Revert Levels"."""
    _put_back(workspace, tuple(levels), "Revert")


def revert(workspace: Workspace, level: int) -> None:
    """:func:`restore` of ``level`` alone, as Level > Revert Level: one step
    called "Revert Level"."""
    _put_back(workspace, (level,), "Revert")


def duplicate_refusal(workspace: Workspace, source: int, target: int | None) -> str:
    """Why ``source`` cannot be duplicated onto ``target``, or at all with
    ``target`` ``None``; ``""`` when it can. A blank source has nothing to
    copy. A build without the feature that reads a derived file
    (:func:`shiny_egg.levels.unread_names`) reads another level's bytes or
    free ones in its place, or none, so the target's unread file takes only
    what it already holds as extracted: its stock file."""
    if blank_level(workspace.read_file, source):
        return f"Level {label(source)} is empty: there is nothing to duplicate."
    if target is None:
        return ""
    if target == source:
        return f"Level {label(source)} cannot be duplicated into itself."
    project = workspace.project
    unread = unread_names(project.feature_state)
    for copied, path, noun in zip(
        level_files(source), level_files(target), ("objects", "sprites"), strict=True
    ):
        if path.name in unread and workspace.read_file(copied) != stock(project, path):
            return (
                f"Without {reading_feature(target).name}, the copied {noun} "
                f"would not reach the game in level {label(target)}: switch it "
                "on in Project > Features."
            )
    return ""


def duplicate(workspace: Workspace, source: int, target: int) -> None:
    """Stage ``source`` over ``target``, one step called
    :data:`DUPLICATE_LABEL`: its two files as Save would leave them, and its
    graphics setting, music, pause menu items and Rotating Doors' exits, or
    none when it has none
    (:func:`~shiny_egg.level_settings.with_duplicated`). What
    :func:`duplicate_refusal` refuses raises :class:`DuplicateRefused`, and
    nothing is staged."""
    refused = duplicate_refusal(workspace, source, target)
    if refused:
        raise DuplicateRefused(refused)
    records = with_duplicated(workspace, source, target)
    copies = {
        path: workspace.read_file(copied)
        for copied, path in zip(level_files(source), level_files(target), strict=True)
    }
    copies[RECORDS] = records
    before = {path: workspace.read_file(path) for path in copies}
    for path, data in copies.items():
        workspace.put(path, data)
    record_files(workspace, before, DUPLICATE_LABEL, (target,))


def _put_back(workspace: Workspace, levels: tuple[int, ...], verb: str) -> None:
    """Stage both files of each of ``levels`` as their stock files, and the
    level settings without their
    :data:`~shiny_egg.level_settings.FILE_FIELDS`, one step called ``verb``. A
    stock file of no bytes, as the empty slots' are, raises
    :class:`LevelsLocked` with Expandable levels off: only that feature's
    build places one. A level with no stock file is one the editor never
    makes, and raises."""
    project = workspace.project
    stocks = {
        path: stock(project, path) for level in levels for path in level_files(level)
    }
    for path, data in stocks.items():
        if data is None:
            raise ValueError(f"{path.as_posix()} has no stock file to restore")
        if not data and not expandable(project):
            raise LevelsLocked(
                f"{path.name} is empty in the original game: restoring it "
                "needs Expandable levels on"
            )
    changed = [level for level in levels if differs_from_stock(workspace, level)]
    before = _contents(workspace, levels)
    before[RECORDS] = workspace.read_file(RECORDS)
    for path, data in stocks.items():
        workspace.put(path, data)
    for level in changed:
        if holds_file_settings(workspace, level):
            workspace.put(RECORDS, without_file_settings(workspace, level))
    _record(workspace, levels, changed, before, verb)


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
    changed: Iterable[int],
    before: dict[Path, bytes],
    verb: str,
) -> None:
    """One step of the project's history called ``verb`` and the count of
    ``levels``, of the files that changed from ``before`` and the levels
    ``changed``; none when no file did."""
    noun = "Level" if len(levels) == 1 else "Levels"
    record_files(workspace, before, f"{verb} {noun}", changed)
