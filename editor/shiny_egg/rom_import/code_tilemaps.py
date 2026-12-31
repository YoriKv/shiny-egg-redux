"""The Tilemaps in code kind of the ROM import: the tile words of each run
:mod:`shiny_egg.code_tilemaps` declares, by entry.

**Found as the game finds them** (:attr:`~shiny_egg.code_tilemaps.Declared.found`):
a run through the operands of the code that reads it, its entries through
its offset table, itself found through its reader
(:class:`~shiny_egg.code_tilemaps.OffsetTable`), or at their places in the
run (:class:`~shiny_egg.code_tilemaps.Readers`), whose readers must agree,
or through a table of pointers (:class:`~shiny_egg.code_tilemaps.Pointers`);
or an entry through its pointer in the tilemap DMA queue's table
(:class:`~shiny_egg.code_tilemaps.QueueEntry`). An entry of records is read
as the game copies it, up to its ``$FFFF``, within what the 16-bit index
reaches and what the tilemap queue holds. A run whose readers' code is not
stock's is skipped by name, and its entries are the cartridge's.

**An entry's content is its tile words and its records' headers**
(:class:`Held`; none for tables of words). The model keeps each record's
address and length, so an entry whose records lay out otherwise than the
stock cartridge's, or that does not decode, is skipped by name and is the
cartridge's.

**The plan** makes each entry's tile words the image's, an entry that ends
stock's putting back a project's edit, and writes through the model
(:func:`shiny_egg.code_tilemaps.set_words`).

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from shiny_egg import code_tilemaps as model
from shiny_egg.code_tilemap_runs import DECLARED
from shiny_egg.code_tilemaps import (
    CodeTilemapError,
    Declared,
    Entry,
    OffsetTable,
    Pointers,
    QueueEntry,
    Readers,
    by_label,
)
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.foreign import CannotLocate, Range, Rom
from yi_tools.sites import Site

WORD = model.WORD
#: The most bytes an entry may lay in the tilemap queue, from
#: ``!RAM_YI_Global_TilemapDMAQueueBuffer`` to the queue's end.
QUEUE_BYTES = 0x7FE
#: What reads the pointers of the tilemap DMA queue's table, and a pointer's
#: bytes.
QUEUE_TABLE = Site("CODE_prepare_tilemap_dma_queue", 0x05, 2)
POINTER = 3


@dataclass(frozen=True)
class Held:
    """An entry as an image holds it: its records' headers, none for one of
    tables, and its tile words."""

    headers: tuple[tuple[int, int], ...]
    words: tuple[int, ...]


#: An entry, or why it cannot be read; a run's entries by label, or why the
#: run cannot be located; the runs by title.
type Entries = Mapping[str, Held | str]
type Content = Mapping[str, Entries | str]
#: What the plan stages: each run's entries' tile words, by title and label.
type Writes = Mapping[str, Mapping[str, tuple[int, ...]]]

_BY_TITLE = {declared.title: declared for declared in DECLARED}


def _read_run(rom: Rom, declared: Declared) -> tuple[Entries, list[Range]]:
    """``declared``'s entries in ``rom`` and the ranges read for them."""
    match declared.found:
        case OffsetTable() as found:
            return _read_offsets(rom, declared, found)
        case QueueEntry(at):
            table = rom.target(QUEUE_TABLE)
            start = int.from_bytes(rom.read(table + at, POINTER), "little")
            (entry,) = declared.entries
            held, span = _read_records(rom, entry, start)
            pointer = rom.offset(table + at)
            return {entry.label: held}, [(pointer, pointer + POINTER), *span]
        case Readers(sites):
            first = rom.address(declared.source.start)
            start = rom.locate(
                ((site, rom.address(label) - first) for site, label in sites),
                declared.title,
            )
            claims = [span for site, _ in sites for span in rom.target_spans(site)]
            return _read_tables(
                rom, declared, lambda label: start + rom.address(label) - first, claims
            )
        case Pointers(reader, width, labels):
            table = rom.target(reader)
            data = rom.read(table, width * len(labels))
            bank = table & 0xFF0000 if width == WORD else 0
            places = {
                label: rom.offset(
                    bank | int.from_bytes(data[at * width : (at + 1) * width], "little")
                )
                for at, label in enumerate(labels)
            }
            span = (rom.offset(table), rom.offset(table) + len(data))
            return _read_tables(
                rom, declared, places.__getitem__, [*rom.target_spans(reader), span]
            )


def _read_offsets(
    rom: Rom, declared: Declared, table: OffsetTable
) -> tuple[Entries, list[Range]]:
    start = rom.target(table.reader)
    offsets = rom.target(table.offsets_reader)
    claims: list[Range] = [
        *rom.target_spans(table.reader),
        *rom.target_spans(table.offsets_reader),
    ]
    found: dict[str, Held | str] = {}
    for entry in declared.entries:
        word = offsets + table.labels.index(entry.label) * WORD
        try:
            offset = int.from_bytes(rom.read(word, WORD), "little")
            claim = (rom.offset(word), rom.offset(word) + WORD)
        except CannotLocate as error:
            found[entry.label] = str(error)
            continue
        found[entry.label], span = _read_records(rom, entry, start + offset)
        claims += [claim, *span]
    return found, claims


def _read_records(
    rom: Rom, entry: Entry, address: int
) -> tuple[Held | str, list[Range]]:
    """``entry``'s records at bus ``address``, and the range they are."""
    try:
        at, reach = rom.stream(address)
        records, length = model.decode(
            reach[:QUEUE_BYTES], f"{entry.name} at ${address:06X}"
        )
    except (CannotLocate, CodeTilemapError) as error:
        return str(error), []
    headers = tuple(record.header for record in records)
    words = tuple(word for record in records for word in record.words)
    return Held(headers, words), [(at, at + length)]


def _read_tables(
    rom: Rom, declared: Declared, place: Callable[[str], int], claims: list[Range]
) -> tuple[Entries, list[Range]]:
    """The entries of tables, each at the image offset ``place`` gives its
    label; ``claims`` is what was read to find them."""
    found: dict[str, Held | str] = {}
    for entry in declared.entries:
        words: list[int] = []
        for part in entry.parts:
            at = place(part.label) + part.first * WORD
            data = rom.image[at : at + part.count * WORD]
            words += [
                int.from_bytes(data[one : one + WORD], "little")
                for one in range(0, len(data), WORD)
            ]
            claims.append((at, at + len(data)))
        found[entry.label] = Held((), tuple(words))
    return found, claims


def _holdable(theirs: Held | str, stock: Held | model.Tilemap) -> str | None:
    """Why the model cannot hold ``theirs`` in place of ``stock``, or
    ``None`` where it can."""
    if isinstance(theirs, str):
        return f"cannot be read: {theirs}"
    if theirs.headers != stock.headers:
        return (
            "its records lay its tiles out otherwise than the original game's, "
            "and the editor keeps each record's address and length"
        )
    return None


def _target(
    declared: Declared, run: Entries | str, shipped: Mapping[str, model.Tilemap]
) -> tuple[dict[str, tuple[int, ...]], list[Item]]:
    """Each entry's tile words as the import leaves the project, by label:
    the image's, the cartridge's where ``run``, the image's, cannot be
    located or the entry cannot be held; and the entries skipped."""
    if isinstance(run, str):
        words = {entry.label: shipped[entry.label].words for entry in declared.entries}
        return words, [Item(declared.title, f"cannot locate: {run}")]
    found: dict[str, tuple[int, ...]] = {}
    skipped = []
    for entry in declared.entries:
        theirs = run[entry.label]
        reason = _holdable(theirs, shipped[entry.label])
        if reason is not None or isinstance(theirs, str):
            skipped.append(Item(entry.name, str(reason)))
            found[entry.label] = shipped[entry.label].words
        else:
            found[entry.label] = theirs.words
    return found, skipped


class CodeTilemapsKind:
    """The tilemaps the game keeps in code."""

    id = "code-tilemaps"
    title = "Tilemaps in code"

    def read(self, rom: Rom) -> Reading:
        content: dict[str, Entries | str] = {}
        claims: list[Range] = []
        for declared in DECLARED:
            try:
                entries, read = _read_run(rom, declared)
            except CannotLocate as error:
                content[declared.title] = str(error)
                continue
            content[declared.title] = entries
            claims += read
        return Reading(content, tuple(claims))

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        found: Content = theirs.content  # type: ignore[assignment]
        lands: list[Item] = []
        skipped: list[Item] = []
        replaces = []
        writes: dict[str, dict[str, tuple[int, ...]]] = {}
        for declared in DECLARED:
            have = by_label(model.read(declared, view))
            shipped = by_label(model.stock(declared, view.project))
            target, passed = _target(declared, found[declared.title], shipped)
            skipped += passed
            changes = {
                entry.label: target[entry.label]
                for entry in declared.entries
                if target[entry.label] != have[entry.label].words
            }
            lands += [
                Item(
                    entry.name,
                    PUT_BACK
                    if changes[entry.label] == shipped[entry.label].words
                    else "tiles changed",
                )
                for entry in declared.entries
                if entry.label in changes
            ]
            if changes:
                writes[declared.title] = changes
            # The project's own words the import overwrites.
            if view.holds(declared.document) and any(
                mine not in (held, final)
                for entry in declared.entries
                for mine, held, final in zip(
                    have[entry.label].words,
                    shipped[entry.label].words,
                    target[entry.label],
                    strict=True,
                )
            ):
                replaces.append(declared.document)
        return KindPlan(
            lands=tuple(lands),
            skipped=tuple(skipped),
            replaces=tuple(replaces),
            payload=writes,
        )

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        writes: Writes = plan.payload  # type: ignore[assignment]
        for title, words in writes.items():
            model.set_words(workspace, _BY_TITLE[title], words, model.IMPORT_STEP)

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        lines = []
        for declared in DECLARED:
            other = built[declared.title]  # type: ignore[index]
            if isinstance(other, str):
                lines.append(
                    f"{declared.title}: the built cartridge's cannot be located: "
                    f"{other}"
                )
                continue
            wanted = _wanted(theirs[declared.title], stock[declared.title])  # type: ignore[index]
            for entry in declared.entries:
                made = other[entry.label]
                if made != wanted[entry.label]:
                    lines.append(
                        f"{entry.name}: the built cartridge's differs from what "
                        f"the import made the project hold"
                    )
        return tuple(lines)


def _wanted(theirs: Entries | str, stock: Entries | str) -> Entries:
    """Each entry as the import leaves the project: the image's, the stock
    cartridge's where it cannot be held (:func:`_holdable`)."""
    assert not isinstance(stock, str)
    if isinstance(theirs, str):
        return stock
    found = {}
    for label, entry in theirs.items():
        shipped = stock[label]
        assert isinstance(shipped, Held)
        found[label] = entry if _holdable(entry, shipped) is None else shipped
    return found


CODE_TILEMAPS = CodeTilemapsKind()
