"""The Level settings kind of the ROM import: the list of Advanced level
settings, ``YI_AdvancedLevelSettings_Records``, as
:func:`yi_tools.advanced_level_settings.decode` reads it: each level's graphics
setting, map arrival, tilemaps, middle rings' checkpoints, pause menu items,
Rotating Doors' exits and Yoshi mode, all in the one records file
(:mod:`shiny_egg.level_settings`), and the Yoshi modes the list names
(:mod:`shiny_egg.rom_import.yoshi_modes`).
Its music is read and not imported: an added music ID plays a song the import
does not bring.

**Only an image built by this editor with the feature on holds a list**
(``docs/yi/advanced-level-settings.md``). Whether it does the feature tells
(:func:`yi_tools.advanced_level_settings.identify`, asked through
:mod:`shiny_egg.rom_import.identify`): an image that does not hold it has no
list, and its content is no settings; one that holds part of it is
:class:`~yi_tools.foreign.CannotLocate`. The list is at the place the
identification gives. An image built without Advanced level Yoshi
settings has the default mode alone: a Yoshi mode entry in its list is one
its code never reads, and is skipped.

**The list is read** entry by entry to its ``$FF`` within its bank, which
its readers do not leave; the room the build gives it ends at a label the
image does not say. An entry the model cannot hold (another tag, a graphics
setting of another length, an arrival past ``$09``, tilemaps of another
length or naming a file past the table, checkpoints that are not one to
:data:`~yi_tools.advanced_level_settings.MAX_RINGS` rings of six bytes or
that :func:`~yi_tools.advanced_level_settings.checked` refuses, music that is
not one of :data:`~yi_tools.custom_songs.ADDED_SETTINGS`, pause menu items
neither ``$00`` nor ``$01``, doors that are not four warps of four bytes or
that ``checked`` refuses, a level and
tag given again, which Find never reaches) is skipped by name; a list that
does not parse is :class:`~yi_tools.foreign.CannotLocate`.

**The plan** makes the project's settings the image's: a level the image has
no entry for loses the project's, the cartridge having none. A graphics
setting or a tilemaps setting naming an added file the project, as the kinds
planned before leave it, does not declare is skipped for that level by the
build's own rule
(:func:`yi_tools.advanced_level_settings.check_declared`). Any setting
landing asks for Advanced level settings, an added Yoshi mode for Advanced
level Yoshi settings on it, and one of a level Additional
level IDs adds, or one leading to one
(:func:`yi_tools.advanced_level_settings.levels_named`), for that feature too,
with Expandable levels it is built on
(:func:`yi_tools.advanced_level_settings.check_built`). It writes through
:func:`shiny_egg.level_settings.set_settings`. An image whose code reads no
checkpoints restarts every ring as the stock game does: with the feature
on, once every kind is applied, the rings are given that
(:func:`shiny_egg.rom_import.importer.apply_import`), and its checkpoints
are not compared. The Yoshi modes are the image's too, in the same step.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from shiny_egg import level_settings
from shiny_egg.added_files import declared_in
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.level_settings import (
    MAP_ARRIVALS,
    RECORDS,
    LevelSettingsError,
    read_settings,
)
from shiny_egg.levels import added_features
from shiny_egg.levels import label as level_name
from shiny_egg.rom_import import yoshi_modes
from shiny_egg.rom_import.identify import held, identity
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading
from shiny_egg.tilemap_catalog import tilemap_name
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace, WorkspaceView
from shiny_egg.yoshi_modes import Modes
from shiny_egg.yoshi_modes import files as mode_files
from shiny_egg.yoshi_modes import read as read_modes
from yi_tools.advanced_level_settings import (
    ARRIVALS,
    CHECKPOINT_LENGTH,
    CHECKPOINTS_TAG,
    DOOR_LENGTH,
    DOORS,
    DOORS_TAG,
    END,
    GRAPHICS_SLOTS,
    GRAPHICS_TAG,
    LIST,
    MAP_ARRIVAL_TAG,
    MUSIC_TAG,
    PAUSE_ITEMS_TAG,
    TILEMAP_LAYERS,
    TILEMAPS_TAG,
    TILESET_FILE,
    YOSHI_MODE_TAG,
    Checkpoint,
    DoorWarp,
    LevelSettings,
    SettingsError,
    check_declared,
    checked,
    checkpoints_of,
    doors_of,
    levels_named,
    tilemap_files,
)
from yi_tools.custom_songs import ADDED_SETTINGS, spelled
from yi_tools.features import (
    ADVANCED_LEVEL_SETTINGS,
    ADVANCED_LEVEL_YOSHI_SETTINGS,
)
from yi_tools.foreign import CannotLocate, Rom
from yi_tools.level_data import ADDED_LEVELS, ANY_LEVEL
from yi_tools.yoshi_modes import BUILT, VALUES, YoshiModesError

#: An entry's head: its level, its tag, its payload's length.
HEAD = 3
#: How a plan names each setting.
GRAPHICS = "graphics"
MAP_ARRIVAL = "map arrival"
TILEMAPS = "tilemaps"
CHECKPOINTS = "checkpoints"
MUSIC = "music"
PAUSE_ITEMS = "pause menu items"
DOOR_EXITS = "Rotating Doors' exits"
YOSHI_MODE = "Yoshi mode"
#: Why a Yoshi mode entry of an image built without the modes is skipped.
YOSHI_MODE_NOT_READ = f"a {YOSHI_MODE}, which the original game does not have"
#: Why a music entry the image plays is not imported.
MUSIC_NOT_BROUGHT = "music ID {music}, as the song it plays is not imported either"
THE_TILESETS = "the tileset's"


@dataclass(frozen=True)
class Settings:
    """The list's settings, by level, and the entries the model cannot hold,
    each a level and why."""

    levels: Mapping[int, LevelSettings]
    refused: tuple[tuple[int, str], ...] = ()
    #: Whether the image holds the feature, whose code reads checkpoints: one
    #: that does not restarts every ring as the stock game does.
    carried: bool = True
    #: The image's Yoshi modes; ``None`` for one built without them, whose
    #: default is :attr:`default`.
    modes: Modes | None = None
    #: The default mode's numbers as the image's code loads them, in one built
    #: without the modes.
    default: yoshi_modes.Numbers = ()

    @property
    def mode_numbers(self) -> tuple[yoshi_modes.Numbers, ...]:
        """The numbers of each of the image's modes, the default first."""
        if self.modes is None:
            return (self.default,)
        return tuple(mode.values for mode in self.modes.all)


def _tilemaps(payload: bytes) -> tuple[int | None, ...] | None:
    """A tilemaps payload's two files, ``None`` for the tileset's; ``None``
    for one of another length or naming a file the setting may not."""
    if len(payload) != 2 * TILEMAP_LAYERS:
        return None
    words = [int.from_bytes(payload[at : at + 2], "little") for at in (0, 2)]
    if any(
        word != TILESET_FILE and word not in tilemap_files(layer)
        for layer, word in zip((2, 3), words, strict=True)
    ):
        return None
    return tuple(None if word == TILESET_FILE else word for word in words)


def _checkpoints(level: int, payload: bytes) -> tuple[Checkpoint, ...] | None:
    """A checkpoints payload's rings; ``None`` for one that is not one to
    :data:`~yi_tools.advanced_level_settings.MAX_RINGS` rings of six bytes,
    or that the model refuses."""
    if not payload or len(payload) % CHECKPOINT_LENGTH:
        return None
    rings = checkpoints_of(payload)
    try:
        checked((LevelSettings(level, checkpoints=rings),))
    except SettingsError:
        return None
    return rings


def _doors(level: int, payload: bytes) -> tuple[DoorWarp, ...] | None:
    """A doors payload's warps; ``None`` for one that is not
    :data:`~yi_tools.advanced_level_settings.DOORS` of four bytes, or that
    the model refuses."""
    if len(payload) != DOORS * DOOR_LENGTH:
        return None
    doors = doors_of(payload)
    try:
        checked((LevelSettings(level, doors=doors),))
    except SettingsError:
        return None
    return doors


def _words(payload: bytes) -> str:
    return ", ".join(
        f"${int.from_bytes(payload[at : at + 2], 'little'):04X}"
        for at in range(0, len(payload) - 1, 2)
    )


def parse(data: bytes, modes: int | None = None) -> tuple[Settings, int]:
    """The settings of the list at the start of ``data``, all it may reach,
    and the bytes it takes, its ``$FF`` included; a Yoshi mode entry is
    skipped unless it names one of the image's added ``modes``, as many as
    given (``None`` where its code reads none), and a music entry in any
    case. ``ValueError`` for a list that does not parse: it runs past
    ``data``, or an entry names no level."""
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
        if level not in ANY_LEVEL:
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
        elif tag == TILEMAPS_TAG and (files := _tilemaps(payload)) is not None:
            field, value = "tilemaps", files
        elif (
            tag == CHECKPOINTS_TAG
            and (rings := _checkpoints(level, payload)) is not None
        ):
            field, value = "checkpoints", rings
        elif tag == PAUSE_ITEMS_TAG and payload in (b"\x00", b"\x01"):
            field, value = "pause_items_locked", payload == b"\x01"
        elif tag == DOORS_TAG and (warps := _doors(level, payload)) is not None:
            field, value = "doors", warps
        elif tag == YOSHI_MODE_TAG and modes is None:
            refused.append((level, YOSHI_MODE_NOT_READ))
            continue
        elif tag == YOSHI_MODE_TAG and length == 1 and 1 <= payload[0] <= modes:
            field, value = "yoshi_mode", payload[0]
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
        elif tag == CHECKPOINTS_TAG:
            refused.append((level, f"{CHECKPOINTS} of {quantity(length, 'byte')}"))
            continue
        elif tag == PAUSE_ITEMS_TAG:
            said = f"${payload[0]:02X}" if length == 1 else quantity(length, "byte")
            refused.append((level, f"{PAUSE_ITEMS} of {said}"))
            continue
        elif tag == DOORS_TAG:
            whole = length == DOORS * DOOR_LENGTH
            said = payload.hex(" ").upper() if whole else quantity(length, "byte")
            refused.append((level, f"{DOOR_EXITS} of {said}"))
            continue
        elif tag == YOSHI_MODE_TAG:
            said = f"${payload[0]:02X}" if length == 1 else quantity(length, "byte")
            refused.append((level, f"a {YOSHI_MODE} of {said}"))
            continue
        elif tag == MUSIC_TAG:
            if length != 1:
                why = f"{MUSIC} of {quantity(length, 'byte')}"
            elif payload[0] not in ADDED_SETTINGS:
                why = f"{MUSIC} of {spelled(payload[0])}"
            else:
                why = MUSIC_NOT_BROUGHT.format(music=spelled(payload[0]))
            refused.append((level, why))
            continue
        else:
            refused.append((level, f"a setting of tag ${tag:02X}"))
            continue
        if field in held:
            named = {
                PAUSE_ITEMS_TAG: PAUSE_ITEMS,
                DOORS_TAG: DOOR_EXITS,
                YOSHI_MODE_TAG: YOSHI_MODE,
            }.get(tag, field.replace("_", " "))
            refused.append((level, f"its {named} given again"))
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
    """The settings the plan leaves the project with, by level, whether
    they differ from the project's, whether the image's code reads
    checkpoints, and the Yoshi modes it leaves the project with."""

    target: Mapping[int, LevelSettings]
    changed: bool
    carried: bool
    modes: Modes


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
    if one.checkpoints is not None:
        parts[CHECKPOINTS] = one.checkpoints
    if one.music is not None:
        parts[MUSIC] = one.music
    if one.pause_items_locked is not None:
        parts[PAUSE_ITEMS] = one.pause_items_locked
    if one.doors is not None:
        parts[DOOR_EXITS] = one.doors
    if one.yoshi_mode is not None:
        parts[YOSHI_MODE] = one.yoshi_mode
    return parts


def _detail(have: LevelSettings | None, want: LevelSettings | None) -> str:
    """What changes of a level's settings, by part."""
    before, after = _parts(have), _parts(want)
    said = []
    for part in (
        GRAPHICS,
        MAP_ARRIVAL,
        TILEMAPS,
        CHECKPOINTS,
        MUSIC,
        PAUSE_ITEMS,
        DOOR_EXITS,
        YOSHI_MODE,
    ):
        if before.get(part) == after.get(part):
            continue
        if part not in after:
            said.append(f"{part} {PUT_BACK}: the original game has none")
        elif part == GRAPHICS:
            slots = sum(file is not None for file in after[part])  # type: ignore[attr-defined]
            said.append(f"{GRAPHICS} of {quantity(slots, 'slot')}")
        elif part == TILEMAPS:
            said.append(f"{TILEMAPS} {_tilemap_files(after[part])}")  # type: ignore[arg-type]
        elif part == CHECKPOINTS:
            rings = quantity(len(after[part]), "middle ring")  # type: ignore[arg-type]
            said.append(f"{CHECKPOINTS} of {rings}")
        elif part == PAUSE_ITEMS:
            said.append(f"{PAUSE_ITEMS} {'locked' if after[part] else 'unlocked'}")
        elif part == DOOR_EXITS:
            leads = ", ".join(level_name(door.level) for door in after[part])  # type: ignore[attr-defined]
            said.append(f"{DOOR_EXITS} to levels {leads}")
        elif part == YOSHI_MODE:
            said.append(f"{YOSHI_MODE} ${after[part]:02X}")
        else:
            said.append(f"{MAP_ARRIVAL} {MAP_ARRIVALS[after[part]]}")  # type: ignore[index]
    return "; ".join(said)


def _tilemap_files(files: tuple[int | None, ...]) -> str:
    """A tilemaps setting in words: ``Layer 2 LZ2 $E5, Layer 3 the
    tileset's``."""
    return ", ".join(
        f"Layer {layer} {THE_TILESETS if file is None else tilemap_name(file)}"
        for layer, file in zip((2, 3), files, strict=True)
    )


def _subject(level: int) -> str:
    return f"Level {level_name(level)}"


class LevelSettingsKind:
    """The list of Advanced level settings, and the Yoshi modes it names."""

    id = "level-settings"
    title = "Level settings"

    def read(self, rom: Rom) -> Reading:
        if not held(rom, ADVANCED_LEVEL_SETTINGS):
            default, claims = yoshi_modes.read_operands(rom, VALUES)
            return Reading(Settings({}, carried=False, default=default), claims)
        address = identity(rom, ADVANCED_LEVEL_SETTINGS).place(LIST)
        at, data = rom.stream(address, carries=False)
        modes, default = None, ()
        if held(rom, ADVANCED_LEVEL_YOSHI_SETTINGS):
            table = identity(rom, ADVANCED_LEVEL_YOSHI_SETTINGS).place(BUILT)
            modes, claims = yoshi_modes.read(rom, table)
        else:
            default, claims = yoshi_modes.read_operands(rom, VALUES)
        try:
            settings, length = parse(data, None if modes is None else len(modes.added))
        except ValueError as error:
            raise CannotLocate(
                f"{LIST} at ${address:06X} does not parse: {error}"
            ) from None
        settings = replace(settings, modes=modes, default=default)
        return Reading(settings, ((at, at + length), *claims))

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        mine: Settings = theirs.content  # type: ignore[assignment]
        cartridge: Settings = stock.content  # type: ignore[assignment]
        try:
            have = read_settings(view)
            declared = declared_in(view)
            have_modes = read_modes(view)
        except (LevelSettingsError, GraphicsError, YoshiModesError) as error:
            return KindPlan(problems=(str(error),))
        skipped = [
            Item(_subject(level), f"not imported: {why}") for level, why in mine.refused
        ]
        target: dict[int, LevelSettings] = {}
        for level, one in mine.levels.items():
            kept = one
            for field, label in (("graphics", GRAPHICS), ("tilemaps", TILEMAPS)):
                try:
                    check_declared(
                        (
                            replace(
                                LevelSettings(level), **{field: getattr(one, field)}
                            ),
                        ),
                        declared,
                    )
                except SettingsError as error:
                    skipped.append(
                        Item(_subject(level), f"{label} not imported: {error}")
                    )
                    kept = replace(kept, **{field: None})
            if kept != LevelSettings(level):
                target[level] = kept
        lands = [
            Item(_subject(level), _detail(have.get(level), target.get(level)))
            for level in sorted(have.keys() | target.keys())
            if have.get(level) != target.get(level)
        ]
        held_modes = mine.modes
        if held_modes is None:
            held_modes, refused = yoshi_modes.default_alone(
                mine.default, cartridge.default
            )
            skipped += refused
        modes = yoshi_modes.wanted(held_modes, have_modes)
        lands += yoshi_modes.lands(have_modes, modes, cartridge.default)
        written = mode_files(view, modes)
        changed = bool(lands)
        replaces = tuple(
            path
            for path in (RECORDS, *written)
            if changed and view.holds(path) and (have or path != RECORDS)
        )
        state = view.project.feature_state
        features = tuple(
            one.id
            for one, needed in (
                (ADVANCED_LEVEL_SETTINGS, target or modes.added),
                (ADVANCED_LEVEL_YOSHI_SETTINGS, modes.added),
            )
            if needed and one.id not in state
        )
        if any(levels_named(one) & set(ADDED_LEVELS) for one in target.values()):
            features += added_features(state)
        return KindPlan(
            lands=tuple(lands),
            skipped=tuple(skipped),
            replaces=replaces,
            features=features,
            payload=_Payload(target, changed, mine.carried, modes),
        )

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        payload: _Payload = plan.payload  # type: ignore[assignment]
        if payload.changed:
            modes = mode_files(workspace, payload.modes)
            level_settings.set_settings(workspace, payload.target.values(), modes)

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        payload: _Payload = plan.payload  # type: ignore[assignment]
        target, found = payload.target, built.levels  # type: ignore[attr-defined]
        if not payload.carried:
            # The rings were given the stock game's checkpoints after the
            # kinds were applied: no part of the image's list.
            target, found = _without_checkpoints(target), _without_checkpoints(found)
        said = tuple(
            f"{_subject(level)}: the built cartridge has "
            + _detail(target.get(level), found.get(level))
            for level in sorted(target.keys() | found.keys())
            if target.get(level) != found.get(level)
        )
        return said + yoshi_modes.differences(payload.modes, built.mode_numbers)  # type: ignore[attr-defined]


def _without_checkpoints(
    settings: Mapping[int, LevelSettings],
) -> dict[int, LevelSettings]:
    """``settings`` with no checkpoints, a level left with no setting
    dropped."""
    kept = {level: replace(one, checkpoints=None) for level, one in settings.items()}
    return {level: one for level, one in kept.items() if one != LevelSettings(level)}


LEVEL_SETTINGS = LevelSettingsKind()
