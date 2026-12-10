"""Project > Sprite Properties: the seven property words of each normal
sprite ID, shown as their fields and changed one choice at a time.

On the left, the 442 normal sprites, searchable, those whose words differ
from the stock files' in bold; on the right, the selected sprite's tables, a
group each with its raw word, holding its fields: a checkbox for a flag, a
dropdown for an enum and for the hitbox shape, a spin box for a number.
Advanced fields show only while Show advanced is checked, which is
remembered. Each choice and Reset Sprite is one step of the project's
history, written through :mod:`shiny_egg.sprite_properties`; the canvas and a
test run show it through the patch set (:mod:`shiny_egg.preview`).

The window follows the workspace, reading the files again whenever one reads
otherwise. ``docs/editor/sprite-properties.md`` is the design.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import sprite_catalog, sprite_properties
from shiny_egg.sprite_properties import (
    DOCUMENTS,
    SHAPES_FILE,
    SPRITES,
    TABLES,
    Field,
    Kind,
    Properties,
    Shape,
    SpritePropertiesError,
    Table,
)
from shiny_egg.text_search import holds_words
from shiny_egg.ui.messages import (
    button_row,
    filter_line,
    note,
    push_button,
    raw_bytes,
)
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.searchable_combo import StillComboBox, StillSpinBox
from shiny_egg.ui.settings import load_bool_setting, save_bool_setting
from shiny_egg.ui.theme import follow_theme, paint_error
from shiny_egg.workspace import Workspace

TITLE = "Sprite Properties"
WARNING = (
    "A change applies to every sprite of this ID in every level, as it "
    "appears; the sprite's own code may change it as it runs."
)
#: Said in an unverified field's tooltip.
UNVERIFIED = "No reader of it is known: changing it may do nothing."
#: Where Show advanced is remembered.
ADVANCED_KEY = "sprite-properties/advanced"
#: The sprite shown when the window first opens: Shy Guy.
FIRST = 0x01E
#: The list's width beside the tables, in pixels.
LIST_WIDTH = 240
#: An unsigned number this wide or wider is shown in hex.
HEX_BITS = 8


def _tip(field: Field) -> str:
    return f"{field.tooltip} {UNVERIFIED}" if field.unverified else field.tooltip


class _Group:
    """One table's group: its raw word and its fields' controls."""

    def __init__(self, table: Table) -> None:
        self.table = table
        self.box = QGroupBox(table.title)
        column = QVBoxLayout(self.box)
        summary = note(table.summary)
        column.addWidget(summary)
        self.raw = raw_bytes("The word as the table holds it.")
        column.addWidget(self.raw)
        self.form = QFormLayout()
        column.addLayout(self.form)
        self.flags = QVBoxLayout()
        column.addLayout(self.flags)
        self.fields = sprite_properties.fields(table)


class SpritePropertiesWindow(ProjectWindow):
    """The normal sprites' property tables. Kept by the window and given the
    workspace by :meth:`show_workspace`."""

    TITLE = TITLE

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        #: The tables' files and the hitbox shapes' as last read, and what
        #: was read from them; ``None`` for files that cannot be read,
        #: :attr:`error` saying why.
        self._data: tuple[bytes, ...] | None = None
        self.properties: Properties | None = None
        self._shapes: tuple[Shape, ...] = ()
        self.error = ""
        self._stock: Properties | None = None
        self._edited: frozenset[int] = frozenset()
        #: The sprite shown.
        self.sprite = FIRST

        layout = QVBoxLayout(self)
        layout.addWidget(note(WARNING))
        self.error_line = QLabel()
        self.error_line.setWordWrap(True)
        self.error_line.setForegroundRole(QPalette.ColorRole.WindowText)
        follow_theme(self, lambda: paint_error(self.error_line, True))
        paint_error(self.error_line, True)
        self.error_line.hide()
        layout.addWidget(self.error_line)

        split = QSplitter()
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        self.search = filter_line("Search sprites")
        self.search.textChanged.connect(self._filter)
        column.addWidget(self.search)
        self.list = QListWidget()
        for sprite in range(SPRITES):
            item = QListWidgetItem(sprite_catalog.named(sprite))
            item.setData(Qt.ItemDataRole.UserRole, sprite)
            self.list.addItem(item)
        self.list.currentRowChanged.connect(self._chosen)
        column.addWidget(self.list, 1)
        split.addWidget(left)

        self.name = QLabel()
        self.name.setWordWrap(True)
        tables = QWidget()
        self._column = QVBoxLayout(tables)
        self._column.addWidget(self.name)
        self.groups = tuple(_Group(table) for table in TABLES)
        #: Each field's control, and the label of its form row where it has
        #: one.
        self.controls: dict[Field, QWidget] = {}
        self._labels: dict[Field, QLabel] = {}
        for group in self.groups:
            for field in group.fields:
                self._add(group, field)
            self._column.addWidget(group.box)
        self._column.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(tables)
        split.addWidget(scroll)
        split.setStretchFactor(1, 1)
        split.setSizes([LIST_WIDTH, 2 * LIST_WIDTH])
        self.split = split
        layout.addWidget(split, 1)

        self.advanced = QCheckBox("Show &advanced")
        self.advanced.setToolTip(
            "Show the fields only the drawing or a debugger makes sense of."
        )
        self.advanced.setChecked(load_bool_setting(ADVANCED_KEY, False))
        self.advanced.toggled.connect(self._advanced_toggled)
        self.reset_button = push_button(
            "&Reset Sprite",
            self.reset_sprite,
            "Put this sprite's seven words back to the stock ones.",
        )
        row = button_row(self, (self.reset_button,))
        row.insertWidget(0, self.advanced)
        layout.addLayout(row)
        self._show_advanced()
        self.list.setCurrentRow(FIRST)
        self.resize(820, 720)

    # -- the controls ----------------------------------------------------------

    def _add(self, group: _Group, field: Field) -> None:
        tip = _tip(field)
        if field.kind is Kind.FLAG:
            control = QCheckBox(field.label)
            control.clicked.connect(lambda on, f=field: self._commit(f, int(on)))
            group.flags.addWidget(control)
        else:
            if field.kind is Kind.NUMBER:
                control = StillSpinBox(field.highest, tip)
                control.setMinimum(field.lowest)
                if not field.signed and field.bits >= HEX_BITS:
                    control.setDisplayIntegerBase(16)
                    control.setPrefix("$")
                control.valueChanged.connect(
                    lambda value, f=field: self._commit(f, value)
                )
            else:
                # The hitbox's rows are its shapes', written as they are read.
                options = field.options or [
                    f"${index:02X}  00×00 px" for index in range(1 << field.bits)
                ]
                control = StillComboBox(max(options, key=len) + "MM")
                for value, text in enumerate(options):
                    control.addItem(text, value)
                control.activated.connect(
                    lambda row, f=field, c=control: self._commit(f, c.itemData(row))
                )
            label = QLabel(field.label)
            label.setToolTip(tip)
            self._labels[field] = label
            group.form.addRow(label, control)
        control.setToolTip(tip)
        self.controls[field] = control

    def _advanced_toggled(self, on: bool) -> None:
        save_bool_setting(ADVANCED_KEY, on)
        self._show_advanced()

    def _show_advanced(self) -> None:
        """Show each field, and each group, as Show advanced says."""
        shown = self.advanced.isChecked()
        for group in self.groups:
            for field in group.fields:
                visible = shown or not field.advanced
                if field in self._labels:
                    group.form.setRowVisible(self.controls[field], visible)
                else:
                    self.controls[field].setVisible(visible)
            group.box.setVisible(
                shown or any(not field.advanced for field in group.fields)
            )

    # -- what is shown ---------------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self._data = None
        self._stock = sprite_properties.stock(workspace.project)

    def _reread(self) -> None:
        """Read the files again if any reads otherwise, and show them."""
        data = tuple(
            self._workspace.read_file(path) for path in (*DOCUMENTS, SHAPES_FILE)
        )
        if data != self._data:
            self._data = data
            texts = [one.decode("utf-8") for one in data]
            try:
                properties = sprite_properties.parse(
                    dict(zip(DOCUMENTS, texts[:-1], strict=True))
                )
                shapes = sprite_properties.shapes(texts[-1])
            except SpritePropertiesError as error:
                # The files as the person wrote them: said, and not rewritten.
                self.properties, self.error = None, str(error)
            else:
                self.properties, self.error = properties, ""
                if shapes != self._shapes:
                    self._shapes = shapes
                    self._fill_shapes()
            self._mark()
        self.error_line.setText(self.error)
        self.error_line.setVisible(bool(self.error))
        self.split.setEnabled(self.properties is not None)
        self._show_sprite()

    def _fill_shapes(self) -> None:
        for field, control in self.controls.items():
            if field.kind is Kind.HITBOX:
                for index, shape in enumerate(self._shapes):
                    control.setItemText(index, shape.option(index))

    def _mark(self) -> None:
        """Embolden the sprites whose words differ from the stock ones."""
        self._edited = (
            frozenset()
            if self.properties is None
            else sprite_properties.edited(self.properties, self._stock)
        )
        for sprite in range(SPRITES):
            item = self.list.item(sprite)
            font = item.font()
            if font.bold() != (sprite in self._edited):
                font.setBold(sprite in self._edited)
                item.setFont(font)

    def _show_sprite(self) -> None:
        """Show the selected sprite's words in the controls."""
        sprite = self.sprite
        self.name.setText(sprite_catalog.named(sprite))
        self.reset_button.setEnabled(
            self.properties is not None and sprite in self._edited
        )
        if self.properties is None:
            return
        for group in self.groups:
            word = self.properties.word(group.table, sprite)
            group.raw.setText(f"${word:04X}")
            for field in group.fields:
                self._show_value(self.controls[field], field, field.get(word))

    @staticmethod
    def _show_value(control: QWidget, field: Field, value: int) -> None:
        if field.kind is Kind.FLAG:
            control.setChecked(bool(value))
        elif field.kind is Kind.NUMBER:
            control.show_value(value)
        else:
            control.setCurrentIndex(control.findData(value))

    def _filter(self, query: str) -> None:
        for sprite in range(SPRITES):
            item = self.list.item(sprite)
            item.setHidden(not holds_words(item.text(), query))

    def _chosen(self, row: int) -> None:
        if row < 0:
            return
        self.sprite = row
        if self._workspace is not None:
            self._show_sprite()

    def select(self, sprite: int) -> None:
        """Show ``sprite``, a normal sprite, in the list and the tables."""
        if self.list.item(sprite).isHidden():
            self.search.clear()
        self.list.setCurrentRow(sprite)
        self.list.scrollToItem(self.list.item(sprite))

    # -- the edits -------------------------------------------------------------

    def _commit(self, field: Field, value: int) -> None:
        """Make ``field`` of the sprite shown ``value``: one step. The word
        is read as the files are now, so a change not yet shown is kept."""
        word = sprite_properties.read(self._workspace).word(field.table, self.sprite)
        sprite_properties.set_word(
            self._workspace,
            field.table,
            self.sprite,
            field.set(word, value),
            sprite_properties.change_step(self.sprite, field),
        )
        self.refresh()

    def reset_sprite(self) -> None:
        """Put the sprite shown back to the stock words: one step."""
        sprite_properties.reset_sprite(self._workspace, self.sprite)
        self.refresh()
