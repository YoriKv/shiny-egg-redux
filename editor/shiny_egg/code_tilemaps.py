"""Tilemaps the game keeps in code: runs of tile words inside a bank, not
files under ``assets/Tilemaps/``.

**A run is declared** (:class:`Declared`, :data:`DECLARED`): its table file
(a :class:`~shiny_egg.preview.SourceTable` the bank includes), its entries
by label (:class:`Entry`), the layer and tilemap address the game writes
them to, the group of the Tilemaps window that lists them, and the code the
ROM import finds them through. A second run is one more declaration.

**An entry is records** of the tilemap DMA queue
(``CODE_process_tilemap_dma_queue``), ended by ``$FFFF``: a VRAM word
address, a control word and, for a row or a column written out, its tile
words (:class:`Record`, :func:`records`, :func:`encoded`). The model holds
only those: a fill or a read from VRAM is refused, and so is a tile word of
``$FFFF``, which would end the game's copy.

**The document is the table file**, as the workspace reads it (the pattern
of ``MasterPalette.asm``, ``docs/editor/palettes.md``). An entry keeps its
records' addresses and control words, so its cells and its length: an edit
rewrites tile words in place with :func:`yi_tools.asm_data.rewritten`,
staged and recorded as one step (:func:`set_words`); what a project has
edited is the file's words against the stock file's (:func:`changed`).

**The Tilemap Editor edits an entry as a tilemap of its box**
(:func:`laid`): a row every :data:`SCREEN` words, as a layer's tilemap
lays it, so its cells are drawn and changed as a file's are;
:func:`unlaid` reads the tile words back for :func:`set_words`, refusing a
cell no record writes and a word the game's copy cannot hold.

``docs/editor/tilemaps.md`` "Tilemaps in code" is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from shiny_egg.preview import MINI_BATTLE_BANNERS as BANNERS_TABLE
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
#: The highest VRAM word address a record may name: the queue reads one
#: with bit 15 set as its end.
LAST_ADDRESS = 0x7FFF

#: The step an edit in the window records, and the ROM import's.
EDIT_STEP = "Edit {name}"
IMPORT_STEP = "Import Tilemaps in Code"


class CodeTilemapError(ValueError):
    """An entry that is not records the model holds, or an edit it
    refuses."""


@dataclass(frozen=True)
class Record:
    """One record of an entry: a row or a column of tile words written from
    VRAM word ``destination``."""

    destination: int
    control: int
    words: tuple[int, ...]

    @property
    def header(self) -> tuple[int, int]:
        return self.destination, self.control

    @property
    def addresses(self) -> tuple[int, ...]:
        """The VRAM word address each word is written to."""
        step = SCREEN if self.control & COLUMN else 1
        return tuple(self.destination + step * at for at in range(len(self.words)))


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
        if control & (FILL | READ):
            raise CodeTilemapError(
                f"{said} is a {'fill' if control & FILL else 'read'}, not tile words"
            )
        count = (control & COUNT) + 1
        if count % WORD:
            raise CodeTilemapError(f"{said} is {count} bytes, not whole words")
        start = at + 2 * WORD
        words = tuple(word(start + one * WORD) for one in range(count // WORD))
        if END in words:
            raise CodeTilemapError(f"{said} holds $FFFF, which ends the game's copy")
        found.append(Record(destination, control, words))
        at = start + count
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
class Entry:
    """One tilemap of a run: its label, how a person names it, what shows
    it, and its entry of the offset table the game picks it through."""

    label: str
    name: str
    purpose: str
    index: int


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
    #: The code that reads the run's start, and the offset table, each a
    #: 16-bit operand in its own bank; and how many entries that table has.
    reader: Site
    offsets_reader: Site
    offsets: int
    #: Whether BG3's high-priority words show over every other layer when
    #: they show (BGMODE's BG3 priority bit in mode 1), which the scenes'
    #: register rows may not say.
    bg3_on_top: bool = False

    @property
    def document(self) -> Path:
        return self.source.path


#: The mini-battles' result banners, which ``CODE_119305`` queues by
#: ``DATA_mini_battle_banner_offsets``: entry 2 is never read.
MINI_BATTLE_BANNERS = Declared(
    "Mini-battle result banners",
    BANNERS_TABLE,
    (
        Entry(
            "DATA_mini_battle_banner_you_win",
            "Banner: YOU WIN !",
            "the banner a mini-battle shows when Yoshi wins",
            0,
        ),
        Entry(
            "DATA_mini_battle_banner_you_lose",
            "Banner: YOU LOSE !",
            "the banner a mini-battle shows when the Bandit wins",
            1,
        ),
        Entry(
            "DATA_mini_battle_banner_player_1_wins",
            "Banner: PLAYER 1 WINS !",
            "the banner a two-player mini-battle shows when player 1 wins",
            3,
        ),
        Entry(
            "DATA_mini_battle_banner_player_2_wins",
            "Banner: PLAYER 2 WINS !",
            "the banner a two-player mini-battle shows when player 2 wins",
            4,
        ),
    ),
    "Mini-battles",
    3,
    0x3400,
    # The battles' init sets BG mode $09, BG3 in 8x8 tiles, over the load's
    # row's $41.
    8,
    Site("CODE_119305", 0x19, 2),
    Site("CODE_119305", 0x15, 2),
    5,
    # That mode $09 is mode 1 with BG3's priority bit: the banners' words
    # set theirs, so they show over the field.
    bg3_on_top=True,
)
#: Every run of tilemaps in code.
DECLARED: tuple[Declared, ...] = (MINI_BATTLE_BANNERS,)


@dataclass(frozen=True)
class Tilemap:
    """One entry as a document holds it."""

    entry: Entry
    #: Its first byte, from the run's.
    offset: int
    records: tuple[Record, ...]

    @property
    def words(self) -> tuple[int, ...]:
        """Its tile words, record by record."""
        return tuple(word for record in self.records for word in record.words)

    @property
    def headers(self) -> tuple[tuple[int, int], ...]:
        return tuple(record.header for record in self.records)

    @property
    def word_offsets(self) -> tuple[int, ...]:
        """Where each tile word is, from the run's first byte."""
        found = []
        at = self.offset
        for record in self.records:
            at += 2 * WORD
            found += [at + one * WORD for one in range(len(record.words))]
            at += len(record.words) * WORD
        return tuple(found)


def parse(declared: Declared, text: str) -> tuple[Tilemap, ...]:
    """``declared``'s entries in ``text``, its document's, in its order: each
    the bytes from its label to the next label of the run, or to the end."""
    where = declared.document.as_posix()
    try:
        run = declared.source.run(text, {})
    except asm_data.AsmDataError as error:
        raise CodeTilemapError(str(error)) from error
    starts = sorted({*run.labels.values(), len(run.data)})
    found = []
    for entry in declared.entries:
        start = run.labels.get(entry.label)
        if start is None:
            raise CodeTilemapError(f"{where} has no label {entry.label}")
        end = starts[starts.index(start) + 1]
        found.append(
            Tilemap(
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
    """How many of ``have``'s tile words differ from ``shipped``'s; a
    different layout is a :class:`CodeTilemapError`."""
    if have.headers != shipped.headers:
        raise CodeTilemapError(
            f"{have.entry.label}'s records are not the original game's: the "
            f"editor keeps each record's address and length"
        )
    return sum(a != b for a, b in zip(have.words, shipped.words, strict=True))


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


def cells(declared: Declared, tilemap: Tilemap) -> tuple[tuple[int, int], ...]:
    """Each tile word's cell, column and row of the layer's first 32 by 32
    screen; one outside it, or written twice, is a :class:`CodeTilemapError`."""
    found = []
    for record in tilemap.records:
        for address in record.addresses:
            at = address - declared.tilemap
            if not 0 <= at < SCREEN * SCREEN:
                raise CodeTilemapError(
                    f"{tilemap.entry.label} writes VRAM ${address:04X}, outside "
                    f"the first screen of its layer's tilemap at "
                    f"${declared.tilemap:04X}"
                )
            found.append((at % SCREEN, at // SCREEN))
    if len(set(found)) != len(found):
        raise CodeTilemapError(f"{tilemap.entry.label} writes a cell twice")
    return tuple(found)


def box(declared: Declared, tilemap: Tilemap) -> Box:
    """The rectangle of the cells ``tilemap`` writes."""
    found = cells(declared, tilemap)
    columns = [column for column, _ in found]
    rows = [row for _, row in found]
    left, top = min(columns), min(rows)
    return Box(left, top, max(columns) - left + 1, max(rows) - top + 1)


def grid(declared: Declared, tilemap: Tilemap) -> dict[tuple[int, int], int]:
    """Each cell of ``tilemap``'s :func:`box`, from its top left, it writes:
    the index of its word in :attr:`Tilemap.words`."""
    found = box(declared, tilemap)
    return {
        (column - found.left, row - found.top): index
        for index, (column, row) in enumerate(cells(declared, tilemap))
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
            _check_word(tilemap.entry, value)
        numbers.update(zip(tilemap.word_offsets, values, strict=True))
    return asm_data.rewritten(
        text,
        declared.source.start,
        declared.source.run_end,
        numbers,
        declared.document.as_posix(),
    )


def _check_word(entry: Entry, value: int) -> None:
    """Refuse ``value`` where ``entry`` cannot hold it as a tile word."""
    if not 0 <= value < END:
        raise CodeTilemapError(
            f"${value:X} is not a tile word {entry.name} can hold"
            + (": $FFFF ends the game's copy" if value == END else "")
        )


def laid(declared: Declared, tilemap: Tilemap) -> bytes:
    """``tilemap``'s tile words as a tilemap of its :func:`box`: a row
    every :data:`SCREEN` words from its top-left cell, as the layer's
    tilemap lays them, a cell no record writes 0."""
    found = box(declared, tilemap)
    data = bytearray(found.tall * SCREEN * WORD)
    for (column, row), index in grid(declared, tilemap).items():
        at = (row * SCREEN + column) * WORD
        data[at : at + WORD] = tilemap.words[index].to_bytes(WORD, "little")
    return bytes(data)


def unlaid(declared: Declared, tilemap: Tilemap, data: bytes) -> tuple[int, ...]:
    """The tile words ``data``, laid as :func:`laid` lays ``tilemap``, holds
    for it, in :attr:`Tilemap.words`' order. A cell no record writes that
    is not 0, or a word the entry cannot hold, is a
    :class:`CodeTilemapError` naming the cell."""
    found = box(declared, tilemap)
    written = grid(declared, tilemap)
    words = [0] * len(tilemap.words)
    for row in range(found.tall):
        for column in range(found.wide):
            at = (row * SCREEN + column) * WORD
            value = int.from_bytes(data[at : at + WORD], "little")
            index = written.get((column, row))
            if index is None:
                if value:
                    raise CodeTilemapError(
                        f"{tilemap.entry.name} has no tile at cell {column}, "
                        f"{row}: its records write none there"
                    )
                continue
            try:
                _check_word(tilemap.entry, value)
            except CodeTilemapError as error:
                raise CodeTilemapError(f"Cell {column}, {row}: {error}") from error
            words[index] = value
    return tuple(words)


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
