"""The Levels kind of the ROM import: each level-data ID's object and sprite
streams.

**Found as the game finds them.** The level pointer table is where the
operands of the ``LDA.l`` instructions that read it point
(:data:`TABLE_READERS`: ``CODE_load_level_data_pointers`` and the intro
cutscene's copy of it), less the byte of a row each reads; they must agree.
Each row's two pointers then lead to the streams, and
``DATA_object_property_table``, found the same way, says how long each object
record is.

**The rows are** ``$00``-``$DD``, and ``$EA``-``$FF``, the levels
Additional level IDs adds (:data:`~yi_tools.level_data.ADDED_LEVELS`), in an
image that holds that feature (:func:`yi_tools.level_data.identify`, asked
through :mod:`shiny_egg.rom_import.identify`); rows ``$DE``-``$E9`` are
never read. In an image that does not hold it the added levels are blank, as
the stock cartridge's are; in one that holds part of it each cannot be read,
said why.

**Measured by parsing, never by the next stream's start**: the object
stream's header, its records up to ``$FF`` and its screen exits as the
loader reads them (:func:`shiny_egg.objects.read_exits`), the sprite stream's
records up to ``$FFFF``. Each is bounded as the game reads it
(:meth:`yi_tools.foreign.Rom.stream`): the object stream by what the 65816's
16-bit index reaches, carrying into the next bank where that is the next
image byte (``$40-$5F``) and stopping at a LoROM bank's end; the sprite list
by its bank's end, inside which the SuperFX reads it. A stream that does not
parse makes its level unreadable, said in the plan with where its reader
stops, and the other levels proceed.

**A level's content is its streams as the project stores them**: the header
and records as read, the exits with their terminator, the sprites with
theirs. So a stream that borrows the next file's byte for its exits (level
``$7D``), two rows sharing a stream (``$BF``, ``$D0``) and a sprite pointer
onto another list's ``$FFFF`` (``$19``, ``$CB``) read as the files extraction
derives for them. The two empty slots (:data:`EMPTY_SLOTS`) read as a blank
level, the files extraction derives for them, while nothing is put there:
their pointers are the cartridge's (into free bytes, the object pointer one
byte before the mini-battle arena, which it then reads), lead to nothing
that parses, or to streams of no object, exit or sprite (a build with
Expandable levels points them at the blank stream). Their streams are then
not claimed. An added level is read as any other.

**The plan** makes every level the image's: one equal to the stock
cartridge's, or one the image's streams do not parse for, puts back a
project's edit of it; a changed one lands unless the project already holds
it. A level of a blank object and sprite stream is written as
a deleted level, files of no bytes. Expandable levels is asked for when a
derived file or a deleted level is written, or the level data would not fit
the cartridge's runs, by the build's own pricing
(:func:`shiny_egg.level_budget.totals`); Additional level IDs, with
Expandable levels it is built on, when an added level is written or a level
landing has a screen exit to one (:func:`_leads`; one in an image without
them imports as it stands, its line saying so); Expandable graphics too when it fits
only in the room the compressed graphics leave, as the Graphics and Tilemaps
kinds, planned before this one, leave them. A level landing that holds a
direct tile or a tile pattern asks for Custom tiles, which those records
are read with: the image's property table says what each record carries
(:func:`yi_tools.level_data.record_length`).

Qt-free.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from shiny_egg.level_budget import read_level_data, totals
from shiny_egg.levels import (
    added_features,
    expandable,
    object_file,
    read_objects,
    read_sprites,
    sprite_file,
)
from shiny_egg.levels import label as level_name
from shiny_egg.objects import EXIT_LENGTH, MINI_BATTLES, NO_EXITS
from shiny_egg.rom_import.graphics import after_graphics
from shiny_egg.rom_import.identify import identity
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading
from shiny_egg.wording import plural
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.features import (
    ADDITIONAL_LEVEL_IDS,
    CUSTOM_TILES,
    EXPANDABLE_GRAPHICS,
    EXPANDABLE_LEVELS,
)
from yi_tools.foreign import (
    LEVEL_LOADER,
    LEVEL_TABLE_READS,
    CannotLocate,
    Holding,
    Range,
    Rom,
    Site,
)
from yi_tools.level_data import (
    ADDED_LEVELS,
    BLANK_OBJECTS,
    BLANK_SPRITES,
    HEADER_LENGTH,
    POINTER_ROW,
    PROPERTIES_LENGTH,
    PROPERTIES_READER,
    SPRITE_RECORD_LENGTH,
    SPRITE_TERMINATOR,
    MissingTerminator,
    TruncatedRecord,
    pattern_carried,
    pointer_offset,
    record_offsets,
    word_carried,
)
from yi_tools.level_layout import DERIVED

#: The rows of the cartridge's pointer table: the level-data IDs below the
#: mini-battles.
ROWS = MINI_BATTLES.start
#: The rows of an image's that holds the levels Additional level IDs adds.
ADDED_ROWS = ADDED_LEVELS.stop

#: Each ``LDA.l`` that reads the level pointer table, and the byte of a row
#: its operand names.
TABLE_READERS: tuple[tuple[Site, int], ...] = (
    *((Site(LEVEL_LOADER, offset), byte) for offset, byte in LEVEL_TABLE_READS),
    (Site("CODE_gm38_load_intro_cutscene", 0x3B), 0),
    (Site("CODE_gm38_load_intro_cutscene", 0x41), 1),
    (Site("CODE_gm38_load_intro_cutscene", 0x47), 3),
    (Site("CODE_gm38_load_intro_cutscene", 0x4F), 5),
)

#: The level-data IDs whose rows are empty slots on the cartridge: derived
#: files of nothing, for both streams.
EMPTY_SLOTS = frozenset(
    one.level for one in DERIVED if one.source is None and not one.suffix
)
#: The derived files, which only a build with Expandable levels reads, an
#: added level's only with Additional level IDs too.
_DERIVED_FILES = frozenset((one.level, one.kind) for one in DERIVED)


@dataclass(frozen=True)
class Level:
    """One level's streams, as the project's two files hold them."""

    objects: bytes
    sprites: bytes
    #: The screen exits the stream lists on a screen listed again later,
    #: which the game never reads and the project's file leaves out.
    dropped: int = field(default=0, compare=False)
    #: Whether a record places a cell word: a direct tile or a tile pattern,
    #: which only a build with Custom tiles reads.
    places_words: bool = field(default=False, compare=False)
    #: The added levels (:data:`~yi_tools.level_data.ADDED_LEVELS`) its
    #: screen exits lead to, a warp's destination or a mini-battle's return,
    #: which only a build with Additional level IDs has.
    leads: frozenset[int] = field(default=frozenset(), compare=False)
    #: Whether the image has no added level, its code sending an exit to
    #: one past the mini-battles' rows.
    rowless: bool = field(default=False, compare=False)

    @property
    def blank(self) -> bool:
        return self.objects == BLANK_OBJECTS and self.sprites == BLANK_SPRITES


#: A blank level: what a deleted level's files of no bytes stand for.
BLANK = Level(BLANK_OBJECTS, BLANK_SPRITES)

#: A level's content: its streams, or why they cannot be read.
type Content = Mapping[int, Level | str]


class _Unreadable(ValueError):
    """A stream that does not parse, with the image range it reached."""


def table_offset(rom: Rom) -> int:
    """Where the level pointer table is in ``rom``'s image, from its readers;
    :class:`CannotLocate` when one's code is not stock's or they disagree."""
    return rom.locate(TABLE_READERS, "the level pointer table")


def _objects(
    rom: Rom, address: int, properties: bytes
) -> tuple[bytes, int, Range, bool, frozenset[int]]:
    """The object stream at bus ``address`` as the project stores it, the
    screen exits it drops (:func:`_exits`), the range the loader reads,
    whether a record carries a cell word or a tile pattern, and the added
    levels its exits lead to (:func:`_leads`)."""
    at, data = rom.stream(address)
    if len(data) < HEADER_LENGTH:
        raise _Unreadable(
            f"the object stream ends inside its header, {_reach(address, data)}"
        )
    try:
        starts, end = record_offsets(data, properties)
    except (MissingTerminator, TruncatedRecord):
        raise _Unreadable(
            f"the object records run on, {_reach(address, data)}"
        ) from None
    try:
        exits, dropped, read = _exits(data[end + 1 :])
    except _Unreadable as error:
        raise _Unreadable(f"{error}, {_reach(address, data)}") from None
    stream = data[: end + 1] + exits + b"\xff"
    words = any(
        data[one]
        and (
            word_carried(properties, data[one])
            or pattern_carried(properties, data[one])
        )
        for one in starts
    )
    return stream, dropped, (at, at + end + 1 + read), words, _leads(exits)


def _leads(exits: bytes) -> frozenset[int]:
    """The added levels the screen exit records ``exits`` lead to: a warp's
    destination, a mini-battle's return. A byte past the mini-battles is a
    warp's destination in any image, as the editor reads exits
    (:class:`shiny_egg.objects.ScreenExit`)."""
    found = set()
    for at in range(0, len(exits), EXIT_LENGTH):
        _, b1, _, _, b4 = exits[at : at + EXIT_LENGTH]
        found.add(b4 if b1 in MINI_BATTLES else b1)
    return frozenset(found & set(ADDED_LEVELS))


def _exits(tail: bytes) -> tuple[bytes, int, int]:
    """The screen exits at the start of ``tail`` as the loader reads them
    (``CODE_108BAF``): their records, a screen listed twice keeping its last
    as the live exit table does; how many records that drops; and the bytes
    the loader reads. None when the first byte has bit 7 set; else records up
    to one that starts with ``$FF``, a later screen byte masked to 7 bits."""
    if not tail:
        raise _Unreadable("the object stream ends before its screen exits")
    if tail[0] & NO_EXITS:
        return b"", 0, 1
    kept: dict[int, bytes] = {}
    dropped = 0
    at = 0
    while not (at and tail[at : at + 1] == b"\xff"):
        record = tail[at : at + EXIT_LENGTH]
        if len(record) < EXIT_LENGTH:
            raise _Unreadable("the screen exits run on")
        screen = record[0] & ~NO_EXITS
        dropped += kept.pop(screen, None) is not None
        kept[screen] = bytes((screen,)) + record[1:]
        at += EXIT_LENGTH
    return b"".join(kept.values()), dropped, at + 1


def _reach(address: int, data: bytes) -> str:
    """Where a reader stops that reached ``data`` from bus ``address``, as
    an unreadable stream says it."""
    return (
        f"past ${address + len(data) - 1:06X}, the last byte the loader reaches "
        f"from ${address:06X}"
    )


def _sprites(rom: Rom, address: int) -> tuple[bytes, Range]:
    """The sprite stream at bus ``address`` and the range the loader
    reads: inside its bank, as the SuperFX reads it."""
    at, data = rom.stream(address, carries=False)
    end = 0
    while data[end : end + 2] != SPRITE_TERMINATOR:
        if end + SPRITE_RECORD_LENGTH > len(data):
            raise _Unreadable(
                f"the sprite list has no $FFFF up to ${address + len(data) - 1:06X},"
                f" the last byte of its bank, which the SuperFX reads it inside"
            )
        end += SPRITE_RECORD_LENGTH
    end += len(SPRITE_TERMINATOR)
    return data[:end], (at, at + end)


def _pointers(image: bytes, table: int, level: int) -> tuple[int, int]:
    """Level ``level``'s object and sprite pointers, in the pointer table at
    image offset ``table``."""
    return tuple(  # type: ignore[return-value]
        int.from_bytes(image[at : at + 3], "little")
        for at in (
            pointer_offset(table, level, "obj"),
            pointer_offset(table, level, "spr"),
        )
    )


def _empty(level: Level) -> bool:
    """A level with no object, no exit and no sprite, whatever its header."""
    return (
        level.objects[HEADER_LENGTH:] == BLANK_OBJECTS[HEADER_LENGTH:]
        and level.sprites == BLANK_SPRITES
    )


def _files(level: int) -> tuple[Path, Path]:
    return object_file(level), sprite_file(level)


#: The stock cartridge's reading, by its image's SHA-1.
_STOCK: dict[bytes, Reading] = {}


class Levels:
    """The level streams, by level-data ID."""

    id = "levels"
    title = "Levels"

    def read(self, rom: Rom) -> Reading:
        if rom.image != rom.stock_image:
            return self._read(rom)
        # The stock cartridge's, read once: every plan and verify asks.
        key = hashlib.sha1(rom.stock_image).digest()
        if key not in _STOCK:
            _STOCK[key] = self._read(rom)
        return _STOCK[key]

    def _read(self, rom: Rom) -> Reading:
        table = table_offset(rom)
        added = identity(rom, ADDITIONAL_LEVEL_IDS)
        held = added.state is Holding.HELD
        rows = ADDED_ROWS if held else ROWS
        if table + rows * POINTER_ROW > rom.size:
            raise CannotLocate("the level pointer table runs past the image's end")
        properties = rom.read(rom.operand(PROPERTIES_READER), PROPERTIES_LENGTH)
        claims: list[Range] = [(table, table + rows * POINTER_ROW)]
        claims += [rom.operand_span(site) for site, _ in TABLE_READERS]
        stock = Rom.stock(rom.stock_image, rom.labels)
        stock_table = table_offset(stock)
        content: dict[int, Level | str] = {}
        if added.state is Holding.NONE:
            content.update(dict.fromkeys(ADDED_LEVELS, BLANK))
        elif added.state is Holding.PARTLY:
            content.update(dict.fromkeys(ADDED_LEVELS, added.why))
        levels = (*range(ROWS), *(ADDED_LEVELS if held else ()))
        for level in levels:
            pointers = _pointers(rom.image, table, level)
            if level in EMPTY_SLOTS and pointers == _pointers(
                stock.image, stock_table, level
            ):
                content[level] = BLANK
                continue
            try:
                objects, dropped, reached, words, leads = _objects(
                    rom, pointers[0], properties
                )
                sprites, reached_sprites = _sprites(rom, pointers[1])
            except (_Unreadable, CannotLocate) as error:
                content[level] = BLANK if level in EMPTY_SLOTS else str(error)
                continue
            claims += [reached, reached_sprites]
            found = Level(
                objects,
                sprites,
                dropped,
                words,
                leads,
                not held,
            )
            content[level] = BLANK if level in EMPTY_SLOTS and _empty(found) else found
        return Reading(content, tuple(claims))

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        read = view.read_file
        lands: list[Item] = []
        skipped: list[Item] = []
        replaces: list[Path] = []
        staged: dict[Path, bytes | None] = {}
        expands = False
        adds = False
        words = False
        for level, found in sorted(theirs.content.items()):
            subject = f"Level {level_name(level)}"
            held = [path for path in _files(level) if view.holds(path)]
            if isinstance(found, str):
                skipped.append(Item(subject, f"cannot be read: {found}"))
                staged.update(dict.fromkeys(held))
                replaces += held
                continue
            if found == stock.content[level]:
                if held:
                    staged.update(dict.fromkeys(held))
                    replaces += held
                    lands.append(Item(subject, PUT_BACK))
                continue
            now = Level(read_objects(read, level), read_sprites(read, level))
            if now == found:
                continue
            files = (b"", b"") if found.blank else (found.objects, found.sprites)
            changed = []
            for path, data, kind, before, after in zip(
                _files(level),
                files,
                ("obj", "spr"),
                (now.objects, now.sprites),
                (found.objects, found.sprites),
                strict=True,
            ):
                if before == after:
                    continue
                staged[path] = data
                changed.append("objects" if kind == "obj" else "sprites")
                expands |= (level, kind) in _DERIVED_FILES or not data
                if path in held:
                    replaces.append(path)
            words |= found.places_words
            adds |= level in ADDED_LEVELS or bool(found.leads)
            detail = "deleted" if found.blank else " and ".join(changed) + " changed"
            if found.leads and found.rowless:
                ids = ", ".join(f"${one:02X}" for one in sorted(found.leads))
                detail += (
                    f"; its exits to {ids} lead to levels "
                    f"{ADDITIONAL_LEVEL_IDS.name} adds, "
                    f"which the image has none of"
                )
            if found.dropped:
                detail += (
                    f"; {found.dropped} screen {plural(found.dropped, 'exit')} on a "
                    f"screen listed again later left out, as the game never reads "
                    f"{'it' if found.dropped == 1 else 'them'}"
                )
            lands.append(Item(subject, detail))
        features, problems = self._room(view, staged, expands, adds)
        if words and CUSTOM_TILES.id not in view.project.feature_state:
            features += (CUSTOM_TILES.id,)
        return KindPlan(
            lands=tuple(lands),
            skipped=tuple(skipped),
            replaces=tuple(replaces),
            features=features,
            problems=problems,
            payload=staged,
        )

    @staticmethod
    def _room(
        view: WorkspaceView,
        staged: Mapping[Path, bytes | None],
        expands: bool,
        adds: bool,
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """The features the staged level data needs that the project has
        off, and why it would not build even with them: Expandable levels
        when it outgrows the cartridge's runs or ``expands``, holding what
        only that build reads; Additional level IDs with it when it ``adds``,
        writing or leading to an added level; and Expandable graphics too
        when it fits only with the room the compressed graphics leave
        (:func:`~shiny_egg.rom_import.graphics.after_graphics`, which the
        Graphics and Tilemaps kinds planned before this one shape)."""
        if not staged:
            return (), ()
        project = view.project
        data = read_level_data(project, fill_cold=True)
        pending = {**view.changes, **staged}
        need = expands or bool(
            totals(replace(data, expandable=False), pending).plan.over
        )
        features: tuple[str, ...] = ()
        if adds:
            features = added_features(project.feature_state)
        elif need and not expandable(project):
            features = (EXPANDABLE_LEVELS.id,)
        if not (need or adds or expandable(project)):
            return features, ()
        grown = replace(data, expandable=True, added=data.added or adds, after=None)
        found = totals(grown, pending)
        if not found.problem:
            return features, ()
        found = totals(replace(grown, after=after_graphics(view)), pending)
        if found.problem:
            return features, (
                f"{found.problem}. Shiny Egg has no more room for level data, "
                f"so the ROM's levels cannot be imported; the other kinds still "
                f"can be",
            )
        if EXPANDABLE_GRAPHICS.id not in project.feature_state:
            features += (EXPANDABLE_GRAPHICS.id,)
        return features, ()

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        for path, data in plan.payload.items():
            workspace.stage(path, data)

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        # A level the image's own streams do not parse is the cartridge's.
        wanted = {
            level: found if isinstance(found, Level) else stock[level]  # type: ignore[index]
            for level, found in theirs.items()  # type: ignore[attr-defined]
        }
        return tuple(
            f"Level {level_name(level)}: {self._differ(found, built.get(level))}"  # type: ignore[attr-defined]
            for level, found in sorted(wanted.items())
            if built.get(level) != found  # type: ignore[attr-defined]
        )

    @staticmethod
    def _differ(theirs: Level, built: Level | str | None) -> str:
        if not isinstance(built, Level):
            return f"the built cartridge's cannot be read: {built}"
        parts = [
            name
            for name, one, other in (
                ("objects", theirs.objects, built.objects),
                ("sprites", theirs.sprites, built.sprites),
            )
            if one != other
        ]
        return " and ".join(parts) + " differ"


LEVELS = Levels()
