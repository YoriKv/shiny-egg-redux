"""The title island's objects and the progress it shows, as the source holds
them.

**The documents are source files** as the workspace reads them: the table
files of ``YI/Tables/TitleScreen/`` (:data:`DOCUMENTS`), each a run of
literal data from its label to the file's end, one record a line. They are
read with ``asm_data.run`` (:func:`read`) and written in place with
``asm_data.rewritten``; a record is added or deleted as its line
(:func:`add_record`, :func:`delete_record`). The lists sit ahead of bank
``$10``'s level files, whose room counts from them, so a list that grows
takes the level data's room: the build refuses lists past it by name
(``yi_tools.level_layout``). World 1's
start angle and Yoshi position are defines declared in their table files,
which ``CODE_gm_load_title_screen`` also loads as immediates: World 1's
edits rewrite the define's line. An edit answers the texts it changes, as
``shiny_egg.title_tables`` has it. The game reads the tables only as the
title loads, which no test run shows, so they are not preview tables: an
edit shows after a build.

:func:`shown` is a world's records as the load leaves them, its progress
laid in, and :func:`map_point` places a record on the flat island's map.
``shiny_egg.title_pictures`` draws the objects.

``docs/editor/title-screen.md`` is the design and ``docs/yi/title-screen.md``
the game's side. Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from shiny_egg import palettes
from shiny_egg.title_tables import (
    FOLDER,
    Read,
    Texts,
    assignments,
    fits,
    opened,
    own_line,
    signed_byte,
    with_defines,
)
from yi_tools import advanced_title_screen_settings as title_settings
from yi_tools import asm_data, asm_lex, level_data

OBJECTS = FOLDER / "Objects.asm"
OBJECTS_FINAL = FOLDER / "ObjectsFinal.asm"
SLOTS_FILE = FOLDER / "Slots.asm"
SLOTS_FINAL_FILE = FOLDER / "SlotsFinal.asm"
CASTLES = FOLDER / "ClearedCastles.asm"
VERSIONS = FOLDER / "Versions.asm"
ANGLES = FOLDER / "StartAngles.asm"
YOSHIS = FOLDER / "YoshiPositions.asm"
#: Each document's label, its run read to the file's end.
LABELS: dict[Path, str] = {
    OBJECTS: "DATA_title_objects",
    OBJECTS_FINAL: "DATA_title_objects_final",
    SLOTS_FILE: "DATA_title_object_slots",
    SLOTS_FINAL_FILE: "DATA_title_object_slots_final",
    CASTLES: "DATA_title_cleared_castle_offsets",
    ANGLES: "DATA_title_start_angles",
    YOSHIS: "DATA_title_yoshi_positions",
    VERSIONS: title_settings.TABLE,
}
DOCUMENTS: tuple[Path, ...] = tuple(LABELS)
#: World 1's values, which the load also takes as immediates.
WORLD1_ANGLE = "Define_YI_Title_World1StartAngle"
WORLD1_X = "Define_YI_Title_World1YoshiX"
WORLD1_Y = "Define_YI_Title_World1YoshiY"

WORLDS = level_data.WORLDS
FINAL_WORLD = 6
RECORD = 4
#: A slot's bytes, its behavior first.
SLOT = 4
#: A record list ends at a record whose type is this; a slot list at a slot
#: whose behavior has bit 7 set.
END = 0xFF
#: Record 0 is Yoshi.
YOSHI = 0
#: The types: 0 draws nothing, ``t`` draws ``DATA_08CAC6[t - 1]``.
TYPES = 143
#: A waving flag's first type (``CODE_178FA3``): the slot's byte 1 is added.
FLAG_TYPE = 0x86
#: The behaviors a slot's byte 0 has (``docs/yi/title-screen.md``).
NO_BEHAVIOR = 0x00
CIRCLE_BEHAVIOR = 0x02
SMOKE_BEHAVIOR = 0x04
FRAMES_BEHAVIOR = 0x06
YOSHI_BEHAVIOR = 0x08
FLAG_BEHAVIOR = 0x0A
STORK_BEHAVIOR = 0x0C

# The flat map: the island's 32 by 32 cells at plane word $0800, its center
# the Mode 7 center (M7X $80, M7Y $100), map pixel (128, 128). A record's
# unit is $100 / $E8 map pixels: the objects are projected at 1.0 where the
# matrix's scale is $E8 (``FXCODE_08C745``); +x is east, +y north.
MAP_SIDE = 256
CENTER = 128
SCALE = 0xE8

# The undo steps.
MOVE_STEP = "Move Title Object"
CHANGE_STEP = "Change Title Object"
ANGLE_STEP = "Change World {}'s Start Angle"
YOSHI_STEP = "Move World {}'s Yoshi"
CASTLE_STEP = "Change World {}'s Castle"
FLAG_STEP = "Move World {}'s Flag"
REVERT_STEP = "Revert Title Island"
VERSION_STEP = "Change World {}'s Title Version"
ADD_STEP = "Add Title Object"
DELETE_STEP = "Delete Title Object"
#: The records the slots move: Yoshi, the flags and the slot-driven ones,
#: which a deletion would leave on another record (``CODE_178919`` runs 16).
SLOTS_RUN = 16
#: The most records a list holds: the SuperFX's buffers for the projection
#: and the sort.
MOST_RECORDS = 150

#: The behaviors' names.
BEHAVIORS = {
    NO_BEHAVIOR: "none",
    CIRCLE_BEHAVIOR: "orbits the island",
    SMOKE_BEHAVIOR: "chimney smoke",
    FRAMES_BEHAVIOR: "flying bird",
    YOSHI_BEHAVIOR: "Yoshi",
    FLAG_BEHAVIOR: "waving flag",
    STORK_BEHAVIOR: "stork's wings",
}


@dataclass(frozen=True)
class Record:
    """An object record: its type, and its signed x, y and height on the
    island's plane."""

    type: int
    x: int
    y: int
    height: int

    @classmethod
    def of(cls, data: bytes) -> Record:
        return cls(
            data[0], signed_byte(data[1]), signed_byte(data[2]), signed_byte(data[3])
        )

    def bytes(self) -> bytes:
        return bytes((self.type, self.x & 0xFF, self.y & 0xFF, self.height & 0xFF))


@dataclass(frozen=True)
class Slot:
    """A slot's four bytes, its behavior first."""

    behavior: int
    data: tuple[int, int, int]

    @property
    def name(self) -> str:
        return BEHAVIORS.get(self.behavior, f"behavior ${self.behavior:02X}")


@dataclass(frozen=True)
class TitleIsland:
    """Every table, as read: the lists by version, then a row a world."""

    objects: tuple[Record, ...]
    objects_final: tuple[Record, ...]
    slots: tuple[Slot, ...]
    slots_final: tuple[Slot, ...]
    #: The byte offset of each world's castle, into its world's list.
    castles: tuple[int, ...]
    angles: tuple[int, ...]
    #: Yoshi's x, y a world, signed as a record's.
    yoshis: tuple[tuple[int, int], ...]
    #: Whether each world shows the night island (``Versions.asm``).
    versions: tuple[bool, ...]

    def final(self, world: int) -> bool:
        """Whether world ``world``'s title is the night island's."""
        return self.versions[row(world)]

    def records(self, world: int) -> tuple[Record, ...]:
        """World ``world``'s list: the night island's for a night world."""
        return self.objects_final if self.final(world) else self.objects

    def slot_list(self, world: int) -> tuple[Slot, ...]:
        return self.slots_final if self.final(world) else self.slots

    def castle(self, world: int) -> int:
        """The record world ``world``'s clearing hides."""
        return self.castles[row(world)] // RECORD

    def yoshi(self, world: int) -> Record:
        """Yoshi's record as world ``world``'s title loads it: the list's
        record 0 at the world's position, at height 0."""
        x, y = self.yoshis[row(world)]
        return replace(self.records(world)[YOSHI], x=x, y=y, height=0)


def object_colors(night: bool) -> str:
    """The palette catalog entry of a version's objects' colors, CGRAM
    241-255: the night island's with ``night``."""
    return palettes.TITLE_OBJECTS_FINAL if night else palettes.TITLE_OBJECTS


def row(world: int) -> int:
    """World ``world``'s row of a table a world, refusing no world."""
    if not 1 <= world <= WORLDS:
        raise ValueError(f"there is no world {world}")
    return world - 1


def _versions(data: bytes) -> tuple[bool, ...]:
    if len(data) != WORLDS or set(data) - {0, 1}:
        raise ValueError(
            f"{VERSIONS.as_posix()} is not a byte of 0 or 1 for each of the "
            f"{WORLDS} worlds"
        )
    return tuple(bool(one) for one in data)


def versions(read_file: Read) -> tuple[bool, ...]:
    """Whether each world's title is the night island's, as the versions
    table holds it (``docs/editor/title-screen.md``)."""
    return _versions(_run(read_file, VERSIONS).data)


def final(read_file: Read, world: int) -> bool:
    """Whether world ``world``'s title is the night island's."""
    return versions(read_file)[row(world)]


def _list_file(night: bool) -> Path:
    return OBJECTS_FINAL if night else OBJECTS


def list_path(read_file: Read, world: int) -> Path:
    return _list_file(final(read_file, world))


# -- reading ----------------------------------------------------------------------


def _run(read_file: Read, path: Path) -> asm_data.Run:
    return opened(read_file, path, LABELS[path])[1]


def _records(data: bytes, path: Path) -> tuple[Record, ...]:
    records = []
    for at in range(0, len(data), RECORD):
        if data[at] == END:
            if at + 1 != len(data):
                raise ValueError(f"{path.as_posix()} goes on past its $FF")
            return tuple(records)
        if at + RECORD > len(data):
            break
        records.append(Record.of(data[at : at + RECORD]))
    raise ValueError(f"{path.as_posix()} has no $FF ending its records")


def _slots(data: bytes, path: Path) -> tuple[Slot, ...]:
    slots = []
    for at in range(0, len(data), SLOT):
        if data[at] & 0x80:
            return tuple(slots)
        slots.append(Slot(data[at], tuple(data[at + 1 : at + SLOT])))
    raise ValueError(f"{path.as_posix()} has no end")


def read(read_file: Read) -> TitleIsland:
    """Every table, the files as ``read_file`` gives them."""
    data = {path: _run(read_file, path).data for path in DOCUMENTS}
    castles = data[CASTLES]
    angles = data[ANGLES]
    yoshis = data[YOSHIS]
    rows = range(0, 2 * WORLDS, 2)
    return TitleIsland(
        _records(data[OBJECTS], OBJECTS),
        _records(data[OBJECTS_FINAL], OBJECTS_FINAL),
        _slots(data[SLOTS_FILE], SLOTS_FILE),
        _slots(data[SLOTS_FINAL_FILE], SLOTS_FINAL_FILE),
        tuple(int.from_bytes(castles[at : at + 2], "little") for at in rows),
        tuple(int.from_bytes(angles[at : at + 2], "little") for at in rows),
        tuple((signed_byte(yoshis[at]), signed_byte(yoshis[at + 1])) for at in rows),
        _versions(data[VERSIONS]),
    )


# -- edits ------------------------------------------------------------------------


def _written(read_file: Read, path: Path, numbers: Mapping[int, int]) -> Texts:
    text = read_file(path).decode("utf-8")
    return {
        path: asm_data.rewritten(
            text, LABELS[path], None, numbers, path.as_posix(), assignments(text)
        )
    }


def _list(read_file: Read, world: int) -> tuple[Path, tuple[Record, ...]]:
    """World ``world``'s list file and its records."""
    path = list_path(read_file, world)
    return path, _records(_run(read_file, path).data, path)


def _existing(records: tuple[Record, ...], index: int) -> None:
    if not 0 <= index < len(records):
        raise ValueError(f"there is no object {index}")


def _checked_record(record: Record) -> None:
    fits("Type", record.type, 0, TYPES)
    for name, value in (("X", record.x), ("Y", record.y), ("Height", record.height)):
        fits(name, value, -128, 127)


def _set(read_file: Read, world: int, index: int, **changes: int) -> Texts:
    """Object ``index`` of world ``world``'s list with ``changes``."""
    path, records = _list(read_file, world)
    _existing(records, index)
    record = replace(records[index], **changes)
    _checked_record(record)
    numbers = {index * RECORD + at: byte for at, byte in enumerate(record.bytes())}
    return _written(read_file, path, numbers)


def move_record(read_file: Read, world: int, index: int, x: int, y: int) -> Texts:
    """Object ``index`` of world ``world``'s list at ``x``, ``y``."""
    return _set(read_file, world, index, x=x, y=y)


def set_record(
    read_file: Read, world: int, index: int, type: int, height: int
) -> Texts:
    """Object ``index``'s type and height."""
    return _set(read_file, world, index, type=type, height=height)


def add_record(read_file: Read, world: int, record: Record) -> Texts:
    """``record`` added last to world ``world``'s list, before its $FF."""
    _checked_record(record)
    path = list_path(read_file, world)
    text, run = opened(read_file, path, LABELS[path])
    count = len(_records(run.data, path))
    if count >= MOST_RECORDS:
        raise ValueError(f"a list holds at most {MOST_RECORDS} objects")
    start, _end = own_line(text, run, count * RECORD, 1, "its $FF", path.as_posix())
    line = asm_lex.db_rows(record.bytes())[0] + "\n"
    return {path: text[:start] + line + text[start:]}


def delete_record(read_file: Read, world: int, index: int) -> Texts:
    """Object ``index`` taken out of world ``world``'s list, and the castle
    offsets into that list past it moved down a record. Yoshi, the flags and
    the records the slots move are refused, and so is a world's castle."""
    found = read(read_file)
    night = found.final(world)
    path = _list_file(night)
    _existing(found.records(world), index)
    if index < SLOTS_RUN:
        raise ValueError(
            f"objects 0-{SLOTS_RUN - 1} are Yoshi, the flags and the objects the "
            f"slots move, so object {index} cannot be deleted"
        )
    sharing = [one for one in range(1, WORLDS + 1) if found.final(one) == night]
    for one in sharing:
        if found.castle(one) == index:
            raise ValueError(f"object {index} is World {one}'s castle")
    text, run = opened(read_file, path, LABELS[path])
    start, end = own_line(
        text, run, index * RECORD, RECORD, f"object {index}", path.as_posix()
    )
    texts = {path: text[:start] + text[end:]}
    moved = {
        row(one) * 2: found.castles[row(one)] - RECORD
        for one in sharing
        if found.castle(one) > index
    }
    if moved:
        texts |= _written(read_file, CASTLES, moved)
    return texts


def set_start_angle(read_file: Read, world: int, angle: int) -> Texts:
    """World ``world``'s start angle, a byte."""
    fits("The angle", angle, 0, 0xFF)
    if world == 1:
        return with_defines(read_file, ANGLES, {WORLD1_ANGLE: ("4", angle)})
    return _written(read_file, ANGLES, {row(world) * 2: angle})


def set_yoshi(read_file: Read, world: int, x: int, y: int) -> Texts:
    """Where Yoshi stands on world ``world``'s title."""
    fits("X", x, -128, 127)
    fits("Y", y, -128, 127)
    if world == 1:
        return with_defines(
            read_file, YOSHIS, {WORLD1_X: ("2", x & 0xFF), WORLD1_Y: ("2", y & 0xFF)}
        )
    at = row(world) * 2
    return _written(read_file, YOSHIS, {at: x & 0xFF, at + 1: y & 0xFF})


def set_castle(read_file: Read, world: int, index: int) -> Texts:
    """The object world ``world``'s clearing hides: one of its list."""
    _path, records = _list(read_file, world)
    if not 0 < index < len(records):
        raise ValueError(f"object {index} cannot be World {world}'s castle")
    return _written(read_file, CASTLES, {row(world) * 2: index * RECORD})


def move_flag(read_file: Read, world: int, x: int, y: int) -> Texts:
    """World ``world``'s flag at ``x``, ``y``: object ``world`` of its list,
    which slot ``world`` waves once the world is cleared."""
    return move_record(read_file, world, world, x, y)


def flag(world: int) -> int:
    """World ``world``'s flag's record."""
    row(world)
    return world


def set_version(read_file: Read, world: int, night: bool) -> Texts:
    """World ``world``'s title the night island's with ``night``, else the
    day island's."""
    return _written(read_file, VERSIONS, {row(world): int(night)})


# -- what a world shows -------------------------------------------------------------


@dataclass(frozen=True)
class Placed:
    """A record as world ``world``'s title shows it: its index and the
    record as the load leaves it."""

    index: int
    record: Record


def shown(
    found: TitleIsland, world: int, final_cleared: bool = False
) -> tuple[Placed, ...]:
    """World ``world``'s records as the load leaves them, as
    ``CODE_gm_load_title_screen`` lays the progress in, by the world and
    whichever list its version shows: Yoshi at the world's position at
    height 0; for Worlds 2-5 each earlier world's castle hidden and its flag
    waving; for World 6 with ``final_cleared`` (6-8 cleared) World 6's
    castle hidden and its flag waving. A castle offset past the list hides
    nothing: the load writes past the list's end. A flag's type is the one
    its first tick gives (:data:`FLAG_TYPE` plus its slot's byte 1); Yoshi's
    type, which his slot changes as he faces, is the list's."""
    records = list(found.records(world))
    slots = found.slot_list(world)
    records[YOSHI] = found.yoshi(world)
    if world == FINAL_WORLD:
        cleared = [world] if final_cleared else []
    else:
        cleared = list(range(1, world))
    for one in cleared:
        castle = found.castle(one)
        if castle < len(records):
            records[castle] = replace(records[castle], type=0)
            if one == FINAL_WORLD:
                records[castle] = replace(records[castle], x=0)
        phase = 0 if one == FINAL_WORLD else slots[one].data[0]
        records[one] = replace(records[one], type=FLAG_TYPE + phase)
    return tuple(Placed(index, record) for index, record in enumerate(records))


# -- the flat map -------------------------------------------------------------------


def map_point(x: int, y: int) -> tuple[float, float]:
    """Where a record at ``x``, ``y`` is on the island's 256 by 256 map."""
    return CENTER + x * SCALE / 256, CENTER - y * SCALE / 256


def record_point(map_x: float, map_y: float) -> tuple[int, int]:
    """The record x, y nearest map point ``map_x``, ``map_y``, held to a
    record's bytes."""
    x = round((map_x - CENTER) * 256 / SCALE)
    y = round((CENTER - map_y) * 256 / SCALE)
    return max(-128, min(127, x)), max(-128, min(127, y))


def describe(index: int, record: Record) -> str:
    """A record as the table says it."""
    return (
        f"Object {index}: type ${record.type:02X} at {record.x}, {record.y}, "
        f"height {record.height}"
    )
