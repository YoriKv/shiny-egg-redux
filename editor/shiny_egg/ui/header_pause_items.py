"""Level > Level Header's Pause Menu Items row: whether the pause menu's items
are unlocked or locked in the level.

It is no field of the header: with Advanced level settings on, the level's own
settings hold it (:attr:`~shiny_egg.edit.Level.pause_items_locked`), and a
level with none follows its music ID (:mod:`yi_tools.item_locks`), the
combo's first row, which says what that comes to. With the feature off the
combo is disabled and shows that row.
``docs/editor/header.md`` is the design.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from shiny_egg.edit import Level
from shiny_egg.header import MUSIC, position
from shiny_egg.level_settings import feature_on
from shiny_egg.ui.header_fields import COMBO_SAMPLE
from shiny_egg.ui.messages import note
from shiny_egg.ui.searchable_combo import StillComboBox
from shiny_egg.workspace import Workspace
from yi_tools.custom_songs import CustomSongError
from yi_tools.features import ADVANCED_LEVEL_SETTINGS
from yi_tools.item_locks import LOCKED, lock_of, read_locks

if TYPE_CHECKING:
    from shiny_egg.ui.header_fields import HeaderEditors

LABEL = "Pause Menu Items"
LABEL_TIP = (
    "Whether the items in the pause menu can be used in this level.\n\n"
    "Kept in the level's settings, outside the header."
)
#: The level's own choices, by whether the items are locked.
CHOICES = {False: "Unlocked", True: "Locked"}
#: Each row's value, in order: following the music ID is first.
ROWS = (None, *CHOICES)
#: The first row, its value left out when it cannot be read; and its tooltip.
FROM_MUSIC = "From music ID {music}"
FROM_MUSIC_VALUE = FROM_MUSIC + " ({value})"
INHERIT_TIP = "A music ID set to Inherit leaves the items unlocked as a level loads."
#: Under the combo when the music ID's cannot be read.
UNREAD = "Could not read the music IDs' pause menu items: {reason}"
#: The disabled combo's tooltip: with the feature off, and with it on over a
#: level settings file that cannot be read.
OFF_TIP = (
    f"Turn on {ADVANCED_LEVEL_SETTINGS.name} in Project > Features to set this "
    "per level. Until then, it is set per music ID, on the Music IDs tab of "
    "Project > Audio."
)
NO_SETTINGS_TIP = "The project's level settings could not be read."


class PauseItemsRow:
    """The row's widgets, :attr:`label` and :attr:`cell`, for the current
    tab's level of ``editors``."""

    def __init__(self, editors: HeaderEditors) -> None:
        self._editors = editors
        self._workspace: Workspace | None = None
        #: The project's choices by music ID, read when first needed and
        #: again after :meth:`forget`; or why they could not be.
        self._locks: dict[int, str] | None = None
        self._unread = ""
        self.label = QLabel(LABEL)
        self.label.setToolTip(LABEL_TIP)
        self.combo = StillComboBox(COMBO_SAMPLE)
        for locked in ROWS:
            # The first row's text is the level's music ID's: :meth:`show`.
            self.combo.addItem(CHOICES.get(locked, ""), locked)
        self.combo.setItemData(0, INHERIT_TIP, Qt.ItemDataRole.ToolTipRole)
        self.combo.activated.connect(self._chosen)
        self.detail = note()
        self.cell = QWidget()
        column = QVBoxLayout(self.cell)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        column.addWidget(self.combo)
        column.addWidget(self.detail)

    def set_workspace(self, workspace: Workspace | None) -> None:
        self._workspace = workspace
        self.forget()

    def forget(self) -> None:
        """The music IDs' choices are read again when next needed."""
        self._locks = None
        self._unread = ""

    def show(self, document: Level, music: int) -> None:
        """Show ``document``'s own setting, or that it follows ``music``, the
        ID its level loads."""
        on = feature_on(self._workspace)
        own = document.pause_items_locked if on else None
        given = self._locked_by(music)
        # As the Music row above spells it.
        digits = -(-position(MUSIC, document.header_bits)[1] // 4)
        text = FROM_MUSIC if given is None else FROM_MUSIC_VALUE
        self.combo.setItemText(
            0, text.format(music=f"${music:0{digits}X}", value=CHOICES.get(given))
        )
        self.combo.setCurrentIndex(ROWS.index(own))
        detail = ""
        if own is None and given is None:
            detail = UNREAD.format(reason=self._unread)
        self.combo.setEnabled(on and document.carries_settings)
        if not on:
            tip = OFF_TIP
        else:
            tip = "" if document.carries_settings else NO_SETTINGS_TIP
        self.combo.setToolTip(tip)
        self.detail.setText(detail)
        self.detail.setVisible(bool(detail))

    def _locked_by(self, music: int) -> bool | None:
        """Whether music ID ``music`` locks the items at a level's load, which
        ``inherit`` leaves unlocked; ``None`` when the project's choices
        cannot be read."""
        if self._locks is None and not self._unread:
            try:
                self._locks = read_locks(self._workspace.project.music_dir)
            except (CustomSongError, OSError) as error:
                self._unread = str(error)
        if self._locks is None:
            return None
        return lock_of(self._locks, music) == LOCKED

    def _chosen(self, row: int) -> None:
        self._editors.editor.set_pause_items(self.combo.itemData(row))
