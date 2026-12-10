"""What holds each SNES button, and the set the editor ships with.

A binding is a :class:`~shiny_egg.play_request.Buttons` member and the
:mod:`shiny_egg.mesen_keys` codes that hold it. Codes rather than Qt keys:
the keyboard (:mod:`shiny_egg.ui.qt_keys`) and a gamepad
(:mod:`shiny_egg.pads`) are both translated into them on the way in, so one
set answers for both, and an imported MesenCE configuration is written in
them, so an import is a read rather than a conversion.

**A button has a list of codes**, and is held when any of them is down
(:meth:`Bindings.held`): Mesen's four mapping sets per port, both Shifts on
Select.

Qt-free.
"""

from __future__ import annotations

import json
from collections.abc import Container, Iterable, Mapping
from dataclasses import dataclass

from shiny_egg.play_request import Buttons

#: The twelve buttons in the order a person reads a pad: the d-pad, the face
#: buttons in their diamond, the shoulders, the two in the middle.
#: :class:`Buttons`' own order is the shift register's.
BUTTON_ORDER: tuple[Buttons, ...] = (
    Buttons.UP,
    Buttons.DOWN,
    Buttons.LEFT,
    Buttons.RIGHT,
    Buttons.Y,
    Buttons.X,
    Buttons.B,
    Buttons.A,
    Buttons.L,
    Buttons.R,
    Buttons.SELECT,
    Buttons.START,
)


@dataclass(frozen=True)
class Bindings:
    """Which codes hold which buttons. A button with no codes is one nothing
    presses, which is what an imported configuration that left it unbound
    means."""

    codes: Mapping[Buttons, tuple[int, ...]]

    def __post_init__(self) -> None:
        # Zero is Mesen's "unbound": kept, it would be a code that never
        # fires. Repeats are dropped, order kept.
        object.__setattr__(
            self,
            "codes",
            {
                button: tuple(dict.fromkeys(code for code in bound if code))
                for button, bound in self.codes.items()
            },
        )

    def for_button(self, button: Buttons) -> tuple[int, ...]:
        """The codes that hold ``button``, in the order they were bound."""
        return self.codes.get(button, ())

    def held(self, down: Container[int]) -> Buttons:
        """Every button ``down`` holds. Recomputed from what is down rather
        than folded key by key, so releasing one of two keys bound to a button
        does not release the button."""
        held = Buttons.NONE
        for button, bound in self.codes.items():
            if any(code in down for code in bound):
                held |= button
        return held

    def bound_codes(self) -> frozenset[int]:
        """Every code this set uses: a key outside it is not the pad's, and
        falls through to the window's shortcuts."""
        return frozenset(code for bound in self.codes.values() for code in bound)

    def replace(self, button: Buttons, codes: Iterable[int]) -> Bindings:
        """This set with ``button`` bound to ``codes`` instead."""
        return Bindings({**self.codes, button: tuple(codes)})

    def to_json(self) -> str:
        """The form the preference store keeps: keyed by button name, so a
        stored set does not depend on :class:`Buttons`' numbering."""
        return json.dumps(
            {button.name: list(self.for_button(button)) for button in BUTTON_ORDER},
            separators=(",", ":"),
        )

    @classmethod
    def from_json(cls, text: str) -> Bindings | None:
        """Read :meth:`to_json` back; ``None`` if ``text`` is not that, as a
        store edited by hand may hold anything. A document with one button
        that is not a list of codes is not read at all: half of it beside the
        defaults would be a set nobody chose."""
        try:
            stored = json.loads(text)
        except ValueError:
            return None
        if not isinstance(stored, dict):
            return None
        codes: dict[Buttons, tuple[int, ...]] = {}
        for button in BUTTON_ORDER:
            bound = stored.get(button.name)
            if bound is None:
                continue
            if not isinstance(bound, list) or not all(
                isinstance(code, int) and not isinstance(code, bool) for code in bound
            ):
                return None
            codes[button] = tuple(bound)
        return cls(codes) if codes else None


#: The layout SNES emulators have shipped with for twenty years: arrows, Z and
#: X for Y and B (run and jump), A and S for X and A, Q and W for the
#: shoulders, Enter for Start. Both Enters are one Mesen code; both Shifts
#: are Select.
DEFAULT_BINDINGS = Bindings(
    {
        Buttons.UP: (24,),  # Up Arrow
        Buttons.DOWN: (26,),  # Down Arrow
        Buttons.LEFT: (23,),  # Left Arrow
        Buttons.RIGHT: (25,),  # Right Arrow
        Buttons.Y: (69,),  # Z
        Buttons.B: (67,),  # X
        Buttons.X: (44,),  # A
        Buttons.A: (62,),  # S
        Buttons.L: (60,),  # Q
        Buttons.R: (66,),  # W
        Buttons.START: (6,),  # Enter
        Buttons.SELECT: (116, 117),  # Left Shift, Right Shift
    }
)
