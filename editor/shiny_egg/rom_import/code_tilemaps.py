"""The Tilemaps in code kind of the ROM import: the tile words of each run
:mod:`shiny_egg.code_tilemaps` declares, by entry.

**Found as the game finds them**: a run's start through the operand of the
code that reads it (:attr:`~shiny_egg.code_tilemaps.Declared.reader`), each
entry through its word of the offset table, itself found through its reader
(:attr:`~shiny_egg.code_tilemaps.Declared.offsets_reader`). An entry is read
as the game copies it, up to its ``$FFFF``, within what the 16-bit index
reaches and what the tilemap queue holds. A run whose readers' code is not
stock's is skipped by name, and its entries are the cartridge's.

**An entry's content is its records** (:func:`shiny_egg.code_tilemaps.decode`).
The model keeps each record's address and length, so an entry whose records
lay out otherwise than the stock cartridge's, or that does not decode, is
skipped by name and is the cartridge's.

**The plan** makes each entry's tile words the image's, an entry that ends
stock's putting back a project's edit, and writes through the model
(:func:`shiny_egg.code_tilemaps.set_words`).

Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping

from shiny_egg import code_tilemaps as model
from shiny_egg.code_tilemaps import CodeTilemapError, Declared, Record, by_label
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.foreign import CannotLocate, Range, Rom

WORD = model.WORD
#: The most bytes an entry may lay in the tilemap queue, from
#: ``!RAM_YI_Global_TilemapDMAQueueBuffer`` to the queue's end.
QUEUE_BYTES = 0x7FE

#: An entry's records, or why they cannot be read; a run's entries by label,
#: or why the run cannot be located; the runs by title.
type Entries = Mapping[str, tuple[Record, ...] | str]
type Content = Mapping[str, Entries | str]
#: What the plan stages: each run's entries' tile words, by title and label.
type Writes = Mapping[str, Mapping[str, tuple[int, ...]]]

_BY_TITLE = {declared.title: declared for declared in model.DECLARED}


def _read_run(rom: Rom, declared: Declared) -> tuple[Entries, list[Range]]:
    """``declared``'s entries in ``rom`` and the ranges read for them."""
    start = rom.target(declared.reader)
    table = rom.target(declared.offsets_reader)
    claims: list[Range] = [
        *rom.target_spans(declared.reader),
        *rom.target_spans(declared.offsets_reader),
    ]
    found: dict[str, tuple[Record, ...] | str] = {}
    for entry in declared.entries:
        word = table + entry.index * WORD
        try:
            offset = int.from_bytes(rom.read(word, WORD), "little")
            at, reach = rom.stream(start + offset)
        except CannotLocate as error:
            found[entry.label] = str(error)
            continue
        claims.append((rom.offset(word), rom.offset(word) + WORD))
        where = f"{entry.name} at ${start + offset:06X}"
        try:
            records, length = model.decode(reach[:QUEUE_BYTES], where)
        except CodeTilemapError as error:
            found[entry.label] = str(error)
            continue
        found[entry.label] = records
        claims.append((at, at + length))
    return found, claims


def _holdable(theirs: tuple[Record, ...] | str, stock: model.Tilemap) -> str | None:
    """Why the model cannot hold ``theirs`` in place of ``stock``, or
    ``None`` where it can."""
    if isinstance(theirs, str):
        return f"cannot be read: {theirs}"
    headers = tuple(record.header for record in theirs)
    if headers != stock.headers:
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
            found[entry.label] = tuple(w for record in theirs for w in record.words)
    return found, skipped


class CodeTilemapsKind:
    """The tilemaps the game keeps in code."""

    id = "code-tilemaps"
    title = "Tilemaps in code"

    def read(self, rom: Rom) -> Reading:
        content: dict[str, Entries | str] = {}
        claims: list[Range] = []
        for declared in model.DECLARED:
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
        for declared in model.DECLARED:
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
        for declared in model.DECLARED:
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
    cartridge's where it cannot be held."""
    assert not isinstance(stock, str)
    if isinstance(theirs, str):
        return stock
    found = {}
    for label, records in theirs.items():
        shipped = stock[label]
        held = (
            not isinstance(records, str)
            and not isinstance(shipped, str)
            and tuple(record.header for record in records)
            == tuple(record.header for record in shipped)
        )
        found[label] = records if held else shipped
    return found


CODE_TILEMAPS = CodeTilemapsKind()
