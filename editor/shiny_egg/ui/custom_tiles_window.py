"""Level > Custom Tiles: the project's custom tiles, arranged on a sheet by
the person, painted from the current tab's level's characters and given a
behaviour.

A modeless window the main window keeps, following the current tab while it
is shown; hidden, it reads nothing. Every picture is drawn in the tab's
level's graphics and colors. Left, the sheet
(:class:`~shiny_egg.ui.custom_tiles_parts.CustomTileSheet`), edited at two
grains the Editing box picks (1 and 2): **Tiles**, whole places selected,
swept, dragged to other places, cut, copied, pasted, deleted, mirrored and
given a behaviour (:class:`~shiny_egg.custom_tiles_sheet.PlaceSelection` and
the batches beside it); **Cells**, the 8x8 words painted, picked up, grabbed
and selected with the Tilemap Editor's tools
(:class:`~shiny_egg.tilemap_tools.Tools` over a
:class:`~shiny_egg.custom_tiles_sheet.SheetSurface`). New, Duplicate,
Delete, Take from Level and Place in Level under it. Right, the one tile
selected or under the hand enlarged, painted the same way, its behaviour, a
searchable dropdown with the behaviour's collision shape beside it, and the
level's Layer 1 characters (:class:`~shiny_egg.ui.tilemap_picker.CharacterPicker`).
Each edit is one :class:`~shiny_egg.custom_tiles.Batch`, one step of the
project's history (:func:`shiny_egg.custom_tiles.apply`); Undo, Redo and
Save are the main window's rows, added here. ``docs/editor/custom-tiles.md``
is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.custom_tiles import (
    BEHAVIOURS,
    COLUMNS,
    MOVE_LABEL,
    Arranged,
    Batch,
    Behaviour,
    CustomTilesError,
    Entry,
    Made,
    Placement,
    PlacementError,
    Words,
    applied,
    apply,
    behaviour_of,
    directed,
    feature_on,
    moving,
    picture,
    placed,
    placements,
    read_arranged,
)
from shiny_egg.custom_tiles_sheet import (
    QUARTERS,
    LevelCharacters,
    PlaceSelection,
    SheetSurface,
    TileClip,
    behaviours_set,
    cell_of,
    copied,
    direct_record,
    entries_in_use,
    entry_name,
    landing,
    legend,
    level_cell,
    pasted,
    pattern_record,
    place_of,
    places_under,
    room_text,
    shape,
    sheet_rows,
    tile_stamp,
    tiles_deleted,
    tiles_flipped,
    tiles_in,
    tiles_mirrored,
)
from shiny_egg.layer_area import Area
from shiny_egg.level import CELL_SIDE
from shiny_egg.level_snapshot import LevelSnapshot
from shiny_egg.raster import Raster
from shiny_egg.tilemap_stamps import Cell, Stamp
from shiny_egg.tilemap_tools import Box, Tools
from shiny_egg.tilemaps import describe_tile
from shiny_egg.tiles import CHARACTER_SIDE
from shiny_egg.ui.custom_tiles_parts import (
    COLLISION,
    COLLISION_KEY,
    CollisionSwitch,
    CustomTileSheet,
    QuarterSheet,
    ShapeView,
    laid,
)
from shiny_egg.ui.keys import window_keys
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.level_window import LevelWindow
from shiny_egg.ui.messages import (
    NO_LEVEL_LOADED,
    bring_forward,
    close_box,
    confirm,
    heading,
    note,
    push_button,
)
from shiny_egg.ui.render import backdrop, raster_to_image
from shiny_egg.ui.searchable_combo import SearchableComboBox
from shiny_egg.ui.settings import (
    load_int_setting,
    save_int_setting,
)
from shiny_egg.ui.sheet_marks import MarkedArea
from shiny_egg.ui.tile_sheet import DEFAULT_ZOOM, ZOOMS, zoom_box
from shiny_egg.ui.tilemap_picker import CharacterPicker
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace
from yi_tools.custom_tiles import DIRECT_TILE, HOLE_WORD, TILE_PATTERN
from yi_tools.level_data import pattern_carried, word_carried

TITLE = "Custom Tiles"
FEATURE_OFF = (
    "Custom tiles need the Custom tiles feature, which this project does not have on."
)
NO_PICTURE = (
    "The canvas does not draw this level, and custom tiles are drawn in its graphics."
)
EMPTY = (
    "No custom tiles yet: New makes one with the behavior chosen on the right, "
    "and painting on an empty place makes one there."
)
NOTHING_SELECTED = "No tile selected"
#: The dropdown's words while the selection holds several behaviours.
MIXED = "Mixed"
#: The filter's first row.
ALL = "All behaviors"
#: A dropdown's width, by a typical behaviour.
BEHAVIOUR_SAMPLE = "Slope, gentle, rising right, lower part, in water"
#: The Editing box's rows and their keys: what a gesture on the sheet
#: addresses.
TILES = "Tiles (16x16)"
CELLS = "Cells (8x8)"
TILES_KEY = "1"
CELLS_KEY = "2"
EDITING_TIP = (
    f"Edit whole tiles ({TILES_KEY}) or the 8x8 cells they are made of ({CELLS_KEY})"
)
WORD_TIP = "The number direct tiles and tile patterns use for this tile"
NEW_TIP = (
    "Add a blank tile with the behavior chosen on the right, at the selected "
    "empty place or the first empty one"
)
DUPLICATE_TIP = (
    "Add a copy of the selected tile, with its behavior, at the first empty place"
)
DELETE_TIP = "Delete the selected tiles: where levels use them, they show blank"
TAKE = "Take from Level"
TAKE_TIP = (
    "Click a cell of the current level to copy its picture and behavior into a "
    "new tile, at the selected empty place or the first empty one"
)
#: Said on the canvas while the pick is in hand.
TAKE_SAYING = "Click a cell of the level to make it a new custom tile; Escape cancels."
PLACE = "Place in Level"
PLACE_TIP = (
    "Pick up the selection to place in the level: one tile as a direct tile, "
    "several as a tile pattern (or double-click a tile); Shift+click keeps "
    "placing"
)
NO_DIRECT_TILE = (
    "The level was loaded from a cartridge built without direct tiles and tile "
    "patterns: build the project with Custom tiles on first"
)
#: What a mirrored slope is said to keep.
MIRRORED_SLOPE = (
    " A mirrored slope keeps its behavior, so its shape no longer matches its picture."
)
#: The questions' buttons.
CHANGE = "Change"
DELETE = "Delete"
#: The zoom remembered.
ZOOM_SETTING = "custom-tiles/zoom"
#: The tile being edited and the collision shape, picture pixels a pixel.
TILE_ZOOM = 8
SHAPE_ZOOM = 6
WINDOW_SIZE = (1180, 820)
#: Pixels between each side and the splitter's handle.
SPLIT_MARGIN = 6


def _word(word: int) -> str:
    return f"${word:04X}"


def _tiles(words) -> str:  # noqa: ANN001 - any collection of cell words
    """Tiles in words: one by its cell word, several by their count."""
    words = tuple(words)
    if len(words) == 1:
        return f"tile {_word(words[0])}"
    return quantity(len(words), "tile")


def _placed_tiles(found: Iterable[Placement], words: Collection[int]) -> int:
    """How many of the tiles ``words`` the placements ``found`` place."""
    return len({one.word for one in found if one.word in words})


def _them(count: int) -> str:
    return "it" if count == 1 else "them"


def _shifted(box: Box | None, by: Cell) -> Box | None:
    """``box`` moved by ``-by``: a sheet cell's mark as the enlarged tile's."""
    if box is None:
        return None
    return Box(box.left - by[0], box.top - by[1], box.width, box.height)


class CustomTilesWindow(LevelWindow):
    """The project's custom tiles. Kept by the main window for its whole
    life and given each workspace by :meth:`set_workspace`."""

    TITLE = TITLE
    #: A record was taken in hand on the level: the main window comes
    #: forward to place it.
    place_requested = Signal()
    #: Take from Level: a pick of one cell is wanted on the level, its
    #: answer :meth:`take_cell`.
    cell_wanted = Signal()

    def __init__(self, pane: LevelPane, parent: QWidget | None = None) -> None:
        super().__init__(pane, parent)
        self._following = WorkspaceFollower(self)
        self._workspace: Workspace | None = None
        #: The sheet as last read: the declaration and each tile's place.
        self.held: Arranged | None = None
        #: The tiles grain's selection, in places.
        self.places = PlaceSelection(lambda: self.rows)
        #: The place the enlarged tile shows: the one selected, or under the
        #: hand.
        self.focus: int | None = None
        #: The tiles grain's clipboard.
        self.tile_clip: TileClip | None = None
        #: The behaviour the filter dims the others by, ``None`` for all.
        self.filter_entry: Entry | None = None
        #: What New and a cell laid on an empty place make, while no tile is
        #: selected.
        self._new_behaviour: Behaviour = BEHAVIOURS[1]
        #: The place the pointer is over at the tiles grain.
        self._pointed_place: int | None = None
        #: A right drag's box at the tiles grain, in places.
        self._band: Box | None = None
        #: What the sheet, the tile edited and the picker were drawn from.
        self._snapshot: LevelSnapshot | None = None
        self._sheet_key: tuple | None = None
        self._characters: LevelCharacters | None = None
        self._characters_of: LevelSnapshot | None = None
        self._ghost: tuple[object, object] | None = None
        self.surface: SheetSurface | None = None

        self.nothing = QLabel(NO_LEVEL_LOADED)
        feature_row = self._feature_row(FEATURE_OFF)
        self.unreadable = note()
        self.no_picture = note(NO_PICTURE)

        # -- left: the sheet
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, SPLIT_MARGIN, 0)
        top = QHBoxLayout()
        top.addWidget(QLabel("Show:"))
        self.filter = SearchableComboBox(BEHAVIOUR_SAMPLE)
        self.filter.setToolTip("Dim the tiles of every other behavior")
        self.filter.activated.connect(self._filtered)
        top.addWidget(self.filter)
        self.collision = CollisionSwitch()
        self.collision.toggled.connect(lambda: self._show_now())
        top.addWidget(self.collision)
        top.addWidget(QLabel("Editing:"))
        self.editing = QComboBox()
        self.editing.addItems([TILES, CELLS])
        self.editing.setToolTip(EDITING_TIP)
        self.editing.currentIndexChanged.connect(self._regrained)
        top.addWidget(self.editing)
        self.zoom = zoom_box(DEFAULT_ZOOM)
        zoom = load_int_setting(ZOOM_SETTING, self.zoom.currentIndex())
        if 0 <= zoom < len(ZOOMS):
            self.zoom.setCurrentIndex(zoom)
        self.zoom.currentIndexChanged.connect(
            lambda index: save_int_setting(ZOOM_SETTING, index)
        )
        top.addWidget(self.zoom)
        top.addStretch(1)
        self.room = QLabel()
        self.room.setToolTip(
            "How many custom tiles fit in the cartridge: a deleted tile's room "
            "is kept until a new tile of its behavior fills it"
        )
        top.addWidget(self.room)
        column.addLayout(top)
        self.empty = note()
        column.addWidget(self.empty)
        self.sheet = CustomTileSheet()
        self.area = MarkedArea(self.sheet, self.zoom)
        column.addWidget(self.area, 1)
        self.sheet.pressed.connect(self._sheet_pressed)
        self.sheet.dragged.connect(self._sheet_dragged)
        self.sheet.released.connect(self._sheet_released)
        self.sheet.right_clicked.connect(self._sheet_right_clicked)
        self.sheet.grab_moved.connect(self._sheet_grab_moved)
        self.sheet.grabbed.connect(self._sheet_grabbed)
        self.sheet.pointed.connect(self._sheet_pointed)
        self.sheet.double_clicked.connect(self._double_clicked)
        self.sheet.stepped.connect(self._stepped)
        buttons = QHBoxLayout()
        self.new_button = push_button("&New", self.new_tile, NEW_TIP)
        self.duplicate_button = push_button(
            "D&uplicate", self.duplicate_tile, DUPLICATE_TIP
        )
        self.delete_button = push_button("&Delete", self.delete, DELETE_TIP)
        self.take_button = push_button(TAKE, self.cell_wanted.emit, TAKE_TIP)
        self.place_button = push_button(PLACE, self.place, PLACE_TIP)
        for button in (self.new_button, self.duplicate_button, self.delete_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(self.take_button)
        buttons.addWidget(self.place_button)
        column.addLayout(buttons)

        # -- right: the tile selected
        right = QWidget()
        side = QVBoxLayout(right)
        side.setContentsMargins(SPLIT_MARGIN, 0, 0, 0)
        self.title = heading(NOTHING_SELECTED)
        self.title.setToolTip(WORD_TIP)
        side.addWidget(self.title)
        # The shape sits above the dropdown, so that its popup, which opens
        # downwards, leaves the shape it changes in sight.
        tile_row = QHBoxLayout()
        self.tile = QuarterSheet()
        self.tile.set_zoom(TILE_ZOOM)
        tile_row.addWidget(self.tile, 0, Qt.AlignmentFlag.AlignTop)
        self.shape = ShapeView(SHAPE_ZOOM)
        tile_row.addWidget(self.shape, 0, Qt.AlignmentFlag.AlignTop)
        self.legend = QLabel()
        self.legend.setWordWrap(True)
        self.legend.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        tile_row.addWidget(self.legend, 1)
        side.addLayout(tile_row)
        behaviour_row = QHBoxLayout()
        behaviour_row.addWidget(QLabel("Behavior:"))
        self.behaviour = SearchableComboBox(BEHAVIOUR_SAMPLE)
        for index, one in enumerate(BEHAVIOURS):
            self.behaviour.addItem(one.name, index)
            self.behaviour.setItemData(index, one.name, Qt.ItemDataRole.ToolTipRole)
        self.behaviour.activated.connect(self._behaviour_chosen)
        self.behaviour.highlighted.connect(
            lambda row: self._show_shape(BEHAVIOURS[row].entry)
        )
        self.behaviour.popup_closed.connect(lambda: self._show_shape(self._entry()))
        behaviour_row.addWidget(self.behaviour)
        behaviour_row.addStretch(1)
        side.addLayout(behaviour_row)
        self.picker = CharacterPicker()
        side.addWidget(self.picker, 1)

        self.body = QSplitter()
        self.body.addWidget(left)
        self.body.addWidget(right)
        self.body.setStretchFactor(0, 1)
        self.said = QLabel()
        self.said.setWordWrap(True)
        outer = QVBoxLayout(self)
        outer.addWidget(self.nothing)
        outer.addLayout(feature_row)
        outer.addWidget(self.unreadable)
        outer.addWidget(self.no_picture)
        outer.addWidget(self.body, 1)
        outer.addWidget(self.said)
        outer.addWidget(close_box(self))
        self.resize(*WINDOW_SIZE)
        self.body.setSizes([WINDOW_SIZE[0] * 11 // 20, WINDOW_SIZE[0] * 9 // 20])

        self.tools = Tools(self._say, self.picker.describe, self._marks_moved)
        self.tile.pressed.connect(self._tile_pressed)
        self.tile.dragged.connect(lambda cell: self._on_tile(self.tools.drag, cell))
        self.tile.released.connect(self.tools.release)
        self.tile.right_clicked.connect(self._tile_right_clicked)
        self.tile.grab_moved.connect(
            lambda start, reached: self._tile_grab(
                self.tools.grab_moved, start, reached
            )
        )
        self.tile.grabbed.connect(
            lambda start, reached: self._tile_grab(self.tools.grab, start, reached)
        )
        self.tile.pointed.connect(self._tile_pointed)
        self.picker.armed.connect(self._arm)
        self.picker.palette_changed.connect(self.tools.palette_changed)
        self.picker.palette_drag_began.connect(self.tools.palette_drag_began)
        self.picker.palette_drag_ended.connect(self.tools.palette_drag_ended)
        self.picker.flag_changed.connect(self.tools.flag_changed)
        self.picker.pointed.connect(self._picker_pointed)
        standard = QKeySequence.StandardKey
        self.key_actions = window_keys(
            self,
            (
                (COLLISION, COLLISION_KEY, self.collision.toggle),
                ("Edit Tiles", TILES_KEY, lambda: self.set_cells(False)),
                ("Edit Cells", CELLS_KEY, lambda: self.set_cells(True)),
                ("Mirror Across", "H", lambda: self.mirror(x=True)),
                ("Mirror Down", "V", lambda: self.mirror(y=True)),
                ("Flip Each Across", "Shift+H", lambda: self.mirror(x=True, each=True)),
                ("Flip Each Down", "Shift+V", lambda: self.mirror(y=True, each=True)),
                ("Cut", standard.Cut, self.cut),
                ("Copy", standard.Copy, self.copy),
                ("Paste", standard.Paste, self.paste),
                ("Delete", ["Delete", "Backspace"], self.delete),
            ),
        )
        self._show_now()

    # -- the workspace -----------------------------------------------------------------

    def set_workspace(self, workspace: Workspace | None) -> None:
        """Follow ``workspace`` from here on; ``None`` when no project is
        open."""
        self._workspace = workspace
        self._following.follow(workspace, changed=self._later)
        self.held = None
        self.places.select(None)
        self.tools.set_surface(None)
        self.surface = None
        self.focus = None
        self.tile_clip = None
        self.filter_entry = None
        self._sheet_key = None
        self.said.setText("")
        self._later()

    @property
    def reading(self) -> bool:
        """A showing is still to come."""
        return self._showing.pending

    def _say(self, text: str) -> None:
        self.said.setText(text)

    @property
    def rows(self) -> int:
        """The rows of places the sheet shows."""
        return 1 if self.held is None else sheet_rows(self.held)

    # -- showing -----------------------------------------------------------------------

    def _show(self) -> None:
        """Show the project's tiles in the current tab's level's graphics.
        Nothing is read while the window is hidden."""
        editor = self._pane.editor
        document = None if editor is None else editor.document
        self.nothing.setVisible(document is None)
        self.body.setVisible(document is not None)
        workspace = self._workspace
        if document is None or workspace is None or not self.isVisible():
            for line in (self.feature_off, self.features_button, self.unreadable):
                line.setVisible(False)
            self.no_picture.setVisible(False)
            return
        on = feature_on(workspace)
        self.feature_off.setVisible(not on)
        self.features_button.setVisible(not on)
        try:
            self.held = read_arranged(workspace)
            unreadable = ""
        except CustomTilesError as error:
            self.held = None
            unreadable = str(error)
        self.unreadable.setText(unreadable)
        self.unreadable.setVisible(bool(unreadable))
        snapshot = self._pane.tab.snapshot
        self._snapshot = snapshot
        self.no_picture.setVisible(snapshot is None)
        self.body.setEnabled(on and self.held is not None and snapshot is not None)
        if self.held is None or snapshot is None:
            return
        if self.surface is None:
            self.surface = SheetSurface(
                self.held,
                self.rows,
                self._stroke_shown,
                self._cells_committed,
                self._behaviour_now,
            )
            self.tools.set_surface(self.surface)
        else:
            self.surface.held = self.held
            self.surface.rows = self.rows
        self._fill_filter()
        self._fill_sheet()
        self._fill_selected()

    def _fill_filter(self) -> None:
        """All, then each behaviour the tiles have."""
        entries = entries_in_use(self.held.declared)
        if self.filter_entry not in entries:
            self.filter_entry = None
        rows = [(ALL, None), *((entry_name(one), one) for one in entries)]
        held = [
            (self.filter.itemText(row), self.filter.itemData(row))
            for row in range(self.filter.count())
        ]
        if held != rows:
            self.filter.blockSignals(True)
            self.filter.clear()
            for text, data in rows:
                self.filter.addItem(text, data)
            self.filter.blockSignals(False)
        self.filter.setCurrentIndex(
            0 if self.filter_entry is None else entries.index(self.filter_entry) + 1
        )

    def _fill_sheet(self) -> None:
        """The sheet: every place, each tile under its collision where the
        view is on, a stroke under way drawn, and the marks."""
        snapshot, held = self._snapshot, self.held
        on = self.collision.isChecked()
        stroke = tuple(sorted(self.surface.stroke.items()))
        key = (snapshot, held, on, self.filter_entry, stroke)
        if key != self._sheet_key:
            self._sheet_key = key
            self.sheet.set_backdrop(backdrop(snapshot.cgram))
            self.sheet.show_tiles(
                snapshot, held, on, self.filter_entry, self.surface.words_at
            )
        self.room.setText(room_text(held.declared))
        self.empty.setText("" if held.declared.tiles else EMPTY)
        self.empty.setVisible(not held.declared.tiles)
        if self.places.selection is not None:
            box = self.places.selection
            if box.top + box.height > self.rows:
                self.places.select(None)
        self._marks_moved()

    # -- the selection -----------------------------------------------------------------

    def _place_box(self) -> Box | None:
        """The rectangle of places the selection holds, at either grain; the
        place the enlarged tile shows where nothing is selected."""
        if self.cells:
            if self.tools.selection is not None:
                return places_under(self.tools.selection)
        elif self.places.selection is not None:
            return self.places.selection
        if self.focus is not None:
            return Box(*cell_of(self.focus), 1, 1)
        return None

    def selected_words(self) -> tuple[int, ...]:
        """The cell words of the tiles the selection holds or touches."""
        if self.held is None:
            return ()
        if self.cells:
            box = self.tools.selection
            return () if box is None else tiles_in(self.held, places_under(box))
        box = self.places.selection
        return () if box is None else tiles_in(self.held, box)

    def _entries(self) -> set[Entry]:
        return {self.held.entry_of(word) for word in self.selected_words()}

    def _entry(self) -> Entry:
        """The behaviour the dropdown shows: the selection's one, or what
        New makes."""
        entries = self._entries() if self.held is not None else set()
        if len(entries) == 1:
            return next(iter(entries))
        return self._new_behaviour.entry

    def _behaviour_now(self) -> Behaviour:
        """What New and a cell laid on an empty place make: the selection's
        behaviour where it holds one, else the dropdown's own."""
        entry = self._entry()
        return behaviour_of(entry) or Behaviour(entry_name(entry), entry)

    def select_word(self, word: int) -> None:
        """Select the tile ``word`` at the tiles grain."""
        self.set_cells(False)
        self._select_places(Box(*cell_of(self.held.place_of(word)), 1, 1))

    def select_places(self, box: Box | None) -> None:
        """Select a rectangle of places at the tiles grain."""
        self.set_cells(False)
        self._select_places(box)

    def _select_places(self, box: Box | None) -> None:
        self.places.select(box)
        self._focus_on_selection()
        self._marks_moved()
        self._fill_selected()

    def _focus_on_selection(self) -> None:
        """The enlarged tile shows the one place selected, nothing for
        several."""
        box = self._place_box() if self._has_selection() else None
        if box is not None:
            self.focus = place_of(box.corner) if box.count == 1 else None

    def _has_selection(self) -> bool:
        return (
            self.tools.selection if self.cells else self.places.selection
        ) is not None

    @property
    def cells(self) -> bool:
        """Whether gestures address 8x8 cells rather than whole tiles."""
        return self.editing.currentIndex() == 1

    def set_cells(self, cells: bool) -> None:
        """Edit cells, or whole tiles."""
        self.editing.setCurrentIndex(int(cells))

    def _regrained(self) -> None:
        """The grain changed: the selection goes down, its keys counting in
        the other grid; going to tiles puts the hand down."""
        cells = self.cells
        self.places.select(None)
        self._band = None
        if not cells:
            self.tools.put_down()
        self.tools.select(None)
        self.sheet.set_grain(cells)
        self._marks_moved()
        self._fill_selected()

    # -- the tile selected -------------------------------------------------------------

    def _fill_selected(self) -> None:
        """The title, the enlarged tile, the behaviour and its shape, the
        buttons that act on the selection, and the picker's characters."""
        if self.held is None or self._snapshot is None:
            return
        words = self.selected_words()
        document = self._pane.editor.document
        box = self._place_box()
        one = (
            None
            if box is None or box.count != 1
            else self.held.tile_at(place_of(box.corner))
        )
        self.duplicate_button.setEnabled(one is not None)
        self.delete_button.setEnabled(bool(words))
        self.place_button.setEnabled(self._placeable(box))
        carried = word_carried(document.properties, DIRECT_TILE)
        self.place_button.setToolTip(PLACE_TIP if carried else NO_DIRECT_TILE)
        entries = self._entries()
        entry = self._entry()
        if len(entries) > 1:
            title = f"{quantity(len(words), 'tile')} selected"
        elif self.focus is not None:
            held = self.held.tile_at(self.focus)
            title = (
                f"Empty place {self.focus}"
                if held is None
                else f"Tile {_word(held.cell_word)}  \N{MIDDLE DOT}  "
                f"{entry_name(self.held.entry_of(held.cell_word))}"
            )
        elif words:
            title = f"{quantity(len(words), 'tile')} selected"
        else:
            title = NOTHING_SELECTED
        self.title.setText(title)
        found = behaviour_of(entry)
        self.behaviour.blockSignals(True)
        if len(entries) > 1:
            self.behaviour.setPlaceholderText(MIXED)
            self.behaviour.setCurrentIndex(-1)
        else:
            self.behaviour.setPlaceholderText(entry_name(entry))
            self.behaviour.setCurrentIndex(
                -1 if found is None else BEHAVIOURS.index(found)
            )
        self.behaviour.blockSignals(False)
        if len(entries) > 1:
            self.shape.show_shape(None, backdrop(self._snapshot.cgram))
            self.legend.setText(MIXED)
        else:
            self._show_shape(entry)
        if self._characters is None or self._characters_of is not self._snapshot:
            self._characters = LevelCharacters(self._snapshot)
            self._characters_of = self._snapshot
            self.picker.show_layer(self._characters)
            self.tile.set_backdrop(backdrop(self._snapshot.cgram))
            self._ghost = None
        self._draw_tile()

    def _placeable(self, box: Box | None) -> bool:
        """Whether Place in Level has something to arm for ``box``: a tile,
        or a rectangle with one, that the level's cartridge can place."""
        properties = self._pane.editor.document.properties
        if box is None or not tiles_in(self.held, box):
            return False
        if box.count == 1:
            return word_carried(properties, DIRECT_TILE)
        return pattern_carried(properties, TILE_PATTERN)

    def _draw_tile(self) -> None:
        """The enlarged tile as the sheet draws it, a stroke's included,
        under its collision where the view is on; nothing for several
        places."""
        focus = self.focus
        if focus is None:
            self.tile.clear()
            self.tile.setFixedSize(QSize(CELL_SIDE * TILE_ZOOM, CELL_SIDE * TILE_ZOOM))
            return
        words = self.surface.words_at(focus) or (HOLE_WORD,) * 4
        held = self.held.tile_at(focus)
        over = None
        if self.collision.isChecked() and held is not None:
            over = self._cell(self.held.entry_of(held.cell_word))
        image = laid(picture(self._snapshot, words), over)
        self.tile.set_sheet(image, None, (CHARACTER_SIDE, CHARACTER_SIDE))
        self.tile.setFixedSize(self.tile.sizeHint())
        self._mark_tile()

    def _show_shape(self, entry: Entry) -> None:
        """``entry``'s collision shape and its legend's words."""
        if self._snapshot is None:
            return
        self.shape.show_shape(self._cell(entry), backdrop(self._snapshot.cgram))
        self.legend.setText(legend(entry))

    def _cell(self, entry: Entry) -> Raster:
        """``entry``'s collision cell as a picture."""
        rows = shape(self._snapshot, entry)
        return Raster(CELL_SIDE, CELL_SIDE, bytearray(b"".join(rows)))

    # -- the marks ---------------------------------------------------------------------

    def _marks_moved(self) -> None:
        """The marks on the sheet at the grain in force, and on the enlarged
        tile; the hand ringed in the picker."""
        tools = self.tools
        self.picker.show_hand(tools.hand)
        if self.cells:
            self.sheet.set_marks(tools.selection, tools.grabbing, self._hand_ghost())
            if tools.hand is not None and tools.pointer is not None:
                self._focus_at(place_of((tools.pointer[0] // 2, tools.pointer[1] // 2)))
        else:
            band = self.places.landing or self._band
            self.sheet.set_marks(self.places.selection, band)
        self._mark_tile()

    def _hand_ghost(self) -> tuple[Cell, object] | None:
        """The hand's ghost where it would land on the sheet, as an image."""
        tools = self.tools
        if tools.ghost is None or self._characters is None:
            return None
        key = (tools.hand, self._characters)
        if self._ghost is None or self._ghost[0] != key:
            image = raster_to_image(self._characters.stamp(tools.hand)).copy()
            self._ghost = (key, image)
        return tools.ghost, self._ghost[1]

    def _focus_at(self, place: int) -> None:
        """The enlarged tile shows ``place`` now: the one under the hand."""
        if place != self.focus:
            self.focus = place
            self._fill_selected()

    def _mark_tile(self) -> None:
        """The tools' marks over the enlarged tile's place, in its quarters."""
        if self.focus is None or self.image_less():
            self.tile.set_marks()
            return
        base = self._base()
        tools = self.tools
        ghost = self._hand_ghost() if self.cells else None
        if ghost is not None:
            ghost = ((ghost[0][0] - base[0], ghost[0][1] - base[1]), ghost[1])
        selection = _shifted(tools.selection, base) if self.cells else None
        self.tile.set_marks(selection, _shifted(tools.grabbing, base), ghost)

    def image_less(self) -> bool:
        return self.tile.image.isNull()

    def _base(self) -> Cell:
        """The enlarged tile's first cell on the sheet."""
        column, row = cell_of(self.focus)
        return column * QUARTERS, row * QUARTERS

    # -- the sheet's gestures ----------------------------------------------------------

    def _sheet_pressed(self, cell: Cell | None, alt: bool) -> None:
        if self.cells:
            self.tools.press(cell, alt)
            self._after_cells_gesture()
            return
        if alt:
            self._sheet_right_clicked(cell)
            return
        self.places.press(cell)
        self._focus_on_selection()
        self._marks_moved()
        self._fill_selected()

    def _sheet_dragged(self, cell: Cell) -> None:
        if self.cells:
            self.tools.drag(cell)
            self._after_cells_gesture()
            return
        self.places.drag(cell)
        self._marks_moved()

    def _sheet_released(self) -> None:
        if self.cells:
            self.tools.release()
            self._after_cells_gesture()
            return
        box = self.places.selection
        offset = self.places.release()
        if offset is None:
            self._say_selected()
            self._focus_on_selection()
            self._marks_moved()
            self._fill_selected()
            return
        try:
            batch = moving(self.held, (place_of(cell) for cell in box.cells()), *offset)
        except CustomTilesError as error:
            self._refused(error)
            self._marks_moved()
            return
        moved = replace_box(box, offset)
        if self._run(batch, MOVE_LABEL, f"Moved {quantity(len(batch.moved), 'tile')}."):
            self._select_places(moved)
        else:
            self._marks_moved()

    def _after_cells_gesture(self) -> None:
        """A gesture at the cells grain may have moved the selection: the
        enlarged tile and the dropdown follow it."""
        self._focus_on_selection()
        self._fill_selected()

    def _sheet_right_clicked(self, cell: Cell | None) -> None:
        if self.cells:
            self.tools.right_click(cell)
            return
        if cell is None:
            self.tools.put_down()
            return
        self._arm(tile_stamp(self.held, Box(*cell, 1, 1)))
        self._say(f"Picked up the tile at place {place_of(cell)}.")

    def _sheet_grab_moved(self, start: Cell, reached: Cell) -> None:
        if self.cells:
            self.tools.grab_moved(start, reached)
            return
        self._band = self._clamped_box(start, reached)
        self._marks_moved()

    def _sheet_grabbed(self, start: Cell, reached: Cell) -> None:
        if self.cells:
            self.tools.grab(start, reached)
            return
        self._band = None
        box = self._clamped_box(start, reached)
        self._arm(tile_stamp(self.held, box))
        self._say(f"Picked up {box.width}\N{MULTIPLICATION SIGN}{box.height} tiles.")

    def _clamped_box(self, start: Cell, reached: Cell) -> Box:
        def clamped(cell: Cell) -> Cell:
            return (
                min(max(cell[0], 0), COLUMNS - 1),
                min(max(cell[1], 0), self.rows - 1),
            )

        return Box.between(clamped(start), clamped(reached))

    def _sheet_pointed(self, cell: Cell | None) -> None:
        place = None
        if cell is not None:
            place = place_of((cell[0] // 2, cell[1] // 2) if self.cells else cell)
        if self.cells:
            self.tools.hover(cell)
        self._pointed_place = place
        one = None if place is None else self.held.tile_at(place)
        if one is None:
            self.sheet.setToolTip("")
            return
        entry = self.held.entry_of(one.cell_word)
        self.sheet.setToolTip(f"{_word(one.cell_word)}  {entry_name(entry)}")

    def _picker_pointed(self, number: int | None) -> None:
        """The picker's character under the pointer, as its sheet's
        tooltip."""
        self.picker.sheet.setToolTip(
            "" if number is None else describe_tile(number, False, None)
        )

    def _double_clicked(self, cell: Cell | None) -> None:
        if cell is None or self.cells or self.held.tile_at(place_of(cell)) is None:
            return
        self._select_places(Box(*cell, 1, 1))
        if self.place_button.isEnabled():
            self.place()

    def _stepped(self, dx: int, dy: int) -> None:
        if self.cells or self.held is None:
            return
        box = self.places.selection
        column, row = (0, 0) if box is None else box.corner
        column = min(max(column + dx, 0), COLUMNS - 1)
        row = min(max(row + dy, 0), self.rows - 1)
        self._select_places(Box(column, row, 1, 1))

    def _say_selected(self) -> None:
        box = self.places.selection
        if box is None or box.count == 1:
            return
        self._say(
            f"Selected {box.width}\N{MULTIPLICATION SIGN}{box.height} places from "
            f"{box.left}, {box.top} "
            f"({quantity(len(tiles_in(self.held, box)), 'tile')})."
        )

    # -- the enlarged tile's gestures --------------------------------------------------

    def _on_tile(
        self, act: Callable[[Cell | None], None], quarter: Cell | None
    ) -> None:
        """``act`` on the sheet's cell under the enlarged tile's ``quarter``,
        the hand kept inside the tile."""
        if self.focus is None:
            return
        quarter = landing(self.tools.hand, quarter)
        if quarter is None:
            act(None)
            return
        base = self._base()
        act((base[0] + quarter[0], base[1] + quarter[1]))

    def _tile_pressed(self, quarter: Cell | None, alt: bool) -> None:
        if self.focus is None:
            return
        self.set_cells(True)
        self._on_tile(lambda cell: self.tools.press(cell, alt), quarter)
        self._fill_selected()

    def _tile_right_clicked(self, quarter: Cell | None) -> None:
        if self.focus is None:
            return
        self.set_cells(True)
        self._on_tile(self.tools.right_click, quarter)

    def _tile_grab(
        self, act: Callable[[Cell, Cell], None], start: Cell, reached: Cell
    ) -> None:
        if self.focus is None:
            return
        self.set_cells(True)
        base = self._base()

        def inside(cell: Cell) -> Cell:
            return (
                base[0] + min(max(cell[0], 0), QUARTERS - 1),
                base[1] + min(max(cell[1], 0), QUARTERS - 1),
            )

        act(inside(start), inside(reached))

    def _tile_pointed(self, quarter: Cell | None) -> None:
        if self.focus is None or not self.cells:
            return
        self._on_tile(self.tools.hover, quarter)

    # -- the hand ----------------------------------------------------------------------

    def _arm(self, stamp: Stamp) -> None:
        """Take ``stamp`` in hand: the cells grain lays it."""
        self.set_cells(True)
        self.tools.arm(stamp)

    def _stroke_shown(self, places: set[int]) -> None:
        """A stroke under way drew ``places``: the sheet and the enlarged
        tile show it."""
        self._fill_sheet()
        if self.focus in places or not places:
            self._draw_tile()

    def _cells_committed(self, batch: Batch, label: str) -> None:
        """A gesture at the cells grain: its batch, one step."""
        made = len(batch.made)
        said = (
            f" Made {quantity(made, 'tile')} of {self._behaviour_now().name}."
            if made
            else ""
        )
        self._run(batch, label.replace("Tiles", "Custom Tiles"), said.strip())

    # -- the edits ---------------------------------------------------------------------

    def _refused(self, error: Exception) -> None:
        self._say(str(error))

    def _run(
        self, batch: Batch, label: str, said: str, question: str | None = None
    ) -> bool:
        """``batch`` as one step called ``label``, after one question where
        it deletes tiles records place or moves tiles records place to
        another number; ``said`` on the status line after it, with what
        happened to the records. Whether it was made."""
        try:
            result = applied(self.held, batch)
        except CustomTilesError as error:
            self._refused(error)
            return False
        moved = result.moved
        gone = batch.deleted
        if moved or gone:
            try:
                found = placements(self._pane.project_levels)
            except PlacementError as error:
                self._refused(error)
                return False
            deleting = (*placed(found, gone), _placed_tiles(found, gone))
            retargeting = (*placed(found, moved), _placed_tiles(found, moved))
            if (deleting[0] or retargeting[0]) and not self._ask(
                question or f"{label}?",
                self._question(deleting, retargeting),
                self._verb(batch),
            ):
                return False
        done = apply(self._workspace, self._pane.project_levels, batch, label)
        if done.records:
            said += (
                f" {quantity(done.records, 'object')} in "
                f"{quantity(len(done.levels), 'level')} updated."
            )
        if gone:
            left = placed(found, gone)[0]
            if left:
                said += (
                    f" {quantity(left, 'object')} still use "
                    f"{_them(_placed_tiles(found, gone))} "
                    f"and show blank."
                )
        if said.strip():
            self._say(said.strip())
        self._show_now()
        self._pane.follow_files(done.levels)
        return True

    @staticmethod
    def _verb(batch: Batch) -> str:
        return DELETE if batch.deleted and not batch.behaviours else CHANGE

    @staticmethod
    def _question(
        deleting: tuple[int, int, int], retargeting: tuple[int, int, int]
    ) -> str:
        """What the question says of the records a batch reaches: for the
        tiles deleted and those moved to another number, how many records
        place them, in how many levels, and how many tiles they are."""
        lines = []
        records, levels, tiles = deleting
        if records:
            lines.append(
                f"{quantity(records, 'object')} in {quantity(levels, 'level')} "
                f"use {_them(tiles)}. They stay, and show blank."
            )
        records, levels, tiles = retargeting
        if records:
            lines.append(
                f"{quantity(records, 'object')} in {quantity(levels, 'level')} "
                f"use {_them(tiles)}, and are updated to "
                f"{'its new number' if tiles == 1 else 'their new numbers'}. Those "
                f"levels' open tabs are reloaded, and lose their undo history."
            )
        return "\n\n".join(lines)

    def _behaviour_chosen(self, row: int) -> None:
        """A behaviour chosen: every selected tile's, asked first where
        records will be retargeted; with none selected, what New makes."""
        chosen = BEHAVIOURS[row]
        words = self.selected_words()
        if not words:
            self._new_behaviour = chosen
            self._fill_selected()
            return
        batch = behaviours_set(self.held, words, chosen)
        if not batch.behaviours:
            return
        named = _tiles(batch.behaviours)
        said = f"{named[:1].upper()}{named[1:]} now {chosen.name}"
        moved = applied(self.held, batch).moved if len(batch.behaviours) == 1 else {}
        if moved:
            said += f", as {_word(next(iter(moved.values())))}"
        if not self._run(
            batch, "Change Tile Behavior", said + ".", f"Make {named} {chosen.name}?"
        ):
            self._fill_selected()

    def mirror(self, *, x: bool = False, y: bool = False, each: bool = False) -> None:
        """H or V mirror the selection or the hand as one picture; with
        Shift (``each``), each cell is flipped where it stands."""
        if self.held is None or not self.body.isEnabled():
            return
        words = self.selected_words()
        if self.cells:
            if self.tools.hand is not None:
                self.tools.flip(x=x, y=y, mirror=not each)
                return
            if self.tools.selection is None:
                return
            self.tools.flip(x=x, y=y, mirror=not each)
            self._say("")
        else:
            box = self.places.selection
            if box is None:
                return
            change = tiles_flipped if each else tiles_mirrored
            batch = change(self.held, box, x, y)
            verb = "Flipped" if each else "Mirrored"
            said = f"{verb} {quantity(len(words), 'tile')}."
            if not self._run(batch, "Mirror Custom Tiles", said):
                return
        entries = {
            self.held.entry_of(word) for word in words if word in self.held.places
        }
        if any(directed(entry) for entry in entries):
            self._say((self.said.text() + MIRRORED_SLOPE).strip())

    def copy(self) -> None:
        if self.cells:
            self.tools.copy()
            return
        box = self.places.selection
        if box is None or self.held is None:
            return
        self.tile_clip = copied(self.held, box)
        self._say(f"Copied {quantity(self.tile_clip.count, 'tile')}.")

    def cut(self) -> None:
        if self.cells:
            self.tools.cut()
            return
        box = self.places.selection
        if box is None or self.held is None:
            return
        self.tile_clip = copied(self.held, box)
        batch = tiles_deleted(self.held, box)
        named = _tiles(sorted(batch.deleted))
        self._run(
            batch,
            "Cut Custom Tiles",
            f"Cut {named}.",
            f"Cut {named}?",
        )

    def paste(self) -> None:
        """Paste at the grain in force: cells as the Tilemap Editor pastes
        them, tiles at the selection's corner, else under the pointer, else
        on the row under the last tile."""
        if self.held is None or not self.body.isEnabled():
            return
        if self.cells:
            self.tools.paste(self.sheet.cell_at(self.area.middle()))
            return
        clip = self.tile_clip
        if clip is None:
            return
        if self.places.selection is not None:
            corner = self.places.selection.corner
        elif self._pointed_place is not None:
            corner = cell_of(self._pointed_place)
        else:
            corner = (0, self.held.rows)
        batch, box, short = pasted(self.held, clip, corner)
        said = f"Pasted {quantity(clip.count - short, 'tile')}."
        if short:
            said += f" {short} fell off the sheet's edge."
        if self._run(batch, "Paste Custom Tiles", said):
            self._select_places(box)

    def delete(self) -> None:
        """Delete at the grain in force: the tiles selected, asked first
        where records place them; the cells selected blanked."""
        if self.held is None or not self.body.isEnabled():
            return
        if self.cells:
            self.tools.delete()
            return
        box = self.places.selection
        if box is None:
            return
        batch = tiles_deleted(self.held, box)
        if batch.deleted:
            named = _tiles(sorted(batch.deleted))
            self._run(
                batch,
                "Delete Custom Tiles",
                f"Deleted {named}.",
                f"Delete {named}?",
            )
            self._fill_selected()

    def _empty_place(self) -> int | None:
        """The empty place selected, for a tile made; ``None`` for the first
        empty one."""
        box = self._place_box()
        if box is None or box.count != 1:
            return None
        place = place_of(box.corner)
        return place if self.held.tile_at(place) is None else None

    def _make(self, behaviour: Behaviour, words: Words, verb: str) -> None:
        """A tile of ``words`` that behaves as ``behaviour`` made at the
        empty place selected or the first empty one, and selected."""
        place = self._empty_place()
        batch = Batch(made=(Made(place, behaviour, tuple(words)),))
        try:
            result = applied(self.held, batch)
        except CustomTilesError as error:
            self._refused(error)
            return
        (word,) = result.made
        if self._run(
            batch, "Add Custom Tile", f"{verb} tile {_word(word)}, {behaviour.name}."
        ):
            self.select_word(word)

    def new_tile(self) -> None:
        """New: a blank tile of the dropdown's behaviour."""
        self._make(self._behaviour_now(), (HOLE_WORD,) * 4, "Added")

    def duplicate_tile(self) -> None:
        """Duplicate: a copy of the selected tile's words and behaviour, at
        the first empty place."""
        box = self._place_box()
        one = self.held.tile_at(place_of(box.corner))
        entry = self.held.entry_of(one.cell_word)
        behaviour = behaviour_of(entry) or Behaviour(entry_name(entry), entry)
        batch = Batch(made=(Made(None, behaviour, one.words),))
        try:
            (word,) = applied(self.held, batch).made
        except CustomTilesError as error:
            self._refused(error)
            return
        if self._run(
            batch,
            "Add Custom Tile",
            f"Copied {_word(one.cell_word)} as tile {_word(word)}, {behaviour.name}.",
        ):
            self.select_word(word)

    # -- the level ---------------------------------------------------------------------

    def place(self) -> None:
        """Place in Level: the tile selected in hand on the current tab's
        canvas as a direct tile, several as a tile pattern of their
        rectangle, as the object list takes one."""
        editor = self._pane.editor
        box = self._place_box()
        try:
            if box.count == 1:
                record = direct_record(editor.document, self.held, place_of(box.corner))
                what = f"a direct tile of {_word(record.word)}"
            else:
                record = pattern_record(editor.document, self.held, box)
                what = f"a tile pattern of {record.pattern}"
        except CustomTilesError as error:
            self._refused(error)
            return
        editor.arm([record])
        self._say(
            f"Placing {what}: click the level to place it, Shift+click to keep placing."
        )
        self.place_requested.emit()

    def take_cell(self, area: Area) -> None:
        """Take from Level's pick let go over ``area``: its one cell, its
        words and its behaviour, a new tile; the dropdown's behaviour where
        its page's is none offered."""
        if (area.width, area.height) != (1, 1):
            self._say("Click a single cell rather than dragging across several.")
            return
        snapshot = self._pane.tab.snapshot
        words, found = level_cell(snapshot, (area.x, area.y))
        self._make(
            found or self._behaviour_now(), words, f"Took cell {area.x}, {area.y} as"
        )
        bring_forward(self)

    # -- the rest ----------------------------------------------------------------------

    def _filtered(self, row: int) -> None:
        self.filter_entry = self.filter.itemData(row)
        self._show_now()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        """Escape puts down what is in hand, then the selection, before it
        closes the window."""
        if event.key() == Qt.Key.Key_Escape:
            tools = self.tools
            if self.cells and (tools.hand is not None or tools.selection is not None):
                tools.escape()
                self._after_cells_gesture()
                event.accept()
                return
            if not self.cells and self.places.selection is not None:
                self._select_places(None)
                event.accept()
                return
        super().keyPressEvent(event)

    def _ask(self, message: str, detail: str, action: str) -> bool:
        """Whether to go on: a method so a test can answer instead."""
        return confirm(self, message, detail, action)


def replace_box(box: Box, offset: Cell) -> Box:
    """``box`` moved by ``offset``."""
    return Box(box.left + offset[0], box.top + offset[1], box.width, box.height)
