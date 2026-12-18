"""The editor's side of the play worker: a second child that plays a level.

A core is built with video and sound or with neither, and a process holds one
core, so playing is a child of its own beside the one that draws the canvas.
**A loss is not retried**: a play request is about a run that died with its
child, and a new child asked the same would answer for a machine in its base
level. Nothing here imports the core or ``ctypes``.
``docs/editor/test-level.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from shiny_egg.crash import superfx_named_from
from shiny_egg.emu import protocol
from shiny_egg.emu.supervisor import (
    OPEN_DEADLINE,
    Child,
    Lost,
    Supervisor,
    WorkerLost,
)
from shiny_egg.play_request import Entry, HeldLevel, Item, Pumped, Read

#: Seconds a child may take to enter a level: placing and trying the held
#: streams, the load through an exit, and the fade to control.
ENTER_DEADLINE = 60.0
#: Seconds a pump may take: its wait for a picture, and some.
PUMP_DEADLINE = 5.0


class PlaySupervisor(Supervisor):
    """A play worker with one ROM open; :meth:`hold_buttons` goes beside the
    requests."""

    noun = "play worker"

    def __init__(
        self,
        rom: Path,
        *,
        audio: bool = True,
        open_deadline: float = OPEN_DEADLINE,
        enter_deadline: float = ENTER_DEADLINE,
        pump_deadline: float = PUMP_DEADLINE,
        command: Sequence[str] | None = None,
    ) -> None:
        super().__init__(rom, open_deadline, command)
        self.audio = audio
        self.enter_deadline = enter_deadline
        self.pump_deadline = pump_deadline

    def enter(
        self,
        world: int,
        slot: int,
        seed: int,
        levels: Sequence[HeldLevel],
        start: tuple[int, int] | None = None,
        patches: Mapping[int, bytes] = protocol.NO_PATCHES,
        clean: bool = False,
        eggs: int = 0,
        keys: int = 0,
        no_tutorials: bool = False,
        hasty: bool = False,
    ) -> Entry:
        """Enter ``levels[0]`` in ``world`` and leave it running, every one
        of ``levels`` as held, over the built ROM with ``patches`` shown; at
        the exit cell ``start``, or where the canvas's load enters the
        level; without the entry's short cuts when ``clean``; ``eggs`` green
        eggs and ``keys`` keys following Yoshi; no automatic tutorial message
        when ``no_tutorials``; eggs thrown Hasty when ``hasty``; played in
        world-map slot ``slot``."""
        return self._level(
            protocol.EnterLevel(
                world,
                slot,
                seed,
                tuple(levels),
                _cell(start),
                clean,
                eggs,
                keys,
                no_tutorials,
                hasty,
            ),
            patches,
        )

    def prepare(
        self,
        world: int,
        slot: int,
        seed: int,
        levels: Sequence[HeldLevel],
        start: tuple[int, int] | None = None,
        patches: Mapping[int, bytes] = protocol.NO_PATCHES,
        clean: bool = False,
        eggs: int = 0,
        keys: int = 0,
        no_tutorials: bool = False,
        hasty: bool = False,
    ) -> Entry:
        """Do what :meth:`enter` does up to keeping the state the run starts
        from, and leave the child halted: the same run entered next is a
        restore. The answer's ``reused`` says the state was kept already."""
        return self._level(
            protocol.PrepareLevel(
                world,
                slot,
                seed,
                tuple(levels),
                _cell(start),
                clean,
                eggs,
                keys,
                no_tutorials,
                hasty,
            ),
            patches,
        )

    def enter_map(
        self,
        world: int,
        worlds: int,
        levels: Sequence[HeldLevel],
        patches: Mapping[int, bytes] = protocol.NO_PATCHES,
        hasty: bool = False,
    ) -> Entry:
        """Open the world map on ``world`` with worlds 1 to ``worlds``
        unlocked and eggs thrown Hasty when ``hasty``, and leave it running,
        every one of ``levels`` as held, over the built ROM with ``patches``
        shown."""
        return self._level(
            protocol.EnterMap(world, worlds, tuple(levels), hasty), patches
        )

    def enter_title(
        self,
        world: int,
        cleared: bool = False,
        stars: int = 0,
        final_cleared: bool = False,
        levels: Sequence[HeldLevel] = (),
        patches: Mapping[int, bytes] = protocol.NO_PATCHES,
    ) -> Entry:
        """Play World ``world``'s title, or with ``cleared`` the island after
        World ``world`` is cleared, and leave it running, every one of
        ``levels`` as held, over the built ROM with ``patches`` shown."""
        return self._level(
            protocol.EnterTitle(world, cleared, stars, final_cleared, tuple(levels)),
            patches,
        )

    def power_on(
        self,
        levels: Sequence[HeldLevel] = (),
        patches: Mapping[int, bytes] = protocol.NO_PATCHES,
    ) -> Entry:
        """Run the built ROM from power-on with ``patches`` shown, every one
        of ``levels`` as held, nothing entered, and leave it running."""
        return self._level(protocol.PowerOn(tuple(levels)), patches)

    def _level(self, request: protocol.Request, patches: Mapping[int, bytes]) -> Entry:
        """Ask for a run, ``patches`` shown first, within the entry's
        deadline."""
        with self._lock:
            return protocol.decode_entry(
                *self._ask(request, self.enter_deadline, patches)
            )

    def pump(
        self,
        seen: int = 0,
        paused: bool | None = None,
        reads: Sequence[Read] = (),
        superfx: bool = False,
    ) -> Pumped:
        """One turn of the run: ``paused`` applied when given, then the next
        picture newer than ``seen`` with ``reads`` read as it shows, and the
        SuperFX named from the symbols beside the ROM when ``superfx``, or a
        heartbeat without pixels once the child's short wait passes. Blocks
        up to about a frame: that is the pacing."""
        request = protocol.Pump(seen, paused, tuple(reads), superfx)
        with self._lock:
            pumped = protocol.decode_pumped(*self._ask(request, self.pump_deadline))
        if pumped.superfx is None:
            return pumped
        return replace(pumped, superfx=superfx_named_from(pumped.superfx, self.rom))

    def hold_buttons(self, buttons: int) -> bool:
        """Hold exactly ``buttons`` (:class:`~shiny_egg.play_request.Buttons`)
        now: written down the pipe from the calling thread, outside the
        request lock a pump holds, and applied by the child as it reads it.
        No reply; ``False`` when there is no child to write to, and the next
        request reports why."""
        child = self._child
        if child is None or child.process.poll() is not None:
            return False
        header, blobs = protocol.encode_request(protocol.HoldButtons(int(buttons)))
        try:
            with child.write_lock:
                protocol.write_message(child.process.stdin, header, blobs)
        except (OSError, ValueError):
            return False
        return True

    def peek(self, memory: str, offset: int, length: int) -> bytes:
        """``length`` bytes of ``memory`` (``wram``, ``gsuram``, ``rom``...)
        from ``offset``, as the run has them: for tests and probes."""
        request = protocol.Peek(memory, offset, length)
        with self._lock:
            return self._ask(request, self.pump_deadline)[1][0]

    def idle(self) -> None:
        """Pause the run up with nothing held, Yoshi no longer held unhurt
        and the sound no longer muted, the child and its kept states staying
        for the next."""
        with self._lock:
            self._ask(protocol.Idle(), self.pump_deadline)

    def advance(self) -> None:
        """Pause the run up when it runs, then run one frame of it with what
        the pad holds; its picture comes through the next pump."""
        with self._lock:
            self._ask(protocol.Advance(), self.pump_deadline)

    def give(self, item: Item) -> str | None:
        """One more ``item`` on Yoshi's trail where he stands; why not, in
        the child's words (not in a level, the trail full), or ``None``."""
        with self._lock:
            return protocol.decode_declined(
                *self._ask(protocol.Give(item), self.pump_deadline)
            )

    def fill_stars(self) -> str | None:
        """The star counter at thirty; why not, or ``None``."""
        with self._lock:
            return protocol.decode_declined(
                *self._ask(protocol.FillStars(), self.pump_deadline)
            )

    def set_invincible(self, on: bool) -> None:
        """Hold Yoshi unhurt by sprites in every running level while ``on``,
        until the run is idled."""
        with self._lock:
            self._ask(protocol.SetInvincible(on), self.pump_deadline)

    def set_muted(self, on: bool) -> None:
        """Silence the run while ``on``, at once and in every run after,
        until the run is idled. Asked with no run up, it holds for the
        next."""
        with self._lock:
            self._ask(protocol.SetMuted(on), self.pump_deadline)

    def pass_break(self) -> None:
        """Run on from the instruction a pump or a frame advance stopped
        before (:class:`~shiny_egg.emu.supervisor.CrashError`), executing
        it."""
        with self._lock:
            self._ask(protocol.PassBreak(), self.pump_deadline)

    def set_debugging(self, on: bool) -> None:
        """Stop before every ``BRK``, ``COP``, ``WDM`` and ``STP`` and at
        the guards while ``on``, at the cost of the debugger flag and the
        breakpoints; nothing that costs while off."""
        with self._lock:
            self._ask(protocol.SetDebugging(on), self.pump_deadline)

    def set_superfx_trace(self, on: bool) -> None:
        """Keep the SuperFX's last instructions for every report while
        ``on``, at the trace logger's cost; nothing that costs while off."""
        with self._lock:
            self._ask(protocol.SetSuperFXTrace(on), self.pump_deadline)

    def _ask(
        self,
        request: protocol.Request,
        deadline: float,
        patches: Mapping[int, bytes] | None = None,
    ) -> tuple[dict, list[bytes]]:
        """Ask, with ``patches`` shown first when the request lays a run out."""
        try:
            self._running()
            if patches is not None:
                self._wear(patches, deadline)
            return self._answer(request, deadline)
        except Lost as lost:
            raise WorkerLost(
                f"the {self.noun} was lost {protocol.describe(request)}: {lost}"
            ) from None

    def _running(self) -> None:
        """Have a child with the ROM open. One that died is not replaced
        silently: it is raised, and the request after starts another."""
        if self._child is not None and self._child.process.poll() is not None:
            child, self._child = self._child, None
            raise Lost(f"it died between requests: {child.stop()}{child.said()}")
        if self._child is None:
            self._child = Child(self._command)
            opened, _ = self._answer(
                protocol.Open(str(self.rom), protocol.MODE_PLAY, self.audio),
                self.open_deadline,
            )
            self.boot = opened["boot"]


def _cell(start: tuple[int, int] | None) -> tuple[int, int] | None:
    return None if start is None else tuple(start)
