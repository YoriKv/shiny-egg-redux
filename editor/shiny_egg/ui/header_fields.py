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
through the window's ``ask``. A field with a reference has a ``?`` beside its
combo that opens it (:class:`~shiny_egg.ui.header_reference.ReferenceWindow`),
and under the combo the layers of the value it shows
(:class:`~shiny_egg.ui.layer_stack.LayerStack`), following it at once. The
rows work out which of each value's example levels still hold it, for the
reference's cards. Beside a tileset field's combo, a menu wearing a palette
mark (:attr:`~shiny_egg.ui.icons.Icon.PALETTE`), its tooltip naming it,
offers the palettes the other levels holding that tileset pair it with
(:func:`~shiny_egg.header_guide.matching_palettes`); a pick sets the paired
palette field, one undo step as any. The Music row names each setting by the
song it starts in the last build and has a Play beside its combo
(:class:`~shiny_egg.ui.header_music.HeaderMusic`); past the header's own
values it offers the added music IDs the project has music on, which the
level's settings hold and which play in place of the header's.
``docs/editor/header.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from PySide6.QtCore import QObject, Qt, SignalInstance
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from shiny_egg import header_catalog, project_audio
from shiny_egg.edit import Level, reinterpreted
from shiny_egg.header import MUSIC, fields, position
from shiny_egg.header_catalog import FieldInfo
from shiny_egg.header_guide import (
    PAIRED_PALETTES,
    Usage,
    bits_text,
    examples,
    matching_palettes,
    reread_question,
    saved_headers,
    usage,
    usage_name,
    value_text,
)
from shiny_egg.stages import StageMap
from shiny_egg.ui.audition_player import AuditionPlayer
from shiny_egg.ui.editing_kinds import Editors
from shiny_egg.ui.header_music import HeaderMusic
from shiny_egg.ui.header_reference import ReferenceWindow
from shiny_egg.ui.icon_font import palette_icon
from shiny_egg.ui.icons import Icon
from shiny_egg.ui.layer_stack import LayerStack, mode_line, set_mode
from shiny_egg.ui.level_tab import LevelTab
from shiny_egg.ui.messages import bring_forward, failure_text, note
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.searchable_combo import StillComboBox
from shiny_egg.ui.theme import follow_theme
from shiny_egg.ui.workspace_follower import WorkspaceFollower
from shiny_egg.wording import and_list
from shiny_egg.workspace import Workspace
from yi_tools.custom_songs import ADDED_SETTINGS, spelled
from yi_tools.features import ADVANCED_LEVEL_SETTINGS, CUSTOM_AUDIO

if TYPE_CHECKING:
    from shiny_egg.ui.level_editing import LevelEditor

#: An unnamed value's name while the levels' headers are read, and once
#: they could not be.
READING = "(reading the levels)"
UNREAD_NAME = "(levels not read)"
UNREAD = "Could not read the other levels' headers to name these values: {reason}"
#: Each combo is as wide as this needs, whatever it holds.
COMBO_SAMPLE = "$00  Castle, Watercourse and Candles"
#: On the Music row: where the added music IDs are, what the header holds
#: under one, and why none can be chosen.
ADDED_TIP = (
    f"Music IDs {spelled(ADDED_SETTINGS[0])}-{spelled(ADDED_SETTINGS[-1])} are "
    "kept in the level's settings, outside the header."
)
HEADER_HOLDS = (
    "The header itself holds {value}, which plays if the added music ID is removed."
)
ADDED_OFF_TIP = "Turn on {features} in Project > Features to choose an added music ID."
#: The tooltip of a field's reference button.
REFERENCE_TIP = "What each {label} does"
#: A tileset field's matching palettes menu, which wears a palette mark: its
#: accessible name, its tooltip while it offers some, and why it is disabled
#: otherwise. The face has no words, so each tooltip names it.
MATCHING_PALETTES = "Matching Palettes"
MATCHES_TIP = (
    "Matching palettes: set the {label} to one that other levels with this tileset use."
)
MATCHES_READING = "Matching palettes: reading the other levels."
MATCHES_UNREAD = "Matching palettes: could not read the other levels."
MATCHES_NONE = "Matching palettes: no other level uses this tileset."


def _wear_palette(combo: StillComboBox) -> None:
    """``combo``'s palette mark, baked again for the theme and the screen."""
    combo.label_icon = palette_icon(
        Icon.PALETTE, combo.palette(), combo.iconSize(), combo.devicePixelRatioF()
    )
    combo.update()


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

    def go_to(self, level: int) -> None: ...


@dataclass(frozen=True)
class FieldRow:
    """One field's widgets."""

    label: QLabel
    combo: StillComboBox
    detail: QLabel
    #: The ``?`` that opens the field's reference; ``None`` for a field
    #: without one.
    reference: QToolButton | None = None
    #: The layers of the value the combo shows, and the line naming its SNES
    #: mode above them; ``None`` for a field without a reference.
    stack: LayerStack | None = None
    mode: QLabel | None = None
    #: The palettes other levels pair the tileset with, beside the combo;
    #: ``None`` for a field other than a tileset.
    matches: StillComboBox | None = None


class HeaderFields(QObject):
    """The rows of the header fields ``indices`` of the current tab's
    document, each put in its window by ``place`` (its field, its label and
    the cell of its combo and detail). ``ask`` answers the tileset 2
    question; ``changed`` is called when the saved headers land or could
    not be read, or something was written, for the window to show again.
    With the Music field among ``indices``, ``audition`` is what its Play
    plays through."""

    def __init__(
        self,
        editors: HeaderEditors,
        indices: Sequence[int],
        place: Callable[[int, QLabel, QWidget], None],
        ask: Callable[[str, str], bool],
        changed: Callable[[], None],
        parent: QWidget,
        audition: AuditionPlayer | None = None,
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
        #: level's (``None`` until read), the stage map, the document's
        #: level, which the matching palettes leave out, the version of the
        #: build's music, and the document's added music ID.
        self._filled: (
            tuple[
                bytes,
                dict[int, bytes] | None,
                StageMap,
                int | None,
                int | None,
                int | None,
            ]
            | None
        ) = None
        #: Each field's row, by field.
        self.rows: dict[int, FieldRow] = {}
        #: Each field's reference window, by field, made on its first
        #: opening.
        self.references: dict[int, ReferenceWindow] = {}
        #: Per field with a reference, each value's example levels that hold
        #: it, as :func:`~shiny_egg.header_guide.examples` gives them; empty
        #: until the saved headers are read.
        self._samples: dict[int, dict[int, tuple[tuple[int, str], ...]]] = {}
        #: The Music row's names and Play; ``None`` without the row.
        self.music: HeaderMusic | None = None
        #: The level the Music row's Play was last shown for.
        self._music_level: int | None = None
        if MUSIC in indices:
            self.music = HeaderMusic(audition, changed, self)
            editors.level_changed.connect(self._level_moved)
        for index in indices:
            info = header_catalog.field(index)
            button = layers = mode = None
            if info.reference is not None:
                button = QToolButton()
                button.setText("?")
                button.setToolTip(REFERENCE_TIP.format(label=info.label.lower()))
                button.clicked.connect(lambda _=False, index=index: self.refer(index))
                layers = LayerStack(wide=True)
                layers.setToolTip(info.reference.intro)
                mode = mode_line(0)
                self._samples[index] = {}
            matches = None
            if index in PAIRED_PALETTES:
                matches = StillComboBox("")
                matches.label = ""
                matches.setAccessibleName(MATCHING_PALETTES)
                follow_theme(
                    matches, lambda matches=matches: _wear_palette(matches), scale=True
                )
                _wear_palette(matches)
                matches.activated.connect(
                    lambda chosen, index=index: self._matched(index, chosen)
                )
            row = FieldRow(
                QLabel(info.label),
                StillComboBox(COMBO_SAMPLE),
                note(),
                button,
                layers,
                mode,
                matches,
            )
            row.combo.activated.connect(
                lambda chosen, index=index: self._chosen(index, chosen)
            )
            cell = QWidget()
            stack = QVBoxLayout(cell)
            stack.setContentsMargins(0, 0, 0, 0)
            stack.setSpacing(2)
            line = QHBoxLayout()
            line.addWidget(row.combo)
            playing = self.music.button if index == MUSIC else None
            for beside in (button, matches, playing):
                if beside is not None:
                    line.addWidget(beside)
            line.addStretch(1)
            stack.addLayout(line)
            if button is not None:
                # Where Background Color's swatches sit: under the combo,
                # above its detail.
                stack.addWidget(mode)
                stack.addWidget(layers)
                # At once, before the edit's showing and the canvas's reload.
                row.combo.currentIndexChanged.connect(
                    lambda _row, index=index: self._show_stack(index)
                )
            stack.addWidget(row.detail)
            place(index, row.label, cell)
            self.rows[index] = row

    def set_workspace(self, workspace: Workspace | None) -> None:
        """Read usage from ``workspace``'s project from here on; ``None``
        when no project is open."""
        self._following.follow(workspace, inputs_changed=self._written)
        self._workspace = workspace
        if self.music is not None:
            self.music.set_project(None if workspace is None else workspace.project)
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
        """The saved headers, or the build's music, are being read."""
        return self._reader.reading or (self.music is not None and self.music.reading)

    @property
    def unread_text(self) -> str:
        """Why no value is named after its levels; ``""`` while they can
        be."""
        if self.unread is None:
            return ""
        return UNREAD.format(reason=failure_text(self.unread, OSError))

    def close(self) -> None:
        """End the reader's thread, and close the reference windows. Headers
        in flight are asked for again when next needed."""
        self._reader.close()
        if self.music is not None:
            self.music.close()
        for window in self.references.values():
            window.close()

    def refer(self, index: int) -> None:
        """Show field ``index``'s reference, the document's value marked,
        made on its first showing."""
        document = self._editor.document
        window = self.references.get(index)
        if window is None:
            width = position(index, document.header_bits)[1]
            window = ReferenceWindow(
                header_catalog.field(index), width, self._go_to, self.parent()
            )
            window.set_samples(self._samples[index])
            self.references[index] = window
        window.mark(document.field(index))
        bring_forward(window)

    def _go_to(self, level: int) -> None:
        self._editors.go_to(level)

    def _level_moved(self) -> None:
        """The current tab may be another level: the header's music of the
        one left stops."""
        if self._editors.level != self._music_level:
            self._music_level = self._editors.level
            self.music.release()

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
        headers, the stage map or the build's music changed since they were
        last filled."""
        if self.music is not None:
            self.music.follow_build()
        filled = (
            document.header,
            self._headers(),
            self._editors.stage_map,
            self._editors.level,
            None if self.music is None else self.music.version,
            document.added_music,
        )
        if self._filled is not None and (
            filled[0] == self._filled[0]
            and filled[1] == self._filled[1]
            and filled[2] is self._filled[2]
            and filled[3] == self._filled[3]
            and filled[4:] == self._filled[4:]
        ):
            return
        self._filled = filled
        headers = filled[1]
        used = None if headers is None else usage(headers, document.header_bits)
        self._fill(document, headers, used, filled[2])

    def _fill(
        self,
        document: Level,
        headers: dict[int, bytes] | None,
        used: Usage | None,
        stage_map: StageMap,
    ) -> None:
        """The rows of ``document``'s header, an unnamed value named after
        the levels ``used`` says hold it, and the matching palettes of the
        levels' ``headers``; with ``used`` ``None`` a value is named as
        being read, or as unread, and nothing matches."""
        bits = document.header_bits
        held = fields(document.header, bits)
        # What the project's song sets make of the music settings.
        songs = (
            project_audio.music_choices(self._workspace.project)
            if MUSIC in self.rows and self._workspace is not None
            else {}
        )
        for index, row in self.rows.items():
            value = held[index]
            info = header_catalog.field(index)
            width = position(index, bits)[1]
            offered = list(info.offers(width))
            if index == MUSIC:
                value = self._music_shown(document)
                offered += [
                    setting
                    for setting, choice in songs.items()
                    if setting in ADDED_SETTINGS and choice.available
                ]
            if value not in offered:
                offered.append(value)
            if index == MUSIC:
                offered.sort()
            levels = None if used is None else used[index]
            combo = row.combo
            combo.blockSignals(True)
            combo.clear()
            choices = songs if index == MUSIC else {}
            for option in offered:
                choice = choices.get(option)
                if index == MUSIC:
                    text = value_text(option, width, self.music.name(option, choice))
                else:
                    text = self._value_text(info, option, width, levels, stage_map)
                combo.addItem(text, option)
                if choice is not None and not choice.available and option != value:
                    combo.model().item(combo.count() - 1).setEnabled(False)
                if index == MUSIC and option in ADDED_SETTINGS and self._music_off():
                    item = combo.model().item(combo.count() - 1)
                    item.setEnabled(False)
                    item.setToolTip(self._music_off())
            combo.setCurrentIndex(offered.index(value))
            combo.blockSignals(False)
            if index == MUSIC:
                detail = self.music.detail(value, choices.get(value))
                if value in ADDED_SETTINGS:
                    own = held[index]
                    name = self.music.name(own, choices.get(own))
                    under = HEADER_HOLDS.format(value=value_text(own, width, name))
                    detail = f"{detail}\n{under}" if detail else under
                self.music.show(value, choices.get(value))
                self._music_level = self._editors.level
            else:
                detail = info.values[value].detail if value in info.values else ""
            row.detail.setText(detail)
            row.detail.setVisible(bool(detail))
            tip = f"{info.hint}\n\n{bits_text(index, bits)}"
            row.label.setToolTip(f"{tip}\n{ADDED_TIP}" if index == MUSIC else tip)
            if row.matches is not None:
                self._fill_matches(index, document, headers, used, stage_map)
            if row.stack is None:
                continue
            self._samples[index] = (
                {}
                if levels is None
                else {
                    option: examples(
                        named.reference.examples, levels.get(option, ()), stage_map
                    )
                    for option, named in info.values.items()
                }
            )
            self._show_stack(index)
            window = self.references.get(index)
            if window is not None:
                window.set_samples(self._samples[index])
                if window.isVisible():
                    window.mark(value)

    def _music_off(self) -> str:
        """Why no level can be given an added music ID, by the features to
        turn on; ``""`` while one can."""
        project = self._workspace.project
        off = [
            one.name
            for one in (ADVANCED_LEVEL_SETTINGS, CUSTOM_AUDIO)
            if one.id not in project.feature_state
        ]
        return ADDED_OFF_TIP.format(features=and_list(off)) if off else ""

    def _music_shown(self, document: Level) -> int:
        """The music ID ``document``'s level loads, which the Music row
        shows: its added one while the project's features have it, else its
        header's."""
        if document.added_music is None or self._music_off():
            return document.field(MUSIC)
        return document.added_music

    def _value_text(
        self,
        info: FieldInfo,
        value: int,
        width: int,
        levels: dict[int, tuple[int, ...]] | None,
        stage_map: StageMap,
    ) -> str:
        """``value``'s row of field ``info``: its name, or one after the
        ``levels`` holding each value; with ``levels`` ``None``, as being
        read or as unread."""
        named = info.values.get(value)
        if named is not None:
            name = named.name
        elif levels is not None:
            name = usage_name(levels.get(value, ()), stage_map)
        else:
            name = READING if self.unread is None else UNREAD_NAME
        return value_text(value, width, name)

    def _fill_matches(
        self,
        index: int,
        document: Level,
        headers: dict[int, bytes] | None,
        used: Usage | None,
        stage_map: StageMap,
    ) -> None:
        """Tileset field ``index``'s matching palettes: a row per palette
        the other levels holding its tileset pair it with, as the palette's
        own combo reads it and how many levels; disabled, the reason as its
        tooltip, while there are none to offer."""
        matches = self.rows[index].matches
        palette = PAIRED_PALETTES[index]
        info = header_catalog.field(palette)
        bits = document.header_bits
        width = position(palette, bits)[1]
        found = (
            ()
            if headers is None
            else matching_palettes(headers, bits, self._editors.level, index, stage_map)
        )
        matches.blockSignals(True)
        matches.clear()
        for value, levels in found:
            text = self._value_text(info, value, width, used[palette], stage_map)
            noun = "level" if len(levels) == 1 else "levels"
            matches.addItem(f"{text}  ({len(levels)} {noun})", value)
            matches.setItemData(
                matches.count() - 1,
                usage_name(levels, stage_map),
                Qt.ItemDataRole.ToolTipRole,
            )
        # The first item added to a combo becomes current.
        matches.setCurrentIndex(-1)
        matches.blockSignals(False)
        if headers is None:
            tip = MATCHES_READING if self.unread is None else MATCHES_UNREAD
        elif not found:
            tip = MATCHES_NONE
        else:
            tip = MATCHES_TIP.format(label=info.label)
        matches.setEnabled(bool(found))
        matches.setToolTip(tip)

    def _show_stack(self, index: int) -> None:
        """Under field ``index``'s combo, the SNES mode and the layers of the
        value it shows, nothing for a value with no name."""
        row = self.rows[index]
        value = row.combo.currentData()
        named = header_catalog.field(index).values.get(value)
        row.stack.setVisible(named is not None)
        row.mode.setVisible(named is not None)
        if named is not None:
            row.stack.set_stack(named.reference)
            set_mode(row.mode, named.reference.mode)

    # -- editing -------------------------------------------------------------

    def _chosen(self, index: int, row: int) -> None:
        """Make field ``index`` hold the value of its combo's ``row``, once
        asked about any record it would read differently."""
        editor = self._editor
        document = editor.document
        value = self.rows[index].combo.itemData(row)
        if index == MUSIC:
            if value != self._music_shown(document):
                editor.set_music(value)
            return
        if value == document.field(index):
            return
        changes = reinterpreted(document, document.with_field(index, value))
        if changes and not self._ask(*reread_question(changes)):
            # The combo goes back to the value held.
            self._filled = None
            self._changed()
            return
        editor.set_header_field(index, value)

    def _matched(self, index: int, row: int) -> None:
        """Make the palette paired with tileset field ``index`` hold the
        value of its matching palettes' ``row``."""
        palette = PAIRED_PALETTES[index]
        value = self.rows[index].matches.itemData(row)
        editor = self._editor
        if value != editor.document.field(palette):
            editor.set_header_field(palette, value)
