"""A project's levels sorted into stages.

A **stage** is a used world-map slot. Its levels (``Stage.levels``) are those
its entrance record plays and every level reachable from that one, then from
its middle-ring records, by screen exits; a level that holds the Rotating Doors
leads on to the levels the doors warp to as well. Stage names are labels, not
boundaries: a level reached from two stages is in both. A level no stage
reaches is one of the **others**.
``docs/editor/canvas.md`` "The levels" has where each part is read from.

Qt-free.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from shiny_egg import sprites
from shiny_egg.level_snapshot import screen_of
from shiny_egg.levels import label, level_ids, read_objects, read_sprites
from shiny_egg.objects import ScreenExit, StreamError, exit_destinations, parse
from shiny_egg.preview import (
    ENTRANCE_INDEXES,
    ENTRANCES,
    MIDWAY_INDEXES,
    MIDWAYS,
    STAGE_TABLES,
    patched,
)
from shiny_egg.project import Project
from shiny_egg.stage_names import NAME_LABELS, stage_names
from shiny_egg.workspace import saved
from yi_tools.asm_text import FONT_FILE
from yi_tools.level_data import SLOTS, SLOTS_PER_WORLD
from yi_tools.paths import GAME_FOLDER
from yi_tools.rom_map import labels_beside, table

PROPERTIES = "DATA_object_property_table"
PROPERTIES_END = "CODE_object_stream_walk"
#: The Rotating Doors' four warps, ``DATA_rotating_door_warps``, by the label a
#: ROM built before that name has too: records like a screen exit's, the level
#: first. ``CODE_rotating_door_set_exit`` follows it. A level's own stand in
#: for them (:func:`shiny_egg.level_settings.every_loaded_doors`).
DOOR_WARPS = "DATA_0F891F"
DOOR_WARPS_END = "CODE_0F892F"
TABLE_LABELS = (
    *(name for source in STAGE_TABLES for name in source.symbols),
    PROPERTIES,
    PROPERTIES_END,
    DOOR_WARPS,
    DOOR_WARPS_END,
)
#: Each header field's bits (:mod:`shiny_egg.header`); the routine follows it.
HEADER_BITS = "DATA_header_bit_length"
HEADER_BITS_END = "CODE_unpack_level_header"
#: The Rotating Doors, the sprite that writes :data:`DOOR_WARPS` into the
#: screen-exit table.
ROTATING_DOORS = 0x01F

#: The font table the stage names are written in, relative to the overlay.
FONT_TABLE = Path(GAME_FOLDER) / FONT_FILE

#: A ``DATA_map_level_entrances`` record: level-data ID, X, Y, next slot.
ENTRANCE_LENGTH = 4
#: A ``DATA_map_level_midway_entrances`` record: a screen exit's four bytes.
MIDWAY_LENGTH = 4
#: A slot's midway records: the page, a level header's 2-bit field, picks one.
MIDWAY_PAGES = 4
#: Of a world's :data:`SLOTS_PER_WORLD` slots, places 0-7 are its stages 1-8,
#: place 8 its Extra, place 9 its bonus tile, which plays no level.
EXTRA_PLACE = 8
#: World 1's two slots past its bonus tile: the intro cutscene's level and
#: Welcome To Yoshi's Island.
WORLD_ONE_PLACES = {10: "Intro", 11: "Welcome"}


@dataclass(frozen=True)
class Stage:
    slot: int
    #: The entry first, then each level in the order first reached: breadth
    #: first, a level's exits in file order.
    levels: tuple[int, ...]
    #: The cartridge's name for it; ``""`` for none.
    name: str = ""

    @property
    def entry(self) -> int:
        return self.levels[0]

    @property
    def world(self) -> int:
        return self.slot // SLOTS_PER_WORLD + 1

    @property
    def opening(self) -> bool:
        """Whether it is one of :data:`WORLD_ONE_PLACES`, played before the
        world map."""
        return self.slot in WORLD_ONE_PLACES

    @property
    def label(self) -> str:
        return slot_label(self.slot)

    def place(self, level: int) -> str:
        """What ``level`` is in the stage: ``Entry``, or ``#1`` for the first
        level after it."""
        number = self.levels.index(level)
        return f"#{number}" if number else "Entry"

    def level_name(self, level: int) -> str:
        """``level`` named as the stage's: ``1-1 $00`` for its entry, ``1-1
        #1 $3A`` for a level after it."""
        place = "" if self.entry == level else f" {self.place(level)}"
        return f"{self.label}{place} {label(level)}"


@dataclass(frozen=True)
class StageMap:
    #: In slot order.
    stages: tuple[Stage, ...] = ()
    #: The levels in no stage, ascending.
    others: tuple[int, ...] = ()

    def stages_of(self, level: int) -> tuple[Stage, ...]:
        """The stages ``level`` is a level of: those it is the entry of first,
        each part in slot order."""
        holding = [stage for stage in self.stages if level in stage.levels]
        return tuple(sorted(holding, key=lambda stage: stage.entry != level))

    def world_of(self, level: int) -> int:
        """The world ``level`` is entered in: that of the first of
        :meth:`stages_of`, the stage the picker shows it under; 1 for a level
        no stage reaches."""
        held = self.stages_of(level)
        return held[0].world if held else 1

    def slot_of(self, level: int) -> int:
        """The world-map slot a test run plays ``level`` in: that of the
        first of :meth:`stages_of`, the stage the picker shows it under; 0
        for a level no stage reaches."""
        held = self.stages_of(level)
        return held[0].slot if held else 0

    def short_name(self, level: int) -> str:
        """A tab's name for ``level``: ``1-1 $00`` for a stage's entry,
        ``1-1 #1 $3A`` for a level after an entry, ``Level $B8`` for a level no stage
        reaches. A level is named by the first of :meth:`stages_of`, the
        stage the picker shows it under."""
        held = self.stages_of(level)
        return held[0].level_name(level) if held else f"Level {label(level)}"

    def brief_name(self, level: int) -> str:
        """The shortest name that still tells ``level`` apart, for a label
        with little room: ``1-1`` for a stage's entry, else ``$3A``."""
        held = self.stages_of(level)
        if held and held[0].entry == level:
            return held[0].label
        return label(level)

    def long_name(self, level: int) -> str:
        """The window's name for ``level``: ``1-1 Make Eggs, Throw Eggs -
        #1 $3A``, the stage's name left out when it has none; ``Level $B8``
        for a level no stage reaches."""
        held = self.stages_of(level)
        if not held:
            return f"Level {label(level)}"
        stage = held[0]
        title = f"{stage.label} {stage.name}" if stage.name else stage.label
        return f"{title} - {stage.place(level)} {label(level)}"

    def heading(self, level: int) -> str:
        """A window's heading for ``level``: :meth:`long_name` after
        ``Level``, ``Level 1-1 Make Eggs, Throw Eggs - #1 $3A``; a level no
        stage reaches is ``Level $B8`` already."""
        name = self.long_name(level)
        return f"Level {name}" if self.stages_of(level) else name


def slot_label(slot: int) -> str:
    """A world-map slot as a person names it: ``1-3``, ``2-Extra``,
    ``2-Bonus``, ``Intro``, or ``slot $16`` for one that is none of them."""
    world, place = divmod(slot, SLOTS_PER_WORLD)
    if place < EXTRA_PLACE:
        return f"{world + 1}-{place + 1}"
    if place == EXTRA_PLACE:
        return f"{world + 1}-Extra"
    if place == EXTRA_PLACE + 1:
        return f"{world + 1}-Bonus"
    if slot in WORLD_ONE_PLACES:
        return WORLD_ONE_PLACES[slot]
    return f"slot ${slot:02X}"


def entrance_offset(indexes: bytes, slot: int) -> int | None:
    """The byte offset of ``slot``'s record in ``DATA_map_level_entrances``,
    from ``DATA_level_entrance_indexes``; ``None`` for a slot it gives none,
    or past its end."""
    if 2 * slot + 2 > len(indexes):
        return None
    at = int.from_bytes(indexes[2 * slot : 2 * slot + 2], "little")
    # An unused slot names record 0, which is slot 0's own.
    return at if at or not slot else None


def slot_entrances(indexes: bytes, records: bytes) -> Iterator[tuple[int, bytes]]:
    """Each used world-map slot and its entrance record, from
    ``DATA_level_entrance_indexes`` and ``DATA_map_level_entrances``."""
    for slot in range(len(indexes) // 2):
        at = entrance_offset(indexes, slot)
        if at is not None:
            yield slot, records[at : at + ENTRANCE_LENGTH]


def midway_offsets(indexes: bytes, records: int, slot: int) -> tuple[int, ...]:
    """The byte offsets of ``slot``'s records in
    ``DATA_map_level_midway_entrances``, ``records`` bytes long, a page
    each: from its word in ``DATA_level_midway_entrance_indexes`` up to the
    next larger word of any slot's (the table's end for the last), at most
    :data:`MIDWAY_PAGES`. None for a word of ``$0000`` past slot 0."""
    start = entrance_offset(indexes, slot)
    if start is None:
        return ()
    words = (
        int.from_bytes(indexes[at : at + 2], "little")
        for at in range(0, len(indexes) - 1, 2)
    )
    end = min((word for word in words if word > start), default=records)
    last = min(end, start + MIDWAY_PAGES * MIDWAY_LENGTH)
    return tuple(range(start, last, MIDWAY_LENGTH))


def midway_levels(indexes: bytes, records: bytes, slot: int) -> tuple[int, ...]:
    """The levels ``slot``'s middle-ring records restart in
    (:func:`midway_offsets`), an all-zero record being none."""
    found = []
    for at in midway_offsets(indexes, len(records), slot):
        record = records[at : at + MIDWAY_LENGTH]
        if any(record):
            found.append(record[0])
    return tuple(found)


def door_warps(table: bytes) -> tuple[int, ...]:
    """The levels the Rotating Doors warp to, from :data:`DOOR_WARPS`."""
    return tuple(item.destination for item in door_exits(table, 0))


def door_exits(table: bytes, screen: int) -> tuple[ScreenExit, ...]:
    """The Rotating Doors' warps from :data:`DOOR_WARPS`, each a record like
    a screen exit's, as a warp on ``screen``: the screen the doors are on."""
    return tuple(
        ScreenExit(screen, *table[at : at + ENTRANCE_LENGTH])
        for at in range(0, len(table), ENTRANCE_LENGTH)
    )


def stage_map(
    indexes: bytes,
    records: bytes,
    levels: Iterable[int],
    exits: Callable[[int], Iterable[int]],
    names: Mapping[int, str],
    midway_indexes: bytes = b"",
    midway_records: bytes = b"",
) -> StageMap:
    """The stages of the entrance tables, over ``levels``; ``exits`` gives a
    level's exit destinations, ``names`` the name of each slot that has one,
    and the midway tables each slot's middle-ring records
    (:func:`midway_levels`), whose levels come after those its entry
    reaches. A stage's level is always one of ``levels``: a slot or an exit
    naming anything else (a mini-battle, a level with no file) leads nowhere."""
    have = set(levels)
    known: dict[int, tuple[int, ...]] = {}
    stages = []
    for slot, record in slot_entrances(indexes, records):
        if record[0] not in have:
            continue
        found: dict[int, None] = {}
        waiting: deque[int] = deque()
        restarts = midway_levels(midway_indexes, midway_records, slot)
        for start in (record[0], *restarts):
            if start in have and start not in found:
                found[start] = None
                waiting.append(start)
            while waiting:
                level = waiting.popleft()
                if level not in known:
                    known[level] = tuple(exits(level))
                for destination in known[level]:
                    if destination in have and destination not in found:
                        found[destination] = None
                        waiting.append(destination)
        stages.append(Stage(slot, tuple(found), names.get(slot, "")))
    reached = {level for stage in stages for level in stage.levels}
    return StageMap(tuple(stages), tuple(sorted(have - reached)))


def exits_in(stream: bytes, properties: bytes) -> tuple[ScreenExit, ...]:
    """The screen exits of a level's object file: the one reader of a
    level's exits, for the stages and for :mod:`shiny_egg.warps`. None for a
    file that does not parse, which says why when it is opened. How widths
    read does not move the exits, so ``unsigned_widths`` is left at its
    default."""
    try:
        return parse(stream, properties).exits
    except StreamError:
        return ()


def exits_of(stream: bytes, properties: bytes) -> tuple[int, ...]:
    """The exit destinations of a level's object file, as :func:`exits_in`
    reads its exits."""
    return exit_destinations(exits_in(stream, properties))


def holds_doors(stream: bytes) -> bool:
    """Whether a level's sprite file places the Rotating Doors."""
    return bool(door_screens(stream))


def leads_to(
    objects: bytes, sprite_stream: bytes, properties: bytes, doors: bytes
) -> tuple[int, ...]:
    """The levels a level leads on to: its object file ``objects``' exit
    destinations, then, where its sprite file ``sprite_stream`` places the
    Rotating Doors, those of ``doors``, the warps they have in it."""
    found = exits_of(objects, properties)
    if holds_doors(sprite_stream):
        return found + door_warps(doors)
    return found


def door_screens(stream: bytes) -> tuple[int, ...]:
    """The screens a level's sprite file places the Rotating Doors on,
    ascending; none for a file that does not parse, which says why when it
    is opened."""
    try:
        placed = sprites.parse(stream).sprites
    except sprites.StreamError, sprites.SpriteError:
        return ()
    return tuple(
        sorted(
            {screen_of(item.x, item.y) for item in placed if item.id == ROTATING_DOORS}
        )
    )


def _read_built(
    project: Project, labels: Iterable[str]
) -> tuple[bytes, dict[str, int]] | None:
    """The image of ``project``'s built ROM and the addresses of ``labels``
    in it; ``None`` while it is not built."""
    if not project.built:
        return None
    rom = project.rom
    return rom.read_bytes(), labels_beside(rom, labels)


def _properties(image: bytes, names: Mapping[str, int]) -> bytes:
    return table(image, names, PROPERTIES, PROPERTIES_END)


def rom_properties(project: Project) -> bytes | None:
    """``DATA_object_property_table`` from ``project``'s built ROM; ``None``
    while it is not built."""
    built = _read_built(project, (PROPERTIES, PROPERTIES_END))
    return None if built is None else _properties(*built)


def rom_door_warps(project: Project) -> bytes | None:
    """:data:`DOOR_WARPS` from ``project``'s built ROM; ``None`` while it is
    not built."""
    built = _read_built(project, (DOOR_WARPS, DOOR_WARPS_END))
    return None if built is None else table(*built, DOOR_WARPS, DOOR_WARPS_END)


def rom_header_bits(project: Project) -> bytes | None:
    """:data:`HEADER_BITS` from ``project``'s built ROM; ``None`` while it is
    not built."""
    built = _read_built(project, (HEADER_BITS, HEADER_BITS_END))
    return None if built is None else table(*built, HEADER_BITS, HEADER_BITS_END)


def read_stage_map(
    project: Project,
    patches: Mapping[int, bytes],
    text: Callable[[Path], bytes] | None = None,
) -> StageMap:
    """The stages of ``project``: the entrance and midway tables, the object
    property table, the Rotating Doors' warps and the stage names from its
    built ROM with the patch set ``patches`` laid over it, as a load that
    carries the set holds them; each level's exits, whether it holds the
    doors and where doors of its own lead from its files and settings as
    saved; the names spelled with the character table ``text`` reads, the
    saved one unless given (a workspace's, so a table change shows before a
    save).

    A project not built yet (it is built when a level is first opened) has
    no tables: every level is one of the others."""
    # Here, not at the top: these modules read the stages.
    from shiny_egg.level_settings import every_loaded_doors
    from shiny_egg.strings_table import read_codec

    levels = level_ids(project)
    built = _read_built(project, TABLE_LABELS)
    if built is None:
        return StageMap(others=levels)
    image, names = built
    image = patched(image, 0, patches)
    rom = project.rom
    properties = _properties(image, names)
    doors = table(image, names, DOOR_WARPS, DOOR_WARPS_END)
    own_doors = every_loaded_doors(saved(project))

    def exits(level: int) -> tuple[int, ...]:
        return leads_to(
            read_objects(project.read, level),
            read_sprites(project.read, level),
            properties,
            own_doors.get(level, doors),
        )

    return stage_map(
        table(image, names, *ENTRANCE_INDEXES.symbols),
        table(image, names, *ENTRANCES.symbols),
        levels,
        exits,
        stage_names(
            image,
            labels_beside(rom, NAME_LABELS, superfx=True),
            read_codec(text or project.read).plain,
            SLOTS,
        ),
        table(image, names, *MIDWAY_INDEXES.symbols),
        table(image, names, *MIDWAYS.symbols),
    )
