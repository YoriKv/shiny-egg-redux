"""Project > Sprites' Patch section: one sprite ID's sprite patches, stock
or custom alike, each with its status in a few words, Open and Delete
(asked first); and Create Patch, which makes an enabled sprite patch from
its template (:func:`shiny_egg.patches.new`) and opens it, shown while the ID
has no patch. An empty normal ID that is not custom has no code to patch, so
Create Patch says why it is off, as a clone's does, the first Sprite
Graphics Changer's while it loads anything and a Graphic/Palette Changer's
while it is edited; else a patch takes that ID
from the changer, which is said. Any other special ID, a new command sprite's
included, always has it. A new command sprite's delete question says how
often the levels place it. Each is written as it is asked for, never pending.

``docs/editor/sprites-window.md`` is the design.
"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from shiny_egg import (
    custom_sprites,
    layer1_changers,
    patches,
    sprite_catalog,
    sprite_graphics_changers,
)
from shiny_egg.changer_kinds import changers_of
from shiny_egg.custom_sprite_choices import Census, times
from shiny_egg.project import Project
from shiny_egg.sprite_draft import REFUSALS
from shiny_egg.ui.messages import note, push_button
from shiny_egg.ui.write_through import WriteThroughDialog
from yi_tools.custom_sprites import STUB
from yi_tools.custom_sprites import slot as slot_of
from yi_tools.patches import SPRITE
from yi_tools.sprite_graphics_changer import Row

#: A patch's status, by whether it is on.
ON, OFF = "On", "Off"
#: Said after On while the cartridge does not hold it yet.
UNBUILT = "In the cartridge at the next build."
BROKEN = "Won't build"
NO_SLOT = "Make it custom first: no sprite has this ID."
UNREADABLE = "Its file can't be read."
CHANGER = (
    "A Sprite Graphics Changer has its own code: it takes no patch while it loads "
    "files or a palette."
)
CLONE = "A Sprite Graphics Changer has its own code: a clone takes no patch."
LAYER1 = (
    "A Graphic/Palette Changer with files or a palette of your own takes no "
    "patch: Reset Sprite puts the original game's back."
)
#: Said beside Create Patch while the first changer loads nothing, and while a
#: Graphic/Palette Changer is not edited.
TAKES = "A patch makes this ID your own command sprite, not a changer."


def status(row: patches.ProjectPatch, unbuilt: bool) -> str:
    """``row``'s status in a few words: on, off, or why it won't build."""
    if row.problem:
        return BROKEN
    if not row.enabled:
        return OFF
    return f"{ON}. {UNBUILT}" if unbuilt else ON


class SpritePatchRows(QWidget):
    """The sprite patches of one ID. ``asks`` is the window, whose modals it
    asks, opens and warns through; ``placed`` counts the records of the
    project's levels of an ID."""

    #: A patch was made or deleted; ``True`` when what the next build
    #: applies changed: an enabled patch.
    wrote = Signal(bool)

    def __init__(self, asks: WriteThroughDialog, placed: Census) -> None:
        super().__init__()
        self._asks = asks
        self._placed = placed
        self._project: Project | None = None
        self.id = 0
        self.rows: tuple[patches.ProjectPatch, ...] = ()
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        self._grid_holder = QWidget()
        self.grid = QGridLayout(self._grid_holder)
        self.grid.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self._grid_holder)
        self.none = note("No patch changes its code.")
        column.addWidget(self.none)
        self.create = push_button(
            "&Create Patch",
            self.create_patch,
            "Make a patch of its code from a template, and open it.",
        )
        self.why = note()
        # As wide as its text, not the column.
        self._create_row = QWidget()
        create_row = QHBoxLayout(self._create_row)
        create_row.setContentsMargins(0, 0, 0, 0)
        create_row.addWidget(self.create)
        create_row.addStretch(1)
        column.addWidget(self._create_row)
        column.addWidget(self.why)

    def show_patches(
        self,
        project: Project,
        id: int,
        found: custom_sprites.ProjectSprite | None,
        listed: tuple[patches.ProjectPatch, ...],
        unbuilt: frozenset[int],
        changer: Row,
    ) -> None:
        """Show ``id``'s patches among ``listed``; ``found`` is its file, and
        ``changer`` the row it is shown with as a changer that may be
        edited."""
        self._project, self.id = project, id
        self.rows = custom_sprites.sprite_patches(listed, id)
        while self.grid.count():
            gone = self.grid.takeAt(0).widget()
            gone.hide()
            gone.deleteLater()
        for at, row in enumerate(self.rows):
            name = QLabel(row.name)
            name.setToolTip(row.problem or row.path.name)
            self.grid.addWidget(name, at, 0)
            self.grid.addWidget(note(status(row, id in unbuilt)), at, 1)
            self.grid.addWidget(
                push_button("Open", lambda r=row: self.open_patch(r)), at, 2
            )
            self.grid.addWidget(
                push_button("Delete", lambda r=row: self.delete_patch(r)), at, 3
            )
        self.grid.setColumnStretch(1, 1)
        self._grid_holder.setVisible(bool(self.rows))
        self.none.setVisible(not self.rows)
        why = ""
        if found is not None and found.sprite is None:
            why = UNREADABLE
        elif found is None and id < sprite_catalog.SPECIAL and slot_of(id).kind == STUB:
            why = NO_SLOT
        elif changer is not None and not changers_of(id).leaves_patch(id, changer):
            if id in layer1_changers.IDS:
                why = LAYER1
            else:
                why = CHANGER if id == sprite_graphics_changers.FIRST else CLONE
        self.create.setEnabled(not why)
        self._create_row.setVisible(not self.rows)
        said = why or (TAKES if changer is not None else "")
        self.why.setText(said)
        self.why.setVisible(bool(said) and not self.rows)

    def create_patch(self) -> None:
        """Make an enabled sprite patch of the ID from its template, and
        open it."""
        name = f"{sprite_catalog.info(self.id).name} code"
        try:
            made = patches.new(self._project, name, SPRITE, (self.id,), on=True)
        except REFUSALS as error:
            self._asks._alert(f"{name} could not be made.", str(error))
            return
        self.wrote.emit(True)
        self.open_patch(made)

    def open_patch(self, row: patches.ProjectPatch) -> None:
        if not self._asks._open(row.path):
            self._asks._alert(f"{row.path.name} could not be opened.", str(row.path))

    def delete_patch(self, row: patches.ProjectPatch) -> None:
        detail = f"Deletes {row.path.name}."
        if self.id in sprite_catalog.NEW_COMMANDS and (
            placed := len(self._placed(self.id))
        ):
            detail += f" Placed {times(placed)} in levels."
        if not self._asks._confirm(f"Delete the patch {row.name}?", detail, "Delete"):
            return
        try:
            patches.remove(self._project, row.id)
        except REFUSALS as error:
            self._asks._alert(f"{row.name} could not be deleted.", str(error))
            return
        self.wrote.emit(row.enabled)
