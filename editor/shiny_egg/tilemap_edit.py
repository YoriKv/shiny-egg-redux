"""A tilemap file's bytes as cells, and the editor window's open tilemap
document: the files it holds apart from the workspace, and its own undo
history over them.

A file is stored decompressed. :class:`CellCodec` is how its bytes are
cells, the one place that knows: a word a cell, a 32 by 32 screen after
another (:func:`shiny_egg.tilemaps.cell_index`); or, for a Mode 7 map, a
byte a cell, row by row. Everything above it -- the picture, the tools,
the stamps, Save -- works in cell values. :class:`TilemapDocument` holds
each open file's base, as the workspace read it, and its buffer, as edited;
an edit changes only the buffer and is a step of the document's own -- not
on the workspace's history: a page holds the bytes of every file the
window has edited and the view and selection it was made under
(:class:`~shiny_egg.history.PagedHistory`), and an undo or a redo puts each
buffer back the same way, its steps ticked by the clock the window's
pixel history shares. The window's Save stages and writes the buffers.

``docs/editor/tilemap-editor.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from shiny_egg.history import Clock, PagedHistory
from shiny_egg.mode7 import PLANE
from shiny_egg.tilemap_stamps import Cell
from shiny_egg.tilemaps import SCREEN, Shown, cell_index

#: A tilemap word's bytes, and a Mode 7 cell's.
WORD = 2
BYTE = 1


@dataclass(frozen=True)
class CellCodec:
    """How a file ``size`` cells wide and tall holds its cells: ``width``
    bytes a cell, :data:`WORD` (little-endian, a screen after another) or
    :data:`BYTE` (row by row, a Mode 7 map). ``stride`` is the cells a row
    of the plane VRAM lays it in: a Mode 7 map's rows lie
    :data:`~shiny_egg.mode7.PLANE` cells apart there."""

    size: tuple[int, int]
    width: int = WORD

    @classmethod
    def of(cls, shown: Shown) -> CellCodec:
        """The codec of the file ``shown`` draws."""
        return cls(shown.size, BYTE if shown.mode == 7 else WORD)

    @property
    def mode7(self) -> bool:
        return self.width == BYTE

    def offset(self, cell: Cell) -> int:
        """Where ``cell``'s bytes start in the file."""
        if self.mode7:
            wide, tall = self.size
            column, row = cell
            if not (0 <= column < wide and 0 <= row < tall):
                raise ValueError(f"no cell {column}, {row} in a {wide} by {tall} map")
            return row * wide + column
        return cell_index(self.size, *cell) * WORD

    def vram_offset(self, cell: Cell) -> int:
        """Where ``cell``'s bytes start in VRAM, from the file's address: a
        Mode 7 cell is the low byte of a word of the plane."""
        if self.mode7:
            column, row = cell
            return (row * PLANE + column) * WORD
        return self.offset(cell)

    def cell(self, index: int) -> Cell:
        """The cell the ``index``-th cell of the file is drawn at."""
        if self.mode7:
            row, column = divmod(index, self.size[0])
            return column, row
        return cell_of(self.size, index)

    def value(self, data: bytes, cell: Cell) -> int:
        """``cell``'s value in ``data``: its word, or its byte."""
        at = self.offset(cell)
        return int.from_bytes(data[at : at + self.width], "little")

    def written(self, data: bytes, values: Mapping[Cell, int]) -> bytes:
        """``data`` with each cell of ``values`` holding its value."""
        changed = bytearray(data)
        for cell, value in values.items():
            at = self.offset(cell)
            changed[at : at + self.width] = value.to_bytes(self.width, "little")
        return bytes(changed)

    def differing(self, before: bytes, after: bytes) -> dict[Cell, int]:
        """The drawn cells whose value ``after`` changes from ``before``,
        with the value ``after`` holds."""
        if len(before) != len(after):
            raise ValueError(f"{len(before)} bytes against {len(after)}")
        wide, tall = self.size
        width = self.width
        drawn = min(len(after) // width, wide * tall)
        found = {}
        if wide < SCREEN and not self.mode7:
            # A box narrower than a screen, as a tilemap in code is laid: its
            # rows are a screen's apart, the words between them no cell's.
            cells = ((column, row) for row in range(tall) for column in range(wide))
        else:
            cells = (self.cell(index) for index in range(drawn))
        for cell in cells:
            at = self.offset(cell)
            if before[at : at + width] != after[at : at + width]:
                found[cell] = int.from_bytes(after[at : at + width], "little")
        return found


def cell_of(size: tuple[int, int], index: int) -> Cell:
    """The cell word ``index`` of a file ``size`` cells wide and tall is
    drawn at: :func:`cell_index`'s inverse."""
    wide, _ = size
    across = max(wide // SCREEN, 1)
    screen, within = divmod(index, SCREEN * SCREEN)
    down, column = divmod(within, SCREEN)
    return screen % across * SCREEN + column, screen // across * SCREEN + down


type Files = Mapping[Path, bytes]


class Underneath(NamedTuple):
    """What :meth:`TilemapDocument.underneath` found: the files read again,
    having no unsaved edits; the files whose unsaved edits were kept over a
    new base; and whether the history started over."""

    read: tuple[Path, ...]
    kept: tuple[Path, ...]
    started_over: bool


class TilemapDocument[S]:
    """The editor window's open tilemaps: each open file's **base**, the
    bytes the workspace read for it as last read or saved here, and its
    **buffer**, the bytes edited; and the window's undo history over the
    buffers -- pages of the files edited, by path, each with the selection
    ``S`` it stood under, the layer on view and the cells selected.

    A file is unsaved while its buffer differs from its base: undoing back
    to the saved bytes is clean again. ``clock`` ticks its steps, one of
    its own when not given; starting over keeps it."""

    def __init__(self, selection: S, clock: Clock | None = None) -> None:
        self._empty = selection
        self._clock = Clock() if clock is None else clock
        self._base: dict[Path, bytes] = {}
        self._buffer: dict[Path, bytes] = {}
        self.clear()

    def clear(self) -> None:
        """Start the history over: nothing to undo or redo. The buffers
        stay as they are."""
        self._pages: PagedHistory[Files, S] = PagedHistory({}, self._empty, self._clock)
        #: The files a step of the history holds.
        self._edited: set[Path] = set()

    @property
    def can_undo(self) -> bool:
        return self._pages.can_undo

    @property
    def can_redo(self) -> bool:
        return self._pages.can_redo

    @property
    def held(self) -> S:
        """The selection the present carries: the one its step was made
        under, or the one it was last left with."""
        return self._pages.page.selection

    @property
    def undo_label(self) -> str:
        return self._pages.undo_label

    @property
    def redo_label(self) -> str:
        return self._pages.redo_label

    @property
    def undo_at(self) -> int | None:
        return self._pages.undo_at

    @property
    def redo_at(self) -> int | None:
        return self._pages.redo_at

    @property
    def paths(self) -> tuple[Path, ...]:
        """The open files, in the order they were opened."""
        return tuple(self._base)

    @property
    def unsaved(self) -> tuple[Path, ...]:
        """The open files whose buffer differs from their base."""
        return tuple(
            path for path, base in self._base.items() if self._buffer[path] != base
        )

    def read(self, path: Path) -> bytes:
        """The open file at ``path`` as edited."""
        return self._buffer[path]

    def open(self, path: Path, data: bytes) -> None:
        """Hold the file at ``path``, read as ``data``; one already open
        keeps its edits."""
        if path not in self._base:
            self._base[path] = self._buffer[path] = data

    def close(self, path: Path) -> bool:
        """Hold the file at ``path`` no longer, its edits dropped. ``True``
        where the history held steps of it, and started over."""
        del self._base[path], self._buffer[path]
        if path not in self._edited:
            return False
        self.clear()
        return True

    def saved(self, path: Path) -> None:
        """The file at ``path`` was saved as its buffer: that is its base."""
        self._base[path] = self._buffer[path]

    def discard(self, paths: Iterable[Path]) -> bool:
        """Each file of ``paths`` put back to its base. ``True`` where the
        history held steps of one, and started over."""
        paths = set(paths)
        for path in paths:
            self._buffer[path] = self._base[path]
        if not paths & self._edited:
            return False
        self.clear()
        return True

    def commit(self, path: Path, data: bytes, label: str, held: S) -> bool:
        """Make ``data`` the buffer of the file at ``path`` as the step
        ``label``, made under ``held``; none, and ``False``, when it already
        holds it."""
        before = self._buffer[path]
        if len(data) != len(before):
            raise ValueError(f"{path} is {len(before)} bytes; an edit made {len(data)}")
        if data == before:
            return False
        base = {**self._pages.page.document, path: before}
        self._buffer[path] = data
        self._edited.add(path)
        return self._pages.step({**base, path: data}, label, held, held, base)

    def walk(self, back: bool, held: S) -> tuple[str, S, tuple[Path, ...]] | None:
        """Undo (``back``) or redo, the present first amended to carry
        ``held``: each buffer the page stepped onto holds otherwise put
        back. The label crossed, the selection to restore and the files put
        back, or ``None`` with no step."""
        label = self._pages.walk(back, held)
        if label is None:
            return None
        page = self._pages.page
        moved = []
        for path, data in page.document.items():
            if self._buffer[path] != data:
                self._buffer[path] = data
                moved.append(path)
        return label, page.selection, tuple(moved)

    def underneath(self, reads: Callable[[Path], bytes]) -> Underneath:
        """Compare each open file as ``reads`` has it now with its base. One
        that moved and has no unsaved edits is read again, the history
        started over where it held steps of it; one with unsaved edits keeps
        them over the new reading as its base."""
        read, kept = [], []
        for path, base in self._base.items():
            now = reads(path)
            if now == base:
                continue
            if self._buffer[path] == base:
                self._buffer[path] = now
                read.append(path)
            else:
                kept.append(path)
            self._base[path] = now
        started_over = not self._edited.isdisjoint(read)
        if started_over:
            self.clear()
        return Underneath(tuple(read), tuple(kept), started_over)
