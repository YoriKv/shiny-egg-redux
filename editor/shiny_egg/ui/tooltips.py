"""Every tooltip at most :data:`MAX_WIDTH` wide, word-wrapped to it.

Qt shows a tip in its private ``QTipLabel``, a top-level ``QLabel``, and
wraps a plain-text tip only once it is wider than the screen. :class:`TipWrap`
watches that label from the application and narrows it before it is seen. A
new label is laid out and placed while hidden, and its ``Resize`` and ``Show``
arrive as it is shown, so the narrowed label is placed again; a label reused
for new text sends its ``Resize`` inside ``QToolTip.showText``, before Qt
places it, so Qt places the final size.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QRect
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QApplication, QLabel

#: The widest a tooltip is drawn, in pixels.
MAX_WIDTH = 600

#: Where Qt puts a tip beside the cursor: right of it, and the room above it.
_RIGHT, _ABOVE = 2, 24


class TipWrap(QObject):
    """The application's event filter that narrows each tooltip."""

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._busy = False

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        kind = event.type()
        if kind not in (QEvent.Type.Show, QEvent.Type.Resize):
            return False
        if self._busy or not watched.inherits("QTipLabel"):
            return False
        self._busy = True
        try:
            before = watched.geometry()
            # A hidden label's Resize is the one Qt sends as it shows it.
            placed = kind == QEvent.Type.Resize and watched.isVisible()
            if _narrow(watched) and not placed:
                _place(watched, before)
        finally:
            self._busy = False
        return False


def install(app: QApplication) -> TipWrap:
    """Narrow every tooltip ``app`` shows from now on."""
    wrap = TipWrap(app)
    app.installEventFilter(wrap)
    return wrap


def _narrow(label: QLabel) -> bool:
    """Fit ``label`` within :data:`MAX_WIDTH`; whether it was resized."""
    if label.wordWrap():
        # Rich text, which Qt wraps at a width of its own choosing.
        wide = label.width() > MAX_WIDTH
    else:
        wide = label.sizeHint().width() > MAX_WIDTH
    label.setMaximumWidth(MAX_WIDTH)
    if not wide:
        return False
    label.setWordWrap(True)
    label.resize(MAX_WIDTH, label.heightForWidth(MAX_WIDTH))
    return True


def _place(label: QLabel, before: QRect) -> None:
    """Put ``label``, which Qt placed at ``before`` for its old size, beside
    the cursor as Qt would for its new size."""
    cursor = QCursor.pos()
    room = QGuiApplication.screenAt(cursor).geometry()
    width, height = label.width(), label.height()
    x = cursor.x() + _RIGHT
    if x + width > room.right() + 1:
        x = cursor.x() - 4 - width
    if before.top() <= cursor.y():
        y = before.bottom() + 1 - height
    elif before.top() + height <= room.bottom() + 1:
        y = before.top()
    else:
        y = cursor.y() - _ABOVE - height
    tip = QRect(QPoint(x, y), label.size())
    tip.moveLeft(max(room.left(), min(tip.left(), room.right() + 1 - width)))
    tip.moveTop(max(room.top(), min(tip.top(), room.bottom() + 1 - height)))
    label.move(tip.topLeft())
