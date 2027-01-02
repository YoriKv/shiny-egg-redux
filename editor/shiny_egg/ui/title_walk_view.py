"""Yoshi's walk after a world is cleared in Project > Title Screen: the Walk
tab and the walk drawn over the flat island while that tab shows.

:class:`WalkEditor` hands the window :attr:`WalkEditor.page`, the tab's
page: the walk's facts and warnings, its points' table with Add Point and
Remove Point, and the selected point's fields. It lies over the island's
canvas as its :class:`~shiny_egg.ui.title_island_view.Layer`, on while the
Walk tab is the current one: the walk drawn as the World Map draws its
walks, a point within reach taking a click before an object, a drag moving
it, the arrows nudging it and Delete removing it. Its selection and the
objects' exclude each other. Each edit is one step the window makes
(:attr:`WalkEditor.edit`); a walk's change asks for no new screen, which
does not play the walk.

``docs/editor/title-screen.md`` "The window" is the design.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QKeyEvent, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import title_island as island
from shiny_egg import title_scene, title_walk
from shiny_egg.title_walk import Point
from shiny_egg.ui.canvas import Label, Mark
from shiny_egg.ui.file_list import file_table, selected_row, show_rows, show_selected
from shiny_egg.ui.keys import arrow_step
from shiny_egg.ui.messages import (
    button_row,
    headed_section,
    note,
    push_button,
    section,
)
from shiny_egg.ui.panel_rows import pair
from shiny_egg.ui.theme import follow_theme, paint_error
from shiny_egg.ui.title_island_view import (
    POINT,
    REACH,
    TABLE_ROWS,
    IslandEditor,
    canvas_point,
    record_at,
    signed_box,
)
from shiny_egg.ui.walk_marks import line_marks, point_marks, walk_line

#: The table's columns.
COLUMNS = ("#", "X", "Y", "Height")


def describe(index: int, points: tuple[Point, ...]) -> str:
    """Walk point ``index`` of ``points`` as the line says it, counted from
    1."""
    point = points[index]
    return (
        f"Walk point {index + 1} of {len(points)}: at {point.x}, {point.y}, "
        f"height {point.height}"
    )


def warnings(found: island.TitleIsland, points: tuple[Point, ...], world: int) -> str:
    """What is wrong with world ``world``'s walk ``points``, a line each;
    empty for nothing."""
    lines = []
    if title_walk.ends_apart(found, points, world):
        last = points[-1]
        end = f"{last.x}, {last.y}"
        if last.height:
            end += f", height {last.height}"
        x, y = title_walk.next_position(found, world)
        lines.append(
            f"The walk ends at {end}; World {world + 1}'s title stands Yoshi at "
            f"{x}, {y}."
        )
    wrapped = [
        str(index + 1)
        for index in title_walk.wraps(title_walk.start(found, world), points)
    ]
    if len(wrapped) == 1:
        lines.append(
            f"The step to point {wrapped[0]} is over 127 on an axis: Yoshi walks "
            "the other way around the island."
        )
    elif wrapped:
        named = ", ".join(wrapped[:-1]) + f" and {wrapped[-1]}"
        lines.append(
            f"The steps to points {named} are over 127 on an axis: Yoshi walks "
            "the other way around the island."
        )
    return "\n".join(lines)


class WalkEditor(QObject):
    """The walk's editing. :attr:`edit` asks the window for a step: the
    edit, as a function of the files, and its label."""

    #: The window applies the edit and shows the result before ``emit``
    #: returns: :meth:`add_point` reads the points after it.
    edit = Signal(object, str)
    #: The line under the pictures has something to say.
    said = Signal(str)

    def __init__(self, islands: IslandEditor, parent: QObject | None = None) -> None:
        """Lie over ``islands``' canvas."""
        super().__init__(parent)
        self.islands = islands
        islands.layer = self
        #: Whether the walk is drawn and takes the canvas's gestures.
        self.on = False
        self.world = 1
        self.found: island.TitleIsland | None = None
        self.points: tuple[Point, ...] = ()
        self.selected: int | None = None
        #: A point being dragged: its index and where it is held.
        self._drag: tuple[int, tuple[int, int]] | None = None
        self._grab = (0, 0)
        self._filling = False

        self.page = QWidget()
        column = QVBoxLayout(self.page)
        self.header, _ = headed_section(column, "Yoshi's walk after World 1")
        self.walk_note = note()
        column.addWidget(self.walk_note)
        self.facts = QLabel()
        column.addWidget(self.facts)
        self.warning = QLabel()
        self.warning.setWordWrap(True)
        follow_theme(self.warning, lambda: paint_error(self.warning, True))
        paint_error(self.warning, True)
        self.warning.hide()
        column.addWidget(self.warning)
        self.start_label = QLabel()
        self.start_label.setToolTip(
            "Where the walk starts: the world's Yoshi, set on the Island tab."
        )
        column.addWidget(self.start_label)
        self.model = QStandardItemModel(0, len(COLUMNS))
        self.model.setHorizontalHeaderLabels(COLUMNS)
        self.table = file_table(
            self.model, 0, {}, QAbstractItemView.SelectionMode.SingleSelection
        )
        # Every column takes a share.
        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        show_rows(self.table, TABLE_ROWS)
        self.table.selectionModel().selectionChanged.connect(self._row_selected)
        column.addWidget(self.table, 1)
        self.add_button = push_button(
            "Add Poi&nt",
            self.add_point,
            (
                "Add a point.\n"
                "• With one selected: after it, halfway to the next\n"
                "• With none selected: a copy of the last, at the end"
            ),
        )
        self.remove_button = push_button(
            "Remove Point",
            self.remove_point,
            ("Remove the selected point (Delete).\nA walk keeps at least one."),
        )
        column.addLayout(button_row(None, (self.add_button, self.remove_button)))

        fields = section(column, "Selected point")
        self.x_box = signed_box("The point's X on the island. Higher is farther east.")
        self.y_box = signed_box("The point's Y on the island. Higher is farther north.")
        self.height_box = signed_box("How high above the island Yoshi is there.")
        self.x_box.valueChanged.connect(lambda _v: self._point_typed())
        self.y_box.valueChanged.connect(lambda _v: self._point_typed())
        self.height_box.valueChanged.connect(self._height_typed)
        fields.addRow("Position", pair(self.x_box, self.y_box))
        fields.addRow("Height", self.height_box)
        self._fill()

    # -- what is shown ---------------------------------------------------------

    def show_walk(
        self,
        world: int,
        found: island.TitleIsland | None,
        walks: tuple[tuple[Point, ...], ...] | None,
    ) -> None:
        """World ``world``'s walk of ``walks`` over ``found``'s Yoshi: the
        selection kept where the point is there; nothing for ``None``."""
        self.world = world
        self.found = found if walks is not None else None
        self.points = () if walks is None or found is None else walks[world - 1]
        if self.selected is not None and self.selected >= len(self.points):
            self.selected = None
        self._fill()
        self.islands.draw_marks()

    def set_on(self, on: bool) -> None:
        """Draw the walk and take the canvas's gestures, or leave the canvas
        to the objects, the walk's selection dropped."""
        self.on = on
        if not on:
            self._drag = None
            if self.selected is not None:
                self.selected = None
                self._fill()
                self.said.emit("")
        self.islands.draw_marks()

    def _shown(self) -> tuple[Point, ...]:
        """The points as drawn: one being dragged where it is held."""
        if self._drag is None:
            return self.points
        index, (x, y) = self._drag
        points = list(self.points)
        points[index] = replace(points[index], x=x, y=y)
        return tuple(points)

    def _fill(self) -> None:
        self._filling = True
        try:
            self._fill_facts()
            self._fill_table()
            self._fill_fields()
        finally:
            self._filling = False

    def _fill_facts(self) -> None:
        world, found, points = self.world, self.found, self.points
        self.header.set_title(f"Yoshi's walk after World {world}")
        self.walk_note.setText(
            f"Once World {world}'s castle is cleared, Yoshi walks these points in "
            "order from where he stands, then the castle explodes."
        )
        if found is None:
            self.facts.setText("")
            self.start_label.setText("")
            self.warning.hide()
            return
        begin = title_walk.start(found, world)
        ticks = title_walk.ticks(begin, points)
        self.facts.setText(
            f"{len(points)} points, {ticks} ticks, {title_scene.seconds(ticks):.1f} s"
        )
        self.start_label.setText(f"Start: Yoshi's position, {begin.x}, {begin.y}")
        wrong = warnings(found, points, world)
        self.warning.setText(wrong)
        self.warning.setVisible(bool(wrong))

    def _fill_table(self) -> None:
        model = self.model
        model.removeRows(0, model.rowCount())
        for index, point in enumerate(self.points):
            model.appendRow(
                [
                    QStandardItem(str(value))
                    for value in (index + 1, point.x, point.y, point.height)
                ]
            )
        show_selected(self.table, self.selected)

    def _fill_fields(self) -> None:
        found = self.found is not None
        selected = self.selected is not None
        self.add_button.setEnabled(found)
        self.remove_button.setEnabled(found and selected and len(self.points) > 1)
        for box in (self.x_box, self.y_box, self.height_box):
            box.setEnabled(selected)
        if not selected:
            return
        point = self.points[self.selected]
        self.x_box.show_value(point.x)
        self.y_box.show_value(point.y)
        self.height_box.show_value(point.height)

    # -- the marks ---------------------------------------------------------------

    def marks(self) -> tuple[list[Mark], list[Label]]:
        """The walk: a line from Yoshi through its points, each boxed and
        numbered, the selected one in the ants."""
        if self.found is None:
            return [], []
        points = self._shown()
        pixels = [canvas_point(point) for point in points]
        marks = line_marks(
            walk_line([canvas_point(title_walk.start(self.found, self.world))] + pixels)
        )
        selected: list[Mark] = []
        labels = []
        for index, pixel in enumerate(pixels):
            held = index == self.selected
            (selected if held else marks).extend(point_marks(pixel, POINT, held))
            labels.append(
                Label(
                    (pixel[0] - POINT, pixel[1] - POINT - 1),
                    str(index + 1),
                    key=("walk", index),
                )
            )
        return marks + selected, labels

    # -- selecting ---------------------------------------------------------------

    def select(self, index: int | None) -> None:
        """Select point ``index``, or nothing; a point dropping the objects'
        selection."""
        if index is not None:
            self.islands.select(None)
        self.selected = index
        self._fill()
        self.islands.draw_marks()
        self.said.emit(self.selected_line())

    def drop_selection(self) -> None:
        if self.selected is None:
            return
        self.selected = None
        self._fill()

    def selected_line(self) -> str:
        if self.selected is None:
            return ""
        return describe(self.selected, self._shown())

    def _row_selected(self) -> None:
        if self._filling:
            return
        self.select(selected_row(self.table))

    def _hit(self, pixel: tuple[int, int]) -> int | None:
        """The point within reach of ``pixel``, the selected one first."""
        indexes = sorted(range(len(self.points)), key=lambda at: at != self.selected)
        for index in indexes:
            x, y = canvas_point(self.points[index])
            if abs(x - pixel[0]) <= REACH and abs(y - pixel[1]) <= REACH:
                return index
        return None

    # -- the canvas's gestures -----------------------------------------------------

    @property
    def dragging(self) -> bool:
        return self._drag is not None

    def clicked(self, pixel: tuple[int, int]) -> bool:
        index = self._hit(pixel)
        if index is None:
            return False
        self.select(index)
        return True

    def drag_begun(self, pixel: tuple[int, int]) -> bool:
        index = self._hit(pixel)
        if index is None:
            return False
        self.select(index)
        x, y = canvas_point(self.points[index])
        self._grab = (x - pixel[0], y - pixel[1])
        self._drag = (index, (self.points[index].x, self.points[index].y))
        return True

    def _held(self, pixel: tuple[int, int]) -> tuple[int, int]:
        height = self.points[self._drag[0]].height
        return record_at((pixel[0] + self._grab[0], pixel[1] + self._grab[1]), height)

    def drag_moved(self, pixel: tuple[int, int]) -> None:
        self._drag = (self._drag[0], self._held(pixel))
        self.islands.draw_marks()
        self.said.emit(self.selected_line())

    def drag_ended(self, pixel: tuple[int, int]) -> None:
        index = self._drag[0]
        x, y = self._held(pixel)
        self._drag = None
        self._move(index, x, y)

    def drop_drag(self) -> None:
        """Escape during a drag: the point goes back, nothing is made."""
        self._drag = None
        self.islands.draw_marks()
        self.said.emit(self.selected_line())

    def hovered(self, pixel: tuple[int, int] | None) -> bool:
        index = None if pixel is None or self.found is None else self._hit(pixel)
        if index is None:
            return False
        self.said.emit(describe(index, self.points))
        return True

    def key(self, event: QKeyEvent) -> bool:
        """Escape drops a drag; on the island with a point selected, the
        arrows nudge it and Delete removes it."""
        if event.key() == Qt.Key.Key_Escape and self._drag is not None:
            self.drop_drag()
            return True
        if (
            self.selected is None
            or self._drag is not None
            or not self.islands.view.hasFocus()
        ):
            return False
        if event.key() == Qt.Key.Key_Delete:
            self.remove_point()
            return True
        step = arrow_step(event)
        if step is not None:
            point = self.points[self.selected]
            # Up is north, +y.
            self._move(self.selected, point.x + step[0], point.y - step[1])
            return True
        return False

    # -- the edits -------------------------------------------------------------

    def _move(self, index: int, x: int, y: int) -> None:
        world = self.world
        self.edit.emit(
            lambda read: title_walk.move_point(read, world, index, x, y),
            title_walk.MOVE_STEP.format(world),
        )

    def _point_typed(self) -> None:
        if self._filling or self.selected is None:
            return
        self._move(self.selected, self.x_box.value(), self.y_box.value())

    def _height_typed(self, height: int) -> None:
        if self._filling or self.selected is None:
            return
        world, index = self.world, self.selected
        self.edit.emit(
            lambda read: title_walk.set_height(read, world, index, height),
            title_walk.HEIGHT_STEP.format(world),
        )

    def add_point(self) -> None:
        """A point after the selected one, else at the end, selected: one
        step."""
        world, after = self.world, self.selected
        before = len(self.points)
        self.edit.emit(
            lambda read: title_walk.add_point(read, world, after),
            title_walk.ADD_STEP.format(world),
        )
        if len(self.points) > before:
            self.select(before if after is None else after + 1)

    def remove_point(self) -> None:
        """The selected point removed: one step."""
        world, index = self.world, self.selected
        self.edit.emit(
            lambda read: title_walk.remove_point(read, world, index),
            title_walk.REMOVE_STEP.format(world),
        )
