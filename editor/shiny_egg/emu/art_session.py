"""Sprite art: records of a sprite stream, each spawned alone in a level as
:class:`~shiny_egg.emu.session.Session` stamps it, captured and kept.

Runs in the child only: it drives the session's core. The level comes from
the session's load, through the two calls it hands in; the ready machines
and their playing states are this module's, dropped when the session says
the patch set or a level's warm state changed.
``docs/editor/emulator-worker.md`` (sprite art) is the design and
``docs/yi/sprite-capture.md`` the capture.
"""

from __future__ import annotations

import json
import sys
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path

from shiny_egg.emu import changed_files, warm_cache
from shiny_egg.emu.art_cache import ArtCache, art_key
from shiny_egg.emu.warm_cache import Warm
from shiny_egg.header import SCROLL_RATE, fields
from shiny_egg.level import CELL_SIDE, page_offset
from shiny_egg.level_snapshot import CELLS_TALL, CELLS_WIDE
from shiny_egg.project import BUILD_STATE
from shiny_egg.run_layout import (
    DEFAULT_ENTRY,
    PAD,
    Refused,
    sprite_records,
    stock_sprites,
)
from shiny_egg.sprite_art import (
    BUILT_RATES,
    NO_CHANGES,
    SCROLLED_BY_BG2,
    InEffect,
    SpriteArt,
)
from shiny_egg.sprite_compose import OamPiece, compose, layer_raster
from yi_tools import rom_map
from yi_tools.emu import coverage, game, objects, ram, sprite_capture
from yi_tools.emu.core import MesenCore
from yi_tools.level_data import (
    FIRST_SPECIAL_SPRITE,
    HEADER_LENGTH,
    MAX_SPRITE_RECORDS,
    SPRITE_RECORD_LENGTH,
    SPRITE_TERMINATOR,
    encode_sprite_record,
)
from yi_tools.scroll_settings import BG2_X, BG2_Y, STILL, TABLES, WORD
from yi_tools.symbols import SymbolTable

#: Frames the game may take from a warm state to its first frame of play.
PLAY_FRAMES = 300
#: The version of what a sprite capture answers and of the art cache file's
#: layout (:mod:`shiny_egg.emu.art_cache`). Raise it with any change to either,
#: here or in ``yi_tools.emu.sprite_capture``: an art cache made by another
#: version is then not used.
ART_VERSION = 9
#: Seconds a part of a sprite request may run before it stops taking
#: uncached records: a load waits behind at most about this and one record.
PART_BOUND = 1.0
#: A second capture for a record still changing when its frames ran out:
#: time to come on screen whole, as a sprite flying in does.
LONG_RUN = {"max_frames": sprite_capture.LONG_FRAMES, "whole": True}
#: Second captures for a record that showed nothing, in order: how each is
#: run (``yi_tools.emu.sprite_capture.draw``), and whether what it shows is hidden
#: in play. The player in play far away, with a spear dance started as the
#: level's own trigger starts it, is what the game shows by itself; the
#: player beside it, and Baby Mario off Yoshi's back, Super Baby Mario or a
#: transformation, are what wake it. Each capture of a record that stays
#: still costs ``STILL_FRAMES`` frames, so what does not conflict shares one.
SECOND_CAPTURES = (
    ({"free": True, "dance": True}, False),
    ({"free": True, "player": (-0x20, 0)}, True),
    ({"free": True, "player": (0x20, 0)}, True),
    (
        {
            "baby_off": True,
            "form": sprite_capture.SUPER_BABY_MARIO,
            "transformed": True,
        },
        True,
    ),
)
#: Where a record that left immediately on screen is spawned again, in order: its
#: cell's top-left pixel off the screen's left edge, then off its right, where
#: ``CODE_check_newspr_xoffset``'s columns spawn a record the camera scrolls
#: to. A Gusty facing right (``YI_NorSpr0E6_Gusty_Init``) lives only off the
#: left edge.
EDGE_CELLS = (
    (-0x30, sprite_capture.SCREEN_CELL_Y),
    (0x120, sprite_capture.SCREEN_CELL_Y),
)
#: The last capture for a record that showed nothing otherwise: with the
#: terrain around it open air (``yi_tools.emu.sprite_capture.stream_terrain``).
#: What it shows is the sprite its terrain holds back, buried in the ground or
#: frozen in ice, and is hidden.
OPEN_AIR = {"open_air": True}
#: The Hidden Winged Clouds, by ID: the table, between two labels, of the
#: clouds each becomes once revealed (by the Magnifying Glass or a sprite
#: thrown into it for ``$0B5``, a Chomp Rock or a Snowball for ``$067``),
#: chosen by the parity of its cell.
HIDDEN_CLOUDS = {
    0x0B5: ("DATA_03C084", "YI_NorSpr0B5_HiddenWingedCloud_Main"),
    0x067: ("DATA_0F8EA6", "YI_NorSpr067_RockRevealedHiddenWingedCloud_Init"),
}
#: The cells on each side of a record whose Map16 words its art is taken to
#: depend on (``docs/editor/emulator-worker.md``).
ART_WINDOW = 8
#: The ready machines kept (:class:`_Ready`), the latest used last: a
#: level's own object stream, and the streams its catalog asks are captured
#: over between that stream's parts (the header alone, and the header with
#: a sprite's companions).
READY_KEPT = 3
#: The tables of BG2's rates, in the order a request's ``bg2_rates`` has their
#: words, and where the game keeps the position each makes: the SuperFX's
#: result, and the copy of it in work RAM.
BG2_RATES = (
    (
        TABLES[BG2_X].label,
        ram.gsuram("EXRAM_YI_Global_Layer2XPosLo"),
        ram.wram("RAM_YI_Global_Layer2XPosLo"),
    ),
    (
        TABLES[BG2_Y].label,
        ram.gsuram("EXRAM_YI_Global_Layer2YPosLo"),
        ram.wram("RAM_YI_Global_Layer2YPosLo"),
    ),
)


@dataclass(frozen=True)
class _Ready:
    """A level playing with an object stream stamped, ready to spawn from a
    sprite stream at ``at`` in the ROM: what was asked (level, world, object
    stream, seed), the level, world, entrance and header, the stamped buffer
    and screen table, and the machine. The machine does not hold the ROM:
    the object stream and the sprite stream are placed again before a
    capture from it."""

    asked: tuple
    level: bytes
    tilemap: bytes
    screens: bytes
    at: int
    state: bytes
    #: The patch set shown, as :func:`~shiny_egg.emu.session.patch_digest`:
    #: empty for none.
    patches: bytes
    #: Each record's key, made once, by the record, what a changer put in
    #: effect at it and BG2's rates.
    keys: dict[tuple[sprite_capture.Record, InEffect | None, bytes], bytes] = field(
        default_factory=dict, compare=False, repr=False
    )
    #: The machine with other files in its sprite slots or another sprite
    #: palette, by the two, and the files the ROM was built without.
    changed: dict[InEffect, tuple[bytes, frozenset[int]]] = field(
        default_factory=dict, compare=False, repr=False
    )

    @property
    def stream(self) -> bytes:
        """The object stream stamped."""
        return self.asked[2]

    def key(
        self,
        record: sprite_capture.Record,
        changed: InEffect | None = None,
        bg2_rates: bytes = BUILT_RATES,
    ) -> bytes:
        """A record's art key: the level, world, entrance (where, and the
        ROM's records it spawned) and header, the record, the Map16 words
        around its cell, and the patch set shown when there is one, so an
        art of a patched ROM is never one of the built ROM's; and ``changed``,
        the files and the palette a changer put in effect where they are not
        the level's own, whose palette is in its header; and ``bg2_rates``, BG2's
        rates where they are not the ROM's. Not the seed: the
        decorations it draws are cells, and the capture's own numbers
        are the record's. Not the level's exits: nothing in a capture leaves
        by one."""
        key = self.keys.get((record, changed, bg2_rates))
        if key is None:
            key = self.keys[record, changed, bg2_rates] = art_key(
                self.level,
                record.sprite.to_bytes(2, "little") + bytes((record.x, record.y)),
                _window(self.tilemap, self.screens, record.x, record.y),
                *((self.patches,) if self.patches else ()),
                *((changed.files, bytes((changed.palette,))) if changed else ()),
                *((bg2_rates,) if bg2_rates else ()),
            )
        return key


class ArtCapture:
    """The sprite art of an open session: over its core, its symbols, the
    ROM image read at open, the free room and the level entrances, with
    ``arts`` the cache. ``prepare`` and ``stamp`` are the session's load:
    a level's warm state with a stream's records, and the stream stamped by
    the loader alone over the machine as it stands; ``play_file`` names the
    file of the playing machine made from a level's warm state in memory,
    its key and whether one made is written, or ``None`` for a warm state
    kept in no file."""

    def __init__(
        self,
        core: MesenCore,
        symbols: SymbolTable,
        image: bytes,
        arts: ArtCache,
        *,
        free: int,
        room: int,
        entries: dict[int, tuple[int, int, int]],
        prepare: Callable[[int, int, bytes, int], tuple[Warm, list[int], int]],
        stamp: Callable[[int, bytes, list[int], int, int], object],
        play_file: Callable[[int], tuple[Path, bytes, bool] | None],
        bases: Mapping[int, int | None],
        rom: Path,
    ) -> None:
        self._core = core
        #: The custom sprites of the ROM, each ID's base or ``None``
        #: (:func:`built_bases`): a record of one is captured as its base's.
        self._bases = bases
        #: The ROM the core loaded, whose MSU-1 data file is beside it.
        self._rom = rom
        self._symbols = symbols
        self._image = image
        self._arts = arts
        self._free = free
        self._room = room
        self._entries = entries
        self._prepare = prepare
        self._stamp = stamp
        self._play_file = play_file
        #: The patch set shown, as a key part.
        self._patches = b""
        #: Each level's playing machine, with the warm state it ran from.
        self._play: dict[int, tuple[Warm, bytes]] = {}
        #: The ready machines, by what was asked, the latest used last.
        self._ready: OrderedDict[tuple, _Ready] = OrderedDict()

    def _stock(self, id: int) -> int | None:
        """The stock sprite whose tables sprite ``id`` is captured under: a
        custom sprite's base, ``None`` for one with none, else itself."""
        return self._bases.get(id, id)

    def close(self) -> None:
        """Write the arts not yet written."""
        if self._arts.unsaved:
            say(self._arts.save())

    def show(self, patches: bytes) -> None:
        """Another patch set is shown, as its digest: drop every machine
        made under the set before."""
        self._patches = patches
        self._play.clear()
        self._ready.clear()

    def forget(self, level: int) -> None:
        """``level``'s warm state was replaced: drop the ready machines made
        from it."""
        for asked in [asked for asked in self._ready if asked[0] == level]:
            del self._ready[asked]

    def sprite_art(
        self,
        level: int,
        world: int,
        stream: bytes,
        seed: int,
        sprites: bytes,
        wanted: Sequence[int],
        changed: Mapping[int, InEffect] = NO_CHANGES,
        bg2_rates: bytes = BUILT_RATES,
    ) -> tuple[SpriteArt | None, ...]:
        """What the game draws for records of the sprite stream ``sprites``
        that ``wanted`` names, in its order, each spawned alone in the level
        as ``stream`` stamps it; ``None`` for a record that draws nothing and
        for a special sprite. ``changed`` has what is in effect at each
        record of the stream, by index, where a Sprite Graphics Changer makes
        it other than the level's own: the record is captured with that. One
        whose own file the ROM was built without draws nothing. ``bg2_rates`` has
        BG2's X and Y rates of the level's scroll setting where they are not
        the ROM's: a record of :data:`SCROLLED_BY_BG2` is captured under them.

        Answers the first of ``wanted`` at least, and stops before an
        uncached record once the request has run :data:`PART_BOUND`: the
        caller asks again for the rest."""
        started = time.perf_counter()
        try:
            records = sprite_records(sprites, "a sprite stream of {} records")
        except ValueError as error:
            raise Refused(str(error)) from None
        for index in wanted:
            if not 0 <= index < len(records):
                raise Refused(
                    f"there is no record {index} in a sprite stream of {len(records)}"
                )
        ready = self._prepare_sprites(level, world, stream, seed)
        if ready.at + len(sprites) > self._free + self._room:
            raise Refused(
                f"the object stream and a sprite stream of {len(sprites)} bytes do "
                f"not fit the {self._room} bytes of free ROM"
            )
        core = self._core
        placed = False
        arts = []

        def key_of(index: int) -> bytes:
            record = records[index]
            return ready.key(
                record, changed.get(index), self._rates_of(record.sprite, bg2_rates)
            )

        for index in wanted:
            record = records[index]
            if record.sprite >= FIRST_SPECIAL_SPRITE:
                arts.append(None)
                continue
            held = changed.get(index)
            key = key_of(index)
            if key not in self._arts:
                if arts and time.perf_counter() - started >= PART_BOUND:
                    break
                if not placed:
                    # The free room as the machine was made over: a load, or
                    # another ready machine, may have placed its own since.
                    core.write("rom", self._free, ready.stream + PAD + sprites)
                    placed = True
                machine = ready
                absent = frozenset()
                if held is not None:
                    machine, absent = self._changed(ready, held)
                drawn = None
                if not absent or self._own_file(record.sprite) not in absent:
                    with self._scrolled(
                        machine, self._rates_of(record.sprite, bg2_rates)
                    ) as machine:
                        drawn = self._draw(records, index, machine)
                self._arts.put(key, drawn)
            arts.append(self._arts.get(key))
        if placed and all(
            key_of(index) in self._arts
            for index, record in enumerate(records)
            if record.sprite < FIRST_SPECIAL_SPRITE
        ):
            say(self._arts.save())
        return tuple(arts)

    def _changed(
        self, ready: _Ready, changed: InEffect
    ) -> tuple[_Ready, frozenset[int]]:
        """``ready`` with ``changed`` in its machine
        (:func:`shiny_egg.emu.changed_files.lay`), made once and kept with
        it, and the files the ROM was built without."""
        held = ready.changed.get(changed)
        if held is None:
            self._core.restore(ready.state)
            absent = changed_files.lay(
                self._core, self._symbols.names, self._rom, changed
            )
            held = ready.changed[changed] = self._core.snapshot(), absent
        state, absent = held
        return replace(ready, state=state), absent

    def _rates_of(self, sprite: int, bg2_rates: bytes) -> bytes:
        """``bg2_rates`` where sprite ``sprite``'s art depends on it."""
        return bg2_rates if self._stock(sprite) in SCROLLED_BY_BG2 else BUILT_RATES

    @contextmanager
    def _scrolled(self, ready: _Ready, bg2_rates: bytes) -> Iterator[_Ready]:
        """``ready`` to capture from with BG2 at ``bg2_rates``, in
        the mapped ROM over those of the level's setting until the capture is
        done; ``ready`` itself for none. The game works BG2's position out of
        them anew each frame, before the sprites run, but for an axis whose
        rate is :data:`STILL`, which it does not write: that one is put where
        a level's load leaves it, at 0, since the machine was made under the
        ROM's own."""
        if not bg2_rates:
            yield ready
            return
        core, names = self._core, self._symbols.names
        bits = rom_map.table(
            self._image, names, "DATA_header_bit_length", "CODE_unpack_level_header"
        )
        setting = fields(ready.stream[:HEADER_LENGTH], bits)[SCROLL_RATE]
        words = [bg2_rates[at : at + WORD] for at in range(0, len(bg2_rates), WORD)]
        core.restore(ready.state)
        places = []
        for (label, *positions), word in zip(BG2_RATES, words, strict=True):
            places.append(rom_map.rom_offset(names[label]) + setting * WORD)
            if int.from_bytes(word, "little") == STILL:
                for memory, at in zip(("gsuram", "wram"), positions, strict=True):
                    core.write_word(memory, at, 0)
        built = [core.read("rom", at, WORD) for at in places]
        try:
            for at, word in zip(places, words, strict=True):
                core.write("rom", at, word)
            yield replace(ready, state=core.snapshot())
        finally:
            for at, word in zip(places, built, strict=True):
                core.write("rom", at, word)

    def _own_file(self, sprite: int) -> int:
        return changed_files.own_file(self._core, self._symbols.names, sprite)

    def _prepare_sprites(
        self, level: int, world: int, stream: bytes, seed: int
    ) -> _Ready:
        """The playing level with ``stream`` stamped, ready to spawn from a
        sprite stream placed after it: made once for a level, world, object
        stream and seed, and kept among the latest :data:`READY_KEPT` used
        while its warm state is. Refused as a load of the same is."""
        asked = (level, world, stream, seed)
        ready = self._ready.get(asked)
        if ready is not None:
            self._ready.move_to_end(asked)
            return ready
        warm, offsets, terminator = self._prepare(level, world, stream, seed)
        core = self._core
        playing = self._playing(level, warm)
        # The loader alone, on the 65816 alone, leaves a machine fit only for
        # reading: what it wrote is carried into the playing level instead.
        core.restore(playing)
        self._stamp(level, stream, offsets, terminator, seed)
        wram, gsuram = core.dump("wram"), core.dump("gsuram")
        core.restore(playing)
        core.write("wram", 0, wram)
        core.write("gsuram", 0, gsuram)
        at = self._free + len(stream) + len(PAD)
        sprite_capture.set_stream(core, coverage.bus_address(at))
        ready = self._ready[asked] = _Ready(
            asked,
            bytes((level, world, *self._entries.get(level, DEFAULT_ENTRY)))
            + warm.header
            + self._spawned_at_entrance(level, gsuram),
            wram[objects.BUFFER : objects.BUFFER + objects.BUFFER_LENGTH],
            gsuram[objects.SCREENS : objects.SCREENS + objects.SCREEN_COUNT],
            at,
            core.snapshot(),
            self._patches,
        )
        while len(self._ready) > READY_KEPT:
            self._ready.popitem(last=False)
        return ready

    def _spawned_at_entrance(self, level: int, gsuram: bytes) -> bytes:
        """The records of the level's own sprite stream in the ROM that its
        entrance spawned, by their spawn flags in ``gsuram``, in order. They
        are what that stream leaves in the level a capture starts from: a
        record the spawn scan did not reach left nothing. Not their indexes:
        a capture writes the spawn flags and empties the slots, the two
        places an index is kept."""
        stream = stock_sprites(self._image, self._symbols.names, level)
        flags = gsuram[
            sprite_capture.SPAWN_FLAGS : sprite_capture.SPAWN_FLAGS + MAX_SPRITE_RECORDS
        ]
        records = range(0, len(stream) - len(SPRITE_TERMINATOR), SPRITE_RECORD_LENGTH)
        return b"".join(
            stream[at : at + SPRITE_RECORD_LENGTH]
            for at, spawned in zip(records, flags, strict=False)
            if spawned
        )

    def _playing(self, level: int, warm: Warm) -> bytes:
        """The level running, from its warm state: the fade-in run to the
        first frame of game mode ``$0F`` and that frame done. Read from its
        file beside the warm state's when that holds it, else run, and the
        file written."""
        held = self._play.get(level)
        if held is not None and held[0] is warm:
            return held[1]
        kept = self._play_file(level)
        state = None
        if kept is not None:
            state, why = warm_cache.read_play(*kept[:2])
            say(f"level ${level:02X}: {why}")
        if state is None:
            state = self._run_to_play(level, warm)
            if kept is not None and kept[2]:
                written = warm_cache.write_play(*kept[:2], state)
                say(f"level ${level:02X}: {written}")
        self._play[level] = (warm, state)
        return state

    def _run_to_play(self, level: int, warm: Warm) -> bytes:
        core = self._core
        core.restore(warm.state)
        try:
            game.wait_for_mode(core, game.MODE_RUN_LEVEL, PLAY_FRAMES)
            sprite_capture.game_frame(core, self._symbols)
        except TimeoutError:
            raise Refused(
                f"level ${level:02X} does not reach play from its warm state"
            ) from None
        return core.snapshot()

    def _draw(
        self, records: list[sprite_capture.Record], index: int, ready: _Ready
    ) -> SpriteArt | None:
        """One record captured from ``ready``'s machine, its sprite stream
        placed, and composed into its art;
        ``None`` when it shows nothing (``docs/yi/sprite-capture.md``).

        - A record still changing when its frames ran out is tried by
          difference, what it changes on the background layers; then given
          :data:`LONG_RUN` to come on screen whole, and that art goes on its
          cell: it came in from the screen's edge. One that hung the game is
          tried by difference, not given the long run: that starts as the
          capture did and hangs where it did.
        - A record that shows nothing then is tried by each of
          :data:`SECOND_CAPTURES`; one that left immediately, spawned off each
          of :data:`EDGE_CELLS` and given :data:`LONG_RUN`, that art on its
          cell; one that neither left nor was tried by difference already,
          by difference; last, as :data:`OPEN_AIR`, hidden.
        - Art far from its cell is captured again with the camera moved: art
          that moved with it was put where it is by the screen (a sprite that
          flies or walks in from the edge, or one a generator sends in), so
          it is captured again with :data:`LONG_RUN` to come in whole, and
          put on its cell. Where the long run finds it never whole, the art
          first harvested goes on its cell.
        """
        how: dict = {}
        state = ready.state
        if self._stock(records[index].sprite) in HIDDEN_CLOUDS:
            return self._revealed_cloud(records, index, ready)
        first = art = self._capture(records, index, state, sprite_capture.SCREEN_CELL)
        if art in (sprite_capture.Ended.RUNNING, sprite_capture.Ended.HUNG):
            # Changing or hung, and drawing nothing: a sprite on the
            # background layers shows by difference in a few frames, and the
            # long run is for one coming in.
            shown = self._difference(records, index, state)
            if shown is not None:
                return shown
        if art is sprite_capture.Ended.RUNNING:
            art = self._capture(
                records, index, state, sprite_capture.SCREEN_CELL, LONG_RUN
            )
            if isinstance(art, SpriteArt):
                return _on_cell(art)
        if not isinstance(art, SpriteArt):
            for how, hidden in SECOND_CAPTURES:
                # What the change makes of its own (dust, splashes, a puff)
                # is not the record's.
                how = {**how, "ambient": False}
                art = self._capture(
                    records, index, state, sprite_capture.SCREEN_CELL, how
                )
                if isinstance(art, SpriteArt):
                    art = replace(art, hidden=hidden)
                    break
            else:
                if first is sprite_capture.Ended.GONE:
                    for screen in EDGE_CELLS:
                        art = self._capture(records, index, state, screen, LONG_RUN)
                        if isinstance(art, SpriteArt):
                            return _on_cell(art)
                if first not in (
                    sprite_capture.Ended.GONE,
                    sprite_capture.Ended.RUNNING,
                    sprite_capture.Ended.HUNG,
                ):
                    shown = self._difference(records, index, state)
                    if shown is not None:
                        return shown
                how = OPEN_AIR
                art = self._capture(
                    records, index, state, sprite_capture.SCREEN_CELL, how
                )
                if not isinstance(art, SpriteArt):
                    return None
                art = replace(art, hidden=True)
        if _distance(art) <= CELL_SIDE:
            return art
        moved = self._capture(
            records, index, state, sprite_capture.SCREEN_CELL_MOVED, how
        )
        if isinstance(moved, SpriteArt) and (moved.x, moved.y) == (art.x, art.y):
            return art
        # Put there by the screen: coming in from its edge, and harvested
        # as soon as a part of it showed. The long run waits for it whole.
        whole = self._capture(
            records, index, state, sprite_capture.SCREEN_CELL, {**how, **LONG_RUN}
        )
        if isinstance(whole, SpriteArt):
            art = replace(whole, hidden=art.hidden)
        return _on_cell(art)

    def _revealed_cloud(
        self, records: list[sprite_capture.Record], index: int, ready: _Ready
    ) -> SpriteArt | None:
        """A Hidden Winged Cloud as the cloud it becomes: that cloud's record
        put in its place, hidden; captured as :data:`OPEN_AIR` too when its
        terrain holds that cloud back."""
        record = records[index]
        clouds = rom_map.table(
            self._image, self._symbols.names, *HIDDEN_CLOUDS[self._stock(record.sprite)]
        )
        at = 2 * ((record.x & 1) + 2 * (record.y & 1))
        cloud = replace(record, sprite=int.from_bytes(clouds[at : at + 2], "little"))
        place = ready.at + index * SPRITE_RECORD_LENGTH
        kept = self._core.read("rom", place, SPRITE_RECORD_LENGTH)
        self._core.write(
            "rom", place, encode_sprite_record(cloud.sprite, cloud.x, cloud.y)
        )
        clouded = [*records[:index], cloud, *records[index + 1 :]]
        try:
            art = self._capture(clouded, index, ready.state, sprite_capture.SCREEN_CELL)
            if not isinstance(art, SpriteArt):
                art = self._capture(
                    clouded, index, ready.state, sprite_capture.SCREEN_CELL, OPEN_AIR
                )
        finally:
            self._core.write("rom", place, kept)
        return replace(art, hidden=True) if isinstance(art, SpriteArt) else None

    def _capture(
        self,
        records: list[sprite_capture.Record],
        index: int,
        state: bytes,
        screen: tuple[int, int],
        how: dict | None = None,
    ) -> SpriteArt | sprite_capture.Ended:
        """One capture from ``state``, run as ``how`` says
        (``yi_tools.emu.sprite_capture.draw``): the art, or why there is none."""
        core = self._core
        core.restore(state)
        record = records[index]
        core.write_word("wram", game.RANDOM_STATE, _random_state(record))
        drawn = sprite_capture.draw(
            core,
            self._symbols,
            records,
            index,
            screen=screen,
            stock=self._bases,
            **(how or {}),
        )
        if isinstance(drawn, sprite_capture.Ended):
            return drawn
        composed = compose(
            [
                OamPiece(
                    entry.x + drawn.x - record.x * CELL_SIDE,
                    entry.y + drawn.y - record.y * CELL_SIDE,
                    entry.tile,
                    entry.attributes,
                    entry.large,
                )
                for entry in drawn.entries
            ],
            drawn.vram,
            drawn.cgram,
            drawn.obsel.size,
            drawn.obsel.low,
            drawn.obsel.high,
        )
        if composed is None:
            return sprite_capture.Ended.GONE
        x, y, raster, colors, characters = composed
        return SpriteArt(x, y, raster, colors=colors, characters=characters)

    def _difference(
        self, records: list[sprite_capture.Record], index: int, state: bytes
    ) -> SpriteArt | None:
        """What the record changes on the background layers, as art; ``None``
        for nothing, and for a run that hung: neither shows anything, and no
        step after it depends on which."""
        core = self._core
        core.restore(state)
        record = records[index]
        core.write_word("wram", game.RANDOM_STATE, _random_state(record))
        try:
            shown = sprite_capture.difference(core, self._symbols, records, index)
        except TimeoutError:
            return None
        if shown is None:
            return None
        return SpriteArt(
            shown.x - record.x * CELL_SIDE,
            shown.y - record.y * CELL_SIDE,
            layer_raster(shown.width, shown.height, shown.pixels, shown.differs),
        )


def built_bases(rom: Path) -> dict[int, int | None]:
    """The custom sprites ``rom`` was built with, each ID's base or ``None``
    for none: the build state beside it (:mod:`shiny_egg.build`), whose
    ``bases`` key holds them by the ID's three hex digits. None for a ROM
    with no build state or one that records none."""
    path = rom.parent / BUILD_STATE
    if not path.is_file():
        return {}
    held = json.loads(path.read_text(encoding="utf-8")).get("bases", {})
    return {int(stem, 16): base for stem, base in held.items()}


def say(text: str) -> None:
    """A line for the supervisor's log, which reads this child's stderr."""
    print(text, file=sys.stderr, flush=True)


def _window(tilemap: bytes, screens: bytes, x: int, y: int) -> bytes:
    """The Map16 words of the cells within :data:`ART_WINDOW` of cell ``x``,
    ``y``, row by row, the grid's edge cutting the window short."""
    words = []
    for row in range(max(0, y - ART_WINDOW), min(CELLS_TALL, y + ART_WINDOW + 1)):
        for column in range(
            max(0, x - ART_WINDOW), min(CELLS_WIDE, x + ART_WINDOW + 1)
        ):
            at = page_offset(screens, column, row)
            words.append(tilemap[at : at + 2])
    return b"".join(words)


def _on_cell(art: SpriteArt) -> SpriteArt:
    """``art`` centered on its record's cell."""
    raster = art.raster
    return replace(
        art, x=(CELL_SIDE - raster.width) // 2, y=(CELL_SIDE - raster.height) // 2
    )


def _distance(art: SpriteArt) -> int:
    """How far an art's box is from its cell, in pixels, on the farther axis;
    0 where they meet."""
    return max(
        max(0, start - CELL_SIDE, -(start + size))
        for start, size in ((art.x, art.raster.width), (art.y, art.raster.height))
    )


def _random_state(record: sprite_capture.Record) -> int:
    """The generator's state a capture starts from: the record alone, so a
    record draws the same numbers wherever it is in the stream and whatever
    the decorations' seed."""
    state = game.record_numbers(
        0, bytes((record.sprite & 0xFF, record.sprite >> 8, record.x, record.y)), 1
    )[0]
    return state << 8 | record.x ^ record.y or 1
