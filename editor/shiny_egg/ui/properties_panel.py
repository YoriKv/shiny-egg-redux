"""What is in the current tab's hand, else what is selected, and its fields
to edit.

Nothing, a count of each kind of record when several are selected, or the
one object's catalog entry, cell, sizes, the cell word a direct tile places,
place in the stream, record bytes and collision, or the one sprite's name,
ID, cell, place, record bytes and what its level makes of it
(:mod:`shiny_egg.sprite_facts`), with either's setting where its ID is one
of a family (:mod:`shiny_egg.sprite_families`) as a choice of the members
or, for a numbered family, a number beside the ID, or the screen exit's fields, or an
arrival marker's: the warp's level and screen and its landing and arrival,
which edit that exit, or a landmark's: the world map's slot and record, its
cell and a checkpoint's arrival, which edit that record, and an entrance's
map arrival, a level setting; or an autoscroll checkpoint's, and an
autoscroller's track under its sprite's
(:mod:`shiny_egg.ui.autoscroll_page`). A field edit is the gesture's own
operation on the tab's
:class:`~shiny_egg.ui.level_editing.LevelEditor`, so it is bounded as the
gesture is and is one undo step: a cell is a move, a size a pull of its far
end, a tile a change of the word, the place a reorder, a sprite's ID or a
setting a change of the ID, an exit's field a change of its record. Records
in hand are shown under :data:`UNPLACED`, without what needs a cell or a
place in the level; an edit of the one in hand replaces it there
(:meth:`~shiny_egg.ui.level_editing.LevelEditor.change_in_hand`), outside
the level and its history.
``docs/editor/editing.md`` and ``docs/editor/exits.md`` are the design, and
``docs/editor/world-map.md`` for a landmark, ``docs/editor/autoscroll.md``
for a track.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFontDatabase, QValidator
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import (
    catalog,
    object_families,
    sprite_caps,
    sprite_catalog,
    sprite_families,
    sprite_spawns,
)
from shiny_egg.edit import Item, Level, reach
from shiny_egg.exits import ARRIVALS, arrival_name, battle_name
from shiny_egg.header import ITEM_MEMORY
from shiny_egg.landmarks import CELL_MAX, Landmark
from shiny_egg.level_settings import INTRO, MAP_ARRIVALS
from shiny_egg.level_snapshot import CELLS_TALL, CELLS_WIDE
from shiny_egg.objects import (
    MINI_BATTLES,
    LevelObject,
    ScreenExit,
    size_range,
)
from shiny_egg.project import STRINGS_TABLE
from shiny_egg.sprite_facts import (
    CHOMP_ROCK,
    MESSAGE_BOX,
    Messages,
    chomp_rock,
    hint_words,
    hints,
)
from shiny_egg.sprite_variants import variant
from shiny_egg.sprites import LevelSprite
from shiny_egg.stages import FONT_TABLE
from shiny_egg.strings import DOCUMENT as TEXT_DOCUMENT
from shiny_egg.ui.autoscroll_page import CheckpointPage, TrackRows
from shiny_egg.ui.editing_kinds import Editors
from shiny_egg.ui.level_autoscroll import is_autoscroller
from shiny_egg.ui.panel_rows import (
    NarrowCombo,
    WrappedLabel,
    column,
    form_layout,
    pair,
    show_value,
    spin_box,
)
from shiny_egg.warps import Warp
from shiny_egg.wording import HIDDEN, counted
from yi_tools.features import ADVANCED_LEVEL_SETTINGS
from yi_tools.level_data import built_levels

NOTHING = "Nothing selected."
#: Over what is in hand.
UNPLACED = "Not placed yet: click in the level to place it."
#: Under the kinds of several records.
SEVERAL_HINT = "Select one object or sprite to edit its fields."
#: What a size box shows for a record that carries no such size.
NO_SIZE = "None"
#: A family's row before a member is shown: its label is the family's
#: parameter.
SETTING = "Setting"


def _pull(size: int | None, wanted: int) -> int:
    """How far the far end of ``size`` moves to make it ``wanted``: none for
    a size the record does not carry."""
    return 0 if size is None else reach(wanted) - reach(size)


class HexBox(QSpinBox):
    """A number as the editor writes an ID: ``$`` and ``digits`` upper-case
    hex digits."""

    def __init__(self, digits: int) -> None:
        super().__init__()
        self._digits = digits
        self.setDisplayIntegerBase(16)
        self.setPrefix("$")

    def textFromValue(self, value: int) -> str:  # noqa: N802 - Qt override
        return f"{value:0{self._digits}X}"


#: A sprite ID as the catalog writes it, and a level-data ID as a tab names it.
SPRITE_ID_DIGITS = 3
LEVEL_DIGITS = 2


class LevelBox(HexBox):
    """A level-data ID. A step passes over the mini-battles' IDs, which are
    no level, between the cartridge's levels and those Additional level IDs
    adds; a typed one is refused where it is committed."""

    def __init__(self) -> None:
        super().__init__(LEVEL_DIGITS)

    def stepBy(self, steps: int) -> None:  # noqa: N802 - Qt override
        way = 1 if steps > 0 else -1
        value = self.value()
        for _ in range(abs(steps)):
            value += way
            while value in MINI_BATTLES:
                value += way
        self.setValue(max(self.minimum(), min(value, self.maximum())))


#: A cell word, as the direct tile's Tile row writes it.
TILE_DIGITS = 4


#: An exit's two kinds, in the Kind combo's order.
WARP = "Warp"
BATTLE = "Mini-battle"
#: An exit's cell: a byte each way.
EXIT_CELL = 0xFF
#: A landmark's button: a slot's, or a ring's checkpoint's.
SHOW_IN_WORLD_MAP = "Show in World Map"
SELECT_RING = "Select Ring"


class SizeBox(QSpinBox):
    """A size as the record holds it: no 0 or -1, so a step down from 1 is
    -2 and a step up from -2 is 1, and neither is accepted typed."""

    def stepBy(self, steps: int) -> None:  # noqa: N802 - Qt override
        value = self.value()
        target = value + steps
        if self.minimum() < 0:
            if value >= 1 and target <= 0:
                target -= 2
            elif value <= -2 and target >= -1:
                target += 2
        super().stepBy(target - value)

    def validate(self, text: str, position: int) -> tuple[QValidator.State, str, int]:
        state, text, position = super().validate(text, position)
        if state == QValidator.State.Acceptable and self.valueFromText(text) in (0, -1):
            state = QValidator.State.Intermediate
        return state, text, position


#: Over a sprite's catalog notes, which are the disassembly's and not a
#: description for placing it: shown when asked for.
NOTES = "Disassembly notes"

#: The panel's width as it asks the dock for it, in average characters: the
#: dock keeps one width whatever is selected, and the text wraps to it.
WIDE_CHARACTERS = 34


def _raw_bytes(tip: str) -> WrappedLabel:
    """A record's bytes in the fixed font."""
    label = WrappedLabel()
    label.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
    label.setToolTip(tip)
    return label


def _family_combo(tip: str) -> NarrowCombo:
    """The members of a record's family, to choose another."""
    box = NarrowCombo()
    box.setToolTip(tip)
    return box


def _show_family(
    form: QFormLayout,
    box: QComboBox,
    found: tuple[sprite_families.Family, int] | None,
    number: tuple[QLabel, QSpinBox] | None = None,
) -> None:
    """Show ``found``'s setting, named for its parameter and its member
    chosen: for a numbered family in ``number``'s label and box, else in
    ``box``'s row; hide them all for none."""
    numbered = found is not None and found[0].numbered and number is not None
    form.setRowVisible(box, found is not None and not numbered)
    if number is not None:
        for part in number:
            part.setVisible(numbered)
    if found is None:
        return
    family, index = found
    if numbered:
        label, spin = number
        label.setText(family.parameter)
        show_value(spin, index, 0, len(family.members) - 1)
        return
    form.labelForField(box).setText(family.parameter)
    words = [member.said() for member in family.members]
    box.blockSignals(True)
    if [box.itemText(row) for row in range(box.count())] != words:
        box.clear()
        box.addItems(words)
    box.setCurrentIndex(index)
    box.blockSignals(False)


class PropertiesPanel(QScrollArea):
    """The fields in a column that scrolls down and never across: the dock's
    width does not follow what is selected, and the text wraps to it."""

    #: Edit Message was pressed: the message slot to show.
    strings_asked = Signal(int)
    #: Edit Msg Slot was pressed: the message slot to show.
    slot_asked = Signal(int)
    #: Edit Sprite was pressed: the sprite to show.
    sprite_asked = Signal(int)

    def __init__(self, editors: Editors, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._editors = editors
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.unplaced = WrappedLabel(UNPLACED)
        self.nothing = WrappedLabel(NOTHING)
        self.several = QWidget()
        self.count = WrappedLabel()
        self.kinds = WrappedLabel()
        self.several_hint = WrappedLabel(SEVERAL_HINT)
        several = QVBoxLayout(self.several)
        several.setContentsMargins(0, 0, 0, 0)
        for label in (self.count, self.kinds, self.several_hint):
            several.addWidget(label)

        self.one = QWidget()
        self.name = WrappedLabel()
        self.category = WrappedLabel()
        self.description = WrappedLabel()
        self.type = WrappedLabel()
        self.id = WrappedLabel()
        moved = lambda: self._moved(self.x_box, self.y_box)  # noqa: E731
        self.x_box = spin_box("Across, in cells from the level's left edge.", moved)
        self.y_box = spin_box("Down, in cells from the level's top edge.", moved)
        self.width_box = spin_box("", self._resized, SizeBox)
        self.height_box = spin_box("", self._resized, SizeBox)
        self.index_box = spin_box(
            "The drawing order: a higher index is drawn over a lower one.",
            self._reindexed,
        )
        self.raw = _raw_bytes("The object's bytes, as the level file stores them.")
        #: The cell word a record that carries one places: the direct
        #: tile's.
        self.tile_box = HexBox(TILE_DIGITS)
        self.tile_box.setRange(0, 0xFFFF)
        self.tile_box.setKeyboardTracking(False)
        self.tile_box.setToolTip(
            "The tile this object fills every cell with: its page, then the"
            " tile. Custom tiles are on pages $A8 and up."
        )
        self.tile_box.valueChanged.connect(lambda _value: self._retiled())
        #: The size of the pattern a record that carries one places: the tile
        #: pattern's. Its words are Raw's, and Level > Custom Tiles makes one.
        self.pattern = WrappedLabel()
        self.pattern.setToolTip(
            "The pattern's size in cells, width by height: a larger object"
            " repeats it. Level > Custom Tiles makes one from selected tiles."
        )
        self.object_family = _family_combo(
            "Which version of this object this is; another choice changes its ID."
        )
        self.object_family.activated.connect(lambda _row: self._object_family_changed())
        self.id.setToolTip(
            "Which object this is. To place another, pick it in the object list."
        )
        self.type.setToolTip(
            "Standard objects have a width and height; extended objects have a"
            " fixed size."
        )
        self._build_sprite()
        self._build_exit()
        self._build_arrival()
        self._build_landmark()
        self.checkpoint_page = CheckpointPage(editors)
        #: The cell's row, which a record in hand has not.
        self.object_cell = pair(self.x_box, self.y_box)
        form = form_layout()
        for text, field in (
            ("Name", self.name),
            ("Category", self.category),
            ("Type", self.type),
            ("ID", self.id),
            (SETTING, self.object_family),
            ("X", self.object_cell),
            ("Width", self.width_box),
            ("Height", self.height_box),
            ("Tile", self.tile_box),
            ("Pattern", self.pattern),
            ("Index", self.index_box),
            ("Raw", self.raw),
        ):
            form.addRow(text, field)
        self.object_form = form
        #: What the object's cells are to the player, on the last picture.
        self.object_collision = WrappedLabel()
        self.object_collision.setToolTip(
            "How this object's tiles act for the player, as View > Collision"
            " shows them; tiles a later object covers are left out."
        )
        self.one.setLayout(column(form, self.object_collision, self.description))

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(6, 6, 6, 6)
        for part in (
            self.unplaced,
            self.nothing,
            self.several,
            self.one,
            self.sprite,
            self.exit,
            self.arrival_page,
            self.landmark_page,
            self.checkpoint_page,
        ):
            layout.addWidget(part)
        layout.addStretch()
        self.setWidget(body)
        editors.changed.connect(self._follow)
        self._follow()

    def _build_sprite(self) -> None:
        """The fields of one sprite."""
        self.sprite = QWidget()
        self.sprite_name = WrappedLabel()
        self.sprite_kind = WrappedLabel()
        self.sprite_notes = QToolButton()
        self.sprite_notes.setText(NOTES)
        self.sprite_notes.setCheckable(True)
        self.sprite_notes.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.sprite_notes.setAutoRaise(True)
        self.sprite_notes.setArrowType(Qt.ArrowType.RightArrow)
        self.sprite_notes.setToolTip(
            "Show the disassembly's technical notes on this sprite."
        )
        self.sprite_notes.toggled.connect(self._notes_toggled)
        self.sprite_description = WrappedLabel()
        self.sprite_description.hide()
        self.sprite_id_box = spin_box(
            "Which sprite this is.",
            self._sprite_changed,
            lambda: HexBox(SPRITE_ID_DIGITS),
        )
        self.sprite_family = _family_combo(
            "Which version of this sprite this is; another choice changes its ID."
        )
        self.sprite_family.activated.connect(lambda _row: self._sprite_family_changed())
        number_tip = (
            "Which version of this sprite this is; another value changes its ID."
        )
        self.sprite_number = spin_box(
            number_tip, self._sprite_number_changed, lambda: HexBox(1)
        )
        self.sprite_number_label = QLabel()
        self.sprite_number_label.setToolTip(number_tip)
        # The ID and, for a numbered family, its number beside it.
        self.sprite_id_row = QWidget()
        id_row = QHBoxLayout(self.sprite_id_row)
        id_row.setContentsMargins(0, 0, 0, 0)
        id_row.addWidget(self.sprite_id_box, 1)
        id_row.addWidget(self.sprite_number_label)
        id_row.addWidget(self.sprite_number, 1)
        moved = lambda: self._moved(self.sprite_x_box, self.sprite_y_box)  # noqa: E731
        self.sprite_x_box = spin_box(
            "Across, in cells from the level's left edge.", moved
        )
        self.sprite_y_box = spin_box("Down, in cells from the level's top edge.", moved)
        self.sprite_index = WrappedLabel()
        self.sprite_index.setToolTip(
            "The sprite's position in the level's sprite list: the game"
            " remembers defeated sprites by it."
        )
        self.sprite_raw = _raw_bytes(
            "The sprite's bytes, as the level's sprite file stores them."
        )
        self.sprite_variant = WrappedLabel()
        self.sprite_variant.setToolTip(
            "What this sprite does or carries depends on whether its X and Y are"
            " even or odd: moving it one cell can change it."
        )
        self.sprite_does = WrappedLabel()
        self.sprite_does.setToolTip(
            "What this sprite brings into the level or where it takes Yoshi;"
            " the level shows this in place of its number."
        )
        self.sprite_cap = WrappedLabel()
        self.sprite_cap.setToolTip(
            "How many sprites of this group the game allows: past a placement"
            " cap the extras do not work; past an alive limit a new one waits"
            " until another is gone."
        )
        self.sprite_cell = pair(self.sprite_x_box, self.sprite_y_box)
        form = form_layout()
        for text, field in (
            ("Name", self.sprite_name),
            ("Kind", self.sprite_kind),
            ("ID", self.sprite_id_row),
            (SETTING, self.sprite_family),
            ("X", self.sprite_cell),
            ("Variant", self.sprite_variant),
            ("Does", self.sprite_does),
            ("Cap", self.sprite_cap),
            ("Index", self.sprite_index),
            ("Raw", self.sprite_raw),
        ):
            form.addRow(text, field)
        self.sprite_form = form
        #: What the sprite does where it is, in words: its behaviour marks.
        self.sprite_behaviour = WrappedLabel()
        self.sprite_behaviour.setToolTip(
            "What this sprite does where it is placed; the level shows it"
            " around the sprite while it is selected."
        )
        #: What the sprite needs beside it, a line each, met or missing.
        self.sprite_needs = WrappedLabel()
        self.sprite_needs.setToolTip(
            "What this sprite needs placed near it, and whether the level has"
            " it; lines link them while the sprite is selected."
        )
        #: What the sprite does that its bytes do not say, worked out from
        #: the level (:mod:`shiny_egg.sprite_facts`).
        self.sprite_facts = WrappedLabel()
        self.show_in_strings = QPushButton("Edit Message")
        self.show_in_strings.setToolTip(
            "Open this Message Box's message in Project > Strings."
        )
        self.show_in_strings.clicked.connect(self._show_in_strings)
        self.show_message_slot = QPushButton("Edit Msg Slot")
        self.show_message_slot.setToolTip(
            "Open this Message Box's slot in Project > Strings, Message Slots."
        )
        self.show_message_slot.clicked.connect(self._show_message_slot)
        #: Edit Message and Edit Msg Slot, one above the other: side by
        #: side they are wider than the panel.
        self.message_buttons = QWidget()
        buttons = QVBoxLayout(self.message_buttons)
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.addWidget(self.show_in_strings)
        buttons.addWidget(self.show_message_slot)
        #: The messages as last read, and the bytes they were read from.
        self._messages: tuple[tuple[bytes, ...], Messages] | None = None
        #: The Message Box's slot, the first stage's.
        self._strings_slot: int | None = None
        self.show_in_sprites = QPushButton("Edit Sprite...")
        self.show_in_sprites.setToolTip(
            "Open this sprite in Project > Sprites, where changes apply in every level."
        )
        self.show_in_sprites.clicked.connect(self._show_in_sprites)
        #: The sprite ID Edit Sprite shows.
        self._sprite_id = 0
        #: An autoscroller's track.
        self.track_rows = TrackRows(self._editors)
        self.sprite.setLayout(
            column(
                form,
                self.track_rows,
                self.sprite_facts,
                self.message_buttons,
                self.show_in_sprites,
                self.sprite_behaviour,
                self.sprite_needs,
                self.sprite_notes,
                self.sprite_description,
            )
        )

    def _build_exit(self) -> None:
        """The fields of one screen exit: its screen and kind, then a warp's
        or a mini-battle's own."""
        self.exit = QWidget()
        self.exit_screen = WrappedLabel()
        self.exit_screen.setToolTip(
            "The screen the exit is on: drag its label to another screen."
        )
        self.exit_kind = NarrowCombo()
        self.exit_kind.addItems((WARP, BATTLE))
        self.exit_kind.setToolTip(
            "A warp leads to a level; a mini-battle plays one and returns."
        )
        self.exit_kind.activated.connect(lambda _row: self._exit_converted())
        top = form_layout()
        top.addRow("Screen", self.exit_screen)
        top.addRow("Kind", self.exit_kind)

        self.warp = QWidget()
        self.destination_box = spin_box(
            "The level the warp leads to.", self._destination_changed, LevelBox
        )
        self.destination_name = WrappedLabel()
        self.landing_x = spin_box(
            "Across, in cells, where the player lands.", self._landing_changed
        )
        self.landing_y = spin_box(
            "Down, in cells, where the top of the player lands.",
            self._landing_changed,
        )
        self.arrival = NarrowCombo()
        self.arrival.setToolTip("How the player arrives.")
        self.arrival.activated.connect(lambda _row: self._arrival_changed())
        self.go_to_destination = QPushButton("Go to Destination")
        self.go_to_destination.setToolTip(
            "Open the level the warp leads to, at the landing spot."
            " Double-clicking the exit's label does the same."
        )
        self.go_to_destination.clicked.connect(self._go_to_destination)
        form = form_layout()
        for text, field in (
            ("Destination", self.destination_box),
            ("", self.destination_name),
            ("X", pair(self.landing_x, self.landing_y)),
            ("Arrival", self.arrival),
        ):
            form.addRow(text, field)
        self.warp.setLayout(column(form, self.go_to_destination))

        self.battle = QWidget()
        self.battle_box = NarrowCombo()
        for battle in MINI_BATTLES:
            self.battle_box.addItem(battle_name(battle), battle)
        self.battle_box.setToolTip("Which mini-battle the exit plays.")
        self.battle_box.activated.connect(lambda _row: self._battle_changed())
        self.return_level = spin_box(
            "The level the player returns to.", self._return_changed, LevelBox
        )
        self.return_name = WrappedLabel()
        self.return_x = spin_box(
            "Across, in cells, where the player returns.", self._return_changed
        )
        self.return_y = spin_box(
            "Down, in cells, where the top of the player returns.",
            self._return_changed,
        )
        form = form_layout()
        for text, field in (
            ("Mini-battle", self.battle_box),
            ("Return Level", self.return_level),
            ("", self.return_name),
            ("Return X", pair(self.return_x, self.return_y)),
        ):
            form.addRow(text, field)
        self.battle.setLayout(form)
        self.exit.setLayout(column(top, self.warp, self.battle))

    def _build_arrival(self) -> None:
        """The fields of one arrival marker: where its warp is, read-only,
        and where and how it lands, which edit that warp."""
        self.arrival_page = QWidget()
        self.source_name = WrappedLabel()
        self.source_name.setToolTip("The level the warp is in.")
        self.source_screen = WrappedLabel()
        self.source_screen.setToolTip("The screen of that level the warp's exit is on.")
        self.arrival_x = spin_box(
            "Across, in cells, where the player lands. Changes the warp in its"
            " own level.",
            self._arrival_moved,
        )
        self.arrival_y = spin_box(
            "Down, in cells, where the top of the player lands. Changes the"
            " warp in its own level.",
            self._arrival_moved,
        )
        self.arrival_state = NarrowCombo()
        self.arrival_state.setToolTip(
            "How the player arrives. Changes the warp in its own level."
        )
        self.arrival_state.activated.connect(lambda _row: self._arrival_state_changed())
        self.go_to_source = QPushButton("Go to Source")
        self.go_to_source.setToolTip(
            "Open the level the warp is in, with its exit selected."
            " Double-clicking the marker does the same."
        )
        self.go_to_source.clicked.connect(self._go_to_source)
        form = form_layout()
        for text, field in (
            ("From Level", self.source_name),
            ("From Screen", self.source_screen),
            ("X", pair(self.arrival_x, self.arrival_y)),
            ("Arrival", self.arrival_state),
        ):
            form.addRow(text, field)
        self.arrival_page.setLayout(column(form, self.go_to_source))

    def _build_landmark(self) -> None:
        """The fields of one landmark: its slot, kind and level, read-only,
        and its cell and a checkpoint's arrival, which edit its record."""
        self.landmark_page = QWidget()
        self.landmark_stage = WrappedLabel()
        self.landmark_stage.setToolTip("The world map stage.")
        self.landmark_kind = WrappedLabel()
        self.landmark_kind.setToolTip(
            "Whether this is the stage's entrance or one of its checkpoints."
        )
        self.landmark_level = WrappedLabel()
        self.landmark_level.setToolTip("The level it puts the player into.")
        self.landmark_x = spin_box(
            "Across, in cells, where the player enters. Changes the stage on"
            " the world map.",
            self._landmark_moved,
        )
        self.landmark_y = spin_box(
            "Down, in cells, where the top of the player enters. Changes the"
            " stage on the world map.",
            self._landmark_moved,
        )
        # Its tooltip is the landmark's kind's (_show_landmark).
        self.landmark_state = NarrowCombo()
        self.landmark_state.activated.connect(
            lambda _row: self._landmark_state_changed()
        )
        # Its text and tooltip are the landmark's kind's (_show_landmark).
        self.show_in_world_map = QPushButton(SHOW_IN_WORLD_MAP)
        self.show_in_world_map.clicked.connect(self._show_in_world_map)
        # "Ring" for a ring's checkpoint (_show_landmark).
        self.landmark_stage_label = WrappedLabel("Stage")
        form = form_layout()
        for text, field in (
            (self.landmark_stage_label, self.landmark_stage),
            ("Kind", self.landmark_kind),
            ("Level", self.landmark_level),
            ("X", pair(self.landmark_x, self.landmark_y)),
            ("Arrival", self.landmark_state),
        ):
            form.addRow(text, field)
        self.landmark_page.setLayout(column(form, self.show_in_world_map))

    def _notes_toggled(self, shown: bool) -> None:
        self.sprite_notes.setArrowType(
            Qt.ArrowType.DownArrow if shown else Qt.ArrowType.RightArrow
        )
        self.sprite_description.setVisible(shown)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(
            self.fontMetrics().averageCharWidth() * WIDE_CHARACTERS,
            super().sizeHint().height(),
        )

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        """As narrow as the widest page's buttons, boxes and row names, the
        same whatever is selected: no text widens it."""
        pages = (
            self.one,
            self.sprite,
            self.exit,
            self.warp,
            self.battle,
            self.arrival_page,
            self.landmark_page,
            self.checkpoint_page,
            self.track_rows,
        )
        widest = max(page.layout().minimumSize().width() for page in pages)
        margins = self.widget().layout().contentsMargins()
        return QSize(
            widest
            + margins.left()
            + margins.right()
            + self.verticalScrollBar().sizeHint().width(),
            super().minimumSizeHint().height(),
        )

    # -- showing -------------------------------------------------------------

    def _follow(self) -> None:
        """Show the records in the current tab's hand, else its selection,
        as its document has it."""
        editor = self._editors.editor
        document = None if editor is None else editor.document
        in_hand = () if document is None else editor.armed
        self.unplaced.setVisible(bool(in_hand))
        marked = document is not None and not in_hand
        exit_uid = editor.selected_exit if marked else None
        warp = editor.selected_arrival if marked else None
        mark = editor.selected_landmark if marked else None
        checkpoint = editor.selected_checkpoint if marked else None
        self.exit.setVisible(exit_uid is not None)
        self.arrival_page.setVisible(warp is not None)
        self.landmark_page.setVisible(mark is not None)
        self.checkpoint_page.setVisible(checkpoint is not None)
        if (
            exit_uid is not None
            or warp is not None
            or mark is not None
            or checkpoint is not None
        ):
            for part in (self.nothing, self.several, self.one, self.sprite):
                part.hide()
            if checkpoint is not None:
                self.checkpoint_page.show_checkpoint(checkpoint)
            elif mark is not None:
                self._show_landmark(mark)
            elif warp is None:
                self._show_exit(document.exit(exit_uid))
            else:
                self._show_arrival(warp)
            return
        held = in_hand or (() if document is None else editor.held())
        one_sprite = len(held) == 1 and isinstance(held[0], LevelSprite)
        self.nothing.setVisible(not held)
        self.several.setVisible(len(held) > 1)
        self.several_hint.setVisible(not in_hand)
        self.one.setVisible(len(held) == 1 and not one_sprite)
        self.sprite.setVisible(one_sprite)
        if len(held) > 1:
            self._show_several(held)
            return
        if not held:
            return
        # A record in hand has no uid: no cell, place or bytes in the level.
        uid = None
        if not in_hand:
            (uid,) = editor.selection
        if one_sprite:
            self._show_sprite(document, held[0], uid)
        else:
            self._show_one(document, held[0], uid)

    def _show_several(self, held: tuple[Item, ...]) -> None:
        self.count.setText(counted(held))
        kinds = Counter(
            sprite_catalog.named(item.id)
            if isinstance(item, LevelSprite)
            else catalog.named(item.extended, item.id)
            for item in held
        )
        self.kinds.setText(
            "\n".join(
                f"{name}  \N{MULTIPLICATION SIGN}{count}"
                for name, count in kinds.items()
            )
        )

    def _show_sprite(
        self, document: Level, sprite: LevelSprite, uid: int | None
    ) -> None:
        """Sprite ``uid``, ``sprite`` in the level, or ``sprite`` in hand for
        ``None``: what needs a cell or a uid is shown only for a placed one."""
        info = sprite_catalog.info(sprite.id)
        self.sprite_name.setText(info.name)
        kind = info.kind.value.capitalize()
        editor = self._editors.editor
        hidden = uid is not None and editor.hidden(uid)
        self.sprite_kind.setText(f"{kind}, {HIDDEN}" if hidden else kind)
        self.sprite_description.setText(info.description)
        self._sprite_id = sprite.id
        # A record of an ID no longer offered, a new command sprite whose
        # patch is gone, keeps its ID shown.
        highest = max(sprite_catalog.offered()[-1], sprite.id)
        show_value(self.sprite_id_box, sprite.id, 0, highest)
        _show_family(
            self.sprite_form,
            self.sprite_family,
            sprite_families.family(sprite),
            (self.sprite_number_label, self.sprite_number),
        )
        count = sprite_caps.caps(document).get(sprite.id)
        does = sprite_spawns.said(sprite.id)
        self.sprite_does.setText(does)
        self.sprite_form.setRowVisible(self.sprite_does, bool(does))
        self.sprite_cap.setText("" if count is None else count.line)
        self.sprite_form.setRowVisible(self.sprite_cap, count is not None)
        placed = uid is not None
        found = variant(sprite) if placed else None
        for row in (self.sprite_cell, self.sprite_index, self.sprite_raw):
            self.sprite_form.setRowVisible(row, placed)
        self.sprite_form.setRowVisible(self.sprite_variant, found is not None)
        track = placed and is_autoscroller(sprite.id) and editor.autoscroll is not None
        self.track_rows.setVisible(track)
        if not placed:
            for part in (
                self.sprite_facts,
                self.message_buttons,
                self.sprite_behaviour,
                self.sprite_needs,
            ):
                part.hide()
            return
        show_value(self.sprite_x_box, sprite.x, 0, CELLS_WIDE - 1)
        show_value(self.sprite_y_box, sprite.y, 0, CELLS_TALL - 1)
        self.sprite_index.setText(str(document.index(uid)))
        self.sprite_raw.setText(sprite.record().hex(" ").upper())
        self.sprite_variant.setText("" if found is None else found.described())
        self._show_facts(document, sprite)
        behaviour = "\n".join(mark.words for mark in editor.behaviour(sprite))
        self.sprite_behaviour.setText(behaviour)
        self.sprite_behaviour.setVisible(bool(behaviour))
        needs = "\n".join(need.line for need in editor.needs(uid))
        self.sprite_needs.setText(needs)
        self.sprite_needs.setVisible(bool(needs))
        if track:
            self.track_rows.show_track(sprite.id, document.level)

    def _show_facts(self, document: Level, sprite: LevelSprite) -> None:
        """A Message Box's messages, with Edit Msg Slot on the first stage's
        slot and Edit Message on its message, or what a Chomp Rock does
        in this level's stages."""
        words, slot, message = "", None, False
        if sprite.id == MESSAGE_BOX:
            shown = hints(sprite, document.level, self._editors.stage_map)
            messages = self._read_messages()
            words = hint_words(shown, messages)
            if shown:
                slot = shown[0].slot
                message = messages.text.shows(slot) is not None
        elif sprite.id == CHOMP_ROCK:
            words = chomp_rock(
                document.level, self._editors.stage_map, document.field(ITEM_MEMORY)
            )
        self.sprite_facts.setText(words)
        self.sprite_facts.setVisible(bool(words))
        self._strings_slot = slot
        self.message_buttons.setVisible(slot is not None)
        self.show_in_strings.setVisible(message)

    def _read_messages(self) -> Messages:
        """The messages as the workspace has them, read again only when the
        files they are read from changed."""
        read = self._editors.workspace.read_file
        sources = read(FONT_TABLE), read(STRINGS_TABLE), read(TEXT_DOCUMENT)
        if self._messages is None or self._messages[0] != sources:
            self._messages = sources, Messages.read(read)
        return self._messages[1]

    def _show_in_strings(self) -> None:
        self.strings_asked.emit(self._strings_slot)

    def _show_message_slot(self) -> None:
        self.slot_asked.emit(self._strings_slot)

    def names_changed(self) -> None:
        """The catalog names sprites otherwise: the selection is shown
        again."""
        self._follow()

    def _show_in_sprites(self) -> None:
        self.sprite_asked.emit(self._sprite_id)

    def _show_exit(self, item: ScreenExit) -> None:
        names = self._editors.editor.names
        self.exit_screen.setText(f"${item.screen:02X}")
        self.exit_kind.setCurrentIndex(1 if item.is_battle else 0)
        self.warp.setVisible(not item.is_battle)
        self.battle.setVisible(item.is_battle)
        x, y = item.landing
        # The project's last level, or one past it an exit holds, shown as
        # it is.
        last = built_levels(self._editors.workspace.project.feature_state)[-1]
        if item.is_battle:
            self.battle_box.setCurrentIndex(self.battle_box.findData(item.battle_id))
            level = item.return_level
            show_value(self.return_level, level, 0, max(last, level))
            self.return_name.setText(names.short(level))
            show_value(self.return_x, x, 0, EXIT_CELL)
            show_value(self.return_y, y, 0, EXIT_CELL)
            return
        show_value(
            self.destination_box, item.destination, 0, max(last, item.destination)
        )
        self.destination_name.setText(names.short(item.destination))
        show_value(self.landing_x, x, 0, EXIT_CELL)
        show_value(self.landing_y, y, 0, EXIT_CELL)
        _fill_arrivals(self.arrival, item.arrival)

    def _show_arrival(self, warp: Warp) -> None:
        item = warp.exit
        self.source_name.setText(self._editors.editor.names.short(warp.source))
        self.source_screen.setText(f"${item.screen:02X}")
        x, y = item.landing
        show_value(self.arrival_x, x, 0, EXIT_CELL)
        show_value(self.arrival_y, y, 0, EXIT_CELL)
        _fill_arrivals(self.arrival_state, item.arrival)

    def _show_landmark(self, mark: Landmark) -> None:
        ring = mark.is_ring
        self.landmark_stage_label.setText("Ring" if ring else "Stage")
        self.landmark_stage.setText(mark.stage)
        self.landmark_stage.setToolTip(
            "The middle ring whose checkpoint it is."
            if ring
            else "The world map stage."
        )
        self.landmark_kind.setText(mark.kind)
        self.landmark_level.setText(self._editors.editor.names.short(mark.level))
        show_value(self.landmark_x, mark.x, 0, CELL_MAX)
        show_value(self.landmark_y, mark.y, 0, mark.row_max)
        self.show_in_world_map.setText(SELECT_RING if ring else SHOW_IN_WORLD_MAP)
        self.show_in_world_map.setToolTip(
            "Select the ring if it is in this level. Double-clicking the marker"
            " does the same."
            if ring
            else "Open this stage in Project > World Map. Double-clicking the"
            " marker does the same."
        )
        self.landmark_state.setEnabled(not mark.is_entrance or mark.arrival_set)
        if mark.is_entrance:
            _fill_map_arrivals(self.landmark_state, mark.map_arrival)
            self.landmark_state.setToolTip(
                "How the player arrives when entering the level from the world"
                " map, at every entrance: an Advanced level setting."
                if mark.arrival_set
                else f"Turn on {ADVANCED_LEVEL_SETTINGS.name} in Project > Features"
                " to choose how the player arrives from the world map."
            )
        else:
            _fill_arrivals(self.landmark_state, mark.state)
            self.landmark_state.setToolTip(
                "How the player arrives at the ring's checkpoint: an Advanced"
                " level setting."
                if ring
                else "How the player arrives at the checkpoint. Changes the stage"
                " on the world map."
            )

    def _show_one(self, document: Level, item: LevelObject, uid: int | None) -> None:
        """Object ``uid``, ``item`` in the level, or ``item`` in hand for
        ``None``: its cell, place, bytes and collision only for a placed
        one."""
        info = catalog.info(item.extended, item.id)
        self.name.setText(info.name)
        self.category.setText(info.category.capitalize())
        self.description.setText(info.description)
        self.type.setText("Extended" if item.extended else "Standard")
        self.id.setText(f"${item.id:02X}")
        _show_family(self.object_form, self.object_family, object_families.family(item))
        unsigned = document.unsigned_widths
        self._set_size(self.width_box, "width", "right", "left", item.width, unsigned)
        self._set_size(self.height_box, "height", "down", "up", item.height, False)
        self.object_form.setRowVisible(self.tile_box, item.word is not None)
        if item.word is not None:
            show_value(self.tile_box, item.word, 0, 0xFFFF)
        self.object_form.setRowVisible(self.pattern, item.pattern is not None)
        self.pattern.setText("" if item.pattern is None else str(item.pattern))
        placed = uid is not None
        for row in (self.object_cell, self.index_box, self.raw):
            self.object_form.setRowVisible(row, placed)
        summary = self._editors.editor.collision(uid) if placed else None
        self.object_collision.setText("" if summary is None else summary.words())
        self.object_collision.setVisible(summary is not None)
        if not placed:
            return
        show_value(self.x_box, item.x, 0, CELLS_WIDE - 1)
        # A record off the grid shows the row it names.
        show_value(self.y_box, item.y, 0, max(CELLS_TALL - 1, item.y))
        show_value(self.index_box, document.index(uid), 0, len(document.placed) - 1)
        self.raw.setText(item.record(unsigned).hex(" ").upper())

    def _set_size(
        self,
        box: QSpinBox,
        name: str,
        onward: str,
        back: str,
        size: int | None,
        unsigned: bool,
    ) -> None:
        box.setEnabled(size is not None)
        special = NO_SIZE if size is None else ""
        if box.specialValueText() != special:
            box.setSpecialValueText(special)
        if size is None:
            show_value(box, 0, 0, 0)
            box.setToolTip(f"This object has a fixed {name}.")
        elif unsigned:
            show_value(box, size, *size_range(unsigned=True))
            box.setToolTip(
                f"The {name} in cells, {onward} from the object's position. Under"
                " BG1 tileset $02 a width never reaches left."
            )
        else:
            show_value(box, size, *size_range())
            box.setToolTip(
                f"The {name} in cells: 1 and up reach {onward} from the object's"
                f" position, -2 and below reach {back}."
            )

    # -- editing -------------------------------------------------------------

    def _moved(self, x_box: QSpinBox, y_box: QSpinBox) -> None:
        """Move the one record held to the cell the two boxes name."""
        editor = self._editors.editor
        (item,) = editor.held()
        editor.move(x_box.value() - item.x, y_box.value() - item.y)
        self._follow()

    def _shown(self) -> Item:
        """The one record shown: the one in hand, else the one selected."""
        editor = self._editors.editor
        (item,) = editor.armed or editor.held()
        return item

    def _changed(self, item: Item, placed: Callable[[Item], None]) -> None:
        """Make the record shown ``item``: in hand, outside the level and its
        history; selected, by ``placed``, one undo step."""
        editor = self._editors.editor
        if editor.armed:
            editor.change_in_hand(item)
        else:
            placed(item)
        self._follow()

    def _resized(self) -> None:
        """A pull of the far ends, of the object in hand as of a placed one
        (:meth:`~shiny_egg.ui.level_editing.LevelEditor.pull`)."""
        item = self._shown()
        self._editors.editor.pull(
            _pull(item.width, self.width_box.value()),
            _pull(item.height, self.height_box.value()),
        )
        self._follow()

    def _retiled(self) -> None:
        word = self.tile_box.value()
        editor = self._editors.editor
        self._changed(self._shown().retiled(word), lambda _item: editor.retile(word))

    def _sprite_changed(self) -> None:
        sprite = replace(self._shown(), id=self.sprite_id_box.value())
        self._changed(sprite, self._editors.editor.replace_sprite)

    def _sprite_family_changed(self) -> None:
        """Rewrite the sprite's ID to the member chosen."""
        index = self.sprite_family.currentIndex()
        sprite = sprite_families.switched(self._shown(), index)
        self._changed(sprite, self._editors.editor.replace_sprite)

    def _sprite_number_changed(self) -> None:
        """Rewrite the sprite's ID to the member numbered."""
        index = self.sprite_number.value()
        sprite = sprite_families.switched(self._shown(), index)
        self._changed(sprite, self._editors.editor.replace_sprite)

    def _object_family_changed(self) -> None:
        """Rewrite the object's ID to the member chosen."""
        index = self.object_family.currentIndex()
        item = object_families.switched(self._shown(), index)
        self._changed(item, self._editors.editor.change_object)

    def _reindexed(self) -> None:
        self._editors.editor.reindex(self.index_box.value())
        self._follow()

    def _changed_exit(
        self, make: Callable[[ScreenExit], ScreenExit], verb: str
    ) -> None:
        """Change the selected exit to what ``make`` makes of it, as a step
        called ``verb``."""
        editor = self._editors.editor
        editor.change_exit(make(editor.document.exit(editor.selected_exit)), verb)
        self._follow()

    def _exit_converted(self) -> None:
        battle = self.exit_kind.currentText() == BATTLE
        editor = self._editors.editor
        if editor.document.exit(editor.selected_exit).is_battle != battle:
            self._changed_exit(ScreenExit.converted, "Convert Exit")

    def _destination_changed(self) -> None:
        level = self.destination_box.value()
        if level in MINI_BATTLES:
            # Typed: a mini-battle's ID is no warp's destination.
            self._follow()
            return
        self._changed_exit(
            lambda item: item.with_destination(level), "Change Exit Destination"
        )

    def _landing_changed(self) -> None:
        x, y = self.landing_x.value(), self.landing_y.value()
        self._changed_exit(lambda item: item.with_cell(x, y), "Change Exit Landing")

    def _arrival_changed(self) -> None:
        arrival = self.arrival.currentData()
        self._changed_exit(
            lambda item: item.with_arrival(arrival), "Change Exit Arrival"
        )

    def _battle_changed(self) -> None:
        battle = self.battle_box.currentData()
        self._changed_exit(lambda item: item.with_battle(battle), "Change Mini-battle")

    def _return_changed(self) -> None:
        level = self.return_level.value()
        if level in MINI_BATTLES:
            # Typed: a mini-battle returns to a level.
            self._follow()
            return
        x, y = self.return_x.value(), self.return_y.value()
        self._changed_exit(
            lambda item: item.with_return_level(level).with_cell(x, y),
            "Change Exit Return",
        )

    def _arrival_moved(self) -> None:
        self._editors.editor.move_landing_to(
            self.arrival_x.value(), self.arrival_y.value()
        )
        self._follow()

    def _arrival_state_changed(self) -> None:
        self._editors.editor.change_arrival(self.arrival_state.currentData())
        self._follow()

    def _landmark_moved(self) -> None:
        self._editors.editor.move_landmark_to(
            self.landmark_x.value(), self.landmark_y.value()
        )
        self._follow()

    def _landmark_state_changed(self) -> None:
        editor = self._editors.editor
        chosen = self.landmark_state.currentData()
        if editor.selected_landmark.is_entrance:
            editor.change_map_arrival(None if chosen == _INTRO else chosen)
        else:
            editor.change_landmark_state(chosen)
        self._follow()

    def _show_in_world_map(self) -> None:
        editor = self._editors.editor
        editor.show_in_world_map(editor.selected_landmark.key)

    def _go_to_source(self) -> None:
        editor = self._editors.editor
        editor.follow_source(editor.selected_arrival.key)

    def _go_to_destination(self) -> None:
        editor = self._editors.editor
        editor.follow(editor.selected_exit)


#: The data of the map arrival dropdown's first item, the level intro: a
#: combo box finds no ``None``.
_INTRO = -1


def _fill_map_arrivals(box: QComboBox, arrival: int | None) -> None:
    """Offer the level intro, then every map arrival, in ``box``, ``arrival``
    chosen."""
    box.clear()
    box.addItem(INTRO, _INTRO)
    for value, name in MAP_ARRIVALS.items():
        box.addItem(name, value)
    box.setCurrentIndex(box.findData(_INTRO if arrival is None else arrival))


def _fill_arrivals(box: QComboBox, arrival: int) -> None:
    """Offer every arrival state in ``box``, ``arrival`` chosen: one no
    shipped exit holds is offered by its byte."""
    box.clear()
    for value, name in ARRIVALS.items():
        box.addItem(name, value)
    if arrival not in ARRIVALS:
        box.addItem(arrival_name(arrival), arrival)
    box.setCurrentIndex(box.findData(arrival))
