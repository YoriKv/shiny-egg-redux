"""The Level settings kind of the ROM import: the list of Advanced level
settings, ``YI_AdvancedLevelSettings_Records``, as
:func:`yi_tools.advanced_level_settings.decode` reads it: each level's
graphics setting, map arrival and tilemaps, all in the one records file
(:mod:`shiny_egg.level_settings`).

**Only an image built by this editor with the feature on holds a list**
(``docs/yi/advanced-level-settings.md``). Whether it does the feature tells
(:func:`yi_tools.advanced_level_settings.identify`, asked through
:mod:`shiny_egg.rom_import.identify`): an image that does not hold it has no
list, and its content is no settings; one that holds part of it is
:class:`~yi_tools.foreign.CannotLocate`. The list is at the place the
identification gives. An image built before the tilemap setting holds the
feature without its hooks
(:func:`~yi_tools.advanced_level_settings.carries_tilemaps`): a tilemaps
entry in its list is one its code never reads, and is skipped.

**The list is read** entry by entry to its ``$FF`` within its bank, which
its readers do not leave; the room the build gives it ends at a label the
image does not say. An entry the model cannot hold (another tag, a graphics
setting of another length, an arrival past ``$09``, tilemaps of another
length or naming a file past the table, a level and tag given again, which
Find never reaches) is skipped by name; a list that does not
parse is :class:`~yi_tools.foreign.CannotLocate`.

**The plan** makes the project's settings the image's: a level the image has
no entry for loses the project's, the cartridge having none. A graphics
setting naming an added file the project, as the kinds planned before leave
it, does not declare is skipped for that level by the build's own rule
(:func:`yi_tools.advanced_level_settings.check_declared`). Any setting
landing asks for Advanced level settings. It writes through
:func:`shiny_egg.level_settings.set_settings`.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from shiny_egg import level_settings
from shiny_egg.graphics_added import declared_in
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.level_settings import (
    MAP_ARRIVALS,
    RECORDS,
    LevelSettingsError,
    read_settings,
)
from shiny_egg.levels import label as level_name
from shiny_egg.rom_import.identify import held, identity
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading
from shiny_egg.tilemap_catalog import lz2_name
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.advanced_level_settings import (
    ARRIVALS,
    END,
    GRAPHICS_SLOTS,
    GRAPHICS_TAG,
    LEVELS,
    LIST,
    MAP_ARRIVAL_TAG,
    TILEMAP_FILES,
    TILEMAP_LAYERS,
    TILEMAPS_TAG,
    TILESET_FILE,
    LevelSettings,
    SettingsError,
    carries_tilemaps,
    check_declared,
)
from yi_tools.features import ADVANCED_LEVEL_SETTINGS
from yi_tools.foreign import CannotLocate, Rom

#: An entry's head: its level, its tag, its payload's length.
HEAD = 3
#: How a plan names each setting.
GRAPHICS = "graphics"
MAP_ARRIVAL = "map arrival"
TILEMAPS = "tilemaps"
#: Why a tilemaps entry of an image built before the setting is skipped.
NOT_READ = "tilemaps, which the cartridge's code does not read"
THE_TILESETS = "the tileset's"


@dataclass(frozen=True)
class Settings:
    """The list's settings, by level, and the entries the model cannot hold,
    each a level and why."""

    levels: Mapping[int, LevelSettings]
    refused: tuple[tuple[int, str], ...] = ()


def _tilemaps(payload: bytes) -> tuple[int | None, ...] | None:
    """A tilemaps payload's two files, ``None`` for the tileset's; ``None``
    for one of another length or naming a file past the table."""
    if len(payload) != 2 * TILEMAP_LAYERS:
        return None
    words = [int.from_bytes(payload[at : at + 2], "little") for at in (0, 2)]
    if any(word != TILESET_FILE and word not in TILEMAP_FILES for word in words):
        return None
    return tuple(None if word == TILESET_FILE else word for word in words)


def _words(payload: bytes) -> str:
    return ", ".join(
        f"${int.from_bytes(payload[at : at + 2], 'little'):04X}"
        for at in range(0, len(payload) - 1, 2)
    )


def parse(data: bytes, tilemaps: bool = True) -> tuple[Settings, int]:
    """The settings of the list at the start of ``data``, all it may reach,
    and the bytes it takes, its ``$FF`` included; a tilemaps entry is
    skipped unless the image's code reads ``tilemaps``. ``ValueError`` for
    a list that does not parse: it runs past ``data``, or an entry names no
    level."""
    levels: dict[int, dict[str, object]] = {}
    refused: list[tuple[int, str]] = []
    at = 0
    while True:
        if at >= len(data):
            raise ValueError("it runs past its bank's end with no $FF")
        if data[at] == END:
            break
        if at + HEAD > len(data):
            raise ValueError(f"its entry at byte {at} runs past its bank's end")
        level, tag, length = data[at : at + HEAD]
        if level not in LEVELS:
            raise ValueError(f"its entry at byte {at} names level ${level:02X}")
        payload = data[at + HEAD : at + HEAD + length]
        if len(payload) < length:
            raise ValueError(f"its entry at byte {at} runs past its bank's end")
        at += HEAD + length
        held = levels.setdefault(level, {})
        if tag == GRAPHICS_TAG and length == GRAPHICS_SLOTS:
            field, value = (
                "graphics",
                tuple(None if one == END else one for one in payload),
            )
        elif tag == MAP_ARRIVAL_TAG and length == 1 and payload[0] in ARRIVALS:
            field, value = "map_arrival", payload[0]
        elif tag == TILEMAPS_TAG and not tilemaps:
            refused.append((level, NOT_READ))
            continue
        elif tag == TILEMAPS_TAG and (files := _tilemaps(payload)) is not None:
            field, value = "tilemaps", files
        elif tag == GRAPHICS_TAG:
            refused.append(
                (level, f"a {GRAPHICS} setting of {quantity(length, 'byte')}")
            )
            continue
        elif tag == MAP_ARRIVAL_TAG:
            said = f"${payload[0]:02X}" if length == 1 else quantity(length, "byte")
            refused.append((level, f"a {MAP_ARRIVAL} of {said}"))
            continue
        elif tag == TILEMAPS_TAG:
            whole = length == 2 * TILEMAP_LAYERS
            said = _words(payload) if whole else quantity(length, "byte")
            refused.append((level, f"{TILEMAPS} of {said}"))
            continue
        else:
            refused.append((level, f"a setting of tag ${tag:02X}"))
            continue
        if field in held:
            refused.append((level, f"its {field.replace('_', ' ')} given again"))
            continue
        held[field] = value
    settings = {
        level: LevelSettings(level, **fields)  # type: ignore[arg-type]
        for level, fields in sorted(levels.items())
        if fields
    }
    return Settings(settings, tuple(refused)), at + 1


@dataclass(frozen=True)
class _Payload:
    """The settings the plan leaves the project with, by level, and whether
    they differ from the project's."""

    target: Mapping[int, LevelSettings]
    changed: bool


def _parts(one: LevelSettings | None) -> dict[str, object]:
    if one is None:
        return {}
    parts: dict[str, object] = {}
    if one.graphics is not None:
        parts[GRAPHICS] = one.graphics
    if one.map_arrival is not None:
        parts[MAP_ARRIVAL] = one.map_arrival
    if one.tilemaps is not None:
        parts[TILEMAPS] = one.tilemaps
    return parts


def _detail(have: LevelSettings | None, want: LevelSettings | None) -> str:
    """What changes of a level's settings, by part."""
    before, after = _parts(have), _parts(want)
    said = []
    for part in (GRAPHICS, MAP_ARRIVAL, TILEMAPS):
        if before.get(part) == after.get(part):
            continue
        if part not in after:
            said.append(f"{part} {PUT_BACK}: the cartridge has none")
        elif part == GRAPHICS:
            slots = sum(file is not None for file in after[part])  # type: ignore[attr-defined]
            said.append(f"{GRAPHICS} of {quantity(slots, 'slot')}")
        elif part == TILEMAPS:
            said.append(f"{TILEMAPS} {_tilemap_files(after[part])}")  # type: ignore[arg-type]
        else:
            said.append(f"{MAP_ARRIVAL} {MAP_ARRIVALS[after[part]]}")  # type: ignore[index]
    return "; ".join(said)


def _tilemap_files(files: tuple[int | None, ...]) -> str:
    """A tilemaps setting in words: ``Layer 2 LZ2 $E5, Layer 3 the
    tileset's``."""
    return ", ".join(
        f"Layer {layer} {THE_TILESETS if file is None else lz2_name(file)}"
        for layer, file in zip((2, 3), files, strict=True)
    )


def _subject(level: int) -> str:
    return f"Level {level_name(level)}"


class LevelSettingsKind:
    """The list of Advanced level settings."""

    id = "level-settings"
    title = "Level settings"

    def read(self, rom: Rom) -> Reading:
        if not held(rom, ADVANCED_LEVEL_SETTINGS):
            return Reading(Settings({}))
        address = identity(rom, ADVANCED_LEVEL_SETTINGS).place(LIST)
        at, data = rom.stream(address, carries=False)
        try:
            settings, length = parse(data, carries_tilemaps(rom))
        except ValueError as error:
            raise CannotLocate(
                f"{LIST} at ${address:06X} does not parse: {error}"
            ) from None
        return Reading(settings, ((at, at + length),))

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        mine: Settings = theirs.content  # type: ignore[assignment]
        try:
            have = read_settings(view)
            declared = declared_in(view)
        except (LevelSettingsError, GraphicsError) as error:
            return KindPlan(problems=(str(error),))
        skipped = [
            Item(_subject(level), f"not imported: {why}") for level, why in mine.refused
        ]
        target: dict[int, LevelSettings] = {}
        for level, one in mine.levels.items():
            graphics = one.graphics
            try:
                check_declared((one,), declared)
            except SettingsError as error:
                skipped.append(
                    Item(_subject(level), f"{GRAPHICS} not imported: {error}")
                )
                graphics = None
            kept = replace(one, graphics=graphics)
            if kept != LevelSettings(level):
                target[level] = kept
        lands = [
            Item(_subject(level), _detail(have.get(level), target.get(level)))
            for level in sorted(have.keys() | target.keys())
            if have.get(level) != target.get(level)
        ]
        changed = bool(lands)
        replaces = (RECORDS,) if changed and have and view.holds(RECORDS) else ()
        on = ADVANCED_LEVEL_SETTINGS.id in view.project.feature_state
        features = (ADVANCED_LEVEL_SETTINGS.id,) if target and not on else ()
        return KindPlan(
            lands=tuple(lands),
            skipped=tuple(skipped),
            replaces=replaces,
            features=features,
            payload=_Payload(target, changed),
        )

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        payload: _Payload = plan.payload  # type: ignore[assignment]
        if payload.changed:
            level_settings.set_settings(workspace, payload.target.values())

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        target = plan.payload.target  # type: ignore[attr-defined]
        found = built.levels  # type: ignore[attr-defined]
        return tuple(
            f"{_subject(level)}: the build has "
            + _detail(target.get(level), found.get(level))
            for level in sorted(target.keys() | found.keys())
            if target.get(level) != found.get(level)
        )


LEVEL_SETTINGS = LevelSettingsKind()
