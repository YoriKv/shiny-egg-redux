"""The level picker: a stage, grouped by world, and a level of it.

The stage combo holds the intro and Welcome under ``Opening``, a heading per
world with a row per stage under it, then the levels no stage reaches under
``Other levels``; a heading cannot be
selected or stepped onto. The level combo holds the levels of the stage it
shows. A row that is a level of a stage or an other carries its nickname
after its ID. Choosing a stage asks for its entry, a level for that level. A stage
map with no stages, of a project not built yet, is the levels alone, with no
headings. Each combo's popup searches its rows, and offers as rows of their
own the level of the project whose ID is typed into the search, then each
whose nickname holds every word typed.
``docs/editor/canvas.md`` "The levels" is the design.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QWidget

from shiny_egg.levels import label
from shiny_egg.nicknames import Nicknames, id_label, nicknamed
from shiny_egg.stages import Stage, StageMap
from shiny_egg.ui.searchable_combo import StillComboBox

OPENING = "Opening"
OTHERS = "Other levels"
#: Each combo is as wide as its own needs, whatever it shows: a stage's
#: label, ID and the start of its name, and the longest level row.
STAGE_SAMPLE = "6-Extra  $DD  Make Eggs,"
LEVEL_SAMPLE = "Entry  $DD"

UNBUILT_TIP = "The levels are sorted into worlds once the project is built."
STAGE_TIP = "Choose a stage, listed by world, or a level no stage uses."
LEVEL_TIP = "Choose a level of the stage: its first, then each one its exits lead to."


class LevelPicker(QWidget):
    #: The level-data ID the person chose.
    chosen = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self.stages = StillComboBox(STAGE_SAMPLE)
        self.levels = StillComboBox(LEVEL_SAMPLE)
        self.levels.setToolTip(LEVEL_TIP)
        for combo in (self.stages, self.levels):
            combo.offer = self._offer
            combo.typed.connect(self.chosen.emit)
        self._stage_map = StageMap()
        self._nicknames: Nicknames = {}
        #: What each stage row is: a stage, an other level, or ``None`` for
        #: a heading.
        self._rows: list[Stage | int | None] = []
        #: The level of each level row.
        self._level_rows: list[int] = []
        #: The level shown, or ``None``.
        self._level: int | None = None
        # `activated`, never `currentIndexChanged`: showing a level from code
        # asks for nothing.
        self.stages.activated.connect(self._stage_chosen)
        self.levels.activated.connect(self._level_chosen)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stages)
        layout.addWidget(self.levels)
        self.set_stage_map(self._stage_map, self._nicknames)

    @property
    def stage_map(self) -> StageMap:
        return self._stage_map

    @property
    def nicknames(self) -> Nicknames:
        return self._nicknames

    def is_heading(self, row: int) -> bool:
        return self._rows[row] is None

    def set_stage_map(self, stage_map: StageMap, nicknames: Nicknames) -> None:
        """Hold ``stage_map``'s stages and levels, named with ``nicknames``,
        still showing the level shown while the map lists it, under the same
        stage while that still holds it. Asks for nothing, so it also
        relabels the rows after a nickname changed."""
        before = self.stages.currentIndex()
        shown = self._rows[before] if before >= 0 else None
        slot = shown.slot if isinstance(shown, Stage) else None
        self._stage_map = stage_map
        self._nicknames = nicknames
        self._rows = []
        self.stages.clear()
        heading = None
        # False sorts first, and the sort keeps each part in slot order.
        for stage in sorted(stage_map.stages, key=lambda stage: not stage.opening):
            wanted = OPENING if stage.opening else f"World {stage.world}"
            if wanted != heading:
                heading = wanted
                self._heading(heading)
            row = f"{stage.label}  {label(stage.entry)}  {stage.name}"
            self._add(row.rstrip(), stage)
        if stage_map.stages and stage_map.others:
            self._heading(OTHERS)
        for level in stage_map.others:
            self._add(id_label(nicknames, level), level)
        self.stages.setToolTip(STAGE_TIP if stage_map.stages else UNBUILT_TIP)
        kept = next((stage for stage in stage_map.stages if stage.slot == slot), None)
        level = self._level
        if level not in stage_map.others and not stage_map.stages_of(level):
            level = None
        self._show(level, kept)

    def set_current(self, level: int | None) -> None:
        """Show ``level``, asking for nothing: under the stage shown if that
        holds it, else the first stage it is a level of, else among the
        others. ``None`` shows nothing."""
        shown = self.stages.currentIndex()
        self._show(level, self._rows[shown] if shown >= 0 else None)

    def start_picking(self) -> None:
        """Give the stage combo the keyboard and open it."""
        self.stages.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.stages.showPopup()

    def _heading(self, text: str) -> None:
        self.stages.add_category(text)
        self._rows.append(None)

    def _add(self, text: str, row: Stage | int) -> None:
        self.stages.addItem(text)
        self._rows.append(row)

    def _show(self, level: int | None, stage: Stage | int | None) -> None:
        """Show ``level`` under ``stage`` if it is a stage holding it."""
        self._level = level
        if level is None:
            self.stages.setCurrentIndex(-1)
            self._fill_levels((), None)
            return
        if not (isinstance(stage, Stage) and level in stage.levels):
            held = self._stage_map.stages_of(level)
            stage = held[0] if held else level
        self.stages.setCurrentIndex(self._rows.index(stage))
        if isinstance(stage, Stage):
            self._fill_levels(stage.levels, stage)
        else:
            self._fill_levels((level,), None)
        self.levels.setCurrentIndex(self._level_rows.index(level))

    def _fill_levels(self, levels: tuple[int, ...], stage: Stage | None) -> None:
        """``stage``'s ``levels``, named for their place in it, or an other
        level without one; each by its ID and nickname."""
        self._level_rows = list(levels)
        self.levels.clear()
        for level in levels:
            place = "" if stage is None else f"{stage.place(level)}  "
            self.levels.addItem(f"{place}{id_label(self._nicknames, level)}")
        self.levels.setCurrentIndex(-1)
        self.levels.setEnabled(len(levels) > 1)

    def _stage_chosen(self, row: int) -> None:
        shown = self._rows[row]
        level = shown.entry if isinstance(shown, Stage) else shown
        self._show(level, shown)
        self.chosen.emit(level)

    def _held(self, level: int) -> bool:
        """Whether ``level`` is the project's."""
        return bool(self._stage_map.stages_of(level)) or (
            level in self._stage_map.others
        )

    def _levels_typed(self, text: str) -> list[int]:
        """The project's level whose ID in hex is ``text``, a leading ``$``
        allowed, then each other whose nickname holds every word of it: the
        start of a nickname can read as an ID."""
        try:
            typed = [int(text.strip().removeprefix("$"), 16)]
        except ValueError:
            typed = []
        named = [
            level for level in nicknamed(self._nicknames, text) if level not in typed
        ]
        return [level for level in typed + named if self._held(level)]

    def _offer(self, text: str) -> list[tuple[str, int]]:
        return [
            (f"Level {id_label(self._nicknames, level)}", level)
            for level in self._levels_typed(text)
        ]

    def _level_chosen(self, row: int) -> None:
        self._level = self._level_rows[row]
        self.chosen.emit(self._level)
