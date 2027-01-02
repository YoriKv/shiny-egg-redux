"""The Custom Tiles window's drawn parts: the sheet of tiles, the tile being
edited, and a behavior's collision shape.

- :class:`CustomTileSheet` is the sheet the person arranges, drawn in a
  level's graphics with the collision view, independent of the window, so
  the create panel's tab is a second user of it: an
  :class:`~shiny_egg.ui.tilemap_canvas.EditSheet` cut in places (the tiles
  grain) or in 8x8 cells (the cells grain), each gesture said in that grain's
  cells, which also hears a double click and the arrow keys. What a gesture
  means is :class:`~shiny_egg.custom_tiles_sheet.PlaceSelection`'s or the
  Tilemap Editor's tools'.
- :class:`QuarterSheet` is the tile being edited, an ``EditSheet`` cut in
  its four 8x8 quarters with a line between them.
- :class:`ShapeView` is a collision cell drawn large, as the canvas scales
  its overlay, over the level's backdrop.
- :func:`laid` is a picture with its collision cells over it, painted as
  the canvas paints its overlay over the level.
- :func:`sheet_box` is a drag over the sheet as a rectangle of its places,
  and :func:`tile_tip` its tooltip over one.
- :class:`CollisionSwitch` is the collision view's switch, one remembered
  setting for the window and the tab.

``docs/editor/custom-tiles.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import QSizePolicy, QToolButton, QWidget

from shiny_egg.custom_tiles import COLUMNS, Arranged, Entry
from shiny_egg.custom_tiles_sheet import (
    QUARTERS,
    entry_name,
    sheet_collision,
    sheet_picture,
    sheet_rows,
)
from shiny_egg.level import CELL_SIDE
from shiny_egg.level_snapshot import LevelSnapshot
from shiny_egg.raster import Raster
from shiny_egg.tilemap_stamps import Cell
from shiny_egg.tilemap_tools import Box
from shiny_egg.ui.canvas import LINE
from shiny_egg.ui.icon_font import palette_icon
from shiny_egg.ui.icons import Icon
from shiny_egg.ui.keys import ARROWS
from shiny_egg.ui.render import raster_to_image
from shiny_egg.ui.settings import load_bool_setting, save_bool_setting
from shiny_egg.ui.theme import follow_theme
from shiny_egg.ui.tilemap_canvas import EditSheet

#: The collision view's switch: the canvas's wording, mark and key.
COLLISION = "Collision"
COLLISION_KEY = "4"
COLLISION_TIP = f"Show each tile's collision ({COLLISION_KEY})"
#: Where the collision view is remembered, for the window and the tab.
COLLISION_SETTING = "custom-tiles/collision"
#: The collision switch's side, and its mark's.
SWITCH = QSize(26, 26)
SWITCH_ICON = QSize(18, 18)


def cell_word(word: int) -> str:
    """A tile's cell word as the person reads it."""
    return f"${word:04X}"


def sheet_box(start: Cell, reached: Cell, rows: int) -> Box:
    """The places from ``start`` to ``reached``, each held to a sheet of
    ``rows`` rows."""

    def inside(cell: Cell) -> Cell:
        return min(max(cell[0], 0), COLUMNS - 1), min(max(cell[1], 0), rows - 1)

    return Box.between(inside(start), inside(reached))


def tile_tip(held: Arranged | None, place: int | None) -> str:
    """The sheet's tooltip over ``place``: its tile's cell word and what it
    is; none over an empty one, or off the sheet."""
    one = None if held is None or place is None else held.tile_at(place)
    if one is None:
        return ""
    return f"{cell_word(one.cell_word)}  {entry_name(held.entry_of(one.cell_word))}"


def laid(picture: Raster, overlay: Raster | None) -> QImage:
    """``picture``, with ``overlay`` painted over it where there is one, as
    the canvas paints its collision plane over the level."""
    image = raster_to_image(picture).convertToFormat(
        QImage.Format.Format_ARGB32_Premultiplied
    )
    if overlay is not None:
        painter = QPainter(image)
        painter.drawImage(0, 0, raster_to_image(overlay))
        painter.end()
    return image


class CollisionSwitch(QToolButton):
    """The collision view's switch, as the canvas's View > Collision wears
    it, remembered under :data:`COLLISION_SETTING`."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setText(COLLISION)
        self.setToolTip(COLLISION_TIP)
        self.setFixedSize(SWITCH)
        self.setIconSize(SWITCH_ICON)
        self.setChecked(load_bool_setting(COLLISION_SETTING, False))
        self.toggled.connect(lambda on: save_bool_setting(COLLISION_SETTING, on))
        follow_theme(self, self._wear, scale=True)
        self._wear()

    def _wear(self) -> None:
        """The face, baked again for the theme and the screen."""
        self.setIcon(
            palette_icon(
                Icon.COLLISION,
                self.palette(),
                SWITCH_ICON,
                self.devicePixelRatioF(),
                checkable=True,
            )
        )


#: The lines between the places of a sheet, over the empty ones.
PLACE_LINE = QColor(0x80, 0x80, 0x80, 0x50)


class CustomTileSheet(EditSheet):
    """The sheet of custom tiles as the person arranged them
    (:class:`~shiny_egg.custom_tiles.Arranged`), :data:`COLUMNS` places a
    row, in a level's graphics. A place that holds a tile is drawn over the
    level's backdrop, an empty one ruled. Gestures are said in places at the
    tiles grain and in 8x8 cells at the cells grain (:meth:`set_grain`), as
    any ``EditSheet``'s; a double click and an arrow key, while it has the
    keyboard, are said too. Past the marks of any ``EditSheet`` it rings
    any number of rectangles (:meth:`set_rings`): what is in hand on the
    level, where the sheet holds it."""

    #: A double click on a cell, or off the picture ``None``.
    double_clicked = Signal(object)
    #: An arrow key: the step across and down.
    stepped = Signal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        #: The places that hold a tile: the backdrop shows under those alone.
        self.occupied: frozenset[int] = frozenset()
        #: The rows of places drawn.
        self.rows = 0
        self.cells = False
        #: The rectangles ringed, in the grain's cells.
        self.rings: tuple[Box, ...] = ()

    def set_rings(self, rings: Sequence[Box]) -> None:
        """Ring each of ``rings``, and nothing else."""
        rings = tuple(rings)
        if rings != self.rings:
            self.rings = rings
            self.update()

    def set_grain(self, cells: bool) -> None:
        """Say gestures in 8x8 cells, or in places."""
        self.cells = cells
        side = CELL_SIDE // QUARTERS if cells else CELL_SIDE
        if not self.image.isNull():
            self.set_sheet(self.image, None, (side, side))
        else:
            self._cell = (side, side)

    def show_tiles(
        self,
        snapshot: LevelSnapshot,
        held: Arranged,
        collision: bool = False,
        dimmed: Entry | None = None,
        words_at: Callable[[int], Sequence[int] | None] | None = None,
    ) -> None:
        """Draw ``held``'s sheet in ``snapshot``'s graphics, each place as
        ``words_at`` gives it (by default its tile's words), under each
        tile's collision where ``collision``; a tile of another behavior
        than ``dimmed`` faded where that is an entry."""
        rows = sheet_rows(held)
        if words_at is None:

            def words_at(place: int) -> Sequence[int] | None:
                one = held.tile_at(place)
                return None if one is None else one.words

        def entry_at(place: int) -> Entry | None:
            one = held.tile_at(place)
            return None if one is None else held.entry_of(one.cell_word)

        picture = sheet_picture(snapshot, rows, words_at, entry_at, dimmed)
        over = sheet_collision(snapshot, rows, entry_at) if collision else None
        self.rows = rows
        self.occupied = frozenset(
            place for place in range(rows * COLUMNS) if words_at(place) is not None
        )
        side = CELL_SIDE // QUARTERS if self.cells else CELL_SIDE
        self.set_sheet(laid(picture, over), None, (side, side))

    def _paint_picture(self, painter: QPainter) -> None:
        if self._backdrop is not None:
            for place in self.occupied:
                painter.fillRect(
                    place % COLUMNS * CELL_SIDE,
                    place // COLUMNS * CELL_SIDE,
                    CELL_SIDE,
                    CELL_SIDE,
                    self._backdrop,
                )
        # Past EditSheet's, which fills the whole picture's rectangle.
        super(EditSheet, self)._paint_picture(painter)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        if not self.image.isNull():
            self._rule()
        super().paintEvent(event)
        if self.rings and not self.image.isNull():
            scale = self.magnification
            painter = QPainter(self)
            painter.scale(1 / scale.ratio, 1 / scale.ratio)
            for ring in self.rings:
                self.draw_ring(painter, self._physical(scale, ring))
            painter.end()

    def _rule(self) -> None:
        """The edges of the empty places, on the first physical pixels of
        each place."""
        scale = self.magnification
        painter = QPainter(self)
        painter.scale(1 / scale.ratio, 1 / scale.ratio)
        painter.setPen(QPen(PLACE_LINE, 1))
        for place in range(self.rows * COLUMNS):
            if place in self.occupied:
                continue
            left, wide = scale.span(place % COLUMNS * CELL_SIDE, CELL_SIDE)
            top, tall = scale.span(place // COLUMNS * CELL_SIDE, CELL_SIDE)
            painter.drawRect(QRect(left, top, wide - 1, tall - 1))
        painter.end()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() != Qt.MouseButton.LeftButton or self.image.isNull():
            super().mouseDoubleClickEvent(event)
            return
        self.double_clicked.emit(self._inside(self.cell_at(event.position())))
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        step = ARROWS.get(Qt.Key(event.key()))
        if step is None or event.modifiers() != Qt.KeyboardModifier.NoModifier:
            super().keyPressEvent(event)
            return
        self.stepped.emit(*step)
        event.accept()


class QuarterSheet(EditSheet):
    """The tile being edited: four quarters, a line of the marks' black
    between them."""

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if self.image.isNull():
            return
        scale = self.magnification
        painter = QPainter(self)
        painter.scale(1 / scale.ratio, 1 / scale.ratio)
        # On the first physical pixels of the right and lower quarters.
        half, whole = scale.start(CELL_SIDE // 2), scale.end(CELL_SIDE)
        painter.setPen(QPen(LINE, 1))
        painter.drawLine(half, 0, half, whole - 1)
        painter.drawLine(0, half, whole - 1, half)
        painter.end()


class ShapeView(QWidget):
    """A collision cell drawn ``zoom`` times over a backdrop, framed, each
    pixel a square as the canvas scales its overlay."""

    def __init__(self, zoom: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._zoom = zoom
        self._image = QImage()
        self._backdrop = QColor(Qt.GlobalColor.black)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    @property
    def image(self) -> QImage:
        return self._image

    def show_shape(self, cell: Raster | None, backdrop: QColor) -> None:
        """Draw ``cell``, or nothing, over ``backdrop``."""
        self._image = QImage() if cell is None else raster_to_image(cell).copy()
        self._backdrop = backdrop
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        side = CELL_SIDE * self._zoom + 2
        return QSize(side, side)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return self.sizeHint()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        inside = QRect(1, 1, CELL_SIDE * self._zoom, CELL_SIDE * self._zoom)
        painter.fillRect(inside, self._backdrop)
        if not self._image.isNull():
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            painter.drawImage(inside, self._image)
        painter.setPen(self.palette().mid().color())
        painter.drawRect(inside.adjusted(-1, -1, 0, 0))
        painter.end()
