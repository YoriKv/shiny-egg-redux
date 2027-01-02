"""The sprites a level can be given, to take one in hand.

A filter box and three switches over the catalog's sprites by ID and name,
under a heading per kind, the open project's custom sprites under their own
first (:func:`shiny_egg.sprite_catalog.customs`); a heading hides with its
last row. The window calls :meth:`SpritePanel.refill` when the catalog's
custom sprites change. As the object
list's (:mod:`shiny_egg.ui.object_panel`), a row shows while its text holds
every word typed and it passes each switch that is on: **In this spriteset**
keeps the sprites whose graphics the level's spriteset loads, under its
graphics setting, **Used in this
level** the ones it already places (:mod:`shiny_egg.list_filters`), **Starts
an exit** the ones that start a screen exit
(:data:`shiny_egg.exit_triggers.SPRITES`).

Picking a row arms it in the current tab's
:class:`~shiny_egg.ui.level_editing.LevelEditor`, as the object list does: the
next click on the canvas places it; Shift+click asks for its uses. A level
without a sprite file takes none, and the list is disabled there. The names,
descriptions and kinds are :mod:`shiny_egg.sprite_catalog`'s.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QListWidgetItem, QWidget

from shiny_egg import exit_triggers, sprite_catalog, sprite_neighbors, sprite_regions
from shiny_egg.edit import Item
from shiny_egg.level_settings import shown_graphics
from shiny_egg.list_filters import in_spriteset, spriteset, used_sprites
from shiny_egg.sprite_catalog import SpriteKind
from shiny_egg.sprites import LevelSprite
from shiny_egg.ui.catalog_panel import (
    EXITS_SWITCH,
    SEEK_TIP,
    SOUGHT,
    CatalogPanel,
)
from shiny_egg.ui.editing_kinds import Editors
from shiny_egg.ui.messages import remembered_switch
from shiny_egg.uses import Target

#: The heading of the open project's custom sprites, listed first.
CUSTOM = "Custom"
#: Each kind's heading, in the order the list shows them after it.
HEADINGS = {
    SpriteKind.SPRITE: "Sprites",
    SpriteKind.GENERATOR: "Generators",
    SpriteKind.COMMAND: "Commands",
}

#: Where the switches are remembered.
IN_SPRITESET_KEY = "sprites/in-spriteset"
USED_KEY = "sprites/used"
EXITS_KEY = "sprites/exits"


class SpritePanel(CatalogPanel):
    def __init__(self, editors: Editors, parent: QWidget | None = None) -> None:
        in_spriteset = remembered_switch(
            "In this spriteset",
            (
                "Only sprites whose graphics are loaded by the level's spriteset or by "
                "a Sprite Graphics Changer placed in it."
            ),
            IN_SPRITESET_KEY,
        )
        used = remembered_switch(
            "Used in this level", "Only sprites the level places.", USED_KEY
        )
        exits = remembered_switch(
            EXITS_SWITCH, "Only sprites that start a screen exit.", EXITS_KEY
        )
        super().__init__(
            editors, "Filter by name or ID", in_spriteset, used, exits, parent
        )
        self.in_spriteset = in_spriteset
        #: The graphics setting the list was last narrowed under, while In
        #: this spriteset is on.
        self._graphics: tuple[int | None, ...] | None = None
        #: The Sprite Graphics Changers it was last narrowed under.
        self._changers = sprite_regions.NO_ROWS
        self._fill()
        self._listen()

    def refill(self) -> None:
        """List the catalog's sprites again: its custom sprites changed."""
        self._clear()
        self._fill()
        self._narrow()

    def _fill(self) -> None:
        customs = sprite_catalog.customs()
        groups: dict[str, list[int]] = {CUSTOM: sorted(customs)}
        groups |= {heading: [] for heading in HEADINGS.values()}
        for id in sprite_catalog.offered():
            if id not in customs:
                groups[HEADINGS[sprite_catalog.info(id).kind]].append(id)
        bold = QFont(self.list.font())
        bold.setBold(True)
        for heading, ids in groups.items():
            if not ids:
                continue
            title = QListWidgetItem(heading)
            title.setFlags(Qt.ItemFlag.NoItemFlags)
            title.setFont(bold)
            self.list.addItem(title)
            for id in ids:
                item = QListWidgetItem(sprite_catalog.named(id))
                needs = sprite_neighbors.summary(id)
                lines = [item.text(), needs] if needs else [item.text()]
                item.setToolTip("\n".join([*lines, SEEK_TIP]))
                item.setData(Qt.ItemDataRole.UserRole, id)
                # A nicknamed sprite is still found by its stock name.
                stock = (
                    f" {sprite_catalog.bundled(id).name}"
                    if sprite_catalog.nickname(id)
                    else ""
                )
                item.setData(SOUGHT, f"{item.text()}{stock}")
                self._add_row(item)

    def _follow(self) -> None:
        """Offer sprites while a level is open on its picture, filtered for
        its document as it stands and, while In this spriteset is on, its
        graphics setting, which Level > Level Graphics changes with no other
        document; show no row as picked once no sprite is in hand."""
        editor = self._editors.editor
        document = None if editor is None else editor.document
        graphics = (
            shown_graphics(self._editors.workspace, self._editors.level)
            if document is not None and self.in_spriteset.isChecked()
            else None
        )
        changers = self._editors.sprite_changers
        if (
            document is not self._document
            or graphics != self._graphics
            or changers != self._changers
        ):
            self._document = document
            self._graphics = graphics
            self._changers = changers
            self._narrow()
        self.setEnabled(editor is not None and editor.has_picture)
        self._unpick()

    def _arms(self, armed: Sequence[Item], data: int) -> bool:
        return tuple(armed) == (LevelSprite(data, 0, 0),)

    def _key(self, item: QListWidgetItem) -> int | None:
        return item.data(Qt.ItemDataRole.UserRole)  # None for a heading

    def _has_graphics(self) -> Callable[[int], bool]:
        document = self._document
        if document is None:
            return lambda id: True
        files = spriteset(
            document, shown_graphics(self._editors.workspace, self._editors.level)
        )
        placed = sprite_regions.changers(
            self._changers, (placed.sprite for placed in document.sprites)
        )
        files = sprite_regions.loaded(files, placed)
        return lambda id: in_spriteset(document.sprite_files, files, id)

    def _sift(self) -> None:
        """Show the rows whose text holds every word typed, a ``$`` being the
        ID's, and that pass each switch that is on; and the heading of each
        kind that still has one. Without a document the switches keep
        everything: the list is disabled then."""
        wanted = self._wanted()
        document = self._document
        has = self._has_graphics() if self.in_spriteset.isChecked() else None
        used = (
            used_sprites(document)
            if document is not None and self.used.isChecked()
            else None
        )
        heading = None
        shown = False
        for item in self._items():
            if item.data(SOUGHT) is None:
                if heading is not None:
                    heading.setHidden(not shown)
                heading, shown = item, False
                continue
            id = item.data(Qt.ItemDataRole.UserRole)
            hidden = (
                not self._holds_words(item, wanted)
                or (has is not None and not has(id))
                or (used is not None and id not in used)
                or (self.exits.isChecked() and not exit_triggers.sprite_triggers(id))
            )
            item.setHidden(hidden)
            shown = shown or not hidden
        if heading is not None:
            heading.setHidden(not shown)

    def _seek(self, item: QListWidgetItem) -> None:
        id = item.data(Qt.ItemDataRole.UserRole)
        if id is not None:  # not a heading
            self.sought.emit(Target.of_sprite(id))

    def _arm(self, item: QListWidgetItem) -> None:
        id = item.data(Qt.ItemDataRole.UserRole)
        if id is None:  # a heading: Qt reports clicks on disabled rows too
            return
        self._editors.editor.arm([LevelSprite(id, 0, 0)])
