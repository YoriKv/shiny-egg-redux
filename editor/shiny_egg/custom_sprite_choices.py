"""What Project > Sprites may choose for a custom sprite, read from the
project as Save would leave it (:class:`~shiny_egg.workspace.Reads`).

Every normal ID (:func:`ids`): a free slot, with why it is free, or a stock
sprite a custom one replaces, each with why it may not be made custom:
Custom sprites off, a custom sprite cloning it or, for a free slot, the
project's levels placing the stock sprite there; what replacing a stock
sprite touches (:func:`replacing`), from the census and the code's table
(:mod:`yi_tools.sprite_bases_table`); the bases (:func:`bases`), whose draw
method is the project's sprite properties'; the graphics files a spriteset
slot takes (:func:`graphics`), and a file's picture (:func:`picture`).

The project's sprite files are :mod:`shiny_egg.custom_sprites`'; the build
does not read this module. ``docs/editor/custom-sprites.md`` is the design.
Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg import level_graphics, sprite_catalog
from shiny_egg.asset_loading import loading
from shiny_egg.custom_sprites import listed
from shiny_egg.graphics import picture as file_picture
from shiny_egg.graphics_catalog import GraphicsFile, by_slot, catalogue, table_of
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.list_filters import COMMON_PAGE
from shiny_egg.preview import SPRITE_GFX_FILE
from shiny_egg.project import Project
from shiny_egg.wording import quantity
from shiny_egg.workspace import Reads
from yi_tools.custom_sprites import (
    NORMAL_IDS,
    STOCK,
    STUB,
    CustomSpriteError,
    sprite_id,
)
from yi_tools.custom_sprites import slot as slot_of
from yi_tools.features import CUSTOM_SPRITES
from yi_tools.sprite_bases import RENDER, draw_methods_in, reasons
from yi_tools.sprite_bases_table import SPAWNED_BY, TESTED_BY
from yi_tools.sprite_spawn_sites import STOCK_INIT_SAID

#: Why each kind of slot is free, as the window says it.
FREE = {
    STUB: "a stub: no sprite has this ID",
    "unused": (
        "unused: no stock level places it, nothing spawns it, "
        "only its own code tests it"
    ),
}
#: Why no ID without a file may be made custom while the feature is off.
OFF = f"{CUSTOM_SPRITES.name} is off in Project > Features"
#: The census of Find Uses: for an ID, the level of each record of the
#: project's levels that places it.
type Census = Callable[[int], Sequence[int]]


@dataclass(frozen=True)
class IdRow:
    """A normal ID a custom sprite may be made in: a free slot, or a stock
    sprite it replaces."""

    id: int
    #: Why it is free (:data:`FREE`); ``""`` for a stock sprite's.
    free: str
    #: Why no custom sprite may take it (:func:`_held`); ``""`` for nothing.
    held: str = ""
    #: For a free slot, how many records of the project's levels place the
    #: stock sprite here; a stock sprite's are what it replaces.
    placed: int = 0

    @property
    def stock(self) -> bool:
        """Whether a sprite here replaces a stock sprite."""
        return not self.free

    @property
    def refusal(self) -> str:
        """Why it cannot be made custom, a fragment the window puts after
        ``Can't be custom:``; ``""`` where it can."""
        if self.held:
            return self.held
        if self.placed:
            return f"placed {times(self.placed)} in levels"
        return ""


def _held(project: Project) -> dict[int, str]:
    """Why each ID no new custom sprite may take is held: a file of the
    sprites folder in it; else Custom sprites off (:data:`OFF`), or a custom
    sprite cloning it, which the build refuses
    (:func:`yi_tools.sprite_bases.checked`)."""
    rows = listed(project)
    found = (
        {}
        if CUSTOM_SPRITES.on(project.feature_state)
        else dict.fromkeys(NORMAL_IDS, OFF)
    )
    for row in rows:
        if row.sprite is not None and row.sprite.clones is not None:
            found.setdefault(row.sprite.clones, f"{row.sprite.name} is a copy of it")
    for row in rows:
        try:
            found[sprite_id(row.path)] = "already custom"
        except CustomSpriteError:
            continue
    return found


def ids(project: Project, placed: Census) -> tuple[IdRow, ...]:
    """Every normal ID, ascending: each free slot
    (:data:`yi_tools.custom_sprites.SLOTS`) with why it is free, and each
    stock sprite's; with why it may not be taken: a custom sprite in it,
    Custom sprites off, a custom sprite cloning it, or, for a free slot,
    records of the project's levels placing it (``placed``), which would
    become the new sprite."""
    held = _held(project)
    rows = []
    for id in NORMAL_IDS:
        kind = slot_of(id).kind
        if kind == STOCK:
            rows.append(IdRow(id, "", held.get(id, "")))
        else:
            rows.append(
                IdRow(
                    id,
                    FREE[kind],
                    held.get(id, ""),
                    0 if id in held else len(placed(id)),
                )
            )
    return tuple(rows)


@dataclass(frozen=True)
class Replaced:
    """What replacing stock sprite :attr:`id` touches: information, never
    a refusal."""

    id: int
    #: The records of the project's levels placing it, and their levels.
    records: int
    levels: int
    #: The sites that spawn it or morph a slot into it: label and what
    #: (:data:`yi_tools.sprite_bases_table.SPAWNED_BY`).
    spawns: tuple[tuple[str, str], ...]
    #: The routines outside its own whose code tests its ID
    #: (:data:`yi_tools.sprite_bases_table.TESTED_BY`).
    tests: tuple[str, ...]

    @property
    def runs_stock_init(self) -> bool:
        """Whether a site spawns it and runs the stock sprite's Init on it."""
        return any(STOCK_INIT_SAID in what for _, what in self.spawns)

    def short(self) -> str:
        """What making it custom touches, as a status line: each of placed,
        spawned and tested that is true, joined by ``·``."""
        parts = []
        if self.records:
            parts.append(
                f"Placed {times(self.records)} in {quantity(self.levels, 'level')}"
            )
        if self.spawns:
            parts.append(f"Spawned by code in {quantity(len(self.spawns), 'place')}")
        if self.tests:
            parts.append("Other code checks this ID")
        return " · ".join(parts) or "Not placed, not spawned by code"

    def said(self) -> list[str]:
        """The pane's paragraphs: what places, spawns and tests it."""
        name = sprite_catalog.bundled(self.id).name
        found = [
            f"The project's levels place {name} {times(self.records)} in "
            f"{quantity(self.levels, 'level')}."
            if self.records
            else f"No level of the project places {name}."
        ]
        if self.spawns:
            sites = ", ".join(f"{label} ({what})" for label, what in self.spawns)
            found.append(f"Code spawns it: {sites}.")
            if self.runs_stock_init:
                found.append(
                    f'At the sites marked "{STOCK_INIT_SAID}", the game runs '
                    f"{name}'s Init on the new sprite, not the init: of its "
                    f"sprite patch."
                )
        else:
            found.append("No code spawns it.")
        if self.tests:
            found.append(
                f"Likely to misbehave: other code tests this ID and treats the "
                f"new sprite as {name} there: {', '.join(self.tests)}."
            )
        else:
            found.append("No other code tests this ID.")
        return found


def times(number: int) -> str:
    """``number`` of times: ``once``, ``3 times``."""
    return "once" if number == 1 else f"{number} times"


def replacing(id: int, placed: Census) -> Replaced:
    """What replacing stock sprite ``id`` touches: the records ``placed``
    counts, and what the code's table says spawns and tests it."""
    levels = placed(id)
    return Replaced(
        id,
        len(levels),
        len(set(levels)),
        SPAWNED_BY.get(id, ()),
        TESTED_BY.get(id, ()),
    )


def draw_methods(reads: Reads) -> list[int]:
    """Each normal sprite's draw method as the project's sprite properties
    have it."""
    return draw_methods_in(reads.read_file(Path(RENDER.file)).decode("utf-8"))


def bases(reads: Reads, slot: int) -> tuple[int, ...]:
    """The other sprites a custom sprite in ``slot`` may take the rows of
    (:func:`yi_tools.sprite_bases.reasons` finds nothing against), less the
    project's custom sprites, ascending. Its own ID is no clone's base: a
    sprite keeps its own rows by naming it (:func:`keeps_own`)."""
    methods = draw_methods(reads)
    ours = {*sprite_catalog.customs(), slot}
    return tuple(
        id
        for id in range(len(methods))
        if id not in ours and not reasons(id, methods, slot)
    )


def keeps_own(slot: int) -> bool:
    """Whether a custom sprite in ``slot`` may keep its own stock rows: any
    ID with a stock sprite, so no stub."""
    return slot_of(slot).kind != STUB


def graphics_row(reads: Reads, id: int) -> int:
    """The graphics file sprite ``id``'s ``DATA_sprite_gfx_file_table`` row
    names in the project's tables: its low byte, the one the game reads."""
    data = SPRITE_GFX_FILE.data(reads.read_file)
    return data[id * 2]


#: The heading of the spriteset's slots (:data:`shiny_egg.level_graphics.GROUPS`).
SPRITE_SLOTS = "Sprites"


def graphics(reads: Reads) -> tuple[GraphicsFile, ...]:
    """The graphics files a custom sprite may name: each a spriteset slot of
    a level graphics setting takes (:func:`shiny_egg.level_graphics.slot_fit`),
    the project's added files among them, in catalogue order."""
    project = reads.project
    files, read = catalogue(project), loading(project)
    fits = [
        level_graphics.slot_fit(files, read, info.slot)
        for info in level_graphics.SLOTS
        if info.group == SPRITE_SLOTS
    ]
    return tuple(one for one in files if any(fit.holds(one) for fit in fits))


def graphics_file(project: Project, number: int) -> GraphicsFile | None:
    """The spriteset's graphics file ``number`` names: the LZ16 table's,
    stock or added; ``None`` for the common page
    (:data:`~shiny_egg.list_filters.COMMON_PAGE`), which is no file, and for
    a number no file of the catalogue has."""
    if number == COMMON_PAGE:
        return None
    return by_slot(catalogue(project)).get((table_of(True), number))


#: The LZ16 file every level loads as the common page.
COMMON_FILE = 0x72


def common_file(project: Project) -> GraphicsFile | None:
    """The file the common page's tiles come from (:data:`COMMON_FILE`),
    ``None`` where the catalogue has none."""
    return by_slot(catalogue(project)).get((table_of(True), COMMON_FILE))


def picture(reads: Reads, number: int) -> tuple[GraphicsFile, bytes]:
    """The spriteset's graphics file ``number`` names and its picture as
    ``reads`` has it (:func:`shiny_egg.graphics.picture`).
    :class:`~shiny_egg.graphics_png.GraphicsError` saying why there is none
    to show: the common page, a number no file of the catalogue has, a file
    that cannot be read."""
    if number == COMMON_PAGE:
        raise GraphicsError("the common page, which is no file")
    file = graphics_file(reads.project, number)
    if file is None:
        raise GraphicsError(f"no graphics file is number ${number:02X}")
    return file, file_picture(reads, file)


def number_of(file: GraphicsFile) -> int:
    """The number a sprite's graphics row names ``file`` by."""
    return file.ids[0]
