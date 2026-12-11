"""Automatic backups of the open project: each one zip of the project as Save
would leave it.

A backup holds every file of the project folder but the disposable
``build/`` and ``build-tree/``, with the workspace's pending changes laid
over them, each under ``<project name>/``: unzipped into the projects folder
it is a project that opens. Backups are kept in :func:`backups_root`, a
folder per project, each named by the local time it was taken
(:data:`STAMP_FORMAT`), so their names sort by age. A backup is taken only
when its content differs from the last one's, told by a digest kept in the
zip's comment; after each, those older than the time kept are deleted, the
newest never.

The timer, the reading off the UI thread and the dialog are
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
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from shiny_egg.build import TREE_DIR
from shiny_egg.project import OUTPUT_DIR, PROJECT_FILE, data_dir
from shiny_egg.workspace import WorkspaceView

#: The project folder's top-level folders a backup leaves out: the build's,
#: made again by the next build.
EXCLUDED = frozenset({OUTPUT_DIR, TREE_DIR})

#: A backup's name without ``.zip``: the local time it was taken.
STAMP_FORMAT = "%Y-%m-%d_%H-%M-%S"
_BACKUP_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\.zip$")
#: What a backup's comment starts with, the content's digest after it.
COMMENT_PREFIX = b"shiny-egg-redux backup sha256="

#: The preferences' defaults and ranges, in minutes.
INTERVAL_DEFAULT = 5
INTERVAL_RANGE = (1, 60)
KEEP_DEFAULT = 60
KEEP_RANGE = (5, 1440)


@dataclass(frozen=True)
class Preferences:
    """Whether backups are taken, every how many minutes, and how many
    minutes one is kept."""

    enabled: bool = True
    interval: int = INTERVAL_DEFAULT
    keep: int = KEEP_DEFAULT

    @classmethod
    def read(cls, enabled: bool, interval: int, keep: int) -> Preferences:
        """The preferences from stored values, each number brought into its
        range: a store edited by hand may hold anything."""
        return cls(
            enabled, _within(interval, INTERVAL_RANGE), _within(keep, KEEP_RANGE)
        )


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
    """A backup's name, without ``.zip``, for one taken at ``now``."""
    return now.strftime(STAMP_FORMAT)


@dataclass(frozen=True)
class Backup:
    path: Path
    taken: datetime


def backups(folder: Path) -> list[Backup]:
    """The backups in ``folder``, oldest first; none when it is not there. A
    file not named as a backup, a half-written one among them, is not one."""
    if not folder.is_dir():
        return []
    found = [
        Backup(entry, datetime.strptime(entry.stem, STAMP_FORMAT))
        for entry in folder.iterdir()
        if _BACKUP_NAME.match(entry.name) and entry.is_file()
    ]
    return sorted(found, key=lambda backup: backup.taken)


def contents(view: WorkspaceView) -> dict[str, bytes]:
    """What a backup of ``view`` holds, by its name in the zip: every file of
    the project folder but :data:`EXCLUDED`'s, then each pending change laid
    over, where the project keeps that file, new bytes replacing it and a
    ``None`` taking it away."""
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


def write(folder: Path, now: datetime, held: Mapping[str, bytes], hashed: str) -> Path:
    """Write ``held`` as the backup taken at ``now`` in ``folder``, its
    digest ``hashed`` in its comment: to a temporary name, then renamed, so a
    half-written zip is never listed."""
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{stamp(now)}.zip"
    temporary = folder / f".{name}.partial"
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as made:
        for entry, data in held.items():
            made.writestr(entry, data)
        made.comment = COMMENT_PREFIX + hashed.encode("ascii")
    return temporary.replace(folder / name)


def to_prune(held: list[Backup], now: datetime, keep: timedelta) -> list[Path]:
    """Those of ``held``, oldest first, taken longer than ``keep`` before
    ``now``; never the newest."""
    if not held:
        return []
    newest = max(held, key=lambda backup: backup.taken)
    return [
        backup.path
        for backup in held
        if backup is not newest and backup.taken < now - keep
    ]


@dataclass(frozen=True)
class Taken:
    """What one tick did: the digest of the project's content, the backup
    written, ``None`` when the content was the last backup's, and how many
    old ones were deleted."""

    digest: str
    written: Path | None
    pruned: int


def take(
    view: WorkspaceView, now: datetime, keep: timedelta, last: str | None
) -> Taken:
    """Back ``view`` up at ``now`` unless its content's digest is ``last``,
    or with ``last`` unknown the newest backup's; then delete those older
    than ``keep``. An ``OSError`` is the disk's, raised."""
    folder = backup_folder(view.project.name)
    held = contents(view)
    hashed = digest(held, view.project.name)
    if last is None:
        found = backups(folder)
        last = digest_of(found[-1].path) if found else None
    if hashed == last:
        return Taken(hashed, None, 0)
    written = write(folder, now, held, hashed)
    pruned = to_prune(backups(folder), now, keep)
    for path in pruned:
        path.unlink()
    return Taken(hashed, written, len(pruned))
