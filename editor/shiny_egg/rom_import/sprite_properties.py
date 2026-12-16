"""The Sprite properties kind of the ROM import: the seven words of each
normal sprite ID, as :mod:`shiny_egg.sprite_properties` holds them, by
:data:`shiny_egg.sprite_properties.TABLES` key.

**Found as the game finds them**, each table through the operands of the
65816 ``LDA.l`` instructions that read it (:data:`READERS`), less the byte
of a word each names; they must agree. The SuperFX's spawn code reads the
tables too, through ``IWT`` immediates in the bank its ROM bank register
holds, which a :class:`~yi_tools.foreign.Site` does not express: they are
not sites, and every table has 65816 readers. A table that cannot be
located is skipped by name and is the cartridge's; the others proceed.

**A table's content is its words**, one per sprite, as many as the model
holds; every word is one it can hold. ``DATA_sprite_hitbox_shapes``, which
the editor reads and never writes, is not this kind's.

**The plan** makes the project's tables the image's, a word that ends stock's
putting back a project's edit of it, a line per sprite whose words change,
and writes through the model (:func:`shiny_egg.sprite_properties.set_words`).
A custom sprite's row the build derives
(:func:`shiny_egg.sprite_properties.derived`) is the build's, neither
written nor compared.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping

from shiny_egg import sprite_catalog
from shiny_egg import sprite_properties as model
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.foreign import CannotLocate, Range, Rom, Site

WORD = model.WORD
#: A table's bytes.
LENGTH = model.SPRITES * WORD

#: Each table's readers, by :data:`shiny_egg.sprite_properties.TABLES` key:
#: an ``LDA.l`` and the byte of the table its operand names. The spawn
#: routines read each word's bytes apart, the priority word's high byte and
#: the gravity word's through an operand a byte off.
READERS: dict[str, tuple[tuple[Site, int], ...]] = {
    model.COLLISION.key: (
        (Site("CODE_03972B", 0x16), 0),
        (Site("CODE_03A44C", 0x16), 0),
    ),
    model.TERRAIN.key: (
        (Site("CODE_0395E9", 0x0C), 0),
        (Site("CODE_03972B", 0x0F), 0),
        (Site("CODE_03A44C", 0x0F), 0),
    ),
    model.RENDER.key: (
        (Site("CODE_03972B", 0x08), 0),
        (Site("CODE_039D96", 0x00), 0),
        (Site("CODE_03A44C", 0x08), 0),
    ),
    model.PRIORITY.key: (
        (Site("CODE_0396EF", 0x09), 1),
        (Site("CODE_0396EF", 0x16), 0),
        (Site("CODE_039D68", 0x17), 0),
        (Site("CODE_03A410", 0x09), 1),
        (Site("CODE_03A410", 0x16), 0),
        (Site("CODE_05A523", 0x08), 0),
        (Site("CODE_0DB6C0", 0x09), 0),
    ),
    model.GRAVITY.key: (
        (Site("CODE_0396EF", 0x20), -1),
        (Site("CODE_03971B", 0x04), 0),
        (Site("CODE_03A410", 0x20), -1),
        (Site("CODE_03A43C", 0x04), 0),
    ),
    model.GFX_FILE.key: (
        (Site("CODE_check_new_sprites", 0x84), 0),
        (Site("CODE_spawn_sprite_clear_slot_fields", 0x64), 0),
    ),
    model.SPIT_GRAPHIC.key: (
        (Site("CODE_spit_out_reserve_picture_slot", 0x07), 0),
        (Site("CODE_spit_picture_plot_setup", 0x27), 0),
    ),
}

#: A table's words, or why it cannot be located.
type Content = Mapping[str, tuple[int, ...] | str]
#: What the plan stages: each table's words that change, by key and sprite.
type Writes = Mapping[str, Mapping[int, int]]

_BY_KEY = {table.key: table for table in model.TABLES}


def _words(rom: Rom, table: model.Table) -> tuple[tuple[int, ...], int]:
    """Table ``table``'s words in ``rom`` and its image offset."""
    at = rom.locate(READERS[table.key], table.source.start)
    if at + LENGTH > rom.size:
        raise CannotLocate(f"{table.source.start} runs past the image's end")
    data = rom.image[at : at + LENGTH]
    words = tuple(
        int.from_bytes(data[one : one + WORD], "little")
        for one in range(0, LENGTH, WORD)
    )
    return words, at


def subject(sprite: int) -> str:
    """Sprite ``sprite`` as a plan names it: as the Sprites window does."""
    return sprite_catalog.named(sprite)


class SpritePropertiesKind:
    """The sprite property tables."""

    id = "sprite-properties"
    title = "Sprite properties"

    def read(self, rom: Rom) -> Reading:
        content: dict[str, tuple[int, ...] | str] = {}
        claims: list[Range] = []
        for table in model.TABLES:
            try:
                words, at = _words(rom, table)
            except CannotLocate as error:
                content[table.key] = str(error)
                continue
            content[table.key] = words
            claims.append((at, at + LENGTH))
            for site, _ in READERS[table.key]:
                claims += rom.target_spans(site)
        return Reading(content, tuple(claims))

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        found: Content = theirs.content  # type: ignore[assignment]
        have = model.read(view)
        cartridge = model.stock(view.project)
        target = _wanted(found, _content(cartridge))
        skipped = tuple(
            Item(table.title, f"cannot locate: {found[table.key]}")
            for table in model.TABLES
            if isinstance(found[table.key], str)
        )
        writes: dict[str, dict[int, int]] = {}
        for index, table in enumerate(model.TABLES):
            changes = {
                sprite: word
                for sprite, (word, held) in enumerate(
                    zip(target[table.key], have.words[index], strict=True)
                )
                if word != held and not _derived(table, sprite)
            }
            if changes:
                writes[table.key] = changes
        lands = []
        for sprite in sorted({one for changes in writes.values() for one in changes}):
            tables = [
                table for table in model.TABLES if sprite in writes.get(table.key, {})
            ]
            named = _listed([table.title for table in tables])
            back = all(
                target[table.key][sprite] == cartridge.word(table, sprite)
                for table in tables
            )
            lands.append(
                Item(
                    subject(sprite),
                    f"{named}: {PUT_BACK}" if back else f"{named} changed",
                )
            )
        # The files whose own words, the project's, the import overwrites.
        replaces = tuple(
            table.source.path
            for index, table in enumerate(model.TABLES)
            if view.holds(table.source.path)
            and any(
                mine not in (held, final)
                for mine, held, final in zip(
                    have.words[index],
                    cartridge.words[index],
                    target[table.key],
                    strict=True,
                )
            )
        )
        return KindPlan(
            lands=tuple(lands), skipped=skipped, replaces=replaces, payload=writes
        )

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        writes: Writes = plan.payload  # type: ignore[assignment]
        if writes:
            model.set_words(
                workspace,
                {_BY_KEY[key]: words for key, words in writes.items()},
                model.IMPORT_STEP,
            )

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        lines = []
        wanted = _wanted(theirs, stock)  # type: ignore[arg-type]
        for table in model.TABLES:
            other = built[table.key]  # type: ignore[index]
            if isinstance(other, str):
                lines.append(
                    f"{table.title}: the built cartridge's cannot be located: {other}"
                )
                continue
            for sprite, (word, made) in enumerate(
                zip(wanted[table.key], other, strict=True)
            ):
                if word != made and not _derived(table, sprite):
                    lines.append(
                        f"{subject(sprite)}, {table.title}: the built cartridge has "
                        f"${made:04X}, not ${word:04X}"
                    )
        return tuple(lines)


def _derived(table: model.Table, sprite: int) -> bool:
    """Whether the build writes ``sprite``'s row of ``table`` from elsewhere."""
    found = model.derived(sprite)
    return found is not None and table in found.tables


def _content(found: model.Properties) -> dict[str, tuple[int, ...]]:
    return {
        table.key: words for table, words in zip(model.TABLES, found.words, strict=True)
    }


def _wanted(theirs: Content, stock: Content) -> dict[str, tuple[int, ...]]:
    """Each table as the import leaves the project: the image's, the stock
    cartridge's where it cannot be located."""
    out: dict[str, tuple[int, ...]] = {}
    for table in model.TABLES:
        data = theirs[table.key]
        if isinstance(data, str):
            data = stock[table.key]
            assert isinstance(data, tuple)
        out[table.key] = data
    return out


def _listed(titles: list[str]) -> str:
    """``titles`` as a phrase: ``A``, ``A and B``, ``A, B and C``."""
    if len(titles) == 1:
        return titles[0]
    return f"{', '.join(titles[:-1])} and {titles[-1]}"


SPRITE_PROPERTIES = SpritePropertiesKind()
