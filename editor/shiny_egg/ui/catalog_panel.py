"""What the object and sprite lists share: a filter box and three switches
over a list, a Shift+click that seeks a row's uses, a click that arms it, and the
picture of the row the pointer rests on.

:class:`CatalogPanel` owns the widgets and their wiring, the word test of
the filter, unpicking a row once what it arms is no longer in hand, and the
hover: a row whose picture is held shows it at once
(:class:`~shiny_egg.ui.hover_preview.HoverPreview`); one without asks for it
(:attr:`CatalogPanel.wants_preview`) once the pointer has rested on it for
:data:`~shiny_egg.ui.hover_preview.REST_MS`. A subclass fills the list,
decides what its first switch keeps, what arming or seeking a row means and
what a row's picture is keyed by
(:mod:`~shiny_egg.ui.object_panel`, :mod:`~shiny_egg.ui.sprite_panel`).
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from typing import Any

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QHideEvent, QImage, QMouseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.edit import Level
from shiny_egg.text_search import holds_words
from shiny_egg.ui.editing_kinds import Editors
from shiny_egg.ui.hover_preview import REST_MS, HoverPreview
from shiny_egg.ui.messages import filter_line
from shiny_egg.ui.settings import load_bool_setting, save_bool_setting

#: The item role of the text a row is filtered by.
SOUGHT = Qt.ItemDataRole.UserRole + 1

#: The last line of a row's tooltip.
SEEK_TIP = "Shift+click to find where it is used"


#: The third switch's words, the same in both lists.
EXITS_SWITCH = "Starts an exit"


def remembered_switch(text: str, tip: str, key: str) -> QCheckBox:
    """A switch, off until it is first turned on, remembered under ``key``."""
    switch = QCheckBox(text)
    switch.setToolTip(tip)
    switch.setChecked(load_bool_setting(key, False))
    switch.toggled.connect(lambda on: save_bool_setting(key, on))
    return switch


class ShiftClicks(QObject):
    """Takes a Shift+click on a row of ``rows`` for itself and hands the row
    to ``seek``: the click selects nothing and arms nothing."""

    def __init__(
        self, rows: QListWidget, seek: Callable[[QListWidgetItem], None]
    ) -> None:
        super().__init__(rows)
        self._rows = rows
        self._seek = seek
        #: A Shift+press was taken: its release is too.
        self._taken = False
        rows.viewport().installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        if not isinstance(event, QMouseEvent):
            return False
        kind = event.type()
        if kind == QEvent.Type.MouseButtonRelease:
            taken, self._taken = self._taken, False
            return taken
        if kind not in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            return False
        if not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            return False
        item = self._rows.itemAt(event.position().toPoint())
        if item is None:
            return False
        self._taken = True
        self._seek(item)
        return True


class CatalogPanel(QWidget):
    """A filter box over ``kept``, ``used`` and ``exits`` side by side, over
    the list.

    The subclass calls :meth:`_listen` once its own state is set, to follow
    the current tab's editor from then on."""

    #: A row was Shift+clicked: the target to find the uses of.
    sought = Signal(object)
    #: The pointer rested on a row with no picture: the row's key.
    wants_preview = Signal(object)

    def __init__(
        self,
        editors: Editors,
        hint: str,
        kept: QCheckBox,
        used: QCheckBox,
        exits: QCheckBox,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._editors = editors
        #: The document the rows were last filtered for.
        self._document: Level | None = None
        self.filter = filter_line(hint)
        self.filter.textChanged.connect(lambda: self._narrow())
        self.used = used
        self.exits = exits
        for switch in (kept, used, exits):
            switch.toggled.connect(lambda: self._narrow())
        self.list = QListWidget()
        self.list.itemClicked.connect(self._arm)
        self.list.itemActivated.connect(self._arm)
        ShiftClicks(self.list, self._seek)
        #: The pictures given, by row key, and the row the pointer is on.
        self._previews: dict[Hashable, QImage] = {}
        self._resting: QListWidgetItem | None = None
        self.preview = HoverPreview(self)
        self._rest = QTimer(self)
        self._rest.setSingleShot(True)
        self._rest.setInterval(REST_MS)
        self._rest.timeout.connect(self._ask_for_preview)
        # The viewport is what the mouse events arrive at.
        self.list.viewport().setMouseTracking(True)
        self.list.viewport().installEventFilter(self)
        self.list.itemEntered.connect(self._hovered)
        switches = QHBoxLayout()
        switches.addWidget(kept)
        switches.addWidget(used)
        switches.addWidget(exits)
        switches.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.filter)
        layout.addLayout(switches)
        layout.addWidget(self.list)

    def _listen(self) -> None:
        self._editors.changed.connect(self._follow)
        self._follow()

    @property
    def rows(self) -> list[str]:
        """The rows the filter leaves showing, headings included."""
        return [item.text() for item in self._items() if not item.isHidden()]

    def _items(self) -> list[QListWidgetItem]:
        return [self.list.item(row) for row in range(self.list.count())]

    def _wanted(self) -> str:
        """What is typed, every word of which a row's text must hold."""
        return self.filter.text()

    @staticmethod
    def _holds_words(item: QListWidgetItem, wanted: str) -> bool:
        return holds_words(item.data(SOUGHT), wanted)

    def _unpick(self) -> None:
        """Show no row as picked once what it arms is not in hand."""
        picked = self.list.currentItem()
        editor = self._editors.editor
        if picked is not None and (
            editor is None
            or not self._arms(editor.armed, picked.data(Qt.ItemDataRole.UserRole))
        ):
            self.list.setCurrentItem(None)

    # -- the hover picture ----------------------------------------------------

    def set_preview(self, key: Hashable, image: QImage) -> None:
        """Hold ``image`` as the picture of the row of ``key``, shown now if
        the pointer is on it."""
        self._previews[key] = image
        if self._resting is not None and self._key(self._resting) == key:
            self._show_preview()

    def drop_previews(self) -> None:
        """Hold no picture: the row the pointer is on asks again once it
        rests."""
        self._previews.clear()
        if self._resting is not None:
            self._show_preview()

    def rest_again(self) -> None:
        """The row the pointer is on, when it has no picture, asks again
        once it has rested: its ask is not running or waiting."""
        if self._resting is not None and self._key(self._resting) not in self._previews:
            self._show_preview()

    def set_preview_base(self, color: QColor) -> None:
        """Show a picture's transparent pixels as ``color``."""
        self.preview.set_base(color)

    def _hovered(self, item: QListWidgetItem) -> None:
        if item is self._resting:
            return
        if self._key(item) is None:
            self._hide_preview()
            return
        self._resting = item
        self._show_preview()

    def _show_preview(self) -> None:
        """Show the resting row's picture, or rest before asking for it."""
        if not self.isVisible():
            return
        image = self._previews.get(self._key(self._resting))
        if image is None:
            self.preview.hide()
            self._rest.start()
            return
        self._rest.stop()
        self.preview.show_image(
            image, QRect(self.mapToGlobal(QPoint(0, 0)), self.size()), QCursor.pos()
        )

    def _ask_for_preview(self) -> None:
        resting = self._resting
        if resting is None or not self.isVisible():
            return
        key = self._key(resting)
        if key not in self._previews:
            self.wants_preview.emit(key)

    def _hide_preview(self) -> None:
        """Put the picture down and forget the row, so no ask goes out for
        it."""
        self._rest.stop()
        self._resting = None
        self.preview.hide()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        """The pointer left the list, or is on no row of it."""
        kind = event.type()
        if kind == QEvent.Type.Leave or (
            kind == QEvent.Type.MouseMove
            and self.list.itemAt(event.position().toPoint()) is None
        ):
            self._hide_preview()
        return False

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802 - Qt override
        self._hide_preview()
        super().hideEvent(event)

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt override
        """Disabled, with no document, it shows no picture."""
        if event.type() == QEvent.Type.EnabledChange and not self.isEnabled():
            self._hide_preview()
        super().changeEvent(event)

    def _narrow(self) -> None:
        """Hide the rows :meth:`_sift` leaves out, and the picture with the
        row the pointer is on."""
        self._sift()
        if self._resting is not None and self._resting.isHidden():
            self._hide_preview()

    def _clear(self) -> None:
        """Empty the list, and forget the row the pointer is on with it."""
        self._hide_preview()
        self.list.clear()

    # -- the subclass's --------------------------------------------------------

    def _follow(self) -> None:
        raise NotImplementedError

    def _sift(self) -> None:
        raise NotImplementedError

    def _key(self, item: QListWidgetItem) -> Hashable | None:
        """What the picture of ``item``'s row is keyed by; ``None`` for a row
        with none."""
        raise NotImplementedError

    def _arms(self, armed: Sequence[Any], data: Any) -> bool:
        """Whether ``armed`` is what the row of ``data`` takes in hand."""
        raise NotImplementedError

    def _seek(self, item: QListWidgetItem) -> None:
        raise NotImplementedError

    def _arm(self, item: QListWidgetItem) -> None:
        raise NotImplementedError
