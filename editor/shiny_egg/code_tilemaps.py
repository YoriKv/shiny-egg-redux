"""Tilemaps the game keeps in code: runs of tile words inside a bank, not
files under ``assets/Tilemaps/``.

**A run is declared** (:class:`Declared`;
:data:`shiny_egg.code_tilemap_runs.DECLARED` lists them): its table file (a
:class:`~shiny_egg.preview.SourceTable` the bank includes), its entries by
label (:class:`Entry`), the layer and tilemap address the game writes them
to, the group of the Tilemaps window that lists them, and the code the ROM
import finds them through. Another run is one more declaration.

**An entry is one of two forms.** *Records* of the tilemap DMA queue
(``CODE_process_tilemap_dma_queue``), ended by ``$FFFF``: a VRAM word
address, a control word and its tile words, a row or a column written out or
one word that fills one (:class:`Record`, :func:`records`,
:func:`encoded`). A read from VRAM is refused, and so is a tile word of
``$FFFF``, which would end the game's copy. Or *tables* of tile words with
no address, which code lays (:attr:`Entry.parts`): each :class:`Part` says
which words of a table go to which cells, and the palette bits the code ORs
into them. Words the screen never shows are in no part.

**A tile word may cover several cells** (a fill, a row laid again): its
cells hold one word (:func:`spread`), and where two words write one cell the
later shows, as the game writes them.

**The document is the table file**, as the workspace reads it (the pattern
of ``MasterPalette.asm``, ``docs/editor/palettes.md``). An entry keeps its
layout, so its cells and its length: an edit rewrites tile words in place
with :func:`yi_tools.asm_data.rewritten`, staged and recorded as one step
(:func:`set_words`); what a project has edited is the file's words against
the stock file's (:func:`changed`).

**The Tilemap Editor edits an entry as a tilemap of its box**
(:func:`laid`): a row every :data:`SCREEN` words, as a layer's tilemap
lays it, so its cells are drawn and changed as a file's are;
:func:`unlaid` reads the tile words back for :func:`set_words`, refusing a
cell the game writes none to, a word it cannot hold, a palette the code sets
and cells of one word that differ.

``docs/editor/tilemaps.md`` "Tilemaps in code" is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from shiny_egg.preview import SourceTable
from shiny_egg.project_history import record_files
from yi_tools import asm_data
from yi_tools.sites import Site

if TYPE_CHECKING:
    from shiny_egg.project import Project
    from shiny_egg.workspace import Reads, Workspace

WORD = 2
#: A tilemap's rows are this many words apart in VRAM.
SCREEN = 32
#: The word that ends an entry, and that no tile word may be.
END = 0xFFFF
#: The control word's bits: a column (else a row), a fill, a read from
#: VRAM, and the bytes less one.
COLUMN = 0x8000
FILL = 0x4000
READ = 0x2000
COUNT = 0x1FFF
#: A tile word's palette bits.
PALETTE = 0x1C00
#: The highest VRAM word address a record may name: the queue reads one
#: with bit 15 set as its end.
LAST_ADDRESS = 0x7FFF

#: The step an edit in the window records, and the ROM import's.
EDIT_STEP = "Edit {name}"
IMPORT_STEP = "Import Tilemaps in Code"


class CodeTilemapError(ValueError):
    """An entry that is not what the model holds, or an edit it refuses."""


@dataclass(frozen=True)
class Record:
    """One record of an entry: a row or a column written from VRAM word
    ``destination``, its tile words or, for a fill, the one it repeats."""

    destination: int
    control: int
    words: tuple[int, ...]

    @property
    def header(self) -> tuple[int, int]:
        return self.destination, self.control

    @property
    def places(self) -> tuple[tuple[int, ...], ...]:
        """The VRAM word addresses each word is written to."""
        step = SCREEN if self.control & COLUMN else 1
        count = ((self.control & COUNT) + 1) // WORD
        every = tuple(self.destination + step * at for at in range(count))
        return (every,) if self.control & FILL else tuple((one,) for one in every)


def decode(data: bytes, where: str) -> tuple[tuple[Record, ...], int]:
    """The records ``data`` starts with, read as the queue reads them up to
    the ``$FFFF`` that ends them, and the bytes they take, that word
    included. ``where`` names them in an error."""
    found: list[Record] = []
    at = 0

    def word(offset: int) -> int:
        if offset + WORD > len(data):
            raise CodeTilemapError(f"{where} ends before its $FFFF")
        return int.from_bytes(data[offset : offset + WORD], "little")

    while (destination := word(at)) != END:
        control = word(at + WORD)
        said = f"{where}, record {len(found) + 1}"
        if destination > LAST_ADDRESS:
            raise CodeTilemapError(
                f"{said} names VRAM ${destination:04X}, which ends the queue"
            )
        if control & READ:
            raise CodeTilemapError(f"{said} is a read, not tile words")
        count = (control & COUNT) + 1
        if count % WORD:
            raise CodeTilemapError(f"{said} is {count} bytes, not whole words")
        start = at + 2 * WORD
        held = 1 if control & FILL else count // WORD
        words = tuple(word(start + one * WORD) for one in range(held))
        if END in words:
            raise CodeTilemapError(f"{said} holds $FFFF, which ends the game's copy")
        found.append(Record(destination, control, words))
        at = start + held * WORD
    return tuple(found), at + WORD


def records(data: bytes, where: str) -> tuple[Record, ...]:
    """The records ``data`` is, ``$FFFF`` and nothing after it."""
    found, length = decode(data, where)
    if length != len(data):
        raise CodeTilemapError(
            f"{where} has {len(data) - length} bytes after its $FFFF"
        )
    return found


def encoded(found: Sequence[Record]) -> bytes:
    """``found`` as the bytes the queue reads, ``$FFFF`` last."""
    out = bytearray()
    for record in found:
        for value in (record.destination, record.control, *record.words):
            out += value.to_bytes(WORD, "little")
    return bytes(out + END.to_bytes(WORD, "little"))


@dataclass(frozen=True)
class Part:
    """A piece of a table of tile words that code lays: ``count`` words of
    the run's ``label`` from its word ``first`` on, in a row from each cell of
    ``cells``, a column and a row of the layer's tilemap."""

    label: str
    count: int
    cells: tuple[tuple[int, int], ...]
    first: int = 0
    #: The palette bits the code ORs into each word where the entry shows,
    #: which its words then keep as they are; ``None`` where it writes them
    #: as they are.
    added: int | None = None


@dataclass(frozen=True)
class Entry:
    """One tilemap of a run: its label, how a person names it, what shows
    it, and for one that is tables rather than records, their parts, in the
    order the code writes them."""

    #: For an entry of records, the label they start at; for one of parts,
    #: the first's, unless another entry has it.
    label: str
    name: str
    purpose: str
    parts: tuple[Part, ...] = ()


@dataclass(frozen=True)
class OffsetTable:
    """A run found through the code that reads its start, and its entries
    through a table of offsets from it, each a 16-bit operand in its own
    bank; ``labels`` is the entry each offset is for, ``None`` for one the
    game never reads."""

    reader: Site
    offsets_reader: Site
    labels: tuple[str | None, ...]


@dataclass(frozen=True)
class Readers:
    """A run found through the code that reads its tables, each site with the
    label its operand names: they must agree on where the run starts."""

    sites: tuple[tuple[Site, str], ...]


@dataclass(frozen=True)
class Pointers:
    """A run whose entries, each one table, are found through a table of
    pointers of ``width`` bytes, a 16-bit one in the table's own bank, itself
    found through the code that reads it; ``labels`` is what each points at."""

    reader: Site
    width: int
    labels: tuple[str, ...]


@dataclass(frozen=True)
class QueueEntry:
    """A run of one entry found through its place, byte ``at``, of the
    pointer table ``DATA_tilemap_dma_queue_pointers``."""

    at: int


@dataclass(frozen=True)
class Declared:
    """A run of tilemaps in code."""

    #: What the ROM import calls them.
    title: str
    source: SourceTable
    entries: tuple[Entry, ...]
    #: The group of the Tilemaps window's list, by its value
    #: (:class:`shiny_egg.tilemap_catalog.Group`). An entry shows on the
    #: scenes that name its label
    #: (:attr:`shiny_egg.tilemap_catalog.Scene.shows`).
    group: str
    layer: int
    #: The VRAM word address of the layer's tilemap.
    tilemap: int
    #: The layer's tile side in pixels when they show, which the scenes'
    #: register rows may not say.
    side: int
    #: How the ROM import finds the run in an image.
    found: OffsetTable | Readers | Pointers | QueueEntry
    #: Whether BG3's high-priority words show over every other layer when
    #: they show (BGMODE's BG3 priority bit in mode 1), which the scenes'
    #: register rows may not say.
    bg3_on_top: bool = False

    @property
    def document(self) -> Path:
        return self.source.path


@dataclass(frozen=True)
class Tilemap:
    """One entry as a document holds it."""

    entry: Entry
    #: Its tile words, record by record or part by part.
    words: tuple[int, ...]
    #: Where each is, from the run's first byte.
    word_offsets: tuple[int, ...]
    #: The VRAM word addresses each is written to, in the order the game
    #: writes them.
    places: tuple[tuple[int, ...], ...]
    #: The palette bits the code ORs into each, ``None`` for none.
    added: tuple[int | None, ...]
    #: Its records, none for an entry of parts.
    records: tuple[Record, ...] = ()

    @classmethod
    def of_records(
        cls, entry: Entry, offset: int, found: tuple[Record, ...]
    ) -> Tilemap:
        """``entry`` as the records ``found``, ``offset`` bytes into the run."""
        offsets = []
        at = offset
        for record in found:
            at += 2 * WORD
            offsets += [at + one * WORD for one in range(len(record.words))]
            at += len(record.words) * WORD
        words = tuple(word for record in found for word in record.words)
        places = tuple(place for record in found for place in record.places)
        return cls(entry, words, tuple(offsets), places, (None,) * len(words), found)

    @classmethod
    def of_parts(cls, entry: Entry, tilemap: int, run: asm_data.Run) -> Tilemap:
        """``entry``'s parts in ``run``, laid on the tilemap at VRAM word
        ``tilemap``."""
        offsets, places, added = [], [], []
        for part in entry.parts:
            start = run.labels.get(part.label)
            if start is None:
                raise CodeTilemapError(f"{entry.name} has no table {part.label}")
            for at in range(part.count):
                offsets.append(start + (part.first + at) * WORD)
                places.append(
                    tuple(
                        tilemap + row * SCREEN + column + at
                        for column, row in part.cells
                    )
                )
                added.append(part.added)
        if max(offsets) + WORD > len(run.data):
            raise CodeTilemapError(f"{entry.name} ends before its last word")
        words = tuple(
            int.from_bytes(run.data[at : at + WORD], "little") for at in offsets
        )
        return cls(entry, words, tuple(offsets), tuple(places), tuple(added))

    @property
    def headers(self) -> tuple[tuple[int, int], ...]:
        return tuple(record.header for record in self.records)

    @property
    def shown(self) -> tuple[int, ...]:
        """Each word as the game writes it to VRAM."""
        return tuple(
            word | (added or 0)
            for word, added in zip(self.words, self.added, strict=True)
        )

    @property
    def writes(self) -> dict[int, int]:
        """Each VRAM word address the entry writes: the index of the word
        that stays there, the last written."""
        return {
            address: index
            for index, places in enumerate(self.places)
            for address in places
        }


def parse(declared: Declared, text: str) -> tuple[Tilemap, ...]:
    """``declared``'s entries in ``text``, its document's, in its order: one
    of records the bytes from its label to the next label of the run, or to
    the end; one of parts its tables' words."""
    where = declared.document.as_posix()
    try:
        run = declared.source.run(text, {})
    except asm_data.AsmDataError as error:
        raise CodeTilemapError(str(error)) from error
    starts = sorted({*run.labels.values(), len(run.data)})
    found = []
    for entry in declared.entries:
        if entry.parts:
            found.append(Tilemap.of_parts(entry, declared.tilemap, run))
            continue
        start = run.labels.get(entry.label)
        if start is None:
            raise CodeTilemapError(f"{where} has no label {entry.label}")
        end = starts[starts.index(start) + 1]
        found.append(
            Tilemap.of_records(
                entry, start, records(run.data[start:end], f"{where}: {entry.label}")
            )
        )
    return tuple(found)


def read(declared: Declared, reads: Reads) -> tuple[Tilemap, ...]:
    """``declared``'s entries as ``reads`` gives the document, a staged edit
    included."""
    return parse(declared, reads.read_file(declared.document).decode("utf-8"))


def stock(declared: Declared, project: Project) -> tuple[Tilemap, ...]:
    """``declared``'s entries as the stock document has them."""
    return parse(declared, project.stock(declared.document).decode("utf-8"))


def by_label(found: Sequence[Tilemap]) -> dict[str, Tilemap]:
    return {one.entry.label: one for one in found}


def changed(have: Tilemap, shipped: Tilemap) -> int:
    """How many of ``have``'s cells show another word than ``shipped``'s; a
    different layout is a :class:`CodeTilemapError`."""
    if have.headers != shipped.headers:
        raise CodeTilemapError(
            f"{have.entry.label}'s records are not the original game's: the "
            f"editor keeps each record's address and length"
        )
    return sum(
        have.words[index] != shipped.words[index] for index in have.writes.values()
    )


# -- its cells ---------------------------------------------------------------


@dataclass(frozen=True)
class Box:
    """The cells an entry covers on its layer's tilemap, from its first:
    the left column, the top row, and how many wide and tall."""

    left: int
    top: int
    wide: int
    tall: int

    @property
    def size(self) -> tuple[int, int]:
        return self.wide, self.tall


def cells(declared: Declared, tilemap: Tilemap) -> dict[tuple[int, int], int]:
    """Each cell ``tilemap`` writes, column and row of the layer's first 32
    by 32 screen: the index of its word in :attr:`Tilemap.words`. A cell
    outside that screen, or a word no cell shows, is a
    :class:`CodeTilemapError`."""
    found = {}
    for address, index in tilemap.writes.items():
        at = address - declared.tilemap
        if not 0 <= at < SCREEN * SCREEN:
            raise CodeTilemapError(
                f"{tilemap.entry.label} writes VRAM ${address:04X}, outside "
                f"the first screen of its layer's tilemap at "
                f"${declared.tilemap:04X}"
            )
        found[at % SCREEN, at // SCREEN] = index
    hidden = set(range(len(tilemap.words))) - set(found.values())
    if hidden:
        raise CodeTilemapError(
            f"{tilemap.entry.label}'s word {min(hidden)} is written over everywhere"
        )
    return found


def box(declared: Declared, tilemap: Tilemap) -> Box:
    """The rectangle of the cells ``tilemap`` writes."""
    found = cells(declared, tilemap)
    columns = [column for column, _ in found]
    rows = [row for _, row in found]
    left, top = min(columns), min(rows)
    return Box(left, top, max(columns) - left + 1, max(rows) - top + 1)


def grid(declared: Declared, tilemap: Tilemap) -> dict[tuple[int, int], int]:
    """Each cell of ``tilemap``'s :func:`box`, from its top left, it writes:
    the index of its word in :attr:`Tilemap.words`; row by row."""
    found = box(declared, tilemap)
    return {
        (column - found.left, row - found.top): index
        for (column, row), index in sorted(
            cells(declared, tilemap).items(), key=lambda one: one[0][::-1]
        )
    }


@dataclass(frozen=True)
class InCode:
    """What a :class:`~shiny_egg.tilemap_catalog.TilemapFile` of a tilemap in
    code is: its run, its entry and the cells it covers, which an edit never
    moves."""

    declared: Declared
    entry: Entry
    box: Box

    @property
    def key(self) -> Path:
        """What the Tilemaps window keys it by: its document's path and its
        label, which is no file."""
        return self.declared.document / self.entry.label


# -- editing ---------------------------------------------------------------------


def written(declared: Declared, text: str, words: Mapping[str, Sequence[int]]) -> str:
    """``text``, ``declared``'s document, with each entry of ``words``, by
    label, holding those tile words in :attr:`Tilemap.words`' order; every
    other character stays. Every word is checked before any is written."""
    held = by_label(parse(declared, text))
    numbers: dict[int, int] = {}
    for name, values in words.items():
        tilemap = held.get(name)
        if tilemap is None:
            raise CodeTilemapError(f"{declared.title} has no entry {name}")
        if len(values) != len(tilemap.words):
            raise CodeTilemapError(
                f"{tilemap.entry.name} holds {len(tilemap.words)} tile words, "
                f"not {len(values)}"
            )
        for value in values:
            _check_word(tilemap, value)
        numbers.update(zip(tilemap.word_offsets, values, strict=True))
    return asm_data.rewritten(
        text,
        declared.source.start,
        declared.source.run_end,
        numbers,
        declared.document.as_posix(),
    )


def _check_word(tilemap: Tilemap, value: int) -> None:
    """Refuse ``value`` where ``tilemap`` cannot hold it as a tile word."""
    if tilemap.records and value == END:
        raise CodeTilemapError(
            f"${value:X} is not a tile word {tilemap.entry.name} can hold: $FFFF "
            f"ends the game's copy"
        )
    if not 0 <= value <= 0xFFFF:
        raise CodeTilemapError(
            f"${value:X} is not a tile word {tilemap.entry.name} can hold"
        )


def _word_at(data: bytes, cell: tuple[int, int]) -> int:
    at = (cell[1] * SCREEN + cell[0]) * WORD
    return int.from_bytes(data[at : at + WORD], "little")


def _with_words(data: bytes, words: Mapping[tuple[int, int], int]) -> bytes:
    changed = bytearray(data)
    for (column, row), word in words.items():
        at = (row * SCREEN + column) * WORD
        changed[at : at + WORD] = word.to_bytes(WORD, "little")
    return bytes(changed)


def laid(declared: Declared, tilemap: Tilemap) -> bytes:
    """``tilemap``'s tile words, as the game shows them, as a tilemap of its
    :func:`box`: a row every :data:`SCREEN` words from its top-left cell, as
    the layer's tilemap lays them, a cell the entry does not write 0."""
    shown = tilemap.shown
    return _with_words(
        bytes(box(declared, tilemap).tall * SCREEN * WORD),
        {cell: shown[index] for cell, index in grid(declared, tilemap).items()},
    )


def spread(declared: Declared, tilemap: Tilemap, before: bytes, data: bytes) -> bytes:
    """``data``, an edit of ``before``, both laid as :func:`laid` lays
    ``tilemap``, with every cell of a tile word the edit changed made that
    word: the topmost, leftmost cell changed says it."""
    by_word: dict[int, list[tuple[int, int]]] = {}
    for cell, index in grid(declared, tilemap).items():
        by_word.setdefault(index, []).append(cell)
    words = {}
    for held in by_word.values():
        moved = [c for c in held if _word_at(data, c) != _word_at(before, c)]
        if moved:
            words |= dict.fromkeys(held, _word_at(data, moved[0]))
    return _with_words(data, words)


def unlaid(declared: Declared, tilemap: Tilemap, data: bytes) -> tuple[int, ...]:
    """The tile words ``data``, laid as :func:`laid` lays ``tilemap``, holds
    for it, in :attr:`Tilemap.words`' order. A cell the entry does not write
    that is not 0, a word it cannot hold, a palette other than the one the
    code sets, or cells of one word that differ, is a
    :class:`CodeTilemapError` naming the cell."""
    found = box(declared, tilemap)
    written = grid(declared, tilemap)
    shown = tilemap.shown
    words: dict[int, int] = {}
    said: dict[int, tuple[int, int]] = {}
    for row in range(found.tall):
        for column in range(found.wide):
            value = _word_at(data, (column, row))
            index = written.get((column, row))
            if index is None:
                if value:
                    raise CodeTilemapError(
                        f"{tilemap.entry.name} has no tile at cell {column}, "
                        f"{row}: the game writes none there"
                    )
                continue
            try:
                _check_word(tilemap, value)
            except CodeTilemapError as error:
                raise CodeTilemapError(f"Cell {column}, {row}: {error}") from error
            if tilemap.added[index] is not None:
                if (value ^ shown[index]) & PALETTE:
                    raise CodeTilemapError(
                        f"Cell {column}, {row}: the game sets this tile's palette, "
                        f"so it stays palette {(shown[index] & PALETTE) >> 10}"
                    )
                value = value & ~PALETTE | tilemap.words[index] & PALETTE
            if words.setdefault(index, value) != value:
                first = said[index]
                raise CodeTilemapError(
                    f"Cells {first[0]}, {first[1]} and {column}, {row} are one "
                    f"tile of {tilemap.entry.name}: they cannot differ"
                )
            said.setdefault(index, (column, row))
    return tuple(words[index] for index in range(len(tilemap.words)))


def set_words(
    workspace: Workspace,
    declared: Declared,
    words: Mapping[str, Sequence[int]],
    label: str,
) -> None:
    """Stage :func:`written` as one step called ``label`` on the workspace's
    history; none when the document reads as it did."""
    before = workspace.read_file(declared.document)
    after = written(declared, before.decode("utf-8"), words).encode("utf-8")
    if after == before:
        return
    workspace.put(declared.document, after)
    record_files(workspace, {declared.document: before}, label)


def revert(workspace: Workspace, declared: Declared, labels: Sequence[str]) -> None:
    """Stage each entry of ``labels`` with the stock tile words, as Revert
    stages a stock file: with no step on the history."""
    before = workspace.read_file(declared.document)
    after = written(
        declared,
        before.decode("utf-8"),
        stock_words(declared, workspace.project, labels),
    ).encode("utf-8")
    if after != before:
        workspace.put(declared.document, after)


def stock_words(
    declared: Declared, project: Project, labels: Sequence[str]
) -> dict[str, tuple[int, ...]]:
    """The stock tile words of each entry of ``labels``."""
    shipped = by_label(stock(declared, project))
    return {name: shipped[name].words for name in labels}
