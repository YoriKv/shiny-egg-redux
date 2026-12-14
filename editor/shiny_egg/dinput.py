"""DirectInput sticks on Windows, read as Mesen's ``DirectInputManager`` reads
them.

A stick is a game controller DirectInput lists and XInput does not drive: an
XInput pad is listed by both, and :mod:`shiny_egg.pads` reads it through
XInput. Its port is its place among the sticks opened, in DirectInput's
listing order, and its codes are ``DIRECTINPUT_BASE + port * DEVICE_STRIDE +
index`` (:func:`~shiny_egg.mesen_keys.stick_code`), the index from zero as
``WindowsKeyManager`` numbers it: ``IsPressed``'s twelve axis directions and
four hat directions, then the 128 buttons.

Everything above ``-- Windows --`` is arithmetic on a ``DIJOYSTATE2`` and
runs on every platform; the COM plumbing below it needs ``dinput8.dll`` and
is reached only from :func:`shiny_egg.pads.open_pads` on Windows. Its COM
methods are called through the vtable by index, as ``dinput.h`` orders them.

Qt-free.
"""

from __future__ import annotations

import ctypes
import re
import time
from collections.abc import Callable, Iterable
from typing import Protocol

from shiny_egg.mesen_keys import stick_code

_LONG = ctypes.c_int32
_DWORD = ctypes.c_uint32
_WORD = ctypes.c_uint16

#: How long after opening a stick its state becomes its rest state, which an
#: axis is measured from. Mesen sleeps this long before taking it: a PS4 pad
#: reads all zeroes until then.
REST_DELAY = 0.1

#: The first of the 128 numbered buttons, past the sixteen directions.
FIRST_BUTTON = 16

#: The twelve axis directions: Mesen's index, the ``DIJOYSTATE2`` field, and
#: whether pushing it is moving the axis up from rest.
_AXES: tuple[tuple[int, str, bool], ...] = (
    (0, "lY", False),
    (1, "lY", True),
    (2, "lX", False),
    (3, "lX", True),
    (4, "lRy", False),
    (5, "lRy", True),
    (6, "lRx", False),
    (7, "lRx", True),
    (8, "lZ", False),
    (9, "lZ", True),
    (10, "lRz", False),
    (11, "lRz", True),
)

#: The first hat's four directions: Mesen's index and the eighths of a turn,
#: clockwise from up, that hold it.
_HAT: tuple[tuple[int, frozenset[int]], ...] = (
    (12, frozenset({7, 0, 1})),
    (13, frozenset({3, 4, 5})),
    (14, frozenset({1, 2, 3})),
    (15, frozenset({5, 6, 7})),
)


class Guid(ctypes.Structure):
    _fields_ = [
        ("Data1", _DWORD),
        ("Data2", _WORD),
        ("Data3", _WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def of(cls, data1: int, data2: int, data3: int, *data4: int) -> Guid:
        return cls(data1, data2, data3, (ctypes.c_ubyte * 8)(*data4))


class JoyState(ctypes.Structure):
    """``DIJOYSTATE2``, the state the data format asks a stick for."""

    _fields_ = [
        ("lX", _LONG),
        ("lY", _LONG),
        ("lZ", _LONG),
        ("lRx", _LONG),
        ("lRy", _LONG),
        ("lRz", _LONG),
        ("rglSlider", _LONG * 2),
        ("rgdwPOV", _DWORD * 4),
        ("rgbButtons", ctypes.c_ubyte * 128),
        ("lVX", _LONG),
        ("lVY", _LONG),
        ("lVZ", _LONG),
        ("lVRx", _LONG),
        ("lVRy", _LONG),
        ("lVRz", _LONG),
        ("rglVSlider", _LONG * 2),
        ("lAX", _LONG),
        ("lAY", _LONG),
        ("lAZ", _LONG),
        ("lARx", _LONG),
        ("lARy", _LONG),
        ("lARz", _LONG),
        ("rglASlider", _LONG * 2),
        ("lFX", _LONG),
        ("lFY", _LONG),
        ("lFZ", _LONG),
        ("lFRx", _LONG),
        ("lFRy", _LONG),
        ("lFRz", _LONG),
        ("rglFSlider", _LONG * 2),
    ]


def held(port: int, state: JoyState, rest: JoyState, deadzone: float) -> list[int]:
    """Every code stick ``port`` holds, as ``DirectInputManager::IsPressed``
    judges each: an axis by how far it is from ``rest``, past half its
    travel scaled by the ``deadzone`` ratio; the first hat by its angle."""
    dead = int(0x7FFF // 2 * deadzone)
    pressed = []
    for index, field, up in _AXES:
        moved = getattr(state, field) - getattr(rest, field)
        if (moved > dead) if up else (moved < -dead):
            pressed.append(stick_code(port, index))
    hat = state.rgdwPOV[0]
    eighth = hat // 4500
    if hat & 0xFFFF != 0xFFFF and eighth < 8:
        pressed.extend(stick_code(port, index) for index, on in _HAT if eighth in on)
    pressed.extend(
        stick_code(port, FIRST_BUTTON + button)
        for button, value in enumerate(state.rgbButtons)
        if value
    )
    return pressed


def xinput_ids(names: Iterable[str]) -> frozenset[int]:
    """The product ids of the XInput pads among these device names, as
    ``guidProduct.Data1`` carries one: ``MAKELONG(vid, pid)``. An XInput pad's
    name carries ``IG_``, as ``DirectInputManager::IsXInputDevice`` tests."""
    found = set()
    for name in names:
        upper = name.upper()
        if "IG_" not in upper:
            continue
        found.add(_hex_after("VID_", upper) | _hex_after("PID_", upper) << 16)
    return frozenset(found)


def _hex_after(tag: str, name: str) -> int:
    """``swscanf(L"VID_%4X")`` on the first ``tag``: up to four hex digits,
    zero when there are none."""
    match = re.search(tag + "([0-9A-F]{1,4})", name)
    return int(match.group(1), 16) if match else 0


class Device(Protocol):
    """One opened stick."""

    def read(self) -> JoyState | None:
        """The state now, or ``None`` while the device is lost."""

    def release(self) -> None:
        """Let the device go."""


class Stick:
    """A device and its rest state, which is the first state read
    :data:`REST_DELAY` after it was opened: until then it holds nothing. The
    wait is counted rather than slept, since the reader is polled on the
    interface's thread."""

    def __init__(self, device: Device, opened: float) -> None:
        self._device = device
        self._opened = opened
        self._rest: JoyState | None = None

    def held(self, port: int, now: float, deadzone: float) -> list[int]:
        state = self._device.read()
        if state is None:
            return []
        if self._rest is None:
            if now - self._opened < REST_DELAY:
                return []
            self._rest = JoyState.from_buffer_copy(state)
        return held(port, state, self._rest, deadzone)

    def release(self) -> None:
        self._device.release()


class Releasable(Protocol):
    def release(self) -> None: ...


class DirectInputPads:
    """The sticks opened, polled together. ``api`` is the DirectInput object
    they came from, let go last.

    The sticks are listed once, when the reader opens, so a stick plugged in
    later is read once the reader is opened again. One that is lost is
    acquired again on later polls."""

    def __init__(
        self,
        api: Releasable,
        sticks: list[Stick],
        deadzone: float,
        *,
        refused: int = 0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._api = api
        self._sticks = sticks
        self._deadzone = deadzone
        self._clock = clock
        #: The sticks DirectInput listed that would not open.
        self.refused = refused

    @property
    def count(self) -> int:
        return len(self._sticks)

    def poll(self) -> frozenset[int]:
        now = self._clock()
        found: set[int] = set()
        for port, stick in enumerate(self._sticks):
            found.update(stick.held(port, now, self._deadzone))
        return frozenset(found)

    def close(self) -> None:
        for stick in self._sticks:
            stick.release()
        self._sticks = []
        self._api.release()


# -- Windows -----------------------------------------------------------------

_DIRECTINPUT_VERSION = 0x0800
_DI8DEVCLASS_GAMECTRL = 4
_DIEDFL_ALLDEVICES = 0
_DISCL_NONEXCLUSIVE = 0x2
_DISCL_BACKGROUND = 0x8
_DIDFT_ALL = 0
_DIDFT_AXIS = 0x3
_DIPH_BYID = 2
#: ``MAKEDIPROP(4)``: a property is named by a small number cast to a GUID
#: pointer.
_DIPROP_RANGE = 4
_DIENUM_STOP, _DIENUM_CONTINUE = 0, 1

_RIDI_DEVICENAME = 0x20000007
_ERROR_INSUFFICIENT_BUFFER = 122

#: ``dinput.h``'s vtable slots.
_DI_RELEASE = 2
_DI_CREATE_DEVICE = 3
_DI_ENUM_DEVICES = 4
_DEV_ENUM_OBJECTS = 4
_DEV_SET_PROPERTY = 6
_DEV_ACQUIRE = 7
_DEV_UNACQUIRE = 8
_DEV_GET_DEVICE_STATE = 9
_DEV_SET_DATA_FORMAT = 11
_DEV_SET_COOPERATIVE_LEVEL = 13
_DEV_POLL = 25


def _guid(data1: int) -> Guid:
    """One of the ``GUID_XAxis`` family, which differ in their first word."""
    return Guid.of(data1, 0xC9F3, 0x11CF, 0xBF, 0xC7, 0x44, 0x45, 0x53, 0x54, 0, 0)


_IID_IDIRECTINPUT8W = Guid.of(
    0xBF798031, 0x483A, 0x4DA2, 0xAA, 0x99, 0x5D, 0x64, 0xED, 0x36, 0x97, 0x00
)
_GUID_XAXIS = _guid(0xA36D02E0)
_GUID_YAXIS = _guid(0xA36D02E1)
_GUID_ZAXIS = _guid(0xA36D02E2)
_GUID_RXAXIS = _guid(0xA36D02F4)
_GUID_RYAXIS = _guid(0xA36D02F5)
_GUID_RZAXIS = _guid(0xA36D02E3)
_GUID_SLIDER = _guid(0xA36D02E4)
_GUID_POV = _guid(0xA36D02F2)


class _ObjectFormat(ctypes.Structure):
    """``DIOBJECTDATAFORMAT``."""

    _fields_ = [
        ("pguid", ctypes.POINTER(Guid)),
        ("dwOfs", _DWORD),
        ("dwType", _DWORD),
        ("dwFlags", _DWORD),
    ]


class _DataFormat(ctypes.Structure):
    """``DIDATAFORMAT``."""

    _fields_ = [
        ("dwSize", _DWORD),
        ("dwObjSize", _DWORD),
        ("dwFlags", _DWORD),
        ("dwDataSize", _DWORD),
        ("dwNumObjs", _DWORD),
        ("rgodf", ctypes.POINTER(_ObjectFormat)),
    ]


def _joystick2_objects() -> list[tuple[Guid | None, int, int, int]]:
    """``c_rgodfDIJoy2``, the objects ``c_dfDIJoystick2`` lists, as the
    SDK's ``dinput8.lib`` holds them. That table is in the import library and
    not exported by ``dinput8.dll``, so it is rebuilt here. Every object is
    optional and any instance; the velocity, acceleration and force sliders
    point at the position sliders' offsets, as the library's do."""
    optional = 0x80000000 | 0x00FFFF00
    axis, hat, button = optional | 0x3, optional | 0x10, optional | 0xC
    axes = (
        _GUID_XAXIS,
        _GUID_YAXIS,
        _GUID_ZAXIS,
        _GUID_RXAXIS,
        _GUID_RYAXIS,
        _GUID_RZAXIS,
    )
    sliders = [(_GUID_SLIDER, 0x18), (_GUID_SLIDER, 0x1C)]
    objects: list[tuple[Guid | None, int, int, int]] = []
    objects += [(g, 4 * n, axis, 0x100) for n, g in enumerate(axes)]
    objects += [(g, offset, axis, 0x100) for g, offset in sliders]
    objects += [(_GUID_POV, 0x20 + 4 * n, hat, 0) for n in range(4)]
    objects += [(None, 0x30 + n, button, 0) for n in range(128)]
    # Velocity, acceleration and force, each six axes and two sliders.
    for start, aspect in ((0xB0, 0x200), (0xD0, 0x300), (0xF0, 0x400)):
        objects += [(g, start + 4 * n, axis, aspect) for n, g in enumerate(axes)]
        objects += [(g, offset, axis, aspect) for g, offset in sliders]
    return objects


_JOYSTICK2_OBJECTS = (_ObjectFormat * 164)(
    *(
        _ObjectFormat(ctypes.pointer(g) if g is not None else None, offset, kind, flags)
        for g, offset, kind, flags in _joystick2_objects()
    )
)

#: ``c_dfDIJoystick2``: absolute axes, a ``DIJOYSTATE2`` of data.
JOYSTICK2_FORMAT = _DataFormat(
    ctypes.sizeof(_DataFormat),
    ctypes.sizeof(_ObjectFormat),
    0x1,
    ctypes.sizeof(JoyState),
    len(_JOYSTICK2_OBJECTS),
    _JOYSTICK2_OBJECTS,
)


class _DeviceInstance(ctypes.Structure):
    """``DIDEVICEINSTANCEW``."""

    _fields_ = [
        ("dwSize", _DWORD),
        ("guidInstance", Guid),
        ("guidProduct", Guid),
        ("dwDevType", _DWORD),
        ("tszInstanceName", ctypes.c_wchar * 260),
        ("tszProductName", ctypes.c_wchar * 260),
        ("guidFFDriver", Guid),
        ("wUsagePage", _WORD),
        ("wUsage", _WORD),
    ]


class _ObjectInstanceHead(ctypes.Structure):
    """The start of ``DIDEVICEOBJECTINSTANCEW``, which is all that is read."""

    _fields_ = [
        ("dwSize", _DWORD),
        ("guidType", Guid),
        ("dwOfs", _DWORD),
        ("dwType", _DWORD),
    ]


class _PropertyRange(ctypes.Structure):
    """``DIPROPRANGE``, its ``DIPROPHEADER`` flattened."""

    _fields_ = [
        ("dwSize", _DWORD),
        ("dwHeaderSize", _DWORD),
        ("dwObj", _DWORD),
        ("dwHow", _DWORD),
        ("lMin", _LONG),
        ("lMax", _LONG),
    ]


class _RawInputDevice(ctypes.Structure):
    """``RAWINPUTDEVICELIST``."""

    _fields_ = [("hDevice", ctypes.c_void_p), ("dwType", _DWORD)]


def _method(obj: ctypes.c_void_p, slot: int, *argtypes: object) -> Callable[..., int]:
    """COM method ``slot`` of ``obj``, bound to it, answering an HRESULT."""
    vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))
    prototype = ctypes.WINFUNCTYPE(_LONG, ctypes.c_void_p, *argtypes)  # type: ignore[attr-defined]
    function = prototype(vtable.contents[slot])
    return lambda *args: function(obj, *args)


class _WindowsDevice:
    """An opened ``IDirectInputDevice8W``."""

    def __init__(self, pointer: ctypes.c_void_p) -> None:
        self._pointer = pointer
        self._poll = _method(pointer, _DEV_POLL)
        self._acquire = _method(pointer, _DEV_ACQUIRE)
        self._state_of = _method(
            pointer, _DEV_GET_DEVICE_STATE, _DWORD, ctypes.POINTER(JoyState)
        )
        self._state = JoyState()

    def read(self) -> JoyState | None:
        """``UpdateInputState``: a device that does not poll is acquired again,
        once a poll rather than until it answers."""
        if self._poll() < 0 and self._acquire() < 0:
            return None
        if self._state_of(ctypes.sizeof(JoyState), ctypes.byref(self._state)) < 0:
            return None
        return self._state

    def release(self) -> None:
        _method(self._pointer, _DEV_UNACQUIRE)()
        _method(self._pointer, _DI_RELEASE)()


class _WindowsDirectInput:
    """The ``IDirectInput8W`` object, which lists and opens sticks."""

    def __init__(self, pointer: ctypes.c_void_p, window: int) -> None:
        self._pointer = pointer
        self._window = window

    def scan(self, clock: Callable[[], float]) -> tuple[list[Stick], int]:
        """Every stick that is not an XInput pad, opened, and how many would
        not open."""
        instances: list[_DeviceInstance] = []

        def listed(instance: ctypes.c_void_p, _context: ctypes.c_void_p) -> int:
            instances.append(
                _DeviceInstance.from_buffer_copy(
                    ctypes.cast(instance, ctypes.POINTER(_DeviceInstance)).contents
                )
            )
            return _DIENUM_CONTINUE

        callback = ctypes.WINFUNCTYPE(  # type: ignore[attr-defined]
            ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p
        )(listed)
        enumerate_devices = _method(
            self._pointer,
            _DI_ENUM_DEVICES,
            _DWORD,
            type(callback),
            ctypes.c_void_p,
            _DWORD,
        )
        if (
            enumerate_devices(_DI8DEVCLASS_GAMECTRL, callback, None, _DIEDFL_ALLDEVICES)
            < 0
        ):
            return [], 0
        xinput = xinput_ids(_raw_input_names())
        sticks: list[Stick] = []
        refused = 0
        for instance in instances:
            if instance.guidProduct.Data1 in xinput:
                continue
            device = self._open(instance.guidInstance)
            if device is None:
                refused += 1
                continue
            sticks.append(Stick(device, clock()))
        return sticks, refused

    def _open(self, instance: Guid) -> _WindowsDevice | None:
        """``EnumJoysticksCallback``'s set-up of one device, or ``None`` if a
        step of it fails."""
        pointer = ctypes.c_void_p()
        create = _method(
            self._pointer,
            _DI_CREATE_DEVICE,
            ctypes.POINTER(Guid),
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_void_p,
        )
        if create(ctypes.byref(instance), ctypes.byref(pointer), None) < 0:
            return None
        set_format = _method(pointer, _DEV_SET_DATA_FORMAT, ctypes.POINTER(_DataFormat))
        cooperate = _method(
            pointer, _DEV_SET_COOPERATIVE_LEVEL, ctypes.c_void_p, _DWORD
        )
        if (
            set_format(ctypes.byref(JOYSTICK2_FORMAT)) < 0
            or cooperate(self._window, _DISCL_NONEXCLUSIVE | _DISCL_BACKGROUND) < 0
            or not _range_axes(pointer)
        ):
            _method(pointer, _DI_RELEASE)()
            return None
        return _WindowsDevice(pointer)

    def release(self) -> None:
        _method(self._pointer, _DI_RELEASE)()


def _range_axes(pointer: ctypes.c_void_p) -> bool:
    """``EnumObjectsCallback``: every axis reports ``INT16_MIN..INT16_MAX``."""
    set_property = _method(
        pointer, _DEV_SET_PROPERTY, ctypes.c_void_p, ctypes.POINTER(_PropertyRange)
    )

    def found(head: ctypes.c_void_p, _context: ctypes.c_void_p) -> int:
        kind = ctypes.cast(head, ctypes.POINTER(_ObjectInstanceHead)).contents.dwType
        if not kind & _DIDFT_AXIS:
            return _DIENUM_CONTINUE
        span = _PropertyRange(
            ctypes.sizeof(_PropertyRange), 16, kind, _DIPH_BYID, -0x8000, 0x7FFF
        )
        if set_property(_DIPROP_RANGE, ctypes.byref(span)) < 0:
            return _DIENUM_STOP
        return _DIENUM_CONTINUE

    callback = ctypes.WINFUNCTYPE(  # type: ignore[attr-defined]
        ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p
    )(found)
    enumerate_objects = _method(
        pointer, _DEV_ENUM_OBJECTS, type(callback), ctypes.c_void_p, _DWORD
    )
    return enumerate_objects(callback, None, _DIDFT_ALL) >= 0


def _raw_input_names() -> list[str]:
    """Every raw input device's name, which is its PnP device id: what
    ``IsXInputDevice`` asks WMI for, without WMI."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)  # type: ignore[attr-defined]
    list_devices = user32.GetRawInputDeviceList
    list_devices.argtypes = [
        ctypes.POINTER(_RawInputDevice),
        ctypes.POINTER(ctypes.c_uint),
        ctypes.c_uint,
    ]
    list_devices.restype = ctypes.c_uint
    info = user32.GetRawInputDeviceInfoW
    info.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint),
    ]
    info.restype = ctypes.c_uint
    size = ctypes.sizeof(_RawInputDevice)

    # The documented pattern: ask the count, then the list, again if a device
    # arrived between the two.
    while True:
        count = ctypes.c_uint()
        list_devices(None, ctypes.byref(count), size)
        devices = (_RawInputDevice * count.value)()
        got = list_devices(devices, ctypes.byref(count), size)
        if got != 0xFFFFFFFF:
            break
        if ctypes.get_last_error() != _ERROR_INSUFFICIENT_BUFFER:  # type: ignore[attr-defined]
            return []
    names = []
    for device in devices[:got]:
        length = ctypes.c_uint()
        info(device.hDevice, _RIDI_DEVICENAME, None, ctypes.byref(length))
        name = ctypes.create_unicode_buffer(length.value + 1)
        if info(device.hDevice, _RIDI_DEVICENAME, name, ctypes.byref(length)) > 0:
            names.append(name.value)
    return names


def open_sticks(
    window: int, deadzone: float, clock: Callable[[], float] = time.monotonic
) -> DirectInputPads | None:
    """The sticks plugged in, set up for the top-level ``window``, or
    ``None`` when this machine has no DirectInput 8."""
    try:
        library = ctypes.WinDLL("dinput8")  # type: ignore[attr-defined]
    except OSError:
        return None
    kernel32 = ctypes.WinDLL("kernel32")  # type: ignore[attr-defined]
    kernel32.GetModuleHandleW.restype = ctypes.c_void_p
    kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
    create = library.DirectInput8Create
    create.argtypes = [
        ctypes.c_void_p,
        _DWORD,
        ctypes.POINTER(Guid),
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
    ]
    create.restype = _LONG
    pointer = ctypes.c_void_p()
    if (
        create(
            kernel32.GetModuleHandleW(None),
            _DIRECTINPUT_VERSION,
            ctypes.byref(_IID_IDIRECTINPUT8W),
            ctypes.byref(pointer),
            None,
        )
        < 0
    ):
        return None
    api = _WindowsDirectInput(pointer, window)
    sticks, refused = api.scan(clock)
    return DirectInputPads(api, sticks, deadzone, refused=refused, clock=clock)
