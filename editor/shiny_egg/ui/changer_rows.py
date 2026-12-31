"""The properties panel's rows of a changer: the files and the palette it
loads, read-only, and the other levels that place it. A Sprite Graphics
Changer (:mod:`shiny_egg.sprite_graphics_changers`) lists what it changes; a
Graphic/Palette Changer (:mod:`shiny_egg.layer1_changers`) the files in an
even column and the palette in an odd one, one in hand both. They are its
ID's, so they are edited in Project > Sprites, which the panel's Edit Sprite
opens on it.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from PySide6.QtWidgets import QVBoxLayout, QWidget

from shiny_egg import (
    autoscroll,
    changer_model,
    custom_sprites,
    layer1_changers,
    sprite_graphics_changers,
)
from shiny_egg.bg1_regions import Kind
from shiny_egg.sprites import LevelSprite
from shiny_egg.ui.editing_kinds import Editors
from shiny_egg.ui.panel_rows import WrappedLabel
from yi_tools.changer_tables import ChangerError

LOADS = "Loads into the level's sprite slots:"
LOADS_PALETTE = "Loads into the level's sprite colors:"
LOADS_NONE = (
    "It loads nothing yet: Edit Sprite chooses the graphics files it puts in the "
    "level's sprite slots, and its sprite palette."
)
#: Over what a Graphic/Palette Changer loads: its files, its palette.
LOADS_TILES = "Loads into the level's Layer 1 slots:"
LOADS_COLORS = "Loads into the level's Layer 1 colors:"
#: Said of one whose ID an enabled sprite patch has.
PATCHED = "A sprite patch gives it its code: it loads no files or palette of its row."
UNREADABLE = "What it loads can't be read: {error}"
TIP = (
    "What each sprite slot holds, and the sprite palette, from here on; what is "
    "not listed stays as it is."
)
LAYER1_TIP = (
    "What it puts in Layer 1 from here on: its files in an even column, its "
    "palette in an odd one."
)
PLACED = "Also placed in:"
PLACED_NOWHERE = "Placed in no other level."
PLACED_TIP = "The other levels that place this sprite."
#: Added to the tip of one that can be cloned.
CLONE_IT = "To load something else here, clone it in Edit Sprite."
#: The most levels listed; the tip has them all when there are more.
LISTED_LEVELS = 8


def _listed(heading: str, entries: Iterable[str]) -> list[str]:
    """The lines of a list: ``heading``, then an entry a line."""
    return [heading, *(f"• {entry}" for entry in entries)]


def _palette(word: int) -> str:
    return f"Palette: {changer_model.palette_said(word)}"


def loads(row: tuple[int, ...]) -> str:
    """What the Sprite Graphics Changer of ``row`` changes, an entry a
    line."""
    slots = sprite_graphics_changers.loads(row)
    palette = sprite_graphics_changers.loads_palette(row)
    lines = []
    if slots:
        lines += _listed(
            LOADS,
            (
                f"{slot}: {sprite_graphics_changers.said_short(word)}"
                for slot, word in slots
            ),
        )
    if palette is not None:
        lines += _listed(LOADS_PALETTE, [_palette(palette)])
    return "\n".join(lines) or LOADS_NONE


def layer1_loads(row: tuple[int, ...], kind: Kind | None) -> str:
    """What the Graphic/Palette Changer of ``row`` loads, an entry a line: the
    part ``kind``, its record's column, picks, both for ``None``."""
    lines = []
    if kind is not Kind.PALETTE:
        lines += _listed(
            LOADS_TILES,
            (
                f"{slot}: {layer1_changers.said_short(word)}"
                for slot, word in zip(
                    layer1_changers.SLOT_NAMES, layer1_changers.files(row), strict=True
                )
            ),
        )
    if kind is not Kind.TILESET:
        lines += _listed(LOADS_COLORS, [_palette(layer1_changers.palette(row))])
    return "\n".join(lines)


def placed_in(levels: Sequence[str]) -> str:
    """The other levels that place a changer, a level a line: the first
    :data:`LISTED_LEVELS` and how many more."""
    if not levels:
        return PLACED_NOWHERE
    entries = list(levels[:LISTED_LEVELS])
    more = len(levels) - LISTED_LEVELS
    if more > 0:
        entries.append(f"and {more} more")
    return "\n".join(_listed(PLACED, entries))


class ChangerRows(QWidget):
    """What a changer loads and where else it is placed."""

    def __init__(self, editors: Editors) -> None:
        super().__init__()
        self._editors = editors
        self.files = WrappedLabel()
        self.placing = WrappedLabel()
        rows = QVBoxLayout(self)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.addWidget(self.files)
        rows.addWidget(self.placing)

    def show_changer(self, sprite: LevelSprite, level: int | None) -> None:
        """What ``sprite`` loads, and its ID's other levels where it is placed
        in ``level``; ``None`` for one in hand."""
        editors = self._editors
        layer1 = sprite.id in layer1_changers.IDS
        self.files.setToolTip(LAYER1_TIP if layer1 else TIP)
        try:
            self.files.setText(
                self._layer1_loads(sprite, level is not None)
                if layer1
                else self._loads(sprite.id)
            )
        except ChangerError as error:
            self.files.setText(UNREADABLE.format(error=error))
        self.placing.setVisible(level is not None)
        if level is None:
            return
        names = editors.editor.names
        others = [
            names.short(other)
            for other in autoscroll.placing(editors.use_index, sprite.id)
            if other != level
        ]
        tip = [PLACED_TIP]
        if others and not layer1:
            tip.append(CLONE_IT)
        if len(others) > LISTED_LEVELS:
            tip.append("\n".join(others))
        self.placing.setToolTip("\n\n".join(tip))
        self.placing.setText(placed_in(others))

    def _loads(self, id: int) -> str:
        rows = sprite_graphics_changers.read(self._editors.workspace)
        return loads(sprite_graphics_changers.row_of(rows, id))

    def _layer1_loads(self, sprite: LevelSprite, placed: bool) -> str:
        """The original game's row with Custom sprites off."""
        workspace = self._editors.workspace
        rows = layer1_changers.STOCK
        if custom_sprites.is_on(workspace.project):
            rows = layer1_changers.read(workspace)
        rows = layer1_changers.beside_patches(rows, workspace.project)
        row = layer1_changers.row_of(rows, sprite.id)
        if row is None:
            return PATCHED
        return layer1_loads(row, Kind(sprite.x & 1) if placed else None)
