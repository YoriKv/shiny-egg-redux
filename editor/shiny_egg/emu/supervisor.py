"""The editor's side of the emulator worker: start it, ask it, outlive it.

The worker is a child process because the emulator core is native code: a
fault in it ends the child, and the editor starts another. A request has a
deadline, so a child that stops answering is ended the same way. Either is
followed by one restart and one retry of the request; a second failure is
raised, saying how each child ended and what it last wrote to stderr.

Nothing here imports the core or ``ctypes``.
"""

from __future__ import annotations

import logging
import signal
import subprocess
import sys
import threading
from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Self

from shiny_egg.crash import CrashReport, named_from
from shiny_egg.emu import protocol
from shiny_egg.level_snapshot import LevelSnapshot, LevelTables
from shiny_egg.sprite_art import SpriteArt

_log = logging.getLogger(__name__)

#: Seconds a child may take to open a ROM: it boots the game into a level.
OPEN_DEADLINE = 120.0
#: Seconds a child may take to load a level.
LOAD_DEADLINE = 60.0
#: Seconds a child may take to draw a part of a level's sprites: a game-mode
#: load, the fade-in to play, the stamp, and each record not yet cached.
SPRITE_DEADLINE = 60.0
#: Seconds a child gets to exit once its input is closed.
CLOSE_GRACE = 2.0
#: Lines of the child's stderr kept for the error that reports its death.
STDERR_TAIL = 20

#: Windows reports a native fault as its NTSTATUS, not as a signal.
_WINDOWS_FAULTS = {
    0xC0000005: "access violation",
    0xC000001D: "illegal instruction",
    0xC0000094: "integer divide by zero",
    0xC00000FD: "stack overflow",
    0xC0000374: "heap corruption",
    0xC0000409: "stack buffer overrun",
}


class EmulatorError(RuntimeError):
    """The worker answered that it cannot do what was asked: the message is
    its own, and it is still running."""


class CrashError(EmulatorError):
    """The cartridge stopped the request: it reached a ``BRK``, ``COP``,
    ``WDM`` or ``STP`` with the break armed, or its game loop hung. The
    worker is still running. :attr:`report` says where and how."""

    def __init__(self, message: str, report: CrashReport) -> None:
        super().__init__(message)
        self.report = report


class UndrawnError(EmulatorError):
    """The level asked for is in a level mode the worker does not draw,
    :attr:`mode`. :attr:`tables` are the ROM's tables its files are read
    by, which open it with no picture. The worker is still running."""

    def __init__(self, message: str, mode: int, tables: LevelTables) -> None:
        super().__init__(message)
        self.mode = mode
        self.tables = tables


class WorkerLost(EmulatorError):
    """The worker died or hung, was restarted, and did so again on the same
    request."""


class Lost(Exception):
    """One child ended during a request; the message says how."""


def log_unreported(
    log: logging.Logger, error: Exception, what: str, *args: object
) -> None:
    """Log a failure no one is told of, ``what`` formatted with ``args``. A
    worker's refusal is an answer: one line with its reason. Anything else,
    a lost worker or a bug, keeps its trace."""
    if isinstance(error, EmulatorError) and not isinstance(error, WorkerLost):
        log.info(f"{what}: %s", *args, error)
    else:
        log.warning(what, *args, exc_info=error)


def describe_exit(code: int) -> str:
    """An exit status in words: the signal or the fault by name."""
    if code < 0:
        try:
            return f"killed by {signal.Signals(-code).name}"
        except ValueError:
            return f"killed by signal {-code}"
    code &= 0xFFFFFFFF
    if code in _WINDOWS_FAULTS:
        return f"{_WINDOWS_FAULTS[code]} (0x{code:08X})"
    if code >= 0xC0000000:
        return f"native fault 0x{code:08X}"
    return f"exit code {code}"


def worker_command() -> list[str]:
    """How this program starts as the worker: a frozen build is its own
    interpreter."""
    if getattr(sys, "frozen", False):
        return [sys.executable, protocol.WORKER_FLAG]
    return [sys.executable, "-m", "shiny_egg", protocol.WORKER_FLAG]


class Child:
    """One worker process, its pipes, and the tail of its stderr."""

    def __init__(self, command: Sequence[str]) -> None:
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.tail: deque[str] = deque(maxlen=STDERR_TAIL)
        #: Held over each write down the child's input: a request with no
        #: reply is written from another thread than the one asking.
        self.write_lock = threading.Lock()
        self._drain = threading.Thread(target=self._read_stderr, daemon=True)
        self._drain.start()

    def _read_stderr(self) -> None:
        # Drained as it comes: a child blocked on a full stderr pipe would
        # look hung.
        for line in self.process.stderr:
            text = line.decode(errors="replace").rstrip()
            self.tail.append(text)
            _log.debug("emulator worker: %s", text)

    def exchange(
        self, header: dict[str, Any], blobs: list[bytes], deadline: float
    ) -> tuple[dict[str, Any], list[bytes]]:
        """Send one request and wait for its reply. Raises :class:`Lost`,
        with the child stopped, when it dies or the deadline passes."""
        answer: list[Any] = []

        def talk() -> None:
            try:
                with self.write_lock:
                    protocol.write_message(self.process.stdin, header, blobs)
                answer.append(protocol.read_message(self.process.stdout))
            except (protocol.ProtocolError, OSError, ValueError) as error:
                answer.append(error)

        # On a thread, because a pipe has no portable timeout. Killing the
        # child ends the thread's read.
        thread = threading.Thread(target=talk, daemon=True)
        thread.start()
        thread.join(deadline)
        if thread.is_alive():
            self.stop()
            thread.join()
            raise Lost(
                f"it did not answer within {deadline:g} s and was stopped" + self.said()
            )
        if isinstance(answer[0], Exception):
            raise Lost(f"{answer[0]}; {self.stop()}{self.said()}")
        return answer[0]

    def close(self) -> None:
        """Let the child end by itself: closing its input ends its loop."""
        try:
            self.process.stdin.close()
            self.process.wait(CLOSE_GRACE)
        except (OSError, subprocess.TimeoutExpired):
            pass
        self.stop()

    def said(self) -> str:
        """The end of the child's stderr, as the tail of a sentence."""
        return f"; its stderr ended: {' | '.join(self.tail)}" if self.tail else ""

    def stop(self) -> str:
        """End the child if it is running; return how it ended. Killed before
        its pipes are closed: a thread blocked reading one holds its lock."""
        if self.process.poll() is None:
            self.process.kill()
        code = self.process.wait()
        self._drain.join(CLOSE_GRACE)
        for pipe in (self.process.stdin, self.process.stdout, self.process.stderr):
            try:
                pipe.close()
            except OSError:
                pass
        return describe_exit(code)


class Supervisor:
    """What both workers' supervisors share: a child with one ROM open,
    started on :meth:`start` or on the first request, one request at a time.
    Each kind says how it has a child running (``_running``) and how it asks
    (``_ask``): they differ on purpose."""

    #: The worker, as an error names it.
    noun = "worker"

    def __init__(
        self, rom: Path, open_deadline: float, command: Sequence[str] | None
    ) -> None:
        self.rom = Path(rom)
        self.open_deadline = open_deadline
        self._command = list(command) if command else worker_command()
        self._child: Child | None = None
        self._lock = threading.Lock()
        #: How the running child reached its base level, as it said: from its
        #: boot cache, or booted and why.
        self.boot: str | None = None
        #: The child last told of a patch set, and the set it shows: a child
        #: not told shows none.
        self._worn: tuple[Child | None, protocol.PatchItems] = (None, ())

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def start(self) -> None:
        """Start the child and open the ROM now, so that the first request
        does not wait for either. Does nothing when a child is running."""
        with self._lock:
            try:
                self._running()
            except Lost as lost:
                raise WorkerLost(
                    f"the {self.noun} was lost opening {self.rom}: {lost}"
                ) from None

    def close(self) -> None:
        with self._lock:
            if self._child is not None:
                self._child.close()
                self._child = None

    def _running(self) -> None:
        raise NotImplementedError

    def _wear(self, patches: Mapping[int, bytes], deadline: float) -> None:
        """Have the running child show ``patches`` over its ROM, telling it
        only when that is not the set it shows: a set goes down the pipe once
        per change and once per child, not with every request."""
        wanted = protocol.patch_items(patches)
        child, worn = self._worn
        if child is not self._child:
            worn = ()
        if wanted != worn:
            self._answer(protocol.ShowPatches(wanted), deadline)
        self._worn = (self._child, wanted)

    def _answer(
        self, request: protocol.Request, deadline: float
    ) -> tuple[dict, list[bytes]]:
        try:
            header, blobs = self._child.exchange(
                *protocol.encode_request(request), deadline
            )
        except Lost:
            self._child = None
            raise
        if not header["ok"]:
            if isinstance(request, protocol.Open):
                # A child with no ROM open serves nothing: the next request
                # starts another and opens again.
                self._child.close()
                self._child = None
            report = protocol.decode_crash(header)
            if report is not None:
                raise CrashError(
                    header["error"], self._named(report, protocol.describe(request))
                )
            undrawn = protocol.decode_not_drawn(header, blobs)
            if undrawn is not None:
                raise UndrawnError(header["error"], *undrawn)
            raise EmulatorError(header["error"])
        return header, blobs

    def _named(self, report: CrashReport, during: str) -> CrashReport:
        """``report`` with its label from the ROM's symbol files, and
        ``during`` when the worker said nothing more exact."""
        return named_from(report if report.during else report.about(during), self.rom)


class EmulatorSupervisor(Supervisor):
    """A worker with one ROM open, restarted when it dies or hangs: a second
    failure on the same request is raised."""

    noun = "emulator worker"

    def __init__(
        self,
        rom: Path,
        *,
        open_deadline: float = OPEN_DEADLINE,
        load_deadline: float = LOAD_DEADLINE,
        sprite_deadline: float = SPRITE_DEADLINE,
        command: Sequence[str] | None = None,
    ) -> None:
        super().__init__(rom, open_deadline, command)
        self.load_deadline = load_deadline
        self.sprite_deadline = sprite_deadline
        #: What the running child took from its art cache, as it said.
        self.arts: str | None = None
        #: The player standing at a level's start, as the running child drew
        #: him (``shiny_egg.emu.player``), and the patch set he is drawn
        #: under: the empty set from the open, another from
        #: :meth:`draw_player`.
        self.player: SpriteArt | None = None
        self.player_patches: protocol.PatchItems = ()
        #: The levels whose warm-state files the child is to keep, ``None``
        #: until :meth:`keep_levels` is first called; and the child last told
        #: of a set, and the set it was told.
        self._keep: tuple[int, ...] | None = None
        self._kept: tuple[Child | None, tuple[int, ...] | None] = (None, None)

    def keep_levels(self, levels: Iterable[int]) -> None:
        """Have the child keep warm-state files for ``levels`` alone, from
        its next request on (Keep levels). Stores the set and nothing else:
        it is told before a request, only when it was not told this set."""
        self._keep = tuple(sorted(set(levels)))

    def load_level(
        self,
        level: int,
        world: int,
        stream: bytes,
        seed: int,
        patches: Mapping[int, bytes] = protocol.NO_PATCHES,
    ) -> LevelSnapshot:
        """Level-data ID ``level``, entered in ``world``, as the game's loader
        leaves the whole object stream ``stream``, its decorations drawn from
        ``seed``, over the built ROM with ``patches`` shown.
        :class:`UndrawnError` for a level mode the worker does not draw."""
        request = protocol.LoadLevel(level, world, seed, stream)
        with self._lock:
            return protocol.decode_snapshot(
                *self._surviving(request, self.load_deadline, patches)
            )

    def sprite_art(
        self,
        level: int,
        world: int,
        stream: bytes,
        seed: int,
        sprites: bytes,
        wanted: Sequence[int],
        patches: Mapping[int, bytes] = protocol.NO_PATCHES,
    ) -> tuple[SpriteArt | None, ...]:
        """What the game draws for records of the sprite stream ``sprites``
        that ``wanted`` names by index, in its order, each spawned alone in
        level ``level`` as the object stream ``stream`` stamps it, over the
        built ROM with ``patches`` shown; ``None`` for a record that draws
        nothing and for a special sprite. Ask a few at a time: a part costs
        its own records, and answers only the first of ``wanted`` it reached
        within its time bound, one at least."""
        request = protocol.DrawSprites(
            level, world, seed, stream, sprites, tuple(wanted)
        )
        with self._lock:
            return protocol.decode_arts(
                *self._surviving(request, self.sprite_deadline, patches)
            )

    def draw_player(
        self, patches: Mapping[int, bytes] = protocol.NO_PATCHES
    ) -> SpriteArt | None:
        """A part of drawing the player as a build with ``patches`` shown
        would draw him: him, kept as :attr:`player` under them, or ``None``
        while the drawing is not done. Ask again for the next part."""
        with self._lock:
            art = protocol.decode_drawn_player(
                *self._surviving(protocol.DrawPlayer(), self.sprite_deadline, patches)
            )
            if art is not None:
                self.player = art
                self.player_patches = protocol.patch_items(patches)
            return art

    def _surviving(
        self,
        request: protocol.Request,
        deadline: float,
        patches: Mapping[int, bytes],
    ) -> tuple[dict, list[bytes]]:
        """Ask, ``patches`` shown, and once more with a new child when the
        first is lost: the new child is shown them first."""
        try:
            return self._ask(request, deadline, patches)
        except Lost as first:
            _log.warning(
                "the emulator worker was lost %s: %s; restarting it and retrying once",
                protocol.describe(request),
                first,
            )
            try:
                return self._ask(request, deadline, patches)
            except Lost as second:
                raise WorkerLost(
                    f"the emulator worker was lost twice "
                    f"{protocol.describe(request)}: {first}; then: {second}"
                ) from None

    def _ask(
        self,
        request: protocol.Request,
        deadline: float,
        patches: Mapping[int, bytes],
    ) -> tuple[dict, list[bytes]]:
        self._running()
        self._wear(patches, deadline)
        child, told = self._kept
        if self._keep is not None and (child is not self._child or told != self._keep):
            self._answer(protocol.KeepLevels(self._keep), deadline)
            self._kept = (self._child, self._keep)
        return self._answer(request, deadline)

    def _running(self) -> None:
        """Have a child with the ROM open: a new one if there is none, or the
        one there was has died."""
        if self._child is not None and self._child.process.poll() is not None:
            _log.warning(
                "the emulator worker died between requests: %s%s",
                self._child.stop(),
                self._child.said(),
            )
            self._child = None
        if self._child is None:
            self._child = Child(self._command)
            opened, blobs = self._answer(
                protocol.Open(str(self.rom)), self.open_deadline
            )
            self.boot = opened["boot"]
            self.arts = opened["arts"]
            self.player = protocol.decode_player(opened, blobs)
            self.player_patches = ()
            _log.info(
                "the emulator worker opened %s: %s; %s", self.rom, self.boot, self.arts
            )
