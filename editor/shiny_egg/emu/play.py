"""Playing a level, rather than drawing it: the play worker's session.

Runs in the child only: importing this loads the emulator binding.

The same ROM, the same boot and the same base level as :class:`Session`, then
the opposite ending: the held levels are placed in the free room, the tested
one is entered through an exit record at full speed with nothing painted, and
from the frame the player has control the core runs free at the console's
speed, its pictures latched for the pump and its pad held by the editor; the
test window's debug controls act on it between two frames. A world map's
run places the same and runs free from the map, unlocked.
``docs/editor/test-level.md`` is the design.
"""

from __future__ import annotations

import hashlib
import threading
import time
import zlib
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from shiny_egg.crash import HANG, RAM_EXECUTE, SUPERFX_RUNNING, SuperFX
from shiny_egg.emu.crash_reading import (
    INTERRUPTS,
    Hung,
    read_report,
    superfx_registers,
)
from shiny_egg.emu.guards import ram_guard, superfx_guards
from shiny_egg.emu.session import DEFAULT_ENTRY, Refused, Session, patch_digest
from shiny_egg.header import MODE_CAMERA_BEFORE_OBJECTS, MODE_FIELD, fields
from shiny_egg.play_request import (
    NO_ITEMS,
    Buttons,
    Entry,
    HeldLevel,
    Item,
    Loadout,
    Pumped,
    Read,
)
from shiny_egg.preview import patched
from shiny_egg.run_layout import (
    differing_runs,
    placements,
    refuse_held,
    refuse_map,
    refuse_run,
)
from yi_tools.emu import coverage, game, objects, ram
from yi_tools.emu.core import MesenCore
from yi_tools.emu.structs import CpuType, GsuState
from yi_tools.level_data import HEADER_LENGTH, LEVEL_POINTERS, POINTER_ROW

#: Seconds a pump holds its reply open for a picture not yet seen: under two
#: frame periods, so the next frame lands inside it, and short enough that a
#: paused or still screen still answers as a heartbeat.
FRAME_WAIT = 0.03
#: Playable states kept, the most recently entered: one per request that
#: changes what loads (:meth:`PlaySession._key`).
READY_STATES = 4
#: States kept at the tested level's object loader's return, the most
#: recently made: one per request that changes what loads but its start
#: (:meth:`PlaySession._loaded_key`). One is a savestate of about 110 KB.
LOADED_STATES = 2
#: Each :class:`Buttons` bit as :data:`yi_tools.emu.structs.BUTTONS` names it.
_NAMES = {bit: bit.name.lower() for bit in Buttons if bit}
#: The sprite each :class:`Item` puts on Yoshi's trail.
_ITEMS = {Item.EGG: game.GREEN_EGG, Item.KEY: game.KEY}
#: What ``CODE_GameLoop`` adds one to each time around: the run's progress.
LOOP_COUNTER = ram.wram("RAM_YI_Global_FrameCounterLo")
#: Frames finished without the loop going around before a run is taken to
#: hang: past the longest stall stock play makes, with a margin
#: (``docs/editor/test-debugging.md``).
HANG_FRAMES = 900
#: Frame boundaries in a row the SuperFX may be running at before the run is
#: taken to have it stuck: past the longest streak stock play makes, with a
#: margin (``docs/editor/test-debugging.md``).
SUPERFX_FRAMES = 60
#: Why a debug control did nothing, as the window's status bar says it.
NOT_IN_LEVEL = "not in a level"
TRAIL_FULL = "Yoshi cannot carry any more eggs or keys"
NO_SPRITE_SLOT = "too many sprites are on screen"


class PlaySession(Session):
    """A ROM booted into its base level in a core with video and, unless
    ``audio`` is off, sound; then a level entered and left running. The
    sound is heard only from a run's first frame of play until the run is
    halted for another or idled, and not while muted: opening, preparing and
    the way into a run are silent."""

    def __init__(self, audio: bool = True) -> None:
        super().__init__()
        self._audio = audio
        #: The playable states by :meth:`_key`, oldest first.
        self._kept: dict[bytes, bytes] = {}
        #: The states at the object loader's return by :meth:`_loaded_key`,
        #: oldest first.
        self._loaded: dict[bytes, bytes] = {}
        #: Whether the ROM is open: a press before then is dropped.
        self.opened = False
        self._entered = False
        self._paused = True
        #: From a run's first frame of play until it is halted for another
        #: or idled: what the debug controls act on.
        self._live = False
        #: Halted where :func:`game.to_quiet_frame_end` left the machine.
        self._quiet = False
        #: Yoshi held unhurt in every running level; read on Mesen's
        #: emulation thread.
        self._invincible = False
        #: The run kept silent, as the test window asks while it is behind
        #: another; until :meth:`idle`.
        self._muted = False
        self._buttons = Buttons.NONE
        self._buttons_lock = threading.Lock()
        # Written on Mesen's threads, read on the worker's.
        self._frame_lock = threading.Condition()
        self._latest: tuple[int, int, int, bytes] | None = None
        self._checksum = 0
        self._presented = 0
        #: The frames presented and the loop counter as the last frame of
        #: the run ended. Read together there, as the frame ends at one point
        #: of the loop's turn and a pump arrives at any.
        self._ended: tuple[int, int] | None = None
        #: The loop counter last seen, the frames presented then, and those
        #: when it last moved: the watchdog's and the lag count's marks.
        self._loop: tuple[int, int, int] | None = None
        #: Frames finished since the run began less the times the loop went
        #: around: the frames it lagged.
        self._lag = 0
        #: Frame boundaries in a row the SuperFX was running at: counted on
        #: Mesen's emulation thread.
        self._superfx_streak = 0
        #: Whether a pump reads the SuperFX, and its registers and next
        #: instruction as the last frame ended, kept then while it does.
        self._superfx_wanted = False
        self._superfx_at_frame: tuple[GsuState, int] | None = None
        #: Whether Debugging is on, and the guards it arms by cause, those
        #: a Continue passed disarmed until the next run.
        self._debugging = False
        self._guards: dict[str, list] = {}
        self._passed_guards: set[str] = set()
        #: Each held level's object stream a trial passed, by level and
        #: stream: not tried again until another patch set is shown or the
        #: ROM is opened again (:meth:`_trial`).
        self._tried: set[tuple[int, bytes]] = set()

    # -- open ------------------------------------------------------------------

    def open(self, rom: str) -> dict:
        """Load ``rom`` and reach the base level as :meth:`Session.open`
        does, from the same boot cache, in a core made silent, with the
        ROM's MSU-1 tracks beside the copy it loads; then latch pictures."""
        boot = self._open_rom(
            Path(rom), lambda: MesenCore(video=True, audio=self._audio), tracks=True
        )
        core = self._core
        # The base level is reached: a run plays the project's own numbers.
        self._write(self._own_numbers)
        self._image = patched(self._image, 0, self._own_numbers)
        self._opened = patched(self._opened, 0, self._own_numbers)
        # The seeded decorations' sites, so a run is played on the
        # cartridge's own code (:meth:`_unseed`).
        self._seeded = differing_runs(self._image, self._opened)
        table = coverage.rom_offset(self._symbols.names[LEVEL_POINTERS])
        self._rows = (
            table,
            self._image[table : table + len(self._pointers) * POINTER_ROW],
        )
        core.capture_video(self._receive, self._frame_done)
        self._tried.clear()
        self.opened = True
        return {"boot": boot}

    def show_patches(self, patches: dict[int, bytes]) -> None:
        """Show ``patches`` over the built ROM from the next run on: the run
        going keeps the ROM it was entered with, and the next lays the set
        out with its levels (:meth:`_lay_out`). A kept state stays, under a
        key that names the set it was made with (:meth:`_key`). Where a level
        is entered follows the set immediately (:meth:`Session._enter_under`),
        and every stream is tried again under it (:meth:`_trial`)."""
        if patches != self._patches:
            self._enter_under(patches)
            self._tried.clear()
        self._patches = patches

    # -- enter -----------------------------------------------------------------

    def enter(
        self,
        world: int,
        slot: int,
        seed: int,
        levels: Sequence[HeldLevel],
        start: tuple[int, int] | None,
        clean: bool,
        loadout: Loadout,
    ) -> Entry:
        """Enter ``levels[0]`` and leave it running. Every one of ``levels``
        is placed in the free room with its row of the pointer table pointed
        at it, so an exit to one of them loads it as held. The tested level
        is entered through an exit record at ``start``, or where the canvas's
        load enters it; its decorations are drawn from ``seed``; it
        starts with ``loadout``; the level plays in world-map slot ``slot``,
        the stage the picker shows it under (``StageMap.slot_of``).

        The cartridge's own code runs the run: the seeded decorations are put
        back once the tested level is loaded, so a level reached through an
        exit draws its own, and play's random numbers are the beam's. A run
        that is not ``clean`` takes two short cuts on the way in
        (:meth:`_reach_play`)."""
        began = time.perf_counter()
        reused = self._ready(
            world,
            slot,
            seed,
            levels,
            start,
            clean,
            loadout,
        )
        return self._go(began, reused)

    def enter_map(
        self,
        world: int,
        worlds: int,
        levels: Sequence[HeldLevel],
        hasty: bool = False,
        items: tuple[int, ...] = NO_ITEMS,
    ) -> Entry:
        """Open the world map on ``world`` with worlds 1 to ``worlds``
        unlocked, eggs thrown Hasty when ``hasty`` and the pause screen
        holding ``items`` (:func:`game.enter_map`), and leave it running: a
        level chosen on it plays with them. ``levels`` are laid out and tried
        as an entry's are, so a level chosen on the map loads as held; the
        seeded decorations are not installed, so each level draws its own, as
        the game does."""
        began = time.perf_counter()
        self._stop()
        refuse_map(
            world,
            worlds,
            levels,
            self._pointers,
            self._properties,
            self._room,
            items,
        )
        self._hurry()
        self._lay_out(levels, seeded=False)
        for held in levels:
            self._trial(held)
        self._core.restore(self._base)
        game.enter_map(self._core, world, worlds, hasty, items)
        return self._go(began, False)

    def power_on(self, levels: Sequence[HeldLevel] = ()) -> Entry:
        """Run the built ROM from power-on with the patch set shown and
        ``levels`` laid out and tried as a world map's run lays them out, and
        leave it running: the cartridge as the build made it, but for the
        levels held. The next run lays its own ROM out again
        (:meth:`_lay_out`)."""
        began = time.perf_counter()
        self._stop()
        refuse_held(levels, self._pointers, self._properties, self._room)
        self._from_power_on(levels)
        return self._go(began, False)

    def enter_title(
        self,
        world: int,
        cleared: bool = False,
        stars: int = 0,
        final_cleared: bool = False,
        levels: Sequence[HeldLevel] = (),
    ) -> Entry:
        """Play World ``world``'s title, or with ``cleared`` the island after
        World ``world`` is cleared (:func:`game.enter_title`), and leave it
        running: Start leads to the file menu and a file's map. ``levels``
        are laid out as :meth:`power_on` lays them out, so a level played
        after loads as held.

        The way in starts from the intro cutscene, reached from power-on:
        only there is the title's song in the sound CPU's memory, which the
        base level's music has replaced."""
        began = time.perf_counter()
        self._stop()
        try:
            game.title_route(world, cleared, stars, final_cleared)
        except ValueError as error:
            raise Refused(str(error)) from None
        refuse_held(levels, self._pointers, self._properties, self._room)
        self._from_power_on(levels)
        game.boot(self._core)
        game.enter_title(self._core, world, cleared, stars, final_cleared)
        return self._go(began, False)

    def _from_power_on(self, levels: Sequence[HeldLevel]) -> None:
        """The built ROM with the patch set shown and ``levels`` laid out
        and tried, the machine at power-on, at maximum speed."""
        core = self._core
        core.write("rom", 0, self._image)
        self._shown = {}
        self._hurry()
        self._lay_out(levels, seeded=False)
        for held in levels:
            self._trial(held)
        core.restore(self._power_on)

    def _stop(self) -> None:
        """Halt the run, release the pad and silence the sound: done before
        anything can refuse, so a refused run leaves none running unwatched,
        and nothing run after it is heard until a run is reached."""
        self.set_paused(True)
        self._live = self._quiet = False
        self.set_buttons(Buttons.NONE)
        self._core.set_sound(False)

    def _hurry(self) -> None:
        """The speed lifted, for the way in."""
        self._core.set_maximum_speed(True)

    def _go(self, began: float, reused: bool) -> Entry:
        """The run reached: the console's speed, the sound up unless muted,
        run free."""
        self._entered = True
        core = self._core
        mode = game.game_mode(core)
        core.set_maximum_speed(False)
        core.set_sound(not self._muted)
        self._paused = False
        self._live = True
        self._ended = self._loop = None
        self._lag = 0
        self._superfx_streak = 0
        for cause in self._passed_guards:
            core.stand(cause, self._guards[cause])
        self._passed_guards.clear()
        core.reset_access_counters()
        if core.keeps_trace(CpuType.GSU):
            core.clear_trace()
        core.run_free()
        return Entry(time.perf_counter() - began, reused, mode)

    def prepare(
        self,
        world: int,
        slot: int,
        seed: int,
        levels: Sequence[HeldLevel],
        start: tuple[int, int] | None,
        clean: bool,
        loadout: Loadout,
    ) -> Entry:
        """Do what :meth:`enter` does up to keeping the state the run starts
        from, and leave the machine halted, the pad released and the sound
        off: the same run entered next is a restore. ``reused`` says the
        state was kept already."""
        began = time.perf_counter()
        reused = self._ready(
            world,
            slot,
            seed,
            levels,
            start,
            clean,
            loadout,
        )
        return Entry(time.perf_counter() - began, reused, game.game_mode(self._core))

    def _ready(
        self,
        world: int,
        slot: int,
        seed: int,
        levels: Sequence[HeldLevel],
        start: tuple[int, int] | None,
        clean: bool,
        loadout: Loadout,
    ) -> bool:
        """Halt, lay the held levels out and reach the run's first frame of
        play at maximum speed, by a kept state or by entering; keep the state
        there. Whether it was kept already."""
        self._stop()
        refuse_run(
            world,
            levels,
            start,
            self._pointers,
            self._properties,
            self._room,
            loadout.eggs,
            loadout.keys,
            loadout.items,
        )
        key = self._key(
            world,
            slot,
            seed,
            levels,
            start,
            clean,
            loadout,
        )
        core = self._core
        self._hurry()
        self._lay_out(levels)
        kept = self._kept.pop(key, None)
        reused = kept is not None
        if reused:
            core.restore(kept)
            self._unseed()
        else:
            entry = (
                (*start, 0)
                if start
                else self._entries.get(levels[0].level, DEFAULT_ENTRY)
            )
            kept = self._reach_play(
                world,
                slot,
                seed,
                levels,
                entry,
                clean,
                loadout,
            )
        _keep(self._kept, key, kept, READY_STATES)
        return reused

    def _reach_play(
        self,
        world: int,
        slot: int,
        seed: int,
        levels: Sequence[HeldLevel],
        entry: tuple[int, int, int],
        clean: bool,
        loadout: Loadout,
    ) -> bytes:
        """Enter ``levels[0]`` at ``entry`` (X, Y, arrival state) to its first
        frame of play, starting with ``loadout``; the state there.

        The machine at the object loader's return is kept apart from the
        start and the loadout (:meth:`_loaded_key`), and the player's
        position and the loadout (:func:`game.run_writes`) written for this
        run whether the state was kept or just made: up to there the start
        has touched nothing else, the level's player setup reads the
        inventory after the loader, and only play reads the rest of the
        loadout. A level whose mode
        places the camera first (``docs/yi/level-canvas.md``) keeps its state
        by the start, and the position its load left is not written over. A
        run not ``clean`` loads the objects on the 65816 alone and writes the result in
        (:func:`objects.load_in_place`), and ends the arrival's iris immediately
        (:func:`game.end_iris`); its load is its tested level's trial."""
        level = levels[0].level
        x, y, state = entry
        for held in levels if clean else levels[1:]:
            self._trial(held)
        core = self._core
        loaded_key = self._loaded_key(world, slot, seed, levels, entry, clean)
        loaded = self._loaded.pop(loaded_key, None)
        try:
            if loaded is None:
                loaded = self._load(level, world, slot, seed, entry, clean)
            else:
                core.restore(loaded)
            _keep(self._loaded, loaded_key, loaded, LOADED_STATES)
            writes = game.run_writes(
                loadout.eggs,
                loadout.keys,
                loadout.no_tutorials,
                loadout.hasty,
                loadout.items,
            )
            game.run_out(game.taking(core, writes))
            if not self._start_bound(levels):
                game.place_player(core, x, y)
            game.wait_for_mode(core, game.MODE_LEVEL_LOADED, game.LEVEL_FRAMES)
            self._unseed()
            if not clean:
                game.end_iris(core)
            game.wait_for_mode(core, game.MODE_RUN_LEVEL, game.LEVEL_FRAMES)
        except TimeoutError:
            raise Refused(
                f"the game does not reach play in level ${level:02X} entered at "
                f"({x}, {y})"
            ) from None
        return core.snapshot()

    def _load(
        self,
        level: int,
        world: int,
        slot: int,
        seed: int,
        entry: tuple[int, int, int],
        clean: bool,
    ) -> bytes:
        """From the base level in ``world``, decorations drawn from ``seed``,
        world-map slot ``slot`` made the current one, take the exit at
        ``entry`` to ``level`` and stop where its object loader returns, by
        the cartridge's own run when ``clean``, else by the loader on the
        65816 alone; the state there. A stream that loader stops on is
        refused as a trial refuses it."""
        core = self._core
        self._leave_base(world, seed)
        game.set_slot(core, slot)
        back = game.exit_to_object_loader(core, self._symbols, level, *entry)
        if clean:
            core.run_to(back, max_frames=game.LEVEL_FRAMES)
        else:
            try:
                objects.load_in_place(core, self._symbols)
            except objects.LoaderStopped as stopped:
                raise self._hangs_at(level, stopped) from None
            except TimeoutError:
                raise self._loader_hangs(level) from None
        return core.snapshot()

    def _key(
        self,
        world: int,
        slot: int,
        seed: int,
        levels: Sequence[HeldLevel],
        start: tuple[int, int] | None,
        clean: bool,
        loadout: Loadout,
    ) -> bytes:
        """Everything that changes what loads, the patch set shown with it,
        whether the run is clean, and what it starts with: a kept state under
        this key is this run already entered."""
        return self._digest_of(
            (
                "ready",
                world,
                slot,
                seed,
                start,
                clean,
                loadout,
            ),
            levels,
        )

    def _loaded_key(
        self,
        world: int,
        slot: int,
        seed: int,
        levels: Sequence[HeldLevel],
        entry: tuple[int, int, int],
        clean: bool,
    ) -> bytes:
        """:meth:`_key` with the arrival state, and without the start's X and
        Y unless the tested level's mode places the camera from them before
        its objects are loaded: a state kept under this key is the run's
        object load done."""
        x, y, state = entry
        if not self._start_bound(levels):
            x = y = None
        return self._digest_of(
            ("loaded", world, slot, seed, x, y, state, clean), levels
        )

    def _start_bound(self, levels: Sequence[HeldLevel]) -> bool:
        """Whether the tested level's load reads the start before its
        objects are loaded, so the machine at the loader's return is that
        start's alone."""
        mode = fields(levels[0].objects[:HEADER_LENGTH], self._header_bits)[MODE_FIELD]
        return mode == MODE_CAMERA_BEFORE_OBJECTS

    def _digest_of(self, asked: tuple, levels: Sequence[HeldLevel]) -> bytes:
        digest = hashlib.sha256(repr(asked).encode())
        digest.update(patch_digest(self._patches))
        for held in levels:
            for part in (held.level.to_bytes(2, "little"), held.objects, held.sprites):
                digest.update(len(part).to_bytes(4, "little") + part)
        return digest.digest()

    def _lay_out(self, levels: Sequence[HeldLevel], seeded: bool = True) -> None:
        """The mapped ROM as a run's load reads it: the patch set shown, the
        seeded decorations installed when ``seeded`` and the cartridge's own
        code otherwise, every row of the pointer table the ROM's own but the
        held levels', and theirs at their streams in the free room."""
        core = self._core
        self._show()
        for at, stock, code in self._seeded:
            core.write("rom", at, code if seeded else stock)
        table, rows = self._rows
        core.write("rom", table, rows)
        for placed in placements(levels, self._free):
            core.write("rom", placed.objects_at, placed.objects)
            core.write("rom", placed.sprites_at, placed.sprites)
            objects.set_stream_pointer(
                core,
                self._symbols,
                placed.level,
                coverage.bus_address(placed.objects_at),
            )
            objects.set_sprite_pointer(
                core,
                self._symbols,
                placed.level,
                coverage.bus_address(placed.sprites_at),
            )

    def _trial(self, held: HeldLevel) -> None:
        """Refuse a held object stream the cartridge would hang on, by the
        loader alone from the base level (``objects.load_objects``): one that
        leaves the grid or uses up the level's screen pages. A stream that
        passed is remembered and not tried again (:attr:`_tried`); one
        refused is tried each time."""
        tried = (held.level, held.objects)
        if tried in self._tried:
            return
        core = self._core
        core.restore(self._base)
        core.silence_interrupts()
        pointer = objects.stream_pointer(core, self._symbols, held.level)
        try:
            objects.load_objects(core, self._symbols, pointer, cpu_only=True)
        except objects.LoaderStopped as stopped:
            raise self._hangs_at(held.level, stopped) from None
        except TimeoutError:
            raise self._loader_hangs(held.level) from None
        self._tried.add(tried)

    @staticmethod
    def _hangs_at(level: int, stopped: objects.LoaderStopped) -> Refused:
        """The refusal of a stream the loader stops on."""
        return Refused(f"level ${level:02X}: {stopped}, and the cartridge hangs there")

    def _unseed(self) -> None:
        """Put back the code the seeded decorations replaced."""
        for at, stock, _ in self._seeded:
            self._core.write("rom", at, stock)

    # -- the run ---------------------------------------------------------------

    def _running(self) -> None:
        if not self._entered:
            raise Refused("no level has been entered")

    def pump(
        self,
        seen: int,
        paused: bool | None,
        reads: Sequence[Read] = (),
        superfx: bool = False,
    ) -> Pumped:
        """The pause state in, when given; then the next picture newer than
        ``seen``, waited for up to :data:`FRAME_WAIT`, with ``reads`` read
        as it shows and the SuperFX when ``superfx``, or a heartbeat without
        one. Paused, a heartbeat reads them too, as the machine stands."""
        self._running()
        self._superfx_wanted = superfx
        # A run stopped before a BRK answers nothing until it is passed or
        # idled (docs/editor/test-debugging.md).
        self._core.raise_at_break()
        if paused is not None:
            self.set_paused(paused)
        self._watch()
        deadline = time.monotonic() + FRAME_WAIT
        with self._frame_lock:
            while self._latest is None or self._latest[0] == seen:
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                self._frame_lock.wait(left)
            latest, presented = self._latest, self._presented
        status = (presented, self._paused, game.game_mode(self._core))
        lag = max(0, self._lag)
        fresh = latest is not None and latest[0] != seen
        if not (fresh or self._paused):
            return Pumped(seen if latest is None else latest[0], *status, lag=lag)
        read = tuple(self._ram(*where) for where in reads)
        registers = self._superfx() if superfx else None
        if not fresh:
            return Pumped(seen, *status, lag=lag, reads=read, superfx=registers)
        return Pumped(
            latest[0], *status, *latest[1:], lag=lag, reads=read, superfx=registers
        )

    def _ram(self, memory: str, offset: int, length: int) -> bytes:
        """``length`` bytes of ``memory`` from ``offset``, as the bus has
        them: past the SuperFX RAM's size the RAM again."""
        size = self._core.memory_size(memory)
        found = b""
        while len(found) < length:
            at = (offset + len(found)) % size
            found += self._core.read(memory, at, min(length - len(found), size - at))
        return found

    def _superfx(self) -> SuperFX:
        """The SuperFX as the machine stands when paused, else as the last
        frame ended; as it stands when no frame has ended since it was
        asked for."""
        kept = self._superfx_at_frame
        if self._paused or kept is None:
            core = self._core
            kept = core.gsu_state(), core.instruction_address(CpuType.GSU)
        return superfx_registers(*kept)

    def set_paused(self, paused: bool) -> None:
        if paused == self._paused:
            return
        self._paused = paused
        if paused:
            self._core.halt()
        else:
            self._quiet = False
            self._core.run_free()

    def pass_break(self) -> None:
        """Run on from the ``BRK``, ``COP``, ``WDM`` or ``STP`` the run
        stands stopped at, executing it: the cartridge's own vector takes it
        from there. From a guard's stop, that guard stays disarmed until the
        next run, as the next instruction would most often stop it again."""
        self._running()
        stopped = self._core.break_state()
        if stopped is not None and stopped[1] in self._guards:
            self._core.unstand(stopped[1])
            self._passed_guards.add(stopped[1])
        self._paused = self._quiet = False
        self._loop = None
        self._superfx_streak = 0
        self._core.run_free()

    def set_debugging(self, on: bool) -> None:
        """Stop before every ``BRK``, ``COP``, ``WDM`` and ``STP``, and arm
        the guards (:mod:`shiny_egg.emu.guards`), while ``on``; off, nothing
        that costs is armed."""
        core = self._core
        if on == self._debugging:
            return
        self._debugging = on
        if not on:
            for cause in core.standing:
                core.unstand(cause)
            self._passed_guards.clear()
            core.stop_watching_breaks()
            return
        if not self._guards:
            self._guards = {
                **superfx_guards(self._passes[1], core.memory_size("gsuram")),
                RAM_EXECUTE: ram_guard(self._symbols),
            }
        core.watch_for_breaks()
        for cause, breakpoints in self._guards.items():
            core.stand(cause, breakpoints)

    def set_superfx_trace(self, on: bool) -> None:
        """Keep the SuperFX's last instructions for every report while
        ``on``; off, nothing that costs is kept."""
        self._core.keep_trace(CpuType.GSU, on)

    def _watch(self) -> None:
        """Count the frames finished since the last turn in which the game's
        loop did not go around, and halt the run as hung, raising
        :class:`Hung`, once it has not for :data:`HANG_FRAMES`, or once the
        SuperFX has been running at :data:`SUPERFX_FRAMES` frame boundaries
        in a row. Read once a frame, without the debugger flag: free."""
        core = self._core
        with self._frame_lock:
            ended = self._ended
        if ended is None:
            return
        presented, counter = ended
        if self._loop is None:
            self._loop = (counter, presented, presented)
            return
        last, seen, moved = self._loop
        ran = presented - seen
        went = (counter - last) & 0xFFFF
        self._lag += ran - went
        if went:
            moved = presented
        self._loop = (counter, presented, moved)
        stalled = presented - moved
        if self._paused:
            return
        if self._superfx_streak >= SUPERFX_FRAMES:
            self._halt_watched()
            self._out_of_interrupt()
            raise Hung(
                read_report(
                    core, core.cpu_state(), SUPERFX_RUNNING, self._superfx_streak
                )
            )
        if stalled < HANG_FRAMES:
            return
        self._halt_watched()
        self._out_of_interrupt()
        raise Hung(read_report(core, core.cpu_state(), HANG, stalled))

    def _halt_watched(self) -> None:
        self._core.halt()
        self._paused = True
        self._loop = None

    def _out_of_interrupt(self) -> None:
        """From a halt inside an interrupt, run to where the outermost one
        returns: the code that hangs, which the interrupt only cut into. A
        handler that does not return within a frame is where it hangs."""
        core = self._core
        taken = [frame for frame in core.call_stack() if frame.flags in INTERRUPTS]
        if not taken:
            return
        try:
            core.run_to(taken[0].return_address, max_frames=1)
        except TimeoutError:
            pass

    # -- the debug controls ------------------------------------------------------

    def advance(self) -> None:
        """Pause when running, then run one frame with what the pad holds:
        after a pause the rest of the frame it stopped in, then a whole frame
        each time. Its picture is latched and counted as a running frame's,
        and the sound plays it."""
        self._running()
        self.set_paused(True)
        self._core.run_frames(1)
        self._quiet = not self._core.gsu_state().sfr.running

    def give(self, item: Item) -> str | None:
        """One more ``item`` on Yoshi's trail where he stands
        (:func:`game.give`); why not, or ``None``."""
        self._running()
        with self._between_frames() as in_level:
            if not in_level:
                return NOT_IN_LEVEL
            if len(game.trail(self._core)) >= game.INVENTORY_SLOTS:
                return TRAIL_FULL
            if not game.give(self._core, self._symbols, _ITEMS[item]):
                return NO_SPRITE_SLOT
        return None

    def fill_stars(self) -> str | None:
        """The star counter at thirty (:func:`game.fill_stars`); why not,
        or ``None``."""
        self._running()
        with self._between_frames() as in_level:
            if not in_level:
                return NOT_IN_LEVEL
            game.fill_stars(self._core)
        return None

    def set_invincible(self, on: bool) -> None:
        """Hold Yoshi unhurt at the end of every frame of a running level
        while ``on`` (:func:`game.hold_invincible`): this run, the next ones
        and the levels an exit reaches, until :meth:`idle`. Never in a state
        kept or prepared, which are made before a run goes."""
        self._invincible = on

    def set_muted(self, on: bool) -> None:
        """Keep the sound off while ``on``: immediately in a run that sounds
        (:meth:`_go`), and in every run entered after, until :meth:`idle`.
        Called on the serving thread while Mesen's may run the machine free,
        as Mesen's own front end sets the sound from its window's."""
        self._muted = on
        if self._live:
            self._core.set_sound(not on)

    @contextmanager
    def _between_frames(self) -> Iterator[bool]:
        """The machine halted at a quiet frame's end for the block, which is
        told whether the game is in a running level; then running again if
        it was. The serving thread asks this while Mesen's runs the machine
        free; nothing else on the serving thread runs meanwhile, and a press
        the reading thread applies only changes what the pad holds."""
        core = self._core
        running = not self._paused
        # Paused off a level, nothing moves for a control declined.
        if running or (not self._quiet and self._in_level()):
            game.to_quiet_frame_end(core)
        try:
            yield self._in_level()
        finally:
            if running:
                core.run_free()
            else:
                self._quiet = True

    def _in_level(self) -> bool:
        """Whether a run goes and its game is in a running level."""
        return self._live and game.game_mode(self._core) == game.MODE_RUN_LEVEL

    def set_buttons(self, buttons: int) -> None:
        """Hold exactly ``buttons`` from now on. Called from the worker's
        reading thread as a press is read."""
        held = Buttons(buttons)
        with self._buttons_lock:
            if held == self._buttons:
                return
            self._buttons = held
            self._core.set_buttons(
                *(name for bit, name in _NAMES.items() if held & bit)
            )

    def peek(self, memory: str, offset: int, length: int) -> bytes:
        """Memory as the run has it now, read without stopping it."""
        self._running()
        return self._core.read(memory, offset, length)

    def idle(self) -> None:
        """Halt with nothing held and the sound off, Yoshi no longer held
        unhurt and the sound no longer muted; the session and its kept
        states stay."""
        self._running()
        self._stop()
        self._invincible = False
        self._muted = False

    # -- pictures --------------------------------------------------------------

    def _receive(self, width: int, height: int, pixels: bytes) -> None:
        """Latch a picture, on Mesen's render thread. A picture the same as
        the last is not a new one."""
        checksum = zlib.crc32(pixels)
        with self._frame_lock:
            if self._latest is not None and checksum == self._checksum:
                return
            self._checksum = checksum
            sequence = 1 if self._latest is None else self._latest[0] + 1
            self._latest = (sequence, width, height, pixels)
            self._frame_lock.notify_all()

    def _frame_done(self) -> None:
        """Count a finished frame and whether the SuperFX runs across it,
        keep the loop counter there, and the SuperFX while a pump asks for
        it, and hold Yoshi unhurt for the next when asked, on Mesen's
        emulation thread."""
        counter = self._core.read_word("wram", LOOP_COUNTER)
        with self._frame_lock:
            self._presented += 1
            self._ended = (self._presented, counter)
        gsu = self._core.gsu_state()
        if gsu.sfr.running:
            self._superfx_streak += 1
        else:
            self._superfx_streak = 0
        if self._superfx_wanted:
            self._superfx_at_frame = (
                gsu,
                self._core.instruction_address(CpuType.GSU),
            )
        else:
            self._superfx_at_frame = None
        if self._invincible and self._in_level():
            game.hold_invincible(self._core)


def _keep(kept: dict[bytes, bytes], key: bytes, state: bytes, most: int) -> None:
    """Keep ``state`` under ``key`` as the newest, and only the ``most``
    newest."""
    kept[key] = state
    while len(kept) > most:
        del kept[next(iter(kept))]
