"""Import Image…, opened from Level > Level Graphics and Project > Tilemaps
for the current level: a picture file made the level's Layer 2 or Layer 3,
tested before anything is staged.

:class:`ImportImageDialog` reads the picture with Qt (any format it reads),
shows the settings of :class:`shiny_egg.image_import.Settings` and Make new
files, the picture and the layer as the game would draw it, and the
verdict: a line a :class:`~shiny_egg.image_import_level.Limit` passed or
failed, the warnings, and the files the import replaces. The test runs off
the UI thread in two asks of one :class:`~shiny_egg.ui.reader.Reader`,
started again :data:`DEBOUNCE_MS` after a setting last changed: the
conversion, which shows the result and the characters' line, then the whole
:func:`~shiny_egg.image_import_level.plan`, whose room can take a minute on
a cold compile cache; Make new files alone asks only the plan again. The
conversion and the plan's compression of the import's files run in a child
process, the dialog's :class:`~shiny_egg.image_import_child.Converter`,
stopped when the settings change. Import stages a plan that passes as one step
(:func:`~shiny_egg.image_import_level.apply`) and closes; the windows that
show the level follow the workspace's change, as they do a choice of file,
and the level's open tab is made anew where its header changed.

:func:`import_dialog` builds it for a window and :func:`enable_import`
sets the window's button.

``docs/editor/image-import.md`` "The dialog" is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from html import escape
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from PySide6.QtCore import QRect, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QImage,
    QImageReader,
    QPainter,
    QPaintEvent,
    QPalette,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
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
    LayerSpec,
    Picture,
    Result,
    Row,
    Settings,
)
from shiny_egg.image_import_child import Converter
from shiny_egg.image_import_detail import LOSSLESS
from shiny_egg.image_import_level import (
    FEATURES_MENU,
    LAYERS,
    WITH_LAYER3,
    Converted,
    Limit,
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
from shiny_egg.ui.level_current import level_current
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import FEATURES, failure_text, note, push_button, warn
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.settings import load_folder_setting, save_folder_setting
from shiny_egg.ui.theme import error_color
from shiny_egg.ui.tile_sheet import transparent_brush
from shiny_egg.workspace import Workspace, WorkspaceView

TITLE = "Import Image"
#: The windows' button, its tooltip, and why it is disabled.
IMPORT_IMAGE = "Import &Image..."
IMPORT_TIP = (
    "Make a picture file the current level's Layer 2 or Layer 3: its "
    "characters, its tilemap and the level's settings naming them, tested "
    "before anything changes"
)
NO_LEVEL = "Open a level to import a picture into it."
#: The file dialog's filter and where it remembers its folder.
PICTURE_FILTER = "Pictures (*.png *.jpg *.jpeg *.bmp *.gif);;All files (*)"
IMPORT_KEY = "image-import/folder"
#: A picture past this many pixels on a side is shrunk as it is read: the
#: longest side of a layer (Layer 2 is 512 by 1024), so the engine scales
#: no more pixels than it must.
READ_LIMIT = 1024
#: How long after a setting last changed the test starts again.
DEBOUNCE_MS = 300
#: The size choices, in the combo's order.
ORIGINAL = "Original"
FIT_WIDTH = "Fit the layer's width"
FIT_SCREEN = "Fit one screen"
CUSTOM = "Custom"
SIZES = (ORIGINAL, FIT_WIDTH, FIT_SCREEN, CUSTOM)
#: The verdict's words.
NO_PICTURE = "Choose a picture to import."
TESTING = "Testing..."
UNTESTED = "The import could not be tested: {reason}"
REPLACES = "Replaces {files}, which the last import for this level made."
RELEASES = (
    "Takes away {files}, which the last import for this level made from "
    "Layer 3's characters; the level's BG3 tileset stays ${tileset:02X}."
)
#: The marks before a limit's line.
PASSED = "\N{CHECK MARK}"
FAILED = "\N{BALLOT X}"
#: What testing may be refused with, as a message.
REFUSALS = (LevelSettingsError, GraphicsError, ProjectError, BuildError, OSError)
#: What staging the import may be refused with.
IMPORT_REFUSALS = (LevelSettingsError, GraphicsError)
#: The dialog's size to begin with, in pixels.
WINDOW_SIZE = (900, 620)
#: The smallest box a picture is drawn in.
PICTURE_BOX = QSize(256, 224)

LAYER_TIP = "The layer the picture becomes."
LAYER3_TIP = (
    "Give the picture more room: Layer 3's characters become 128 more for "
    "this layer, and Layer 3 is turned off for this level."
)
FRONT_TIP = (
    "Draw the picture in front of everything else in the level, sprites "
    "included. Off, it is drawn behind the other layers."
)
LEFT_TIP = (
    "How many 16-pixel cells from the layer's left edge the picture's left edge sits."
)
TOP_TIP = "How many 16-pixel cells from the layer's top edge the picture's top sits."
SIZE_TIP = (
    "The picture's size on the layer: as it is, as wide as the layer, as "
    "large as fits one 256 x 224 screen, or a size you type."
)
WIDTH_TIP = "The picture's width on the layer, in pixels."
HEIGHT_TIP = "The picture's height on the layer, in pixels."
KEEP_TIP = "Change the height with the width, and the width with the height."
ACROSS_TIP = "Repeat the picture side by side across the layer's whole width."
DOWN_TIP = "Repeat the picture one above another down the layer's whole height."
#: The Colors choices, in the combo's order, each with whether it makes a
#: palette, and their tooltips.
MATCH_COLORS = "Match the level's colors"
MAKE_PALETTE = "Make a palette from the picture"
COLOR_CHOICES = ((MATCH_COLORS, False), (MAKE_PALETTE, True))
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
DITHER_TIP = (
    "Mix neighboring colors in a fine, regular pattern where a color falls "
    "between two the level has. It makes more cells differ, so more "
    "characters are needed."
)
DETAIL_TIP = (
    "How alike two 16-pixel squares of the picture must be to be drawn as one. "
    "At 100 only squares that are the same, flipped or not, share their "
    "characters; lower, squares that look alike are drawn by one of them, so "
    "the picture needs fewer characters and loses detail."
)
FIT_TIP = (
    "Where the picture needs more characters than the layer has, lower the "
    "detail only as far as it takes to fit. The Characters line says the "
    "detail used."
)
NEW_FILES_TIP = (
    "Give the picture new graphics and tilemap files and set the level to use "
    "them, keeping the files the last import for this level made as they are. "
    "Off, those files are replaced."
)
SOURCE_TIP = "The picture as read."
RESULT_TIP = (
    "The layer as the game would draw it, over the level's backdrop color, "
    "where the picture is."
)


class _Asked(NamedTuple):
    """What one test was asked with: first what
    :func:`~shiny_egg.image_import_level.converted` and
    :func:`~shiny_egg.image_import_level.plan` both take, in their order,
    then whether the plan makes new files."""

    reads: WorkspaceView
    level: LevelCurrent
    spec: LayerSpec
    picture: Picture
    settings: Settings
    new_files: bool


def picture_of(image: QImage) -> Picture:
    """``image`` as the engine's RGBA picture."""
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = rgba.width(), rgba.height()
    line = rgba.bytesPerLine()
    data = bytes(rgba.constBits())
    if line != width * 4:
        data = b"".join(data[y * line : y * line + width * 4] for y in range(height))
    return Picture(width, height, data[: width * height * 4])


def largest(picture: Picture, spec: LayerSpec) -> tuple[int, int]:
    """The largest size ``spec``'s layer holds of ``picture`` with its
    aspect kept."""
    scale = min(spec.width / picture.width, spec.height / picture.height)
    return (
        min(spec.width, max(1, round(picture.width * scale))),
        min(spec.height, max(1, round(picture.height * scale))),
    )


def _past_limit(size: QSize) -> bool:
    return size.width() > READ_LIMIT or size.height() > READ_LIMIT


def _within_limit(size: QSize) -> QSize:
    """``size`` shrunk to :data:`READ_LIMIT` on its longer side, the aspect
    kept."""
    return size.scaled(READ_LIMIT, READ_LIMIT, Qt.AspectRatioMode.KeepAspectRatio)


def image_of(picture: Picture) -> QImage:
    """The engine's ``picture`` as an image that owns its bytes."""
    return QImage(
        picture.rgba,
        picture.width,
        picture.height,
        picture.width * 4,
        QImage.Format.Format_RGBA8888,
    ).copy()


class PictureBox(QWidget):
    """A picture scaled to fit, centered at the top, its pixels kept square
    and sharp, over a color or, given none, the checkerboard a transparent
    pixel shows."""

    def __init__(self, tip: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.image = QImage()
        self.ground: QColor | None = None
        self.setToolTip(tip)
        self.setMinimumSize(PICTURE_BOX)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def show_image(self, image: QImage, ground: QColor | None) -> None:
        self.image, self.ground = image, ground
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return PICTURE_BOX

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        if self.image.isNull():
            return
        size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRect(
            (self.width() - size.width()) // 2,
            0,
            size.width(),
            size.height(),
        )
        painter = QPainter(self)
        painter.fillRect(
            target, transparent_brush() if self.ground is None else self.ground
        )
        painter.drawImage(target, self.image)
        painter.end()


class ImportImageDialog(QDialog):
    """Import Image for ``level`` of ``workspace``. ``features`` opens
    Project > Features and returns once it closes, when the test runs
    again; ``follow`` is handed the levels whose files the import staged,
    whose open tabs are made anew from them (``LevelPane.follow_files``).
    Accepted once the import is staged."""

    def __init__(
        self,
        workspace: Workspace,
        level: LevelCurrent,
        features: Callable[[], None],
        follow: Callable[[tuple[int, ...]], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {TITLE} - {level.heading}")
        self._workspace = workspace
        self._level = level
        self._features = features
        self._follow = follow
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
        self.layer3 = self._check("Use Layer 3's characters", LAYER3_TIP)
        self.front = self._check("In front of the level", FRONT_TIP)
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
        for at, (text, making) in enumerate(COLOR_CHOICES):
            self.colors.addItem(text, making)
            self.colors.setItemData(
                at, MAKE_TIP if making else MATCH_TIP, Qt.ItemDataRole.ToolTipRole
            )
        self.colors.setToolTip(COLORS_TIP)
        self.dither = self._check("Dither", DITHER_TIP)
        self.detail = QSlider(Qt.Orientation.Horizontal)
        self.detail.setRange(0, LOSSLESS)
        self.detail.setValue(LOSSLESS)
        self.detail.setToolTip(DETAIL_TIP)
        self.detail_value = QLabel(str(LOSSLESS))
        self.detail_value.setToolTip(DETAIL_TIP)
        self.detail_value.setMinimumWidth(
            self.detail_value.fontMetrics().horizontalAdvance(str(LOSSLESS))
        )
        detail = QWidget()
        detail_row = QHBoxLayout(detail)
        detail_row.setContentsMargins(0, 0, 0, 0)
        detail_row.addWidget(self.detail, 1)
        detail_row.addWidget(self.detail_value)
        self.fit = self._check("Reduce detail until it fits", FIT_TIP)
        self.fit.setChecked(True)
        self.new_files = self._check("Make new files", NEW_FILES_TIP)
        self.form = form = QFormLayout()
        form.addRow("Layer", self.layer)
        form.addRow("", self.layer3)
        form.addRow("", self.front)
        form.addRow("Left (cells)", self.left)
        form.addRow("Top (cells)", self.top)
        form.addRow("Size", self.size_choice)
        form.addRow("Size (pixels)", self.custom)
        form.addRow("", self.across)
        form.addRow("", self.down)
        form.addRow("Colors", self.colors)
        form.addRow("", self.dither)
        form.addRow("Detail", detail)
        form.addRow("", self.fit)
        form.addRow("", self.new_files)

        self.source_box = PictureBox(SOURCE_TIP)
        self.result_box = PictureBox(RESULT_TIP)
        pictures = QGridLayout()
        pictures.addWidget(QLabel("Picture"), 0, 0)
        pictures.addWidget(QLabel("As the game draws it"), 0, 1)
        pictures.addWidget(self.source_box, 1, 0)
        pictures.addWidget(self.result_box, 1, 1)

        #: The verdict, a line each, those failed in the error's ink.
        self.verdict = QLabel()
        self.verdict.setTextFormat(Qt.TextFormat.RichText)
        self.verdict.setWordWrap(True)
        self.verdict.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self._lines: list[str] = []
        self.features_button = push_button(FEATURES, self._open_features)
        self.features_button.setVisible(False)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.import_button: QPushButton = self.buttons.addButton(
            "&Import", QDialogButtonBox.ButtonRole.ActionRole
        )
        self.import_button.clicked.connect(self.import_picture)
        self.buttons.rejected.connect(self.reject)

        top = QHBoxLayout()
        top.addLayout(form)
        top.addLayout(pictures, 1)
        foot = QHBoxLayout()
        foot.addWidget(self.features_button)
        foot.addStretch(1)
        foot.addWidget(self.buttons)
        column = QVBoxLayout(self)
        column.addLayout(picked)
        column.addWidget(self.read_note)
        column.addLayout(top, 1)
        column.addWidget(self.verdict)
        column.addLayout(foot)
        self.resize(*WINDOW_SIZE)

        self._limit_fields()
        for box in (self.left, self.top):
            box.valueChanged.connect(self._changed)
        self.width_spin.valueChanged.connect(self._width_typed)
        self.height_spin.valueChanged.connect(self._height_typed)
        self.layer.currentIndexChanged.connect(self._layer_changed)
        self.size_choice.currentIndexChanged.connect(self._size_changed)
        self.colors.currentIndexChanged.connect(self._changed)
        self.keep.toggled.connect(self._keep_toggled)
        for check in (
            self.layer3,
            self.front,
            self.across,
            self.down,
            self.dither,
            self.fit,
        ):
            check.toggled.connect(self._changed)
        self.detail.valueChanged.connect(self._detail_changed)
        self.new_files.toggled.connect(self._new_files_toggled)
        self._show_size()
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
            save_folder_setting(IMPORT_KEY, chosen)
            self.set_picture(chosen)

    def choose_file(self) -> Path | None:
        """The picture file, ``None`` if canceled; a method so tests
        replace it."""
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            f"{APP_NAME} - {TITLE}",
            str(load_folder_setting(IMPORT_KEY)),
            PICTURE_FILTER,
        )
        return Path(chosen) if chosen else None

    def set_picture(self, path: Path) -> None:
        """Read the picture at ``path`` and test it; one Qt cannot read is
        said by name, and the picture before is kept. A side past
        :data:`READ_LIMIT` is shrunk as Qt reads it, the aspect kept; a
        format whose size Qt cannot tell before reading it is read whole
        and shrunk after."""
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        # The size as stored: Qt scales before it turns a picture its
        # orientation says is rotated, and the limit is the same both ways.
        stored = reader.size()
        if stored.isValid() and _past_limit(stored):
            reader.setScaledSize(_within_limit(stored))
        image = reader.read()
        if image.isNull():
            self._warn(
                f"{path.name} cannot be read as a picture.", reader.errorString()
            )
            return
        shrunk: QSize | None = None
        if stored.isValid() and _past_limit(stored):
            # Said as the picture is shown: turned where Qt turned it.
            if image.size() != _within_limit(stored):
                stored = stored.transposed()
            shrunk = stored
        elif _past_limit(image.size()):
            shrunk = image.size()
            image = image.scaled(
                _within_limit(shrunk),
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        self.picture = picture_of(image)
        self.source.setText(str(path))
        self.read_note.setText(
            f"Shrunk from {shrunk.width()} x {shrunk.height()} pixels as it was read."
            if shrunk is not None
            else ""
        )
        self.read_note.setVisible(shrunk is not None)
        self.source_box.show_image(image_of(self.picture), None)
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

    def _layer_changed(self) -> None:
        self._limit_fields()
        self._changed()

    def _size_changed(self) -> None:
        self._show_size()
        self._changed()

    def _show_size(self) -> None:
        self.form.setRowVisible(self.custom, self.size_choice.currentText() == CUSTOM)

    def _detail_changed(self, value: int) -> None:
        self.detail_value.setText(str(value))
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
        return Settings(
            self.left.value(),
            self.top.value(),
            width,
            height,
            self.across.isChecked(),
            self.down.isChecked(),
            self.dither.isChecked(),
            self.colors.currentData(),
            self.detail.value(),
            self.fit.isChecked(),
            self.layer.currentData() is LAYER3 and self.front.isChecked(),
        )

    # -- testing -----------------------------------------------------------------

    def _changed(self) -> None:
        """A setting changed: the answer on its way is dropped, and the test
        starts again once the settings have stood still."""
        if self._syncing or self.picture is None:
            return
        self._reader.forget()
        self._converter.stop()
        self._shown = None
        self.tested = None
        self.import_button.setEnabled(False)
        self.features_button.setVisible(False)
        self._say([(TESTING, None)])
        self._timer.start()

    def _new_files_toggled(self) -> None:
        """Make new files changed: the conversion shown stands, so only the
        plan is asked again; with none shown, the whole test runs again."""
        shown = self._shown
        if shown is None:
            self._changed()
            return
        self._reader.forget()
        self._converter.stop()
        self.tested = None
        self.import_button.setEnabled(False)
        self.features_button.setVisible(False)
        asked, answer = shown
        self._converted(asked._replace(new_files=self.new_files.isChecked()), answer)

    def test_now(self) -> None:
        """Test the settings as they are, now."""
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
        """The result shown and its characters said; the second ask, the
        whole plan."""
        self._shown = (asked, answer)
        self._show_result(asked, answer)
        self._say([_limit_line(characters(answer.result)), (TESTING, None)])
        result = answer.result
        self._reader.ask(
            lambda: plan(
                *asked[:5], result, new_files=asked.new_files, sizer=self.sizes
            ),
            self._planned,
            self._untested,
        )

    def _show_result(self, asked: _Asked, answer: Converted) -> None:
        """The layer drawn where the picture lies on it, across or down
        the whole layer where it repeats, over the backdrop."""
        spec, settings = asked.spec, asked.settings
        width = settings.width or asked.picture.width
        height = settings.height or asked.picture.height
        left, top = settings.left * CELL, settings.top * CELL
        right = min(spec.width, left + width)
        bottom = min(spec.height, top + height)
        if settings.repeat_across:
            left, right = 0, spec.width
        if settings.repeat_down:
            top, bottom = 0, spec.height
        image = image_of(answer.drawn).copy(left, top, right - left, bottom - top)
        self.result_box.show_image(image, QColor(*answer.backdrop))

    def _planned(self, found: Plan) -> None:
        self.tested = found
        lines: list[tuple[str, bool | None]] = [
            _limit_line(limit) for limit in found.limits
        ]
        lines += [(warning, None) for warning in found.warnings]
        if found.replaced:
            files = ", ".join(one.name for one in found.replaced)
            lines.append((REPLACES.format(files=files), None))
        if found.released:
            files = ", ".join(one.name for one in found.released)
            tileset = self._level.fields[BG3_TILESET]
            lines.append((RELEASES.format(files=files, tileset=tileset), None))
        self._say(lines)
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

    def _say(self, lines: list[tuple[str, bool | None]]) -> None:
        """Show ``lines`` as the verdict, each failed one in the error's
        ink."""
        self._lines = [text for text, _ in lines]
        ink = error_color(self.palette(), QPalette.ColorRole.Window).name()
        self.verdict.setText(
            "<br>".join(
                f'<span style="color: {ink}">{escape(text)}</span>'
                if passed is False
                else escape(text)
                for text, passed in lines
            )
        )

    def verdict_lines(self) -> list[str]:
        """The verdict as shown, a line each."""
        return list(self._lines)

    def _open_features(self) -> None:
        self._features()
        self.test_now()

    # -- importing -----------------------------------------------------------------

    def import_picture(self) -> None:
        """Stage the plan as one step and close; a refusal is said and the
        dialog stays."""
        try:
            levels = apply(self._workspace, self.tested)
        except IMPORT_REFUSALS as error:
            self._warn("The picture could not be imported.", str(error))
            return
        self._follow(levels)
        self.accept()

    def _warn(self, message: str, detail: str) -> None:
        """Say a refusal; a method so a test can hear it."""
        warn(self, message, detail)

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        # The run in flight stopped first, so the reader's thread it holds
        # ends and the reader can close.
        self._timer.stop()
        self._converter.stop()
        self._reader.close()
        self._converter.close()
        super().done(result)


def import_dialog(
    workspace: Workspace,
    pane: LevelPane,
    colors: WorkspaceColors,
    features: Callable[[], None],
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
        parent,
    )


def enable_import(button: QPushButton, level_open: bool) -> None:
    """A window's Import Image button enabled with a level open, its
    tooltip saying why it is not."""
    button.setEnabled(level_open)
    button.setToolTip(IMPORT_TIP if level_open else NO_LEVEL)


def _limit_line(limit: Limit) -> tuple[str, bool]:
    """A limit's line: its mark, then its name and its text, or its text
    alone, capitalized, where it begins with the name."""
    mark = PASSED if limit.passed else FAILED
    text = limit.text
    if text.lower().startswith(limit.name.lower()):
        return f"{mark} {text[0].upper()}{text[1:]}", limit.passed
    return f"{mark} {limit.name}: {text}", limit.passed
