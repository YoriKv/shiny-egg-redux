"""Every level's header as Save would leave it, for naming a header value
after the levels that hold it (:mod:`shiny_egg.header_guide`): Level > Level
Header's and Level > Level Graphics' rows
(:class:`~shiny_egg.ui.header_fields.HeaderFields`), Project > Sprites'
Sprite graphics section and the BG Scroll Settings window.

The saved headers are read off the UI thread when first asked for, and again
after anything is written; the open tabs' documents go over them.
``docs/editor/header.md`` "Names from usage" is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Protocol

from PySide6.QtCore import QObject

from shiny_egg.header_catalog import FieldInfo
from shiny_egg.header_guide import saved_headers, usage_name, value_text
from shiny_egg.nicknames import nickname_before
from shiny_egg.stages import StageMap
from shiny_egg.ui.level_tab import LevelTab
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.workspace import Workspace

#: An unnamed value's name while the levels' headers are read, and once
#: they could not be.
READING = "(reading the levels)"
UNREAD_NAME = "(levels not read)"


class OpenLevels(Protocol):
    """The level pane: the open tabs, whose documents are the levels' headers
    as Save would leave them, and the stage map usage is grouped by."""

    @property
    def stage_map(self) -> StageMap: ...

    @property
    def open_levels(self) -> list[int]: ...

    def tab_of(self, level: int) -> LevelTab | None: ...


class LevelHeaders(QObject):
    """The headers of the levels of one workspace at a time, read on
    ``reader``, which the owner closes. ``changed`` is called when they land
    or could not be read, and when something was written, which drops them:
    the owner asks again as it shows them."""

    def __init__(
        self,
        editors: OpenLevels,
        reader: Reader,
        changed: Callable[[], None],
        parent: QObject,
    ) -> None:
        super().__init__(parent)
        self._editors = editors
        self._reader = reader
        self._changed = changed
        self._workspace: Workspace | None = None
        #: Follows the workspace's writes.
        self._following = WorkspaceFollower(self)
        self._saved: dict[int, bytes] | None = None
        #: Why the last reading failed.
        self.unread: Exception | None = None

    def set_workspace(self, workspace: Workspace | None) -> None:
        """Read ``workspace``'s project from here on; ``None`` for none."""
        self._following.follow(workspace, inputs_changed=self._written)
        self._workspace = workspace
        self._forget()

    def _forget(self) -> None:
        self._saved = None
        self.unread = None
        self._reader.forget()

    def _written(self) -> None:
        self._forget()
        self._changed()

    def held(self) -> dict[int, bytes] | None:
        """Every level's header; ``None`` until the saved ones are read,
        which this asks for."""
        if self._saved is None:
            if not self._reader.reading and self.unread is None:
                project = self._workspace.project
                self._reader.ask(
                    lambda: saved_headers(project), self._read, self._failed
                )
            return None
        headers = dict(self._saved)
        for level in self._editors.open_levels:
            document = self._editors.tab_of(level).editor.document
            if document is not None:
                headers[level] = document.header
        return headers

    def _read(self, saved: dict[int, bytes]) -> None:
        self._saved = saved
        self._changed()

    def _failed(self, error: Exception) -> None:
        self.unread = error
        self._changed()

    def value_text(
        self,
        info: FieldInfo,
        value: int,
        width: int,
        levels: Mapping[int, tuple[int, ...]] | None,
        nicknames: Mapping[int, str] | None = None,
        renamed: Mapping[int, str] | None = None,
    ) -> str:
        """``value``'s row of field ``info``, ``width`` bits wide: its name,
        or one after the ``levels`` holding each value; with ``levels``
        ``None``, as being read or as unread. ``nicknames``, by value, go
        before it; ``renamed``, by value, stand in its place."""
        named = info.values.get(value)
        if renamed and value in renamed:
            name = renamed[value]
        elif named is not None:
            name = named.name
        elif levels is not None:
            name = usage_name(levels.get(value, ()), self._editors.stage_map)
        else:
            name = READING if self.unread is None else UNREAD_NAME
        return value_text(value, width, nickname_before(nicknames or {}, value, name))
