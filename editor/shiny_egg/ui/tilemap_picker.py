"""The picker the Tilemap Editor and the Custom Tiles window share: the
characters a word can name, the attribute controls that describe what is in
hand, and the palette rows.

It shows a :class:`~shiny_egg.tilemap_layers.CharacterSource`: the layer
being edited (:class:`~shiny_egg.tilemap_layers.LayerPicture`), or a level's
Layer 1 (:class:`~shiny_egg.custom_tiles_sheet.LevelCharacters`). The tiles,
as the person reads them, are every character a word can name, sixteen a
row, each drawn as a click would lay it: under the palette row and with the
flags the controls hold (``characters``). A
click takes the character in hand; a right drag takes a rectangle of them,
a word every cell of the layer -- a character, or on a layer of 16x16 tiles
the four from the one at the corner. Whatever is in hand, taken here or
picked up on the canvas, is ringed and scrolled into view
(:meth:`CharacterPicker.show_hand`). Under the sheet, the palette row, X
flip, Y flip and priority, and :class:`PaletteRows`: the eight rows a
word's palette field names, the one in use outlined, a click on a row, a
drag across them or an arrow key the same as moving the palette row's box.

The controls say what they changed; :class:`shiny_egg.tilemap_tools.Tools`
decides what that does, and sets them back to describe the hand or the
selection (:meth:`CharacterPicker.describe`). On a Mode 7 map, a cell is a
character alone: the tiles are the characters its scene's load unpacks, and
the controls and the palette rows are off, saying so.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSpinBox,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.raster import colors
from shiny_egg.tilemap_layers import PICKER_COLUMNS, CharacterSource
from shiny_egg.tilemap_stamps import (
    Cell,
    Stamp,
    word_of,
)
from shiny_egg.tilemap_tools import Box
from shiny_egg.tiles import (
    CHARACTER_SIDE,
    H_FLIP,
    PALETTE,
    PRIORITY,
    TILE_NUMBER,
    V_FLIP,
    palette_row,
)
from shiny_egg.ui.render import backdrop, raster_to_image
from shiny_egg.ui.sheet_marks import MarkedArea
from shiny_egg.ui.tile_sheet import zoom_box
from shiny_egg.ui.tilemap_canvas import EditSheet

#: The zoom the characters open at.
PICKER_ZOOM = 2
#: Each flag's control: its label and tooltip.
FLAG_CONTROLS = (
    (H_FLIP, "X flip", "Mirror what is in hand across, as a picture"),
    (V_FLIP, "Y flip", "Mirror what is in hand down, as a picture"),
    (PRIORITY, "Priority", "Draw over the other layers' low-priority tiles"),
)
#: The palette rows a word's palette field names.
PALETTE_ROWS = palette_row(PALETTE) + 1
#: Said on the controls while a Mode 7 map is edited.
MODE7_CONTROLS = (
    "A Mode 7 map's cell is a character alone: it has no palette, priority or flips"
)
ROW_TIP = "The palette row of what is in hand, or of the selection"
#: A swatch of the palette view, in logical pixels.
SWATCH = 14
#: The palette view's columns with no layer shown: a 4bpp row's, so the
#: picker keeps its size.
EMPTY_COLUMNS = 16


class PaletteRows(QWidget):
    """A layer's palette rows, a swatch a color, the one in use outlined.

    A click on a row asks for it (:attr:`picked`), a drag for each row it
    crosses, the press and the release said around them (:attr:`drag_began`,
    :attr:`drag_ended`), and Up and Down for the row either side of the one
    outlined, once a click has given the view the keyboard; the outline is
    set from outside (:meth:`set_rows`). The chrome (lines, outline) reads
    the theme's palette each paint, as
    :class:`~shiny_egg.ui.swatch_grid.SwatchGrid` does; a swatch is its own
    color."""

    #: A row was asked for.
    picked = Signal(int)
    #: The left button went down on a row, and came up again: the rows
    #: asked for between are one gesture.
    drag_began = Signal()
    drag_ended = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rows: tuple[tuple[QColor, ...], ...] = ()
        self._first = 0
        self._selected = 0
        #: Whether a left press on a row is down.
        self._dragging = False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    @property
    def rows(self) -> tuple[tuple[QColor, ...], ...]:
        return self._rows

    @property
    def selected(self) -> int:
        return self._selected

    def set_rows(
        self, rows: Sequence[Sequence[QColor]], first: int, selected: int
    ) -> None:
        """Show ``rows``, row 0 from CGRAM color ``first``, row ``selected``
        outlined; no rows shows nothing."""
        self._rows = tuple(tuple(row) for row in rows)
        self._first = first
        self._selected = selected
        self.updateGeometry()
        self.update()

    def _columns(self) -> int:
        return len(self._rows[0]) if self._rows else EMPTY_COLUMNS

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(self._columns() * SWATCH + 1, PALETTE_ROWS * SWATCH + 1)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return self.sizeHint()

    def row_at(self, x: int, y: int) -> int:
        """The row of the swatch under ``x``, ``y``, or ``-1``."""
        row = y // SWATCH
        inside = 0 <= x < self._columns() * SWATCH and y >= 0
        return row if inside and row < len(self._rows) else -1

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        point = event.position().toPoint()
        row = self.row_at(point.x(), point.y())
        if event.button() is Qt.MouseButton.LeftButton and row >= 0:
            self._dragging = True
            self.drag_began.emit()
            self.picked.emit(row)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() is Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self.drag_ended.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(Qt.Key(event.key()))
        if step is None or not self._rows:
            super().keyPressEvent(event)
            return
        self._ask(self._selected + step)

    def _ask(self, row: int) -> None:
        """Ask for the row nearest ``row``, unless it is the one outlined."""
        row = max(0, min(row, len(self._rows) - 1))
        if row != self._selected:
            self.picked.emit(row)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        point = event.position().toPoint()
        # A drag keeps the row beside the pointer once it leaves the view.
        if event.buttons() & Qt.MouseButton.LeftButton and self._rows:
            self._ask(point.y() // SWATCH)
        row = self.row_at(point.x(), point.y())
        text = ""
        if row >= 0:
            index = self._first + row * self._columns() + point.x() // SWATCH
            text = f"Palette {row}: color {index} (${index:02X})\nClick to use it"
        QToolTip.showText(event.globalPosition().toPoint(), text, self)
        super().mouseMoveEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        if not self._rows:
            return
        painter = QPainter(self)
        chrome = self.palette()
        painter.setPen(QPen(chrome.mid().color(), 1))
        for row, found in enumerate(self._rows):
            for column, color in enumerate(found):
                where = QRect(column * SWATCH, row * SWATCH, SWATCH, SWATCH)
                painter.fillRect(where, color)
                painter.drawRect(where)
        # Two rings, the text's color and the ground's: one alone
        # disappears into a row of its color.
        where = QRect(0, self._selected * SWATCH, self._columns() * SWATCH, SWATCH)
        painter.setPen(QPen(chrome.text().color(), 2))
        painter.drawRect(where.adjusted(1, 1, -1, -1))
        painter.setPen(QPen(chrome.base().color(), 1))
        painter.drawRect(where.adjusted(3, 3, -3, -3))
        painter.end()


class CharacterPicker(QWidget):
    """The characters of one layer, and the attribute controls."""

    #: A character or a rectangle of them taken in hand, as a stamp.
    armed = Signal(object)
    #: A control moved: the palette row, or a flag and whether it is on.
    palette_changed = Signal(int)
    flag_changed = Signal(int, bool)
    #: :class:`PaletteRows`' press and release, around the rows it asks for.
    palette_drag_began = Signal()
    palette_drag_ended = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._picture: CharacterSource | None = None
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.addWidget(QLabel("Tiles"))
        top.addStretch(1)
        self.zoom = zoom_box(PICKER_ZOOM)
        top.addWidget(self.zoom)
        column.addLayout(top)
        self.sheet = EditSheet()
        self.area = MarkedArea(self.sheet, self.zoom)
        column.addWidget(self.area, 1)
        self.sheet.pressed.connect(self._pressed)
        self.sheet.right_clicked.connect(lambda cell: self._pressed(cell, False))
        self.sheet.grab_moved.connect(self._grab_moved)
        self.sheet.grabbed.connect(self._grabbed)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Palette:"))
        self.row = QSpinBox()
        self.row.setRange(0, PALETTE_ROWS - 1)
        self.row.setToolTip(ROW_TIP)
        self.row.valueChanged.connect(self._row_moved)
        controls.addWidget(self.row)
        self.flags: dict[int, QCheckBox] = {}
        for flag, label, tip in FLAG_CONTROLS:
            box = QCheckBox(label)
            box.setToolTip(tip)
            box.toggled.connect(lambda on, flag=flag: self._flag_moved(flag, on))
            controls.addWidget(box)
            self.flags[flag] = box
        controls.addStretch(1)
        column.addLayout(controls)
        self.palettes = PaletteRows()
        self.palettes.picked.connect(self.row.setValue)
        self.palettes.drag_began.connect(self.palette_drag_began)
        self.palettes.drag_ended.connect(self.palette_drag_ended)
        column.addWidget(self.palettes, 0, Qt.AlignmentFlag.AlignLeft)

    # -- what is shown -------------------------------------------------------------

    @property
    def attributes(self) -> int:
        """The word the controls spell for character 0."""
        flags = 0
        for flag, box in self.flags.items():
            if box.isChecked():
                flags |= flag
        return word_of(0, self.row.value(), flags)

    def show_layer(self, picture: CharacterSource | None) -> None:
        """Offer ``picture``'s characters, or none; the controls on where its
        cells carry attributes, off and saying why where they do not."""
        self._picture = picture
        bare = picture is not None and not picture.attributes
        for widget, tip in (
            (self.row, ROW_TIP),
            *(
                (box, tip)
                for (_, _, tip), box in zip(
                    FLAG_CONTROLS, self.flags.values(), strict=True
                )
            ),
            (self.palettes, ""),
        ):
            widget.setEnabled(not bare)
            widget.setToolTip(MODE7_CONTROLS if bare else tip)
        if bare:
            self.describe(0)
        self.sheet.set_marks()
        self._redraw()

    def describe(self, word: int) -> None:
        """Set the controls to ``word``'s palette row and flags, unheard, and
        draw the characters under them."""
        for widget in (self.row, *self.flags.values()):
            widget.blockSignals(True)
        self.row.setValue(palette_row(word))
        for flag, box in self.flags.items():
            box.setChecked(bool(word & flag))
        for widget in (self.row, *self.flags.values()):
            widget.blockSignals(False)
        self._redraw()

    def show_hand(self, hand: Stamp | None) -> None:
        """Ring the characters ``hand``'s words name, and scroll them into
        view where the ring moved: from the first word's to the last's where
        the words, in any order, are a rectangle the right drag here would
        take, else the first word's alone; none for nothing in hand or a
        character the sheet does not show."""
        ring = self._ring(hand)
        if ring == self.sheet.ring:
            return
        self.sheet.set_marks(ring=ring)
        if ring is not None:
            per = self.sheet.magnification.logical * CHARACTER_SIDE
            half_wide, half_tall = ring.width * per / 2, ring.height * per / 2
            self.area.ensureVisible(
                round(ring.left * per + half_wide),
                round(ring.top * per + half_tall),
                round(half_wide) + 1,
                round(half_tall) + 1,
            )

    def _ring(self, hand: Stamp | None) -> Box | None:
        picture = self._picture
        if hand is None or picture is None or self.sheet.image.isNull():
            return None
        step = picture.side // CHARACTER_SIDE
        rows = self.sheet.image.height() // CHARACTER_SIDE
        taken = {
            (
                (word & TILE_NUMBER) % PICKER_COLUMNS,
                (word & TILE_NUMBER) // PICKER_COLUMNS,
            )
            for word in hand.words
        }
        left = min(x for x, _ in taken)
        top = min(y for _, y in taken)
        wide, tall = hand.width, hand.height
        if taken != {
            (left + dx * step, top + dy * step)
            for dy in range(tall)
            for dx in range(wide)
        }:
            first = hand.words[0] & TILE_NUMBER
            left, top = first % PICKER_COLUMNS, first // PICKER_COLUMNS
            wide = tall = 1
        ring = Box(left, top, (wide - 1) * step + 1, (tall - 1) * step + 1)
        return ring if top + ring.height <= rows else None

    def _redraw(self) -> None:
        picture = self._picture
        if picture is None:
            self.sheet.clear()
            self.palettes.set_rows((), 0, 0)
            return
        attributes = self.attributes
        raster = picture.characters(palette_row(attributes), attributes & ~TILE_NUMBER)
        self.sheet.set_backdrop(backdrop(picture.cgram))
        self.sheet.set_sheet(
            raster_to_image(raster), None, (CHARACTER_SIDE, CHARACTER_SIDE)
        )
        # Sliced as Tiles reads CGRAM: no row runs past its 256 colors, the
        # depths drawn (2 and 4) and background.first_color ending at 127.
        first, count = picture.palette_rows
        palette = [QColor(*color[:3]) for color in colors(picture.cgram)]
        self.palettes.set_rows(
            [
                palette[first + row * count : first + (row + 1) * count]
                for row in range(PALETTE_ROWS)
            ],
            first,
            palette_row(attributes),
        )

    # -- the controls ---------------------------------------------------------------

    def _row_moved(self, row: int) -> None:
        self._redraw()
        self.palette_changed.emit(row)

    def _flag_moved(self, flag: int, on: bool) -> None:
        self._redraw()
        self.flag_changed.emit(flag, on)

    # -- taking characters -------------------------------------------------------------

    def _word(self, cell: Cell) -> int:
        x, y = cell
        return self.attributes | (y * PICKER_COLUMNS + x) & TILE_NUMBER

    def _pressed(self, cell: Cell | None, alt: bool) -> None:
        if cell is None:
            return
        self.armed.emit(Stamp.single(self._word(cell)))

    def _clamped(self, cell: Cell) -> Cell:
        rows = self.sheet.image.height() // CHARACTER_SIDE
        return (
            min(max(cell[0], 0), PICKER_COLUMNS - 1),
            min(max(cell[1], 0), rows - 1),
        )

    def _grab_moved(self, start: Cell, reached: Cell) -> None:
        box = Box.between(self._clamped(start), self._clamped(reached))
        self.sheet.set_marks(band=box)

    def _grabbed(self, start: Cell, reached: Cell) -> None:
        """A rectangle of characters in hand: a word every cell of the layer,
        stepping two characters a cell on a layer of 16x16 tiles."""
        box = Box.between(self._clamped(start), self._clamped(reached))
        step = self._picture.side // CHARACTER_SIDE
        width, height = -(-box.width // step), -(-box.height // step)
        stamp = Stamp(
            width,
            height,
            tuple(
                self._word((box.left + dx * step, box.top + dy * step))
                for dy in range(height)
                for dx in range(width)
            ),
        )
        self.armed.emit(stamp)
