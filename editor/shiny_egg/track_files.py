"""The MSU-1 track files beside a ROM, ``<stem>-<n>.pcm``
(:func:`yi_tools.msu_music.pcm_path`), and putting one beside another ROM:
a hard link where the filesystem allows, a copy otherwise. A track is about
10 MB a minute; the build replaces, renames and removes its own file while
an emulator plays a link to it, on Linux and on Windows
(``docs/editor/emulator-worker.md``).

Standard library only, with :mod:`yi_tools`: the worker's child reads it.
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from yi_tools.msu_music import glob_escape

_TRACK = re.compile(r"-(\d+)\.pcm")


def track_files(rom: Path) -> dict[int, Path]:
    """The MSU-1 track files beside ``rom``, ``<stem>-<n>.pcm``, by number."""
    found = {}
    for path in rom.parent.glob(f"{glob_escape(rom.stem)}-*.pcm"):
        named = _TRACK.fullmatch(path.name[len(rom.stem) :])
        if named:
            found[int(named[1])] = path
    return dict(sorted(found.items()))


def link_or_copy(source: Path, destination: Path) -> None:
    """A hard link to ``source`` at ``destination``, or a copy, its
    modification time kept, where the filesystem makes none."""
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)
