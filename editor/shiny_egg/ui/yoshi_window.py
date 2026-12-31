"""Project > Yoshi: how Yoshi moves.

The Modes tab is the list of Yoshi modes, Default first, beside the selected
one's numbers (:class:`~shiny_egg.ui.yoshi_fields.ValuesForm`). The Whole Game
tab is the settings every mode shares: the ground tables
(:class:`~shiny_egg.ui.yoshi_fields.GroundTables`) and numbers. Each edit is
one step of the project's history (:mod:`shiny_egg.yoshi_modes`), and one the
model refuses is said in the line and not made.

Default and the whole game's settings are always edited. The buttons that add
and change the list need Advanced level Yoshi settings: with it off they are
disabled, and a line says so beside the way to Project > Features
(:attr:`YoshiWindow.features_requested`).

``docs/editor/yoshi.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGridLayout,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import yoshi_modes as model
from shiny_egg.level_settings import LevelSettingsError, yoshi_feature_on
from shiny_egg.project_history import edit_files
from shiny_egg.ui.messages import (
    FEATURES,
    button_row,
    note,
    push_button,
    scrolled,
)
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.yoshi_fields import GroundTables, ValuesForm
from shiny_egg.wording import and_list
from shiny_egg.workspace import Workspace
from yi_tools.features import ADVANCED_LEVEL_YOSHI_SETTINGS
from yi_tools.yoshi_modes import (
    DEFAULT_NAME,
    GAME_VALUES,
    GROUND_TYPES,
    TABLES,
    VALUES,
    Mode,
    YoshiModesError,
)

TITLE = "Yoshi"
UNITS = (
    "A speed is in 1/256 pixel a frame, 60 frames a second. Up and left are "
    "negative. A change plays in the next test run."
)
OFF = (
    f"Making more modes, and choosing one for a level, needs "
    f"{ADVANCED_LEVEL_YOSHI_SETTINGS.name}. Default can be changed without it."
)
GAME_ABOUT = (
    "These act on every level, whatever its Yoshi mode. No feature is needed to "
    "change them. " + UNITS
)
GROUND_ABOUT = (
    "The ground tables act on every level and on every form that reads them, the "
    "Car and Super Baby Mario included."
)
SHARED = (
    "Gravity here also moves Super Baby Mario, the Train and the Submarine, "
    "and the Car as it falls."
)
NO_FLUTTER = (
    "Yoshi never flutters in this mode: Fall speed limit is not above Flutter "
    "start speed."
)
#: What the level intro runs on (:mod:`shiny_egg.ui.intro_check`).
INTRO = (
    "A level entered from the world map starts with Yoshi jumping onto its "
    "entrance, which uses {settings}. A change to these is tried in 1-1, with a "
    "warning if he misses the entrance."
)
MODE_INTRO = INTRO.format(
    settings="Default's Gravity, jump held and Fall speed limit, whatever mode the "
    "level names"
)
GROUND_INTRO = INTRO.format(
    settings="Max speed, Coast speed and Friction on flat Normal ground"
)
COST = (
    "The added modes take {size} bytes of the free space in bank $0F, which "
    "patches and level settings also use."
)
USED_BY_DEFAULT = "Used by every level that names no other mode."
USED_BY = "Used by {levels}."
UNUSED = "No level uses this mode. Choose it in Level > Level Header."
#: The names a new mode starts with.
NEW_NAME = "New mode"
COPY_NAME = "{name} copy"
#: The undo steps.
ADD_STEP = "Add Yoshi Mode"
DUPLICATE_STEP = "Duplicate Yoshi Mode"
RENAME_STEP = "Rename Yoshi Mode"
DELETE_STEP = "Delete Yoshi Mode"
CHANGE_STEP = "Change {name}"
RESET_STEP = "Reset Yoshi Mode"
RESET_GAME_STEP = "Reset Whole Game Settings"
#: The window's size to begin with, in average characters and lines.
START_CHARACTERS, START_LINES = 160, 50
LIST_CHARACTERS = 30


class YoshiWindow(ProjectWindow):
    """The project's Yoshi modes."""

    TITLE = TITLE

    #: Project > Features was asked for, from the line saying the feature is
    #: off.
    features_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        #: The modes and the whole game's settings as last read; ``None`` while
        #: they cannot be.
        self.modes: model.Modes | None = None
        self.game: model.Game | None = None
        self._stock: Mode | None = None
        #: Whether the names can be typed over, and the names, as the list has
        #: them.
        self._listed: tuple[object, ...] = ()
        self._stock_game: model.Game | None = None

        self.line = note()
        self.tabs = QTabWidget()
        self.modes_page = self._modes_page()
        self.tabs.addTab(self.modes_page, "Modes")
        self.game_page = self._game_page()
        self.tabs.addTab(self.game_page, "Whole Game")
        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.line)
        layout.addLayout(button_row(self, ()))
        metrics = self.fontMetrics()
        across, down = metrics.averageCharWidth(), metrics.lineSpacing()
        self.resize(START_CHARACTERS * across, START_LINES * down)

    # -- the pages ---------------------------------------------------------------

    def _modes_page(self) -> QWidget:
        self.list = QListWidget()
        self.list.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.list.currentRowChanged.connect(lambda _row: self._show_mode())
        self.list.itemChanged.connect(self._renamed)
        self.new_button = push_button("&New", self.add_mode, "Add a copy of Default")
        self.duplicate_button = push_button(
            "D&uplicate", self.duplicate_mode, "Add a copy of the selected mode"
        )
        self.rename_button = push_button("&Rename", self.rename_mode)
        self.delete_button = push_button("&Delete", self.delete_mode)
        buttons = QGridLayout()
        buttons.addWidget(self.new_button, 0, 0)
        buttons.addWidget(self.duplicate_button, 0, 1)
        buttons.addWidget(self.rename_button, 1, 0)
        buttons.addWidget(self.delete_button, 1, 1)
        self.feature_off = note(OFF)
        self.features_button = push_button(FEATURES, self.features_requested.emit)
        self.cost = note()
        left = QWidget()
        left.setFixedWidth(LIST_CHARACTERS * self.fontMetrics().averageCharWidth())
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.list, 1)
        column.addLayout(buttons)
        column.addWidget(self.feature_off)
        column.addWidget(self.features_button)
        column.addWidget(self.cost)

        self.used = note()
        self.warning = note(NO_FLUTTER)
        self.intro = note(MODE_INTRO)
        self.values = ValuesForm(VALUES)
        self.values.typed.connect(self._value_typed)
        self.reset_button = push_button(
            "Reset &Mode...",
            self.reset_mode,
            "Every setting of this mode back to the original game's",
        )
        right = QVBoxLayout()
        right.addWidget(self.used)
        right.addWidget(note(f"{UNITS} {SHARED}"))
        right.addWidget(self.intro)
        right.addWidget(scrolled(self.values), 1)
        right.addWidget(self.warning)
        right.addLayout(button_row(None, (self.reset_button,)))

        page = QWidget()
        row = QHBoxLayout(page)
        row.addWidget(left)
        row.addLayout(right, 1)
        return page

    def _game_page(self) -> QWidget:
        self.ground = GroundTables()
        self.ground.typed.connect(self._ground_typed)
        ground = QWidget()
        column = QVBoxLayout(ground)
        column.addWidget(note(f"{GROUND_ABOUT} {GROUND_INTRO}"))
        column.addWidget(scrolled(self.ground), 1)
        self.game_values = ValuesForm(GAME_VALUES)
        self.game_values.typed.connect(self._game_typed)
        self.reset_game_button = push_button(
            "&Reset Whole Game...",
            self.reset_game,
            "Every setting of these tabs back to the original game's",
        )
        settings = QTabWidget()
        settings.addTab(ground, "Ground")
        settings.addTab(scrolled(self.game_values), "Water && Ground Pound")
        page = QWidget()
        column = QVBoxLayout(page)
        column.addWidget(note(GAME_ABOUT))
        column.addWidget(settings, 1)
        column.addLayout(button_row(None, (self.reset_game_button,)))
        return page

    # -- showing -------------------------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self._stock = model.stock(workspace.project)
        self._stock_game = model.stock_game(workspace.project)
        self.modes = None
        self._listed = ()
        self.list.clear()

    def _subscribe(self, workspace: Workspace) -> None:
        # The features are an input: switching one is no change of a file.
        self._following.follow(workspace, changed=self.stale, inputs_changed=self.stale)

    @property
    def number(self) -> int:
        """The selected mode's number."""
        return max(self.list.currentRow(), 0)

    @property
    def mode(self) -> Mode:
        return self.modes.all[self.number]

    def _reread(self) -> None:
        said = []
        try:
            self.modes = model.read(self._workspace)
        except YoshiModesError as error:
            self.modes = None
            said.append(f"The Yoshi modes cannot be read: {error}")
        try:
            self.game = model.read_game(self._workspace)
        except YoshiModesError as error:
            self.game = None
            said.append(f"The whole game's settings cannot be read: {error}")
        self.line.setText("\n".join(said))
        self.modes_page.setEnabled(self.modes is not None)
        self.game_page.setEnabled(self.game is not None)
        if self.modes is not None:
            self._show_list(self.modes)
            self._show_mode()
        if self.game is not None:
            self.game_values.show_numbers(self.game.values, self._stock_game.values)
            self.ground.show_tables(self.game.tables, self._stock_game.tables)
            self.reset_game_button.setEnabled(self.game != self._stock_game)

    def _show_list(self, modes: model.Modes) -> None:
        """The modes by name, the selected number kept while there is one.
        A list that shows them already is left alone, with the name being
        typed in it."""
        names = self._names(modes)
        on = names[0]
        if names != self._listed:
            self._listed = names
            kept = min(self.number, len(modes.added))
            self.list.blockSignals(True)
            self.list.clear()
            for number, mode in enumerate(modes.all):
                item = QListWidgetItem(mode.name)
                if number and on:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                self.list.addItem(item)
            self.list.setCurrentRow(kept)
            self.list.blockSignals(False)
        for button in (self.new_button, self.duplicate_button):
            button.setEnabled(on)
        self.feature_off.setVisible(not on)
        self.features_button.setVisible(not on)
        self.cost.setText(COST.format(size=f"{modes.cost:,}"))
        self.cost.setVisible(bool(modes.added))

    def _names(self, modes: model.Modes) -> tuple[object, ...]:
        """What :attr:`_listed` is of ``modes``."""
        return (yoshi_feature_on(self._workspace), *(mode.name for mode in modes.all))

    def _show_mode(self) -> None:
        """The selected mode's settings."""
        if self.modes is None:
            return
        mode = self.mode
        own = self.number > 0 and yoshi_feature_on(self._workspace)
        self.rename_button.setEnabled(own)
        self.delete_button.setEnabled(own)
        self.used.setText(self._used())
        self.values.show_numbers(mode.values, self._stock.values)
        given = dict(zip((one.id for one in VALUES), mode.values, strict=True))
        self.warning.setVisible(
            given["fall_speed_limit"] <= given["flutter_start_speed"]
        )
        self.intro.setVisible(not self.number)
        self.reset_button.setEnabled(mode.values != self._stock.values)

    def _used(self) -> str:
        if not self.number:
            return USED_BY_DEFAULT
        try:
            levels = model.levels_in(self._workspace, self.number)
        except LevelSettingsError as error:
            return str(error)
        return USED_BY.format(levels=_named(levels)) if levels else UNUSED

    # -- the edits -----------------------------------------------------------------

    def _apply(self, make: Callable[[], dict[Path, str]], label: str) -> bool:
        """Make one step called ``label`` of the files ``make`` answers, and
        whether it was made; what the model refuses is said in the line, the
        fields showing what the project holds."""
        try:
            texts = make()
        except (YoshiModesError, LevelSettingsError) as error:
            self.refresh()
            self.line.setText(str(error))
            return False
        edit_files(self._workspace, texts, label)
        self.refresh()
        return True

    def _change(self, mode: Mode, label: str) -> None:
        self._apply(lambda: model.with_mode(self._workspace, self.number, mode), label)

    def _value_typed(self, at: int, number: int) -> None:
        values = model.with_value(self.mode.values, at, number)
        self._change(
            replace(self.mode, values=values), CHANGE_STEP.format(name=VALUES[at].name)
        )

    def _ground_typed(
        self, table: int, ground: int, changed: dict[tuple[int, int], int]
    ) -> None:
        name = f"{TABLES[table].name} on {GROUND_TYPES[ground].capitalize()}"
        tables = model.with_cells(self.game.tables, table, ground, changed)
        self._change_game(replace(self.game, tables=tables), name)

    def _game_typed(self, at: int, number: int) -> None:
        values = model.with_value(self.game.values, at, number)
        value = GAME_VALUES[at]
        self._change_game(
            replace(self.game, values=values), f"{value.group}: {value.name}"
        )

    def _change_game(self, game: model.Game, name: str) -> None:
        self._apply(
            lambda: model.with_game(self._workspace, game),
            CHANGE_STEP.format(name=name),
        )

    def add_mode(self) -> None:
        """Add a copy of the default, selected, its name ready to be
        typed."""
        self._add(NEW_NAME, self.modes.default, ADD_STEP)

    def duplicate_mode(self) -> None:
        """Add a copy of the selected mode, as :meth:`add_mode` does."""
        self._add(COPY_NAME.format(name=self.mode.name), self.mode, DUPLICATE_STEP)

    def _add(self, name: str, mode: Mode, label: str) -> None:
        added = replace(mode, name=model.free_name(self.modes, name))
        if self._apply(lambda: model.with_added(self._workspace, added), label):
            self.list.setCurrentRow(len(self.modes.added))
            self.rename_mode()

    def rename_mode(self) -> None:
        """Type over the selected mode's name in the list."""
        self.list.editItem(self.list.currentItem())

    def _renamed(self, item: QListWidgetItem) -> None:
        number = self.list.row(item)
        mode = replace(self.modes.all[number], name=item.text().strip())
        try:
            texts = model.with_mode(self._workspace, number, mode)
        except YoshiModesError as error:
            self.line.setText(str(error))
            self._write_name(item, self.modes.all[number].name)
            return
        self._write_name(item, mode.name)
        edit_files(self._workspace, texts, RENAME_STEP)
        # The list shows the names already: laid again, it would drop the
        # field it is closing.
        self.modes = model.read(self._workspace)
        self._listed = self._names(self.modes)

    def _write_name(self, item: QListWidgetItem, name: str) -> None:
        """``item`` showing ``name``, which is no rename."""
        self.list.blockSignals(True)
        item.setText(name)
        self.list.blockSignals(False)

    def delete_mode(self) -> None:
        """Delete the selected mode, once asked where levels use it."""
        number, name = self.number, self.mode.name
        try:
            levels = model.levels_in(self._workspace, number)
        except LevelSettingsError as error:
            self.line.setText(str(error))
            return
        if levels and not self._confirm(
            f"Delete the Yoshi mode {name}?",
            f"It is used by {_named(levels)}. {'They' if len(levels) > 1 else 'It'} "
            f"will use {DEFAULT_NAME}.",
            "Delete",
        ):
            return
        self._apply(lambda: model.without_mode(self._workspace, number), DELETE_STEP)

    def reset_mode(self) -> None:
        """Every setting of the selected mode back to the original game's,
        once asked."""
        if self._confirm(
            f"Reset {self.mode.name}?",
            "Every number of this mode goes back to the original game's.",
            "Reset",
        ):
            self._change(replace(self._stock, name=self.mode.name), RESET_STEP)

    def reset_game(self) -> None:
        """Every shared setting back to the original game's, once asked."""
        if self._confirm(
            "Reset the whole game's settings?",
            "The ground tables and every number of this tab go back to the original "
            "game's. The modes stay as they are.",
            "Reset",
        ):
            self._apply(
                lambda: model.with_game(self._workspace, self._stock_game),
                RESET_GAME_STEP,
            )


#: The most levels named one by one.
NAMED = 12


def _named(levels: list[int]) -> str:
    """``levels`` in a sentence, those past :data:`NAMED` counted."""
    shown = [f"${level:02X}" for level in levels[:NAMED]]
    if len(levels) > NAMED:
        shown.append(f"{len(levels) - NAMED} more")
    return f"{'level' if len(levels) == 1 else 'levels'} {and_list(shown)}"
