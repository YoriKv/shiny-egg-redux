"""Every level file of a workspace's project as Save would leave it, read
cheaply enough to be read again on every change.

A staged file is the workspace's, a saved one the overlay's, read again when
the project's inputs change, and a stock file is read once an extraction,
all at once. An object stream is parsed by ``DATA_object_property_table``
from the project's built ROM, read again when the ROM changes; until there
is one, it cannot be. The Rotating Doors' warps are read from the same ROM,
only once a level places the doors, and from the level settings for a level
whose doors have their own. :class:`~shiny_egg.uses.UseIndex` and
:mod:`shiny_egg.warps` read through this. ``docs/editor/search.md`` is the
design.

Qt-free.
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from shiny_egg.level_settings import every_loaded_doors
from shiny_egg.levels import (
    LEVEL_FOLDER,
    level_ids,
    read_objects,
    read_sprites,
    stock_folder,
)
from shiny_egg.objects import ScreenExit
from shiny_egg.stages import door_screens, exits_in, rom_door_warps, rom_properties
from shiny_egg.workspace import Workspace

#: Files read at once when the stock level files are read: one at a time
#: costs seconds where the disk is far.
READERS = 8


class ProjectLevels:
    """A workspace's level files as Save would leave them."""

    def __init__(self, workspace: Workspace) -> None:
        self._workspace = workspace
        #: Each held until the project's inputs change on disk.
        self._levels: tuple[int, ...] | None = None
        self._overlay: dict[str, bytes] | None = None
        #: The stock files by name, and the extraction they are of.
        self._stock: tuple[int, dict[str, bytes]] | None = None
        #: The property table, and the ROM's modification time it is of.
        self._properties: tuple[int | None, bytes | None] | None = None
        #: The Rotating Doors' warps, and the ROM's modification time they
        #: are of.
        self._door_warps: tuple[int | None, bytes | None] | None = None
        #: Each level's object stream and the property table it was read
        #: with, and the exits read from it.
        self._exits: dict[int, tuple[bytes, bytes, tuple[ScreenExit, ...]]] = {}
        #: Each level's sprite stream, and the screens it places the doors on.
        self._doors: dict[int, tuple[bytes, tuple[int, ...]]] = {}
        workspace.on_inputs_changed(self.relist)

    def levels(self) -> tuple[int, ...]:
        """The levels :func:`~shiny_egg.levels.level_ids` lists, ascending."""
        if self._levels is None:
            self._levels = level_ids(self._workspace.project)
        return self._levels

    def read(self, relative: Path) -> bytes:
        """An overlay file as Save would leave it, as
        :meth:`Workspace.read_file` reads it, the stock as of the last
        :meth:`check_stock`."""
        workspace = self._workspace
        if workspace.pending(relative):
            return workspace.read_file(relative)
        overlay = self._read_overlay()
        if relative.name in overlay:
            return overlay[relative.name]
        return self._stock[1][relative.name]

    def properties(self) -> bytes | None:
        """The property table of the project's built ROM; ``None`` while it
        is not built."""
        stamp = self._rom_stamp()
        if self._properties is None or self._properties[0] != stamp:
            self._properties = stamp, rom_properties(self._workspace.project)
        return self._properties[1]

    def door_warps(self) -> bytes | None:
        """The Rotating Doors' warp table of the project's built ROM
        (:data:`~shiny_egg.stages.DOOR_WARPS`); ``None`` while it is not
        built."""
        stamp = self._rom_stamp()
        if self._door_warps is None or self._door_warps[0] != stamp:
            self._door_warps = stamp, rom_door_warps(self._workspace.project)
        return self._door_warps[1]

    def own_door_warps(self) -> dict[int, bytes]:
        """The warps, as :meth:`door_warps` has them, of each level whose
        Rotating Doors have their own
        (:func:`~shiny_egg.level_settings.every_loaded_doors`), by level."""
        return every_loaded_doors(self._workspace)

    def _rom_stamp(self) -> int | None:
        rom = self._workspace.project.rom
        return rom.stat().st_mtime_ns if rom.is_file() else None

    def exits(self, level: int, properties: bytes) -> tuple[ScreenExit, ...]:
        """``level``'s screen exits, read with ``properties`` by
        :func:`~shiny_egg.stages.exits_in` and again only when its stream
        changes."""
        stream = read_objects(self.read, level)
        held = self._exits.get(level)
        if held is not None and held[0] == stream and held[1] == properties:
            return held[2]
        found = exits_in(stream, properties)
        self._exits[level] = (stream, properties, found)
        return found

    def doors(self, level: int) -> tuple[int, ...]:
        """The screens ``level``'s sprite file places the Rotating Doors on,
        read by :func:`~shiny_egg.stages.door_screens` and again only when
        its stream changes."""
        stream = read_sprites(self.read, level)
        held = self._doors.get(level)
        if held is not None and held[0] == stream:
            return held[1]
        found = door_screens(stream)
        self._doors[level] = (stream, found)
        return found

    def _read_overlay(self) -> dict[str, bytes]:
        """The project's own level files, by name."""
        if self._overlay is None:
            self._overlay = _read_all(self._workspace.project.overlay / LEVEL_FOLDER)
        return self._overlay

    def check_stock(self) -> None:
        """Hold the extracted level files, read again after another
        extraction: once before every pass over the levels, a stat."""
        project = self._workspace.project
        stamp = project.extracted()
        if self._stock is None or self._stock[0] != stamp:
            self._stock = stamp, _read_all(stock_folder(project))

    def relist(self) -> None:
        """What is on disk changed: a save, another set of features, or
        the levels listed. The levels and the overlay are read again."""
        self._levels = None
        self._overlay = None


def _read_all(folder: Path) -> dict[str, bytes]:
    """Every file in ``folder`` by name; none for no folder."""
    if not folder.is_dir():
        return {}
    with os.scandir(folder) as entries:
        paths = [Path(entry.path) for entry in entries if entry.is_file()]
    with ThreadPoolExecutor(READERS) as pool:
        read = pool.map(Path.read_bytes, paths)
        return {path.name: data for path, data in zip(paths, read, strict=True)}
