"""A header field's reference: a card per value, its heading over its
:class:`~shiny_egg.ui.layer_stack.LayerStack`, opened by the ``?`` beside the
field's combo (:class:`~shiny_egg.ui.header_fields.HeaderFields`).

The words are the field's ``reference`` in ``resources/header-metadata.json``
(:class:`~shiny_egg.header_catalog.Reference`). The card of the value the
document holds is outlined. Under each stack, buttons opening the example
levels that still hold the value
(:class:`~shiny_egg.ui.sample_levels.SampleLevels`).
``docs/editor/header.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.header_catalog import FieldInfo
from shiny_egg.header_guide import value_text
from shiny_egg.ui.layer_stack import BAR_WIDTH, LayerStack, mode_line
from shiny_egg.ui.messages import close_box, heading
from shiny_egg.ui.sample_levels import SampleLevels

#: Cards across.
COLUMNS = 4
#: The most of the screen, across and down, the window starts out at.
SCREEN_SHARE = 0.85
#: A card's frame, in logical pixels.
OUTLINE = 2


class ReferenceWindow(QDialog):
    """What each of field ``info``'s values does, a card each, its example
    levels' buttons calling ``open_level``. The field is ``width`` bits
    wide, which sets the digits of a value's hex."""

    def __init__(
        self,
        info: FieldInfo,
        width: int,
        open_level: Callable[[int], object],
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        reference = info.reference
        self.setWindowTitle(f"{APP_NAME} - {reference.title}")
        #: The value of each card, in order.
        self.values = list(info.offers(width))
        #: Each value's card, its heading, its SNES mode line and its stack,
        #: in order.
        self.cards: list[QFrame] = []
        self.headings: list[QLabel] = []
        self.modes: list[QLabel] = []
        self.stacks: list[LayerStack] = []
        self.samples: list[SampleLevels] = []
        self._marked: int | None = None

        intro = QLabel(reference.intro)
        intro.setWordWrap(True)
        grid_page = QWidget()
        grid = QGridLayout(grid_page)
        grid.setSpacing(8)
        top = Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        for number, value in enumerate(self.values):
            named = info.values[value]
            card = QFrame()
            card.setFrameStyle(QFrame.Shape.Box | QFrame.Shadow.Plain)
            card.setLineWidth(OUTLINE)
            column = QVBoxLayout(card)
            column.setContentsMargins(6, 6, 6, 6)
            column.setSpacing(4)
            title = heading(value_text(value, width, named.name))
            title.setWordWrap(True)
            title.setFixedWidth(BAR_WIDTH)
            title.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            mode = mode_line(named.reference.mode)
            stack = LayerStack()
            stack.set_stack(named.reference)
            shown_in = SampleLevels(open_level, BAR_WIDTH)
            column.addWidget(title)
            column.addWidget(mode)
            column.addWidget(stack)
            column.addWidget(shown_in)
            column.addStretch()
            grid.addWidget(card, number // COLUMNS, number % COLUMNS, top)
            self.cards.append(card)
            self.headings.append(title)
            self.modes.append(mode)
            self.stacks.append(stack)
            self.samples.append(shown_in)
        # Every heading as tall as the tallest, so the stacks of a row start
        # level; fixed, as a wrapped label's hint is for another width.
        tallest = max(title.heightForWidth(BAR_WIDTH) for title in self.headings)
        for title in self.headings:
            title.setFixedHeight(tallest)
        self._outline(None)
        self._scroll = scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(grid_page)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(scroll, 1)
        buttons = close_box(self)
        layout.addWidget(buttons)
        self._fit(grid_page, scroll)

    def _fit(self, page: QWidget, scroll: QScrollArea) -> None:
        """Start as large as the grid wants, at most :data:`SCREEN_SHARE` of
        the screen each way: the grid scrolls."""
        layout = self.layout()
        margins = layout.contentsMargins()
        wanted = page.sizeHint()
        screen = self.screen().availableGeometry()
        across = min(
            wanted.width()
            + scroll.verticalScrollBar().sizeHint().width()
            + margins.left()
            + margins.right(),
            int(screen.width() * SCREEN_SHARE),
        )
        inner = across - margins.left() - margins.right()
        down = wanted.height() + margins.top() + margins.bottom()
        for number in range(layout.count()):
            part = layout.itemAt(number).widget()
            if part is scroll:
                continue
            down += layout.spacing() + (
                part.heightForWidth(inner)
                if isinstance(part, QLabel)
                else part.sizeHint().height()
            )
        self.resize(across, min(down, int(screen.height() * SCREEN_SHARE)))

    def _outline(self, value: int | None) -> None:
        """Every card has its frame, so marking moves nothing: the held
        value's in the highlight color, the others in the window's."""
        for held, card in zip(self.values, self.cards, strict=True):
            card.setForegroundRole(
                QPalette.ColorRole.Highlight
                if held == value
                else QPalette.ColorRole.Window
            )

    def set_samples(self, by_value: Mapping[int, tuple[tuple[int, str], ...]]) -> None:
        """Under each card's stack, the buttons of its value's examples in
        ``by_value``; none for a value it lacks."""
        for value, shown_in in zip(self.values, self.samples, strict=True):
            shown_in.set_samples(by_value.get(value, ()))

    def mark(self, value: int) -> None:
        """Outline the card of ``value`` and no other, and scroll to it; none
        for a value with no card."""
        self._marked = value if value in self.values else None
        self._outline(self._marked)
        if self._marked is not None:
            self._scroll.ensureWidgetVisible(self.cards[self.values.index(value)])

    @property
    def marked(self) -> int | None:
        """The value whose card is outlined; ``None`` for none."""
        return self._marked
