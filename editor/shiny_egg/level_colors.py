"""The palette catalogue as the workspace has it, and the current level as
the windows beside the canvas read it: what Project > Graphics and
Project > Tilemaps draw a file's colors from and filter their lists by.

:class:`WorkspaceColors` is the palette source files as the workspace reads
them, the edits staged included, read again only when one changed;
:class:`EditedColors` is them beside the stock colors, for the windows that
edit them.
:class:`LevelCurrent` is the current tab's level: its number, its header's
fields as its document holds them (unsaved edits included), its world, its
graphics and tilemaps settings as the workspace holds them, and its CGRAM,
each color the blob's where it is traced, so a staged color edit shows.
:mod:`shiny_egg.ui.level_current` reads it off the pane.

Qt-free.
"""

from __future__ import annotations

import struct
from collections.abc import Iterable
from dataclasses import dataclass

from shiny_egg import palette_map, palettes
from shiny_egg.graphics_png import Color
from shiny_egg.palette_map import SOURCES, PaletteTables
from shiny_egg.palettes import DOCUMENT
from shiny_egg.workspace import Workspace

#: Said over a window's drawing when the palette sources cannot be read.
UNCOLORED = (
    "The project's colors cannot be read ({reason}): the level shows its "
    "colors as last drawn."
)


class WorkspaceColors:
    """The palette catalogue's tables, the blob and its families, as the
    workspace reads :data:`~shiny_egg.palette_map.SOURCES`; empty, and
    :attr:`problem` saying why, where they cannot be read."""

    def __init__(self) -> None:
        self._sources: tuple[bytes, ...] | None = None
        #: What the tables and families were read from: the sources besides
        #: the blob's, and the blob's labels.
        self._layout: tuple[object, ...] | None = None
        self.tables: PaletteTables | None = None
        self.blob = b""
        self.families: tuple[palettes.Family, ...] = ()
        self.problem = ""

    def forget(self) -> None:
        """Read the sources again at the next :meth:`read`, whatever they
        hold: for another workspace."""
        self._sources = self._layout = None

    def read(self, workspace: Workspace) -> bool:
        """Read the sources from ``workspace``, again only where one
        changed, and the tables only where more than a color did; whether
        one had."""
        read_file = workspace.read_file
        sources = tuple(read_file(path) for path in SOURCES)
        if sources == self._sources:
            return False
        self._sources = sources
        try:
            run = palettes.blob_run(sources[-1].decode("utf-8"))
            layout = (*sources[:-1], run.labels)
            if layout != self._layout:
                self.tables = palette_map.read_tables(read_file)
                self.families = palettes.catalogue(self.tables)
                self._layout = layout
            self._take(run.data)
        except ValueError as error:
            self.tables, self.blob, self.families = None, b"", ()
            self._layout = None
            self.problem = str(error)
        else:
            self.problem = ""
        return True

    def _take(self, blob: bytes) -> None:
        """Hold ``blob``, the one read."""
        self.blob = blob

    @property
    def note(self) -> str:
        """The line a window shows about :attr:`problem`; empty without
        one."""
        return UNCOLORED.format(reason=self.problem) if self.problem else ""


class EditedColors(WorkspaceColors):
    """:class:`WorkspaceColors` beside the stock blob, and what the project
    changed of it."""

    def __init__(self) -> None:
        super().__init__()
        self.stock = b""
        self.edited: dict[int, int] = {}

    def enter(self, workspace: Workspace) -> None:
        """Hold ``workspace``'s stock colors, and read its own at the next
        :meth:`read`."""
        self.forget()
        self.stock = palettes.blob(workspace.project.stock(DOCUMENT).decode("utf-8"))

    def _take(self, blob: bytes) -> None:
        self.edited = palettes.changed(blob, self.stock)
        super()._take(blob)

    def reverted(self, offsets: Iterable[int]) -> dict[int, int]:
        """The edits that put the colors at ``offsets`` back to stock, those
        changed alone."""
        return {
            offset: palette_map.word(self.stock, offset)
            for offset in offsets
            if offset in self.edited
        }


@dataclass(frozen=True)
class LevelCurrent:
    """The current level, the currently open one: the level in the pane's
    current tab. Its number, the heading its colors are listed under, its
    header's fields, its world, its CGRAM's 256 words and
    each word's blob offset (``None`` for one with no source), both
    ``None`` before its picture is captured, and the graphics and tilemaps
    settings a load of it lays over its header's files
    (:func:`shiny_egg.level_settings.loaded_graphics`,
    :func:`~shiny_egg.level_settings.loaded_tilemaps`), ``None`` for none."""

    level: int
    heading: str
    fields: tuple[int, ...]
    world: int
    words: tuple[int, ...] | None
    offsets: tuple[int | None, ...] | None
    graphics: tuple[int | None, ...] | None
    tilemaps: tuple[int | None, ...] | None = None

    @property
    def cgram(self) -> bytes | None:
        """:attr:`words` as CGRAM's 512 bytes."""
        if self.words is None:
            return None
        return struct.pack(f"<{len(self.words)}H", *self.words)

    @property
    def with_offsets(self) -> tuple[bytes, tuple[int | None, ...]] | None:
        """:attr:`cgram` and :attr:`offsets`, or ``None`` before the capture."""
        if self.words is None or self.offsets is None:
            return None
        return struct.pack(f"<{len(self.words)}H", *self.words), self.offsets

    @property
    def colors(self) -> tuple[Color, ...] | None:
        """:attr:`words` as 8-bit colors."""
        if self.words is None:
            return None
        return tuple(palettes.rgb(word) for word in self.words)

    @property
    def scene_key(
        self,
    ) -> tuple[
        int,
        tuple[int, ...],
        int,
        tuple[int | None, ...] | None,
        tuple[int | None, ...] | None,
    ]:
        """Its number, fields, world, graphics setting and tilemaps setting,
        as :func:`shiny_egg.tilemaps.scenes` takes the current level."""
        return self.level, self.fields, self.world, self.graphics, self.tilemaps


def current_colors(
    current: LevelCurrent | None,
) -> tuple[str, tuple[Color, ...], tuple[int | None, ...]] | None:
    """The current level's heading, colors and their blob offsets, or
    ``None`` with no current level or its colors not yet captured."""
    if current is None or current.words is None:
        return None
    return current.heading, current.colors, current.offsets
