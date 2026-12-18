"""Project > Sprites' property sections: one per property table, each a fold
of its summary, its fields' controls and its raw word at the bottom; the
hitbox and palette row drawn beside their fields; and the graphics file's
section, its dropdown of files by name, a custom sprite's choice of file
and the file drawn in the sprite's palette row.

The sections show words they are given and report each choice to the
callable they are made with; what a choice changes is the window's
(:class:`~shiny_egg.ui.sprites_window.SpritesWindow`).
``docs/editor/sprites-window.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import custom_sprite_choices, graphics, spit_graphic, sprite_properties
from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.list_filters import COMMON_PAGE
from shiny_egg.raster import rgb
from shiny_egg.sprite_properties import (
    COLLISION,
    GFX_FILE,
    GRAVITY,
    PRIORITY,
    RENDER,
    SPIT_GRAPHIC,
    TERRAIN,
    Field,
    Kind,
    Shape,
    Table,
)
from shiny_egg.ui.messages import Fold, note, raw_bytes
from shiny_egg.ui.render import raster_to_image
from shiny_egg.ui.searchable_combo import StillComboBox, StillSpinBox
from shiny_egg.ui.sprite_preview_widgets import HitboxView, Swatches
from shiny_egg.ui.tile_sheet import (
    DEFAULT_ZOOM,
    SheetView,
    hatch_box,
    zero_region,
    zoom_box,
)
from shiny_egg.workspace import Reads
from yi_tools.custom_sprites import CustomSprite

#: The sections in the window's order, after Patch; ``TABLES`` keeps the
#: source's.
SECTION_ORDER = (GFX_FILE, PRIORITY, COLLISION, TERRAIN, RENDER, GRAVITY, SPIT_GRAPHIC)
#: Where each section is remembered open or closed, by its key.
FOLD_KEY = "sprites-window/{}"
#: Said in an unverified field's tooltip.
UNVERIFIED = "Nothing in the game is known to use it: changing it may do nothing."
#: An unsigned number this wide or wider is shown in hex.
HEX_BITS = 8
#: The space a spin box keeps past its widest value.
SPIN_ROOM = "00"
#: The indent of a section's body under its header.
INDENT = 12
#: The Graphics file choice's first entry: the base's or the ID's own row.
OWN_GRAPHICS = -1
#: The stock Graphics file dropdown's first entry, number 0.
COMMON_ENTRY = "Common sprite page"
#: The heading of the files offered, and of a number that is none of them.
FITS = "Files a spriteset can load"
KEPT = "Current value: not in any spriteset"
#: A graphics file dropdown's widest entry, as it is sized.
GRAPHICS_SAMPLE = "LZ16 $AB  Sprite tiles, and more MM"
#: What graphics number 0 is called where a file's name would be.
COMMON_NAME = "the common sprite page"
COMMON_SAID = "Draws from the common sprite page, no graphics file of its own."
#: The Edit button beside a graphics file dropdown: its tooltip, and why it
#: is disabled.
EDIT = "Edit"
EDIT_TIP = "Edit {name}'s pixels in the Pixel Editor, in the sprite's palette row"
EDIT_NONE = "There is no graphics file to edit."
PALETTE_TIP = (
    "Shown in the colors of a level with default settings. Rows 5 to 7 "
    "change with the level and Yoshi's color."
)
RAW_TIP = "This section's settings as one value, as the game stores it."
#: Said under a section's summary, by its table.
SECTION_NOTES = {
    PRIORITY: "Some sprites ignore these settings in play, as the picture shows.",
}
#: How many times the spit-out picture is enlarged, by its side: both 64 px.
SPIT_ZOOM = {16: 4, 32: 2}
SPIT_SIDE = 64
SPIT_NONE = "No picture: it keeps its own when spat out."
#: The width a field's wrapped note keeps, in logical pixels.
NOTE_WIDTH = 400


def _tip(field: Field) -> str:
    return f"{field.tooltip} {UNVERIFIED}" if field.unverified else field.tooltip


def _fill_files(
    box: StillComboBox,
    first: str,
    data: int,
    files: Sequence[GraphicsFile],
    number: int,
    name: Callable[[int], str],
) -> None:
    """Fill a graphics file dropdown: ``first`` holding ``data``; under
    :data:`FITS` each of ``files``; and where ``number`` is none of those,
    it under :data:`KEPT`, called ``name(number)``. ``number``'s entry is
    made current."""
    box.blockSignals(True)
    box.clear()
    box.addItem(first, data)
    box.add_category(FITS)
    for file in files:
        box.addItem(
            f"{file.name}  {file.purpose}", custom_sprite_choices.number_of(file)
        )
        box.setItemData(box.count() - 1, file.purpose, Qt.ItemDataRole.ToolTipRole)
    if box.findData(number) < 0:
        box.add_category(KEPT)
        box.addItem(name(number), number)
    box.setCurrentIndex(box.findData(number))
    box.blockSignals(False)


class PropertySection:
    """One table's section: its summary, its fields' rows and its raw word,
    in :attr:`fields_box` so they are hidden together."""

    def __init__(self, table: Table) -> None:
        self.table = table
        self.fold = Fold(table.title, FOLD_KEY.format(table.key))
        self.column = QVBoxLayout(self.fold.body)
        self.column.setContentsMargins(INDENT, 0, 0, 0)
        self.fields_box = QWidget()
        inner = QVBoxLayout(self.fields_box)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.addWidget(note(table.summary))
        if table in SECTION_NOTES:
            inner.addWidget(note(SECTION_NOTES[table]))
        self.form = QFormLayout()
        self.form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint
        )
        inner.addLayout(self.form)
        self.column.addWidget(self.fields_box)
        self.fields = sprite_properties.shown_in(table)
        self.raw = raw_bytes(RAW_TIP)


class PropertySections:
    """Every section's controls. ``commit`` is told each field's new value
    as it is chosen; ``graphics_chosen`` a custom sprite's graphics file,
    :data:`OWN_GRAPHICS` for its own row's; ``edit_graphics`` the file shown,
    as an Edit button beside a graphics file dropdown is clicked."""

    def __init__(
        self,
        commit: Callable[[Field, int], None],
        graphics_chosen: Callable[[int | None], None],
        edit_graphics: Callable[[GraphicsFile], None],
    ) -> None:
        self._commit = commit
        self._graphics_chosen = graphics_chosen
        self._edit_graphics = edit_graphics
        #: The graphics file Edit opens, ``None`` where there is none, and
        #: the Edit button beside each graphics file dropdown.
        self.graphics_file: GraphicsFile | None = None
        self.edit_buttons: list[QPushButton] = []
        self.sections = tuple(PropertySection(table) for table in SECTION_ORDER)
        #: Each field's control, and the label of its form row and the
        #: widget the row holds.
        self.controls: dict[Field, QWidget] = {}
        self._labels: dict[Field, QLabel] = {}
        self._held: dict[Field, QWidget] = {}
        self.hitbox_view = HitboxView()
        self.swatches = Swatches()
        self._add_spit()
        for section in self.sections:
            own = [field for field in section.fields if field.kind is not Kind.FLAG]
            flags = [field for field in section.fields if field.kind is Kind.FLAG]
            for field in (*own, *flags):
                self._add(section, field)
            section.form.addRow("Raw:", section.raw)
        self._add_graphics(self.section(GFX_FILE))
        #: The graphics file drawn: its number and the colors; ``None`` for
        #: none yet.
        self._drawn: tuple[int, tuple[int, ...]] | None = None
        #: What the stock Graphics file dropdown offers: the reads its names
        #: come from and the files (:meth:`fill_graphics_files`).
        self._offered: tuple[Reads, tuple[GraphicsFile, ...]] | None = None

    def section(self, table: Table) -> PropertySection:
        (found,) = [one for one in self.sections if one.table is table]
        return found

    def _add(self, section: PropertySection, field: Field) -> None:
        tip = _tip(field)
        if field.kind is Kind.FLAG:
            control = QCheckBox(field.label)
            control.clicked.connect(lambda on, f=field: self._commit(f, int(on)))
            section.form.addRow(control)
            self._held[field] = control
        else:
            if field.kind is Kind.NUMBER:
                control = self._spin_box(field, tip)
            elif field.kind is Kind.GRAPHICS:
                # Filled as a sprite is shown: fill_graphics_files.
                control = StillComboBox(GRAPHICS_SAMPLE)
                control.activated.connect(
                    lambda row, f=field, c=control: self._commit(f, c.itemData(row))
                )
            else:
                # The hitbox's rows are its shapes', written as they are read.
                options = field.options or [
                    f"${index:02X}  00×00 px" for index in range(1 << field.width)
                ]
                control = StillComboBox(max(options, key=len) + "MM")
                for value, text in enumerate(options):
                    control.addItem(text, value)
                control.activated.connect(
                    lambda row, f=field, c=control: self._commit(f, c.itemData(row))
                )
            label = QLabel(f"{field.label}:")
            label.setToolTip(tip)
            self._labels[field] = label
            held = self._beside(field, control)
            self._held[field] = held
            section.form.addRow(label, held)
            if field.kind is Kind.HITBOX:
                #: What the sprite's code does with the box, under its row.
                self.hitbox_note = note()
                # Wrapped at a line's width, not at the field's size hint.
                self.hitbox_note.setMinimumWidth(NOTE_WIDTH)
                section.form.addRow("", self.hitbox_note)
                self.hitbox_note.hide()
        control.setToolTip(tip)
        self.controls[field] = control

    def _spin_box(self, field: Field, tip: str) -> StillSpinBox:
        """A number's spin box, as wide as its widest value and a little
        more: one of :data:`HEX_BITS` or more that is not signed in hex."""
        control = StillSpinBox(field.highest, tip, field.lowest)
        if not field.signed and field.width >= HEX_BITS:
            control.setDisplayIntegerBase(16)
            control.setPrefix("$")
        room = QFontMetrics(control.font()).horizontalAdvance(SPIN_ROOM)
        control.setMinimumWidth(control.sizeHint().width() + room)
        control.valueChanged.connect(lambda value, f=field: self._commit(f, value))
        return control

    def _beside(self, field: Field, control: QWidget) -> QWidget:
        """``control``, with its preview beside it where the field has one."""
        preview = {
            "hitbox": self.hitbox_view,
            "palette": self.swatches,
            "spit-column": self.spit_view,
        }.get(field.id)
        if field.kind is Kind.GRAPHICS:
            preview = self._edit_button()
        if preview is None:
            return control
        held = QWidget()
        row = QHBoxLayout(held)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        # Level with the row's label, the preview hanging beside it.
        row.addWidget(control, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(preview, 0, Qt.AlignmentFlag.AlignTop)
        row.addStretch(1)
        return held

    def _edit_button(self) -> QPushButton:
        """An Edit button for the graphics file shown, the common page's
        for number 0, off until there is one (:meth:`show_graphics`)."""
        button = QPushButton(EDIT)
        button.setAutoDefault(False)
        button.setEnabled(False)
        button.setToolTip(EDIT_NONE)
        button.clicked.connect(lambda: self._edit_graphics(self.graphics_file))
        self.edit_buttons.append(button)
        return button

    def _editable(self, file: GraphicsFile | None) -> None:
        """Make ``file`` the one the Edit buttons open, off for ``None``."""
        self.graphics_file = file
        for button in self.edit_buttons:
            button.setEnabled(file is not None)
            button.setToolTip(
                EDIT_NONE if file is None else EDIT_TIP.format(name=file.name)
            )

    def _add_spit(self) -> None:
        """The spit-out picture, enlarged to :data:`SPIT_SIDE`, or a line
        saying why there is none."""
        self.spit_view = QWidget()
        column = QVBoxLayout(self.spit_view)
        column.setContentsMargins(0, 0, 0, 0)
        self.spit_picture = QLabel()
        self.spit_picture.setFixedSize(SPIT_SIDE, SPIT_SIDE)
        self.spit_picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spit_picture.setToolTip(PALETTE_TIP)
        self.spit_line = note()
        self.spit_line.setWordWrap(False)
        column.addWidget(self.spit_picture)
        column.addWidget(self.spit_line)
        #: The spit-out picture drawn: its word and the colors.
        self._spat: tuple[int, tuple[int, ...]] | None = None

    def _add_graphics(self, section: PropertySection) -> None:
        """The graphics file section's choice, for a custom sprite, the
        line naming what is drawn, and its picture."""
        self.graphics_choice = StillComboBox(GRAPHICS_SAMPLE)
        self.graphics_choice.activated.connect(
            lambda row: self._graphics_chosen(self.graphics_choice.itemData(row))
        )
        self.choice_row = QWidget()
        choice = QHBoxLayout(self.choice_row)
        choice.setContentsMargins(0, 0, 0, 0)
        choice.addWidget(QLabel("Graphics file:"))
        choice.addWidget(self.graphics_choice)
        choice.addWidget(self._edit_button())
        choice.addStretch(1)
        section.column.insertWidget(0, self.choice_row)
        self.graphics_line = note()
        self.graphics_line.setToolTip(PALETTE_TIP)
        section.column.addWidget(self.graphics_line)
        zooms = zoom_box(DEFAULT_ZOOM)
        hatch = hatch_box()
        self._tools = QWidget()
        tools = QHBoxLayout(self._tools)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.addWidget(zooms)
        tools.addWidget(hatch)
        tools.addStretch(1)
        section.column.addWidget(self._tools)
        self.sheet = SheetView(zooms, hatch)
        self.sheet.setMinimumHeight(220)
        self.sheet.setToolTip(PALETTE_TIP)
        section.column.addWidget(self.sheet)

    # -- what is shown ---------------------------------------------------------

    def fill_shapes(self, shapes: Sequence[Shape]) -> None:
        for field, control in self.controls.items():
            if field.kind is Kind.HITBOX:
                for index, shape in enumerate(shapes):
                    control.setItemText(index, shape.option(index))

    def show_fields(self, advanced: bool, normal: bool, custom: bool) -> None:
        """Show each field, and each section, as Show advanced says; a custom
        sprite's graphics file is its choice, not the table's fields. A
        special sprite has no section."""
        for section in self.sections:
            section.fold.setVisible(normal)
            if not normal:
                continue
            for field in section.fields:
                section.form.setRowVisible(
                    self._held[field], advanced or not field.advanced
                )
            fields = advanced or any(not field.advanced for field in section.fields)
            if section.table is GFX_FILE:
                section.fields_box.setVisible(fields and not custom)
                self.choice_row.setVisible(custom)
            else:
                section.fold.setVisible(fields)

    def show_words(self, words: Mapping[Table, int], derived: Sequence[Table]) -> None:
        """Show each table's word of ``words``: its raw word and its fields'
        values, a field enabled unless its own table is in ``derived``."""
        for section in self.sections:
            section.raw.setText(f"${words[section.table]:04X}")
            for field in section.fields:
                own = field.table not in derived
                self._held[field].setEnabled(own)
                if field in self._labels:
                    self._labels[field].setEnabled(own)
                self._show_value(field, field.get(words[field.table]))

    def show_hitbox_note(self, said: str | None) -> None:
        """Say ``said`` under the Hitbox shape row; nothing for ``None``."""
        form = self.section(COLLISION).form
        self.hitbox_note.setText(said or "")
        form.setRowVisible(self.hitbox_note, said is not None)

    def _show_value(self, field: Field, value: int) -> None:
        control = self.controls[field]
        if field.kind is Kind.FLAG:
            control.setChecked(bool(value))
        elif field.kind is Kind.NUMBER:
            control.show_value(value)
        elif field.kind is Kind.GRAPHICS:
            reads, files = self._offered
            _fill_files(
                control,
                COMMON_ENTRY,
                COMMON_PAGE,
                files,
                value,
                lambda number: self._file_name(reads, number),
            )
        else:
            control.setCurrentIndex(control.findData(value))

    def field_of(self, id: str) -> Field:
        (found,) = [field for field in self.controls if field.id == id]
        return found

    def fill_graphics_files(self, reads: Reads) -> None:
        """Offer every file a spriteset slot takes in the stock Graphics file
        dropdown, from the next :meth:`show_words` on."""
        self._offered = (reads, custom_sprite_choices.graphics(reads))

    def fill_graphics_choice(self, reads: Reads, sprite: CustomSprite) -> None:
        """Offer the base's or the ID's own file, every file a spriteset
        slot takes, and the sprite's own where it is none of those."""
        own = sprite.id if sprite.clones is None else sprite.clones
        row = custom_sprite_choices.graphics_row(reads, own)
        _fill_files(
            self.graphics_choice,
            f"Its own: {self._file_name(reads, row)}",
            OWN_GRAPHICS,
            custom_sprite_choices.graphics(reads),
            OWN_GRAPHICS if sprite.graphics is None else sprite.graphics,
            lambda number: self._file_name(reads, number),
        )

    @staticmethod
    def _file_name(reads: Reads, number: int) -> str:
        if number == COMMON_PAGE:
            return COMMON_NAME
        file = custom_sprite_choices.graphics_file(reads.project, number)
        return f"${number:02X}" if file is None else file.name

    def forget_graphics(self) -> None:
        """Draw the graphics file and the spit-out picture again at the next
        :meth:`show_graphics` and :meth:`show_spit`."""
        self._drawn = None
        self._spat = None

    def show_spit(self, reads: Reads, word: int, colors: Sequence[int]) -> None:
        """Draw spit-out word ``word``'s picture in ``colors``, sixteen
        BGR555 words; or say why there is none."""
        key = (word, tuple(colors))
        if key == self._spat:
            return
        self._spat = key
        try:
            raster = spit_graphic.picture(reads, word, colors)
        except GraphicsError as error:
            raster, said = None, f"No picture: {error}."
        else:
            said = SPIT_NONE
        self.spit_picture.setVisible(raster is not None)
        self.spit_line.setVisible(raster is None)
        if raster is None:
            self.spit_picture.clear()
            self.spit_line.setText(said)
            return
        times = SPIT_ZOOM.get(raster.width, 1)
        image = raster_to_image(raster)
        self.spit_picture.setPixmap(
            QPixmap.fromImage(
                image.scaled(
                    image.width() * times,
                    image.height() * times,
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.FastTransformation,
                )
            )
        )

    def show_graphics(self, reads: Reads, number: int, colors: Sequence[int]) -> None:
        """Name graphics file ``number`` and draw it in ``colors``, sixteen
        BGR555 words; or say why there is none. The common page has
        nothing to draw: the line alone says so."""
        key = (number, tuple(colors))
        if key == self._drawn:
            return
        self._drawn = key
        common = number == COMMON_PAGE
        self._tools.setVisible(not common)
        self.sheet.setVisible(not common)
        self._editable(
            custom_sprite_choices.common_file(reads.project) if common else None
        )
        if common:
            self.graphics_line.setText(COMMON_SAID)
            self.sheet.say("")
            return
        try:
            file, pixels = custom_sprite_choices.picture(reads, number)
        except GraphicsError as error:
            self.graphics_line.setText("")
            self.sheet.say(f"No picture: {error}.")
            return
        self._editable(file)
        self.graphics_line.setText(f"{file.name}: {file.purpose}")
        width, height = file.shape
        image = raster_to_image(
            graphics.raster(file, pixels, [rgb(word) for word in colors])
        )
        self.sheet.show_sheet(
            image, zero_region(pixels, width, height), file.layout.cell
        )
