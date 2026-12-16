"""Reading the gamepads plugged into this machine, in Mesen's numbering.

The core is built without a key manager (``yi_tools.emu.core`` passes it no
window), so a gamepad is read here, the way Mesen's key manager for this
platform reads one: an imported binding is a position in that manager's list,
and a reader numbering its buttons otherwise would press a different button.

* **Windows**: XInput and DirectInput together, as ``WindowsKeyManager``
  reads them: XInput's four slots as ``Pad`` codes, every other game
  controller DirectInput lists as ``Joy`` codes (:mod:`shiny_egg.dinput`).
* **Linux**: the evdev devices ``LinuxKeyManager`` opens, asked for their
  state each poll (``EVIOCGKEY``, ``EVIOCGABS``) rather than listened to, so
  there is no queue to fall behind.
* **macOS**: none. GameController is Objective-C, out of :mod:`ctypes`' reach;
  imported pad bindings are kept and said to be unread.

A reader is opened by the test window, polled by its timer while it is in
front, and closed with it. It is opened once: each backend takes an axis'
rest as it opens, and a direction held then would become the rest.

Qt-free. This module and :mod:`shiny_egg.dinput` are the editor's only
users of :mod:`ctypes`.
"""

from __future__ import annotations

import ctypes
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

try:
    import fcntl
except ImportError:  # pragma: no cover -- Windows, where the backend is XInput
    fcntl = None  # type: ignore[assignment]

from shiny_egg import dinput
from shiny_egg.mesen_keys import pad_code

#: How many pads are read: XInput's four slots, and the first four evdev
#: gamepads.
MAX_PADS = 4


class PadReader(Protocol):
    """A source of held Mesen pad codes."""

    def poll(self) -> frozenset[int]:
        """Every pad code held right now."""

    def describe(self) -> str:
        """One line for a dialog: what is being read, or why nothing is."""

    def close(self) -> None:
        """Let the devices go."""


class NoPads:
    """The reader for a platform with no backend or a machine with no pad,
    which knows why it is empty."""

    def __init__(self, reason: str) -> None:
        self._reason = reason

    def poll(self) -> frozenset[int]:
        return frozenset()

    def describe(self) -> str:
        return self._reason

    def close(self) -> None:
        return


# -- Windows -----------------------------------------------------------------

#: The XInput libraries, newest first; 9.1.0 ships with every Windows since
#: Vista.
XINPUT_LIBRARIES = ("xinput1_4", "xinput1_3", "xinput9_1_0")

#: ``XINPUT_GAMEPAD_TRIGGER_THRESHOLD`` and the two thumbstick deadzones, from
#: ``XInput.h``. Mesen scales all three by twice the configured deadzone ratio.
_TRIGGER_THRESHOLD = 30
_LEFT_THUMB_DEADZONE = 7849
_RIGHT_THUMB_DEADZONE = 8689


class PadGamepad(ctypes.Structure):
    """``XINPUT_GAMEPAD``, which is the whole of what a slot reports."""

    _fields_ = [
        ("wButtons", ctypes.c_ushort),
        ("bLeftTrigger", ctypes.c_ubyte),
        ("bRightTrigger", ctypes.c_ubyte),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class _XInputState(ctypes.Structure):
    _fields_ = [("dwPacketNumber", ctypes.c_ulong), ("Gamepad", PadGamepad)]


class XInputPads:
    """The four XInput slots, read as ``XInputManager::IsPressed`` reads them:
    button *n* is bit *n - 1* of ``XINPUT_GAMEPAD``'s word, then the two
    triggers and the eight stick directions, at Mesen's thresholds.

    Every slot is asked once, when the reader opens, and only the slots that
    answered then are asked again: an empty slot is slow to ask. A pad
    plugged in later is read once the reader is opened again. A slot that
    stops answering holds nothing until it answers again."""

    def __init__(
        self, get_state: Callable[[int, object], int], deadzone: float
    ) -> None:
        """``get_state`` is ``XInputGetState``, its types set."""
        self._get_state = get_state
        self._deadzone = deadzone
        self._state = _XInputState()
        self._slots = [
            port
            for port in range(MAX_PADS)
            if get_state(port, ctypes.byref(self._state)) == 0
        ]
        self._connected = len(self._slots)

    def poll(self) -> frozenset[int]:
        held: set[int] = set()
        connected = 0
        for port in self._slots:
            if self._get_state(port, ctypes.byref(self._state)) != 0:
                continue
            connected += 1
            held.update(self._buttons(port, self._state.Gamepad))
        self._connected = connected
        return frozenset(held)

    @property
    def connected(self) -> int:
        """How many slots answered the last time they were asked."""
        return self._connected

    def _buttons(self, port: int, pad: PadGamepad) -> list[int]:
        ratio = self._deadzone * 2
        pressed = [
            pad_code(port, bit + 1) for bit in range(16) if pad.wButtons & (1 << bit)
        ]
        left, right = _LEFT_THUMB_DEADZONE * ratio, _RIGHT_THUMB_DEADZONE * ratio
        # 17 and 18 the triggers, then the right stick's directions and the
        # left's.
        for index, held in (
            (17, pad.bLeftTrigger > _TRIGGER_THRESHOLD * ratio),
            (18, pad.bRightTrigger > _TRIGGER_THRESHOLD * ratio),
            (19, pad.sThumbRY > right),
            (20, pad.sThumbRY < -right),
            (21, pad.sThumbRX < -right),
            (22, pad.sThumbRX > right),
            (23, pad.sThumbLY > left),
            (24, pad.sThumbLY < -left),
            (25, pad.sThumbLX < -left),
            (26, pad.sThumbLX > left),
        ):
            if held:
                pressed.append(pad_code(port, index))
        return pressed

    def close(self) -> None:
        return


class WindowsPads:
    """XInput's slots and DirectInput's sticks, read together as
    ``WindowsKeyManager`` reads them. Either is ``None`` on a machine
    without its library, and the other still reads."""

    def __init__(
        self, xinput: XInputPads | None, sticks: dinput.DirectInputPads | None
    ) -> None:
        self._xinput = xinput
        self._sticks = sticks

    def poll(self) -> frozenset[int]:
        held: frozenset[int] = frozenset()
        if self._xinput is not None:
            held |= self._xinput.poll()
        if self._sticks is not None:
            held |= self._sticks.poll()
        return held

    def describe(self) -> str:
        xinput = self._xinput.connected if self._xinput is not None else 0
        sticks = self._sticks.count if self._sticks is not None else 0
        if xinput or sticks:
            said = f"Controllers found: {xinput} on XInput, {sticks} on DirectInput."
        else:
            said = (
                "No controller found. "
                + (
                    "XInput reports every slot empty"
                    if self._xinput is not None
                    else "XInput is not available on this machine"
                )
                + (
                    "; DirectInput lists none."
                    if self._sticks is not None
                    else "; DirectInput is not available on this machine."
                )
            )
        if self._sticks is not None and self._sticks.refused:
            said += (
                f" {self._sticks.refused} DirectInput controller(s) could not "
                "be opened."
            )
        return said

    def close(self) -> None:
        if self._sticks is not None:
            self._sticks.close()


# -- Linux -------------------------------------------------------------------

_EV_KEY = 0x01
_EV_ABS = 0x03

_KEY_BYTES = 0x300 // 8
_ABS_BYTES = 0x40 // 8

_ABS_X, _ABS_Y, _ABS_Z = 0x00, 0x01, 0x02
_ABS_RX, _ABS_RY, _ABS_RZ = 0x03, 0x04, 0x05
_ABS_HAT0X, _ABS_HAT0Y = 0x10, 0x11
_ABS_HAT1X, _ABS_HAT1Y = 0x12, 0x13
_ABS_HAT2X, _ABS_HAT2Y = 0x14, 0x15
_ABS_HAT3X, _ABS_HAT3Y = 0x16, 0x17

_BTN_TRIGGER, _BTN_THUMB, _BTN_THUMB2 = 0x120, 0x121, 0x122
_BTN_TOP, _BTN_TOP2, _BTN_PINKIE = 0x123, 0x124, 0x125
_BTN_BASE, _BTN_BASE2, _BTN_BASE3 = 0x126, 0x127, 0x128
_BTN_BASE4, _BTN_BASE5, _BTN_BASE6 = 0x129, 0x12A, 0x12B
_BTN_DEAD = 0x12F
_BTN_A, _BTN_B, _BTN_C = 0x130, 0x131, 0x132
_BTN_X, _BTN_Y, _BTN_Z = 0x133, 0x134, 0x135
_BTN_TL, _BTN_TR, _BTN_TL2, _BTN_TR2 = 0x136, 0x137, 0x138, 0x139
_BTN_SELECT, _BTN_START = 0x13A, 0x13B
_BTN_THUMBL, _BTN_THUMBR = 0x13D, 0x13E
_BTN_DPAD_UP, _BTN_DPAD_DOWN = 0x220, 0x221
_BTN_DPAD_LEFT, _BTN_DPAD_RIGHT = 0x222, 0x223

#: ``LinuxGameController::IsButtonPressed``'s buttons: Mesen's index to the
#: key that presses it. 26-29, the d-pad, are pressed by a hat axis as well,
#: as Mesen does for a PS3 pad's d-pad buttons.
_LINUX_KEYS: dict[int, tuple[int, ...]] = {
    0: (_BTN_A,),
    1: (_BTN_B,),
    2: (_BTN_C,),
    3: (_BTN_X,),
    4: (_BTN_Y,),
    5: (_BTN_Z,),
    6: (_BTN_TL,),
    7: (_BTN_TR,),
    8: (_BTN_TL2,),
    9: (_BTN_TR2,),
    10: (_BTN_SELECT,),
    11: (_BTN_START,),
    12: (_BTN_THUMBL,),
    13: (_BTN_THUMBR,),
    26: (_BTN_DPAD_RIGHT,),
    27: (_BTN_DPAD_LEFT,),
    28: (_BTN_DPAD_DOWN,),
    29: (_BTN_DPAD_UP,),
    42: (_BTN_TRIGGER,),
    43: (_BTN_THUMB,),
    44: (_BTN_THUMB2,),
    45: (_BTN_TOP,),
    46: (_BTN_TOP2,),
    47: (_BTN_PINKIE,),
    48: (_BTN_BASE,),
    49: (_BTN_BASE2,),
    50: (_BTN_BASE3,),
    51: (_BTN_BASE4,),
    52: (_BTN_BASE5,),
    53: (_BTN_BASE6,),
    54: (_BTN_DEAD,),
}

#: Its axes: Mesen's index to the axis and the direction that press it.
_LINUX_AXES: dict[int, tuple[int, bool]] = {
    14: (_ABS_X, True),
    15: (_ABS_X, False),
    16: (_ABS_Y, True),
    17: (_ABS_Y, False),
    18: (_ABS_Z, True),
    19: (_ABS_Z, False),
    20: (_ABS_RX, True),
    21: (_ABS_RX, False),
    22: (_ABS_RY, True),
    23: (_ABS_RY, False),
    24: (_ABS_RZ, True),
    25: (_ABS_RZ, False),
    26: (_ABS_HAT0X, True),
    27: (_ABS_HAT0X, False),
    28: (_ABS_HAT0Y, True),
    29: (_ABS_HAT0Y, False),
    30: (_ABS_HAT1X, True),
    31: (_ABS_HAT1X, False),
    32: (_ABS_HAT1Y, True),
    33: (_ABS_HAT1Y, False),
    34: (_ABS_HAT2X, True),
    35: (_ABS_HAT2X, False),
    36: (_ABS_HAT2Y, True),
    37: (_ABS_HAT2Y, False),
    38: (_ABS_HAT3X, True),
    39: (_ABS_HAT3X, False),
    40: (_ABS_HAT3Y, True),
    41: (_ABS_HAT3Y, False),
}

#: The fraction of an axis' travel from its centre that is not yet pushed,
#: before the deadzone ratio scales it. ``LinuxGameController::CheckAxis``.
_AXIS_DEADZONE = 0.400


#: ``'E'``, the input subsystem's ioctl letter, and the size of one
#: ``struct input_absinfo``.
_IOCTL_INPUT = 0x45
_ABSINFO_BYTES = 24


def _ioctl_read(number: int, size: int) -> int:
    """``_IOC(_IOC_READ, 'E', number, size)``, in asm-generic's layout:
    ``EVIOCGKEY`` is ``0x18``, ``EVIOCGBIT(type)`` ``0x20 + type`` and
    ``EVIOCGABS(axis)`` ``0x40 + axis``."""
    return (2 << 30) | (size << 16) | (_IOCTL_INPUT << 8) | number


class _EvdevPad:
    """One ``/dev/input/eventN``, asked for its state rather than listened to."""

    def __init__(self, fd: int, axes: dict[int, tuple[int, int, int]]) -> None:
        self._fd = fd
        #: Each axis' centre, low and high. The centre is where it rests when
        #: opened, as ``Calibrate()`` takes it: a trigger rests at its minimum.
        self._axes = axes
        self._keys = bytearray(_KEY_BYTES)
        self._info = bytearray(_ABSINFO_BYTES)

    def held(self, port: int, deadzone: float) -> list[int]:
        """Every code this pad holds, as pad number ``port``."""
        if not self._read(0x18, self._keys):
            # Unplugged: everything on it comes up, or nothing would release it.
            return []
        values = {axis: self._value(axis) for axis in self._axes}
        pressed = [
            pad_code(port, index)
            for index, buttons in _LINUX_KEYS.items()
            if any(_bit(self._keys, b) for b in buttons)
        ]
        for index, (axis, positive) in _LINUX_AXES.items():
            value = values.get(axis)
            if value is None or not self._past(axis, value, positive, deadzone):
                continue
            code = pad_code(port, index)
            if code not in pressed:  # the d-pad, held as a button too
                pressed.append(code)
        return pressed

    def _value(self, axis: int) -> int | None:
        if not self._read(0x40 + axis, self._info):
            return None
        return int.from_bytes(self._info[:4], sys.byteorder, signed=True)

    def _past(self, axis: int, value: int, positive: bool, deadzone: float) -> bool:
        """``CheckAxis``: how far from its centre an axis counts as pushed."""
        centre, low, high = self._axes[axis]
        if positive:
            return value - centre > (high - centre) * _AXIS_DEADZONE * deadzone
        return value - centre < -((centre - low) * _AXIS_DEADZONE * deadzone)

    def _read(self, number: int, into: bytearray) -> bool:
        try:
            fcntl.ioctl(self._fd, _ioctl_read(number, len(into)), into, True)
        except OSError:
            return False
        return True

    def close(self) -> None:
        os.close(self._fd)


class EvdevPads:
    """The gamepads under ``/dev/input``, in device-number order. A device is
    a gamepad by ``LinuxGameController::GetController``'s test."""

    def __init__(self, pads: list[_EvdevPad], deadzone: float) -> None:
        self._pads = pads
        self._deadzone = deadzone

    def poll(self) -> frozenset[int]:
        held: set[int] = set()
        for port, pad in enumerate(self._pads):
            held.update(pad.held(port, self._deadzone))
        return frozenset(held)

    def describe(self) -> str:
        return f"{len(self._pads)} controller(s) under /dev/input."

    def close(self) -> None:
        for pad in self._pads:
            pad.close()
        self._pads = []


def _open_evdev(deadzone: float) -> PadReader:
    pads: list[_EvdevPad] = []
    unreadable = 0
    devices = sorted(
        Path("/dev/input").glob("event*"),
        key=lambda path: int(path.name.removeprefix("event") or 0),
    )
    for device in devices:
        if len(pads) >= MAX_PADS:
            break
        try:
            fd = os.open(device, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            # Almost always "not in the input group", which the dialog says.
            unreadable += 1
            continue
        axes = _pad_axes(fd)
        if axes is None:
            os.close(fd)
            continue
        pads.append(_EvdevPad(fd, axes))
    if pads:
        return EvdevPads(pads, deadzone)
    if unreadable:
        return NoPads(
            f"{unreadable} input device(s) could not be opened -- your user is "
            "probably not in the 'input' group."
        )
    return NoPads("No controller found under /dev/input.")


def _bit(bits: bytearray, number: int) -> bool:
    """Whether bit ``number`` of an evdev bit array is set."""
    return bool(bits[number >> 3] & 1 << (number & 7))


def _pad_axes(fd: int) -> dict[int, tuple[int, int, int]] | None:
    """The device's axes if it is a gamepad, else ``None``. A gamepad has a
    gamepad button or an absolute X axis, as ``GetController`` asks."""
    keys = bytearray(_KEY_BYTES)
    axes_bits = bytearray(_ABS_BYTES)
    try:
        fcntl.ioctl(fd, _ioctl_read(0x20 + _EV_KEY, _KEY_BYTES), keys, True)
        fcntl.ioctl(fd, _ioctl_read(0x20 + _EV_ABS, _ABS_BYTES), axes_bits, True)
    except OSError:
        return None
    if not (_bit(keys, _BTN_A) or _bit(axes_bits, _ABS_X)):
        return None

    axes: dict[int, tuple[int, int, int]] = {}
    for axis in {axis for axis, _ in _LINUX_AXES.values()}:
        if not _bit(axes_bits, axis):
            continue
        info = bytearray(_ABSINFO_BYTES)
        try:
            fcntl.ioctl(fd, _ioctl_read(0x40 + axis, _ABSINFO_BYTES), info, True)
        except OSError:
            continue
        value, low, high = (
            int.from_bytes(info[n : n + 4], sys.byteorder, signed=True)
            for n in (0, 4, 8)
        )
        if high > low:
            axes[axis] = (value, low, high)
    return axes


# -- the choice --------------------------------------------------------------


def open_pads(window: int, deadzone: float = 1.0) -> PadReader:
    """A reader for this machine's gamepads. ``window`` is the handle of the
    top-level window reading them, which DirectInput ties its sticks to;
    ``deadzone`` is Mesen's ratio
    (:attr:`shiny_egg.mesen_config.MesenInput.deadzone`)."""
    if sys.platform == "win32":
        return WindowsPads(_open_xinput(deadzone), dinput.open_sticks(window, deadzone))
    if sys.platform == "darwin":
        return NoPads(
            "Controllers are not supported on macOS. Imported controller "
            "bindings are kept, and the keyboard controls the game."
        )
    return _open_evdev(deadzone)


def _open_xinput(deadzone: float) -> XInputPads | None:
    for name in XINPUT_LIBRARIES:
        try:
            library = ctypes.WinDLL(name)  # type: ignore[attr-defined]
        except OSError:
            continue
        if hasattr(library, "XInputGetState"):
            get_state = library.XInputGetState
            get_state.argtypes = [ctypes.c_ulong, ctypes.POINTER(_XInputState)]
            get_state.restype = ctypes.c_ulong
            return XInputPads(get_state, deadzone)
    return None
