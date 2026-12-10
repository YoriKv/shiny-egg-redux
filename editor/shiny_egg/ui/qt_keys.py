"""Qt key events in Mesen's numbering.

The test window's pad is bound in :mod:`shiny_egg.mesen_keys`' codes, so a
key event is translated on the way in and nothing past it sees a ``Qt.Key``.

**The translation is one to many.** Qt reports Shift, Control, Alt and Meta
without a side, so each holds both of Mesen's codes and a binding to either
fires; Return and Enter are two Qt keys and one Mesen code. Qt reports the
keypad as the main keyboard's keys with
:attr:`~PySide6.QtCore.Qt.KeyboardModifier.KeypadModifier`, where Mesen
numbers it apart, so :func:`mesen_codes` is told which it was.
"""

from __future__ import annotations

from PySide6.QtCore import Qt

# The letters, the digits and the function keys are contiguous in both
# numberings.
_LETTERS = {int(Qt.Key.Key_A) + n: (44 + n,) for n in range(26)}
_DIGITS = {int(Qt.Key.Key_0) + n: (34 + n,) for n in range(10)}
_FUNCTION = {int(Qt.Key.Key_F1) + n: (90 + n,) for n in range(24)}

#: Qt key code to the Mesen codes it holds, for the main keyboard.
QT_TO_MESEN: dict[int, tuple[int, ...]] = {
    **_LETTERS,
    **_DIGITS,
    **_FUNCTION,
    int(Qt.Key.Key_Backspace): (2,),
    int(Qt.Key.Key_Tab): (3,),
    int(Qt.Key.Key_Clear): (5,),
    int(Qt.Key.Key_Return): (6,),
    int(Qt.Key.Key_Enter): (6,),
    int(Qt.Key.Key_Pause): (7,),
    int(Qt.Key.Key_CapsLock): (8,),
    int(Qt.Key.Key_Escape): (13,),
    int(Qt.Key.Key_Space): (18,),
    int(Qt.Key.Key_PageUp): (19,),
    int(Qt.Key.Key_PageDown): (20,),
    int(Qt.Key.Key_End): (21,),
    int(Qt.Key.Key_Home): (22,),
    int(Qt.Key.Key_Left): (23,),
    int(Qt.Key.Key_Up): (24,),
    int(Qt.Key.Key_Right): (25,),
    int(Qt.Key.Key_Down): (26,),
    int(Qt.Key.Key_Print): (30,),
    int(Qt.Key.Key_Insert): (31,),
    int(Qt.Key.Key_Delete): (32,),
    int(Qt.Key.Key_Help): (33,),
    int(Qt.Key.Key_Menu): (72,),
    int(Qt.Key.Key_NumLock): (114,),
    int(Qt.Key.Key_ScrollLock): (115,),
    # The four Qt reports without a side: both of Mesen's.
    int(Qt.Key.Key_Shift): (116, 117),
    int(Qt.Key.Key_Control): (118, 119),
    int(Qt.Key.Key_Alt): (120, 121),
    int(Qt.Key.Key_Meta): (70, 71),
    int(Qt.Key.Key_AltGr): (121,),
    int(Qt.Key.Key_Semicolon): (140,),
    int(Qt.Key.Key_Equal): (141,),
    int(Qt.Key.Key_Comma): (142,),
    int(Qt.Key.Key_Minus): (143,),
    int(Qt.Key.Key_Period): (144,),
    int(Qt.Key.Key_Slash): (145,),
    int(Qt.Key.Key_QuoteLeft): (146,),
    int(Qt.Key.Key_BracketLeft): (149,),
    int(Qt.Key.Key_Backslash): (150,),
    int(Qt.Key.Key_BracketRight): (151,),
    int(Qt.Key.Key_Apostrophe): (152,),
}

#: The same for a key with the keypad modifier, for the keys a keypad has;
#: any other is looked up in :data:`QT_TO_MESEN`.
KEYPAD_TO_MESEN: dict[int, tuple[int, ...]] = {
    **{int(Qt.Key.Key_0) + n: (74 + n,) for n in range(10)},
    int(Qt.Key.Key_Asterisk): (84,),
    int(Qt.Key.Key_Plus): (85,),
    int(Qt.Key.Key_Minus): (87,),
    int(Qt.Key.Key_Period): (88,),
    int(Qt.Key.Key_Slash): (89,),
    # A keypad with Num Lock off sends these for its digits: the numpad's
    # codes, not the arrow cluster's.
    int(Qt.Key.Key_Insert): (74,),
    int(Qt.Key.Key_End): (75,),
    int(Qt.Key.Key_Down): (76,),
    int(Qt.Key.Key_PageDown): (77,),
    int(Qt.Key.Key_Left): (78,),
    int(Qt.Key.Key_Clear): (79,),
    int(Qt.Key.Key_Right): (80,),
    int(Qt.Key.Key_Home): (81,),
    int(Qt.Key.Key_Up): (82,),
    int(Qt.Key.Key_PageUp): (83,),
    int(Qt.Key.Key_Delete): (88,),
}


def mesen_codes(key: int, keypad: bool = False) -> tuple[int, ...]:
    """The Mesen codes ``key`` holds; empty if it has none. ``key`` is an
    ``int``, as an event's key may be a value ``Qt.Key`` does not name."""
    if keypad:
        found = KEYPAD_TO_MESEN.get(key)
        if found is not None:
            return found
    return QT_TO_MESEN.get(key, ())
