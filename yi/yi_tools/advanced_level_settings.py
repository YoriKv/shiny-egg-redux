"""Advanced level settings: what a build's levels have beyond their headers.

With the feature on (:data:`yi_tools.features.ADVANCED_LEVEL_SETTINGS`), the
cartridge carries a list with an entry per setting a level has, which
``YI/Features/AdvancedLevelSettings_Records.asm`` assembles from
``AdvancedLevelSettings/Records.asm`` on the include path. The source's own
holds no entry; a build given settings writes its own (:func:`write_records`)
into its output directory, which the include path searches first.
``docs/yi/advanced-level-settings.md`` has the format.

:class:`LevelSettings` is one level's settings and :func:`checked` refuses a
set of them by name; :func:`check_declared` refuses a graphics slot or a
tilemap naming an added file (:func:`added_named`) the build does not
declare. :func:`fragment` is
the text the assembler reads, written with the source's macros so that it
counts every length itself, :func:`parse` reads it back and :func:`read` reads the
source's own; :func:`encode` is the bytes the assembler makes of it, which
the editor writes over a built list in place: the list is the last block of
its freespace region, so its start never moves and it may grow to
``YI_AdvancedLevelSettings_RecordsRoomEnd``. :func:`decode` reads that list
back. :func:`identify` tells the feature in a built image.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from yi_tools import yoshi_modes
from yi_tools.added_graphics import LZ2, LZ16, TILEMAP, AddedFile, AddedKind
from yi_tools.custom_songs import ADDED_SETTINGS
from yi_tools.features import (
    ADDITIONAL_LEVEL_IDS,
    ADVANCED_LEVEL_SETTINGS,
    ADVANCED_LEVEL_YOSHI_SETTINGS,
    CUSTOM_AUDIO,
    EXPANDABLE_GRAPHICS,
)
from yi_tools.level_data import ADDED_LEVELS, ANY_LEVEL, LEVELS, built_levels
from yi_tools.paths import DEFAULTS, GAME_FOLDER, write_overlay
from yi_tools.sites import (
    JML,
    JSL,
    LDA_LONG_X,
    CannotLocate,
    Holding,
    Hook,
    Identified,
    Site,
    Step,
    agreed,
    hook_ranges,
    hooked,
    listed,
)

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

#: The graphics setting's slots: direct page ``$10``-``$1C`` as
#: ``CODE_load_level_gfx`` fills it (BG1's three, BG2's two, BG3's two, the
#: sprite set's six).
GRAPHICS_SLOTS = 13
#: The slots that decompress as LZ16, the rest as LZ2: the level's scene
#: program, at offset 0 of ``DATA_scene_gfx_layout``.
LZ16_SLOTS = frozenset({3, 4, 7, 8, 9, 10, 11, 12})
#: The file numbers a slot may name; ``$FF`` in the list is "the header's".
FILES = range(0x00, 0xFF)
#: The arrivals a map arrival may name: a screen exit's arrival states, which
#: ``CODE_04DB68`` maps through ``DATA_04DB52``, but for ``$0A``, Raphael's
#: room's, which does not load from the map.
ARRIVALS = range(0x00, 0x0A)
#: The file numbers a tilemap may name: the rows of
#: ``DATA_lz2_compressed_gfx_ptrs``, which ``CODE_lz2_decompress_to_sram``
#: reads a 16-bit number from, and the added tilemaps' numbers, which
#: continue them (:data:`yi_tools.added_graphics.TILEMAP`); ``$FFFF`` in the
#: list is "the tileset's". Layer 3's is never file 0, which its loader takes
#: for no file (:func:`tilemap_files`).
TILEMAP_FILES = range(0x0000, TILEMAP.last + 1)
#: The tilemaps setting's layers: Layer 2's file, then Layer 3's.
TILEMAP_LAYERS = 2
#: The middle rings a checkpoints setting may hold: six bytes each in a
#: payload of at most 255.
MAX_RINGS = 42
#: A level's columns and rows: a cell's X and Y.
COLUMNS = range(0x00, 0x100)
ROWS = range(0x00, 0x80)
#: The arrivals a checkpoint may name: a screen exit's, ``DATA_04DB52``'s
#: entries, Raphael's room's ``$0A`` among them, since the restart enters as
#: a screen exit does.
CHECKPOINT_ARRIVALS = range(0x00, 0x0B)
#: The Rotating Doors a doors setting has a warp for, in
#: ``DATA_rotating_door_warps``' order.
DOORS = 4
#: The Yoshi modes a level may name: the added ones' numbers.
YOSHI_MODES = yoshi_modes.ADDED

#: Where a build writes the fragment, under its output directory: the root
#: the include path gets.
SETTINGS_DIR = ".advanced-level-settings"
#: The fragment, relative to that root and to the source's defaults.
RECORDS = PurePosixPath("AdvancedLevelSettings/Records.asm")
#: The source's fragment, relative to the source root.
SOURCE_RECORDS = PurePosixPath(GAME_FOLDER, DEFAULTS) / RECORDS


def tilemap_files(layer: int) -> range:
    """The file numbers the tilemaps setting may name for ``layer``, 2 or 3."""
    return TILEMAP_FILES[1:] if layer == 3 else TILEMAP_FILES


class SettingsError(ValueError):
    """Settings the cartridge cannot carry, named."""


@dataclass(frozen=True)
class Checkpoint:
    """A middle ring's checkpoint: the ring's cell, as its sprite record gives
    it, and where a restart after touching it enters, a midway record's four
    bytes: the level-data ID, the cell and the arrival state."""

    ring_x: int
    ring_y: int
    level: int
    x: int
    y: int
    arrival: int

    def payload(self) -> bytes:
        """Its six bytes in the list."""
        return bytes(
            (self.ring_x, self.ring_y, self.level, self.x, self.y, self.arrival)
        )


@dataclass(frozen=True)
class DoorWarp:
    """Where one of a level's Rotating Doors leads, a screen exit's four
    bytes: the level-data ID, the cell and the arrival state."""

    level: int
    x: int
    y: int
    arrival: int

    def payload(self) -> bytes:
        """Its four bytes in the list."""
        return bytes((self.level, self.x, self.y, self.arrival))


@dataclass(frozen=True)
class LevelSettings:
    """One level's settings, each ``None`` where the level has none.

    ``graphics`` is the file each of the thirteen slots loads, ``None`` for a
    slot that keeps the file its header gives. ``map_arrival`` is the arrival
    state the level is entered in from the world map, in place of the level
    intro. ``tilemaps`` is the file Layer 2's tilemap and Layer 3's
    decompress, ``None`` for a layer that keeps the file its tileset gives.
    ``checkpoints`` is one entry a middle ring of the level: a restart after
    touching it enters there. ``music`` is the added music ID
    (:data:`~yi_tools.custom_songs.ADDED_SETTINGS`) the level loads in place
    of its header's. ``pause_items_locked`` is whether the pause menu's items
    are locked in the level, in place of its music ID's rule
    (:mod:`yi_tools.item_locks`). ``doors`` is where each of its four Rotating
    Doors leads, in place of ``DATA_rotating_door_warps``. ``yoshi_mode`` is
    the number of the added Yoshi mode (:mod:`yi_tools.yoshi_modes`) it is
    played in, in place of the default, which only a build with
    :data:`~yi_tools.features.ADVANCED_LEVEL_YOSHI_SETTINGS` carries.
    """

    level: int
    graphics: tuple[int | None, ...] | None = None
    map_arrival: int | None = None
    tilemaps: tuple[int | None, ...] | None = None
    checkpoints: tuple[Checkpoint, ...] | None = None
    music: int | None = None
    pause_items_locked: bool | None = None
    doors: tuple[DoorWarp, ...] | None = None
    yoshi_mode: int | None = None


def checked(settings: Iterable[LevelSettings]) -> tuple[LevelSettings, ...]:
    """``settings`` ascending by level. Refuses, by level, one that is no
    level of any build (:data:`SETTABLE`), one given twice or given no
    setting, a graphics setting that is not thirteen files, a file number
    outside ``$00``-``$FE``, a map arrival outside ``$00``-``$09``, tilemaps
    that are not two files of :func:`tilemap_files`, checkpoints of no
    ring or more than :data:`MAX_RINGS`, of two rings on one cell, or naming
    a level, a cell or an arrival out of range, music that is no added
    music ID, pause items neither unlocked nor locked, doors that are not
    :data:`DOORS` warps or name a level, a cell or an arrival out of range,
    and a Yoshi mode that is no added one's number. Whether a build has the
    levels named is :func:`check_built`'s, and the mode
    :func:`check_yoshi_modes`'."""
    seen: dict[int, LevelSettings] = {}
    for one in settings:
        if one.level not in SETTABLE:
            raise SettingsError(
                f"level {one.level:#04x} has settings, but a level is a "
                f"level-data ID, {_spelled(SETTABLE)}"
            )
        name = f"level ${one.level:02X}"
        if one.level in seen:
            raise SettingsError(f"{name} is given settings twice")
        if one == LevelSettings(one.level):
            raise SettingsError(f"{name} is given no setting")
        if one.graphics is not None:
            _check_graphics(name, one.graphics)
        if one.tilemaps is not None:
            _check_tilemaps(name, one.tilemaps)
        if one.checkpoints is not None:
            _check_checkpoints(name, one.checkpoints)
        if one.map_arrival is not None and one.map_arrival not in ARRIVALS:
            raise SettingsError(
                f"{name}'s map arrival is {one.map_arrival:#x}; an arrival is $00-$09"
            )
        if one.music is not None and one.music not in ADDED_SETTINGS:
            raise SettingsError(
                f"{name}'s music is {one.music:#x}; an added music ID is "
                f"${ADDED_SETTINGS[0]:02X}-${ADDED_SETTINGS[-1]:02X}"
            )
        if one.pause_items_locked not in (None, False, True):
            raise SettingsError(
                f"{name}'s pause items are {one.pause_items_locked:#x}; they are "
                f"$00, unlocked, or $01, locked"
            )
        if one.doors is not None:
            _check_doors(name, one.doors)
        if one.yoshi_mode is not None and one.yoshi_mode not in YOSHI_MODES:
            raise SettingsError(
                f"{name}'s Yoshi mode is {one.yoshi_mode:#x}; an added Yoshi mode "
                f"is ${YOSHI_MODES[0]:02X}-${YOSHI_MODES[-1]:02X}"
            )
        seen[one.level] = one
    return tuple(seen[level] for level in sorted(seen))


def _check_graphics(name: str, graphics: tuple[int | None, ...]) -> None:
    if len(graphics) != GRAPHICS_SLOTS:
        raise SettingsError(
            f"{name}'s graphics name {len(graphics)} files; there "
            f"are {GRAPHICS_SLOTS} slots"
        )
    for slot, file in enumerate(graphics):
        if file is not None and file not in FILES:
            raise SettingsError(
                f"{name}'s graphics slot {slot} names file {file:#x}; "
                f"a file number is $00-$FE"
            )


def _check_tilemaps(name: str, tilemaps: tuple[int | None, ...]) -> None:
    if len(tilemaps) != TILEMAP_LAYERS:
        raise SettingsError(
            f"{name}'s tilemaps name {len(tilemaps)} files; there "
            f"are {TILEMAP_LAYERS} layers"
        )
    for layer, file in zip((2, 3), tilemaps, strict=True):
        allowed = tilemap_files(layer)
        if file is not None and file not in allowed:
            raise SettingsError(
                f"{name}'s Layer {layer} tilemap names file {file:#x}; a tilemap "
                f"file is ${allowed[0]:04X}-${allowed[-1]:04X}"
            )


def _check_checkpoints(name: str, checkpoints: tuple[Checkpoint, ...]) -> None:
    if not 1 <= len(checkpoints) <= MAX_RINGS:
        raise SettingsError(
            f"{name}'s checkpoints are {len(checkpoints)} rings; a level's are "
            f"1 to {MAX_RINGS}"
        )
    rings: set[tuple[int, int]] = set()
    for one in checkpoints:
        ring = f"{name}'s ring at X ${one.ring_x:02X}, Y ${one.ring_y:02X}"
        for what, value, allowed in (
            ("ring's X cell", one.ring_x, COLUMNS),
            ("ring's Y cell", one.ring_y, ROWS),
            ("X cell", one.x, COLUMNS),
            ("Y cell", one.y, ROWS),
        ):
            if value not in allowed:
                raise SettingsError(
                    f"{name}'s checkpoint names {what} {value:#x}; it is "
                    f"${allowed[0]:02X}-${allowed[-1]:02X}"
                )
        if (one.ring_x, one.ring_y) in rings:
            raise SettingsError(f"{ring} has two checkpoints")
        rings.add((one.ring_x, one.ring_y))
        if one.level not in ANY_LEVEL:
            raise SettingsError(
                f"{ring} restarts in level {one.level:#x}; a level is a "
                f"level-data ID, {_spelled(ANY_LEVEL)}"
            )
        if one.arrival not in CHECKPOINT_ARRIVALS:
            raise SettingsError(
                f"{ring} restarts in arrival {one.arrival:#x}; an arrival is "
                f"$00-${CHECKPOINT_ARRIVALS[-1]:02X}"
            )


def _check_doors(name: str, doors: tuple[DoorWarp, ...]) -> None:
    if len(doors) != DOORS:
        raise SettingsError(f"{name}'s doors are {len(doors)} warps; there are {DOORS}")
    for number, one in enumerate(doors, 1):
        door = f"{name}'s door {number}"
        if one.level not in ANY_LEVEL:
            raise SettingsError(
                f"{door} leads to level {one.level:#x}; a level is a "
                f"level-data ID, {_spelled(ANY_LEVEL)}"
            )
        for what, value, allowed in (
            ("X cell", one.x, COLUMNS),
            ("Y cell", one.y, ROWS),
            ("arrival", one.arrival, CHECKPOINT_ARRIVALS),
        ):
            if value not in allowed:
                raise SettingsError(
                    f"{door} names {what} {value:#x}; it is "
                    f"${allowed[0]:02X}-${allowed[-1]:02X}"
                )


def _spelled(levels: tuple[int, ...]) -> str:
    """``levels``, the cartridge's and those Additional level IDs adds, as a
    refusal names them."""
    return (
        f"${LEVELS[0]:02X}-${LEVELS[-1]:02X} or with {ADDITIONAL_LEVEL_IDS.name} "
        f"${ADDED_LEVELS[0]:02X}-${levels[-1]:02X}"
    )


def check_built(settings: Iterable[LevelSettings], features: Iterable[str]) -> None:
    """Refuses, by level, a setting of a level, or one leading to a level
    (:func:`levels_named`), that a build with ``features`` on does not have
    (:func:`yi_tools.level_data.built_levels`), a tilemap naming an added
    tilemap without Expandable graphics, and music without Custom audio."""
    features = tuple(features)
    have = built_levels(features)
    tilemaps = EXPANDABLE_GRAPHICS.on(features)
    for one in settings:
        if missing := sorted(levels_named(one) - set(have)):
            raise SettingsError(
                f"level ${one.level:02X}'s settings name levels "
                f"{', '.join(f'${level:02X}' for level in missing)}, which only a "
                f"build with {ADDITIONAL_LEVEL_IDS.name} has"
            )
        for layer, file in zip((2, 3), one.tilemaps or (), strict=False):
            if not tilemaps and file in TILEMAP.numbers:
                raise SettingsError(
                    f"level ${one.level:02X}'s Layer {layer} tilemap names "
                    f"{TILEMAP.file_name(file)}, which only a build with "
                    f"{EXPANDABLE_GRAPHICS.name} on carries"
                )
        if one.music is not None and not CUSTOM_AUDIO.on(features):
            raise SettingsError(
                f"level ${one.level:02X}'s music is the added music ID "
                f"${one.music:02X}, which only a build with {CUSTOM_AUDIO.name} on "
                "carries"
            )


def levels_named(one: LevelSettings) -> set[int]:
    """The levels ``one`` names: its own, those its checkpoints restart in and
    those its doors lead to."""
    return {
        one.level,
        *(ring.level for ring in one.checkpoints or ()),
        *(door.level for door in one.doors or ()),
    }


def check_declared(
    settings: Iterable[LevelSettings], declared: Iterable[AddedFile]
) -> None:
    """Refuses, by level and slot or layer, a graphics slot or a tilemap
    naming a number of its kind's added range (``docs/yi/added-graphics.md``)
    that ``declared`` does not hold: the game would read a gap row, or past
    the rows."""
    held = {(one.kind, one.number) for one in declared}
    for one in settings:
        for where, kind, file in added_named(one):
            if (kind, file) not in held:
                raise SettingsError(
                    f"level ${one.level:02X}'s {where} names "
                    f"{kind.file_name(file)}, which the project does not declare"
                )


def check_yoshi_modes(settings: Iterable[LevelSettings], count: int | None) -> None:
    """Refuses, by level and mode, a Yoshi mode a build with ``count`` added
    ones does not have: the game would load a mode from past their table.
    With ``None``, for a build without Advanced level Yoshi settings, any."""
    settings = tuple(settings)
    if count is None:
        if named := [one.level for one in settings if one.yoshi_mode is not None]:
            raise SettingsError(
                f"levels {', '.join(f'${level:02X}' for level in named)} name a "
                f"Yoshi mode, which only a build with "
                f"{ADVANCED_LEVEL_YOSHI_SETTINGS.name} on carries"
            )
        return
    for one in settings:
        if one.yoshi_mode is not None and one.yoshi_mode > count:
            raise SettingsError(
                f"level ${one.level:02X}'s Yoshi mode is ${one.yoshi_mode:02X}, "
                f"which the project does not have"
            )


def added_named(one: LevelSettings) -> list[tuple[str, AddedKind, int]]:
    """Each graphics slot and tilemap of ``one`` naming a number of its
    kind's added range, a slot's kind by :data:`LZ16_SLOTS`: where, as a
    refusal says it, the kind and the number."""
    named = [
        (f"graphics slot {slot}", LZ16 if slot in LZ16_SLOTS else LZ2, file)
        for slot, file in enumerate(one.graphics or ())
    ]
    named += [
        (f"Layer {layer} tilemap", TILEMAP, file)
        for layer, file in zip((2, 3), one.tilemaps or (), strict=False)
    ]
    return [(where, kind, file) for where, kind, file in named if file in kind.numbers]


#: The graphics setting's tag.
GRAPHICS_TAG = 0x01
#: The map arrival's tag.
MAP_ARRIVAL_TAG = 0x02
#: The tilemaps setting's tag.
TILEMAPS_TAG = 0x03
#: The checkpoints setting's tag.
CHECKPOINTS_TAG = 0x04
#: The music setting's tag.
MUSIC_TAG = 0x05
#: The pause items setting's tag.
PAUSE_ITEMS_TAG = 0x06
#: The doors setting's tag.
DOORS_TAG = 0x07
#: The Yoshi mode setting's tag, Advanced level Yoshi settings'.
YOSHI_MODE_TAG = 0x08
#: A checkpoint's bytes in the list.
CHECKPOINT_LENGTH = 6
#: A door's bytes in the list.
DOOR_LENGTH = 4
#: What ends the list, in an entry's level byte; also a graphics slot's
#: "the header's file".
END = 0xFF
#: The levels a setting may be of: every level-data ID a build may have but
#: :data:`END`, which an entry's level byte cannot hold.
SETTABLE = tuple(level for level in ANY_LEVEL if level != END)
#: A tilemap's "the tileset's file".
TILESET_FILE = 0xFFFF
#: A pause items setting's byte as whether they are locked.
_LOCKED = {0x00: False, 0x01: True}
#: Each tag's macro, which :func:`fragment` writes its entry with.
_MACROS = {
    GRAPHICS_TAG: "LEVEL_GRAPHICS",
    MAP_ARRIVAL_TAG: "LEVEL_MAP_ARRIVAL",
    TILEMAPS_TAG: "LEVEL_TILEMAPS",
    CHECKPOINTS_TAG: "LEVEL_CHECKPOINTS",
    MUSIC_TAG: "LEVEL_MUSIC",
    PAUSE_ITEMS_TAG: "LEVEL_PAUSE_ITEMS",
    DOORS_TAG: "LEVEL_DOORS",
    YOSHI_MODE_TAG: "LEVEL_YOSHI_MODE",
}

_GRAPHICS_LINE = re.compile(
    r"^%LEVEL_GRAPHICS\(\$([0-9A-F]{2}), ((?:\$[0-9A-F]{2}, ){12}\$[0-9A-F]{2})\)$"
)
_MAP_ARRIVAL_LINE = re.compile(
    r"^%LEVEL_MAP_ARRIVAL\(\$([0-9A-F]{2}), \$([0-9A-F]{2})\)$"
)
_TILEMAPS_LINE = re.compile(
    r"^%LEVEL_TILEMAPS\(\$([0-9A-F]{2}), \$([0-9A-F]{4}), \$([0-9A-F]{4})\)$"
)
_CHECKPOINTS_LINE = re.compile(
    r"^%LEVEL_CHECKPOINTS\(\$([0-9A-F]{2}), ((?:\$[0-9A-F]{2}, )*\$[0-9A-F]{2})\)$"
)

_MUSIC_LINE = re.compile(r"^%LEVEL_MUSIC\(\$([0-9A-F]{2}), \$([0-9A-F]{2})\)$")
_PAUSE_ITEMS_LINE = re.compile(
    r"^%LEVEL_PAUSE_ITEMS\(\$([0-9A-F]{2}), \$([0-9A-F]{2})\)$"
)
_DOORS_LINE = re.compile(
    r"^%LEVEL_DOORS\(\$([0-9A-F]{2}), ((?:\$[0-9A-F]{2}, ){15}\$[0-9A-F]{2})\)$"
)
_YOSHI_MODE_LINE = re.compile(
    r"^%LEVEL_YOSHI_MODE\(\$([0-9A-F]{2}), \$([0-9A-F]{2})\)$"
)


def _words(payload: bytes) -> list[int]:
    return [
        int.from_bytes(payload[at : at + 2], "little")
        for at in range(0, len(payload), 2)
    ]


def _tilemaps(words: Iterable[int]) -> tuple[int | None, ...]:
    return tuple(None if word == TILESET_FILE else word for word in words)


def checkpoints_of(payload: bytes) -> tuple[Checkpoint, ...]:
    """The rings of a checkpoints payload, whole ones."""
    return tuple(
        Checkpoint(*payload[at : at + CHECKPOINT_LENGTH])
        for at in range(0, len(payload), CHECKPOINT_LENGTH)
    )


def doors_of(payload: bytes) -> tuple[DoorWarp, ...]:
    """The warps of a doors payload, or of the game's own table, whole ones."""
    return tuple(
        DoorWarp(*payload[at : at + DOOR_LENGTH])
        for at in range(0, len(payload), DOOR_LENGTH)
    )


def _pause_items(byte: int) -> int:
    """A pause items setting's byte as the field, one that is neither as it
    is, which :func:`checked` refuses."""
    return _LOCKED.get(byte, byte)


def _entries(settings: Iterable[LevelSettings]) -> list[tuple[int, int, bytes]]:
    """``settings`` as the list's entries, ``(level, tag, payload)``,
    ascending by level then tag, checked first."""
    entries = []
    for one in checked(settings):
        if one.graphics is not None:
            files = bytes(END if file is None else file for file in one.graphics)
            entries.append((one.level, GRAPHICS_TAG, files))
        if one.map_arrival is not None:
            entries.append((one.level, MAP_ARRIVAL_TAG, bytes((one.map_arrival,))))
        if one.tilemaps is not None:
            words = b"".join(
                (TILESET_FILE if file is None else file).to_bytes(2, "little")
                for file in one.tilemaps
            )
            entries.append((one.level, TILEMAPS_TAG, words))
        if one.checkpoints is not None:
            rings = b"".join(ring.payload() for ring in one.checkpoints)
            entries.append((one.level, CHECKPOINTS_TAG, rings))
        if one.music is not None:
            entries.append((one.level, MUSIC_TAG, bytes((one.music,))))
        if one.pause_items_locked is not None:
            locked = bytes((one.pause_items_locked,))
            entries.append((one.level, PAUSE_ITEMS_TAG, locked))
        if one.doors is not None:
            warps = b"".join(door.payload() for door in one.doors)
            entries.append((one.level, DOORS_TAG, warps))
        if one.yoshi_mode is not None:
            entries.append((one.level, YOSHI_MODE_TAG, bytes((one.yoshi_mode,))))
    return sorted(entries)


def fragment(settings: Iterable[LevelSettings]) -> str:
    """The fragment for ``settings``: a line a setting, ascending by level
    then tag, written with the source's macros. :func:`parse` reads it
    back."""
    lines = [
        "; Written by yi_tools.advanced_level_settings: the entries of",
        "; Advanced level settings (docs/yi/advanced-level-settings.md).",
    ]
    for level, tag, payload in _entries(settings):
        if tag == TILEMAPS_TAG:
            given = ", ".join(f"${word:04X}" for word in _words(payload))
        else:
            given = ", ".join(f"${byte:02X}" for byte in payload)
        lines.append(f"%{_MACROS[tag]}(${level:02X}, {given})")
    return "\n".join(lines) + "\n"


def encode(settings: Iterable[LevelSettings]) -> bytes:
    """The list as the assembler places :func:`fragment`'s entries, from
    ``YI_AdvancedLevelSettings_Records`` through its ``$FF``."""
    out = bytearray()
    for level, tag, payload in _entries(settings):
        out += bytes((level, tag, len(payload))) + payload
    return bytes(out + bytes((END,)))


def decode(data: bytes) -> tuple[LevelSettings, ...]:
    """The settings of the list :func:`encode` makes, read from ``data``'s
    first entry up to its ``$FF``; what follows it is not read. Checked; an
    entry of another tag, a map arrival, tilemaps, checkpoints, music,
    pause items, doors or a Yoshi mode of another length and a setting given
    twice are refused."""
    found: dict[int, dict[str, object]] = {}
    at = 0
    while at < len(data) and data[at] != END:
        level, tag, length = data[at : at + 3]
        payload = data[at + 3 : at + 3 + length]
        name = f"level ${level:02X}"
        if tag == GRAPHICS_TAG:
            field = "graphics"
            value: object = tuple(None if file == END else file for file in payload)
        elif tag == MAP_ARRIVAL_TAG and length == 1:
            field, value = "map_arrival", payload[0]
        elif tag == MAP_ARRIVAL_TAG:
            raise SettingsError(f"{name}'s map arrival is {length} bytes")
        elif tag == TILEMAPS_TAG and length == 2 * TILEMAP_LAYERS:
            field, value = "tilemaps", _tilemaps(_words(payload))
        elif tag == TILEMAPS_TAG:
            raise SettingsError(f"{name}'s tilemaps are {length} bytes")
        elif tag == CHECKPOINTS_TAG and length % CHECKPOINT_LENGTH == 0:
            field, value = "checkpoints", checkpoints_of(payload)
        elif tag == CHECKPOINTS_TAG:
            raise SettingsError(f"{name}'s checkpoints are {length} bytes")
        elif tag == MUSIC_TAG and length == 1:
            field, value = "music", payload[0]
        elif tag == MUSIC_TAG:
            raise SettingsError(f"{name}'s music is {length} bytes")
        elif tag == PAUSE_ITEMS_TAG and length == 1:
            field, value = "pause_items_locked", _pause_items(payload[0])
        elif tag == PAUSE_ITEMS_TAG:
            raise SettingsError(f"{name}'s pause items are {length} bytes")
        elif tag == DOORS_TAG and length == DOORS * DOOR_LENGTH:
            field, value = "doors", doors_of(payload)
        elif tag == DOORS_TAG:
            raise SettingsError(f"{name}'s doors are {length} bytes")
        elif tag == YOSHI_MODE_TAG and length == 1:
            field, value = "yoshi_mode", payload[0]
        elif tag == YOSHI_MODE_TAG:
            raise SettingsError(f"{name}'s Yoshi mode is {length} bytes")
        else:
            raise SettingsError(f"{name}'s entry has tag {tag:#04x}")
        fields = found.setdefault(level, {})
        if field in fields:
            raise SettingsError(f"{name}'s entry of tag {tag:#04x} is given twice")
        fields[field] = value
        at += 3 + length
    return checked(LevelSettings(level, **fields) for level, fields in found.items())


def parse(text: str) -> tuple[LevelSettings, ...]:
    """The settings :func:`fragment` wrote as ``text``, checked. It reads only
    what that writes, comments and blank lines besides; any other line, and a
    setting given twice, is refused by its number, so nothing a hand edit
    added is dropped unseen."""
    found: dict[int, dict[str, object]] = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith(";"):
            continue
        if given := _GRAPHICS_LINE.match(line):
            field, what = "graphics", "graphics"
            value: object = tuple(
                None if byte == END else byte
                for byte in (int(file[1:], 16) for file in given[2].split(", "))
            )
        elif given := _MAP_ARRIVAL_LINE.match(line):
            field, what = "map_arrival", "map arrival"
            value = int(given[2], 16)
        elif given := _TILEMAPS_LINE.match(line):
            field, what = "tilemaps", "tilemaps"
            value = _tilemaps(int(word, 16) for word in given.groups()[1:])
        elif (given := _CHECKPOINTS_LINE.match(line)) and given[2].count(
            "$"
        ) % CHECKPOINT_LENGTH == 0:
            field, what = "checkpoints", "checkpoints"
            value = checkpoints_of(bytes(int(b[1:], 16) for b in given[2].split(", ")))
        elif given := _MUSIC_LINE.match(line):
            field, what = "music", "music"
            value = int(given[2], 16)
        elif given := _PAUSE_ITEMS_LINE.match(line):
            field, what = "pause_items_locked", "pause items"
            value = _pause_items(int(given[2], 16))
        elif given := _DOORS_LINE.match(line):
            field, what = "doors", "doors"
            value = doors_of(bytes(int(b[1:], 16) for b in given[2].split(", ")))
        elif given := _YOSHI_MODE_LINE.match(line):
            field, what = "yoshi_mode", "Yoshi mode"
            value = int(given[2], 16)
        else:
            raise SettingsError(
                f"line {number} is not a line of Advanced level settings' "
                f"entries as yi_tools writes them: {line.strip()!r}"
            )
        level = int(given[1], 16)
        fields = found.setdefault(level, {})
        if field in fields:
            raise SettingsError(
                f"line {number} gives level ${level:02X}'s {what} again"
            )
        fields[field] = value
    return checked(LevelSettings(level, **fields) for level, fields in found.items())


def read(src_dir: Path) -> tuple[LevelSettings, ...]:
    """The settings the source root ``src_dir``'s fragment holds
    (:data:`SOURCE_RECORDS`), :func:`parse` refusing it by line."""
    path = src_dir / SOURCE_RECORDS
    try:
        return parse(path.read_text(encoding="utf-8"))
    except SettingsError as error:
        raise SettingsError(f"{path}: {error}") from None


def write_records(output_dir: Path, settings: Iterable[LevelSettings]) -> Path | None:
    """Write the fragment for ``settings`` into
    ``output_dir``/:data:`SETTINGS_DIR` and return that root for the include
    path, ahead of the source's own. With none, the folder is cleared and
    ``None`` returned, and the source's fragment, which holds no entry, is
    read."""
    given = checked(settings)
    text = fragment(given) if given else None
    return write_overlay(output_dir, SETTINGS_DIR, RECORDS, text)


# -- identifying the feature in an image ------------------------------------------

#: The list's label, the place :func:`identify` gives a reader.
LIST = "YI_AdvancedLevelSettings_Records"


@dataclass(frozen=True)
class Routine:
    """A routine the build adds at no stock label: its name and its bytes."""

    name: str
    length: int


#: Each hook (``docs/yi/advanced-level-settings.md``'s table, in its order):
#: the stock site, the bytes of stock's code its ``JSL``, or ``JML`` where
#: given, and ``NOP``\ s displace, and the routine it calls.
KEEP_LEVEL = Hook(Site("CODE_load_level_data_pointers", 0x00), 4)  # AND.w #$00FF : ASL
LOAD_GRAPHICS = Hook(Site("CODE_load_level_gfx", 0x60), 5)  # SEP.b #$20 : LDY.w #0
# LDA.w DATA_bg2_tilemap_gfx_entries+$01,y : AND.w #$00FF
BG2_TILEMAP = Hook(Site("CODE_01E84F", 0x00), 6)
# REP.b #$20 : LDA.w DATA_bg3_tilemap_table-$03,y
BG3_TILEMAP = Hook(Site("CODE_load_bg3_tilemap", 0x0C), 5)
ARRIVAL_HOLD = Hook(Site("CODE_01B139", 0x36), 4, JML)  # JSL.l CODE_04DC28
ARRIVAL = Hook(Site("CODE_map_entrance_title_card_done", 0x00), 5)  # SEP : STZ $0121
# INC.w !RAM_YI_Global_CurrentGameMode : STZ.w !EXRAM_YI_Player_CurrentStateLo
ARRIVAL_KEEP = Hook(Site("CODE_108DB5", 0x00), 6)
MIDDLE_RING = Hook(Site("CODE_02949D", 0x0D), 4)  # JSL.l CODE_029507
# STA.l !RAM_YI_Level_ScreenExitTable+$03
CHECKPOINT = Hook(Site("CODE_01E652", 0x2E), 4)
MUSIC = Hook(Site("CODE_01B0DA", 0x00), 4)  # JSL.l CODE_upload_music_data
# LDA.w !RAM_YI_Level_LevelHeaderLevelModeLo : CMP.b #$09
PAUSE_ITEMS = Hook(Site("CODE_01B0DA", 0x04), 5)
# STA.l !RAM_YI_Level_ScreenExitTable+$02,x
ROTATING_DOORS = Hook(Site("CODE_0F892F", 0x2B), 4)
HOOKS: tuple[tuple[Hook, Routine], ...] = (
    (KEEP_LEVEL, Routine("CODE_KeepLevelID", 9)),
    (LOAD_GRAPHICS, Routine("CODE_AdvancedLevelSettings_LoadGraphics", 50)),
    (BG2_TILEMAP, Routine("CODE_AdvancedLevelSettings_BG2Tilemap", 25)),
    (BG3_TILEMAP, Routine("CODE_AdvancedLevelSettings_BG3Tilemap", 26)),
    (ARRIVAL_HOLD, Routine("CODE_AdvancedLevelSettings_MapArrivalHold", 34)),
    (ARRIVAL, Routine("CODE_AdvancedLevelSettings_MapArrival", 39)),
    (
        ARRIVAL_KEEP,
        Routine("CODE_AdvancedLevelSettings_MapArrivalKeep", 20),
    ),
    (MIDDLE_RING, Routine("CODE_AdvancedLevelSettings_MiddleRing", 57)),
    (CHECKPOINT, Routine("CODE_AdvancedLevelSettings_Checkpoint", 33)),
    (MUSIC, Routine("CODE_AdvancedLevelSettings_Music", 26)),
    (PAUSE_ITEMS, Routine("CODE_AdvancedLevelSettings_PauseItems", 28)),
    (ROTATING_DOORS, Routine("CODE_AdvancedLevelSettings_Doors", 44)),
)
FIND = Routine("CODE_AdvancedLevelSettings_Find", 59)
#: The hooks whose routine looks a setting up, and the step into that routine
#: to its ``JSL.l CODE_AdvancedLevelSettings_Find``.
FINDERS: tuple[tuple[Hook, Step], ...] = (
    # LDA.w #!AdvancedLevelSettings_Tag_Graphics : JSL.l <Find>
    (LOAD_GRAPHICS, Step("CODE_AdvancedLevelSettings_LoadGraphics", 0x03, JSL)),
    # LDA.w #!AdvancedLevelSettings_Tag_Tilemaps : JSL.l <Find>
    (BG2_TILEMAP, Step("CODE_AdvancedLevelSettings_BG2Tilemap", 0x03, JSL)),
    # REP.b #$20 : LDA.w #!AdvancedLevelSettings_Tag_Tilemaps : JSL.l <Find>
    (BG3_TILEMAP, Step("CODE_AdvancedLevelSettings_BG3Tilemap", 0x05, JSL)),
    # LDA.w #!AdvancedLevelSettings_Tag_MapArrival : JSL.l <Find>
    (ARRIVAL_HOLD, Step("CODE_AdvancedLevelSettings_MapArrivalHold", 0x03, JSL)),
    # LDA.w #!AdvancedLevelSettings_Tag_MapArrival : JSL.l <Find>
    (ARRIVAL, Step("CODE_AdvancedLevelSettings_MapArrival", 0x03, JSL)),
    # INC.w <game mode> : REP.b #$20
    # LDA.w #!AdvancedLevelSettings_Tag_MapArrival : JSL.l <Find>
    (
        ARRIVAL_KEEP,
        Step("CODE_AdvancedLevelSettings_MapArrivalKeep", 0x08, JSL),
    ),
    # The ring's cell, LDA.w #!AdvancedLevelSettings_Tag_Checkpoints : JSL.l <Find>
    (MIDDLE_RING, Step("CODE_AdvancedLevelSettings_MiddleRing", 0x17, JSL)),
    # REP.b #$20 : LDA.w #!AdvancedLevelSettings_Tag_Music : JSL.l <Find>
    (MUSIC, Step("CODE_AdvancedLevelSettings_Music", 0x05, JSL)),
    # REP.b #$20 : LDA.w #!AdvancedLevelSettings_Tag_PauseItems : JSL.l <Find>
    (PAUSE_ITEMS, Step("CODE_AdvancedLevelSettings_PauseItems", 0x05, JSL)),
    # The displaced STA.l, TXY : LDA.w #!AdvancedLevelSettings_Tag_Doors : JSL.l <Find>
    (ROTATING_DOORS, Step("CODE_AdvancedLevelSettings_Doors", 0x08, JSL)),
)
#: Find's reads of the list, and the byte of an entry each names:
#: ``.Entry``'s ``LDA.l YI_AdvancedLevelSettings_Records,x`` and the
#: ``LDA.l YI_AdvancedLevelSettings_Records+$02,x`` of the entry's length.
LIST_READS: tuple[tuple[Step, int], ...] = (
    (Step(FIND.name, 0x0F, LDA_LONG_X), 0),
    (Step(FIND.name, 0x1F, LDA_LONG_X), 2),
)

_NAME = ADVANCED_LEVEL_SETTINGS.name


def identify(rom: Rom) -> Identified:
    """Whether ``rom`` holds the feature: every hook a ``JSL`` to its
    routine, the finders' ``JSL`` to Find agreeing, and Find's reads of the
    list agreeing, each instruction holding the build's opcode. Its own:
    the hooks and the routines. Its places: :data:`LIST`, whose bytes its
    reader claims, and :data:`FIND`'s routine, by name.

    :data:`KEEP_LEVEL` alone is a build's with level patches
    (:mod:`yi_tools.patch_hooks`), which plant it too: not the feature."""
    every = tuple(hook for hook, _ in HOOKS)
    # KEEP_LEVEL's site is planted for level patches too (CODE_KeepLevelID):
    # an image whose other hooks are all stock's does not hold the feature.
    others = hooked(rom, (hook for hook in every if hook is not KEEP_LEVEL), _NAME)
    if others is not None and others.state is Holding.NONE:
        return Identified(
            Holding.NONE,
            hooks=hook_ranges(rom, every),
        )
    found = hooked(rom, every, _NAME)
    if found is not None:
        return found
    sites = hook_ranges(rom, every)
    places: dict[str, int] = {}
    ranges = list(sites)
    try:
        for hook, routine in HOOKS:
            start = rom.offset(rom.hook(hook.site, hook.opcode))
            ranges.append((start, start + routine.length))
        finds = listed(
            (rom.step_operand(rom.hook(hook.site, hook.opcode), step), str(step))
            for hook, step in FINDERS
        )
        find = places[FIND.name] = agreed(finds, FIND.name)
        ranges.append((rom.offset(find), rom.offset(find) + FIND.length))
        lists = listed(
            (rom.step_operand(find, step) - byte, str(step))
            for step, byte in LIST_READS
        )
        places[LIST] = agreed(lists, LIST)
    except CannotLocate as error:
        return Identified(Holding.PARTLY, str(error), sites, sites)
    return Identified(Holding.HELD, "", sites, tuple(ranges), places)
