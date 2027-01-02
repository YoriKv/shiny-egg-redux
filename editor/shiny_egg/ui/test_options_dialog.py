"""Test > Test Options: the eggs and keys Test Level starts with, how eggs
are thrown, the pause screen's items it and Test World Map start with,
whether its tutorial messages are shown, the worlds Test World Map unlocks,
Debugging, the SuperFX trace, the debug free movement, and what the test
window does with its run when it loses focus. Grouped by what they
touch; each is explained by its tooltip alone.

The options are the person's, so they live in the preference store;
:func:`options` is how the Test menu reads them. Yoshi carries at most
:data:`~yi_tools.emu.game.INVENTORY_SLOTS` items, eggs and keys together, so
each spin box's maximum is what the other leaves; the pause screen's items
share :data:`~yi_tools.emu.game.PAUSE_ITEM_SLOTS` the same way. The dialog edits its own
copy and stores it on OK. ``docs/editor/test-level.md`` is the design.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME
from shiny_egg.test_options import (
    TestOptions,
    Unfocused,
    items_from_text,
    items_to_text,
)
from shiny_egg.ui.messages import SettingsDialog, section, settings_box
from shiny_egg.ui.settings import (
    load_bool_setting,
    load_enum_setting,
    load_int_setting,
    load_str_setting,
    save_bool_setting,
    save_enum_setting,
    save_int_setting,
    save_str_setting,
)
from yi_tools.emu.game import INVENTORY_SLOTS, PAUSE_ITEM_SLOTS
from yi_tools.level_data import WORLDS

TITLE = "Test Options"

EGGS_KEY = "test/eggs"
KEYS_KEY = "test/keys"
WORLDS_KEY = "test/worlds"
NO_TUTORIALS_KEY = "test/no-tutorials"
DEBUGGING_KEY = "test/debugging"
SUPERFX_TRACE_KEY = "test/superfx-trace"
UNFOCUSED_KEY = "test/unfocused"
FREE_MOVEMENT_KEY = "test/free-movement"
HASTY_KEY = "test/hasty-eggs"
ITEMS_KEY = "test/items"
#: A stored number that does not read; :meth:`TestOptions.read` makes it the
#: shipped value.
_UNREAD = -1

EGGS_TIP = (
    "Green eggs Yoshi starts a level with.\n"
    f"At most {INVENTORY_SLOTS} eggs and keys together."
)
KEYS_TIP = (
    "Keys Yoshi starts a level with.\n"
    f"At most {INVENTORY_SLOTS} eggs and keys together."
)
ITEMS_TIP = (
    "Items on the pause screen when a level or the world map starts.\n"
    f"At most {PAUSE_ITEM_SLOTS} in all."
)
NO_TUTORIALS_TIP = (
    "Skip the messages the game shows the first time:\n"
    "• Baby Mario is lost\n"
    "• A flower is collected\n"
    "• A middle ring is passed\n"
    "Hint blocks still show theirs."
)
EGG_THROW_TIP = (
    "How Yoshi throws eggs:\n"
    "• Patient: press A to aim, press again to throw\n"
    "• Hasty: hold A to aim, let go to throw\n"
    "Test ROM uses the save file's setting."
)
WORLDS_TIP = "The worlds Test World Map unlocks, with every stage, Extra and bonus."
DEBUGGING_TIP = (
    "Stop the game when it crashes or runs code it should not, and show where and "
    "why.\n"
    "• Helps find mistakes in patches\n"
    "• Up to 10% slower"
)
SUPERFX_TRACE_TIP = (
    "Show the SuperFX chip's last instructions in each crash report.\n10 to 20% slower."
)
FREE_MOVEMENT_TIP = (
    "Turn on the game's debug mode.\n"
    "• Fly through anything: hold L or R and press Up, then use the D-pad, faster "
    "with A held; do it again to land\n"
    "• Warp to the boss, in a world's fourth or eighth stage: hold only A, X, L and "
    "R"
)
UNFOCUSED_TIP = "What the game does while another window is in front."
#: The largest count a spin box is made wide enough for: two digits.
_TWO_DIGITS = 99
#: The egg throwing modes, as the combo box names them, by
#: :attr:`TestOptions.hasty`.
EGG_THROWS = (("Patient", False), ("Hasty", True))
#: The pause screen's items as the dialog names them, in ID order
#: (:attr:`TestOptions.items`).
ITEMS = (
    "+10 Stars",
    "+20 Stars",
    "POW Block",
    "Full Eggs",
    "Magnifying Glass",
    "Winged Cloud",
    "Green Watermelon",
    "Blue Watermelon",
    "Red Watermelon",
)
#: Items on a row of the dialog, and the pixels between one and the next.
ITEMS_A_ROW = 3
ITEM_GAP = 12
#: The choices for the window losing focus, as the combo box names them.
UNFOCUSED = (
    ("None", Unfocused.NONE),
    ("Mute", Unfocused.MUTE),
    ("Pause", Unfocused.PAUSE),
)


def options() -> TestOptions:
    """The stored options, the shipped ones where a value does not read."""
    counts = TestOptions.read(
        load_int_setting(EGGS_KEY, _UNREAD),
        load_int_setting(KEYS_KEY, _UNREAD),
        load_int_setting(WORLDS_KEY, _UNREAD),
    )
    shipped = TestOptions()
    return replace(
        counts,
        no_tutorials=load_bool_setting(NO_TUTORIALS_KEY, shipped.no_tutorials),
        debugging=load_bool_setting(DEBUGGING_KEY, shipped.debugging),
        superfx_trace=load_bool_setting(SUPERFX_TRACE_KEY, shipped.superfx_trace),
        unfocused=load_enum_setting(UNFOCUSED_KEY, shipped.unfocused),
        free_movement=load_bool_setting(FREE_MOVEMENT_KEY, shipped.free_movement),
        hasty=load_bool_setting(HASTY_KEY, shipped.hasty),
        items=items_from_text(load_str_setting(ITEMS_KEY)),
    )


def save(chosen: TestOptions) -> None:
    save_int_setting(EGGS_KEY, chosen.eggs)
    save_int_setting(KEYS_KEY, chosen.keys)
    save_int_setting(WORLDS_KEY, chosen.worlds)
    save_bool_setting(NO_TUTORIALS_KEY, chosen.no_tutorials)
    save_bool_setting(DEBUGGING_KEY, chosen.debugging)
    save_bool_setting(SUPERFX_TRACE_KEY, chosen.superfx_trace)
    save_enum_setting(UNFOCUSED_KEY, chosen.unfocused)
    save_bool_setting(FREE_MOVEMENT_KEY, chosen.free_movement)
    save_bool_setting(HASTY_KEY, chosen.hasty)
    save_str_setting(ITEMS_KEY, items_to_text(chosen.items))


def worlds_label(worlds: int) -> str:
    """How the combo box names unlocking worlds 1 to ``worlds``."""
    return "World 1" if worlds == 1 else f"Worlds 1\N{EN DASH}{worlds}"


def _group(layout: QVBoxLayout, title: str) -> QFormLayout:
    """A headed section of rows under the last one in ``layout``, its fields
    at their own width."""
    form = section(layout, title)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
    return form


def _row(form: QFormLayout, field: QWidget, tip: str, label: str = "") -> None:
    """``field`` in ``form``, after ``label`` when given, both explained by
    ``tip``."""
    field.setToolTip(tip)
    if not label:
        form.addRow(field)
        return
    form.addRow(label, field)
    form.labelForField(field).setToolTip(tip)


def _count_box() -> QSpinBox:
    """A spin box as wide as two digits, which does not stretch."""
    box = QSpinBox()
    box.setMaximum(_TWO_DIGITS)
    box.setFixedWidth(box.sizeHint().width())
    return box


def _item_grid(form: QFormLayout) -> tuple[QSpinBox, ...]:
    """A count box for each of :data:`ITEMS` in ``form``,
    :data:`ITEMS_A_ROW` to a row, its label before it."""
    grid = QGridLayout()
    boxes = []
    for at, name in enumerate(ITEMS):
        row, place = divmod(at, ITEMS_A_ROW)
        box = _count_box()
        label = QLabel(f"{name}:")
        label.setBuddy(box)
        # A label, its box, and the gap to the next label.
        column = place * 3
        for field, to in ((label, column), (box, column + 1)):
            field.setToolTip(ITEMS_TIP)
            grid.addWidget(field, row, to)
        grid.setColumnMinimumWidth(column + 2, ITEM_GAP)
        boxes.append(box)
    grid.setColumnStretch(grid.columnCount(), 1)
    form.addRow(grid)
    return tuple(boxes)


class TestOptionsDialog(SettingsDialog):
    """The options in groups, Yoshi, Pause items, Game, Debug and Test window, each
    explained by its tooltip, stored on OK."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - {TITLE}")
        layout = QVBoxLayout(self)
        yoshi = _group(layout, "Yoshi")
        self.eggs = _count_box()
        _row(yoshi, self.eggs, EGGS_TIP, "&Eggs:")
        self.keys = _count_box()
        _row(yoshi, self.keys, KEYS_TIP, "&Keys:")
        self.egg_throw = QComboBox()
        for name, hasty in EGG_THROWS:
            self.egg_throw.addItem(name, hasty)
        _row(yoshi, self.egg_throw, EGG_THROW_TIP, "Egg t&hrowing:")

        self.items = _item_grid(_group(layout, "Pause items"))

        game = _group(layout, "Game")
        self.no_tutorials = QCheckBox("&Disable tutorial messages")
        _row(game, self.no_tutorials, NO_TUTORIALS_TIP)
        self.worlds = QComboBox()
        for worlds in range(1, WORLDS + 1):
            self.worlds.addItem(worlds_label(worlds), worlds)
        _row(game, self.worlds, WORLDS_TIP, "&Worlds unlocked:")

        debug = _group(layout, "Debug")
        self.debugging = QCheckBox("De&bugging")
        _row(debug, self.debugging, DEBUGGING_TIP)
        self.superfx_trace = QCheckBox("SuperFX &trace")
        _row(debug, self.superfx_trace, SUPERFX_TRACE_TIP)
        self.free_movement = QCheckBox("Debug &free movement")
        _row(debug, self.free_movement, FREE_MOVEMENT_TIP)

        window = _group(layout, "Test window")
        self.unfocused = QComboBox()
        for name, unfocused in UNFOCUSED:
            self.unfocused.addItem(name, unfocused)
        _row(window, self.unfocused, UNFOCUSED_TIP, "Window &loses focus:")

        layout.addWidget(settings_box(self))

        self.eggs.valueChanged.connect(self._limit)
        self.keys.valueChanged.connect(self._limit)
        for box in self.items:
            box.valueChanged.connect(self._limit)
        self._show(options())

    def _show(self, chosen: TestOptions) -> None:
        """Put ``chosen`` on screen."""
        # Every count drops to none first, so none is clipped by the maximum
        # the others' old counts left.
        for box in (self.eggs, self.keys, *self.items):
            box.setValue(0)
        self._limit()
        self.eggs.setValue(chosen.eggs)
        self.keys.setValue(chosen.keys)
        for box, count in zip(self.items, chosen.items, strict=True):
            box.setValue(count)
        self.no_tutorials.setChecked(chosen.no_tutorials)
        self.worlds.setCurrentIndex(self.worlds.findData(chosen.worlds))
        self.debugging.setChecked(chosen.debugging)
        self.superfx_trace.setChecked(chosen.superfx_trace)
        self.egg_throw.setCurrentIndex(self.egg_throw.findData(chosen.hasty))
        self.free_movement.setChecked(chosen.free_movement)
        self.unfocused.setCurrentIndex(self.unfocused.findData(chosen.unfocused))

    def _reset(self) -> None:
        self._show(TestOptions())

    @property
    def shown(self) -> TestOptions:
        """The options on screen, which OK stores."""
        return TestOptions(
            self.eggs.value(),
            self.keys.value(),
            self.worlds.currentData(),
            self.no_tutorials.isChecked(),
            self.debugging.isChecked(),
            self.superfx_trace.isChecked(),
            # Qt hands the item's data back as a plain string.
            unfocused=Unfocused(self.unfocused.currentData()),
            free_movement=self.free_movement.isChecked(),
            hasty=self.egg_throw.currentData(),
            items=tuple(box.value() for box in self.items),
        )

    def _limit(self) -> None:
        """Each count's maximum is what the others leave: the eggs and keys
        of the trail, the items of the pause screen."""
        self.eggs.setMaximum(INVENTORY_SLOTS - self.keys.value())
        self.keys.setMaximum(INVENTORY_SLOTS - self.eggs.value())
        free = PAUSE_ITEM_SLOTS - sum(box.value() for box in self.items)
        for box in self.items:
            box.setMaximum(box.value() + free)

    def accept(self) -> None:
        """Store the options on screen, then close."""
        save(self.shown)
        super().accept()
