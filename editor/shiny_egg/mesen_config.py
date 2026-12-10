"""Reading a MesenCE configuration for the bindings in it.

MesenCE keeps its configuration in one ``settings.json``, and this reads one
thing out of it: what holds each button on SNES controller port 1, the four
mapping sets unioned in order (Mesen fires a button when any of them says so),
and the stick deadzone. Port 2 is read past: the test window drives one
player. Nothing here writes.

The codes are :mod:`shiny_egg.mesen_keys`' and are taken as they stand. Field
names, the deadzone steps and the home folder are MesenCE's ``UI/Config`` and
``EmuSettings::GetControllerDeadzoneRatio``, at the commit
``packaging/mesen-pin.json`` names.

Qt-free.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.pad_bindings import Bindings
from shiny_egg.play_request import Buttons

#: What the file is called, wherever it lives.
SETTINGS_NAME = "settings.json"

#: ``KeyMapping``'s field for each button. ``U`` and ``D``, which the file also
#: carries, are not SNES buttons.
FIELDS: tuple[tuple[str, Buttons], ...] = (
    ("Up", Buttons.UP),
    ("Down", Buttons.DOWN),
    ("Left", Buttons.LEFT),
    ("Right", Buttons.RIGHT),
    ("Y", Buttons.Y),
    ("X", Buttons.X),
    ("B", Buttons.B),
    ("A", Buttons.A),
    ("L", Buttons.L),
    ("R", Buttons.R),
    ("Select", Buttons.SELECT),
    ("Start", Buttons.START),
)

#: The four mapping sets a port has, in the order Mesen tries them.
MAPPINGS = ("Mapping1", "Mapping2", "Mapping3", "Mapping4")

#: The controller types whose mappings are a pad's. A port set to a mouse or a
#: Super Scope has mappings all the same, for that peripheral's buttons.
PAD_TYPES = frozenset({"SnesController", "SnesRumbleController"})

#: What a file chooser offers.
FILTER = "Mesen configuration (settings.json);;JSON (*.json);;All files (*)"


class MesenConfigError(Exception):
    """A file that is not a MesenCE configuration, or not a readable one."""


@dataclass(frozen=True)
class MesenInput:
    """What one import found."""

    #: Where it was read from.
    path: Path

    #: Port 1's bindings, the four mapping sets unioned.
    bindings: Bindings

    #: What port 1 is set to. An import of a port that is not a pad is said,
    #: not refused: its mappings still hold keys.
    controller: str

    #: ``Input.ControllerDeadzoneSize`` as the multiplier Mesen applies, which
    #: :mod:`shiny_egg.pads` decides a pushed stick by.
    deadzone: float

    @property
    def is_pad(self) -> bool:
        """Whether port 1 is a controller rather than a peripheral."""
        return self.controller in PAD_TYPES


#: ``EmuSettings::GetControllerDeadzoneRatio``: the file keeps a slider step,
#: and this is the multiplier each step means.
DEADZONE_STEPS: Mapping[int, float] = {0: 0.5, 1: 0.75, 2: 1.0, 3: 1.25, 4: 1.5}

#: Mesen's default step, and what an unknown step reads as.
DEFAULT_STEP = 2
DEFAULT_DEADZONE = DEADZONE_STEPS[DEFAULT_STEP]


def deadzone_ratio(step: int) -> float:
    """What one slider step multiplies a stick's deadzone by."""
    return DEADZONE_STEPS.get(step, DEFAULT_DEADZONE)


def deadzone_step(ratio: float) -> int:
    """The step ``ratio`` is the multiplier of: :func:`deadzone_ratio`
    backwards, so a preference keeps the number the file uses."""
    return next(step for step, value in DEADZONE_STEPS.items() if value == ratio)


def read(path: Path) -> MesenInput:
    """Read ``path`` for port 1's bindings. :class:`MesenConfigError` for
    anything that is not a configuration binding something on a SNES port 1:
    importing nothing would look the same afterwards."""
    try:
        # utf-8-sig: Mesen writes a byte order mark.
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise MesenConfigError(f"{path} could not be read: {error}") from error
    try:
        document = json.loads(text)
    except ValueError as error:
        raise MesenConfigError(f"{path} is not valid JSON: {error}") from error
    if not isinstance(document, dict):
        raise MesenConfigError(f"{path} is not a Mesen configuration.")

    snes = document.get("Snes")
    port = snes.get("Port1") if isinstance(snes, dict) else None
    if not isinstance(port, dict):
        raise MesenConfigError(f"{path} has no SNES controller settings in it.")

    codes: dict[Buttons, tuple[int, ...]] = {}
    for field, button in FIELDS:
        codes[button] = tuple(_bound(port, field))
    if not any(codes.values()):
        raise MesenConfigError(f"{path} binds nothing on SNES port 1.")

    return MesenInput(
        path=path,
        bindings=Bindings(codes),
        controller=str(port.get("Type", "")),
        deadzone=_deadzone(document.get("Input")),
    )


def _bound(port: dict, field: str) -> Iterator[int]:
    """Every code bound to ``field`` across the port's four mapping sets, in
    order."""
    for name in MAPPINGS:
        mapping = port.get(name)
        if not isinstance(mapping, dict):
            continue
        code = mapping.get(field)
        # 0 is unbound; a hand-edited `true` is not code 1.
        if isinstance(code, int) and not isinstance(code, bool) and code > 0:
            yield code


def _deadzone(section: object) -> float:
    if not isinstance(section, dict):
        return DEFAULT_DEADZONE
    size = section.get("ControllerDeadzoneSize")
    if not isinstance(size, int) or isinstance(size, bool):
        return DEFAULT_DEADZONE
    return deadzone_ratio(size)


def known_locations() -> tuple[Path, ...]:
    """Where an installed MesenCE keeps its configuration, most likely first:
    ``ConfigManager.HomeFolder``'s non-portable answers, its own folder and
    the ``Mesen2`` one it inherits from. A portable install keeps the file
    beside its executable, so a caller offers a chooser too."""
    # Documents on Windows; elsewhere .NET's ApplicationData, which is
    # XDG_CONFIG_HOME or ~/.config.
    if sys.platform == "win32":
        base = Path.home() / "Documents"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return tuple(base / folder / SETTINGS_NAME for folder in ("MesenCE", "Mesen2"))


def find_settings() -> Path | None:
    """The first configuration :func:`known_locations` actually has, if any."""
    return next((path for path in known_locations() if path.is_file()), None)
