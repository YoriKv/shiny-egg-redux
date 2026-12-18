"""Import Image's view of the whole layer, and its alignment grid.

:class:`LayerView` is the layer at a zoom, scrolled and panned
(:class:`~shiny_egg.ui.tile_sheet.SheetArea`), with its zoom box: the
picture where it will sit, scaled by Qt (:func:`preview_image`), the moment
a setting changes, then the layer the engine drew once the test's
conversion lands; a ring round the picture's place in both. It opens at the
largest zoom at which the whole layer fits (:func:`fitting_zoom`).

:class:`AlignGrid` is nine checkable buttons, a face each drawn as the tool
rail draws its own (:func:`~shiny_egg.ui.tool_rail.face`): the layer's
frame and a block at the aligned place. At most one is checked; none is a
place the person typed.

``docs/editor/image-import.md`` "The dialog" is the design.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QIcon,
    QImage,
    QPainter,
    QPaintEvent,
    QPalette,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.image_import import CELL, Alignment, LayerSpec, Settings, copies
from shiny_egg.ui.device_pixels import Magnification
from shiny_egg.ui.sheet_marks import MarkedSheet
from shiny_egg.ui.theme import follow_theme
from shiny_egg.ui.tile_sheet import (
    ZOOMS,
    SheetArea,
    TileSheet,
    transparent_brush,
    zoom_box,
)
from shiny_egg.ui.tool_rail import BOX, FACE, face

LAYER_VIEW_TIP = (
    "The whole layer: the picture where it will sit as you change the "
    "settings, then the layer as the game would draw it over the level's "
    "backdrop color once tested. The ring is the picture's place."
)
#: An alignment button's side.
ALIGN_BUTTON = 26
#: Each alignment's name and where it puts the picture, for its tooltip.
ALIGN_WORDS = {
    Alignment.TOP_LEFT: ("Top left", "top-left corner"),
    Alignment.TOP_CENTER: ("Top center", "top edge, centered across"),
    Alignment.TOP_RIGHT: ("Top right", "top-right corner"),
    Alignment.MIDDLE_LEFT: ("Middle left", "left edge, centered down"),
    Alignment.MIDDLE_CENTER: ("Middle center", "center"),
    Alignment.MIDDLE_RIGHT: ("Middle right", "right edge, centered down"),
    Alignment.BOTTOM_LEFT: ("Bottom left", "bottom-left corner"),
    Alignment.BOTTOM_CENTER: ("Bottom center", "bottom edge, centered across"),
    Alignment.BOTTOM_RIGHT: ("Bottom right", "bottom-right corner"),
}
ALIGN_TIP = (
    "{name}: put the picture at the layer's {where}. Left and Top follow "
    "the picture's size and the layer until you type one."
)


def fitting_zoom(
    zooms: Sequence[float], layer: tuple[int, int], view: QSize, ratio: float
) -> float:
    """The largest of ``zooms`` at which a ``layer`` (width, height) fits
    ``view`` on a screen of ``ratio``, or the smallest where none does."""
    fits = [
        zoom
        for zoom in zooms
        if Magnification.of(zoom, ratio).extent(layer[0]) <= view.width()
        and Magnification.of(zoom, ratio).extent(layer[1]) <= view.height()
    ]
    return max(fits) if fits else min(zooms)


def preview_image(
    source: QImage, spec: LayerSpec, settings: Settings, size: tuple[int, int]
) -> QImage:
    """The whole layer of ``spec`` with ``source`` scaled by Qt to ``size``
    at ``settings``' cell, repeated as they say, transparent elsewhere:
    smoothed where it shrinks, nearest where it grows, as the engine
    scales."""
    width, height = size
    shrinks = width < source.width() or height < source.height()
    scaled = source.scaled(
        width,
        height,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation
        if shrinks
        else Qt.TransformationMode.FastTransformation,
    )
    layer = QImage(spec.width, spec.height, QImage.Format.Format_ARGB32_Premultiplied)
    layer.fill(Qt.GlobalColor.transparent)
    painter = QPainter(layer)
    cell = spec.cell
    for top in copies(settings.top * cell, height, spec.height, settings.repeat_down):
        for left in copies(
            settings.left * cell, width, spec.width, settings.repeat_across
        ):
            painter.drawImage(left, top, scaled)
    painter.end()
    return layer


class LayerCanvas(TileSheet):
    """The layer, over a color or, given none, the checkerboard, a ring
    round the picture's place."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ground: QColor | None = None
        #: The picture's place in the layer's pixels, ``None`` with no
        #: picture.
        self.ring: QRect | None = None

    def show_layer(
        self, image: QImage, ground: QColor | None, ring: QRect | None, cell: int
    ) -> None:
        """``image``, its cells ``cell`` pixels square, over ``ground``,
        ``ring`` round the picture's place."""
        self.ground, self.ring = ground, ring
        self.set_sheet(image, None, (cell, cell))

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        if self.image.isNull():
            return
        scale = self.magnification
        painter = QPainter(self)
        painter.scale(1 / scale.ratio, 1 / scale.ratio)
        painter.fillRect(
            QRect(0, 0, scale.end(self.image.width()), scale.end(self.image.height())),
            transparent_brush() if self.ground is None else self.ground,
        )
        painter.end()
        super().paintEvent(event)
        ring = self.ring
        if ring is None:
            return
        painter = QPainter(self)
        painter.scale(1 / scale.ratio, 1 / scale.ratio)
        MarkedSheet.draw_ring(
            painter,
            MarkedSheet.outline(
                scale, ring.left(), ring.top(), ring.width(), ring.height()
            ),
        )
        painter.end()


class LayerView(QWidget):
    """The layer's heading and zoom box over the :class:`LayerCanvas`
    scrolled; opens at :func:`fitting_zoom` and scrolls the ring into view
    when it moves."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.zoom = zoom_box(ZOOMS[0], ZOOMS)
        self.canvas = LayerCanvas()
        self.area = SheetArea(self.canvas, self.zoom)
        self.area.setToolTip(LAYER_VIEW_TIP)
        self._fitted = False
        heading = QHBoxLayout()
        heading.addWidget(QLabel("Preview"))
        heading.addStretch(1)
        heading.addWidget(self.zoom)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.addLayout(heading)
        column.addWidget(self.area, 1)

    def show_placed(
        self,
        image: QImage,
        ring: QRect | None,
        ground: QColor | None = None,
        cell: int = CELL,
    ) -> None:
        """``image``, the picture placed by Qt, its cells ``cell`` pixels
        square, over ``ground`` or the checkerboard, ``ring`` round its
        place, scrolled into view where it moved."""
        moved = ring is not None and ring != self.canvas.ring
        self.canvas.show_layer(image, ground, ring, cell)
        if moved:
            self._into_view(ring)

    def show_drawn(self, image: QImage, ground: QColor, cell: int = CELL) -> None:
        """``image``, the layer as the engine drew it, its cells ``cell``
        pixels square, over ``ground``; the ring stays."""
        self.canvas.show_layer(image, ground, self.canvas.ring, cell)

    def _into_view(self, ring: QRect) -> None:
        zoom = self.canvas.logical_zoom
        center = ring.toRectF().center()
        self.area.ensureVisible(
            round(center.x() * zoom),
            round(center.y() * zoom),
            round(ring.width() * zoom / 2),
            round(ring.height() * zoom / 2),
        )

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        if self._fitted or self.canvas.image.isNull():
            return
        self._fitted = True
        image = self.canvas.image
        zoom = fitting_zoom(
            ZOOMS,
            (image.width(), image.height()),
            self.area.maximumViewportSize(),
            self.devicePixelRatioF(),
        )
        self.zoom.setCurrentIndex(self.zoom.findData(zoom))


class AlignGrid(QWidget):
    """Nine buttons, one an :class:`~shiny_egg.image_import.Alignment`, at
    most one checked. A click checks its own and says so on
    :attr:`aligned`."""

    #: An alignment was clicked.
    aligned = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.buttons: dict[Alignment, QToolButton] = {}
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(1)
        for alignment in Alignment:
            name, where = ALIGN_WORDS[alignment]
            button = QToolButton()
            button.setToolTip(ALIGN_TIP.format(name=name, where=where))
            button.setAccessibleName(name)
            button.setCheckable(True)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setFixedSize(ALIGN_BUTTON, ALIGN_BUTTON)
            button.setIconSize(QSize(FACE, FACE))
            button.clicked.connect(
                lambda _=False, chosen=alignment: self._clicked(chosen)
            )
            across, down = alignment.value
            grid.addWidget(button, down, across)
            self.buttons[alignment] = button
        grid.setColumnStretch(3, 1)
        self._bake()
        follow_theme(self, self._bake, scale=True)

    @property
    def alignment(self) -> Alignment | None:
        """The alignment checked, ``None`` for a place typed."""
        return next(
            (one for one, button in self.buttons.items() if button.isChecked()), None
        )

    def set_alignment(self, alignment: Alignment | None) -> None:
        """Check ``alignment`` alone, or none, without saying so."""
        for one, button in self.buttons.items():
            button.setChecked(one is alignment)

    def _clicked(self, alignment: Alignment) -> None:
        self.set_alignment(alignment)
        self.aligned.emit(alignment)

    def _bake(self) -> None:
        ink = self.palette().color(
            QPalette.ColorGroup.Active, QPalette.ColorRole.ButtonText
        )
        ratio = self.devicePixelRatioF()
        for alignment, button in self.buttons.items():
            button.setIcon(QIcon(face(align_face, alignment, ink, ratio)))


def align_face(painter: QPainter, alignment: Alignment, ink: QColor) -> None:
    """An :class:`~shiny_egg.image_import.Alignment`'s face: the layer's
    frame, and a block at the place it aligns to."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    pen = painter.pen()
    pen.setWidth(1)
    painter.setPen(pen)
    painter.drawRect(BOX)
    inner = BOX.adjusted(2, 2, -2, -2)
    block = 4
    across, down = alignment.value
    painter.fillRect(
        QRectF(
            inner.left() + across * (inner.width() - block) / 2,
            inner.top() + down * (inner.height() - block) / 2,
            block,
            block,
        ),
        ink,
    )
