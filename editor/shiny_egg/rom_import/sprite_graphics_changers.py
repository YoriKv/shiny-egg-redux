"""The Sprite Graphics Changers kind of the ROM import: the files and the sprite
palette each loads, by command sprite ID (:mod:`shiny_egg.sprite_graphics_changers`),
planned as :mod:`shiny_egg.rom_import.changers` has it.

A clone of the project's the image does not hold is emptied, unless a level the
project holds, as the kinds planned before leave it, places it: it is kept
then, and said. The names are the project's: the image holds none.

Qt-free.
"""

from __future__ import annotations

from shiny_egg import sprite_graphics_changers as model
from shiny_egg.project import Project
from shiny_egg.rom_import.changers import ChangersKind
from shiny_egg.workspace import WorkspaceView
from yi_tools import sprite_graphics_changer
from yi_tools.added_graphics import LZ16
from yi_tools.sprite_graphics_changer import Row, Rows

#: What the plan says of a clone the project loses, and of one loading none.
EMPTIED = "emptied: the image has none"
LOADS_NONE = "loads no file and no palette"


class SpriteGraphicsChangersKind(ChangersKind):
    """The changers' table."""

    id = "sprite-graphics-changers"
    title = f"{model.NAME}s"
    step = "Import Sprite Graphics Changers"
    model = model
    table = sprite_graphics_changer
    files = LZ16
    wrong_length = "is too short for a slot"

    def placed(self, view: WorkspaceView) -> dict[int, tuple[int, ...]]:
        return model.placed_in(view, model.IDS)

    def refusing(self, rows: Rows, project: Project) -> tuple[int, ...]:
        return model.changers(model.beside_patches(rows, project))

    def said(self, view: WorkspaceView, id: int, row: Row) -> str:
        if row is None:
            return EMPTIED
        loads = [f"{slot}: {model.said(view, word)}" for slot, word in model.loads(row)]
        palette = model.loads_palette(row)
        if palette is not None:
            loads.append(f"{model.PALETTE_NAME}: {model.palette_said(palette)}")
        return "; ".join(loads) or LOADS_NONE


SPRITE_GRAPHICS_CHANGERS = SpriteGraphicsChangersKind()
