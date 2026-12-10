"""The level picker: a stage, grouped by world, and a room of it.

The stage combo holds the intro and Welcome under ``Opening``, a heading per
world with a row per stage under it, then the levels no stage reaches under
``Other levels``; a heading cannot be
selected or stepped onto. The room combo holds the rooms of the stage it
shows. A row that is a level, a room or an other, carries its nickname after
its ID. Choosing a stage asks for its entry, a room for that room. A stage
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
#: label, ID and the start of its name, and the longest room row.
STAGE_SAMPLE = "6-Extra  $DD  Make Eggs,"
ROOM_SAMPLE = "Entry  $DD"

UNBUILT_TIP = "The levels are sorted into worlds once the project is built."
STAGE_TIP = "A stage, by world, or a level no stage reaches"
ROOM_TIP = "The stage's rooms: its entry, then each level its exits reach"


class LevelPicker(QWidget):
    #: The level-data ID the person chose.
    chosen = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self.stages = StillComboBox(STAGE_SAMPLE)
        self.rooms = StillComboBox(ROOM_SAMPLE)
        self.rooms.setToolTip(ROOM_TIP)
        for combo in (self.stages, self.rooms):
            combo.offer = self._offer
            combo.typed.connect(self.chosen.emit)
        self._stage_map = StageMap()
        self._nicknames: Nicknames = {}
        #: What each stage row is: a stage, an other level, or ``None`` for
        #: a heading.
        self._rows: list[Stage | int | None] = []
        #: The level of each room row.
        self._rooms: list[int] = []
        #: The level shown, or ``None``.
        self._level: int | None = None
        # `activated`, never `currentIndexChanged`: showing a level from code
        # asks for nothing.
        self.stages.activated.connect(self._stage_chosen)
        self.rooms.activated.connect(self._room_chosen)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stages)
        layout.addWidget(self.rooms)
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
        holds it, else the first stage it is a room of, else among the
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
            self._fill_rooms((), None)
            return
        if not (isinstance(stage, Stage) and level in stage.rooms):
            held = self._stage_map.stages_of(level)
            stage = held[0] if held else level
        self.stages.setCurrentIndex(self._rows.index(stage))
        if isinstance(stage, Stage):
            self._fill_rooms(stage.rooms, stage)
        else:
            self._fill_rooms((level,), None)
        self.rooms.setCurrentIndex(self._rooms.index(level))

    def _fill_rooms(self, rooms: tuple[int, ...], stage: Stage | None) -> None:
        """``stage``'s ``rooms``, named for their place in it, or an other
        level without one; each by its ID and nickname."""
        self._rooms = list(rooms)
        self.rooms.clear()
        for room in rooms:
            place = "" if stage is None else f"{stage.place(room)}  "
            self.rooms.addItem(f"{place}{id_label(self._nicknames, room)}")
        self.rooms.setCurrentIndex(-1)
        self.rooms.setEnabled(len(rooms) > 1)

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

    def _room_chosen(self, row: int) -> None:
        self._level = self._rooms[row]
        self.chosen.emit(self._level)
