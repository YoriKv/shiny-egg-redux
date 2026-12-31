"""The top of Project > Sprites' right side: whether a normal sprite ID is
stock or custom, and a custom sprite's kind, the sprite it clones, its name
and its description; a special sprite ID has its nickname, and, with Custom
sprites on, a new command sprite its **Type**, Empty or a clone of the Sprite
Graphics Changer, and a changer the **Clone** button. Each choice
is a pending change of the window's :class:`~shiny_egg.sprite_draft.Draft`,
written when the window applies it.

**Type** Custom makes a stock sprite's custom sprite with its own behavior
under the stock name, a free slot's with no base under a default name; an
ID :func:`shiny_egg.custom_sprite_choices.ids` refuses keeps the dropdown
disabled, with why. Stock deletes the file once applied, asked first
(:meth:`SpriteTypePanel.stock_question`). **Kind** Clone waits for **Clone
of** before anything is pending. A new kind or base takes its own graphics
file again. **Name**, **Description** and a stock sprite's **Nickname**,
kept in the project file, are pending as typed; becoming custom starts the
Name from the nickname.

``docs/editor/sprites-window.md`` is the design.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QWidget,
)

from shiny_egg import (
    custom_sprite_choices,
    custom_sprites,
    patches,
    sprite_catalog,
    sprite_graphics_changers,
)
from shiny_egg.custom_sprite_choices import Census
from shiny_egg.project import NICKNAME_LENGTH
from shiny_egg.sprite_draft import (
    AS_IS,
    CLONE_STEP,
    DESCRIPTION_STEP,
    HAS_PATCH,
    KIND_STEP,
    NAME_STEP,
    NICKNAME_STEP,
    REFUSALS,
    TYPE_STEP,
    Draft,
    Held,
    made_custom,
    switched_off,
)
from shiny_egg.ui.catalog_panel import thumbnail, thumbnail_box
from shiny_egg.ui.messages import note, push_button
from shiny_egg.ui.searchable_combo import StillComboBox
from shiny_egg.ui.theme import follow_theme, paint_error
from shiny_egg.workspace import Reads
from yi_tools.custom_sprites import STOCK, STUB, CustomSprite, spelled
from yi_tools.custom_sprites import slot as slot_of
from yi_tools.features import CUSTOM_SPRITES
from yi_tools.sprite_graphics_changer import Row

__all__ = ["REFUSALS", "SpriteTypePanel"]

STOCK_TYPE = "Stock"
#: The first Type entry of an ID no stock sprite has.
EMPTY_TYPE = "Empty"
CUSTOM_TYPE = "Custom"
CLONE = "clone"
OWN = "own"
NO_CODE = "none"
#: Each kind, by its entry's data.
KINDS = {
    CLONE: ("Clone", "It behaves as another sprite."),
    OWN: ("Original behavior", "It keeps this ID's own behavior."),
    NO_CODE: ("No code", "It does nothing until a patch gives it code."),
}
PICK_BASE = "Pick the sprite it copies."
#: The width the Clone of dropdown is sized for.
BASE_SAMPLE = "$1B9  Winged Cloud With Bandit MM"
#: The button that makes a sprite stock, once asked.
MAKE_STOCK = "Make Stock"
#: The button that empties a clone, once asked.
MAKE_EMPTY = "Make Empty"
#: A new command sprite's Type as a clone of the first changer.
CHANGER_TYPE = f"Clone of $1F5 {sprite_catalog.CHANGER.name}"
#: Beside Clone: what it makes, and why it is disabled.
CLONE_SAID = (
    "Need another set of files or palette? Makes {id} a changer of its own, "
    "starting with these."
)
CLONE_UNAPPLIED = "Apply this clone first."
#: Said of the first changer's ID while the feature is off.
FEATURE_OFF = (
    f"{CUSTOM_SPRITES.name} in Project > Features makes this ID a sprite "
    f"that changes a level's sprite graphics."
)


@dataclass(frozen=True)
class Changers:
    """What the panel shows of the project's changers."""

    #: Whether the feature is on.
    on: bool = False
    #: ``$1F5``'s row, which a new clone starts with.
    first: Row = None
    #: Whether a sprite patch has ``$1F5``, which is no changer then.
    patched: bool = False
    #: The ID Clone makes; ``None`` for none free.
    free: int | None = None
    #: Why the table with the shown ID's row cannot be read, a
    #: Graphic/Palette Changer's too; ``""`` for nothing.
    error: str = ""


class SpriteTypePanel(QWidget):
    """One sprite ID's type and custom sprite, or a special sprite's
    nickname, as its :class:`~shiny_egg.sprite_draft.Draft` shows them.
    ``placed`` counts the records of the project's levels of an ID;
    ``portraits`` gives the bases' pictures."""

    #: A choice changed the draft: the window shows it again.
    edited = Signal()
    #: A line was typed into: the draft changed, and nothing else shown.
    typed = Signal()
    #: Clone was clicked: the window makes the clone and shows it.
    clone_asked = Signal()

    def __init__(self, portraits, placed: Census) -> None:
        super().__init__()
        self._portraits = portraits
        self._placed = placed
        self._reads: Reads | None = None
        self.id = 0
        self._held = Held(None, "", None)
        self._draft = Draft(0)
        #: The ID whose Kind is Clone while no base is picked yet.
        self._cloning: int | None = None
        #: The patches as listed, which Stock switches off.
        self._patches: tuple[patches.ProjectPatch, ...] = ()
        self._changers = Changers()

        self.type_box = StillComboBox(f"{CHANGER_TYPE} MM")
        self.type_box.activated.connect(self._type_chosen)
        self.type_reason = note()
        self.replacing = note()
        self.kind_box = StillComboBox("Original behavior MM")
        self.kind_box.activated.connect(self._kind_chosen)
        self.clone_box = StillComboBox(BASE_SAMPLE)
        self.clone_box.setIconSize(thumbnail_box(1))
        self.clone_box.activated.connect(self._base_chosen)
        self.pick = note(PICK_BASE)
        self.nickname = QLineEdit()
        self.nickname.setMaxLength(NICKNAME_LENGTH)
        self.nickname.setToolTip("Your own name for it, shown in every list.")
        self.nickname.textEdited.connect(self._nickname_typed)
        self.nickname.editingFinished.connect(lambda: self._draft.seal())
        self.name = QLineEdit()
        self.name.textEdited.connect(self._name_typed)
        self.name.editingFinished.connect(self._name_done)
        self.description = QLineEdit()
        self.description.textEdited.connect(self._description_typed)
        self.description.editingFinished.connect(lambda: self._draft.seal())
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setForegroundRole(QPalette.ColorRole.WindowText)
        follow_theme(self, lambda: paint_error(self.error, True))
        paint_error(self.error, True)

        self.clone_button = push_button("Clon&e", self.clone_asked.emit)
        self.clone_reason = note()
        clone_row = QHBoxLayout()
        clone_row.addWidget(self.clone_button)
        clone_row.addWidget(self.clone_reason, 1)
        self._clone_row = QWidget()
        self._clone_row.setLayout(clone_row)
        clone_row.setContentsMargins(0, 0, 0, 0)
        self.feature_off = note(FEATURE_OFF)

        type_row = QHBoxLayout()
        type_row.addWidget(self.type_box)
        type_row.addWidget(self.type_reason, 1)
        self._type_row = QWidget()
        self._type_row.setLayout(type_row)
        type_row.setContentsMargins(0, 0, 0, 0)
        self.form = QFormLayout(self)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.form.addRow("&Type:", self._type_row)
        self.form.addRow(self.replacing)
        self.form.addRow(self.error)
        self.form.addRow("Nic&kname:", self.nickname)
        self.form.addRow("&Kind:", self.kind_box)
        self.form.addRow("Clone &of:", self.clone_box)
        self.form.addRow(self.pick)
        self.form.addRow("&Name:", self.name)
        self.form.addRow("&Description:", self.description)
        self.form.addRow("", self._clone_row)
        self.form.addRow(self.feature_off)

    # -- what is shown ---------------------------------------------------------

    @property
    def found(self):
        """The ID's file as listed; ``None`` for a stock sprite."""
        return self._held.found

    @property
    def sprite(self) -> CustomSprite | None:
        """The custom sprite shown, pending or held; ``None`` for none or a
        file that cannot be read."""
        return self._draft.shown_custom(self._held)

    def show_sprite(
        self,
        reads: Reads,
        id: int,
        held: Held,
        draft: Draft,
        listed: tuple[patches.ProjectPatch, ...],
        changers: Changers,
    ) -> None:
        """Show ``id`` as ``draft`` lays its changes over ``held``,
        ``listed`` the project's patches and ``changers`` its Sprite Graphics
        Changers."""
        if id != self.id:
            self._cloning = None
        self._reads, self.id, self._held, self._draft = reads, id, held, draft
        self._patches, self._changers = listed, changers
        self.redraw()

    def redraw(self) -> None:
        """Show the ID as last given."""
        id, held, draft = self.id, self._held, self._draft
        if id >= sprite_catalog.SPECIAL:
            self._show_special()
            return
        self.form.setRowVisible(self._clone_row, False)
        self.form.setRowVisible(self.feature_off, False)
        sprite = self.sprite
        custom = draft.is_custom(held)
        self.form.setRowVisible(self._type_row, True)
        kind = slot_of(id).kind
        self.type_box.clear()
        self.type_box.addItem(EMPTY_TYPE if kind == STUB else STOCK_TYPE, False)
        self.type_box.addItem(CUSTOM_TYPE, True)
        self.type_box.setCurrentIndex(int(custom))
        refusal = "" if held.found is not None else self._refusal()
        self.type_box.setEnabled(not refusal)
        self.type_reason.setText(f"Can't be custom: {refusal}." if refusal else "")
        replaced = not custom and not refusal and kind == STOCK
        if replaced:
            touched = custom_sprite_choices.replacing(id, self._placed)
            self.replacing.setText(touched.short())
            self.replacing.setToolTip("\n\n".join(touched.said()))
        self.form.setRowVisible(self.replacing, replaced)
        unreadable = custom and sprite is None
        self.error.setText(
            f"{held.found.path.name} can't be read: {held.found.problem}"
            if unreadable
            else ""
        )
        self.form.setRowVisible(self.error, unreadable)
        self.form.setRowVisible(self.nickname, not custom)
        if not custom:
            self._show_nickname()
        for widget in (self.kind_box, self.name, self.description):
            self.form.setRowVisible(widget, sprite is not None)
        if sprite is None:
            self.form.setRowVisible(self.clone_box, False)
            self.form.setRowVisible(self.pick, False)
            return
        self.kind_box.clear()
        for key, (text, tip) in KINDS.items():
            if key != OWN or custom_sprite_choices.keeps_own(id):
                self.kind_box.addItem(text, key)
                self.kind_box.setItemData(
                    self.kind_box.count() - 1, tip, Qt.ItemDataRole.ToolTipRole
                )
        shown = self.kind
        self.kind_box.setCurrentIndex(self.kind_box.findData(shown))
        cloning = shown == CLONE
        self.form.setRowVisible(self.clone_box, cloning)
        self.form.setRowVisible(self.pick, cloning and sprite.clones is None)
        if cloning:
            self._fill_bases(sprite.clones)
        for line, text in (
            (self.name, sprite.name),
            (self.description, sprite.description),
        ):
            if not line.hasFocus():
                line.setText(text)

    def _show_nickname(self) -> None:
        name = sprite_catalog.bundled(self.id).name
        if (
            self.id in sprite_graphics_changers.IDS
            and self._draft.shown_changer(self._held) is not None
        ):
            # A clone not applied yet is not the catalog's.
            name = sprite_catalog.CHANGER.name
        self.nickname.setPlaceholderText(name)
        if not self.nickname.hasFocus():
            self.nickname.setText(self._draft.shown_nickname(self._held))

    def _show_special(self) -> None:
        """A special sprite: its nickname, with no custom sprite; and what the
        project's changers add for a new command sprite."""
        for row in (
            self.replacing,
            self.kind_box,
            self.clone_box,
            self.pick,
            self.name,
            self.description,
        ):
            self.form.setRowVisible(row, False)
        self.form.setRowVisible(self.nickname, True)
        self._show_nickname()
        self._show_changer()

    def _show_changer(self) -> None:
        """A command sprite as a Sprite Graphics Changer: nothing for the first
        with an enabled sprite patch; Type for one that may be a clone, off
        with why where a sprite patch gives it code; Clone for one that is a
        changer, off with why; or, with the feature off, that it exists. A
        Graphic/Palette Changer has only the error of a table that cannot be
        read."""
        id, held, changers = self.id, self._held, self._changers
        first = id == sprite_graphics_changers.FIRST
        new = changers.on and id in sprite_graphics_changers.IDS
        self.form.setRowVisible(
            self.feature_off,
            first
            and not changers.on
            and not custom_sprites.sprite_patches(self._patches, id),
        )
        self.error.setText(changers.error)
        self.form.setRowVisible(self.error, bool(changers.error))
        typed = new and not first and not changers.error
        self.form.setRowVisible(self._type_row, typed)
        shown = self._draft.shown_changer(held) is not None
        if typed:
            self.type_box.clear()
            self.type_box.addItem(EMPTY_TYPE, False)
            self.type_box.addItem(
                sprite_catalog.CHANGER.name if changers.patched else CHANGER_TYPE, True
            )
            self.type_box.setCurrentIndex(int(shown))
            patched = not shown and bool(
                custom_sprites.sprite_patches(self._patches, id)
            )
            self.type_box.setEnabled(not patched)
            self.type_reason.setText(
                f"Can't be a clone: {HAS_PATCH}." if patched else ""
            )
        self.form.setRowVisible(self._clone_row, new and shown)
        if held.changer is None:
            said, on = CLONE_UNAPPLIED, False
        elif changers.free is None:
            said, on = sprite_graphics_changers.NONE_FREE, False
        else:
            said, on = CLONE_SAID.format(id=spelled(changers.free)), True
        self.clone_reason.setText(said)
        self.clone_button.setEnabled(on)

    @property
    def kind(self) -> str:
        """The kind shown: Clone while one waits for its base."""
        sprite = self.sprite
        if self._cloning == self.id or sprite.clones is not None:
            return CLONE
        return OWN if sprite.keeps_own else NO_CODE

    def _refusal(self) -> str:
        """Why the ID cannot be made custom, in a few words; ``""`` where it
        can."""
        (row,) = [
            row
            for row in custom_sprite_choices.ids(self._reads.project, self._placed)
            if row.id == self.id
        ]
        return row.refusal

    def _fill_bases(self, chosen: int | None) -> None:
        box = self.clone_box
        box.clear()
        for base in custom_sprite_choices.bases(self._reads, self.id):
            box.addItem(self._icon(base), sprite_catalog.named(base), base)
        box.setCurrentIndex(-1 if chosen is None else box.findData(chosen))

    def _icon(self, id: int):
        return thumbnail(self._portraits.image(id), self.devicePixelRatioF(), 1)

    def portrayed(self, id: int) -> None:
        """Draw ``id``'s new picture where Clone of lists it."""
        at = self.clone_box.findData(id)
        if at >= 0:
            self.clone_box.setItemIcon(at, self._icon(id))

    def stock_question(self) -> tuple[str, str]:
        """What Apply asks before it makes the ID stock: the question and
        its detail, in short status text."""
        found, held = self._held.found, self._held.custom
        name = found.path.name if held is None else held.name
        detail = f"Deletes {found.path.name}."
        if held is not None:
            if placed := len(self._placed(self.id)):
                becomes = (
                    "empty"
                    if slot_of(self.id).kind == STUB
                    else f"{sprite_catalog.bundled(self.id).name} again"
                )
                said = custom_sprite_choices.times(placed)
                detail += f" Placed {said}: those become {becomes}."
            if on := switched_off(self._patches, self.id):
                detail += f" Switches off: {', '.join(row.name for row in on)}."
        question = f"Make {spelled(self.id)} {name} stock again?"
        if slot_of(self.id).kind == STUB:
            question = f"Empty {spelled(self.id)} {name}?"
        return question, detail

    def empty_question(self) -> tuple[str, str]:
        """What Apply asks before it makes a clone an empty ID: the question
        and its detail."""
        detail = "Its choice of graphics files and palette is lost."
        if placed := len(self._placed(self.id)):
            said = custom_sprite_choices.times(placed)
            detail += (
                f" Placed {said} in levels: the project won't build until those "
                f"are deleted."
            )
        name = sprite_catalog.info(self.id).name
        return f"Empty {spelled(self.id)} {name}?", detail

    # -- the changes -----------------------------------------------------------

    def _change(self, custom, name: str) -> None:
        with self._draft.step(name):
            self._draft.set_custom(self._held, custom)
        self.edited.emit()

    def _type_chosen(self, row: int) -> None:
        if self.id >= sprite_catalog.SPECIAL:
            self._changer_chosen(self.type_box.itemData(row))
            return
        custom = self.type_box.itemData(row)
        if custom == self._draft.is_custom(self._held):
            return
        self._cloning = None
        if not custom:
            self._change(None, TYPE_STEP)
        elif self._held.found is not None:
            # Back from a pending Stock: the file as it is.
            self._change(AS_IS, TYPE_STEP)
        else:
            nickname = self._draft.shown_nickname(self._held)
            with self._draft.step(TYPE_STEP):
                # The nickname is the new sprite's name, and has no use
                # besides.
                self._draft.nickname = None
                self._draft.set_custom(self._held, made_custom(self.id, nickname))
            self.edited.emit()

    def _changer_chosen(self, clone: bool) -> None:
        """Type of a new command sprite: a clone of the first changer with its
        row as it is now, or a held one as it was; or empty, its nickname
        with it."""
        held, draft = self._held, self._draft
        if clone == (draft.shown_changer(held) is not None):
            return
        with draft.step(TYPE_STEP):
            if not clone:
                draft.set_changer(held, None)
                # An applied clone's name goes with it, as a custom sprite's.
                draft.set_nickname(held, held.nickname if held.changer is None else "")
            elif held.changer is None:
                draft.set_changer(held, self._changers.first)
            else:
                # Back from a pending Empty.
                draft.set_changer(held, AS_IS)
                draft.nickname = None
        self.edited.emit()

    def _kind_chosen(self, row: int) -> None:
        kind = self.kind_box.itemData(row)
        sprite = self.sprite
        if kind == CLONE:
            if sprite.clones is None:
                self._cloning = self.id
                self.redraw()
            return
        self._cloning = None
        base = self.id if kind == OWN else None
        if base == sprite.base:
            self.redraw()
            return
        self._change(replace(sprite, base=base, graphics=None), KIND_STEP)

    def _base_chosen(self, row: int) -> None:
        base = self.clone_box.itemData(row)
        sprite = self.sprite
        self._cloning = None
        if base != sprite.base:
            self._change(replace(sprite, base=base, graphics=None), CLONE_STEP)

    def _nickname_typed(self, text: str) -> None:
        with self._draft.step(NICKNAME_STEP, merge=NICKNAME_STEP):
            self._draft.set_nickname(self._held, text)
        self.typed.emit()

    def _name_typed(self, text: str) -> None:
        name = text.strip()
        if name:
            with self._draft.step(NAME_STEP, merge=NAME_STEP):
                self._draft.set_custom(self._held, replace(self.sprite, name=name))
            self.typed.emit()

    def _name_done(self) -> None:
        self._draft.seal()
        sprite = self.sprite
        if sprite is not None and not self.name.text().strip():
            self.name.setText(sprite.name)

    def _description_typed(self, text: str) -> None:
        with self._draft.step(DESCRIPTION_STEP, merge=DESCRIPTION_STEP):
            self._draft.set_custom(
                self._held, replace(self.sprite, description=text.strip())
            )
        self.typed.emit()
