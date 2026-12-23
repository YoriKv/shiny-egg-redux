"""``ReadingOverlay``: a veil over a widget while what it shows is read again,
with a message and a busy bar, so a long reading does not look like a stuck
window.

The window says when a reading begins and when it ends; the overlay shows
only for one that outlasts :data:`SHOW_DELAY_MS`. While it shows, the widget
under it is disabled and takes neither the mouse nor the keyboard, and what
it holds, its fields and its selection, stays as it is.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QKeyEvent, QPainter, QPaintEvent, QPalette
from PySide6.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget
from shiboken6 import isValid

#: How long a reading runs before the overlay shows, so a fast one does not
#: flash.
SHOW_DELAY_MS = 300
#: How much of the veil's color covers what is under it, of 255.
VEIL_ALPHA = 215
#: The busy bar's width, in average characters.
BAR_COLUMNS = 40


class ReadingOverlay(QWidget):
    """``message`` over ``target``, between :meth:`begin` and :meth:`end`.

    It is made once ``target`` has its parent, and is that parent's child
    too: a child of ``target`` would be disabled with it."""

    def __init__(self, target: QWidget, message: str) -> None:
        super().__init__(target.parentWidget())
        self._target = target
        #: What had the keyboard in ``target`` as the overlay took it.
        self._focused: QWidget | None = None
        # A child widget's click would otherwise reach the window under it.
        self.setAttribute(Qt.WidgetAttribute.WA_NoMousePropagation)
        self.message = QLabel(message)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)  # a reading does not say how far it is
        self.bar.setFixedWidth(self.fontMetrics().averageCharWidth() * BAR_COLUMNS)
        column = QVBoxLayout(self)
        column.addStretch(1)
        column.addWidget(self.message)
        column.addWidget(self.bar, 0, Qt.AlignmentFlag.AlignHCenter)
        column.addStretch(1)
        self._delay = QTimer(self)
        self._delay.setSingleShot(True)
        self._delay.setInterval(SHOW_DELAY_MS)
        self._delay.timeout.connect(self._cover)
        self.hide()
        target.installEventFilter(self)

    def begin(self) -> None:
        """A reading began. One that replaces another still running keeps
        the first one's delay, or the overlay already shown."""
        if self.isHidden() and not self._delay.isActive():
            self._delay.start()

    def end(self) -> None:
        """The reading landed, failed or is no longer wanted: ``target`` is
        usable again, the keyboard back where it was in it unless the person
        moved it meanwhile. Nothing to do with no reading begun."""
        self._delay.stop()
        if self.isHidden():
            return
        self._target.setEnabled(True)
        focused, self._focused = self._focused, None
        # A field may be gone: a window can refill while it reads.
        if (
            focused is not None
            and isValid(focused)
            and self.window().focusWidget() is self
        ):
            focused.setFocus()
        self.hide()

    def _cover(self) -> None:
        self.setGeometry(self._target.geometry())
        self.show()
        self.raise_()
        # Before the target is disabled: Qt would move the keyboard on to the
        # next button, which the Space of a name being typed would press.
        focused = self.window().focusWidget()
        if focused is not None and (
            focused is self._target or self._target.isAncestorOf(focused)
        ):
            self._focused = focused
            self.setFocus()
        self._target.setEnabled(False)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        if event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Move,
            QEvent.Type.Show,
        ):
            self.setGeometry(self._target.geometry())
        return False

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        """Take every key but Esc, which still closes the window; Tab goes
        on to what is not covered."""
        if event.key() == Qt.Key.Key_Escape:
            event.ignore()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        veil = self.palette().color(QPalette.ColorRole.Window)
        veil.setAlpha(VEIL_ALPHA)
        QPainter(self).fillRect(event.rect(), veil)
