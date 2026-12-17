"""What Project > Graphics and Project > Tilemaps ask before they add,
duplicate or describe a file: a number, what the file is for, where it
starts and its description.

Each ask is fields that each know one rule and a form around them
(:class:`_Ask`); an accepted ask hands back an answer the project may take.
**One rule in one place, and it is the project's**: a number is one
:func:`shiny_egg.added_files.free_numbers` lists for the file's kind, the
shapes are :func:`shiny_egg.graphics_added.shapes`, and a description is one
:func:`yi_tools.added_graphics.description_refusal` takes, so OK is grayed on
the fields' reading rather than the project refusing after the typing.

``docs/editor/graphics.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from shiny_egg.graphics_added import Shape
from shiny_egg.level_graphics import SLOTS
from shiny_egg.ui.messages import note, ok_cancel_box
from yi_tools.added_graphics import (
    DESCRIPTION_LENGTH,
    AddedKind,
    description_refusal,
)

#: The starting points an added file is offered, as
#: :attr:`AddGraphicsFileDialog.chosen_source` spells them.
BLANK = "blank"
FILE = "file"


def range_note(kind: AddedKind) -> str:
    """What a number for an added file of ``kind`` may be: the number
    field's tooltip, and the note under a form that asks for the number
    alone."""
    return (
        f"A hex number, {kind.spelled(kind.first)} to {kind.spelled(kind.last)}, "
        f"that no other added {kind.format} file uses, while there is room for "
        f"more added files. The lowest free number is filled in."
    )


ADD_TITLE = "Add a Graphics File"
ADD_HINT = (
    "A new graphics file, in the format of the slots that load it. Nothing "
    "uses it until you give it to a level in Level > Level Graphics."
)
#: Said under the add form when the sprite shape is chosen
#: (``docs/yi/graphics-assets.md`` §5.2).
SPRITE_NOTE = (
    "The game's own sprites only draw from their own files, so only custom "
    "sprites can use a new sprite file."
)
#: The heading whose shape :data:`SPRITE_NOTE` is said for.
SPRITES = SLOTS[-1].group
#: What the window's files are, in each title: ``Graphics File``,
#: ``Tilemap``.
GRAPHICS_NOUN = "Graphics File"
TILEMAP_NOUN = "Tilemap"
DUPLICATE_TITLE = "Duplicate a {noun}"
DUPLICATE_HINT = "{name} is copied to a new file with the number typed here."
#: What the duplicate's description starts as.
COPY_OF = "Copy of {name}"
DESCRIBE_TITLE = "Describe a {noun}"
DESCRIBE_HINT = (
    "What {name} is for, shown as its Description here and in Level > Level "
    "Graphics. Left empty, it says only that this project added it."
)
ADD_TILEMAP_TITLE = "Add a Tilemap"
ADD_TILEMAP_HINT = (
    "A new blank tilemap for a level's Layer 2 or Layer 3. Nothing uses it "
    "until you give it to a level in Level > Level Graphics."
)
#: The description field's placeholder, and its tooltip.
DESCRIPTION_PLACEHOLDER = "Optional: shown in the Description column"
DESCRIPTION_TIP = (
    f"What the file is for, up to {DESCRIPTION_LENGTH} characters, shown as "
    f"its Description here and in Level > Level Graphics."
)


def parse_number(text: str) -> int | None:
    """A file number as somebody typed it -- ``$BB``, ``0xBB`` or ``BB``,
    hex either way -- or ``None`` for text that is not one."""
    cleaned = text.strip().lstrip("$")
    if cleaned.lower().startswith("0x"):
        cleaned = cleaned[2:]
    try:
        return int(cleaned, 16) if cleaned else None
    except ValueError:
        return None


class FileNumberEdit(QLineEdit):
    """Where a number for an added file of ``kind`` is typed. :attr:`usable`
    is whether it is one of ``free``; the lowest is offered to begin with,
    and again when :meth:`offer` changes the kind."""

    #: :attr:`usable` changed: what the asker's OK button follows.
    usability_changed = Signal(bool)

    def __init__(
        self, kind: AddedKind, free: Iterable[int], parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._free: tuple[int, ...] = ()
        self._usable = False
        self.textChanged.connect(lambda _text: self._sync())
        self.offer(kind, free)

    def offer(self, kind: AddedKind, free: Iterable[int]) -> None:
        """Take the numbers ``free`` of ``kind``, offering the lowest."""
        self._free = tuple(sorted(free))
        self.setToolTip(range_note(kind))
        lowest = min(self._free, default=None)
        self.setText("" if lowest is None else kind.spelled(lowest))
        self._sync()

    @property
    def number(self) -> int | None:
        """The number typed, or ``None`` for text that is not one."""
        return parse_number(self.text())

    @property
    def usable(self) -> bool:
        """Whether the number typed is one the project may add."""
        return self.number in self._free

    def _sync(self) -> None:
        usable = self.usable
        if usable != self._usable:
            self._usable = usable
            self.usability_changed.emit(usable)


class DescriptionEdit(QLineEdit):
    """Where an added file's description is typed, at most
    :data:`~yi_tools.added_graphics.DESCRIPTION_LENGTH` characters.
    :attr:`usable` is whether :attr:`description`, the text stripped, is one
    :func:`~yi_tools.added_graphics.description_refusal` takes; where it is
    not, the tooltip says why."""

    #: :attr:`usable` changed: what the asker's OK button follows.
    usability_changed = Signal(bool)

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMaxLength(DESCRIPTION_LENGTH)
        self.setPlaceholderText(DESCRIPTION_PLACEHOLDER)
        self._usable = True
        self.textChanged.connect(lambda _text: self._sync())
        self.setText(text)
        self._sync()

    @property
    def description(self) -> str:
        """The text typed, stripped."""
        return self.text().strip()

    @property
    def usable(self) -> bool:
        """Whether the description typed is one a file may have."""
        return description_refusal(self.description) is None

    def _sync(self) -> None:
        refused = description_refusal(self.description)
        self.setToolTip(DESCRIPTION_TIP if refused is None else refused.capitalize())
        usable = refused is None
        if usable != self._usable:
            self._usable = usable
            self.usability_changed.emit(usable)


class _Ask(QDialog):
    """The form every ask here is: a hint over it saying what is asked for,
    a form of fields, a note under them, and OK and Cancel, OK following
    the fields that know a rule (:meth:`follow`)."""

    def __init__(
        self, title: str, hint: str, said: str, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        layout = QVBoxLayout(self)
        self.hint = note(hint)
        layout.addWidget(self.hint)
        self.form = QFormLayout()
        layout.addLayout(self.form)
        self.said = note(said)
        self.said.setVisible(bool(said))
        layout.addWidget(self.said)
        self._buttons = ok_cancel_box(self)
        layout.addWidget(self._buttons)

    @property
    def ok(self) -> QWidget:
        return self._buttons.button(QDialogButtonBox.StandardButton.Ok)

    def follow(self, *fields: FileNumberEdit | DescriptionEdit) -> None:
        """Let OK follow ``fields``' readings, armed while every one is
        usable, now and as they are typed at."""

        def arm(_usable: bool = True) -> None:
            self.ok.setEnabled(all(field.usable for field in fields))

        arm()
        for field in fields:
            field.usability_changed.connect(arm)


class DuplicateDialog(_Ask):
    """Ask for the number and the description of a copy of the file named
    ``name``, an added file of ``kind``, a ``noun`` in the title: the
    description starts as :data:`COPY_OF`."""

    def __init__(
        self,
        name: str,
        kind: AddedKind,
        free: Iterable[int],
        parent: QWidget | None = None,
        noun: str = GRAPHICS_NOUN,
    ) -> None:
        super().__init__(
            DUPLICATE_TITLE.format(noun=noun),
            DUPLICATE_HINT.format(name=name),
            range_note(kind),
            parent,
        )
        self.number = FileNumberEdit(kind, free)
        self.form.addRow("&Number:", self.number)
        self.description = DescriptionEdit(COPY_OF.format(name=name))
        self.form.addRow("&Description:", self.description)
        self.follow(self.number, self.description)

    @property
    def chosen_number(self) -> int | None:
        return self.number.number

    @property
    def chosen_description(self) -> str:
        return self.description.description


class DescribeDialog(_Ask):
    """Ask for the description of the added file named ``name``, a ``noun``
    in the title, starting from its ``description``."""

    def __init__(
        self,
        name: str,
        description: str,
        parent: QWidget | None = None,
        noun: str = GRAPHICS_NOUN,
    ) -> None:
        super().__init__(
            DESCRIBE_TITLE.format(noun=noun),
            DESCRIBE_HINT.format(name=name),
            "",
            parent,
        )
        self.description = DescriptionEdit(description)
        self.form.addRow("&Description:", self.description)
        self.follow(self.description)

    @property
    def chosen_description(self) -> str:
        return self.description.description


class AddGraphicsFileDialog(_Ask):
    """Choose what the file is for (one of ``shapes``, which sets its kind
    and length), a number of that kind (``free``, by kind), where it starts
    and its description. It only chooses: reading a PNG and writing the file
    are the window's."""

    def __init__(
        self,
        free: Mapping[AddedKind, Iterable[int]],
        shapes: Sequence[Shape],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(ADD_TITLE, ADD_HINT, "", parent)
        self._free = {kind: tuple(numbers) for kind, numbers in free.items()}
        self.shape = QComboBox()
        for shape in shapes:
            self.shape.addItem(shape.text, shape)
        self.form.addRow("&For:", self.shape)
        self.number = FileNumberEdit(shapes[0].kind, self._free[shapes[0].kind])
        self.form.addRow("&Number:", self.number)
        self._kind = shapes[0].kind
        self.shape.currentIndexChanged.connect(lambda _index: self._sync())
        self.source = QComboBox()
        self.source.addItem("Blank tiles", BLANK)
        self.source.addItem("A PNG on disk...", FILE)
        self.form.addRow("&Start from:", self.source)
        self.description = DescriptionEdit()
        self.form.addRow("&Description:", self.description)
        self.follow(self.number, self.description)
        self._sync()

    @property
    def chosen_number(self) -> int | None:
        return self.number.number

    @property
    def chosen_shape(self) -> Shape:
        return self.shape.currentData()

    @property
    def chosen_description(self) -> str:
        return self.description.description

    @property
    def chosen_source(self) -> str:
        """:data:`BLANK`, or :data:`FILE`: a PNG the caller still asks for."""
        return self.source.currentData()

    def _sync(self) -> None:
        kind = self.chosen_shape.kind
        if kind is not self._kind:
            self._kind = kind
            self.number.offer(kind, self._free[kind])
        sprites = self.chosen_shape.heading == SPRITES
        self.said.setText(SPRITE_NOTE if sprites else "")
        self.said.setVisible(sprites)


class AddTilemapDialog(_Ask):
    """Choose the layer a new tilemap is for (each of ``lengths``, by the
    layer a level loads a tilemap of that length on), a number of ``kind``
    (``free``) and its description. It only chooses: writing the file is
    the window's."""

    def __init__(
        self,
        kind: AddedKind,
        lengths: Mapping[int, int],
        free: Iterable[int],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(ADD_TILEMAP_TITLE, ADD_TILEMAP_HINT, "", parent)
        self.layer = QComboBox()
        for length, layer in sorted(lengths.items(), key=lambda item: item[1]):
            self.layer.addItem(f"Layer {layer} tilemap, {length:,} bytes", length)
        self.form.addRow("&For:", self.layer)
        self.number = FileNumberEdit(kind, free)
        self.form.addRow("&Number:", self.number)
        self.description = DescriptionEdit()
        self.form.addRow("&Description:", self.description)
        self.follow(self.number, self.description)

    @property
    def chosen_length(self) -> int:
        return self.layer.currentData()

    @property
    def chosen_number(self) -> int | None:
        return self.number.number

    @property
    def chosen_description(self) -> str:
        return self.description.description
