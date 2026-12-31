"""A level as the document an edit is made on.

A :class:`Level` is immutable. Every operation returns the level it would
become, and **the level it was given when it has nothing to do**, which is how
a gesture that changed nothing stays out of the undo stack
(:mod:`shiny_egg.history`). A record is named by a ``uid`` it keeps across
every edit and every undo. ``docs/editor/editing.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass, replace

from shiny_egg import catalog, sprite_catalog
from shiny_egg.header import MUSIC, fields, packed, pictured, unsigned_widths
from shiny_egg.level_snapshot import CELLS_TALL, CELLS_WIDE, drawn_row
from shiny_egg.levels import label
from shiny_egg.marks import Box
from shiny_egg.objects import (
    EXTENDED,
    HEADER_LENGTH,
    SCREENS,
    TERMINATOR,
    ExitError,
    LevelObject,
    LevelStream,
    Pattern,
    ScreenExit,
    carries_pattern,
    carries_word,
    check_carried,
    fits_size,
    parse,
    serialize,
    size_range,
    sizes_carried,
)
from shiny_egg.ring_checkpoints import (
    MIDDLE_RING,
    Cell,
    Target,
    placed_checkpoints,
    targets,
)
from shiny_egg.sprites import LevelSprite, SpriteStream
from shiny_egg.sprites import parse as parse_sprites
from shiny_egg.sprites import serialize as serialize_sprites
from shiny_egg.stages import ROTATING_DOORS
from yi_tools.advanced_level_settings import Checkpoint, DoorWarp, LevelSettings
from yi_tools.custom_songs import ADDED_SETTINGS
from yi_tools.custom_tiles import DIRECT_TILE, TILE_PATTERN
from yi_tools.level_data import pattern_carried, word_carried

#: A record of either stream.
type Item = LevelObject | LevelSprite

#: Extended objects whose table slots are empty: most hang the loader
#: (``docs/yi/level-canvas.md`` "The stream as records").
UNSAFE_EXTENDED = range(0xE1, 0xFB)
#: The standard objects ``DATA_standard_object_init_ptrs`` has a routine for
#: in every build; Custom tiles adds the direct tile and the tile pattern
#: after them (:func:`offered`).
STANDARD = range(EXTENDED + 1, DIRECT_TILE)


@dataclass(frozen=True)
class Placed:
    """One record of the document and the name it keeps."""

    uid: int
    object: LevelObject


@dataclass(frozen=True)
class PlacedSprite:
    """One record of the sprite stream and the name it keeps, from the same
    count as the objects' uids."""

    uid: int
    sprite: LevelSprite


@dataclass(frozen=True)
class PlacedExit:
    """One screen exit of the document and the name it keeps, from the same
    count as the records' uids."""

    uid: int
    exit: ScreenExit


@dataclass(frozen=True)
class Level:
    #: The level-data ID.
    level: int
    header: bytes
    #: The records in stream order, which is the order they are stamped in:
    #: a later one is drawn over an earlier one.
    placed: tuple[Placed, ...]
    #: The screen exits in file order, at most one on a screen.
    exits: tuple[PlacedExit, ...]
    #: What follows the exits, from their terminator on, kept as bytes
    #: (:func:`shiny_egg.objects.exits_part`).
    rest: bytes
    unsigned_widths: bool
    #: ``DATA_object_property_table``, which says what sizes a record has.
    properties: bytes
    #: ``DATA_header_bit_length``, which says where each header field is.
    header_bits: bytes
    #: ``DATA_sprite_gfx_file_table`` and ``DATA_spriteset_files``, which say
    #: which sprites' graphics a spriteset loads (:mod:`shiny_egg.list_filters`).
    sprite_files: bytes
    spriteset_files: bytes
    #: The uid the next record added gets.
    next_uid: int
    #: The sprite records in stream order.
    sprites: tuple[PlacedSprite, ...]
    #: What follows the sprite records' terminator.
    sprite_tail: bytes
    #: With Advanced level settings on, each middle ring's stored checkpoint
    #: by its uid, a ring without one having the default
    #: (``docs/editor/world-map.md`` "Ring checkpoints"); ``None`` while the
    #: document carries none, the feature off. Not part of either file: its
    #: tab writes it to the level settings' records file.
    ring_targets: tuple[tuple[int, Target], ...] | None = None
    #: The added music ID the level's settings give it in place of its
    #: header's, ``None`` for none; carried and written as
    #: :attr:`ring_targets` are.
    added_music: int | None = None
    #: Whether the level's settings lock the pause menu's items in it, ``None``
    #: for a level that follows its music ID; carried and written as
    #: :attr:`ring_targets` are.
    pause_items_locked: bool | None = None
    #: Where the level's settings have each of its Rotating Doors lead,
    #: ``None`` for where the game's do; carried and written as
    #: :attr:`ring_targets` are, written only while the level places the
    #: doors.
    doors: tuple[DoorWarp, ...] | None = None

    @classmethod
    def read(
        cls,
        level: int,
        stream: bytes,
        properties: bytes,
        header_bits: bytes,
        sprites: bytes,
        *,
        sprite_files: bytes,
        spriteset_files: bytes,
        settings: LevelSettings | None = None,
    ) -> Level:
        """The document of ``stream``, a level's object file, and of
        ``sprites``, its sprite file, carrying ``settings``
        (:meth:`carrying`). The other bytes are the
        cartridge's tables, as
        :class:`~shiny_egg.level_snapshot.LevelSnapshot` holds them."""
        parsed = parse(
            stream, properties, unsigned_widths(stream[:HEADER_LENGTH], header_bits)
        )
        count = len(parsed.objects)
        listed = parse_sprites(sprites)
        sprite_count = count + len(listed.sprites)
        document = cls(
            level,
            parsed.header,
            tuple(Placed(uid, item) for uid, item in enumerate(parsed.objects)),
            tuple(
                PlacedExit(uid, item)
                for uid, item in enumerate(parsed.exits, sprite_count)
            ),
            parsed.rest,
            parsed.unsigned_widths,
            properties,
            header_bits,
            sprite_files,
            spriteset_files,
            sprite_count + len(parsed.exits),
            tuple(
                PlacedSprite(uid, sprite)
                for uid, sprite in enumerate(listed.sprites, count)
            ),
            listed.tail,
        )
        return document.carrying(settings)

    def stream(self) -> bytes:
        """The object file this document is."""
        return serialize(
            LevelStream(
                self.header,
                tuple(placed.object for placed in self.placed),
                tuple(placed.exit for placed in self.exits),
                self.rest,
                self.unsigned_widths,
            )
        )

    def draws_as(self, stream: bytes) -> bool:
        """Whether the loader draws ``stream``, an object file, as this
        document: the same records and a header alike in what a picture
        depends on (:func:`~shiny_egg.header.pictured`), whatever its exits.
        An edit of the exits or the music alone needs no picture."""
        bits = self.header_bits
        if pictured(stream[:HEADER_LENGTH], bits) != pictured(self.header, bits):
            return False
        # The records end themselves: a stream that starts with them, their
        # terminator included, has them and no others.
        records = [placed.object.record(self.unsigned_widths) for placed in self.placed]
        return stream.startswith(
            b"".join((*records, bytes((TERMINATOR,)))), HEADER_LENGTH
        )

    @property
    def sprite_stream(self) -> bytes:
        """The sprite file this document is."""
        return serialize_sprites(
            SpriteStream(
                tuple(placed.sprite for placed in self.sprites), self.sprite_tail
            )
        )

    @property
    def uids(self) -> tuple[int, ...]:
        """Every object record's uid, in stream order."""
        return tuple(placed.uid for placed in self.placed)

    @property
    def sprite_uids(self) -> tuple[int, ...]:
        """Every sprite record's uid, in stream order."""
        return tuple(placed.uid for placed in self.sprites)

    def object(self, uid: int) -> LevelObject:
        for placed in self.placed:
            if placed.uid == uid:
                return placed.object
        raise KeyError(f"level ${self.level:02X} has no record {uid}")

    def sprite(self, uid: int) -> LevelSprite:
        for placed in self.sprites:
            if placed.uid == uid:
                return placed.sprite
        raise KeyError(f"level ${self.level:02X} has no sprite record {uid}")

    def item(self, uid: int) -> Item:
        """Record ``uid``, an object or a sprite."""
        for placed in self.placed:
            if placed.uid == uid:
                return placed.object
        return self.sprite(uid)

    # -- the level's settings ---------------------------------------------------

    @property
    def carries_settings(self) -> bool:
        """Whether the document carries its tab's part of the level's
        settings (:data:`~shiny_egg.level_settings.TAB_FIELDS`), as it does
        while Advanced level settings is on."""
        return self.ring_targets is not None

    def carrying(self, settings: LevelSettings | None) -> Level:
        """The level carrying its tab's part of ``settings``, or none for
        ``None``."""
        if settings is None:
            return replace(
                self,
                ring_targets=None,
                added_music=None,
                pause_items_locked=None,
                doors=None,
            )
        return replace(
            self,
            ring_targets=targets(self.rings_placed(), settings.checkpoints or ()),
            added_music=settings.music,
            pause_items_locked=settings.pause_items_locked,
            doors=settings.doors,
        )

    def stored_settings(self) -> LevelSettings:
        """The level's :func:`~shiny_egg.level_settings.tab_part` the records
        file is to hold."""
        return LevelSettings(
            self.level,
            checkpoints=self.stored_checkpoints() or None,
            music=self.added_music,
            pause_items_locked=self.pause_items_locked,
            doors=self.doors if self.places_doors else None,
        )

    def with_music(self, music: int) -> Level:
        """The level playing music ID ``music``: an added one in its settings,
        its header as it is; one of the header's in the header, with none in
        the settings."""
        if music in ADDED_SETTINGS:
            if not self.carries_settings:
                raise ValueError(
                    f"level ${self.level:02X} carries no settings to hold music "
                    f"ID ${music:02X}"
                )
            if music == self.added_music:
                return self
            return replace(self, added_music=music)
        changed = self.with_field(MUSIC, music)
        if changed.added_music is None:
            return changed
        return replace(changed, added_music=None)

    def with_pause_items(self, locked: bool | None) -> Level:
        """The level with the pause menu's items ``locked`` or unlocked by its
        own settings, whatever its music ID says; ``None`` to follow its music
        ID."""
        if not self.carries_settings:
            raise ValueError(
                f"level ${self.level:02X} carries no settings to hold its pause "
                "menu items"
            )
        if locked is self.pause_items_locked:
            return self
        return replace(self, pause_items_locked=locked)

    @property
    def places_doors(self) -> bool:
        """Whether the level places the Rotating Doors."""
        return any(placed.sprite.id == ROTATING_DOORS for placed in self.sprites)

    def with_doors(self, doors: tuple[DoorWarp, ...] | None) -> Level:
        """The level with its Rotating Doors leading to ``doors``, or for
        ``None`` where the game's do."""
        if not self.carries_settings:
            raise ValueError(
                f"level ${self.level:02X} carries no settings to hold its "
                "Rotating Doors' exits"
            )
        if doors == self.doors:
            return self
        return replace(self, doors=doors)

    # -- the middle rings' checkpoints ------------------------------------------

    def rings_placed(self) -> tuple[tuple[int, Cell], ...]:
        """Each middle ring: its uid and its cell, in stream order."""
        return tuple(
            (placed.uid, (placed.sprite.x, placed.sprite.y))
            for placed in self.sprites
            if placed.sprite.id == MIDDLE_RING
        )

    def ring_checkpoints(self) -> tuple[tuple[int, Checkpoint], ...]:
        """Each middle ring's checkpoint with its uid, its stored one or the
        default (:func:`~shiny_egg.ring_checkpoints.placed_checkpoints`);
        none while the document carries none."""
        if self.ring_targets is None:
            return ()
        return placed_checkpoints(
            self.level, self.rings_placed(), dict(self.ring_targets)
        )

    def stored_checkpoints(self) -> tuple[Checkpoint, ...]:
        """The checkpoints of :meth:`ring_checkpoints` the records file is
        to hold: each ring's that is not the default by its absence, in
        stream order. A ring without one is built with the default."""
        held = dict(self.ring_targets or ())
        return tuple(one for uid, one in self.ring_checkpoints() if uid in held)

    def with_ring_target(self, uid: int, target: Target) -> Level:
        """The middle ring ``uid``'s checkpoint made ``target``."""
        held = dict(self.ring_targets or ())
        if held.get(uid) == target:
            return self
        held[uid] = target
        return replace(self, ring_targets=tuple(sorted(held.items())))

    # -- moving ----------------------------------------------------------------

    def step(self, uids: Collection[int], dx: int, dy: int) -> tuple[int, int]:
        """How far a move of ``uids`` by ``dx``, ``dy`` cells goes, so a
        group keeps its shape against an edge: trimmed until every one of
        them names a cell of the level, and stopped where what their sizes
        span would pass the level's edge. A span already past an edge stops
        a move further that way and no other."""
        held = [placed.object for placed in self.placed if placed.uid in uids]
        spots = [placed.sprite for placed in self.sprites if placed.uid in uids]
        if not held and not spots:
            return 0, 0
        steps = []
        for wanted, cells, ends in (
            (
                dx,
                CELLS_WIDE,
                [(item.x, _far(item.x, item.width)) for item in held]
                + [(sprite.x, sprite.x) for sprite in spots],
            ),
            (
                dy,
                CELLS_TALL,
                [(item.y, _far(item.y, item.height)) for item in held]
                + [(sprite.y, sprite.y) for sprite in spots],
            ),
        ):
            own = [cell for cell, _ in ends]
            step = min(cells - 1 - max(own), max(-min(own), wanted))
            if step < 0:
                step = max(step, min(0, -min(min(pair) for pair in ends)))
            elif step > 0:
                step = min(step, max(0, cells - 1 - max(max(pair) for pair in ends)))
            steps.append(step)
        return steps[0], steps[1]

    def moved(self, uids: Collection[int], dx: int, dy: int) -> Level:
        """``uids`` moved as one group, as far as :meth:`step` says."""
        dx, dy = self.step(uids, dx, dy)
        if not dx and not dy:
            return self
        return replace(
            self,
            placed=tuple(
                Placed(
                    placed.uid,
                    placed.object.moved(placed.object.x + dx, placed.object.y + dy),
                )
                if placed.uid in uids
                else placed
                for placed in self.placed
            ),
            sprites=tuple(
                PlacedSprite(
                    placed.uid,
                    placed.sprite.moved(placed.sprite.x + dx, placed.sprite.y + dy),
                )
                if placed.uid in uids
                else placed
                for placed in self.sprites
            ),
        )

    def pulled_in(self, uids: Collection[int]) -> Level:
        """``uids`` moved as one group towards the level's middle rows, for
        records the loader left the grid at: by the rows that bring what
        their sizes span inside the level, else by one row away from the
        nearer of its top and its bottom."""
        tops, bottoms = [], []
        for placed in self.placed:
            if placed.uid in uids:
                item = placed.object
                far = _far(item.y, item.height)
                tops.append(min(item.y, far))
                bottoms.append(max(item.y, far))
        if not tops:
            return self
        top, bottom = min(tops), max(bottoms)
        if bottom > CELLS_TALL - 1:
            rows = CELLS_TALL - 1 - bottom
        elif top < 0:
            rows = -top
        else:
            rows = 1 if top + bottom < CELLS_TALL - 1 else -1
        return self.moved(uids, 0, rows)

    # -- resizing --------------------------------------------------------------

    def pulled(self, uid: int, dx: int, dy: int) -> LevelObject:
        """Record ``uid`` with the far end of its width moved ``dx`` cells and
        that of its height ``dy``.

        The far end is the last cell a size reaches from the record's own:
        pulled back through that cell, the size turns leftward or upward. It
        stops where the record's byte, the level's edge, and under BG1
        tileset 2 the record's own cell stop it; a size the record does not
        carry does not move."""
        item = self.object(uid)
        return self._pulled(item, dx, dy, (item.x, item.y))[0]

    def pulled_in_hand(
        self, item: LevelObject, dx: int, dy: int
    ) -> tuple[LevelObject, tuple[int, int]]:
        """:meth:`pulled` for an object not in the level yet: it has no cell,
        so only its record's bytes stop it. Answers with how far each far end
        went, too."""
        return self._pulled(item, dx, dy, (None, None))

    def stretched(self, item: LevelObject, x: int, y: int) -> LevelObject:
        """``item``, landed on a cell of the level but not in it yet, with
        the far end of each size it carries at cell ``x``, ``y``: stopped
        where :meth:`pulled` stops a record in the level."""
        dx, dy = x - _far(item.x, item.width), y - _far(item.y, item.height)
        return self._pulled(item, dx, dy, (item.x, item.y))[0]

    def _pulled(
        self, item: LevelObject, dx: int, dy: int, origin: tuple[int | None, int | None]
    ) -> tuple[LevelObject, tuple[int, int]]:
        width, across = _pulled(
            item.width, dx, origin[0], CELLS_WIDE, size_range(self.unsigned_widths)
        )
        height, down = _pulled(item.height, dy, origin[1], CELLS_TALL, size_range())
        if not across and not down:
            return item, (0, 0)
        return replace(item, width=width, height=height), (across, down)

    def replaced(self, uid: int, item: Item) -> Level:
        """Record ``uid`` as ``item``, of the same stream. An object holding
        a cell word or a pattern its record does not carry, or none where it
        carries one, is refused (:func:`~shiny_egg.objects.check_carried`)."""
        if self.item(uid) == item:
            return self
        if isinstance(item, LevelSprite):
            return replace(
                self,
                sprites=tuple(
                    PlacedSprite(uid, item) if placed.uid == uid else placed
                    for placed in self.sprites
                ),
            )
        check_carried(self.properties, item)
        return replace(
            self,
            placed=tuple(
                Placed(uid, item) if placed.uid == uid else placed
                for placed in self.placed
            ),
        )

    # -- the list --------------------------------------------------------------

    def without(self, uids: Collection[int]) -> Level:
        """The level with ``uids`` taken out, records or exits."""
        kept = tuple(placed for placed in self.placed if placed.uid not in uids)
        spared = tuple(placed for placed in self.sprites if placed.uid not in uids)
        left = tuple(placed for placed in self.exits if placed.uid not in uids)
        if (len(kept), len(spared), len(left)) == (
            len(self.placed),
            len(self.sprites),
            len(self.exits),
        ):
            return self
        held = self.ring_targets
        if held is not None:
            # A ring's checkpoint goes with it, and an undo brings it back.
            held = tuple((uid, one) for uid, one in held if uid not in uids)
        return replace(self, placed=kept, sprites=spared, exits=left, ring_targets=held)

    def added(self, items: Iterable[Item]) -> Level:
        """The level with ``items`` at the end of their streams, so on top of
        everything, under uids counted up from :attr:`next_uid` in the order
        given. An object holding a cell word or a pattern its record does not
        carry, or none where it carries one, is refused
        (:func:`~shiny_egg.objects.check_carried`)."""
        objects, sprites = [], []
        for uid, item in enumerate(items, self.next_uid):
            if isinstance(item, LevelSprite):
                sprites.append(PlacedSprite(uid, item))
            else:
                check_carried(self.properties, item)
                objects.append(Placed(uid, item))
        if not objects and not sprites:
            return self
        return replace(
            self,
            placed=self.placed + tuple(objects),
            sprites=self.sprites + tuple(sprites),
            next_uid=uid + 1,
        )

    def reordered(self, uids: Collection[int], forward: bool) -> Level:
        """``uids`` one place later in the stream (``forward``, drawn over
        one thing more) or one earlier. Each steps past the record beside it
        that is not one of them, so a group keeps its own order."""
        order = list(self.placed)
        indexes = range(len(order) - 2, -1, -1) if forward else range(1, len(order))
        beside = 1 if forward else -1
        for index in indexes:
            if order[index].uid in uids and order[index + beside].uid not in uids:
                order[index], order[index + beside] = (
                    order[index + beside],
                    order[index],
                )
        placed = tuple(order)
        return self if placed == self.placed else replace(self, placed=placed)

    def index(self, uid: int) -> int:
        """Record ``uid``'s place in its stream."""
        if uid in self.uids:
            return self.uids.index(uid)
        return self.sprite_uids.index(uid)

    def reindexed(self, uid: int, index: int) -> Level:
        """Record ``uid`` taken out of the stream and put back at place
        ``index``, the others keeping their order."""
        if not 0 <= index < len(self.placed):
            raise IndexError(f"level ${self.level:02X} has no place {index}")
        was = self.index(uid)
        if was == index:
            return self
        order = list(self.placed)
        order.insert(index, order.pop(was))
        return replace(self, placed=tuple(order))

    # -- the screen exits ------------------------------------------------------

    @property
    def exit_uids(self) -> tuple[int, ...]:
        """Every screen exit's uid, in file order."""
        return tuple(placed.uid for placed in self.exits)

    def exit(self, uid: int) -> ScreenExit:
        for placed in self.exits:
            if placed.uid == uid:
                return placed.exit
        raise KeyError(f"level ${self.level:02X} has no screen exit {uid}")

    def exit_on(self, screen: int) -> int | None:
        """The uid of the exit on ``screen``; ``None`` for a screen with none."""
        for placed in self.exits:
            if placed.exit.screen == screen:
                return placed.uid
        return None

    def warps(self) -> tuple[PlacedExit, ...]:
        """The exits that lead to a level, in file order."""
        return tuple(placed for placed in self.exits if not placed.exit.is_battle)

    def exit_added(self, item: ScreenExit) -> Level:
        """The level with ``item`` after its exits, under :attr:`next_uid`."""
        self._free(item.screen)
        return replace(
            self,
            exits=(*self.exits, PlacedExit(self.next_uid, item)),
            next_uid=self.next_uid + 1,
        )

    def exit_replaced(self, uid: int, item: ScreenExit) -> Level:
        """Exit ``uid`` as ``item``, on its own screen or on a free one."""
        before = self.exit(uid)
        if item == before:
            return self
        if item.screen != before.screen:
            self._free(item.screen)
        return replace(
            self,
            exits=tuple(
                PlacedExit(uid, item) if placed.uid == uid else placed
                for placed in self.exits
            ),
        )

    def exit_moved(self, uid: int, screen: int) -> Level:
        """Exit ``uid`` on ``screen``, which has no exit of its own."""
        return self.exit_replaced(uid, self.exit(uid).on(screen))

    def exit_duplicated(self, uid: int) -> Level:
        """The level with a copy of exit ``uid`` added on the first free
        screen after its own, else the first free one from screen 0."""
        item = self.exit(uid)
        taken = {placed.exit.screen for placed in self.exits}
        order = (*range(item.screen + 1, SCREENS), *range(item.screen))
        free = next((screen for screen in order if screen not in taken), None)
        if free is None:
            raise ExitError(f"level ${self.level:02X} has an exit on every screen")
        return self.exit_added(item.on(free))

    def _free(self, screen: int) -> None:
        if self.exit_on(screen) is not None:
            raise ExitError(
                f"level ${self.level:02X} already has an exit on screen ${screen:02X}"
            )

    # -- the header ------------------------------------------------------------

    def field(self, index: int) -> int:
        """The header's field ``index``."""
        return fields(self.header, self.header_bits)[index]

    def with_field(self, index: int, value: int) -> Level:
        """The level with header field ``index`` holding ``value``. The
        records' bytes do not change: across BG1 tileset 2 they are read
        again under the other rule for widths, each keeping its uid."""
        values = list(fields(self.header, self.header_bits))
        if values[index] == value:
            return self
        values[index] = value
        header = packed(values, self.header_bits, self.header)
        unsigned = unsigned_widths(header, self.header_bits)
        if unsigned == self.unsigned_widths:
            return replace(self, header=header)
        parsed = parse(
            header + self.stream()[HEADER_LENGTH:], self.properties, unsigned
        )
        return replace(
            self,
            header=header,
            placed=tuple(
                Placed(placed.uid, item)
                for placed, item in zip(self.placed, parsed.objects, strict=True)
            ),
            unsigned_widths=unsigned,
        )

    # -- telling ---------------------------------------------------------------

    def described(self, uids: Collection[int]) -> str:
        """``uids`` as text to find them by outside the editor, a line per
        record in stream order: the level, the record's index in the stream,
        the object and the sizes its record holds."""
        lines = []
        for index, placed in enumerate(self.placed):
            if placed.uid not in uids:
                continue
            item = placed.object
            kind = "extended" if item.extended else "standard"
            name = catalog.info(item.extended, item.id).name
            sizes = "".join(
                f" {size}={value}"
                for size, value in (("width", item.width), ("height", item.height))
                if value is not None
            )
            if item.word is not None:
                sizes += f" word=${item.word:04X}"
            if item.pattern is not None:
                words = " ".join(f"${word:04X}" for word in item.pattern.words)
                sizes += f" pattern={item.pattern} {words}"
            lines.append(
                f"level {label(self.level)} record {index}: {kind} object"
                f" ${item.id:02X} ({name}) x={item.x} y={item.y}{sizes}"
            )
        for index, placed in enumerate(self.sprites):
            if placed.uid not in uids:
                continue
            sprite = placed.sprite
            name = sprite_catalog.info(sprite.id).name
            lines.append(
                f"level {label(self.level)} sprite record {index}: sprite"
                f" ${sprite.id:03X} ({name}) x={sprite.x} y={sprite.y}"
            )
        return "\n".join(lines)

    # -- making ----------------------------------------------------------------

    def new(
        self,
        extended: bool,
        id: int,
        word: int | None = None,
        pattern: Pattern | None = None,
    ) -> LevelObject:
        """An object of this level's cartridge as it is first placed, at the
        level's first cell until :meth:`at` puts it somewhere: a standard one
        with the catalog's sizes (:class:`shiny_egg.catalog.ObjectInfo`) where
        its record has them, a leftward width rightward under BG1 tileset 2,
        whose width bytes hold no leftward one; cell word ``word``, ``$0000``
        when not given, where its record carries one; and ``pattern``, its
        size, where its record carries a pattern, one cell of ``$0000`` when
        not given. A word or a pattern for a record that carries none is
        refused."""
        if extended:
            made = LevelObject(True, id, 0, 0, word=word)
        else:
            has_width, has_height = sizes_carried(self.properties, id)
            sizes = catalog.info(False, id)
            width = abs(sizes.width) if self.unsigned_widths else sizes.width
            made = LevelObject(
                False,
                id,
                0,
                0,
                width if has_width else None,
                sizes.height if has_height else None,
                word,
            )
        if word is None and carries_word(self.properties, made):
            made = replace(made, word=0)
        if carries_pattern(self.properties, made):
            if pattern is None:
                pattern = Pattern(1, 1, (0,))
            made = made.resized(width=pattern.width, height=pattern.height)
        if pattern is not None:
            made = replace(made, pattern=pattern)
        check_carried(self.properties, made)
        return made

    def landing(self, group: Collection[Item], x: int, y: int) -> tuple[Item, ...]:
        """``group``, as :func:`grouped` leaves it, with its first cell at
        ``x``, ``y``: trimmed as :meth:`step` trims a move, so it lands whole
        against an edge, what its sizes span inside the level where that
        fits."""
        objects = [item for item in group if isinstance(item, LevelObject)]
        x = _landed(
            x,
            CELLS_WIDE,
            [item.x for item in group],
            [_far(item.x, item.width) for item in objects],
        )
        y = _landed(
            y,
            CELLS_TALL,
            [item.y for item in group],
            [_far(item.y, item.height) for item in objects],
        )
        return tuple(item.moved(item.x + x, item.y + y) for item in group)

    def fitting(self, items: Iterable[Item]) -> tuple[Item, ...]:
        """The ones of ``items`` this level's records can hold: a width is
        read one way under BG1 tileset 2 and another outside it."""
        return tuple(
            item
            for item in items
            if isinstance(item, LevelSprite)
            or item.width is None
            or fits_size(item.width, self.unsigned_widths)
        )


def reinterpreted(
    before: Level, after: Level
) -> tuple[tuple[int, LevelObject, LevelObject], ...]:
    """The records whose width ``after`` reads differently from ``before``,
    as their index in the stream and the record before and after: across
    BG1 tileset 2, each whose width byte is ``$80`` or more."""
    return tuple(
        (index, was.object, now.object)
        for index, (was, now) in enumerate(
            zip(before.placed, after.placed, strict=True)
        )
        if was.object.width != now.object.width
    )


def origin(items: Collection[Item]) -> tuple[int, int]:
    """The first cell of the box round the cells ``items`` name, a row off
    the grid counted as the last one."""
    return (
        min(item.x for item in items),
        min(drawn_row(item.y) for item in items),
    )


def grouped(items: Collection[Item]) -> tuple[Item, ...]:
    """``items`` as a group with no place of its own, for
    :meth:`Level.landing` to put somewhere: each as far from the level's
    first cell as it was from their :func:`origin`."""
    left, top = origin(items)
    return tuple(item.moved(item.x - left, drawn_row(item.y) - top) for item in items)


def reach(size: int | None) -> int:
    """How many cells past a record's own a size's far end is, leftward or
    upward below zero: none for a size of one or none."""
    if size is None:
        return 0
    return size - 1 if size > 0 else size + 1


def _far(cell: int, size: int | None) -> int:
    """The last cell a size reaches from a record's own ``cell``, off the
    level where the size runs past it."""
    return cell + reach(size)


def nominal(item: LevelObject) -> Box:
    """The cells an object's record says it spans: from its own cell as far
    as its sizes reach, held inside the level. What it stamps is the
    loader's to say."""
    x, width = _span(item.x, item.width, CELLS_WIDE)
    y, height = _span(drawn_row(item.y), item.height, CELLS_TALL)
    return x, y, width, height


def _landed(wanted: int, cells: int, own: list[int], far: list[int]) -> int:
    """Where a group's first cell lands on an axis of ``cells``: ``wanted``,
    trimmed so each record's ``own`` cell is in the level, then so each far
    end its size reaches (``far``) is too, where both fit."""
    ends = own + far
    lowest, highest = 0, cells - 1 - max(own)
    spanned = max(lowest, -min(ends)), min(highest, cells - 1 - max(ends))
    if spanned[0] <= spanned[1]:
        lowest, highest = spanned
    return max(lowest, min(highest, wanted))


def _span(cell: int, size: int | None, cells: int) -> tuple[int, int]:
    """The first cell and the count of the cells from ``cell`` to where
    ``size`` reaches, of the ``cells`` on this axis."""
    far = _far(cell, size)
    first, last = max(0, min(cell, far)), min(cells - 1, max(cell, far))
    return first, last - first + 1


def offered(properties: bytes | None = None) -> tuple[tuple[bool, int], ...]:
    """Every object that may be added, as extended-or-not and ID: the
    standard ones with a routine; the direct tile and the tile pattern where
    ``properties``, the cartridge's ``DATA_object_property_table``, says
    their records carry a cell word and a pattern (a build with Custom
    tiles); then the extended ones that have one."""
    custom = (
        ()
        if properties is None
        else (
            *(((False, DIRECT_TILE),) if word_carried(properties, DIRECT_TILE) else ()),
            *(
                ((False, TILE_PATTERN),)
                if pattern_carried(properties, TILE_PATTERN)
                else ()
            ),
        )
    )
    return (
        *((False, id) for id in STANDARD),
        *custom,
        *((True, id) for id in range(TERMINATOR + 1) if id not in UNSAFE_EXTENDED),
    )


def _pulled(
    size: int | None,
    delta: int,
    origin: int | None,
    cells: int,
    sizes: tuple[int, int],
) -> tuple[int | None, int]:
    """A size with its far end moved ``delta`` cells, and how far it went.
    ``origin`` is the record's cell on this axis of ``cells``, or ``None``
    for an object with no cell yet; ``sizes`` the smallest and largest size
    the byte holds (:func:`~shiny_egg.objects.size_range`)."""
    if size is None:
        return None, 0
    far = reach(size)
    lowest, highest = map(reach, sizes)
    if origin is not None:
        lowest, highest = max(lowest, -origin), min(highest, cells - 1 - origin)
    wanted = max(lowest, min(highest, far + delta))
    return (wanted + 1 if wanted >= 0 else wanted - 1), wanted - far
