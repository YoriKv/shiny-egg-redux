"""The Objects and Sprites dock's Custom Tiles tab: the project's custom
tiles as the person arranged them in Level > Custom Tiles, a legend to place
them from.

The legend is the window's sheet
(:class:`~shiny_egg.ui.custom_tiles_parts.CustomTileSheet`) at the tiles
grain, drawn in the current tab's level's graphics with the collision view
the window keeps, and edited nowhere here. A click on a tile takes a direct
tile of it in hand on the canvas, a right drag a tile pattern of the
rectangle swept (:func:`~shiny_egg.custom_tiles_sheet.direct_record`,
:func:`~shiny_egg.custom_tiles_sheet.pattern_record`); from there it is the
object list's gesture whole. What is in hand is ringed where the legend
holds it, whoever took it: this tab, the window, or the canvas's right-click,
which over a direct tile or a tile pattern also brings this tab forward
(:attr:`CustomTilesPanel.wanted`). A double click asks for the window on the
tile (:attr:`CustomTilesPanel.opened`).

The tab is offered while the current tab's level was loaded from a
cartridge with the direct tile (:attr:`CustomTilesPanel.offer`); the main
window greys it otherwise, its tooltip saying why. Hidden, it reads nothing.
``docs/editor/custom-tiles.md`` is the design.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from shiny_egg.custom_tiles import (
    COLUMNS,
    Arranged,
    CustomTilesError,
    feature_on,
    read_arranged,
)
from shiny_egg.custom_tiles_sheet import (
    direct_record,
    entry_name,
    held_at,
    pattern_record,
    place_of,
    sheet_rows,
    tiles_in,
)
from shiny_egg.objects import LevelObject, Pattern
from shiny_egg.tilemap_stamps import Cell
from shiny_egg.tilemap_tools import Box
from shiny_egg.ui.custom_tiles_parts import CollisionSwitch, CustomTileSheet
from shiny_egg.ui.custom_tiles_window import (
    FEATURE_OFF,
    LOADING,
    NO_DIRECT_TILE,
)
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import NO_LEVEL_LOADED, note
from shiny_egg.ui.render import backdrop
from shiny_egg.ui.settings import load_int_setting, save_int_setting
from shiny_egg.ui.sheet_marks import MarkedArea
from shiny_egg.ui.tile_sheet import ZOOMS, zoom_box
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from yi_tools.custom_tiles import DIRECT_TILE, PATTERN_SIDES, TILE_PATTERN
from yi_tools.level_data import word_carried

#: The tab's name.
TITLE = "Custom Tiles"
#: The tab's tooltip while it is offered, and why it is not.
TAB_TIP = (
    "The project's custom tiles, as arranged in Level > Custom Tiles: click "
    "one to place it, right-drag a rectangle to place it as a tile pattern"
)
FEATURE_OFF_TIP = f"{FEATURE_OFF} Its switch is in Project > Features."
NOT_BUILT_TIP = f"{NO_DIRECT_TILE}."
#: The line under the legend with nothing of it in hand.
HINT = (
    "Click a tile to place it as a direct tile; right-drag a rectangle to "
    "place it as a tile pattern. Double-click a tile to edit it."
)
#: What is in hand, said under the legend.
IN_HAND = "In hand: {what}. Click the level to place it, Shift+click to keep placing."
CUT = " Cut from {wanted}: a tile pattern is at most {side} tiles a side."
EMPTY = "No custom tiles yet: they are made in Level > Custom Tiles."
OPEN = "Edit Custom Tiles..."
#: The legend's zoom: as it starts, and where it is remembered.
ZOOM = 1
ZOOM_SETTING = "custom-tiles/legend-zoom"
#: The most a tile pattern holds a side.
PATTERN_SIDE = PATTERN_SIDES.stop - 1


def _word(word: int) -> str:
    return f"${word:04X}"


def _size(box: Box) -> str:
    return f"{box.width}\N{MULTIPLICATION SIGN}{box.height}"


class CustomTilesPanel(QWidget):
    """The legend of the project's custom tiles, following the level pane's
    current tab and the workspace :class:`LevelPane` holds."""

    #: Whether the tab is offered, or why not, changed: :attr:`offer`.
    offer_changed = Signal()
    #: A right-click on the canvas took a direct tile or a tile pattern in
    #: hand: the tab is to come forward.
    wanted = Signal()
    #: A tile was double-clicked: its cell word, to open the window on.
    opened = Signal(int)
    #: The button beside the zoom asked for the window.
    window_requested = Signal()

    def __init__(self, pane: LevelPane, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pane = pane
        self._showing = WorkspaceFollower(self, self._show)
        self._following = WorkspaceFollower(self)
        #: The sheet as last read.
        self.held: Arranged | None = None
        self._sheet_key: tuple | None = None
        #: Whether the tab is offered, and its tooltip.
        self.offer: tuple[bool, str] = (False, NO_LEVEL_LOADED)
        #: The pattern of the last sweep taken in hand that was cut, and the
        #: rectangle swept before the cut.
        self._cut: tuple[Pattern, Box] | None = None

        self.collision = CollisionSwitch()
        self.collision.toggled.connect(lambda: self._show())
        self.zoom = zoom_box(ZOOM)
        zoom = load_int_setting(ZOOM_SETTING, self.zoom.currentIndex())
        if 0 <= zoom < len(ZOOMS):
            self.zoom.setCurrentIndex(zoom)
        self.zoom.currentIndexChanged.connect(
            lambda index: save_int_setting(ZOOM_SETTING, index)
        )
        top = QHBoxLayout()
        top.addWidget(self.collision)
        top.addWidget(self.zoom)
        self.open_button = QPushButton(OPEN)
        self.open_button.clicked.connect(lambda _=False: self.window_requested.emit())
        top.addWidget(self.open_button)
        top.addStretch(1)
        self.unreadable = note()
        self.loading = note(LOADING)
        self.empty = note(EMPTY)
        self.sheet = CustomTileSheet()
        self.area = MarkedArea(self.sheet, self.zoom)
        self.sheet.pressed.connect(lambda cell, _alt: self._take(cell))
        self.sheet.right_clicked.connect(self._take)
        self.sheet.grab_moved.connect(self._sweeping)
        self.sheet.grabbed.connect(self._swept_to)
        self.sheet.pointed.connect(self._pointed)
        self.sheet.double_clicked.connect(self._double_clicked)
        self.hint = QLabel(HINT)
        self.hint.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addLayout(top)
        layout.addWidget(self.unreadable)
        layout.addWidget(self.loading)
        layout.addWidget(self.empty)
        layout.addWidget(self.area, 1)
        layout.addWidget(self.hint)
        for line in (self.unreadable, self.loading, self.empty):
            line.setVisible(False)

        pane.changed.connect(self._follow)
        pane.level_changed.connect(self._later)
        pane.workspace_set.connect(self._workspace_set)
        pane.picked_up.connect(self._picked_up)
        self._workspace_set()

    # -- following ---------------------------------------------------------------------

    def _workspace_set(self) -> None:
        self._following.follow(self._pane.workspace, changed=self._later)
        self.held = None
        self._sheet_key = None
        self._cut = None
        self._later()

    @property
    def reading(self) -> bool:
        """A showing is still to come."""
        return self._showing.pending

    def _later(self) -> None:
        """Read again once the events of the moment are handled: shown, the
        legend; either way, whether the tab is offered."""
        self._offer()
        if self.isVisible():
            self._showing.later()

    def _follow(self) -> None:
        """The current tab's editor changed: what is offered and what is in
        hand."""
        self._offer()
        self._follow_hand()

    def _offer(self) -> None:
        """Offer the tab while the level's cartridge carries the direct tile,
        and say why not otherwise."""
        editor = self._pane.editor
        document = None if editor is None else editor.document
        workspace = self._pane.workspace
        if document is None or workspace is None:
            offer = (False, NO_LEVEL_LOADED)
        elif not feature_on(workspace):
            offer = (False, FEATURE_OFF_TIP)
        elif document.properties is None or not word_carried(
            document.properties, DIRECT_TILE
        ):
            offer = (False, NOT_BUILT_TIP)
        else:
            offer = (True, TAB_TIP)
        if offer != self.offer:
            self.offer = offer
            self.offer_changed.emit()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._show()

    def _show(self) -> None:
        """The legend in the current tab's level's graphics, and the rings of
        what is in hand. Nothing is read while the tab is hidden or not
        offered."""
        self._showing.cancel()
        self._offer()
        if not self.isVisible() or not self.offer[0]:
            return
        try:
            self.held = read_arranged(self._pane.workspace)
            unreadable = ""
        except CustomTilesError as error:
            self.held = None
            unreadable = str(error)
        self.unreadable.setText(unreadable)
        self.unreadable.setVisible(bool(unreadable))
        snapshot = self._pane.tab.snapshot
        self.loading.setVisible(snapshot is None)
        held = self.held
        empty = held is not None and not held.declared.tiles
        self.empty.setVisible(empty)
        self.area.setVisible(held is not None and snapshot is not None)
        if held is None or snapshot is None:
            return
        on = self.collision.isChecked()
        key = (snapshot, held, on)
        if key != self._sheet_key:
            self._sheet_key = key
            self.sheet.set_backdrop(backdrop(snapshot.cgram))
            self.sheet.show_tiles(snapshot, held, on)
        self._follow_hand()

    # -- what is in hand ---------------------------------------------------------------

    def _armed(self) -> LevelObject | None:
        """The one direct tile or tile pattern in hand on the current tab's
        canvas, or ``None``."""
        editor = self._pane.editor
        armed = () if editor is None else editor.armed
        if len(armed) != 1:
            return None
        (one,) = armed
        if (
            isinstance(one, LevelObject)
            and not one.extended
            and (
                (one.id == DIRECT_TILE and one.word is not None)
                or (one.id == TILE_PATTERN and one.pattern is not None)
            )
        ):
            return one
        return None

    def _follow_hand(self) -> None:
        """Ring what is in hand where the legend holds it, and say it."""
        one = self._armed()
        if one is None:
            self._cut = None
            self.sheet.set_rings(())
            self.hint.setText(HINT)
            return
        self.sheet.set_rings(() if self.held is None else held_at(self.held, one))
        if one.pattern is None:
            what = f"a direct tile of {_word(one.word)}"
        else:
            what = f"a tile pattern of {one.pattern}"
            if (one.width, one.height) != (one.pattern.width, one.pattern.height):
                what += f", placed at {one.width}\N{MULTIPLICATION SIGN}{one.height}"
        said = IN_HAND.format(what=what)
        if self._cut is not None and self._cut[0] == one.pattern:
            said += CUT.format(wanted=_size(self._cut[1]), side=PATTERN_SIDE)
        self.hint.setText(said)

    def _arm(self, record: LevelObject) -> None:
        self._pane.editor.arm([record])

    # -- the legend's gestures ---------------------------------------------------------

    def _take(self, cell: Cell | None) -> None:
        """A click on a tile: a direct tile of it in hand."""
        if cell is None or self.held is None:
            return
        place = place_of(cell)
        if self.held.tile_at(place) is None:
            return
        self._arm(direct_record(self._pane.editor.document, self.held, place))

    def _box(self, start: Cell, reached: Cell) -> tuple[Box, Box | None]:
        """The rectangle of places a right drag sweeps, inside the sheet and
        cut from its top left to what a tile pattern holds; and the
        rectangle before the cut, where it was cut."""
        rows = sheet_rows(self.held)

        def inside(cell: Cell) -> Cell:
            return (
                min(max(cell[0], 0), COLUMNS - 1),
                min(max(cell[1], 0), rows - 1),
            )

        whole = Box.between(inside(start), inside(reached))
        box = Box(
            whole.left,
            whole.top,
            min(whole.width, PATTERN_SIDE),
            min(whole.height, PATTERN_SIDE),
        )
        return box, (None if box == whole else whole)

    def _sweeping(self, start: Cell, reached: Cell) -> None:
        if self.held is None:
            return
        self.sheet.set_marks(band=self._box(start, reached)[0])

    def _swept_to(self, start: Cell, reached: Cell) -> None:
        """A right drag let go: a tile pattern of the rectangle in hand, an
        empty place in it a hole; one place, a direct tile of its tile. A
        rectangle with no tile takes nothing."""
        self.sheet.set_marks()
        if self.held is None:
            return
        box, whole = self._box(start, reached)
        if not tiles_in(self.held, box):
            return
        if box.count == 1:
            self._take(box.corner)
            return
        record = pattern_record(self._pane.editor.document, self.held, box)
        self._cut = None if whole is None else (record.pattern, whole)
        self._arm(record)

    def _pointed(self, cell: Cell | None) -> None:
        one = (
            None
            if cell is None or self.held is None
            else self.held.tile_at(place_of(cell))
        )
        if one is None:
            self.sheet.setToolTip("")
            return
        entry = self.held.entry_of(one.cell_word)
        self.sheet.setToolTip(f"{_word(one.cell_word)}  {entry_name(entry)}")

    def _double_clicked(self, cell: Cell | None) -> None:
        if cell is None or self.held is None:
            return
        one = self.held.tile_at(place_of(cell))
        if one is not None:
            self.opened.emit(one.cell_word)

    # -- picked up on the canvas -------------------------------------------------------

    def _picked_up(self, item: object) -> None:
        """The canvas's right-click took a record in hand: over a direct tile
        or a tile pattern, this tab comes forward with what it names
        ringed and in view."""
        if self._armed() is None or not self.offer[0]:
            return
        self.wanted.emit()
        self._show()
        self._reveal()

    def _reveal(self) -> None:
        """Scroll the first ring into view."""
        rings = self.sheet.rings
        if not rings:
            return
        scale = self.sheet.magnification
        width, height = self.sheet.cell_size
        ring = rings[0]
        left, wide = scale.span(ring.left * width, ring.width * width)
        top, tall = scale.span(ring.top * height, ring.height * height)
        ratio = scale.ratio
        self.area.ensureVisible(
            int((left + wide / 2) / ratio),
            int((top + tall / 2) / ratio),
            int(wide / ratio / 2) + 8,
            int(tall / ratio / 2) + 8,
        )
