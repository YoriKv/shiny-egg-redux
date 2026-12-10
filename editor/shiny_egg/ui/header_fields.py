"""A level header's fields as rows, each a combo of the values it offers,
and the edit of one: what Level > Level Header and Level > Level Graphics
share, so a field reads and changes the same way in both.

A value is named from :mod:`shiny_egg.header_catalog` or, where it has no
name, after the levels that use it (:mod:`shiny_egg.header_guide`). The
saved headers those names come from are read off the UI thread
(:class:`~shiny_egg.ui.reader.Reader`) when first needed and again after
anything is written: the rows show at once, and the names from usage when
the headers land. Choosing a row is one undo step through the tab's
:class:`~shiny_egg.ui.level_editing.LevelEditor`; a change across BG1
tileset 2 that reads a record's width differently is asked about first,
through the window's ``ask``. ``docs/editor/header.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from PySide6.QtCore import QObject, SignalInstance
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from shiny_egg import header_catalog
from shiny_egg.edit import Level, reinterpreted
from shiny_egg.header import fields, position
from shiny_egg.header_guide import (
    Usage,
    bits_text,
    reread_question,
    saved_headers,
    usage,
    usage_name,
    value_text,
)
from shiny_egg.stages import StageMap
from shiny_egg.ui.editing_kinds import Editors
from shiny_egg.ui.level_tab import LevelTab
from shiny_egg.ui.messages import failure_text, note
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.searchable_combo import StillComboBox
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.workspace import Workspace

if TYPE_CHECKING:
    from shiny_egg.ui.level_editing import LevelEditor

#: An unnamed value's name while the levels' headers are read, and once
#: they could not be.
READING = "(reading the levels)"
UNREAD_NAME = "(levels unread)"
UNREAD = (
    "The levels' headers could not be read, so no value is named after them: {reason}"
)
#: Each combo is as wide as this needs, whatever it holds.
COMBO_SAMPLE = "$00  Castle, Watercourse and Candles"


class HeaderEditors(Editors, Protocol):
    """The level pane, as a header window follows it: the current tab's
    editor, the stage map usage is grouped by, and the open tabs, whose
    documents are the levels' headers as Save would leave them."""

    #: The tabs, the project or the stage map changed.
    level_changed: SignalInstance

    @property
    def stage_map(self) -> StageMap: ...

    @property
    def open_levels(self) -> list[int]: ...

    def tab_of(self, level: int) -> LevelTab | None: ...


@dataclass(frozen=True)
class FieldRow:
    """One field's widgets."""

    label: QLabel
    combo: StillComboBox
    detail: QLabel


class HeaderFields(QObject):
    """The rows of the header fields ``indices`` of the current tab's
    document, each put in its window by ``place`` (its field, its label and
    the cell of its combo and detail). ``ask`` answers the tileset 2
    question; ``changed`` is called when the saved headers land or could
    not be read, or something was written, for the window to show again."""

    def __init__(
        self,
        editors: HeaderEditors,
        indices: Sequence[int],
        place: Callable[[int, QLabel, QWidget], None],
        ask: Callable[[str, str], bool],
        changed: Callable[[], None],
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self._editors = editors
        self._ask = ask
        self._changed = changed
        self._workspace: Workspace | None = None
        #: Follows the workspace's writes.
        self._following = WorkspaceFollower(self)
        #: Every level's header as saved, read when first needed and again
        #: after anything is written; and why the last reading failed.
        self._saved: dict[int, bytes] | None = None
        self.unread: Exception | None = None
        self._reader = Reader(self)
        #: What the rows were last filled from: the document's header, every
        #: level's (``None`` until read), and the stage map.
        self._filled: tuple[bytes, dict[int, bytes] | None, StageMap] | None = None
        #: Each field's row, by field.
        self.rows: dict[int, FieldRow] = {}
        for index in indices:
            info = header_catalog.field(index)
            row = FieldRow(QLabel(info.label), StillComboBox(COMBO_SAMPLE), note())
            row.combo.activated.connect(
                lambda chosen, index=index: self._chosen(index, chosen)
            )
            cell = QWidget()
            stack = QVBoxLayout(cell)
            stack.setContentsMargins(0, 0, 0, 0)
            stack.setSpacing(2)
            for part in (row.combo, row.detail):
                stack.addWidget(part)
            place(index, row.label, cell)
            self.rows[index] = row

    def set_workspace(self, workspace: Workspace | None) -> None:
        """Read usage from ``workspace``'s project from here on; ``None``
        when no project is open."""
        self._following.follow(workspace, inputs_changed=self._written)
        self._workspace = workspace
        self._forget()

    def _forget(self) -> None:
        """The saved headers are read again when next needed, and nothing
        read before lands."""
        self._saved = None
        self.unread = None
        self._filled = None
        self._reader.forget()

    def _written(self) -> None:
        """Something was written: the saved headers are read again, now if
        the window shows."""
        self._forget()
        self._changed()

    @property
    def reading(self) -> bool:
        """The saved headers are being read."""
        return self._reader.reading

    @property
    def unread_text(self) -> str:
        """Why no value is named after its levels; ``""`` while they can
        be."""
        if self.unread is None:
            return ""
        return UNREAD.format(reason=failure_text(self.unread, OSError))

    def close(self) -> None:
        """End the reader's thread. Headers in flight are asked for again
        when next needed."""
        self._reader.close()

    # -- showing -------------------------------------------------------------

    @property
    def _editor(self) -> LevelEditor | None:
        return self._editors.editor

    def _headers(self) -> dict[int, bytes] | None:
        """Every level's header as Save would leave it; ``None`` until the
        saved ones are read, which this asks for."""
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
        self._filled = None
        self._changed()

    def show_document(self, document: Level) -> None:
        """Fill the rows from ``document``'s header, when it, the levels'
        headers or the stage map changed since they were last filled."""
        filled = (document.header, self._headers(), self._editors.stage_map)
        if self._filled is not None and (
            filled[0] == self._filled[0]
            and filled[1] == self._filled[1]
            and filled[2] is self._filled[2]
        ):
            return
        self._filled = filled
        used = None if filled[1] is None else usage(filled[1], document.header_bits)
        self._fill(document, used, filled[2])

    def _fill(self, document: Level, used: Usage | None, stage_map: StageMap) -> None:
        """The rows of ``document``'s header, an unnamed value named after
        the levels ``used`` says hold it; with ``used`` ``None`` it is named
        as being read, or as unread."""
        bits = document.header_bits
        held = fields(document.header, bits)
        for index, row in self.rows.items():
            value = held[index]
            info = header_catalog.field(index)
            width = position(index, bits)[1]
            offered = list(info.offers(width))
            if value not in offered:
                offered.append(value)
            levels = None if used is None else used[index]
            combo = row.combo
            combo.blockSignals(True)
            combo.clear()
            for option in offered:
                named = info.values.get(option)
                if named is not None:
                    name = named.name
                elif levels is not None:
                    name = usage_name(levels.get(option, ()), stage_map)
                else:
                    name = READING if self.unread is None else UNREAD_NAME
                combo.addItem(value_text(option, width, name), option)
            combo.setCurrentIndex(offered.index(value))
            combo.blockSignals(False)
            detail = info.values[value].detail if value in info.values else ""
            row.detail.setText(detail)
            row.detail.setVisible(bool(detail))
            row.label.setToolTip(f"{info.hint}\n\n{bits_text(index, bits)}")

    # -- editing -------------------------------------------------------------

    def _chosen(self, index: int, row: int) -> None:
        """Make field ``index`` hold the value of its combo's ``row``, once
        asked about any record it would read differently."""
        editor = self._editor
        document = editor.document
        value = self.rows[index].combo.itemData(row)
        if value == document.field(index):
            return
        changes = reinterpreted(document, document.with_field(index, value))
        if changes and not self._ask(*reread_question(changes)):
            # The combo goes back to the value held.
            self._filled = None
            self._changed()
            return
        editor.set_header_field(index, value)
