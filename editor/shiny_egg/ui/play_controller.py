"""A test run kept off the UI thread, pumped sixty times a second.

:class:`~shiny_egg.emu.PlaySupervisor` blocks: starting its child is a second
and a half, entering a level most of one, and each pump waits for the next
picture. So :class:`PlayController` makes every call on a ``QThread`` of its
own, which also owns the pump's timer, and the UI thread draws what arrives
and says which buttons are down.

**The pump is a long poll.** The child holds each reply until a picture newer
than the last seen is drawn, so pictures arrive at the emulator's own cadence;
the timer runs at a zero interval and only lets a queued pause or entry take
its turn between round trips.

**A press does not wait for the pump.** :meth:`PlayController.set_buttons`
writes it down the pipe from the calling thread, the window's
(:meth:`~shiny_egg.emu.PlaySupervisor.hold_buttons`), and the child's reading
thread holds it as it arrives.

**It outlives the window.** :mod:`shiny_egg.ui.testing` boots it ahead of the
first run and ends it; a window that closes only idles it. With Test Level
not prepared in the background, the first run boots it and the window's close
ends it.

**A run is prepared ahead of the key.** :meth:`PlayController.prepare` has the
child go as far as keeping the run's state, so the entry asked next is a
restore. Only the newest prepare waits: an entry or a newer prepare drops the
one not yet begun.
``docs/editor/test-level.md`` is the design.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Mapping, Sequence
from typing import Protocol

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal, Slot

from shiny_egg.build import needs_build_to_show
from shiny_egg.crash import HANG, SUPERFX_RUNNING
from shiny_egg.emu import CrashError, EmulatorError, WorkerLost, log_unreported
from shiny_egg.play_request import (
    Entry,
    HeldLevel,
    Item,
    MapRun,
    Pumped,
    Read,
    RomRun,
    Run,
    TitleRun,
)
from shiny_egg.project import Project
from shiny_egg.ui.messages import failure_text
from shiny_egg.ui.test_options_dialog import options

_log = logging.getLogger(__name__)

#: How long the pump rests between round trips: not at all. Each pump waits
#: in the child for the next picture, so pacing lives there; a nonzero
#: interval here would beat against the emulator's frame period.
PUMP_INTERVAL_MS = 0

#: How often the frame-rate readout is recomputed, in seconds.
RATE_WINDOW = 0.5

#: How a run the cartridge stopped is left (:attr:`PlayController.broke`).
AT_BREAK = "at break"
HUNG = "hung"
ENDED_ENTRY = "ended entry"


class RunSupervisor(Protocol):
    """What a run needs of :class:`shiny_egg.emu.PlaySupervisor`."""

    def start(self) -> None: ...

    def enter(
        self,
        world: int,
        slot: int,
        seed: int,
        levels: tuple[HeldLevel, ...],
        start: tuple[int, int] | None = None,
        patches: Mapping[int, bytes] = ...,
        clean: bool = False,
        eggs: int = 0,
        keys: int = 0,
        no_tutorials: bool = False,
        hasty: bool = False,
    ) -> Entry: ...

    def prepare(
        self,
        world: int,
        slot: int,
        seed: int,
        levels: tuple[HeldLevel, ...],
        start: tuple[int, int] | None = None,
        patches: Mapping[int, bytes] = ...,
        clean: bool = False,
        eggs: int = 0,
        keys: int = 0,
        no_tutorials: bool = False,
        hasty: bool = False,
    ) -> Entry: ...

    def enter_map(
        self,
        world: int,
        worlds: int,
        levels: tuple[HeldLevel, ...],
        patches: Mapping[int, bytes] = ...,
        hasty: bool = False,
    ) -> Entry: ...

    def enter_title(
        self,
        world: int,
        cleared: bool = False,
        stars: int = 0,
        final_cleared: bool = False,
        levels: tuple[HeldLevel, ...] = ...,
        patches: Mapping[int, bytes] = ...,
    ) -> Entry: ...

    def power_on(
        self,
        levels: tuple[HeldLevel, ...] = ...,
        patches: Mapping[int, bytes] = ...,
    ) -> Entry: ...

    def pump(
        self,
        seen: int = 0,
        paused: bool | None = None,
        reads: Sequence[Read] = (),
        superfx: bool = False,
    ) -> Pumped: ...

    def hold_buttons(self, buttons: int) -> bool: ...

    def idle(self) -> None: ...

    def advance(self) -> None: ...

    def give(self, item: Item) -> str | None: ...

    def fill_stars(self) -> str | None: ...

    def set_invincible(self, on: bool) -> None: ...

    def set_muted(self, on: bool) -> None: ...

    def pass_break(self) -> None: ...

    def set_debugging(self, on: bool) -> None: ...

    def set_superfx_trace(self, on: bool) -> None: ...

    def close(self) -> None: ...


class PlayController(QObject):
    """One play session, its thread and its pump. Parentless: an object with
    a parent cannot be moved to another thread."""

    #: A run is up: its :class:`~shiny_egg.play_request.Entry`.
    entered = Signal(object)
    #: A new picture: pixels, width, height.
    frame = Signal(object, int, int)
    #: With each new picture, and each turn while paused, what
    #: :meth:`set_reads` asked for: the :class:`~shiny_egg.play_request.Pumped`
    #: that carries it.
    read = Signal(object)
    #: Each turn of the pump: paused, the game mode, frames presented a
    #: second, and the frames the run lagged since it began.
    status = Signal(bool, int, float, int)
    #: The project's ROM is not built from what is on disk, so no run was
    #: entered.
    stale = Signal()
    #: The child refused the run, in its own words; it and its run stay.
    refused = Signal(str)
    #: The session is over, in words: lost, or a bug. Nothing is retried.
    failed = Signal(str)
    #: A debug control did nothing, in the child's words: not in a level,
    #: Yoshi's trail full.
    declined = Signal(str)
    #: The cartridge stopped the run: its
    #: :class:`~shiny_egg.crash.CrashReport`, and how the run is left:
    #: :data:`AT_BREAK`, standing before the instruction, to be passed
    #: (:meth:`pass_break`) or idled; :data:`HUNG`, halted, to be idled;
    #: :data:`ENDED_ENTRY`, an entry it ended, which is refused as well.
    broke = Signal(object, str)

    # Requests crossed to the play thread: emitted here, their slots run
    # there, so every blocking call, the timer and this object's state stay
    # on the one thread.
    _boot_requested = Signal()
    _enter_requested = Signal(object, object, bool, bool)
    _prepare_requested = Signal()
    _paused_requested = Signal(bool)
    _idle_requested = Signal()
    _advance_requested = Signal()
    _give_requested = Signal(object)
    _stars_requested = Signal()
    _invincible_requested = Signal(bool)
    _muted_requested = Signal(bool)
    _pass_requested = Signal()

    def __init__(self, supervisor: RunSupervisor) -> None:
        super().__init__()
        self._supervisor = supervisor
        self._thread = QThread()
        self._thread.setObjectName("shiny-egg-play")
        self._timer: QTimer | None = None
        self._seen = 0
        #: The pause state the next pump carries; ``None`` once carried.
        self._paused: bool | None = None
        #: A run is up and pumped, so the child has one to pause: from its
        #: entry until it is idled, refused or the session ends.
        self._entered = False
        self._stopped = False
        #: The newest run asked to be prepared and not yet begun, written on
        #: the UI thread and taken on the play thread, under the lock.
        self._wanted: Run | None = None
        self._wanted_lock = threading.Lock()
        #: The run the child last prepared, unentered since.
        self._prepared: Run | None = None
        #: Whether the child was last told to debug: a child starts not.
        self._debugging = False
        self._superfx_trace = False
        #: What every pump reads with a new picture, set from any thread.
        self._reads: tuple[tuple[Read, ...], bool] = ((), False)
        self._rate_at = 0.0
        self._rate_from = 0
        self._fps = 0.0
        self._boot_requested.connect(self._boot)
        self._enter_requested.connect(self._enter)
        self._prepare_requested.connect(self._prepare)
        self._paused_requested.connect(self._set_paused)
        self._idle_requested.connect(self._idle)
        self._advance_requested.connect(self._advance)
        self._give_requested.connect(self._give)
        self._stars_requested.connect(self._fill_stars)
        self._invincible_requested.connect(self._set_invincible)
        self._muted_requested.connect(self._set_muted)
        self._pass_requested.connect(self._pass_break)
        # Emitted on the ending thread, so the timer is stopped from the one
        # thread it may be.
        self._thread.finished.connect(self._halt, Qt.ConnectionType.DirectConnection)
        self.moveToThread(self._thread)
        self._thread.start()

    # -- requests, from the UI thread ----------------------------------------

    def boot(self) -> None:
        """Start the child and open the ROM before any run is asked for."""
        self._boot_requested.emit()

    def enter(
        self, run: Run | MapRun | TitleRun | RomRun, check: Project | None = None
    ) -> None:
        """Enter ``run``, a level's, the world map's, the title screen's or
        the ROM's from power-on, replacing any
        run up; the answer is :attr:`entered`,
        :attr:`refused`, :attr:`failed`, or :attr:`stale` when ``check``, a
        project whose ROM is not known to be current, needs a build. A
        prepare not yet begun is dropped, so the entry waits for none."""
        with self._wanted_lock:
            self._wanted = None
        # Read here, on the UI thread, as the run's other options are.
        chosen = options()
        self._enter_requested.emit(run, check, chosen.debugging, chosen.superfx_trace)

    def prepare(self, run: Run) -> None:
        """Have the child go as far as keeping ``run``'s state and leave it
        halted, so entering ``run`` next is a restore; never while a run is
        up. Replaces a prepare not yet begun. Quiet: a refusal or a failure
        is logged, and the entry asked next meets it."""
        with self._wanted_lock:
            self._wanted = run
        self._prepare_requested.emit()

    def set_buttons(self, buttons: int) -> None:
        """Hold exactly ``buttons`` now, written from the calling thread. A
        session with no child drops it, and the next pump says why."""
        if not self._stopped:
            self._supervisor.hold_buttons(int(buttons))

    def set_paused(self, paused: bool) -> None:
        self._paused_requested.emit(bool(paused))

    def idle(self) -> None:
        """Stop pumping and pause the run with nothing held, the child and
        its kept states staying for the next run."""
        self._idle_requested.emit()

    # The debug controls: each a request of its own, taken between two
    # pumps. One the child declines is :attr:`declined`.

    def advance(self) -> None:
        """Pause the run when it runs and run one frame of it; the picture
        comes through the pump. A pause asked just before travels with the
        next pump, and the child pausing by itself makes the order moot."""
        self._advance_requested.emit()

    def give(self, item: Item) -> None:
        """One more ``item`` on Yoshi's trail."""
        self._give_requested.emit(item)

    def fill_stars(self) -> None:
        """The star counter at thirty."""
        self._stars_requested.emit()

    def set_invincible(self, on: bool) -> None:
        """Yoshi unhurt by sprites while ``on``, until the run is idled."""
        self._invincible_requested.emit(bool(on))

    def set_muted(self, on: bool) -> None:
        """The run silent while ``on``, from now and in every run entered
        after, until it is idled; asked before a run is up, it holds for
        the run entered next."""
        self._muted_requested.emit(bool(on))

    def set_reads(self, reads: Sequence[Read], superfx: bool = False) -> None:
        """Read ``reads``, and the SuperFX when ``superfx``, with every new
        picture from the next pump on, and emit them on :attr:`read`;
        nothing read for none. A tuple replaced whole, so the play thread
        reads one set or the other."""
        self._reads = (tuple(reads), superfx)

    def pass_break(self) -> None:
        """Run on from the instruction the run stands stopped before
        (:attr:`broke`),
        executing it, and pump again."""
        self._pass_requested.emit()

    def shutdown(self) -> None:
        """Stop pumping, end the thread, then close the child. A call in
        flight is waited for: a pump returns within its wait, an entry
        within its deadline."""
        self._stopped = True
        if self._thread.isRunning():
            self._thread.quit()
            self._thread.wait()
        self._supervisor.close()

    # -- on the play thread ----------------------------------------------------

    @Slot()
    def _boot(self) -> None:
        """Quiet when it fails: the run asked for next starts a child again
        and reports what it meets."""
        if self._stopped:
            return
        try:
            self._supervisor.start()
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            log_unreported(_log, error, "the play worker did not start ahead of a run")

    @Slot()
    def _prepare(self) -> None:
        """The newest prepare asked, if none has taken it and the child has
        not prepared it already. A child lost here is replaced by the next
        request, as after a failed boot."""
        with self._wanted_lock:
            run, self._wanted = self._wanted, None
        if self._stopped or run is None or run == self._prepared:
            return
        self._prepared = None
        try:
            entry = self._supervisor.prepare(
                run.world,
                run.slot,
                run.seed,
                run.levels,
                run.start,
                run.patches,
                clean=run.clean,
                eggs=run.eggs,
                keys=run.keys,
                no_tutorials=run.no_tutorials,
                hasty=run.hasty,
            )
        except Exception as error:  # noqa: BLE001 - quiet: the entry asked next meets it
            log_unreported(_log, error, "level $%02X was not prepared", run.level)
            return
        self._prepared = run
        _log.debug(
            "level $%02X prepared in %.3f s%s",
            run.level,
            entry.duration,
            ", kept already" if entry.reused else "",
        )

    @Slot(object, object, bool, bool)
    def _enter(
        self,
        run: Run | MapRun | TitleRun | RomRun,
        check: Project | None,
        debugging: bool,
        superfx_trace: bool,
    ) -> None:
        if self._stopped:
            return
        # Entering keeps another state, which may push the prepared one out.
        self._prepared = None
        try:
            if check is not None and needs_build_to_show(check):
                # A run up stays pumped until the window closing idles it.
                self.stale.emit()
                return
            if debugging != self._debugging:
                self._supervisor.set_debugging(debugging)
                self._debugging = debugging
            if superfx_trace != self._superfx_trace:
                self._supervisor.set_superfx_trace(superfx_trace)
                self._superfx_trace = superfx_trace
            if isinstance(run, RomRun):
                entry = self._supervisor.power_on(run.levels, run.patches)
            elif isinstance(run, MapRun):
                entry = self._supervisor.enter_map(
                    run.world, run.worlds, run.levels, run.patches, run.hasty
                )
            elif isinstance(run, TitleRun):
                entry = self._supervisor.enter_title(
                    run.world,
                    run.cleared,
                    run.stars,
                    run.final_cleared,
                    run.levels,
                    run.patches,
                )
            else:
                entry = self._supervisor.enter(
                    run.world,
                    run.slot,
                    run.seed,
                    run.levels,
                    run.start,
                    run.patches,
                    clean=run.clean,
                    eggs=run.eggs,
                    keys=run.keys,
                    no_tutorials=run.no_tutorials,
                    hasty=run.hasty,
                )
        except EmulatorError as error:
            if isinstance(error, WorkerLost):
                self._fail(error)
                return
            if isinstance(error, CrashError):
                self.broke.emit(error.report, ENDED_ENTRY)
            self._refused(str(error))
            return
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self._fail(error)
            return
        self._entered = True
        # A new run's pictures are numbered afresh: 0 asks for the next.
        self._seen = 0
        self._paused = None
        self.entered.emit(entry)
        self._start_timer()

    def _refused(self, message: str) -> None:
        """A refused entry may leave the run before it up and unwatched, or
        the machine halted mid-entry: either way it is paused."""
        self._stop_timer()
        if self._entered:
            self._entered = False
            try:
                self._supervisor.idle()
            except Exception as error:  # noqa: BLE001 - a thread reports everything
                self._fail(error)
                return
        self.refused.emit(message)

    @Slot(bool)
    def _set_paused(self, paused: bool) -> None:
        self._paused = paused

    @Slot()
    def _idle(self) -> None:
        """A session with no run up is left as it is: there is nothing to
        pause, and its child refuses to idle before a run."""
        if self._stopped or not self._entered:
            return
        self._entered = False
        self._stop_timer()
        try:
            self._supervisor.idle()
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self._fail(error)

    @Slot()
    def _advance(self) -> None:
        self._control(self._supervisor.advance)

    @Slot(object)
    def _give(self, item: Item) -> None:
        self._control(self._supervisor.give, item)

    @Slot()
    def _fill_stars(self) -> None:
        self._control(self._supervisor.fill_stars)

    @Slot(bool)
    def _set_invincible(self, on: bool) -> None:
        self._control(self._supervisor.set_invincible, on)

    @Slot(bool)
    def _set_muted(self, on: bool) -> None:
        """Asked of the child with or without a run up: one entered next
        starts silent."""
        if self._stopped:
            return
        try:
            self._supervisor.set_muted(on)
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self._fail(error)

    @Slot()
    def _pass_break(self) -> None:
        if self._stopped or not self._entered:
            return
        try:
            self._supervisor.pass_break()
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self._fail(error)
            return
        self._start_timer()

    def _control(self, ask, *arguments) -> None:
        """Ask a debug control of the run up, if one is; what it declined is
        said. One that arrives after the run was idled or refused finds
        nothing to act on."""
        if self._stopped or not self._entered:
            return
        try:
            declined = ask(*arguments)
        except CrashError as error:
            self._broke(error)
            return
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self._fail(error)
            return
        if declined is not None:
            self.declined.emit(declined)

    def _start_timer(self) -> None:
        if self._timer is not None:
            return
        # Made here, on the play thread, so it fires here.
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._pump)
        self._timer.start(PUMP_INTERVAL_MS)

    @Slot()
    def _pump(self) -> None:
        if self._stopped:
            return
        paused, self._paused = self._paused, None
        reads, superfx = self._reads
        try:
            pumped = self._supervisor.pump(self._seen, paused, reads, superfx)
        except CrashError as error:
            self._broke(error)
            return
        except Exception as error:  # noqa: BLE001 - a thread reports everything
            self._fail(error)
            return
        if pumped.pixels is not None:
            self._seen = pumped.sequence
            self.frame.emit(pumped.pixels, pumped.width, pumped.height)
        if pumped.reads or pumped.superfx is not None:
            self.read.emit(pumped)
        self.status.emit(
            pumped.paused, pumped.game_mode, self._rate(pumped.presented), pumped.lag
        )

    def _rate(self, presented: int) -> float:
        """Frames a second from the frames the emulator finished, identical
        pictures included: the emulator's health, not the game's lag."""
        now = time.monotonic()
        if now - self._rate_at >= RATE_WINDOW:
            if self._rate_at:
                self._fps = (presented - self._rate_from) / (now - self._rate_at)
            self._rate_at, self._rate_from = now, presented
        return self._fps

    def _broke(self, error: CrashError) -> None:
        """The cartridge stopped the run: pumped no more until it is passed
        or idled."""
        self._stop_timer()
        halted = error.report.cause in (HANG, SUPERFX_RUNNING)
        self.broke.emit(error.report, HUNG if halted else AT_BREAK)

    def _fail(self, error: Exception) -> None:
        """The session is over: pumped no further, and said once."""
        self._halt()
        self.failed.emit(failure_text(error, EmulatorError))

    def _stop_timer(self) -> None:
        if self._timer is not None:
            self._timer.stop()
            self._timer = None

    def _halt(self) -> None:
        self._stopped = True
        self._entered = False
        self._stop_timer()
