"""The Yoshi's whole-game numbers kind of the ROM import:
:data:`yi_tools.yoshi_modes.GAME_VALUES`, which every Yoshi mode shares.

**Each is read from the instruction that loads it**
(:func:`shiny_egg.rom_import.yoshi_modes.read_operands`), so none fails the
kind: one whose instruction the image rewrote, or outside its limits, is
skipped by name and is the cartridge's; the others proceed.

The ground tables, the whole game's too, are
:mod:`shiny_egg.rom_import.ground_tables`'. Each of the two kinds writes its
own part of the settings as the project then has them.

Qt-free.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from shiny_egg import yoshi_modes as model
from shiny_egg.project_history import edit_files
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading, overwritten
from shiny_egg.rom_import.yoshi_modes import Numbers, read_operands, taken
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.foreign import Rom
from yi_tools.yoshi_modes import GAME_FILE, GAME_VALUES, Unit, Value, YoshiModesError

STEP = "Import Yoshi's Whole-Game Numbers"


class YoshiGameKind:
    """The whole game's numbers."""

    id = "yoshi-game"
    title = "Yoshi's whole-game numbers"

    def read(self, rom: Rom) -> Reading:
        return Reading(*read_operands(rom, GAME_VALUES))

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        try:
            have = model.read_game(view).values
        except YoshiModesError as error:
            return KindPlan(problems=(str(error),))
        cartridge: Numbers = stock.content  # type: ignore[assignment]
        target, skipped = _wanted(theirs.content, cartridge)
        lands = tuple(
            Item(
                _subject(value),
                PUT_BACK if final == held else _changed(value, mine, final),
            )
            for value, mine, held, final in zip(
                GAME_VALUES, have, cartridge, target, strict=True
            )
            if mine != final
        )
        return KindPlan(
            lands=lands,
            skipped=skipped,
            replaces=(
                (Path(GAME_FILE),) if overwritten(have, cartridge, target) else ()
            ),
            payload=target,
        )

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        game = replace(model.read_game(workspace), values=plan.payload)
        if written := model.with_game(workspace, game):
            edit_files(workspace, written, STEP)

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        wanted, _ = _wanted(theirs, stock)
        return tuple(
            f"{_subject(value)}: the built cartridge has another number"
            for value, one, other in zip(GAME_VALUES, wanted, built, strict=True)  # type: ignore[call-overload]
            if one != other
        )


def _wanted(theirs: object, stock: object) -> tuple[tuple[int, ...], tuple[Item, ...]]:
    return taken(GAME_VALUES, theirs, stock, _subject)  # type: ignore[arg-type]


def _subject(value: Value) -> str:
    return f"{value.group}: {value.name}"


def _changed(value: Value, mine: int, final: int) -> str:
    """Each number as Project > Yoshi shows it, with what it comes to."""
    unit = " frames" if value.unit is Unit.FRAMES else ""
    before, after = (
        f"{number}{unit} ({model.meaning(value, number)})" for number in (mine, final)
    )
    return f"{before} → {after}"


YOSHI_GAME = YoshiGameKind()
