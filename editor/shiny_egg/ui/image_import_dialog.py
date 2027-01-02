"""Import Image…, opened from Level > Level Graphics and Project > Tilemaps
for the current level: a picture file made the level's Layer 2 or Layer 3,
tested before anything is staged.

What it shares with the Tilemap Editor's is
:class:`~shiny_egg.ui.image_import_base.PictureImportDialog`.
:class:`ImportImageDialog` shows the settings of
:class:`shiny_egg.image_import.Settings` with an alignment that places the
picture, Make new files and which entry a made palette is written over, the
picture, the whole layer
(:class:`~shiny_egg.ui.image_import_preview.LayerView`), and the verdict: a
line a :class:`~shiny_egg.image_import_level.Limit` passed or failed, the
warnings, and beside them the files the import writes and takes away, a line
each. The test runs off the UI thread in two asks of one
:class:`~shiny_egg.ui.reader.Reader`, started again
:data:`~shiny_egg.ui.image_import_parts.DEBOUNCE_MS` after a setting last
changed, the layer showing the picture placed by Qt meanwhile: the conversion,
which shows the layer drawn and the characters' line, then the whole
:func:`~shiny_egg.image_import_level.plan`, whose room can take a minute on a
cold compile cache. A choice the engine does not take (Make new files, or one
make choice of Colors for the other) asks only the plan again. The conversion
and the plan's compression of the import's files run in interpreters of their
own, the dialog's :class:`~shiny_egg.image_import_converter.Converter`, stopped
when the settings change. Import stages a plan that passes as one step
(:func:`~shiny_egg.image_import_level.apply`) and closes; the windows that show
the level follow the workspace's change, as they do a choice of file, and the
level's open tab is made anew where its header changed; where the level shows
the import only after a build, the window offers to save and build.

:func:`import_dialog` builds it for a window and :func:`enable_import`
sets the window's button.

``docs/editor/image-import.md`` "The dialog" is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from html import escape
from pathlib import PurePosixPath
from typing import NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import (
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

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
    Settings,
)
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
from shiny_egg.ui.image_import_base import CUSTOM, ORIGINAL, PictureImportDialog
from shiny_egg.ui.image_import_parts import (
    COLORS_TIP,
    MAKE_PALETTE,
    TESTING,
    choice_box,
    image_of,
    largest,
    limit_line,
    status_label,
    verdict_of,
)
from shiny_egg.ui.image_import_preview import preview_image
from shiny_egg.ui.level_current import level_current
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import FEATURES, push_button
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.added_graphics import TILEMAP
from yi_tools.scroll_settings import ScrollSettingsError

#: The windows' button's tooltip, and why it is disabled.
IMPORT_TIP = (
    "Import a picture file as the current level's Layer 2 or Layer 3.\n"
    "The dialog shows the result before anything changes."
)
NO_LEVEL = "Open a level to import a picture into it."
#: The size choices, in the combo's order.
FIT_WIDTH = "Fit the layer's width"
FIT_SCREEN = "Fit one screen"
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
REFUSALS = (
    LevelSettingsError,
    GraphicsError,
    ScrollSettingsError,
    ProjectError,
    BuildError,
    OSError,
)
#: What staging the import may be refused with.
IMPORT_REFUSALS = (LevelSettingsError, GraphicsError, ScrollSettingsError)
#: The dialog's size to begin with, in pixels.
WINDOW_SIZE = (900, 620)

LAYER_TIP = "The layer the picture becomes."
LAYER3_TIP = (
    "Give the picture 128 more cells, taken from Layer 3.\n"
    "Layer 3 is turned off for this level."
)
FRONT_TIP = (
    "Where the picture is drawn:\n"
    "• Checked: in front of everything else in the level, sprites included\n"
    "• Unchecked: behind the other layers"
)
LEFT_TIP = (
    "Space between the layer's left edge and the picture, in 16-pixel tiles.\n"
    "Typing a number turns the alignment off."
)
TOP_TIP = (
    "Space between the layer's top edge and the picture, in 16-pixel tiles.\n"
    "Typing a number turns the alignment off."
)
SIZE_TIP = "The picture's size on the layer.\nOne screen is 256 x 224 pixels."
ACROSS_TIP = "Repeat the picture side by side across the layer's whole width."
DOWN_TIP = "Repeat the picture one above another down the layer's whole height."
MATCH_COLORS = "Match the level's colors"
MAKE_OWN_PALETTE = "Make a palette over the level's own"
MATCH_TIP = (
    "Use the colors the level already has for the layer.\nNo color of the game changes."
)
MAKE_TIP = (
    "Make the layer's colors from the picture.\n"
    "• They go in a palette no level uses, and the level header is set to it\n"
    "• With none free, they replace the level's own palette, in every level that "
    "shares it"
)
MAKE_OWN_TIP = (
    "Make the layer's colors from the picture, replacing the palette the level "
    "already uses.\n"
    "Every level that shares the palette changes too."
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
    "• Checked: the picture gets new graphics and tilemap files, and the files of "
    "the level's last import stay as they are\n"
    "• Unchecked: the files of the level's last import are replaced"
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


class ImportImageDialog(PictureImportDialog):
    """Import Image for ``level`` of ``workspace``. ``features`` opens
    Project > Features and returns once it closes, when the test runs
    again; ``follow`` is handed the levels whose files the import staged,
    whose open tabs are made anew from them (``LevelPane.follow_files``);
    ``save_and_build`` offers to save and build once an import closes the
    dialog and the level shows it only after a build
    (:func:`~shiny_egg.settings_preview.needs_build`). Accepted once the
    import is staged."""

    left_tip = LEFT_TIP
    top_tip = TOP_TIP
    size_tip = SIZE_TIP
    refusals = REFUSALS
    tested: Plan | None

    def __init__(
        self,
        workspace: Workspace,
        level: LevelCurrent,
        features: Callable[[], None],
        follow: Callable[[tuple[int, ...]], None],
        save_and_build: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent, level.heading, SIZES, CELL)
        self._workspace = workspace
        self._level = level
        self._features = features
        self._follow = follow
        self._save_and_build = save_and_build
        #: What the conversion shown was asked with, and its answer, while
        #: the settings it was asked with stand.
        self._shown: tuple[_Asked, Converted] | None = None
        self.layer = QComboBox()
        for spec in LAYERS:
            self.layer.addItem(spec.name, spec)
        self.layer.setToolTip(LAYER_TIP)
        self.layer3 = self._check("Use Layer 3's cells", LAYER3_TIP)
        self.front = self._check("In front of the level", FRONT_TIP)
        self.align.set_alignment(Alignment.TOP_LEFT)
        self.across = self._check("Repeat across", ACROSS_TIP)
        self.down = self._check("Repeat down", DOWN_TIP)
        self.colors = choice_box(
            [(c.text, c, c.tip) for c in COLOR_CHOICES], COLORS_TIP
        )
        self.new_files = self._check("Make new files", NEW_FILES_TIP)
        form = self.form
        form.addRow("Layer", self.layer)
        form.addRow("", self.layer3)
        form.addRow("", self.front)
        self._add_place_rows()
        form.addRow("", self.across)
        form.addRow("", self.down)
        form.addRow("Colors", self.colors)
        self._add_drawing_rows()
        form.addRow("", self.new_files)

        #: What the layer view's picture was last placed by.
        self._placing: tuple | None = None
        #: Beside the verdict, the files a tested plan changes, a line each.
        self.file_list = status_label()
        self._file_lines: list[str] = []
        self.features_button = push_button(FEATURES, self._open_features)
        self.features_button.setVisible(False)

        # The settings and the pictures keep the height of every setting
        # shown; the status under them takes the rest of the window's.
        self.upper = QWidget()
        top = QHBoxLayout(self.upper)
        top.setContentsMargins(0, 0, 0, 0)
        top.addLayout(form)
        top.addLayout(self._pictures(), 1)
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
        column.addLayout(
            self._source_row("File", push_button("&Choose...", self._choose))
        )
        column.addWidget(self.read_note)
        column.addWidget(self.upper)
        column.addWidget(self.status, 1)
        column.addLayout(foot)
        self.upper.setFixedHeight(self.upper.sizeHint().height())
        self.resize(*WINDOW_SIZE)

        self._limit_fields()
        self.layer.currentIndexChanged.connect(self._layer_changed)
        self.colors.currentIndexChanged.connect(self._colors_changed)
        for check in (self.layer3, self.front, self.across, self.down):
            check.toggled.connect(self._changed)
        self.new_files.toggled.connect(self._plan_changed)
        self._start()

    @property
    def spec(self) -> LayerSpec:
        """The layer chosen, with Layer 3's characters where they are
        asked for and it takes them."""
        layer = self.layer.currentData()
        if layer in WITH_LAYER3 and self.layer3.isChecked():
            return WITH_LAYER3[layer]
        return layer

    # -- the settings ------------------------------------------------------------

    def _limit_fields(self) -> None:
        """Offer Layer 3's characters only to a layer that takes them, and In
        front of the level only to Layer 3; hold the rest to the layer."""
        self.form.setRowVisible(self.layer3, self.layer.currentData() in WITH_LAYER3)
        self.form.setRowVisible(self.front, self.layer.currentData() is LAYER3)
        super()._limit_fields()

    def _opening_choice(self, fits: bool) -> str:
        return ORIGINAL if fits else FIT_SCREEN

    def _fitted(self, chosen: str) -> tuple[int, int]:
        """The layer's width, the picture's shape kept and its foot cut where
        it runs past the layer; or one screen."""
        picture = self.picture
        if chosen == FIT_WIDTH:
            width = self.spec.width
            return width, max(1, round(picture.height * width / picture.width))
        return largest(picture, SCREEN_WIDE, SCREEN_TALL)

    def _show_empty(self) -> None:
        empty = QImage(self.spec.width, self.spec.height, QImage.Format.Format_ARGB32)
        empty.fill(Qt.GlobalColor.transparent)
        self.layer_view.show_placed(empty, None)

    def _show_placed(self, size: tuple[int, int]) -> None:
        spec, settings = self.spec, self.settings()
        # A setting that moves nothing (Detail, Dither, Colors, Edge colors)
        # keeps the layer shown, drawn or not, until the test draws it again.
        placing = (
            self.picture,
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
            preview_image(self._source_image, spec, settings, size), self._ring(size)
        )

    def _colors_changed(self) -> None:
        """Colors changed: Edge colors is offered only to a made palette."""
        self.edge.setEnabled(self.colors.currentData().making)
        self._plan_changed()

    def _layer_changed(self) -> None:
        self._limit_fields()
        self._changed()

    def settings(self) -> Settings:
        """The settings as the fields have them."""
        own = self.picture is None or self.size_choice.currentText() == ORIGINAL
        width, height = (None, None) if own else self.picture_size()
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

    def _stop(self) -> None:
        super()._stop()
        self._shown = None
        self.features_button.setVisible(False)

    def _plan_changed(self) -> None:
        """Make new files or Colors changed: where the engine's settings
        stand, the conversion shown does, so only the plan is asked again;
        else, or with none shown, the whole test runs again."""
        shown = self._shown
        if shown is None or shown[0].settings != self.settings():
            self._changed()
            return
        self._stop()
        asked, answer = shown
        self._converted(
            asked._replace(
                new_files=self.new_files.isChecked(),
                own_palette=self.colors.currentData().own,
            ),
            answer,
        )

    def _ask(self) -> None:
        """The first ask: the conversion, which shows the result."""
        asked = _Asked(
            self._workspace.view(),
            self._level,
            self.spec,
            self.picture,
            self.settings(),
            self.new_files.isChecked(),
            self.colors.currentData().own,
        )
        self._reader.ask(
            lambda: converted(*asked[:5], self.engine),
            lambda answer: self._converted(asked, answer),
            self._untested,
        )

    def sizes(self, streams: Sequence[tuple[PurePosixPath, bytes]]) -> tuple[int, ...]:
        """The import's own files compressed for the plan's room, in the
        converter's interpreters; asked on the reader's thread. A method so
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
        self._say(verdict_of(found), self._files_said(found))
        self.import_button.setEnabled(found.passed)
        self.features_button.setVisible(
            any(
                not limit.passed and limit.fix == FEATURES_MENU
                for limit in found.limits
            )
        )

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
        """Show ``lines`` as the verdict, and ``files`` beside it, each list
        under its heading, hidden with none."""
        self._file_lines = [line for _, listed in files for line in listed]
        self.file_list.setText(
            "<br><br>".join(
                "<br>".join([f"<b>{escape(heading)}</b>", *map(escape, listed)])
                for heading, listed in files
            )
        )
        self.file_list.setVisible(bool(files))
        super()._say(lines)
        # The window grows to hold what is said, and never shrinks under
        # the pointer: the status takes whatever height is left over.
        needed = self.layout().totalHeightForWidth(self.width())
        if self.height() < needed:
            self.resize(self.width(), needed)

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
