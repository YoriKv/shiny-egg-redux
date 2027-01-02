"""Import Image… in the Tilemap Editor: a picture from a file or the
clipboard made a box of tiles of the layer on view, writing the cells they
draw, tested before anything changes.

What it shares with the level's is
:class:`~shiny_egg.ui.image_import_base.PictureImportDialog`.
:class:`TilemapImportDialog` reads the layer once as it opens
(:meth:`~shiny_egg.ui.tilemap_session.TilemapSession.import_target`), and
off the UI thread the cells every other tilemap draws
(:meth:`~shiny_egg.ui.tilemap_session.TilemapSession.others_reading`), which
the test waits for. The settings are the picture's place and size in the
layer's tiles, the palette rows it may use, the colors matched or made, the
engine's Edge colors, Dither and Detail, the priority bit and which cells it
may overwrite (:class:`~shiny_egg.image_import_tilemap.Overwrite`). The test
runs the engine in an interpreter of its own
(:class:`~shiny_egg.image_import_converter.Converter`) off the UI thread,
and rules on its result in this process
(:func:`~shiny_egg.image_import_tilemap.plan`). Import hands the plan to the
window as one step of its own history
(:meth:`~shiny_egg.ui.editor_window.EditorWindow.import_tiles`) and a made
palette's colors to the project's, then closes.

``docs/editor/image-import.md`` "The tilemap dialog" is the design.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import image_import_tilemap as model
from shiny_egg import palettes
from shiny_egg.graphics import GraphicsError
from shiny_egg.image_import import (
    Alignment,
    EdgeColors,
    LayerSpec,
    Picture,
    Result,
    Row,
    Settings,
)
from shiny_egg.image_import_tilemap import COLORS_LABEL, LABEL, Overwrite, Plan, Target
from shiny_egg.layer_area import LAYOUTS
from shiny_egg.raster import rgb
from shiny_egg.tilemap_tools import Box
from shiny_egg.tiles import PRIORITY
from shiny_egg.ui.image_import_base import CUSTOM, ORIGINAL, PictureImportDialog
from shiny_egg.ui.image_import_parts import (
    COLORS_TIP,
    MAKE_PALETTE,
    choice_box,
    image_of,
    limit_line,
    verdict_of,
    within_limit,
)
from shiny_egg.ui.image_import_preview import preview_image
from shiny_egg.ui.messages import push_button
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.render import backdrop, raster_to_image

if TYPE_CHECKING:
    from shiny_egg.ui.editor_window import EditorWindow

#: The size choices, in the combo's order; Fit the selection only with one.
FIT_TILEMAP = "Fit the tilemap"
FIT_SELECTION = "Fit the selection"
SIZES = (ORIGINAL, FIT_TILEMAP, CUSTOM)
SIZES_WITH_SELECTION = (ORIGINAL, FIT_TILEMAP, FIT_SELECTION, CUSTOM)
SIZE_TIP = (
    "The picture's size on the layer:\n"
    "• Fit the tilemap: as large as the tilemap holds, keeping its shape\n"
    "• Fit the selection: fills the selected tiles"
)
LEFT_TIP = (
    "How many tiles the picture sits from the layer's left edge.\n"
    "Typing a number turns the alignment off."
)
TOP_TIP = (
    "How many tiles the picture sits from the layer's top edge.\n"
    "Typing a number turns the alignment off."
)
ROWS_TIP = "The palette rows the picture's tiles may be drawn in."
MATCH_COLORS = "Match the tilemap's colors"
MATCH_TIP = (
    "Use the colors the checked palette rows have now.\nNo color of the game changes."
)
MAKE_TIP = (
    "Make the checked palette rows' colors from the picture.\n"
    "• Everything drawn with those rows changes too\n"
    "• To undo it, use Edit > Undo in the main window, not this window's Undo"
)
PRIORITY_TIP = "Draw the picture in front of the screen's other layers."
OVERWRITE_TIP = "Which cells the picture may replace."
NOT_CHECKED = (
    "\nNot checked: sprites, level tiles and screens the game builds as it runs. "
    "They may still draw these cells."
)


class OverwriteChoice(NamedTuple):
    """An Overwrite choice: its text, the :class:`Overwrite`, its tooltip."""

    text: str
    overwrite: Overwrite
    tip: str


#: The Overwrite choices, safest first, in the combo's order.
OVERWRITE_CHOICES = (
    OverwriteChoice(
        "Only this area's own and blank ones",
        Overwrite.AREA_AND_BLANK,
        "Replace only cells that nothing but the tiles under the picture draws, "
        "and blank cells no tilemap draws." + NOT_CHECKED,
    ),
    OverwriteChoice(
        "Any no tilemap uses",
        Overwrite.UNUSED,
        "Replace any cell no tilemap draws outside the picture's area, blank or "
        "not." + NOT_CHECKED,
    ),
    OverwriteChoice(
        "Any this tilemap does not use elsewhere",
        Overwrite.THIS_TILEMAP,
        "Replace any cell this tilemap does not draw outside the picture's "
        "area.\nOther tilemaps that draw it then show the picture there; Result "
        "names them.",
    ),
)
NO_CLIPBOARD = "The clipboard holds no picture."
CLIPBOARD = "Clipboard"
REFUSED = "The picture could not be imported."
#: What testing may be refused with, as a message.
REFUSALS = (GraphicsError, OSError)
#: The dialog's size to begin with, in pixels.
WINDOW_SIZE = (900, 640)
#: A palette row's swatch, each color this many pixels square.
SWATCH = 8


class _Asked(NamedTuple):
    """What one test was asked with."""

    box: Box
    spec: LayerSpec
    picture: Picture
    rows: tuple[Row, ...]
    settings: Settings
    reserved: frozenset[int]
    overwrite: Overwrite
    values: frozenset[int]
    make: bool


class TilemapImportDialog(PictureImportDialog):
    """Import Image into the layer ``window``'s session has on view, which
    takes one (:meth:`~shiny_egg.ui.tilemap_session.TilemapSession.import_ready`).
    Accepted once imported."""

    left_tip = LEFT_TIP
    top_tip = TOP_TIP
    size_tip = SIZE_TIP
    refusals = REFUSALS
    tested: Plan | None

    def __init__(self, window: EditorWindow) -> None:
        session = window.session
        picture = session.pictures[session.view]
        slot = picture.slot
        read = session.import_target()
        selection = window.tiles.tools.selection
        super().__init__(
            window,
            f"BG{slot.layer}, {slot.file.name}",
            SIZES if selection is None else SIZES_WITH_SELECTION,
            read.side,
        )
        self._window = window
        self._picture = picture
        self.selection: Box | None = selection
        #: The layer as read now, and with what other tilemaps draw once
        #: that lands.
        self._read: Target = read
        self.target: Target | None = None
        #: The whole layer, as the alignment places a picture on it.
        self.spec = LayerSpec(
            read.name,
            *read.size,
            LAYOUTS[read.depth * 8],
            2**read.depth - 1,
            ((0, model.TILES),),
            read.side,
        )
        self._others = Reader(self)
        self._limit_fields()
        corner = (0, 0) if selection is None else selection.corner
        self.left.setValue(corner[0])
        self.top.setValue(corner[1])
        self.align.set_alignment(Alignment.TOP_LEFT if selection is None else None)
        self.rows: dict[int, QCheckBox] = {}
        rows = QWidget()
        rows_grid = QGridLayout(rows)
        rows_grid.setContentsMargins(0, 0, 0, 0)
        for value in range(8):
            box = QCheckBox(str(value))
            box.setChecked(True)
            box.setToolTip(ROWS_TIP)
            box.setIcon(self._swatch(value))
            box.setIconSize(self._swatch_size())
            rows_grid.addWidget(box, value // 4, value % 4)
            self.rows[value] = box
        self.colors = choice_box(
            ((MATCH_COLORS, False, MATCH_TIP), (MAKE_PALETTE, True, MAKE_TIP)),
            COLORS_TIP,
        )
        self.front = self._check("Priority", PRIORITY_TIP)
        self.front.setChecked(bool(picture.word(corner) & PRIORITY))
        self.overwrite = choice_box(OVERWRITE_CHOICES, OVERWRITE_TIP)
        self._add_place_rows()
        form = self.form
        form.addRow("Palette rows", rows)
        form.addRow("Colors", self.colors)
        self._add_drawing_rows()
        form.addRow("", self.front)
        form.addRow("Overwrite", self.overwrite)

        upper = QHBoxLayout()
        upper.addLayout(form)
        upper.addLayout(self._pictures(), 1)
        self.status = QGroupBox("Result")
        QVBoxLayout(self.status).addWidget(self.verdict)
        column = QVBoxLayout(self)
        column.addLayout(
            self._source_row(
                "Picture",
                push_button("&Choose File...", self._choose),
                push_button("&Paste from Clipboard", self.paste),
            )
        )
        column.addWidget(self.read_note)
        column.addLayout(upper)
        column.addWidget(self.status, 1)
        column.addWidget(self.buttons)
        self.resize(*WINDOW_SIZE)

        self.colors.currentIndexChanged.connect(self._colors_changed)
        self.overwrite.currentIndexChanged.connect(self._changed)
        for check in (*self.rows.values(), self.front):
            check.toggled.connect(self._changed)
        self._start()
        self._others.ask(session.others_reading(), self._others_landed, self._untested)

    def _swatch_size(self) -> QSize:
        return QSize(self._read.row_colors * SWATCH, SWATCH)

    def _swatch(self, value: int) -> QIcon:
        """Palette row ``value``'s colors, a square each, as the layer's
        CGRAM holds them."""
        read = self._read
        pixmap = QPixmap(read.row_colors * SWATCH, SWATCH)
        painter = QPainter(pixmap)
        start = read.first + value * read.row_colors
        for index in range(read.row_colors):
            at = 2 * (start + index)
            word = int.from_bytes(read.cgram[at : at + 2], "little")
            painter.fillRect(index * SWATCH, 0, SWATCH, SWATCH, QColor(*rgb(word)))
        painter.end()
        return QIcon(pixmap)

    @property
    def testing(self) -> bool:
        """A test is waiting to start or has not landed yet, or what the other
        tilemaps draw is not read yet."""
        return super().testing or self.target is None

    # -- the picture -----------------------------------------------------------

    def paste(self) -> None:
        """The clipboard's picture, read as a file's is; with none, said."""
        image = QGuiApplication.clipboard().image()
        if image.isNull():
            self._say([*self._said, (NO_CLIPBOARD, False)])
            return
        self._take(*within_limit(image), CLIPBOARD)

    # -- the settings ------------------------------------------------------------

    def _opening_choice(self, fits: bool) -> str:
        if self.selection is not None:
            return FIT_SELECTION
        return ORIGINAL if fits else FIT_TILEMAP

    def _fitted(self, chosen: str) -> tuple[int, int]:
        if chosen == FIT_TILEMAP:
            return self._largest()
        side = self.spec.cell
        return self.selection.width * side, self.selection.height * side

    def _colors_changed(self) -> None:
        self.edge.setEnabled(self.making)
        self._changed()

    @property
    def making(self) -> bool:
        """Colors makes a palette from the picture."""
        return self.colors.currentData()

    def values(self) -> frozenset[int]:
        """The palette rows checked."""
        return frozenset(value for value, box in self.rows.items() if box.isChecked())

    def box(self) -> Box:
        """The tiles the picture covers."""
        return model.box(
            self._read, self.picture_size(), self.left.value(), self.top.value()
        )

    def _show_empty(self) -> None:
        self.layer_view.show_placed(
            raster_to_image(self._picture.raster),
            None,
            backdrop(self._picture.cgram),
            self.spec.cell,
        )

    def _show_placed(self, size: tuple[int, int]) -> None:
        box = self.box()
        self.layer_view.show_placed(
            self._replaced(
                box,
                preview_image(
                    self._source_image, model.spec(self._read, box), Settings(), size
                ),
            ),
            self._ring(size),
            backdrop(self._picture.cgram),
            self.spec.cell,
        )

    def _replaced(self, box: Box, tiles: QImage) -> QImage:
        """The layer as drawn now, ``box``'s tiles replaced by ``tiles``."""
        side = self.spec.cell
        image = raster_to_image(self._picture.raster).copy()
        painter = QPainter(image)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.drawImage(box.left * side, box.top * side, tiles)
        painter.end()
        return image

    # -- testing -----------------------------------------------------------------

    def _others_landed(self, others: dict) -> None:
        self.target = replace(self._read, others=others)
        if self.picture is not None:
            self.test_now()

    def _ask(self) -> None:
        """Rule on the colors, then run the engine off the UI thread; with
        the other tilemaps not read yet, wait for them."""
        target = self.target
        if target is None:
            return
        values, make = self.values(), self.making
        colors = model.colors_limit(target, values, make)
        if not colors.passed:
            self._say([limit_line(colors)])
            return
        box = self.box()
        size = self.picture_size()
        overwrite = self.overwrite.currentData()
        asked = _Asked(
            box,
            model.spec(target, box),
            self.picture,
            model.rows(target, values, make),
            model.settings(
                size,
                self.front.isChecked(),
                dither=self.dither.currentData(),
                make_palette=make,
                detail=self.detail.value(),
                fit=self.fit.isChecked(),
                edge_colors=self.edge.currentData() if make else EdgeColors.OFF,
            ),
            model.reserved(target, box, overwrite),
            overwrite,
            values,
            make,
        )
        self._reader.ask(
            lambda: self.engine(
                asked.picture, asked.spec, asked.rows, asked.settings, asked.reserved
            ),
            lambda answer: self._converted(asked, *answer),
            self._untested,
        )

    def _converted(self, asked: _Asked, result: Result, drawn: Picture) -> None:
        """The plan made from ``result``, the layer shown with the box drawn
        as the engine drew it, and the verdict."""
        found = model.plan(
            self.target, asked.box, result, asked.overwrite, asked.values, asked.make
        )
        self.tested = found
        self.layer_view.show_drawn(
            self._replaced(asked.box, image_of(drawn)),
            backdrop(self._picture.cgram),
            self.spec.cell,
        )
        self._say(verdict_of(found))
        self.import_button.setEnabled(found.passed)

    # -- importing -----------------------------------------------------------------

    def import_picture(self) -> None:
        """Hand the tested plan to the window as one step, its made colors
        to the project as one, and close; a refusal is said and the dialog
        stays."""
        found, window = self.tested, self._window
        if not window.import_tiles(found.data, found.tiles, LABEL):
            self._warn(REFUSED, window.said.text())
            return
        if found.colors:
            palettes.edit(window.workspace, found.colors, COLORS_LABEL)
        self.accept()

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        self._others.close()
        super().done(result)
