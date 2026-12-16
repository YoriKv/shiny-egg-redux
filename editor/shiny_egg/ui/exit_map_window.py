"""Level > Exits Map: the warps between the levels of the stage the current
level is shown under, each a grid of its screens.

:class:`ExitMapView` paints a :class:`~shiny_egg.exit_map.PlacedMap` and
says what the pointer did to what, asking the map what is under it;
:class:`MapArea` scrolls it, padded and panned as the level canvas is
(:class:`~shiny_egg.ui.picture_view.Panner`). :class:`ExitMapWindow`, a
modeless window the main window keeps, follows the pane while it is shown,
keeps each stage's layout and dragged positions in the project folder, and
turns a click into a selection and a double-click into
:meth:`~shiny_egg.ui.level_pane.LevelPane.go_to`.
``docs/editor/exits-map.md`` is the design.
"""

from __future__ import annotations

from dataclasses import replace
from math import ceil
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QContextMenuEvent,
    QFont,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPalette,
    QPen,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.exit_map import (
    CELL,
    EXIT_MAP_FILE,
    GRID_HEIGHT,
    GRID_WIDTH,
    Edge,
    ExitMap,
    Hit,
    Kind,
    Layout,
    MapState,
    PlacedMap,
    Target,
    described,
    heading,
    map_of,
    placed,
    read_states,
    state_key,
    subject,
    write_states,
)
from shiny_egg.level import screen_box
from shiny_egg.level_snapshot import SCREENS_TALL, SCREENS_WIDE
from shiny_egg.marks import Box, middle
from shiny_egg.nicknames import Nicknames, short_name
from shiny_egg.project import Project, ProjectError
from shiny_egg.stages import StageMap
from shiny_egg.ui.canvas import NOTE
from shiny_egg.ui.keys import ACTUAL_SIZE_KEY, ZOOM_IN_KEYS, ZOOM_OUT_KEY, window_keys
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import close_box
from shiny_egg.ui.picture_view import (
    Panner,
    PictureArea,
    padding,
    past_drag,
    zoom_text,
)

TITLE = "Exits Map"
#: The window's first size, as shares of the screen's: wide, as maps are.
WIDTH_SHARE = 0.6
HEIGHT_SHARE = 0.45
#: How much of the map stays in view however far it is panned, in map
#: units, or half the view where that is narrower: four screens, so a map
#: shorter than the view still reaches each of its edges.
KEPT = 4 * CELL
#: The zooms the wheel and the window's keys step through, in view
#: pixels a map unit. The map is lines and text, not pixel art: any ratio.
ZOOM_STEPS = (0.5, 0.75, 1.0, 1.5, 2.0, 3.0)

#: What the map says in its place, and why.
NO_LEVEL = "Open a level to map the exits of its stage."
UNBUILT = "Build the project (File > Build) to map its exits."

#: The ink of a title, a stub's name and the legend, in points.
POINT_SIZE = 8
#: How far round a degree of hue a mini-battle's fill is from a warp's.
BATTLE_HUE = 70
#: An edge's ink, out of 255, and its width, and the selected edge's.
EDGE_ALPHA = 150
EDGE_WIDTH = 1.2
SELECTED_WIDTH = 2.0
#: The screen lines of a level's grid, out of 255.
LINE_ALPHA = 45
#: A landing's outline, inset into its cell.
LANDING_WIDTH = 1.5
#: Where an arrival is outlined: the canvas's arrival labels' orange, opaque.
ARRIVAL = QColor(NOTE.red(), NOTE.green(), NOTE.blue())


def warp_color(palette: QPalette) -> QColor:
    """A warp exit's fill: the theme's highlight."""
    return palette.color(QPalette.ColorRole.Highlight)


def battle_color(palette: QPalette) -> QColor:
    """A mini-battle's fill: the highlight turned round the hue, as light."""
    hue, saturation, lightness, _ = warp_color(palette).getHsl()
    return QColor.fromHsl((max(hue, 0) + BATTLE_HUE) % 360, saturation, lightness)


def small_font(widget: QWidget) -> QFont:
    font = QFont(widget.font())
    font.setPointSize(POINT_SIZE)
    return font


def _rect(box: Box, inset: float = 0) -> QRectF:
    x, y, width, height = box
    return QRectF(x + inset, y + inset, width - 2 * inset, height - 2 * inset)


class ExitMapView(QWidget):
    """A placed map, painted at :attr:`zoom` view pixels a map unit inside
    the padding :class:`MapArea` gives it. While the pan's hand is up it is
    passive, leaving the pointer to the pan."""

    #: A single click without a drag, on a :class:`Hit`.
    clicked = Signal(object)
    #: A double-click on a :class:`Hit`.
    double_clicked = Signal(object)
    #: A node was dragged and dropped: its level and its corner.
    dropped = Signal(int, int, int)
    #: The right-click menu chose a :class:`Layout`.
    layout_asked = Signal(object)
    #: What the pointer is over, in words; empty over nothing.
    hovered = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._placed: PlacedMap | None = None
        self._stage_map = StageMap()
        self._nicknames: Nicknames = {}
        self._level_current: int | None = None
        self._selected: Edge | None = None
        #: A left press: its point, what it was on and that node's corner.
        self._press: tuple[QPointF, Hit, tuple[int, int]] | None = None
        self._dragging = False
        #: Where the map's corner is, past the padding, and view pixels a
        #: map unit.
        self._origin = QPointF()
        self._zoom = 1.0
        self._passive = False
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    @property
    def placed(self) -> PlacedMap | None:
        return self._placed

    @property
    def selected(self) -> Edge | None:
        """The edge highlighted: the canvas's selected exit's or marker's."""
        return self._selected

    def show_map(
        self,
        shown: PlacedMap | None,
        stage_map: StageMap,
        nicknames: Nicknames,
        level_current: int | None,
        selected: Edge | None,
    ) -> None:
        """Paint ``shown``, naming levels by ``nicknames`` over ``stage_map``
        (:mod:`shiny_egg.nicknames`), the title of
        ``level_current`` accented and ``selected`` highlighted. A drag under way
        keeps the node it moves where the pointer has it."""
        if self._dragging and shown is not None:
            level = self._press[1].level
            shown = shown.moved(level, *self._placed.positions[level])
        self._placed = shown
        self._stage_map = stage_map
        self._nicknames = nicknames
        self._level_current = level_current
        self._selected = selected
        self._fit()
        self.update()

    @property
    def origin(self) -> QPointF:
        """Where the map's corner is in the view: the padding before it."""
        return QPointF(self._origin)

    @property
    def zoom(self) -> float:
        """View pixels a map unit."""
        return self._zoom

    def set_frame(self, zoom: float, across: int, down: int) -> None:
        """Draw the map at ``zoom``, padded by ``across`` and ``down`` view
        pixels on each side."""
        self._zoom = zoom
        self._origin = QPointF(across, down)
        self._fit()
        self.update()

    def to_map(self, pos: QPointF) -> QPointF:
        """View point ``pos`` in map units."""
        return (pos - self._origin) / self._zoom

    def from_map(self, at: QPointF) -> QPointF:
        """Map point ``at`` in the view."""
        return at * self._zoom + self._origin

    def _fit(self) -> None:
        width, height = (0, 0) if self._placed is None else self._placed.extent()
        across, down = round(self._origin.x()), round(self._origin.y())
        self.resize(
            ceil(width * self._zoom) + 2 * across,
            ceil(height * self._zoom) + 2 * down,
        )

    def set_passive(self, passive: bool) -> None:
        """The pan's hand is up: the pointer is the pan's, and nothing is
        hovered."""
        self._passive = passive
        if passive:
            self.hovered.emit("")

    @property
    def passive(self) -> bool:
        return self._passive

    # -- the pointer -----------------------------------------------------------

    def hit_at(self, pos: QPointF) -> Hit | None:
        """What is under view point ``pos``."""
        if self._placed is None:
            return None
        at = self.to_map(pos)
        return self._placed.at((at.x(), at.y()))

    def _yields(self, event: QMouseEvent) -> bool:
        """The pan's, and passed up to the area: everything while the hand is
        up, and a middle press. Qt sends a held button's moves and its
        release here, to the widget it went down on."""
        if self._passive or event.button() == Qt.MouseButton.MiddleButton:
            event.ignore()
            return True
        return False

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._yields(event):
            return
        hit = self.hit_at(event.position())
        if event.button() != Qt.MouseButton.LeftButton or hit is None:
            return
        self._press = event.position(), hit, self._placed.positions[hit.level]
        self._dragging = False

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._yields(event):
            return
        if self._press is None:
            self._hover(self.hit_at(event.position()))
            return
        start, hit, (x, y) = self._press
        moved = event.position() - start
        if not self._dragging:
            if not past_drag(start, event.position()):
                return
            self._dragging = True
        moved /= self._zoom
        self._placed = self._placed.moved(hit.level, x + moved.x(), y + moved.y())
        self._fit()
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._yields(event):
            return
        if event.button() != Qt.MouseButton.LeftButton or self._press is None:
            return
        hit = self._press[1]
        dragged, self._press, self._dragging = self._dragging, None, False
        if dragged:
            self.dropped.emit(hit.level, *self._placed.positions[hit.level])
        else:
            self.clicked.emit(hit)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._yields(event):
            return
        hit = self.hit_at(event.position())
        if event.button() == Qt.MouseButton.LeftButton and hit is not None:
            self._press = None
            self.double_clicked.emit(hit)

    def leaveEvent(self, event) -> None:  # noqa: N802, ANN001 - Qt override
        self._hover(None)
        super().leaveEvent(event)

    def _hover(self, hit: Hit | None) -> None:
        """A pointing hand over what a click or a double-click acts on, and
        what it is in words."""
        if hit is None:
            self.unsetCursor()
        else:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hovered.emit(
            "" if hit is None else described(hit, self._stage_map, self._nicknames)
        )

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802 - Qt override
        if self._placed is None:
            return
        menu = layout_menu(self, self._placed.layout)
        menu.triggered.connect(lambda row: self.layout_asked.emit(Layout(row.data())))
        menu.exec(event.globalPos())

    # -- the draw --------------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        palette = self.palette()
        painter.fillRect(self.rect(), palette.color(QPalette.ColorRole.Base))
        if self._placed is not None:
            painter.translate(self._origin)
            painter.scale(self._zoom, self._zoom)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setFont(small_font(self))
            self._paint(painter, palette)
        painter.end()

    def _paint(self, painter: QPainter, palette: QPalette) -> None:
        shown = self._placed
        exit_map = shown.map
        for level in exit_map.mapped:
            self._paint_level(painter, palette, level)
        for stub in exit_map.stubs:
            self._paint_stub(painter, palette, stub)
        # Over the grids' backgrounds and under the cells' marks.
        line = QColor(warp_color(palette))
        line.setAlpha(EDGE_ALPHA)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(line, EDGE_WIDTH))
        for edge in exit_map.lines():
            if edge != self._selected:
                painter.drawPath(_path(shown, edge))
        ink = palette.color(QPalette.ColorRole.Text)
        if self._selected is not None:
            painter.setPen(QPen(ink, SELECTED_WIDTH))
            painter.drawPath(_path(shown, self._selected))
        for level in exit_map.mapped:
            self._paint_cells(painter, palette, level)

    def _paint_level(self, painter: QPainter, palette: QPalette, level: int) -> None:
        shown = self._placed
        title = shown.title_box(level)
        font = small_font(self)
        if level == self._level_current:
            font.setBold(True)
            painter.setPen(warp_color(palette))
        else:
            painter.setPen(palette.color(QPalette.ColorRole.Text))
        painter.setFont(font)
        name = painter.fontMetrics().elidedText(
            short_name(self._stage_map, self._nicknames, level),
            Qt.TextElideMode.ElideRight,
            title[2],
        )
        painter.drawText(
            _rect(title),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            name,
        )
        grid = shown.grid_box(level)
        painter.fillRect(_rect(grid), palette.color(QPalette.ColorRole.Button))
        faint = QColor(palette.color(QPalette.ColorRole.Text))
        faint.setAlpha(LINE_ALPHA)
        painter.setPen(QPen(faint, 1))
        x, y = grid[0], grid[1]
        for column in range(1, SCREENS_WIDE):
            painter.drawLine(
                QPointF(x + column * CELL, y),
                QPointF(x + column * CELL, y + GRID_HEIGHT),
            )
        for row in range(1, SCREENS_TALL):
            painter.drawLine(
                QPointF(x, y + row * CELL), QPointF(x + GRID_WIDTH, y + row * CELL)
            )
        painter.setPen(QPen(palette.color(QPalette.ColorRole.Mid), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(_rect(grid, 0.5))

    def _paint_stub(self, painter: QPainter, palette: QPalette, stub: int) -> None:
        box = _rect(self._placed.box(stub), 0.5)
        painter.setPen(QPen(palette.color(QPalette.ColorRole.Mid), 1))
        painter.setBrush(palette.color(QPalette.ColorRole.Button))
        painter.drawRoundedRect(box, 3, 3)
        painter.setPen(palette.color(QPalette.ColorRole.ButtonText))
        painter.setFont(small_font(self))
        inside = box.adjusted(5, 0, -5, 0)
        name = painter.fontMetrics().elidedText(
            short_name(self._stage_map, self._nicknames, stub),
            Qt.TextElideMode.ElideRight,
            round(inside.width()),
        )
        painter.drawText(
            inside, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name
        )

    def _paint_cells(self, painter: QPainter, palette: QPalette, level: int) -> None:
        """A level's landings outlined, then its exit cells filled, and the
        selected edge's ends outlined over them."""
        shown = self._placed
        selected = self._selected
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ARRIVAL, LANDING_WIDTH))
        for screen in shown.map.landings(level):
            painter.drawRect(_rect(shown.cell_box(level, screen), 1))
        fills = {Kind.WARP: warp_color(palette), Kind.BATTLE: battle_color(palette)}
        painter.setPen(Qt.PenStyle.NoPen)
        for screen, kind in shown.map.exit_cells(level).items():
            painter.setBrush(fills[kind])
            painter.drawRect(_rect(shown.cell_box(level, screen), 1.5))
        if selected is None:
            return
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(palette.color(QPalette.ColorRole.Text), SELECTED_WIDTH))
        if selected.source == level:
            painter.drawRect(_rect(shown.cell_box(level, selected.screen), 0.5))
        if selected.destination == level:
            painter.drawRect(_rect(shown.cell_box(level, selected.landing), 0.5))


def _path(shown: PlacedMap, edge: Edge) -> QPainterPath:
    start, first, second, end = (QPointF(*point) for point in shown.curve(edge))
    path = QPainterPath(start)
    path.cubicTo(first, second, end)
    return path


def layout_menu(parent: QWidget, current: Layout) -> QMenu:
    """The three layouts as rows, ``current`` checked; each row's data is
    its :class:`Layout`'s value."""
    menu = QMenu(parent)
    group = QActionGroup(menu)
    for layout in Layout:
        row = QAction(layout.label, menu)
        row.setCheckable(True)
        row.setChecked(layout is current)
        row.setData(layout.value)
        group.addAction(row)
        menu.addAction(row)
    return menu


class Legend(QWidget):
    """A swatch and a word for each mark of the map."""

    _GAP = 6
    _SWATCH = CELL

    def _items(self) -> list[tuple[str, QColor, bool]]:
        palette = self.palette()
        return [
            ("Warp exit", warp_color(palette), True),
            ("Mini-battle", battle_color(palette), True),
            ("Arrival", ARRIVAL, False),
        ]

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        metrics = self.fontMetrics()
        width = sum(
            self._SWATCH + self._GAP + metrics.horizontalAdvance(text) + 2 * self._GAP
            for text, _, _ in self._items()
        )
        return QSize(width, max(metrics.height(), self._SWATCH) + 2)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        x = 0
        top = (self.height() - self._SWATCH) // 2
        for text, color, filled in self._items():
            swatch = QRectF(x + 1, top + 1, self._SWATCH - 2, self._SWATCH - 2)
            if filled:
                painter.fillRect(swatch, color)
            else:
                painter.save()
                painter.setPen(QPen(color, LANDING_WIDTH))
                painter.drawRect(swatch)
                painter.restore()
            x += self._SWATCH + self._GAP
            width = self.fontMetrics().horizontalAdvance(text)
            painter.drawText(
                QRectF(x, 0, width, self.height()), Qt.AlignmentFlag.AlignVCenter, text
            )
            x += width + 2 * self._GAP
        painter.end()


class MapArea(PictureArea):
    """Scrolls an :class:`ExitMapView` as the level canvas's view scrolls
    its picture: padded on each axis by the viewport less :data:`KEPT`, so
    a map smaller than the view still pans and a corner can sit in its
    middle; the wheel scrolls and zooms as the level canvas's does, through
    :data:`ZOOM_STEPS` about the pointer; a drag with the middle
    button, or the left one while Space is held, pans."""

    wheel_follows_setting = True

    #: The zoom, after it changed.
    zoomed = Signal(float)

    def __init__(self, view: ExitMapView, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidget(view)
        self.setWidgetResizable(False)
        # The padding follows the viewport's size: a bar that came and went
        # would resize it, and the padding with it.
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.panner = Panner(self, view)
        self.panner.handed.connect(view.set_passive)
        self._step = ZOOM_STEPS.index(1.0)

    @property
    def zoom(self) -> float:
        return ZOOM_STEPS[self._step]

    def _refit(self, zoom: float, held: QPointF) -> None:
        """Draw at ``zoom``, padded for the viewport as it is now, the map
        point under viewport point ``held`` kept there."""
        view = self.widget()
        across, down = self.horizontalScrollBar(), self.verticalScrollBar()
        at = view.to_map(held + QPointF(across.value(), down.value()))
        viewport = self.viewport()
        view.set_frame(
            zoom,
            padding(viewport.width(), KEPT * zoom),
            padding(viewport.height(), KEPT * zoom),
        )
        corner = view.from_map(at) - held
        across.setValue(round(corner.x()))
        down.setValue(round(corner.y()))

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        """Pad for the viewport as it is now, the map held where it shows."""
        super().resizeEvent(event)
        self._refit(self.zoom, QPointF())

    def zoom_by(self, steps: int, held: QPointF | None = None) -> None:
        """Step the zoom by ``steps``, up positive, holding the map point
        under viewport point ``held``, or under the view's middle."""
        step = min(max(self._step + steps, 0), len(ZOOM_STEPS) - 1)
        self._zoom_to(step, held)

    def actual_size(self) -> None:
        """Zoom to 100%, holding the view's middle."""
        self._zoom_to(ZOOM_STEPS.index(1.0), None)

    def _zoom_to(self, step: int, held: QPointF | None) -> None:
        if step == self._step:
            return
        self._step = step
        if held is None:
            held = QPointF(self.viewport().rect().center())
        self._refit(self.zoom, held)
        self.zoomed.emit(self.zoom)

    def home(self) -> None:
        """Scroll the map's corner to the view's."""
        origin = self.widget().origin
        self.horizontalScrollBar().setValue(round(origin.x()))
        self.verticalScrollBar().setValue(round(origin.y()))

    def _wheel_zoom(self, steps: int, at: QPointF) -> None:
        self.zoom_by(steps, at)


class ExitMapWindow(QDialog):
    """A heading and the Layout box over the map, what the pointer is over
    and the legend under it, or one sentence where there is no map to show.
    Kept by the main window for its whole life and given each project by
    :meth:`set_project`; it follows the pane only while it is shown."""

    #: A sentence for the status bar that is an error: the map's file
    #: could not be read or written.
    warned = Signal(str)

    def __init__(self, pane: LevelPane, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {TITLE}")
        self.setModal(False)
        self._pane = pane
        self._project: Project | None = None
        #: Each stage's layout and positions, as the file holds them.
        self._states: dict[str, MapState] = {}
        #: Why the file could not be read, which the window says in place of
        #: the map; ``None`` when it was.
        self._problem: str | None = None
        #: The state key of the map shown, while one is.
        self._key: str | None = None

        self.heading = QLabel()
        self.heading.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.layout_box = QComboBox()
        for layout in Layout:
            self.layout_box.addItem(layout.label)
        self.layout_box.setToolTip(
            "How the levels are arranged; choose one again to undo dragged levels"
        )
        self.layout_box.activated.connect(
            lambda row: self.choose_layout(list(Layout)[row])
        )
        #: The zoom in effect, in percent.
        self.zoom_label = QLabel(zoom_text(1.0))
        self.zoom_label.setToolTip(
            "The zoom; change it with the wheel or the View keys"
        )
        top = QHBoxLayout()
        top.addWidget(self.heading, 1)
        top.addWidget(self.zoom_label)
        top.addWidget(QLabel("Layout:"))
        top.addWidget(self.layout_box)

        self.view = ExitMapView()
        self.view.clicked.connect(self._clicked)
        self.view.double_clicked.connect(self._double_clicked)
        self.view.dropped.connect(self._dropped)
        self.view.layout_asked.connect(self.choose_layout)
        self.scroll = MapArea(self.view)
        self.scroll.zoomed.connect(
            lambda zoom: self.zoom_label.setText(zoom_text(zoom))
        )
        # The canvas's View keys, live while this window is the active one;
        # anchored on the middle of the view.
        self.key_actions = window_keys(
            self,
            [
                ("Zoom In", ZOOM_IN_KEYS, lambda: self.scroll.zoom_by(1)),
                ("Zoom Out", ZOOM_OUT_KEY, lambda: self.scroll.zoom_by(-1)),
                ("Actual Size", ACTUAL_SIZE_KEY, self.scroll.actual_size),
            ],
        )
        #: What the pointer is over.
        self.line = QLabel()
        self.line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.view.hovered.connect(self.line.setText)
        self.empty = QLabel()
        self.empty.setWordWrap(True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.empty)
        self.pages.addWidget(self.scroll)

        bottom = QHBoxLayout()
        bottom.addWidget(Legend(), 1)
        bottom.addWidget(close_box(self))
        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.pages, 1)
        layout.addWidget(self.line)
        layout.addLayout(bottom)
        screen = self.screen().availableGeometry()
        self.resize(
            int(screen.width() * WIDTH_SHARE), int(screen.height() * HEIGHT_SHARE)
        )

        for signal in (
            pane.level_changed,
            pane.changed,
            pane.stages_changed,
            pane.warps_changed,
            pane.workspace_set,
            pane.nicknames_changed,
        ):
            signal.connect(self.refresh)
        self.refresh()

    def set_project(self, project: Project | None) -> None:
        """Map ``project``'s stages, reading its file of layouts and
        positions; a file that cannot be read is said, in the status bar and
        in place of the map, and never written over."""
        self._project = project
        self._states = {}
        self._problem = None
        if project is not None:
            try:
                self._states = read_states(project.root)
            except ProjectError as error:
                self._problem = str(error)
                self.warned.emit(self._problem)
        self.refresh()

    @property
    def message(self) -> str | None:
        """The sentence shown in place of the map; ``None`` while it shows."""
        return None if self.pages.currentWidget() is self.scroll else self.empty.text()

    # -- what is shown ---------------------------------------------------------

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        self.refresh()
        super().showEvent(event)

    def refresh(self) -> None:
        """Map the stage of the current level as the index has it now, or
        say why there is no map; only while the window is shown, which
        catches up as it opens."""
        if not self.isVisible():
            return
        pane = self._pane
        level = pane.level
        files = pane.project_levels
        if self._project is None or level is None:
            self._say(NO_LEVEL)
        elif self._problem is not None:
            self._say(self._problem)
        elif files is None or files.properties() is None:
            self._say(UNBUILT)
        else:
            stage, levels = subject(pane.stage_map, level)
            exit_map = map_of(pane.warps, levels, frozenset(files.levels()))
            key = state_key(stage, level)
            state = self._states.get(key, MapState())
            self.heading.setText(
                heading(stage, level, exit_map, pane.stage_map, pane.nicknames)
            )
            self.heading.setToolTip(self.heading.text())
            self.layout_box.setEnabled(True)
            self.layout_box.setCurrentIndex(list(Layout).index(state.layout))
            self.pages.setCurrentWidget(self.scroll)
            # Another stage starts at its corner; the same one stays put.
            shown, self._key = self._key, key
            self.view.show_map(
                placed(exit_map, state),
                pane.stage_map,
                pane.nicknames,
                level,
                self._selected(exit_map),
            )
            if shown != key:
                self.scroll.home()

    def _say(self, text: str) -> None:
        self._key = None
        self.heading.setText("")
        self.heading.setToolTip("")
        self.layout_box.setEnabled(False)
        self.empty.setText(text)
        self.pages.setCurrentWidget(self.empty)
        self.view.show_map(None, self._pane.stage_map, {}, None, None)

    def _selected(self, exit_map: ExitMap) -> Edge | None:
        """The edge of the canvas's selected exit or selected arrival
        marker."""
        editor = self._pane.editor
        if editor is None or editor.document is None:
            return None
        uid = editor.selected_exit
        if uid is not None:
            return exit_map.edge(
                (editor.document.level, editor.document.exit(uid).screen)
            )
        warp = editor.selected_arrival
        return None if warp is None else exit_map.edge(warp.key)

    # -- what the person did ---------------------------------------------------

    def choose_layout(self, layout: Layout) -> None:
        """Lay the stage shown out as ``layout``, its dragged positions
        dropped, and keep that."""
        self._keep(MapState(layout))

    def _dropped(self, level: int, x: int, y: int) -> None:
        """A node was dragged to ``x``, ``y``: keep it there."""
        state = self._states.get(self._key, MapState())
        self._keep(replace(state, positions={**state.positions, level: (x, y)}))

    def _keep(self, state: MapState) -> None:
        self._states[self._key] = state
        try:
            write_states(self._project.root, self._states)
        except OSError as error:
            name = Path(self._project.name, EXIT_MAP_FILE).as_posix()
            self.warned.emit(f"Could not save {name}: {error}")
        self.refresh()

    def _clicked(self, hit: Hit) -> None:
        """A click on an exit cell of the current level selects its exit,
        on a landing there its first arrival marker; elsewhere it does
        nothing."""
        tab = self._pane.tab
        if hit.level != self._pane.level:
            return
        if hit.target is Target.EXIT and hit.exit is not None:
            tab.reveal((), (), exits=(hit.screen,))
        elif hit.arrival is not None:
            tab.reveal((), (), arrivals=(hit.arrival,))

    def _double_clicked(self, hit: Hit) -> None:
        """Go to the level under the pointer, centred on its screen, and
        select the exit or the arrival marker clicked."""
        pane = self._pane
        if hit.screen is None:
            pane.go_to(hit.level)
            return
        pane.go_to(hit.level, middle(screen_box(hit.screen)))
        self._clicked(hit)
