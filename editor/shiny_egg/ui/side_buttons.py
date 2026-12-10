"""The mouse's side buttons, Back and Forward anywhere in the main window.

A press is caught by an application event filter before any widget sees it:
a widget that takes presses (the canvas, a list, the tab bar) would otherwise
keep it, and a press arrives at the widget under the pointer, not the one
with the keyboard. Only presses in the window, a dock or the toolbar count,
floating or not; another window (the test window, a dialog) keeps its own.
A side button pressed while another button is held, as under a pan or a
drag, does nothing and is not passed on, so the gesture goes on as it was.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QDockWidget, QMainWindow, QToolBar, QWidget

#: The events a side button arrives in, all kept from the widgets. A second
#: press soon after the first comes as a press and then a double-click: the
#: press alone is a step.
_EVENTS = (
    QEvent.Type.MouseButtonPress,
    QEvent.Type.MouseButtonDblClick,
    QEvent.Type.MouseButtonRelease,
)
SIDE_BUTTONS = Qt.MouseButton.BackButton | Qt.MouseButton.ForwardButton


class SideButtons(QObject):
    def __init__(
        self,
        window: QMainWindow,
        back: Callable[[], object],
        forward: Callable[[], object],
    ) -> None:
        """Run ``back`` and ``forward`` on the side buttons pressed over
        ``window``; filtering the application's events from now on."""
        super().__init__(window)
        self._window = window
        self._steps = {
            Qt.MouseButton.BackButton: back,
            Qt.MouseButton.ForwardButton: forward,
        }
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        if (
            event.type() not in _EVENTS
            or event.button() not in self._steps
            or not isinstance(watched, QWidget)
            or not self._in_window(watched)
        ):
            return super().eventFilter(watched, event)
        others = event.buttons() & ~SIDE_BUTTONS
        if (
            event.type() == QEvent.Type.MouseButtonPress
            and others == Qt.MouseButton.NoButton
        ):
            self._steps[event.button()]()
        return True

    def _in_window(self, widget: QWidget) -> bool:
        """Whether ``widget`` is in the window, or in one of its docks or
        its toolbar floating apart."""
        top = widget.window()
        return top is self._window or (
            isinstance(top, (QDockWidget, QToolBar))
            and top.parentWidget() is self._window
        )
