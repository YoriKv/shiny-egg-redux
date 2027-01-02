"""A combo of a stated width whose popup has a search field and headings.

:class:`SearchableComboBox` is a ``QComboBox`` with its popup replaced: the
items stay in its own model, and ``setCurrentIndex``, ``activated`` and the
closed box's arrow keys are Qt's. A heading is an item that cannot be chosen.
The popup lists the rows holding every word typed, with their icons and tool
tips, under the headings that still have one, and Return chooses the row
highlighted. The highlight follows the arrow keys, the pointer and, where
Editor Settings says so, the wheel, and each row it lands on is
``highlighted`` with its combo row, as Qt's own popup says it;
``popup_closed`` is said as the popup goes, chosen from or not.

A combo given an ``offer`` also turns what is typed into rows of their own,
above the rest, the first of them highlighted: ``offer`` answers each row's
text and key, none for no row, and choosing one emits ``typed`` with its key
and leaves the selection alone.

A combo given a ``label`` is a menu of actions rather than a selection: closed
it reads the label, in the text's own color, after its ``label_icon`` if it
has one, and a pick emits ``activated`` with no row made current, so closed,
a stepping key opens the popup and a typed letter does nothing.

A :class:`StillComboBox` is one Editor Settings can keep the wheel from
turning while it is closed, a :class:`StillPlainComboBox` the same of Qt's own
combo, for a few choices that need no search, and a :class:`StillSpinBox` a
spin box it turns only while it has the keyboard. :func:`fill_offered` fills
the first with the files a setting takes.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from PySide6.QtCore import QEvent, QModelIndex, QObject, QPoint, QSize, Qt, Signal
from PySide6.QtGui import (
    QHideEvent,
    QIcon,
    QKeyEvent,
    QStandardItem,
    QStandardItemModel,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QListView,
    QSizePolicy,
    QSpinBox,
    QStyle,
    QStyleOptionComboBox,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.text_search import holds_words
from shiny_egg.ui import editor_settings_dialog
from shiny_egg.ui.keys import asks_undo
from shiny_egg.ui.messages import filter_line
from shiny_egg.ui.picture_view import WheelSteps

#: A heading's item data: a sentinel, so no stored value finds one.
_HEADING = object()
#: A popup row's role for the combo row it stands for; a heading has none.
_SOURCE_ROW = Qt.ItemDataRole.UserRole + 1
#: The ``_SOURCE_ROW`` of a row offered for what is typed.
_TYPED = -1
#: An offered row's role for its key.
_KEY = Qt.ItemDataRole.UserRole + 2
#: The keys that open a closed menu of actions, where Qt would step a row.
_OPENING_KEYS = frozenset(
    {
        Qt.Key.Key_Up,
        Qt.Key.Key_Down,
        Qt.Key.Key_PageUp,
        Qt.Key.Key_PageDown,
        Qt.Key.Key_Home,
        Qt.Key.Key_End,
        Qt.Key.Key_Space,
    }
)
#: The rows the popup shows before it scrolls.
MAX_VISIBLE_ROWS = 16


def _style_heading(item: QStandardItem) -> None:
    """Bold and disabled: neither a click nor Qt's own stepping stops on it."""
    font = item.font()
    font.setBold(True)
    item.setFont(font)
    item.setFlags(Qt.ItemFlag.NoItemFlags)


class _SearchPopup(QFrame):
    """The popup of one opening: a search field over the combo's rows."""

    def __init__(self, combo: SearchableComboBox) -> None:
        super().__init__(combo, Qt.WindowType.Popup)
        self._combo = combo
        #: Whether it opened above the combo, and so grows upward.
        self._above = False
        #: Whether :meth:`_highlight` is making its row current and in view.
        self._scrolling = False
        self.setFrameShape(QFrame.Shape.StyledPanel)
        column = QVBoxLayout(self)
        column.setContentsMargins(2, 2, 2, 2)
        column.setSpacing(2)
        self.search = filter_line("Search")
        self.search.textChanged.connect(self.rebuild)
        self.search.returnPressed.connect(self._activate)
        # The arrow keys, and the wheel where it steps, steer the list while
        # the caret stays in the field.
        self.search.installEventFilter(self)
        column.addWidget(self.search)
        self.view = QListView()
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.view.setIconSize(combo.iconSize())
        self.model = QStandardItemModel(self.view)
        self.view.setModel(self.model)
        self.view.clicked.connect(self._choose)
        self.view.setMouseTracking(True)
        self.view.entered.connect(self._entered)
        self.view.viewport().installEventFilter(self)
        column.addWidget(self.view)
        #: The wheel's part notches, where it steps the highlight.
        self._wheel = WheelSteps()

    def open(self) -> None:
        self.rebuild("")
        self._place()
        self.show()
        self.search.setFocus(Qt.FocusReason.PopupFocusReason)

    def labels(self) -> list[str]:
        return [self.model.item(row).text() for row in range(self.model.rowCount())]

    def rebuild(self, text: str) -> None:
        """List the rows offered for ``text``, then the rows holding every
        word of it, each heading only once a row under it is listed."""
        combo = self._combo
        self.model.clear()
        for offered, key in combo.offer(text) if combo.offer else ():
            item = QStandardItem(offered)
            item.setData(_TYPED, _SOURCE_ROW)
            item.setData(key, _KEY)
            self.model.appendRow(item)
        heading = -1
        for row in range(combo.count()):
            if combo.is_heading(row):
                heading = row
                continue
            if not holds_words(combo.itemText(row), text):
                continue
            if heading >= 0:
                item = QStandardItem(combo.itemText(heading))
                _style_heading(item)
                self.model.appendRow(item)
                heading = -1
            self._append(combo.itemText(row), row)
        self._highlight(self._row_to_highlight())
        self._fit()

    def step(self, delta: int) -> None:
        """Move the highlight ``delta`` choices along, over the headings."""
        row = self.view.currentIndex().row()
        step = 1 if delta > 0 else -1
        for _ in range(abs(delta)):
            at = row + step
            while 0 <= at < self.model.rowCount() and self._source(at) is None:
                at += step
            if not 0 <= at < self.model.rowCount():
                break
            row = at
        self._highlight(row)

    def _append(self, text: str, source: int) -> None:
        """A row of ``text`` standing for combo row ``source``, with its icon
        and tool tip."""
        item = QStandardItem(text)
        item.setData(source, _SOURCE_ROW)
        item.setIcon(self._combo.itemIcon(source))
        item.setToolTip(self._combo.itemData(source, Qt.ItemDataRole.ToolTipRole) or "")
        self.model.appendRow(item)

    def _source(self, row: int) -> int | None:
        return self.model.item(row).data(_SOURCE_ROW)

    def _row_to_highlight(self) -> int:
        """The first row offered, else the combo's current row, else the
        first choice; -1 with none."""
        sources = [self._source(row) for row in range(self.model.rowCount())]
        for wanted in (_TYPED, self._combo.currentIndex()):
            if wanted in sources:
                return sources.index(wanted)
        return next(
            (row for row, source in enumerate(sources) if source is not None), -1
        )

    def _highlight(self, row: int) -> None:
        index = self.model.index(row, 0)
        # Making a row current scrolls to it, and the scroll moves the rows
        # under a still pointer, which Qt hears as the pointer entering
        # another row: that is not the person's.
        self._scrolling = True
        self.view.setCurrentIndex(index)
        self.view.scrollTo(index, QAbstractItemView.ScrollHint.EnsureVisible)
        self._scrolling = False
        source = index.data(_SOURCE_ROW) if index.isValid() else None
        if source is not None and source != _TYPED:
            self._combo.highlighted.emit(source)

    def _entered(self, index: QModelIndex) -> None:
        """The pointer is over ``index``: highlighted, unless a heading or
        the rows scrolled under it by a highlight's own scroll."""
        if not self._scrolling and index.data(_SOURCE_ROW) is not None:
            self._highlight(index.row())

    def _fit(self) -> None:
        """Size the popup to its rows, up to :data:`MAX_VISIBLE_ROWS`, keeping
        the edge that touches the combo where it is."""
        bottom = self.geometry().bottom()
        rows = self.model.rowCount()
        unit = (
            self.view.sizeHintForRow(0)
            if rows
            else self.view.fontMetrics().height() + 4
        )
        shown = max(1, min(rows, MAX_VISIBLE_ROWS))
        self.view.setFixedHeight(shown * unit + 2 * self.view.frameWidth())
        # A top-level's minimum size follows its layout only once the layout
        # activates; until then a shorter list could not shrink the frame.
        self.layout().activate()
        height = self.sizeHint().height()
        y = bottom - height + 1 if self._above else self.y()
        self.setGeometry(self.x(), y, self.width(), height)

    def _place(self) -> None:
        """Under the combo, as wide as its longest row; above it where the
        screen ends first."""
        combo = self._combo
        scroll_bar = self.view.verticalScrollBar().sizeHint().width()
        width = max(combo.width(), self.view.sizeHintForColumn(0) + scroll_bar + 8)
        self.resize(width, self.sizeHint().height())
        top = combo.mapToGlobal(QPoint(0, 0))
        screen = combo.screen().availableGeometry()
        x = max(screen.left(), min(top.x(), screen.right() - self.width() + 1))
        y = top.y() + combo.height()
        if y + self.height() > screen.bottom():
            above = top.y() - self.height()
            if above >= screen.top():
                y, self._above = above, True
            else:
                y = max(screen.top(), screen.bottom() - self.height() + 1)
        self.move(x, y)

    def _activate(self) -> None:
        index = self.view.currentIndex()
        if index.isValid():
            self._choose(index)

    def _choose(self, index: QModelIndex) -> None:
        source = index.data(_SOURCE_ROW)
        if source == _TYPED:
            self._combo.choose_offered(index.data(_KEY))
        elif source is not None:
            self._combo.choose(source)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        if watched is self.search and isinstance(event, QKeyEvent):
            if event.type() == QEvent.Type.KeyPress:
                return self._search_key(event.key())
        # The search field and the list's viewport: the list's scroll bar
        # keeps its own wheel.
        if isinstance(event, QWheelEvent):
            return self._wheel_steps(event)
        return super().eventFilter(watched, event)

    def _wheel_steps(self, event: QWheelEvent) -> bool:
        """Whether ``event`` was the highlight's, to step as the arrow keys
        do: where Editor Settings says the wheel steps an open dropdown."""
        if not editor_settings_dialog.preferences().wheel_steps_popup:
            return False
        steps = self._wheel.steps(event)
        if steps is None:
            return False
        if steps:
            self.step(-steps)
        return True

    def _search_key(self, key: int) -> bool:
        """Whether ``key``, pressed in the search field, was the list's."""
        steps = {
            Qt.Key.Key_Down: 1,
            Qt.Key.Key_Up: -1,
            Qt.Key.Key_PageDown: MAX_VISIBLE_ROWS,
            Qt.Key.Key_PageUp: -MAX_VISIBLE_ROWS,
        }
        if key in steps:
            self.step(steps[key])
            return True
        if key == Qt.Key.Key_Escape:
            self._combo.hidePopup()
            return True
        return False

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802 - Qt override
        """A click outside hides the popup without asking the combo."""
        super().hideEvent(event)
        self._combo.hidePopup()


class SearchableComboBox(QComboBox):
    #: The key of the row offered for what is typed, chosen.
    typed = Signal(object)
    #: The popup went, chosen from or not.
    popup_closed = Signal()

    def __init__(self, sample: str, parent: QWidget | None = None) -> None:
        """A combo as wide as ``sample`` needs, whatever it holds."""
        super().__init__(parent)
        self._sample = sample
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        #: The rows a typed text is offered as, above the rest, each its
        #: text and key: see the module.
        self.offer: Callable[[str], Sequence[tuple[str, object]]] | None = None
        #: What the closed box always reads, with no row made current by a
        #: pick: see the module.
        self.label: str | None = None
        #: What the closed box shows before its label; null for nothing.
        self.label_icon = QIcon()
        #: The popup while it is open.
        self.popup: _SearchPopup | None = None

    def add_category(self, title: str) -> None:
        """Append a heading: the items added after it fall under it."""
        self.addItem(title, _HEADING)
        row = self.count() - 1
        _style_heading(self.model().item(row))
        # The first item of an empty combo becomes current.
        if self.currentIndex() == row:
            self.setCurrentIndex(-1)

    def is_heading(self, row: int) -> bool:
        return self.itemData(row) is _HEADING

    def choose(self, row: int) -> None:
        """Close the popup on its pick: ``row`` as Qt's popup would choose
        it, re-picked or not."""
        self.hidePopup()
        if self.label is None:
            self.setCurrentIndex(row)
        self.activated.emit(row)
        self.textActivated.emit(self.itemText(row))

    def choose_offered(self, key: object) -> None:
        """Close the popup on its pick: the row offered with ``key``."""
        self.hidePopup()
        self.typed.emit(key)

    def initStyleOption(self, option: QStyleOptionComboBox) -> None:  # noqa: N802 - Qt override
        super().initStyleOption(option)
        if self.label is not None:
            option.currentText = self.label
            option.currentIcon = self.label_icon
        # The box is as wide as its sample, not its entry: a longer one is
        # elided, where the style would cut it mid-letter.
        field = self.style().subControlRect(
            QStyle.ComplexControl.CC_ComboBox,
            option,
            QStyle.SubControl.SC_ComboBoxEditField,
            self,
        )
        option.currentText = self.fontMetrics().elidedText(
            option.currentText, Qt.TextElideMode.ElideRight, field.width()
        )

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        metrics = self.fontMetrics()
        contents = QSize(metrics.horizontalAdvance(self._sample), metrics.height())
        if self.label is not None and not self.label_icon.isNull():
            # As Qt's own sizeHint makes room for an item's icon.
            icon = self.iconSize()
            contents = QSize(
                contents.width() + icon.width() + 4,
                max(contents.height(), icon.height()),
            )
        return self.style().sizeFromContents(
            QStyle.ContentsType.CT_ComboBox, option, contents, self
        )

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return self.sizeHint()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        # A menu of actions has no row to step to: Qt's stepping and its
        # type-ahead would pick one unseen. A stepping key opens the popup.
        if self.label is None:
            super().keyPressEvent(event)
        elif event.key() in _OPENING_KEYS:
            self.showPopup()
        elif event.text():
            event.ignore()
        else:
            super().keyPressEvent(event)

    def showPopup(self) -> None:  # noqa: N802 - Qt override
        if self.popup is None:
            self.popup = _SearchPopup(self)
            self.popup.open()

    def hidePopup(self) -> None:  # noqa: N802 - Qt override
        popup, self.popup = self.popup, None
        if popup is not None:
            popup.hide()
            popup.deleteLater()
        super().hidePopup()
        if popup is not None:
            self.popup_closed.emit()


class StillCombo:
    """What a dropdown mixes in, before Qt's class, for Editor Settings to
    keep the wheel from turning it while closed: a notch over it then scrolls
    what holds it, where it would choose a row, as Qt's own does."""

    def wheel_turns(self) -> bool:
        """Whether a notch over the closed dropdown chooses a row."""
        return editor_settings_dialog.preferences().wheel_turns_dropdowns

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 - Qt override
        if self.wheel_turns():
            super().wheelEvent(event)
        else:
            event.ignore()


class StillComboBox(StillCombo, SearchableComboBox):
    """A :class:`SearchableComboBox` that is a :class:`StillCombo`. One with a
    ``label`` never turns: a menu of actions has no value to turn."""

    def wheel_turns(self) -> bool:
        return self.label is None and super().wheel_turns()


class StillPlainComboBox(StillCombo, QComboBox):
    """Qt's own combo, as wide as its longest row, that is a
    :class:`StillCombo`."""


def fill_offered(
    box: StillComboBox,
    first: Sequence[tuple[str, int]],
    heading: str,
    offered: Mapping[int, tuple[str, str]],
    current: int,
    kept: Callable[[], tuple[str, str]],
) -> None:
    """Fill a file dropdown, unheard: each of ``first``, a text and its
    data; under ``heading`` each file ``offered`` by number, its name and
    its purpose, which is its tooltip; and where ``current`` is none of
    those, it under the heading and name ``kept`` gives. ``current``'s entry
    is made current."""
    box.blockSignals(True)
    box.clear()
    for text, data in first:
        box.addItem(text, data)
    box.add_category(heading)
    for number, (name, purpose) in offered.items():
        box.addItem(f"{name}  {purpose}", number)
        box.setItemData(box.count() - 1, purpose, Qt.ItemDataRole.ToolTipRole)
    if box.findData(current) < 0:
        keeping, name = kept()
        box.add_category(keeping)
        box.addItem(name, current)
    box.setCurrentIndex(box.findData(current))
    box.blockSignals(False)


class StillSpin:
    """What a spin box mixes in, before Qt's class, for the wheel to turn it
    only while it has the keyboard: a notch over it otherwise scrolls what
    holds it. A value is committed on Enter, on leaving it and on a step,
    not per key typed (:meth:`hold_still`), and Undo and Redo are the field's
    own only while it holds text not committed: otherwise the window's."""

    def hold_still(self, tip: str) -> None:
        """Set the box up so, tipped ``tip``."""
        self.setKeyboardTracking(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip(tip)

    def _typing(self) -> bool:
        """Whether the text shown is not the committed value's."""
        committed = self.textFromValue(self.value())
        return self.text() != f"{self.prefix()}{committed}{self.suffix()}"

    def event(self, event: QEvent) -> bool:
        if asks_undo(event) and not self._typing():
            event.ignore()
            return True
        return super().event(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 - Qt override
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()

    def show_value(self, value: float) -> None:
        """Show ``value`` without committing it."""
        self.blockSignals(True)
        self.setValue(value)
        self.blockSignals(False)


class StillSpinBox(StillSpin, QSpinBox):
    """A :class:`StillSpin` of whole numbers."""

    def __init__(self, highest: int, tip: str = "", lowest: int = 0) -> None:
        super().__init__()
        self.setRange(lowest, highest)
        self.hold_still(tip)
