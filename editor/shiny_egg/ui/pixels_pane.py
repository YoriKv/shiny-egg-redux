"""The editor window's Pixels mode: the canvas that paints a
:class:`~shiny_egg.pixel_documents.PixelDocument`, its tool rail, the grid
and the pens.

The pane holds what is the mode's own: a
:class:`~shiny_egg.ui.pixel_canvas.PixelSheet` scrolled by a
:class:`~shiny_egg.ui.sheet_marks.MarkedArea` at the window's zoom, a page
for a message in its place, the :class:`~shiny_egg.ui.tool_rail.ToolRail`,
the grid and Color 0 controls, the :class:`PenGrid`, the clipboard
(:mod:`~shiny_egg.ui.pixel_clipboard`), and the document with its surface,
its base and the :class:`~shiny_egg.pixel_tools.Tools` and history over it.

**A picture alone** -- a graphics file, a level's layer area, the level
icons -- is the pane's own: its history, its Save
(:meth:`PixelsPane.save`), its question (:meth:`PixelsPane.settle`) and its
look underneath. **In a tilemap session** the document is the layer on view
(:meth:`PixelsPane.follow`), its history ticked by the session's clock, and
the window composes the Save and the question with the tilemaps'; where no
layer is painted -- the layers together, an empty slot, a layer being drawn
-- the pane shows what Tiles shows and takes no paint
(:meth:`PixelsPane.show_still`, :meth:`PixelsPane.show_message`).

**The palette is not part of the document.** For a file the window's picker
offers the rows Project > Graphics offers for it
(:func:`~shiny_egg.graphics_rows.rows_for`), Automatic first; the pens
are the chosen row's colors, exactly as many as the layout holds. An area's
pens are its layer's eight palettes (:meth:`AreaDocument.rows`).

``docs/editor/pixel-editor.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import graphics, palettes
from shiny_egg.graphics import Color, GraphicsError, GraphicsFile
from shiny_egg.graphics_rows import (
    AUTOMATIC,
    NO_USAGE,
    PaletteRow,
    row_choice,
    rows_for,
)
from shiny_egg.history import Clock
from shiny_egg.layer_area import (
    LayerArea,
    changed_characters,
    new_tiles,
    painted_pictures,
)
from shiny_egg.level_colors import current_colors
from shiny_egg.level_icons import BLOCKS
from shiny_egg.palettes import Swatch
from shiny_egg.pixel_documents import AreaDocument, PixelDocument, cut, drawn_hex
from shiny_egg.pixel_edit import TILE_SIDE, PixelSurface
from shiny_egg.pixel_tools import (
    PAINTING,
    SPEC_BY_TOOL,
    TOOL_SPECS,
    Gesture,
    GridMode,
    Tool,
    Tools,
)
from shiny_egg.ui import pixel_clipboard
from shiny_egg.ui.color_change import ColorChange
from shiny_egg.ui.keys import Keys
from shiny_egg.ui.messages import Choice
from shiny_egg.ui.pixel_canvas import PixelSheet
from shiny_egg.ui.render import indexed_to_image
from shiny_egg.ui.settings import load_enum_setting, save_enum_setting
from shiny_egg.ui.sheet_marks import MarkedArea
from shiny_egg.ui.swatch_grid import SwatchGrid
from shiny_egg.ui.tile_sheet import ZeroBox, fill_palette_picker, zero_region
from shiny_egg.ui.tool_rail import ToolRail, pixel_face

if TYPE_CHECKING:
    from shiny_egg.ui.editor_window import EditorWindow

#: The palettes a file is drawn with in a level, as Project > Graphics last
#: counted them.
type Usage = Callable[[GraphicsFile, int], Mapping[int, int]]

HINT = (
    "Paint with the tools on the left (keys 1 to 9, and 0); right-click "
    "picks the color under the pointer. The pens are the palette row's colors, which "
    "are not saved with the file; double-click one to change that color in "
    "the game, which the project's Undo can take back. Edits stay in this "
    "window until Save (Ctrl+S) writes them to the project, and Undo here "
    "covers only this window. In a layer, painting a tile paints it "
    "everywhere the layer shows it, always in that tile's own palette, and "
    "hatched tiles are in no graphics file and cannot be painted."
)
#: Said for paint on a tile drawn in another palette than the pen's.
OTHER_ROW = (
    "Painted with color {index} {hex} of {tile}, this tile's palette, not of "
    "{picked}, where the pen came from."
)
#: Said for a pen double-clicked whose color the blob does not hold.
NO_SOURCE = (
    "Color {index} {hex} of {row} cannot be changed here: where the game loads "
    "it from is not known."
)
TOOL_KEY = "pixel-editor/tool"
GRID_KEY = "pixel-editor/grid"
#: The grid's states, in the order G cycles them, and their labels.
GRID_LABELS = {
    GridMode.NONE: "None",
    GridMode.TILES: "Tiles",
    GridMode.PIXELS: "Pixels",
}
CHANGED_READ = (
    "{name} changed outside the editor: it was reloaded, and its undo history cleared."
)
CHANGED_UNREADABLE = (
    "{name} changed outside the editor and cannot be read ({reason}); the "
    "picture here is kept, and saving an edit replaces it."
)
CHANGED_KEPT = (
    "{name} changed outside the editor: the edits here are kept, and saving "
    "replaces it."
)
EMPTY_CLIPBOARD = "The clipboard holds no picture to paste."
TOO_MANY_COLORS = (
    "The pixels on the clipboard use color {index}, but {name} has only "
    "{colors} colors, so they were not pasted."
)


class PenGrid(SwatchGrid):
    """The pens: each row drawn's colors, as many as a pixel holds, one
    swatch an index, each with its blob offset where it has one. Every pen
    is picked, sourced or not."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(16, parent)

    def set_pens(self, rows: Sequence[PaletteRow], count: int) -> None:
        """Show ``rows``, each cut or padded to ``count`` colors."""
        made = []
        for row in rows:
            offsets = [*row.offsets[:count]]
            offsets += [None] * (count - len(offsets))
            made.append(
                [
                    Swatch(palettes.color(*color), offset, f"{row.name}, color {n}")
                    for n, (color, offset) in enumerate(
                        zip(cut(row.colors, count), offsets, strict=True)
                    )
                ]
            )
        self.set_rows(made)

    def pickable(self, index: int) -> bool:
        return 0 <= index < len(self.swatches)


class PixelsPane(QWidget):
    """Pixels mode's canvas, rail, grid and pens, inside ``window``, at the
    zoom ``zoom`` steps. ``usage`` answers the palettes a file is drawn with
    in a level, Project > Graphics' count, which Automatic resolves by."""

    def __init__(self, window: EditorWindow, zoom: QComboBox, usage: Usage) -> None:
        super().__init__(window)
        self._window = window
        self._usage = usage
        self.document: PixelDocument | None = None
        self.tools: Tools | None = None
        #: The picker's entry and the rows on offer, a file's.
        self.chosen = AUTOMATIC
        self.rows: list[PaletteRow] = []
        #: The rows the picture is drawn under, and the one the pen was
        #: picked from.
        self.drawn: list[PaletteRow] = []
        self._pen_row = 0
        #: The picture pixel under the pointer.
        self._pointer: tuple[int, int] | None = None
        #: The surface as the workspace read it when opened or last saved
        #: here: the document is unsaved while it differs.
        self._base: PixelSurface | None = None
        #: The workspace's pending changes to the document's files as last
        #: compared.
        self._held_seen: tuple = ()
        #: Why nothing on the canvas takes paint, said for a press or a key;
        #: ``""`` while the picture does.
        self._inert = ""

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        #: The canvas's column: the window's header row
        #: (:attr:`~shiny_egg.ui.editor_window.EditorWindow.bar`) while this
        #: mode is on, over the rail and the canvas.
        self.left = QVBoxLayout()
        working = QHBoxLayout()
        self.left.addLayout(working, 1)
        layout.addLayout(self.left, 1)
        rail_column = QVBoxLayout()
        self.rail = ToolRail(TOOL_SPECS, pixel_face)
        self.rail.tool_selected.connect(self.set_tool)
        rail_column.addWidget(self.rail)
        rail_column.addStretch(1)
        working.addLayout(rail_column)
        self.pages = QStackedWidget()
        self.sheet = PixelSheet()
        self.area = MarkedArea(self.sheet, zoom)
        # An editing view, unlike the sheets that list tiles.
        self.area.wheel_follows_setting = True
        self.pages.addWidget(self.area)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        self.message.setMargin(8)
        self.pages.addWidget(self.message)
        working.addWidget(self.pages, 1)
        side = QVBoxLayout()
        grid_row = QHBoxLayout()
        grid_row.addWidget(QLabel("Grid:"))
        self.grid = QComboBox()
        for mode, label in GRID_LABELS.items():
            self.grid.addItem(label, mode)
        self.grid.setToolTip(
            "What is drawn over the picture: nothing, the tiles, or every pixel (G)"
        )
        self.grid.setCurrentIndex(
            list(GridMode).index(load_enum_setting(GRID_KEY, GridMode.PIXELS))
        )
        self.grid.currentIndexChanged.connect(self._grid_picked)
        grid_row.addWidget(self.grid)
        self.zero = ZeroBox()
        self.zero.changed.connect(self._zero_changed)
        grid_row.addWidget(self.zero)
        grid_row.addStretch(1)
        side.addLayout(grid_row)
        self.pens = PenGrid()
        self.pens.picked.connect(self._pen_picked)
        self.pens.activated.connect(self._pen_activated)
        side.addWidget(self.pens)
        side.addStretch(1)
        layout.addLayout(side)
        self.sheet.set_grid(self.grid_mode)
        self.sheet.set_zero_brush(self.zero.brush)
        #: A pen's color changed through the color dialog: the window's
        #: follower hears the staging and redraws.
        self._color_change = ColorChange(window, lambda: None)

        self.sheet.pressed.connect(self._pressed)
        self.sheet.dragged.connect(self._dragged)
        self.sheet.released.connect(self._released)
        self.sheet.double_clicked.connect(self._double_clicked)
        self.sheet.pointed.connect(self._pointed)
        self.area.away.connect(self._away)
        self._tool = load_enum_setting(TOOL_KEY, Tool.PENCIL)
        self.rail.set_tool(self._tool)

    def keys(self) -> list[tuple[str, Keys, Callable[[], None]]]:
        """The mode's own keys: the tools, the grid, the flips and the
        clipboard, each saying why where nothing takes paint."""
        act = self._paintable
        return [
            *(
                (spec.label, spec.key, act(lambda tool=spec.tool: self.set_tool(tool)))
                for spec in TOOL_SPECS
            ),
            ("Cycle the Grid", "G", self.cycle_grid),
            ("Flip Horizontally", "H", act(lambda: self.tools.flip_horizontal())),
            ("Flip Vertically", "V", act(lambda: self.tools.flip_vertical())),
            ("Rotate Right", "C", act(lambda: self.tools.rotate_right())),
            ("Rotate Left", "X", act(lambda: self.tools.rotate_left())),
            ("Cut", QKeySequence.StandardKey.Cut, act(self.cut)),
            ("Copy", QKeySequence.StandardKey.Copy, act(self.copy)),
            ("Paste", QKeySequence.StandardKey.Paste, act(self.paste)),
            ("Delete", ["Delete", "Backspace"], act(lambda: self.tools.delete())),
            (
                "Select All",
                QKeySequence.StandardKey.SelectAll,
                act(lambda: self.tools.select_all()),
            ),
        ]

    def _paintable(self, act: Callable[[], None]) -> Callable[[], None]:
        """``act`` where the canvas takes paint; else why not, said."""

        def run() -> None:
            if self._inert:
                self._window.say(self._inert)
            elif self.tools is not None:
                act()

        return run

    # -- the document ----------------------------------------------------------

    @property
    def file(self) -> GraphicsFile | None:
        """The file open, while the document is a file's picture."""
        return None if self.document is None else self.document.file

    def start(
        self,
        document: PixelDocument,
        surface: PixelSurface,
        clock: Clock | None = None,
        place: int | None = None,
    ) -> None:
        """Edit ``document``, read as ``surface``, with a history of its own
        ticked by ``clock``, its steps made at ``place``."""
        self.document = document
        self._base = surface
        self._pen_row = 0
        self._held_seen = self.held_now()
        pen = 1 if self.tools is None else self.tools.pen
        self.tools = Tools(surface, document.cell, self.draw, self._window.say, clock)
        self.tools.tool = self._tool
        self.tools.pen = min(pen, surface.colors - 1)
        self.tools.place = place
        self._inert = ""
        self.pages.setCurrentWidget(self.area)

    def close(self) -> None:
        """Edit nothing."""
        self.document = self.tools = self._base = None
        self._held_seen = ()
        self.sheet.clear()

    def follow(self, picked: LayerArea, heading: str, place: int) -> None:
        """A tilemap session's layer read again as ``picked``: the document
        read again (:meth:`AreaDocument.read_again`) and, where its cells
        moved, the surface, its base and every page of the history laid out
        anew over them, the tiles not held read as the workspace reads them
        (:func:`~shiny_egg.layer_area.new_tiles`). :class:`GraphicsError`
        for a file that cannot be read."""
        old = self.document.picked
        document = self.document.read_again(picked, heading)
        if (picked.columns, picked.cells, picked.colors) != (
            old.columns,
            old.cells,
            old.colors,
        ):
            workspace = self._window.workspace
            extra = new_tiles(
                document.keys,
                self._base.tiles,
                lambda file: graphics.picture(workspace, file),
            )

            def change(surface: PixelSurface) -> PixelSurface:
                return surface.rearranged(
                    picked.columns, picked.rows, picked.cells, picked.colors, extra
                )

            self._base = change(self._base)
            self.tools.rearrange(change, place)
        self.tools.place = place
        self.document = document
        self._held_seen = self.held_now()
        self._inert = ""
        self.pages.setCurrentWidget(self.area)

    def show_still(self, image: QImage, cell: tuple[int, int], why: str) -> None:
        """``image`` on the canvas, as Tiles shows it there, taking no
        paint: ``why`` is said for a press or a key."""
        self._inert = why
        self.sheet.set_sheet(image, None, cell)
        self.sheet.set_locked(())
        self.sheet.set_marquee(None)
        self.sheet.set_preview(None)
        self.pages.setCurrentWidget(self.area)

    def show_message(self, text: str) -> None:
        """``text`` in the canvas's place, taking no paint."""
        self._inert = text
        self.sheet.clear()
        self.message.setText(text)
        self.pages.setCurrentWidget(self.message)

    # -- the colors ------------------------------------------------------------

    def choose_colors(self) -> None:
        """The rows the picture is drawn under -- a file's chosen in the
        picker, an area's its layer's -- and the picture and the pens drawn
        under them."""
        window = self._window
        document = self.document
        self.drawn = document.rows(
            window.level_current, window.colors.blob, self._picked_row
        )
        self._pen_row = min(self._pen_row, len(self.drawn) - 1)
        self.pens.set_pens(self.drawn, document.colors)
        self.draw()

    def _picked_row(self, file: GraphicsFile) -> PaletteRow:
        """The rows on offer for ``file``, the window's picker filled with
        them, and the one chosen."""
        window = self._window
        current = window.level_current
        level_shown = current_colors(current) is not None
        used = self._usage(file, current.level) if level_shown else NO_USAGE
        self.rows = rows_for(file, window.colors, current)
        choice = row_choice(file, self.rows, self.chosen, level_shown, used)
        fill_palette_picker(
            window.palette_box,
            self.rows,
            choice.automatic,
            self.chosen,
            True,
            choice.used,
        )
        return choice.row

    def picked(self, chosen: str) -> None:
        """The window's picker chose the entry ``chosen`` for the file."""
        self.chosen = chosen
        self.choose_colors()

    @property
    def row(self) -> PaletteRow:
        """The row the pen was picked from: a file's chosen row."""
        return self.drawn[self._pen_row]

    @property
    def colors(self) -> tuple[Color, ...]:
        """The pens' colors: :attr:`row`'s, as many as a pixel holds."""
        return cut(self.row.colors, self.document.colors)

    # -- showing ---------------------------------------------------------------

    def draw(self) -> None:
        """Put the picture as the tools show it on the sheet, with its marks,
        and the controls following."""
        tools = self.tools
        if self._inert:
            self.rail.set_tool(tools.tool if tools is not None else self._tool)
            self._window.sync_actions()
            return
        shown = tools.shown()
        width, height = shown.width, shown.height
        zero = (
            None
            if self.zero.brush is None
            else zero_region(shown.pixels, width, height)
        )
        pixels, table = self.document.image(shown, self.drawn)
        self.sheet.set_sheet(
            indexed_to_image(pixels, width, height, table), zero, self.document.cell
        )
        self.sheet.set_locked(self.document.locked(shown))
        self.sheet.set_marquee(tools.held)
        self.sheet.set_preview(self._preview(shown))
        self.rail.set_tool(tools.tool)
        self.pens.select(self._pen_row * self.document.colors + tools.pen)
        self._window.sync_actions()

    def _preview(self, shown: PixelSurface) -> QColor | None:
        """The color a painting tool lands under the pointer: the pen's
        index in the row the pixel there is drawn in, the pen's own row
        with the pointer off the picture."""
        tools = self.tools
        if SPEC_BY_TOOL[tools.tool].gesture not in PAINTING:
            return None
        row = self._pen_row
        if self._pointer is not None and shown.contains(*self._pointer):
            row = self.document.row_at(shown, *self._pointer)
        return QColor(*cut(self.drawn[row].colors, self.document.colors)[tools.pen])

    def bring_into_view(self, world: int) -> None:
        """Scroll the level icons' row of ``world`` into view."""
        top, tall = (world - 1) * BLOCKS * TILE_SIDE, self.document.cell[1]
        scale = self.sheet.magnification
        first, span = scale.span(top, tall)
        ratio = scale.ratio
        self.area.ensureVisible(
            0, int((first + span / 2) / ratio), 0, int(span / ratio / 2) + 8
        )

    def _zero_changed(self) -> None:
        self.sheet.set_zero_brush(self.zero.brush)
        if self.tools is not None:
            self.draw()

    @property
    def grid_mode(self) -> GridMode:
        return self.grid.currentData()

    def cycle_grid(self) -> None:
        """G: none, tiles, pixels, and round again."""
        self.grid.setCurrentIndex(list(GridMode).index(self.grid_mode.next()))

    def _grid_picked(self) -> None:
        save_enum_setting(GRID_KEY, self.grid_mode)
        self.sheet.set_grid(self.grid_mode)

    # -- the pen and the tool --------------------------------------------------

    def set_tool(self, tool: Tool) -> None:
        self._remember(tool)
        if self.tools is not None:
            self.tools.set_tool(tool)

    def _remember(self, tool: Tool) -> None:
        """``tool`` is the one a window opens with next, this one included."""
        self._tool = tool
        save_enum_setting(TOOL_KEY, tool)

    def _pen_picked(self, index: int) -> None:
        """A swatch picked: the pen its index in its row, the row the one
        the pen is shown in."""
        if index < 0 or self.tools is None:
            return
        row, pen = divmod(index, self.document.colors)
        if (row, pen) != (self._pen_row, self.tools.pen):
            self._pen_row = row
            self.tools.set_pen(pen)

    def _pen_activated(self, index: int) -> None:
        """A pen double-clicked: its color changed in the game's palette,
        or why it cannot be."""
        swatch = self.pens.swatches[index]
        if swatch.offset is None:
            row, pen = divmod(index, self.document.colors)
            self._window.say(
                NO_SOURCE.format(
                    index=pen, hex=self._hex(row, pen), row=self.drawn[row].name
                )
            )
            return
        self._color_change.start(self._window.workspace, swatch.offset, swatch.word)

    def _eyedrop(self, x: int, y: int) -> None:
        """Take the index under ``(x, y)``, in the row it is drawn in, and
        say its color."""
        shown = self.tools.shown()
        self._pen_row = self.document.row_at(shown, x, y)
        self.tools.eyedrop(x, y)
        pen = self.tools.pen
        self._window.say(f"Picked color {pen} {self._hex(self._pen_row, pen)}.")

    def _hex(self, row: int, index: int) -> str:
        """Color ``index`` of the drawn row ``row`` as ``#rrggbb``."""
        return drawn_hex(self.drawn[row], self.document.colors, index)

    # -- the mouse -------------------------------------------------------------

    def _pressed(self, x: int, y: int, button: Qt.MouseButton) -> None:
        if self._inert:
            self._window.say(self._inert)
        elif (
            button == Qt.MouseButton.RightButton
            or SPEC_BY_TOOL[self.tools.tool].gesture is Gesture.SAMPLE
        ):
            self._eyedrop(x, y)
        else:
            self.tools.press(x, y)
            if SPEC_BY_TOOL[self.tools.tool].gesture in PAINTING:
                self._say_other_row(x, y)

    def _say_other_row(self, x: int, y: int) -> None:
        """Paint on ``(x, y)`` lands in the row its tile is drawn in: said
        where that is not the pen's."""
        row = self.document.row_at(self.tools.shown(), x, y)
        if row == self._pen_row or any(
            rect.contains(x, y) for rect in self.sheet.locked
        ):
            return
        self._window.say(
            OTHER_ROW.format(
                index=self.tools.pen,
                hex=self._hex(row, self.tools.pen),
                tile=self.drawn[row].name,
                picked=self.row.name,
            )
        )

    def _dragged(self, x: int, y: int) -> None:
        if self._inert:
            return
        square = bool(
            QGuiApplication.queryKeyboardModifiers() & Qt.KeyboardModifier.ShiftModifier
        )
        self.tools.drag(x, y, square)
        if SPEC_BY_TOOL[self.tools.tool].gesture in (Gesture.FREEHAND, Gesture.SHAPE):
            self._say_other_row(x, y)

    def _released(self, x: int, y: int) -> None:
        if not self._inert:
            self.tools.release(x, y)

    def _double_clicked(self, x: int, y: int) -> None:
        """With Select, the whole cell; with any other tool, a second
        press."""
        if not self._inert and self.tools.tool is Tool.SELECT:
            self.tools.double_click(x, y)
        else:
            self._pressed(x, y, Qt.MouseButton.LeftButton)

    def _away(self, button: Qt.MouseButton) -> None:
        """A left press beside the picture drops the selection."""
        if button == Qt.MouseButton.LeftButton and not self._inert and self.tools:
            self.tools.select(None)

    def _pointed(self, x: int, y: int) -> None:
        line = self._window.line
        self._pointer = None if x < 0 else (x, y)
        if x < 0 or self._inert:
            line.setText("")
        else:
            line.setText(self.document.describe(self.tools.shown(), x, y, self.drawn))
        if self.tools is not None and not self._inert:
            self.sheet.set_preview(self._preview(self.tools.shown()))

    # -- the clipboard ---------------------------------------------------------

    def copy(self) -> None:
        """The selection's indices, and its picture as the canvas shows it,
        pixels in the air included, to the clipboard."""
        region = self.tools.selected_region()
        if region is None:
            return
        picture, table = self.document.picture(
            self.tools.shown(), self.tools.held, self.drawn
        )
        pixel_clipboard.put(region, picture, table)
        self._window.say(f"Copied {region.width}x{region.height} pixels.")

    def cut(self) -> None:
        self.copy()
        self.tools.delete()

    def paste(self) -> None:
        region = pixel_clipboard.taken(self.colors, self.document.color_0_drawn)
        say = self._window.say
        if region is None:
            say(EMPTY_CLIPBOARD)
            return
        highest = max(region.pixels, default=0)
        document = self.document
        if highest >= document.colors:
            say(
                TOO_MANY_COLORS.format(
                    index=highest, name=document.name, colors=document.colors
                )
            )
            return
        self.tools.paste(region, self.sheet.pixel_at(self.area.middle(), clamp=True))
        self._remember(Tool.SELECT)

    # -- saving and leaving ------------------------------------------------------

    @property
    def unsaved(self) -> bool:
        """The picture, pixels in the air landed, differs from its base."""
        if self.tools is None:
            return False
        return self.tools.shown(self.tools.surface) != self._base

    def changed_names(self) -> list[str]:
        """How the question names what is unsaved: the files a character
        changed in, for an area; the document, for a file or the icons."""
        document = self.document
        if isinstance(document, AreaDocument):
            changed = changed_characters(self.tools.surface, self._base)
            return [file.name for file in sorted(changed, key=lambda f: f.name)]
        return [document.name]

    def saving(self) -> tuple:
        """The overlay paths a Save writes."""
        return self.document.saving(self.tools.surface, self._base)

    def stage(self) -> None:
        """Stage the document as a Save does, under the rows drawn."""
        self.document.stage(
            self._window.workspace, self.tools.surface, self._base, list(self.drawn)
        )

    def saved(self) -> None:
        """The surface was written: it is the base."""
        self._base = self.tools.surface
        self._held_seen = self.held_now()
        self._window.sync_actions()

    def painted(self) -> dict[GraphicsFile, bytes]:
        """Each file an unsaved paint changed, as its whole picture with the
        paint in it, pixels in the air left out: what the tiles draw."""
        workspace = self._window.workspace
        return painted_pictures(
            self.tools.surface,
            self._base,
            lambda file: graphics.picture(workspace, file),
        )

    def save(self) -> bool:
        """A picture alone's Save, any pixels in the air landed first: the
        document staged under the rows drawn and written. ``False``, having
        said why in a box, when it could not be: the workspace's pending
        changes to its files are as they were, and it stays unsaved."""
        self.tools.land()
        if not self.unsaved:
            return True
        name = self.document.name
        if not self._window.save_staged(self.saving(), self.stage, name):
            return False
        self.saved()
        self._window.say(f"Saved {name}.")
        return True

    def settle(self) -> bool:
        """A picture alone's question: any pixels in the air landed, then
        unsaved edits asked about. ``True`` to go on: nothing unsaved, saved,
        or discarded; ``False`` on Cancel or a save that failed."""
        if self.tools is None:
            return True
        self.tools.land()
        if not self.unsaved:
            return True
        answer = self._window.ask_to_save(
            f"{self.document.name} has unsaved edits.",
            "Discarding them keeps the picture as saved in the project.",
        )
        if answer is Choice.CANCEL:
            return False
        if answer is Choice.SAVE:
            return self.save()
        self.discard()
        return True

    def discard(self) -> None:
        """The base read back, its history started over."""
        self.tools.reset(self._base, self.document.cell)
        self.draw()

    def held_now(self) -> tuple:
        """The workspace's pending changes to the document's files: whether
        each path is held, and its bytes."""
        changes = self._window.workspace.view().changes
        return tuple(
            (path in changes, changes.get(path)) for path in self.document.paths()
        )

    def heard(self) -> None:
        """The workspace changed: the document is compared where its
        pending changes moved, and not by the window's own Save."""
        if self.document is None or self._window.saving:
            return
        if self.held_now() != self._held_seen:
            self.look_underneath()

    def look_underneath(self) -> None:
        """Compare the surface as the workspace reads it with the base: one
        that differs is read again with its history started over where
        nothing is unsaved, and otherwise becomes the base under the edits
        kept; one that cannot be read is said and this one kept."""
        if self.document is None or self._window.saving:
            return
        document, say = self.document, self._window.say
        self._held_seen = self.held_now()
        try:
            surface = document.read(self._window.workspace)
        except GraphicsError as error:
            reason = str(error).split(": ", 1)[-1]
            say(CHANGED_UNREADABLE.format(name=document.name, reason=reason))
            return
        if surface == self._base:
            return
        if self.unsaved:
            self._base = surface
            self._window.sync_actions()
            say(CHANGED_KEPT.format(name=document.name))
            return
        self._base = surface
        self.tools.reset(surface, document.cell)
        self.draw()
        say(CHANGED_READ.format(name=document.name))

    def escape(self) -> None:
        """Escape lands a float, then chooses Select, then drops the
        selection."""
        if self.tools is not None and not self._inert:
            self.tools.escape()
            if self.tools.tool is not self._tool:
                self._remember(self.tools.tool)
