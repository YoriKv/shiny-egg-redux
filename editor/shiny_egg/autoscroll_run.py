"""The camera of an autoscroll run, a frame a step: a port of the game's own
math, ``CODE_main_autoscroller`` and what it calls in bank ``$03``
(``CODE_03D897``, ``CODE_03D942``, ``CODE_03D997``) and the SuperFX routine
that answers the two velocities (``FXCODE_09907C``), in the game's fixed
point.

The camera is a 32-bit number of 256ths of a pixel, as the game keeps it
from ``!RAM_YI_Level_AutoscrollCameraXLo``: the pixel is its middle word.
Each frame the SuperFX gives the velocity that heads for the target at the
record's speed on the longer axis, the other in proportion; each axis's
velocity, in 256ths of a pixel a frame, moves one unit toward it; the
camera moves by it. An axis that has passed its target is put on it, its
fraction kept. Once neither axis is short of its target the byte after the
record decides: an end command ends the run, else the next record is
loaded, the velocities and the fractions carried on.

It leaves out what holds the game's run (frozen sprites, a Fuzzy's mosaic,
an item in use) and the player's scrolling: a track that leaves Y to the
player (:attr:`CameraRun.free_vertical`) still runs its own Y, which the
game's camera does not follow. ``docs/editor/autoscroll.md`` is the design.
Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence

from shiny_egg.autoscroll import FREE_VERTICAL, Autoscroll, Checkpoint, End

WORD = 0xFFFF
SIGN = 0x8000
#: The camera's 32 bits.
WIDE = 0xFFFFFFFF


def _signed(word: int) -> int:
    return word - 0x10000 if word & SIGN else word


def velocities(
    target_x: int, target_y: int, x: int, y: int, speed: int
) -> tuple[int, int]:
    """``FXCODE_09907C``: the two velocity words, R1 and R2, that head the
    camera at pixel ``x``, ``y`` for ``target_x``, ``target_y`` at
    ``speed``, the record's speed times 16: that on the longer axis, the
    shorter's in proportion, by the routine's own 32-step division."""
    r5 = (target_x - x) & WORD
    r7 = (-r5) & WORD if r5 & SIGN else r5
    r8 = (target_y - y) & WORD
    r9 = (-r8) & WORD if r8 & SIGN else r8
    difference = (r9 - r7) & WORD
    if r9 >= r7:
        # SUB set the carry, which the delay slot's ROR shifts in.
        r10 = SIGN | (difference >> 1)
    else:
        r10 = r7
        r7, r9 = r9, r7
    product = (_signed(r7) * _signed(speed)) & WIDE
    high, low = product >> 16, product & WORD
    quotient = remainder = 0
    for _ in range(32):
        quotient = (quotient << 1) & WORD
        carry, low = low >> 15, (low << 1) & WORD
        carry, high = high >> 15, ((high << 1) | carry) & WORD
        remainder = ((remainder << 1) | carry) & WORD
        if remainder >= r9:
            remainder = (remainder - r9) & WORD
            quotient += 1
    r6, r2 = speed & WORD, quotient
    if r10 & SIGN:
        r6, r2 = r2, r6
    r1 = (-r6) & WORD if r5 & SIGN else r6
    r2 = (-r2) & WORD if r8 & SIGN else r2
    return r1, r2


class CameraRun:
    """One autoscroll run: :meth:`step` a frame, read :attr:`camera` and
    :attr:`ended`."""

    def __init__(
        self,
        checkpoints: Sequence[Checkpoint],
        end: End,
        free_vertical: bool,
        x: int,
        y: int,
    ) -> None:
        """The run the game's Init starts: the camera at pixel ``x``, ``y``,
        at rest, heading for the first of ``checkpoints``."""
        self.checkpoints = tuple(checkpoints)
        self.end = end
        self.free_vertical = free_vertical
        #: The run's end command once it has ended; ``None`` while it runs.
        self.ended: End | None = None
        self._x = (x & WORD) << 8
        self._y = (y & WORD) << 8
        self._velocity = [0, 0]
        self._record = 0
        self._load()

    @classmethod
    def from_camera(cls, model: Autoscroll, sprite: int, x: int, y: int) -> CameraRun:
        """``sprite``'s run as its Init starts it from the camera at pixel
        ``x``, ``y``."""
        return cls(
            model.track(sprite), model.end(sprite), sprite in FREE_VERTICAL, x, y
        )

    @classmethod
    def at_rest(cls, model: Autoscroll, sprite: int, number: int) -> CameraRun:
        """``sprite``'s run at rest on its checkpoint ``number``: arrived
        there, heading for the next, or ended at the last."""
        track = model.track(sprite)
        x, y = track[number].target
        run = cls(track[number:], model.end(sprite), sprite in FREE_VERTICAL, x, y)
        run._arrived()
        return run

    @property
    def camera(self) -> tuple[int, int]:
        """The camera's top-left pixel, as the game's words hold it."""
        return (self._x >> 8) & WORD, (self._y >> 8) & WORD

    @property
    def fixed(self) -> tuple[int, int]:
        """The camera in 256ths of a pixel, its fractions in the low byte."""
        return self._x, self._y

    @property
    def record(self) -> int:
        """The checkpoint the run heads for, of :attr:`checkpoints`."""
        return self._record

    def step(self) -> None:
        """One frame of ``CODE_main_autoscroller``; nothing once ended."""
        if self.ended is not None:
            return
        wanted = velocities(*self._target, *self.camera, self._speed)
        for axis, goal in enumerate(wanted):
            velocity = self._velocity[axis]
            if velocity != goal:
                # CMP, then BPL on the difference's sign: DATA_03D93E's step.
                down = not (velocity - goal) & SIGN
                self._velocity[axis] = (velocity + (WORD if down else 1)) & WORD
        self._x = (self._x + _signed(self._velocity[0])) & WIDE
        self._y = (self._y + _signed(self._velocity[1])) & WIDE
        short_x, self._x = _reached(self._x, self._target[0], self._delta[0])
        short_y, self._y = _reached(self._y, self._target[1], self._delta[1])
        if not (short_x | short_y) & SIGN:
            self._arrived()

    def _load(self) -> None:
        """``CODE_03D897``: the record's target, the distance to it from
        the camera and its speed."""
        self._target = self.checkpoints[self._record].target
        x, y = self.camera
        self._delta = ((self._target[0] - x) & WORD, (self._target[1] - y) & WORD)
        self._speed = (self.checkpoints[self._record].speed << 4) & WORD

    def _arrived(self) -> None:
        """The byte after the record: the next record, or the end."""
        if self._record + 1 < len(self.checkpoints):
            self._record += 1
            self._load()
            return
        self.ended = self.end
        self._velocity = [0, 0]


def _reached(camera: int, target: int, delta: int) -> tuple[int, int]:
    """One axis of the arrival test: the word ``CODE_main_autoscroller``
    ORs, negative while the camera is short of ``target``, and the camera,
    put on the target's pixel, its fraction kept, once it has passed it."""
    short = (((camera >> 8) & WORD) - target) & WORD
    if not short:
        return 0, camera
    if (short ^ delta) & SIGN:
        return short ^ delta, camera
    return target, (camera & ~(WORD << 8)) | (target << 8)
