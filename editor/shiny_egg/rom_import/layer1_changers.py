"""The Graphic/Palette Changers kind of the ROM import: the files and the
palette each loads into Layer 1, by command sprite ID
(:mod:`shiny_egg.layer1_changers`), planned as
:mod:`shiny_egg.rom_import.changers` has it.

In an image without rows of its own, the original game's among them, each loads
what the original game's does, so every image has all sixteen, and an ID the
image left alone is put back in the project.

Qt-free.
"""

from __future__ import annotations

from shiny_egg import layer1_changers as model
from shiny_egg.project import Project
from shiny_egg.rom_import.changers import ChangersKind
from shiny_egg.workspace import WorkspaceView
from yi_tools import layer1_changer
from yi_tools.added_graphics import LZ2
from yi_tools.layer1_changer import Rows

#: What the plan says of one the project edited and the image did not.
PUT_BACK = "back to the original game's files and palette"


class Layer1ChangersKind(ChangersKind):
    """The changers' table."""

    id = "graphic-palette-changers"
    title = f"{model.NAME}s"
    step = "Import Graphic/Palette Changers"
    model = model
    table = layer1_changer
    files = LZ2
    wrong_length = "is not as long as a slot"

    def refusing(self, rows: Rows, project: Project) -> tuple[int, ...]:
        return model.edited(rows)

    def said(self, view: WorkspaceView, id: int, row: tuple[int, ...]) -> str:
        if row == model.row_of(model.STOCK, id):
            return PUT_BACK
        words = zip(model.SLOT_NAMES, model.files(row), strict=True)
        return "; ".join(
            (
                *(f"{slot}: {model.said(view, word)}" for slot, word in words),
                f"{model.PALETTE_NAME}: {model.palette_said(model.palette(row))}",
            )
        )


LAYER1_CHANGERS = Layer1ChangersKind()
