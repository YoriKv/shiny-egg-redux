"""What the object and sprite lists share: a filter box and three switches
over a list, a Shift+click that seeks a row's uses, a click that arms it, and
each row's picture.

:class:`CatalogPanel` owns the widgets and their wiring, the word test of
the filter, unpicking a row once what it arms is no longer in hand, and the
pictures it is given (:mod:`~shiny_egg.ui.catalog_previews` gives them). A
row with a picture key shows a thumbnail of its picture left of its name, in
a box of the size File > Editor Settings picks
(:meth:`CatalogPanel.set_thumbnail_size`: :data:`THUMBNAIL_BOX` times the
size's factor) that is empty until the picture is held, so names never
shift; a heading has none, and at a size of None no row has one. The
thumbnail keeps the picture's transparent pixels, so the row's background
and highlight show through, and lands on whole device pixels
(:func:`thumbnail_scale`). A row whose picture
is held shows it beside the list the moment the pointer enters it
(:class:`~shiny_egg.ui.hover_preview.HoverPreview`); one without asks for it
(:attr:`CatalogPanel.wants_preview`) once the pointer has rested on it for
:data:`~shiny_egg.ui.hover_preview.REST_MS`. A subclass fills the list
through :meth:`CatalogPanel._add_row`, decides what its first switch keeps,
what arming or seeking a row means, what a row's picture is keyed by and
which rows' graphics the level has
(:mod:`~shiny_egg.ui.object_panel`, :mod:`~shiny_egg.ui.sprite_panel`).
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Mapping, Sequence
from math import ceil, floor
from typing import Any

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QHideEvent,
    QIcon,
    QImage,
    QMouseEvent,
    QPainter,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.edit import Level
from shiny_egg.editor_settings import ThumbnailSize
from shiny_egg.text_search import holds_words
from shiny_egg.ui.device_pixels import Magnification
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

#: The box left of a row's name its thumbnail is drawn in at Normal, in
#: logical pixels: a cell's glyph fits it 1:1. A size of
#: :class:`~shiny_egg.editor_settings.ThumbnailSize` is this times its factor.
THUMBNAIL_BOX = (32, 24)

#: What a logical size that is a whole physical one may be off by.
_SLACK = 1e-6


def thumbnail_box(factor: int) -> QSize:
    """A row's box at ``factor`` times :data:`THUMBNAIL_BOX`, in logical
    pixels."""
    width, height = THUMBNAIL_BOX
    return QSize(width * factor, height * factor)


def thumbnail_room(ratio: float, factor: int) -> tuple[int, int]:
    """:func:`thumbnail_box` in whole physical pixels on a screen of
    ``ratio``."""
    box = thumbnail_box(factor)
    return floor(box.width() * ratio + _SLACK), floor(box.height() * ratio + _SLACK)


def thumbnail_scale(
    width: int, height: int, ratio: float, factor: int
) -> Magnification:
    """What a ``width`` by ``height`` picture is drawn at in a row's box of
    ``factor`` on a screen of ``ratio``: ``factor``:1 where it fits, else the
    largest whole ratio of physical pixels to picture pixels that fits; never
    enlarged past ``factor``."""
    room_x, room_y = thumbnail_room(ratio, factor)
    whole = Magnification.of(factor, ratio)
    if whole.end(width) <= room_x and whole.end(height) <= room_y:
        return whole
    across = min(room_x // width, room_y // height)
    if across:
        return Magnification(across, 1, ratio)
    return Magnification(1, max(ceil(width / room_x), ceil(height / room_y)), ratio)


def thumbnail(image: QImage | None, ratio: float, factor: int) -> QIcon:
    """``image`` drawn unsmoothed in the middle of a transparent box of
    ``factor`` (:func:`thumbnail_scale`); the box empty for ``None``, and no
    icon at all for a factor of 0."""
    if not factor:
        return QIcon()
    room_x, room_y = thumbnail_room(ratio, factor)
    box = QImage(room_x, room_y, QImage.Format.Format_ARGB32_Premultiplied)
    box.fill(Qt.GlobalColor.transparent)
    if image is not None:
        scale = thumbnail_scale(image.width(), image.height(), ratio, factor)
        width, height = scale.end(image.width()), scale.end(image.height())
        shrunk = image.scaled(
            width,
            height,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        painter = QPainter(box)
        painter.drawImage((room_x - width) // 2, (room_y - height) // 2, shrunk)
        painter.end()
    box.setDevicePixelRatio(ratio)
    return QIcon(QPixmap.fromImage(box))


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
        # By the pixel: by the item, Qt scrolls to a row as if no row above
        # it were hidden, so a pressed row a filter left showing jumps away.
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        #: How many times :data:`THUMBNAIL_BOX` a row's box is: 0 for none.
        self._factor = ThumbnailSize.NORMAL.factor
        self.list.setIconSize(thumbnail_box(self._factor))
        self.list.itemClicked.connect(self._arm)
        self.list.itemActivated.connect(self._arm)
        ShiftClicks(self.list, self._seek)
        #: The pictures given, by row key, the row of each key, and the row
        #: the pointer is on.
        self._previews: dict[Hashable, QImage] = {}
        self._rows: dict[Hashable, QListWidgetItem] = {}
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

    # -- the pictures -----------------------------------------------------------

    def _add_row(self, item: QListWidgetItem) -> None:
        """Add ``item`` at the end of the list, with its thumbnail's box if
        it has a picture key."""
        self.list.addItem(item)
        key = self._key(item)
        if key is not None:
            self._rows[key] = item
            item.setIcon(self._thumbnail(key))

    def _thumbnail(self, key: Hashable) -> QIcon:
        return thumbnail(
            self._previews.get(key), self.list.devicePixelRatioF(), self._factor
        )

    def set_thumbnail_size(self, size: ThumbnailSize) -> None:
        """Draw every row's box at ``size``: none at all for
        :attr:`~shiny_egg.editor_settings.ThumbnailSize.NONE`."""
        self._factor = size.factor
        self.list.setIconSize(thumbnail_box(self._factor))
        self._redraw()

    def _redraw(self) -> None:
        for key, item in self._rows.items():
            item.setIcon(self._thumbnail(key))

    def fill_order(self) -> list[Hashable]:
        """The rows' picture keys in the order they are asked for: the rows
        the filter shows, then those it hides, each with the rows whose
        graphics the level has (:meth:`_has_graphics`) first, then in row
        order."""
        has = self._has_graphics()
        rows = sorted(
            self._rows.items(), key=lambda row: (row[1].isHidden(), not has(row[0]))
        )
        return [key for key, _ in rows]

    def set_preview(self, key: Hashable, image: QImage) -> None:
        """Hold ``image`` as the picture of the row of ``key``: its
        thumbnail, and its hover, shown now if the pointer is on it."""
        self._previews[key] = image
        item = self._rows.get(key)
        if item is not None:
            item.setIcon(self._thumbnail(key))
        if self._resting is not None and self._key(self._resting) == key:
            self._show_preview()

    def set_previews(self, images: Mapping[Hashable, QImage]) -> None:
        """Hold ``images`` alone, by row key: every thumbnail is redrawn,
        and the row the pointer is on asks once it rests if it has none."""
        self._previews = dict(images)
        self._redraw()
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
        self._rows.clear()
        self.list.clear()

    # -- the subclass's --------------------------------------------------------

    def _follow(self) -> None:
        raise NotImplementedError

    def _sift(self) -> None:
        raise NotImplementedError

    def _has_graphics(self) -> Callable[[Hashable], bool]:
        """Whether the current document's tileset or spriteset has the
        graphics of the row of a picture key: every row's, with no
        document."""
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
