"""The editor's side of the audition child: a third child, beside the
canvas's and the test run's, that plays ``.spc`` files through the core's
own SPC playback and the sound device (:mod:`shiny_egg.emu.audition`).

Started on the first play and kept until the Audio window closes, as a
process and a sound device are a second to start. **A loss is not
retried**: the next play starts another child. Nothing here imports the
core or ``ctypes``. ``docs/editor/audio.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from shiny_egg.emu import protocol
from shiny_egg.emu.supervisor import (
    OPEN_DEADLINE,
    Child,
    Lost,
    Supervisor,
    WorkerLost,
)

#: Seconds a child may take to open a ``.spc`` and start it.
PLAY_DEADLINE = 10.0


class AuditionSupervisor(Supervisor):
    """An audition child, started on the first :meth:`play`."""

    noun = "audition worker"

    def __init__(
        self,
        *,
        open_deadline: float = OPEN_DEADLINE,
        play_deadline: float = PLAY_DEADLINE,
        command: Sequence[str] | None = None,
    ) -> None:
        # It opens no ROM: the path is the open's, and names nothing.
        super().__init__(Path(), open_deadline, command)
        self.play_deadline = play_deadline

    def play(self, spc: Path) -> None:
        """Play the ``.spc`` at ``spc`` from its start, in place of what was
        playing, until :meth:`stop`."""
        with self._lock:
            self._ask(protocol.Audition(str(spc)))

    def stop(self) -> None:
        """Stop what is playing; with no child, there is nothing to stop."""
        with self._lock:
            if self._child is not None:
                self._ask(protocol.Silence())

    def _ask(self, request: protocol.Request) -> None:
        try:
            self._running()
            self._answer(request, self.play_deadline)
        except Lost as lost:
            raise WorkerLost(
                f"the {self.noun} was lost {protocol.describe(request)}: {lost}"
            ) from None

    def _running(self) -> None:
        """Have a child with its core made. One that died is raised, and the
        request after starts another."""
        if self._child is not None and self._child.process.poll() is not None:
            child, self._child = self._child, None
            raise Lost(f"it died between requests: {child.stop()}{child.said()}")
        if self._child is None:
            self._child = Child(self._command)
            opened, _ = self._answer(
                protocol.Open("", protocol.MODE_AUDITION), self.open_deadline
            )
            self.boot = opened["boot"]
