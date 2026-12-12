"""A graphics file's picture as a sheet: drawn at a zoom from 1/4x up,
color 0 under a checkerboard where that is asked for, and the cells that
differ from stock outlined. Owns no file: handed an image and paints it, so
it is tested by handing it one and reading pixels back.

**The zoom is whole in physical pixels** (:mod:`~shiny_egg.ui.device_pixels`):
"300%" on a 150% screen draws a picture pixel five physical pixels across, so
the columns of a sheet never land unevenly. Below 1x a physical pixel shows a
whole block of picture pixels, averaged (:func:`block_average`), so a dither
shrinks to its blend rather than to one of its colors. Every hit-test is the
inverse of the draw.

**The checkerboard is not painted into the pixels.** Color 0 is drawn as the
palette's color 0; where it sits is a region cut once per sheet from a mask
of the picture, and the brush is clipped to it at paint time. A square of the
checkerboard is half a character at any zoom.

:class:`SheetArea` scrolls a sheet: Ctrl and the wheel step its zoom box,
holding the pixel under the pointer where it is, Shift and the wheel scroll
across, and a drag pans as the level canvas's does (:class:`Panner`).
:class:`SheetView` is a scrolled sheet or a message in its place, and
:class:`SheetPreview` everything the Graphics and Tilemaps windows show a
file in: the zoom box, the hatch switch, the view and the line under it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from math import ceil, floor
from typing import Protocol

from PySide6.QtCore import QPoint, QPointF, QRect, QSize, Qt, Signal
from PySide6.QtGui import (
    QBitmap,
    QBrush,
    QColor,
    QImage,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QRegion,
    qRgb,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.graphics_rows import AUTOMATIC
from shiny_egg.ui.device_pixels import Magnification
from shiny_egg.ui.picture_view import (
    Panner,
    PictureArea,
    block_average,
    zoom_text,
)
from shiny_egg.ui.searchable_combo import SearchableComboBox
from shiny_egg.wording import quantity

#: The zooms offered, and the one a sheet opens at. A 512 by 1024 tilemap
#: at the least is 128 by 256.
ZOOMS = (1 / 4, 1 / 2, *range(1, 9))
DEFAULT_ZOOM = 2
#: The outline a changed cell wears.
CHANGED_PEN = QColor(0xFF, 0x40, 0x40)
#: The checkerboard's two greys, and its square in the picture's own pixels.
CLEAR_LIGHT = QColor(0xB0, 0xB0, 0xB0)
CLEAR_DARK = QColor(0x98, 0x98, 0x98)
CLEAR_SQUARE = 4
#: A palette picker's tooltip on a row the file is drawn with in the level.
USED_TIP = (
    "The current level draws {tiles} of this file with these colors: its "
    "layers' tilemaps and its sprites' art, not animated tiles or what loads "
    "as the level runs."
)

_clear: QBrush | None = None


def transparent_brush() -> QBrush:
    """The checkerboard color 0 is hatched with; built on first use, since a
    texture needs the graphics stack up."""
    global _clear
    if _clear is None:
        side = CLEAR_SQUARE * 2
        texture = QImage(side, side, QImage.Format.Format_RGB32)
        texture.fill(CLEAR_LIGHT)
        painter = QPainter(texture)
        painter.fillRect(CLEAR_SQUARE, 0, CLEAR_SQUARE, CLEAR_SQUARE, CLEAR_DARK)
        painter.fillRect(0, CLEAR_SQUARE, CLEAR_SQUARE, CLEAR_SQUARE, CLEAR_DARK)
        painter.end()
        _clear = QBrush(texture)
    return _clear


def zero_region(pixels: bytes, width: int, height: int) -> QRegion:
    """Where color 0 is in a picture of ``pixels``, one index a byte, as a
    region in the picture's pixels."""
    marks = pixels.translate(bytes([0] + [255] * 255))
    image = QImage(marks, width, height, width, QImage.Format.Format_Grayscale8)
    image = image.convertToFormat(QImage.Format.Format_RGB32)
    # MaskOutColor for the pixels that are black: QBitmap.fromImage flips the
    # mask Qt cuts, so the two inversions leave color 0's pixels set.
    mask = image.createMaskFromColor(qRgb(0, 0, 0), Qt.MaskMode.MaskOutColor)
    return QRegion(QBitmap.fromImage(mask))


def zoom_box(start: float = DEFAULT_ZOOM, zooms: Sequence[float] = ZOOMS) -> QComboBox:
    """A sheet's zoom box over ``zooms``, :data:`ZOOMS` (``25%`` to
    ``800%``) unless a window offers a longer ladder, at ``start``."""
    box = QComboBox()
    for zoom in zooms:
        box.addItem(zoom_text(zoom), zoom)
    box.setCurrentIndex(list(zooms).index(start))
    box.setToolTip("Zoom (Ctrl+wheel over the sheet)")
    return box


class Offered(Protocol):
    """A palette picker's row: its name and the heading it is listed under."""

    @property
    def name(self) -> str: ...

    @property
    def heading(self) -> str: ...


def used_text(name: str, count: int) -> str:
    """A row's entry in a palette picker where the file is drawn with it in
    the current level: its name and how many of the file's tiles."""
    return f"{name} · {quantity(count, 'tile')} here"


def fill_palette_picker(
    picker: SearchableComboBox,
    rows: Sequence[Offered],
    automatic: str | None,
    chosen: str,
    enabled: bool,
    used: Mapping[str, int],
) -> None:
    """Offer Automatic, naming ``automatic`` where it is known, then ``rows``
    under their headings, ``chosen`` current, unheard; the Graphics and
    Tilemaps windows' palette pickers and their editors'. A row ``used``
    names says how many of the file's tiles the current level draws with it
    (:func:`shiny_egg.graphics_rows.used_rows`); an item's data is its row's
    name either way."""
    picker.blockSignals(True)
    picker.clear()
    picker.addItem(
        AUTOMATIC if automatic is None else f"{AUTOMATIC} ({automatic})", AUTOMATIC
    )
    heading = None
    for row in rows:
        if row.heading != heading:
            heading = row.heading
            picker.add_category(heading)
        count = used.get(row.name)
        if count is None:
            picker.addItem(row.name, row.name)
            continue
        picker.addItem(used_text(row.name, count), row.name)
        picker.setItemData(
            picker.count() - 1,
            USED_TIP.format(tiles=quantity(count, "tile")),
            Qt.ItemDataRole.ToolTipRole,
        )
    picker.setCurrentIndex(max(picker.findData(chosen), 0))
    picker.blockSignals(False)
    picker.setEnabled(enabled)


def hatch_box() -> QCheckBox:
    """The switch, off to begin with, that hatches color 0."""
    box = QCheckBox("Hatch color 0")
    box.setToolTip("Draw color 0, which the game leaves transparent, as a checkerboard")
    return box


class TileSheet(QWidget):
    """A picture at one of its zoom box's zooms, its cells outlined where
    changed."""

    #: The pointer is over a cell: its index, or ``-1`` over none.
    hovered = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._image = QImage()
        self._zero: QRegion | None = None
        self._cell = (8, 8)
        self._changed: frozenset[int] = frozenset()
        self._zoom = DEFAULT_ZOOM
        self._hatched = False
        self._hover = -1
        #: Where the pointer last moved over the sheet, globally; ``None``
        #: once it left.
        self._pointer: QPointF | None = None
        #: The picture shrunk for a zoom below 1x: the ``per`` and the hatch
        #: it was made for, and the image.
        self._shrunk: tuple[int, bool, QImage] | None = None
        self.setMouseTracking(True)

    # -- what is shown --------------------------------------------------------

    def set_sheet(
        self,
        image: QImage,
        zero: QRegion | None,
        cell: tuple[int, int],
        changed: set[int] | frozenset[int] = frozenset(),
    ) -> None:
        """Show ``image``, cut in ``cell`` blocks, ``changed`` outlined, and
        ``zero`` the region color 0 covers."""
        self._image = image
        self._zero = zero
        self._cell = cell
        self._changed = frozenset(changed)
        self._hover = -1
        self._shrunk = None
        self._resized()

    def clear(self) -> None:
        self.set_sheet(QImage(), None, self._cell)

    def picture_changed(self, area: QRect | None = None) -> None:
        """The image's pixels were written where it stands, within ``area``
        of its pixels or anywhere: paint it again, shrunk again below 1x."""
        self._shrunk = None
        scale = self.magnification
        if area is None or scale.per > 1:
            self.update()
            return
        zoom = scale.logical
        left, top = floor(area.left() * zoom), floor(area.top() * zoom)
        self.update(
            QRect(
                left,
                top,
                ceil((area.left() + area.width()) * zoom) - left + 1,
                ceil((area.top() + area.height()) * zoom) - top + 1,
            )
        )

    @property
    def image(self) -> QImage:
        return self._image

    @property
    def changed(self) -> frozenset[int]:
        return self._changed

    def set_hatched(self, hatched: bool) -> None:
        """Whether color 0 is drawn under the checkerboard."""
        self._hatched = hatched
        self.update()

    @property
    def zoom(self) -> float:
        return self._zoom

    def set_zoom(self, zoom: float) -> None:
        self._zoom = zoom
        self._resized()

    # -- geometry ------------------------------------------------------------

    @property
    def magnification(self) -> Magnification:
        return Magnification.of(self._zoom, self.devicePixelRatioF())

    @property
    def logical_zoom(self) -> float:
        """Logical pixels a picture pixel, as drawn."""
        return self.magnification.logical

    @property
    def columns(self) -> int:
        return -(-self._image.width() // self._cell[0])

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        if self._image.isNull():
            return QSize(0, 0)
        scale = self.magnification
        return QSize(
            scale.extent(self._image.width()), scale.extent(self._image.height())
        )

    def _resized(self) -> None:
        self.resize(self.sizeHint())
        self.update()

    def index_at(self, at: QPointF) -> int:
        """The cell under a logical position, or ``-1``."""
        if self._image.isNull():
            return -1
        scale = self.magnification
        x, y = scale.pixel(at.x()), scale.pixel(at.y())
        if not (0 <= x < self._image.width() and 0 <= y < self._image.height()):
            return -1
        return y // self._cell[1] * self.columns + x // self._cell[0]

    def cell_rect(self, index: int) -> QRect:
        """Cell ``index``'s rectangle in the picture's pixels, cut at its
        edge."""
        width, height = self._cell
        x = index % self.columns * width
        y = index // self.columns * height
        return QRect(x, y, width, height).intersected(self._image.rect())

    # -- events --------------------------------------------------------------

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        self._pointer = event.globalPosition()
        self._hover_at(self.index_at(event.position()))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: ANN001, N802 - Qt override
        self._pointer = None
        self._hover_at(-1)
        super().leaveEvent(event)

    def rehover(self) -> None:
        """Hit-test the pointer again where it last moved: the sheet moved
        under it, scrolled or panned."""
        if self._pointer is not None:
            self._hover_at(self.index_at(self.mapFromGlobal(self._pointer)))

    def _hover_at(self, index: int) -> None:
        if index != self._hover:
            self._hover = index
            self.hovered.emit(index)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        if self._image.isNull():
            return
        scale = self.magnification
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        # Whole coordinates are whole physical pixels from here.
        painter.scale(1 / scale.ratio, 1 / scale.ratio)
        if scale.per > 1:
            painter.drawImage(0, 0, self._shrunk_by(scale.per))
        else:
            painter.save()
            painter.scale(scale.across, scale.across)
            self._paint_picture(painter)
            painter.restore()
        if self._changed:
            painter.setPen(QPen(CHANGED_PEN, 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for index in self._changed:
                box = self.cell_rect(index)
                if box.isEmpty():
                    continue
                left, wide = scale.span(box.left(), box.width())
                top, tall = scale.span(box.top(), box.height())
                painter.drawRect(QRect(left, top, wide - 1, tall - 1))
        painter.end()

    def _paint_picture(self, painter: QPainter) -> None:
        """The picture in its own pixels, hatched where asked."""
        painter.drawImage(0, 0, self._image)
        if self._hatched and self._zero is not None:
            painter.setClipRegion(self._zero)
            painter.fillRect(self._image.rect(), transparent_brush())

    def _shrunk_by(self, per: int) -> QImage:
        """The picture, hatched where asked, with every ``per`` by ``per``
        block averaged into one pixel; a part block at the edge averages in
        nothing."""
        if self._shrunk is None or self._shrunk[:2] != (per, self._hatched):
            whole = self._image.convertToFormat(
                QImage.Format.Format_ARGB32_Premultiplied
            )
            painter = QPainter(whole)
            self._paint_picture(painter)
            painter.end()
            self._shrunk = (
                per,
                self._hatched,
                block_average(whole, per, Qt.GlobalColor.transparent),
            )
        return self._shrunk[2]


class SheetArea(PictureArea):
    """Scrolls a :class:`TileSheet`. Ctrl and the wheel step ``zooms``, the
    zoom box over whatever ladder it offers, holding the pixel under the
    pointer; a bare wheel scrolls down and
    Shift's across; a drag with the middle button, or the left one while
    Space is held, pans, and ``passive`` hears whether the hand is up, so a
    sheet that takes the left button leaves it to the pan meanwhile. The box
    is the one setting: a pick in it holds the middle of the view."""

    def __init__(
        self,
        sheet: TileSheet,
        zooms: QComboBox,
        parent: QWidget | None = None,
        passive: Callable[[bool], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._sheet = sheet
        self._zooms = zooms
        #: What the next zoom holds, in viewport pixels; ``None`` for the
        #: middle.
        self._anchor: QPoint | None = None
        self.setWidget(sheet)
        self.setWidgetResizable(False)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        sheet.set_zoom(zooms.currentData())
        zooms.currentIndexChanged.connect(self._zoomed)
        #: The sheet has no cursor of its own: the viewport's hand is its.
        self.panner = Panner(self, self.viewport())
        if passive is not None:
            self.panner.handed.connect(passive)
        for bar in (self.horizontalScrollBar(), self.verticalScrollBar()):
            bar.valueChanged.connect(sheet.rehover)

    def _wheel_zoom(self, steps: int, at: QPointF) -> None:
        self.zoom_by(steps, at.toPoint())

    def zoom_by(self, steps: int, anchor: QPoint | None = None) -> None:
        """Step the zoom box, holding ``anchor`` (viewport pixels) or the
        middle of the view."""
        at = min(max(self._zooms.currentIndex() + steps, 0), self._zooms.count() - 1)
        self._anchor = anchor
        try:
            self._zooms.setCurrentIndex(at)
        finally:
            self._anchor = None

    def _zoomed(self) -> None:
        held = (
            self._anchor
            if self._anchor is not None
            else self.viewport().rect().center()
        )
        before = self._sheet.logical_zoom
        scrolled = (
            self.horizontalScrollBar().value(),
            self.verticalScrollBar().value(),
        )
        self._sheet.set_zoom(self._zooms.currentData())
        after = self._sheet.logical_zoom
        for bar, was, offset in (
            (self.horizontalScrollBar(), scrolled[0], held.x()),
            (self.verticalScrollBar(), scrolled[1], held.y()),
        ):
            bar.setValue(round((was + offset) / before * after) - offset)


class SheetView(QStackedWidget):
    """A :class:`TileSheet` in its :class:`SheetArea`, or a message in its
    place: what a window shows of the file selected. ``zooms`` is the
    sheet's zoom box and ``hatch`` its :func:`hatch_box`."""

    def __init__(
        self, zooms: QComboBox, hatch: QCheckBox, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.sheet = TileSheet()
        hatch.toggled.connect(self.sheet.set_hatched)
        self.area = SheetArea(self.sheet, zooms)
        self.addWidget(self.area)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        self.message.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.message.setMargin(8)
        self.addWidget(self.message)

    def say(self, text: str) -> None:
        """Put ``text`` in place of the sheet."""
        self.sheet.clear()
        self.message.setText(text)
        self.setCurrentWidget(self.message)

    def show_sheet(
        self,
        image: QImage,
        zero: QRegion | None,
        cell: tuple[int, int],
        changed: set[int] | frozenset[int] = frozenset(),
    ) -> None:
        """Show ``image`` as :meth:`TileSheet.set_sheet` does."""
        self.sheet.set_sheet(image, zero, cell, changed)
        self.setCurrentWidget(self.area)


class SheetPreview(QWidget):
    """What the Graphics and Tilemaps windows show a file in: a row of the
    window's own ``leading`` widgets, then the zoom box, at ``zoom`` to begin
    with, and Hatch color 0; under it ``Palette:`` and the window's
    ``palette`` picker; ``note``; the :class:`SheetView`; and the line under
    that, the window's to write."""

    def __init__(
        self,
        zoom: float,
        leading: Sequence[QWidget],
        palette: QWidget,
        note: QWidget,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        tools = QHBoxLayout()
        for widget in leading:
            tools.addWidget(widget)
        self.zoom = zoom_box(zoom)
        tools.addWidget(self.zoom)
        self.hatch = hatch_box()
        tools.addWidget(self.hatch)
        tools.addStretch(1)
        column.addLayout(tools)
        colors = QHBoxLayout()
        colors.addWidget(QLabel("Palette:"))
        colors.addWidget(palette)
        colors.addStretch(1)
        column.addLayout(colors)
        column.addWidget(note)
        self.pages = SheetView(self.zoom, self.hatch)
        self.sheet = self.pages.sheet
        column.addWidget(self.pages, 1)
        self.line = QLabel()
        column.addWidget(self.line)

    def say(self, text: str) -> None:
        """Put ``text`` in place of the sheet."""
        self.pages.say(text)

    def show_sheet(
        self,
        image: QImage,
        zero: QRegion | None,
        cell: tuple[int, int],
        changed: set[int] | frozenset[int] = frozenset(),
    ) -> None:
        """Show ``image`` as :meth:`TileSheet.set_sheet` does."""
        self.pages.show_sheet(image, zero, cell, changed)
