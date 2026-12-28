"""Project > Audio's Song Sets tab: the project's song sets
(:mod:`shiny_egg.project_sets`), to make, fill, adjust and remove.

A song set is what a music ID loads: the project's songs that load together in
one sound set, each in a slot of its template, one of them an MSU-1 track at
most. Level has the one slot of a level's song; the others have a slot for each
song the game asks for by itself, such as a boss room's. The tab lists the
sets, and beside the list shows the selected one: its name and template, a row
per slot of its template with its song, that song's echo, a Play of it as
the set places it and a Stop, the setting that fits its songs, its status
and build report,
and across the bottom its template's audio memory over what the set takes of
it. Edits are a draft per set until Apply.
Every slot and template comes from :data:`yi_tools.custom_songs.TEMPLATES`.
``docs/editor/audio.md`` is the design.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import audio, project_audio, project_sets
from shiny_egg.project_audio import ProjectSet, Reading, Trial, report_lines
from shiny_egg.project_sets import (
    kept_text,
    names_song,
    slot_choices,
    slot_value,
    with_slot,
)
from shiny_egg.ui.audio_parts import (
    DOWNSAMPLE_TIP,
    ECHO_CHOICES,
    ECHO_TIP,
    SPLIT_MARGIN,
    RoomStrip,
    echo_text,
    fit_columns,
    selected,
    split_page,
    trial_text,
)
from shiny_egg.ui.messages import (
    SECTION_GAP,
    SectionHeader,
    button_row,
    confirm,
    headed_section,
    heading,
    note,
    push_button,
    section,
    warn,
)
from shiny_egg.ui.song_set_dialog import NewSetDialog
from shiny_egg.ui.theme import follow_theme, paint_error
from yi_tools.custom_songs import (
    AS_WRITTEN,
    KEPT,
    TEMPLATES,
    CustomSong,
    CustomSongError,
    Slot,
    SongSet,
    only_track,
    spelled,
)

if TYPE_CHECKING:
    from shiny_egg.ui.audio_window import AudioWindow

NO_SET = "No song set selected"
NO_SETS = "No song sets yet. New Set... makes one of the songs you added."
#: On the Echo of a slot that names no song itself.
ALIAS_ECHO_TIP = "This slot plays another slot's song, with that slot's echo."
KEPT_ECHO_TIP = "This slot keeps the stock song, with its own echo."
TRACK_ECHO_TIP = "This slot plays an MSU-1 track, which has no echo."
PLAY_SLOT_TIP = "Play this slot's song as it sounds in the song set."


@dataclass(frozen=True)
class SlotRow:
    """A slot's widgets."""

    song: QComboBox
    echo: QComboBox
    play: QPushButton
    stop: QPushButton


def slot_tip(slot: Slot) -> str:
    """A slot's dropdown's tooltip: when the game plays it."""
    when = (
        "The song a music ID that loads the set starts."
        if slot.song_id is None
        else f"The song the game plays as song ID {spelled(slot.song_id)}."
    )
    if slot.default is None:
        return f"{when} One of the project's songs."
    return when


class SongSetsTab(QWidget):
    """The tab, a part of ``window``, whose reading, workspace and refresh
    it uses."""

    def __init__(self, window: AudioWindow) -> None:
        super().__init__()
        self._window = window
        #: Each set's settings as edited and not applied, by id: only those
        #: that differ from what is saved.
        self.drafts: dict[str, SongSet] = {}
        #: Each draft's trial, beside the draft it was made of, its name the
        #: saved one: until the next reading.
        self._draft_trials: dict[str, tuple[SongSet, Trial]] = {}
        self._filling = False
        #: The id of the set to select at the next reading, once.
        self._select: str | None = None
        #: The template whose slots the Slots section shows, and their rows
        #: by key.
        self._slots_of: str | None = None
        self.slot_rows: dict[str, SlotRow] = {}

        self.list = QTreeWidget()
        self.list.setHeaderLabels(["Name", "Template", "Music IDs"])
        self.list.setRootIsDecorated(False)
        self.list.currentItemChanged.connect(lambda *_: self._show_set())
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.list, 1)
        self.remove_button = push_button(
            "&Remove...",
            self.remove_set,
            "Remove the song set from the project. Its songs stay.",
        )
        column.addLayout(
            button_row(
                None,
                [
                    push_button(
                        "&New Set...",
                        self.new_set,
                        "Make a song set of the songs you added.",
                    ),
                    self.remove_button,
                ],
            )
        )

        right = QWidget()
        side = QVBoxLayout(right)
        side.setContentsMargins(SPLIT_MARGIN, 0, 0, 0)
        self.title = heading(NO_SET)
        self.title.setWordWrap(True)
        self.status = note()
        self.status.setForegroundRole(QPalette.ColorRole.WindowText)
        #: Whether the set shown cannot be built: its status in the error's
        #: ink.
        self._error = False
        follow_theme(self, lambda: paint_error(self.status, self._error))
        self.body = QWidget()
        body = QVBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        about = section(body, "Song set")
        self.slots_form = section(body, "Slots")
        self.settings_header, self.settings_form = headed_section(body, "Settings")
        self.name = QLineEdit()
        about.addRow("Name", self.name)
        self.template = QLabel()
        about.addRow("Template", self.template)
        self.downsample = QCheckBox("Downsample samples to fit")
        self.downsample.setToolTip(DOWNSAMPLE_TIP)
        self.settings_form.addRow("", self.downsample)
        for signal in (self.name.textChanged, self.downsample.toggled):
            signal.connect(lambda *_: self._fields_changed())
        self.apply_button = push_button(
            "&Apply", self.apply_set, "Save the song set's settings."
        )
        self.discard_button = push_button(
            "&Discard", self.discard_set, "Drop the changes not applied yet."
        )
        body.addLayout(button_row(None, [self.apply_button, self.discard_button]))
        body.addSpacing(SECTION_GAP)
        body.addWidget(SectionHeader("Build report"))
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        body.addWidget(self.report, 1)
        side.addWidget(self.title)
        side.addWidget(self.status)
        side.addWidget(self.body, 1)
        page = split_page(left, right)
        #: The audio memory the shown set is placed in and what it takes of
        #: it, across the bottom.
        self.room = RoomStrip()
        page.layout().addWidget(self.room)
        QVBoxLayout(self).addWidget(page)
        self.layout().setContentsMargins(0, 0, 0, 0)
        self._show_set()

    # -- reading ---------------------------------------------------------------

    @property
    def _reading(self) -> Reading:
        return self._window._reading

    def show_reading(self, reading: Reading) -> None:
        """List ``reading``'s song sets, keeping the one selected."""
        self._draft_trials.clear()
        self._keep_drafts(reading)
        kept = self._select or self._current_id()
        self._select = None
        # Its rows are the last reading's until they are filled again.
        self.list.blockSignals(True)
        self.list.clear()
        for row in reading.sets:
            group = row.group
            if group is None:
                cells = [row.path.name, "", ""]
            else:
                cells = [
                    group.name,
                    TEMPLATES[group.template].name,
                    project_sets.music_ids_text(group),
                ]
            item = QTreeWidgetItem(cells)
            item.setData(0, Qt.ItemDataRole.UserRole, row)
            if group is None:
                item.setToolTip(0, row.problem)
            self.list.addTopLevelItem(item)
            if group is not None and group.id == kept:
                self.list.setCurrentItem(item)
        if not reading.sets:
            item = QTreeWidgetItem([NO_SETS])
            self.list.addTopLevelItem(item)
            item.setFirstColumnSpanned(True)
        else:
            fit_columns(self.list)
        self.list.blockSignals(False)
        self._show_set()

    def _keep_drafts(self, reading: Reading) -> None:
        """Drop the drafts of sets gone, and those the saved set equals."""
        saved = {group.id: group for group in reading.saved_sets}
        self.drafts = {
            id: draft
            for id, draft in self.drafts.items()
            if id in saved and saved[id] != draft
        }

    # -- the selection -----------------------------------------------------------

    def _current_row(self) -> ProjectSet | None:
        return selected(self.list)

    def current(self) -> SongSet | None:
        """The song set selected, as saved."""
        row = self._current_row()
        return None if row is None else row.group

    def _current_id(self) -> str | None:
        group = self.current()
        return None if group is None else group.id

    def select(self, id: str) -> None:
        """Select song set ``id`` at the next reading."""
        self._select = id

    def _show_set(self) -> None:
        row = self._current_row()
        group = None if row is None else row.group
        self.body.setEnabled(group is not None)
        self.remove_button.setEnabled(row is not None)
        if row is None:
            self.title.setText(NO_SET)
        else:
            self.title.setText(row.path.name if group is None else group.name)
        if group is not None:
            self._fill_fields(self.drafts.get(group.id, group))
        self._show_check()
        self._enable_pending()

    def _fill_fields(self, group: SongSet) -> None:
        """Put ``group``'s settings in the fields, a draft's or as saved."""
        self._filling = True
        self.name.setText(group.name)
        template = TEMPLATES[group.template]
        self.template.setText(template.name)
        self.template.setToolTip(template.about)
        self.downsample.setChecked(group.downsample)
        self._fill_slots(group)
        self._filling = False

    def _fill_slots(self, group: SongSet) -> None:
        """A row per slot of ``group``'s template: a dropdown offering what
        that slot may play and showing what it plays, and the echo of the
        song it plays, to choose where the slot names an AddmusicK song
        itself; and the setting that fits what they play, which a set of a
        track alone has not."""
        template = TEMPLATES[group.template]
        held = self._reading.songs_by_id
        alone = only_track(group, held)
        self.settings_header.setVisible(not alone)
        self.settings_form.setRowVisible(self.downsample, not alone)
        if self._slots_of != group.template:
            while self.slots_form.rowCount():
                self.slots_form.removeRow(0)
            self.slot_rows = {slot.key: self._slot_row(slot) for slot in template.slots}
            self._slots_of = group.template
        placing = self._reading.placing
        tables = None if placing is None else placing.tables
        songs = self._reading.saved_songs
        for slot in template.slots:
            row = self.slot_rows[slot.key]
            combo = row.song
            kept = (
                kept_text(slot, group.template, tables) if slot.default == KEPT else ""
            )
            choices = slot_choices(group, slot, songs, kept)
            combo.blockSignals(True)
            if [
                (combo.itemData(at), combo.itemText(at)) for at in range(combo.count())
            ] != [(one.value, one.text) for one in choices]:
                combo.clear()
                for one in choices:
                    combo.addItem(one.text, one.value)
            model = combo.model()
            for at, one in enumerate(choices):
                item = model.item(at)
                item.setEnabled(
                    one.refused is None or one.value == slot_value(group, slot)
                )
                item.setToolTip(one.refused or "")
            value = slot_value(group, slot)
            combo.setCurrentIndex(combo.findData(value))
            combo.blockSignals(False)
            own = self._has_echo(value)
            track = names_song(value) and not own
            row.echo.blockSignals(True)
            # A recording has none, nor has a stock song one to show.
            echo = (
                group.echo.get(slot.key, AS_WRITTEN)
                if own
                else None
                if track or alone
                else group.echo_of(slot.key)
            )
            row.echo.setCurrentIndex(row.echo.findData(echo))
            row.echo.blockSignals(False)
            row.echo.setEnabled(own)
            row.echo.setToolTip(
                ECHO_TIP
                if own
                else TRACK_ECHO_TIP
                if track
                else KEPT_ECHO_TIP
                if alone or value == KEPT
                else ALIAS_ECHO_TIP
            )

    def _has_echo(self, value: str | None) -> bool:
        """Whether a slot's ``value`` names a song itself whose echo the slot
        chooses: an AddmusicK song, not a track."""
        song = self._reading.songs_by_id.get(value)
        return names_song(value) and not (song is not None and song.track)

    def _slot_row(self, slot: Slot) -> SlotRow:
        """The widgets of ``slot``'s row, added to the Slots section."""
        song, echo = QComboBox(), QComboBox()
        song.setToolTip(slot_tip(slot))
        for choice in ECHO_CHOICES:
            echo.addItem(echo_text(choice), choice)
        for combo in (song, echo):
            combo.currentIndexChanged.connect(lambda *_: self._fields_changed())
        play = push_button("Play", lambda: self.play_slot(slot.key), PLAY_SLOT_TIP)
        stop = self._window._stop_button()
        held = QWidget()
        row = QHBoxLayout(held)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(song, 1)
        row.addWidget(QLabel("Echo"))
        row.addWidget(echo)
        row.addWidget(play)
        row.addWidget(stop)
        self.slots_form.addRow(slot.name, held)
        return SlotRow(song, echo, play, stop)

    def _edited(self, group: SongSet) -> SongSet:
        """``group`` as the fields have it. The echo shown of a slot that
        named no song itself is another slot's, not one chosen for it. What no
        field shows, such as the music IDs and the stock sounds given up, stays
        as saved."""
        before = self.drafts.get(group.id, group)
        edited = replace(group, slots={}, echo={})
        for key, row in self.slot_rows.items():
            edited = with_slot(edited, key, row.song.currentData())
        echo = {
            key: row.echo.currentData()
            for key, row in self.slot_rows.items()
            if self._has_echo(before.slots.get(key))
            and self._has_echo(edited.slots.get(key))
            and row.echo.currentData() != AS_WRITTEN
        }
        return replace(
            edited,
            echo=echo,
            name=self.name.text().strip() or group.name,
            downsample=self.downsample.isChecked(),
        )

    def _fields_changed(self) -> None:
        """Keep the fields as the shown set's draft, none where they are
        what is saved."""
        group = self.current()
        if self._filling or group is None:
            return
        edited = self._edited(group)
        if edited == group:
            self.drafts.pop(group.id, None)
        else:
            self.drafts[group.id] = edited
        self._filling = True
        self._fill_slots(edited)
        self._filling = False
        self._show_check()
        self._enable_pending()

    def _enable_pending(self) -> None:
        group = self.current()
        drafted = group is not None and group.id in self.drafts
        self.apply_button.setEnabled(drafted)
        self.discard_button.setEnabled(drafted)

    # -- the status --------------------------------------------------------------

    def _checked(self, group: SongSet) -> tuple[Trial, dict | None]:
        """``group``'s trial and its record in the last build, ``None`` where
        the next build refuses the set as saved or has none, of a track alone;
        where it has a draft, the draft's trial, placed here, which no build
        has a record of."""
        reading = self._reading
        draft = self.drafts.get(group.id)
        if draft is None:
            trial = reading.set_trials[group.id]
            if trial.refused is not None or trial.alone:
                return trial, None
            return trial, reading.built_sets.get(group.id)
        # The name is no part of what is compiled: typing one checks nothing.
        key = replace(draft, name=group.name)
        kept = self._draft_trials.get(group.id)
        if kept is None or kept[0] != key:
            project = self._window._workspace.project
            songs = {song.id: (project.music_dir, song) for song in reading.saved_songs}
            kept = (
                key,
                project_audio.set_trial(
                    draft,
                    songs,
                    reading.placing,
                    project_audio.streams_in_file(project),
                    unreadable=reading.unreadable,
                    project=project,
                ),
            )
            self._draft_trials[group.id] = kept
        return kept[1], None

    def status_of(self, row: ProjectSet) -> tuple[str, bool]:
        """A set's status, its draft's where it has one, and whether it says
        the set cannot be built."""
        group = row.group
        if group is None:
            return row.problem, True
        trial, built = self._checked(group)
        return trial_text(trial, built), trial.refused is not None

    def _show_check(self) -> None:
        """Say how the shown set builds, with its draft's settings where it
        has one: its status, its build report and its audio memory."""
        row = self._current_row()
        group = None if row is None else row.group
        status, self._error = ("", False) if row is None else self.status_of(row)
        self.status.setText(status)
        paint_error(self.status, self._error)
        if group is None:
            self.report.setPlainText("")
            self.room.show_trial("", None)
            return
        trial, built = self._checked(group)
        self.report.setPlainText("\n".join(report_lines(trial, built)))
        for key, row in self.slot_rows.items():
            heard = trial.placed is not None or self._track_of(key) is not None
            row.play.setEnabled(heard)
            row.play.setToolTip(PLAY_SLOT_TIP if heard else trial_text(trial, None))
        self.room.show_trial(group.name, trial)

    def _track_of(self, key: str) -> CustomSong | None:
        """The track slot ``key`` of the set shown names; ``None`` for none."""
        song = self._reading.songs_by_id.get(self.slot_rows[key].song.currentData())
        return song if song is not None and song.track else None

    def play_slot(self, key: str) -> None:
        """Play the song of slot ``key`` of the set shown as its trial
        placed it, the draft's where it has one; a track's recording."""
        track = self._track_of(key)
        if track is not None:
            self._window.play_track(track)
            return
        trial, _ = self._checked(self.current())
        placed = trial.placed
        cast = next(one for one in placed.cast if one.slot.key == key)
        title = self._reading.song_names.get(
            cast.song, f"{trial.group.name}, {cast.slot.name}"
        )
        tables = trial.tables
        self._window.play_bytes(
            title,
            lambda: audio.laid_out_image(
                tables, trial.group.template, placed.layout, title, cast.song_id
            ),
        )

    # -- changes -------------------------------------------------------------------

    def apply_set(self) -> None:
        """Write the shown set's draft."""
        # A second click, before the reading lands, finds it written.
        draft = self.drafts.get(self.current().id)
        if draft is not None and self.save([draft]):
            self._window.refresh()

    def discard_set(self) -> None:
        """Drop the shown set's draft and show it as saved."""
        group = self.current()
        self.drafts.pop(group.id, None)
        self._fill_fields(group)
        self._show_check()
        self._enable_pending()

    def save(self, drafts: list[SongSet]) -> bool:
        """Write ``drafts`` in order, each dropped once written, until one
        cannot be written, or plays what a build refuses
        (:func:`~shiny_egg.project_sets.check_set`): ``True`` when all were."""
        wrote = False
        try:
            for draft in drafts:
                project = self._window._workspace.project
                try:
                    project_sets.check_set(project, draft)
                    project_sets.save_set(project, draft)
                except (CustomSongError, OSError) as error:
                    warn(self, f"{draft.name} was not saved.", str(error))
                    return False
                self.drafts.pop(draft.id, None)
                wrote = True
            return True
        finally:
            if wrote:
                self._window._workspace.inputs_changed()

    def new_set(self) -> None:
        """New Set...: a song set of the project's songs, written once named
        and filled."""
        project = self._window._workspace.project
        dialog = NewSetDialog(
            self._reading.saved_songs,
            lambda name, template, slots: project_sets.new_set(
                project, name, template, slots
            ),
            self,
        )
        if self._ask(dialog) != QDialog.DialogCode.Accepted:
            return
        group = dialog.group
        try:
            project_sets.save_set(project, group)
        except (CustomSongError, OSError) as error:
            warn(self, "The song set was not added.", str(error))
            return
        self._window.say(f"Added the song set {group.name}.")
        self.select(group.id)
        self._window._workspace.inputs_changed()
        self._window.refresh()

    def _ask(self, dialog: NewSetDialog) -> int:
        """Run ``dialog``; a method so the tests can answer it."""
        return dialog.exec()

    def remove_set(self) -> None:
        """Remove...: delete the selected set's file, its songs kept."""
        row = self._current_row()
        name = row.path.name if row.group is None else row.group.name
        if not confirm(
            self,
            f"Remove the song set {name}?",
            "Its file is deleted from the project. Its songs stay in the "
            "Imported Songs tab.",
            "Remove",
        ):
            return
        try:
            project_sets.remove_set(self._window._workspace.project, row.path.name)
        except OSError as error:
            warn(self, "The song set was not removed.", str(error))
            return
        if row.group is not None:
            self.drafts.pop(row.group.id, None)
        self._window._workspace.inputs_changed()
        self._window.refresh()
