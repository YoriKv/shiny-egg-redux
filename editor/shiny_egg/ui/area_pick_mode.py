"""The main window alone while an area pick is in hand on the level canvas.

:class:`AreaPickMode` hides every other window of the application for the
pick -- hidden, never closed, so each keeps its state and place -- and
filters the application's input so that only the canvas's view takes it:
its left button for the pick, its right button and Escape to put it down,
its middle button and Space to pan, its wheel, scroll bars and scrolling
keys, and the zoom rows the mode is handed. Every other press, wheel and key
is dropped, and every other shortcut: a shortcut arrives at its action or
``QShortcut`` as ``QEvent.Shortcut``, through the filter. While a modal
dialog is up, Qt's own modality holds and the filter steps aside.
:meth:`AreaPickMode.end` shows the windows again, the one that was active
active again over them.
"""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QDockWidget, QToolBar, QWidget

from shiny_egg.ui.messages import bring_forward

#: The window types hidden: a window or a dialog, never a menu or a tooltip.
_WINDOWS = (Qt.WindowType.Window, Qt.WindowType.Dialog, Qt.WindowType.Tool)
#: The input judged; a release, a move or a hover changes nothing a press
#: has not begun. A key is judged as it is offered to the shortcuts too,
#: which is where the menu bar takes Alt.
_KEY_EVENTS = (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress)
_INPUT = (
    *_KEY_EVENTS,
    QEvent.Type.MouseButtonPress,
    QEvent.Type.MouseButtonDblClick,
    QEvent.Type.Wheel,
    QEvent.Type.ContextMenu,
)
_BUTTONS = (
    Qt.MouseButton.LeftButton,
    Qt.MouseButton.RightButton,
    Qt.MouseButton.MiddleButton,
)
#: The view's keys: Escape puts the pick down, the rest scroll or pan.
_KEYS = frozenset(
    {
        Qt.Key.Key_Escape,
        Qt.Key.Key_Left,
        Qt.Key.Key_Right,
        Qt.Key.Key_Up,
        Qt.Key.Key_Down,
        Qt.Key.Key_PageUp,
        Qt.Key.Key_PageDown,
        Qt.Key.Key_Space,
    }
)


class AreaPickMode(QObject):
    def __init__(self, window: QWidget, zooms: Iterable[QAction]) -> None:
        """The mode for ``window``, the main window, whose ``zooms`` rows
        keep their shortcuts through a pick."""
        super().__init__(window)
        self._window = window
        self._zooms = tuple(zooms)
        self._view: QWidget | None = None
        self._hidden: list[QWidget] = []
        self._active: QWidget | None = None

    @property
    def active(self) -> bool:
        return self._view is not None

    def start(self, view: QWidget) -> None:
        """A pick is in hand on ``view``, the canvas's: hide the other
        windows and take the input."""
        self._view = view
        self._active = QApplication.activeWindow()
        self._hidden = [
            widget
            for widget in QApplication.topLevelWidgets()
            if widget is not self._window
            and widget.isVisible()
            and widget.windowType() in _WINDOWS
            # The main window's own, floating: its chrome, not a window.
            and not isinstance(widget, QDockWidget | QToolBar)
        ]
        for widget in self._hidden:
            widget.hide()
        QApplication.instance().installEventFilter(self)

    def end(self) -> None:
        """The pick is put down: give the input back and show the windows
        hidden, the one active before active again."""
        QApplication.instance().removeEventFilter(self)
        hidden, active = self._hidden, self._active
        self._view, self._hidden, self._active = None, [], None
        for widget in hidden:
            widget.show()
        if active is not None:
            bring_forward(active)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        kind = event.type()
        if kind == QEvent.Type.Shortcut:
            return QApplication.activeModalWidget() is None and not any(
                watched is zoom for zoom in self._zooms
            )
        if (
            kind not in _INPUT
            or not isinstance(watched, QWidget)
            or QApplication.activeModalWidget() is not None
        ):
            return False
        view = self._view
        if watched is not view and not view.isAncestorOf(watched):
            return True
        if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            return event.button() not in _BUTTONS
        if kind in _KEY_EVENTS:
            return event.key() not in _KEYS
        return False
