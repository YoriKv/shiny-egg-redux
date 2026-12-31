"""Project > Palettes and Level > Level Colors: the game's colors, seen in the
open level and by family, and changed.

Two tabs: **Level**, the current tab's CGRAM as its last picture captured
it, and its gradient's keyframes when it has one; **All Palettes**, the
catalogue's families (:func:`shiny_egg.palettes.catalogue`), the selected
family's entries built alone. A color with no source is hatched and cannot
be picked. Change, copy and paste, Revert Color, Revert All and the Level
tab's Import Palette (:mod:`shiny_egg.pal_file`) write the blob's file through
:mod:`shiny_egg.palettes`, each one step of the project's history; the canvas
shows the edit by loading the level again with the patch set the pane
gathers (:mod:`shiny_egg.preview`). Change is the color dialog
(:class:`~shiny_egg.ui.color_change.ColorChange`), which stages the color
picked without a step and records one on OK. A gradient's Edit Gradient asks
for the gradient window (:attr:`PaletteWindow.gradient_requested`).

What the window shares with that one is
:class:`~shiny_egg.ui.color_window.ColorWindow`. The window follows the
workspace (every pending change, read again only when the files read
differently) and the pane's current tab, whose selection's colors
(:mod:`shiny_egg.used_colors`) are marked in the Level tab's grids.
``docs/editor/palettes.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, header_swatches, pal_file, palettes, used_colors
from shiny_egg.header import BACKGROUND_COLOR, GRADIENT_COLORS, fields
from shiny_egg.nicknames import long_name
from shiny_egg.pal_file import PalError
from shiny_egg.palette_map import COLORS, GRADIENT_KEYFRAMES, ROW
from shiny_egg.palettes import Family, Swatch
from shiny_egg.preview import PALETTE_BLOB
from shiny_egg.ui.color_window import ColorWindow, entry_notes
from shiny_egg.ui.level_pane import LevelPane
from shiny_egg.ui.messages import (
    button_row,
    failure_text,
    heading,
    note,
    push_button,
    scrolled,
)
from shiny_egg.ui.settings import load_folder_setting, save_folder_setting
from shiny_egg.ui.swatch_grid import SwatchGrid
from shiny_egg.wording import quantity

TITLE = "Palettes"
NO_LEVEL = "No level is loaded: open one to see its colors."
NO_PICTURE = "The canvas does not draw this level: its colors are read from a picture."
NO_GRADIENT = "This level's backdrop is one color: Background row 1, color 0."
STREAMS_NONE = "This level replaces its gradient with its own effect: none is shown."
#: The family list's width beside the entries, in pixels.
FAMILY_WIDTH = 200
#: The window's size as it first opens: a gradient's keyframes fit beside
#: the family list.
START_SIZE = (840, 760)
#: The folder palette files were last read from or written to.
PAL_FOLDER_KEY = "palettes/pal-folder"
PAL_FILTER = "Palette files (*.pal);;All files (*)"

#: The Level tab's index, and the All Palettes tab's.
LEVEL_TAB = 0
ALL_TAB = 1


class PaletteWindow(ColorWindow):
    """The project's colors. Kept by the window and given the workspace by
    :meth:`show_workspace`."""

    TITLE = TITLE
    FILE_FILTER = PAL_FILTER

    #: Edit Gradient: the gradient window is asked for on the entry of this
    #: title.
    gradient_requested = Signal(str)

    def __init__(self, pane: LevelPane, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pane = pane
        self.families: tuple[Family, ...] = ()
        #: The grid holding the selection, while one does.
        self._active: SwatchGrid | None = None
        self._routing = False

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        level = QWidget()
        column = QVBoxLayout(level)
        self.level_title = QLabel()
        self.level_title.setWordWrap(True)
        self.export_button = push_button(
            "&Export Palette...",
            self.export_palette,
            "Write the level's 256 colors to a .pal file.",
        )
        self.import_button = push_button(
            "&Import Palette...",
            self.import_palette,
            "Change the level's colors to those of a .pal file.",
        )
        top = QHBoxLayout()
        top.addWidget(self.level_title, 1)
        top.addWidget(self.export_button)
        top.addWidget(self.import_button)
        column.addLayout(top)
        self.background_title = heading("Background")
        self.background = SwatchGrid(ROW)
        self.sprites_title = heading("Sprites")
        self.sprites = SwatchGrid(ROW)
        self.gradient_title = heading("Gradient, bottom of the level first")
        self.gradient_note = note()
        self.gradient = SwatchGrid(GRADIENT_KEYFRAMES)
        #: The title of the catalog's gradient the Level tab shows.
        self._level_gradient = ""
        self.gradient_button = _gradient_button(
            lambda: self.gradient_requested.emit(self._level_gradient)
        )
        for widget in (
            self.background_title,
            self.background,
            self.sprites_title,
            self.sprites,
        ):
            column.addWidget(widget)
        column.addLayout(_headed(self.gradient_title, self.gradient_button))
        column.addWidget(self.gradient_note)
        column.addWidget(self.gradient)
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
        every.setSizes([FAMILY_WIDTH, 3 * FAMILY_WIDTH])
        self.tabs.addTab(every, "All Palettes")
        #: The selected family's entries' grids, by entry title.
        self.entry_grids: dict[str, SwatchGrid] = {}
        #: Its gradients' Edit Gradient buttons, likewise.
        self.entry_buttons: dict[str, QPushButton] = {}

        layout.addWidget(self.line)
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
        self.resize(*START_SIZE)

    # -- what is shown ---------------------------------------------------------

    def _level_changed(self) -> None:
        self._fill_level()
        self._sync()

    def _selection_changed(self) -> None:
        """The pane's current tab, its selection or a selected sprite's art
        changed."""
        self._mark()

    def _enable(self, readable: bool) -> None:
        self.tabs.setEnabled(readable)

    def _show_colors(self, changed: bool) -> None:
        if changed:
            if self._colors.families != self.families:
                self._list_families(self._colors.families)
            self._fill_entries()
        self._fill_level()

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
        self.entry_buttons = {}
        page = QWidget()
        column = QVBoxLayout(page)
        for entry in self._family.entries if self._family else ():
            title = heading(entry.title)
            if entry.is_gradient:
                button = _gradient_button(
                    lambda title=entry.title: self.gradient_requested.emit(title)
                )
                self.entry_buttons[entry.title] = button
                column.addLayout(_headed(title, button))
            else:
                column.addWidget(title)
            for text in entry_notes(entry):
                column.addWidget(note(text))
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
                palettes.entry_swatches(entry, self._colors.blob, self._colors.edited)
            )

    def _fill_level(self) -> None:
        """The current tab's colors as its picture captured them, and its
        gradient's keyframes; the tab says so when there is none."""
        tab = self._pane.tab
        snapshot = None if tab is None else tab.snapshot
        captured = (
            None
            if snapshot is None or not self._readable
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
            self._colors.blob,
            self._colors.tables,
            self._colors.edited,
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
            self.gradient_button.setVisible(False)
            self.gradient_note.setText(text)
            self.gradient_note.setVisible(bool(text))
            self.gradient.set_rows(())
            self.gradient.setVisible(False)
            return
        self._level_gradient = header_swatches.entry(self.families, background).title
        self.gradient_title.setVisible(True)
        self.gradient_button.setVisible(True)
        self.gradient_note.setVisible(False)
        self.gradient.setVisible(True)
        self.gradient.set_rows(
            [
                palettes.gradient_swatches(
                    background,
                    captured,
                    gradient,
                    self._colors.blob,
                    self._colors.tables,
                    self._colors.edited,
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

    def _sync_buttons(self, idle: bool) -> None:
        swatch = self.swatch
        self.revert_button.setEnabled(idle and swatch is not None and swatch.edited)
        self.revert_all_button.setEnabled(idle and bool(self._colors.edited))
        # The two halves are empty while the tab shows no level.
        shown = self._readable and bool(self.background.swatches)
        self.export_button.setEnabled(shown)
        self.import_button.setEnabled(shown and idle)

    # -- changing colors ---------------------------------------------------------

    def revert_color(self) -> None:
        """The selected color back to the stock file's."""
        self._edit(self._colors.reverted([self.swatch.offset]), "Revert Color")

    def revert_all(self) -> None:
        """Every color back to the stock file's, once asked."""
        count = len(self._colors.edited)
        if not self._confirm(
            f"Revert all {quantity(count, 'changed color')}?",
            "Every color goes back to the original. Undo can reverse this.",
            "Revert All",
        ):
            return
        self._edit(self._colors.reverted(self._colors.edited), "Revert All Colors")

    # -- palette files -----------------------------------------------------------

    @property
    def _level_colors(self) -> tuple[Swatch, ...]:
        """CGRAM's colors as the Level tab's two grids show them."""
        return self.background.swatches + self.sprites.swatches

    def export_palette(self) -> None:
        """Write the level's colors, those with no source too, where the
        person asks."""
        chosen = self._choose_save(
            f"{APP_NAME} - Export Palette",
            load_folder_setting(PAL_FOLDER_KEY)
            / f"Level {self._pane.tab.level:02X}.pal",
        )
        if chosen is None:
            return
        try:
            chosen.write_bytes(
                pal_file.encode([swatch.word for swatch in self._level_colors])
            )
        except OSError as error:
            self._warn(f"{chosen.name} was not written.", str(error))
            return
        save_folder_setting(PAL_FOLDER_KEY, chosen)
        self.line.setText(f"Exported the level's colors to {chosen}.")

    def import_palette(self) -> None:
        """Make the level's colors those of a file the person picks, as one
        step, and say how many could not be."""
        chosen = self._choose_open(
            f"{APP_NAME} - Import Palette", load_folder_setting(PAL_FOLDER_KEY)
        )
        if chosen is None:
            return
        try:
            words = pal_file.decode(chosen.read_bytes())
        except (OSError, PalError) as error:
            self._warn(
                f"{chosen.name} was not imported.",
                failure_text(error, (OSError, PalError)),
            )
            return
        save_folder_setting(PAL_FOLDER_KEY, chosen)
        changes, unsourced = pal_file.changes(self._level_colors, words)
        self._edit(changes, "Import Palette")
        if unsourced:
            self._warn(
                f"{quantity(unsourced, 'color')} could not be changed.",
                "The file differs from the level in colors that cannot be "
                "edited, shown hatched: where the game loads them from is not "
                "known.",
            )


def _gradient_button(act: Callable[[], object]) -> QPushButton:
    return push_button(
        "Edit Gradient...", act, "Change, fill or clear the whole gradient."
    )


def _headed(title: QLabel, button: QPushButton) -> QHBoxLayout:
    """``title`` with ``button`` beside it."""
    row = QHBoxLayout()
    row.addWidget(title)
    row.addWidget(button)
    row.addStretch(1)
    return row
