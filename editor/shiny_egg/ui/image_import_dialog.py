"""Import Image…, opened from Level > Level Graphics and Project > Tilemaps
for the current level: a picture file made the level's Layer 2 or Layer 3,
tested before anything is staged.

:class:`ImportImageDialog` reads the picture with Qt (any format it reads),
shows the settings of :class:`shiny_egg.image_import.Settings` with an
alignment that places the picture, Make new files and which entry a made
palette is written over, the picture, the whole layer
(:class:`~shiny_egg.ui.image_import_preview.LayerView`), and the verdict: a line a
:class:`~shiny_egg.image_import_level.Limit` passed or failed, the
warnings, and beside them the files the import writes and takes away,
a line each. The test runs off the UI thread in two asks of one
:class:`~shiny_egg.ui.reader.Reader`, started again :data:`DEBOUNCE_MS`
after a setting last changed, the layer showing the picture placed by Qt
meanwhile: the conversion, which shows the layer
drawn and the characters' line, then the whole
:func:`~shiny_egg.image_import_level.plan`, whose room can take a minute on
a cold compile cache. A choice the engine does not take (Make new files,
or one make choice of Colors for the other) asks only the plan again. The
conversion and the plan's compression of the import's files run in a child
process, the dialog's :class:`~shiny_egg.image_import_child.Converter`,
stopped when the settings change. Import stages a plan that passes as one step
(:func:`~shiny_egg.image_import_level.apply`) and closes; the windows that
show the level follow the workspace's change, as they do a choice of file,
and the level's open tab is made anew where its header changed; where the
level shows the import only after a build, the window offers to save and
build.

:func:`import_dialog` builds it for a window and :func:`enable_import`
sets the window's button.

``docs/editor/image-import.md`` "The dialog" is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from html import escape
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QImage,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.build import BuildError
from shiny_egg.graphics import GraphicsError
from shiny_egg.header import BG3_TILESET
from shiny_egg.image_import import (
    CELL,
    LAYER3,
    Alignment,
    EdgeColors,
    LayerSpec,
    Picture,
    Result,
    Row,
    Settings,
    aligned,
    placed_size,
)
from shiny_egg.image_import_child import Converter
from shiny_egg.image_import_level import (
    FEATURES_MENU,
    LAYERS,
    WITH_LAYER3,
    Converted,
    Plan,
    apply,
    characters,
    converted,
    plan,
)
from shiny_egg.level_colors import LevelCurrent, WorkspaceColors
from shiny_egg.level_settings import LevelSettingsError
from shiny_egg.parallax import SCREEN_TALL, SCREEN_WIDE
from shiny_egg.project import ProjectError
from shiny_egg.settings_preview import needs_build
from shiny_egg.ui.image_import_parts import (
    DEBOUNCE_MS,
    DETAIL_TIP,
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
    image_of,
    largest,
    limit_line,
    picture_of,
    read_picture,
    remember_folder,
    shrunk_note,
    status_label,
    verdict_html,
)
from shiny_egg.ui.image_import_preview import AlignGrid, LayerView, preview_image
from shiny_egg.ui.level_current import level_current
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import FEATURES, failure_text, note, push_button, warn
from shiny_egg.ui.reader import Reader
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.added_graphics import TILEMAP

#: The windows' button's tooltip, and why it is disabled.
IMPORT_TIP = (
    "Make a picture file the current level's Layer 2 or Layer 3: its "
    "cells, its tilemap and the level's settings naming them, tested "
    "before anything changes"
)
NO_LEVEL = "Open a level to import a picture into it."
#: The size choices, in the combo's order.
ORIGINAL = "Original"
FIT_WIDTH = "Fit the layer's width"
FIT_SCREEN = "Fit one screen"
CUSTOM = "Custom"
SIZES = (ORIGINAL, FIT_WIDTH, FIT_SCREEN, CUSTOM)
#: The heading of the section under the pictures: the verdict and the files.
STATUS_HEADING = "Result"
#: The lists of the files the import changes: their headings, and a line a
#: file.
GRAPHICS_HEADING = "Graphics Files"
TILEMAP_HEADING = "Tilemap Files"
ADDED_FILE = "{name}: added"
REPLACED_FILE = "{name}: replaced"
REMOVED_FILE = "{name}: removed"
#: Under removed files: what Layer 3's characters are still drawn with.
TILESET_STAYS = "The level's BG3 tileset stays ${tileset:02X}"
#: What testing may be refused with, as a message.
REFUSALS = (LevelSettingsError, GraphicsError, ProjectError, BuildError, OSError)
#: What staging the import may be refused with.
IMPORT_REFUSALS = (LevelSettingsError, GraphicsError)
#: The dialog's size to begin with, in pixels.
WINDOW_SIZE = (900, 620)

LAYER_TIP = "The layer the picture becomes."
LAYER3_TIP = (
    "Give the picture more room: Layer 3's cells become 128 more for "
    "this layer, and Layer 3 is turned off for this level."
)
FRONT_TIP = (
    "Draw the picture in front of everything else in the level, sprites "
    "included. Off, it is drawn behind the other layers."
)
LEFT_TIP = (
    "How many 16-pixel tiles from the layer's left edge the picture's left "
    "edge sits. Typing it leaves the alignment."
)
TOP_TIP = (
    "How many 16-pixel tiles from the layer's top edge the picture's top "
    "sits. Typing it leaves the alignment."
)
SIZE_TIP = (
    "The picture's size on the layer: as it is, as wide as the layer, as "
    "large as fits one 256 x 224 screen, or a size you type."
)
ACROSS_TIP = "Repeat the picture side by side across the layer's whole width."
DOWN_TIP = "Repeat the picture one above another down the layer's whole height."
MATCH_COLORS = "Match the level's colors"
MAKE_PALETTE = "Make a palette from the picture"
MAKE_OWN_PALETTE = "Make a palette over the level's own"
COLORS_TIP = "Where the picture's colors come from."
MATCH_TIP = (
    "Draw the picture with the colors the level has for the layer, each "
    "pixel the nearest of them. No color of the game changes."
)
MAKE_TIP = (
    "Choose the layer's colors from the picture and write them to a palette "
    "entry no level uses, setting the level's header to it. With none free, "
    "the level's own entry is written, and every level sharing it changes too."
)
MAKE_OWN_TIP = (
    "Choose the layer's colors from the picture and write them over the "
    "palette entry the level already uses. The level's header stays, and "
    "every level sharing the entry changes too."
)


class ColorChoice(NamedTuple):
    """A Colors choice: its text, whether it makes a palette from the
    picture, whether that palette is written over the level's own entry,
    and its tooltip."""

    text: str
    making: bool
    own: bool
    tip: str


#: The Colors choices, in the combo's order.
COLOR_CHOICES = (
    ColorChoice(MATCH_COLORS, False, False, MATCH_TIP),
    ColorChoice(MAKE_PALETTE, True, False, MAKE_TIP),
    ColorChoice(MAKE_OWN_PALETTE, True, True, MAKE_OWN_TIP),
)
NEW_FILES_TIP = (
    "Give the picture new graphics and tilemap files and set the level to use "
    "them, keeping the files the last import for this level made as they are. "
    "Off, those files are replaced."
)


class _Asked(NamedTuple):
    """What one test was asked with: first what
    :func:`~shiny_egg.image_import_level.converted` and
    :func:`~shiny_egg.image_import_level.plan` both take, in their order,
    then what the plan alone takes: whether it makes new files, and
    whether a made palette is written over the level's own entry."""

    reads: WorkspaceView
    level: LevelCurrent
    spec: LayerSpec
    picture: Picture
    settings: Settings
    new_files: bool
    own_palette: bool


class ImportImageDialog(QDialog):
    """Import Image for ``level`` of ``workspace``. ``features`` opens
    Project > Features and returns once it closes, when the test runs
    again; ``follow`` is handed the levels whose files the import staged,
    whose open tabs are made anew from them (``LevelPane.follow_files``);
    ``save_and_build`` offers to save and build once an import closes the
    dialog and the level shows it only after a build
    (:func:`~shiny_egg.settings_preview.needs_build`). Accepted once the
    import is staged."""

    def __init__(
        self,
        workspace: Workspace,
        level: LevelCurrent,
        features: Callable[[], None],
        follow: Callable[[tuple[int, ...]], None],
        save_and_build: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {TITLE} - {level.heading}")
        self._workspace = workspace
        self._level = level
        self._features = features
        self._follow = follow
        self._save_and_build = save_and_build
        self._reader = Reader(self)
        self._converter = Converter()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DEBOUNCE_MS)
        self._timer.timeout.connect(self._test)
        #: The picture read, and the plan of the last test that landed.
        self.picture: Picture | None = None
        self.tested: Plan | None = None
        #: What the conversion shown was asked with, and its answer, while
        #: the settings it was asked with stand.
        self._shown: tuple[_Asked, Converted] | None = None
        #: Whether the size fields are being set from code, not typed.
        self._syncing = False

        self.source = QLineEdit()
        self.source.setReadOnly(True)
        self.source.setPlaceholderText("none")
        choose = push_button("&Choose...", self._choose)
        picked = QHBoxLayout()
        picked.addWidget(QLabel("File"))
        picked.addWidget(self.source, 1)
        picked.addWidget(choose)
        self.read_note = note()
        self.read_note.setVisible(False)

        self.layer = QComboBox()
        for spec in LAYERS:
            self.layer.addItem(spec.name, spec)
        self.layer.setToolTip(LAYER_TIP)
        self.layer3 = self._check("Use Layer 3's cells", LAYER3_TIP)
        self.front = self._check("In front of the level", FRONT_TIP)
        self.align = AlignGrid()
        self.align.set_alignment(Alignment.TOP_LEFT)
        self.left = self._spin(LEFT_TIP)
        self.top = self._spin(TOP_TIP)
        self.size_choice = QComboBox()
        self.size_choice.addItems(SIZES)
        self.size_choice.setToolTip(SIZE_TIP)
        self.width_spin = self._spin(WIDTH_TIP)
        self.height_spin = self._spin(HEIGHT_TIP)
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
        self.across = self._check("Repeat across", ACROSS_TIP)
        self.down = self._check("Repeat down", DOWN_TIP)
        self.colors = QComboBox()
        for at, choice in enumerate(COLOR_CHOICES):
            self.colors.addItem(choice.text, choice)
            self.colors.setItemData(at, choice.tip, Qt.ItemDataRole.ToolTipRole)
        self.colors.setToolTip(COLORS_TIP)
        self.edge = choice_box(EDGE_CHOICES, EDGE_TIP)
        self.edge.setEnabled(False)
        self.dither = choice_box(DITHER_CHOICES, DITHER_TIP)
        detail = DetailRow(DETAIL_TIP)
        self.detail, self.detail_value = detail.slider, detail.value
        self.fit = self._check("Reduce detail until it fits", FIT_TIP)
        self.fit.setChecked(True)
        self.new_files = self._check("Make new files", NEW_FILES_TIP)
        self.form = form = QFormLayout()
        form.addRow("Layer", self.layer)
        form.addRow("", self.layer3)
        form.addRow("", self.front)
        form.addRow("Align", self.align)
        form.addRow("Left (tiles)", self.left)
        form.addRow("Top (tiles)", self.top)
        form.addRow("Size", self.size_choice)
        form.addRow("Size (pixels)", self.custom)
        form.addRow("", self.across)
        form.addRow("", self.down)
        form.addRow("Colors", self.colors)
        form.addRow("Edge colors", self.edge)
        form.addRow("Dither", self.dither)
        form.addRow("Detail", detail)
        form.addRow("", self.fit)
        form.addRow("", self.new_files)

        self.source_box = PictureBox(SOURCE_TIP)
        #: The whole layer, and its canvas.
        self.layer_view = LayerView()
        self.canvas = self.layer_view.canvas
        self._source_image = QImage()
        #: What the layer view's picture was last placed by.
        self._placing: tuple | None = None
        source = QVBoxLayout()
        # As tall as the layer view's heading, whose zoom box sets it, so
        # the two pictures start level.
        heading = QLabel("Picture")
        heading.setFixedHeight(self.layer_view.zoom.sizeHint().height())
        source.addWidget(heading)
        source.addWidget(self.source_box, 1)
        pictures = QHBoxLayout()
        pictures.addLayout(source, 1)
        pictures.addWidget(self.layer_view, 1)

        #: The verdict, a line each, those failed in the error's ink; beside
        #: it the files a tested plan changes, a line each.
        self.verdict = status_label()
        self.file_list = status_label()
        self._lines: list[str] = []
        self._file_lines: list[str] = []
        self.features_button = push_button(FEATURES, self._open_features)
        self.features_button.setVisible(False)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.import_button: QPushButton = self.buttons.addButton(
            "&Import", QDialogButtonBox.ButtonRole.ActionRole
        )
        self.import_button.clicked.connect(self.import_picture)
        self.buttons.rejected.connect(self.reject)

        # The settings and the pictures keep the height of every setting
        # shown; the status under them takes the rest of the window's.
        self.upper = QWidget()
        top = QHBoxLayout(self.upper)
        top.setContentsMargins(0, 0, 0, 0)
        top.addLayout(form)
        top.addLayout(pictures, 1)
        # Halves whatever either says: a status label's width is the
        # layout's, and the file list keeps its half while hidden.
        self.status = QGroupBox(STATUS_HEADING)
        status = QHBoxLayout(self.status)
        status.addWidget(self.verdict, 1)
        status.addWidget(self.file_list, 1)
        foot = QHBoxLayout()
        foot.addWidget(self.features_button)
        foot.addStretch(1)
        foot.addWidget(self.buttons)
        column = QVBoxLayout(self)
        column.addLayout(picked)
        column.addWidget(self.read_note)
        column.addWidget(self.upper)
        column.addWidget(self.status, 1)
        column.addLayout(foot)
        self.upper.setFixedHeight(self.upper.sizeHint().height())
        self.resize(*WINDOW_SIZE)

        self._limit_fields()
        for box in (self.left, self.top):
            box.valueChanged.connect(self._place_typed)
        self.align.aligned.connect(self._changed)
        self.width_spin.valueChanged.connect(self._width_typed)
        self.height_spin.valueChanged.connect(self._height_typed)
        self.layer.currentIndexChanged.connect(self._layer_changed)
        self.size_choice.currentIndexChanged.connect(self._size_changed)
        self.colors.currentIndexChanged.connect(self._colors_changed)
        self.edge.currentIndexChanged.connect(self._changed)
        self.dither.currentIndexChanged.connect(self._changed)
        self.keep.toggled.connect(self._keep_toggled)
        for check in (
            self.layer3,
            self.front,
            self.across,
            self.down,
            self.fit,
        ):
            check.toggled.connect(self._changed)
        self.detail.valueChanged.connect(self._changed)
        self.new_files.toggled.connect(self._plan_changed)
        self._show_size()
        self._settle()
        self._say([(NO_PICTURE, None)])
        self.import_button.setEnabled(False)

    @staticmethod
    def _spin(tip: str) -> QSpinBox:
        box = QSpinBox()
        box.setToolTip(tip)
        return box

    @staticmethod
    def _check(text: str, tip: str) -> QCheckBox:
        box = QCheckBox(text)
        box.setToolTip(tip)
        return box

    @property
    def spec(self) -> LayerSpec:
        """The layer chosen, with Layer 3's characters where they are
        asked for and it takes them."""
        layer = self.layer.currentData()
        if layer in WITH_LAYER3 and self.layer3.isChecked():
            return WITH_LAYER3[layer]
        return layer

    @property
    def testing(self) -> bool:
        """A test is waiting to start or has not landed yet."""
        return self._timer.isActive() or self._reader.reading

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
        said by name, and the picture before is kept. A side past
        :data:`READ_LIMIT` is shrunk as Qt reads it, the aspect kept; a
        format whose size Qt cannot tell before reading it is read whole
        and shrunk after."""
        try:
            image, shrunk = read_picture(path)
        except UnreadPicture as error:
            self._warn(f"{path.name} cannot be read as a picture.", str(error))
            return
        self.picture = picture_of(image)
        self.source.setText(str(path))
        self.read_note.setText(shrunk_note(shrunk))
        self.read_note.setVisible(shrunk is not None)
        self._source_image = image_of(self.picture)
        self.source_box.show_image(self._source_image, None)
        spec = self.spec
        fits = self.picture.width <= spec.width and self.picture.height <= spec.height
        self._syncing = True
        self._set_size(
            (self.picture.width, self.picture.height)
            if fits
            else largest(self.picture, spec)
        )
        self.size_choice.setCurrentText(ORIGINAL if fits else FIT_SCREEN)
        self._syncing = False
        self._show_size()
        self.test_now()

    # -- the settings ------------------------------------------------------------

    def _limit_fields(self) -> None:
        """Hold the place and the size to the layer chosen, offer Layer 3's
        characters only to a layer that takes them, and In front of the
        level only to Layer 3."""
        spec = self.spec
        self.form.setRowVisible(self.layer3, self.layer.currentData() in WITH_LAYER3)
        self.form.setRowVisible(self.front, self.layer.currentData() is LAYER3)
        size = self.width_spin.value(), self.height_spin.value()
        self._syncing = True
        self.left.setRange(0, spec.cells_wide - 1)
        self.top.setRange(0, spec.cells_high - 1)
        self.width_spin.setRange(1, spec.width)
        self.height_spin.setRange(1, spec.height)
        picture = self.picture
        if (
            self.keep.isChecked()
            and picture is not None
            and (size[0] > spec.width or size[1] > spec.height)
        ):
            self._set_size(largest(picture, spec))
        self._syncing = False

    def _place_typed(self) -> None:
        """Left or Top typed: the place is the person's, no alignment's."""
        if self._syncing:
            return
        self.align.set_alignment(None)
        self._changed()

    def _settle(self) -> None:
        """Left and Top set from the alignment checked, and the layer shown
        with the picture placed by Qt where the settings put it, until the
        test draws it."""
        spec = self.spec
        picture = self.picture
        if picture is None:
            empty = QImage(spec.width, spec.height, QImage.Format.Format_ARGB32)
            empty.fill(Qt.GlobalColor.transparent)
            self.layer_view.show_placed(empty, None)
            return
        size = placed_size(picture, self.settings())
        alignment = self.align.alignment
        if alignment is not None:
            left, top = aligned(alignment, spec, *size)
            self._syncing = True
            self.left.setValue(left)
            self.top.setValue(top)
            self._syncing = False
        settings = self.settings()
        # A setting that moves nothing (Detail, Dither, Colors, Edge colors)
        # keeps the layer shown, drawn or not, until the test draws it again.
        placing = (
            picture,
            spec.width,
            spec.height,
            settings.left,
            settings.top,
            size,
            settings.repeat_across,
            settings.repeat_down,
        )
        if placing == self._placing:
            return
        self._placing = placing
        self.layer_view.show_placed(
            preview_image(self._source_image, spec, settings, size),
            QRect(settings.left * CELL, settings.top * CELL, *size).intersected(
                QRect(0, 0, spec.width, spec.height)
            ),
        )

    def _colors_changed(self) -> None:
        """Colors changed: Edge colors is offered only to a made palette."""
        self.edge.setEnabled(self.colors.currentData().making)
        self._plan_changed()

    def _layer_changed(self) -> None:
        self._limit_fields()
        self._changed()

    def _size_changed(self) -> None:
        self._show_size()
        self._changed()

    def _show_size(self) -> None:
        self.form.setRowVisible(self.custom, self.size_choice.currentText() == CUSTOM)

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
        """Keep aspect checked again: the height follows the width."""
        if on:
            self._width_typed(self.width_spin.value())
        else:
            self._changed()

    def _keep_aspect(self, size: tuple[int, int]) -> None:
        """Set the size fields to ``size``, the picture's aspect, or where
        a side of it passes the layer, both to the largest size that fits."""
        spec = self.spec
        if size[0] > spec.width or size[1] > spec.height:
            size = largest(self.picture, spec)
        self._syncing = True
        self._set_size(size)
        self._syncing = False

    def _set_size(self, size: tuple[int, int]) -> None:
        self.width_spin.setValue(size[0])
        self.height_spin.setValue(size[1])

    def scaled_size(self) -> tuple[int, int] | None:
        """The size the picture is scaled to, ``None`` for its own."""
        chosen = self.size_choice.currentText()
        picture = self.picture
        if chosen == ORIGINAL or picture is None:
            return None
        if chosen == CUSTOM:
            return self.width_spin.value(), self.height_spin.value()
        if chosen == FIT_WIDTH:
            width = self.spec.width
            return width, max(1, round(picture.height * width / picture.width))
        scale = min(SCREEN_WIDE / picture.width, SCREEN_TALL / picture.height)
        return (
            max(1, round(picture.width * scale)),
            max(1, round(picture.height * scale)),
        )

    def settings(self) -> Settings:
        """The settings as the fields have them."""
        size = self.scaled_size()
        width, height = (None, None) if size is None else size
        making = self.colors.currentData().making
        return Settings(
            self.left.value(),
            self.top.value(),
            width,
            height,
            self.across.isChecked(),
            self.down.isChecked(),
            self.dither.currentData(),
            making,
            self.detail.value(),
            self.fit.isChecked(),
            self.layer.currentData() is LAYER3 and self.front.isChecked(),
            self.edge.currentData() if making else EdgeColors.OFF,
        )

    # -- testing -----------------------------------------------------------------

    def _changed(self) -> None:
        """A setting changed: the answer on its way is dropped, and the test
        starts again once the settings have stood still. The layer shows
        the picture where the settings now put it at once."""
        if self._syncing:
            return
        self._settle()
        if self.picture is None:
            return
        self._reader.forget()
        self._converter.stop()
        self._shown = None
        self.tested = None
        self.import_button.setEnabled(False)
        self.features_button.setVisible(False)
        self._say([(TESTING, None)])
        self._timer.start()

    def _plan_changed(self) -> None:
        """Make new files or Colors changed: where the engine's settings
        stand, the conversion shown does, so only the plan is asked again;
        else, or with none shown, the whole test runs again."""
        shown = self._shown
        if shown is None or shown[0].settings != self.settings():
            self._changed()
            return
        self._reader.forget()
        self._converter.stop()
        self.tested = None
        self.import_button.setEnabled(False)
        self.features_button.setVisible(False)
        asked, answer = shown
        self._converted(
            asked._replace(
                new_files=self.new_files.isChecked(),
                own_palette=self.colors.currentData().own,
            ),
            answer,
        )

    def test_now(self) -> None:
        """Test the settings as they are, now."""
        self._settle()
        self._timer.stop()
        self._reader.forget()
        self._converter.stop()
        self._test()

    def _test(self) -> None:
        """The first ask: the conversion, which shows the result."""
        picture = self.picture
        self._shown = None
        self.tested = None
        self.import_button.setEnabled(False)
        self.features_button.setVisible(False)
        self._say([(TESTING, None)])
        asked = _Asked(
            self._workspace.view(),
            self._level,
            self.spec,
            picture,
            self.settings(),
            self.new_files.isChecked(),
            self.colors.currentData().own,
        )
        self._reader.ask(
            lambda: converted(*asked[:5], self.engine),
            lambda answer: self._converted(asked, answer),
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

    def sizes(self, streams: Sequence[tuple[PurePosixPath, bytes]]) -> tuple[int, ...]:
        """The import's own files compressed for the plan's room, in the
        converter's child process; run on the reader's thread. A method so
        tests replace it."""
        return self._converter.sizes(streams)

    def _converted(self, asked: _Asked, answer: Converted) -> None:
        """The layer drawn shown and its characters said; the second ask,
        the whole plan."""
        self._shown = (asked, answer)
        self.layer_view.show_drawn(image_of(answer.drawn), QColor(*answer.backdrop))
        self._say([limit_line(characters(answer.result)), (TESTING, None)])
        result = answer.result
        self._reader.ask(
            lambda: plan(
                *asked[:5],
                result,
                new_files=asked.new_files,
                own_palette=asked.own_palette,
                sizer=self.sizes,
            ),
            self._planned,
            self._untested,
        )

    def _planned(self, found: Plan) -> None:
        self.tested = found
        lines: list[tuple[str, bool | None]] = [
            limit_line(limit) for limit in found.limits
        ]
        lines += [(warning, None) for warning in found.warnings]
        self._say(lines, self._files_said(found))
        self.import_button.setEnabled(found.passed)
        self.features_button.setVisible(
            any(
                not limit.passed and limit.fix == FEATURES_MENU
                for limit in found.limits
            )
        )

    def _untested(self, error: Exception) -> None:
        self.tested = None
        self.import_button.setEnabled(False)
        self._say([(UNTESTED.format(reason=failure_text(error, REFUSALS)), False)])

    def _files_said(self, found: Plan) -> list[tuple[str, list[str]]]:
        """The files ``found`` changes, a heading and its lines for the
        graphics files, then for the tilemap files: each it writes, added
        or replaced (one of its kind and number is in ``found.replaced``);
        under the graphics, each it removes and the BG3 tileset the level
        keeps for them. No heading without a line."""
        replaced = {(one.kind, one.number) for one in found.replaced}
        graphics: list[str] = []
        tilemaps: list[str] = []
        for one in found.files:
            words = REPLACED_FILE if (one.kind, one.number) in replaced else ADDED_FILE
            (tilemaps if one.kind is TILEMAP else graphics).append(
                words.format(name=one.name)
            )
        graphics += [REMOVED_FILE.format(name=one.name) for one in found.released]
        if found.released:
            graphics.append(
                TILESET_STAYS.format(tileset=self._level.fields[BG3_TILESET])
            )
        return [
            (heading, lines)
            for heading, lines in (
                (GRAPHICS_HEADING, graphics),
                (TILEMAP_HEADING, tilemaps),
            )
            if lines
        ]

    def _say(
        self,
        lines: list[tuple[str, bool | None]],
        files: Sequence[tuple[str, list[str]]] = (),
    ) -> None:
        """Show ``lines`` as the verdict, each failed one in the error's
        ink, and ``files`` beside it, each list under its heading, hidden
        with none."""
        self._file_lines = [line for _, listed in files for line in listed]
        self.file_list.setText(
            "<br><br>".join(
                "<br>".join([f"<b>{escape(heading)}</b>", *map(escape, listed)])
                for heading, listed in files
            )
        )
        self.file_list.setVisible(bool(files))
        self._lines = [text for text, _ in lines]
        self.verdict.setText(verdict_html(lines, self.palette()))
        # The window grows to hold what is said, and never shrinks under
        # the pointer: the status takes whatever height is left over.
        needed = self.layout().totalHeightForWidth(self.width())
        if self.height() < needed:
            self.resize(self.width(), needed)

    def verdict_lines(self) -> list[str]:
        """The verdict as shown, a line each."""
        return list(self._lines)

    def file_lines(self) -> list[str]:
        """The files the tested plan changes as shown, a line each, without
        the heading; none where the list is hidden."""
        return list(self._file_lines)

    def _open_features(self) -> None:
        self._features()
        self.test_now()

    # -- importing -----------------------------------------------------------------

    def import_picture(self) -> None:
        """Stage the plan as one step and close, then offer to save and
        build where the level shows the import only after a build; a refusal
        is said and the dialog stays."""
        try:
            levels = apply(self._workspace, self.tested)
        except IMPORT_REFUSALS as error:
            self._warn("The picture could not be imported.", str(error))
            return
        self._follow(levels)
        project = self._workspace.project
        unbuilt = needs_build(
            self._workspace.read_file,
            project.rom if project.built else None,
            self._level.level,
        )
        self.accept()
        if unbuilt:
            self._save_and_build()

    def _warn(self, message: str, detail: str) -> None:
        """Say a refusal; a method so a test can hear it."""
        warn(self, message, detail)

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        # The run in flight stopped first, so the wait is short; waited for,
        # as a job still running could start another child.
        self._timer.stop()
        self._converter.stop()
        self._reader.wait_and_close()
        self._converter.close()
        super().done(result)


def import_dialog(
    workspace: Workspace,
    pane: LevelPane,
    colors: WorkspaceColors,
    features: Callable[[], None],
    save_and_build: Callable[[], None],
    parent: QWidget,
) -> ImportImageDialog:
    """Import Image for the level of ``pane``'s current tab, as
    :func:`~shiny_egg.ui.level_current.level_current` reads it with
    ``colors`` (unsaved header edits included), opened from ``parent``; the
    tab follows the step it stages (``LevelPane.follow_files``)."""
    return ImportImageDialog(
        workspace,
        level_current(pane, colors, workspace),
        features,
        pane.follow_files,
        save_and_build,
        parent,
    )


def enable_import(button: QPushButton, level_open: bool) -> None:
    """A window's Import Image button enabled with a level open, its
    tooltip saying why it is not."""
    button.setEnabled(level_open)
    button.setToolTip(IMPORT_TIP if level_open else NO_LEVEL)
