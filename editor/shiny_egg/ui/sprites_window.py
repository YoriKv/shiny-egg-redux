"""Project > Sprites: every sprite ID. A normal one, stock or custom: its
type and custom sprite, the patches of its code, and its seven property
words shown as their fields. A special one, a stock special sprite or a new
command sprite: its nickname and the patches of its code; a changer, its files
and palette.

On the left, every ID, searchable, each with its portrait (the
``SpritePortraits`` it is given) and a dimmed tag where one applies:
custom, unused or empty. Rows whose words, or whose row as a Graphic/Palette
Changer, differ from the stock files' are bold. Unused only, remembered, keeps
the unused and empty rows; Edited only, remembered, those the project changes
(:func:`changed_ids`). The search also finds a nicknamed sprite by its stock
name. On the right, for the
selected sprite: its picture, name and description; its type and custom
sprite, or a special sprite's nickname and, of a new command sprite, whether
it is a clone of the Sprite Graphics Changer
(:class:`~shiny_egg.ui.sprite_type_panel.SpriteTypePanel`); then sections
that open and close, each remembered: a changer's files
(:class:`~shiny_egg.ui.changer_section.ChangerSection`), its patches
(:class:`~shiny_egg.ui.sprite_patch_rows.SpritePatchRows`) and, for a
normal sprite, the property sections
(:class:`~shiny_egg.ui.sprite_sections.PropertySections`).

**Every choice but a patch's is pending** (:class:`~shiny_egg.sprite_draft.Draft`)
until Apply writes it: the sprite file, the nickname, then the fields, or a
changer's row, as one step of the project's history. Discard drops them;
leaving the sprite or closing the window with something pending asks which
(:meth:`SpritesWindow.settle`).
The pending changes have an Undo and Redo of their own, which the keys take
before the project's.
A sprite file or patch written is said by :attr:`SpritesWindow.sprites_changed`,
and :attr:`SpritesWindow.written` records whether one changed what the next
build applies, which the main window reads when the window closes
(:attr:`SpritesWindow.closed`).

The window follows the workspace, and reads the sprites folder and the
patches again when activated, since they are edited outside it.
``docs/editor/sprites-window.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import replace

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QRect,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QFont,
    QFontMetrics,
    QHideEvent,
    QKeyEvent,
    QKeySequence,
    QPainter,
    QPalette,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import (
    custom_sprites,
    graphics_rows,
    header_catalog,
    layer1_changers,
    palettes,
    patches,
    sprite_catalog,
    sprite_draft,
    sprite_graphics_changers,
    sprite_hitbox,
    sprite_previews,
    sprite_properties,
)
from shiny_egg.changer_kinds import ChangerTables, changers_of, unpatched
from shiny_egg.custom_sprite_choices import Census
from shiny_egg.editor_settings import ThumbnailSize
from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.header import position
from shiny_egg.header_guide import paired_palettes, usage
from shiny_egg.project import Project
from shiny_egg.sprite_catalog import IDS, NEW_COMMANDS
from shiny_egg.sprite_draft import (
    CHANGE_STEP,
    CLONED_STEP,
    GRAPHICS_STEP,
    RESET_STEP,
    SLOT_STEP,
    TILESET_STEP,
    Draft,
    Held,
    Refused,
)
from shiny_egg.sprite_previews import SpriteColors
from shiny_egg.sprite_properties import (
    COLLISION,
    DOCUMENTS,
    GFX_FILE,
    PRIORITY,
    SHAPES_FILE,
    SPIT_GRAPHIC,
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
from shiny_egg.ui.catalog_panel import thumbnail, thumbnail_box
from shiny_egg.ui.changer_section import (
    FEATURE_OFF,
    LAYER1_GRAPHICS,
    LOCKED,
    MATCHES_NO_TILESET,
    MATCHES_NONE,
    MATCHES_TIP,
    SPRITE_GRAPHICS,
    ChangerSection,
    Changing,
    HeaderChoices,
    Matches,
)
from shiny_egg.ui.editor_settings_dialog import preferences
from shiny_egg.ui.level_headers import LevelHeaders, OpenLevels
from shiny_egg.ui.matching_palettes import MATCHES_READING, MATCHES_UNREAD
from shiny_egg.ui.messages import (
    APPLY,
    Fold,
    ask_pending,
    button_row,
    close_box,
    filter_line,
    heading,
    note,
    push_button,
    scrolled,
    show_folder,
)
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.render import enlarged
from shiny_egg.ui.settings import load_bool_setting, save_bool_setting
from shiny_egg.ui.sprite_patch_rows import SpritePatchRows
from shiny_egg.ui.sprite_portraits import Portrait
from shiny_egg.ui.sprite_preview_widgets import Spinner
from shiny_egg.ui.sprite_sections import (
    FOLD_KEY,
    INDENT,
    OWN_GRAPHICS,
    PALETTE_TIP,
    PropertySection,
    PropertySections,
)
from shiny_egg.ui.sprite_type_panel import (
    MAKE_EMPTY,
    MAKE_STOCK,
    Changers,
    SpriteTypePanel,
)
from shiny_egg.ui.theme import follow_theme, paint_error
from shiny_egg.ui.write_through import WriteThroughDialog
from shiny_egg.workspace import Workspace
from yi_tools.custom_sprites import STUB, UNUSED, CustomSpriteError, spelled, sprite_id
from yi_tools.custom_sprites import slot as slot_of
from yi_tools.sprite_graphics_changer import Row

TITLE = "Sprites"
#: Where Show advanced is remembered.
ADVANCED_KEY = "sprite-properties/advanced"
#: Where Unused only is remembered.
UNUSED_ONLY_KEY = "sprites-window/unused-only"
#: Where Edited only is remembered.
EDITED_ONLY_KEY = "sprites-window/edited-only"
EDITED_ONLY_TIP = (
    "Show only the sprites this project changes: properties, custom sprites, "
    "what a changer loads, nicknames and patches."
)
PATCH_KEY = "patch"
#: The sprite shown when the window first opens: Shy Guy.
FIRST = 0x01E
#: The list's width beside the properties, in pixels.
LIST_WIDTH = 280
#: The item data slot of a row's tag.
TAG_ROLE = Qt.ItemDataRole.UserRole + 1
CUSTOM_TAG = "custom"
UNUSED_TAG = "unused"
EMPTY_TAG = "empty"
CLONE_TAG = "clone"
#: The header picture's box side, in logical pixels, and the most it
#: enlarges a portrait.
PICTURE_BOX = 96
PICTURE_ZOOM = 4
PENDING_QUESTION = "Apply the changes to {sprite}?"
#: How long after the last change the draft picture is asked for.
DRAFT_DELAY_MS = 250
#: Why no sprite tileset can be chosen for a changer.
TILESETS_UNREAD = "The sprite tilesets can't be read: {error}"
#: Reset Sprite's tooltip, for a normal sprite and for a changer.
RESET_TIP = "Set this sprite's properties back to stock. Takes effect on Apply."
RESET_CHANGER_TIP = (
    "Set the files and the palette back to the original game's. Takes effect on Apply."
)
#: The Undo and Redo buttons' tooltips with no step to take.
NO_UNDO = "Nothing to undo."
NO_REDO = "Nothing to redo."


def tag(
    id: int,
    files: frozenset[int],
    coded: frozenset[int],
    changers: frozenset[int],
) -> str:
    """The tag a row carries: custom where the project has a file of the
    ID, else unused or empty as its slot is, else none. A new command
    sprite is custom while it is in ``coded``, which an enabled sprite patch
    gives code, a clone while it is in ``changers``, the first of which has no
    tag, else empty; a stock special sprite has none."""
    if id in files:
        return CUSTOM_TAG
    if id in changers:
        return "" if id == sprite_graphics_changers.FIRST else CLONE_TAG
    if id in NEW_COMMANDS:
        return CUSTOM_TAG if id in coded else EMPTY_TAG
    if id >= SPRITES:
        return ""
    kind = slot_of(id).kind
    if kind == STUB:
        return EMPTY_TAG
    return UNUSED_TAG if kind == UNUSED else ""


def changed_ids(
    words: frozenset[int],
    files: Collection[int],
    nicknames: Collection[int],
    listed: tuple[patches.ProjectPatch, ...],
) -> frozenset[int]:
    """The IDs the project changes: those whose property ``words`` differ
    from stock, those with a file in the sprites folder (readable or not),
    a nickname, or a sprite patch of the project, enabled or not."""
    return frozenset(
        id
        for id in IDS
        if id in words
        or id in files
        or id in nicknames
        or custom_sprites.sprite_patches(listed, id)
    )


class _TagDelegate(QStyledItemDelegate):
    """A row as Qt draws it, then its tag, dimmed, after the text."""

    def paint(  # noqa: D102 - Qt override
        self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex
    ) -> None:
        super().paint(painter, option, index)
        said = index.data(TAG_ROLE)
        if not said:
            return
        shown = QStyleOptionViewItem(option)
        self.initStyleOption(shown, index)
        style = shown.widget.style()
        text = style.subElementRect(
            QStyle.SubElement.SE_ItemViewItemText, shown, shown.widget
        )
        x = text.left() + 4 + QFontMetrics(shown.font).horizontalAdvance(shown.text)
        font = QFont(shown.font)
        font.setBold(False)
        painter.save()
        painter.setFont(font)
        painter.setPen(shown.palette.color(QPalette.ColorRole.PlaceholderText))
        painter.drawText(
            QRect(x, text.top(), max(0, text.right() - x), text.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            f"  {said}",
        )
        painter.restore()

    def sizeHint(  # noqa: N802 - Qt override
        self, option: QStyleOptionViewItem, index: QModelIndex
    ) -> QSize:
        size = super().sizeHint(option, index)
        said = index.data(TAG_ROLE)
        if said:
            size.setWidth(
                size.width() + QFontMetrics(option.font).horizontalAdvance(f"  {said}")
            )
        return size


class SpritesWindow(ProjectWindow, WriteThroughDialog):
    """Every sprite ID. Kept by the main window and given the workspace
    by :meth:`show_workspace`; ``portraits`` gives each sprite's picture and
    ``placed`` counts the records of the project's levels of an ID; ``editors``
    has the open tabs' headers, by which a sprite tileset is named."""

    TITLE = TITLE
    #: A sprite file or a patch was written, or the folder was found
    #: changed: the catalog and the sprite list read it again.
    sprites_changed = Signal()
    #: The window was closed or hidden by the person or the program.
    closed = Signal()
    #: A graphics file's Edit was asked for: the file, and the palette entry
    #: to draw it under, the level's row of the sprite's palette row.
    graphics_requested = Signal(object, str)

    def __init__(
        self,
        portraits,
        placed: Census,
        editors: OpenLevels,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._portraits = portraits
        self._editors = editors
        #: The levels' headers, which a header value with no name is named
        #: after, asked for while a changer is shown.
        self._level_headers = LevelHeaders(
            editors, self._reader_for(), self._headers_moved, self
        )
        #: What the two header dropdowns of each kind of changer offer, by its
        #: tileset field, and what it was made from.
        self._choices: dict[int, tuple[tuple, HeaderChoices]] = {}
        #: Whether a sprite file, or an enabled sprite patch, was written
        #: since the main window last read it.
        self.written = False
        #: The tables' files and the hitbox shapes' as last read, and what
        #: was read from them; ``None`` for files that cannot be read,
        #: :attr:`error` saying why.
        self._data: tuple[bytes, ...] | None = None
        self.properties: Properties | None = None
        self._shapes: tuple[Shape, ...] = ()
        self.error = ""
        self._stock: Properties | None = None
        self._edited: frozenset[int] = frozenset()
        #: The IDs the project changes, which Edited only shows.
        self._changed: frozenset[int] = frozenset()
        #: The sprites folder and the patches as last read.
        self._files: dict[int, custom_sprites.ProjectSprite] = {}
        self._patches: tuple[patches.ProjectPatch, ...] = ()
        self._unbuilt: frozenset[int] = frozenset()
        #: The new command sprites an enabled sprite patch gives code.
        self._coded: frozenset[int] = frozenset()
        #: Both kinds of changer's tables as last read.
        self._changers = ChangerTables()
        #: The sprite palette rows and the header's Sprite Palettes, and the
        #: files and bytes they were read from.
        self._colors: SpriteColors | None = None
        self._palette_from: dict = {}
        self._factor = preferences().thumbnail_size.factor
        #: The sprite shown, and its pending changes.
        self.sprite = FIRST
        self._draft = Draft(FIRST)
        #: Set while the list's row is put back after a Cancel.
        self._returning = False
        #: The draft picture: the words last wanted for the shown sprite
        #: (``None`` for none), whether its answer is awaited, the picture
        #: drawn, and whether a want is being made now.
        self._draft_words: tuple[int, ...] | None = None
        self._draft_waiting = False
        self._drawn_portrait: Portrait | None = None
        self._asking = False
        #: Whether the shown sprite's portrait is awaited after an Apply or
        #: a reset of the pictures.
        self._awaiting = False
        #: Asks for the draft picture once the changes settle.
        self._draft_timer = QTimer(self)
        self._draft_timer.setSingleShot(True)
        self._draft_timer.setInterval(DRAFT_DELAY_MS)
        self._draft_timer.timeout.connect(self._want_draft)

        layout = QVBoxLayout(self)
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
        self.unused_only = QCheckBox("&Unused only")
        self.unused_only.setToolTip("Show only the free IDs: unused and empty.")
        self.unused_only.setChecked(load_bool_setting(UNUSED_ONLY_KEY, False))
        self.unused_only.toggled.connect(self._unused_only_toggled)
        self.edited_only = QCheckBox("&Edited only")
        self.edited_only.setToolTip(EDITED_ONLY_TIP)
        self.edited_only.setChecked(load_bool_setting(EDITED_ONLY_KEY, False))
        self.edited_only.toggled.connect(self._edited_only_toggled)
        column.addWidget(self.search)
        narrow = QHBoxLayout()
        narrow.addWidget(self.unused_only)
        narrow.addWidget(self.edited_only)
        narrow.addStretch(1)
        column.addLayout(narrow)
        self.list = QListWidget()
        # By the pixel: by the item, Qt scrolls to a row as if no row above
        # it were hidden, so a pressed row a filter left showing jumps away.
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setItemDelegate(_TagDelegate(self.list))
        self.list.setIconSize(thumbnail_box(self._factor))
        # Each row is its ID, the special sprites after the normal ones.
        for sprite in IDS:
            item = QListWidgetItem(sprite_catalog.named(sprite))
            item.setData(Qt.ItemDataRole.UserRole, sprite)
            self.list.addItem(item)
        self.list.verticalScrollBar().valueChanged.connect(lambda _at: self._want())
        column.addWidget(self.list, 1)
        split.addWidget(left)

        right = QWidget()
        self._column = QVBoxLayout(right)
        self.picture = QLabel()
        self.picture.setFixedSize(PICTURE_BOX, PICTURE_BOX)
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name = heading("")
        self.name.setWordWrap(True)
        self.description = note()
        said = QVBoxLayout()
        said.addWidget(self.name)
        said.addWidget(self.description)
        said.addStretch(1)
        top = QHBoxLayout()
        top.addWidget(self.picture)
        top.addLayout(said, 1)
        self._column.addLayout(top)
        self.type_panel = SpriteTypePanel(portraits, placed)
        self.type_panel.edited.connect(self._show_sprite)
        self.type_panel.typed.connect(self._show_pending)
        self.type_panel.clone_asked.connect(self.clone_changer)
        self._column.addWidget(self.type_panel)
        self.changer_section, self.layer1_section = (
            ChangerSection(
                changing,
                self._word_chosen,
                self._tileset_chosen,
                lambda file: self.graphics_requested.emit(
                    file, graphics_rows.AUTOMATIC
                ),
            )
            for changing in (SPRITE_GRAPHICS, LAYER1_GRAPHICS)
        )
        self._column.addWidget(self.changer_section)
        self._column.addWidget(self.layer1_section)
        self.patch_fold = Fold("Patch", FOLD_KEY.format(PATCH_KEY))
        self.patch_rows = SpritePatchRows(self, placed)
        self.patch_rows.wrote.connect(self._wrote)
        patch_column = QVBoxLayout(self.patch_fold.body)
        patch_column.setContentsMargins(INDENT, 0, 0, 0)
        patch_column.addWidget(self.patch_rows)
        self._column.addWidget(self.patch_fold)
        self.same_as = QLabel()
        self.go_to_base = push_button("&Go to It", self._go_to_base)
        same = QHBoxLayout()
        same.addWidget(self.same_as)
        same.addWidget(self.go_to_base)
        same.addStretch(1)
        self._same_row = QWidget()
        self._same_row.setLayout(same)
        same.setContentsMargins(0, 0, 0, 0)
        self._column.addWidget(self._same_row)
        self.property_sections = PropertySections(
            self._commit, self._graphics_chosen, self._edit_graphics
        )
        view = self.property_sections
        self.sections = view.sections
        self.controls = view.controls
        self.graphics_choice = view.graphics_choice
        self.sheet = view.sheet
        self.hitbox_view = view.hitbox_view
        self.swatches = view.swatches
        for section in self.sections:
            self._column.addWidget(section.fold)
        self._column.addStretch(1)
        scroll = scrolled(right)
        split.addWidget(scroll)
        split.setStretchFactor(1, 1)
        split.setSizes([LIST_WIDTH, 2 * LIST_WIDTH])
        self.split = split
        layout.addWidget(split, 1)

        self.advanced = QCheckBox("Show &advanced")
        self.advanced.setToolTip(
            "Also show technical fields, which take knowledge of the game's code."
        )
        self.advanced.setChecked(load_bool_setting(ADVANCED_KEY, False))
        self.advanced.toggled.connect(self._advanced_toggled)
        self.reset_button = push_button(
            "&Reset Sprite",
            self.reset_sprite,
            RESET_TIP,
        )
        self.folder_button = push_button(
            "Open &Folder", self.open_folder, "Show the project's sprites folder."
        )
        self.apply_button = push_button(
            "A&pply", self.apply, "Write this sprite's changes to the project."
        )
        self.discard_button = push_button(
            "&Discard", self.discard, "Throw away this sprite's changes."
        )
        self.undo_button = push_button("Undo", self.undo, NO_UNDO)
        self.redo_button = push_button("Redo", self.redo, NO_REDO)
        row = button_row(None, (self.reset_button, self.folder_button))
        row.insertWidget(0, self.advanced)
        row.addWidget(self.undo_button)
        row.addWidget(self.redo_button)
        row.addWidget(self.apply_button)
        row.addWidget(self.discard_button)
        self.close_buttons = close_box(self)
        row.addWidget(self.close_buttons)
        layout.addLayout(row)
        #: The project's Undo and Redo, which the keys fall through to while
        #: the draft has no step that way (:meth:`use_project_actions`).
        self._project_undo: QAction | None = None
        self._project_redo: QAction | None = None
        self._add_key(QKeySequence.StandardKey.Undo, self._undo_key)
        self._add_key(QKeySequence.StandardKey.Redo, self._redo_key)
        for field, control in self.controls.items():
            if field.kind is Kind.NUMBER:
                # A spin box's own undo takes the keys from the window's.
                control.installEventFilter(self)
                control.editingFinished.connect(lambda: self._draft.seal())
        #: Turning over the pictures while a new one is on its way.
        self.spinner = Spinner(self.picture)
        # Heard while a workspace is shown: the portraits outlive the window.
        self._listen(portraits.portrayed, self._portrayed)
        self._listen(portraits.reset, self._pictures_reset)
        self._listen(portraits.drafted, self._drafted)
        self._draw_icons()
        # Before any workspace: the first row is set, not chosen.
        self.list.setCurrentRow(FIRST)
        self.list.currentRowChanged.connect(self._chosen)
        self.resize(940, 780)

    # -- the controls ----------------------------------------------------------

    def _section(self, table: Table) -> PropertySection:
        return self.property_sections.section(table)

    def _advanced_toggled(self, on: bool) -> None:
        save_bool_setting(ADVANCED_KEY, on)
        self._show_sections()

    def _show_sections(self) -> None:
        self.property_sections.show_fields(
            self.advanced.isChecked(),
            self.sprite < SPRITES,
            self.type_panel.sprite is not None,
        )

    # -- the pictures ----------------------------------------------------------

    def set_thumbnail_size(self, size: ThumbnailSize) -> None:
        """Draw the rows' pictures at ``size``: none for
        :attr:`~shiny_egg.editor_settings.ThumbnailSize.NONE`."""
        self._factor = size.factor
        self.list.setIconSize(thumbnail_box(self._factor))
        self._draw_icons()
        self._want()

    def _icon(self, id: int):
        return thumbnail(
            self._portraits.image(id), self.list.devicePixelRatioF(), self._factor
        )

    def _draw_icons(self) -> None:
        for sprite in IDS:
            self.list.item(sprite).setIcon(self._icon(sprite))

    def _portrait(self) -> Portrait | None:
        """The picture to show: the draft's once it landed, the last one
        drawn while a draft is on its way or the new portrait is awaited
        (after an Apply, the draft picture until it is adopted), else the
        applied portrait."""
        if self._awaiting and self._drawn_portrait is not None:
            return self._drawn_portrait
        if self._draft_words is not None:
            if self._draft_waiting:
                return self._drawn_portrait
            landed = self._portraits.draft_portrait(self.sprite)
            if landed is not None:
                return landed
        return self._portraits.portrait(self.sprite)

    def _draw_picture(self) -> None:
        """The shown sprite's picture (:meth:`_portrait`), enlarged a whole
        number of times to fill the header's box, and its hitbox's."""
        portrait = self._drawn_portrait = self._portrait()
        image = None if portrait is None else portrait.image
        if image is None:
            self.picture.clear()
        else:
            times = max(
                1,
                min(PICTURE_ZOOM, PICTURE_BOX // max(image.width(), image.height(), 1)),
            )
            self.picture.setPixmap(enlarged(image, times))
        self._draw_hitbox(portrait)
        self._spin()

    def _spin(self) -> None:
        """Turn the spinner while the shown sprite's new picture is on its
        way: a draft wanted or about to be, a portrait awaited after an
        Apply or a reset, or none yet. A special sprite has no portrait to
        wait for."""
        waiting = (
            self.isVisible()
            and self.sprite < SPRITES
            and (
                self._draft_waiting
                or self._awaiting
                or (
                    self._draft_timer.isActive()
                    and self._pending_words() != self._draft_words
                )
                or self._portraits.portrait(self.sprite) is None
            )
        )
        self.spinner.spin(waiting)

    def _draw_hitbox(self, portrait: Portrait | None) -> None:
        shape = None
        if self.properties is not None and self._shapes and self.sprite < SPRITES:
            field = self.property_sections.field_of("hitbox")
            word = self._draft.word(self._held(), COLLISION)
            shape = self._shapes[field.get(word)]
        said, unused = self._hitbox_note()
        self.property_sections.show_hitbox_note(said)
        if portrait is None:
            self.hitbox_view.show_shape(None, None, shape, unused)
        else:
            self.hitbox_view.show_shape(portrait.image, portrait.offset, shape, unused)

    def _hitbox_note(self) -> tuple[str | None, bool]:
        """What the shown sprite's code does with its box, with the pending
        collision word and custom sprite, and whether nothing reads the box.
        Its code is not known while an enabled sprite patch supplies it."""
        if self.properties is None or self.sprite >= SPRITES:
            return None, False
        held = self._held()
        word = self._draft.word(held, COLLISION)
        code = sprite_hitbox.code_of(self.sprite, self._draft.shown_custom(held))
        patched = bool(custom_sprites.supplied(self._patches, self.sprite))
        return (
            sprite_hitbox.note_of(code, word, patched),
            sprite_hitbox.unused(code, word, patched),
        )

    def _pending_words(self) -> tuple[int, ...] | None:
        """The shown sprite's seven words as a build would write them with
        its pending changes, where they differ from the applied ones;
        ``None`` where they do not, for a special sprite, and while the
        tables cannot be read."""
        if self.sprite >= SPRITES or self.properties is None:
            return None
        held = self._held()
        pending = tuple(self._draft.word(held, table) for table in TABLES)
        applied = tuple(
            sprite_properties.built_word(self.properties, table, self.sprite)
            for table in TABLES
        )
        return None if pending == applied else pending

    def _want_draft(self) -> None:
        """Ask for the shown sprite's picture with its pending words, or
        for none: the draft timer's end."""
        self._draft_timer.stop()
        if not self.isVisible():
            return
        words = self._pending_words()
        if words == self._draft_words:
            self._spin()
            return
        self._draft_words = words
        self._draft_waiting = words is not None
        # Wanting new words drops the old picture: not the answer awaited.
        self._asking = True
        try:
            self._portraits.want_draft(self.sprite, words)
        finally:
            self._asking = False
        self._draw_picture()

    def _drop_draft(self) -> None:
        """Want no draft picture, and forget the one wanted."""
        self._draft_timer.stop()
        self._draft_words = None
        self._draft_waiting = False
        self._portraits.want_draft(self.sprite, None)
        self._spin()

    def _drafted(self, id: int) -> None:
        if self._asking or id != self.sprite or self._draft_words is None:
            return
        self._draft_waiting = False
        self._draw_picture()

    def _portrayed(self, id: int) -> None:
        if id in IDS:
            self.list.item(id).setIcon(self._icon(id))
        if id == self.sprite:
            self._awaiting = False
            self._draw_picture()
        self.type_panel.portrayed(id)

    def _pictures_reset(self) -> None:
        # The draft went with the pictures: wanted again, if any.
        self._draft_words = None
        self._draft_waiting = False
        self._awaiting = self.sprite < SPRITES
        self._draw_icons()
        self._draw_picture()
        self._want()
        self._want_draft()

    def _want(self) -> None:
        """Ask for the pictures while the window shows: the shown sprite's,
        then the rows in view, then the rest the search keeps, then every
        other."""
        if not self.isVisible():
            return
        wanted = [self.sprite]
        if self._factor:
            view = self.list.viewport().rect()
            kept = [row for row in IDS if not self.list.item(row).isHidden()]
            seen = [
                row
                for row in kept
                if self.list.visualItemRect(self.list.item(row)).intersects(view)
            ]
            wanted += [*seen, *kept, *IDS]
        self._portraits.want(tuple(dict.fromkeys(wanted)))

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._want()
        self._draft_timer.start()
        self._spin()

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802 - Qt override
        super().hideEvent(event)
        # Wanting none drops the draft too.
        self._draft_timer.stop()
        self._draft_words = None
        self._draft_waiting = False
        self._awaiting = False
        self._portraits.want(())
        self.spinner.spin(False)
        if not event.spontaneous():
            self.closed.emit()

    # -- what is shown ---------------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        self._data = None
        self._stock = sprite_properties.stock(workspace.project)
        self._palette_from = {}
        self._level_headers.set_workspace(workspace)
        self._draft = Draft(self.sprite)
        self.property_sections.forget_graphics()
        # Pictures that changed while it showed no workspace were not heard.
        self._draw_icons()

    def _leaving(self) -> None:
        self._level_headers.set_workspace(None)
        self._awaiting = False
        self._draft_timer.stop()
        self._draft_words = None
        self._draft_waiting = False
        self.spinner.spin(False)

    def refill(self) -> None:
        """Activated: read the sprites folder and the patches again, which
        are edited outside the window; the catalog follows a folder, the
        nicknames, the coded new command sprites or the changers where they
        read otherwise."""
        project = self.project
        held = {sprite.id: sprite for sprite in custom_sprites.readable(project)}
        if (
            held != dict(sprite_catalog.customs())
            or project.sprite_nicknames != dict(sprite_catalog.nicknames())
            or custom_sprites.coded(project) != sprite_catalog.coded()
            or sprite_graphics_changers.ids(self._workspace)
            != sprite_catalog.changers()
            or unpatched(self._workspace) != sprite_catalog.unpatched()
        ):
            self.sprites_changed.emit()
        self.refresh()

    @property
    def project(self) -> Project:
        return self._workspace.project

    def _held(self) -> Held:
        """What the project holds for the sprite shown, as last read."""
        return Held(
            self._files.get(self.sprite),
            self.project.sprite_nicknames.get(self.sprite, ""),
            self.properties,
            self._changers.row_of(self.sprite, self._patches),
        )

    @property
    def _changing(self) -> Changing:
        """What the kind of changer the sprite shown may be has of its own."""
        layer1 = self.sprite in layer1_changers.IDS
        return LAYER1_GRAPHICS if layer1 else SPRITE_GRAPHICS

    def _shown_changers(self) -> Changers:
        on, tables = custom_sprites.is_on(self.project), self._changers
        if tables.sprite is None or self.sprite in layer1_changers.IDS:
            return Changers(on, error=tables.error_of(self.sprite))
        patched = tables.row_of(sprite_graphics_changers.FIRST, self._patches) is None
        return Changers(on, tables.sprite[0], patched, tables.free(self._patches))

    def _reread(self) -> None:
        """Read the folders and the files again, and show them."""
        project = self.project
        self._files = {}
        for row in custom_sprites.listed(project):
            try:
                self._files[sprite_id(row.path)] = row
            except CustomSpriteError:
                continue
        self._patches = patches.listed(project)
        self._coded = frozenset(
            id for id in NEW_COMMANDS if custom_sprites.supplied(self._patches, id)
        )
        self._unbuilt = custom_sprites.unbuilt(project, self._patches)
        self._changers = ChangerTables.read(self._workspace)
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
                    self.property_sections.fill_shapes(shapes)
            self._edited = (
                frozenset()
                if self.properties is None
                else sprite_properties.edited(self.properties, self._stock)
            )
            self.property_sections.forget_graphics()
        self._read_palettes()
        self._name_rows()
        self.error_line.setText(self.error)
        self.error_line.setVisible(bool(self.error))
        self.split.setEnabled(self.properties is not None)
        self._show_sprite()

    def _read_palettes(self) -> None:
        """Read the sprite colors again where a file they come from
        reads otherwise."""
        read = self._workspace.read_file
        if self._palette_from and all(
            read(path) == data for path, data in self._palette_from.items()
        ):
            return
        seen = {}

        def reading(path):
            seen[path] = read(path)
            return seen[path]

        self._colors = sprite_previews.sprite_colors(reading)
        self._palette_from = seen

    def _name_rows(self) -> None:
        """Name and tag each row as the catalog and the folder have it
        now, bold where its words or its row as a Graphic/Palette Changer are
        not the stock ones; a row that reads as it did is left alone, so the
        list does not move."""
        files = frozenset(self._files)
        bold = self._edited.union(self._changers.edited_layer1)
        for sprite in IDS:
            item = self.list.item(sprite)
            named = sprite_catalog.named(sprite)
            if item.text() != named:
                item.setText(named)
            said = tag(sprite, files, self._coded, sprite_catalog.changers())
            if item.data(TAG_ROLE) != said:
                item.setData(TAG_ROLE, said)
            font = item.font()
            if font.bold() != (sprite in bold):
                font.setBold(sprite in bold)
                item.setFont(font)
        self._changed = changed_ids(
            bold.union(self._changers.edited_sprite),
            files,
            self.project.sprite_nicknames,
            self._patches,
        )
        self._hide_filtered(self.search.text())

    def _show_sprite(self) -> None:
        """Show the selected sprite as its pending changes have it: a
        special one has only its header, its nickname, a changer's row and
        its patches. The header shows what is applied."""
        sprite = self.sprite
        held = self._held()
        self._draft.prune(held)
        normal = sprite < SPRITES
        self.name.setText(sprite_catalog.named(sprite))
        self.description.setText(sprite_catalog.info(sprite).description)
        self.type_panel.show_sprite(
            self._workspace,
            sprite,
            held,
            self._draft,
            self._patches,
            self._shown_changers(),
        )
        changer = self._draft.shown_changer(held)
        self._show_changer(changer)
        self.patch_rows.show_patches(
            self.project,
            sprite,
            held.found,
            self._patches,
            self._unbuilt,
            changer if custom_sprites.is_on(self.project) else None,
        )
        self.advanced.setEnabled(normal)
        self._show_sections()
        stock = layer1_changers.row_of(layer1_changers.STOCK, sprite)
        self.reset_button.setToolTip(RESET_TIP if stock is None else RESET_CHANGER_TIP)
        if not normal:
            self._same_row.hide()
            self.reset_button.setEnabled(changer not in (None, stock) and bool(stock))
            self._draw_picture()
            self._show_pending()
            return
        custom = self._draft.shown_custom(held)
        base = None if custom is None else custom.clones
        self._same_row.setVisible(base is not None)
        if base is not None:
            self.same_as.setText(f"Same as {sprite_catalog.named(base)}.")
            self.go_to_base.setToolTip(f"Show {sprite_catalog.named(base)}.")
        if self.properties is None:
            self.reset_button.setEnabled(False)
            self._draw_picture()
            self._show_pending()
            return
        self.property_sections.fill_graphics_files(self._workspace)
        if custom is not None:
            self.property_sections.fill_graphics_choice(self._workspace, custom)
        self._show_values()

    def _show_changer(self, changer: Row) -> None:
        """Show the row the sprite shown has as a changer, in its kind's
        section; ``None`` for none."""
        model = None if changer is None else changers_of(self.sprite)
        choices = None if changer is None else self._header_choices()
        for section in (self.changer_section, self.layer1_section):
            section.setVisible(section.model is model)
            if section.model is model:
                section.show_row(
                    self._workspace,
                    changer,
                    self._changing.drawn_in(self._colors, model.palette(changer)),
                    choices,
                    self._matches(changer, choices),
                    self._changer_locked(changer),
                )

    def _changer_locked(self, changer: tuple[int, ...]) -> str:
        """Why the changer shown stays as it is; ``""`` where it may change.
        An edited one may, a patch beside it or not: it is put back so."""
        patched = custom_sprites.sprite_patches(self._patches, self.sprite)
        if patched and changers_of(self.sprite).leaves_patch(self.sprite, changer):
            return LOCKED
        return "" if custom_sprites.is_on(self.project) else FEATURE_OFF

    def _matches(self, changer: tuple[int, ...], choices: HeaderChoices) -> Matches:
        """The palettes the levels pair the tileset of ``changer``'s files
        with, whichever of the tilesets with those files each has. Of Layer
        1's only those outside World 6, where a tileset may be other files and
        a palette other colors."""
        stage_map = self._editors.stage_map
        files = changers_of(self.sprite).files(changer)
        held = {at for at, one in enumerate(choices.tilesets) if one == files}
        headers = self._level_headers.held()
        found = ()
        if choices.unread:
            tip = choices.unread
        elif not held:
            tip = MATCHES_NO_TILESET
        elif headers is None:
            unread = self._level_headers.unread
            tip = MATCHES_READING if unread is None else MATCHES_UNREAD
        else:
            found = paired_palettes(
                headers,
                self._colors.header_bits,
                self._changing.tileset_field,
                held,
                False,
                stage_map,
            )
            tip = MATCHES_TIP if found else MATCHES_NONE
        return Matches(found, tip, stage_map)

    def _headers_moved(self) -> None:
        """The levels' headers landed, or are to be read again."""
        if self.isVisible():
            self._show_changer(self._draft.shown_changer(self._held()))

    def _header_choices(self) -> HeaderChoices:
        """What the tileset and palette dropdowns of the changer shown offer,
        made again where what names them moved."""
        unread = ""
        colors = self._colors
        changing = self._changing
        tileset, palette = changing.tileset_field, changing.palette_field
        try:
            tilesets = changing.model.tilesets(self._workspace)
        except (GraphicsError, OSError) as error:
            tilesets, unread = (), TILESETS_UNREAD.format(error=error)
        offered = changing.palettes(colors)
        headers = self._level_headers.held()
        made_from = (
            tilesets,
            unread,
            colors,
            headers,
            self._level_headers.unread,
            self._editors.stage_map,
        )
        made = self._choices.get(tileset)
        if made is not None and made[0] == made_from:
            return made[1]
        used = None if headers is None else usage(headers, colors.header_bits)

        def names(index: int, count: int) -> tuple[str, ...]:
            info = header_catalog.field(index)
            width = position(index, colors.header_bits)[1]
            levels = None if used is None else used[index]
            return tuple(
                self._level_headers.value_text(info, value, width, levels)
                for value in range(count)
            )

        choices = HeaderChoices(
            tilesets,
            names(tileset, len(tilesets)),
            unread,
            offered,
            names(palette, len(offered)),
        )
        self._choices[tileset] = made_from, choices
        return choices

    def _show_values(self) -> None:
        """Show the tables' words as pending, and what is drawn from them."""
        held, draft = self._held(), self._draft
        words = {table: draft.word(held, table) for table in TABLES}
        found = draft.derived(held)
        self.property_sections.show_words(words, () if found is None else found.tables)
        colors = self._colors.rows[
            self.property_sections.field_of("palette").get(words[PRIORITY])
        ]
        self.swatches.show_colors(colors, PALETTE_TIP)
        self.property_sections.show_graphics(
            self._workspace, words[GFX_FILE] & 0xFF, colors
        )
        self.property_sections.show_spit(self._workspace, words[SPIT_GRAPHIC], colors)
        self.reset_button.setEnabled(draft.differs_from(held, self._stock))
        self._draw_picture()
        self._show_pending()
        self._draft_timer.start()
        self._spin()

    def _show_pending(self) -> None:
        draft = self._draft
        pending = draft.pending
        self.apply_button.setEnabled(pending)
        self.discard_button.setEnabled(pending)
        undo, redo = draft.undo_name, draft.redo_name
        self.undo_button.setEnabled(undo is not None)
        self.undo_button.setToolTip(NO_UNDO if undo is None else f"Undo {undo}")
        self.redo_button.setEnabled(redo is not None)
        self.redo_button.setToolTip(NO_REDO if redo is None else f"Redo {redo}")

    def _filter(self, query: str) -> None:
        self._hide_filtered(query)
        self._want()

    def _unused_only_toggled(self, on: bool) -> None:
        save_bool_setting(UNUSED_ONLY_KEY, on)
        self._filter(self.search.text())

    def _edited_only_toggled(self, on: bool) -> None:
        save_bool_setting(EDITED_ONLY_KEY, on)
        self._filter(self.search.text())

    def _hide_filtered(self, query: str) -> None:
        """Hide the rows whose text, tag and stock name do not hold every
        word of ``query``, while Unused only is on those not free, and
        while Edited only is on those the project does not change. A row
        already as it should be is left alone: hiding one lays the
        list out again."""
        free = (UNUSED_TAG, EMPTY_TAG)
        unused_only = self.unused_only.isChecked()
        edited_only = self.edited_only.isChecked()
        for sprite in IDS:
            item = self.list.item(sprite)
            said = item.data(TAG_ROLE) or ""
            stock = (
                sprite_catalog.bundled(sprite).name
                if sprite_catalog.nickname(sprite)
                else ""
            )
            hidden = (
                (unused_only and said not in free)
                or (edited_only and sprite not in self._changed)
                or not holds_words(f"{item.text()} {said} {stock}", query)
            )
            if item.isHidden() != hidden:
                item.setHidden(hidden)

    def _chosen(self, row: int) -> None:
        if row < 0 or self._returning:
            return
        if row != self.sprite and not self.settle():
            # Cancel: the sprite stays, and so does its row.
            self._returning = True
            try:
                self.list.setCurrentRow(self.sprite)
            finally:
                self._returning = False
            return
        if row != self._draft.sprite:
            self._draft = Draft(row)
        if row != self.sprite:
            self._drop_draft()
            self._awaiting = False
        self.sprite = row
        self._show_sprite()
        self._want()

    def _in_view(self, item: QListWidgetItem) -> bool:
        """Whether ``item``'s row shows whole, top to bottom, in the list."""
        rect = self.list.visualItemRect(item)
        return (
            not item.isHidden()
            and rect.top() >= 0
            and rect.bottom() <= self.list.viewport().rect().bottom()
        )

    def select(self, sprite: int) -> None:
        """Show ``sprite`` in the list and on the right, once what is
        pending is settled (:meth:`settle`). The list scrolls only where
        its row is not in view."""
        if sprite != self.sprite and not self.settle():
            return
        item = self.list.item(sprite)
        if item.isHidden():
            self.unused_only.setChecked(False)
            self.edited_only.setChecked(False)
            self.search.clear()
        self.list.setCurrentRow(sprite)
        if not self._in_view(item):
            self.list.scrollToItem(item)

    def _go_to_base(self) -> None:
        self.select(self._draft.shown_custom(self._held()).clones)

    # -- the pending changes ---------------------------------------------------

    def _commit(self, field: Field, value: int) -> None:
        """Make ``field`` of the sprite shown ``value``, pending: one step,
        which a number's next changes join until it is left."""
        merge = field if field.kind is Kind.NUMBER else None
        with self._draft.step(CHANGE_STEP.format(field=field.label), merge):
            self._draft.set_field(self._held(), field, value)
        self._show_values()

    def reset_sprite(self) -> None:
        """Make the sprite's own words the stock ones, or a Graphic/Palette
        Changer's row, pending."""
        if self.sprite in layer1_changers.IDS:
            stock = layer1_changers.row_of(layer1_changers.STOCK, self.sprite)
            self._change_row(stock, RESET_STEP)
            return
        with self._draft.step(RESET_STEP):
            self._draft.reset(self._held(), self._stock)
        self._show_values()

    def _graphics_chosen(self, number: int) -> None:
        sprite = self.type_panel.sprite
        chosen = None if number == OWN_GRAPHICS else number
        if chosen != sprite.graphics:
            with self._draft.step(GRAPHICS_STEP):
                self._draft.set_custom(self._held(), replace(sprite, graphics=chosen))
            self._show_sprite()

    def _word_chosen(self, at: int, word: int) -> None:
        """Make the word at ``at`` of a changer's row, a slot's or the
        palette's, ``word``, pending."""
        row = self._draft.shown_changer(self._held())
        self._change_row(
            (*row[:at], word, *row[at + 1 :]),
            SLOT_STEP.format(slot=changers_of(self.sprite).WORD_NAMES[at]),
        )

    def _tileset_chosen(self, number: int) -> None:
        """Make a changer's slots load tileset ``number``'s files, pending,
        and leave its palette."""
        row = self._draft.shown_changer(self._held())
        model = changers_of(self.sprite)
        files = self._header_choices().tilesets[number]
        self._change_row(
            (*files, model.palette(row)),
            TILESET_STEP.format(slots=model.TILES, number=f"${number:02X}"),
        )

    def _change_row(self, row: tuple[int, ...], step: str) -> None:
        """Make a changer's row ``row``, pending, as the step ``step``."""
        held = self._held()
        if row != self._draft.shown_changer(held):
            with self._draft.step(step):
                self._draft.set_changer(held, row)
            self._show_sprite()

    def clone_changer(self) -> None:
        """Clone: once what is pending is settled, show the lowest free ID as
        a clone with this changer's files and palette, pending."""
        if not self.settle():
            return
        source, row = self.sprite, self._held().changer
        id = self._changers.free(self._patches)
        self.select(id)
        with self._draft.step(CLONED_STEP.format(id=spelled(source))):
            self._draft.set_changer(self._held(), row)
        self._show_sprite()

    def _edit_graphics(self, file: GraphicsFile) -> None:
        """Ask for the Pixel Editor on ``file``, under the pending Palette
        row as the current level has it."""
        word = self._draft.word(self._held(), PRIORITY)
        row = self.property_sections.field_of("palette").get(word)
        self.graphics_requested.emit(
            file, graphics_rows.row_name(palettes.BACKGROUND_ROWS + row)
        )

    # -- undo and redo ---------------------------------------------------------

    def use_project_actions(self, undo: QAction, redo: QAction, save: QAction) -> None:
        """Let the keys fall through to the project's ``undo`` and ``redo``
        while the draft has no step that way, and offer ``save``."""
        self._project_undo, self._project_redo = undo, redo
        self.addAction(save)

    def _add_key(self, key: QKeySequence.StandardKey, act) -> None:
        action = QAction(self)
        action.setShortcuts(key)
        action.triggered.connect(act)
        self.addAction(action)

    def undo(self) -> None:
        """Take back the draft's last step."""
        self._draft.undo(self._held())
        self._show_sprite()

    def redo(self) -> None:
        """Make the step :meth:`undo` took back again."""
        self._draft.redo(self._held())
        self._show_sprite()

    def _undo_key(self) -> None:
        if self._draft.undo_name is not None:
            self.undo()
        elif self._project_undo is not None:
            self._project_undo.trigger()

    def _redo_key(self) -> None:
        if self._draft.redo_name is not None:
            self.redo()
        elif self._project_redo is not None:
            self._project_redo.trigger()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        """Keep Undo and Redo from a spin box's own text undo, so they reach
        the window's."""
        if event.type() == QEvent.Type.ShortcutOverride and isinstance(
            event, QKeyEvent
        ):
            for key in (QKeySequence.StandardKey.Undo, QKeySequence.StandardKey.Redo):
                if event.matches(key):
                    return True
        return super().eventFilter(watched, event)

    def apply(self) -> bool:
        """Write the sprite's pending changes; going stock, and emptying a
        changer, is asked first.
        ``False`` where that was cancelled or a write was refused, which is
        said: what was written before it stays, the rest stays pending."""
        draft, held = self._draft, self._held()
        if not draft.pending:
            return True
        if draft.going_stock(held):
            question, detail = self.type_panel.stock_question()
            if not self._confirm(question, detail, MAKE_STOCK):
                return False
        if draft.going_empty(held):
            question, detail = self.type_panel.empty_question()
            if not self._confirm(question, detail, MAKE_EMPTY):
                return False
        # Its picture follows what is written to the build: awaited before
        # the write, which may already bring it.
        self._awaiting = self.sprite < SPRITES and draft.builds
        try:
            done = sprite_draft.apply(
                draft, self._workspace, held, self._patches, self.sprites_changed.emit
            )
        except Refused as refused:
            applied = refused.applied
            if not (applied.file or applied.words):
                self._awaiting = False
            self.written = self.written or applied.file
            self._alert(refused.message, str(refused.error))
            self.refresh()
            return False
        self.written = self.written or done.file
        self._draft = Draft(self.sprite)
        self.refresh()
        self._want_draft()
        return True

    def discard(self) -> None:
        """Drop the sprite's pending changes, and show what the project
        holds."""
        self._draft = Draft(self.sprite)
        self._show_sprite()
        self._want_draft()

    def settle(self) -> bool:
        """Ask what to do with the sprite's pending changes, if any: Apply,
        Discard or Cancel. ``True`` to go on: nothing was pending, they were
        applied, or dropped."""
        if not self._draft.pending:
            return True
        id = self.sprite
        answer = self._ask_pending(
            PENDING_QUESTION.format(
                sprite=f"{spelled(id)} {sprite_catalog.info(id).name}"
            )
        )
        if answer is None:
            return False
        if answer == APPLY:
            return self.apply()
        self.discard()
        return True

    def _ask_pending(self, message: str) -> int | None:
        """:func:`~shiny_egg.ui.messages.ask_pending`; a method so a test can
        answer."""
        return ask_pending(self, message)

    def reject(self) -> None:
        """Close, once what is pending is settled: Close, Esc, and the title
        bar's close, which Qt sends here."""
        if self.settle():
            super().reject()

    def _wrote(self, builds: bool) -> None:
        """A patch was written: ``builds`` where it changes what the next
        build applies."""
        self.written = self.written or builds
        self.sprites_changed.emit()
        self.refresh()

    def open_folder(self) -> None:
        show_folder(self.project.sprites_dir, "sprites folder", self._alert)
