"""Automatic backups of the open project: each one zip of a workspace view,
the project as Save would leave it or, with nothing pending, as it is saved.

A backup holds every file of the project folder but the disposable
``build/`` and ``build-tree/``, with the view's pending changes laid over
them, each under ``<project name>/``: unzipped into the projects folder it
is a project that opens. Backups are kept in :func:`backups_root`, a folder
per project, each named by the local time it was taken
(:data:`STAMP_FORMAT`), a count from 2 when that name is taken, and its
:class:`Term`'s suffix, so a term's names sort by age. A term takes a
backup when the content differs from its newest one's, told by a digest
kept in the zip's comment, and, when it waits, once its interval has passed
since that one; after each, all but its newest few are deleted, never the
one just written.

When backups are asked for (the short term on a timer, the long term on
save and on opening), the reading off the UI thread and the dialog are
:mod:`shiny_egg.ui.backup_dialog`'s. ``docs/editor/backups.md`` is the
design.

Qt-free.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from shiny_egg.build import TREE_DIR
from shiny_egg.project import OUTPUT_DIR, PROJECT_FILE, data_dir
from shiny_egg.workspace import WorkspaceView

#: The project folder's top-level folders a backup leaves out: the build's,
#: made again by the next build.
EXCLUDED = frozenset({OUTPUT_DIR, TREE_DIR})

#: A backup's name without its term's suffix and ``.zip``: the local time it
#: was taken.
STAMP_FORMAT = "%Y-%m-%d_%H-%M-%S"
_STAMP = r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}"
#: What a backup's comment starts with, the content's digest after it.
COMMENT_PREFIX = b"shiny-egg-redux backup sha256="

#: The suffixes of the two terms' names. A name with none is a short-term
#: backup's.
SHORT_SUFFIX = ""
LONG_SUFFIX = "_long"

#: The preferences' defaults and ranges: the intervals in minutes (short
#: term) and hours (long term), the counts in backups.
SHORT_INTERVAL_DEFAULT = 10
SHORT_INTERVAL_RANGE = (1, 1440)
SHORT_COUNT_DEFAULT = 3
SHORT_COUNT_RANGE = (1, 99)
LONG_INTERVAL_DEFAULT = 24
LONG_INTERVAL_RANGE = (1, 720)
LONG_COUNT_DEFAULT = 3
LONG_COUNT_RANGE = (1, 99)


@dataclass(frozen=True)
class Term:
    """One kind of backup: the suffix of its names, how long between one
    and the next, and how many are kept."""

    suffix: str
    interval: timedelta
    count: int


@dataclass(frozen=True)
class Preferences:
    """Whether backups are taken, and each term's interval and count."""

    enabled: bool = True
    short_interval: int = SHORT_INTERVAL_DEFAULT
    short_count: int = SHORT_COUNT_DEFAULT
    long_interval: int = LONG_INTERVAL_DEFAULT
    long_count: int = LONG_COUNT_DEFAULT

    @classmethod
    def read(
        cls,
        enabled: bool,
        short_interval: int,
        short_count: int,
        long_interval: int,
        long_count: int,
    ) -> Preferences:
        """The preferences from stored values, each number brought into its
        range: a store edited by hand may hold anything."""
        return cls(
            enabled,
            _within(short_interval, SHORT_INTERVAL_RANGE),
            _within(short_count, SHORT_COUNT_RANGE),
            _within(long_interval, LONG_INTERVAL_RANGE),
            _within(long_count, LONG_COUNT_RANGE),
        )

    @property
    def short_term(self) -> Term:
        return Term(
            SHORT_SUFFIX, timedelta(minutes=self.short_interval), self.short_count
        )

    @property
    def long_term(self) -> Term:
        return Term(LONG_SUFFIX, timedelta(hours=self.long_interval), self.long_count)


def _within(value: int, bounds: tuple[int, int]) -> int:
    return min(max(value, bounds[0]), bounds[1])


#: Where :func:`backups_root` answers when redirected; only
#: :func:`use_backups_root` sets it.
_root: Path | None = None


def use_backups_root(root: Path | None) -> None:
    """Point every later :func:`backups_root` call at ``root``; ``None`` puts
    the platform's back. For tests, which must neither list nor write the
    developer's own backups."""
    global _root
    _root = root


def backups_root() -> Path:
    """The folder backups are kept in, beside the projects folder: a folder
    per project, made with its first backup."""
    return _root if _root is not None else data_dir() / "backups"


def backup_folder(name: str) -> Path:
    """Where the backups of the project called ``name`` are kept."""
    return backups_root() / name


def stamp(now: datetime) -> str:
    """The time part of a backup's name, for one taken at ``now``."""
    return now.strftime(STAMP_FORMAT)


@dataclass(frozen=True)
class Backup:
    path: Path
    taken: datetime


def backups(folder: Path, suffix: str) -> list[Backup]:
    """The backups in ``folder`` of the term whose names end in ``suffix``,
    oldest first, by the time in the name and then its count; none when it
    is not there. A file not named as one, a half-written one among them, is
    not one."""
    if not folder.is_dir():
        return []
    named = re.compile(f"^({_STAMP})(?:_(\\d+))?{re.escape(suffix)}\\.zip$")
    found = [
        (Backup(entry, datetime.strptime(matched[1], STAMP_FORMAT)), matched[2])
        for entry in folder.iterdir()
        if (matched := named.match(entry.name)) and entry.is_file()
    ]
    found.sort(key=lambda one: (one[0].taken, int(one[1] or 1)))
    return [backup for backup, _ in found]


def contents(view: WorkspaceView) -> dict[str, bytes]:
    """What a backup of ``view`` holds, by its name in the zip: every file of
    the project folder but :data:`EXCLUDED`'s, then each pending change laid
    over, where the project keeps that file, new bytes replacing it and a
    ``None`` taking it away, and the bases as that save would leave them
    (:meth:`~shiny_egg.project.Project.base_changes`)."""
    project = view.project
    root = project.root
    found: dict[Path, bytes] = {}
    for directory, folders, files in os.walk(root):
        here = Path(directory)
        if here == root:
            folders[:] = [name for name in folders if name not in EXCLUDED]
        for name in files:
            path = here / name
            found[path.relative_to(root)] = path.read_bytes()
    for relative, data in view.changes.items():
        kept = project.kept(relative).relative_to(root)
        if data is None:
            found.pop(kept, None)
        else:
            found[kept] = data
    for where, data in project.base_changes(view.changes).items():
        if data is None:
            found.pop(where, None)
        else:
            found[where] = data
    return {
        f"{project.name}/{relative.as_posix()}": found[relative]
        for relative in sorted(found)
    }


def digest(held: Mapping[str, bytes], project: str) -> str:
    """A digest of ``held``'s names and bytes, which tells one backup's
    content from another's. The ``modified`` stamp of ``project``'s
    :data:`PROJECT_FILE` is left out: a Save of work already backed up
    changes nothing else."""
    stamped = f"{project}/{PROJECT_FILE}"
    hashed = hashlib.sha256()
    for name in sorted(held):
        encoded = name.encode("utf-8")
        data = held[name]
        if name == stamped:
            metadata = json.loads(data)
            del metadata["modified"]
            data = json.dumps(metadata, sort_keys=True).encode("utf-8")
        hashed.update(len(encoded).to_bytes(8, "little") + encoded)
        hashed.update(len(data).to_bytes(8, "little") + data)
    return hashed.hexdigest()


def digest_of(backup: Path) -> str | None:
    """The digest a backup's comment holds; ``None`` for a zip that does not
    hold one, which differs from any content."""
    try:
        with zipfile.ZipFile(backup) as opened:
            comment = opened.comment
    except zipfile.BadZipFile:
        return None
    if not comment.startswith(COMMENT_PREFIX):
        return None
    return comment[len(COMMENT_PREFIX) :].decode("ascii", "replace")


def write(
    folder: Path, now: datetime, suffix: str, held: Mapping[str, bytes], hashed: str
) -> Path:
    """Write ``held`` as the backup of the term ``suffix`` names taken at
    ``now`` in ``folder``, its digest ``hashed`` in its comment: to a
    temporary name, then renamed, so a half-written zip is never listed. A
    backup already of that name (the clock went back, or two in a second)
    is kept, and this one is named with the first count from 2 untaken."""
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{stamp(now)}{suffix}.zip"
    count = 1
    while (folder / name).exists():
        count += 1
        name = f"{stamp(now)}_{count}{suffix}.zip"
    temporary = folder / f".{name}.partial"
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as made:
        for entry, data in held.items():
            made.writestr(entry, data)
        made.comment = COMMENT_PREFIX + hashed.encode("ascii")
    return temporary.replace(folder / name)


def to_prune(held: Sequence[Backup], count: int) -> list[Path]:
    """Those of ``held``, oldest first, but the newest ``count``."""
    return [backup.path for backup in held[: max(len(held) - count, 0)]]


@dataclass(frozen=True)
class Taken:
    """What one asking did: the backup written, ``None`` when none was due,
    and how many old ones were deleted."""

    written: Path | None
    pruned: int


def take(view: WorkspaceView, now: datetime, term: Term, *, waits: bool) -> Taken:
    """Back ``view`` up at ``now`` in ``term`` unless its content's digest is
    that of the term's newest backup or, when ``term`` ``waits``, its
    interval has not passed since that one; after a backup written, delete
    all but the term's newest ``count``, the one written always kept: after
    the clock goes back its name sorts before older ones. The project is
    read only once the interval has passed. An ``OSError`` is the disk's,
    raised."""
    folder = backup_folder(view.project.name)
    found = backups(folder, term.suffix)
    newest = found[-1] if found else None
    if waits and newest is not None and now - newest.taken < term.interval:
        return Taken(None, 0)
    held = contents(view)
    hashed = digest(held, view.project.name)
    if newest is not None and digest_of(newest.path) == hashed:
        return Taken(None, 0)
    written = write(folder, now, term.suffix, held, hashed)
    others = [one for one in backups(folder, term.suffix) if one.path != written]
    old = to_prune(others, term.count - 1)
    for path in old:
        path.unlink()
    return Taken(written, len(old))
