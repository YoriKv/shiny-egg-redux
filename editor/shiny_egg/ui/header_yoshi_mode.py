"""Level > Level Header's Yoshi Mode row: the mode Yoshi moves by in the
level, the default or one Project > Yoshi has added.

It is no field of the header and no part of the tab's document: the project's
level settings hold it, and a choice is a step of the project's history
(:func:`shiny_egg.level_settings.set_yoshi_mode`). With Advanced level Yoshi
settings off the combo is disabled and shows the default, which every level is
then played in. ``docs/editor/yoshi.md`` is the design.
"""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from shiny_egg import yoshi_modes
from shiny_egg.level_settings import (
    LevelSettingsError,
    set_yoshi_mode,
    yoshi_feature_on,
    yoshi_mode,
)
from shiny_egg.ui.header_fields import COMBO_SAMPLE
from shiny_egg.ui.messages import note
from shiny_egg.ui.searchable_combo import StillComboBox
from shiny_egg.workspace import Workspace
from yi_tools.features import ADVANCED_LEVEL_YOSHI_SETTINGS
from yi_tools.yoshi_modes import DEFAULT_NAME, YoshiModesError

LABEL = "Yoshi Mode"
LABEL_TIP = (
    "How Yoshi moves in this level: his speed, jump, gravity and flutter. "
    "Modes are made in Project > Yoshi.\n\n"
    "Kept in the level's settings, outside the header."
)
OFF_TIP = (
    f"Turn on {ADVANCED_LEVEL_YOSHI_SETTINGS.name} in Project > Features to choose a "
    "mode per level. Until then, every level uses the default."
)
NONE_ADDED_TIP = "Add a mode in Project > Yoshi to choose it here."
#: A mode the project does not have, and what is said of it.
MISSING = "${mode:02X} (missing)"
MISSING_SAID = "The project has no such mode, so the ROM cannot be built."
UNREAD = "Could not read the Yoshi modes: {reason}"


class YoshiModeRow:
    """The row's widgets, :attr:`label` and :attr:`cell`, for the level
    last shown."""

    def __init__(self) -> None:
        self._workspace: Workspace | None = None
        self._level: int | None = None
        self.label = QLabel(LABEL)
        self.label.setToolTip(LABEL_TIP)
        self.combo = StillComboBox(COMBO_SAMPLE)
        self.combo.activated.connect(self._chosen)
        self.detail = note()
        self.cell = QWidget()
        column = QVBoxLayout(self.cell)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        column.addWidget(self.combo)
        column.addWidget(self.detail)

    def set_workspace(self, workspace: Workspace | None) -> None:
        self._workspace = workspace

    def show(self, level: int) -> None:
        """Show ``level``'s mode among the project's, as Save would leave
        them."""
        self._level = level
        on = yoshi_feature_on(self._workspace)
        names, own, detail = [DEFAULT_NAME], 0, ""
        if on:
            try:
                names = [one.name for one in yoshi_modes.read(self._workspace).all]
                own = yoshi_mode(self._workspace, level)
            except (YoshiModesError, LevelSettingsError) as error:
                on, detail = False, UNREAD.format(reason=error)
        self.combo.clear()
        for number, name in enumerate(names):
            self.combo.addItem(name, number)
        if own >= len(names):
            self.combo.addItem(MISSING.format(mode=own), own)
            detail = MISSING_SAID
        self.combo.setCurrentIndex(self.combo.findData(own))
        self.combo.setEnabled(on)
        if detail:
            tip = ""
        elif not on:
            tip = OFF_TIP
        else:
            tip = NONE_ADDED_TIP if len(names) == 1 else ""
        self.combo.setToolTip(tip)
        self.detail.setText(detail)
        self.detail.setVisible(bool(detail))

    def _chosen(self, row: int) -> None:
        set_yoshi_mode(self._workspace, self._level, self.combo.itemData(row))
