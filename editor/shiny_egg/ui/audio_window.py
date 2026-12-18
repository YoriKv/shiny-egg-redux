"""Project > Audio: the built cartridge's songs, sound effects, samples and
audio RAM, the project's own songs, and an audition of any of them.

Everything shown is read off the UI thread (:func:`shiny_egg.project_audio.
reading`) from the last build and the project's ``music/`` folder; the
window changes the project in three ways only: a song's settings file, a song
imported or removed, and a sample replaced or reverted in the overlay. The
audition plays a cold-boot ``.spc`` composed here (:mod:`shiny_egg.audio`) in
the editor's one audition (:class:`~shiny_egg.ui.audition_player.AuditionPlayer`),
which the header's Music row shares: the last Play wins, either Stop stops,
and closing the window stops what it started. A track is listed among the
songs, its loop point and volume edited, and its recording played as it
arrived (:mod:`shiny_egg.project_tracks`). ``docs/editor/audio.md`` is the
design.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Container
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPalette, QPolygonF
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, audio, features, project_audio, project_tracks
from shiny_egg.emu import EmulatorError
from shiny_egg.project import Project
from shiny_egg.project_audio import (
    Package,
    Reading,
    SampleError,
    SampleFile,
    Trial,
)
from shiny_egg.project_tracks import (
    RECORDING_SUFFIXES,
    DecodeError,
    Recording,
    format_name,
    is_recording,
)
from shiny_egg.ui.audition_player import AuditionPlayer, PlaybackError
from shiny_egg.ui.messages import (
    button_row,
    close_box,
    confirm,
    failure_text,
    note,
    ok_cancel_box,
    push_button,
    scrolled,
    warn,
)
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.scale_bar import ScaleBar
from shiny_egg.ui.settings import load_folder_setting, save_folder_setting
from shiny_egg.ui.track_decoder import probe
from shiny_egg.workspace import Workspace
from yi_tools import brr
from yi_tools.audio import ARAM_SIZE, BRR_BLOCK, AudioError
from yi_tools.custom_songs import (
    AS_WRITTEN,
    NO_ECHO,
    OWN_SETTINGS,
    SETTINGS,
    STOCK_SETTINGS,
    VOLUMES,
    CustomSong,
    CustomSongError,
    set_for,
    spelled,
)
from yi_tools.features import CUSTOM_AUDIO, MSU1, MSU1_MUSIC
from yi_tools.msu_music import RATE

TITLE = "Audio"
READING = "Reading the last build..."
IMPORT_KEY = "audio/import_folder"
SAMPLE_KEY = "audio/sample_folder"
MML_FILTER = "AddmusicK songs (*.txt)"
RECORDING_GLOBS = " ".join(f"*{suffix}" for suffix in RECORDING_SUFFIXES)
MUSIC_FILTER = ";;".join(
    (
        f"AddmusicK songs and recordings (*.txt {RECORDING_GLOBS})",
        MML_FILTER,
        f"Recordings ({RECORDING_GLOBS})",
    )
)
#: What the In set column says of a track.
TRACK_KIND = "MSU-1 track"
SAMPLE_FILTER = "Samples (*.brr *.wav)"
#: On a song's Sound set, in the window and the import dialog.
SET_TIP = (
    "The level sounds and samples loaded with this song: those of the setting "
    "chosen here. Only a song on a new setting chooses; a song that replaces "
    "a stock song uses that setting's."
)
#: Echo choices: as written, none, or a cap on the delay.
ECHO_CHOICES = (AS_WRITTEN, NO_ECHO, *range(16))
#: How far a sample's pitch goes from its own rate, in semitones.
PITCH_RANGE = 24

KIND_COLORS = {
    audio.ENGINE: QColor(0x7A, 0x7A, 0x86),
    audio.SOUNDS: QColor(0xC8, 0x7A, 0x3D),
    audio.KEPT: QColor(0x3D, 0x9A, 0x6A),
    audio.SAMPLES: QColor(0x8E, 0x5B, 0xC4),
    audio.SEQUENCES: QColor(0x3D, 0x7F, 0xC8),
    audio.ECHO: QColor(0xC8, 0x4B, 0x5B),
}


def echo_text(echo: str | int) -> str:
    if echo == AS_WRITTEN:
        return "As written"
    if echo == NO_ECHO:
        return "None"
    return f"Delay {echo} at most"


def trial_text(trial: Trial | None, built: dict | None) -> str:
    """One line on what a build does with a song."""
    if built is not None:
        echo_asked, echo_got = built["echo"]
        echo = (
            ""
            if echo_asked is None
            else f", echo delay {echo_asked} requested, {echo_got} used"
        )
        return f"Built: {built['used']:,} of {built['room']:,} bytes{echo}"
    if trial is None:
        return ""
    if trial.refused is not None:
        return f"Refused: {trial.refused}"
    if not trial.measured:
        return "Compiles; placed when you build with Custom audio on"
    layout = trial.placed.layout
    return f"Fits: {layout.used:,} of {layout.room:,} bytes (not built yet)"


def report_lines(trial: Trial | None, built: dict | None) -> list[str]:
    """Every line the build reports of a song, the built one first."""
    if built is not None:
        return list(built["report"])
    if trial is None:
        return []
    if trial.placed is not None:
        return list(trial.placed.report)
    lines = list(trial.compiled)
    if trial.refused is not None:
        lines.insert(0, trial.refused)
    return lines


def _allow(combo: QComboBox, allowed: Container[int]) -> None:
    """Enable the items of ``combo`` whose data is in ``allowed``, and no
    other."""
    model = combo.model()
    for index in range(combo.count()):
        model.item(index).setEnabled(combo.itemData(index) in allowed)


def _pair(*widgets: QWidget) -> QWidget:
    """``widgets`` in a row, as one form field."""
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    for widget in widgets:
        layout.addWidget(widget)
    layout.addStretch(1)
    return row


class RoomBar(ScaleBar):
    """One set's audio RAM, run by run."""

    def __init__(self, row: audio.RoomRow, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.row = row

    def _extent(self) -> int:
        return ARAM_SIZE

    def _spans(self):
        return (
            (kind, start, end)
            for start, end, kind in self.row.runs
            if kind != audio.FREE
        )

    def _describe(self, at: int) -> str:
        for start, end, kind in self.row.runs:
            if start <= at < end:
                return f"${start:04X}-${end - 1:04X}: {kind}, {end - start:,} bytes"
        return ""

    def _paint_run(self, painter: QPainter, run, box, palette: QPalette) -> None:
        painter.fillRect(box, KIND_COLORS[run])


class Waveform(QWidget):
    """A decoded sample, its loop start marked."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(96)
        self._pcm: tuple[int, ...] = ()
        self._loop: int | None = None

    def show_sample(self, pcm: tuple[int, ...], loop: int | None) -> None:
        self._pcm, self._loop = pcm, loop
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        palette = self.palette()
        area = self.rect()
        painter.fillRect(area, palette.color(QPalette.ColorRole.Base))
        if not self._pcm:
            return
        middle = area.height() / 2
        count = len(self._pcm)
        width = max(area.width(), 1)
        points = []
        for x in range(width):
            chunk = self._pcm[
                x * count // width : max(
                    (x + 1) * count // width, x * count // width + 1
                )
            ]
            points.append(QPointF(x, middle - max(chunk) * middle / 32768))
            points.append(QPointF(x, middle - min(chunk) * middle / 32768))
        painter.setPen(palette.color(QPalette.ColorRole.Text))
        painter.drawPolyline(QPolygonF(points))
        if self._loop is not None:
            painter.setPen(QColor(0xC8, 0x4B, 0x5B))
            x = self._loop * width // count
            painter.drawLine(x, 0, x, area.height())


class AudioWindow(ProjectWindow):
    """Project > Audio. ``features_changed`` says a feature was switched on
    from here, so the main window reads the project's features again."""

    TITLE = TITLE
    features_changed = Signal()

    def __init__(self, audition: AuditionPlayer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.resize(900, 640)
        self._reader = self._reader_for()
        self._reading: Reading | None = None
        self._audition = audition
        self.status = note(READING)
        self.status.setWordWrap(True)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._songs_tab(), "Songs")
        self.tabs.addTab(self._sounds_tab(), "Sound Effects")
        self.tabs.addTab(self._samples_tab(), "Samples")
        self.tabs.addTab(self._room_tab(), "Audio Memory")
        self.playing = note(audition.text)
        self._listen(audition.changed, self._show_playing)
        stop = push_button("Stop", self.stop, "Stop what is playing.")
        column = QVBoxLayout(self)
        column.addWidget(self.status)
        column.addWidget(self.tabs, 1)
        foot = QHBoxLayout()
        foot.addWidget(self.playing, 1)
        foot.addWidget(stop)
        column.addLayout(foot)
        column.addWidget(close_box(self))

    @property
    def reading(self) -> bool:
        """A reading of the project is on its way."""
        return self._reader.reading

    # -- the tabs --------------------------------------------------------------

    def _songs_tab(self) -> QWidget:
        self.stock_songs = QTreeWidget()
        self.stock_songs.setHeaderLabels(
            ["Song", "Name", "Role", "Starts on", "Levels", "Bytes", "Echo"]
        )
        self.stock_songs.itemDoubleClicked.connect(lambda *_: self.play_stock_song())
        self.project_songs = QTreeWidget()
        self.project_songs.setHeaderLabels(
            ["Song", "Setting", "In set", "Echo", "Build"]
        )
        self.project_songs.setRootIsDecorated(False)
        self.project_songs.currentItemChanged.connect(lambda *_: self._show_song())
        self.project_songs.itemDoubleClicked.connect(
            lambda *_: self.play_project_song()
        )
        self.song_report = QPlainTextEdit()
        self.song_report.setReadOnly(True)
        self.song_name = QLineEdit()
        self.song_setting = QComboBox()
        for setting in (*OWN_SETTINGS, *STOCK_SETTINGS):
            own = (
                "new setting" if setting in OWN_SETTINGS else "replaces the stock song"
            )
            self.song_setting.addItem(f"{spelled(setting)} ({own})", setting)
        self.song_base = QComboBox()
        for setting in STOCK_SETTINGS:
            self.song_base.addItem(f"{spelled(setting)}'s set", setting)
        self.song_base.setToolTip(SET_TIP)
        self.song_setting.currentIndexChanged.connect(
            lambda: self.song_base.setEnabled(
                self.song_setting.currentData() in OWN_SETTINGS
            )
        )
        self.song_echo = QComboBox()
        for echo in ECHO_CHOICES:
            self.song_echo.addItem(echo_text(echo), echo)
        self.song_samples = QLineEdit()
        self.song_samples.setPlaceholderText("none")
        self.song_loop = QSpinBox()
        self.song_loop.setRange(0, 2**31 - 1)
        self.song_loop.setGroupSeparatorShown(True)
        self.song_loop.setToolTip(
            "Where the track loops back to, counted in samples at 44,100 Hz."
        )
        self.song_once = QCheckBox("No loop")
        self.song_once.toggled.connect(
            lambda once: self.song_loop.setEnabled(not once and self._is_track())
        )
        self.song_volume = QSpinBox()
        self.song_volume.setRange(VOLUMES[0], VOLUMES[-1])
        form = QFormLayout()
        form.addRow("Name", self.song_name)
        form.addRow("Setting", self.song_setting)
        form.addRow("Sound set", self.song_base)
        form.addRow("Echo", self.song_echo)
        form.addRow("Shared samples folder", self.song_samples)
        form.addRow("Loop point (samples)", _pair(self.song_loop, self.song_once))
        form.addRow("Volume (0-255)", self.song_volume)
        self.song_buttons = [
            push_button(
                "Play",
                self.play_project_song,
                "Play the song as a level of its set starts it, or the track's "
                "recording.",
            ),
            push_button("Apply", self.apply_song, "Save the song's settings."),
            push_button(
                "Remove...", self.remove_song, "Remove the song from the project."
            ),
        ]
        editor = QWidget()
        side = QVBoxLayout(editor)
        side.addLayout(form)
        side.addLayout(button_row(None, self.song_buttons))
        side.addWidget(self.song_report, 1)
        own = QWidget()
        own_column = QVBoxLayout(own)
        own_column.addWidget(QLabel("The project's songs"))
        own_column.addWidget(self.project_songs, 1)
        own_column.addLayout(
            button_row(
                None,
                [
                    push_button(
                        "Import...",
                        self.import_music,
                        "Import an AddmusicK song or a recording.",
                    )
                ],
            )
        )
        lower = QSplitter()
        lower.addWidget(own)
        lower.addWidget(editor)
        stock = QWidget()
        stock_column = QVBoxLayout(stock)
        stock_column.addWidget(QLabel("The original game's songs, by block set"))
        stock_column.addWidget(self.stock_songs, 1)
        stock_column.addLayout(
            button_row(
                None,
                [
                    push_button(
                        "Play", self.play_stock_song, "Play the song in its set."
                    )
                ],
            )
        )
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(stock)
        split.addWidget(lower)
        return split

    def _sounds_tab(self) -> QWidget:
        self.sounds = QTreeWidget()
        self.sounds.setHeaderLabels(
            ["Sound", "Name", "Voice", "Priority", "Then", "Bytes"]
        )
        self.sounds.setRootIsDecorated(False)
        self.sounds.itemDoubleClicked.connect(lambda *_: self.play_sound())
        page = QWidget()
        column = QVBoxLayout(page)
        column.addWidget(
            note("Every sound effect a level's audio memory holds. Read-only.")
        )
        column.addWidget(self.sounds, 1)
        column.addLayout(
            button_row(
                None,
                [push_button("Play", self.play_sound, "Play the sound in 1-1's set.")],
            )
        )
        return page

    def _samples_tab(self) -> QWidget:
        self.samples = QTreeWidget()
        self.samples.setHeaderLabels(["Sample", "Bytes", "Loops from", "Replaced"])
        self.samples.setRootIsDecorated(False)
        self.samples.currentItemChanged.connect(lambda *_: self._show_sample())
        self.samples.itemDoubleClicked.connect(lambda *_: self.play_sample())
        self.waveform = Waveform()
        self.pitch = QSpinBox()
        self.pitch.setRange(-PITCH_RANGE, PITCH_RANGE)
        self.pitch.setSuffix(" semitones")
        page = QWidget()
        column = QVBoxLayout(page)
        column.addWidget(
            note(
                "Every sample in the game. A replacement can be no larger than "
                "the stock sample, and loops where the stock one does."
            )
        )
        column.addWidget(self.samples, 1)
        column.addWidget(self.waveform)
        row = QHBoxLayout()
        row.addWidget(QLabel("Pitch"))
        row.addWidget(self.pitch)
        row.addStretch(1)
        for button in (
            push_button(
                "Play", self.play_sample, "Play the sample at the chosen pitch."
            ),
            push_button(
                "Replace...",
                self.replace_sample,
                "Replace the sample with a .brr or .wav file.",
            ),
            push_button(
                "Revert",
                self.revert_sample,
                "Revert to the stock version of the sample.",
            ),
        ):
            row.addWidget(button)
        column.addLayout(row)
        return page

    def _room_tab(self) -> QWidget:
        self.room = QWidget()
        self.room_column = QVBoxLayout(self.room)
        scroll = scrolled(self.room)
        page = QWidget()
        column = QVBoxLayout(page)
        legend = "  ".join(
            f"<span style='color:{c.name()}'>&#9632;</span> {k}"
            for k, c in KIND_COLORS.items()
        )
        column.addWidget(note(legend + "  (blank: free)"))
        column.addWidget(scroll, 1)
        return page

    # -- reading ---------------------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        # What played while it was closed was not heard.
        self._show_playing()

    def _show_playing(self) -> None:
        self.playing.setText(self._audition.text)

    def _reread(self) -> None:
        workspace = self._workspace
        self.status.setText(READING)
        view = workspace.view()
        project = workspace.project
        self._reader.ask(
            lambda: project_audio.reading(project, view.read_file),
            self._show,
            lambda error: self.status.setText(
                failure_text(error, (AudioError, CustomSongError, SampleError))
            ),
        )

    def _built(self) -> None:
        self.refresh()

    def _show(self, reading: Reading) -> None:
        self._reading = reading
        self.status.setText(reading.unread or self._summary(reading))
        self._fill_stock(reading)
        self._fill_project(reading)
        self._fill_sounds(reading)
        self._fill_samples(reading)
        self._fill_room(reading)

    @staticmethod
    def _summary(reading: Reading) -> str:
        built = (
            "with custom audio"
            if reading.map.built.custom
            else "in the original game's layout"
        )
        return f"The last build's audio, {built}."

    def _fill_stock(self, reading: Reading) -> None:
        self.stock_songs.clear()
        if reading.map is None:
            return
        by_row = {row.row: QTreeWidgetItem([row.name]) for row in reading.map.sets}
        self.stock_songs.addTopLevelItems(list(by_row.values()))
        for item in by_row.values():
            item.setFirstColumnSpanned(True)
        for song in reading.map.songs:
            item = QTreeWidgetItem(
                [
                    f"${song.id:02X}",
                    song.name,
                    song.role,
                    ", ".join(spelled(s) for s in song.entry_of),
                    ", ".join(f"${level:02X}" for level in song.levels[:8])
                    + (" ..." if len(song.levels) > 8 else ""),
                    f"{song.size:,}",
                    "" if song.echo is None else str(song.echo),
                ]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, song)
            by_row[song.row].addChild(item)
        for item in by_row.values():
            item.setExpanded(True)

    def _fill_project(self, reading: Reading) -> None:
        kept = self._current_song()
        self.project_songs.clear()
        for row in reading.songs:
            song = row.song
            if song is None:
                item = QTreeWidgetItem([row.path.name, "", "", "", row.problem])
            elif song.track:
                item = QTreeWidgetItem(
                    [
                        song.name,
                        spelled(song.setting),
                        TRACK_KIND,
                        "",
                        project_tracks.track_text(song, reading.tracks.get(song.id)),
                    ]
                )
            else:
                item = QTreeWidgetItem(
                    [
                        song.name,
                        spelled(song.setting),
                        spelled(song.set),
                        echo_text(song.echo),
                        trial_text(
                            reading.trials.get(song.id), reading.built.get(song.id)
                        ),
                    ]
                )
            item.setData(0, Qt.ItemDataRole.UserRole, row)
            self.project_songs.addTopLevelItem(item)
            if song is not None and kept is not None and song.id == kept.id:
                self.project_songs.setCurrentItem(item)
        if not reading.songs:
            self.project_songs.addTopLevelItem(
                QTreeWidgetItem(
                    ["No songs yet. Import... adds an AddmusicK song or a recording."]
                )
            )
        self._show_song()

    def _fill_sounds(self, reading: Reading) -> None:
        self.sounds.clear()
        if reading.map is None:
            return
        for sound in reading.map.sounds:
            item = QTreeWidgetItem(
                [
                    f"${sound.id:02X}",
                    sound.name,
                    str(sound.voice),
                    str(sound.priority),
                    f"${sound.chain:02X}" if sound.chain else "",
                    f"{sound.size:,}",
                ]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, sound)
            self.sounds.addTopLevelItem(item)

    def _fill_samples(self, reading: Reading) -> None:
        kept = self._current_sample()
        self.samples.clear()
        project = self._workspace.project
        for file in reading.samples:
            relative = file.relative
            try:
                size = len(self._workspace.read_file(relative))
            except OSError:
                size = 0
            replaced = project.kept(relative).is_file() or self._workspace.pending(
                relative
            )
            item = QTreeWidgetItem(
                [
                    file.title,
                    f"{size:,}",
                    f"{file.loop:,}",
                    "replaced" if replaced else "",
                ]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, file)
            self.samples.addTopLevelItem(item)
            if file == kept:
                self.samples.setCurrentItem(item)

    def _fill_room(self, reading: Reading) -> None:
        while self.room_column.count():
            taken = self.room_column.takeAt(0)
            if taken.widget() is not None:
                taken.widget().deleteLater()
        if reading.map is None:
            return
        planned = reading.map.built.custom
        title = (
            "Planned layout (custom audio)" if planned else "The original game's layout"
        )
        self._room_rows(title, reading.map.room)
        for id, built in reading.built.items():
            self.room_column.addWidget(note(project_audio.built_line(id, built)))
        rom = self._workspace.project.rom
        for built in reading.tracks.values():
            self.room_column.addWidget(note(project_tracks.track_line(rom, built)))
        self.room_column.addStretch(1)

    def _room_rows(self, title: str, rows: tuple[audio.RoomRow, ...]) -> None:
        self.room_column.addWidget(QLabel(f"<b>{title}</b>"))
        for row in rows:
            free = ""
            if row.song_room is not None:
                free = (
                    f": {row.song_room:,} bytes free for a song, the largest "
                    f"free block {row.largest:,}"
                )
            self.room_column.addWidget(QLabel(row.set.name + free))
            self.room_column.addWidget(RoomBar(row))

    # -- the selection ---------------------------------------------------------

    def _current_song(self) -> CustomSong | None:
        item = self.project_songs.currentItem()
        row = None if item is None else item.data(0, Qt.ItemDataRole.UserRole)
        return None if row is None else row.song

    def _current_sample(self) -> SampleFile | None:
        item = self.samples.currentItem()
        return None if item is None else item.data(0, Qt.ItemDataRole.UserRole)

    def _is_track(self) -> bool:
        song = self._current_song()
        return song is not None and song.track

    def _show_song(self) -> None:
        song = self._current_song()
        for button in self.song_buttons:
            button.setEnabled(song is not None)
        if song is None:
            self.song_report.setPlainText("")
            return
        track = song.track
        self._offer_settings(track)
        self.song_name.setText(song.name)
        self.song_setting.setCurrentIndex(self.song_setting.findData(song.setting))
        self.song_base.setCurrentIndex(self.song_base.findData(song.set))
        self.song_base.setEnabled(song.setting in OWN_SETTINGS)
        self.song_echo.setCurrentIndex(self.song_echo.findData(song.echo))
        self.song_samples.setText(song.samples or "")
        for package in (self.song_echo, self.song_samples):
            package.setEnabled(not track)
        self.song_once.setChecked(track and song.loop is None)
        self.song_loop.setValue(song.loop or 0)
        self.song_volume.setValue(song.volume)
        self.song_once.setEnabled(track)
        self.song_loop.setEnabled(track and song.loop is not None)
        self.song_volume.setEnabled(track)
        reading = self._reading
        if track:
            built = reading.tracks.get(song.id)
            lines = [project_tracks.track_text(song, built)]
            if built is not None:
                lines.append(
                    project_tracks.track_line(self._workspace.project.rom, built)
                )
        else:
            lines = report_lines(
                reading.trials.get(song.id), reading.built.get(song.id)
            )
        self.song_report.setPlainText("\n".join(lines))

    def _offer_settings(self, track: bool) -> None:
        """Let the Setting and Sound set combos offer what a track, or a
        package, may take: a track, a setting of its own or a stock setting
        that starts a song, and a set that starts one."""
        project = self._workspace.project
        _allow(
            self.song_setting,
            project_tracks.track_settings(project) if track else SETTINGS,
        )
        _allow(
            self.song_base,
            project_tracks.track_sets(project) if track else STOCK_SETTINGS,
        )

    def _show_sample(self) -> None:
        file = self._current_sample()
        if file is None:
            self.waveform.show_sample((), None)
            return
        try:
            decoded = brr.decode(self._workspace.read_file(file.relative))
        except (OSError, brr.BrrError):
            self.waveform.show_sample((), None)
            return
        loop = file.loop // BRR_BLOCK * brr.BLOCK_SAMPLES if decoded.loops else None
        self.waveform.show_sample(tuple(decoded.pcm), loop)

    # -- songs ---------------------------------------------------------------

    def apply_song(self) -> None:
        song = self._current_song()
        if song is None:
            return
        setting = self.song_setting.currentData()
        if song.track:
            changed = replace(
                song,
                name=self.song_name.text().strip() or song.name,
                setting=setting,
                set=set_for(setting, self.song_base.currentData()),
                loop=None if self.song_once.isChecked() else self.song_loop.value(),
                volume=self.song_volume.value(),
            )
            self._write_song(song, changed)
            return
        changed = CustomSong(
            song.id,
            self.song_name.text().strip() or song.name,
            song.source,
            setting,
            set_for(setting, self.song_base.currentData()),
            self.song_echo.currentData(),
            self.song_samples.text().strip() or None,
        )
        self._write_song(song, changed)

    def _write_song(self, song: CustomSong, changed: CustomSong) -> None:
        """Write ``changed``, ``song`` edited, unless its setting has another
        song."""
        setting = changed.setting
        others = [
            row.song
            for row in self._reading.songs
            if row.song is not None and row.song.id != song.id
        ]
        taken = next((o for o in others if o.setting == setting), None)
        if taken is not None:
            warn(
                self,
                "Another song already uses that setting.",
                f"{taken.name} plays for {spelled(setting)}.",
            )
            return
        try:
            project_audio.save(self._workspace.project, changed)
        except (CustomSongError, OSError) as error:
            warn(self, "The song's settings were not saved.", str(error))
            return
        self._workspace.inputs_changed()
        self.refresh()

    def remove_song(self) -> None:
        song = self._current_song()
        if song is None or not confirm(
            self,
            f"Remove {song.name}?",
            f"Its settings and files in music/{song.id}/ are deleted.",
            "Remove",
        ):
            return
        try:
            project_audio.remove(self._workspace.project, song)
        except OSError as error:
            warn(self, "The song was not removed.", str(error))
            return
        self._workspace.inputs_changed()
        self.refresh()

    def import_music(self) -> None:
        """File > Import > Music..., and the Songs tab's Import..."""
        workspace = self._workspace
        reading = self._reading
        dialog = ImportMusicDialog(
            workspace.project, reading, self.play_bytes, self, self.play_recording
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        project = workspace.project
        song = dialog.song()
        try:
            project_audio.add(project, dialog.package, song)
        except (CustomSongError, OSError) as error:
            warn(self, "The song was not imported.", str(error))
            return
        workspace.inputs_changed()
        self._offer_feature(song.track)
        self.refresh()

    def _offer_feature(self, track: bool) -> None:
        """Offer to switch on what builds a new song: custom audio, or for a
        track MSU-1 music, with MSU-1 data it is built on."""
        workspace = self._workspace
        project = workspace.project
        if track:
            held = project.feature_state
            wanted = [one for one in (MSU1, MSU1_MUSIC) if one.id not in held]
            asked, why = MSU1_MUSIC, "Tracks are built into the game only with it on"
            if MSU1 in wanted:
                why += f", and it needs {MSU1.name}, which is switched on too"
        else:
            wanted = [] if project_audio.custom_audio(project) else [CUSTOM_AUDIO]
            asked, why = (
                CUSTOM_AUDIO,
                "Project songs are built into the game only with it on",
            )
        if not wanted or not confirm(
            self, f"Switch {asked.name} on?", f"{why}.", "Switch On"
        ):
            return
        try:
            for one in wanted:
                features.enable(project, one.id, workspace.view().changes)
        except features.FeatureError as error:
            warn(self, f"{asked.name} stays off.", str(error))
        self.features_changed.emit()

    # -- samples ---------------------------------------------------------------

    def replace_sample(self) -> None:
        file = self._current_sample()
        if file is None:
            return
        chosen = self._choose_sample()
        if chosen is None:
            return
        save_folder_setting(SAMPLE_KEY, chosen)
        project = self._workspace.project
        try:
            given = project_audio.read_sample(chosen)
            data = project_audio.replacement(
                project.stock(file.relative), file, given, chosen.name
            )
        except (SampleError, OSError) as error:
            warn(self, f"{file.title} was not replaced.", str(error))
            return
        self._save_sample(file, data)

    def revert_sample(self) -> None:
        file = self._current_sample()
        if file is not None:
            self._save_sample(file, self._workspace.project.stock(file.relative))

    def _save_sample(self, file: SampleFile, data: bytes) -> None:
        workspace = self._workspace
        try:
            workspace.save_staged(
                [file.relative], lambda: workspace.put(file.relative, data)
            )
        except OSError as error:
            warn(self, f"{file.title} was not saved.", str(error))
            return
        self.refresh()

    def _choose_sample(self) -> Path | None:
        """The sample to replace with, ``None`` if cancelled; a method so the
        tests can replace it."""
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            f"{APP_NAME} - Replace Sample",
            str(load_folder_setting(SAMPLE_KEY)),
            SAMPLE_FILTER,
        )
        return Path(chosen) if chosen else None

    # -- playing ---------------------------------------------------------------

    def play_stock_song(self) -> None:
        item = self.stock_songs.currentItem()
        song = None if item is None else item.data(0, Qt.ItemDataRole.UserRole)
        if song is None:
            return
        tables = self._reading.map.built.tables
        route = self._reading.map.sets[song.row].route
        title = song.name or f"song ${song.id:02X} of block ${song.block:02X}"
        self._play(title, lambda: audio.song_image(tables, route, song.id, title))

    def play_project_song(self) -> None:
        song = self._current_song()
        if song is None:
            return
        if song.track:
            self.play_recording(
                song.name,
                self._workspace.project.music_dir / song.id / song.source,
            )
            return
        reading = self._reading
        trial = reading.trials.get(song.id)
        if trial is None or trial.placed is None:
            warn(self, f"{song.name} cannot be played yet.", trial_text(trial, None))
            return
        tables = reading.map.built.tables
        placed = trial.placed
        self._play(
            song.name,
            lambda: audio.laid_out_image(tables, song.set, placed.layout, song.name),
        )

    def play_sound(self) -> None:
        item = self.sounds.currentItem()
        sound = None if item is None else item.data(0, Qt.ItemDataRole.UserRole)
        if sound is None:
            return
        tables = self._reading.map.built.tables
        self._play(
            f"sound ${sound.id:02X} {sound.name}",
            lambda: audio.sound_image(tables, sound.id, sound.name),
        )

    def play_sample(self) -> None:
        file = self._current_sample()
        if file is None:
            return
        data = self._workspace.read_file(file.relative)
        semitones = self.pitch.value()
        self._play(file.title, lambda: audio.sample_image(data, file.loop, semitones))

    def play_bytes(self, title: str, image: Callable[[], bytes]) -> None:
        """Play the ``.spc`` ``image`` makes, named ``title``."""
        self._play(title, image)

    def play_recording(self, title: str, path: Path) -> None:
        """Play the recording at ``path``, named ``title``."""
        self._audition.play_recording(self, title, path, self._audition_failed)

    def _play(self, title: str, image: Callable[[], bytes]) -> None:
        try:
            data = image()
        except AudioError as error:
            warn(self, f"{title} cannot be played.", str(error))
            return
        self._audition.play(self, title, data, self._audition_failed)

    def stop(self) -> None:
        """Stop what plays, whoever started it."""
        self._audition.stop(self._audition_failed)

    def _audition_failed(self, error: Exception) -> None:
        warn(
            self,
            "Playback stopped.",
            failure_text(error, (EmulatorError, PlaybackError)),
        )

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        # What it started stops with it; the header's goes on.
        self._audition.release(self, self._audition_failed)
        super().done(result)


class ImportMusicDialog(QDialog):
    """File > Import > Music...: an AddmusicK ``.txt``, the shared samples
    folder it may need, its setting; the build's report on it and a Play
    before Import. Or a recording, a track: what the decoder says of it, its
    setting, loop point and volume, and a Play of it as it arrived."""

    def __init__(
        self,
        project: Project,
        reading: Reading | None,
        play: Callable[[str, Callable[[], bytes]], None],
        parent: QWidget | None = None,
        play_recording: Callable[[str, Path], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Import Music")
        self.resize(640, 480)
        self._project = project
        self._reading = reading
        self._play = play
        self._play_recording = play_recording
        self._work = tempfile.TemporaryDirectory(prefix="shiny-egg-import-")
        self.package: Package | None = None
        self.trial: Trial | None = None
        #: The recording chosen, as the decoder read it; ``None`` for a
        #: package.
        self.recording: Recording | None = None
        self._taken = {
            row.song.setting
            for row in project_audio.listed(project)
            if row.song is not None
        }
        self.source = QLineEdit()
        self.source.setReadOnly(True)
        self.library = QLineEdit()
        self.library.setReadOnly(True)
        self.library.setPlaceholderText("none")
        self.name = QLineEdit()
        self.setting = QComboBox()
        self._offer(OWN_SETTINGS + STOCK_SETTINGS)
        self.base = QComboBox()
        for setting in STOCK_SETTINGS:
            self.base.addItem(f"{spelled(setting)}'s set", setting)
        self.setting.currentIndexChanged.connect(self._check)
        self.base.setToolTip(SET_TIP)
        self.base.currentIndexChanged.connect(self._check)
        self.about = QLabel()
        self.loop = QSpinBox()
        self.loop.setGroupSeparatorShown(True)
        self.loop.setToolTip("Where the track loops back to, counted in samples.")
        self.once = QCheckBox("No loop")
        self.once.toggled.connect(lambda once: self.loop.setEnabled(not once))
        self.loop_note = QLabel()
        self.volume = QSpinBox()
        self.volume.setRange(VOLUMES[0], VOLUMES[-1])
        self.volume.setValue(VOLUMES[-1])
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        form = self.form = QFormLayout()
        form.addRow("Song", self._picker(self.source, "Choose...", self._choose_source))
        library = self._picker(self.library, "Choose...", self._choose_library)
        form.addRow("Shared samples", library)
        form.addRow("Recording", self.about)
        form.addRow("Name", self.name)
        form.addRow("Setting", self.setting)
        form.addRow("Sound set", self.base)
        loop = _pair(self.loop, self.once)
        form.addRow("Loop point (samples)", loop)
        form.addRow("", self.loop_note)
        form.addRow("Volume (0-255)", self.volume)
        #: The form's fields shown for a package, and for a recording.
        self.package_fields = (library,)
        self.track_fields = (self.about, loop, self.loop_note, self.volume)
        self.play_button = push_button(
            "Play", self.play, "Play the song as it would sound in the game."
        )
        self.buttons = ok_cancel_box(self, "Import")
        column = QVBoxLayout(self)
        column.addLayout(form)
        column.addWidget(self.report, 1)
        column.addLayout(button_row(None, [self.play_button]))
        column.addWidget(self.buttons)
        self._show_kind()
        self._enable()

    def _offer(self, settings: tuple[int, ...]) -> None:
        """Fill the Setting combo with ``settings`` no song takes."""
        self.setting.blockSignals(True)
        self.setting.clear()
        for setting in settings:
            if setting not in self._taken:
                own = (
                    "new setting"
                    if setting in OWN_SETTINGS
                    else "replaces the stock song"
                )
                self.setting.addItem(f"{spelled(setting)} ({own})", setting)
        self.setting.blockSignals(False)

    def _show_kind(self) -> None:
        """Show the rows of a package, or of a recording."""
        track = self.recording is not None
        for field in self.package_fields:
            self.form.setRowVisible(field, not track)
        for field in self.track_fields:
            self.form.setRowVisible(field, track)

    def _picker(self, line: QLineEdit, text: str, act: Callable[[], None]) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(line, 1)
        layout.addWidget(QPushButton(text, clicked=act))
        return row

    def _choose_source(self) -> None:
        chosen = self.choose_file()
        if chosen is not None:
            save_folder_setting(IMPORT_KEY, chosen)
            self.source.setText(str(chosen))
            self._read()

    def _choose_library(self) -> None:
        chosen = self.choose_folder()
        if chosen is not None:
            self.library.setText(str(chosen))
            self._read()

    def choose_file(self) -> Path | None:
        """The ``.txt`` or the recording, ``None`` if cancelled; a method so
        tests replace it."""
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            f"{APP_NAME} - Import Music",
            str(load_folder_setting(IMPORT_KEY)),
            MUSIC_FILTER,
        )
        return Path(chosen) if chosen else None

    def choose_folder(self) -> Path | None:
        """The shared samples folder, ``None`` if cancelled."""
        chosen = QFileDialog.getExistingDirectory(
            self, f"{APP_NAME} - Shared Samples", str(load_folder_setting(IMPORT_KEY))
        )
        return Path(chosen) if chosen else None

    def set_source(self, source: Path, library: Path | None = None) -> None:
        """Take ``source`` and ``library`` as chosen."""
        self.source.setText(str(source))
        self.library.setText("" if library is None else str(library))
        self._read()

    def _read(self) -> None:
        self.package = None
        self.recording = None
        self.trial = None
        if not self.source.text():
            return
        path = Path(self.source.text())
        if is_recording(path):
            self._read_recording(path)
            return
        self._offer(OWN_SETTINGS + STOCK_SETTINGS)
        _allow(self.base, STOCK_SETTINGS)
        self._show_kind()
        library = Path(self.library.text()) if self.library.text() else None
        try:
            self.package = project_audio.read_package(path, library)
        except (CustomSongError, OSError) as error:
            self.report.setPlainText(str(error))
            self._enable()
            return
        self.name.setText(self.package.title)
        self._check()

    def _read_recording(self, path: Path) -> None:
        """Take the recording at ``path``: what the decoder says of it, and
        the settings a track may take."""
        try:
            found = probe(path)
            package = project_tracks.recording(path)
        except (DecodeError, OSError) as error:
            self.report.setPlainText(f"{path.name} cannot be read: {error}")
            self._show_kind()
            self._enable()
            return
        self.recording, self.package = found, package
        self._offer(project_tracks.track_settings(self._project))
        sets = project_tracks.track_sets(self._project)
        _allow(self.base, sets)
        if self.base.currentData() not in sets:
            self.base.setCurrentIndex(self.base.findData(sets[0]))
        self._show_kind()
        channels = {1: "mono", 2: "stereo"}.get(
            found.channels, f"{found.channels} channels"
        )
        self.about.setText(
            f"{format_name(path.name)}, {found.rate:,} Hz, {channels}, "
            f"{project_tracks.clock(found.seconds)} ({found.frames:,} samples)"
        )
        self.loop.setRange(0, max(found.frames - 1, 0))
        self.loop.setValue(0)
        self.once.setChecked(False)
        self.loop_note.setText(
            ""
            if found.rate == RATE
            else f"Counted in the recording's own samples at {found.rate:,} Hz; "
            f"it is stored at {RATE:,} Hz."
        )
        self.name.setText(package.title)
        self._check()

    def song(self) -> CustomSong:
        """The song as chosen."""
        package = self.package
        id = project_audio.new_id(self._project, package)
        if self.recording is not None:
            loop = None
            if not self.once.isChecked():
                loop = project_tracks.stored_loop(
                    self.loop.value(), self.recording.rate
                )
            return project_tracks.track_for(
                package,
                id,
                self.name.text().strip() or package.title,
                self.setting.currentData(),
                loop,
                self.volume.value(),
                self.base.currentData(),
            )
        song = project_audio.song_for(
            package, id, self.setting.currentData(), self.base.currentData()
        )
        return CustomSong(
            song.id,
            self.name.text().strip() or song.name,
            song.source,
            song.setting,
            song.set,
            song.echo,
            song.samples,
        )

    def _check(self) -> None:
        self.base.setEnabled(self.setting.currentData() in OWN_SETTINGS)
        if self.package is None or self.setting.currentData() is None:
            self._enable()
            return
        if self.recording is not None:
            chosen = self.setting.currentData()
            place = (
                f"setting {spelled(chosen)}'s song"
                if chosen not in OWN_SETTINGS
                else f"the song of {spelled(self.base.currentData())}'s set, on "
                f"setting {spelled(chosen)}"
            )
            self.report.setPlainText(
                f"A track: with {MSU1_MUSIC.name} on, it plays in place of "
                f"{place}. The recording is kept as it is; "
                f"building writes it as a .pcm file beside the ROM, about "
                f"{self.recording.seconds * RATE * 4 / 1e6:,.1f} MB."
            )
            self._enable()
            return
        song = self.song()
        folder = Path(self._work.name) / song.id
        project_audio.stage(folder, self.package, song)
        built = (
            None
            if self._reading is None or self._reading.map is None
            else self._reading.map.built
        )
        self.trial = project_audio.trial(
            folder, song, built, project_audio.streams_in_file(self._project)
        )
        self.report.setPlainText(
            "\n".join([trial_text(self.trial, None), *report_lines(self.trial, None)])
        )
        self._enable()

    def _enable(self) -> None:
        if self.recording is not None:
            ok = self.package is not None
            placed = ok and self._play_recording is not None
        else:
            ok = (
                self.package is not None
                and self.trial is not None
                and self.trial.refused is None
            )
            placed = ok and self.trial.placed is not None
        self.buttons.button(self.buttons.StandardButton.Ok).setEnabled(
            ok and self.setting.currentData() is not None
        )
        self.play_button.setEnabled(placed)

    def play(self) -> None:
        if self.recording is not None:
            self._play_recording(self.name.text().strip(), Path(self.source.text()))
            return
        trial = self.trial
        if trial is None or trial.placed is None:
            return
        tables = self._reading.map.built.tables
        song = trial.song
        self._play(
            song.name,
            lambda: audio.laid_out_image(
                tables, song.set, trial.placed.layout, song.name
            ),
        )
