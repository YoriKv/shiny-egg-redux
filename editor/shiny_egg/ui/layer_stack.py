"""A level mode's layers drawn as a pile of bars, front of the screen at the
top: one :class:`~shiny_egg.header_catalog.Stack`, only to look at.

Each bar is its text on its layer's color: the bright shade for a layer's
priority tiles alone, the muted one for the rest. A blended layer's bars are
hatched. The colors are fixed, not the theme's, and each bar's text is black
or white, whichever reads on it. A caption, if the stack has one, is a
wrapped note under the pile, or beside it in a wide stack. Beside it,
the one-line note naming the value's SNES background mode.
``docs/editor/header.md`` is the design.
"""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QBoxLayout, QLabel, QSizePolicy, QWidget

from shiny_egg.header_catalog import Stack
from shiny_egg.ui.messages import note

#: A bar's width, and the room above and below its text, in logical pixels.
BAR_WIDTH = 128
BAR_PADDING = 3
#: The gap between two bars.
BAR_GAP = 2
#: The gap between the bars and a caption beside them.
CAPTION_GAP = 10
#: Each layer's two shades: muted for its ordinary or combined bars, bright
#: for its priority tiles alone.
SHADES = {
    "L1": (QColor("#7fa37f"), QColor("#2fbf45")),
    "L2": (QColor("#7f93b3"), QColor("#2f7fef")),
    "L3": (QColor("#b89870"), QColor("#ff8c1a")),
    "Sprites": (QColor("#9a9a9a"), QColor("#c8c8c8")),
}
#: The bar's edge: its shade this much darker, in Qt's percent.
EDGE_DARKER = 140
#: Above this lightness (0-255) a bar's text is black, else white.
LIGHT_TEXT_BELOW = 150
#: The line naming a value's SNES background mode.
MODE_TEXT = "SNES mode {mode}"
#: A blended bar's diagonals: their spacing and their half-transparent ink.
HATCH_STEP = 6
HATCH_INK = QColor(255, 255, 255, 120)


def mode_line(mode: int) -> QLabel:
    """The SNES background mode a value sets, as a note of one line whose
    height is fixed, so nothing asks a wrapped label for it."""
    line = note()
    line.setWordWrap(False)
    set_mode(line, mode)
    line.setFixedHeight(line.sizeHint().height())
    return line


def set_mode(line: QLabel, mode: int) -> None:
    """Make :func:`mode_line` ``line`` read ``mode``."""
    line.setText(MODE_TEXT.format(mode=mode))


class LayerStack(QWidget):
    """One stack: its bars, then its caption under them, as wide as the
    bars; or, with ``wide``, the caption beside the bars, top-aligned, in the
    rest of the room the stack is given."""

    def __init__(self, parent: QWidget | None = None, *, wide: bool = False) -> None:
        super().__init__(parent)
        self.bars = _Bars()
        self.caption = note()
        self._wide = wide
        top = Qt.AlignmentFlag.AlignTop
        if wide:
            layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
            layout.setSpacing(CAPTION_GAP)
            layout.addWidget(self.bars, 0, top | Qt.AlignmentFlag.AlignLeft)
            layout.addWidget(self.caption, 1, top)
        else:
            self.caption.setFixedWidth(BAR_WIDTH)
            layout = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
            layout.setSpacing(2)
            layout.addWidget(self.bars, 0, Qt.AlignmentFlag.AlignLeft)
            layout.addWidget(self.caption)
        layout.setContentsMargins(0, 0, 0, 0)
        # The caption wraps, so the height follows the width.
        self.setSizePolicy(
            QSizePolicy.Policy.Preferred if wide else QSizePolicy.Policy.Fixed,
            QSizePolicy.Policy.Minimum,
        )
        self.set_stack(Stack(()))

    def set_stack(self, stack: Stack) -> None:
        """Show ``stack``."""
        self.stack = stack
        self.bars.set_stack(stack)
        self.bars.setVisible(bool(stack.bars))
        self.caption.setText(stack.caption)
        self.caption.setVisible(bool(stack.caption))
        pile = self.bars.sizeHint().height() if stack.bars else 0
        if self._wide:
            # Never shorter than the pile: a layout short of room squeezes
            # the caption beside it, not the bars.
            self.setMinimumHeight(pile)
        else:
            # The pile and the caption at the caption's own width, fixed: a
            # wrapped label's hint is for another width, so a layout left to
            # ask it is short and squeezes the bars.
            caption = self.caption.heightForWidth(BAR_WIDTH) if stack.caption else 0
            gap = self.layout().spacing() if pile and caption else 0
            self.setFixedHeight(pile + gap + caption)

    @property
    def texts(self) -> list[str]:
        """The bars' texts, front first."""
        return list(self.stack.bars)

    @property
    def priority(self) -> list[bool]:
        """Whether each bar is drawn in its layer's bright shade."""
        return [Stack.priority(bar) for bar in self.stack.bars]

    @property
    def blended(self) -> list[bool]:
        """Whether each bar is drawn hatched."""
        return [Stack.layer(bar) == self.stack.blend for bar in self.stack.bars]


class _Bars(QWidget):
    """The pile of bars, painted."""

    def __init__(self) -> None:
        super().__init__()
        self._stack = Stack(())
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_stack(self, stack: Stack) -> None:
        self._stack = stack
        self.updateGeometry()
        self.update()

    def _bar_height(self) -> int:
        return self.fontMetrics().height() + 2 * BAR_PADDING

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        count = len(self._stack.bars)
        return QSize(
            BAR_WIDTH, max(0, count * (self._bar_height() + BAR_GAP) - BAR_GAP)
        )

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return self.sizeHint()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        height = self._bar_height()
        for number, bar in enumerate(self._stack.bars):
            layer = Stack.layer(bar)
            shade = SHADES[layer][Stack.priority(bar)]
            where = QRect(0, number * (height + BAR_GAP), BAR_WIDTH, height)
            painter.fillRect(where, shade)
            if layer == self._stack.blend:
                _hatch(painter, where)
            painter.setPen(QPen(shade.darker(EDGE_DARKER), 1))
            painter.drawRect(where.adjusted(0, 0, -1, -1))
            light = shade.lightness() > LIGHT_TEXT_BELOW
            painter.setPen(
                QColor(Qt.GlobalColor.black if light else Qt.GlobalColor.white)
            )
            painter.drawText(where, Qt.AlignmentFlag.AlignCenter, bar)
        painter.end()


def _hatch(painter: QPainter, where: QRect) -> None:
    """Rule ``where`` with diagonals: a see-through layer."""
    painter.save()
    painter.setClipRect(where)
    painter.setPen(QPen(HATCH_INK, 1))
    for start in range(0, where.width() + where.height(), HATCH_STEP):
        painter.drawLine(
            where.left() + start,
            where.top(),
            where.left() + start - where.height(),
            where.bottom(),
        )
    painter.restore()
