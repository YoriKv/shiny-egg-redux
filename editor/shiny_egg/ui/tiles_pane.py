"""The editor window's Tiles mode: the canvas that lays tilemap words on the
layer on view, its tool rail and its character picker.

The pane holds what is the mode's own: an
:class:`~shiny_egg.ui.tilemap_canvas.EditSheet` scrolled by a
:class:`~shiny_egg.ui.sheet_marks.MarkedArea` at the window's zoom, a page
for a message in its place, the :class:`~shiny_egg.ui.tool_rail.ToolRail`,
the :class:`~shiny_egg.ui.tilemap_picker.CharacterPicker`, and the
:class:`~shiny_egg.tilemap_tools.Tools` over the layer through a
:class:`LayerSurface`. What is on view, and the document a commit lands in,
are the window's tilemap session's
(:class:`~shiny_egg.ui.tilemap_session.TilemapSession`): it puts a layer, the
layers together or a message here. A copy goes on the system clipboard too
(:mod:`~shiny_egg.ui.tiles_clipboard`).

``docs/editor/tilemap-editor.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage, QKeySequence, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.pixel_edit import Region
from shiny_egg.raster import Raster
from shiny_egg.tilemap_layers import LayerPicture
from shiny_egg.tilemap_stamps import Cell
from shiny_egg.tilemap_tools import TOOL_SPECS, Box, Tools
from shiny_egg.tilemaps import describe
from shiny_egg.ui.keys import Keys
from shiny_egg.ui.render import backdrop, raster_to_image
from shiny_egg.ui.sheet_marks import MarkedArea
from shiny_egg.ui.tilemap_canvas import EditSheet
from shiny_egg.ui.tilemap_picker import CharacterPicker
from shiny_egg.ui.tiles_clipboard import TilesClipboard
from shiny_egg.ui.tool_rail import ToolRail, tilemap_face

if TYPE_CHECKING:
    from shiny_egg.ui.editor_window import EditorWindow

HINT = (
    "Ctrl+1, Ctrl+2 and Ctrl+3 show one layer to edit; Ctrl+4 shows all three. "
    "1 to 4 choose Select, Pencil, Fill or Replace. Click a tile in the picker, "
    "then click or drag to place it, or fill or replace with it; right-click "
    "picks up a tile, and right-drag a block of them. E paints the layer's "
    "pixels. Edits stay in this window until you save them (Ctrl+S), and this "
    "window has its own undo."
)
#: The picker's width beside the canvas, to begin with.
PICKER_WIDTH = 360


class LayerSurface:
    """The layer being edited as :class:`Tools` reads and changes it: its
    picture, and the file as the document holds it (``read``)."""

    def __init__(
        self,
        read: Callable[[Path], bytes],
        picture: LayerPicture,
        repaint: Callable[[LayerPicture, list[Cell]], None],
        commit: Callable[[Path, bytes, str], bool],
    ) -> None:
        self._read = read
        self._picture = picture
        self._repaint = repaint
        self._commit = commit

    @property
    def size(self) -> tuple[int, int]:
        return self._picture.size

    @property
    def attributes(self) -> bool:
        return self._picture.attributes

    #: What Cut and Delete leave in a cell: word zero.
    blank = 0

    def word(self, cell: Cell) -> int:
        return self._picture.word(cell)

    def show(self, words: Mapping[Cell, int]) -> None:
        self._repaint(self._picture, self._picture.set_words(words))

    def commit(self, words: Mapping[Cell, int], label: str) -> bool:
        path = self._picture.slot.file.relative
        made = self._commit(
            path, self._picture.codec.written(self._read(path), words), label
        )
        self.restore()
        return made

    def restore(self) -> None:
        relative = self._picture.slot.file.relative
        self._repaint(self._picture, self._picture.sync(self._read(relative)))


class TilesPane(QWidget):
    """Tiles mode's canvas, rail and picker, inside ``window``, at the zoom
    ``zoom`` steps."""

    def __init__(self, window: EditorWindow, zoom: QComboBox) -> None:
        super().__init__(window)
        self._window = window
        #: The layer on the canvas, or ``None`` for the layers together or a
        #: message.
        self.picture: LayerPicture | None = None
        self._ghost: tuple[object, QImage] | None = None

        self.pages = QStackedWidget()
        self.sheet = EditSheet()
        self.area = MarkedArea(self.sheet, zoom)
        # An editing view, unlike the picker's sheet beside it.
        self.area.wheel_follows_setting = True
        self.pages.addWidget(self.area)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        self.message.setMargin(8)
        self.pages.addWidget(self.message)
        # Two columns, each under its own header row: the canvas's, the
        # window's bar over the rail and the canvas; and the picker's.
        canvas_column = QWidget()
        #: The canvas's column: the window's header row
        #: (:attr:`~shiny_egg.ui.editor_window.EditorWindow.bar`) while this
        #: mode is on, over the rail and the canvas.
        self.left = QVBoxLayout(canvas_column)
        self.left.setContentsMargins(0, 0, 0, 0)
        working = QHBoxLayout()
        self.left.addLayout(working, 1)
        rail_column = QVBoxLayout()
        self.rail = ToolRail(TOOL_SPECS, tilemap_face)
        rail_column.addWidget(self.rail)
        rail_column.addStretch(1)
        working.addLayout(rail_column)
        working.addWidget(self.pages, 1)
        self.split = QSplitter()
        self.split.addWidget(canvas_column)
        self.picker = CharacterPicker()
        self.split.addWidget(self.picker)
        self.split.setStretchFactor(0, 1)
        self.split.setSizes([4 * PICKER_WIDTH, PICKER_WIDTH])
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.split, 1)

        self.tools = Tools(
            window.say,
            self.picker.describe,
            self._marks_moved,
            TilesClipboard(self._copied),
        )
        self.rail.set_tool(self.tools.tool)
        self.rail.tool_selected.connect(self.tools.set_tool)
        self.sheet.pressed.connect(self.tools.press)
        self.sheet.dragged.connect(self.tools.drag)
        self.sheet.released.connect(self.tools.release)
        self.sheet.right_clicked.connect(self.tools.right_click)
        self.sheet.grab_moved.connect(self.tools.grab_moved)
        self.sheet.grabbed.connect(self.tools.grab)
        self.sheet.pointed.connect(self._pointed)
        self.area.away.connect(self._away)
        self.picker.armed.connect(self.tools.arm)
        self.picker.palette_changed.connect(self.tools.palette_changed)
        self.picker.palette_drag_began.connect(self.tools.palette_drag_began)
        self.picker.palette_drag_ended.connect(self.tools.palette_drag_ended)
        self.picker.flag_changed.connect(self.tools.flag_changed)
        self.picker.pointed.connect(self._picker_pointed)

    def keys(self) -> list[tuple[str, Keys, Callable[[], None]]]:
        """The mode's own keys: the tools, the flips and the clipboard."""
        tools = self.tools
        return [
            *(
                (spec.label, spec.key, lambda tool=spec.tool: tools.set_tool(tool))
                for spec in TOOL_SPECS
            ),
            ("Mirror Across", "H", lambda: tools.flip(x=True)),
            ("Mirror Down", "V", lambda: tools.flip(y=True)),
            ("Flip Each Across", "Shift+H", lambda: tools.flip(x=True, mirror=False)),
            ("Flip Each Down", "Shift+V", lambda: tools.flip(y=True, mirror=False)),
            ("Cut", QKeySequence.StandardKey.Cut, tools.cut),
            ("Copy", QKeySequence.StandardKey.Copy, tools.copy),
            ("Paste", QKeySequence.StandardKey.Paste, self._paste),
            ("Delete", ["Delete", "Backspace"], tools.delete),
            ("Select All", QKeySequence.StandardKey.SelectAll, tools.select_all),
        ]

    # -- what is on the canvas ---------------------------------------------------

    def show_layer(self, picture: LayerPicture, surface: LayerSurface) -> None:
        """Edit ``picture`` through ``surface``: on the canvas over its
        backdrop, the picker drawing its characters. The slot on the canvas
        drawn again keeps what the tools have under way."""
        again = (
            self.picture is not None
            and self.tools.surface is not None
            and picture.slot == self.picture.slot
        )
        self.picture = picture
        self.sheet.set_sheet(
            raster_to_image(picture.raster), None, (picture.side, picture.side)
        )
        self.sheet.set_backdrop(backdrop(picture.cgram))
        self.pages.setCurrentWidget(self.area)
        self.picker.show_layer(picture)
        self.picker.setEnabled(True)
        if again:
            self.tools.redrawn(surface)
        else:
            self.tools.set_surface(surface)
        self._ghost = None
        self._marks_moved()

    def show_together(self, raster: Raster) -> None:
        """The layers laid together, ``raster``: a view only."""
        self._nothing_edited()
        self.sheet.set_sheet(raster_to_image(raster), None, (8, 8))
        self.sheet.set_backdrop(None)
        self.sheet.set_marks()
        self.pages.setCurrentWidget(self.area)

    def show_message(self, text: str) -> None:
        """``text`` in the canvas's place; nothing edited."""
        self._nothing_edited()
        self.sheet.clear()
        self.message.setText(text)
        self.pages.setCurrentWidget(self.message)

    def _nothing_edited(self) -> None:
        self.picture = None
        self.tools.set_surface(None)
        self.picker.show_layer(None)
        self.picker.setEnabled(False)

    def repaint(self, picture: LayerPicture, cells: list[Cell]) -> None:
        """``picture`` changed at ``cells``: those repainted where it is the
        layer on the canvas."""
        if not cells or picture is not self.picture:
            return
        side = picture.side
        columns = [x for x, _ in cells]
        rows = [y for _, y in cells]
        left, top = min(columns), min(rows)
        self.sheet.picture_changed(
            QRect(
                left * side,
                top * side,
                (max(columns) - left + 1) * side,
                (max(rows) - top + 1) * side,
            )
        )

    # -- the marks and the pointer ---------------------------------------------

    def _marks_moved(self) -> None:
        """Draw the tools' marks: the tool on the rail, the selection, a
        right drag's box and the hand's ghost."""
        tools = self.tools
        self.rail.set_tool(tools.tool)
        self.picker.show_hand(tools.hand)
        picture = self.picture
        if picture is None:
            return
        ghost = None
        if tools.ghost is not None:
            key = (tools.hand, picture, picture.cgram)
            if self._ghost is None or self._ghost[0] != key:
                self._ghost = (key, raster_to_image(picture.stamp(tools.hand)))
            ghost = (tools.ghost, self._ghost[1])
        self.sheet.set_marks(tools.selection, tools.grabbing, ghost)

    def _pointed(self, cell: Cell | None) -> None:
        self.tools.hover(cell)
        picture = self.picture
        if picture is None:
            return
        if cell is None:
            self._window.line.setText("")
            return
        slot = picture.slot
        self._window.line.setText(
            f"{slot.file.name}: "
            + describe(slot.file, picture.data, picture.size, *cell)
        )

    def _picker_pointed(self, number: int | None) -> None:
        """The picker's character under the pointer said on the line, or
        the line cleared."""
        picture = self.picture
        if picture is None:
            return
        self._window.line.setText(
            "" if number is None else self._window.session.tile_text(picture, number)
        )

    def _away(self, button: Qt.MouseButton) -> None:
        if button == Qt.MouseButton.LeftButton:
            self.tools.press(None)
        else:
            self.tools.right_click(None)

    def _copied(self, box: Box) -> tuple[QImage, Region | None]:
        """``box`` of the layer edited as the canvas draws it, over its
        backdrop, and its pixels' indices as Pixels reads them."""
        picture = self.picture
        side = picture.side
        rect = QRect(
            box.left * side, box.top * side, box.width * side, box.height * side
        )
        image = QImage(rect.size(), QImage.Format.Format_RGB32)
        image.fill(backdrop(picture.cgram))
        painter = QPainter(image)
        painter.drawImage(0, 0, self.sheet.image, rect.x(), rect.y())
        painter.end()
        region = self._window.session.pixels_of(picture, *rect.getRect())
        return image, region

    def _paste(self) -> None:
        """Paste, centred on the middle of the view where nothing else says
        where."""
        self.tools.paste(self.sheet.cell_at(self.area.middle()))
