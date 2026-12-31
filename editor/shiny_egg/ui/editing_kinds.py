"""The kinds of record the level editor edits, each kind's editing setting,
which autoscrollers' tracks show, and whose editor a panel follows: what the
menus, the toolbar and the panels name without importing the editor itself
(:class:`~shiny_egg.ui.level_editing.LevelEditor`)."""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from PySide6.QtCore import SignalInstance

    from shiny_egg.project_levels import ProjectLevels
    from shiny_egg.stages import StageMap
    from shiny_egg.ui.level_editing import LevelEditor
    from shiny_egg.uses import UseIndex
    from shiny_egg.workspace import Workspace
    from yi_tools.sprite_graphics_changer import Rows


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


class Tracks(Enum):
    """Which autoscrollers' tracks show on a tab that has none always shown:
    with ``OFF``, the selected one's; with ``ON``, that of every one the
    level places. ``value`` is what is stored."""

    OFF = "off"
    ON = "on"


class Editors(Protocol):
    """Whose editor a panel follows: the level pane's current tab's."""

    @property
    def editor(self) -> LevelEditor | None: ...

    @property
    def workspace(self) -> Workspace | None: ...

    @property
    def use_index(self) -> UseIndex | None:
        """Every use of every target in the project's levels."""
        ...

    @property
    def project_levels(self) -> ProjectLevels | None:
        """The workspace's one reader of its level files."""
        ...

    @property
    def sprite_changers(self) -> Rows:
        """The project's Sprite Graphics Changers, as Save would leave them."""
        ...

    @property
    def level(self) -> int | None:
        """The level-data ID of the editor's level."""
        ...

    #: The editor changed, or is another one.
    changed: SignalInstance
    #: Play Autoscroll started or stopped: whether it plays now.
    playing_set: SignalInstance

    @property
    def playing(self) -> bool:
        """Play Autoscroll drives the editor's view."""
        ...

    def stop_autoscroll(self) -> None:
        """Stop Play Autoscroll as Escape does."""
        ...

    #: The stages the project's levels are sorted into.
    stage_map: StageMap
