"""The Custom tiles kind of the ROM import: the Map16 pages and tiles of
:mod:`yi_tools.custom_tiles`, as the Custom Tiles window edits them, by cell
word.

**Only an image that holds Custom tiles has any**, as the feature tells
(:func:`yi_tools.custom_tiles.identify`, asked through
:mod:`shiny_egg.rom_import.identify`); an image without it has none, and one
holding part of it is :class:`~yi_tools.foreign.CannotLocate`. The feature's
module reads them (:func:`yi_tools.custom_tiles.read_built`), saying what
it cannot tell apart; a page it refuses is skipped by name.

**The plan** makes the project's declaration the image's. A tile of the
project's the image does not hold is deleted, unless a level the project
holds, as the kinds planned before leave it, places it by a direct tile or a
tile pattern: it is kept then, and said. The sheet is the project's where it
places a cell word the image keeps; any other tile takes the first empty
place, as the window places a tile it has no place for
(:func:`shiny_egg.custom_tiles.arranged`). Any tile asks for Custom tiles.
Written with :func:`shiny_egg.custom_tiles.replace_all`, one step, *Import
Custom Tiles*; no level file is touched, as the Levels kind writes them.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from shiny_egg import custom_tiles as model
from shiny_egg.custom_tiles import RECORDS, SHEET, Arranged, PlacementError
from shiny_egg.rom_import.identify import held, identity
from shiny_egg.rom_import.kind import Item, KindPlan, Reading
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.custom_tiles import (
    DIRECT_TILE,
    DIRECT_TILE_PROPERTY,
    TILE_PATTERN,
    TILE_PATTERN_PROPERTY,
    CustomTiles,
    CustomTilesError,
    Page,
    Tile,
    checked,
    read_built,
)
from yi_tools.features import CUSTOM_TILES as FEATURE
from yi_tools.foreign import Rom
from yi_tools.level_data import PROPERTIES_LENGTH, PROPERTIES_READER

#: What the plan says of a tile the project loses.
DELETED = "deleted: the original game has none"


@dataclass(frozen=True)
class Found:
    """The custom tiles of an image, and the pages it holds that cannot be
    declared, each with why."""

    declared: CustomTiles = field(default_factory=CustomTiles)
    refused: Mapping[int, str] = field(default_factory=dict)
    #: The image's ``DATA_object_property_table``, which says what a level's
    #: records carry: not content.
    properties: bytes = field(default=b"", compare=False)


def _properties(rom: Rom) -> bytes:
    return rom.read(rom.operand(PROPERTIES_READER), PROPERTIES_LENGTH)


def _behaviour(entry: tuple[int, int, int]) -> str:
    found = model.behaviour_of(entry)
    return found.name if found else "behavior " + ",".join(f"${b:02X}" for b in entry)


def _levels(levels: Iterable[int]) -> str:
    """``levels`` placing a tile: ``level $01 places it``."""
    named = [f"${one:02X}" for one in sorted(set(levels))]
    if len(named) == 1:
        return f"level {named[0]} places it"
    return f"levels {', '.join(named[:-1])} and {named[-1]} place it"


@dataclass(frozen=True)
class _Payload:
    """The sheet the plan leaves the project with, and whether it differs
    from the project's."""

    arranged: Arranged
    changed: bool


def _tiles(declared: CustomTiles) -> dict[int, Tile]:
    return {one.cell_word: one for one in declared.tiles}


def _entry(declared: CustomTiles, page: int) -> tuple[int, int, int] | None:
    return next((one.bg_type for one in declared.pages if one.number == page), None)


class CustomTilesKind:
    """The custom pages and their tiles."""

    id = "custom-tiles"
    title = "Custom tiles"

    def read(self, rom: Rom) -> Reading:
        properties = _properties(rom)
        if not held(rom, FEATURE):
            return Reading(Found(properties=properties))
        declared, refused, claims = read_built(rom, identity(rom, FEATURE).found)
        return Reading(Found(declared, refused, properties), claims)

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        mine: Found = theirs.content  # type: ignore[assignment]
        try:
            have = model.read_arranged(view)
            properties = bytearray(stock.content.properties)  # type: ignore[attr-defined]
            properties[DIRECT_TILE] = DIRECT_TILE_PROPERTY
            properties[TILE_PATTERN] = TILE_PATTERN_PROPERTY
            placed = model.overlay_carried(view, bytes(properties))
        except (CustomTilesError, PlacementError) as error:
            return KindPlan(problems=(str(error),))
        skipped = [
            Item(f"page ${page:02X}", f"not imported: {why}")
            for page, why in sorted(mine.refused.items())
        ]
        theirs_tiles = _tiles(mine.declared)
        pages = {one.number: one for one in mine.declared.pages}
        tiles = dict(theirs_tiles)
        kept: dict[int, str] = {}
        for word, one in _tiles(have.declared).items():
            if word in theirs_tiles:
                continue
            levels = [place.level for place in placed if place.word == word]
            if not levels:
                continue
            tiles[word] = one
            entry = _entry(have.declared, one.page)
            if one.page not in pages:
                pages[one.page] = Page(one.page, entry)  # type: ignore[arg-type]
            elif pages[one.page].bg_type != entry:
                kept[word] = (
                    f"the project's, kept as {_behaviour(pages[one.page].bg_type)}, "
                    f"the image's page ${one.page:02X}: {_levels(levels)}"
                )
                continue
            kept[word] = f"the project's, kept: {_levels(levels)}"
        try:
            target = checked(pages.values(), tiles.values())
        except CustomTilesError as error:
            return KindPlan(problems=(f"the tiles kept and the image's: {error}",))
        arranged = model.arranged(target, have.places)
        skipped += [
            Item(_tiles(target)[word].name, why) for word, why in sorted(kept.items())
        ]
        lands = self._lines(have.declared, target, kept)
        changed = arranged != have
        replaces = tuple(
            path
            for path, differs in (
                (RECORDS, target != have.declared),
                (SHEET, arranged.places != have.places),
            )
            if differs and view.holds(path)
        )
        on = FEATURE.id in view.project.feature_state
        return KindPlan(
            lands=tuple(lands),
            skipped=tuple(skipped),
            replaces=replaces,
            features=(FEATURE.id,) if target.tiles and not on else (),
            payload=_Payload(arranged, changed),
        )

    @staticmethod
    def _lines(
        have: CustomTiles, want: CustomTiles, kept: Mapping[int, str]
    ) -> list[Item]:
        """What changes of each tile, by cell word: ``have`` the project's,
        ``want`` the plan's."""
        before, after = _tiles(have), _tiles(want)
        lines = []
        for word in sorted(before.keys() | after.keys()):
            if word in kept:
                continue
            old, new = before.get(word), after.get(word)
            if new is None:
                lines.append(Item(old.name, DELETED))  # type: ignore[union-attr]
                continue
            entry = _entry(want, new.page)
            if old is None:
                lines.append(Item(new.name, f"added, {_behaviour(entry)}"))  # type: ignore[arg-type]
                continue
            said = []
            if _entry(have, old.page) != entry:
                said.append(f"now {_behaviour(entry)}")  # type: ignore[arg-type]
            if old.words != new.words:
                said.append("drawn differently")
            if said:
                lines.append(Item(new.name, " and ".join(said)))
        return lines

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        payload: _Payload = plan.payload  # type: ignore[assignment]
        if payload.changed:
            model.replace_all(workspace, payload.arranged, model.IMPORT_LABEL)

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        want: CustomTiles = plan.payload.arranged.declared  # type: ignore[attr-defined]
        found: CustomTiles = built.declared  # type: ignore[attr-defined]
        wanted, built_tiles = _tiles(want), _tiles(found)
        lines = []
        for word in sorted(wanted.keys() | built_tiles.keys()):
            one, other = wanted.get(word), built_tiles.get(word)
            if other is None:
                lines.append(f"{one.name}: the built cartridge has none")  # type: ignore[union-attr]
            elif one is None:
                lines.append(
                    f"{other.name}: the built cartridge has it, the import has not"
                )
            elif _entry(want, one.page) != _entry(found, other.page):
                lines.append(
                    f"{one.name}: the built cartridge's is "
                    f"{_behaviour(_entry(found, other.page))}"  # type: ignore[arg-type]
                )
            elif one.words != other.words:
                lines.append(f"{one.name}: the built cartridge's is drawn differently")
        lines += [
            f"page ${page:02X}: the built cartridge's cannot be read: {why}"
            for page, why in sorted(built.refused.items())  # type: ignore[attr-defined]
        ]
        return tuple(lines)


CUSTOM_TILES = CustomTilesKind()
