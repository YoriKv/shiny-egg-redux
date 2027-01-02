"""The BG scroll settings kind of the ROM import: the six rate tables of
:data:`yi_tools.scroll_settings.TABLES`, which every level reads.

**Found as the game finds them**, each through the one ``LDA`` that reads it
(:data:`READERS`), in the code's own bank. Any word is a rate, so none is
refused.

Qt-free.
"""

from __future__ import annotations

from shiny_egg import scroll_settings as model
from shiny_egg.project_history import edit_files
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading
from shiny_egg.wording import and_list
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.foreign import Range, Rom, Site
from yi_tools.scroll_settings import (
    TABLE_BYTES,
    TABLES,
    ScrollSettingsError,
    Setting,
    Settings,
    decode,
)

STEP = "Import BG Scroll Settings"
#: The ``LDA`` that reads each table, in the order of
#: :data:`~yi_tools.scroll_settings.TABLES`.
READERS = tuple(
    Site(label, offset, 2)
    for label, offset in (
        ("CODE_04FE43", 0x05),
        ("CODE_04FE43", 0x0B),
        ("CODE_04FE43", 0x11),
        ("CODE_04FE61", 0x03),
        ("CODE_04FE74", 0x03),
        ("CODE_04FE74", 0x09),
    )
)


class ScrollSettingsKind:
    """The BG scroll settings."""

    id = "scroll-settings"
    title = "BG scroll settings"

    def read(self, rom: Rom) -> Reading:
        data = b""
        claims: list[Range] = []
        for table, site in zip(TABLES, READERS, strict=True):
            at = rom.locate([(site, 0)], table.label)
            data += rom.image[at : at + TABLE_BYTES]
            claims += ((at, at + TABLE_BYTES), *rom.target_spans(site))
        return Reading(decode(data), tuple(claims))

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        try:
            have = model.read(view)
        except ScrollSettingsError as error:
            return KindPlan(problems=(str(error),))
        target: Settings = theirs.content  # type: ignore[assignment]
        cartridge: Settings = stock.content  # type: ignore[assignment]
        lands = tuple(
            Item(
                f"Setting ${number:02X}",
                PUT_BACK if final == held else _changed(mine, final),
            )
            for number, (mine, held, final) in enumerate(
                zip(have, cartridge, target, strict=True)
            )
            if mine != final
        )
        edited = lands and have != cartridge
        return KindPlan(
            lands=lands, replaces=(model.FILE,) if edited else (), payload=target
        )

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        if written := model.files(workspace, plan.payload):
            edit_files(workspace, written, STEP)

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        return tuple(
            f"Setting ${number:02X}: the built cartridge has other rates"
            for number, (one, other) in enumerate(zip(theirs, built, strict=True))  # type: ignore[call-overload]
            if one != other
        )


def _changed(mine: Setting, final: Setting) -> str:
    """The rates that change."""
    names = [
        table.name
        for table, one, other in zip(TABLES, mine, final, strict=True)
        if one != other
    ]
    return f"{and_list(names)} changed"


SCROLL_SETTINGS = ScrollSettingsKind()
