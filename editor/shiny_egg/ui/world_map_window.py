"""Project > World Map: what the world map says about each level, on the map
and as a table, and changed.

A bar of the world shown, the zoom, which Yoshis the map shows, Edit Map
Tilemap and Edit Level Icons, then three bands across the window: the
world's slots as a table whose cells hand their edits on; the selected
slot's entrance, checkpoints and Yoshi walk positions; and a world's map
band with its stages' Yoshis (:func:`shiny_egg.world_map_yoshis.yoshis_picture`,
drawn off the UI thread and kept per world) in a
:class:`~shiny_egg.ui.canvas.Canvas`, each stage's walk drawn from its
body's middle and its hop dashed to the next. A click selects a stage or one
of its walk points; a drag moves it and is one step on release; arrows nudge. Every edit
is one :func:`~shiny_egg.project_history.edit_files` step; the window follows the
workspace and reads the files again only when they read otherwise. Edit Map
Tilemap asks for the Tilemap Editor on the world's map
(:attr:`WorldMapWindow.edit_requested`), and Edit Level Icons for the Pixel
Editor on the panel's level pictures under the world's colors
(:attr:`WorldMapWindow.icons_requested`).

``docs/editor/world-map.md`` "The window" is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPoint,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QImage,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QPushButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import (
    graphics,
    level_icons,
    level_settings,
    palette_map,
    palettes,
    world_map,
    world_map_yoshis,
)
from shiny_egg import world_map_rows as rows
from shiny_egg.asset_preview import held_graphics
from shiny_egg.exits import ARRIVALS
from shiny_egg.graphics import GraphicsError
from shiny_egg.landmarks import LandmarkKey
from shiny_egg.levels import level_ids
from shiny_egg.marks import boxed
from shiny_egg.nicknames import with_nickname
from shiny_egg.play_start import arrival_point
from shiny_egg.preview import PALETTE_BLOB
from shiny_egg.project_history import edit_files
from shiny_egg.raster import Raster
from shiny_egg.stages import MIDWAY_PAGES, StageMap, slot_label
from shiny_egg.tilemap_layers import EditRequest
from shiny_egg.tilemap_rows import AUTOMATIC
from shiny_egg.tilemaps import Sources, sources_in
from shiny_egg.ui.canvas import (
    ZOOM_STEPS,
    CanvasView,
    Mark,
    ants,
    linked,
)
from shiny_egg.ui.file_list import file_table, selected_row
from shiny_egg.ui.keys import arrow_step
from shiny_egg.ui.messages import (
    button_row,
    confirm,
    heading,
    note,
    push_button,
    scrolled,
)
from shiny_egg.ui.picked_cells import VALUE_ROLE, PickedCells
from shiny_egg.ui.picture_view import ZoomBox
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.render import black_image, raster_to_image
from shiny_egg.ui.searchable_combo import StillComboBox, StillSpinBox
from shiny_egg.ui.walk_marks import (
    cased,
    hop_mark,
    line_marks,
    point_marks,
    walk_line,
)
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace, WorkspaceView
from shiny_egg.world_map import (
    BAND_HEIGHT,
    WALK_POINTS,
    Entrance,
    Midway,
    WorldMap,
)
from shiny_egg.world_map_rows import BAND_WIDTH, Hit
from shiny_egg.world_map_yoshis import Yoshis
from yi_tools.features import ADVANCED_LEVEL_SETTINGS
from yi_tools.level_data import SLOTS_PER_WORLD, WORLDS

TITLE = "World Map"
WARNING = (
    "Entrance and checkpoint edits reach the game at the next build; Yoshi "
    "colors, map positions and walk points reach a test run right away."
)
PAGES_NOTE = (
    "Where a restart from a middle ring begins: page k when the player's "
    "level has Item Memory k."
)
#: The pages' note while the rings have checkpoints of their own.
RING_PAGES_NOTE = (
    f"With {ADVANCED_LEVEL_SETTINGS.name} on, a restart begins at the "
    "checkpoint of the last middle ring touched, set for each ring in the "
    "level, and not at these pages."
)
READING = "Reading the map's graphics..."
#: The files the tables and the colors are read from.
SOURCES = (*world_map.DOCUMENTS, world_map.LEVEL_IDS, PALETTE_BLOB.path)
#: The canvas's zoom to begin with.
START_ZOOM = 2
#: The table's columns.
COLUMNS = (
    "Level",
    "Name",
    "Plays",
    "Unlocks",
    "Yoshi",
    "Path Yoshi",
    "Standing Yoshi",
    "Icon Palette",
)
(
    LEVEL,
    NAME,
    PLAYS,
    UNLOCKS,
    YOSHI,
    PATH_YOSHI,
    STANDING_YOSHI,
    ICON_PALETTE,
) = range(len(COLUMNS))
#: What each column is, as its title's tooltip says.
COLUMN_TIPS = {
    PLAYS: "The level the slot plays",
    UNLOCKS: "The slot that clearing this one unlocks on the map",
    YOSHI: "The Yoshi color the level is played with",
    PATH_YOSHI: (
        "The palette of the Yoshi carrying Baby Mario on the map at this level"
    ),
    STANDING_YOSHI: "The look of the small Yoshi standing at the stage on the map",
    ICON_PALETTE: (
        "The background palette row the level panel's picture is drawn in once "
        "the stage is cleared"
    ),
}
#: A standing Yoshi cell's tooltip in Worlds 1-5, formatted with its stage.
SHARED_STANDING = (
    "Worlds 1-5 share Stage {}'s standing Yoshi: setting it here sets it in "
    "each of them"
)
#: The splitter's bands, top to bottom: the table, the selected slot's
#: editing, and the map with its world picker.
TABLE_BAND, EDIT_BAND, MAP_BAND = range(3)
#: The rows the table opens for, before a world's are read: its eight
#: stages, Extra and bonus.
TABLE_ROWS = 10
#: The window's width to begin with: the table's columns and a checkpoint
#: page's row across.
START_WIDTH = 1180
#: The slot's band's rows to begin with, besides the walk positions' boxes:
#: its title and entrance, the checkpoints' title and note, four pages, and
#: the walk positions' title.
EDIT_ROWS = 7
#: The narrowest Name goes: a stage name of middling length.
NAME_WIDTH = 150
#: The columns given more than their contents, and by how much: room round
#: a swatch and its name.
WIDENED = (YOSHI, PATH_YOSHI, STANDING_YOSHI, ICON_PALETTE)
WIDENING = 1.3
#: A swatch strip's size, in logical pixels.
SWATCH = (30, 12)
#: A walk point's mark: a box this many pixels each side of it.
POINT_SIDE = 3
#: The ring round the selected point's box, in logical pixels.
HELD_RING = 2
#: The Show box's entries: what each stage of the map shows, by its text.
SHOWN = (("Standing Yoshis", Yoshis.STANDING), ("Path Yoshi", Yoshis.PATH))
SHOW_TIP = (
    "Which Yoshi the map draws at each stage: its standing Yoshi, or the Yoshi "
    "carrying Baby Mario in the stage's Path Yoshi color"
)
#: The slot's band's section of the Yoshi's map position and walk points.
WALK_TITLE = "Yoshi Walk Positions"
#: Why Edit Map Tilemap is not offered yet.
EDIT_WAITS = "Available once the map's graphics are loaded"
#: Edit Level Icons' entries: the text, the tooltip and whether the stages
#: are drawn in the grey look.
ICONS_ENTRIES = (
    ("&Cleared", "Edit the icons in color, as the map shows a cleared level", False),
    (
        "&Uncleared",
        "Edit the icons in the gray the map shows for a level not yet "
        "cleared; Extra and bonus icons have no gray look",
        True,
    ),
)
#: Why Edit Level Icons is not offered yet.
ICONS_WAIT = "Available once the map's graphics and colors are loaded"
#: The words of a table point and a cell.
WORD_MAX = 0xFFFF
BYTE_MAX = 0xFF


def read_sources(view: WorkspaceView) -> Sources:
    """What drawing a map reads besides the files, as ``view`` has them:
    run on the reader's thread."""
    return sources_in(view)


def swatch_icon(words: Sequence[int]) -> QIcon:
    """A strip of ``words``' colors, side by side."""
    width, height = SWATCH
    image = QImage(width, height, QImage.Format.Format_RGB32)
    for x in range(width):
        red, green, blue = palettes.rgb(words[x * len(words) // width])
        color = QColor(red, green, blue).rgb()
        for y in range(height):
            image.setPixel(x, y, color)
    return QIcon(QPixmap.fromImage(image))


class _PageRow:
    """The widgets of one checkpoint page."""

    def __init__(self, page: int) -> None:
        self.title = QLabel(f"Page {page}")
        self.level = StillComboBox("1-Extra #10 $FF")
        self.level.setToolTip("The level the restart loads")
        self.x = StillSpinBox(BYTE_MAX, "The tile column the player enters at")
        self.y = StillSpinBox(BYTE_MAX, "The tile row of the top of the player")
        self.arrival = QComboBox()
        for state, name in ARRIVALS.items():
            self.arrival.addItem(name, state)
        self.arrival.setToolTip("How the player arrives")
        self.x_label = QLabel("X")
        self.y_label = QLabel("Y")
        self.go = QPushButton("Go to")
        self.clear = QPushButton("Clear")
        self.unused = QLabel("Unused")
        self.use = QPushButton("Use")
        self.use.setToolTip("Fill this page with the slot's entrance")
        self.used_widgets = (
            self.level,
            self.x,
            self.y,
            self.arrival,
            self.go,
            self.clear,
        )
        for button in (self.go, self.clear, self.use):
            button.setAutoDefault(False)

    def place(self, grid: QGridLayout, row: int) -> None:
        """One row of ``grid``: the level, the cell, the arrival and the
        buttons, or Unused and Use."""
        grid.addWidget(self.title, row, 0)
        for column, widget in enumerate(
            (
                self.level,
                self.x_label,
                self.x,
                self.y_label,
                self.y,
                self.arrival,
                self.go,
                self.clear,
            ),
            1,
        ):
            grid.addWidget(widget, row, column)
        grid.addWidget(self.unused, row, 1)
        grid.addWidget(self.use, row, 7)

    def set_visible(self, shown: bool, used: bool) -> None:
        self.title.setVisible(shown)
        for widget in (*self.used_widgets, self.x_label, self.y_label):
            widget.setVisible(shown and used)
        self.unused.setVisible(shown and not used)
        self.use.setVisible(shown and not used)


class WorldMapWindow(ProjectWindow):
    """The world map's tables. Kept by the window and given the workspace by
    :meth:`show_workspace`; ``pane`` gives the stage map and the nicknames,
    says when either changes, and goes to a level."""

    #: Edit Map Tilemap was asked for: an
    #: :class:`~shiny_egg.tilemap_layers.EditRequest` on the world's map.
    edit_requested = Signal(object)
    #: Edit Level Icons was asked for: the
    #: :class:`~shiny_egg.level_icons.LevelIcons` sheet under the shown
    #: world's colors.
    icons_requested = Signal(object)

    TITLE = TITLE

    def __init__(self, pane: QObject, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pane = pane
        #: :data:`SOURCES` as last read.
        self._read: tuple[bytes, ...] | None = None
        self.found: WorldMap | None = None
        self._stock: WorldMap | None = None
        self.edited: dict[int, frozenset[world_map.Part]] = {}
        self._blob = b""
        self._yoshi_palettes: tuple[tuple[int, ...], ...] = ()
        self._path_palettes: tuple[tuple[int, ...], ...] = ()
        #: Each standing Yoshi look's colors, by world, then look.
        self._standing_palettes: dict[int, tuple[tuple[int, ...], ...]] = {}
        #: Each BG palette row's colors, by world, then row.
        self._icon_colors: dict[int, tuple[tuple[int, ...], ...]] = {}
        self._levels: tuple[int, ...] = ()
        self._families: tuple[palettes.Family, ...] = ()
        self.world = 1
        #: What each stage of the map shows.
        self.shown = Yoshis.STANDING
        self.slot: int | None = None
        #: The selected walk point of :attr:`slot`, else its Yoshi.
        self.point: int | None = None
        #: The drag in flight: what it holds and the tables' point it is at.
        self._drag: tuple[Hit, tuple[int, int]] | None = None
        #: Where the drag's point is from the pointer, in band pixels: it
        #: moves as grabbed, not to the pointer.
        self._grab = (0, 0)
        self._hover: Hit | None = None
        #: The map's sources, once read, and each world's picture with what
        #: it was drawn from.
        self._known: Sources | None = None
        self._pictures: dict[int, tuple[tuple, QImage]] = {}
        self._sourcer = self._reader_for()
        self._drawer = self._reader_for()
        self._filling = False

        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.world_box = QComboBox()
        for world in range(1, WORLDS + 1):
            self.world_box.addItem(f"World {world}", world)
        self.world_box.activated.connect(lambda at: self.show_world(at + 1))
        bar.addWidget(self.world_box)
        self.zoom = ZoomBox(ZOOM_STEPS)
        bar.addWidget(self.zoom)
        bar.addWidget(QLabel("Show"))
        self.show_box = QComboBox()
        for text, shown in SHOWN:
            self.show_box.addItem(text, shown)
        self.show_box.setToolTip(SHOW_TIP)
        self.show_box.activated.connect(
            lambda at: self.show_yoshis(self.show_box.itemData(at))
        )
        bar.addWidget(self.show_box)
        self.edit_tilemap_button = QPushButton("Edit Map &Tilemap")
        self.edit_tilemap_button.setAutoDefault(False)
        self.edit_tilemap_button.clicked.connect(self.edit_tilemap)
        self.edit_icons_button = QPushButton("Edit Level &Icons")
        self.edit_icons_button.setAutoDefault(False)
        self.icons_menu = QMenu(self.edit_icons_button)
        self.icons_menu.setToolTipsVisible(True)
        for text, tip, uncleared in ICONS_ENTRIES:
            entry = self.icons_menu.addAction(text)
            entry.setToolTip(tip)
            entry.triggered.connect(
                lambda _=False, uncleared=uncleared: self.edit_icons(uncleared)
            )
        self.edit_icons_button.setMenu(self.icons_menu)
        self._can_edit_tilemap()
        bar.addWidget(self.edit_tilemap_button)
        bar.addWidget(self.edit_icons_button)
        bar.addStretch(1)
        layout.addLayout(bar)
        self.split = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(self.split, 1)

        top = QWidget()
        column = QVBoxLayout(top)
        column.setContentsMargins(0, 0, 0, 0)
        self.view = CanvasView(64)
        self.view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.canvas = self.view.canvas
        self.canvas.set_picture(
            black_image(BAND_WIDTH, BAND_HEIGHT), QColor(Qt.GlobalColor.black)
        )
        self.view.set_zoom(START_ZOOM)
        self.zoom.set_zoom(START_ZOOM)
        self.zoom.activated.connect(lambda at: self.view.set_zoom(ZOOM_STEPS[at]))
        self.view.zoom_changed.connect(self.zoom.set_zoom)
        self.canvas.clicked.connect(self._clicked)
        self.canvas.drag_begun.connect(self._drag_begun)
        self.canvas.drag_moved.connect(self._drag_moved)
        self.canvas.drag_ended.connect(self._drag_ended)
        self.canvas.hovered.connect(self._hovered)
        self.view.installEventFilter(self)
        self.canvas.installEventFilter(self)
        column.addWidget(self.view, 1)
        self.line = QLabel()
        self.line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        column.addWidget(self.line)
        self._top = top

        self._model = QStandardItemModel(0, len(COLUMNS), self)
        self._model.setHorizontalHeaderLabels(list(COLUMNS))
        for column, tip in COLUMN_TIPS.items():
            self._model.setHeaderData(
                column, Qt.Orientation.Horizontal, tip, Qt.ItemDataRole.ToolTipRole
            )
        self.table = file_table(
            self._model, NAME, {}, QAbstractItemView.SelectionMode.SingleSelection
        )
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.SelectedClicked
        )
        self.table.setIconSize(QSize(*SWATCH))
        # The table is its rows' height and no other: nothing to scroll down.
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.viewport().installEventFilter(self)
        self.cells = PickedCells(self._cell_editor, self)
        self.cells.committed.connect(self._cell_committed)
        self.table.setItemDelegate(self.cells)
        self.table.selectionModel().selectionChanged.connect(self._row_selected)
        self.table.doubleClicked.connect(self._row_opened)
        self.split.addWidget(self.table)
        self.details = self._details()
        self.split.addWidget(self.details)
        # The map at the bottom: the table and the slot's band above it.
        self.split.insertWidget(MAP_BAND, top)
        for band in range(3):
            self.split.setCollapsible(band, False)
            self.split.setStretchFactor(band, 1 if band == EDIT_BAND else 0)
        self.split.installEventFilter(self)
        #: The bands' sizes the splitter's next resize sets.
        self._band_sizes: list[int] | None = None

        layout.addWidget(note(WARNING))
        self.revert_button = push_button(
            "Revert &Slot", self.revert_slot, "Revert to the stock version of the slot."
        )
        self.revert_all_button = push_button(
            "Revert &All", self.revert_all, "Revert to the stock version of every slot."
        )
        layout.addLayout(button_row(self, (self.revert_button, self.revert_all_button)))

        self._listen(pane.stages_changed, self._stages_changed)
        self._listen(pane.nicknames_changed, self._relabel_pages)
        self._size_to_fit()

    def _map_height(self) -> int:
        """The map's part at its start: the band whole at its zoom, its
        scroll bar and the line below."""
        view = self.view
        band = round(BAND_HEIGHT * view.canvas.magnification.logical)
        spacing = self._top.layout().spacing()
        return (
            band
            + view.horizontalScrollBar().sizeHint().height()
            + 2 * view.frameWidth()
            + self.line.sizeHint().height()
            + spacing
        )

    def _table_height(self) -> int:
        """The table with every row of the world shown."""
        table = self.table
        rows = self._model.rowCount() or TABLE_ROWS
        return (
            table.horizontalHeader().sizeHint().height()
            + rows * table.verticalHeader().defaultSectionSize()
            + table.horizontalScrollBar().sizeHint().height()
            + 2 * table.frameWidth()
        )

    def _edit_height(self) -> int:
        """The slot's band with a stage's every row shown."""
        row = self.entrance_x.sizeHint().height()
        spacing = self.details.widget().layout().spacing()
        margins = self.details.widget().layout().contentsMargins()
        return (
            EDIT_ROWS * (row + spacing)
            + self.walk_rows[0].sizeHint().height()
            + spacing
            + margins.top()
            + margins.bottom()
            + 2 * self.details.frameWidth()
        )

    def _bands(self) -> list[int]:
        """The heights the bands want, in band order."""
        sizes = [0, 0, 0]
        sizes[TABLE_BAND] = self._table_height()
        sizes[EDIT_BAND] = self._edit_height()
        sizes[MAP_BAND] = self._map_height()
        return sizes

    def _around(self) -> int:
        """The window's height that is not the bands'."""
        rest = self.sizeHint().height() - self.split.sizeHint().height()
        return rest + self.layout().spacing() + 2 * self.split.handleWidth()

    def wanted_height(self) -> int:
        """The height that shows every band whole."""
        return sum(self._bands()) + self._around()

    def _size_to_fit(self) -> None:
        """Open tall enough for every band whole, as far as the screen
        allows."""
        screen = self.screen().availableGeometry()
        self.resize(
            min(START_WIDTH, screen.width()), min(self.wanted_height(), screen.height())
        )
        self.fit_bands()

    def fit_bands(self) -> None:
        """Give the bands the window's height, each what it wants."""
        sizes = self._shared(self._bands(), self.height() - self._around())
        # Sizes set before the splitter is laid out are scaled to the height
        # it has then: they are set again at its next resize.
        self._band_sizes = sizes
        self.split.setSizes(sizes)

    def _shared(self, sizes: list[int], height: int) -> list[int]:
        """``sizes`` made to fill ``height``: the slot's band takes what is
        over, and gives up what is short first, then the table, then the
        map."""
        sizes = list(sizes)
        sizes[EDIT_BAND] += max(0, height - sum(sizes))
        short = sum(sizes) - height
        for band in (EDIT_BAND, TABLE_BAND, MAP_BAND):
            least = self.split.widget(band).minimumSizeHint().height()
            given = max(0, min(short, sizes[band] - least))
            sizes[band] -= given
            short -= given
        return sizes

    def _fit_name(self) -> None:
        """Each column as wide as its contents, those of :data:`WIDENED`
        :data:`WIDENING` times that, and Name the table's width they leave,
        never less than :data:`NAME_WIDTH`. Sized here, not by the header's
        modes, which leave a contents column at its title's width once Name
        is sized by hand."""
        table, header = self.table, self.table.horizontalHeader()
        widths = {
            column: max(table.sizeHintForColumn(column), header.sectionSizeHint(column))
            for column in range(len(COLUMNS))
            if column != NAME
        }
        for column in WIDENED:
            widths[column] = round(widths[column] * WIDENING)
        widths[NAME] = max(NAME_WIDTH, table.viewport().width() - sum(widths.values()))
        for column, width in widths.items():
            if header.sectionSize(column) != width:
                header.resizeSection(column, width)

    def _details(self) -> QWidget:
        """The selected slot's band: its entrance on a row, a row per
        checkpoint page, then the Yoshi walk positions, a box each."""
        holder = QWidget()
        column = QVBoxLayout(holder)

        self.entrance_row = QWidget()
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        self.slot_title = heading("")
        head.addWidget(self.slot_title)
        entrance = QHBoxLayout(self.entrance_row)
        entrance.setContentsMargins(0, 0, 0, 0)
        self.entrance_title = heading("Entrance")
        entrance.addWidget(self.entrance_title)
        self.entrance_x = StillSpinBox(BYTE_MAX, "The tile column the player enters at")
        self.entrance_y = StillSpinBox(
            BYTE_MAX, "The tile row of the top of the player"
        )
        self.go_button = QPushButton("&Go to Entrance")
        self.go_button.setAutoDefault(False)
        self.go_button.clicked.connect(self.go_to_entrance)
        for text, widget in (("X", self.entrance_x), ("Y", self.entrance_y)):
            entrance.addWidget(QLabel(text))
            entrance.addWidget(widget)
            widget.valueChanged.connect(lambda _value: self._entrance_typed())
        entrance.addWidget(self.go_button)
        head.addWidget(self.entrance_row)
        head.addStretch(1)
        column.addLayout(head)

        self.pages_title = heading("Checkpoints")
        self.pages_note = note(PAGES_NOTE)
        self.pages_note.setWordWrap(True)
        titled = QHBoxLayout()
        titled.addWidget(self.pages_title)
        titled.addWidget(self.pages_note, 1)
        column.addLayout(titled)
        self.pages_box = QWidget()
        pages = QGridLayout(self.pages_box)
        pages.setContentsMargins(0, 0, 0, 0)
        pages.setVerticalSpacing(2)
        self.pages: list[_PageRow] = []
        for page in range(MIDWAY_PAGES):
            row = _PageRow(page)
            row.place(pages, page)
            row.level.activated.connect(partial(self._page_typed, page))
            row.arrival.activated.connect(partial(self._page_typed, page))
            for box in (row.x, row.y):
                box.valueChanged.connect(partial(self._page_typed, page))
            row.go.clicked.connect(partial(self.go_to_page, page))
            row.clear.clicked.connect(partial(self.clear_page, page))
            row.use.clicked.connect(partial(self.use_page, page))
            self.pages.append(row)
        pages.setColumnStretch(9, 1)
        column.addWidget(self.pages_box)

        # Its title, and the walk's buttons beside it, leave the row the
        # points' boxes.
        self.walk_head = QWidget()
        head_line = QHBoxLayout(self.walk_head)
        head_line.setContentsMargins(0, 0, 0, 0)
        self.walk_title = heading(WALK_TITLE)
        head_line.addWidget(self.walk_title)
        column.addWidget(self.walk_head)
        self.walk_row = QWidget()
        across = QHBoxLayout(self.walk_row)
        across.setContentsMargins(0, 0, 0, 0)
        self.dot_x = StillSpinBox(
            WORD_MAX, "Where Yoshi stands on the map at this level: x"
        )
        self.dot_y = StillSpinBox(
            WORD_MAX, "Where Yoshi stands on the map at this level: y"
        )
        self.dot_x.valueChanged.connect(lambda _value: self._dot_typed())
        self.dot_y.valueChanged.connect(lambda _value: self._dot_typed())
        self.dot_group = _point_group("Yoshi", self.dot_x, self.dot_y)
        across.addWidget(self.dot_group)
        self.walk_rows: list[PointBox] = []
        self.walk_boxes: list[tuple[StillSpinBox, StillSpinBox]] = []
        for point in range(WALK_POINTS):
            x = StillSpinBox(
                WORD_MAX, f"Walk point {point + 1}, which Yoshi walks after a clear: x"
            )
            y = StillSpinBox(
                WORD_MAX, f"Walk point {point + 1}, which Yoshi walks after a clear: y"
            )
            for box in (x, y):
                box.valueChanged.connect(partial(self._walk_typed, point))
            group = _point_group(str(point + 1), x, y)
            group.setToolTip(f"Walk point {point + 1}, which Yoshi walks after a clear")
            across.addWidget(group)
            self.walk_rows.append(group)
            self.walk_boxes.append((x, y))
        self.add_point_button = push_button("Add &Point", self.add_point)
        self.remove_point_button = push_button("&Remove Point", self.remove_point)
        head_line.addWidget(self.add_point_button)
        head_line.addWidget(self.remove_point_button)
        head_line.addStretch(1)
        across.addStretch(1)
        column.addWidget(self.walk_row)
        self.no_slot = note("Select a level on the map or in the table.")
        column.addWidget(self.no_slot)
        column.addStretch(1)
        return scrolled(holder)

    # -- following the workspace ---------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self._read = None
        stock = workspace.project.stock
        try:
            self._stock = world_map.read(stock)
        except ValueError as error:
            self._stock = None
            self._say(f"The stock world map cannot be read: {error}")

    def _shown(self) -> None:
        """The map's graphics are read again at each showing."""
        workspace = self._workspace
        project = workspace.project
        self._levels = level_ids(project)
        families = palettes.catalogue(palette_map.read_tables(workspace.read_file))
        self._families = families
        self._known = None
        self._can_edit_tilemap()
        self._pictures = {}
        view = workspace.view()
        self._sourcer.ask(
            lambda: read_sources(view), self._sources_read, self._sources_failed
        )

    @property
    def reading(self) -> bool:
        """The map's sources or a picture are on their way."""
        return self._sourcer.reading or self._drawer.reading

    def _stages_changed(self) -> None:
        if self.found is not None:
            self._levels = level_ids(self._workspace.project)
            self._fill()

    def _reread(self) -> None:
        """Read the files again where they changed, and show them."""
        read = self._workspace.read_file
        held = tuple(read(path) for path in SOURCES)
        if held != self._read:
            try:
                found = world_map.read(read)
                blob = palettes.blob_run(held[-1].decode("utf-8"))
                maps = rows.path_yoshi_palettes(self._families, blob.data)
                yoshis = rows.yoshi_palettes(self._families, blob.data)
                standing = rows.standing_yoshi_palettes(self._families, blob.data)
                icon_colors = rows.icon_palette_colors(self._families, blob.data)
                edited = (
                    {} if self._stock is None else world_map.changed(found, self._stock)
                )
            except ValueError as error:
                self._read = None
                self.found = None
                self._say(f"The world map cannot be read: {error}")
                self._model.removeRows(0, self._model.rowCount())
                self.canvas.set_outlines(())
                return
            self._read = held
            self.found, self._blob = found, blob.data
            self._path_palettes, self._yoshi_palettes = maps, yoshis
            self._standing_palettes = standing
            self._icon_colors = icon_colors
            self.edited = edited
        self._fill()
        self._ask_picture()

    # -- the picture -----------------------------------------------------------

    def _sources_read(self, known: object) -> None:
        self._known = known
        self._can_edit_tilemap()
        self._ask_picture()

    def _can_edit_tilemap(self) -> None:
        """Offer Edit Map Tilemap and Edit Level Icons once the map's
        sources are read."""
        ready = self._known is not None
        self.edit_tilemap_button.setEnabled(ready)
        self.edit_tilemap_button.setToolTip(
            "Open this world's map in the Tilemap Editor: BG1, BG2 and BG3"
            if ready
            else EDIT_WAITS
        )
        self.edit_icons_button.setEnabled(ready)
        self.edit_icons_button.setToolTip(
            "Open the level icons above the map, for every world, in the Pixel "
            "Editor, in this world's colors"
            if ready
            else ICONS_WAIT
        )

    def edit_tilemap(self) -> None:
        """Ask for the Tilemap Editor on the shown world's map, its three
        layers filled, BG1's opening, under the screen's own colors."""
        try:
            slots = world_map.map_slots(self._known, self.world)
        except ValueError as error:
            self._say(f"The map's tilemaps cannot be edited: {error}")
            return
        self.edit_requested.emit(EditRequest(self._known, slots[1], AUTOMATIC))

    def edit_icons(self, uncleared: bool) -> None:
        """Ask for the Pixel Editor on the level pictures, under the shown
        world's map screen's colors, the stages in the grey look with
        ``uncleared``: the tables and the files they name
        read, or why not said."""
        read = self._workspace.read_file
        try:
            blob = palettes.blob_run(read(PALETTE_BLOB.path).decode("utf-8")).data
            icons = level_icons.read(read, self._known, self.world, blob, uncleared)
            for file in icons.files:
                graphics.picture(self._workspace, file)
        except (ValueError, GraphicsError) as error:
            self._say(f"The level icons cannot be edited: {error}")
            return
        self.icons_requested.emit(icons)

    def _sources_failed(self, error: Exception) -> None:
        self._say(f"The map's graphics cannot be read: {error}")

    def _picture_key(self, world: int) -> tuple:
        """What world ``world``'s picture is drawn from and may change: the
        colors, its tilemaps, the graphics, the overlay's stamps and the
        workspace's staged changes alike, what the stages show and the
        tables their Yoshis are drawn from."""
        scene = world_map.map_scene(self._known, world)
        read = self._workspace.read_file
        files = [one for one in self._known.files if scene in one.scenes]
        found = self.found
        return (
            self._blob,
            graphics.stamps(self._workspace.project),
            held_graphics(self._workspace.view()),
            *(read(one.relative) for one in files),
            self.shown,
            found.dots_x,
            found.dots_y,
            found.path_yoshi_colors,
            found.standing_yoshis,
            found.standing_yoshis_world6,
        )

    def _ask_picture(self) -> None:
        """Show the world's picture, drawn again only when what it is drawn
        from moved."""
        if self._known is None or self.found is None:
            return
        world = self.world
        key = self._picture_key(world)
        kept = self._pictures.get(world)
        if kept is not None and kept[0] == key:
            self._show_picture(kept[1])
            return
        known, blob, found, shown = self._known, self._blob, self.found, self.shown
        view = self._workspace.view()
        self.line.setText(READING)
        self._drawer.ask(
            lambda: world_map_yoshis.yoshis_picture(
                view, known, world, blob, found, shown
            ),
            lambda raster: self._drawn(world, key, raster),
            self._sources_failed,
        )

    def _drawn(self, world: int, key: tuple, raster: Raster) -> None:
        image = raster_to_image(raster)
        self._pictures[world] = (key, image)
        if world == self.world:
            self._show_picture(image)
            self._show_line()

    def _show_picture(self, image: QImage) -> None:
        if self.canvas.image is not image:
            self.canvas.set_picture(image, QColor(Qt.GlobalColor.black))

    # -- showing ---------------------------------------------------------------

    def show_world(self, world: int) -> None:
        """Show world ``world``: its map and its rows, the selection kept
        only if it is in it."""
        if world != self.world:
            self.world = world
            if self.slot is not None and rows.world_of(self.slot) != world:
                self.slot, self.point = None, None
            self._show_picture(black_image(BAND_WIDTH, BAND_HEIGHT))
        self.world_box.setCurrentIndex(world - 1)
        self._fill()
        self._ask_picture()

    def show_yoshis(self, shown: Yoshis) -> None:
        """Show each stage's Yoshi as ``shown`` says."""
        self.shown = shown
        self.show_box.setCurrentIndex(self.show_box.findData(shown))
        self._ask_picture()

    def select(self, slot: int | None, point: int | None = None) -> None:
        """Select ``slot``, and its walk point ``point``, everywhere."""
        if slot is not None and rows.world_of(slot) != self.world:
            self.slot, self.point = slot, point
            self.show_world(rows.world_of(slot))
            return
        self.slot, self.point = slot, point
        self._fill()

    def _fill(self) -> None:
        """Show the tables as :attr:`found` holds them."""
        if self.found is None:
            return
        self._filling = True
        try:
            self._fill_table()
            self._fill_details()
        finally:
            self._filling = False
        self._draw_marks()
        self._show_line()
        slot = self.slot
        self.revert_button.setEnabled(slot is not None and slot in self.edited)
        self.revert_all_button.setEnabled(bool(self.edited))

    def _stage_map(self) -> StageMap:
        return self._pane.stage_map

    def _level_row(self, level: int) -> str:
        """A level combo's row for ``level``: as Plays says it, its nickname
        after it, so the combo's search finds it by either."""
        text = rows.level_text(level, self._stage_map())
        return with_nickname(text, self._pane.nicknames, level)

    def _fill_table(self) -> None:
        found, stage_map = self.found, self._stage_map()
        slots = rows.world_slots(found, self.world)
        self._slots = slots
        self._model.removeRows(0, self._model.rowCount())
        for slot in slots:
            self._model.appendRow(self._row(found, stage_map, slot))
        self.table.setFixedHeight(self._table_height())
        self._fit_name()
        if self.slot in slots:
            at = self._model.index(slots.index(self.slot), 0)
            # The row is the current one too, so the arrows step from it.
            self.table.selectionModel().setCurrentIndex(
                at,
                self.table.selectionModel().SelectionFlag.ClearAndSelect
                | self.table.selectionModel().SelectionFlag.Rows,
            )
            self.table.scrollTo(at)

    def _row(
        self, found: WorldMap, stage_map: StageMap, slot: int
    ) -> list[QStandardItem]:
        entrance = found.entrance(slot)
        name = rows.slot_name(slot, stage_map)
        cells = [_cell(slot_label(slot), slot), _cell(name)]
        if entrance is None:
            cells += [
                _cell(rows.BONUS),
                *(_cell("") for _ in range(4)),
                self._icon_palette_cell(found, slot),
            ]
        else:
            cells += [
                _cell(rows.level_text(entrance.plays, stage_map), entrance.plays),
                _cell(rows.slot_text(entrance.unlocks, stage_map), entrance.unlocks),
                self._yoshi_cell(found, slot),
                self._path_yoshi_cell(found, slot),
                self._standing_yoshi_cell(found, slot),
                self._icon_palette_cell(found, slot),
            ]
            for column in (PLAYS, UNLOCKS):
                cells[column].setEditable(True)
        edited = self.edited.get(slot)
        if edited:
            for cell in cells:
                font = QFont(cell.font())
                font.setBold(True)
                cell.setFont(font)
            cells[LEVEL].setToolTip(
                "Edited: " + ", ".join(part.value for part in edited)
            )
        return cells

    def _yoshi_cell(self, found: WorldMap, slot: int) -> QStandardItem:
        color = found.yoshi_color(slot)
        if color is None:
            return _cell("")
        if rows.always_green(slot):
            cell = _cell(rows.yoshi_name(0))
            cell.setIcon(swatch_icon(self._yoshi_palettes[0]))
            cell.setToolTip(rows.ALWAYS_GREEN)
            cell.setEnabled(False)
            return cell
        cell = _cell(rows.yoshi_name(color), color)
        cell.setIcon(swatch_icon(self._yoshi_palettes[color]))
        cell.setEditable(True)
        return cell

    def _path_yoshi_cell(self, found: WorldMap, slot: int) -> QStandardItem:
        color = found.path_yoshi_color(slot)
        if color is None:
            return _cell("")
        cell = _cell(rows.path_yoshi_name(color), color)
        cell.setIcon(swatch_icon(self._path_palettes[color]))
        cell.setEditable(True)
        return cell

    def _standing_yoshi_cell(self, found: WorldMap, slot: int) -> QStandardItem:
        look = found.standing_yoshi(slot)
        if look is None:
            return _cell("")
        cell = _cell(rows.path_yoshi_name(look), look)
        cell.setIcon(swatch_icon(self._standing_palettes[rows.world_of(slot)][look]))
        if world_map.shares_standing_yoshi(slot):
            cell.setToolTip(SHARED_STANDING.format(slot % SLOTS_PER_WORLD + 1))
        cell.setEditable(True)
        return cell

    def _icon_palette_cell(self, found: WorldMap, slot: int) -> QStandardItem:
        row = found.icon_palette(slot)
        if row is None:
            return _cell("")
        cell = _cell(rows.icon_palette_name(row), row)
        cell.setIcon(swatch_icon(self._icon_colors[rows.world_of(slot)][row]))
        cell.setEditable(True)
        return cell

    def _fill_details(self) -> None:
        found, slot = self.found, self.slot
        chosen = slot is not None
        self.no_slot.setVisible(not chosen)
        entrance = found.entrance(slot) if chosen else None
        dot = found.dot(slot) if chosen else None
        pages = found.midways_of(slot) if chosen else ()
        self.slot_title.setVisible(chosen)
        if chosen:
            name = rows.slot_name(slot, self._stage_map())
            self.slot_title.setText(f"{slot_label(slot)} {name}".rstrip())
        for widget in (self.entrance_title, self.entrance_row):
            widget.setVisible(entrance is not None)
        if entrance is not None:
            self.entrance_x.show_value(entrance.x)
            self.entrance_y.show_value(entrance.y)
        for widget in (self.walk_head, self.walk_row):
            widget.setVisible(dot is not None)
        if dot is not None:
            self.dot_x.show_value(dot[0])
            self.dot_y.show_value(dot[1])
            used = found.walk_used(slot)
            for point, (x, y) in enumerate(found.walk(slot)):
                boxes = self.walk_boxes[point]
                for box, value in zip(boxes, (x, y), strict=True):
                    box.show_value(value)
                self.walk_rows[point].setVisible(point < used)
                self.walk_rows[point].hold(self.point == point)
            self.dot_group.hold(self.point is None)
            self.add_point_button.setEnabled(used < WALK_POINTS)
            self.remove_point_button.setEnabled(used > 1)
        for widget in (self.pages_title, self.pages_note, self.pages_box):
            widget.setVisible(bool(pages))
        per_ring = level_settings.feature_on(self._workspace)
        self.pages_note.setText(RING_PAGES_NOTE if per_ring else PAGES_NOTE)
        self.pages_box.setEnabled(not per_ring)
        self.pages_box.setToolTip(RING_PAGES_NOTE if per_ring else "")
        stage_levels = self._stage_levels(slot) if chosen else ()
        for page, row in enumerate(self.pages):
            shown = page < len(pages)
            used = shown and pages[page].used
            row.set_visible(shown, used)
            if used:
                self._fill_page(row, pages[page], stage_levels)
            row.use.setEnabled(entrance is not None)

    def _stage_levels(self, slot: int) -> tuple[int, ...]:
        stage = next(
            (one for one in self._stage_map().stages if one.slot == slot), None
        )
        return () if stage is None else stage.levels

    def _fill_page(
        self, row: _PageRow, midway: Midway, stage_levels: Sequence[int]
    ) -> None:
        offered = rows.page_levels(stage_levels, self._levels)
        if midway.plays not in offered:
            offered.append(midway.plays)
        combo = row.level
        combo.blockSignals(True)
        combo.clear()
        for level in offered:
            combo.addItem(self._level_row(level), level)
        combo.setCurrentIndex(combo.findData(midway.plays))
        combo.blockSignals(False)
        row.x.show_value(midway.x)
        row.y.show_value(midway.y)
        at = row.arrival.findData(midway.state)
        if at < 0:
            row.arrival.addItem(f"${midway.state:02X}", midway.state)
            at = row.arrival.count() - 1
        row.arrival.setCurrentIndex(at)

    def _relabel_pages(self) -> None:
        """Name the checkpoint pages' levels again, a nickname having
        changed; a cell's picker is filled as it opens."""
        for row in self.pages:
            combo = row.level
            for at in range(combo.count()):
                combo.setItemText(at, self._level_row(combo.itemData(at)))

    # -- the marks ---------------------------------------------------------------

    def _shown_map(self) -> WorldMap:
        """:attr:`found`, with a drag's point where it is held."""
        if self._drag is None:
            return self.found
        target, (x, y) = self._drag
        return self.found.with_point(target.slot, target.point, x, y)

    def _draw_marks(self) -> None:
        """Each stage's walk, its points and its hop; the selected stage in
        the ants. The stages' Yoshis are the picture's."""
        found = self._shown_map()
        marks: list[Mark] = []
        selected: list[Mark] = []
        for slot in rows.stage_slots(self.world):
            mine = slot == self.slot
            box = rows.body_box(found, slot)
            path = rows.path(found, slot)
            line = walk_line(path)
            marks += line_marks(line)
            hop = rows.hop(found, slot)
            if hop is not None:
                marks.append(hop_mark(*hop))
            for point, pixel in enumerate(rows.walk_pixels(found, slot)):
                held = mine and point == self.point
                (selected if held else marks).extend(
                    point_marks(pixel, POINT_SIDE, held)
                )
            if mine and self.point is None:
                selected += cased(ants(boxed(box)))
            elif mine:
                selected += cased(linked(line))
        self.canvas.set_outlines((*marks, *selected))

    # -- the map's gestures --------------------------------------------------------

    def _clicked(self, pixel: QPoint, _modifiers: Qt.KeyboardModifier) -> None:
        if self.found is None:
            return
        found = rows.hit(self.found, self.world, (pixel.x(), pixel.y()), self.slot)
        if found is None:
            self.select(None)
        else:
            self.select(found.slot, found.point)
        self.view.setFocus()

    def _drag_begun(self, pixel: QPoint, _modifiers: Qt.KeyboardModifier) -> None:
        if self.found is None:
            return
        found = rows.hit(self.found, self.world, (pixel.x(), pixel.y()), self.slot)
        if found is None:
            self._drag = None
            return
        self.select(found.slot, found.point)
        start = (
            self.found.dot(found.slot)
            if found.point is None
            else self.found.walk(found.slot)[found.point]
        )
        at = rows.point_of(self.found, found)
        self._grab = (at[0] - pixel.x(), at[1] - pixel.y())
        self._drag = (found, start)
        self.view.setFocus()

    def _dragged_to(self, target: Hit, pixel: QPoint) -> tuple[int, int]:
        """The tables' point ``target`` takes with the pointer at ``pixel``."""
        return rows.placed(
            target, (pixel.x() + self._grab[0], pixel.y() + self._grab[1])
        )

    def _drag_moved(self, pixel: QPoint) -> None:
        if self._drag is None:
            return
        target = self._drag[0]
        self._drag = (target, self._dragged_to(target, pixel))
        self._draw_marks()
        self.line.setText(rows.describe(self._shown_map(), target))

    def _drag_ended(self, pixel: QPoint) -> None:
        if self._drag is None:
            return
        target = self._drag[0]
        x, y = self._dragged_to(target, pixel)
        self._drag = None
        self._move(target, x, y)

    def drop_drag(self) -> None:
        """Escape during a drag: the point goes back, nothing is made."""
        self._drag = None
        self._draw_marks()
        self._show_line()

    def nudge(self, by: tuple[int, int]) -> None:
        """Move the selected Yoshi or walk point ``by`` band pixels, one
        step."""
        if self.found is None or self.slot is None or self.found.dot(self.slot) is None:
            return
        target = Hit(self.slot, self.point)
        self._move(target, *rows.nudged(self.found, target, by))

    def _move(self, target: Hit, x: int, y: int) -> None:
        slot = target.slot
        if target.point is None:
            self._apply(
                lambda read: world_map.move_dot(read, slot, x, y),
                world_map.DOT_STEP,
            )
        else:
            point = target.point
            self._apply(
                lambda read: world_map.move_walk_point(read, slot, point, x, y),
                world_map.WALK_STEP,
            )

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        if event.type() == QEvent.Type.KeyPress and self._key(event):
            return True
        if event.type() == QEvent.Type.Resize and watched is self.table.viewport():
            self._fit_name()
        if event.type() == QEvent.Type.Resize and watched is self.split:
            # Before the splitter shares the change out in proportion: the
            # slot's band takes it, the table and the map keep theirs.
            handles = 2 * self.split.handleWidth()
            held, self._band_sizes = self._band_sizes or self.split.sizes(), None
            self.split.setSizes(self._shared(held, event.size().height() - handles))
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if not self._key(event):
            super().keyPressEvent(event)

    def _key(self, event: QKeyEvent) -> bool:
        """The map's keys: Escape drops a drag, the arrows nudge."""
        if event.key() == Qt.Key.Key_Escape and self._drag is not None:
            self.drop_drag()
            return True
        step = arrow_step(event)
        if step is not None and self.focusWidget() in (self.view, self.canvas):
            if self.slot is None or self._drag is not None:
                return False
            self.nudge(step)
            return True
        return False

    def _hovered(self, pixel: QPoint | None) -> None:
        if self.found is None or self._drag is not None:
            return
        self._hover = (
            None
            if pixel is None
            else rows.hit(self.found, self.world, (pixel.x(), pixel.y()), self.slot)
        )
        self._show_line()

    def _show_line(self) -> None:
        if self.found is None:
            return
        target = self._hover
        if target is None and self.slot is not None and self.found.dot(self.slot):
            target = Hit(self.slot, self.point)
        self.line.setText(rows.describe(self.found, target))

    # -- the table -------------------------------------------------------------

    def _row_selected(self) -> None:
        if self._filling:
            return
        row = selected_row(self.table)
        if row is not None:
            self.select(self._slots[row])

    def _row_opened(self, index: QModelIndex) -> None:
        """A double click on a cell that is not picked goes to the row's
        entrance."""
        slot = self._slots[index.row()]
        if index.flags() & Qt.ItemFlag.ItemIsEditable:
            return
        if self.found.entrance(slot) is not None:
            self.select(slot)
            self.go_to_entrance()

    def _cell_editor(self, row: int, column: int, parent: QWidget) -> QComboBox:
        """The picker of an editable cell, filled with what it offers."""
        stage_map = self._stage_map()
        if column == PLAYS:
            box = StillComboBox("1-Extra #10 $FF", parent)
            for level in self._levels:
                box.addItem(self._level_row(level), level)
            return box
        if column == UNLOCKS:
            box = StillComboBox("1-Extra Welcome To Monkey World!", parent)
            box.setToolTip(COLUMN_TIPS[UNLOCKS])
            heading = None
            for one in rows.offered_slots(self.found):
                world = rows.world_of(one)
                if world != heading:
                    heading = world
                    box.add_category(f"World {world}")
                box.addItem(rows.slot_text(one, stage_map), one)
            return box
        if column == YOSHI:
            box = QComboBox(parent)
            for color in range(world_map.YOSHI_COLOR_COUNT):
                box.addItem(
                    swatch_icon(self._yoshi_palettes[color]),
                    rows.yoshi_name(color),
                    color,
                )
            return box
        if column == PATH_YOSHI:
            box = QComboBox(parent)
            for color in rows.PATH_YOSHI_CHOICES:
                box.addItem(
                    swatch_icon(self._path_palettes[color]),
                    rows.path_yoshi_name(color),
                    color,
                )
            return box
        if column == STANDING_YOSHI:
            box = QComboBox(parent)
            colors = self._standing_palettes[rows.world_of(self._slots[row])]
            for look in range(world_map.STANDING_YOSHI_LOOKS):
                box.addItem(swatch_icon(colors[look]), rows.path_yoshi_name(look), look)
            return box
        if column == ICON_PALETTE:
            box = QComboBox(parent)
            colors = self._icon_colors[rows.world_of(self._slots[row])]
            for one in world_map.ICON_ROWS:
                box.addItem(swatch_icon(colors[one]), rows.icon_palette_name(one), one)
            return box
        raise ValueError(f"column {column} of row {row} has no picker")

    def _cell_committed(self, row: int, column: int, value: int) -> None:
        """A cell's pick, made a project edit."""
        slot = self._slots[row]
        if column in (PLAYS, UNLOCKS):
            field = "plays" if column == PLAYS else "unlocks"
            self._set_entrance(slot, **{field: value})
        elif column == YOSHI:
            self._apply(
                lambda read: world_map.set_yoshi_color(read, slot, value),
                world_map.YOSHI_COLOR_STEP,
                slot,
            )
        elif column == PATH_YOSHI:
            self._apply(
                lambda read: world_map.set_path_yoshi_color(read, slot, value),
                world_map.PATH_YOSHI_COLOR_STEP,
                slot,
            )
        elif column == STANDING_YOSHI:
            self._apply(
                lambda read: world_map.set_standing_yoshi(read, slot, value),
                world_map.standing_yoshi_step(slot),
                slot,
            )
        elif column == ICON_PALETTE:
            self._apply(
                lambda read: world_map.set_icon_palette(read, slot, value),
                world_map.ICON_PALETTE_STEP,
                slot,
            )

    # -- the selected slot's fields -----------------------------------------------

    def _set_entrance(self, slot: int, **changes: int) -> None:
        def made(read: Callable[[Path], bytes]) -> world_map.Texts:
            entrance = world_map.read(read).entrance(slot)
            return world_map.set_entrance(
                read, slot, Entrance(**{**vars(entrance), **changes})
            )

        self._apply(made, world_map.ENTRANCE_STEP, slot)

    def _entrance_typed(self) -> None:
        if self.slot is not None:
            self._set_entrance(
                self.slot, x=self.entrance_x.value(), y=self.entrance_y.value()
            )

    def _dot_typed(self) -> None:
        if self.slot is not None:
            self.point = None
            x = world_map.settled_x(self.dot_x.value())
            self._move(Hit(self.slot), x, self.dot_y.value())

    def _walk_typed(self, point: int, _value: int = 0) -> None:
        if self.slot is not None:
            self.point = point
            x, y = (box.value() for box in self.walk_boxes[point])
            self._move(Hit(self.slot, point), x, y)

    def add_point(self) -> None:
        slot = self.slot
        self.point = self.found.walk_used(slot)
        self._apply(
            lambda read: world_map.add_walk_point(read, slot),
            world_map.ADD_WALK_STEP,
        )

    def remove_point(self) -> None:
        slot = self.slot
        self.point = None
        self._apply(
            lambda read: world_map.remove_walk_point(read, slot),
            world_map.REMOVE_WALK_STEP,
        )

    def _page_typed(self, page: int, _value: int = 0) -> None:
        if self.slot is None or self._filling:
            return
        row = self.pages[page]
        midway = Midway(
            row.level.currentData(),
            row.x.value(),
            row.y.value(),
            row.arrival.currentData(),
        )
        slot = self.slot
        self._apply(
            lambda read: world_map.set_midway(read, slot, page, midway),
            world_map.MIDWAY_STEP,
        )

    def clear_page(self, page: int) -> None:
        slot = self.slot
        self._apply(
            lambda read: world_map.clear_midway(read, slot, page),
            world_map.CLEAR_MIDWAY_STEP,
        )

    def use_page(self, page: int) -> None:
        """Fill an unused page with the slot's entrance: its level and cell,
        arriving placed."""
        slot = self.slot
        entrance = self.found.entrance(slot)
        midway = Midway(entrance.plays, entrance.x, entrance.y, 0)
        self._apply(
            lambda read: world_map.set_midway(read, slot, page, midway),
            world_map.MIDWAY_STEP,
        )

    def go_to_entrance(self) -> None:
        entrance = self.found.entrance(self.slot)
        self._pane.reveal(
            entrance.plays, (), (), actual=True, landmarks=[LandmarkKey(self.slot)]
        )

    def go_to_page(self, page: int) -> None:
        midway = self.found.midways_of(self.slot)[page]
        self._pane.go_to(midway.plays, arrival_point((midway.x, midway.y)))

    def revert_slot(self) -> None:
        slot = self.slot
        stock = self._workspace.project.stock
        self._apply(
            lambda read: world_map.reverted(read, stock, [slot]),
            world_map.REVERT_STEP,
        )

    def revert_all(self) -> None:
        count = len(self.edited)
        if not self._confirm(
            f"Revert all {quantity(count, 'edited level')}?",
            "Each edited level goes back to the original game's. You can undo this.",
            "Revert All",
        ):
            return
        edited = list(self.edited)
        stock = self._workspace.project.stock
        self._apply(
            lambda read: world_map.reverted(read, stock, edited),
            world_map.REVERT_ALL_STEP,
        )

    def _confirm(self, message: str, detail: str, action: str) -> bool:
        """Ask before losing work; a method so a test can answer."""
        return confirm(self, message, detail, action)

    def _apply(
        self,
        make: Callable[[Callable[[Path], bytes]], world_map.Texts],
        label: str,
        slot: int | None = None,
    ) -> None:
        """Make one step called ``label`` of the edit ``make`` answers. A
        label with a ``{}`` names ``slot`` (the selected one by default).
        What the model refuses is said in the line and nothing is made."""
        if self._filling:
            return
        if "{}" in label:
            label = label.format(slot_label(self.slot if slot is None else slot))
        try:
            texts = make(self._workspace.read_file)
        except ValueError as error:
            self._fill()
            self._say(str(error))
            return
        edit_files(self._workspace, texts, label)
        self.refresh()

    def _say(self, text: str) -> None:
        self.line.setText(text)


def _cell(text: str, value: int | None = None) -> QStandardItem:
    cell = QStandardItem(text)
    cell.setEditable(False)
    cell.setToolTip(text)
    if value is not None:
        cell.setData(value, VALUE_ROLE)
    return cell


class PointBox(QGroupBox):
    """A point's box, ringed in the highlight color while its point is the
    selected one."""

    held = False

    def hold(self, held: bool) -> None:
        if held != self.held:
            self.held = held
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if self.held:
            painter = QPainter(self)
            painter.setPen(QPen(self.palette().highlight().color(), HELD_RING))
            inset = HELD_RING // 2
            painter.drawRect(self.rect().adjusted(inset, inset, -inset - 1, -inset - 1))


def _point_group(title: str, x: QSpinBox, y: QSpinBox) -> PointBox:
    """A point's box, titled, its X over its Y."""
    group = PointBox(title)
    grid = QGridLayout(group)
    grid.setContentsMargins(6, 2, 6, 4)
    grid.setVerticalSpacing(2)
    for row, (text, box) in enumerate((("X", x), ("Y", y))):
        grid.addWidget(QLabel(text), row, 0)
        grid.addWidget(box, row, 1)
    return group
