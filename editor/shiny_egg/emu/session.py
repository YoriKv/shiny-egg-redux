"""The worker's work: one core, one ROM, and levels as snapshots.

Runs in the child only: importing this loads the emulator binding.

A level is entered once by the game itself (a **game-mode load**), which is
what puts its graphics in VRAM and its colors in CGRAM; the machine as it
stands a fixed number of frames later is kept as that level's warm state,
until a load asks for another header or another world, or another patch set
is shown over the ROM (:meth:`Session.show_patches`).
Every later load of the level restores it and runs the object loader alone
on the stream given. ``docs/yi/level-canvas.md`` has what each step rests on.

A level's sprite records as art are :mod:`shiny_egg.emu.art_session`'s,
over this session's core and its load.
"""

from __future__ import annotations

import hashlib
import struct
import sys
import time
from collections import OrderedDict
from collections.abc import Callable, Generator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from shiny_egg.emu import (
    boot_cache,
    changed_files,
    player,
    rom_copy,
    tile_animation,
    warm_cache,
)
from shiny_egg.emu.art_cache import (
    ART_CACHE_SUFFIX,
    ArtCache,
    rested_changers,
    without_level_data,
)
from shiny_egg.emu.art_session import (
    ART_VERSION,
    PART_BOUND,
    ArtCapture,
    built_bases,
)
from shiny_egg.emu.crash_reading import read_report
from shiny_egg.emu.guards import superfx_guards
from shiny_egg.emu.warm_cache import WARM_CACHE_SUFFIX, WARM_VERSION, Warm
from shiny_egg.header import (
    ANIMATION_TILESET,
    BACKGROUND_COLOR,
    BG1_TILESET,
    BG3_TILESET,
    GRADIENT_COLORS,
    MODE_FIELD,
    fields,
)
from shiny_egg.keyed_file import key
from shiny_egg.level_intro import WATCHED_FRAMES, Missed, Place, missed, written
from shiny_egg.level_snapshot import (
    SCREEN_CELLS,
    LevelSnapshot,
    LevelTables,
    cell_index,
    screen_cell,
)
from shiny_egg.ppu import Registers
from shiny_egg.preview import in_data_file, in_rom, patched
from shiny_egg.raster import bgr555
from shiny_egg.run_layout import (
    DEFAULT_ENTRY,
    NOT_LEVELS,
    PAD,
    Refused,
    check_world,
    level_entries,
    stock_sprites,
    stock_stream,
    stream_pointers,
    streams,
)
from shiny_egg.sprite_art import NO_CHANGES, InEffect, SpriteArt
from shiny_egg.stages import (
    PROPERTIES,
    PROPERTIES_END,
)
from yi_tools import rom_map
from yi_tools.build_outputs import symbol_files
from yi_tools.custom_tiles import (
    BG_TYPES_END_LABEL,
    BG_TYPES_LABEL,
    BLOCK_DATA_LABEL,
    OFFSET_TABLE_BYTES,
    OFFSETS_LABEL,
    REGION_LABEL,
    ROOM,
)
from yi_tools.emu import coverage, game, objects, ram
from yi_tools.emu.core import CoreBroke, MesenCore, library_path
from yi_tools.emu.structs import LayerConfig, PpuState
from yi_tools.level_data import HEADER_LENGTH
from yi_tools.symbols import SymbolTable, load_symbol_file

#: The version of what :meth:`Session.open` does to reach the base level.
#: Raise it with any change to that, here or in ``yi_tools.emu``: a boot cache
#: or a player file made by another version is then not used.
OPEN_VERSION = 2
#: What the player does in the air, 0 on the ground, and his state.
JUMP_STATE = ram.gsuram("EXRAM_YI_Player_CurrentJumpStateLo")
PLAYER_STATE = ram.gsuram("EXRAM_YI_Player_CurrentStateLo")
#: The states a death is played in: ``CODE_player_state_0E_touched_spike``,
#: which a level's side edge puts him in too, ``_1A_disable_input`` once he
#: fell out of the level, and ``_28_touched_lava``.
DYING = (0x0E, 0x1A, 0x28)
#: Frames run after the level is loaded, before the capture: the colors
#: reach CGRAM on the second.
SETTLE_FRAMES = 2
#: Where the 65816 waits for the next frame, the one before run to its end.
GAME_LOOP = "CODE_GameLoop"
#: Frames the game may take to get back there once the settle frames have
#: run. It is there already unless it hangs.
REST_FRAMES = 4
#: What follows the header of a level entered without objects: the records'
#: terminator. :meth:`Session._place` adds the bytes that say it has no exits.
EMPTY_STREAM = b"\xff"
#: The level modes whose Layer 1 is not the Map16 buffer drawn through the
#: BG1 characters.
MODES_NOT_DRAWN = (9, 10, 13)
#: Frames the route to the base level runs between two looks at the clock,
#: when the player is drawn under a patch set (:meth:`Session.draw_player`).
PLAYER_STEP_FRAMES = 30
#: The players kept, one per patch set drawn under, the latest last.
PLAYERS_KEPT = 8
#: The channels the game arms each frame, and channels 1 and 2 there: the
#: fixed color's streams.
HDMA_ENABLE = ram.wram("RAM_YI_Global_HDMAEnable")
GRADIENT_CHANNELS = 0x06
#: The gradient's tables, and the bytes to the end of
#: ``!RAM_YI_Level_BGGradientGreenRedTable``.
GRADIENT = ram.wram("RAM_YI_Level_BGGradientBlueTable")
GRADIENT_LENGTH = 0x522
#: ``DATA_bg3_tilemap_table``'s row of a BG3 tileset: its tilemap file, a
#: word, then its special action. Tileset N has row N - 1.
BG3_TILEMAP_ROW = 3
#: What the tile animation of :data:`FOLLOWS_TILESET`, an Animation Tileset,
#: reads besides its own field: ``CODE_tile_animation_07`` has other strips
#: under BG1 tileset :data:`OTHER_STRIPS`. A Graphic/Palette Changer writes it.
BG1_TILESET_FIELD = ram.wram("RAM_YI_Level_LevelHeaderBG1TilesetLo")
FOLLOWS_TILESET = (0x07, 0x0D)
OTHER_STRIPS = 0x0A


class LoaderHangs(Refused):
    """The object loader alone did not return within its budget from a
    stream."""


class NotDrawn(Refused):
    """A level whose header puts it in one of :data:`MODES_NOT_DRAWN`: its
    ``mode``, and the ``tables`` its files are read by, which open it with
    no picture."""

    def __init__(self, message: str, mode: int, tables: LevelTables) -> None:
        super().__init__(message)
        self.mode = mode
        self.tables = tables


@dataclass
class _Entering:
    """The base level being reached again under a patch set, to draw the
    player under it: the set's :func:`patch_digest`, the route's steps where
    the last part stopped, and the machine there."""

    key: bytes
    steps: Generator[None, None, SpriteArt]
    state: bytes


class Session:
    def __init__(
        self, core: MesenCore | None = None, art: ArtCapture | None = None
    ) -> None:
        """``core`` and ``art`` stand in for the core and the art capture
        :meth:`open` makes, in a session that is not opened."""
        self._core = core
        self._art = art
        #: The patch set asked for, and the one the mapped ROM shows.
        self._patches: dict[int, bytes] = {}
        self._shown: dict[int, bytes] = {}
        #: Where each level is entered, under the set asked for.
        self._entries: dict[int, tuple[int, int, int]] = {}
        self._warm: dict[int, Warm] = {}
        #: Each level's BG1 variants captured from its warm state, CGRAM by
        #: palette and VRAM by tileset: dropped with that state, and kept
        #: in no file.
        self._variants: dict[int, tuple[dict[int, bytes], dict[int, bytes]]] = {}
        #: The LZ2 files changers named, under the set shown, as a Layer 1
        #: slot takes them.
        self._layer1_files: dict[int, bytes] = {}
        #: Each warm state's file and key, ``None`` for one entered with its
        #: stream, which is kept in no file.
        self._kept: dict[int, tuple[Path, bytes] | None] = {}
        #: The levels whose files are kept, the levels with a tab: ``None``
        #: until Keep levels says, and while it is ``None`` no file is
        #: written or deleted.
        self._tabbed: frozenset[int] | None = None
        #: The session's own copy of a ROM with an MSU-1 data file, which
        #: the core loads in its place (:mod:`shiny_egg.emu.rom_copy`).
        self._copy: rom_copy.Held | None = None

    def close(self) -> None:
        """Write the arts not yet written, release the core, then remove the
        copy it loaded."""
        if self._core is not None:
            if self._art is not None:
                self._art.close()
            self._core.release()
        if self._copy is not None:
            self._copy.release()

    # -- open ------------------------------------------------------------------

    def open(self, rom: str) -> dict:
        """Load ``rom``, replace its random numbers, find its free room and
        boot it into a level. Answers how the level was reached, the arts the
        art cache held, and the player standing (:mod:`shiny_egg.emu.player`)."""
        path = Path(rom)
        boot = self._open_rom(path, MesenCore)
        self._rest_changers()
        # The mapped image less its level data, as both the art cache and
        # the warm states are keyed by it.
        image = without_level_data(
            self._core.dump("rom"), *self._passes, len(self._pointers)
        )
        #: The folder of warm states beside the ROM, and what keys every
        #: file in it besides its own level (:meth:`_warm_key`).
        self._warm_folder = path.with_suffix(WARM_CACHE_SUFFIX)
        self._warm_source = self._digest(WARM_VERSION, image)
        arts = ArtCache(
            path.with_suffix(ART_CACHE_SUFFIX), self._digest(ART_VERSION, image)
        )
        self._art = ArtCapture(
            self._core,
            self._symbols,
            self._image,
            arts,
            free=self._free,
            room=self._room,
            entries=self._entries,
            prepare=self._prepare,
            stamp=self._stamp,
            play_file=self._play_file,
            bases=built_bases(path),
            rom=self._core_rom,
        )
        drawn = self._player(path)
        #: The player drawn under each patch set, by its :func:`patch_digest`.
        self._players: OrderedDict[bytes, SpriteArt] = OrderedDict({b"": drawn})
        self._entering: _Entering | None = None
        return {"boot": boot, "arts": arts.load(), "player": drawn}

    # -- the patch set ---------------------------------------------------------

    def show_patches(self, patches: dict[int, bytes]) -> None:
        """Show ``patches`` (headerless ROM offset to bytes) over the built
        ROM from now on. An equal set does nothing; another drops every state
        kept under the set before, whose machine loaded that set's bytes,
        and reads the tables every snapshot carries again under it
        (:meth:`_read_tables`). The base level stays: every load enters its
        level from it again, and the game reads the level's data from the
        ROM as it is then."""
        if patches == self._patches:
            return
        self._enter_under(patches)
        self._read_tables(patched(self._image, 0, patches))
        self._patches = patches
        self._show()
        self._warm.clear()
        self._variants.clear()
        self._layer1_files.clear()
        self._kept.clear()
        self._art.show(patch_digest(patches))

    def _enter_under(self, patches: dict[int, bytes]) -> None:
        """:attr:`_entries` made where each level is entered under
        ``patches``: the map entrances as the built ROM with the set over it
        has them. Made in place, since the art capture holds the dict."""
        self._entries.clear()
        self._entries.update(
            level_entries(
                patched(self._image, 0, patches),
                self._symbols.names,
                self._pointers,
                self._properties,
            )
        )

    def _show(self) -> None:
        """The mapped ROM as the built ROM plus the set: the bytes the set
        shown before replaced are put back from the image read at open, then
        the set is written. Its data file's patches go to the copy of the
        data file the core reads (:meth:`rom_copy.Held.show`), which puts
        its own bytes back from the build's file; a set with such patches
        and no data file beside the ROM raises :class:`ValueError`."""
        core = self._core
        for offset, data in in_rom(self._shown).items():
            core.write("rom", offset, self._image[offset : offset + len(data)])
        for offset, data in in_rom(self._patches).items():
            core.write("rom", offset, data)
        data_file = in_data_file(self._patches)
        if self._copy is not None:
            self._copy.show(data_file)
        elif data_file:
            raise ValueError(
                "the patch set writes the MSU-1 data file, and the ROM has none "
                "beside it"
            )
        self._shown = self._patches

    def draw_player(self) -> SpriteArt | None:
        """The player standing in the base level as a build of the ROM with
        the set shown would draw him; ``None`` when a part of
        :data:`PART_BOUND` has run and he is not drawn yet: the caller asks
        again, and the drawing goes on where it stopped unless another set
        is shown by then.

        Under the empty set he is the one :meth:`open` drew. Under another,
        the base level is reached again from power-on with the set shown, by
        the route :meth:`_open_rom` takes, and he is captured there; ``_base``
        stays as it was. A level entered from the base level is no shorter
        route: the game reads graphics and colors on the way to the base
        level that it does not read again, Baby Mario's frame among them
        (``CODE_06C9E1``)."""
        key = patch_digest(self._patches)
        held = self._players.get(key)
        if held is not None:
            self._players.move_to_end(key)
            return held
        started = time.perf_counter()
        core = self._core
        entering = self._entering
        if entering is None or entering.key != key:
            core.restore(self._power_on)
            game.seed_random(core, self._symbols, 0)
            entering = _Entering(key, self._drawing_player(), b"")
        else:
            core.restore(entering.state)
        # The route reads the ROM as the open mapped it, with the set: loads
        # have placed streams in the free room since, and pointed levels at
        # them. Theirs is put back afterwards, as a restore leaves it.
        placed = core.dump("rom")
        # The data file shows the set already (:meth:`_show`).
        core.write("rom", 0, self._opened)
        for offset, data in in_rom(self._patches).items():
            core.write("rom", offset, data)
        self._entering = None
        try:
            while True:
                try:
                    next(entering.steps)
                except StopIteration as done:
                    drawn = done.value
                    break
                if time.perf_counter() - started >= PART_BOUND:
                    entering.state = core.snapshot()
                    self._entering = entering
                    return None
        finally:
            core.write("rom", 0, placed)
        self._players[key] = drawn
        while len(self._players) > PLAYERS_KEPT:
            self._players.popitem(last=False)
        return drawn

    def _drawing_player(self) -> Generator[None, None, SpriteArt]:
        """The route to the base level in steps, then the player captured
        there in a step of its own."""
        yield from game.entering_level(self._core, game.BASE_SLOT, PLAYER_STEP_FRAMES)
        yield
        return player.capture(self._core, self._symbols)

    def _player(self, rom: Path) -> SpriteArt:
        """The player standing in the base level: from the file beside the
        ROM when it was made from this base level, else captured there and
        the file written."""
        key = hashlib.sha256(
            self._digest(OPEN_VERSION, self._core.dump("rom"))
            + b"player %d" % player.PLAYER_VERSION
        ).digest()
        cache = rom.with_suffix(player.PLAYER_CACHE_SUFFIX)
        art = player.read_cache(cache, key)
        if art is None:
            self._core.restore(self._base)
            art = player.capture(self._core, self._symbols)
            player.write_cache(cache, key, art)
        return art

    def _open_rom(
        self,
        path: Path,
        make_core: Callable[[], MesenCore],
        tracks: bool = False,
    ) -> str:
        """What every session's open does: refuse a ROM without its symbol
        files or its room, make the core, load the ROM (with ``tracks``, its
        MSU-1 track files beside the copy: :func:`rom_copy.hold`), read its
        tables, install the seeded decorations and reach the base level.
        Returns how the base level was reached."""
        for needed in (path, *symbol_files(path)):
            if not needed.is_file():
                raise Refused(f"{needed} does not exist: build the project first")
        self._passes = tuple(map(load_symbol_file, symbol_files(path)))
        self._symbols = SymbolTable(*self._passes)
        self._library = hashlib.sha256(library_path().read_bytes()).digest()
        self._copy = rom_copy.hold(path, tracks)
        #: What the core loads: the copy, or the ROM in place. Everything
        #: else is read and kept beside the ROM.
        self._core_rom = path if self._copy is None else self._copy.rom
        core = self._core = make_core()
        core.load_rom(self._core_rom)
        # What a stop the core is told to watch for reports
        # (docs/editor/test-debugging.md).
        core.on_break = lambda state, cause: read_report(core, state, cause)
        #: The machine at power-on, which a play session's Test ROM starts
        #: from.
        self._power_on = core.snapshot()
        self._image = core.dump("rom")
        self._give_original_numbers()
        self._read_tables(self._image)
        self._pointers = stream_pointers(self._image, self._symbols.names)
        self._enter_under(self._patches)
        try:
            game.seed_random(core, self._symbols, 0)
        except ValueError as error:
            raise Refused(f"{path.name}: {error}") from None
        self._free, self._room = game.free_rom(core)
        #: The mapped ROM the route to the base level reads: the built ROM
        #: with the seeded decorations installed.
        self._opened = core.dump("rom")
        longest = max(len(self._stock(level)) for level in streams(self._pointers))
        if self._room < longest:
            raise Refused(
                f"{path.name} has {self._room} bytes of free ROM in one bank, "
                f"and its longest level needs {longest}: no room to place a level"
            )
        return self._boot(path)

    def _give_original_numbers(self) -> None:
        """The mapped ROM, and :attr:`_image` with it, given the original
        game's numbers for what the level intro runs on
        (:mod:`shiny_egg.level_intro`), whatever the project's are: the way
        to the base level goes through it. Every key made of the image is of
        the ROM with them."""
        self._original = written(self._image, self._symbols.names)
        #: The built ROM's own bytes there.
        self._own_numbers = {
            at: self._image[at : at + len(data)] for at, data in self._original.items()
        }
        self._write(self._original)
        self._image = patched(self._image, 0, self._original)

    def _rest_changers(self) -> None:
        """The mapped ROM, :attr:`_image` and :attr:`_opened` with it, with
        no changer that loads a file or a palette: one the entrance spawns
        would change what every record of the level is captured with, and
        the level's own Layer 1, and the editor asks for those in effect past
        each. So the caches made of the image outlive a build that changes
        only the changers. Nothing in a ROM built without them."""
        rested = rested_changers(self._symbols.names)
        if not rested:
            return
        self._write(rested)
        self._image = patched(self._image, 0, rested)
        self._opened = patched(self._opened, 0, rested)

    def check_intro(self, numbers: Sequence[int]) -> Missed | None:
        """How Yoshi misses the entrance of 1-1 entered from the map on
        ``numbers`` for what the intro runs on
        (:data:`shiny_egg.level_intro.NUMBERS`), or ``None``: the built ROM's
        level, no set shown. The mapped ROM is put back, and no state is kept,
        so what the session draws does not change."""
        core = self._core
        placed = core.dump("rom")
        core.write("rom", 0, self._opened)
        self._write(written(self._image, self._symbols.names, numbers))
        try:
            core.restore(self._base)
            game.run_out(game.taking(core, game.entry_route(game.BASE_SLOT)))
            found = self._arrived()
        finally:
            core.write("rom", 0, placed)
        # The base level was reached on the original's.
        core.restore(self._base)
        return missed(found, self._arrived())

    def _arrived(self) -> Place:
        """The player where he is, watched from here."""
        core = self._core

        def word(at: int) -> int:
            return int.from_bytes(core.read("gsuram", at, 2), "little", signed=True)

        x, y = word(game.PLAYER_X), word(game.PLAYER_Y)
        airborne = word(JUMP_STATE) != 0
        core.run_frames(WATCHED_FRAMES)
        return Place(x, y, airborne, word(PLAYER_STATE) in DYING)

    def _write(self, patches: dict[int, bytes]) -> None:
        """``patches`` into the mapped ROM."""
        for offset, data in patches.items():
            self._core.write("rom", offset, data)

    def _digest(self, version: int, image: bytes) -> bytes:
        """What a cache beside the ROM is keyed by: ``version``, ``image``
        and the core library."""
        return hashlib.sha256(
            b"%d\n" % version + hashlib.sha256(image).digest() + self._library
        ).digest()

    def _boot(self, rom: Path) -> str:
        """Reach the base level, from the boot cache when it is this ROM's,
        this core's and this open sequence's; else by booting, and write the
        cache. Returns which, in words.

        A savestate holds the machine and not the mapped ROM, so the cache is
        restored over a ROM just loaded and patched as a boot's is. The key
        covers both: the mapped image after the patches, and the library.
        """
        core = self._core
        key = self._digest(OPEN_VERSION, core.dump("rom"))
        cache = rom.with_suffix(boot_cache.BOOT_CACHE_SUFFIX)
        state, why = boot_cache.read(cache, key)
        if state is not None:
            core.restore(state)
            if game.game_mode(core) == game.MODE_RUN_LEVEL:
                self._base = state
                return "from the cache"
            # The core took none of it, or something that is not the base
            # level: start again from power-on.
            why = "the core did not load the cached state"
            core.load_rom(self._core_rom)
            self._write(self._original)
            game.seed_random(core, self._symbols, 0)
        game.enter_level(core, game.BASE_SLOT)
        self._base = core.snapshot()
        wrote = boot_cache.write(cache, key, self._base)
        return f"booted: {why}; {wrote}"

    def _read_tables(self, image: bytes) -> None:
        """Read the tables every snapshot carries from ``image``: the built
        ROM, or the built ROM with the set shown over it, so a patched tile,
        behaviour or sprite file reaches the next snapshot without a build.

        A build with Custom tiles places the Map16 page offsets at
        :data:`~yi_tools.custom_tiles.OFFSETS_LABEL`, every page's, and the
        tiles from :data:`~yi_tools.custom_tiles.BLOCK_DATA_LABEL` to the end
        of the custom tiles' room; its collision table holds every page
        between the same labels as the stock one's 168."""
        names = self._symbols.names

        def table(start: str, end: str) -> bytes:
            return rom_map.table(image, names, start, end)

        if OFFSETS_LABEL in names:
            at = rom_map.rom_offset(names[OFFSETS_LABEL])
            self._map16_offsets = image[at : at + OFFSET_TABLE_BYTES]
            start = rom_map.rom_offset(names[BLOCK_DATA_LABEL])
            self._map16_tiles = image[
                start : rom_map.rom_offset(names[REGION_LABEL]) + ROOM
            ]
        else:
            self._map16_offsets = table("DATA_4C32A4", BLOCK_DATA_LABEL)
            self._map16_tiles = table(BLOCK_DATA_LABEL, "DATA_4CD61A")
        self._properties = table(PROPERTIES, PROPERTIES_END)
        self._header_bits = table("DATA_header_bit_length", "CODE_unpack_level_header")
        self._sprite_files = table(
            "DATA_sprite_gfx_file_table", "DATA_sprite_gfx_file_table_end"
        )
        self._spriteset_files = table("DATA_spriteset_files", "CODE_load_level_gfx")
        self._bg3_tilemaps = table("DATA_bg3_tilemap_table", "DATA_01E9AE")
        self._bg_types = table(BG_TYPES_LABEL, BG_TYPES_END_LABEL)
        self._slope_panels = table("DATA_slope_panels_table", "DATA_0ACD0A")
        self._pipe_entries = table("DATA_0AEBBC", "DATA_0AEBE2")
        self._scroll_rates = table("DATA_04FB6E", "DATA_04FC6E")

    @staticmethod
    def _loader_hangs(level: int) -> LoaderHangs:
        """The refusal of a stream the object loader alone does not return
        from."""
        return LoaderHangs(
            f"the object loader does not return from level ${level:02X}'s stream"
        )

    def _load_attached(self, stream: bytes, seed: int) -> None:
        """The loader run on ``stream`` over the machine as it stands, as
        :meth:`_stamp` runs it, but with the debugger attached."""
        core = self._core
        pointer = self._place(stream)
        core.silence_interrupts()
        game.seed_random(core, self._symbols, seed)
        objects.load_objects(core, self._symbols, pointer)

    def _watched_again(
        self, refusal: Refused, again: Callable[[], object], level: int
    ) -> NoReturn:
        """A load refused for a runaway, run ``again`` with the debugger
        attached, the breaks watched and the SuperFX's guards armed: the
        report of the ``BRK``, ``COP``, ``WDM`` or ``STP`` it reaches, or of
        the guard it trips (:class:`CoreBroke`), else ``refusal`` as it was.
        Unwatched after, so nothing costs unless a load failed
        (``docs/editor/test-debugging.md``)."""
        core = self._core
        guards = superfx_guards(self._passes[1], core.memory_size("gsuram"))
        core.watch_for_breaks()
        for cause, breakpoints in guards.items():
            core.stand(cause, breakpoints)
        try:
            again()
        except CoreBroke as broke:
            raise CoreBroke(
                broke.state,
                broke.instruction,
                broke.report.about(
                    f"loading level ${level:02X}, run again watched after: {refusal}"
                ),
            ) from None
        except TimeoutError, objects.LoaderStopped:
            pass
        finally:
            for cause in guards:
                core.unstand(cause)
            core.stop_watching_breaks()
        raise refusal

    def _enter_through_exit(
        self, level: int, world: int, seed: int, entry: tuple[int, int, int]
    ) -> None:
        """From the base level in ``world``, its decorations drawn from
        ``seed``, enter ``level`` as an exit record at ``entry`` (X, Y and
        arrival state) does, to the frame it is loaded."""
        self._leave_base(world, seed)
        x, y, state = entry
        game.enter_through_exit(self._core, level, x, y, state, game.MODE_LEVEL_LOADED)

    def _leave_base(self, world: int, seed: int) -> None:
        """The base level, in ``world``, its next level's decorations drawn
        from ``seed``: where every entry through an exit starts."""
        core = self._core
        core.restore(self._base)
        game.set_world(core, world)
        game.seed_random(core, self._symbols, seed)

    def _stock(self, level: int) -> bytes:
        return stock_stream(self._image, self._pointers, self._properties, level)

    # -- load ------------------------------------------------------------------

    def load(
        self,
        level: int,
        world: int,
        stream: bytes,
        seed: int,
        files: Sequence[int] = (),
        palettes: Sequence[int] = (),
        tilesets: Sequence[int] = (),
    ) -> LevelSnapshot:
        """``level`` loaded from ``stream``, with what its Graphic/Palette
        Changers name (:class:`~shiny_egg.emu.protocol.LoadLevel`)."""
        warm, records, terminator = self._prepare(level, world, stream, seed)
        layer1_files = {file: self._layer1_file(file) for file in files}
        palette_cgrams, tileset_vrams = self._capture_variants(
            level, warm, palettes, tilesets
        )
        self._core.restore(warm.state)
        try:
            stamped, stopped = self._stamp(level, stream, records, terminator, seed)
        except LoaderHangs as refusal:

            def stamp_attached() -> None:
                self._core.restore(warm.state)
                self._load_attached(stream, seed)

            self._watched_again(refusal, stamp_attached, level)
        core = self._core
        screens = core.read("gsuram", objects.SCREENS, objects.SCREEN_COUNT)
        return LevelSnapshot(
            level=level,
            tilemap=core.read("wram", objects.BUFFER, objects.BUFFER_LENGTH),
            screens=screens,
            vram=warm.vram,
            cgram=warm.cgram,
            map16_offsets=self._map16_offsets,
            map16_tiles=self._map16_tiles,
            object_properties=self._properties,
            header_bits=self._header_bits,
            sprite_files=self._sprite_files,
            spriteset_files=self._spriteset_files,
            bg_types=self._bg_types,
            slope_panels=self._slope_panels,
            pipe_entries=self._pipe_entries,
            scroll_rates=self._scroll_rates,
            registers=warm.registers,
            gradient=warm.gradient,
            bg3_tilemap_loaded=warm.bg3_tilemap_loaded,
            footprints=tuple(
                _cells(record)
                for record in objects.screen_cells(stream, records, stamped, screens)
            ),
            entrance=self._entries.get(level, DEFAULT_ENTRY)[:2],
            off_grid=stopped.record if isinstance(stopped, objects.OffGrid) else None,
            pages_spent=(
                stopped.record if isinstance(stopped, objects.PagesSpent) else None
            ),
            layer1_files=layer1_files,
            palette_cgrams=palette_cgrams,
            tileset_vrams=tileset_vrams,
        )

    def _layer1_file(self, file: int) -> bytes:
        """LZ2 file ``file`` as a Layer 1 slot takes it, of the set shown."""
        held = self._layer1_files.get(file)
        if held is None:
            held = self._layer1_files[file] = changed_files.layer1_file(
                self._core, self._symbols.names, self._core_rom, file
            )
        return held

    def _capture_variants(
        self,
        level: int,
        warm: Warm,
        palettes: Sequence[int],
        tilesets: Sequence[int],
    ) -> tuple[dict[int, bytes], dict[int, bytes]]:
        """CGRAM with each of ``palettes`` written over ``warm``'s by a
        Graphic/Palette Changer, and VRAM as the tile animation leaves it
        under each of ``tilesets`` where it is another than under the
        header's; each made from the warm state once and kept with it. The
        machine is left changed."""
        core = self._core
        cgrams, vrams = self._variants.setdefault(level, ({}, {}))
        header = fields(warm.header, self._header_bits)
        if missing := [index for index in palettes if index not in cgrams]:
            core.restore(warm.state)
            for index in missing:
                cgrams[index] = changed_files.bg1_colors(
                    core, self._symbols.names, warm.cgram, index
                )
        others = [
            index
            for index in tilesets
            if header[ANIMATION_TILESET] in FOLLOWS_TILESET
            and (index == OTHER_STRIPS) != (header[BG1_TILESET] == OTHER_STRIPS)
        ]
        for index in others:
            # The strips are one of two sets, so others' are all the same.
            if index not in vrams:
                alike = next(iter(vrams.values()), None)
                vrams[index] = alike or self._animated_vram(warm, index)
        return (
            {index: cgrams[index] for index in palettes},
            {index: vrams[index] for index in others},
        )

    def _animated_vram(self, warm: Warm, tileset: int) -> bytes:
        """``warm``'s VRAM, its animation pinned as the game animates it with
        the header's BG1 Tileset ``tileset``."""
        core = self._core
        core.restore(warm.state)
        core.write_word("wram", BG1_TILESET_FIELD, tileset)
        return tile_animation.first_frames(core, self._symbols)

    def _prepare(
        self, level: int, world: int, stream: bytes, seed: int
    ) -> tuple[Warm, list[int], int]:
        """Refuse a load the worker does not serve; else the level's warm
        state, from its file or by entering the level when the header or the
        world changed, and the stream's records' offsets and terminator's."""
        if not 0 <= level < len(self._pointers):
            raise Refused(f"this ROM has no level ${level:02X}")
        check_world(world)
        if level in NOT_LEVELS:
            raise Refused(
                f"level ${level:02X} is not drawn from the buffer: "
                "its row is not an object stream"
            )
        if len(stream) + len(PAD) > self._room:
            raise Refused(
                f"a stream of {len(stream)} bytes does not fit the "
                f"{self._room} bytes of free ROM"
            )
        header = stream[:HEADER_LENGTH]
        mode = fields(header, self._header_bits)[MODE_FIELD]
        if mode in MODES_NOT_DRAWN:
            raise NotDrawn(
                f"level ${level:02X} is not drawn from the buffer: level mode {mode}",
                mode,
                LevelTables(
                    self._properties,
                    self._header_bits,
                    self._sprite_files,
                    self._spriteset_files,
                ),
            )
        try:
            records, terminator = objects.record_offsets(stream, self._properties)
        except ValueError as error:
            raise Refused(str(error)) from None

        warm = self._warm.get(level)
        if warm is None or warm.header != header or warm.world != world:
            kept = self._warm_key(level, world, header)
            warm, why = warm_cache.read(*kept)
            _say(f"level ${level:02X}: {why}")
            if warm is None:
                warm, with_stream = self._enter(level, world, stream, records, seed)
                if with_stream:
                    # It depends on the stream, which no key holds.
                    kept = None
                elif self._keeps(level):
                    _say(f"level ${level:02X}: {warm_cache.write(*kept, warm)}")
            self._warm[level] = warm
            self._variants.pop(level, None)
            self._kept[level] = kept
            self._art.forget(level)
        return warm, records, terminator

    def _stamp(
        self,
        level: int,
        stream: bytes,
        records: list[int],
        terminator: int,
        seed: int,
    ) -> tuple[list[set[int]], objects.LoaderStopped | None]:
        """Stamp ``stream`` with the loader alone over the machine as it
        stands: each record's buffer offsets, and where and why the loader
        stopped or ``None``. The machine is then fit only for reading and
        restoring."""
        core = self._core
        pointer = self._place(stream)
        core.silence_interrupts()
        game.seed_random(core, self._symbols, seed)
        try:
            return objects.footprints(
                core, self._symbols, pointer, records, terminator, cpu_only=True
            ), None
        except objects.LoaderStopped as stopped:
            return stopped.footprints, stopped
        except TimeoutError:
            raise self._loader_hangs(level) from None

    # -- sprite art ------------------------------------------------------------

    def sprite_art(
        self,
        level: int,
        world: int,
        stream: bytes,
        seed: int,
        sprites: bytes,
        wanted: Sequence[int],
        changed: Mapping[int, InEffect] = NO_CHANGES,
    ) -> tuple[SpriteArt | None, ...]:
        """The records of ``sprites`` that ``wanted`` names as art
        (:meth:`ArtCapture.sprite_art`)."""
        return self._art.sprite_art(
            level, world, stream, seed, sprites, wanted, changed
        )

    def _place(self, stream: bytes) -> int:
        """Write a stream and :data:`PAD` into the free room of the mapped
        ROM; its address."""
        self._core.write("rom", self._free, stream + PAD)
        return coverage.bus_address(self._free)

    def _enter(
        self, level: int, world: int, stream: bytes, records: list[int], seed: int
    ) -> tuple[Warm, bool]:
        """The game-mode load of a level: enter it from the base level in
        ``world`` as a screen exit does, and keep the machine a fixed number
        of frames after the level is loaded. Answers that machine, and
        whether it was entered with the stream.

        The level is entered with its header and no objects: the header
        chooses the graphics and the colors, and the loader alone stamps the
        objects on every load. Where the game does not come to rest in the
        empty level it is entered with ``stream``. The cartridge hangs on a
        stream the loader stops on, so that one is tried by the loader alone
        first, and entered without the record it stops at and those after it.
        """
        header = stream[:HEADER_LENGTH]
        warm = self._arrive(
            level, world, header, self._place(header + EMPTY_STREAM), seed
        )
        if warm is not None:
            return warm, False
        core = self._core
        core.restore(self._base)
        core.silence_interrupts()
        at = self._place(stream)
        try:
            objects.load_objects(core, self._symbols, at, cpu_only=True)
        except objects.LoaderStopped as stopped:
            start = max(record for record in records if record < stopped.offset)
            at = self._place(stream[:start] + b"\xff")
        except TimeoutError:

            def load_attached() -> None:
                core.restore(self._base)
                core.silence_interrupts()
                objects.load_objects(core, self._symbols, self._place(stream))

            self._watched_again(self._loader_hangs(level), load_attached, level)
        warm = self._arrive(level, world, header, at, seed)
        if warm is None:
            self._watched_again(
                Refused(
                    f"the game does not come to rest after loading level ${level:02X}"
                ),
                lambda: self._arrive(level, world, header, at, seed),
                level,
            )
        return warm, True

    def _arrive(
        self, level: int, world: int, header: bytes, at: int, seed: int
    ) -> Warm | None:
        """Enter ``level`` from the base level in ``world``, with the stream
        at ``at``, to
        :data:`SETTLE_FRAMES` after it is loaded: the machine there, stopped
        in the game's loop with the frame's work done, or ``None`` when the
        65816 does not get back to the loop."""
        core, symbols = self._core, self._symbols
        # The pointer is in the mapped ROM, which a restore leaves.
        objects.set_stream_pointer(core, symbols, level, at)
        self._enter_through_exit(
            level, world, seed, self._entries.get(level, DEFAULT_ENTRY)
        )
        core.run_frames(SETTLE_FRAMES)
        try:
            core.run_to(symbols.names[GAME_LOOP], max_frames=REST_FRAMES)
        except TimeoutError:
            return None
        state = core.snapshot()
        cgram, registers = core.dump("cgram"), _registers(core.ppu_state())
        gradient = self._gradient(header)
        # The picture's VRAM alone has its animation pinned: the state every
        # later load restores is the game's own.
        vram = tile_animation.first_frames(core, symbols)
        core.restore(state)
        return Warm(
            header,
            world,
            state,
            vram,
            cgram,
            registers,
            gradient,
            self._bg3_tilemap_loaded(header),
        )

    def _warm_key(self, level: int, world: int, header: bytes) -> tuple[Path, bytes]:
        """The file of ``level``'s warm state in ``world`` with ``header``,
        and the key it is made under: everything a game-mode load without
        the stream depends on and nothing else
        (``docs/editor/emulator-worker.md``, the warm-state files).

        The mapped image less its level data, the core and
        :data:`WARM_VERSION`; the patch set shown when there is one; the
        level, the world, the header and where it is entered; and the
        level's own sprite stream as the ROM holds it, which the entrance
        spawns from."""
        return warm_cache.warm_file(self._warm_folder, level, world), key(
            self._warm_source,
            patch_digest(self._patches),
            bytes((level, world, *self._entries.get(level, DEFAULT_ENTRY))),
            header,
            stock_sprites(self._image, self._symbols.names, level),
        )

    def _play_file(self, level: int) -> tuple[Path, bytes, bool] | None:
        """The file of the playing machine made from ``level``'s warm state
        in memory, its key, and whether one made is written; ``None`` when
        that warm state is kept in no file (``docs/editor/emulator-worker.md``,
        the warm-state files)."""
        kept = self._kept.get(level)
        if kept is None:
            return None
        world = self._warm[level].world
        return (
            warm_cache.play_file(self._warm_folder, level, world),
            warm_cache.play_key(kept[1]),
            self._keeps(level),
        )

    def keep_levels(self, levels: frozenset[int]) -> None:
        """Keep warm-state files for ``levels`` alone, the levels with a
        tab: every other file in the folder goes now, and a file is written
        from now on only for one of them. A file there is read whatever the
        set: what is kept in memory does not change."""
        self._tabbed = levels
        _say(warm_cache.prune(self._warm_folder, levels))

    def _keeps(self, level: int) -> bool:
        """Whether a file made for ``level`` is written."""
        return self._tabbed is not None and level in self._tabbed

    def _bg3_tilemap_loaded(self, header: bytes) -> bool:
        """Whether the level's load puts a BG3 tilemap in VRAM: its BG3
        tileset is 0, whose tilemap the game fills blank, or the tileset's
        row of ``DATA_bg3_tilemap_table`` names a file. A tileset past the
        table's end raises."""
        tileset = fields(header, self._header_bits)[BG3_TILESET]
        if tileset == 0:
            return True
        (file,) = struct.unpack_from(
            "<H", self._bg3_tilemaps, (tileset - 1) * BG3_TILEMAP_ROW
        )
        return file != 0

    def _gradient(self, header: bytes) -> bytes:
        """The fixed color's streams of a level whose header chooses a
        gradient, else empty. The sun levels arm the same channels for the
        sun's own band, which is not a sky."""
        if fields(header, self._header_bits)[BACKGROUND_COLOR] < GRADIENT_COLORS:
            return b""
        core = self._core
        armed = core.read("wram", HDMA_ENABLE, 1)[0] & GRADIENT_CHANNELS
        if armed != GRADIENT_CHANNELS:
            raise RuntimeError(
                f"level header chooses a gradient, and HDMA channels 1 and 2 "
                f"are not armed (!RAM_YI_Global_HDMAEnable ${armed:02X})"
            )
        return core.read("wram", GRADIENT, GRADIENT_LENGTH)


def _registers(ppu: PpuState) -> bytes:
    """The registers :class:`Registers` names, as the values the game wrote:
    the core keeps them decoded."""
    bg2, bg3 = ppu.layers[1], ppu.layers[2]
    # The core holds the fixed color as a BGR-15 word.
    red, green, blue = bgr555(ppu.fixed_color)
    return Registers(
        bgmode=ppu.bg_mode
        | ppu.mode1_bg3_priority << 3
        | sum(layer.large_tiles << (4 + n) for n, layer in enumerate(ppu.layers)),
        bg2sc=_screen(bg2),
        bg3sc=_screen(bg3),
        bg12nba=ppu.layers[0].chr_address >> 12 | bg2.chr_address >> 12 << 4,
        bg34nba=bg3.chr_address >> 12 | ppu.layers[3].chr_address >> 12 << 4,
        tm=ppu.main_screen_layers,
        ts=ppu.sub_screen_layers,
        cgwsel=ppu.color_math_clip_mode << 6
        | ppu.color_math_prevent_mode << 4
        | ppu.color_math_add_subscreen << 1
        | ppu.direct_color_mode,
        cgadsub=ppu.color_math_subtract_mode << 7
        | ppu.color_math_halve_result << 6
        | ppu.color_math_enabled,
        fixed_red=red,
        fixed_green=green,
        fixed_blue=blue,
    ).encode()


def _screen(layer: LayerConfig) -> int:
    """A layer's BGnSC: its tilemap's word address, in 1 KB words, and size."""
    return (
        layer.tilemap_address >> 8 & 0xFC
        | layer.double_width
        | layer.double_height << 1
    )


def patch_digest(patches: dict[int, bytes]) -> bytes:
    """A patch set as a key part: empty for the empty set, so what is kept
    of the built ROM keeps its key, else a digest of its offsets and bytes
    in offset order."""
    if not patches:
        return b""
    digest = hashlib.sha256()
    for offset, data in sorted(patches.items()):
        digest.update(struct.pack("<II", offset, len(data)) + data)
    return digest.digest()


def _say(text: str) -> None:
    """A line for the supervisor's log, which reads this child's stderr."""
    print(text, file=sys.stderr, flush=True)


def _cells(stamped: set[tuple[int, int]]) -> tuple[int, ...]:
    """A record's ``(screen, cell)`` pairs (:func:`objects.screen_cells`) as
    cells of the level."""
    cells = []
    for screen, cell in stamped:
        x, y = screen_cell(screen)
        cells.append(cell_index(x + cell % SCREEN_CELLS, y + cell // SCREEN_CELLS))
    return tuple(sorted(cells))
