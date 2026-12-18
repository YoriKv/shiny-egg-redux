"""The editor window: one window, two modes -- Tiles, which places tilemap
words, and Pixels, which paints the graphics they draw.

What is open is one of two things. **A tilemap session**
(:class:`~shiny_egg.ui.tilemap_session.TilemapSession`), opened from
Project > Tilemaps and Project > World Map (:meth:`EditorWindow.open_tilemap`):
the BG slots, the views and the Tiles tools, and in Pixels the layer on view
painted as the files' characters; the two modes are one document, with one
undo order and one Save. **A picture alone**, opened from Project >
Graphics (:meth:`EditorWindow.open_file`, :meth:`EditorWindow.open_area`)
and Project > World Map (:meth:`EditorWindow.open_icons`): Pixels only, its
undo and Save the pixels pane's. Opening either over the other settles the
open one first.

The window owns what is one: the mode switch (the Tiles and Pixels buttons,
and E), the slot boxes and the palette picker, the header row of the view
buttons, Undo, Redo and the zoom (:attr:`EditorWindow.bar`, which heads the
canvas's column of the pane on view), the two status lines, the refusal
line, Save and Close. The
modes' canvases, rails, side panels and keys are the panes'
(:class:`~shiny_egg.ui.tiles_pane.TilesPane`,
:class:`~shiny_egg.ui.pixels_pane.PixelsPane`); a pane's keys are live only
while its mode is on. A switch lands pixels in the air, puts down the hand
and a stroke under way, and keeps the picture pixel at the middle of the
view where it was, at the one zoom.

**One undo order**: the tilemap document's history and the pixel tools'
share the session's :class:`~shiny_egg.history.Clock`, and Undo and Redo
cross whichever step is newer, or older (:class:`~shiny_egg.history.Crossing`),
switching to the mode and the layer it was made on; a step made in both at
once (an import, :meth:`EditorWindow.import_tiles`) is crossed in both, in
Tiles. **Import Image**
(:class:`~shiny_egg.ui.tilemap_import_dialog.TilemapImportDialog`) makes a
picture a box of the layer on view as one such step. **One Save** writes
the unsaved tilemaps and the changed graphics files in one
:meth:`~shiny_egg.workspace.Workspace.save_staged`.

``docs/editor/tilemap-editor.md`` is the design; Pixels mode's is
``docs/editor/pixel-editor.md``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.graphics import GraphicsError, GraphicsFile
from shiny_egg.history import Crossing
from shiny_egg.layer_area import LayerArea, TileKey
from shiny_egg.level_colors import LevelCurrent, WorkspaceColors
from shiny_egg.level_icons import LevelIcons
from shiny_egg.pixel_documents import (
    AreaDocument,
    FileDocument,
    IconsDocument,
    PixelDocument,
)
from shiny_egg.project import Project
from shiny_egg.tilemap_layers import LAYERS, EditRequest
from shiny_egg.ui import pixels_pane, tiles_pane
from shiny_egg.ui.document_window import DocumentWindow, History
from shiny_egg.ui.file_list import PALETTE_SAMPLE, ROW_SAMPLE
from shiny_egg.ui.image_import_parts import IMPORT_IMAGE
from shiny_egg.ui.keys import (
    ACTUAL_SIZE_KEY,
    REDO_KEYS,
    ZOOM_IN_KEYS,
    ZOOM_OUT_KEY,
    Keys,
    window_keys,
)
from shiny_egg.ui.level_current import ColorFollower
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import Choice, note, push_button
from shiny_egg.ui.pixels_pane import PixelsPane, Usage
from shiny_egg.ui.searchable_combo import SearchableComboBox
from shiny_egg.ui.settings import load_int_setting, save_int_setting
from shiny_egg.ui.sheet_marks import MarkedArea
from shiny_egg.ui.tile_sheet import zoom_box
from shiny_egg.ui.tilemap_import_dialog import TilemapImportDialog
from shiny_egg.ui.tilemap_session import TOGETHER, VIEW_NAMES, TilemapSession
from shiny_egg.ui.tiles_pane import TilesPane
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.workspace import Workspace


class Mode(Enum):
    """What the window edits: tilemap words, or the pixels they draw."""

    TILES = "Tiles"
    PIXELS = "Pixels"


#: The window's title in each mode.
TITLES = {Mode.TILES: "Tilemap Editor", Mode.PIXELS: "Pixel Editor"}
MODE_TIPS = {
    Mode.TILES: "Place tiles on the layer shown (E)",
    Mode.PIXELS: "Paint the pixels of the layer shown (E)",
}
#: Said on the Tiles button, the slot boxes and the view buttons with a
#: picture alone open.
NO_TILEMAP = (
    "This picture has no tilemap: open one from Project > Tilemaps or "
    "Project > World Map to place tiles."
)
#: The Import Image button's tooltip, and why it is disabled with nothing
#: open.
IMPORT_TIP = (
    "Make a picture a box of tiles of the layer shown, writing the cells "
    "they draw, tested before anything changes"
)
NOTHING_OPEN = (
    "Open a tilemap from Project > Tilemaps or Project > World Map to import "
    "a picture into it."
)
#: The Save button's tooltip, with a tilemap session open or not.
SAVE_TIPS = {
    True: "Save the tilemaps and the pictures edited here to the project",
    False: "Save this picture to the project",
}
#: Said when edits the window's undo held steps of were discarded.
DISCARDED_OVER = "Edits discarded. This window's undo history is cleared."
#: Said when Undo or Redo crossed a step of the other mode, into it.
CROSSED_BACK = "Undid {label}."
CROSSED_ON = "Redid {label}."
#: Said once an area is open.
AREA_OPENED = (
    "{tiles} tiles from {files}. {locked} hatched tiles are in no graphics "
    "file and cannot be painted."
)
#: Said once the level pictures are open.
ICONS_OPENED = (
    "Every world's level pictures, in World {world}'s colors: {tiles} tiles "
    "from {files}. {locked} hatched tiles are in no graphics file and cannot be "
    "painted."
)
#: The zooms offered, and the one the window opens at the first time: a
#: pixel is a unit here, so the ladder goes further than a sheet's.
ZOOMS: tuple[float, ...] = (1 / 4, 1 / 2, 1, 2, 3, 4, 6, 8, 12, 16)
DEFAULT_ZOOM = 4
ZOOM_KEY = "pixel-editor/zoom"
SLOT_SAMPLE = "LZ2 $7C: World 1's map, BG1"
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 820


class EditorWindow(DocumentWindow):
    """The project's tilemaps and pictures, edited. Kept by the main window
    and given the workspace by :meth:`show_workspace`; closing it, once
    settled, ends its threads. ``usage`` is Project > Graphics' count of the
    palettes a file is drawn with, which a file's Automatic resolves by."""

    def __init__(self, pane: LevelPane, parent: QWidget | None, usage: Usage) -> None:
        super().__init__(parent)
        self.mode = Mode.TILES

        layout = QVBoxLayout(self)
        self.hint = note()
        layout.addWidget(self.hint)
        top = QHBoxLayout()
        self.mode_buttons = QButtonGroup(self)
        self.mode_buttons.setExclusive(True)
        self.mode_button: dict[Mode, QToolButton] = {}
        for at, mode in enumerate(Mode):
            button = QToolButton()
            button.setText(mode.value)
            button.setCheckable(True)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.mode_buttons.addButton(button, at)
            self.mode_button[mode] = button
            top.addWidget(button)
        self.mode_buttons.idClicked.connect(lambda at: self.set_mode(list(Mode)[at]))
        self.slot_boxes: dict[int, SearchableComboBox] = {}
        for layer in LAYERS:
            top.addWidget(QLabel(f"BG{layer}:"))
            box = SearchableComboBox(SLOT_SAMPLE)
            box.activated.connect(
                lambda index, layer=layer: self.session.slot_picked(layer)
            )
            top.addWidget(box)
            self.slot_boxes[layer] = box
        self.palette_label = QLabel("Palette:")
        top.addWidget(self.palette_label)
        self.palette_box = SearchableComboBox(max(PALETTE_SAMPLE, ROW_SAMPLE, key=len))
        self.palette_box.activated.connect(self._palette_picked)
        top.addWidget(self.palette_box)
        top.addStretch(1)
        layout.addLayout(top)

        #: The canvas's header row: the view buttons, Undo, Redo and the
        #: zoom, over the rail and the canvas of the pane on view
        #: (:meth:`_enter`), level with the pane's side column's first row.
        self.bar = QWidget()
        row = QHBoxLayout(self.bar)
        row.setContentsMargins(0, 0, 0, 0)
        self.layers_label = QLabel("Layers")
        row.addWidget(self.layers_label)
        self.view_buttons = QButtonGroup(self)
        self.view_buttons.setExclusive(True)
        for number, name in VIEW_NAMES.items():
            button = QToolButton()
            button.setText(name)
            button.setCheckable(True)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.view_buttons.addButton(button, number)
            row.addWidget(button)
        self.view_buttons.idClicked.connect(self.show_view)
        row.addStretch(1)
        for button in self._history_buttons():
            row.addWidget(button)
        zoom = load_int_setting(ZOOM_KEY, DEFAULT_ZOOM * 100) / 100
        self.zoom = zoom_box(zoom if zoom in ZOOMS else DEFAULT_ZOOM, ZOOMS)
        # Its canvases' wheel zooms with Ctrl or bare, as Editor Settings has it.
        self.zoom.setToolTip("Zoom (also the wheel over the picture)")
        self.zoom.currentIndexChanged.connect(
            lambda _: save_int_setting(ZOOM_KEY, round(self.zoom.currentData() * 100))
        )
        row.addWidget(self.zoom)
        self.colors_note = note()
        self.colors_note.setVisible(False)
        layout.addWidget(self.colors_note)

        self.stack = QStackedWidget()
        self.tiles = TilesPane(self, self.zoom)
        self.pixels = PixelsPane(self, self.zoom, usage)
        self.stack.addWidget(self.tiles)
        self.stack.addWidget(self.pixels)
        layout.addWidget(self.stack, 1)
        #: The cell or pixel under the pointer, and what the tools said.
        self.line = QLabel()
        layout.addWidget(self.line)
        self.said = QLabel()
        self.said.setWordWrap(True)
        layout.addWidget(self.said)
        layout.addWidget(self._refusal_line(pane.preview_set))
        foot = self._closing_row(SAVE_TIPS[True])
        self.import_button = push_button(IMPORT_IMAGE, self.import_image)
        foot.insertWidget(0, self.import_button)
        layout.addLayout(foot)

        self.session = TilemapSession(self)
        self._keys()
        #: The workspace, the palette sources as it reads them and the current
        #: level as they color it, read again once a burst of staging has
        #: settled or the level changed, while something is open.
        self._follower = ColorFollower(
            pane,
            self.colors_note,
            self._colors_changed,
            lambda: self.session.open or self.pixels.document is not None,
            self,
        )
        #: Follows the disk of the workspace followed.
        self._following = WorkspaceFollower(self)
        self.resize(WINDOW_WIDTH, WINDOW_HEIGHT)
        self._enter(Mode.TILES)
        self._sync_controls()
        self.refresh()

    def _keys(self) -> None:
        """The window's keys, and each pane's, live while its mode is on."""
        self.session_keys = window_keys(
            self,
            [
                *(
                    (f"Show {name}", f"Ctrl+{n}", lambda n=n: self.show_view(n))
                    for n, name in VIEW_NAMES.items()
                ),
                ("Switch Mode", "E", self.switch_mode),
            ],
        )
        keys: list[tuple[str, Keys, Callable[[], None]]] = [
            ("Undo", QKeySequence.StandardKey.Undo, self.undo),
            ("Redo", REDO_KEYS, self.redo),
            ("Save", QKeySequence.StandardKey.Save, self.save),
            ("Zoom In", ZOOM_IN_KEYS, lambda: self._area.zoom_by(1)),
            ("Zoom Out", ZOOM_OUT_KEY, lambda: self._area.zoom_by(-1)),
            ("Actual Size", ACTUAL_SIZE_KEY, self.actual_size),
        ]
        self._window_keys(keys)
        self.key_actions.update(self.session_keys)
        self.tiles.key_actions = window_keys(self, self.tiles.keys())
        self.pixels.key_actions = window_keys(self, self.pixels.keys())

    def actual_size(self) -> None:
        """Show the mode's sheet at 100%, about the middle of the view."""
        self.zoom.setCurrentIndex(ZOOMS.index(1))

    # -- what the panes read of the window -------------------------------------

    @property
    def workspace(self) -> Workspace | None:
        return self._workspace

    @property
    def colors(self) -> WorkspaceColors:
        return self._colors

    @property
    def level_current(self) -> LevelCurrent | None:
        return self._level_current

    @property
    def follower(self) -> ColorFollower:
        return self._follower

    @property
    def saving(self) -> bool:
        """The window's own Save is under way."""
        return self._saving

    @property
    def project(self) -> Project:
        return self._workspace.project

    def say(self, text: str) -> None:
        self._say(text)

    def save_staged(
        self, paths: Iterable[Path], stage: Callable[[], None], names: str
    ) -> bool:
        return self._save_staged(paths, stage, names)

    def ask_to_save(self, message: str, detail: str) -> Choice:
        return self._ask_to_save(message, detail)

    # -- the workspace ---------------------------------------------------------

    def show_workspace(self, workspace: Workspace) -> None:
        """Edit ``workspace``'s tilemaps and pictures, following its changes
        until it is closed or given another: nothing open."""
        if workspace is self._workspace:
            return
        self._leave()
        self._hear_refusal()
        self._follower.follow(workspace, self._heard)
        self._following.follow(workspace, inputs_changed=self._inputs_changed)
        self.session.reset()
        self.pixels.close()
        self.set_mode(Mode.TILES)
        self._sync_controls()
        self.refresh()

    def _leave(self) -> None:
        self._stop_refusal()
        self._follower.leave()
        self._following.stop()
        self.session.leave()

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        self._leave()
        self.session.close_readers()
        # Nothing is edited once closed, so nothing is held from Delete;
        # what was shown stays until the window is shown again.
        self.pixels.document = None
        super().done(result)

    @property
    def busy(self) -> bool:
        """A reading asked for has not landed yet."""
        return self.session.busy

    def _heard(self) -> None:
        """The workspace changed, not by the window's own Save: what is
        open compared with it."""
        if self._saving:
            return
        if self.session.open:
            self.session.heard()
        self.pixels.heard()

    def _inputs_changed(self) -> None:
        """The disk under the workspace changed, a feature switched among
        it: the open tilemaps follow the title's tile slots, and Pixels
        looks underneath."""
        if self.session.open:
            self.session.follow_title()
        self.pixels.look_underneath()

    def _colors_changed(self, moved: bool) -> None:
        """The follower read the colors again: the open thing's follow."""
        if self.session.open:
            self.session.colors_changed(moved)
        elif self.pixels.document is not None:
            self.pixels.choose_colors()

    def usage_moved(self) -> None:
        """Project > Graphics counted the current level's usage again: a
        file's Automatic and the picker follow it."""
        if not self.session.open and self.pixels.document is not None:
            self.pixels.choose_colors()

    def pixel_paths(self) -> frozenset[Path]:
        """The overlay paths Pixels mode's document is read from, a tilemap
        session's earlier readings included: what Project > Graphics'
        Delete refuses to take away."""
        document = self.pixels.document
        return frozenset() if document is None else frozenset(document.paths())

    def tilemap_paths(self) -> frozenset[Path]:
        """The overlay paths of the tilemaps a tilemap session holds in its
        slots: what Project > Tilemaps' Delete refuses to take away."""
        if not self.session.open:
            return frozenset()
        return frozenset(
            slot.file.relative for slot in self.session.slots.values() if slot
        )

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt override
        """Coming back to the window reads the files and the graphics again,
        for an edit made outside."""
        super().changeEvent(event)
        if (
            event.type() == QEvent.Type.ActivationChange
            and self.isActiveWindow()
            and self._workspace is not None
        ):
            if self.session.open:
                self._follower.workspace_changed()
                self.session.activated()
            self.pixels.look_underneath()

    # -- opening ---------------------------------------------------------------

    def open_tilemap(self, request: EditRequest) -> None:
        """Edit ``request``'s file in a tilemap session, in Tiles, or in
        Pixels where it asks. A picture alone is settled first; over a
        session, the files its new slots drop are
        (:meth:`TilemapSession.open_on`). Cancel leaves the window as it
        is."""
        if not self.session.open and self.pixels.document is not None:
            if not self.pixels.settle():
                return
            self.pixels.close()
        if self.session.open_on(request, lambda: self.set_mode(Mode.TILES)):
            self._sync_controls()
            self.refresh()
            if request.pixels:
                self.set_mode(Mode.PIXELS)

    def open_file(self, file: GraphicsFile, chosen: str) -> bool:
        """Edit ``file``'s pixels alone, as the workspace reads them, under
        the palette entry ``chosen``. The file already open is kept as it
        stands; what else is open is settled first, and the file starts a
        history of its own. ``False`` where the file cannot be read, or
        Cancel kept what is open."""
        if self.pixels.file == file and not self.session.open:
            return True
        if not self._open_picture(FileDocument(file), chosen):
            return False
        self.refresh()
        return True

    def open_area(self, picked: LayerArea, heading: str) -> bool:
        """Edit ``picked``, an area of a layer of the level ``heading``
        names, alone, its tiles as the workspace reads the files. As
        :meth:`open_file`: the same area is kept, what else is open settled
        first."""
        document = AreaDocument(picked, heading)
        if document == self.pixels.document and not self.session.open:
            return True
        if not self._open_picture(document):
            return False
        self.refresh()
        self.say(
            AREA_OPENED.format(
                tiles=len(picked.keys),
                files=", ".join(file.name for file in picked.files) or "no file",
                locked=len(document.locked(self.pixels.tools.surface)),
            )
        )
        return True

    def open_icons(self, icons: LevelIcons) -> bool:
        """Edit the world map's level pictures, ``icons``, alone, the shown
        world's row brought into view. As :meth:`open_area`."""
        document = IconsDocument(icons)
        if document == self.pixels.document and not self.session.open:
            return True
        if not self._open_picture(document):
            return False
        self.refresh()
        self.say(
            ICONS_OPENED.format(
                world=icons.world,
                tiles=len(icons.keys),
                files=", ".join(file.name for file in icons.files) or "no file",
                locked=len(document.locked(self.pixels.tools.surface)),
            )
        )
        self.pixels.bring_into_view(icons.world)
        return True

    def _open_picture(self, document: PixelDocument, chosen: str | None = None) -> bool:
        """Read ``document``'s base and, what is open settled, start on it
        alone with a history of its own; ``False``, said, where it cannot be
        read, or on Cancel."""
        try:
            surface = document.read(self._workspace)
        except GraphicsError as error:
            self._warn(f"{document.name} cannot be edited.", str(error))
            return False
        if not self.settle():
            return False
        if self.session.open:
            self.session.leave()
            self.session.reset()
        pixels = self.pixels
        pixels.start(document, surface)
        if chosen is not None:
            pixels.chosen = chosen
        self._follower.read()
        pixels.choose_colors()
        self.set_mode(Mode.PIXELS)
        self._sync_controls()
        self.say("")
        return True

    def _sync_controls(self) -> None:
        """The session's controls on with a tilemap open, and off, saying
        why, with a picture alone; the palette picker shown for a session or
        a file."""
        session = self.session.open
        alone = not session and self.pixels.document is not None
        why = NO_TILEMAP if alone else ""
        self.save_button.setToolTip(SAVE_TIPS[not alone])
        self.mode_button[Mode.TILES].setEnabled(session)
        self.mode_button[Mode.TILES].setToolTip(why or MODE_TIPS[Mode.TILES])
        self.mode_button[Mode.PIXELS].setEnabled(session or alone)
        self.mode_button[Mode.PIXELS].setToolTip(MODE_TIPS[Mode.PIXELS])
        self.layers_label.setEnabled(session)
        self.layers_label.setToolTip(why)
        for number, button in zip(VIEW_NAMES, self.view_buttons.buttons(), strict=True):
            button.setEnabled(session)
            button.setToolTip(
                why
                or (
                    f"All three layers, view only (Ctrl+{number})"
                    if number == TOGETHER
                    else f"Show BG{number} alone and edit it (Ctrl+{number})"
                )
            )
        if session:
            self.session.fill_slots()
        else:
            for box in self.slot_boxes.values():
                box.clear()
                box.setEnabled(False)
                box.setToolTip(why)
        picks = session or (alone and self.pixels.document.picks_row)
        self.palette_label.setVisible(picks)
        self.palette_box.setVisible(picks)
        for action in self.session_keys.values():
            action.setEnabled(session)

    def _palette_picked(self, index: int) -> None:
        chosen = self.palette_box.itemData(index)
        if self.session.open:
            self.session.palette_picked(chosen)
        else:
            self.pixels.picked(chosen)

    # -- the mode and the view -------------------------------------------------

    def switch_mode(self) -> None:
        """E: the other mode."""
        self.set_mode(Mode.PIXELS if self.mode is Mode.TILES else Mode.TILES)

    def set_mode(self, mode: Mode) -> None:
        """Edit in ``mode``: the mode left lands its pixels in the air, or
        puts down its hand, and drops a stroke under way; the picture pixel
        at the middle of the view stays there."""
        if mode is self.mode:
            return
        middle = self._middle()
        if self.mode is Mode.TILES:
            self.tiles.tools.put_down()
        elif self.pixels.tools is not None:
            self.pixels.tools.land()
            self.pixels.tools.abandon()
        self._enter(mode)
        self.refresh()
        self._carry(middle)

    def _enter(self, mode: Mode) -> None:
        """Show ``mode``'s pane, the header row (:attr:`bar`) heading its
        canvas's column, its keys live and the other's not; Tiles drawing
        the paint not saved."""
        self.mode = mode
        pane = self.tiles if mode is Mode.TILES else self.pixels
        for one in (self.tiles, self.pixels):
            one.left.removeWidget(self.bar)
        pane.left.insertWidget(0, self.bar)
        self.bar.show()
        self.stack.setCurrentWidget(pane)
        self.mode_button[mode].setChecked(True)
        self.hint.setText(tiles_pane.HINT if mode is Mode.TILES else pixels_pane.HINT)
        for action in self.tiles.key_actions.values():
            action.setEnabled(mode is Mode.TILES)
        for action in self.pixels.key_actions.values():
            action.setEnabled(mode is Mode.PIXELS)
        if mode is Mode.TILES:
            self._paint_to_tiles()
        self._area.setFocus(Qt.FocusReason.OtherFocusReason)

    def _paint_to_tiles(self) -> None:
        """Hand the session the paint not saved, to draw."""
        if self.session.open and self.pixels.tools is not None:
            self.session.set_painted(self.pixels.painted())

    @property
    def _area(self) -> MarkedArea:
        return self.tiles.area if self.mode is Mode.TILES else self.pixels.area

    def _middle(self) -> QPointF | None:
        """The point of the sheet at the middle of the view, in its logical
        pixels; ``None`` with no picture on it."""
        area = self._area
        if area.widget().image.isNull() or not area.isVisible():
            return None
        return area.middle()

    def _carry(self, middle: QPointF | None) -> None:
        """Scroll the view so ``middle``, a point of the other mode's sheet,
        is at its middle: both draw the layer alike at one zoom."""
        area = self._area
        if middle is None or area.widget().image.isNull():
            return
        centre = area.viewport().rect().center()
        area.horizontalScrollBar().setValue(round(middle.x()) - centre.x())
        area.verticalScrollBar().setValue(round(middle.y()) - centre.y())

    def show_view(self, number: int) -> None:
        """Show layer ``number`` alone to edit it, or :data:`TOGETHER`, in
        either mode; pixels in the air land first."""
        if (
            self.mode is Mode.PIXELS
            and self.pixels.tools is not None
            and number != self.session.view
        ):
            self.pixels.tools.land()
        self.session.view = number
        self.say("")
        self.refresh()

    def refresh(self) -> None:
        """Put what is open on the current mode's canvas, the controls and
        the title following."""
        session = self.session
        self.view_buttons.button(session.view).setChecked(True)
        self.line.setText("")
        if session.open or self.mode is Mode.TILES:
            if self.mode is Mode.TILES:
                session.show_tiles()
            else:
                session.show_pixels()
        elif self.pixels.document is not None:
            self.pixels.draw()
        name = (
            self.pixels.document.name
            if self.mode is Mode.PIXELS and self.pixels.document is not None
            else ""
        )
        self.setWindowTitle(
            f"{APP_NAME} - {TITLES[self.mode]}{f': {name}' if name else ''}[*]"
        )
        self.sync_actions()

    # -- the history -----------------------------------------------------------

    def _history(self) -> History:
        """What Undo and Redo walk: a session's two histories as one, or the
        picture's."""
        tools = self.pixels.tools
        if self.session.open:
            document = self.session.document
            return document if tools is None else Crossing(document, tools)
        return self.session.document if tools is None else tools

    def sync_actions(self) -> None:
        """The undo and redo buttons, the Save button and the title's
        modified marker, as what is open stands."""
        self._sync_history(self._history(), self.unsaved)
        self._sync_import()

    def _sync_import(self) -> None:
        """Import Image enabled while the layer on view takes an import,
        its tooltip saying why it does not."""
        if self.session.open:
            why = self.session.import_ready()
        elif self.pixels.document is not None:
            why = NO_TILEMAP
        else:
            why = NOTHING_OPEN
        self.import_button.setEnabled(not why)
        self.import_button.setToolTip(why or IMPORT_TIP)

    def undo(self) -> None:
        self._walk(back=True)

    def redo(self) -> None:
        self._walk(back=False)

    def _walk(self, *, back: bool) -> None:
        """Cross the step Undo or Redo names: in a session, the newer step
        to undo or the older to redo of either history, in its mode and on
        its layer. A step of both, one tick in each, is crossed in both: the
        pixels' where it stands, then the tilemaps' in Tiles, and the paint
        handed to Tiles again."""
        tools = self.pixels.tools
        if not self.session.open:
            if tools is not None:
                tools.undo() if back else tools.redo()
            return
        document = self.session.document
        if tools is None:
            can = document.can_undo if back else document.can_redo
            crossed = document if can else None
        else:
            crossed = Crossing(document, tools).crossed(back)
        if crossed is None:
            return
        ticks = (None, None)
        if tools is not None:
            ticks = (
                (document.undo_at, tools.undo_at)
                if back
                else (document.redo_at, tools.redo_at)
            )
        joined = ticks[0] is not None and ticks[0] == ticks[1]
        mode = Mode.TILES if crossed is document or joined else Mode.PIXELS
        said = (CROSSED_BACK if back else CROSSED_ON).format(
            label=crossed.undo_label if back else crossed.redo_label
        )
        crossing = mode is not self.mode
        if joined:
            # A stroke under way is dropped: the pixels' history walks no
            # step over one, and the halves would part. Then the pixels'
            # half, before the switch, which would land pixels in the air
            # as a step of their own.
            tools.abandon()
            tools.undo() if back else tools.redo()
            self.set_mode(mode)
            self.session.walk(back, left=not crossing)
            self._paint_to_tiles()
        elif crossed is document:
            self.set_mode(mode)
            self.session.walk(back, left=not crossing)
        else:
            place = tools.place_across(back)
            if place != self.session.view:
                self.show_view(place)
            self.set_mode(mode)
            tools.undo() if back else tools.redo()
        if crossing:
            self.say(said)

    def import_image(self) -> None:
        """Import Image: the dialog over the layer on view."""
        TilemapImportDialog(self).exec()

    def import_tiles(
        self, data: bytes, tiles: Mapping[TileKey, bytes], label: str
    ) -> bool:
        """Import a picture into the layer on view as one step
        (:meth:`TilemapSession.import_tiles`)."""
        return self.session.import_tiles(data, tiles, label)

    # -- saving and closing ----------------------------------------------------

    @property
    def unsaved(self) -> bool:
        """A tilemap or the picture holds edits not saved."""
        return bool(self.session.document.unsaved) or self.pixels.unsaved

    def save(self) -> bool:
        """The window's Save: in a session, pixels in the air landed, the
        unsaved tilemaps and the graphics files painted written in one go;
        a picture alone's own. ``False``, having said why in a box, when
        they could not be: the workspace's pending changes to them are as
        they were, and they stay unsaved."""
        if not self.session.open:
            return self.pixels.tools is None or self.pixels.save()
        if self.pixels.tools is not None:
            self.pixels.tools.land()
        return self._save_session(self.session.document.unsaved, self.pixels.unsaved)

    def _save_session(self, paths: Iterable[Path], painted: bool) -> bool:
        """Write the tilemaps at ``paths`` and, where ``painted``, the
        graphics files the paint changed, in one save."""
        paths = tuple(paths)
        if not paths and not painted:
            return True
        session, pixels = self.session, self.pixels
        names = ", ".join(
            [*session.names(paths), *(pixels.changed_names() if painted else ())]
        )

        def stage() -> None:
            session.stage(paths)
            if painted:
                pixels.stage()

        written = (*session.written(paths), *(pixels.saving() if painted else ()))
        if not self._save_staged(written, stage, names):
            return False
        for path in paths:
            session.document.saved(path)
        if painted:
            pixels.saved()
            session.graphics_saved()
        self.sync_actions()
        self.say(f"Saved {names}.")
        return True

    def settle(self) -> bool:
        """Ask about what is unsaved, as closing does. ``True`` to go on:
        nothing unsaved, saved, or discarded; ``False`` on Cancel or a save
        that failed."""
        if not self.session.open:
            return self.pixels.settle()
        if self.pixels.tools is not None:
            self.pixels.tools.land()
        paths = self.session.document.unsaved
        painted = self.pixels.unsaved
        return (not paths and not painted) or self._settle(paths, painted)

    def settle_tilemaps(self, paths: Iterable[Path]) -> bool:
        """Ask about the unsaved tilemaps at ``paths`` alone: a slot moved
        off them."""
        return self._settle(tuple(paths), False)

    def _settle(self, paths: tuple[Path, ...], painted: bool) -> bool:
        """Ask about the unsaved tilemaps at ``paths`` and, where
        ``painted``, the paint: Save writes them and goes on if that worked,
        Discard puts them back as last read and goes on, Cancel does not."""
        session, pixels = self.session, self.pixels
        names = [*session.names(paths), *(pixels.changed_names() if painted else ())]
        detail = (
            "Discarding them keeps the tilemaps and the graphics as saved in the "
            "project."
            if paths and painted
            else "Discarding them keeps the "
            + ("tilemaps" if paths else "graphics")
            + " as saved in the project."
        )
        answer = self._ask_to_save(
            f"{', '.join(names)} {'has' if len(names) == 1 else 'have'} unsaved edits.",
            detail,
        )
        if answer is Choice.CANCEL:
            return False
        if answer is Choice.SAVE:
            return self._save_session(paths, painted)
        if paths and session.discard(paths):
            self.say(DISCARDED_OVER)
        if painted:
            pixels.discard()
            if self.mode is Mode.TILES:
                self._paint_to_tiles()
        self.sync_actions()
        return True

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        """Escape is the mode's: it never closes the window."""
        if event.key() == Qt.Key.Key_Escape:
            if self.mode is Mode.TILES:
                self.tiles.tools.escape()
            else:
                self.pixels.escape()
            event.accept()
            return
        super().keyPressEvent(event)

    def showEvent(self, event) -> None:  # noqa: ANN001, N802 - Qt override
        super().showEvent(event)
        self._area.setFocus(Qt.FocusReason.OtherFocusReason)
