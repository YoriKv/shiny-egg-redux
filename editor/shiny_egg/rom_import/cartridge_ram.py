"""The Cartridge RAM kind of the ROM import: the size the image's internal
header declares (:mod:`yi_tools.cartridge_ram`), which a build of this editor
sets from Project > Features.

**It only raises the project's size**: an image that declares the original's
leaves a larger choice alone, as an import switches no feature off. A size no
build has is skipped, and the project's kept.

Qt-free.
"""

from __future__ import annotations

from shiny_egg.rom_import.kind import Item, KindPlan, Reading
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.cartridge_ram import HEADER_OFFSET, declared_ram, ram_name
from yi_tools.foreign import Rom

#: What a plan's line and a difference are about.
SUBJECT = "The cartridge's RAM"
UNKNOWN = "the header names a size no build has"


class CartridgeRam:
    id = "cartridge-ram"
    title = "Cartridge RAM"

    def read(self, rom: Rom) -> Reading:
        return Reading(
            declared_ram(rom.image), claims=((HEADER_OFFSET, HEADER_OFFSET + 1),)
        )

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        size = theirs.content
        if size is None:
            return KindPlan(skipped=(Item(SUBJECT, UNKNOWN),))
        if size <= view.project.cartridge_ram:
            return KindPlan()
        return KindPlan(lands=(Item(SUBJECT, ram_name(size)),), cartridge_ram=size)

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        """Nothing to stage: the size is the project file's, which the import
        writes with the features (:attr:`KindPlan.cartridge_ram`)."""

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        if not plan.lands or built >= plan.cartridge_ram:  # type: ignore[operator]
            return ()
        return (
            f"{SUBJECT}: {ram_name(plan.cartridge_ram)} in the import, "
            f"{ram_name(built)} in the build",  # type: ignore[arg-type]
        )


CARTRIDGE_RAM = CartridgeRam()
