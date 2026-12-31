"""The Yoshi's ground tables kind of the ROM import: the four tables of
:data:`yi_tools.yoshi_modes.TABLES`, which every level reads.

**Found as the game finds them**, each through the operands of the SuperFX's
``IWT``\\ s that name it (:data:`READERS`), which must agree, in the bank an
``IBT`` puts back in the ROM bank register among them (:data:`BANK`).

**A table's content is its numbers.** One with a number outside its column's
limits is skipped by name and is the cartridge's; the others proceed.

The whole game's other settings are not this kind's: see
:mod:`shiny_egg.rom_import.yoshi_modes`.

Qt-free.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from shiny_egg import yoshi_modes as model
from shiny_egg.project_history import edit_files
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading
from shiny_egg.wording import and_list
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.foreign import Range, Rom, Site
from yi_tools.yoshi_modes import (
    GROUND_TYPES,
    TABLES,
    Table,
    Tables,
    YoshiModesError,
    checked_tables,
)

WORD = 2
STEP = "Import Yoshi's Ground Tables"

#: The ``IBT`` of the tables' bank.
BANK = Site("CODE_0B9F6C", 0x00, 1)
#: Each table's ``IWT``\\ s, by :attr:`~yi_tools.yoshi_modes.Table.id`: Super
#: Baby Mario's, the Car's and Yoshi's.
READERS: dict[str, tuple[Site, ...]] = {
    table: tuple(Site(label, offset, WORD, BANK) for label, offset in sites)
    for table, sites in {
        "max_speed": (
            ("CODE_0B9E58", 0x11),
            ("CODE_0B9EAA", 0x0E),
            ("CODE_0BC4CB", 0x00),
            ("CODE_0BC4FA", 0x08),
            ("CODE_0BE236", 0x11),
            ("CODE_0BE28F", 0x0E),
        ),
        "acceleration": (
            ("CODE_0B9E99", 0x00),
            ("CODE_0BC4E9", 0x00),
            ("CODE_0BE27E", 0x00),
        ),
        "coast_speed": (
            ("CODE_0B9ED6", 0x12),
            ("CODE_0BC520", 0x12),
            ("CODE_0BE2C4", 0x12),
        ),
        "friction": (
            ("CODE_0B9EFB", 0x00),
            ("CODE_0BC545", 0x00),
            ("CODE_0BE2E9", 0x00),
        ),
    }.items()
}


class GroundTablesKind:
    """The ground tables."""

    id = "yoshi-ground"
    title = "Yoshi's ground tables"

    def read(self, rom: Rom) -> Reading:
        content = []
        claims: list[Range] = []
        for table in TABLES:
            sites = READERS[table.id]
            at = rom.locate(((site, 0) for site in sites), table.label)
            data = rom.image[at : at + WORD * table.cells]
            content.append(
                tuple(
                    int.from_bytes(data[one : one + WORD], "little", signed=True)
                    for one in range(0, WORD * table.cells, WORD)
                )
            )
            claims.append((at, at + len(data)))
            for site in sites:
                claims += rom.target_spans(site)
        return Reading(tuple(content), tuple(claims))

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        try:
            have = model.read_game(view).tables
        except YoshiModesError as error:
            return KindPlan(problems=(str(error),))
        cartridge: Tables = stock.content  # type: ignore[assignment]
        target, skipped = _wanted(theirs.content, cartridge)  # type: ignore[arg-type]
        lands, replaces = [], []
        for table, mine, held, final in zip(
            TABLES, have, cartridge, target, strict=True
        ):
            if mine == final:
                continue
            said = PUT_BACK if final == held else _changed(table, mine, final)
            lands.append(Item(table.name, said))
            if mine != held:
                replaces.append(Path(table.file))
        return KindPlan(
            lands=tuple(lands),
            skipped=skipped,
            replaces=tuple(replaces),
            payload=target,
        )

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        game = replace(model.read_game(workspace), tables=plan.payload)
        if written := model.with_game(workspace, game):
            edit_files(workspace, written, STEP)

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        wanted, _ = _wanted(theirs, stock)  # type: ignore[arg-type]
        return tuple(
            f"{table.name}: the built cartridge has other numbers"
            for table, one, other in zip(TABLES, wanted, built, strict=True)  # type: ignore[call-overload]
            if one != other
        )


def _wanted(theirs: Tables, stock: Tables) -> tuple[Tables, tuple[Item, ...]]:
    """The tables as the import leaves the project: the image's, and the
    stock cartridge's for one the model refuses, with a line for each."""
    wanted, skipped = stock, []
    for at, (table, numbers) in enumerate(zip(TABLES, theirs, strict=True)):
        given = (*wanted[:at], numbers, *wanted[at + 1 :])
        try:
            wanted = checked_tables(given)
        except YoshiModesError as error:
            skipped.append(Item(table.name, str(error)))
    return wanted, tuple(skipped)


def _changed(table: Table, mine: tuple[int, ...], final: tuple[int, ...]) -> str:
    """The ground types whose numbers change."""
    row = table.cells // table.types
    names = [
        GROUND_TYPES[ground]
        for ground in range(table.types)
        if mine[ground * row :][:row] != final[ground * row :][:row]
    ]
    return f"changed on {and_list(names)} ground"


GROUND_TABLES = GroundTablesKind()
