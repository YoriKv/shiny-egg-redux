"""The keys a row answers to, as tooltips and Help > Shortcuts say them; the
canvas's bare keys the View menu names, the keys the menus and the windows
both register, and the arrows' steps; :func:`canvas_modifiers` and
:func:`canvas_keys`, Shift and Ctrl for selecting and moving on the level
canvas as Editor Settings has them; :func:`window_keys`, a window's own
shortcuts; and :func:`asks_undo`, a field asked for Undo's or Redo's: what the
menus, the toolbars and the windows beside them share without importing the
menu bar."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QAction, QKeyEvent, QKeySequence
from PySide6.QtWidgets import QWidget

from shiny_egg.ui import editor_settings_dialog

#: A window key: a platform's standard key, one key, or several.
type Keys = QKeySequence.StandardKey | str | Sequence[QKeySequence.StandardKey | str]

#: View > Render Only's and Camera Preview's bare keys.
RENDER_ONLY_KEY = "0"
CAMERA_PREVIEW_KEY = "C"
#: Redo's keys.
REDO_KEYS = ("Ctrl+Y", "Ctrl+Shift+Z")
#: Zoom In's keys: the platform's, and Ctrl+= as well, since on most
#: keyboards + is Shift and =.
ZOOM_IN_KEYS = (QKeySequence.StandardKey.ZoomIn, "Ctrl+=")
ZOOM_OUT_KEY = QKeySequence.StandardKey.ZoomOut
ACTUAL_SIZE_KEY = "Ctrl+0"
#: The arrow keys, as the steps they take across and down.
ARROWS = {
    Qt.Key.Key_Left: (-1, 0),
    Qt.Key.Key_Right: (1, 0),
    Qt.Key.Key_Up: (0, -1),
    Qt.Key.Key_Down: (0, 1),
}
#: How far an arrow nudges a selected point, and Shift and an arrow, in the
#: picture's units.
ARROW_STEP, BIG_ARROW_STEP = 1, 8


def arrow_step(event: QKeyEvent) -> tuple[int, int] | None:
    """The step across and down ``event``'s arrow takes, Shift's when it is
    held; ``None`` for a key that is not an arrow."""
    step = ARROWS.get(event.key())
    if step is None:
        return None
    scale = (
        BIG_ARROW_STEP
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        else ARROW_STEP
    )
    return step[0] * scale, step[1] * scale


def canvas_modifiers(held: Qt.KeyboardModifier) -> Qt.KeyboardModifier:
    """``held`` as adding to the level canvas's selection and moving it read
    it: Shift and Ctrl exchanged where Editor Settings swaps them."""
    if not editor_settings_dialog.preferences().swap_shift_ctrl:
        return held
    shift = Qt.KeyboardModifier.ShiftModifier
    ctrl = Qt.KeyboardModifier.ControlModifier
    read = held & ~(shift | ctrl)
    if held & shift:
        read |= ctrl
    if held & ctrl:
        read |= shift
    return read


def canvas_keys(text: str) -> str:
    """``text``, which names the shipped keys of a gesture read through
    :func:`canvas_modifiers`, with the words Shift and Ctrl exchanged where
    Editor Settings swaps them."""
    if not editor_settings_dialog.preferences().swap_shift_ctrl:
        return text
    other = {"Shift": "Ctrl", "Ctrl": "Shift"}
    return re.sub(r"\b(?:Shift|Ctrl)\b", lambda found: other[found[0]], text)


def window_keys(
    window: QWidget, keys: Iterable[tuple[str, Keys, Callable[[], None]]]
) -> dict[str, QAction]:
    """Register each ``(text, keys, slot)`` as a shortcut of ``window``, live
    while it is the active window; each action under each of its keys."""
    actions: dict[str, QAction] = {}
    for text, key, slot in keys:
        action = QAction(text, window)
        if isinstance(key, (str, QKeySequence.StandardKey)):
            action.setShortcut(QKeySequence(key))
        else:
            action.setShortcuts([QKeySequence(one) for one in key])
        action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        action.triggered.connect(lambda _=False, slot=slot: slot())
        window.addAction(action)
        for sequence in action.shortcuts():
            actions[sequence.toString()] = action
    return actions


def asks_undo(event: QEvent) -> bool:
    """Whether ``event`` asks a field if it keeps Undo's or Redo's key for its
    own text: left ignored, the key is the window's shortcut."""
    return (
        event.type() == QEvent.Type.ShortcutOverride
        and isinstance(event, QKeyEvent)
        and any(
            event.matches(key)
            for key in (QKeySequence.StandardKey.Undo, QKeySequence.StandardKey.Redo)
        )
    )


def key_text(action: QAction) -> str:
    """Every key ``action`` answers to, registered or written after a tab in
    its label; ``""`` when it has none."""
    registered = [
        sequence.toString(QKeySequence.SequenceFormat.NativeText)
        for sequence in action.shortcuts()
    ]
    written = action.text().partition("\t")[2].strip()
    return " / ".join(part for part in (*registered, written) if part)


def keyed(tip: str, action: QAction) -> str:
    """``tip`` with ``action``'s keys after it, as a button's tooltip says
    them."""
    keys = key_text(action)
    return f"{tip} ({keys})" if keys else tip


def label_text(action: QAction) -> str:
    """The name a row goes by, without its key or its mnemonic mark: its
    ``guideLabel`` where it has one."""
    text = action.property("guideLabel") or action.text().partition("\t")[0]
    # "&" marks the mnemonic and "&&" is an ampersand: drop the mark, keep
    # what follows it.
    return re.sub(r"&(.)", r"\1", text).strip()
