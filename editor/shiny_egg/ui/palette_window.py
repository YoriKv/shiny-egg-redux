"""Project > Palettes and Level > Level Colors: the game's colors, seen in the
open level and by family, and changed.

Two tabs: **Level**, the current tab's CGRAM as its last picture captured
it, and its gradient's keyframes when it has one; **All Palettes**, the
catalogue's families (:func:`shiny_egg.palettes.catalogue`), the selected
family's entries built alone. A color with no source is hatched and cannot
be picked. Change, Revert Color and Revert All write the blob's file through
:mod:`shiny_egg.palettes`, each one step of the project's history; the canvas
shows the edit by loading the level again with the patch set the pane
gathers (:mod:`shiny_egg.preview`). Change is the color dialog
(:class:`~shiny_egg.ui.color_change.ColorChange`), which stages the color
picked without a step and records one on OK.

The window follows the workspace (every pending change, read again only when
the files read differently) and the pane's current tab, whose selection's
colors (:mod:`shiny_egg.used_colors`) are marked in the Level tab's grids.
``docs/editor/palettes.md`` is the design.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QColorDialog,
    QLabel,
    QListWidget,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import palette_map, palettes, used_colors
from shiny_egg.header import BACKGROUND_COLOR, GRADIENT_COLORS, fields
from shiny_egg.nicknames import long_name
from shiny_egg.palette_map import COLORS, GRADIENT_KEYFRAMES, ROW, SOURCES
from shiny_egg.palettes import DOCUMENT, Family, Swatch
from shiny_egg.preview import PALETTE_BLOB
from shiny_egg.ui.color_change import ColorChange
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import (
    button_row,
    confirm,
    heading,
    note,
    push_button,
    scrolled,
)
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.swatch_grid import SwatchGrid
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace

TITLE = "Palettes"
WARNING = (
    "Colors belong to the game, not the level: changing one changes every "
    "level and screen that uses it. The canvas shows the change right away; "
    "Save keeps it, and the next build puts it in the game."
)
NO_LEVEL = "No level is loaded: open one to see its colors."
NO_PICTURE = "The canvas does not draw this level: its colors are read from a picture."
NO_GRADIENT = "This level's backdrop is one color: Background row 1, color 0."
STREAMS_NONE = "This level replaces its gradient with its own effect: none is shown."
#: The family list's width beside the entries, in pixels.
FAMILY_WIDTH = 160


#: The Level tab's index, and the All Palettes tab's.
LEVEL_TAB = 0
ALL_TAB = 1


class PaletteWindow(ProjectWindow):
    """The project's colors. Kept by the window and given the workspace by
    :meth:`show_workspace`."""

    TITLE = TITLE

    def __init__(self, pane: LevelPane, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pane = pane
        #: :data:`SOURCES` as last read, and what was read from them. The
        #: tables are read again only when the files besides the blob's, or
        #: the blob's labels, change, not for a color.
        self._sources: tuple[bytes, ...] | None = None
        self._layout: tuple[object, ...] | None = None
        self._tables: palette_map.PaletteTables | None = None
        self.families: tuple[Family, ...] = ()
        self._blob = b""
        self._stock = b""
        self._edited: dict[int, int] = {}
        #: The grid holding the selection, while one does.
        self._active: SwatchGrid | None = None
        self._routing = False
        #: Change's color dialog, which refreshes the window as it closes.
        self._color_change = ColorChange(self, self.refresh)

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        level = QWidget()
        column = QVBoxLayout(level)
        self.level_title = QLabel()
        self.level_title.setWordWrap(True)
        column.addWidget(self.level_title)
        self.background_title = heading("Background")
        self.background = SwatchGrid(ROW)
        self.sprites_title = heading("Sprites")
        self.sprites = SwatchGrid(ROW)
        self.gradient_title = heading("Gradient, bottom of the level first")
        self.gradient_note = note()
        self.gradient = SwatchGrid(GRADIENT_KEYFRAMES)
        for widget in (
            self.background_title,
            self.background,
            self.sprites_title,
            self.sprites,
            self.gradient_title,
            self.gradient_note,
            self.gradient,
        ):
            column.addWidget(widget)
        column.addStretch(1)
        self.tabs.addTab(scrolled(level), "Level")

        every = QSplitter()
        self.family_list = QListWidget()
        self.family_list.currentRowChanged.connect(self._show_family)
        every.addWidget(self.family_list)
        self._entries_area = QScrollArea()
        self._entries_area.setWidgetResizable(True)
        every.addWidget(self._entries_area)
        every.setStretchFactor(1, 1)
        every.setSizes([FAMILY_WIDTH, 4 * FAMILY_WIDTH])
        self.tabs.addTab(every, "All Palettes")
        #: The selected family's entries' grids, by entry title.
        self.entry_grids: dict[str, SwatchGrid] = {}

        self.line = QLabel()
        self.line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.line)
        layout.addWidget(note(WARNING))
        self.change_button = push_button("&Change...", self.change)
        self.revert_button = push_button(
            "Revert C&olor",
            self.revert_color,
            "Revert to the stock version of the color.",
        )
        self.revert_all_button = push_button(
            "Revert &All",
            self.revert_all,
            "Revert to the stock version of every color.",
        )
        layout.addLayout(
            button_row(
                self, (self.change_button, self.revert_button, self.revert_all_button)
            )
        )

        for grid in (self.background, self.sprites, self.gradient):
            self._join(grid)

        self._listen(pane.level_changed, self._level_changed)
        self._listen(pane.nicknames_changed, self._level_changed)
        self._listen(pane.changed, self._selection_changed)
        self.resize(720, 760)

    # -- what is shown ---------------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self._sources = None
        self._stock = palettes.blob(workspace.project.stock(DOCUMENT).decode("utf-8"))

    def _level_changed(self) -> None:
        self._fill_level()
        self._sync()

    def _selection_changed(self) -> None:
        """The pane's current tab, its selection or a selected sprite's art
        changed."""
        self._mark()

    def _reread(self) -> None:
        """Read the files again where they changed, and show them."""
        read = self._workspace.read_file
        sources = tuple(read(path) for path in SOURCES)
        if sources != self._sources:
            try:
                run = palettes.blob_run(sources[-1].decode("utf-8"))
                layout = (*sources[:-1], run.labels)
                tables = (
                    palette_map.read_tables(read)
                    if layout != self._layout
                    else self._tables
                )
                blob = run.data
                edited = palettes.changed(blob, self._stock)
            except ValueError as error:
                # A source file as the person wrote it: said, nothing offered.
                self._sources = None
                self._layout = None
                self._tables = None
                self.line.setText(f"The colors cannot be read: {error}")
                self.tabs.setEnabled(False)
                self._sync()
                return
            self.tabs.setEnabled(True)
            self._sources = sources
            self._layout = layout
            self._blob, self._edited = blob, edited
            if tables != self._tables:
                self._tables = tables
                self._list_families(palettes.catalogue(tables))
            self._fill_entries()
        self._fill_level()
        self._sync()

    def _list_families(self, families: tuple[Family, ...]) -> None:
        """List ``families``, keeping the one selected by its title."""
        kept = self._family.title if self._family is not None else None
        self.families = families
        self.family_list.blockSignals(True)
        self.family_list.clear()
        self.family_list.addItems([family.title for family in families])
        self.family_list.blockSignals(False)
        titles = [family.title for family in families]
        self.family_list.setCurrentRow(titles.index(kept) if kept in titles else 0)

    def _show_family(self, row: int) -> None:
        """Build the grids of the family at ``row`` alone."""
        if self._active in self.entry_grids.values():
            self._activate(None)
        self.entry_grids = {}
        page = QWidget()
        column = QVBoxLayout(page)
        for entry in self._family.entries if self._family else ():
            column.addWidget(heading(entry.title))
            if entry.selected_by != entry.title:
                column.addWidget(note(f"Selected by {entry.selected_by}."))
            if entry.shares:
                column.addWidget(note(f"Shares colors with {', '.join(entry.shares)}."))
            grid = SwatchGrid(max(len(row) for row in entry.rows))
            self._join(grid)
            self.entry_grids[entry.title] = grid
            column.addWidget(grid)
        column.addStretch(1)
        self._entries_area.setWidget(page)
        self._fill_entries()
        self._sync()

    def show_tab(self, tab: int) -> None:
        """Turn to :data:`LEVEL_TAB` or :data:`ALL_TAB`."""
        self.tabs.setCurrentIndex(tab)

    def show_entry(self, title: str) -> None:
        """The All Palettes tab on entry ``title``, its family selected and
        its grid scrolled into view."""
        rows = [
            row
            for row, family in enumerate(self.families)
            if any(entry.title == title for entry in family.entries)
        ]
        if not rows:
            raise ValueError(f"no palette entry is titled {title!r}")
        row = rows[0]
        self.show_tab(ALL_TAB)
        self.family_list.setCurrentRow(row)
        self._entries_area.ensureWidgetVisible(self.entry_grids[title])

    @property
    def _family(self) -> Family | None:
        """The family the list has selected."""
        row = self.family_list.currentRow()
        return self.families[row] if row >= 0 else None

    def _fill_entries(self) -> None:
        if self._family is None:
            return
        for entry in self._family.entries:
            self.entry_grids[entry.title].set_rows(
                palettes.entry_swatches(entry, self._blob, self._edited)
            )

    def _fill_level(self) -> None:
        """The current tab's colors as its picture captured them, and its
        gradient's keyframes; the tab says so when there is none."""
        tab = self._pane.tab
        snapshot = None if tab is None else tab.snapshot
        captured = (
            None
            if snapshot is None or self._tables is None
            else self._pane.drawn_data(tab.level, PALETTE_BLOB)
        )
        shown = captured is not None
        for widget in (
            self.background_title,
            self.background,
            self.sprites_title,
            self.sprites,
        ):
            widget.setVisible(shown)
        if not shown:
            opened = tab is not None and tab.editor.document is not None
            self.level_title.setText(
                NO_PICTURE if opened and snapshot is None else NO_LEVEL
            )
            for grid in (self.background, self.sprites):
                grid.set_rows(())
            self._fill_gradient(None, None, None)
            return
        stages = self._pane.stage_map
        self.level_title.setText(long_name(stages, self._pane.nicknames, tab.level))
        document = tab.editor.document
        swatches = palettes.level_swatches(
            document.header,
            document.header_bits,
            stages.world_of(tab.level),
            captured,
            snapshot.cgram,
            self._blob,
            self._tables,
            self._edited,
        )
        half = COLORS // 2
        for grid, part in (
            (self.background, swatches[:half]),
            (self.sprites, swatches[half:]),
        ):
            grid.set_rows([part[at : at + ROW] for at in range(0, len(part), ROW)])
        self._mark()
        background = fields(document.header, document.header_bits)[BACKGROUND_COLOR]
        self._fill_gradient(background, captured, snapshot.gradient)

    def _mark(self) -> None:
        """Mark in the Level tab's grids the colors the current tab's
        selection shows, Background entries 0-127 and Sprites 128-255; none
        while the grids show no level."""
        tab = self._pane.tab
        if (
            tab is None
            or tab.snapshot is None
            or not tab.editor.selection
            or not self.background.swatches
        ):
            used = frozenset()
        else:
            editor = tab.editor
            used = used_colors.selection_colors(
                tab.snapshot, editor.document, editor.selection, editor.art_plan.art
            )
        half = COLORS // 2
        self.background.set_marked(entry for entry in used if entry < half)
        self.sprites.set_marked(entry - half for entry in used if entry >= half)

    def _fill_gradient(
        self, background: int | None, captured: bytes | None, gradient: bytes | None
    ) -> None:
        if background is None or background < GRADIENT_COLORS or not gradient:
            text = (
                ""
                if background is None
                else NO_GRADIENT
                if background < GRADIENT_COLORS
                else STREAMS_NONE
            )
            self.gradient_title.setVisible(False)
            self.gradient_note.setText(text)
            self.gradient_note.setVisible(bool(text))
            self.gradient.set_rows(())
            self.gradient.setVisible(False)
            return
        self.gradient_title.setVisible(True)
        self.gradient_note.setVisible(False)
        self.gradient.setVisible(True)
        self.gradient.set_rows(
            [
                palettes.gradient_swatches(
                    background,
                    captured,
                    gradient,
                    self._blob,
                    self._tables,
                    self._edited,
                )
            ]
        )

    # -- the selection ---------------------------------------------------------

    def _join(self, grid: SwatchGrid) -> None:
        grid.picked.connect(lambda index: self._picked(grid, index))
        grid.activated.connect(lambda _index: self.change())

    def _picked(self, grid: SwatchGrid, index: int) -> None:
        """One selection across every grid."""
        if self._routing:
            return
        if index >= 0:
            self._activate(grid)
        elif grid is self._active:
            self._active = None
        self._sync()

    def _activate(self, grid: SwatchGrid | None) -> None:
        self._routing = True
        try:
            for other in self._grids():
                if other is not grid:
                    other.select(-1)
        finally:
            self._routing = False
        self._active = grid

    def _grids(self) -> list[SwatchGrid]:
        fixed = [self.background, self.sprites, self.gradient]
        return [*fixed, *self.entry_grids.values()]

    @property
    def swatch(self) -> Swatch | None:
        """The selected color."""
        return None if self._active is None else self._active.swatch

    def _sync(self) -> None:
        swatch = self.swatch
        readable = self._tables is not None
        if readable:
            self.line.setText(palettes.line(swatch))
        idle = self.color_dialog is None
        self.change_button.setEnabled(idle and swatch is not None)
        self.revert_button.setEnabled(idle and swatch is not None and swatch.edited)
        self.revert_all_button.setEnabled(idle and readable and bool(self._edited))

    # -- changing a color -----------------------------------------------------

    @property
    def color_dialog(self) -> QColorDialog | None:
        """The color dialog Change put up, while it is."""
        return self._color_change.dialog

    def change(self) -> None:
        """Put the color dialog up for the selected color
        (:class:`~shiny_egg.ui.color_change.ColorChange`)."""
        swatch = self.swatch
        if swatch is None or self.color_dialog is not None:
            return
        self._color_change.start(self._workspace, swatch.offset, swatch.word)
        self._sync()

    def revert_color(self) -> None:
        """The selected color back to the stock file's."""
        offset = self.swatch.offset
        palettes.edit(
            self._workspace,
            {offset: palette_map.word(self._stock, offset)},
            "Revert Color",
        )
        self.refresh()

    def revert_all(self) -> None:
        """Every color back to the stock file's, once asked."""
        count = len(self._edited)
        if not self._confirm(
            f"Revert all {quantity(count, 'changed color')}?",
            "Every color goes back to the original. Undo can reverse this.",
            "Revert All",
        ):
            return
        palettes.edit(
            self._workspace,
            {offset: palette_map.word(self._stock, offset) for offset in self._edited},
            "Revert All Colors",
        )
        self.refresh()

    def _confirm(self, message: str, detail: str, action: str) -> bool:
        """Ask before losing work; a method so a test can answer."""
        return confirm(self, message, detail, action)
