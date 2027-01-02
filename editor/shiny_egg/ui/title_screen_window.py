"""Project > Title Screen: the whole screen as the cartridge draws it at an
angle and a tick, and the flat island with its objects, a world's version
and progress at a time.

A bar of the world shown, then Edit Tilemap, Edit Graphics and Edit Colors,
the ways out to the other editors, and Test Title Screen, which plays the
title or the island after the world is cleared in the test window
(:attr:`TitleScreenWindow.test_requested`). Under it three columns:
the tabs, Island, Walk, Logo, with the band's gradient as a strip of
swatches, and Sky & Timing; the flat island
(:func:`shiny_egg.title_screen.island_picture`), where the objects are
edited, taking the width; and the screen and Play
(:class:`~shiny_egg.ui.title_preview.ScreenPreview`), which the window
tells what the screen draws from. Under them the line and Revert Island.
What a world's screen draws from is read off the UI thread and kept per
world; the window follows the workspace and reads again only when that
moved. A click on the screen selects the object whose pixel is there.
Edit Tilemap and Edit Graphics ask for the editor window on
a piece's slot (:attr:`TitleScreenWindow.edit_requested`), in Tiles or in
Pixels, and Edit Colors for the Palettes window on an entry; a gradient
color is changed through the color dialog, one step. The island's objects
are edited in :class:`~shiny_egg.ui.title_island_view.IslandEditor` and the
scene in :class:`~shiny_egg.ui.title_scene_view.SceneEditor`, each edit one
step made here.

``docs/editor/title-screen.md`` "The window" is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QHideEvent
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import (
    graphics,
    palettes,
    title_behaviors,
    title_pictures,
    title_tiles,
    title_view,
    title_walk,
)
from shiny_egg import title_island as island
from shiny_egg import title_scene as scene_model
from shiny_egg import title_screen as model
from shiny_egg.asset_preview import held_graphics
from shiny_egg.play_request import TitleRun
from shiny_egg.preview import PALETTE_BLOB
from shiny_egg.project_history import edit_files
from shiny_egg.raster import Raster
from shiny_egg.tilemap_layers import EditRequest
from shiny_egg.tilemap_rows import AUTOMATIC
from shiny_egg.tilemaps import STAGED_INPUTS, Sources, sources_in
from shiny_egg.ui.color_change import ColorChange
from shiny_egg.ui.messages import push_button, scrolled
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.render import raster_to_image
from shiny_egg.ui.swatch_grid import SwatchGrid
from shiny_egg.ui.title_island_view import CANVAS as ISLAND_CANVAS
from shiny_egg.ui.title_island_view import IslandEditor
from shiny_egg.ui.title_preview import ScreenPreview
from shiny_egg.ui.title_scene_view import SceneEditor
from shiny_egg.ui.title_walk_view import WalkEditor
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.features import ADVANCED_TITLE_SCREEN_SETTINGS

TITLE = "Title Screen"
#: The header over the screen.
PREVIEW = "Preview"
READING = "Reading the title's graphics..."
#: The canvases' zoom to begin with.
START_ZOOM = 2
#: The gradient strip: its swatches a row and their side, narrow enough
#: for the tabs' column.
STRIP_COLUMNS = 16
STRIP_CELL = 16
#: The pieces the Edit buttons' menus offer, in order.
PIECES = (model.Piece.LOGO, model.Piece.SKY, model.Piece.ISLAND)
#: Edit Colors' entries: each one's text, and the entry of each version.
COLORS = (
    ("Screen", palettes.TITLE_SCREEN, palettes.TITLE_SCREEN_FINAL),
    ("Island", palettes.TITLE_ISLAND, palettes.TITLE_ISLAND_FINAL),
    ("Objects", palettes.TITLE_OBJECTS, palettes.TITLE_OBJECTS_FINAL),
)
#: Why the Edit buttons wait.
EDIT_WAITS = "Available once the title's graphics are loaded."
#: Test Title Screen's tooltip once it is offered.
TEST_TIP = "Play the shown world's title in the test window."
#: The window's size to begin with, as far as the screen allows: the
#: screen, the flat island and the tabs side by side at :data:`START_ZOOM`.
START_SIZE = (1560, 900)


def read_sources(view: WorkspaceView) -> Sources:
    """What drawing the title reads besides the files, as ``view`` has
    them: run on the reader's thread."""
    return sources_in(view)


def read_descriptors(view: WorkspaceView) -> tuple[title_pictures.Descriptor, ...]:
    """The objects' descriptors as ``view`` has them: run on the reader's
    thread."""
    return title_pictures.read_descriptors(view.read_file)


def read_slot_tables(view: WorkspaceView) -> title_behaviors.Tables:
    """The tables the slots' behaviors read: run on the reader's thread."""
    return title_behaviors.read_tables(view.read_file)


def draw(
    view: WorkspaceView,
    known: Sources,
    world: int,
    blob: bytes,
    descriptors: Sequence[title_pictures.Descriptor],
) -> tuple[title_view.Still, Raster, dict[int, tuple[Raster, tuple[int, int]]]]:
    """What world ``world``'s screen draws from, its flat island, and each
    object type's picture in its colors: run on the reader's thread."""
    still = title_view.still(view, known, world, blob, descriptors)
    return (
        still,
        still.island,
        {
            kind: title_pictures.object_picture(descriptor, still.texels, still.palette)
            for kind, descriptor in enumerate(descriptors, 1)
        },
    )


class TitleScreenWindow(ProjectWindow):
    """The title screen's pieces. Kept by the main window and given the
    workspace by :meth:`show_workspace`."""

    #: Edit Tilemap or Edit Graphics was asked for: an
    #: :class:`~shiny_egg.tilemap_layers.EditRequest` on a piece's slot.
    edit_requested = Signal(object)
    #: Edit Graphics > Objects was asked for: the textures' graphics file
    #: and the palette entry to draw it under.
    graphics_requested = Signal(object, str)
    #: An Edit Colors entry was asked for: the palette entry to show.
    palette_requested = Signal(str)
    #: Test Title Screen was asked for: a
    #: :class:`~shiny_egg.play_request.TitleRun` of the world, what to show
    #: and nothing held.
    test_requested = Signal(object)

    TITLE = TITLE

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.world = 1
        self._known: Sources | None = None
        #: The staged inputs and the features the sources were last asked
        #: with: read again when they move.
        self._sourced: tuple | None = None
        self._descriptors: tuple[title_pictures.Descriptor, ...] = ()
        #: The island's tables as last read; ``None`` where they cannot be.
        self.found: island.TitleIsland | None = None
        #: Yoshi's walks as last read; ``None`` where they cannot be.
        self.walks: tuple[tuple[title_walk.Point, ...], ...] | None = None
        #: The scene as last read; ``None`` where it cannot be.
        self.scene: scene_model.Scene | None = None
        #: The palette blob's document as last read, its blob, and the
        #: gradient's colors with their blob offsets.
        self._text: bytes | None = None
        self._blob = b""
        self._stock = b""
        self.gradient: tuple[int, ...] = ()
        self._offsets: tuple[int, ...] = ()
        #: Each world's pictures with what they were drawn from: what its
        #: screen draws from, the flat island and each object type's picture.
        self._pictures: dict[int, tuple[tuple, tuple]] = {}
        #: The world and start angle the Angle slider was last set to.
        self._started: tuple[int, int] | None = None
        self._sourcer = self._reader_for()
        self._drawer = self._reader_for()
        self._color_change = ColorChange(self, self.refresh, model.GRADIENT_STEP)

        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.world_box = QComboBox()
        for world in range(1, island.WORLDS + 1):
            self.world_box.addItem(f"World {world}", world)
        self.world_box.activated.connect(lambda at: self.show_world(at + 1))
        bar.addWidget(self.world_box)
        self.edit_tilemap_button, self.tilemap_menu = self._edit_button(
            "Edit &Tilemap", pixels=False
        )
        self.edit_graphics_button, self.graphics_menu = self._edit_button(
            "Edit &Graphics", pixels=True
        )
        self.graphics_menu.addSeparator()
        self.graphics_menu.addAction("Objects").triggered.connect(
            lambda _=False: self.edit_object_graphics()
        )
        self.edit_colors_button = QPushButton("Edit C&olors")
        self.edit_colors_button.setAutoDefault(False)
        self.edit_colors_button.setToolTip(
            "Open the shown version's colors in Project > Palettes."
        )
        self.colors_menu = QMenu(self.edit_colors_button)
        for at, (text, *_entries) in enumerate(COLORS):
            self.colors_menu.addAction(text).triggered.connect(
                lambda _=False, at=at: self.edit_colors(at)
            )
        self.edit_colors_button.setMenu(self.colors_menu)
        # Every letter of "Test Title Screen" is another control's mnemonic.
        self.test_button = QPushButton("Test Title Screen")
        self.test_button.setAutoDefault(False)
        self.test_menu = QMenu(self.test_button)
        self.test_menu.setToolTipsVisible(True)
        self.test_title_row = self.test_menu.addAction("Title")
        self.test_title_row.triggered.connect(lambda _=False: self.test(False))
        self.test_cleared_row = self.test_menu.addAction("")
        self.test_cleared_row.triggered.connect(lambda _=False: self.test(True))
        self.test_menu.aboutToShow.connect(self._name_test_rows)
        self.test_button.setMenu(self.test_menu)
        self._name_test_rows()
        for button in (
            self.edit_tilemap_button,
            self.edit_graphics_button,
            self.edit_colors_button,
            self.test_button,
        ):
            bar.addWidget(button)
        bar.addStretch(1)
        layout.addLayout(bar)
        self._can_edit()

        self.split = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(self.split, 1)
        self.islands = IslandEditor(self)
        self.islands.edit.connect(self._apply)
        self.islands.said.connect(self._say)
        self.island_view = self.islands.view
        self.island = self.islands.canvas

        self.preview = ScreenPreview(self.islands, self._reader_for(), START_ZOOM, self)
        self.preview.picked.connect(self.islands.select)
        self.preview.failed.connect(self._failed)
        self.preview.said.connect(self._say)
        self.islands.redrawn.connect(self.preview.ask_frame)
        screen_column = QWidget()
        column = QVBoxLayout(screen_column)
        column.setContentsMargins(0, 0, 0, 0)
        self.preview_header = QLabel(PREVIEW)
        # As tall as the flat island's row of controls, so the two canvases
        # start level.
        self.preview_header.setFixedHeight(self.islands.controls.sizeHint().height())
        column.addWidget(self.preview_header)
        column.addWidget(self.preview.canvas)
        column.addWidget(self.preview.controls, 1)

        self.strip = SwatchGrid(STRIP_COLUMNS, cell=STRIP_CELL)
        self.strip.activated.connect(self.change_color)
        self.scenes = SceneEditor(self.strip, self)
        self.scenes.edit.connect(self._apply)
        self.walk = WalkEditor(self.islands, self)
        self.walk.edit.connect(self._apply)
        self.walk.said.connect(self._say)
        self.tabs = QTabWidget()
        self.tabs.addTab(scrolled(self.islands.side), "&Island")
        self.walk_tab = scrolled(self.walk.page)
        self.tabs.addTab(self.walk_tab, "&Walk")
        self.tabs.addTab(scrolled(self.scenes.logo), "&Logo")
        self.tabs.addTab(scrolled(self.scenes.timing), "Sky && Ti&ming")
        self.tabs.currentChanged.connect(
            lambda _at: self.walk.set_on(self.tabs.currentWidget() is self.walk_tab)
        )
        for column in (self.tabs, self.islands.area, screen_column):
            self.split.addWidget(column)
        for at, stretch in enumerate((0, 1, 0)):
            self.split.setCollapsible(at, False)
            self.split.setStretchFactor(at, stretch)

        self.island_view.set_zoom(START_ZOOM)

        bottom = QHBoxLayout()
        self.line = QLabel()
        self.line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        bottom.addWidget(self.line, 1)
        self.revert_button = push_button(
            "&Revert Island",
            self.revert_island,
            "Revert to the stock version of the island.",
        )
        bottom.addWidget(self.revert_button)
        layout.addLayout(bottom)
        screen = self.screen().availableGeometry()
        self.resize(
            min(START_SIZE[0], screen.width()), min(START_SIZE[1], screen.height())
        )
        self._fit_columns()

    def _edit_button(self, text: str, pixels: bool) -> tuple[QPushButton, QMenu]:
        button = QPushButton(text)
        button.setAutoDefault(False)
        menu = QMenu(button)
        for piece in PIECES:
            entry = menu.addAction(piece.value)
            entry.triggered.connect(
                lambda _=False, piece=piece: self.edit(piece, pixels)
            )
        button.setMenu(menu)
        return button, menu

    def _fit_columns(self) -> None:
        """The screen's column, the right one, as wide as its picture at its
        zoom, the flat island's as wide as its own, and the tabs, at the
        left, the rest, at least their widest page; the flat island gives up
        what is short."""
        view = self.island_view
        bar = view.verticalScrollBar().sizeHint().width()
        screen = round(title_view.WIDTH * self.preview.canvas.magnification.logical)
        middle = (
            round(ISLAND_CANVAS[0] * view.canvas.magnification.logical)
            + bar
            + 2 * view.frameWidth()
        )
        margins = self.layout().contentsMargins()
        width = (
            self.width()
            - margins.left()
            - margins.right()
            - 2 * self.split.handleWidth()
        )
        pages = [self.tabs.widget(at) for at in range(self.tabs.count())]
        least = (
            max(page.widget().sizeHint().width() for page in pages)
            + bar
            + self.tabs.sizeHint().width()
            - pages[0].sizeHint().width()
        )
        tabs = max(least, width - screen - middle)
        self.split.setSizes([tabs, width - screen - tabs, screen])

    # -- following the workspace ---------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self._text = None
        self._stock = palettes.blob(
            workspace.project.stock(palettes.DOCUMENT).decode("utf-8")
        )

    def _subscribe(self, workspace: Workspace) -> None:
        """Its pending changes and the disk under it, a feature switched,
        make the window :meth:`stale`."""
        self._following.follow(workspace, changed=self.stale, inputs_changed=self.stale)

    def _shown(self) -> None:
        """The title's sources are read again at each showing."""
        self._known = None
        self._pictures = {}
        self.preview.still = None
        self._can_edit()
        self._read_sources()

    def _sources_input(self) -> tuple:
        """What the sources read as the workspace has it: the staged inputs
        (:data:`~shiny_egg.tilemaps.STAGED_INPUTS`), the tile slots' table
        among them, and the features."""
        view = self._workspace.view()
        return (
            *(view.read_file(path) for path in STAGED_INPUTS),
            self._workspace.project.feature_state,
        )

    def _read_sources(self) -> None:
        """Read the sources off the UI thread; those read stay until they
        land."""
        self._sourced = self._sources_input()
        view = self._workspace.view()
        self._sourcer.ask(
            lambda: (
                read_sources(view),
                read_descriptors(view),
                read_slot_tables(view),
            ),
            self._sources_read,
            self._failed,
        )

    @property
    def reading(self) -> bool:
        """The sources or a picture are on their way."""
        return self._sourcer.reading or self._drawer.reading or self.preview.reading

    def _reread(self) -> None:
        """Read the island's tables, the walks, the tile slots, the scene and
        the colors again, the sources and the pictures where what they are
        drawn from moved, and show them."""
        try:
            self.found = island.read(self._workspace.read_file)
        except ValueError as error:
            self.found = None
            self._say(f"The title island's tables cannot be read: {error}")
        try:
            self.walks = title_walk.read(self._workspace.read_file)
        except ValueError as error:
            self.walks = None
            self._say(f"Yoshi's walks cannot be read: {error}")
        self.islands.versions_on = ADVANCED_TITLE_SCREEN_SETTINGS.on(
            self._workspace.project.feature_state
        )
        self._show_tiles()
        if self._sourced is not None and self._sources_input() != self._sourced:
            self._read_sources()
        self._follow_start()
        try:
            self.scene = scene_model.read(self._workspace.read_file)
        except ValueError as error:
            self.scene = None
            self._say(f"The title's scene cannot be read: {error}")
        self.preview.set_scene(self.scene)
        self.scenes.show_scene(self.scene)
        text = self._workspace.read_file(PALETTE_BLOB.path)
        if text != self._text:
            try:
                decoded = text.decode("utf-8")
                blob = palettes.blob(decoded)
                offsets = model.gradient_offsets(decoded)
            except ValueError as error:
                self._text = None
                self._say(f"The title's colors cannot be read: {error}")
                return
            self._text, self._blob, self._offsets = text, blob, offsets
            self.gradient = model.gradient(blob, offsets)
            self.preview.gradient = self.gradient
            self._fill_strip()
        self._ask_pictures()

    def _fill_strip(self) -> None:
        edited = palettes.changed(self._blob, self._stock) if self._stock else {}
        swatches = [
            palettes.Swatch(
                word,
                offset,
                f"Title letter band, color {index} of {model.GRADIENT_COLORS}",
                offset in edited,
            )
            for index, (word, offset) in enumerate(
                zip(self.gradient, self._offsets, strict=True)
            )
        ]
        self.strip.set_rows(
            [
                swatches[at : at + STRIP_COLUMNS]
                for at in range(0, len(swatches), STRIP_COLUMNS)
            ]
        )

    @property
    def color_dialog(self) -> QColorDialog | None:
        """The color dialog, while a gradient color is being changed."""
        return self._color_change.dialog

    def change_color(self, index: int) -> None:
        """Put the color dialog up for the gradient's color ``index``: one
        :data:`~shiny_egg.title_screen.GRADIENT_STEP` on OK."""
        self._color_change.start(
            self._workspace, self._offsets[index], self.gradient[index]
        )

    # -- the pictures ------------------------------------------------------------

    def _sources_read(self, read: tuple) -> None:
        self._known, self._descriptors, self.preview.slot_tables = read
        self._can_edit()
        self._show_tiles()
        self._ask_pictures()

    def _show_tiles(self) -> None:
        """The Logo tab's tile slots as the workspace reads them, offering
        the catalog the sources read where the feature is on or a slot
        names a file; said where they cannot be read."""
        on = ADVANCED_TITLE_SCREEN_SETTINGS.on(self._workspace.project.feature_state)
        try:
            slots = title_tiles.tile_slots(self._workspace.read_file)
        except ValueError as error:
            slots = None
            self._say(f"The title's tile slots cannot be read: {error}")
        named = slots is not None and any(one is not None for one in slots)
        files = (
            self._known.graphics if self._known is not None and (on or named) else ()
        )
        self.scenes.show_tiles(slots, files, on)

    def _failed(self, error: Exception) -> None:
        self._say(f"The title cannot be drawn: {error}")

    def _can_edit(self) -> None:
        """Offer the Edit buttons once the sources are read."""
        ready = self._known is not None
        for button, tip in (
            (self.edit_tilemap_button, "Open a piece in the Tilemap Editor"),
            (self.edit_graphics_button, "Open a piece's graphics in the Pixel Editor"),
            (self.test_button, TEST_TIP),
        ):
            button.setEnabled(ready)
            button.setToolTip(tip if ready else EDIT_WAITS)

    def edit(self, piece: model.Piece, pixels: bool) -> None:
        """Ask for the editor window on ``piece`` of the shown world's
        version, in Pixels with ``pixels``, under the screen's own
        colors."""
        try:
            shown = model.version(self._workspace.read_file, self.world)
            slots = model.pieces(self._known, shown)
        except ValueError as error:
            self._say(f"The title cannot be edited: {error}")
            return
        self.edit_requested.emit(
            EditRequest(self._known, slots[piece], AUTOMATIC, pixels)
        )

    def _name_test_rows(self) -> None:
        """Test Title Screen's rows say the shown world."""
        world = self.world
        self.test_title_row.setToolTip(
            f"Play World {world}'s title in the test window, with the stars of "
            "worlds 1 to the Star count"
            + (
                " and 6-8 cleared while it is checked"
                if world == island.FINAL_WORLD
                else ""
            )
            + "."
        )
        self.test_cleared_row.setText(f"After World {world} Is Cleared")
        self.test_cleared_row.setToolTip(
            f"Play the island after World {world} is cleared, in the test window: "
            "Yoshi's walk, the castle's explosion and the flag."
        )

    def test(self, cleared: bool) -> None:
        """Ask for the shown world's title in the test window, as the screen
        shows it; or with ``cleared`` the island after the world is
        cleared."""
        if cleared:
            asked = TitleRun(self.world, cleared=True)
        else:
            asked = TitleRun(
                self.world,
                stars=self.preview.controls.star_count.value(),
                final_cleared=self.islands.final_cleared,
            )
        self.test_requested.emit(asked)

    def _picture_key(self, world: int) -> tuple:
        """What world ``world``'s pictures are drawn from and may change:
        the colors, its tilemaps, and the graphics, the objects' textures
        among them, the overlay's stamps and the staged changes alike."""
        read = self._workspace.read_file
        scene = model.version_scene(self._known, model.version(read, world))
        files = [one for one in self._known.files if scene in one.scenes]
        files.append(title_pictures.texture_file(self._known.graphics))
        return (
            scene,
            *(read(path) for path in title_view.STILL_INPUTS),
            self._blob,
            graphics.stamps(self._workspace.project),
            held_graphics(self._workspace.view()),
            *(read(one.relative) for one in files),
        )

    def _ask_pictures(self) -> None:
        """Show the world's pictures, read again only when what they are
        drawn from moved."""
        if self._known is None or self._text is None:
            return
        world = self.world
        try:
            key = self._picture_key(world)
        except ValueError as error:
            self._failed(error)
            return
        kept = self._pictures.get(world)
        if kept is not None and kept[0] == key:
            self._show_pictures()
            return
        known, blob, descriptors = self._known, self._blob, self._descriptors
        view = self._workspace.view()
        self.line.setText(READING)
        self._drawer.ask(
            lambda: draw(view, known, world, blob, descriptors),
            lambda drawn: self._drawn(world, key, drawn),
            self._failed,
        )

    def _drawn(self, world: int, key: tuple, drawn: tuple) -> None:
        still, flat, objects = drawn
        pictures = {
            kind: (raster_to_image(picture), anchor)
            for kind, (picture, anchor) in objects.items()
        }
        self._pictures[world] = (key, (still, raster_to_image(flat), pictures))
        if world == self.world:
            self.preview.still = still
            self._show_pictures()

    def _show_pictures(self) -> None:
        _, flat, objects = self._pictures[self.world][1]
        version = model.version(self._workspace.read_file, self.world)
        self.line.setText(f"World {self.world} shows {version.value}.")
        self.islands.show_island(self.world, self.found, flat, objects)
        self.walk.show_walk(self.world, self.found, self.walks)
        self.preview.ask_frame()

    # -- showing ---------------------------------------------------------------

    def show_world(self, world: int) -> None:
        """Show world ``world``'s version."""
        if world != self.world:
            self.world = world
            self._name_test_rows()
            kept = self._pictures.get(world)
            self.preview.show_world(world, None if kept is None else kept[1][0])
        self.world_box.setCurrentIndex(world - 1)
        self._follow_start()
        self._ask_pictures()

    def _follow_start(self) -> None:
        """Set the angle to the world's start angle when the world or its
        start angle changed since the last time."""
        if self.found is None:
            return
        start = self.found.angles[self.world - 1] & 0xFF
        if self._started != (self.world, start):
            self._started = (self.world, start)
            self.preview.controls.angle.setValue(start)

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802 - Qt's name
        self.preview.stop()
        super().hideEvent(event)

    def _say(self, text: str) -> None:
        self.line.setText(text)

    # -- the island's edits ------------------------------------------------------

    def _apply(self, make: Callable, label: str) -> None:
        """Make one step called ``label`` of the edit ``make`` answers; what
        the model refuses is said in the line and nothing is made."""
        try:
            texts = make(self._workspace.read_file)
        except ValueError as error:
            self.islands.show_island(
                self.world, self.found, self.islands.map_image, self.islands.pictures
            )
            self.scenes.show_scene(self.scene)
            self._show_tiles()
            self.walk.show_walk(self.world, self.found, self.walks)
            self._say(str(error))
            return
        edit_files(self._workspace, texts, label)
        self.refresh()

    def revert_island(self) -> None:
        """Every title island table back to the original game's, once asked:
        one step."""
        if not self._confirm(
            "Revert the title island?",
            (
                "These go back to the original game's, as one step:\n"
                "• Objects, slots and castles\n"
                "• Start angles, Yoshi positions and walks\n"
                "• Versions and extra tile files"
            ),
            "Revert Island",
        ):
            return
        stock = self._workspace.project.stock
        self._apply(lambda read: model.reverted(read, stock), island.REVERT_STEP)

    def edit_object_graphics(self) -> None:
        """Ask for the Pixel Editor on the objects' textures, under the
        shown world's objects' colors."""
        self.graphics_requested.emit(
            title_pictures.texture_file(self._known.graphics),
            island.object_colors(self._night()),
        )

    def edit_colors(self, at: int) -> None:
        """Ask for the Palettes window on the shown version's entry of
        :data:`COLORS` ``at``."""
        _text, normal, final = COLORS[at]
        self.palette_requested.emit(final if self._night() else normal)

    def _night(self) -> bool:
        return island.final(self._workspace.read_file, self.world)
