"""A session's own copy of a ROM and its MSU-1 data file, so no core holds
the build's own file open.

The core keeps the ``.msu`` beside the ROM it loads open for as long as it
has the ROM, and Windows neither replaces nor deletes a file another process
holds: a build would fail while the canvas or a test run is open. So a
session whose ROM has a data file beside it (:func:`yi_tools.msu.msu_path`)
loads the pair from a folder of its own under :data:`FOLDER`, in the ROM's
folder, made by :func:`hold` and removed by :meth:`Held.release`. A ROM with
no data file is loaded in place, and :func:`hold` makes nothing.

**A play session's folder holds the ROM's MSU-1 tracks too**, each linked
or copied (:mod:`shiny_egg.track_files`); the link is the session's to
remove once the core lets go. The canvas's session makes no sound, and a
missing track plays the chip's song, so it is given none.

**A folder is live while its lock is held.** Each one holds a lock file,
locked (an OS advisory lock) before the copies are made and until they are
removed; the OS lets go of a dead process's. Each :func:`hold` first sweeps
every folder whose lock it can take, which is one a session that died left.

**The copy of the data file is what a patch set shows of it.** The core
reads the file through a stream it seeks for each read, so bytes written in
place by the session (:meth:`Held.show`) are what the game's next read
returns, on Linux and on Windows, with no reload.

Only the core reads the copy. Everything else a session reads or keeps beside
its ROM -- the symbol files, the caches, the player -- stays the real ROM's.

Standard library only; runs in the worker's child.
"""

from __future__ import annotations

import os
import shutil
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from shiny_egg.track_files import link_or_copy, track_files
from yi_tools.file_lock import try_lock
from yi_tools.msu import msu_path

#: The folder in a ROM's folder the sessions' copies are kept in.
FOLDER = ".session-copies"
#: The lock file's name in a session's folder.
LOCK = "held.lock"


@dataclass
class Held:
    """A session's copy of a ROM and its data file: what the core loads."""

    #: The copy of the ROM, under the ROM's own name.
    rom: Path
    #: The session's folder, and its lock file's descriptor.
    folder: Path
    lock: int
    #: The data file as the build wrote it, which the bytes a patch set no
    #: longer patches are put back from.
    built: bytes
    #: The patches the copy of the data file shows, by offset into it.
    shown: dict[int, bytes] = field(default_factory=dict)
    #: The links to, or copies of, the ROM's track files beside the copy.
    tracks: tuple[Path, ...] = ()

    def show(self, patches: Mapping[int, bytes]) -> None:
        """The copy of the data file as the build wrote it with ``patches``
        (offset into the file to bytes) over it, written in place: the bytes
        the set shown before replaced are put back first. A patch past the
        file's end raises :class:`ValueError`: a part never grows."""
        if patches == self.shown:
            return
        for offset, data in patches.items():
            if offset + len(data) > len(self.built):
                raise ValueError(
                    f"a patch of {len(data):,} bytes at {offset:,} ends past the "
                    f"{len(self.built):,}-byte MSU-1 data file"
                )
        with msu_path(self.rom).open("r+b") as file:
            for offset, data in self.shown.items():
                file.seek(offset)
                file.write(self.built[offset : offset + len(data)])
            for offset, data in patches.items():
                file.seek(offset)
                file.write(data)
        self.shown = dict(patches)

    def release(self) -> None:
        """Remove the copies, then let go of the lock and the folder. Called
        once the core has let go of the data file."""
        for path in (self.rom, msu_path(self.rom), *self.tracks):
            path.unlink()
        os.close(self.lock)
        # A session opening meanwhile may be sweeping it too.
        shutil.rmtree(self.folder, ignore_errors=True)


def hold(rom: Path, tracks: bool = False) -> Held | None:
    """A copy of ``rom`` and its data file in a new folder of this session's
    own, after sweeping the folders of sessions that died, and with
    ``tracks`` its track files linked in
    (:func:`shiny_egg.track_files.link_or_copy`); ``None``
    for a ROM with no data file beside it, which is loaded in place."""
    data = msu_path(rom)
    if not data.is_file():
        return None
    root = rom.parent / FOLDER
    root.mkdir(exist_ok=True)
    _sweep(root)
    folder = root / uuid.uuid4().hex
    folder.mkdir()
    lock = os.open(folder / LOCK, os.O_RDWR | os.O_CREAT)
    if not try_lock(lock):
        raise RuntimeError(f"{folder / LOCK}, just made, is locked by another process")
    copy = folder / rom.name
    shutil.copyfile(rom, copy)
    built = data.read_bytes()
    msu_path(copy).write_bytes(built)
    linked = []
    if tracks:
        for number, path in track_files(rom).items():
            linked.append(copy.with_name(f"{copy.stem}-{number}.pcm"))
            link_or_copy(path, linked[-1])
    return Held(copy, folder, lock, built, tracks=tuple(linked))


def _sweep(root: Path) -> None:
    """Remove every folder in ``root`` whose lock this process can take: its
    session died. One without a lock file is one being made, or one whose
    session is releasing it; either way it is left."""
    for folder in root.iterdir():
        try:
            fd = os.open(folder / LOCK, os.O_RDWR)
        except OSError:
            continue
        try:
            dead = try_lock(fd)
        finally:
            os.close(fd)
        if dead:
            # Another session opening meanwhile may be sweeping it too.
            shutil.rmtree(folder, ignore_errors=True)
