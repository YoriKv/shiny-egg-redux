"""The ROM a test run plays, read and laid out without a core: the level
streams of the pointer table, where each level is entered, what a run cannot
be asked, where its held levels go in the free room, and the patch that opens
the debug free movement.

The play worker lays a run out in its core's mapped ROM
(:class:`~shiny_egg.emu.play.PlaySession`); an external run lays the same run
out in a file (:mod:`shiny_egg.external_run`). Both read the ROM through
these, so the two agree on every byte they place.

Loads no native library.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from shiny_egg.level_snapshot import CELLS_TALL, CELLS_WIDE
from shiny_egg.objects import EXIT_LENGTH, exit_records
from shiny_egg.play_request import HeldLevel
from shiny_egg.preview import ENTRANCE_INDEXES, ENTRANCES
from shiny_egg.stages import slot_entrances
from yi_tools import rom_map
from yi_tools.emu import game, objects, sprite_capture
from yi_tools.emu.game import NO_PAUSE_ITEMS
from yi_tools.level_data import (
    LEVEL_POINTERS,
    MAX_SPRITE_RECORDS,
    SPRITE_RECORD_LENGTH,
    SPRITE_TERMINATOR,
    WORLDS,
    pointer_offset,
)

#: What follows a stream placed in the free room: the bytes the loader reads
#: past a stream that ends at its exits' terminator.
PAD = b"\xff\xff"
#: Rows of the pointer table that are not level streams.
NOT_LEVELS = (0x38,)
#: Where a level is entered when no map entrance and no exit record names it.
DEFAULT_ENTRY = (0x07, 0x7A, 0)


class Refused(Exception):
    """A request that will not be served, said by name."""


def stream_pointers(image: bytes, names: Mapping[str, int]) -> list[int]:
    """The object stream of each row of the pointer table, to the first row
    that does not point into the ROM."""
    table = rom_map.rom_offset(names[LEVEL_POINTERS])
    pointers = []
    while True:
        at = pointer_offset(table, len(pointers), "obj")
        pointer = int.from_bytes(image[at : at + 3], "little")
        offset = rom_map.rom_offset(pointer)
        if offset is None or offset >= len(image):
            return pointers
        pointers.append(pointer)


def is_level(pointers: Sequence[int], level: int) -> bool:
    """Whether ``level`` is a row of the pointer table that is an object
    stream."""
    return 0 <= level < len(pointers) and level not in NOT_LEVELS


def streams(pointers: Sequence[int]) -> list[int]:
    """Every level-data ID that is an object stream."""
    return [n for n in range(len(pointers)) if is_level(pointers, n)]


def stock_stream(
    image: bytes, pointers: Sequence[int], properties: bytes, level: int
) -> bytes:
    """The ROM's own stream of a level: the bytes the loader reads, which
    may cross into the next bank (:func:`yi_tools.rom_map.carried_reach`)."""
    at = rom_map.rom_offset(pointers[level])
    stream = image[at : at + rom_map.carried_reach(pointers[level])]
    _, terminator = objects.record_offsets(stream, properties)
    exits = exit_records(stream[terminator + 1 :])
    end = terminator + 1 + len(exits) * EXIT_LENGTH
    # The loader reads one byte past the exits' terminator.
    return stream[: end + 2]


def stock_sprites(image: bytes, names: Mapping[str, int], level: int) -> bytes:
    """The ROM's own sprite stream of a level, to its terminator."""
    row = pointer_offset(rom_map.rom_offset(names[LEVEL_POINTERS]), level, "spr")
    start = end = rom_map.rom_offset(int.from_bytes(image[row : row + 3], "little"))
    while image[end : end + 2] != SPRITE_TERMINATOR:
        end += SPRITE_RECORD_LENGTH
    return image[start : end + 2]


def level_entries(
    image: bytes,
    names: Mapping[str, int],
    pointers: Sequence[int],
    properties: bytes,
) -> dict[int, tuple[int, int, int]]:
    """Where each level is entered, as an exit record's X, Y and arrival
    state: its map entrance where it has one, else the first exit record of
    any level that leads to it."""
    indexes = rom_map.table(image, names, *ENTRANCE_INDEXES.symbols)
    records = rom_map.table(image, names, *ENTRANCES.symbols)
    entries: dict[int, tuple[int, int, int]] = {}
    for _, (level, x, y, _) in slot_entrances(indexes, records):
        entries.setdefault(level, (x, y, 0))
    for level in streams(pointers):
        stream = stock_stream(image, pointers, properties, level)
        _, terminator = objects.record_offsets(stream, properties)
        for _, destination, x, y, state in exit_records(stream[terminator + 1 :]):
            if destination < len(pointers):
                entries.setdefault(destination, (x, y, state))
    return entries


def sprite_records(sprites: bytes, refused: str) -> list[sprite_capture.Record]:
    """The records of the sprite stream ``sprites``: ``ValueError`` for a
    stream that does not parse, and :class:`Refused` for more than the game
    numbers, ``refused`` (formatted with the count) naming them."""
    records = sprite_capture.records(sprites)
    if len(records) > MAX_SPRITE_RECORDS:
        raise Refused(
            f"{refused.format(len(records))}: "
            f"the game allows at most {MAX_SPRITE_RECORDS}"
        )
    return records


def check_world(world: int) -> None:
    if not 1 <= world <= WORLDS:
        raise Refused(f"there is no world {world}: the worlds are 1 to {WORLDS}")


def refuse_carried(eggs: int, keys: int, items: Sequence[int]) -> None:
    """Refuse by name more eggs and keys than Yoshi carries, and counts of
    items the pause screen cannot hold."""
    try:
        game.inventory(eggs, keys)
        game.pause_items(items)
    except ValueError as error:
        raise Refused(str(error)) from None


def refuse_run(
    world: int,
    levels: Sequence[HeldLevel],
    start: tuple[int, int] | None,
    pointers: Sequence[int],
    properties: bytes,
    room: int,
    eggs: int = 0,
    keys: int = 0,
    items: Sequence[int] = NO_PAUSE_ITEMS,
) -> None:
    """Refuse by name what a level's run cannot be asked: no level, another
    world, a start off the grid, and what :func:`refuse_carried` and
    :func:`refuse_held` refuse."""
    if not levels:
        raise Refused("a run needs a level to enter")
    check_world(world)
    if start is not None and not (
        0 <= start[0] < CELLS_WIDE and 0 <= start[1] < CELLS_TALL
    ):
        raise Refused(f"a start is a cell of the grid, not {start}")
    refuse_carried(eggs, keys, items)
    refuse_held(levels, pointers, properties, room)


def refuse_map(
    world: int,
    worlds: int,
    levels: Sequence[HeldLevel],
    pointers: Sequence[int],
    properties: bytes,
    room: int,
    items: Sequence[int] = NO_PAUSE_ITEMS,
) -> None:
    """Refuse by name what a world map's run cannot be asked: a count of
    worlds the game lacks, a world past them, and what
    :func:`refuse_carried` and :func:`refuse_held` refuse."""
    if not 1 <= worlds <= WORLDS:
        raise Refused(
            f"{worlds} worlds cannot be unlocked: the worlds are 1 to {WORLDS}"
        )
    check_world(world)
    if world > worlds:
        raise Refused(f"world {world} is not one of the {worlds} unlocked")
    refuse_carried(0, 0, items)
    refuse_held(levels, pointers, properties, room)


def refuse_held(
    levels: Sequence[HeldLevel],
    pointers: Sequence[int],
    properties: bytes,
    room: int,
) -> None:
    """Refuse by name held levels the ROM does not have or that are held
    twice, a stream that does not parse, and more held than the free room
    holds."""
    seen = set()
    for held in levels:
        if not is_level(pointers, held.level):
            raise Refused(f"this ROM has no level ${held.level:02X} to hold")
        if held.level in seen:
            raise Refused(f"level ${held.level:02X} is held twice")
        seen.add(held.level)
        try:
            objects.record_offsets(held.objects, properties)
            sprite_records(held.sprites, f"level ${held.level:02X} has {{}} sprites")
        except ValueError as error:
            raise Refused(f"level ${held.level:02X}: {error}") from None
    needed = sum(len(held.objects) + len(PAD) + len(held.sprites) for held in levels)
    if needed > room:
        raise Refused(
            f"the {len(levels)} held levels need {needed} bytes, and the ROM "
            f"has {room} free"
        )


class Placed(NamedTuple):
    """A held level's two streams as the free room holds them: the image
    offset of each and the bytes there."""

    level: int
    objects_at: int
    objects: bytes
    sprites_at: int
    sprites: bytes


def placements(levels: Sequence[HeldLevel], free: int) -> list[Placed]:
    """Where each of ``levels`` goes in the free room from image offset
    ``free``: its object stream and :data:`PAD`, then its sprite stream,
    one level after another."""
    placed = []
    at = free
    for held in levels:
        stream = held.objects + PAD
        placed.append(Placed(held.level, at, stream, at + len(stream), held.sprites))
        at += len(stream) + len(held.sprites)
    return placed


def differing_runs(before: bytes, after: bytes) -> list[tuple[int, bytes, bytes]]:
    """Each run of bytes that differs between two images of one length, as
    its offset and the two runs."""
    runs: list[tuple[int, bytes, bytes]] = []
    at, chunk = 0, 0x1000
    while at < len(before):
        if before[at : at + chunk] == after[at : at + chunk]:
            at += chunk
            continue
        if before[at] == after[at]:
            at += 1
            continue
        end = at
        while end < len(before) and before[end] != after[end]:
            end += 1
        runs.append((at, before[at:end], after[at:end]))
        at = end
    return runs


def free_movement(rom: Path) -> dict[int, bytes]:
    """The patch that opens the cartridge's debug body
    (:data:`~yi_tools.emu.game.DEBUG_SWITCH`) in the built ROM ``rom``, by
    its symbols beside it: the release build's ``BRA`` over the body made a
    branch of nothing. Empty for a ROM assembled with the debug features,
    whose switch is ``NOP`` already. :class:`Refused`, worded for the
    person, for a ROM with anything else there: a patch of theirs moved or
    rewrote the switch, and the byte is not the ``BRA``'s operand."""
    try:
        address = rom_map.labels_beside(rom, [game.DEBUG_SWITCH])[game.DEBUG_SWITCH]
    except KeyError:
        raise Refused(f"{rom.name} has no {game.DEBUG_SWITCH}") from None
    at = rom_map.rom_offset(address)
    with rom.open("rb") as image:
        image.seek(at)
        opcode = image.read(1)[0]
    if opcode == game.NOP:
        return {}
    if opcode != game.BRA:
        raise Refused(
            f"{rom.name} begins {game.DEBUG_SWITCH} with ${opcode:02X}, not the "
            f"release build's BRA: a patch changed it"
        )
    return {at + 1: game.DEBUG_SWITCH_ON}
