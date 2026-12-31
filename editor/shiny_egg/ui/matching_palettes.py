"""The matching palettes menu beside a tileset's dropdown: the palettes the
levels holding the tileset pair it with (:mod:`shiny_egg.header_guide`), most
levels first. Its face is a palette mark (:attr:`~shiny_egg.ui.icons.Icon.PALETTE`)
and no words, so each tooltip names it. Level Header's and Level Graphics'
rows (:class:`~shiny_egg.ui.header_fields.HeaderFields`) and Project >
Sprites' changer sections
(:class:`~shiny_egg.ui.changer_section.ChangerSection`) have one.
``docs/editor/header.md`` "Matching palettes" is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt, Signal

from shiny_egg.header_guide import usage_name
from shiny_egg.stages import StageMap
from shiny_egg.ui.icon_font import palette_icon
from shiny_egg.ui.icons import Icon
from shiny_egg.ui.searchable_combo import StillComboBox
from shiny_egg.ui.theme import follow_theme

#: Its accessible name.
MATCHING_PALETTES = "Matching Palettes"
#: Its tooltip in place of any other while the levels are read, and once they
#: could not be.
MATCHES_READING = "Matching palettes: reading the other levels."
MATCHES_UNREAD = "Matching palettes: could not read the other levels."


class MatchingPalettes(StillComboBox):
    """The menu. ``picked`` has the palette of the row chosen."""

    picked = Signal(int)

    def __init__(self) -> None:
        super().__init__("")
        self.label = ""
        self.setAccessibleName(MATCHING_PALETTES)
        follow_theme(self, self._wear_palette, scale=True)
        self._wear_palette()
        self.activated.connect(lambda at: self.picked.emit(self.itemData(at)))

    def _wear_palette(self) -> None:
        """The palette mark, baked again for the theme and the screen."""
        self.label_icon = palette_icon(
            Icon.PALETTE, self.palette(), self.iconSize(), self.devicePixelRatioF()
        )
        self.update()

    def show_matches(
        self,
        found: Sequence[tuple[int, tuple[int, ...]]],
        text: Callable[[int], str],
        stage_map: StageMap,
        tip: str,
    ) -> None:
        """Offer each palette of ``found`` with the levels that hold it, as
        ``text`` reads it and how many levels; disabled while there are none,
        ``tip`` then saying why."""
        self.blockSignals(True)
        self.clear()
        for value, levels in found:
            noun = "level" if len(levels) == 1 else "levels"
            self.addItem(f"{text(value)}  ({len(levels)} {noun})", value)
            self.setItemData(
                self.count() - 1,
                usage_name(levels, stage_map),
                Qt.ItemDataRole.ToolTipRole,
            )
        # The first item added to a combo becomes current.
        self.setCurrentIndex(-1)
        self.blockSignals(False)
        self.setEnabled(bool(found))
        self.setToolTip(tip)
