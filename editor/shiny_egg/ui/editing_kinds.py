"""The kinds of record the level editor edits, each kind's editing setting,
and whose editor a panel follows: what the menus, the toolbar and the panels
name without importing the editor itself
(:class:`~shiny_egg.ui.level_editing.LevelEditor`)."""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from PySide6.QtCore import SignalInstance

    from shiny_egg.stages import StageMap
    from shiny_egg.ui.level_editing import LevelEditor
    from shiny_egg.workspace import Workspace


class RecordKind(Enum):
    """A kind of record, edited or not by its own setting. ``value`` is
    what is stored. The screen exits' setting is a switch: never
    :attr:`Editing.OUTLINES`."""

    OBJECTS = "objects"
    SPRITES = "sprites"
    EXITS = "exits"


class Editing(Enum):
    """Whether a kind of record is edited: ``OFF``, it cannot be picked;
    ``OUTLINES``, every record of it is outlined as well. ``value`` is what
    is stored."""

    OFF = "off"
    ON = "on"
    OUTLINES = "outlines"


class Editors(Protocol):
    """Whose editor a panel follows: the level pane's current tab's."""

    @property
    def editor(self) -> LevelEditor | None: ...

    @property
    def workspace(self) -> Workspace | None: ...

    @property
    def level(self) -> int | None:
        """The level-data ID of the editor's level."""
        ...

    #: The editor changed, or is another one.
    changed: SignalInstance
    #: The stages the project's levels are rooms of.
    stage_map: StageMap
