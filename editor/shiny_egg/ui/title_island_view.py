"""The title island's objects in Project > Title Screen: the flat island
with each record of the shown world's state drawn on it, the world's
fields, the list's table and the selected record's fields.

:class:`IslandEditor` holds the editing and hands two parts to the window
to lay out: :attr:`IslandEditor.area`, the island's canvas under its row
of controls, its zoom among them, and :attr:`IslandEditor.side`, the
Island tab's page: the world's section, the objects' table headed by
whose list it is, and the selected object's section. The window reads
the tables and draws the pictures; it gives them here
(:meth:`IslandEditor.show_island`) and makes each edit this asks for
(:attr:`IslandEditor.edit`) as one step.
Selection, drag and nudge are the World Map's: a click selects, a drag
moves, one step on release and nothing on Escape, and the arrows nudge,
Shift eight. Where records stack, a click takes the one under the selected
and a drag the selected, as on a level's canvas.

A :class:`Layer` (the walk's, :mod:`shiny_egg.ui.title_walk_view`) can lie
over the objects while it is on: its marks are drawn over theirs, it has
the first refusal of each click, drag, hover and key, and its selection and
the objects' exclude each other.

``docs/editor/title-screen.md`` "The window" is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QObject, QPoint, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QIcon,
    QImage,
    QKeyEvent,
    QPainter,
    QPixmap,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import title_island as island
from shiny_egg.marks import boxed, next_in_stack
from shiny_egg.title_tables import Texts
from shiny_egg.ui.canvas import ZOOM_STEPS, CanvasView, Label, Mark, ants
from shiny_egg.ui.file_list import file_table, selected_row, show_rows, show_selected
from shiny_egg.ui.keys import arrow_step
from shiny_egg.ui.messages import headed_section, note, push_button, section
from shiny_egg.ui.panel_rows import WrappedLabel, pair
from shiny_egg.ui.picture_view import ZoomBox
from shiny_egg.ui.render import black_image
from shiny_egg.ui.searchable_combo import StillSpinBox
from shiny_egg.ui.walk_marks import cased, point_marks
from yi_tools.features import ADVANCED_TITLE_SCREEN_SETTINGS

type Make = Callable[[Callable[[Path], bytes]], Texts]

#: Room around the map for the pictures that rise above it: left and right,
#: and above.
SIDE = 32
ABOVE = 96
BELOW = 16
CANVAS = (island.MAP_SIDE + 2 * SIDE, island.MAP_SIDE + ABOVE + BELOW)
#: A record's point mark: pixels each side.
POINT = 2
#: How near a point a click picks it.
REACH = 4
#: The per-world records' outlines.
YOSHI_COLOR = QColor(0x50, 0xF0, 0x50)
FLAG_COLOR = QColor(0xFF, 0xD0, 0x40)
CASTLE_COLOR = QColor(0xFF, 0x70, 0x70)
#: The table's columns.
COLUMNS = ("#", "Type", "X", "Y", "Height", "Slot")
#: The Version picker's entries, by whether the world shows the night island.
VERSION_NAMES = ("Day", "Night")
#: The objects' section's header and its note, by whether the world shows
#: the night island.
OBJECTS_TITLES = ("Day island's objects", "Night island's objects")
OBJECTS_NOTES = tuple(
    f"Every world whose title shows the {name} island shares this list."
    for name in ("day", "night")
)
#: The rows the table shows at its least.
TABLE_ROWS = 6
ICON = 24
SIGNED = (-128, 127)


@dataclass(frozen=True)
class Drawn:
    """A record as the canvas draws it: its index, the record as shown, its
    point on the canvas and the box its picture covers (``None`` for
    nothing drawn)."""

    index: int
    record: island.Record
    point: tuple[int, int]
    box: tuple[int, int, int, int] | None


class Raised(Protocol):
    """A point on the island raised by a height: a record, or a walk's."""

    x: int
    y: int
    height: int


def canvas_point(record: Raised) -> tuple[int, int]:
    """Where ``record``'s point is on the canvas: its map point raised by
    its height."""
    x, y = island.map_point(record.x, record.y)
    return SIDE + round(x), ABOVE + round(y) - record.height


def record_at(point: tuple[int, int], height: int) -> tuple[int, int]:
    """The record x, y whose canvas point at ``height`` is ``point``."""
    return island.record_point(point[0] - SIDE, point[1] - ABOVE + height)


class Layer(Protocol):
    """Marks and gestures over the objects', which take a gesture first
    while :attr:`on`. Each gesture method answers whether it took it; a
    selection made here drops the objects', and :meth:`drop_selection` is
    called as the objects' takes one."""

    on: bool
    dragging: bool

    def marks(self) -> tuple[list[Mark], list[Label]]: ...

    def clicked(self, pixel: tuple[int, int]) -> bool: ...

    def drag_begun(self, pixel: tuple[int, int]) -> bool: ...

    def drag_moved(self, pixel: tuple[int, int]) -> None: ...

    def drag_ended(self, pixel: tuple[int, int]) -> None: ...

    def hovered(self, pixel: tuple[int, int] | None) -> bool: ...

    def key(self, event: QKeyEvent) -> bool: ...

    def drop_selection(self) -> None: ...

    def selected_line(self) -> str:
        """What the line says of the layer's selection; empty for none."""
        ...


class IslandEditor(QObject):
    """The island's editing. :attr:`edit` asks the window for a step: the
    edit, as a function of the files, and its label.

    An object and no widget: a widget parented to the window outside its
    layouts would lie over the window's corner and take its clicks."""

    #: The window applies the edit and shows the result before ``emit``
    #: returns: :meth:`add_object` reads the list after it.
    edit = Signal(object, str)
    #: The line under the island has something to say.
    said = Signal(str)
    #: The island was drawn again: its records, or one dragged, moved.
    redrawn = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.world = 1
        self.found: island.TitleIsland | None = None
        #: Each type's picture and its point, by type; empty before they are
        #: drawn.
        self.pictures: dict[int, tuple[QImage, tuple[int, int]]] = {}
        self.map_image: QImage | None = None
        self.selected: int | None = None
        #: Whether Advanced title screen settings is on, which lets each world
        #: pick its version.
        self.versions_on = False
        self._drawn: list[Drawn] = []
        self._drag: tuple[int, tuple[int, int]] | None = None
        self._grab = (0, 0)
        self._hover: int | None = None
        self._filling = False
        #: The layer over the objects, if any.
        self.layer: Layer | None = None

        self.area = QWidget()
        column = QVBoxLayout(self.area)
        column.setContentsMargins(0, 0, 0, 0)
        #: The row over the canvas, which the screen's header row is as tall as.
        self.controls = controls = QHBoxLayout()
        self.add_button = push_button(
            "A&dd Object",
            self.add_object,
            (
                "Add an object, last in the world's list.\n"
                "• With one selected: a copy of it\n"
                "• With none selected: type 1, at the center"
            ),
        )
        controls.addWidget(self.add_button)
        self.delete_button = push_button(
            "Delete Object",
            self.delete_object,
            (
                "Delete the selected object (Delete).\n"
                "The first 16 objects and the worlds' castles cannot be deleted."
            ),
        )
        controls.addWidget(self.delete_button)
        self.zoom = ZoomBox(ZOOM_STEPS)
        controls.addWidget(self.zoom)
        controls.addStretch(1)
        self.cleared_box = QCheckBox("6-8 &Cleared")
        self.cleared_box.toggled.connect(self._draw)
        controls.addWidget(self.cleared_box)
        column.addLayout(controls)
        self.view = CanvasView(64)
        self.canvas = self.view.canvas
        self.canvas.set_picture(black_image(*CANVAS), QColor(Qt.GlobalColor.black))
        column.addWidget(self.view, 1)
        self.canvas.clicked.connect(self._clicked)
        self.canvas.drag_begun.connect(self._drag_begun)
        self.canvas.drag_moved.connect(self._drag_moved)
        self.canvas.drag_ended.connect(self._drag_ended)
        self.canvas.hovered.connect(self._hovered)
        self.view.installEventFilter(self)
        self.zoom.set_zoom(self.canvas.zoom)
        self.zoom.drive(self.view)

        self.side = QWidget()
        side = QVBoxLayout(self.side)
        self.world_header, world = headed_section(side, "World 1")
        self.version_box = QComboBox()
        self.version_box.addItems(VERSION_NAMES)
        self.version_box.activated.connect(self._version_chosen)
        world.addRow("Version", self.version_box)
        self.angle_box = StillSpinBox(0xFF, "The angle the island starts at.")
        self.angle_box.valueChanged.connect(self._angle_typed)
        world.addRow("Start angle", self.angle_box)
        self.yoshi_x = signed_box("Yoshi's X on the island.")
        self.yoshi_y = signed_box("Yoshi's Y on the island.")
        for box in (self.yoshi_x, self.yoshi_y):
            box.valueChanged.connect(lambda _v: self._yoshi_typed())
        world.addRow("Yoshi", pair(self.yoshi_x, self.yoshi_y))
        self.flag_x = signed_box("The world flag's X, once the world is cleared.")
        self.flag_y = signed_box("The world flag's Y, once the world is cleared.")
        for box in (self.flag_x, self.flag_y):
            box.valueChanged.connect(lambda _v: self._flag_typed())
        world.addRow("Flag", pair(self.flag_x, self.flag_y))
        self.castle_label = WrappedLabel()
        self.castle_label.setToolTip(
            "The castle, hidden on the later worlds' titles once this world is cleared."
        )
        self.use_button = push_button(
            "&Use Selected", self.use_selected, ("Make the selected object the castle.")
        )
        castle = QHBoxLayout()
        castle.addWidget(self.castle_label, 1)
        castle.addWidget(self.use_button)
        world.addRow("Castle", castle)

        self.objects_header, _ = headed_section(side, OBJECTS_TITLES[False])
        self.objects_note = note(OBJECTS_NOTES[False])
        side.addWidget(self.objects_note)
        self.model = QStandardItemModel(0, len(COLUMNS))
        self.model.setHorizontalHeaderLabels(COLUMNS)
        # Type takes what the other columns leave.
        self.table = file_table(
            self.model,
            COLUMNS.index("Type"),
            {},
            QAbstractItemView.SelectionMode.SingleSelection,
        )
        self.table.setIconSize(self.table.iconSize().expandedTo(_size(ICON)))
        # A row is as tall as the type's picture.
        rows = self.table.verticalHeader()
        rows.setDefaultSectionSize(max(rows.defaultSectionSize(), ICON + 2))
        show_rows(self.table, TABLE_ROWS)
        self.table.selectionModel().selectionChanged.connect(self._row_selected)
        side.addWidget(self.table, 1)

        selected = section(side, "Selected object")
        self.type_box = QComboBox()
        self.type_box.setToolTip("What the object draws. Type 0 draws nothing.")
        self.type_box.activated.connect(lambda _at: self._record_typed())
        self.x_box = signed_box("The object's X on the island. Higher is farther east.")
        self.y_box = signed_box(
            "The object's Y on the island. Higher is farther north."
        )
        self.height_box = signed_box("How far above the island the object is drawn.")
        self.x_box.valueChanged.connect(lambda _v: self._point_typed())
        self.y_box.valueChanged.connect(lambda _v: self._point_typed())
        self.height_box.valueChanged.connect(lambda _v: self._record_typed())
        selected.addRow("Type", self.type_box)
        selected.addRow("Position", pair(self.x_box, self.y_box))
        selected.addRow("Height", self.height_box)
        self._fill()

    # -- what is shown ---------------------------------------------------------

    def show_island(
        self,
        world: int,
        found: island.TitleIsland | None,
        map_image: QImage | None,
        pictures: dict[int, tuple[QImage, tuple[int, int]]],
    ) -> None:
        """Show world ``world`` of ``found`` over ``map_image`` with each
        type's picture: the selection kept where the record is there."""
        self.world = world
        self.found = found
        self.map_image = map_image
        if pictures is not self.pictures:
            self.pictures = pictures
            self._fill_types()
        if found is not None and self.selected is not None:
            if self.selected >= len(found.records(world)):
                self.selected = None
        self._fill()
        self._draw()
        if self.selected is not None:
            self._show_line()

    @property
    def final_cleared(self) -> bool:
        """World 6 is shown with 6-8 cleared."""
        return self.world == island.FINAL_WORLD and self.cleared_box.isChecked()

    def placed(self) -> tuple[island.Placed, ...]:
        """The shown world's records as drawn: a record being dragged where
        it is dragged to."""
        placed = island.shown(self.found, self.world, self.final_cleared)
        if self._drag is None:
            return placed
        index, (x, y) = self._drag
        return tuple(
            replace(one, record=replace(one.record, x=x, y=y))
            if one.index == index
            else one
            for one in placed
        )

    def _draw(self) -> None:
        """The island's picture with every drawn record on it, back to
        front, and the marks."""
        if self.found is None or self.map_image is None:
            return
        image = QImage(*CANVAS, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.black)
        painter = QPainter(image)
        painter.drawImage(SIDE, ABOVE, self.map_image)
        drawn = []
        for one in sorted(
            self.placed(),
            key=lambda one: (
                island.map_point(one.record.x, one.record.y)[1],
                one.index,
            ),
        ):
            record = one.record
            point = canvas_point(record)
            box = None
            if record.type and record.type in self.pictures:
                picture, (ax, ay) = self.pictures[record.type]
                left, top = point[0] - ax, point[1] - ay
                painter.drawImage(left, top, picture)
                box = (left, top, picture.width(), picture.height())
            drawn.append(Drawn(one.index, record, point, box))
        painter.end()
        self._drawn = drawn
        self.canvas.set_picture(image, QColor(Qt.GlobalColor.black))
        self.draw_marks()
        self.redrawn.emit()

    def _special(self) -> dict[int, tuple[str, QColor]]:
        """The world's own records, by index: Yoshi, its flag, its castle."""
        return {
            island.YOSHI: ("Yoshi", YOSHI_COLOR),
            island.flag(self.world): ("Flag", FLAG_COLOR),
            self.found.castle(self.world): ("Castle", CASTLE_COLOR),
        }

    def draw_marks(self) -> None:
        marks: list[Mark] = []
        labels: list[Label] = []
        special = self._special()
        for one in self._drawn:
            selected = one.index == self.selected
            if one.box is not None:
                edges = boxed(one.box)
                if selected:
                    marks += cased(ants(edges))
                elif one.index in special:
                    marks.append(Mark(edges, special[one.index][1], cased=True))
            else:
                marks += point_marks(one.point, POINT, selected)
            if one.index in special:
                text, _ = special[one.index]
                corner = (
                    one.box[:2]
                    if one.box
                    else (one.point[0] - POINT, one.point[1] - POINT)
                )
                labels.append(Label((corner[0], corner[1] - 1), text, key=text))
        layer = self._layer()
        if layer is not None:
            above, named = layer.marks()
            marks += above
            labels += named
        self.canvas.set_outlines(marks, labels)

    # -- the table and the fields ------------------------------------------------

    def _fill_types(self) -> None:
        box = self.type_box
        box.clear()
        box.addItem("$00: none", 0)
        for kind in range(1, island.TYPES + 1):
            icon = self._icon(kind)
            box.addItem(icon, f"${kind:02X}", kind)

    def _icon(self, kind: int) -> QIcon:
        if kind not in self.pictures:
            return QIcon()
        picture = self.pictures[kind][0]
        pixmap = QPixmap(_size(ICON))
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        scaled = picture.scaled(_size(ICON), Qt.AspectRatioMode.KeepAspectRatio)
        painter.drawImage((ICON - scaled.width()) // 2, ICON - scaled.height(), scaled)
        painter.end()
        return QIcon(pixmap)

    def _fill(self) -> None:
        """The table, the fields and the band from the files."""
        self._filling = True
        try:
            self._fill_table()
            self._fill_fields()
            self._fill_world()
        finally:
            self._filling = False

    def _fill_table(self) -> None:
        model = self.model
        found = self.found
        records = () if found is None else self._listed()
        slots = () if found is None else found.slot_list(self.world)
        model.removeRows(0, model.rowCount())
        for index, record in enumerate(records):
            row = [
                QStandardItem(str(index)),
                QStandardItem(f"${record.type:02X}"),
                QStandardItem(str(record.x)),
                QStandardItem(str(record.y)),
                QStandardItem(str(record.height)),
                QStandardItem(self._slot_text(index, slots)),
            ]
            row[1].setIcon(self._icon(record.type))
            model.appendRow(row)
        show_selected(self.table, self.selected)

    def _slot_text(self, index: int, slots: Sequence[island.Slot]) -> str:
        """The Slot column's text: a world's flag by name, since the list
        holds its place alone and the load gives a cleared world's its type
        and its wave; else the slot's behavior, and nothing past the slots."""
        if 1 <= index <= island.WORLDS:
            return f"World {index}'s flag"
        return slots[index].name if index < len(slots) else ""

    def _fill_fields(self) -> None:
        record = self._record()
        for box in (self.type_box, self.x_box, self.y_box, self.height_box):
            box.setEnabled(record is not None)
        if record is None:
            return
        self.type_box.setCurrentIndex(record.type)
        self.x_box.show_value(record.x)
        self.y_box.show_value(record.y)
        self.height_box.show_value(record.height)

    def _fill_world(self) -> None:
        world = self.world
        self.world_header.set_title(f"World {world}")
        found = self.found
        night = found is not None and found.final(world)
        self.objects_header.set_title(OBJECTS_TITLES[night])
        self.objects_note.setText(OBJECTS_NOTES[night])
        for box in (
            self.angle_box,
            self.yoshi_x,
            self.yoshi_y,
            self.flag_x,
            self.flag_y,
        ):
            box.setEnabled(found is not None)
        self.use_button.setEnabled(found is not None and bool(self.selected))
        self.add_button.setEnabled(found is not None)
        self.delete_button.setEnabled(found is not None and self.selected is not None)
        self.cleared_box.setEnabled(world == island.FINAL_WORLD)
        self.cleared_box.setToolTip(
            "Show World 6 once 6-8 is cleared: its castle hidden, its flag waving."
            if world == island.FINAL_WORLD
            else "Only World 6's title shows 6-8 cleared."
        )
        self.version_box.setEnabled(found is not None and self.versions_on)
        self.version_box.setToolTip(
            "Whether the world's title shows the day island or the night one."
            if self.versions_on
            else (
                f"Turn on {ADVANCED_TITLE_SCREEN_SETTINGS.name} in Project > "
                "Features to choose the version."
            )
        )
        if found is None:
            return
        row = world - 1
        self.angle_box.show_value(found.angles[row])
        self.yoshi_x.show_value(found.yoshis[row][0])
        self.yoshi_y.show_value(found.yoshis[row][1])
        flag = found.records(world)[island.flag(world)]
        self.flag_x.show_value(flag.x)
        self.flag_y.show_value(flag.y)
        castle = found.castle(world)
        records = found.records(world)
        self.castle_label.setText(
            f"Object {castle}, type ${records[castle].type:02X}"
            if castle < len(records)
            else f"Object {castle}, past this version's list"
        )
        self.version_box.setCurrentIndex(int(found.final(world)))
        shown = (
            "World 6's title" if world == island.FINAL_WORLD else "the worlds after it"
        )
        self.flag_x.setToolTip(
            f"The X of World {world}'s flag on {shown}, once it is cleared."
        )

    def _record(self) -> island.Record | None:
        if self.found is None or self.selected is None:
            return None
        return self._listed()[self.selected]

    def _listed(self) -> tuple[island.Record, ...]:
        """The world's list as the table and the fields show it: Yoshi where
        the world stands him, at height 0, which the load writes over his
        record's own."""
        records = self.found.records(self.world)
        return (self.found.yoshi(self.world), *records[1:])

    # -- selecting ---------------------------------------------------------------

    def select(self, index: int | None) -> None:
        """Select record ``index``, or nothing."""
        if index is not None and self.layer is not None:
            self.layer.drop_selection()
        self.selected = index
        self._fill()
        self.draw_marks()
        self._show_line()

    def _row_selected(self) -> None:
        if self._filling:
            return
        self.select(selected_row(self.table))

    def _stack(self, pixel: tuple[int, int]) -> list[int]:
        """Every record under ``pixel``, the one on top first: the points
        marked within reach, which are drawn over the pictures, then the
        pictures front to back."""
        x, y = pixel
        pictures = [
            one.index
            for one in reversed(self._drawn)
            if one.box is not None
            and one.box[0] <= x < one.box[0] + one.box[2]
            and one.box[1] <= y < one.box[1] + one.box[3]
        ]
        points = [
            one.index
            for one in reversed(self._drawn)
            if one.box is None
            and abs(one.point[0] - x) <= REACH
            and abs(one.point[1] - y) <= REACH
        ]
        return points + pictures

    def _taken_at(self, pixel: tuple[int, int]) -> int | None:
        """The record a click at ``pixel`` selects: the one under the
        selected, around to the top (:func:`~shiny_egg.marks.next_in_stack`)."""
        stack = self._stack(pixel)
        return next_in_stack(stack, {self.selected}) if stack else None

    def _layer(self) -> Layer | None:
        """The layer, while it is on."""
        return self.layer if self.layer is not None and self.layer.on else None

    def _clicked(self, pixel: QPoint, _modifiers: Qt.KeyboardModifier) -> None:
        if self.found is None:
            return
        at = (pixel.x(), pixel.y())
        layer = self._layer()
        if layer is None or not layer.clicked(at):
            self.select(self._taken_at(at))
        self.view.setFocus()

    def _drag_begun(self, pixel: QPoint, _modifiers: Qt.KeyboardModifier) -> None:
        if self.found is None:
            return
        self._drag = None
        layer = self._layer()
        if layer is not None and layer.drag_begun((pixel.x(), pixel.y())):
            self.view.setFocus()
            return
        # The selected record is dragged where it is in the stack, as a
        # level's selection is; else the top one.
        stack = self._stack((pixel.x(), pixel.y()))
        if not stack:
            return
        index = self.selected if self.selected in stack else stack[0]
        self.select(index)
        one = next(one for one in self._drawn if one.index == index)
        self._grab = (one.point[0] - pixel.x(), one.point[1] - pixel.y())
        self._drag = (index, (one.record.x, one.record.y))
        self.view.setFocus()

    def _dragged_to(self, pixel: QPoint) -> tuple[int, int]:
        index = self._drag[0]
        height = next(one.record.height for one in self._drawn if one.index == index)
        return record_at((pixel.x() + self._grab[0], pixel.y() + self._grab[1]), height)

    def _drag_moved(self, pixel: QPoint) -> None:
        layer = self._layer()
        if layer is not None and layer.dragging:
            layer.drag_moved((pixel.x(), pixel.y()))
            return
        if self._drag is None:
            return
        self._drag = (self._drag[0], self._dragged_to(pixel))
        self._draw()
        self._show_line()

    def _drag_ended(self, pixel: QPoint) -> None:
        layer = self._layer()
        if layer is not None and layer.dragging:
            layer.drag_ended((pixel.x(), pixel.y()))
            return
        if self._drag is None:
            return
        index = self._drag[0]
        x, y = self._dragged_to(pixel)
        self._drag = None
        self._move(index, x, y)

    def drop_drag(self) -> None:
        """Escape during a drag: the record goes back, nothing is made."""
        self._drag = None
        self._draw()
        self._show_line()

    def nudge(self, by: tuple[int, int]) -> None:
        """Move the selected record ``by`` record units, one step: from
        where its list holds it, not where it is drawn."""
        record = self._listed()[self.selected]
        self._move(self.selected, record.x + by[0], record.y + by[1])

    def _move(self, index: int, x: int, y: int) -> None:
        world = self.world
        if index == island.YOSHI:
            self.edit.emit(
                lambda read: island.set_yoshi(read, world, x, y),
                island.YOSHI_STEP.format(world),
            )
        elif index == island.flag(world):
            self.edit.emit(
                lambda read: island.move_flag(read, world, x, y),
                island.FLAG_STEP.format(world),
            )
        else:
            self.edit.emit(
                lambda read: island.move_record(read, world, index, x, y),
                island.MOVE_STEP,
            )

    def add_object(self) -> None:
        """A copy of the selected record, else one of type 1 at the center,
        added last to the shown world's list and selected: one step."""
        world = self.world
        record = self._record() or island.Record(1, 0, 0, 0)
        before = len(self.found.records(world))
        self.edit.emit(
            lambda read: island.add_record(read, world, record), island.ADD_STEP
        )
        if len(self.found.records(world)) > before:
            self.select(before)

    def delete_object(self) -> None:
        """The selected record deleted from the shown world's list: one step."""
        if self.found is None or self.selected is None:
            return
        world, index = self.world, self.selected
        self.edit.emit(
            lambda read: island.delete_record(read, world, index), island.DELETE_STEP
        )

    def key(self, event: QKeyEvent) -> bool:
        """The island's keys: Escape drops a drag, the arrows nudge, Delete
        deletes the selected record. The layer has them first."""
        layer = self._layer()
        if layer is not None and layer.key(event):
            return True
        if event.key() == Qt.Key.Key_Escape and self._drag is not None:
            self.drop_drag()
            return True
        if event.key() == Qt.Key.Key_Delete and self.view.hasFocus():
            if self.selected is None or self._drag is not None:
                return False
            self.delete_object()
            return True
        step = arrow_step(event)
        if step is not None and self.view.hasFocus():
            if self.selected is None or self._drag is not None:
                return False
            # Up is north, +y.
            self.nudge((step[0], -step[1]))
            return True
        return False

    def eventFilter(self, watched, event) -> bool:  # noqa: N802, ANN001 - Qt override
        if event.type() == event.Type.KeyPress and self.key(event):
            return True
        return super().eventFilter(watched, event)

    def _hovered(self, pixel: QPoint | None) -> None:
        if self.found is None or self._drag is not None:
            return
        at = None if pixel is None else (pixel.x(), pixel.y())
        layer = self._layer()
        if layer is not None and (layer.dragging or layer.hovered(at)):
            self._hover = None
            return
        self._hover = None if at is None else self._taken_at(at)
        self._show_line()

    def _show_line(self) -> None:
        if self.found is None:
            return
        index = self._hover
        if self._drag is not None:
            index = self._drag[0]
        elif index is None:
            index = self.selected
        if index is None:
            layer = self._layer()
            self.said.emit("" if layer is None else layer.selected_line())
            return
        one = next((one for one in self._drawn if one.index == index), None)
        if one is not None:
            self.said.emit(island.describe(index, one.record))

    # -- the fields' edits -------------------------------------------------------

    def _point_typed(self) -> None:
        if self._filling or self.selected is None:
            return
        self._move(self.selected, self.x_box.value(), self.y_box.value())

    def _record_typed(self) -> None:
        if self._filling or self.selected is None:
            return
        world, index = self.world, self.selected
        kind, height = self.type_box.currentData(), self.height_box.value()
        self.edit.emit(
            lambda read: island.set_record(read, world, index, kind, height),
            island.CHANGE_STEP,
        )

    def _angle_typed(self, angle: int) -> None:
        if self._filling:
            return
        world = self.world
        self.edit.emit(
            lambda read: island.set_start_angle(read, world, angle),
            island.ANGLE_STEP.format(world),
        )

    def _yoshi_typed(self) -> None:
        if self._filling:
            return
        self._move(island.YOSHI, self.yoshi_x.value(), self.yoshi_y.value())

    def _flag_typed(self) -> None:
        if self._filling:
            return
        self._move(island.flag(self.world), self.flag_x.value(), self.flag_y.value())

    def _version_chosen(self, at: int) -> None:
        world = self.world
        self.edit.emit(
            lambda read: island.set_version(read, world, bool(at)),
            island.VERSION_STEP.format(world),
        )

    def use_selected(self) -> None:
        """Make the selected record the shown world's castle."""
        world, index = self.world, self.selected
        self.edit.emit(
            lambda read: island.set_castle(read, world, index),
            island.CASTLE_STEP.format(world),
        )


def signed_box(tip: str) -> StillSpinBox:
    """A box of a signed byte, tipped ``tip``."""
    return StillSpinBox(SIGNED[1], tip, SIGNED[0])


def _size(side: int) -> QSize:
    return QSize(side, side)
