"""Level > Level Graphics: the files the current tab's level loads, chosen
slot by slot, and VRAM as the level will hold them.

A modeless window the main window keeps, following the current tab while it
is shown; hidden, it reads nothing. Left, the choices: the header's four
tileset fields, the same rows and the same edit as Level > Level Header's
(:class:`~shiny_egg.ui.header_fields.HeaderFields`), then a row per slot of
the level's graphics setting under its heading, a searchable dropdown of the
tileset's file and every file that fits (:mod:`shiny_egg.level_graphics`).
A choice is one step of the project's history at once
(:func:`shiny_egg.level_settings.set_graphics`); Undo, Redo and Save are the
main window's rows, added here. The slot rows are disabled while the project
has no Advanced level settings, for a level its loader does not hook, and
while the settings file cannot be read, each said above them.

Right, VRAM in word order (:func:`shiny_egg.level_graphics.read`, off the UI
thread): a band of characters for each file the level's scene program
loads, captioned, and a line for each run between. Its bytes are the tab's
picture's with the files chosen since written over, so a choice shows before
any reload. Each band is drawn under the row Automatic picks for its file
from the level's usage, which Project > Graphics' picker overrules for every
band (:func:`~shiny_egg.graphics_rows.rows_for`,
:func:`~shiny_egg.ui.tile_sheet.fill_palette_picker`); the zoom is the
sheets'. The characters the pane's selected records draw are ringed on
their cells, and a gap's line counts those in it
(:func:`~shiny_egg.level_graphics.marks`), as the selection, a new picture
and a selected sprite's art change. ``docs/editor/level-graphics.md`` is
the design.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace

from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import graphics, graphics_source
from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.graphics_rows import AUTOMATIC, PaletteRow, row_choice, rows_for
from shiny_egg.header import BG1_TILESET, BG2_TILESET, BG3_TILESET, SPRITE_TILESET
from shiny_egg.header import fields as header_fields
from shiny_egg.level_colors import OnShow, shown_colors
from shiny_egg.level_graphics import (
    GROUPS,
    NO_MARKS,
    SLOTS,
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
    slot_file_name,
)
from shiny_egg.level_settings import (
    LevelSettingsError,
    feature_on,
    level_graphics,
    set_graphics,
)
from shiny_egg.ui.file_list import GRAPHICS_READING, GRAPHICS_UNREAD, ROW_SAMPLE
from shiny_egg.ui.files_window import REFUSALS
from shiny_egg.ui.header_fields import HeaderFields
from shiny_egg.ui.level_on_show import ColorFollower
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.level_window import LevelWindow
from shiny_egg.ui.messages import (
    NO_LEVEL_LOADED,
    close_box,
    confirm,
    failure_text,
    note,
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

TITLE = "Level Graphics"
#: Said above the slot rows, each while it holds.
FEATURE_OFF = (
    "A level's own files need Advanced level settings, which this project "
    "does not have on: the slots load the tileset's files."
)
OTHER_LOADER = (
    "The cartridge loads levels of level mode $09 and $0A another way: they "
    "load no files of their own, and the VRAM on the right is their loader's."
)
#: Said under the VRAM where the level's usage cannot be counted.
UNCOUNTED = "Which rows the level draws each file with cannot be found: {reason}"
#: The first entry of a slot's dropdown, the file the header gives it.
TILESET = "Tileset's: {file}"
#: The headings of a slot's dropdown.
FITS = "Files that fit this slot"
KEPT = "Kept: {reason}"
#: A slot's tooltip.
SLOT_TIP = (
    "{name}: the level's scene program decompresses this slot's file "
    "({compression}) to VRAM ${address:04X}. The tileset's is the {ordinal} "
    "of the files its {field} row gives."
)
ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth")
FIELD_NAMES = {
    BG1_TILESET: "BG1 tileset",
    BG2_TILESET: "BG2 tileset",
    BG3_TILESET: "BG3 tileset",
    SPRITE_TILESET: "sprite tileset",
}
#: The tileset fields, in the header's order.
TILESET_FIELDS = (BG1_TILESET, BG2_TILESET, BG3_TILESET, SPRITE_TILESET)
#: The question's button that makes a tileset change.
CHANGE = "Change"
#: A slot dropdown's width, by a typical entry.
SLOT_SAMPLE = "Tileset's: LZ16 $5E  sprite sets $04, $0B (file 5)"
#: A gap's line where the selection draws characters in it.
IN_GAP = "{text} · {count} of the selection's tiles"
#: The line beside the zoom while something is selected.
SELECTION_LINE = "Selection: {tiles}"
#: The tileset's entry's data in a slot's dropdown.
HEADER_FILE = -1
WINDOW_SIZE = (1180, 820)


def vram_text(band: Band | Gap) -> str:
    """A band's or a gap's words: what it is, and where in VRAM."""
    if isinstance(band, Band):
        return f"{band.caption}   ${band.start:04X}"
    return f"${band.start:04X}-${band.end - 1:04X}   {band.text}"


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
            box = self.cell_rect(index)
            MarkedSheet.draw_ring(
                painter,
                MarkedSheet.outline(
                    scale, box.left(), box.top(), box.width(), box.height()
                ),
            )
        painter.end()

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


class LevelGraphicsWindow(LevelWindow):
    """The current tab's level's graphics. Kept by the main window for its
    whole life and given each workspace by :meth:`set_workspace`."""

    TITLE = TITLE

    def __init__(self, pane: LevelPane, parent: QWidget | None = None) -> None:
        super().__init__(pane, parent)
        self._reader = Reader(self)
        self._counter = Reader(self)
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
        tileset_form = QFormLayout(tilesets)
        self.fields = HeaderFields(
            pane,
            TILESET_FIELDS,
            lambda _index, label, cell: tileset_form.addRow(label, cell),
            lambda message, detail: self._ask(message, detail),
            self._later,
            self,
        )
        self.unread = note()
        self.unread.setVisible(False)
        column.addWidget(tilesets)
        column.addWidget(self.unread)
        column.addLayout(self._feature_row(FEATURE_OFF))
        self.other_loader = note(OTHER_LOADER)
        self.unreadable = note()
        self.reading_note = note()
        for line in (self.other_loader, self.unreadable, self.reading_note):
            column.addWidget(line)
        #: Each slot's label and dropdown.
        self.slot_labels: list[QLabel] = []
        self.slot_combos: list[StillComboBox] = []
        for group in GROUPS:
            box = QGroupBox(group)
            form = QFormLayout(box)
            for info in SLOTS:
                if info.group != group:
                    continue
                label = QLabel(info.name)
                combo = StillComboBox(SLOT_SAMPLE)
                combo.activated.connect(
                    lambda row, slot=info.slot: self._chosen(slot, row)
                )
                form.addRow(label, combo)
                self.slot_labels.append(label)
                self.slot_combos.append(combo)
            column.addWidget(box)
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
        #: Each band's sheet and its band, as drawn.
        self.sheets: list[tuple[Band, VramSheet]] = []
        #: The captions of the bands and lines, in VRAM order.
        self.captions: list[QLabel] = []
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
        outer.addWidget(close_box(self))
        self.resize(*WINDOW_SIZE)
        self.body.setSizes([WINDOW_SIZE[0] * 4 // 9, WINDOW_SIZE[0] * 5 // 9])

        #: The palette sources and the level on show, read again as the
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
        self._asked = None
        self.reading_found = None
        self._filled = None
        self._counting.forget()
        self._marked_for = None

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
            or self._showing.pending
            or self._counting.pending
            or self._marking.pending
        )

    def _count_later(self) -> None:
        if self.isVisible():
            self._counting.later()

    def _colors_changed(self, _moved: bool) -> None:
        """The palette sources or the level on show were read again: the
        bands recolored, and the level shown again."""
        self._recolor()
        self._later()

    # -- showing -------------------------------------------------------------

    def _show(self) -> None:
        """Show the current tab's level: the tileset rows, the slot rows'
        state, and a reading asked for where what it reads moved. Nothing
        is read while the window is hidden."""
        editor = self._pane.editor
        document = None if editor is None else editor.document
        self.nothing.setVisible(document is None)
        self.body.setVisible(document is not None)
        if document is None or not self.isVisible() or self._workspace is None:
            return
        unread = self.fields.unread_text
        self.unread.setText(unread)
        self.unread.setVisible(bool(unread))
        self.fields.show_document(document)
        if self._follower.on_show is None or (
            self._follower.on_show.level != self._pane.level
        ):
            self._follower.read()
        self._ask_reading(document)
        self._fill_slots()
        self._mark_later()

    def _state(self) -> tuple:
        """What the slot rows are filled from besides the reading: the
        level, the setting it holds (or why the file cannot be read),
        whether the project has the feature and whether its loader is
        hooked."""
        workspace = self._workspace
        level = self._pane.level
        try:
            held: tuple[int | None, ...] | str | None = level_graphics(workspace, level)
        except LevelSettingsError as error:
            held = str(error)
        document = self._pane.editor.document
        fields = tuple(header_fields(document.header, document.header_bits))
        return level, held, feature_on(workspace), hooked(fields)

    def _asked_now(self, document) -> Asked:  # noqa: ANN001
        """The reading the current tab asks for."""
        pane = self._pane
        level = pane.level
        tab = pane.tab
        fields = tuple(header_fields(document.header, document.header_bits))
        workspace = self._workspace
        try:
            held = level_graphics(workspace, level)
        except LevelSettingsError:
            held = None
        loads = held if feature_on(workspace) else None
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
        return Asked(level, fields, pane.stage_map.world_of(level), loads, picture)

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
        shown = self._on_show
        if shown is None or self._counting.level != shown.level:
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
        enabled while a choice can be made; filled again only when what
        they show moved."""
        if self._pane.editor is None or self._pane.editor.document is None:
            return
        level, held, on, own_loader = state = self._state()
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
        if found is None or found.asked.level != level:
            return
        filled = (state, found.files, found.offered, found.header)
        if filled == self._filled:
            return
        self._filled = filled
        setting = held if isinstance(held, tuple) and on else None
        for info, label, combo in zip(
            SLOTS, self.slot_labels, self.slot_combos, strict=True
        ):
            self._fill_slot(info.slot, label, combo, found, setting)

    def _fill_slot(
        self,
        slot: int,
        label: QLabel,
        combo: StillComboBox,
        found: Reading,
        setting: tuple[int | None, ...] | None,
    ) -> None:
        """One slot's row: the tileset's file, the files that fit, and the
        file the setting names where none of those is it."""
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
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(
            TILESET.format(file=file_name(lz16, found.header[slot])), HEADER_FILE
        )
        combo.add_category(FITS)
        for number, one in files.items():
            combo.addItem(f"{one.name}  {one.purpose}", number)
            combo.setItemData(
                combo.count() - 1, one.purpose, Qt.ItemDataRole.ToolTipRole
            )
        number = None if setting is None else setting[slot]
        if number is not None and number not in files:
            reason = misfit(found.files, fit, number)
            combo.add_category(KEPT.format(reason=reason))
            combo.addItem(slot_file_name(found.files, fit, number), number)
        combo.setCurrentIndex(combo.findData(HEADER_FILE if number is None else number))
        combo.blockSignals(False)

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

    # -- VRAM ---------------------------------------------------------------------

    @property
    def _on_show(self) -> OnShow | None:
        return self._follower.on_show

    def _used(self, file: GraphicsFile) -> Mapping[int, int]:
        shown = self._on_show
        return self._counting.used(file, None if shown is None else shown.level)

    def _rows_of(self, file: GraphicsFile) -> list[PaletteRow]:
        return rows_for(file, self._follower.colors, self._on_show)

    def row_for(self, file: GraphicsFile) -> PaletteRow:
        """The row ``file``'s band is drawn under: the one picked where
        ``file`` has it, else Automatic's guess for it."""
        return row_choice(
            file,
            self._rows_of(file),
            self.chosen,
            shown_colors(self._on_show) is not None,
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

    def _paint(self, band: Band, sheet: VramSheet) -> None:
        """Draw ``band``'s characters on ``sheet`` under its row."""
        file = replace(band.file, size=len(band.data))
        pixels = file.layout.decode(band.data)
        image = raster_to_image(
            graphics.raster(file, pixels, self.row_for(band.file).colors)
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
        another level or the tab has no picture. A selection changed to one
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
            drawn = graphics_source.selection_characters(
                tab.snapshot, editor.document, selection, editor.art_plan.art
            )
            self.marks = marks(found.column, (address for address, _, _ in drawn))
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
        thread, while it shows a picture of the level on show and the files
        are read. The last count stays until this one lands."""
        tab = self._pane.tab
        shown = self._on_show
        found = self.reading_found
        if (
            tab is None
            or tab.snapshot is None
            or shown is None
            or shown.level != tab.level
            or found is None
        ):
            return
        self._counting.count(
            shown.level,
            usage_job(tab, shown, found.files, found.loading, self._workspace.view()),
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
        self._asked = None
        super().done(result)

    def _ask(self, message: str, detail: str) -> bool:
        """Whether to make a tileset change that reads records differently:
        a method so a test can answer instead."""
        return confirm(self, message, detail, CHANGE)
