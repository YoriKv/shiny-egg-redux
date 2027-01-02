"""What every scrolled picture view shares: the pan and the shrink.

:class:`Panner` drags a scroll area's picture with the pointer: with the
middle button, or with the left one while Space is held. Space is heard
wherever the keyboard is in the application and never taken from the widget
that has it, so the hand is already up when the pointer arrives. The pointer
is an open hand while Space is held and a closed one during a pan, over
whatever cursor its widget had, which comes back after. The level canvas's
view, the tile sheets' area and the Exits Map's each keep one.

:func:`zoom_text` is a zoom as every zoom box names it; :class:`ZoomBox`
is such a box, a row per step.

:func:`scroll_lines` scrolls a bar by a turn of the wheel, as Qt's own does
for a bare one; :func:`scroll_across` is Shift and the wheel in each, across
where Qt's own pages down. :class:`WheelSteps` is a turn of the wheel as whole
steps. :class:`PictureArea` is a scroll area with them, Ctrl and the
wheel zooming where a bare wheel scrolls, or in a view that follows Editor
Settings the reverse where it says so; and with a :class:`Panner`'s drag
where it keeps one. Each view zooms and anchors in its own way.
:func:`padding` is how far the level canvas's view and the Exits Map's pad
their picture, so a corner can be scrolled to the middle.

:func:`past_drag` is when a held button's press becomes a drag, in the
level canvas, the Tilemap Editor's sheets and the Exits Map alike.

:func:`block_average` is how a picture is drawn below 1x: every block of
picture pixels averaged into the one physical pixel that shows it.
"""

from __future__ import annotations

from collections.abc import Sequence
from math import floor
from typing import TYPE_CHECKING, cast

from PySide6.QtCore import QEvent, QObject, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QImage, QMouseEvent, QPainter, QWheelEvent
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QComboBox,
    QScrollArea,
    QScrollBar,
    QWidget,
)

from shiny_egg.ui import editor_settings_dialog

if TYPE_CHECKING:
    from shiny_egg.ui.canvas import CanvasView

#: One detent of a mouse wheel, in Qt's eighths of a degree.
WHEEL_NOTCH = 120
#: How far a held button travels, in logical pixels on either axis, before
#: the press is a drag and not a click.
DRAG_THRESHOLD = 4


def past_drag(start: QPointF, now: QPointF) -> bool:
    """Whether a button held from ``start`` to ``now`` has traveled
    :data:`DRAG_THRESHOLD` on either axis: a drag, not a click."""
    travelled = now - start
    return max(abs(travelled.x()), abs(travelled.y())) >= DRAG_THRESHOLD


def zoom_text(zoom: float) -> str:
    """A zoom as the person reads it, in percent: ``12.5%``, ``200%``."""
    return f"{zoom * 100:g}%"


class ZoomBox(QComboBox):
    """A row per zoom of ``steps``, picking one for the view it drives
    (:meth:`drive`); :meth:`set_zoom` shows the one in effect."""

    def __init__(self, steps: Sequence[float], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._steps = tuple(steps)
        for step in self._steps:
            self.addItem(zoom_text(step))
        self.setToolTip("Zoom")

    def set_zoom(self, zoom: float) -> None:
        self.setCurrentIndex(self._steps.index(zoom))

    def drive(self, view: CanvasView) -> None:
        """Zoom ``view`` to the row picked, and follow its zoom."""
        self.activated.connect(lambda at: view.set_zoom(self._steps[at]))
        view.zoom_changed.connect(self.set_zoom)


def scroll_lines(bar: QScrollBar, event: QWheelEvent) -> None:
    """Scroll ``bar`` by ``event``'s turn up or down, the platform's lines a
    notch, and accept it: Qt's own pages where Shift or Ctrl is held."""
    event.accept()
    lines = event.angleDelta().y() / WHEEL_NOTCH
    bar.setValue(
        bar.value() - round(lines * QApplication.wheelScrollLines() * bar.singleStep())
    )


def scroll_across(area: QAbstractScrollArea, event: QWheelEvent) -> bool:
    """Scroll ``area`` across by ``event`` where Shift is held, and say
    whether it was: a picture wider than its view wants across."""
    if not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
        return False
    scroll_lines(area.horizontalScrollBar(), event)
    return True


class WheelSteps:
    """A turn of the wheel as whole steps, of a zoom or of a highlight. A
    touchpad reports fractions of a notch, banked until they make a step."""

    def __init__(self) -> None:
        self._banked = 0

    def steps(self, event: QWheelEvent) -> int | None:
        """The steps ``event`` completes, up positive, and the event
        accepted; ``None`` where it turns neither up nor down, for the
        widget to scroll by, banking nothing."""
        delta = event.angleDelta().y()
        if not delta:
            return None
        event.accept()
        self._banked += delta
        steps = int(self._banked / WHEEL_NOTCH)
        self._banked -= steps * WHEEL_NOTCH
        return steps


def padding(extent: int, kept: float) -> int:
    """The padding on an axis of a view ``extent`` pixels long that keeps
    ``kept`` pixels of the picture in view however far it is scrolled, or
    half the view where those are wider than that."""
    return floor(extent - min(kept, extent / 2))


def block_average(image: QImage, per: int, fill: QColor | Qt.GlobalColor) -> QImage:
    """``image`` with every ``per`` by ``per`` block averaged into one pixel;
    a part block past its edge averages in ``fill``. A painter's smooth
    scale samples instead, and drops a lone pixel at a quarter; and a
    nearest-neighbor one turns a dither into one of its colors."""
    width = -(-image.width() // per)
    height = -(-image.height() // per)
    if (image.width(), image.height()) != (width * per, height * per):
        padded = QImage(
            width * per, height * per, QImage.Format.Format_ARGB32_Premultiplied
        )
        padded.fill(fill)
        painter = QPainter(padded)
        painter.drawImage(0, 0, image)
        painter.end()
        image = padded
    return image.scaled(
        width,
        height,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


class Panner(QObject):
    """Drag-to-pan for ``area``, whose mouse events it is handed: the hand
    is drawn on ``hand``, and :attr:`handed` says whether the hand is up, so
    a picture can leave the pointer to the pan meanwhile.

    The area is its parent and nothing here refers back to it: a reference
    would close a cycle with the area's own to its panner, and a closed
    view's pictures would wait for the cyclic collector."""

    #: The hand went up or came down.
    handed = Signal(bool)

    def __init__(self, area: QAbstractScrollArea, hand: QWidget) -> None:
        super().__init__(area)
        self._hand = hand
        #: A pan under way: where it was pressed in the viewport, and the
        #: scroll bars' values there; the button that ends it.
        self._pan: tuple[QPointF, int, int] | None = None
        self._button = Qt.MouseButton.NoButton
        #: Space is held, with the keyboard anywhere in the application.
        self._space = False
        #: The hand is up, and the widget's own cursor while it is.
        self._handed = False
        self._cursor: QCursor | None = None
        QApplication.instance().installEventFilter(self)

    @property
    def _area(self) -> QAbstractScrollArea:
        return cast(QAbstractScrollArea, self.parent())

    @property
    def panning(self) -> bool:
        return self._pan is not None

    def hold_space(self, held: bool) -> None:
        """Space went down or came up: while it is held the pointer is a
        hand, and a left drag pans."""
        if held != self._space:
            self._space = held
            self._show_hand()

    def pan_from(self, at: QPointF) -> None:
        """A button that pans went down at viewport point ``at``: the picture
        is held there until :meth:`pan_end`."""
        self._pan = (
            QPointF(at),
            self._area.horizontalScrollBar().value(),
            self._area.verticalScrollBar().value(),
        )
        self._show_hand()

    def pan_to(self, at: QPointF) -> None:
        """The pointer is at ``at``: with a pan under way, the picture goes
        with it as far as the scroll bars allow."""
        if self._pan is None:
            return
        start, across, down = self._pan
        self._area.horizontalScrollBar().setValue(across - round(at.x() - start.x()))
        self._area.verticalScrollBar().setValue(down - round(at.y() - start.y()))

    def pan_end(self) -> None:
        self._pan = None
        self._show_hand()

    # -- the area's mouse events ----------------------------------------------

    def press(self, event: QMouseEvent) -> bool:
        """Start a pan for a button that pans; whether it did."""
        button = event.button()
        pans = button == Qt.MouseButton.MiddleButton or (
            self._space and button == Qt.MouseButton.LeftButton
        )
        if self._pan is not None or not pans:
            return False
        self._button = button
        self.pan_from(event.position())
        return True

    def move(self, event: QMouseEvent) -> None:
        self.pan_to(event.position())

    def release(self, event: QMouseEvent) -> bool:
        """End the pan its button started; whether it did."""
        if self._pan is None or event.button() != self._button:
            return False
        self.pan_end()
        return True

    # -- the hand --------------------------------------------------------------

    def _show_hand(self) -> None:
        hand = self._hand
        handed = self._space or self._pan is not None
        if handed and not self._handed:
            self._cursor = (
                hand.cursor()
                if hand.testAttribute(Qt.WidgetAttribute.WA_SetCursor)
                else None
            )
        elif not handed and self._handed:
            if self._cursor is None:
                hand.unsetCursor()
            else:
                hand.setCursor(self._cursor)
        self._handed = handed
        self.handed.emit(handed)
        if handed:
            hand.setCursor(
                Qt.CursorShape.OpenHandCursor
                if self._pan is None
                else Qt.CursorShape.ClosedHandCursor
            )

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        """The application's events, watched and never taken: Space arms the
        hand wherever the keyboard is."""
        kind = event.type()
        if kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
                self.hold_space(
                    kind == QEvent.Type.KeyPress
                    and self._area.isVisible()
                    # Not under a gesture: the picture would never hear its end.
                    and QApplication.mouseButtons() == Qt.MouseButton.NoButton
                )
        elif kind == QEvent.Type.ApplicationDeactivate:
            # Space let go in another application is never heard here.
            self.hold_space(False)
        return super().eventFilter(watched, event)


class PictureArea(QScrollArea):
    """A scroll area over a picture. A bare wheel scrolls down and Ctrl's
    zooms by whole steps through :meth:`_wheel_zoom`, which a view supplies,
    or the reverse in a view that follows Editor Settings where it has the
    wheel zoom, read at each turn (:attr:`wheel_follows_setting`); Shift's
    scrolls across either way (:func:`scroll_across`). A view that keeps a
    :class:`Panner` sets :attr:`panner`, and the area hands it the mouse."""

    #: The drag that pans, where the view keeps one.
    panner: Panner | None = None
    #: Whether the wheel's scroll and zoom swap as Editor Settings has it; a
    #: view scrolled mostly down keeps the bare wheel for that.
    wheel_follows_setting = False

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._wheel = WheelSteps()

    def _wheel_zoom(self, steps: int, at: QPointF) -> None:
        """Zoom ``steps`` whole steps, in where positive, for a turn of the
        wheel at viewport point ``at``."""
        raise NotImplementedError

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self.panner is None or not self.panner.press(event):
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self.panner is not None:
            self.panner.move(event)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self.panner is None or not self.panner.release(event):
            super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 - Qt override
        if scroll_across(self, event):
            return
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        swapped = (
            self.wheel_follows_setting
            and editor_settings_dialog.preferences().wheel_zooms
        )
        if ctrl == swapped:
            if ctrl:
                scroll_lines(self.verticalScrollBar(), event)
            else:
                super().wheelEvent(event)
            return
        steps = self._wheel.steps(event)
        if steps is None:
            super().wheelEvent(event)
        elif steps:
            self._wheel_zoom(
                steps, self.viewport().mapFromGlobal(event.globalPosition())
            )
