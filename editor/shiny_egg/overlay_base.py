"""Bringing a project's overlay up to the checkout's source.

The overlay holds a whole copy of each source file it changes, so a later
checkout's change to that file is hidden by the copy, or breaks the build.
``overlay-base/`` holds, per source file, the stock file the copy was derived
from (:meth:`shiny_egg.project.Project.base`, which :meth:`Project.save`
keeps). :func:`update` merges the stock file's changes since that base into
the copy, three ways and line by line (:func:`merge3`), as a project opens,
after its steps (:func:`shiny_egg.project_upgrade.upgrade`).

A copy from before bases were recorded has none. For a file of
:data:`RELEASED` its base is taken to be the text the release that recorded
none shipped, kept among the resources; any other takes the stock file as it
stands.

A file of :data:`WRITTEN_WHOLE` holds the editor's own text, not an edited
stock file: it is left as it is, and takes the new stock file as its base.

A file whose same line's code both changed is left as it is and reported: no
conflict markers are written, since a copy with them would not assemble and
would read as the project's own edit.

Qt-free; ``docs/editor/project-overlay.md`` is the design.
"""

from __future__ import annotations

import enum
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from shiny_egg import resources
from shiny_egg.preview import (
    AUTOSCROLL_CHECKPOINTS,
    AUTOSCROLL_STARTS,
    AUTOSCROLL_TAIL,
)
from shiny_egg.project import SOURCE_ROOTS, Project, write_atomic
from yi_tools import added_graphics, advanced_level_settings, asm_lex, custom_tiles
from yi_tools.yoshi_modes import MODES

#: The last release that recorded no base, and the source files changed since
#: it that its editor copied into an overlay, each kept as that release
#: shipped it under ``resources/bases/<release>/``.
RELEASE = "v0.2.0"
RELEASED = frozenset(
    {
        Path("YI/Routines/DATATABLE_YI_LevelDataPtrsAndEntranceData.asm"),
        Path("YI/SuperFX/Banks/Bank09.asm"),
    }
)
#: The source files whose copy an edit writes whole, the stock file's comments
#: not in it (each format's ``fragment`` in :mod:`yi_tools`,
#: :func:`shiny_egg.autoscroll.written`): nothing of a changed stock file is
#: the copy's to take.
WRITTEN_WHOLE = frozenset(
    {
        Path(MODES),
        Path(added_graphics.RECORDS),
        Path(advanced_level_settings.SOURCE_RECORDS),
        Path(custom_tiles.RECORDS),
        AUTOSCROLL_STARTS.path,
        AUTOSCROLL_CHECKPOINTS.path,
        AUTOSCROLL_TAIL.path,
    }
)


def released(relative: Path) -> bytes | None:
    """The file at ``relative`` as :data:`RELEASE` shipped it; ``None`` for
    one not of :data:`RELEASED`."""
    if relative not in RELEASED:
        return None
    return resources.read_bytes("bases", RELEASE, *relative.parts)


#: A stretch the three texts share: its start and end in the base, in ours
#: and in theirs.
_Sync = tuple[int, int, int, int, int, int]


def merge3(base: bytes, ours: bytes, theirs: bytes) -> bytes | None:
    """``ours`` and ``theirs``, each derived from ``base``, merged by line:
    where only one changed a stretch of lines, that one's lines; where both
    changed it the same way, those lines; where both changed it differently
    and kept its count of lines, each line merged (:func:`_line`). ``None``
    where that cannot be. Lines keep their own endings."""
    old = base.splitlines(keepends=True)
    one = ours.splitlines(keepends=True)
    other = theirs.splitlines(keepends=True)
    merged: list[bytes] = []
    at_base = at_ours = at_theirs = 0
    for base_start, base_end, ours_start, ours_end, theirs_start, theirs_end in _syncs(
        old, one, other
    ):
        was = old[at_base:base_start]
        mine = one[at_ours:ours_start]
        yours = other[at_theirs:theirs_start]
        stretch = _side(was, mine, yours)
        if stretch is None:
            if not len(was) == len(mine) == len(yours):
                return None
            stretch = []
            for lines in zip(was, mine, yours, strict=True):
                line = _line(*lines)
                if line is None:
                    return None
                stretch.append(line)
        merged += stretch
        merged += old[base_start:base_end]
        at_base, at_ours, at_theirs = base_end, ours_end, theirs_end
    return b"".join(merged)


def _side[T](was: T, mine: T, yours: T) -> T | None:
    """The side that changed ``was``, either where both did the same way;
    ``None`` where they changed it differently."""
    if mine == yours or yours == was:
        return mine
    return yours if mine == was else None


def _line(was: bytes, mine: bytes, yours: bytes) -> bytes | None:
    """A line's code merged, with ``yours``'s comment: an edit in the editor
    changes a value and never the comment beside it. ``None`` where both
    changed the code differently."""
    code = _side(_parts(was)[0], _parts(mine)[0], _parts(yours)[0])
    return None if code is None else code + _parts(yours)[1]


def _parts(line: bytes) -> tuple[bytes, bytes]:
    """``line``'s code, and the rest: the space after it, its comment and its
    ending."""
    # Latin-1 is a character a byte, whatever the comment holds.
    code = len(asm_lex.code(line.decode("latin-1")).rstrip())
    return line[:code], line[code:]


def _syncs(
    base: Sequence[bytes], ours: Sequence[bytes], theirs: Sequence[bytes]
) -> list[_Sync]:
    """The stretches of ``base`` both ``ours`` and ``theirs`` kept unchanged,
    in order, ending with an empty one at each text's end."""
    kept_ours = _matched(base, ours)
    kept_theirs = _matched(base, theirs)
    found: list[_Sync] = []
    one = other = 0
    while one < len(kept_ours) and other < len(kept_theirs):
        base_one, at_ours, size_one = kept_ours[one]
        base_other, at_theirs, size_other = kept_theirs[other]
        start = max(base_one, base_other)
        end = min(base_one + size_one, base_other + size_other)
        if start < end:
            ours_start = at_ours + start - base_one
            theirs_start = at_theirs + start - base_other
            found.append(
                (
                    start,
                    end,
                    ours_start,
                    ours_start + end - start,
                    theirs_start,
                    theirs_start + end - start,
                )
            )
        if base_one + size_one < base_other + size_other:
            one += 1
        else:
            other += 1
    found.append((len(base), len(base), len(ours), len(ours), len(theirs), len(theirs)))
    return found


def _matched(
    base: Sequence[bytes], other: Sequence[bytes]
) -> list[tuple[int, int, int]]:
    """The runs of lines ``other`` kept from ``base``: each run's start in
    ``base``, its start in ``other`` and its length."""
    matcher = SequenceMatcher(None, base, other, autojunk=False)
    return [tuple(block) for block in matcher.get_matching_blocks()]


class Conflict(enum.Enum):
    """Why a copy could not be brought up to the stock file."""

    #: The copy and the stock file both changed the same lines.
    BOTH_CHANGED = "the copy and this version changed the same lines"
    #: The stock file the copy was derived from is not in this version.
    STOCK_GONE = "this version renamed or removed the file"


@dataclass(frozen=True)
class Updated:
    """What :func:`update` did: the overlay's files it merged the stock
    file's changes into, and those it left, each with why."""

    files: tuple[Path, ...]
    conflicts: tuple[tuple[Path, Conflict], ...]


def update(project: Project) -> Updated:
    """Merge into each of the overlay's source files the changes made to its
    stock file since its base, and record the stock file as the new base.

    A file the checkout has not got and that has no base was added by the
    project and is left. One without a base is merged from :func:`released`'s,
    or takes the stock file as its base as it stands. A conflict changes
    nothing. The merged copy is written
    before its base, so a run cut between the two merges to the same copy
    next time."""
    files: list[Path] = []
    conflicts: list[tuple[Path, Conflict]] = []
    for relative in project.changed:
        if relative.parts[0] not in SOURCE_ROOTS:
            continue
        base = project.base(relative)
        stock_path = project.stock_path(relative)
        if not stock_path.is_file():
            if base.is_file():
                conflicts.append((relative, Conflict.STOCK_GONE))
            continue
        stock = stock_path.read_bytes()
        recorded = base.is_file()
        was = base.read_bytes() if recorded else released(relative)
        whole = relative in WRITTEN_WHOLE
        if was is None or was == stock or whole:
            if not recorded or was != stock:
                base.parent.mkdir(parents=True, exist_ok=True)
                write_atomic(base, stock)
            continue
        copy = project.overlay / relative
        ours = copy.read_bytes()
        merged = merge3(was, ours, stock)
        if merged is None:
            conflicts.append((relative, Conflict.BOTH_CHANGED))
            continue
        if merged != ours:
            write_atomic(copy, merged)
            files.append(relative)
        base.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(base, stock)
    return Updated(tuple(files), tuple(conflicts))
