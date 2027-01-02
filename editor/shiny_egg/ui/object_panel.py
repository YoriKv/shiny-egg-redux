"""The objects a level can be given, to take one in hand.

A filter box and three switches over a list of objects by ID and name
(:class:`~shiny_egg.ui.catalog_panel.CatalogPanel`). A row
shows while its text holds every word typed and it passes each switch that
is on: **In this tileset** keeps the objects whose graphics the level's BG1
tileset has, **Used in this level** the ones it already places
(:mod:`shiny_egg.list_filters`), **Starts an exit** the ones that start a
screen exit (:data:`shiny_egg.exit_triggers.OBJECTS`). The switches are
remembered across sessions and follow the current tab's document, edits and
header included.

Picking a row arms it in the current tab's
:class:`~shiny_egg.ui.level_editing.LevelEditor`: the next click on the canvas
places it. Shift+click asks the Search dock for its uses instead
(:attr:`ObjectPanel.sought`). The list is :func:`shiny_egg.edit.offered` for
the current level's property table, so the direct tile only where the
cartridge carries it; the names and descriptions :mod:`shiny_egg.catalog`'s.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QListWidgetItem, QWidget

from shiny_egg import catalog, exit_triggers
from shiny_egg.edit import Item, offered
from shiny_egg.list_filters import bg1_tileset, used_objects
from shiny_egg.objects import LevelObject
from shiny_egg.ui.catalog_panel import (
    EXITS_SWITCH,
    SEEK_TIP,
    SOUGHT,
    CatalogPanel,
)
from shiny_egg.ui.editing_kinds import Editors
from shiny_egg.ui.messages import remembered_switch
from shiny_egg.uses import Target

#: Where the switches are remembered.
IN_TILESET_KEY = "objects/in-tileset"
USED_KEY = "objects/used"
EXITS_KEY = "objects/exits"


class ObjectPanel(CatalogPanel):
    def __init__(self, editors: Editors, parent: QWidget | None = None) -> None:
        in_tileset = remembered_switch(
            "In this tileset",
            "Only objects whose graphics are in the level's BG1 tileset.",
            IN_TILESET_KEY,
        )
        used = remembered_switch(
            "Used in this level", "Only objects the level places.", USED_KEY
        )
        exits = remembered_switch(
            EXITS_SWITCH, "Only objects that start a screen exit.", EXITS_KEY
        )
        super().__init__(
            editors, "Filter by name, ID or category", in_tileset, used, exits, parent
        )
        self.in_tileset = in_tileset
        #: The property table the rows were written from.
        self._properties: bytes | None = None
        self._listen()

    def _follow(self) -> None:
        """Offer the current level's objects while it is open on its picture,
        filtered for its document as it stands, and show no row as picked
        once nothing is in hand."""
        editor = self._editors.editor
        document = None if editor is None else editor.document
        properties = None if document is None else document.properties
        renewed = document is not self._document
        self._document = document
        if properties != self._properties:
            self._properties = properties
            self._fill()
        elif renewed:
            self._narrow()
        self.setEnabled(editor is not None and editor.has_picture)
        self._unpick()

    def _arms(self, armed: Sequence[Item], data: tuple[bool, int]) -> bool:
        return (
            len(armed) == 1
            and isinstance(armed[0], LevelObject)
            and (armed[0].extended, armed[0].id) == tuple(data)
        )

    def _fill(self) -> None:
        self._clear()
        if self._properties is None:
            return
        for extended, id in offered(self._properties):
            info = catalog.info(extended, id)
            item = QListWidgetItem(catalog.named(extended, id))
            item.setToolTip(f"{item.text()}\n{info.category.capitalize()}\n{SEEK_TIP}")
            item.setData(Qt.ItemDataRole.UserRole, (extended, id))
            item.setData(SOUGHT, f"{item.text()} {info.category}")
            self._add_row(item)
        self._narrow()

    def _key(self, item: QListWidgetItem) -> tuple[bool, int]:
        return tuple(item.data(Qt.ItemDataRole.UserRole))

    def _has_graphics(self) -> Callable[[tuple[bool, int]], bool]:
        document = self._document
        if document is None:
            return lambda key: True
        tileset = bg1_tileset(document)
        return lambda key: catalog.info(*key).in_tileset(tileset)

    def _sift(self) -> None:
        """Show the rows whose text or category holds every word typed, a
        ``$`` being the ID's, and that pass each switch that is on."""
        wanted = self._wanted()
        document = self._document
        has = self._has_graphics() if self.in_tileset.isChecked() else None
        used = used_objects(document) if self.used.isChecked() else None
        exits = self.exits.isChecked()
        for item in self._items():
            extended, id = item.data(Qt.ItemDataRole.UserRole)
            item.setHidden(
                not self._holds_words(item, wanted)
                or (has is not None and not has((extended, id)))
                or (used is not None and (extended, id) not in used)
                or (exits and (extended, id) not in exit_triggers.OBJECTS)
            )

    def _seek(self, item: QListWidgetItem) -> None:
        extended, id = item.data(Qt.ItemDataRole.UserRole)
        self.sought.emit(Target.of_object(extended, id))

    def _arm(self, item: QListWidgetItem) -> None:
        extended, id = item.data(Qt.ItemDataRole.UserRole)
        editor = self._editors.editor
        editor.arm([editor.document.new(extended, id)])
