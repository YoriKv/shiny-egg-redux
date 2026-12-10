"""The Palettes kind of the ROM import: ``DATA_master_palette_rom_blob``,
every color the game loads, as :mod:`shiny_egg.palettes` holds it.

**Found as the game finds it**: where the operands of the instructions that
read the blob by its start point (:data:`READERS`), which must agree. The
other routines that read it name labels inside it; the build never moves
the blob, so their operands are not this kind's.

**Its content is the blob's bytes**, as many as the stock one has. Every
palette the game loads is in it, those the Palettes window does not offer
yet (palette animations, bosses, system screens, bonus games, the world
maps and their Yoshis) included, so they import with it. A word with bit 15
set is no color the model holds (:data:`shiny_egg.palettes.MAX_COLOR`): it
is skipped, and the project holds the cartridge's color there. The pointer
tables of bank $00 and ``DATA_bg_gradient_ptrs``, which the editor reads and
never writes, are not this kind's either: a hack's change to them is not
imported.

**The plan** makes the project's colors the image's, a color the image keeps
stock's or one skipped putting back a project's edit of it, by the
catalogue's families (:func:`shiny_egg.palettes.catalogue`) and the colors
none of them offers. It writes through the model
(:func:`shiny_egg.palettes.edit`).

Qt-free.
"""

from __future__ import annotations

from shiny_egg import palette_map, palettes
from shiny_egg.preview import PALETTE_BLOB
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading
from shiny_egg.wording import plural
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.foreign import CannotLocate, Range, Rom, Site

WORD = palette_map.WORD

#: The instructions that read the blob by its start: the in-level loaders'
#: ``LDA.l DATA_master_palette_rom_blob,x``, and Raphael's room's
#: ``ADC.w #`` with the bank it loads after it. Each names the blob's first
#: byte.
READERS: tuple[tuple[Site, int], ...] = (
    (Site("CODE_02AC5F", 0x00), 0),
    (Site("CODE_02CD60", 0x00), 0),
    (Site("CODE_02CD71", 0x00), 0),
    (Site("CODE_04FB58", 0x00), 0),
    (Site("CODE_04E2C5", 0xA5, 2, Site("CODE_04E2C5", 0xAB, 2)), 0),
)
#: The words a plan names of those that are no color; the rest it counts.
SAID = 5
#: What a plan calls the colors no family of the catalogue offers.
NOT_OFFERED = "Colors the Palettes window does not offer"


def length(rom: Rom) -> int:
    """The stock blob's bytes."""
    return rom.stock_offset(PALETTE_BLOB.end) - rom.stock_offset(PALETTE_BLOB.start)


def refused(blob: bytes) -> tuple[int, ...]:
    """The offsets of ``blob``'s words that are no color."""
    return tuple(
        at
        for at in range(0, len(blob), WORD)
        if int.from_bytes(blob[at : at + WORD], "little") > palettes.MAX_COLOR
    )


class PalettesKind:
    """The palette blob."""

    id = "palettes"
    title = "Palettes"

    def read(self, rom: Rom) -> Reading:
        at = rom.locate(READERS, PALETTE_BLOB.start)
        end = at + length(rom)
        if end > rom.size:
            raise CannotLocate(f"{PALETTE_BLOB.start} runs past the image's end")
        claims: list[Range] = [(at, end)]
        for site, _ in READERS:
            claims += rom.target_spans(site)
        return Reading(rom.image[at:end], tuple(claims))

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        blob: bytes = theirs.content  # type: ignore[assignment]
        have = palettes.read_blob(view.read_file)
        cartridge = palettes.read_blob(view.project.stock)
        target = bytearray(blob)
        gone = [
            at
            for at in refused(blob)
            if blob[at : at + WORD] != cartridge[at : at + WORD]
        ]
        for at in refused(blob):
            target[at : at + WORD] = cartridge[at : at + WORD]
        edits = palettes.changed(bytes(target), have)
        skipped = ()
        if gone:
            said = ", ".join(f"${at:04X}" for at in gone[:SAID])
            if len(gone) > SAID:
                said += f" and {len(gone) - SAID} more"
            skipped = (
                Item(
                    "Palette blob",
                    f"{len(gone)} {plural(len(gone), 'word')} with bit 15 set, "
                    f"no color: blob offset {said}",
                ),
            )
        if not edits:
            return KindPlan(skipped=skipped, payload={})
        put_back = {
            at for at in edits if target[at : at + WORD] == cartridge[at : at + WORD]
        }
        lands = self._lands(view, edits, put_back)
        # The project's own colors the import overwrites.
        own = any(have[at : at + WORD] != cartridge[at : at + WORD] for at in edits)
        replaces = (palettes.DOCUMENT,) if own and view.holds(palettes.DOCUMENT) else ()
        return KindPlan(lands=lands, skipped=skipped, replaces=replaces, payload=edits)

    @staticmethod
    def _lands(
        view: WorkspaceView, edits: dict[int, int], put_back: set[int]
    ) -> tuple[Item, ...]:
        """``edits`` by the catalogue's families, a line each that has any,
        and the colors none offers."""
        families = palettes.catalogue(palette_map.read_tables(view.read_file))
        offered: set[int] = set()
        lines = []
        for family in families:
            offsets = {at for entry in family.entries for at in entry.offsets}
            offered |= offsets
            mine = offsets & edits.keys()
            if mine:
                lines.append(Item(family.title, _detail(mine, put_back)))
        rest = edits.keys() - offered
        if rest:
            lines.append(Item(NOT_OFFERED, _detail(rest, put_back)))
        return tuple(lines)

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        if plan.payload:
            palettes.edit(workspace, plan.payload, "Import Palettes")  # type: ignore[arg-type]

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        # A word that is no color is the cartridge's.
        wanted = bytearray(theirs)  # type: ignore[arg-type]
        for at in refused(theirs):  # type: ignore[arg-type]
            wanted[at : at + WORD] = stock[at : at + WORD]  # type: ignore[index]
        if wanted == built:
            return ()
        differ = sorted(palettes.changed(bytes(wanted), built))  # type: ignore[arg-type]
        return (
            f"{len(differ)} {plural(len(differ), 'color')} differ, the first at "
            f"blob offset ${differ[0]:04X}",
        )


def _detail(offsets: set[int], put_back: set[int]) -> str:
    said = f"{len(offsets)} {plural(len(offsets), 'color')} changed"
    back = len(offsets & put_back)
    if back:
        said += f", {back} of them {PUT_BACK}"
    return said


PALETTES = PalettesKind()
