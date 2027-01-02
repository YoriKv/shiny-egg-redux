"""The Properties panel's rows for the Rotating Doors: whether the level has
exits of its own for them, and each door's warp.

Four warps a level, by the number painted on the door
(``docs/yi/sprites/misc.md``): the game's, shown disabled, or with "Override
rotating doors exits" checked the level's own, which start as the game's. The
level's settings hold them (:attr:`~shiny_egg.edit.Level.doors`), so they are
one for every Rotating Doors sprite of the level, and each edit is one step of
its tab. With Advanced level settings off the check box is disabled and says
so. ``docs/editor/exits.md`` "The Rotating Doors" is the design.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QToolButton, QVBoxLayout, QWidget

from shiny_egg.edit import Level
from shiny_egg.objects import MINI_BATTLES
from shiny_egg.ui.editing_kinds import Editors
from shiny_egg.ui.panel_rows import (
    LevelBox,
    NarrowCombo,
    WrappedLabel,
    fill_arrivals,
    form_layout,
    pair,
    settings_locked,
    show_value,
    spin_box,
)
from yi_tools.advanced_level_settings import COLUMNS, DOORS, ROWS, DoorWarp, doors_of
from yi_tools.features import ADVANCED_LEVEL_SETTINGS
from yi_tools.level_data import built_levels

OVERRIDE = "Override door exits"
OVERRIDE_TIP = (
    "Where the numbered doors lead, for every Rotating Doors sprite in this level:\n"
    "• Checked: to this level's own exits, set below\n"
    "• Unchecked: where the original game's do"
)
#: The disabled check box's tooltip: with the feature off, and with no ROM to
#: read the game's exits from.
OFF_TIP = (
    f"Turn on {ADVANCED_LEVEL_SETTINGS.name} in Project > Features to choose where "
    "the doors lead."
)
UNBUILT_TIP = "Build the project first."
GO = "Go"
#: The undo steps of the check box.
OVERRIDE_STEP = "Override Door Exits"
CLEAR_STEP = "Clear Rotating Doors Exits"


class DoorRows:
    """One door's fields: its warp's level with Go beside it, that level's
    name, the cell and the arrival. ``changed`` takes a warp to make it and
    the step's name; ``went`` is Go's."""

    def __init__(
        self,
        number: int,
        changed: Callable[[DoorWarp, str], None],
        went: Callable[[DoorWarp], None],
    ) -> None:
        self._number = number
        self._changed = changed
        #: The warp shown.
        self.warp = DoorWarp(0, 0, 0, 0)
        self.level = spin_box(
            f"The level door {number} leads to.", self._level_changed, LevelBox
        )
        self.name = WrappedLabel()
        self.x = spin_box("Across, in cells, where the player lands.", self._moved)
        self.y = spin_box(
            "Down, in cells, where the top of the player lands.", self._moved
        )
        self.arrival = NarrowCombo()
        self.arrival.setToolTip("How the player arrives.")
        self.arrival.activated.connect(lambda _row: self._arrival_changed())
        self.go = QToolButton()
        self.go.setText(GO)
        self.go.setToolTip(
            f"Open the level door {number} leads to, at the landing spot."
        )
        self.go.clicked.connect(lambda _=False: went(self.warp))
        leads = QWidget()
        row = QHBoxLayout(leads)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.level, 1)
        row.addWidget(self.go)
        self.form = form_layout()
        self.form.addRow(f"Door {number}", leads)
        self.form.addRow("", self.name)
        self.form.addRow("X", pair(self.x, self.y))
        self.form.addRow("Arrival", self.arrival)

    def show(self, warp: DoorWarp, name: str, last: int, own: bool) -> None:
        """Show ``warp``, to a level called ``name``, editable when it is the
        level's ``own``; ``last`` is the project's last level."""
        self.warp = warp
        show_value(self.level, warp.level, 0, max(last, warp.level))
        self.name.setText(name)
        show_value(self.x, warp.x, COLUMNS[0], COLUMNS[-1])
        show_value(self.y, warp.y, ROWS[0], ROWS[-1])
        fill_arrivals(self.arrival, warp.arrival)
        for field in (self.level, self.x, self.y, self.arrival):
            field.setEnabled(own)

    def _level_changed(self) -> None:
        level = self.level.value()
        if level in MINI_BATTLES:
            # Typed: a mini-battle's ID is no warp's destination.
            show_value(
                self.level, self.warp.level, self.level.minimum(), self.level.maximum()
            )
            return
        self._change("Destination", level=level)

    def _moved(self) -> None:
        self._change("Landing", x=self.x.value(), y=self.y.value())

    def _arrival_changed(self) -> None:
        self._change("Arrival", arrival=self.arrival.currentData())

    def _change(self, what: str, **changed: int) -> None:
        self._changed(
            replace(self.warp, **changed), f"Change Door {self._number} {what}"
        )


class DoorsRows(QWidget):
    """The check box and the four doors' fields, for the current tab's level
    of ``editors``."""

    def __init__(self, editors: Editors) -> None:
        super().__init__()
        self._editors = editors
        self.override = QCheckBox(OVERRIDE)
        self.override.clicked.connect(self._overridden)
        self.doors = tuple(
            DoorRows(number, self._changer(number - 1), self._go)
            for number in range(1, DOORS + 1)
        )
        laid = QVBoxLayout(self)
        laid.setContentsMargins(0, 0, 0, 0)
        laid.addWidget(self.override)
        self._fields = QWidget()
        fields = QVBoxLayout(self._fields)
        fields.setContentsMargins(0, 0, 0, 0)
        for door in self.doors:
            fields.addLayout(door.form)
        laid.addWidget(self._fields)

    def show_doors(self, document: Level) -> None:
        """Show ``document``'s own warps, else the game's."""
        workspace = self._editors.workspace
        stock = self._stock()
        tip = settings_locked(workspace, document, OFF_TIP)
        if not tip and stock is None:
            tip = UNBUILT_TIP
        own = document.doors
        self.override.setEnabled(not tip)
        self.override.setToolTip(tip or OVERRIDE_TIP)
        self.override.setChecked(own is not None)
        shown = stock if own is None else own
        self._fields.setVisible(shown is not None)
        if shown is None:
            return
        last = built_levels(workspace.project.feature_state)[-1]
        names = self._editors.editor.names
        for door, warp in zip(self.doors, shown, strict=True):
            door.show(warp, names.short(warp.level), last, own is not None)

    def _stock(self) -> tuple[DoorWarp, ...] | None:
        """The game's warps, from the project's built ROM; ``None`` while it
        is not built."""
        table = self._editors.project_levels.door_warps()
        return None if table is None else doors_of(table)

    def _overridden(self, checked: bool) -> None:
        editor = self._editors.editor
        if checked:
            editor.set_doors(self._stock(), OVERRIDE_STEP)
        else:
            editor.set_doors(None, CLEAR_STEP)

    def _changer(self, index: int) -> Callable[[DoorWarp, str], None]:
        def changed(warp: DoorWarp, verb: str) -> None:
            editor = self._editors.editor
            doors = list(editor.document.doors)
            doors[index] = warp
            editor.set_doors(tuple(doors), verb)

        return changed

    def _go(self, warp: DoorWarp) -> None:
        self._editors.editor.follow_door(warp)
