"""Play Autoscroll: an autoscroll run driving a level tab's view in Camera
Preview, a frame of the game at a time.

A :class:`Playback` steps a :class:`~shiny_egg.autoscroll_run.CameraRun` by
the frames elapsed at the NTSC frame rate, on a timer, and puts the view's
middle where the run's camera's screen has it: the camera's Y alone stays
where it started for a track that leaves vertical scrolling to the player.
It is the only thing that scrolls the view while it plays: any other move
of the scroll bars (a scroll, a pan, a jump, a zoom, a key), a turn of the
wheel and Escape stop it, as does the run's end. It says :attr:`ended` with
the sentence for the status bar; the pane turns Camera Preview off.
``docs/editor/autoscroll.md`` is the design.
"""

from __future__ import annotations

from math import floor
from time import monotonic

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent

from shiny_egg import parallax
from shiny_egg.autoscroll import End
from shiny_egg.autoscroll_run import CameraRun
from shiny_egg.ui.canvas import CanvasView

#: The SNES's NTSC frames a second: its master clock over a frame's 357,368
#: cycles.
FRAME_RATE = 21_477_272.727 / 357_368
#: How often the timer looks at the clock, in milliseconds.
TICK_MS = 15

#: What the status bar says, by how the run ended.
ENDED = {
    End.LOCK: "The autoscroll ended with the camera locked",
    End.FREE: "The autoscroll ended and freed the camera",
}
STOPPED = "Autoscroll stopped"


class Playback(QObject):
    """One run playing on ``view``: :meth:`start` it, :meth:`halt` it."""

    #: It stopped of its own: the run ended, or the person scrolled, turned
    #: the wheel or pressed Escape. The sentence for the status bar.
    ended = Signal(str)

    def __init__(
        self,
        view: CanvasView,
        run: CameraRun,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._view = view
        self.run = run
        #: When it started, by ``time.monotonic``.
        self._began = 0.0
        #: Frames stepped since :meth:`start`.
        self.frames = 0
        #: The view's middle Y, kept for a track that leaves Y to the player.
        self._middle_y = 0.0
        #: The view is being put by the run: its scroll is not the person's.
        self._driving = False
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self.tick)

    def start(self) -> None:
        """Put the view on the run's camera and play from now."""
        self._middle_y = self.run.camera[1] + parallax.SCREEN_TALL / 2
        self._put()
        for bar in (self._view.horizontalScrollBar(), self._view.verticalScrollBar()):
            bar.valueChanged.connect(self._scrolled)
        self._view.viewport().installEventFilter(self)
        self._view.installEventFilter(self)
        self._began = monotonic()
        self.timer.start()

    def halt(self) -> None:
        """Stop playing, the view left where it is."""
        self.timer.stop()
        for bar in (self._view.horizontalScrollBar(), self._view.verticalScrollBar()):
            bar.valueChanged.disconnect(self._scrolled)
        self._view.viewport().removeEventFilter(self)
        self._view.removeEventFilter(self)

    def tick(self) -> None:
        """Step the run to the frames elapsed and put the view there; at its
        end, say how it ended."""
        due = floor((monotonic() - self._began) * FRAME_RATE)
        while self.frames < due and self.run.ended is None:
            self.run.step()
            self.frames += 1
        self._put()
        if self.run.ended is not None:
            self.ended.emit(ENDED[self.run.ended])

    def _put(self) -> None:
        x, y = self.run.camera
        middle_y = (
            self._middle_y if self.run.free_vertical else y + parallax.SCREEN_TALL / 2
        )
        self._driving = True
        try:
            self._view.centre_on((x + parallax.SCREEN_WIDE / 2, middle_y))
        finally:
            self._driving = False

    def interrupt(self) -> None:
        """Stop at once, as the person stopping it does."""
        self.ended.emit(STOPPED)

    def _scrolled(self) -> None:
        if not self._driving:
            self.interrupt()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        kind = event.type()
        if kind == QEvent.Type.Wheel:
            self.interrupt()
            return True
        if (
            kind == QEvent.Type.KeyPress
            and isinstance(event, QKeyEvent)
            and event.key() == Qt.Key.Key_Escape
        ):
            self.interrupt()
            return True
        return super().eventFilter(watched, event)
