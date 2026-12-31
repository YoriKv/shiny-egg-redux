"""Project > Sprites' two changer sections: what a Sprite Graphics Changer
loads into each of the level's six sprite slots, and its sprite palette
(:data:`SPRITE_GRAPHICS`), and what a Graphic/Palette Changer loads into Layer
1's three slots, and its Layer 1 palette (:data:`LAYER1_GRAPHICS`). Over the
slots, a dropdown that sets all of them to a tileset's files, which shows the
tileset whose files they are, beside it the palettes the levels pair that
tileset with, and one for the palette, its colors under it.
A row a slot: a dropdown to keep the slot's file, load the level's own or load
one of the files the slot takes, an Edit button for that file, and the file's
first tiles, those the slot holds, drawn under it.

The section shows the row it is given and reports each choice to the callable
it is made with; the choice is the window's to hold pending
(:class:`~shiny_egg.ui.sprites_window.SpritesWindow`).
``docs/editor/sprites-window.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from types import ModuleType

from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import graphics, layer1_changers, sprite_graphics_changers
from shiny_egg.changer_model import (
    KEEP_PALETTE_SAID,
    KEEP_SAID,
    OWN_PALETTE_SAID,
    OWN_SAID,
)
from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.header import BG1_PALETTE, BG1_TILESET, SPRITE_PALETTE, SPRITE_TILESET
from shiny_egg.raster import rgb
from shiny_egg.sprite_draft import HAS_PATCH
from shiny_egg.sprite_previews import LAYER1_ROW, SpriteColors
from shiny_egg.stages import StageMap
from shiny_egg.ui.header_fields import COMBO_SAMPLE
from shiny_egg.ui.matching_palettes import MatchingPalettes
from shiny_egg.ui.messages import Fold, note
from shiny_egg.ui.render import enlarged, raster_to_image
from shiny_egg.ui.searchable_combo import StillComboBox
from shiny_egg.ui.sprite_preview_widgets import Swatches
from shiny_egg.ui.sprite_sections import (
    EDIT,
    EDIT_NONE,
    FOLD_KEY,
    GRAPHICS_SAMPLE,
    INDENT,
    fill_files,
)
from shiny_egg.workspace import Reads
from yi_tools.changer_tables import KEEP, OWN
from yi_tools.features import CUSTOM_SPRITES

#: Why the dropdowns are off: of an ID with a sprite patch, and of a
#: Graphic/Palette Changer with the feature off.
LOCKED = f"Can't load files or a palette: {HAS_PATCH}. Delete the patch first."
FEATURE_OFF = (
    f"These are the original game's. To change them, turn on "
    f"{CUSTOM_SPRITES.name} in Project > Features."
)
#: What the tileset dropdown reads while no tileset has the slots' files, and
#: its tooltip.
NO_TILESET = "(no tileset has these files)"
TILESET_TIP = (
    "Set all {count} slots to the files of one of the level header's {tilesets}. "
    "The slots keep the files, not the tileset."
)
#: The matching palettes' tooltip while they offer some, where no level has the
#: tileset, and where the slots' files are no tileset's.
MATCHES_TIP = (
    "Matching palettes: set the palette to one that levels with this tileset use."
)
MATCHES_NONE = "Matching palettes: no level uses this tileset."
MATCHES_NO_TILESET = "Matching palettes: no tileset has these files."
EDIT_TIP = "Edit {name}'s pixels in the Pixel Editor"
#: How many times a slot's tiles are enlarged.
ZOOM = 2
#: The pixels a byte of a slot's file holds, at 4bpp.
PIXELS = 2


@dataclass(frozen=True)
class Changing:
    """What a section is for: one kind of changer, and its own words."""

    #: Its model, :mod:`shiny_egg.sprite_graphics_changers` or
    #: :mod:`shiny_egg.layer1_changers`.
    model: ModuleType
    title: str
    #: What its open or closed is remembered under.
    key: str
    #: How many slots, and the tilesets that fill them, as the tooltip says.
    count: str
    tilesets: str
    #: The level header's fields that name one, and its palette.
    tileset_field: int
    palette_field: int
    palette_tip: str
    #: Each palette of the header's, its rows of colors.
    palettes: Callable[[SpriteColors], tuple[tuple[tuple[int, ...], ...], ...]]
    #: The sixteen colors the files are drawn in under a row's palette word.
    drawn_in: Callable[[SpriteColors, int], tuple[int, ...]]
    #: How many rows of colors a palette has, and what they are.
    color_rows: int
    colors_tip: str
    picture_tip: str
    sample: str


def _sprite_drawn_in(colors: SpriteColors, word: int) -> tuple[int, ...]:
    """The first sprite row palette ``word`` fills; sprite palette row 0 for a
    word that is no palette."""
    held = colors.palettes
    return (0, *held[word][0]) if word < len(held) else colors.rows[0]


def _layer1_palettes(
    colors: SpriteColors,
) -> tuple[tuple[tuple[int, ...], ...], ...]:
    """The tiles' two rows, then what it puts at the end of others."""
    return tuple(
        (held[4], held[5], (*held[1], *held[2], *held[3])) for held in colors.layer1
    )


def _layer1_drawn_in(colors: SpriteColors, word: int) -> tuple[int, ...]:
    """Layer 1's row of palette ``word``; of the first palette for a word that
    is none."""
    held = colors.layer1
    return (0, *held[word if word < len(held) else 0][LAYER1_ROW])


SPRITE_GRAPHICS = Changing(
    model=sprite_graphics_changers,
    title="Sprite graphics",
    key="changer",
    count="six",
    tilesets="sprite tilesets",
    tileset_field=SPRITE_TILESET,
    palette_field=SPRITE_PALETTE,
    palette_tip=(
        "The sprite colors from here on: one of the level header's Sprite Palettes."
    ),
    palettes=lambda colors: colors.palettes,
    drawn_in=_sprite_drawn_in,
    color_rows=2,
    colors_tip="The colors of the two sprite palette rows it changes.",
    picture_tip=(
        "Drawn in the first palette row the palette chosen above changes, or in "
        "sprite palette row 0 where none is chosen. A sprite may use another row."
    ),
    sample=GRAPHICS_SAMPLE,
)
LAYER1_GRAPHICS = Changing(
    model=layer1_changers,
    title="Layer 1 graphics",
    key="layer1-changer",
    count="three",
    tilesets="BG1 Tilesets",
    tileset_field=BG1_TILESET,
    palette_field=BG1_PALETTE,
    palette_tip=(
        "The Layer 1 colors from here on: one of the level header's BG1 Palettes."
    ),
    palettes=_layer1_palettes,
    drawn_in=_layer1_drawn_in,
    color_rows=3,
    colors_tip=(
        "The colors it changes: palette rows 4 and 5, then the last four of rows "
        "1 to 3."
    ),
    picture_tip=(
        "Drawn in palette row 4 of the palette chosen above, or of BG1 Palette "
        "$00 where none is chosen. The level's tiles may use another row."
    ),
    sample="LZ2 $AB  BG1 tilesets $0, $0 and more MM",
)


def _numbered(names: Sequence[str]) -> tuple[tuple[str, int], ...]:
    return tuple((name, number) for number, name in enumerate(names))


def _fill(box: StillComboBox, entries: Sequence[tuple[str, int]]) -> None:
    """Make ``box``'s entries ``entries``, a text and its data each; those it
    has already are left alone."""
    held = [(box.itemText(at), box.itemData(at)) for at in range(box.count())]
    if held == list(entries):
        return
    box.clear()
    for text, data in entries:
        box.addItem(text, data)


def _cell(line: Sequence[QWidget], under: QWidget | None = None) -> QWidget:
    """A row of the form: ``line`` side by side, and ``under`` below it."""
    held = QWidget()
    column = QVBoxLayout(held)
    column.setContentsMargins(0, 0, 0, 0)
    across = QHBoxLayout()
    for widget in line:
        across.addWidget(widget)
    across.addStretch(1)
    column.addLayout(across)
    if under is not None:
        column.addWidget(under)
    return held


@dataclass
class SlotRow:
    """One slot's widgets, and the file it loads; ``None`` for none."""

    box: StillComboBox
    edit: QPushButton
    #: The file's tiles, or why there are none to show.
    picture: QLabel
    file: GraphicsFile | None = None


@dataclass(frozen=True)
class HeaderChoices:
    """What a level's header offers for the graphics a changer loads, each
    value's row as Level Header names it."""

    #: Each tileset's files; none where they cannot be read, and why.
    tilesets: tuple[tuple[int, ...], ...]
    tileset_names: tuple[str, ...]
    unread: str
    #: Each palette's rows of colors.
    palettes: tuple[tuple[tuple[int, ...], ...], ...]
    palette_names: tuple[str, ...]


@dataclass(frozen=True)
class Matches:
    """The palettes the levels pair the slots' tileset with, and those levels
    (:func:`shiny_egg.header_guide.paired_palettes`); the tooltip, which says
    why where there are none; and the stages the levels are named after."""

    found: tuple[tuple[int, tuple[int, ...]], ...]
    tip: str
    stage_map: StageMap


class ChangerSection(Fold):
    """The palette and the slots of one kind of changer, ``changing``.
    ``chosen`` is told the place of a word in the row and its new word;
    ``tileset_chosen`` the tileset to take all the slots from; ``edit_file``
    the file whose Edit was clicked."""

    def __init__(
        self,
        changing: Changing,
        chosen: Callable[[int, int], None],
        tileset_chosen: Callable[[int], None],
        edit_file: Callable[[GraphicsFile], None],
    ) -> None:
        super().__init__(changing.title, FOLD_KEY.format(changing.key))
        self._changing = changing
        self.model = model = changing.model
        self._chosen = chosen
        self._edit_file = edit_file
        column = QVBoxLayout(self.body)
        column.setContentsMargins(INDENT, 0, 0, 0)
        self.shared = note(model.SHARED)
        column.addWidget(self.shared)
        self.locked = note()
        column.addWidget(self.locked)
        self.tileset_box = StillComboBox(COMBO_SAMPLE)
        self.tileset_box.setPlaceholderText(NO_TILESET)
        self.tileset_box.activated.connect(
            lambda at: tileset_chosen(self.tileset_box.itemData(at))
        )
        self.matches = MatchingPalettes()
        self.matches.picked.connect(lambda value: self._chosen(model.PALETTE, value))
        self.palette_box = StillComboBox(COMBO_SAMPLE)
        self.palette_box.setToolTip(changing.palette_tip)
        self.palette_box.activated.connect(
            lambda at: self._chosen(model.PALETTE, self.palette_box.itemData(at))
        )
        #: The chosen palette's rows, hidden for one with no number.
        self.swatches = tuple(Swatches() for _ in range(changing.color_rows))
        self._colors = QWidget()
        colors = QVBoxLayout(self._colors)
        colors.setContentsMargins(0, 0, 0, 0)
        colors.setSpacing(0)
        for row in self.swatches:
            colors.addWidget(row)
        form = QFormLayout()
        column.addLayout(form)
        form.addRow("From tileset:", _cell((self.tileset_box, self.matches)))
        form.addRow("Palette:", _cell((self.palette_box,), self._colors))
        self.rows: list[SlotRow] = []
        for slot, name in enumerate(model.SLOT_NAMES):
            box = StillComboBox(changing.sample)
            box.activated.connect(
                lambda at, s=slot, b=box: self._chosen(s, b.itemData(at))
            )
            edit = QPushButton(EDIT)
            edit.setAutoDefault(False)
            edit.clicked.connect(lambda _=False, s=slot: self._edit(s))
            picture = QLabel()
            picture.setToolTip(changing.picture_tip)
            form.addRow(f"{name}:", _cell((box, edit), picture))
            self.rows.append(SlotRow(box, edit, picture))

    def _edit(self, slot: int) -> None:
        self._edit_file(self.rows[slot].file)

    def show_row(
        self,
        reads: Reads,
        row: tuple[int, ...],
        colors: Sequence[int],
        choices: HeaderChoices,
        matches: Matches,
        locked: str,
    ) -> None:
        """Show ``row``'s palette and slots, each file drawn in ``colors``,
        sixteen BGR555 words; the two dropdowns over them offering ``choices``,
        ``matches`` beside the tileset's; and ``locked`` why it stays as it is,
        ``""`` where it may change. A file that is none of those offered stays
        shown."""
        model = self.model
        self.locked.setText(locked)
        self.locked.setVisible(bool(locked))
        self._show_header(row, choices, bool(locked))
        self.matches.show_matches(
            () if locked else matches.found,
            lambda value: choices.palette_names[value],
            matches.stage_map,
            locked or matches.tip,
        )
        for widgets, word, offered in zip(
            self.rows, model.files(row), model.offered(reads), strict=True
        ):
            widgets.box.setEnabled(not locked)
            fill_files(
                widgets.box,
                ((KEEP_SAID, KEEP), (OWN_SAID, OWN)),
                offered,
                word,
                lambda number: model.said(reads, number),
            )
            self._show_file(widgets, reads, word, colors)

    def _show_header(
        self, row: tuple[int, ...], choices: HeaderChoices, locked: bool
    ) -> None:
        """The tileset whose files ``row``'s slots hold, if any, and its
        palette."""
        box = self.tileset_box
        _fill(box, _numbered(choices.tileset_names))
        held = self.model.tileset_of(row, choices.tilesets)
        box.setCurrentIndex(-1 if held is None else held)
        box.setEnabled(not locked and not choices.unread)
        box.setToolTip(
            choices.unread
            or TILESET_TIP.format(
                count=self._changing.count, tilesets=self._changing.tilesets
            )
        )
        box, word = self.palette_box, self.model.palette(row)
        _fill(
            box,
            (
                (KEEP_PALETTE_SAID, KEEP),
                (OWN_PALETTE_SAID, OWN),
                *_numbered(choices.palette_names),
            ),
        )
        box.setCurrentIndex(box.findData(word))
        box.setEnabled(not locked)
        numbered = word not in (KEEP, OWN)
        self._colors.setVisible(numbered)
        if numbered:
            for shown, one in zip(self.swatches, choices.palettes[word], strict=True):
                shown.show_colors(one, self._changing.colors_tip)

    def _show_file(
        self, widgets: SlotRow, reads: Reads, word: int, colors: Sequence[int]
    ) -> None:
        """Name and draw the file ``word`` loads, or say why it cannot be
        drawn; nothing for a slot that loads none by number."""
        numbered = word not in (KEEP, OWN)
        file = self.model.file_of(reads, word) if numbered else None
        widgets.file = file
        widgets.edit.setVisible(numbered)
        widgets.edit.setEnabled(file is not None)
        widgets.edit.setToolTip(
            EDIT_NONE if file is None else EDIT_TIP.format(name=file.name)
        )
        widgets.picture.setVisible(numbered)
        widgets.picture.clear()
        if not numbered:
            return
        if file is None:
            widgets.picture.setText(f"No graphics file is number ${word:02X}.")
            return
        try:
            pixels = graphics.picture(reads, file)
        except GraphicsError as error:
            widgets.picture.setText(f"No picture: {error}.")
            return
        image = raster_to_image(
            graphics.raster(file, pixels, [rgb(one) for one in colors])
        )
        # The slot takes the file's first tiles alone.
        height = self.model.SLOT_LENGTH * PIXELS // image.width()
        widgets.picture.setPixmap(
            enlarged(image.copy(0, 0, image.width(), height), ZOOM)
        )
