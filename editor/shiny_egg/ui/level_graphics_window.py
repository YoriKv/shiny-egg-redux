"""Level > Level Graphics: the files the current tab's level loads, chosen
slot by slot, and VRAM as the level will hold them.

A modeless window the main window keeps, following the current tab while it
is shown; hidden, it reads nothing. Left, the choices: the header's four
tileset fields, the same rows and the same edit as Level > Level Header's
(:class:`~shiny_egg.ui.header_fields.HeaderFields`), and under them its two
animation fields, which only this window shows; then a row per slot of
the level's graphics setting under its heading, a searchable dropdown of the
tileset's file and every file that fits (:mod:`shiny_egg.level_graphics`),
and an Edit button that opens the file the dropdown shows in the Pixel
Editor under the palette entry picked over VRAM
(:attr:`LevelGraphicsWindow.edit_requested`). Last under Layer 2 and Layer 3,
a row for the layer's tilemap file built the same way
(:mod:`shiny_egg.level_tilemaps`), whose Edit opens the file in the Tilemap
Editor on the level (:attr:`LevelGraphicsWindow.tilemap_requested`). A
choice is one step of the project's history at once
(:func:`shiny_egg.level_settings.set_graphics`, ``set_tilemaps``); Undo,
Redo and Save are the main window's rows, added here. The dropdowns are
disabled while the project has no Advanced level settings, for a level its
loader does not hook, and while the settings file cannot be read, each said
above them, and Layer 3's tilemap under BG3 tileset ``$00``; Edit is
not.

Right, VRAM in word order (:func:`shiny_egg.level_graphics.read`, off the UI
thread): a band of characters for each file the level's scene program
loads, captioned, and a line for each run between. The runs of a band the
header's tile animation writes over are said under its caption, by their
words; a run of them between bands is a band of its own, drawn under the
rows of the file of its depth beside it, where the tab has a picture to draw
it from, else a line. Its bytes are the tab's
picture's with the files chosen since written over, so a choice shows before
any reload. Each band is drawn under the row Automatic picks for its file
from the level's usage, which Project > Graphics' picker overrules for every
band (:func:`~shiny_egg.graphics_rows.rows_for`,
:func:`~shiny_egg.ui.tile_sheet.fill_palette_picker`); the zoom is the
sheets'. The characters the pane's selected records draw are ringed on
their cells, and a gap's line counts those in it
(:func:`~shiny_egg.level_graphics.marks`), as the selection, a new picture
and a selected sprite's art change. Along the foot, Import Image… opens
:class:`~shiny_egg.ui.image_import_dialog.ImportImageDialog` for the
current level. ``docs/editor/level-graphics.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import replace

from PySide6.QtCore import QPoint, QPointF, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPaintEvent, QShowEvent
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import graphics, graphics_source, level_tilemaps
from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.graphics_layouts import Layout
from shiny_egg.graphics_rows import AUTOMATIC, PaletteRow, row_choice, rows_for
from shiny_egg.header import (
    ANIMATION_PALETTE,
    ANIMATION_TILESET,
    BG1_PALETTE,
    BG1_TILESET,
    BG2_PALETTE,
    BG2_TILESET,
    BG3_PALETTE,
    BG3_TILESET,
    SPRITE_PALETTE,
    SPRITE_TILESET,
)
from shiny_egg.header import fields as header_fields
from shiny_egg.level_colors import LevelCurrent, current_colors
from shiny_egg.level_graphics import (
    GROUPS,
    NO_MARKS,
    NO_SUCH_FILE,
    SLOTS,
    AnimatedBand,
    Asked,
    Band,
    Gap,
    Marks,
    Picture,
    Reading,
    file_name,
    hooked,
    marks,
    misfit,
    read,
    slot_entry,
    slot_file,
    slot_file_name,
)
from shiny_egg.level_settings import (
    LevelSettingsError,
    feature_on,
    level_graphics,
    read_settings,
    set_graphics,
    set_tilemaps,
    shown_graphics,
)
from shiny_egg.level_settings import level_tilemaps as level_tilemaps_of
from shiny_egg.level_tilemaps import LAYERS, TilemapLayer, edit_slot, tilemap_file
from shiny_egg.list_filters import spriteset
from shiny_egg.sprite_regions import unchanged
from shiny_egg.tilemap_layers import EditRequest, Slot
from shiny_egg.tilemaps import STAGED_INPUTS, Sources, sources_in
from shiny_egg.ui.file_list import GRAPHICS_READING, GRAPHICS_UNREAD, ROW_SAMPLE
from shiny_egg.ui.files_window import REFUSALS
from shiny_egg.ui.header_fields import HeaderFields
from shiny_egg.ui.image_import_dialog import (
    ImportImageDialog,
    enable_import,
    import_dialog,
)
from shiny_egg.ui.image_import_parts import IMPORT_IMAGE
from shiny_egg.ui.level_current import ColorFollower
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.level_window import LevelWindow
from shiny_egg.ui.messages import (
    NO_LEVEL_LOADED,
    answered,
    button_row,
    confirm,
    failure_text,
    note,
    push_button,
)
from shiny_egg.ui.picture_view import PictureArea
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.render import raster_to_image
from shiny_egg.ui.searchable_combo import SearchableComboBox, StillComboBox
from shiny_egg.ui.sheet_marks import MarkedSheet
from shiny_egg.ui.tile_sheet import (
    DEFAULT_ZOOM,
    TileSheet,
    fill_palette_picker,
    zoom_box,
)
from shiny_egg.ui.usage_counter import UsageCounter, usage_job
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace
from yi_tools.advanced_level_settings import LevelSettings

TITLE = "Level Graphics"
#: Said above the slot rows, each while it holds.
FEATURE_OFF = (
    "Choosing a level's own files needs Advanced level settings, which this "
    "project does not have on: each slot loads the tileset's file."
)
OTHER_LOADER = (
    "Levels in level mode $09 and $0A load their graphics another way: they "
    "have no files of their own, and the VRAM on the right is what the game "
    "loads for them."
)
#: Said under the VRAM where the level's usage cannot be counted.
UNCOUNTED = "Which palette rows the level uses for each file cannot be found: {reason}"
#: The first entry of a slot's dropdown, the file the header gives it, and
#: a tilemap row's where the tileset gives none.
TILESET = "From tileset: {file}"
TILESET_NONE = "From tileset: no tilemap"
#: The headings of a slot's dropdown, and of a tilemap row's.
FITS = "Files that fit this slot"
TILEMAP_FITS = "Tilemaps that fit this layer"
KEPT = "Kept: {reason}"
#: What Layer 3's group says under BG3 tileset $00.
NO_LAYER_3 = (
    "BG3 tileset $00 loads no Layer 3 tilemap, so the level takes no Layer 3 file."
)
#: A tilemap row's tooltip.
TILEMAP_TIP = (
    "{name}: the level loads this file whole into VRAM ${address:04X}. The "
    "tileset's file is the one its {field} picks."
)
#: A slot's tooltip.
SLOT_TIP = (
    "{name}: the level loads this slot's file ({compression}) into VRAM "
    "${address:04X}. The tileset's file is the {ordinal} of those its {field} "
    "picks."
)
ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth")
FIELD_NAMES = {
    BG1_TILESET: "BG1 tileset",
    BG2_TILESET: "BG2 tileset",
    BG3_TILESET: "BG3 tileset",
    SPRITE_TILESET: "sprite tileset",
}
#: The tileset fields, in the header's order.
TILESET_FIELDS = (
    BG1_TILESET,
    BG2_TILESET,
    BG3_TILESET,
    SPRITE_TILESET,
    ANIMATION_TILESET,
)
#: The palette fields, in a group under the tilesets.
PALETTE_FIELDS = (
    BG1_PALETTE,
    BG2_PALETTE,
    BG3_PALETTE,
    SPRITE_PALETTE,
    ANIMATION_PALETTE,
)
#: The heading of :data:`PALETTE_FIELDS`' group.
PALETTES = "Palettes"
#: The question's button that makes a tileset change.
CHANGE = "Change"
#: A slot's Edit button: its tooltip, and why it is disabled.
EDIT = "Edit"
EDIT_TIP = (
    "Edit {name}'s pixels in the Pixel Editor, in the colors picked in the "
    "Palette box above VRAM"
)
EDIT_UNREAD = "The level's graphics files have not been read."
EDIT_MISSING = f"{{name}} cannot be edited: {NO_SUCH_FILE}."
#: A tilemap row's Edit button: its tooltip, and why it is disabled.
TILEMAP_EDIT_TIP = "Edit {name} in the Tilemap Editor, drawn on {screen}"
TILEMAP_UNREAD = "The tilemaps have not been read."
TILEMAP_NONE = "No {name} is loaded: there is none to edit."
TILEMAP_UNDRAWN = "{name} cannot be edited: {reason}."
TILEMAP_UNSOURCED = "The tilemaps cannot be read: {reason}"
#: A slot dropdown's width, by a typical entry.
SLOT_SAMPLE = "From tileset: LZ16 $5E  sprite sets $04, $0B, $1C, $2A"
#: A gap's line where the selection draws characters in it.
IN_GAP = "{text} · {count} of the selected tiles"
#: A line under a band's caption per run of it the tile animation writes
#: over: its words, and what writes them.
ANIMATED_NOTE = "Animated ${start:04X}-${last:04X}: {what}"
#: The line beside the zoom while something is selected.
SELECTION_LINE = "Selection: {tiles}"
#: The tileset's entry's data in a slot's dropdown.
HEADER_FILE = -1
WINDOW_SIZE = (1180, 820)


def vram_text(band: Band | AnimatedBand | Gap) -> str:
    """A band's or a gap's words: what it is, and where in VRAM."""
    if isinstance(band, Gap):
        return f"${band.start:04X}-${band.end - 1:04X}   {band.text}"
    return f"{band.caption}   ${band.start:04X}"


class VramSheet(TileSheet):
    """A band's sheet, the selection's cells ringed: black outside, white
    in, on the edges of the cell's picture pixels at every zoom."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._marked: frozenset[int] = frozenset()

    @property
    def marked(self) -> frozenset[int]:
        return self._marked

    def set_marked(self, cells: frozenset[int]) -> None:
        if cells != self._marked:
            self._marked = cells
            self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        if not self._marked or self.image.isNull():
            return
        scale = self.magnification
        painter = QPainter(self)
        painter.scale(1 / scale.ratio, 1 / scale.ratio)
        for index in self._marked:
            MarkedSheet.draw_ring(painter, self._outline(index))
        painter.end()

    def _outline(self, index: int) -> QRect:
        """Cell ``index``'s outline in physical pixels."""
        box = self.cell_rect(index)
        return MarkedSheet.outline(
            self.magnification, box.left(), box.top(), box.width(), box.height()
        )

    def cell_box(self, index: int) -> QRect:
        """Cell ``index``'s rectangle in logical pixels."""
        box = self.cell_rect(index)
        zoom = self.logical_zoom
        left, top = int(box.left() * zoom), int(box.top() * zoom)
        return QRect(
            left,
            top,
            max(int(box.width() * zoom), 1),
            max(int(box.height() * zoom), 1),
        )


class VramArea(PictureArea):
    """The column of bands, scrolled: Ctrl and the wheel step the zoom box,
    Shift and the wheel scroll across, as a sheet's area does."""

    def __init__(self, zooms, parent: QWidget | None = None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self._zooms = zooms
        self.setWidgetResizable(True)

    def _wheel_zoom(self, steps: int, at: QPointF) -> None:
        step = self._zooms.currentIndex() + steps
        self._zooms.setCurrentIndex(min(max(step, 0), self._zooms.count() - 1))


def _row(
    form: QFormLayout,
    name: str,
    chosen: Callable[[int], None],
    edit: Callable[[], None],
) -> tuple[QLabel, StillComboBox, QPushButton]:
    """A row of ``form``: the label ``name``, a dropdown whose choice calls
    ``chosen`` with its row, and an Edit button beside it calling
    ``edit``."""
    label = QLabel(name)
    combo = StillComboBox(SLOT_SAMPLE)
    combo.activated.connect(chosen)
    button = QPushButton(EDIT)
    button.setAutoDefault(False)
    button.clicked.connect(edit)
    field = QHBoxLayout()
    field.addWidget(combo, 1)
    field.addWidget(button)
    form.addRow(label, field)
    return label, combo, button


def _fill_choices(
    combo: StillComboBox,
    tileset: str,
    fits: str,
    offered: Mapping[int, tuple[str, str]],
    number: int | None,
    kept: Callable[[], tuple[str | None, str]],
) -> None:
    """Fill a row's dropdown: ``tileset``, the tileset's file, first; then
    under the heading ``fits`` each file ``offered`` by number, its name
    and what it is; then, where the setting's ``number`` is none of those,
    the file under :data:`KEPT` with the reason and name ``kept`` gives.
    The setting's entry is made current, the tileset's for ``None``."""
    combo.blockSignals(True)
    combo.clear()
    combo.addItem(tileset, HEADER_FILE)
    combo.add_category(fits)
    for one, (name, purpose) in offered.items():
        combo.addItem(f"{name}  {purpose}", one)
        combo.setItemData(combo.count() - 1, purpose, Qt.ItemDataRole.ToolTipRole)
    if number is not None and number not in offered:
        reason, name = kept()
        combo.add_category(KEPT.format(reason=reason))
        combo.addItem(name, number)
    combo.setCurrentIndex(combo.findData(HEADER_FILE if number is None else number))
    combo.blockSignals(False)


class LevelGraphicsWindow(LevelWindow):
    """The current tab's level's graphics. Kept by the main window for its
    whole life and given each workspace by :meth:`set_workspace`."""

    TITLE = TITLE
    #: A slot's Edit was clicked: the file it shows, and the palette entry
    #: picked over VRAM, as Project > Graphics' Edit Pixels asks.
    edit_requested = Signal(object, str)
    #: A tilemap row's Edit was clicked: an
    #: :class:`~shiny_egg.tilemap_layers.EditRequest` on the file it shows,
    #: as Project > Tilemaps' Edit asks.
    tilemap_requested = Signal(object)
    #: An Import Image the level shows only after a build was staged: the
    #: main window offers to save and build.
    build_offered = Signal()

    def __init__(self, pane: LevelPane, parent: QWidget | None = None) -> None:
        super().__init__(pane, parent)
        self._reader = Reader(self)
        self._counter = Reader(self)
        #: Reads the tilemaps' sources each time the window is shown, which
        #: a tilemap row's Edit hands the Tilemap Editor.
        self._sourcing = Reader(self)
        self._known: Sources | None = None
        #: :data:`~shiny_egg.tilemaps.STAGED_INPUTS` as the sources last
        #: asked for read them.
        self._sourced: tuple[bytes, ...] = ()
        #: Why a tilemap row's Edit opens nothing while there are no sources.
        self._unsourced = TILEMAP_UNREAD
        self._counting = UsageCounter(
            self, self._counter, self._count, self._counted, self._uncounted
        )
        #: Marks the selection once the events of the moment are handled.
        self._marking = WorkspaceFollower(self, self._mark)
        #: Where the selection's characters lie in the column drawn.
        self.marks: Marks = NO_MARKS
        #: The tab and selection last marked, and whether a mark still is to
        #: be scrolled to for it.
        self._marked_for: tuple | None = None
        self._scroll_due = False
        #: What the last reading was asked for, and what it found.
        self._asked: tuple[Asked, object] | None = None
        self.reading_found: Reading | None = None
        #: What the slot rows were last filled from.
        self._filled: tuple | None = None
        #: The picker's entry: :data:`AUTOMATIC`, or a row by name.
        self.chosen = AUTOMATIC

        self.nothing = QLabel(NO_LEVEL_LOADED)
        # -- left: the choices
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        tilesets = QGroupBox("Tilesets")
        palettes = QGroupBox(PALETTES)
        tileset_form = QFormLayout(tilesets)
        palette_form = QFormLayout(palettes)
        self.fields = HeaderFields(
            pane,
            TILESET_FIELDS + PALETTE_FIELDS,
            lambda index, label, cell: (
                palette_form if index in PALETTE_FIELDS else tileset_form
            ).addRow(label, cell),
            lambda message, detail: self._ask(message, detail),
            self._later,
            self,
        )
        self.unread = note()
        self.unread.setVisible(False)
        column.addWidget(tilesets)
        column.addWidget(palettes)
        column.addWidget(self.unread)
        column.addLayout(self._feature_row(FEATURE_OFF))
        self.other_loader = note(OTHER_LOADER)
        self.unreadable = note()
        self.reading_note = note()
        for line in (self.other_loader, self.unreadable, self.reading_note):
            column.addWidget(line)
        #: Each slot's label, dropdown and Edit button.
        self.slot_labels: list[QLabel] = []
        self.slot_combos: list[StillComboBox] = []
        self.slot_buttons: list[QPushButton] = []
        #: The file each slot's dropdown shows, as last filled, ``None``
        #: where the project has no such file, and its button's tooltip.
        self.slot_files: list[GraphicsFile | None] = [None] * len(SLOTS)
        self._edit_tips: list[str] = [EDIT_UNREAD] * len(SLOTS)
        #: Each tilemap row's label, dropdown and Edit button, in
        #: :data:`~shiny_egg.level_tilemaps.LAYERS` order; the file its Edit
        #: opens as last filled, or why it opens none. A row is the last of
        #: its layer's group.
        self.no_layer_3 = note(NO_LAYER_3)
        self.no_layer_3.setVisible(False)
        self.tilemap_labels: list[QLabel] = []
        self.tilemap_combos: list[StillComboBox] = []
        self.tilemap_buttons: list[QPushButton] = []
        self.tilemap_slots: list[Slot | str] = [TILEMAP_UNREAD] * len(LAYERS)
        for group in GROUPS:
            box = QGroupBox(group)
            form = QFormLayout(box)
            for info in SLOTS:
                if info.group != group:
                    continue
                label, combo, button = _row(
                    form,
                    info.name,
                    lambda row, slot=info.slot: self._chosen(slot, row),
                    lambda _=False, slot=info.slot: self._edit(slot),
                )
                self.slot_labels.append(label)
                self.slot_combos.append(combo)
                self.slot_buttons.append(button)
            for layer in LAYERS:
                if group != f"Layer {layer.layer}":
                    continue
                label, combo, button = _row(
                    form,
                    layer.name,
                    lambda row, at=layer.index: self._tilemap_chosen(at, row),
                    lambda _=False, at=layer.index: self._edit_tilemap(at),
                )
                self.tilemap_labels.append(label)
                self.tilemap_combos.append(combo)
                self.tilemap_buttons.append(button)
                if layer.layer == 3:
                    form.addRow(self.no_layer_3)
            column.addWidget(box)
        if len(self.tilemap_combos) != len(LAYERS):
            raise ValueError("a tilemap layer has no group of its own")
        self._sync_edits(False)
        column.addStretch()
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setWidget(left)

        # -- right: VRAM
        right = QWidget()
        vram = QVBoxLayout(right)
        vram.setContentsMargins(0, 0, 0, 0)
        tools = QHBoxLayout()
        tools.addWidget(QLabel("Palette:"))
        self.picker = SearchableComboBox(ROW_SAMPLE)
        self.picker.activated.connect(self._picked)
        tools.addWidget(self.picker)
        self.zoom = zoom_box(DEFAULT_ZOOM)
        self.zoom.currentIndexChanged.connect(self._zoomed)
        tools.addWidget(self.zoom)
        tools.addStretch(1)
        self.selection_line = QLabel()
        self.selection_line.setVisible(False)
        tools.addWidget(self.selection_line)
        vram.addLayout(tools)
        self.colors_note = note()
        self.colors_note.setVisible(False)
        vram.addWidget(self.colors_note)
        self.vram_note = note()
        self.vram_note.setVisible(False)
        vram.addWidget(self.vram_note)
        self.area = VramArea(self.zoom)
        self._column_widget = QWidget()
        self._column = QVBoxLayout(self._column_widget)
        self._column.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        self.area.setWidget(self._column_widget)
        vram.addWidget(self.area, 1)
        #: Each band's sheet and its band, a file's or the animation's, as
        #: drawn.
        self.sheets: list[tuple[Band | AnimatedBand, VramSheet]] = []
        #: The captions of the bands and lines, in VRAM order.
        self.captions: list[QLabel] = []
        #: The line under each band's caption that the tile animation
        #: writes over, in VRAM order.
        self.animated_notes: list[QLabel] = []
        #: Each band's sheet and each gap with its line, by its index in the
        #: column.
        self._band_sheets: dict[int, VramSheet] = {}
        self._gap_lines: dict[int, tuple[Gap, QLabel]] = {}

        self.body = QSplitter()
        self.body.addWidget(left_scroll)
        self.body.addWidget(right)
        self.body.setStretchFactor(1, 1)
        outer = QVBoxLayout(self)
        outer.addWidget(self.nothing)
        outer.addWidget(self.body, 1)
        self.import_button = push_button(IMPORT_IMAGE, self.import_image)
        outer.addLayout(button_row(self, [self.import_button]))
        self.resize(*WINDOW_SIZE)
        self._rows_area = left_scroll
        #: The palette rows of each layout, and what they were built from.
        self._rows: dict[Layout, list[PaletteRow]] = {}
        self._rows_source: tuple | None = None
        #: Whether the rows have been given their width, once they are filled.
        self._rows_fitted = False

        #: The palette sources and the current level, read again as the
        #: workspace and the pane change while the window is open.
        self._follower = ColorFollower(
            pane, self.colors_note, self._colors_changed, self.isVisible, self
        )
        for signal in (pane.level_changed, pane.art_arrived):
            signal.connect(self._count_later)
        for signal in (pane.changed, pane.level_changed, pane.art_arrived):
            signal.connect(self._mark_later)
        self._show_now()

    # -- the workspace -----------------------------------------------------------

    def set_workspace(self, workspace: Workspace | None) -> None:
        """Follow ``workspace`` from here on; ``None`` when no project is
        open."""
        self.fields.set_workspace(workspace)
        if workspace is None:
            self._follower.leave()
        else:
            self._follower.follow(workspace, self._later)
        self._reader.forget()
        self._counter.forget()
        self._sourcing.forget()
        self._known = None
        self._unsourced = TILEMAP_UNREAD
        self._asked = None
        self.reading_found = None
        self._filled = None
        self._counting.forget()
        self._marked_for = None
        self._sync_edits(False)

    @property
    def _workspace(self) -> Workspace | None:
        return self._follower.workspace

    @property
    def reading(self) -> bool:
        """A reading asked for, the saved headers', the files' or the
        usage's, has not landed yet."""
        return (
            self.fields.reading
            or self._reader.reading
            or self._counter.reading
            or self._sourcing.reading
            or self._showing.pending
            or self._counting.pending
            or self._marking.pending
        )

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._read_sources()

    def _read_sources(self) -> None:
        """Read the tilemaps' sources again, off the UI thread, of the
        workspace as it stands: at each showing, as the saved levels and the
        source may have moved while the window was hidden, and when the
        files they read as staged move."""
        workspace = self._workspace
        if workspace is None:
            return
        view = workspace.view()
        self._sourced = tuple(view.read_file(path) for path in STAGED_INPUTS)
        self._sourcing.ask(
            lambda: sources_in(view), self._sources_read, self._sources_unread
        )

    def _sources_read(self, known: Sources) -> None:
        self._known = known
        self._filled = None
        self._fill_slots()

    def _sources_unread(self, error: Exception) -> None:
        self._known = None
        self._unsourced = TILEMAP_UNSOURCED.format(reason=failure_text(error, REFUSALS))
        self._filled = None
        self._fill_slots()

    def _count_later(self) -> None:
        if self.isVisible():
            self._counting.later()

    def _colors_changed(self, _moved: bool) -> None:
        """The palette sources or the current level were read again: the
        bands recolored, and the level shown again."""
        self._recolor()
        self._later()

    # -- showing -------------------------------------------------------------

    def _show(self) -> None:
        """Show the current tab's level: the header's rows, the slot rows'
        state, and a reading asked for where what it reads moved. Nothing
        is read while the window is hidden."""
        editor = self._pane.editor
        document = None if editor is None else editor.document
        self.nothing.setVisible(document is None)
        self.body.setVisible(document is not None)
        enable_import(
            self.import_button, document is not None and self._workspace is not None
        )
        if document is None or not self.isVisible() or self._workspace is None:
            return
        unread = self.fields.unread_text
        self.unread.setText(unread)
        self.unread.setVisible(bool(unread))
        self.fields.show_document(document)
        if self._sourced != tuple(
            self._workspace.read_file(path) for path in STAGED_INPUTS
        ):
            # An added file or a setting staged, as an import, or undone.
            self._read_sources()
        if self._follower.level_current is None or (
            self._follower.level_current.level != self._pane.level
        ):
            self._follower.read()
        self._ask_reading(document)
        self._fill_slots()
        self._mark_later()

    def _state(self) -> tuple:
        """What the slot rows are filled from besides the reading: the
        level, its settings (or why the file cannot be read), whether the
        project has the feature, whether its loader is hooked and the
        header's fields."""
        workspace = self._workspace
        level = self._pane.level
        try:
            held: LevelSettings | str = read_settings(workspace).get(
                level, LevelSettings(level)
            )
        except LevelSettingsError as error:
            held = str(error)
        document = self._pane.editor.document
        fields = tuple(header_fields(document.header, document.header_bits))
        return level, held, feature_on(workspace), hooked(fields), fields

    def _asked_now(self, document) -> Asked:  # noqa: ANN001
        """The reading the current tab asks for."""
        pane = self._pane
        level = pane.level
        tab = pane.tab
        fields = tuple(header_fields(document.header, document.header_bits))
        workspace = self._workspace
        try:
            held = read_settings(workspace).get(level, LevelSettings(level))
        except LevelSettingsError:
            held = LevelSettings(level)
        on = feature_on(workspace)
        picture = None
        patches = pane.drawn_patches(level)
        project = workspace.project
        if (
            tab.snapshot is not None
            and tab.pictured is not None
            and patches is not None
            and project.built
        ):
            pictured = tab.pictured
            picture = Picture(
                tab.snapshot.vram,
                tuple(header_fields(pictured.header, pictured.header_bits)),
                project.rom,
                patches,
            )
        return Asked(
            level,
            fields,
            pane.stage_map.world_of(level),
            held.graphics if on else None,
            picture,
            held.tilemaps if on else None,
        )

    def _ask_reading(self, document) -> None:  # noqa: ANN001
        """Ask for the files and VRAM where what they are read from moved:
        the level, its header, its setting, its picture or the staged
        files."""
        asked = self._asked_now(document)
        view = self._workspace.view()
        key = (asked, view.changes)
        if self._asked == key:
            return
        self._asked = key
        if self.reading_found is None:
            self.reading_note.setText(GRAPHICS_READING)
        self._reader.ask(lambda: read(view, asked), self._read, self._unread)

    def _read(self, found: Reading) -> None:
        self.reading_found = found
        self.reading_note.setText("")
        self._fill_slots()
        self._draw()
        current = self._level_current
        if current is None or self._counting.level != current.level:
            self._count_later()

    def _unread(self, error: Exception) -> None:
        self.reading_found = None
        self._filled = None
        self.reading_note.setText(
            GRAPHICS_UNREAD.format(reason=failure_text(error, REFUSALS))
        )
        self._fill_slots()
        self._draw()

    # -- the slot rows ---------------------------------------------------------

    def _fill_slots(self) -> None:
        """The slot rows as the reading and the level's setting have them,
        the dropdowns enabled while a choice can be made and the Edit
        buttons while the reading is the level's; filled again only when
        what they show moved."""
        if self._pane.editor is None or self._pane.editor.document is None:
            return
        level, held, on, own_loader, fields = state = self._state()
        unreadable = held if isinstance(held, str) else ""
        self.feature_off.setVisible(not on)
        self.features_button.setVisible(not on)
        self.other_loader.setVisible(not own_loader)
        self.unreadable.setText(unreadable)
        self.unreadable.setVisible(bool(unreadable))
        found = self.reading_found
        self.reading_note.setVisible(bool(self.reading_note.text()))
        enabled = (
            found is not None
            and found.asked.level == level
            and on
            and own_loader
            and not unreadable
        )
        for combo in self.slot_combos:
            combo.setEnabled(enabled)
        layer_3 = bool(fields[BG3_TILESET])
        self.no_layer_3.setVisible(not layer_3)
        for layer, combo in zip(LAYERS, self.tilemap_combos, strict=True):
            combo.setEnabled(enabled and (layer.layer == 2 or layer_3))
        current = found is not None and found.asked.level == level
        if current:
            filled = (
                state,
                found.files,
                found.offered,
                found.header,
                found.tilemaps,
                self._known,
            )
            if filled != self._filled:
                self._filled = filled
                settings = held if isinstance(held, LevelSettings) and on else None
                setting = None if settings is None else settings.graphics
                for info, label, combo in zip(
                    SLOTS, self.slot_labels, self.slot_combos, strict=True
                ):
                    self._fill_slot(info.slot, label, combo, found, setting)
                tilemaps = None if settings is None else settings.tilemaps
                for layer in LAYERS:
                    self._fill_tilemap(layer, found, tilemaps)
                QTimer.singleShot(0, self._fit_rows)
        self._sync_edits(current)

    def _fit_rows(self) -> None:
        """The rows at their full width the first time they are filled, so
        no Edit button starts out clipped."""
        if self._rows_fitted:
            return
        self._rows_fitted = True
        area = self._rows_area
        held = area.widget()
        rows = (
            max(held.sizeHint().width(), held.minimumSizeHint().width())
            + area.verticalScrollBar().sizeHint().width()
            + 2 * area.frameWidth()
        )
        room = self.body.width() - self.body.handleWidth()
        self.body.setSizes([rows, room - rows])

    def _sync_edits(self, current: bool) -> None:
        """Enable each Edit button whose row shows a file it can open, while
        ``current``: while the last reading is of the current level."""
        for file, tip, button in zip(
            self.slot_files, self._edit_tips, self.slot_buttons, strict=True
        ):
            button.setEnabled(current and file is not None)
            button.setToolTip(tip if current else EDIT_UNREAD)
        for slot, button in zip(self.tilemap_slots, self.tilemap_buttons, strict=True):
            opens = isinstance(slot, Slot)
            button.setEnabled(current and opens)
            if not current:
                button.setToolTip(EDIT_UNREAD)
            elif opens:
                button.setToolTip(
                    TILEMAP_EDIT_TIP.format(
                        name=slot.file.name, screen=slot.scene.screen
                    )
                )
            else:
                button.setToolTip(slot)

    def _fill_slot(
        self,
        slot: int,
        label: QLabel,
        combo: StillComboBox,
        found: Reading,
        setting: tuple[int | None, ...] | None,
    ) -> None:
        """One slot's row: the tileset's file, the files that fit, and the
        file the setting names where none of those is it; and the file its
        Edit button opens, the one the dropdown shows."""
        info = SLOTS[slot]
        entry = slot_entry(found.loading, slot)
        fit = found.fits[slot]
        lz16 = entry.lz16
        label.setText(f"{info.name}   ${entry.destination:04X}")
        label.setToolTip(
            SLOT_TIP.format(
                name=info.name,
                compression="LZ16" if lz16 else "LZ2",
                address=entry.destination,
                ordinal=ORDINALS[info.file],
                field=FIELD_NAMES[info.field],
            )
        )
        files = {one.ids[0]: one for one in found.offered[slot]}
        number = None if setting is None else setting[slot]
        _fill_choices(
            combo,
            TILESET.format(file=file_name(lz16, found.header[slot])),
            FITS,
            {number: (one.name, one.purpose) for number, one in files.items()},
            number,
            lambda: (
                misfit(found.files, fit, number),
                slot_file_name(found.files, fit, number),
            ),
        )
        shows = found.header[slot] if number is None else number
        file = slot_file(found.files, fit, shows)
        self.slot_files[slot] = file
        self._edit_tips[slot] = (
            EDIT_MISSING.format(name=slot_file_name(found.files, fit, shows))
            if file is None
            else EDIT_TIP.format(name=file.name)
        )

    def _fill_tilemap(
        self,
        layer: TilemapLayer,
        found: Reading,
        setting: tuple[int | None, ...] | None,
    ) -> None:
        """One tilemap row, as :meth:`_fill_slot` fills a slot's: the
        tileset's file, the files that fit, and the file the setting names
        where none of those is it; and the file its Edit opens, the one the
        dropdown shows, on the level where its load places it."""
        maps = found.tilemaps
        at = layer.index
        label = self.tilemap_labels[at]
        label.setText(f"{layer.name}   ${layer.address:04X}")
        label.setToolTip(
            TILEMAP_TIP.format(
                name=layer.name, address=layer.address, field=FIELD_NAMES[layer.field]
            )
        )
        tileset = maps.tileset[at]
        number = None if setting is None else setting[at]
        files = maps.files
        first = (
            TILESET_NONE
            if tileset is None
            else TILESET.format(file=level_tilemaps.tilemap_file_name(files, tileset))
        )
        _fill_choices(
            self.tilemap_combos[at],
            first,
            TILEMAP_FITS,
            {one.id: (one.name, one.purpose) for one in maps.offered[at]},
            number,
            lambda: (
                level_tilemaps.misfit(files, maps.fits[at], number),
                level_tilemaps.tilemap_file_name(files, number),
            ),
        )
        shows = tileset if number is None else number
        self.tilemap_slots[at] = self._tilemap_slot(layer, found, shows, setting)

    def _tilemap_slot(
        self,
        layer: TilemapLayer,
        found: Reading,
        number: int | None,
        setting: tuple[int | None, ...] | None,
    ) -> Slot | str:
        """What a tilemap row's Edit opens, file ``number`` on the level's
        scene, or why it opens nothing."""
        if number is None:
            return TILEMAP_NONE.format(name=layer.name)
        files = found.tilemaps.files
        file = tilemap_file(files, number)
        if file is None:
            return TILEMAP_UNDRAWN.format(
                name=level_tilemaps.tilemap_file_name(files, number),
                reason=level_tilemaps.NO_SUCH_TILEMAP,
            )
        known = self._known
        if known is None:
            return self._unsourced
        asked = found.asked
        shown = edit_slot(
            file,
            known,
            asked.level,
            asked.fields,
            asked.world,
            asked.graphics,
            setting,
        )
        if isinstance(shown, Slot):
            return shown
        return TILEMAP_UNDRAWN.format(name=file.name, reason=shown)

    def _chosen(self, slot: int, row: int) -> None:
        """Make slot ``slot`` load the file of its dropdown's ``row``: one
        step of the project's history, none when it already does."""
        level = self._pane.level
        workspace = self._workspace
        data = self.slot_combos[slot].itemData(row)
        held = level_graphics(workspace, level) or (None,) * len(SLOTS)
        wanted = list(held)
        wanted[slot] = None if data == HEADER_FILE else data
        if tuple(wanted) == held:
            return
        set_graphics(workspace, level, wanted)
        # The sprite list's In this spriteset follows the pane's changed.
        self._pane.changed.emit()

    def _edit(self, slot: int) -> None:
        """Ask for the Pixel Editor on the file slot ``slot`` shows, in the
        palette entry picked over VRAM."""
        self.edit_requested.emit(self.slot_files[slot], self.chosen)

    def _tilemap_chosen(self, at: int, row: int) -> None:
        """Make the tilemap row ``at`` load the file of its dropdown's
        ``row``: one step of the project's history, none when it already
        does."""
        level = self._pane.level
        workspace = self._workspace
        data = self.tilemap_combos[at].itemData(row)
        held = level_tilemaps_of(workspace, level) or (None,) * len(LAYERS)
        wanted = list(held)
        wanted[at] = None if data == HEADER_FILE else data
        if tuple(wanted) == held:
            return
        set_tilemaps(workspace, level, wanted)

    def _edit_tilemap(self, at: int) -> None:
        """Ask for the Tilemap Editor on the file tilemap row ``at`` shows,
        drawn on the level, under Automatic's colors."""
        slot = self.tilemap_slots[at]
        assert isinstance(slot, Slot)  # the button is enabled only for one
        self.tilemap_requested.emit(EditRequest(self._known, slot, AUTOMATIC))

    def import_image(self) -> None:
        """Ask Import Image for the current level, unsaved header edits
        included; the windows follow the step it stages, and the level's
        tab is made anew where the step set its header."""
        self._run_import(
            import_dialog(
                self._workspace,
                self._pane,
                self._follower.colors,
                self.features_requested.emit,
                self.build_offered.emit,
                self,
            )
        )

    def _run_import(self, dialog: ImportImageDialog) -> None:
        """Run ``dialog``; a method so a test can drive it."""
        answered(dialog, lambda: None)

    # -- VRAM ---------------------------------------------------------------------

    @property
    def _level_current(self) -> LevelCurrent | None:
        return self._follower.level_current

    def _used(self, file: GraphicsFile) -> Mapping[int, int]:
        current = self._level_current
        return self._counting.used(file, None if current is None else current.level)

    def _rows_of(self, file: GraphicsFile) -> list[PaletteRow]:
        """Every row ``file`` can be drawn under. The rows are its layout's,
        so they are built once for the bands of a layout and kept while the
        palette catalogue and the level on show are the same."""
        colors = self._follower.colors
        source = (colors.blob, colors.families, self._level_current)
        held = self._rows_source
        if held is None or any(
            mine is not theirs for mine, theirs in zip(held, source, strict=True)
        ):
            self._rows_source = source
            self._rows = {}
        if file.layout not in self._rows:
            self._rows[file.layout] = rows_for(file, colors, self._level_current)
        return self._rows[file.layout]

    def row_for(self, file: GraphicsFile) -> PaletteRow:
        """The row ``file``'s band is drawn under: the one picked where
        ``file`` has it, else Automatic's guess for it."""
        return row_choice(
            file,
            self._rows_of(file),
            self.chosen,
            current_colors(self._level_current) is not None,
            self._used(file),
        ).row

    def _fill_picker(self, bands: Sequence[Band]) -> None:
        """Offer Automatic, then the rows of the first 4bpp band and the
        groups of the first 2bpp one, each name once."""
        rows: list[PaletteRow] = []
        seen: set[str] = set()
        layouts = set()
        for band in bands:
            if band.file.layout in layouts:
                continue
            layouts.add(band.file.layout)
            for row in self._rows_of(band.file):
                if row.name not in seen:
                    seen.add(row.name)
                    rows.append(row)
        fill_palette_picker(self.picker, rows, None, self.chosen, bool(bands), {})

    def _draw(self) -> None:
        """Lay out the column again from the last reading, each band under
        its row."""
        while self._column.count():
            item = self._column.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.sheets = []
        self.captions = []
        self.animated_notes = []
        self._band_sheets = {}
        self._gap_lines = {}
        found = self.reading_found
        if found is None:
            self._fill_picker(())
            self._mark()
            return
        bands = [one for one in found.column if isinstance(one, Band)]
        self._fill_picker(bands)
        zoom = self.zoom.currentData()
        for index, one in enumerate(found.column):
            caption = (
                note(vram_text(one)) if isinstance(one, Gap) else QLabel(vram_text(one))
            )
            self.captions.append(caption)
            self._column.addWidget(caption)
            if isinstance(one, Gap):
                self._gap_lines[index] = (one, caption)
                continue
            for run in one.animated if isinstance(one, Band) else ():
                line = note(
                    ANIMATED_NOTE.format(
                        start=run.start, last=run.end - 1, what=run.text
                    )
                )
                self.animated_notes.append(line)
                self._column.addWidget(line)
            frame = QFrame()
            frame.setFrameShape(QFrame.Shape.Box)
            frame.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            inside = QVBoxLayout(frame)
            inside.setContentsMargins(1, 1, 1, 1)
            sheet = VramSheet()
            sheet.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            sheet.set_zoom(zoom)
            inside.addWidget(sheet)
            self._column.addWidget(frame)
            self.sheets.append((one, sheet))
            self._band_sheets[index] = sheet
            self._paint(one, sheet)
        self._mark()

    def _paint(self, band: Band | AnimatedBand, sheet: VramSheet) -> None:
        """Draw ``band``'s characters on ``sheet`` under the row of the file
        it is drawn with."""
        file = replace(band.drawn_with, size=len(band.data))
        pixels = file.layout.decode(band.data)
        image = raster_to_image(
            graphics.raster(file, pixels, self.row_for(band.drawn_with).colors)
        ).copy()
        sheet.set_sheet(image, None, file.layout.cell)
        sheet.setFixedSize(sheet.sizeHint())

    def _recolor(self) -> None:
        for band, sheet in self.sheets:
            self._paint(band, sheet)

    def _picked(self, index: int) -> None:
        """A row was picked: kept by name, and every band drawn under it
        where its file has it."""
        self.chosen = self.picker.itemData(index)
        self._recolor()

    def _zoomed(self) -> None:
        zoom = self.zoom.currentData()
        for _, sheet in self.sheets:
            sheet.set_zoom(zoom)
            sheet.setFixedSize(sheet.sizeHint())

    # -- the selection's marks ---------------------------------------------------

    def _mark_later(self) -> None:
        if self.isVisible():
            self._marking.later()

    def _mark(self) -> None:
        """Mark the characters the current tab's selection draws
        (:func:`~shiny_egg.graphics_source.selection_characters`) on the
        column the last reading drew for its level; none while it shows
        another level or the tab has no picture. A sprite past a Sprite
        Graphics Changer marks none in a slot that holds another file there
        than the column draws. A selection changed to one
        with marks, none of them in view, is scrolled to."""
        self._marking.cancel()
        tab = self._pane.tab
        found = self.reading_found
        selection = frozenset() if tab is None else tab.editor.selection
        wanted = None if tab is None else (tab.level, selection)
        if wanted != self._marked_for:
            self._marked_for = wanted
            self._scroll_due = True
        if (
            tab is None
            or tab.snapshot is None
            or not selection
            or found is None
            or found.asked.level != tab.level
        ):
            self.marks = NO_MARKS
        else:
            editor = tab.editor
            changed = self._pane.past_changers(tab)
            past = selection & changed.keys()

            def drawn(uids: Collection[int]) -> set[int]:
                return {
                    address
                    for address, _, _ in graphics_source.selection_characters(
                        tab.snapshot, editor.document, uids, editor.art_plan.art
                    )
                }

            own = drawn(selection - past)
            if past:
                files = spriteset(
                    editor.document, shown_graphics(self._workspace, tab.level)
                )
                for uid in past:
                    own |= unchanged(drawn({uid}), files, changed[uid].files)
            self.marks = marks(found.column, own)
        held = self.marks
        for index, sheet in self._band_sheets.items():
            sheet.set_marked(held.cells.get(index, frozenset()))
        for index, (gap, line) in self._gap_lines.items():
            count = held.gaps.get(index)
            text = vram_text(gap)
            line.setText(
                text if count is None else IN_GAP.format(text=text, count=count)
            )
        shown = self.marks is not NO_MARKS
        self.selection_line.setVisible(shown)
        if shown:
            self.selection_line.setText(
                SELECTION_LINE.format(tiles=quantity(held.characters, "tile"))
            )
        if self._scroll_due and (held.cells or held.gaps):
            self._scroll_due = False
            self._scroll_to_marks()

    def _marked_boxes(self) -> list[QRect]:
        """Each marked cell and each gap line with a count, in the column
        widget's logical pixels, in VRAM order."""
        boxes = []
        held = self.marks
        for index in sorted({*held.cells, *held.gaps}):
            if index in held.gaps:
                line = self._gap_lines[index][1]
                boxes.append(line.geometry())
                continue
            sheet = self._band_sheets[index]
            for cell in sorted(held.cells[index]):
                box = sheet.cell_box(cell)
                boxes.append(
                    box.translated(sheet.mapTo(self._column_widget, QPoint(0, 0)))
                )
        return boxes

    def _scroll_to_marks(self) -> None:
        """Scroll the first mark into view unless one is in view already."""
        self._column.activate()
        boxes = self._marked_boxes()
        viewport = self.area.viewport().rect()
        seen = viewport.translated(
            self.area.horizontalScrollBar().value(),
            self.area.verticalScrollBar().value(),
        )
        if any(seen.intersects(box) for box in boxes):
            return
        first = boxes[0]
        centre = first.center()
        self.area.ensureVisible(
            centre.x(), centre.y(), first.width() // 2 + 8, first.height() // 2 + 8
        )

    # -- the level's usage ---------------------------------------------------------

    def _count(self) -> None:
        """Count which rows the level draws each file with, off the UI
        thread, while it shows a picture of the current level and the files
        are read. The last count stays until this one lands."""
        tab = self._pane.tab
        current = self._level_current
        found = self.reading_found
        if (
            tab is None
            or tab.snapshot is None
            or current is None
            or current.level != tab.level
            or found is None
        ):
            return
        self._counting.count(
            current.level,
            usage_job(
                tab,
                current,
                found.files,
                found.loading,
                self._workspace.view(),
                self._pane.past_changers(tab),
            ),
        )

    def _counted(self, moved: bool) -> None:
        self.vram_note.setVisible(False)
        if moved:
            self._recolor()

    def _uncounted(self, error: Exception) -> None:
        self.vram_note.setText(UNCOUNTED.format(reason=failure_text(error, REFUSALS)))
        self.vram_note.setVisible(True)

    # -- closing -------------------------------------------------------------------

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        # Closing ends the threads; what was in flight is asked for again as
        # it next shows.
        self.fields.close()
        self._reader.close()
        self._counter.close()
        self._sourcing.close()
        self._asked = None
        super().done(result)

    def _ask(self, message: str, detail: str) -> bool:
        """Whether to make a tileset change that reads records differently:
        a method so a test can answer instead."""
        return confirm(self, message, detail, CHANGE)
