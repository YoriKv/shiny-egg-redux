"""Project > Graphics: every graphics file of the game, the selected one as a
sheet, and the overlay's PNG of it copied, imported, exported and taken away.

Left, the catalogue (:func:`shiny_egg.graphics.catalogue`), a row a file with
its status, in the list :class:`~shiny_egg.ui.files_window.FilesWindow`
keeps. **Add File** and **Duplicate File** make the files the project adds
(:mod:`shiny_egg.graphics_added`), asking through
:mod:`shiny_egg.ui.graphics_asks`; each reads the catalogue again and selects
the row it lands on; with Expandable graphics off each says the feature is
needed and offers Project > Features instead. **Delete** acts on the
selection, with Expandable graphics on: a file the cartridge
ships is made blank (:func:`shiny_egg.graphics.make_blank`), one the project
added is taken away. Right, the selected file in a
:class:`~shiny_egg.ui.tile_sheet.SheetPreview` under a palette row
(:mod:`shiny_egg.graphics_rows`): the current level's,
the palette catalogue's as the workspace reads it, or the grey ramp. A row
picked is kept by name across files; Automatic, the first and the default,
draws each file under its own best guess (:func:`graphics_rows.automatic_row`).

**The catalogue and the statuses are read off the UI thread**, and so is the
footer's measure of whether the graphics fit (:func:`shiny_egg.graphics.room`,
seconds), each through a :class:`~shiny_egg.ui.reader.Reader`. Every write
goes straight to the overlay, then refreshes the rows it touched and calls
:meth:`~shiny_egg.workspace.Workspace.inputs_changed` once. An edit made
outside is noticed by the window's sweep, comparing
:func:`shiny_egg.graphics.stamps` with the last.

**Edit Pixels**, or a double-click on a row, asks for the
:class:`~shiny_egg.ui.editor_window.EditorWindow` on the file alone, under
the palette entry it is drawn with (:attr:`GraphicsWindow.edit_requested`);
its save comes back through the workspace, which the list follows.
**From Selected Object**, beside the filter, selects the file the level
pane's one selected object or sprite draws from, under the row it draws in
(:mod:`shiny_egg.graphics_source`), following the pane's selection.
**Edit Level Area**, at its right, offers the level's three
layers. Layer 1 Area asks the main window to take an area pick in hand on
the level canvas
(:attr:`GraphicsWindow.area_pick_requested`), and
:meth:`GraphicsWindow.read_area` reads the area picked by the same route
(:mod:`shiny_egg.layer_area`); Layer 2 and Layer 3, offered where the level
shows that layer with a tilemap, ask for the whole layer
(:attr:`GraphicsWindow.layer_requested`, :meth:`GraphicsWindow.read_layer`).

**The current level's usage** (:func:`graphics_source.level_usage`), the
palettes each file is drawn with in it, is counted for every file once a
picture or a part of its sprite art lands and the burst settles, while the
window is open: the characters on the UI thread, their files and bytes on a
:class:`~shiny_egg.ui.reader.Reader`, kept by a
:class:`~shiny_egg.ui.usage_counter.UsageCounter`, as
Level > Level Graphics keeps its own. Automatic resolves by it and the
picker says which rows the file is drawn with
(:func:`graphics_rows.used_rows`); :meth:`GraphicsWindow.usage_for` is what
the Pixel Editor resolves Automatic by.
:func:`graphics_rows.rows_for` and
:func:`~shiny_egg.ui.tile_sheet.fill_palette_picker`
are the palette picker both windows offer.

``docs/editor/graphics.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QStandardItem
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QMenu,
    QPushButton,
    QWidget,
)

from shiny_egg import (
    APP_NAME,
    added_files,
    graphics,
    graphics_added,
    graphics_source,
    layer_area,
    title_tiles,
)
from shiny_egg.asset_loading import Loading, loading
from shiny_egg.edit import Item
from shiny_egg.graphics import GraphicsError, GraphicsFile, State, Status
from shiny_egg.graphics_catalog import (
    ADDED_RECORDS,
    FOLDER,
    GRAPHICS_KINDS,
    added_file,
    by_relative,
    catalogue_in,
    level_files,
    not_deletable,
)
from shiny_egg.graphics_rows import (
    AUTOMATIC,
    PaletteRow,
    RowChoice,
    cell_count,
    cell_text,
    flattened,
    matches,
    purpose_tip,
    row_choice,
    row_name,
    rows_for,
)
from shiny_egg.graphics_source import VramFiles
from shiny_egg.layer_area import Area, LayerArea
from shiny_egg.level_colors import LevelCurrent, current_colors
from shiny_egg.level_graphics import unused_groups
from shiny_egg.level_snapshot import LevelSnapshot
from shiny_egg.record_wording import describe
from shiny_egg.sprites import LevelSprite
from shiny_egg.ui.file_list import GRAPHICS_READING, GRAPHICS_UNREAD, ROW_SAMPLE, cells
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
    UNREADABLE,
    FilesWindow,
    names,
)
from shiny_egg.ui.graphics_asks import (
    FILE,
    GRAPHICS_NOUN,
    AddGraphicsFileDialog,
    DuplicateDialog,
)
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import button_row, failure_text, push_button
from shiny_egg.ui.render import raster_to_image
from shiny_egg.ui.searchable_combo import SearchableComboBox
from shiny_egg.ui.settings import load_folder_setting, save_folder_setting
from shiny_egg.ui.tile_sheet import (
    DEFAULT_ZOOM,
    SheetPreview,
    fill_palette_picker,
    zero_region,
)
from shiny_egg.ui.usage_counter import UsageCounter, usage_job
from shiny_egg.wording import quantity
from shiny_egg.workspace import WorkspaceView
from yi_tools.added_graphics import AddedFile
from yi_tools.features import EXPANDABLE_GRAPHICS

TITLE = "Graphics"
HINT = (
    "Copy to Project Overlay saves a file as an indexed PNG in the project's "
    "assets/Graphics folder. Edit it there in any image editor that keeps the "
    "indexed colors, and the next build uses it. The levels show an edit "
    "before the next build, as long as the graphics still fit."
)
SEVERAL = (
    "{count} selected. Copy to Project Overlay saves each in the palette row "
    "picked, where the file has it, else in the row Automatic picks for it."
)
LEVEL_ONLY = "Only the files this level uses"
LEVEL_ONLY_TIP = (
    "The files the level header loads: its tilesets and its level mode's "
    "graphics. Files that sprites or objects load during play are not included."
)
REPAIR = (
    "It was saved without its indexed colors. Pick the row it was drawn in, "
    "then use Import PNG..., which opens on this file: importing it over "
    "itself matches each pixel to that row's colors."
)
EDIT_PIXELS = "Edit &Pixels..."
EDIT_PIXELS_TIP = "Edit the file's pixels in the Pixel Editor, in these colors"
ONE_TO_EDIT = "Select one file to edit its pixels."
FROM_SELECTED = "From Selected Object"
FROM_SELECTED_TIP = (
    "Select the graphics file most of the selected object's or sprite's tiles "
    "come from, in the palette row it mostly uses. Needs one object or sprite "
    "selected in the level."
)
EDIT_AREA = "Edit Level &Area"
EDIT_AREA_TIP = (
    "Paint part of the level in the Pixel Editor as it looks in the level. "
    "Saving writes each changed tile back to its graphics file."
)
NO_AREA = "Needs a level open and drawn, and the graphics files loaded."
#: Edit Level Area's entries, by layer, and what each says.
LAYER_ENTRIES = {1: "Layer &1 Area...", 2: "Layer &2", 3: "Layer &3"}
LAYER_TIPS = {
    1: "Pick a rectangle of Layer 1 on the level canvas.",
    2: "Paint all of Layer 2.",
    3: "Paint all of Layer 3.",
}
#: Said by Layer 2 and 3 where the level shows no tilemap on that layer.
NO_LAYER = "The current level has no Layer {layer} tilemap."
#: Said under the list when From Selected Object finds no file.
NO_CHARACTERS = {
    False: (
        "No graphics file found for {record}: none of its tiles show here; "
        "they are blank or covered."
    ),
    True: (
        "No graphics file found for {record}: it has no art drawn from "
        "sprite pieces yet, or is drawn another way."
    ),
}
NO_FILE = (
    "No graphics file found for {record}: its tiles are loaded or changed "
    "during play, such as animated tiles or graphics a sprite loads when it "
    "appears."
)
SOURCE_UNREAD = "Where {record} is drawn from cannot be found: {reason}"
#: Said under the list when the current level's usage cannot be counted.
UNCOUNTED = (
    "The palette rows the current level uses for each file cannot be found: {reason}"
)
FOUND = "{record} takes {count} of its {total} tiles from {file}."
COLUMNS = ("File", "Description", "Layout", "Tiles", "Status")
STATUS_COLUMN = COLUMNS.index("Status")
IMPORT_KEY = "graphics/import-folder"
EXPORT_KEY = "graphics/export-folder"
PNG_FILTER = "PNG images (*.png)"
ADD_FILE = "A&dd File..."
DUPLICATE_FILE = "D&uplicate File..."
ADD_TIP = "Add a new graphics file, blank or from a PNG."
DUPLICATE_TIP = "Add a new file that is a copy of this one."
DESCRIBE_TIP = "Write what this added file is for, shown in the Description column."
ONE_TO_DESCRIBE = "Select one added file to describe it."
DELETE_TIP = (
    "Delete selected files. Stock files become blank, freeing space. Files "
    "that were added are removed."
)
#: What Delete's question says deleting does, to a stock file and to an
#: added one.
BLANKS = (
    "A game file becomes blank, every pixel color 0, which frees nearly all "
    "of its space; Revert brings the original back."
)
TAKES_AWAY = (
    "A file this project added is deleted, and its number is free again. "
    "This cannot be undone."
)
#: Asked when Add or Duplicate finds Expandable graphics off.
FEATURE_NEEDED = (
    f"Adding a graphics file needs {EXPANDABLE_GRAPHICS.name}, which is off "
    f"in this project."
)
FEATURE_DETAIL = f"Switch it on in Project > Features, then add the file. {PACKS}"
#: Said by Delete while the Pixel Editor is open on the file.
EDITING = "{name} is open in the Pixel Editor. Close it there first."
PURPOSE_COLUMN = COLUMNS.index("Description")
#: What each column of the list is opened wide enough for: the longest name,
#: a typical purpose, the longest layout and count, and an edited status.
COLUMN_SAMPLES = (
    "GFX_1BPPMsgBoxPictures",
    "BG2 tilesets $03, $04 (file 2)",
    "SuperFX bitmap",
    "1,024",
)
STATUS_SAMPLE = "edited (128 tiles)"


@dataclass(frozen=True)
class Reading:
    """The catalogue as one reading off the UI thread found it."""

    files: tuple[GraphicsFile, ...]
    statuses: dict[Path, Status]
    stamps: dict[Path, graphics.Stamp]
    loading: Loading
    #: Each file nothing loads, with the Level Graphics headings whose
    #: slots offer it (:func:`~shiny_egg.level_graphics.unused_groups`).
    unused: dict[GraphicsFile, tuple[str, ...]]
    #: The title's tile slots a build loads, said in a file's purpose
    #: (:func:`~shiny_egg.title_tiles.purpose`).
    title_slots: tuple[int | None, ...] = ()


def read(view: WorkspaceView) -> Reading:
    """Every file, those added as ``view`` has them, its status as ``view``
    reads it, and the overlay's stamps: the window's reading, run on the
    reader's thread."""
    project = view.project
    files = catalogue_in(view)
    load = loading(project)
    return Reading(
        files,
        {file.relative: graphics.status(view, file) for file in files},
        graphics.stamps(project),
        load,
        unused_groups(files, load),
        title_tiles.loading(view),
    )


def _cells(
    file: GraphicsFile,
    status: Status,
    groups: Sequence[str] = (),
    title_slots: Sequence[int | None] = (),
) -> list[QStandardItem]:
    purpose = title_tiles.purpose(file, tuple(title_slots))
    found = cells(
        (
            file.name,
            purpose,
            file.layout.label,
            f"{cell_count(file):,}",
            str(status),
        ),
        right=(COLUMNS.index("Tiles"),),
    )
    found[PURPOSE_COLUMN].setToolTip(
        purpose if purpose != file.purpose else purpose_tip(file, groups)
    )
    return found


class GraphicsWindow(FilesWindow):
    """The project's graphics files. Kept by the window and given the
    workspace by :meth:`show_workspace`; closing it ends its threads."""

    TITLE = TITLE
    HINT = HINT
    READING = GRAPHICS_READING
    UNREAD = GRAPHICS_UNREAD
    LEVEL_ONLY = LEVEL_ONLY
    LEVEL_ONLY_TIP = LEVEL_ONLY_TIP
    COLUMNS = COLUMNS
    # Description takes the stretch; Status, whose reason is beside the sheet and
    # in the tooltip, elides.
    STRETCH = PURPOSE_COLUMN
    NARROWED = {STATUS_COLUMN: STATUS_SAMPLE}
    STATUS_COLUMN = STATUS_COLUMN
    SELECTION = QAbstractItemView.SelectionMode.ExtendedSelection
    SAMPLES = (*COLUMN_SAMPLES, STATUS_SAMPLE)
    FOLDER = FOLDER
    CATALOGUE_INPUTS = (ADDED_RECORDS, title_tiles.GRAPHICS)
    FOLDER_NAME = "graphics folder"
    NOUN = GRAPHICS_NOUN
    DUPLICATE_TIP = DUPLICATE_TIP
    ONE_TO_DESCRIBE = ONE_TO_DESCRIBE
    DESCRIBE_TIP = DESCRIBE_TIP

    #: Edit Pixels was asked for: the file, and the palette entry chosen.
    edit_requested = Signal(object, str)
    #: Edit Level Area's Layer 1 Area was asked for: an area pick on the
    #: level canvas.
    area_pick_requested = Signal()
    #: Edit Level Area's Layer 2 or 3 was asked for, by its number.
    layer_requested = Signal(int)
    #: The current level's usage (:meth:`usage_for`) was counted again and
    #: moved.
    usage_changed = Signal()

    def __init__(self, pane: LevelPane, parent: QWidget | None = None) -> None:
        super().__init__(pane, parent)
        #: The overlay paths an open Pixel Editor's document writes: the main
        #: window's to set, so Delete can refuse a file being edited.
        self.editing: Callable[[], frozenset[Path]] = frozenset
        self._stamps: dict[Path, graphics.Stamp] = {}
        self._loading: Loading | None = None
        #: The picker's entry: :data:`AUTOMATIC`, or a row by name.
        self.chosen = AUTOMATIC
        #: The rows on offer for the file shown, and the file's picture.
        self.rows: list[PaletteRow] = []
        self._drawn: tuple[GraphicsFile, bytes, set[int]] | None = None
        self.list_note.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.source_button = QPushButton(FROM_SELECTED)
        self.source_button.setAutoDefault(False)
        self.source_button.setToolTip(FROM_SELECTED_TIP)
        self.source_button.clicked.connect(self.from_selected)
        self.narrowing.addWidget(self.source_button)
        self.area_button = QPushButton(EDIT_AREA)
        self.area_button.setAutoDefault(False)
        self.area_menu = QMenu(self.area_button)
        self.area_menu.setToolTipsVisible(True)
        self.area_entries = {
            layer: self.area_menu.addAction(text)
            for layer, text in LAYER_ENTRIES.items()
        }
        self.area_entries[1].triggered.connect(self.area_pick_requested)
        for layer in (2, 3):
            self.area_entries[layer].triggered.connect(
                lambda _=False, layer=layer: self.layer_requested.emit(layer)
            )
        self.area_button.setMenu(self.area_menu)
        self.narrowing.addWidget(self.area_button)
        QWidget.setTabOrder(self.filter, self.source_button)
        QWidget.setTabOrder(self.source_button, self.area_button)
        QWidget.setTabOrder(self.area_button, self.held_only)
        self._listen(pane.changed, self._sync_source)
        self._listen(pane.level_changed, self._sync_source)
        self._counter = self._reader_for()
        self._counting = UsageCounter(
            self,
            self._counter,
            self._count,
            self._counted,
            lambda error: self.list_note.setText(
                UNCOUNTED.format(reason=failure_text(error, REFUSALS))
            ),
        )
        self._listen(pane.level_changed, self._counting.later)
        self._listen(pane.art_arrived, self._counting.later)

        self.picker = SearchableComboBox(ROW_SAMPLE)
        self.picker.activated.connect(self._picked)
        self.edit_button = QPushButton(EDIT_PIXELS)
        self.edit_button.setAutoDefault(False)
        self.edit_button.clicked.connect(self.edit_pixels)
        self.table.doubleClicked.connect(self.edit_pixels)
        self.preview = SheetPreview(
            DEFAULT_ZOOM,
            (self.edit_button,),
            self.picker,
            self.colors_note,
        )
        self.preview.sheet.hovered.connect(self._hovered)
        self._place(self.preview)

        self.copy_button = push_button(COPY_TO_OVERLAY, self.copy_to_overlay)
        self.folder_button = push_button(OPEN_FOLDER, self.open_folder)
        self.import_button = push_button("&Import PNG...", self.import_png)
        self.export_button = push_button("&Export PNG...", self.export_png)
        self.revert_button = push_button(REVERT, self.revert)
        self.add_button = push_button(ADD_FILE, self.add_file, ADD_TIP)
        self.duplicate_button = push_button(DUPLICATE_FILE, self.duplicate_file)
        self.describe_button = push_button(DESCRIBE_FILE, self.describe_file)
        self.delete_button = push_button(DELETE, self.delete_file)
        self.layout().addLayout(
            button_row(
                self,
                (
                    self.copy_button,
                    self.folder_button,
                    self.import_button,
                    self.export_button,
                    self.add_button,
                    self.duplicate_button,
                    self.describe_button,
                    self.delete_button,
                    self.revert_button,
                ),
            )
        )
        self._sync_buttons()

    def _forget(self) -> None:
        self._stamps = {}
        self._loading = None
        self._counting.forget()

    def _reading(self, view: WorkspaceView) -> Reading:
        return read(view)

    # -- the catalogue ---------------------------------------------------------

    def _read(self, reading: Reading) -> None:
        kept = {file.relative for file in self.selected}
        self.files = reading.files
        self.statuses = dict(reading.statuses)
        self._stamps = reading.stamps
        self._loading = reading.loading
        self._staged = self._staged_now()
        self._level_uses()
        self._fill(
            [
                _cells(
                    file,
                    self.statuses[file.relative],
                    reading.unused.get(file, ()),
                    reading.title_slots,
                )
                for file in self.files
            ],
            kept,
        )
        self._narrow()
        self._measure()
        self._counting.later()
        self._landed()

    def _matches(self, file: GraphicsFile, query: str) -> bool:
        return matches(file, query, self.statuses[file.relative])

    def _status(self, file: GraphicsFile) -> Status:
        return graphics.status(self._workspace, file)

    def _unused(self, file: GraphicsFile) -> bool:
        return file.unused or file.added

    def _paths_of(self, file: GraphicsFile) -> tuple[Path, ...]:
        return (file.picture_relative, file.relative)

    def _restamp(self) -> None:
        """A save wrote the overlay: its stamps taken again."""
        self._stamps = graphics.stamps(self.project)

    def _restatus(self, files: Sequence[GraphicsFile]) -> None:
        """Read ``files``' statuses again and show them; the file shown, if
        among them, is read again when next drawn, and the buttons follow."""
        super()._restatus(files)
        if self._drawn is not None and self._drawn[0] in files:
            self._drawn = None
        self._sync_buttons()

    def _selection_changed(self) -> None:
        self._show_file()
        self._sync_buttons()

    # -- the sheet -------------------------------------------------------------

    @property
    def _level_shown(self) -> bool:
        return current_colors(self._level_current) is not None

    def _loads(self, current: LevelCurrent) -> frozenset[GraphicsFile] | None:
        if self._loading is None:
            return None
        return level_files(
            self.files,
            self._loading,
            current.fields,
            current.world,
            graphics=current.graphics,
        )

    def _recolor(self) -> None:
        self._show_file(reread=False)

    def row_for(self, file: GraphicsFile) -> PaletteRow:
        """The row ``file`` is drawn and written under: the one picked where
        ``file`` has it, else Automatic's guess for it."""
        return self._choice(file, self._rows_of(file)).row

    def automatic_for(self, file: GraphicsFile) -> str:
        """The name of the row Automatic resolves to for ``file``."""
        return self._choice(file, self._rows_of(file)).automatic

    def _choice(self, file: GraphicsFile, rows: Sequence[PaletteRow]) -> RowChoice:
        return row_choice(file, rows, self.chosen, self._level_shown, self._used(file))

    def usage_for(self, file: GraphicsFile, level: int | None) -> Mapping[int, int]:
        """The palettes ``file`` is drawn with in ``level``, as last counted
        while the window was open; none where the count is of another
        level."""
        return self._counting.used(file, level)

    def _used(self, file: GraphicsFile) -> Mapping[int, int]:
        current = self._level_current
        return self.usage_for(file, None if current is None else current.level)

    def _rows_of(self, file: GraphicsFile) -> list[PaletteRow]:
        return rows_for(file, self._colors, self._level_current)

    def _show_file(self, reread: bool = True) -> None:
        """Show the one file selected under its row, or say why none is."""
        file = self.current
        self.preview.line.setText("")
        chosen = self.selected
        self._fill_picker(chosen[0] if chosen else None, file)
        if file is None:
            self._drawn = None
            count = len(chosen)
            self._say(
                NONE_SELECTED
                if not count
                else SEVERAL.format(count=quantity(count, "file"))
            )
            return
        row = self.row_for(file)
        status = self.statuses[file.relative]
        if status.state is State.UNREADABLE:
            self._unreadable(file, status.reason)
            return
        if reread or self._drawn is None or self._drawn[0] != file:
            try:
                pixels = graphics.picture(self._workspace, file)
                # A deleted file is a blank sheet, every cell changed:
                # outlining them all says nothing.
                changed = (
                    set()
                    if status.state is State.DELETED
                    else graphics.changed_tiles(self._workspace, file)
                )
            except GraphicsError as error:
                self._unreadable(file, str(error).split(": ", 1)[-1])
                return
            self._drawn = (file, pixels, changed)
        self._draw(row)

    def _fill_picker(
        self, first: GraphicsFile | None, file: GraphicsFile | None
    ) -> None:
        """Offer Automatic, then ``first``'s rows; the entry ``file`` (the
        one selected, if one is) is drawn under. Automatic names the row it
        resolves to for one file."""
        self.rows = [] if first is None else self._rows_of(first)
        # ``file`` is ``first`` where there is one.
        choice = None if first is None else self._choice(first, self.rows)
        fill_palette_picker(
            self.picker,
            self.rows,
            None if file is None else choice.automatic,
            self.chosen,
            first is not None,
            {} if choice is None else choice.used,
        )

    def _unreadable(self, file: GraphicsFile, reason: str) -> None:
        self._drawn = None
        text = UNREADABLE.format(name=file.name, reason=reason)
        if flattened(self.project, file):
            text = f"{text}\n\n{REPAIR}"
        self._say(text)

    def _say(self, text: str) -> None:
        self.preview.say(text)

    def _draw(self, row: PaletteRow) -> None:
        file, pixels, changed = self._drawn
        width, height = file.shape
        image = raster_to_image(graphics.raster(file, pixels, row.colors)).copy()
        self.preview.show_sheet(
            image, zero_region(pixels, width, height), file.layout.cell, changed
        )

    def _picked(self, index: int) -> None:
        """A row was picked: kept by name, and the sheet drawn under it."""
        self.chosen = self.picker.itemData(index)
        file = self.current
        self._fill_picker(self.selected[0] if self.selected else None, file)
        if self._drawn is not None:
            self._draw(self.row_for(file))

    def _hovered(self, index: int) -> None:
        if index < 0 or self._drawn is None:
            self.preview.line.setText("")
            return
        file, _, changed = self._drawn
        self.preview.line.setText(cell_text(file, index, index in changed))

    # -- the buttons -------------------------------------------------------------

    def _sync_buttons(self) -> None:
        """The buttons both windows have, then Import PNG and Export PNG on
        one file, the latter readable, Delete, Edit Pixels on one readable
        file, and From Selected Object and Edit Level Area."""
        super()._sync_buttons()
        chosen = self.selected
        states = [self.statuses[file.relative].state for file in chosen]
        one = len(chosen) == 1
        self.import_button.setEnabled(one)
        self.export_button.setEnabled(one and states[0] is not State.UNREADABLE)
        self._sync_delete(self.delete_button, chosen, DELETE_TIP, not_deletable)
        if not one:
            reason = ONE_TO_EDIT
        elif states[0] is State.UNREADABLE:
            reason = UNREADABLE.format(
                name=chosen[0].name, reason=self.statuses[chosen[0].relative].reason
            )
        else:
            reason = EDIT_PIXELS_TIP
        self.edit_button.setEnabled(reason == EDIT_PIXELS_TIP)
        self.edit_button.setToolTip(reason)
        self._sync_source()

    def edit_pixels(self) -> None:
        """Ask for the Pixel Editor on the file selected, in the palette
        entry it is drawn with."""
        if self.edit_button.isEnabled():
            self.edit_requested.emit(self.current, self.chosen)

    # -- from the selected object ----------------------------------------------------

    def _colors_changed(self, moved: bool) -> None:
        super()._colors_changed(moved)
        self._sync_source()

    def _picture(self) -> bool:
        """Whether the pane's current tab has a picture, of the current level,
        and the catalogue is read. Not once closed: an area pick the window
        armed can land after it closes (:meth:`read_area`)."""
        tab = self._pane.tab
        current = self._level_current
        return not (
            self._workspace is None
            or self._loading is None
            or tab is None
            or tab.snapshot is None
            or current is None
            or current.level != tab.level
        )

    def _source_record(self) -> Item | None:
        """The one object or sprite selected in the pane's current tab, while
        that tab has a picture and the current level and the catalogue are
        read."""
        if not self._picture():
            return None
        editor = self._pane.tab.editor
        return graphics_source.selected_record(editor.document, editor.selection)

    # -- the current level's usage -----------------------------------------------

    def showEvent(self, event) -> None:  # noqa: ANN001, N802 - Qt override
        super().showEvent(event)
        self._counting.later()

    def _count(self) -> None:
        """Count the current level's usage again, while the window is open
        on a picture of it: its characters here, their files off the UI
        thread. The last count stays until this one lands."""
        if not self.isVisible() or not self._picture():
            return
        current = self._level_current
        self._counting.count(
            current.level,
            usage_job(
                self._pane.tab,
                current,
                self.files,
                self._loading,
                self._workspace.view(),
            ),
        )

    def _counted(self, moved: bool) -> None:
        """The usage landed: Automatic and the picker follow it where it
        moved."""
        if moved:
            self._show_file(reread=False)
            self.usage_changed.emit()

    def _sync_source(self) -> None:
        self.source_button.setEnabled(self._source_record() is not None)
        picture = self._picture()
        self.area_button.setEnabled(picture)
        self.area_button.setToolTip(EDIT_AREA_TIP if picture else NO_AREA)
        shown = layer_area.tilemap_layers(self._pane.tab.snapshot) if picture else ()
        for layer, entry in self.area_entries.items():
            drawn = layer == 1 or layer in shown
            entry.setEnabled(picture and drawn)
            entry.setToolTip(
                LAYER_TIPS[layer] if drawn else NO_LAYER.format(layer=layer)
            )

    def read_area(self, area: Area) -> tuple[LayerArea, str] | None:
        """``area`` of Layer 1 of the pane's current tab's level as its
        picture stands, each character's file found as From Selected Object
        finds it, and the heading the level is named by; ``None`` while the
        tab has no picture of the current level or the catalogue is not
        read. :class:`GraphicsError` for a file that cannot be read."""
        return self._read_level(layer_area.read_area, area)

    def read_layer(self, layer: int) -> tuple[LayerArea, str] | None:
        """The whole of Layer 2 or 3 of the pane's current tab's level, as
        :meth:`read_area` reads an area of Layer 1."""
        return self._read_level(layer_area.read_layer, layer)

    def _read_level[T](
        self,
        reader: Callable[
            [LevelSnapshot, T, VramFiles, Callable[[GraphicsFile], bytes]], LayerArea
        ],
        what: T,
    ) -> tuple[LayerArea, str] | None:
        if not self._picture():
            return None
        current, workspace = self._level_current, self._workspace
        picked = reader(
            self._pane.tab.snapshot,
            what,
            VramFiles.of_level(
                self.files,
                self._loading,
                current.fields,
                current.world,
                graphics=current.graphics,
            ),
            lambda file: graphics.raw(workspace, file),
        )
        return picked, current.heading

    def from_selected(self) -> None:
        """Select the file the one selected object or sprite draws the most
        characters from, the filter and the switches cleared where they hide
        it, under the row it draws the most of them in; or say why there is
        none."""
        record = self._source_record()
        if record is None:
            return
        editor = self._pane.tab.editor
        current = self._level_current
        named = describe(record)
        workspace = self._workspace
        try:
            found = graphics_source.selection_source(
                self._pane.tab.snapshot,
                editor.document,
                editor.selection,
                editor.art_plan.art,
                self.files,
                self._loading,
                current.fields,
                current.world,
                lambda file: graphics.raw(workspace, file),
                graphics=current.graphics,
            )
        except GraphicsError as error:
            self.list_note.setText(SOURCE_UNREAD.format(record=named, reason=error))
            return
        best = found.best
        if best is None:
            self.list_note.setText(
                NO_FILE.format(record=named)
                if found.characters
                else NO_CHARACTERS[isinstance(record, LevelSprite)].format(record=named)
            )
            return
        file = best.file
        self._reveal(file)
        row = row_name(best.row)
        if any(one.name == row for one in self._rows_of(file)):
            self.chosen = row
        self.select(file.name)
        self.list_note.setText(
            FOUND.format(
                record=named,
                count=len(best.characters),
                total=found.characters,
                file=file.name,
            )
        )

    def _reveal(self, file: GraphicsFile) -> None:
        """Clear the filter and turn off each switch that hides ``file``."""
        if not self._matches(file, self.filter.text()):
            self.filter.setText("")
        if (
            self.held_only.isChecked()
            and self.statuses[file.relative].state is State.STOCK
        ):
            self.held_only.setChecked(False)
        if self.level_only.isChecked() and file not in (self._level_set or ()):
            self.level_only.setChecked(False)

    def _unstage(self, file: GraphicsFile) -> None:
        """Take back the workspace's pending picture and raw form of
        ``file``, which a write here has just replaced."""
        for path in self._paths_of(file):
            self._workspace.unstage(path)

    def copy_to_overlay(self) -> None:
        """Put each stock file selected in the overlay as its PNG, under the
        row it is drawn under."""
        done = []
        for file in self.selected:
            if self.statuses[file.relative].state is not State.STOCK:
                continue
            try:
                graphics.copy_to_overlay(self.project, file, self.row_for(file).colors)
            except REFUSALS as error:
                self._refused(file, "copied", error)
                break
            self._unstage(file)
            done.append(file)
        self._wrote(done, f"Copied to the overlay: {names(done)}.")

    def import_png(self) -> None:
        """Make a PNG chosen from anywhere the file's overlay picture, read
        under the current row. A picture saved flattened in place is offered
        first, so importing it over itself repairs it."""
        file = self.current
        picture = self.project.overlay / file.picture_relative
        start = (
            picture
            if flattened(self.project, file)
            else load_folder_setting(IMPORT_KEY) / f"{file.path.stem}.png"
        )
        chosen = self._choose_open(f"{APP_NAME} - Import {file.name}", start)
        if chosen is None:
            return
        try:
            data = chosen.read_bytes()
            graphics.import_png(self.project, file, data, self.row_for(file).colors)
        except REFUSALS as error:
            self._refused(file, "imported", error)
            return
        self._unstage(file)
        save_folder_setting(IMPORT_KEY, chosen)
        self._wrote([file], f"Imported {chosen.name} as {file.name}.")

    def export_png(self) -> None:
        """Write the file's picture, under the current row, where the person
        asks."""
        file = self.current
        chosen = self._choose_save(
            f"{APP_NAME} - Export {file.name}",
            load_folder_setting(EXPORT_KEY) / f"{file.path.stem}.png",
        )
        if chosen is None:
            return
        try:
            chosen.write_bytes(
                graphics.export_png(self._workspace, file, self.row_for(file).colors)
            )
        except REFUSALS as error:
            self._refused(file, "exported", error)
            return
        save_folder_setting(EXPORT_KEY, chosen)
        self.list_note.setText(f"Exported {file.name} to {chosen}.")

    def revert(self) -> None:
        """Put the stock file back for each held file selected but those the
        project added, once asked."""
        held = [file for file in self.selected if self._revertible(file)]
        if not self._confirm(
            f"Revert {names(held)}?",
            "The project's copy of each is deleted, and the original is used "
            "again. This cannot be undone.",
            "Revert",
        ):
            return
        done = []
        for file in held:
            try:
                graphics.revert(self.project, file)
            except REFUSALS as error:
                self._refused(file, "reverted", error)
                break
            self._unstage(file)
            done.append(file)
        self._wrote(done, f"Reverted {names(done)}.")

    # -- files the project adds ----------------------------------------------------

    def _reveal_added(self, file: GraphicsFile) -> None:
        if not matches(file, self.filter.text(), Status(State.ADDED)):
            self.filter.setText("")
        self.level_only.setChecked(False)

    def add_file(self) -> None:
        """Add a file the cartridge does not ship, through the add dialog:
        blank, or from a PNG chosen after it, read under the current row."""
        if not self._expandable(FEATURE_NEEDED, FEATURE_DETAIL):
            return
        project = self.project
        try:
            free = {
                kind: added_files.free_numbers(project, kind) for kind in GRAPHICS_KINDS
            }
            shapes = graphics_added.shapes(project)
        except REFUSALS as error:
            self._warn("No file can be added.", failure_text(error, REFUSALS))
            return
        dialog = AddGraphicsFileDialog(free, shapes, self)
        chosen = self._ask(
            dialog,
            lambda: (
                dialog.chosen_number,
                dialog.chosen_shape,
                dialog.chosen_source,
                dialog.chosen_description,
            ),
        )
        if chosen is None:
            return
        number, shape, source, description = chosen
        one = AddedFile(number, shape.length, shape.kind, description)
        new = added_file(one)
        palette = self.row_for(new).colors
        try:
            if source == FILE:
                png = self._choose_open(
                    f"{APP_NAME} - Add {new.name}",
                    load_folder_setting(IMPORT_KEY) / f"{new.path.stem}.png",
                )
                if png is None:
                    return
                graphics_added.add_from_png(project, one, png.read_bytes(), palette)
                save_folder_setting(IMPORT_KEY, png)
            else:
                graphics_added.add(project, one, graphics.blank(new), palette)
        except REFUSALS as error:
            self._refused(new, "added", error)
            return
        self._land(new.name, f"Created {new.name}.", new)

    def duplicate_file(self) -> None:
        """Add a copy of the one file selected, its picture as the workspace
        reads it, under a number and with a description asked for."""
        source = self.current
        if not self._expandable(FEATURE_NEEDED, FEATURE_DETAIL):
            return
        try:
            kind = graphics_added.kind_of(source)
            free = added_files.free_numbers(self.project, kind)
        except REFUSALS as error:
            self._refused(source, "duplicated", error)
            return
        dialog = DuplicateDialog(source.name, kind, free, self)
        chosen = self._ask(
            dialog, lambda: (dialog.chosen_number, dialog.chosen_description)
        )
        if chosen is None:
            return
        number, description = chosen
        try:
            made = graphics_added.duplicate(
                self._workspace,
                source,
                number,
                self.row_for(source).colors,
                description,
            )
        except REFUSALS as error:
            self._refused(source, "duplicated", error)
            return
        self._land(made.name, f"Duplicated {source.name} into {made.name}.", made)

    def _not_duplicable(self, file: GraphicsFile) -> str | None:
        return graphics_added.not_duplicable(file)

    def _describe(self, file: GraphicsFile, description: str) -> GraphicsFile:
        return graphics_added.describe(self.project, file, description)

    def delete_file(self) -> None:
        """Delete each file selected that Delete takes, once asked and with
        Expandable graphics on (:meth:`_expandable`): a file
        the cartridge ships made blank, in one save, and one the project
        added taken away. A file the Pixel Editor is open on, and an added
        file a level's setting or a custom sprite names, is refused by name
        without stopping
        the others, every refusal said in one message after the one
        refresh. With added files gone the catalogue is read again, landing
        on the row after the last of them, else the one before."""
        chosen = [file for file in self.selected if _deletable(file)]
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
        editing = self.editing()
        refused = [
            (file.name, EDITING.format(name=file.name))
            for file in chosen
            if file.picture_relative in editing
        ]
        free = [file for file in chosen if file.picture_relative not in editing]
        stock = [file for file in free if not file.added]
        done: list[GraphicsFile] = []
        if stock:
            try:
                graphics.make_blank(
                    self.project, stock, lambda file: self.row_for(file).colors
                )
            except REFUSALS as error:
                refused.append((names(stock), failure_text(error, REFUSALS)))
            else:
                for file in stock:
                    self._unstage(file)
                done += stock
        gone = []
        for file in free:
            if not file.added:
                continue
            try:
                graphics_added.delete(self._workspace, file)
            except REFUSALS as error:
                refused.append((file.name, failure_text(error, REFUSALS)))
                continue
            self._unstage(file)
            gone.append(file)
        said = f"Deleted {names([*done, *gone])}."
        if gone:
            self._land(None if done else self._neighbor(gone), said, None)
        else:
            self._wrote(done, said)
        self._refusals("deleted", refused)

    # -- edits made outside --------------------------------------------------------

    def _moved(self) -> list[GraphicsFile] | None:
        project = self.project
        now = graphics.stamps(project)
        if now == self._stamps:
            return None
        moved = graphics.moved(now, self._stamps)
        self._stamps = now
        known = by_relative(project)
        touched = {known[path.relative_to(project.overlay)] for path in moved}
        return [file for file in self.files if file in touched]

    def _swept(self) -> None:
        self._workspace.inputs_changed()

    # -- asking --------------------------------------------------------------------

    def _choose_open(self, title: str, start: Path) -> Path | None:
        """The PNG to import, or ``None`` if the chooser was cancelled."""
        chosen, _ = QFileDialog.getOpenFileName(self, title, str(start), PNG_FILTER)
        return Path(chosen) if chosen else None

    def _choose_save(self, title: str, suggested: Path) -> Path | None:
        """Where to export, or ``None`` if the chooser was cancelled."""
        chosen, _ = QFileDialog.getSaveFileName(self, title, str(suggested), PNG_FILTER)
        return Path(chosen) if chosen else None


def _deletable(file: GraphicsFile) -> bool:
    """Whether Delete takes ``file``: one of a compressed table, stock or
    added (:func:`~shiny_egg.graphics_catalog.not_deletable`)."""
    return not_deletable(file) is None
