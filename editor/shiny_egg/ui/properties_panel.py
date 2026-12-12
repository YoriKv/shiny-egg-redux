"""What is selected in the current tab, and its fields to edit.

Nothing, a count of each kind of record when several are selected, or the
one object's catalog entry, cell, sizes, the cell word a direct tile places,
place in the stream, record bytes and collision, or the one sprite's name,
ID, cell, place, record bytes and what its level makes of it
(:mod:`shiny_egg.sprite_facts`), with either's setting where its ID is one
of a family (:mod:`shiny_egg.sprite_families`) as a choice of the members,
or the screen exit's fields, or an arrival marker's: the warp's level and
screen and its landing and arrival, which edit that exit, or a landmark's:
the world map's slot and record, its cell and a checkpoint's arrival, which
edit that record, and an entrance's map arrival, a level setting. A field
edit is the gesture's own operation on the tab's
:class:`~shiny_egg.ui.level_editing.LevelEditor`, so it is bounded as the
gesture is and is one undo step: a cell is a move, a size a pull of its far
end, a tile a change of the word, the place a reorder, a sprite's ID or a
setting a change of the ID, an exit's field a change of its record.
``docs/editor/editing.md`` and ``docs/editor/exits.md`` are the design, and
``docs/editor/world-map.md`` for a landmark.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QFontDatabase, QResizeEvent, QValidator
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStyle,
    QStyleOptionComboBox,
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
    WARP_LEVELS,
    ScreenExit,
    size_range,
)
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
from shiny_egg.ui.editing_kinds import Editors
from shiny_egg.warps import Warp
from shiny_egg.wording import HIDDEN, counted
from yi_tools.features import ADVANCED_LEVEL_SETTINGS

NOTHING = "Nothing selected."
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
#: A cell word, as the direct tile's Tile row writes it.
TILE_DIGITS = 4


#: An exit's two kinds, in the Kind combo's order.
WARP = "Warp"
BATTLE = "Mini-battle"
#: An exit's cell: a byte each way.
EXIT_CELL = 0xFF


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
#: The least of a combo's current item it shows, in average characters.
NARROW_CHARACTERS = 4


class WrappedLabel(QLabel):
    """Text wrapped to the panel's width, to be selected and copied. A word
    wider than the panel does not widen it: it is cut at the edge, and the
    whole text heads the tooltip while it is."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        self._tip = ""
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt override
        super().setText(text)
        self._fit()
        self._show_tip()

    def setToolTip(self, tip: str) -> None:  # noqa: N802 - Qt override
        self._tip = tip
        self._show_tip()

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._fit()
        self._show_tip()

    def _fit(self) -> None:
        """Hold the text's height at this width as the least height. A form
        sizes a row from what it measured before the text changed, and the
        scroll area sizes the column from that: the text would be cut."""
        # QLabel's height for a width is never under its minimum.
        self.setMinimumHeight(0)
        self.setMinimumHeight(self.heightForWidth(self.width()))

    def _show_tip(self) -> None:
        cut = super().minimumSizeHint().width() > self.width()
        whole = "\n\n".join(filter(None, (self.text(), self._tip)))
        super().setToolTip(whole if cut else self._tip)


class NarrowCombo(QComboBox):
    """A combo that asks for its longest item's width and takes down to a
    few characters', its current item elided."""

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        metrics = self.fontMetrics()
        text = QSize(metrics.averageCharWidth() * NARROW_CHARACTERS, metrics.height())
        size = self.style().sizeFromContents(
            QStyle.ContentsType.CT_ComboBox, option, text, self
        )
        return QSize(size.width(), super().minimumSizeHint().height())


def _raw_bytes(tip: str) -> WrappedLabel:
    """A record's bytes in the fixed font."""
    label = WrappedLabel()
    label.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
    label.setToolTip(tip)
    return label


def _pair(across: QSpinBox, down: QSpinBox) -> QWidget:
    """A cell's two boxes on one row, the second named Y."""
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(across, 1)
    layout.addWidget(QLabel("Y"))
    layout.addWidget(down, 1)
    return row


def _family_combo(tip: str) -> NarrowCombo:
    """The members of a record's family, to choose another."""
    box = NarrowCombo()
    box.setToolTip(tip)
    return box


def _show_family(
    form: QFormLayout,
    box: QComboBox,
    found: tuple[sprite_families.Family, int] | None,
) -> None:
    """Show ``box``'s row for ``found``, labelled with its parameter and its
    member chosen, or hide it for none."""
    form.setRowVisible(box, found is not None)
    if found is None:
        return
    family, index = found
    form.labelForField(box).setText(family.parameter)
    words = [member.said() for member in family.members]
    box.blockSignals(True)
    if [box.itemText(row) for row in range(box.count())] != words:
        box.clear()
        box.addItems(words)
    box.setCurrentIndex(index)
    box.blockSignals(False)


def _form() -> QFormLayout:
    """Rows of a name and a field, a field too wide beside its name put
    under it: a cell's two boxes keep the panel as narrow as one box did."""
    form = QFormLayout()
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    return form


def _column(form: QFormLayout, *under: QWidget) -> QVBoxLayout:
    """``form`` with ``under`` below it, the panel's width each."""
    column = QVBoxLayout()
    column.setContentsMargins(0, 0, 0, 0)
    column.addLayout(form)
    for widget in under:
        column.addWidget(widget)
    return column


class PropertiesPanel(QScrollArea):
    """The fields in a column that scrolls down and never across: the dock's
    width does not follow what is selected, and the text wraps to it."""

    #: Show in Strings was pressed: the message slot to show.
    strings_asked = Signal(int)
    #: Sprite Properties was pressed: the normal sprite to show.
    sprite_properties_asked = Signal(int)

    def __init__(self, editors: Editors, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._editors = editors
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nothing = WrappedLabel(NOTHING)
        self.several = QWidget()
        self.count = WrappedLabel()
        self.kinds = WrappedLabel()
        several = QVBoxLayout(self.several)
        several.setContentsMargins(0, 0, 0, 0)
        for label in (self.count, self.kinds, WrappedLabel(SEVERAL_HINT)):
            several.addWidget(label)

        self.one = QWidget()
        self.name = WrappedLabel()
        self.category = WrappedLabel()
        self.description = WrappedLabel()
        self.type = WrappedLabel()
        self.id = WrappedLabel()
        moved = lambda: self._moved(self.x_box, self.y_box)  # noqa: E731
        self.x_box = self._box("Across, in cells from the level's left edge.", moved)
        self.y_box = self._box("Down, in cells from the level's top edge.", moved)
        self.width_box = self._box("", self._resized, SizeBox)
        self.height_box = self._box("", self._resized, SizeBox)
        self.index_box = self._box(
            "The record's place in the stream: a later one is drawn over an"
            " earlier one.",
            self._reindexed,
        )
        self.raw = _raw_bytes("The record's bytes, as the level's file holds them.")
        #: The cell word a record that carries one places: the direct
        #: tile's.
        self.tile_box = HexBox(TILE_DIGITS)
        self.tile_box.setRange(0, 0xFFFF)
        self.tile_box.setKeyboardTracking(False)
        self.tile_box.setToolTip(
            "The Map16 tile the object places on every cell, as its cell"
            " word: the page, then the tile. Custom tiles are pages $A8 and up."
        )
        self.tile_box.valueChanged.connect(lambda _value: self._retiled())
        #: The size of the pattern a record that carries one places: the tile
        #: pattern's. Its words are Raw's, and Level > Custom Tiles makes one.
        self.pattern = WrappedLabel()
        self.pattern.setToolTip(
            "The tile pattern's size in cells, across by down: a larger"
            " rectangle repeats it. Level > Custom Tiles makes one from the"
            " tiles selected; Raw holds its words."
        )
        self.object_family = _family_combo(
            "What this object's ID sets of it: another choice is another ID of"
            " the same object."
        )
        self.object_family.activated.connect(lambda _row: self._object_family_changed())
        self.id.setToolTip(
            "The object's ID. Another object is added from the object list."
        )
        self.type.setToolTip(
            "A standard object's record carries its sizes; an extended one has none."
        )
        self._build_sprite()
        self._build_exit()
        self._build_arrival()
        self._build_landmark()
        form = _form()
        for text, field in (
            ("Name", self.name),
            ("Category", self.category),
            ("Type", self.type),
            ("ID", self.id),
            (SETTING, self.object_family),
            ("X", _pair(self.x_box, self.y_box)),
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
            "What the object's cells are to the player, as View > Collision"
            " draws them: the cells it stamped that no later object stamps over."
        )
        self.one.setLayout(_column(form, self.object_collision, self.description))

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(6, 6, 6, 6)
        for part in (
            self.nothing,
            self.several,
            self.one,
            self.sprite,
            self.exit,
            self.arrival_page,
            self.landmark_page,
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
            "What the disassembly notes of this sprite's routines."
        )
        self.sprite_notes.toggled.connect(self._notes_toggled)
        self.sprite_description = WrappedLabel()
        self.sprite_description.hide()
        self.sprite_id_box = self._box(
            "The sprite's ID: another one is the same record as another sprite.",
            self._sprite_changed,
            lambda: HexBox(SPRITE_ID_DIGITS),
        )
        self.sprite_family = _family_combo(
            "What this sprite's ID sets of it: another choice is another ID of"
            " the same sprite."
        )
        self.sprite_family.activated.connect(lambda _row: self._sprite_family_changed())
        moved = lambda: self._moved(self.sprite_x_box, self.sprite_y_box)  # noqa: E731
        self.sprite_x_box = self._box(
            "Across, in cells from the level's left edge.", moved
        )
        self.sprite_y_box = self._box(
            "Down, in cells from the level's top edge.", moved
        )
        self.sprite_index = WrappedLabel()
        self.sprite_index.setToolTip(
            "The record's place in the sprite stream: the game remembers a"
            " defeated sprite by it."
        )
        self.sprite_raw = _raw_bytes(
            "The record's bytes, as the sprite file holds them."
        )
        self.sprite_variant = WrappedLabel()
        self.sprite_variant.setToolTip(
            "What this sprite does or carries by the parity of its cell: a"
            " move of one cell across or down can change it."
        )
        self.sprite_does = WrappedLabel()
        self.sprite_does.setToolTip(
            "What this sprite brings into the level or where it takes Yoshi,"
            " read off its code: the canvas draws it so in place of its number."
        )
        self.sprite_cap = WrappedLabel()
        self.sprite_cap.setToolTip(
            "How many of this sprite's group the game handles: past a"
            " placement cap the extras placed do not work; past an alive"
            " limit a spawn waits until one is gone."
        )
        form = _form()
        for text, field in (
            ("Name", self.sprite_name),
            ("Kind", self.sprite_kind),
            ("ID", self.sprite_id_box),
            (SETTING, self.sprite_family),
            ("X", _pair(self.sprite_x_box, self.sprite_y_box)),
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
            "What this sprite does where it is placed, read off its code: the"
            " canvas draws it round the sprite while it is selected."
        )
        #: What the sprite needs beside it, a line each, met or missing.
        self.sprite_needs = WrappedLabel()
        self.sprite_needs.setToolTip(
            "What this sprite needs placed beside it, read off its code, and"
            " whether the level has it: the canvas links it while the sprite is"
            " selected."
        )
        #: What the sprite does that its bytes do not say, worked out from
        #: the level (:mod:`shiny_egg.sprite_facts`).
        self.sprite_facts = WrappedLabel()
        self.show_in_strings = QPushButton("Show in Strings")
        self.show_in_strings.setToolTip(
            "Open Project > Strings on the message this Message Box shows."
        )
        self.show_in_strings.clicked.connect(self._show_in_strings)
        #: The messages as last read, and the bytes they were read from.
        self._messages: tuple[tuple[bytes, bytes], Messages] | None = None
        #: The message slot Show in Strings shows.
        self._strings_slot: int | None = None
        self.sprite_properties = QPushButton("Sprite Properties...")
        self.sprite_properties.setToolTip(
            "Open Project > Sprite Properties on this sprite's ID: what every"
            " sprite of it does as it appears, in every level."
        )
        self.sprite_properties.clicked.connect(self._show_sprite_properties)
        #: The sprite ID Sprite Properties shows.
        self._sprite_id = 0
        self.sprite.setLayout(
            _column(
                form,
                self.sprite_facts,
                self.show_in_strings,
                self.sprite_properties,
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
        top = _form()
        top.addRow("Screen", self.exit_screen)
        top.addRow("Kind", self.exit_kind)

        self.warp = QWidget()
        self.destination_box = self._box(
            "The level the warp leads to.",
            self._destination_changed,
            lambda: HexBox(LEVEL_DIGITS),
        )
        self.destination_name = WrappedLabel()
        self.landing_x = self._box(
            "Across, in cells, where the player lands.", self._landing_changed
        )
        self.landing_y = self._box(
            "Down, in cells, the top of the two the player lands in.",
            self._landing_changed,
        )
        self.arrival = NarrowCombo()
        self.arrival.setToolTip("How the player arrives.")
        self.arrival.activated.connect(lambda _row: self._arrival_changed())
        self.go_to_destination = QPushButton("Go to Destination")
        self.go_to_destination.setToolTip(
            "Open the level the warp leads to, at the cell it lands on;"
            " a double-click on its label does the same."
        )
        self.go_to_destination.clicked.connect(self._go_to_destination)
        form = _form()
        for text, field in (
            ("Destination", self.destination_box),
            ("", self.destination_name),
            ("X", _pair(self.landing_x, self.landing_y)),
            ("Arrival", self.arrival),
        ):
            form.addRow(text, field)
        self.warp.setLayout(_column(form, self.go_to_destination))

        self.battle = QWidget()
        self.battle_box = NarrowCombo()
        for battle in MINI_BATTLES:
            self.battle_box.addItem(battle_name(battle), battle)
        self.battle_box.setToolTip("Which mini-battle the exit plays.")
        self.battle_box.activated.connect(lambda _row: self._battle_changed())
        self.return_level = self._box(
            "The level the player returns to.",
            self._return_changed,
            lambda: HexBox(LEVEL_DIGITS),
        )
        self.return_name = WrappedLabel()
        self.return_x = self._box(
            "Across, in cells, where the player returns.", self._return_changed
        )
        self.return_y = self._box(
            "Down, in cells, the top of the two the player returns in.",
            self._return_changed,
        )
        form = _form()
        for text, field in (
            ("Mini-battle", self.battle_box),
            ("Return Level", self.return_level),
            ("", self.return_name),
            ("Return X", _pair(self.return_x, self.return_y)),
        ):
            form.addRow(text, field)
        self.battle.setLayout(form)
        self.exit.setLayout(_column(top, self.warp, self.battle))

    def _build_arrival(self) -> None:
        """The fields of one arrival marker: where its warp is, read-only,
        and where and how it lands, which edit that warp."""
        self.arrival_page = QWidget()
        self.source_name = WrappedLabel()
        self.source_name.setToolTip("The level the warp is in.")
        self.source_screen = WrappedLabel()
        self.source_screen.setToolTip("The screen of that level the warp's exit is on.")
        self.arrival_x = self._box(
            "Across, in cells, where the player lands: an edit of the warp, in"
            " its own level.",
            self._arrival_moved,
        )
        self.arrival_y = self._box(
            "Down, in cells, the top of the two the player lands in: an edit of"
            " the warp, in its own level.",
            self._arrival_moved,
        )
        self.arrival_state = NarrowCombo()
        self.arrival_state.setToolTip(
            "How the player arrives: an edit of the warp, in its own level."
        )
        self.arrival_state.activated.connect(lambda _row: self._arrival_state_changed())
        self.go_to_source = QPushButton("Go to Source")
        self.go_to_source.setToolTip(
            "Open the level the warp is in, with its exit selected; a"
            " double-click on the marker does the same."
        )
        self.go_to_source.clicked.connect(self._go_to_source)
        form = _form()
        for text, field in (
            ("From Level", self.source_name),
            ("From Screen", self.source_screen),
            ("X", _pair(self.arrival_x, self.arrival_y)),
            ("Arrival", self.arrival_state),
        ):
            form.addRow(text, field)
        self.arrival_page.setLayout(_column(form, self.go_to_source))

    def _build_landmark(self) -> None:
        """The fields of one landmark: its slot, kind and level, read-only,
        and its cell and a checkpoint's arrival, which edit its record."""
        self.landmark_page = QWidget()
        self.landmark_stage = WrappedLabel()
        self.landmark_stage.setToolTip("The world map's slot.")
        self.landmark_kind = WrappedLabel()
        self.landmark_kind.setToolTip(
            "The slot's entrance, or one of its checkpoint pages."
        )
        self.landmark_level = WrappedLabel()
        self.landmark_level.setToolTip("The level it puts the player into.")
        self.landmark_x = self._box(
            "Across, in cells, where the player enters: an edit of the world"
            " map's record.",
            self._landmark_moved,
        )
        self.landmark_y = self._box(
            "Down, in cells, the top of the two the player enters in: an edit"
            " of the world map's record.",
            self._landmark_moved,
        )
        # Its tooltip is the landmark's kind's (_show_landmark).
        self.landmark_state = NarrowCombo()
        self.landmark_state.activated.connect(
            lambda _row: self._landmark_state_changed()
        )
        self.show_in_world_map = QPushButton("Show in World Map")
        self.show_in_world_map.setToolTip(
            "Open Project > World Map on the slot; a double-click on the"
            " marker does the same."
        )
        self.show_in_world_map.clicked.connect(self._show_in_world_map)
        form = _form()
        for text, field in (
            ("Stage", self.landmark_stage),
            ("Kind", self.landmark_kind),
            ("Level", self.landmark_level),
            ("X", _pair(self.landmark_x, self.landmark_y)),
            ("Arrival", self.landmark_state),
        ):
            form.addRow(text, field)
        self.landmark_page.setLayout(_column(form, self.show_in_world_map))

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

    def _box(
        self,
        tip: str,
        commit: Callable[[], None],
        kind: Callable[[], QSpinBox] = QSpinBox,
    ) -> QSpinBox:
        box = kind()
        # A value is committed on Enter, on leaving the box and on a step,
        # not per key typed.
        box.setKeyboardTracking(False)
        box.setToolTip(tip)
        box.valueChanged.connect(lambda _value: commit())
        return box

    # -- showing -------------------------------------------------------------

    def _follow(self) -> None:
        """Show the current tab's selection as its document has it."""
        editor = self._editors.editor
        document = None if editor is None else editor.document
        held = () if document is None else editor.held()
        exit_uid = None if document is None else editor.selected_exit
        warp = None if document is None else editor.selected_arrival
        mark = None if document is None else editor.selected_landmark
        self.exit.setVisible(exit_uid is not None)
        self.arrival_page.setVisible(warp is not None)
        self.landmark_page.setVisible(mark is not None)
        if exit_uid is not None or warp is not None or mark is not None:
            for part in (self.nothing, self.several, self.one, self.sprite):
                part.hide()
            if mark is not None:
                self._show_landmark(mark)
            elif warp is None:
                self._show_exit(document.exit(exit_uid))
            else:
                self._show_arrival(warp)
            return
        one_sprite = len(held) == 1 and isinstance(held[0], LevelSprite)
        self.nothing.setVisible(not held)
        self.several.setVisible(len(held) > 1)
        self.one.setVisible(len(held) == 1 and not one_sprite)
        self.sprite.setVisible(one_sprite)
        if len(held) > 1:
            self._show_several(held)
        elif one_sprite:
            (uid,) = editor.selection
            self._show_sprite(document, uid)
        elif held:
            (uid,) = editor.selection
            self._show_one(document, uid)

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

    def _show_sprite(self, document: Level, uid: int) -> None:
        sprite = document.sprite(uid)
        info = sprite_catalog.info(sprite.id)
        self.sprite_name.setText(info.name)
        kind = info.kind.value.capitalize()
        editor = self._editors.editor
        self.sprite_kind.setText(f"{kind}, {HIDDEN}" if editor.hidden(uid) else kind)
        self.sprite_description.setText(info.description)
        self._sprite_id = sprite.id
        self.sprite_properties.setVisible(sprite.id < sprite_catalog.SPECIAL)
        self._set(self.sprite_id_box, sprite.id, 0, sprite_catalog.offered()[-1])
        _show_family(
            self.sprite_form, self.sprite_family, sprite_families.family(sprite)
        )
        self._set(self.sprite_x_box, sprite.x, 0, CELLS_WIDE - 1)
        self._set(self.sprite_y_box, sprite.y, 0, CELLS_TALL - 1)
        self.sprite_index.setText(str(document.index(uid)))
        self.sprite_raw.setText(sprite.record().hex(" ").upper())
        found = variant(sprite)
        self.sprite_variant.setText("" if found is None else found.described())
        self.sprite_form.setRowVisible(self.sprite_variant, found is not None)
        count = sprite_caps.caps(document).get(sprite.id)
        does = sprite_spawns.said(sprite.id)
        self.sprite_does.setText(does)
        self.sprite_form.setRowVisible(self.sprite_does, bool(does))
        self.sprite_cap.setText("" if count is None else count.line)
        self.sprite_form.setRowVisible(self.sprite_cap, count is not None)
        self._show_facts(document, sprite)
        behaviour = "\n".join(mark.words for mark in editor.behaviour(sprite))
        self.sprite_behaviour.setText(behaviour)
        self.sprite_behaviour.setVisible(bool(behaviour))
        needs = "\n".join(need.line for need in editor.needs(uid))
        self.sprite_needs.setText(needs)
        self.sprite_needs.setVisible(bool(needs))

    def _show_facts(self, document: Level, sprite: LevelSprite) -> None:
        """A Message Box's messages, with Show in Strings on the first, or
        what a Chomp Rock does in this level's stages."""
        words, slot = "", None
        if sprite.id == MESSAGE_BOX:
            shown = hints(sprite, document.level, self._editors.stage_map)
            messages = self._read_messages()
            words = hint_words(shown, messages)
            # The first stage's, where it shows a message.
            if shown and messages.text.shows(shown[0].slot) is not None:
                slot = shown[0].slot
        elif sprite.id == CHOMP_ROCK:
            words = chomp_rock(
                document.level, self._editors.stage_map, document.field(ITEM_MEMORY)
            )
        self.sprite_facts.setText(words)
        self.sprite_facts.setVisible(bool(words))
        self._strings_slot = slot
        self.show_in_strings.setVisible(slot is not None)

    def _read_messages(self) -> Messages:
        """The messages as the workspace has them, read again only when the
        files they are read from changed."""
        read = self._editors.workspace.read_file
        sources = read(FONT_TABLE), read(TEXT_DOCUMENT)
        if self._messages is None or self._messages[0] != sources:
            self._messages = sources, Messages.read(read)
        return self._messages[1]

    def _show_in_strings(self) -> None:
        self.strings_asked.emit(self._strings_slot)

    def _show_sprite_properties(self) -> None:
        self.sprite_properties_asked.emit(self._sprite_id)

    def _show_exit(self, item: ScreenExit) -> None:
        names = self._editors.editor.names
        self.exit_screen.setText(f"${item.screen:02X}")
        self.exit_kind.setCurrentIndex(1 if item.is_battle else 0)
        self.warp.setVisible(not item.is_battle)
        self.battle.setVisible(item.is_battle)
        x, y = item.landing
        if item.is_battle:
            self.battle_box.setCurrentIndex(self.battle_box.findData(item.battle_id))
            level = item.return_level
            # A return level past the levels is shown as it is.
            self._set(self.return_level, level, 0, max(WARP_LEVELS[-1], level))
            self.return_name.setText(names.short(level))
            self._set(self.return_x, x, 0, EXIT_CELL)
            self._set(self.return_y, y, 0, EXIT_CELL)
            return
        self._set(self.destination_box, item.destination, 0, WARP_LEVELS[-1])
        self.destination_name.setText(names.short(item.destination))
        self._set(self.landing_x, x, 0, EXIT_CELL)
        self._set(self.landing_y, y, 0, EXIT_CELL)
        _fill_arrivals(self.arrival, item.arrival)

    def _show_arrival(self, warp: Warp) -> None:
        item = warp.exit
        self.source_name.setText(self._editors.editor.names.short(warp.source))
        self.source_screen.setText(f"${item.screen:02X}")
        x, y = item.landing
        self._set(self.arrival_x, x, 0, EXIT_CELL)
        self._set(self.arrival_y, y, 0, EXIT_CELL)
        _fill_arrivals(self.arrival_state, item.arrival)

    def _show_landmark(self, mark: Landmark) -> None:
        self.landmark_stage.setText(mark.stage)
        self.landmark_kind.setText(mark.kind)
        self.landmark_level.setText(self._editors.editor.names.short(mark.level))
        self._set(self.landmark_x, mark.x, 0, CELL_MAX)
        self._set(self.landmark_y, mark.y, 0, CELL_MAX)
        self.landmark_state.setEnabled(not mark.is_entrance or mark.arrival_set)
        if mark.is_entrance:
            _fill_map_arrivals(self.landmark_state, mark.map_arrival)
            self.landmark_state.setToolTip(
                "How the player arrives when the level is entered from the"
                " world map, for every entrance into it: an Advanced level"
                " setting."
                if mark.arrival_set
                else "How the player arrives from the world map can be chosen"
                f" with {ADVANCED_LEVEL_SETTINGS.name} on, in Project > Features."
            )
        else:
            _fill_arrivals(self.landmark_state, mark.state)
            self.landmark_state.setToolTip(
                "How the player arrives at the checkpoint: an edit of the"
                " world map's record."
            )

    def _show_one(self, document: Level, uid: int) -> None:
        item = document.object(uid)
        info = catalog.info(item.extended, item.id)
        self.name.setText(info.name)
        self.category.setText(info.category.capitalize())
        self.description.setText(info.description)
        self.type.setText("Extended" if item.extended else "Standard")
        self.id.setText(f"${item.id:02X}")
        _show_family(self.object_form, self.object_family, object_families.family(item))
        self._set(self.x_box, item.x, 0, CELLS_WIDE - 1)
        # A record off the grid shows the row it names.
        self._set(self.y_box, item.y, 0, max(CELLS_TALL - 1, item.y))
        unsigned = document.unsigned_widths
        self._set_size(self.width_box, "width", "right", "left", item.width, unsigned)
        self._set_size(self.height_box, "height", "down", "up", item.height, False)
        self.object_form.setRowVisible(self.tile_box, item.word is not None)
        if item.word is not None:
            self._set(self.tile_box, item.word, 0, 0xFFFF)
        self.object_form.setRowVisible(self.pattern, item.pattern is not None)
        self.pattern.setText("" if item.pattern is None else str(item.pattern))
        self._set(self.index_box, document.index(uid), 0, len(document.placed) - 1)
        self.raw.setText(item.record(unsigned).hex(" ").upper())
        summary = self._editors.editor.collision(uid)
        self.object_collision.setText("" if summary is None else summary.words())
        self.object_collision.setVisible(summary is not None)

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
            self._set(box, 0, 0, 0)
            box.setToolTip(f"This object's record carries no {name}.")
        elif unsigned:
            self._set(box, size, *size_range(unsigned=True))
            box.setToolTip(
                f"The {name} in cells, {onward} from the object's cell. Under BG1"
                " tileset 2 a width does not turn."
            )
        else:
            self._set(box, size, *size_range())
            box.setToolTip(
                f"The {name} in cells: 1 and up reach {onward} from the object's"
                f" cell, -2 and down reach {back}."
            )

    @staticmethod
    def _set(box: QSpinBox, value: int, lowest: int, highest: int) -> None:
        """Show ``value`` without committing it, and leave a box being typed
        in alone while its value stands."""
        box.blockSignals(True)
        if (box.minimum(), box.maximum()) != (lowest, highest):
            box.setRange(lowest, highest)
        if box.value() != value:
            box.setValue(value)
        box.blockSignals(False)

    # -- editing -------------------------------------------------------------

    def _moved(self, x_box: QSpinBox, y_box: QSpinBox) -> None:
        """Move the one record held to the cell the two boxes name."""
        editor = self._editors.editor
        (item,) = editor.held()
        editor.move(x_box.value() - item.x, y_box.value() - item.y)
        self._follow()

    def _resized(self) -> None:
        editor = self._editors.editor
        item = editor.held()[0]
        editor.resize(
            _pull(item.width, self.width_box.value()),
            _pull(item.height, self.height_box.value()),
        )
        self._follow()

    def _retiled(self) -> None:
        self._editors.editor.retile(self.tile_box.value())
        self._follow()

    def _sprite_changed(self) -> None:
        editor = self._editors.editor
        (sprite,) = editor.held()
        editor.replace_sprite(replace(sprite, id=self.sprite_id_box.value()))
        self._follow()

    def _sprite_family_changed(self) -> None:
        """Rewrite the sprite's ID to the member chosen."""
        editor = self._editors.editor
        (sprite,) = editor.held()
        index = self.sprite_family.currentIndex()
        editor.replace_sprite(sprite_families.switched(sprite, index))
        self._follow()

    def _object_family_changed(self) -> None:
        """Rewrite the object's ID to the member chosen."""
        editor = self._editors.editor
        (item,) = editor.held()
        index = self.object_family.currentIndex()
        editor.change_object(object_families.switched(item, index))
        self._follow()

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
