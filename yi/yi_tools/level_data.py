"""The shape of a level's data in the ROM: the files the source includes for
it, the pointer table that finds each level's streams, the object stream's
header and records, the sprite stream's records, and the world-map slots that
enter levels.

Loads no emulator core: extraction and the emulator helpers read it, and so
does the editor's own process.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterable, Iterator
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from yi_tools.features import ADDITIONAL_LEVEL_IDS
from yi_tools.sites import JSL, CannotLocate, Holding, Hook, Identified, Site, hooked

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

#: Where the level files are, within the assets root.
LEVEL_FOLDER = "LevelData"
#: The label of a level's object or sprite file, where the source includes it,
#: and the file's name without ``.bin``: the level-data ID and which of the
#: two, ``obj`` or ``spr``.
LEVEL_FILE_LABEL = re.compile(r"DATA_level_([0-9A-F]{2})_(obj|spr)")
#: The level-data files the source labels by their address instead: an object
#: stream two levels share (``$BF`` and ``$D0``), level ``$7D``'s object stream,
#: and the seed-spitting mini-battles' arena, an object stream no level's
#: pointer names.
LEVEL_FILES_BY_ADDRESS = frozenset({"DATA_11DC0F", "DATA_169D23", "DATA_15FCEB"})


def is_level_file(label: str) -> bool:
    """Whether ``label`` is where the source includes a level-data file."""
    return (
        label in LEVEL_FILES_BY_ADDRESS or LEVEL_FILE_LABEL.fullmatch(label) is not None
    )


def level_label(level: int, kind: str) -> str:
    """The label of level-data ID ``level``'s ``obj`` or ``spr`` file."""
    return f"DATA_level_{level:02X}_{kind}"


@functools.cache
def level_file(label: str) -> PurePosixPath:
    """Where the level file the source labels ``label`` is, in the assets
    root. Kept: a level budget asks for every file's on each change of
    tab, and a path made again is hashed again."""
    return PurePosixPath(LEVEL_FOLDER, f"{label}.bin")


#: The level pointer table: a row of two 24-bit pointers per level-data ID.
#: The ``LDA.l DATA_object_property_table,x`` of the object-stream parser,
#: through which a reader of an image finds the table.
PROPERTIES_READER = Site("CODE_108C33", 0x08)
#: The table's bytes: one per object ID.
PROPERTIES_LENGTH = 0x100
LEVEL_POINTERS = "YI_LevelDataPtrsAndEntranceData_Ptrs"
#: The bytes of one row.
POINTER_ROW = 6
#: The cartridge's level-data IDs: the table's rows.
LEVELS = range(0x00, 0xDE)
#: The bandit mini-battles' IDs, which a screen exit names in place of a
#: level: ``CODE_apply_screen_exit_destination`` sends each to its minigame.
MINI_BATTLES = range(LEVELS.stop, 0xEA)
#: The level-data IDs Additional level IDs adds past the mini-battles' (the
#: source's ``!AdditionalLevelIDs_First`` up), each a row of its pointer
#: table and a level of its own.
ADDED_LEVELS = range(MINI_BATTLES.stop, 0x100)
#: Every level-data ID a build may have.
ANY_LEVEL = (*LEVELS, *ADDED_LEVELS)


def built_levels(features: Iterable[str]) -> tuple[int, ...]:
    """The level-data IDs a build with ``features`` on has: the cartridge's,
    and with Additional level IDs :data:`ADDED_LEVELS`."""
    if ADDITIONAL_LEVEL_IDS.on(features):
        return ANY_LEVEL
    return tuple(LEVELS)


#: Where in a row the object stream's pointer is, and the sprite stream's.
OBJECT_POINTER = 0
SPRITE_POINTER = 3
_POINTERS = {"obj": OBJECT_POINTER, "spr": SPRITE_POINTER}


def pointer_offset(table: int, level: int, kind: str) -> int:
    """Where level-data ID ``level``'s ``obj`` or ``spr`` pointer is, for the
    pointer table at offset ``table`` of an image."""
    return table + level * POINTER_ROW + _POINTERS[kind]


#: The object stream's header: the bytes before its first record.
HEADER_LENGTH = 10

#: The sprite stream: records of three bytes, ``iiiiiiii YYYYYYYI XXXXXXXX``
#: (the ID's low eight bits; the row in bits 7-1 and the ID's ninth bit in
#: bit 0; the column), then the word ``$FFFF``.
SPRITE_RECORD_LENGTH = 3
SPRITE_TERMINATOR = b"\xff\xff"
#: A record's index is a byte (``!EXRAM_YI_Level_NorSpr_StageID``).
MAX_SPRITE_RECORDS = 0x100
#: The first ID of the special sprites, which spawn into
#: ``!RAM_YI_Level_NorSpr_ActiveSpecialSpritesTable`` and never draw.
FIRST_SPECIAL_SPRITE = 0x1BA


def decode_sprite_record(raw: bytes) -> tuple[int, int, int]:
    """The sprite ID, column and row of the sprite record ``raw``."""
    low, high, x = raw
    return low | (high & 1) << 8, x, high >> 1


def sprite_records(stream: bytes) -> Iterator[tuple[int, int, int]]:
    """Each record of a sprite stream (:func:`decode_sprite_record`), to its
    terminator; :class:`ValueError` once the bytes run out with none."""
    for at in range(0, len(stream), SPRITE_RECORD_LENGTH):
        raw = stream[at : at + SPRITE_RECORD_LENGTH]
        if raw.startswith(SPRITE_TERMINATOR):
            return
        if len(raw) < SPRITE_RECORD_LENGTH:
            break
        yield decode_sprite_record(raw)
    count = len(stream) // SPRITE_RECORD_LENGTH
    raise ValueError(f"the sprite stream has no $FF $FF after {count} records")


def encode_sprite_record(sprite: int, x: int, y: int) -> bytes:
    """The sprite record of ID ``sprite`` at column ``x``, row ``y``."""
    return bytes((sprite & 0xFF, y << 1 | sprite >> 8, x))


#: What a blank level's files stand for: a level file of no bytes is a level
#: with every header field 0, no objects and no exits (the object list's
#: ``$FF`` and the exit list's), and no sprites (the sprite list's
#: ``$FFFF``). The game loads it (``docs/yi/building.md``, "Level data that
#: grows").
BLANK_OBJECTS = bytes(HEADER_LENGTH) + b"\xff\xff"
BLANK_SPRITES = SPRITE_TERMINATOR

#: World-map slots per world, ``DATA_level_entrance_indexes`` being in world
#: order; and the worlds.
SLOTS_PER_WORLD = 12
WORLDS = 6
#: Every world-map slot: ``world * SLOTS_PER_WORLD + place``.
SLOTS = WORLDS * SLOTS_PER_WORLD


#: A standard object's ``DATA_object_property_table`` bits 2-5, which the
#: game never reads, and their values for a record that carries more than its
#: sizes, the objects of Custom tiles (``docs/yi/custom-tiles.md``): a cell
#: word (the direct tile), or a tile pattern (``dims`` and its words). Every
#: stock byte has 0 there, or ``$3C`` in the ``$FF`` rows no level places.
_CARRIED_BITS = 0x3C
_WORD_CARRIED = 0x04
_PATTERN_CARRIED = 0x08
#: A pattern's ``dims`` byte, ``hhhhwwww``: its height and width, less one.
PATTERN_DIMS_LENGTH = 1


def word_carried(properties: bytes, id: int) -> bool:
    """Whether standard object ``id``'s record ends in a cell word, two
    bytes after its sizes; ``properties`` is ``DATA_object_property_table``.
    Bank10 reads only the byte's low two bits, the sizes, and the object's
    init reads the word."""
    return properties[id] & _CARRIED_BITS == _WORD_CARRIED


def pattern_carried(properties: bytes, id: int) -> bool:
    """Whether standard object ``id``'s record carries a tile pattern after
    its sizes: a ``dims`` byte, ``hhhhwwww``, then ``(w + 1) * (h + 1)`` cell
    words. ``properties`` is ``DATA_object_property_table``."""
    return properties[id] & _CARRIED_BITS == _PATTERN_CARRIED


def pattern_words(dims: int) -> int:
    """How many cell words a pattern of ``dims``, ``hhhhwwww``, carries."""
    return ((dims & 0x0F) + 1) * ((dims >> 4) + 1)


class TruncatedRecord(ValueError):
    """An object record that runs past the end of its stream."""

    def __init__(self, message: str, index: int | None = None) -> None:
        super().__init__(message)
        #: The record's index in the stream, where the reader counts them.
        self.index = index


class MissingTerminator(ValueError):
    """An object stream whose records end with the stream, no ``$FF`` after
    them."""


def record_length(stream: bytes, at: int, properties: bytes) -> int:
    """The length of the object record at offset ``at`` of ``stream``:
    ``properties`` is ``DATA_object_property_table``. An extended object
    (first byte ``$00``) is four; a standard one is four, five when bit 1 of
    its byte says it has both sizes, two more when it carries a cell word
    (:func:`word_carried`), and its pattern's bytes more when it carries a
    pattern (:func:`pattern_carried`), whose ``dims`` byte the stream must
    hold: a :class:`TruncatedRecord` names the record otherwise."""
    first = stream[at]
    if not first:
        return 4
    length = 5 if properties[first] & 2 else 4
    if word_carried(properties, first):
        return length + 2
    if pattern_carried(properties, first):
        if at + length >= len(stream):
            raise TruncatedRecord(
                f"offset {at}: the stream ends before object ${first:02X}'s"
                " pattern size"
            )
        dims = stream[at + length]
        return length + PATTERN_DIMS_LENGTH + 2 * pattern_words(dims)
    return length


def record_offsets(stream: bytes, properties: bytes) -> tuple[list[int], int]:
    """Where each record of a whole object stream starts, and where the
    ``$FF`` after the last is. ``properties`` is ``DATA_object_property_table``
    (:func:`record_length`). A record past the stream's end is a
    :class:`TruncatedRecord`, records that end with it a
    :class:`MissingTerminator`."""
    records = []
    at = HEADER_LENGTH
    while at < len(stream) and stream[at] != 0xFF:
        index = len(records)
        records.append(at)
        try:
            at += record_length(stream, at, properties)
        except TruncatedRecord as error:
            raise TruncatedRecord(str(error), index) from None
        if at > len(stream):
            raise TruncatedRecord(f"record {index} runs past the stream", index)
    if at >= len(stream):
        raise MissingTerminator(
            f"the object stream has no $FF after its {len(records)} records"
        )
    return records, at


# -- identifying Additional level IDs in an image ------------------------------

#: Additional level IDs' hook (``docs/yi/building.md``): in
#: ``CODE_apply_screen_exit_destination``, a ``JSL`` to
#: :data:`EXIT_DESTINATION` then :data:`EXIT_HOOK_TAIL` in place of the
#: cartridge's ``CMP.w #$00DE : BCC : SBC.w #$00DE``.
EXIT_HOOK = Hook(Site("CODE_apply_screen_exit_destination", 0x0A), 8)
#: What follows the hook's ``JSL``: the ``BCC`` to
#: ``CODE_set_player_entrance_from_exit``, a byte later than the cartridge's,
#: and two ``NOP``.
EXIT_HOOK_TAIL = bytes((0x90, 0x21, 0xEA, 0xEA))
#: The hook's routine, and where in it the ``CMP.w`` operand that names the
#: first added level is.
EXIT_DESTINATION = "CODE_AdditionalLevelIDs_ExitDestination"
EXIT_DESTINATION_FIRST = 6


def exit_destination_code(first: int) -> bytes:
    """:data:`EXIT_DESTINATION`'s bytes as a build assembles them, its first
    added level ``first``."""
    return (
        bytes((0xC9, 0xDE, 0x00, 0x90, 0x0B, 0xC9))
        + first.to_bytes(2, "little")
        + bytes((0xB0, 0x05, 0xE9, 0xDD, 0x00, 0x38, 0x6B, 0x18, 0x6B))
    )


EXIT_DESTINATION_LENGTH = len(exit_destination_code(0))


def identify(rom: Rom) -> Identified:
    """Whether ``rom`` holds Additional level IDs: the hook, and at its
    ``JSL``'s target :data:`EXIT_DESTINATION`'s bytes naming
    :data:`ADDED_LEVELS`' first. Its own: the hook and the routine."""
    found = hooked(rom, (EXIT_HOOK,), ADDITIONAL_LEVEL_IDS.name)
    if found is not None:
        return found
    at = rom.site_offset(EXIT_HOOK.site)
    sites = ((at, at + EXIT_HOOK.displaced),)
    try:
        tail = rom.image[at + 4 : at + EXIT_HOOK.displaced]
        if tail != EXIT_HOOK_TAIL:
            raise CannotLocate(
                f"the code after the JSL at {EXIT_HOOK.site} is {tail.hex(' ')} "
                f"where the build has {EXIT_HOOK_TAIL.hex(' ')}"
            )
        routine = rom.hook(EXIT_HOOK.site, JSL)
        code = rom.read(routine, EXIT_DESTINATION_LENGTH)
    except CannotLocate as error:
        return Identified(Holding.PARTLY, str(error), sites, sites)
    first = int.from_bytes(
        code[EXIT_DESTINATION_FIRST : EXIT_DESTINATION_FIRST + 2], "little"
    )
    if code != exit_destination_code(first):
        why = (
            f"the code at ${routine:06X}, which the JSL at {EXIT_HOOK.site} "
            f"calls, is not {EXIT_DESTINATION}"
        )
    elif first != ADDED_LEVELS.start:
        why = (
            f"its {EXIT_DESTINATION} at ${routine:06X} adds levels from "
            f"${first:04X}, where this editor's adds them from "
            f"${ADDED_LEVELS.start:02X}"
        )
    else:
        start = rom.offset(routine)
        return Identified(
            Holding.HELD, "", sites, (*sites, (start, start + EXIT_DESTINATION_LENGTH))
        )
    return Identified(Holding.PARTLY, why, sites, sites)
