"""Project > Tilemaps: every tilemap file of the game but a level's own BG1
data, the selected one drawn as a screen that loads it shows it.

Left, the catalogue (:func:`shiny_egg.tilemaps.sources`), a row a file with
its size and status, in the list :class:`~shiny_egg.ui.files_window.FilesWindow`
keeps, with a group picker beside its filter. Right, the selected file drawn
(:func:`shiny_egg.tilemaps.render`) in a
:class:`~shiny_egg.ui.tile_sheet.SheetPreview`, under a screen picker where
more than one screen shows it and a palette picker
(:mod:`shiny_egg.tilemap_rows`).
A palette picked is kept by name across files; Automatic, the first and the
default, draws each file under its own pick
(:func:`tilemap_rows.automatic_choice`).

**The catalogue, its sources and the statuses are one reading off the UI
thread**, and so is each drawing, through a
:class:`~shiny_egg.ui.reader.Reader` each. A drawing is kept by file, scene
and colors, so going back to a file, or zooming, draws nothing again. An
edit made outside is noticed by the window's sweep, comparing the overlay's
stamps with the last.

**Edit**, or a double-click on a row, asks for the
:class:`~shiny_egg.ui.editor_window.EditorWindow` in Tiles on the file selected,
under the screen and colors it is drawn with (:attr:`TilemapWindow.edit_requested`).
Rows multi-select, as in Project > Graphics; the preview and Edit take one
file. Along the foot, each on every selected file it applies to: **Copy to
Project Overlay** writes the stock files to the overlay immediately
(:func:`shiny_egg.tilemap_rows.copy_to_overlay`), **Open Folder** shows the
one file's folder there, **Add**, **Duplicate** and **Description** make
and describe the tilemaps the project adds (:mod:`shiny_egg.tilemap_added`),
asking through :mod:`shiny_egg.ui.graphics_asks`, **Delete**, once asked and
with Expandable graphics on, stages the stock files made blank
(:func:`shiny_egg.tilemap_rows.make_blank`) and takes each added one away,
and **Revert**, once asked, stages the stock files put back
(:func:`shiny_egg.tilemap_rows.revert`); the save removes the overlay's
copies. **Import Image…** opens
:class:`~shiny_egg.ui.image_import_dialog.ImportImageDialog` for the
current level.
The list, its sources, the drawing and the statuses read the workspace, so a
staged edit, revert or added file shows here before a save.

``docs/editor/tilemaps.md`` is the design.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtGui import QImage, QRegion
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import added_files, graphics, tilemap_added, title_tiles
from shiny_egg.asset_preview import Held, held_graphics
from shiny_egg.graphics import State, Status
from shiny_egg.level_colors import LevelCurrent
from shiny_egg.raster import Raster, colors
from shiny_egg.tilemap_catalog import (
    FOLDER,
    IN_CODE,
    Group,
    Scene,
    TilemapFile,
    added_tilemap,
    level_tilemaps,
    not_deletable,
)
from shiny_egg.tilemap_layers import EditRequest, Slot, composite
from shiny_egg.tilemap_rows import (
    AUTOMATIC,
    PaletteChoice,
    cell_text,
    copy_to_overlay,
    first_placement,
    groups,
    make_blank,
    matches,
    offer_palettes,
    placement_text,
    revert,
    screen_text,
    stamps,
    status,
    status_text,
)
from shiny_egg.tilemaps import (
    STAGED_INPUTS,
    NotDrawn,
    Shown,
    Sources,
    code_files,
    describe,
    placement,
    render,
    scenes,
    sources_in,
    tilemap_data,
)
from shiny_egg.ui.file_list import PALETTE_SAMPLE, cells
from shiny_egg.ui.files_window import (
    COPY_TO_OVERLAY,
    DELETE,
    DELETE_NEEDED,
    DELETE_NEEDED_DETAIL,
    DESCRIBE_FILE,
    NONE_SELECTED,
    OPEN_FOLDER,
    PACKS,
    REFUSALS,
    REVERT,
    REVERT_TIP,
    UNREADABLE,
    FilesWindow,
    names,
)
from shiny_egg.ui.graphics_asks import (
    TILEMAP_NOUN,
    AddTilemapDialog,
    DuplicateDialog,
)
from shiny_egg.ui.image_import_dialog import (
    enable_import,
    import_dialog,
)
from shiny_egg.ui.image_import_parts import IMPORT_IMAGE
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import button_row, failure_text, push_button
from shiny_egg.ui.render import raster_to_image
from shiny_egg.ui.searchable_combo import SearchableComboBox
from shiny_egg.ui.tile_sheet import SheetPreview, fill_palette_picker, zero_region
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.added_graphics import TILEMAP, AddedFile
from yi_tools.features import EXPANDABLE_GRAPHICS

TITLE = "Tilemaps"
HINT = (
    "Each file is drawn the way a screen that loads it shows it, in that "
    "screen's graphics, with every tile shown whatever its priority. Edit "
    "opens it in the Tilemap Editor."
)
EDIT = "Edit..."
EDIT_TIP = "Edit the file in the Tilemap Editor, on this screen and in these colors"
#: Said by Copy to Project Overlay on a tilemap in code.
IN_CODE_SAID = "{name} cannot be copied: " + IN_CODE
DELETE_TIP = (
    "Delete selected files. Stock files become blank, freeing space. Files "
    "that were added are removed."
)
#: What Delete's question says deleting does, to a stock file and to an
#: added one.
BLANKS = (
    "A deleted file becomes blank when the project is saved, which frees "
    "nearly all of its space in the cartridge. Revert puts the original "
    "file back."
)
TAKES_AWAY = (
    "A tilemap this project added is deleted, and its number is free again. "
    "This cannot be undone."
)
ADD_FILE = "A&dd Tilemap..."
ADD_TIP = "Add a new blank tilemap for a level's Layer 2 or Layer 3."
DUPLICATE_FILE = "D&uplicate..."
DUPLICATE_TIP = "Add a new tilemap that is a copy of this one."
DESCRIBE_TIP = "Write what this added tilemap is for, shown in the Description column."
ONE_TO_DESCRIBE = "Select one added tilemap to describe it."
#: Asked when Add or Duplicate finds Expandable graphics off.
FEATURE_NEEDED = (
    f"Adding a tilemap needs {EXPANDABLE_GRAPHICS.name}, which is off in this project."
)
FEATURE_DETAIL = f"Switch it on in Project > Features, then add the tilemap. {PACKS}"
#: Said by Delete while the Tilemap Editor holds the file.
EDITING = "{name} is open in the Tilemap Editor. Close it there first."
#: Said in the preview, and by Edit, with several files selected.
SEVERAL = "{count} selected. Select one to see it drawn."
ONE_TO_EDIT = "Select one file to edit it."
READING = "Reading the tilemap files..."
UNREAD = "The tilemap files could not be read: {reason}"
DRAWING = "Drawing {name}..."
NOT_DRAWN = "{name} is not drawn: {reason}."
UNDRAWN = "{name} cannot be drawn: {reason}"
ALL_GROUPS = "All groups"
LEVEL_ONLY = "Only the tilemaps this level loads"
LEVEL_ONLY_TIP = (
    "The BG2 and BG3 tilemaps the level's header picks, or its level mode's own."
)
COLUMNS = ("File", "Description", "Group", "Size", "Status")
PURPOSE_COLUMN = COLUMNS.index("Description")
SIZE_COLUMN = COLUMNS.index("Size")
STATUS_COLUMN = COLUMNS.index("Status")
#: What each column of the list is opened wide enough for: the longest name,
#: a typical purpose, the longest group, a size said by a layer, and an
#: edited status.
COLUMN_SAMPLES = (
    "DATA_0FFC80",
    "a level's BG2: BG2 tileset $1D",
    "Mini-battles",
)
SIZE_SAMPLE = "64×64, 4,096 bytes, Mode 7"
STATUS_SAMPLE = "edited (99 cells)"
#: The screen picker's width, by the longest entry it is likely to hold.
SCREEN_SAMPLE = "Level $00 with BG2 tileset $1D, which no level uses"
#: The zoom the drawing opens at: a screen of 16 by 16 tiles is 512 pixels
#: across.
START_ZOOM = 1
#: How many drawings are kept: a 512 by 1024 one is two megabytes.
KEPT_DRAWINGS = 16

type Stamp = tuple[int, int]


@dataclass(frozen=True)
class Reading:
    """The catalogue as one reading off the UI thread found it."""

    known: Sources
    #: The files, then the tilemaps in code (:func:`code_files`).
    files: tuple[TilemapFile, ...]
    statuses: dict[Path, Status]
    sizes: dict[Path, str]
    stamps: dict[Path, Stamp]
    #: The overlay's graphics, which every drawing reads.
    graphics: dict[Path, Stamp]


def read(view: WorkspaceView) -> Reading:
    """Every file, its status and size, and the overlay's stamps, as
    ``view`` reads them: the window's reading, run on the reader's
    thread."""
    project = view.project
    known = sources_in(view)
    files = (*known.files, *code_files(known, view))
    return Reading(
        known,
        files,
        {file.relative: status(view, file) for file in files},
        {file.relative: cell_text(file, known) for file in files},
        stamps(project, known.files),
        graphics.stamps(project),
    )


@dataclass(frozen=True)
class Drawing:
    """A file drawn, and its bytes as they were drawn, for the line under
    the pointer."""

    raster: Raster
    data: bytes


def draw(
    view: WorkspaceView, known: Sources, file: TilemapFile, shown: Shown, cgram: bytes
) -> Drawing:
    """``file`` drawn as ``shown`` places it, under ``cgram``, its tilemaps
    as ``view`` reads them: run on the drawing reader's thread."""
    return Drawing(render(view, known, file, shown, cgram), tilemap_data(view, file))


def _picture(raster: Raster, cgram: bytes) -> tuple[QImage, QRegion]:
    """``raster`` over the backdrop, CGRAM's color 0, as the game shows a
    layer alone; and where it is transparent, for the Color 0 box."""
    shown = raster_to_image(composite(colors(cgram[:2])[0], (raster,)))
    alpha = bytes(raster.pixels[3::4])
    return shown, zero_region(alpha, raster.width, raster.height)


class TilemapWindow(FilesWindow):
    """The project's tilemap files. Kept by the window and given the
    workspace by :meth:`show_workspace`; closing it ends its threads."""

    TITLE = TITLE
    HINT = HINT
    READING = READING
    UNREAD = UNREAD
    LEVEL_ONLY = LEVEL_ONLY
    LEVEL_ONLY_TIP = LEVEL_ONLY_TIP
    COLUMNS = COLUMNS
    # Description takes the stretch; Size, which says a guess at length, and
    # Status, whose reason is beside the drawing, elide to the tooltip.
    STRETCH = PURPOSE_COLUMN
    NARROWED = {SIZE_COLUMN: SIZE_SAMPLE, STATUS_COLUMN: STATUS_SAMPLE}
    STATUS_COLUMN = STATUS_COLUMN
    SELECTION = QAbstractItemView.SelectionMode.ExtendedSelection
    SAMPLES = (*COLUMN_SAMPLES, SIZE_SAMPLE, STATUS_SAMPLE)
    FOLDER = FOLDER
    CATALOGUE_INPUTS = STAGED_INPUTS
    FOLDER_NAME = "tilemaps folder"
    NOUN = TILEMAP_NOUN
    DUPLICATE_TIP = DUPLICATE_TIP
    ONE_TO_DESCRIBE = ONE_TO_DESCRIBE
    DESCRIBE_TIP = DESCRIBE_TIP

    #: Edit was asked for: an :class:`~shiny_egg.tilemap_layers.EditRequest`.
    edit_requested = Signal(object)
    #: An Import Image the level shows only after a build was staged: the
    #: main window offers to save and build.
    build_offered = Signal()

    def __init__(self, pane: LevelPane, parent: QWidget | None = None) -> None:
        super().__init__(pane, parent)
        #: The overlay paths the Tilemap Editor holds: the main window's to
        #: set, so Delete can refuse an added tilemap being edited.
        self.editing: Callable[[], frozenset[Path]] = frozenset
        self._drawer = self._reader_for()
        self.known: Sources | None = None
        self._stamps: dict[Path, Stamp] = {}
        self._graphics: dict[Path, Stamp] = {}
        #: The palette picker's entry: :data:`AUTOMATIC`, or a choice by name.
        self.chosen = AUTOMATIC
        #: The file shown, its scenes, the screen the person picked for it
        #: (``None`` for the first it is drawn on), and the one it is drawn on.
        self._file: TilemapFile | None = None
        self.scenes: tuple[Scene, ...] = ()
        self._screen: str | None = None
        self._drawn_on: str | None = None
        #: The choices on offer for the file shown, and what is drawn.
        self.choices: list[PaletteChoice] = []
        self._view: tuple[TilemapFile, Shown, bytes] | None = None
        self._summary = ""
        #: The file shown as the editor would open it, or why it would not.
        self._editable: Slot | None = None
        #: Drawings kept, newest last: (image, transparent region, bytes).
        self._kept: OrderedDict[tuple, tuple[QImage, QRegion, bytes]] = OrderedDict()
        #: The disk under the workspace: another window writes graphics there.
        self._written = WorkspaceFollower(self, self._graphics_written)

        self.group = QComboBox()
        self.group.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.group.addItem(ALL_GROUPS, None)
        self.group.currentIndexChanged.connect(self._narrow)
        self.narrowing.addWidget(self.group)

        right = QWidget()
        column = QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        self.screen_row = QWidget()
        row = QHBoxLayout(self.screen_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("Screen:"))
        self.screen_picker = SearchableComboBox(SCREEN_SAMPLE)
        self.screen_picker.activated.connect(self._screen_picked)
        row.addWidget(self.screen_picker)
        row.addStretch(1)
        self.screen_row.setVisible(False)
        column.addWidget(self.screen_row)
        self.picker = SearchableComboBox(PALETTE_SAMPLE)
        self.picker.activated.connect(self._picked)
        self.edit_button = QPushButton(EDIT)
        self.edit_button.clicked.connect(self.edit)
        self.table.doubleClicked.connect(self.edit)
        self.preview = SheetPreview(
            START_ZOOM,
            (self.edit_button,),
            self.picker,
            self.colors_note,
        )
        self.preview.sheet.hovered.connect(self._hovered)
        column.addWidget(self.preview, 1)
        self._place(right)
        self.copy_button = push_button(COPY_TO_OVERLAY, self.copy_to_overlay)
        self.folder_button = push_button(OPEN_FOLDER, self.open_folder)
        self.add_button = push_button(ADD_FILE, self.add_file, ADD_TIP)
        self.duplicate_button = push_button(DUPLICATE_FILE, self.duplicate_file)
        self.describe_button = push_button(DESCRIBE_FILE, self.describe_file)
        self.delete_button = push_button(DELETE, self.delete)
        self.revert_button = push_button(REVERT, self.revert, REVERT_TIP)
        self.import_button = push_button(IMPORT_IMAGE, self.import_image)
        self.layout().addLayout(
            button_row(
                self,
                (
                    self.copy_button,
                    self.folder_button,
                    self.add_button,
                    self.duplicate_button,
                    self.describe_button,
                    self.delete_button,
                    self.revert_button,
                    self.import_button,
                ),
            )
        )
        self._show_file()

    @property
    def drawing(self) -> bool:
        """The drawing asked for has not landed yet."""
        return self._drawer.reading

    def show_workspace(self, workspace: Workspace) -> None:  # noqa: D102
        super().show_workspace(workspace)
        self._written.follow(workspace, inputs_changed=self._written.later)

    def _leave(self) -> None:
        self._written.stop()
        super()._leave()

    def _forget(self) -> None:
        self.known = None
        self._stamps = {}
        self._graphics = {}
        self._held_graphics: Held = ()

    def _reading(self, source: WorkspaceView) -> Reading:
        return read(source)

    def reload(self) -> None:
        """Read the catalogue, its sources and every status again, off the
        UI thread; every drawing kept is drawn again."""
        self._kept.clear()
        super().reload()

    # -- the catalogue ---------------------------------------------------------

    def _read(self, reading: Reading) -> None:
        kept = {file.relative for file in self.selected}
        self.known = reading.known
        self.files = reading.files
        self.statuses = dict(reading.statuses)
        self._stamps = reading.stamps
        self._graphics = reading.graphics
        self._staged = self._staged_now()
        self._held_graphics = held_graphics(self._workspace.view())
        self._level_uses()
        group = self.group.currentData()
        self.group.blockSignals(True)
        self.group.clear()
        self.group.addItem(ALL_GROUPS, None)
        for one in groups(self.files):
            self.group.addItem(one.value, one)
        self.group.setCurrentIndex(max(self.group.findData(group), 0))
        self.group.blockSignals(False)
        self._fill(
            [
                cells(
                    (
                        file.name,
                        file.purpose,
                        file.group.value,
                        reading.sizes[file.relative],
                        status_text(self.statuses[file.relative]),
                    )
                )
                for file in self.files
            ],
            kept,
        )
        self._file = None
        self._narrow()
        self._measure()
        self._landed()

    def _matches(self, file: TilemapFile, query: str) -> bool:
        group: Group | None = self.group.currentData()
        return matches(file, query, group, self.statuses[file.relative])

    def _status(self, file: TilemapFile) -> Status:
        return status(self._workspace, file)

    def _status_text(self, held: Status) -> str:
        return status_text(held)

    def _unused(self, file: TilemapFile) -> bool:
        return file.group is Group.UNUSED or file.added

    def _reveal_added(self, file: TilemapFile) -> None:
        if not matches(file, self.filter.text(), None, Status(State.ADDED)):
            self.filter.setText("")
        if self.group.currentData() not in (None, file.group):
            self.group.setCurrentIndex(0)
        self.level_only.setChecked(False)

    def _selection_changed(self) -> None:
        self._show_file()

    @property
    def screens(self) -> list[str]:
        """The screens the file shown is drawn on, as the picker names them."""
        return [screen_text(scene) for scene in self.scenes]

    # -- the current level -------------------------------------------------------

    def _loads(self, current: LevelCurrent) -> frozenset[TilemapFile] | None:
        known = self.known
        if known is None:
            return None
        return level_tilemaps(
            self.files, known.read, known.levels, current.fields, current.tilemaps
        )

    def _recolor(self) -> None:
        self._show_file()

    # -- the drawing -------------------------------------------------------------

    def _show_file(self) -> None:
        """Draw the file selected on the screen picked, under the palette
        picked, or say why it is not drawn."""
        file = self.current
        if file != self._file:
            self._screen = None
        self._file = file
        self._sync_buttons()
        self._view = None
        self._summary = ""
        self.preview.line.setText("")
        self.scenes = ()
        self.choices = []
        if file is None:
            self._fill_pickers(None)
            count = len(self.selected)
            said = (
                SEVERAL.format(count=quantity(count, "file"))
                if count
                else NONE_SELECTED
            )
            self._say(said)
            self._can_edit(None, ONE_TO_EDIT if count else NONE_SELECTED)
            return
        held = self.statuses[file.relative]
        if held.state is State.UNREADABLE:
            self._fill_pickers(None)
            self._say(UNREADABLE.format(name=file.name, reason=held.reason))
            self._can_edit(None, UNREADABLE.format(name=file.name, reason=held.reason))
            return
        known = self.known
        current_key = (
            self._level_current.scene_key if self._level_current is not None else None
        )
        self.scenes = scenes(file, known, current_key)
        picked = next(
            (scene for scene in self.scenes if scene.screen == self._screen), None
        )
        if picked is None:
            scene, shown = first_placement(file, known, current_key)
        else:
            scene, shown = picked, placement(file, picked, known)
        self._drawn_on = None if scene is None else scene.screen
        if isinstance(shown, NotDrawn):
            self._fill_pickers(None)
            self._say(NOT_DRAWN.format(name=file.name, reason=shown))
            self._can_edit(None, NOT_DRAWN.format(name=file.name, reason=shown))
            return
        self._can_edit(Slot(file, shown), EDIT_TIP)
        offer = offer_palettes(
            shown,
            scene,
            known,
            self._colors,
            self.project.read,
            self._level_current,
            self.chosen,
        )
        self.choices = offer.choices
        self._fill_pickers(offer.automatic)
        self._summary = placement_text(shown)
        self._draw(file, shown, offer.choice.cgram)

    def _fill_pickers(self, automatic: str | None) -> None:
        """Offer the screens of the file shown, where more than one, and
        Automatic, naming ``automatic``, then the choices under their
        headings; none for a file not drawn."""
        self.screen_picker.blockSignals(True)
        self.screen_picker.clear()
        for scene in self.scenes:
            self.screen_picker.addItem(screen_text(scene), scene.screen)
        self.screen_picker.setCurrentIndex(
            max(self.screen_picker.findData(self._drawn_on), 0)
        )
        self.screen_picker.blockSignals(False)
        self.screen_row.setVisible(len(self.scenes) > 1 and automatic is not None)
        fill_palette_picker(
            self.picker,
            self.choices,
            automatic,
            self.chosen,
            automatic is not None,
            {},
        )

    def _say(self, text: str) -> None:
        self._drawer.forget()
        self.preview.say(text)

    def _draw(self, file: TilemapFile, shown: Shown, cgram: bytes) -> None:
        """Show the drawing kept for ``file`` on ``shown``'s scene under
        ``cgram``, else draw it off the UI thread, the last drawing staying
        until it lands."""
        key = (file.relative, shown.scene, cgram)
        kept = self._kept.get(key)
        if kept is not None:
            self._drawer.forget()
            self._kept.move_to_end(key)
            self._put(file, shown, kept)
            return
        self.preview.line.setText(DRAWING.format(name=file.name))
        view, known = self._workspace.view(), self.known
        self._drawer.ask(
            lambda: draw(view, known, file, shown, cgram),
            lambda drawing: self._drawn(key, file, shown, cgram, drawing),
            lambda error: self.preview.say(
                UNDRAWN.format(name=file.name, reason=failure_text(error, REFUSALS))
            ),
        )

    def _drawn(
        self,
        key: tuple,
        file: TilemapFile,
        shown: Shown,
        cgram: bytes,
        drawing: Drawing,
    ) -> None:
        image, zero = _picture(drawing.raster, cgram)
        kept = (image, zero, drawing.data)
        self._kept[key] = kept
        while len(self._kept) > KEPT_DRAWINGS:
            self._kept.popitem(last=False)
        self._put(file, shown, kept)

    def _put(
        self, file: TilemapFile, shown: Shown, kept: tuple[QImage, QRegion, bytes]
    ) -> None:
        image, zero, data = kept
        self._view = (file, shown, data)
        self.preview.show_sheet(image, zero, (shown.side, shown.side))
        self.preview.line.setText(self._summary)

    # -- the editor --------------------------------------------------------------

    def _can_edit(self, slot: Slot | None, reason: str) -> None:
        """Offer Edit on ``slot``, or say ``reason`` it is not offered."""
        self._editable = slot
        self.edit_button.setEnabled(slot is not None)
        self.edit_button.setToolTip(reason)

    def edit(self) -> None:
        """Ask for the editor on the file selected, drawn as it is here."""
        if self._editable is not None:
            self.edit_requested.emit(
                EditRequest(self.known, self._editable, self.chosen)
            )

    # -- the buttons ---------------------------------------------------------------

    def _sync_buttons(self) -> None:
        """The buttons both windows have, then Delete while a selected file
        is compressed and Import Image with a current level."""
        super()._sync_buttons()
        files = [file for file in self.selected if file.code is None]
        self.copy_button.setEnabled(
            any(self.statuses[file.relative].state is State.STOCK for file in files)
        )
        if self.selected and not files:
            self.copy_button.setToolTip(IN_CODE_SAID.format(name=self.selected[0].name))
        enable_import(
            self.import_button,
            self._workspace is not None and self._level_current is not None,
        )
        self._sync_delete(self.delete_button, self.selected, DELETE_TIP, not_deletable)

    def _not_duplicable(self, file: TilemapFile) -> str | None:
        return tilemap_added.not_duplicable(file)

    def copy_to_overlay(self) -> None:
        """Put each stock file selected in the overlay, written straight
        away in one save."""
        stock = [
            file
            for file in self.selected
            if self.statuses[file.relative].state is State.STOCK and file.code is None
        ]
        if not stock:
            return
        try:
            copy_to_overlay(self.project, stock)
        except REFUSALS as error:
            self._refusals("copied", [(names(stock), failure_text(error, REFUSALS))])
            return
        self._wrote(stock, f"Copied to the overlay: {names(stock)}.")

    def delete(self) -> None:
        """Delete each selected file Delete takes, once asked, naming what
        loads them, and with Expandable graphics on (:meth:`_expandable`): a
        file the cartridge ships staged made blank, which no undo reaches,
        as none reaches Revert, and Revert puts back; one the project added
        taken away straight to disk. An added tilemap the Tilemap Editor
        holds, or a level's tilemaps setting names, is refused by name
        without stopping the others, every refusal said in one message
        after. With added tilemaps gone the catalog is read again, landing
        on the row after the last of them, else the one before."""
        chosen = [file for file in self.selected if not_deletable(file) is None]
        if not chosen or not self._expandable(DELETE_NEEDED, DELETE_NEEDED_DETAIL):
            return
        if not self._ask_delete(
            chosen,
            " ".join(
                text
                for text, wanted in (
                    (BLANKS, not all(file.added for file in chosen)),
                    (TAKES_AWAY, any(file.added for file in chosen)),
                )
                if wanted
            ),
        ):
            return
        refused: list[tuple[str, str]] = []
        stock = [file for file in chosen if not file.added]
        if stock:
            try:
                make_blank(self._workspace, stock)
            except REFUSALS as error:
                refused.append((names(stock), failure_text(error, REFUSALS)))
                stock = []
        editing = self.editing()
        gone = []
        for file in chosen:
            if not file.added:
                continue
            if file.relative in editing:
                refused.append((file.name, EDITING.format(name=file.name)))
                continue
            try:
                tilemap_added.delete(self._workspace, file)
            except REFUSALS as error:
                refused.append((file.name, failure_text(error, REFUSALS)))
                continue
            self._workspace.unstage(file.relative)
            gone.append(file)
        said = f"Deleted {names([*stock, *gone])}."
        if gone:
            self._land(None if stock else self._neighbor(gone), said, None)
        elif stock:
            self.list_note.setText(said)
        self._refusals("deleted", refused)

    def revert(self) -> None:
        """Stage the stock file put back for each held file selected but
        those the project added, once asked."""
        held = [file for file in self.selected if self._revertible(file)]
        if held and self._confirm(
            f"Revert {names(held)}?",
            "The original file comes back when the project is saved. This "
            "cannot be undone.",
            "Revert",
        ):
            revert(self._workspace, held)
            self.list_note.setText(f"Reverted {names(held)}.")

    def import_image(self) -> None:
        """Ask Import Image for the current level, unsaved header edits
        included; the list and the drawing follow the step it stages, and
        the level's tab is made anew where the step set its header."""
        self._ask(
            import_dialog(
                self._workspace,
                self._pane,
                self._colors,
                self.features_requested.emit,
                self.build_offered.emit,
                self,
            ),
            lambda: None,
        )

    # -- tilemaps the project adds -------------------------------------------------

    def add_file(self) -> None:
        """Add a blank tilemap the cartridge does not ship, for the layer
        and under the number the add dialog asks for."""
        if not self._expandable(FEATURE_NEEDED, FEATURE_DETAIL):
            return
        project = self.project
        try:
            free = added_files.free_numbers(project, TILEMAP)
        except REFUSALS as error:
            self._warn("No tilemap can be added.", failure_text(error, REFUSALS))
            return
        dialog = AddTilemapDialog(TILEMAP, tilemap_added.LAYER_BY_LENGTH, free, self)
        chosen = self._ask(
            dialog,
            lambda: (
                dialog.chosen_number,
                dialog.chosen_length,
                dialog.chosen_description,
            ),
        )
        if chosen is None:
            return
        number, length, description = chosen
        one = AddedFile(number, length, TILEMAP, description)
        try:
            made = tilemap_added.add(project, one)
        except REFUSALS as error:
            self._refused(added_tilemap(one), "added", error)
            return
        self._land(made.name, f"Created {made.name}.", made)

    def duplicate_file(self) -> None:
        """Add a copy of the one file selected, its bytes as the workspace
        reads them, under a number and with a description asked for."""
        source = self.current
        if not self._expandable(FEATURE_NEEDED, FEATURE_DETAIL):
            return
        try:
            free = added_files.free_numbers(self.project, TILEMAP)
        except REFUSALS as error:
            self._refused(source, "duplicated", error)
            return
        dialog = DuplicateDialog(source.name, TILEMAP, free, self, TILEMAP_NOUN)
        chosen = self._ask(
            dialog, lambda: (dialog.chosen_number, dialog.chosen_description)
        )
        if chosen is None:
            return
        number, description = chosen
        try:
            made = tilemap_added.duplicate(self._workspace, source, number, description)
        except REFUSALS as error:
            self._refused(source, "duplicated", error)
            return
        self._land(made.name, f"Duplicated {source.name} into {made.name}.", made)

    def _paths_of(self, file: TilemapFile) -> tuple[Path, ...]:
        if file.code is not None:
            return (file.code.declared.document,)
        return super()._paths_of(file)

    def _describe(self, file: TilemapFile, description: str) -> TilemapFile:
        return tilemap_added.describe(self.project, file, description)

    def _picked(self, index: int) -> None:
        """A palette was picked: kept by name, and the file drawn under it."""
        self.chosen = self.picker.itemData(index)
        self._show_file()

    def _screen_picked(self, index: int) -> None:
        """A screen was picked: the file drawn on it."""
        self._screen = self.screen_picker.itemData(index)
        self._show_file()

    def _hovered(self, index: int) -> None:
        if self._view is None:
            return
        if index < 0:
            self.preview.line.setText(self._summary)
            return
        file, shown, data = self._view
        wide, _ = shown.size
        self.preview.line.setText(
            describe(file, data, shown.size, index % wide, index // wide)
        )

    # -- staged edits ----------------------------------------------------------------

    def _restamp(self) -> None:
        self._stamps = stamps(self.project, self.files)

    def _changed(self) -> None:
        """Besides the tilemaps' own: where the graphics staged moved, the
        file selected is drawn again over them, every drawing kept being
        over the graphics before."""
        super()._changed()
        if not self.files or self.reading:
            return
        now = held_graphics(self._workspace.view())
        if now != self._held_graphics:
            self._held_graphics = now
            self._kept.clear()
            self._show_file()

    # -- edits made outside --------------------------------------------------------

    def _graphics_written(self) -> None:
        """Graphics were written to the project's files, by an import or a
        revert in another window: where they moved, the file selected is
        drawn again over them, every drawing kept being over those before.
        Where what the title's scenes load moved, a feature switched among
        it, the catalog is read again."""
        if not self.files or self.reading:
            return
        try:
            title = title_tiles.loads_in(self._workspace.view(), self.known.graphics)
        except ValueError:
            # The reading says why.
            title = None
        if title != self.known.title:
            self.reload()
            return
        pictures = graphics.stamps(self.project)
        if pictures != self._graphics:
            self._graphics = pictures
            self._kept.clear()
            self._show_file()

    def _moved(self) -> list[TilemapFile] | None:
        """The tilemaps that moved; where a graphics file moved, every
        drawing is drawn again."""
        project = self.project
        now = stamps(project, self.files)
        pictures = graphics.stamps(project)
        if now == self._stamps and pictures == self._graphics:
            return None
        moved = graphics.moved(now, self._stamps)
        self._stamps = now
        if pictures != self._graphics:
            self._graphics = pictures
            self._kept.clear()
        return [file for file in self.files if project.overlay / file.relative in moved]

    def _restatus(self, files: Sequence[TilemapFile]) -> None:
        """Read ``files``' statuses again, show them, and forget their
        drawings; the buttons follow."""
        super()._restatus(files)
        moved = {file.relative for file in files}
        for key in [key for key in self._kept if key[0] in moved]:
            del self._kept[key]
        self._sync_buttons()
