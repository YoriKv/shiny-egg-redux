"""Import Image… in the Tilemap Editor: a picture from a file or the
clipboard made a box of tiles of the layer on view, writing the cells they
draw, tested before anything changes.

:class:`TilemapImportDialog` reads the layer once as it opens
(:meth:`~shiny_egg.ui.tilemap_session.TilemapSession.import_target`), and
off the UI thread the cells every other tilemap draws
(:meth:`~shiny_egg.ui.tilemap_session.TilemapSession.others_reading`), which
the test waits for. The settings are the picture's place and size in the
layer's tiles, the palette rows it may use, the colors matched or made, the
engine's Edge colors, Dither and Detail, the priority bit and which cells it
may overwrite (:class:`~shiny_egg.image_import_tilemap.Overwrite`). The test
runs the engine in the dialog's child process
(:class:`~shiny_egg.image_import_child.Converter`) off the UI thread,
started again :data:`~shiny_egg.ui.image_import_parts.DEBOUNCE_MS` after a
setting last changed, and rules on its result in this process
(:func:`~shiny_egg.image_import_tilemap.plan`). Import hands the plan to the
window as one step of its own history
(:meth:`~shiny_egg.ui.editor_window.EditorWindow.import_tiles`) and a made
palette's colors to the project's, then closes.

``docs/editor/image-import.md`` "The tilemap dialog" is the design.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, palettes
from shiny_egg import image_import_tilemap as model
from shiny_egg.graphics import GraphicsError
from shiny_egg.image_import import (
    Alignment,
    EdgeColors,
    LayerSpec,
    Picture,
    Result,
    Row,
    Settings,
    aligned,
)
from shiny_egg.image_import_child import Converter
from shiny_egg.image_import_tilemap import COLORS_LABEL, LABEL, Overwrite, Plan, Target
from shiny_egg.layer_area import LAYOUTS
from shiny_egg.raster import rgb
from shiny_egg.tilemap_tools import Box
from shiny_egg.tiles import PRIORITY
from shiny_egg.ui.image_import_parts import (
    DEBOUNCE_MS,
    DITHER_CHOICES,
    DITHER_TIP,
    EDGE_CHOICES,
    EDGE_TIP,
    FIT_TIP,
    HEIGHT_TIP,
    KEEP_TIP,
    NO_PICTURE,
    SOURCE_TIP,
    TESTING,
    TITLE,
    UNTESTED,
    WIDTH_TIP,
    DetailRow,
    PictureBox,
    UnreadPicture,
    choice_box,
    choose_picture,
    detail_tip,
    image_of,
    largest,
    limit_line,
    picture_of,
    read_picture,
    remember_folder,
    shrunk_note,
    status_label,
    verdict_html,
    within_limit,
)
from shiny_egg.ui.image_import_preview import AlignGrid, LayerView, preview_image
from shiny_egg.ui.messages import failure_text, note, push_button, warn
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.render import backdrop, raster_to_image

if TYPE_CHECKING:
    from shiny_egg.ui.editor_window import EditorWindow

#: The size choices, in the combo's order; Fit the selection only with one.
ORIGINAL = "Original"
FIT_TILEMAP = "Fit the tilemap"
FIT_SELECTION = "Fit the selection"
CUSTOM = "Custom"
SIZE_TIP = (
    "The picture's size on the layer: as it is, the largest the tilemap "
    "holds with its shape kept, filling the tiles selected, or a size you type."
)
LEFT_TIP = (
    "How many tiles from the layer's left edge the picture's left edge sits. "
    "Typing it leaves the alignment."
)
TOP_TIP = (
    "How many tiles from the layer's top edge the picture's top sits. Typing "
    "it leaves the alignment."
)
ROWS_TIP = "The palette rows the picture's tiles may be drawn in."
MATCH_COLORS = "Match the tilemap's colors"
MAKE_PALETTE = "Make a palette from the picture"
COLORS_TIP = "Where the picture's colors come from."
MATCH_TIP = (
    "Draw the picture with the colors the checked palette rows have now, "
    "each pixel the nearest of them. No color of the game changes."
)
MAKE_TIP = (
    "Choose the checked palette rows' colors from the picture. The colors "
    "change in the project, for everything drawn with those rows, and the "
    "main window's Edit > Undo takes them back, not this window's Undo."
)
PRIORITY_TIP = (
    "Set the priority bit of every tile the picture is drawn with, which "
    "draws it in front of what the screen's other layers draw over it."
)
OVERWRITE_TIP = "Which cells the picture's tiles may be drawn with, written over."
NOT_CHECKED = (
    " Sprites, level tiles and screens the game builds as it runs are not "
    "checked, and may still draw them."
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
        "Write only cells the tiles under the picture draw and no other tilemap "
        "does, and blank cells no tilemap draws." + NOT_CHECKED,
    ),
    OverwriteChoice(
        "Any no tilemap uses",
        Overwrite.UNUSED,
        "Write any cell no tilemap draws outside the picture's tiles, blank or "
        "not." + NOT_CHECKED,
    ),
    OverwriteChoice(
        "Any this tilemap does not use elsewhere",
        Overwrite.THIS_TILEMAP,
        "Write any cell this tilemap does not draw outside the picture's "
        "tiles, even one another tilemap draws: that tilemap then shows the "
        "picture's pixels there. The verdict names them.",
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


class TilemapImportDialog(QDialog):
    """Import Image into the layer ``window``'s session has on view, which
    takes one (:meth:`~shiny_egg.ui.tilemap_session.TilemapSession.import_ready`).
    Accepted once imported."""

    def __init__(self, window: EditorWindow) -> None:
        super().__init__(window)
        self._window = window
        session = window.session
        self._picture = picture = session.pictures[session.view]
        slot = picture.slot
        self.setWindowTitle(f"{APP_NAME} - {TITLE} - BG{slot.layer}, {slot.file.name}")
        #: The layer as read now, and with what other tilemaps draw once
        #: that lands.
        self._read: Target = session.import_target({})
        self.target: Target | None = None
        side = self._read.side
        wide, tall = self._read.size
        #: The whole layer, as the alignment places a picture on it.
        self.layer_spec = LayerSpec(
            self._read.name,
            wide,
            tall,
            LAYOUTS[self._read.depth * 8],
            2**self._read.depth - 1,
            ((0, model.TILES),),
            side,
        )
        self._reader = Reader(self)
        self._others = Reader(self)
        self._converter = Converter()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DEBOUNCE_MS)
        self._timer.timeout.connect(self._test)
        self.picture: Picture | None = None
        self.tested: Plan | None = None
        self._syncing = False
        self._source_image = QImage()
        self._said: list[tuple[str, bool | None]] = []
        selection = window.tiles.tools.selection
        self.selection: Box | None = selection

        self.source = QLineEdit()
        self.source.setReadOnly(True)
        self.source.setPlaceholderText("none")
        picked = QHBoxLayout()
        picked.addWidget(QLabel("Picture"))
        picked.addWidget(self.source, 1)
        picked.addWidget(push_button("&Choose File...", self._choose))
        picked.addWidget(push_button("&Paste from Clipboard", self.paste))
        self.read_note = note()
        self.read_note.setVisible(False)

        self.align = AlignGrid()
        self.left = self._spin(LEFT_TIP, 0, wide - 1)
        self.top = self._spin(TOP_TIP, 0, tall - 1)
        corner = (0, 0) if selection is None else selection.corner
        self.left.setValue(corner[0])
        self.top.setValue(corner[1])
        self.align.set_alignment(Alignment.TOP_LEFT if selection is None else None)
        self.size_choice = QComboBox()
        self.size_choice.addItems(
            [ORIGINAL, FIT_TILEMAP]
            + ([FIT_SELECTION] if selection is not None else [])
            + [CUSTOM]
        )
        self.size_choice.setToolTip(SIZE_TIP)
        self.width_spin = self._spin(WIDTH_TIP, 1, self.layer_spec.width)
        self.height_spin = self._spin(HEIGHT_TIP, 1, self.layer_spec.height)
        self.keep = QCheckBox("Keep aspect")
        self.keep.setChecked(True)
        self.keep.setToolTip(KEEP_TIP)
        self.custom = QWidget()
        custom = QHBoxLayout(self.custom)
        custom.setContentsMargins(0, 0, 0, 0)
        custom.addWidget(self.width_spin)
        custom.addWidget(QLabel("x"))
        custom.addWidget(self.height_spin)
        custom.addWidget(self.keep)
        custom.addStretch(1)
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
        self.colors = QComboBox()
        for at, (text, tip) in enumerate(
            ((MATCH_COLORS, MATCH_TIP), (MAKE_PALETTE, MAKE_TIP))
        ):
            self.colors.addItem(text, bool(at))
            self.colors.setItemData(at, tip, Qt.ItemDataRole.ToolTipRole)
        self.colors.setToolTip(COLORS_TIP)
        self.edge = choice_box(EDGE_CHOICES, EDGE_TIP)
        self.edge.setEnabled(False)
        self.dither = choice_box(DITHER_CHOICES, DITHER_TIP)
        detail = DetailRow(detail_tip(side))
        self.detail = detail.slider
        self.fit = QCheckBox("Reduce detail until it fits")
        self.fit.setToolTip(FIT_TIP)
        self.fit.setChecked(True)
        self.front = QCheckBox("Priority")
        self.front.setToolTip(PRIORITY_TIP)
        self.front.setChecked(bool(picture.word(corner) & PRIORITY))
        self.overwrite = choice_box(OVERWRITE_CHOICES, OVERWRITE_TIP)
        self.form = form = QFormLayout()
        form.addRow("Align", self.align)
        form.addRow("Left (tiles)", self.left)
        form.addRow("Top (tiles)", self.top)
        form.addRow("Size", self.size_choice)
        form.addRow("Size (pixels)", self.custom)
        form.addRow("Palette rows", rows)
        form.addRow("Colors", self.colors)
        form.addRow("Edge colors", self.edge)
        form.addRow("Dither", self.dither)
        form.addRow("Detail", detail)
        form.addRow("", self.fit)
        form.addRow("", self.front)
        form.addRow("Overwrite", self.overwrite)

        self.source_box = PictureBox(SOURCE_TIP)
        self.layer_view = LayerView()
        self.canvas = self.layer_view.canvas
        source = QVBoxLayout()
        heading = QLabel("Picture")
        heading.setFixedHeight(self.layer_view.zoom.sizeHint().height())
        source.addWidget(heading)
        source.addWidget(self.source_box, 1)
        pictures = QHBoxLayout()
        pictures.addLayout(source, 1)
        pictures.addWidget(self.layer_view, 1)

        self.verdict = status_label()
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.import_button: QPushButton = self.buttons.addButton(
            "&Import", QDialogButtonBox.ButtonRole.ActionRole
        )
        self.import_button.clicked.connect(self.import_picture)
        self.buttons.rejected.connect(self.reject)
        upper = QHBoxLayout()
        upper.addLayout(form)
        upper.addLayout(pictures, 1)
        self.status = QGroupBox("Result")
        QVBoxLayout(self.status).addWidget(self.verdict)
        column = QVBoxLayout(self)
        column.addLayout(picked)
        column.addWidget(self.read_note)
        column.addLayout(upper)
        column.addWidget(self.status, 1)
        column.addWidget(self.buttons)
        self.resize(*WINDOW_SIZE)

        for box in (self.left, self.top):
            box.valueChanged.connect(self._place_typed)
        self.align.aligned.connect(self._changed)
        self.width_spin.valueChanged.connect(self._width_typed)
        self.height_spin.valueChanged.connect(self._height_typed)
        self.keep.toggled.connect(self._keep_toggled)
        self.size_choice.currentIndexChanged.connect(self._size_changed)
        self.colors.currentIndexChanged.connect(self._colors_changed)
        for combo in (self.edge, self.dither, self.overwrite):
            combo.currentIndexChanged.connect(self._changed)
        for check in (*self.rows.values(), self.fit, self.front):
            check.toggled.connect(self._changed)
        self.detail.valueChanged.connect(self._changed)
        self._show_size()
        self._settle()
        self._say([(NO_PICTURE, None)])
        self.import_button.setEnabled(False)
        self._others.ask(session.others_reading(), self._others_landed, self._untested)

    @staticmethod
    def _spin(tip: str, low: int, high: int) -> QSpinBox:
        box = QSpinBox()
        box.setToolTip(tip)
        box.setRange(low, high)
        return box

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
        """A test is waiting to start or has not landed yet."""
        return self._timer.isActive() or self._reader.reading or self.target is None

    # -- the picture -----------------------------------------------------------

    def _choose(self) -> None:
        chosen = self.choose_file()
        if chosen is not None:
            remember_folder(chosen)
            self.set_picture(chosen)

    def choose_file(self) -> Path | None:
        """The picture file, ``None`` if canceled; a method so tests
        replace it."""
        return choose_picture(self)

    def set_picture(self, path: Path) -> None:
        """Read the picture at ``path`` and test it; one Qt cannot read is
        said by name, and the picture before is kept."""
        try:
            image, shrunk = read_picture(path)
        except UnreadPicture as error:
            self._warn(f"{path.name} cannot be read as a picture.", str(error))
            return
        self._take(image, shrunk, str(path))

    def paste(self) -> None:
        """The clipboard's picture, read as a file's is; with none, said."""
        image = QGuiApplication.clipboard().image()
        if image.isNull():
            self._say([*self._said, (NO_CLIPBOARD, False)])
            return
        self._take(*within_limit(image), CLIPBOARD)

    def _take(self, image: QImage, shrunk: QSize | None, source: str) -> None:
        """``image``, shrunk from ``shrunk`` where it was, is the picture,
        sized as the size choice says, and tested."""
        self.picture = picture_of(image)
        self.source.setText(source)
        self.read_note.setText(shrunk_note(shrunk))
        self.read_note.setVisible(shrunk is not None)
        self._source_image = image_of(self.picture)
        self.source_box.show_image(self._source_image, None)
        spec = self.layer_spec
        fits = self.picture.width <= spec.width and self.picture.height <= spec.height
        self._syncing = True
        if self.selection is not None:
            chosen = FIT_SELECTION
        else:
            chosen = ORIGINAL if fits else FIT_TILEMAP
        self.size_choice.setCurrentText(chosen)
        self._set_size(self.picture_size())
        self._syncing = False
        self._show_size()
        self.test_now()

    # -- the settings ------------------------------------------------------------

    def _place_typed(self) -> None:
        if self._syncing:
            return
        self.align.set_alignment(None)
        self._changed()

    def _size_changed(self) -> None:
        if self._syncing:
            return
        if self.picture is not None and self.size_choice.currentText() != CUSTOM:
            self._syncing = True
            self._set_size(self.picture_size())
            self._syncing = False
        self._show_size()
        self._changed()

    def _show_size(self) -> None:
        self.form.setRowVisible(self.custom, self.size_choice.currentText() == CUSTOM)

    def _colors_changed(self) -> None:
        self.edge.setEnabled(self.making)
        self._changed()

    def _width_typed(self, width: int) -> None:
        if self._syncing:
            return
        picture = self.picture
        if self.keep.isChecked() and picture is not None:
            self._keep_aspect(
                (width, max(1, round(width * picture.height / picture.width)))
            )
        self._changed()

    def _height_typed(self, height: int) -> None:
        if self._syncing:
            return
        picture = self.picture
        if self.keep.isChecked() and picture is not None:
            self._keep_aspect(
                (max(1, round(height * picture.width / picture.height)), height)
            )
        self._changed()

    def _keep_toggled(self, on: bool) -> None:
        if on:
            self._width_typed(self.width_spin.value())
        else:
            self._changed()

    def _keep_aspect(self, size: tuple[int, int]) -> None:
        spec = self.layer_spec
        if size[0] > spec.width or size[1] > spec.height:
            size = largest(self.picture, spec)
        self._syncing = True
        self._set_size(size)
        self._syncing = False

    def _set_size(self, size: tuple[int, int]) -> None:
        self.width_spin.setValue(size[0])
        self.height_spin.setValue(size[1])

    def picture_size(self) -> tuple[int, int]:
        """The size the picture is scaled to, as the size choice says."""
        chosen = self.size_choice.currentText()
        picture = self.picture
        if chosen == ORIGINAL:
            return picture.width, picture.height
        if chosen == FIT_TILEMAP:
            return largest(picture, self.layer_spec)
        if chosen == FIT_SELECTION:
            side = self.layer_spec.cell
            return self.selection.width * side, self.selection.height * side
        return self.width_spin.value(), self.height_spin.value()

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

    def _settle(self) -> None:
        """Left and Top set from the alignment checked, and the layer shown
        as drawn now with the picture placed by Qt over it, until the test
        draws it."""
        picture = self.picture
        ground = backdrop(self._picture.cgram)
        side = self.layer_spec.cell
        drawn = raster_to_image(self._picture.raster).copy()
        if picture is None:
            self.layer_view.show_placed(drawn, None, ground, side)
            return
        size = self.picture_size()
        alignment = self.align.alignment
        if alignment is not None:
            left, top = aligned(alignment, self.layer_spec, *size)
            self._syncing = True
            self.left.setValue(left)
            self.top.setValue(top)
            self._syncing = False
        settings = Settings(self.left.value(), self.top.value())
        placed = preview_image(self._source_image, self.layer_spec, settings, size)
        painter = QPainter(drawn)
        painter.drawImage(0, 0, placed)
        painter.end()
        self.layer_view.show_placed(drawn, self._ring(size), ground, side)

    def _ring(self, size: tuple[int, int]) -> QRect:
        side, spec = self.layer_spec.cell, self.layer_spec
        return QRect(
            self.left.value() * side, self.top.value() * side, *size
        ).intersected(QRect(0, 0, spec.width, spec.height))

    # -- testing -----------------------------------------------------------------

    def _others_landed(self, others: dict) -> None:
        self.target = replace(self._read, others=others)
        if self.picture is not None:
            self.test_now()

    def _changed(self) -> None:
        """A setting changed: the answer on its way is dropped, and the test
        starts again once the settings have stood still."""
        if self._syncing:
            return
        self._settle()
        if self.picture is None:
            return
        self._stop()
        self._say([(TESTING, None)])
        self._timer.start()

    def _stop(self) -> None:
        self._reader.forget()
        self._converter.stop()
        self.tested = None
        self.import_button.setEnabled(False)

    def test_now(self) -> None:
        """Test the settings as they are, now."""
        self._settle()
        self._timer.stop()
        self._stop()
        self._test()

    def _test(self) -> None:
        """Rule on the colors, then run the engine off the UI thread; with
        the other tilemaps not read yet, wait for them."""
        self._stop()
        target = self.target
        if target is None:
            self._say([(TESTING, None)])
            return
        values, make = self.values(), self.making
        colors = model.colors_limit(target, values, make)
        if not colors.passed:
            self._say([limit_line(colors)])
            return
        self._say([(TESTING, None)])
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

    def engine(
        self,
        picture: Picture,
        spec: LayerSpec,
        rows: Sequence[Row],
        settings: Settings,
        reserved: Collection[int],
    ) -> tuple[Result, Picture]:
        """The engine's run, in the converter's child process; run on the
        reader's thread. A method so tests replace it."""
        return self._converter.run(picture, spec, rows, settings, reserved)

    def _converted(self, asked: _Asked, result: Result, drawn: Picture) -> None:
        """The plan made from ``result``, the layer shown with the box drawn
        as the engine drew it, and the verdict."""
        found = model.plan(
            self.target, asked.box, result, asked.overwrite, asked.values, asked.make
        )
        self.tested = found
        self._show_drawn(asked.box, drawn)
        self._say(
            [limit_line(limit) for limit in found.limits]
            + [(warning, None) for warning in found.warnings]
        )
        self.import_button.setEnabled(found.passes)

    def _show_drawn(self, box: Box, drawn: Picture) -> None:
        """The layer as drawn now, ``box``'s tiles replaced by ``drawn``."""
        side = self.layer_spec.cell
        image = raster_to_image(self._picture.raster).copy()
        place = QRect(
            box.left * side, box.top * side, box.width * side, box.height * side
        )
        painter = QPainter(image)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(place, Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.drawImage(place.topLeft(), image_of(drawn))
        painter.end()
        self.layer_view.show_drawn(image, backdrop(self._picture.cgram), side)

    def _untested(self, error: Exception) -> None:
        self.tested = None
        self.import_button.setEnabled(False)
        self._say([(UNTESTED.format(reason=failure_text(error, REFUSALS)), False)])

    def _say(self, lines: list[tuple[str, bool | None]]) -> None:
        self._said = list(lines)
        self.verdict.setText(verdict_html(lines, self.palette()))

    def verdict_lines(self) -> list[str]:
        """The verdict as shown, a line each."""
        return [text for text, _ in self._said]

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

    def _warn(self, message: str, detail: str) -> None:
        """Say a refusal; a method so a test can hear it."""
        warn(self, message, detail)

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        self._timer.stop()
        self._converter.stop()
        # As Import Image's: a job still running could start another child.
        self._reader.wait_and_close()
        self._others.close()
        self._converter.close()
        super().done(result)
