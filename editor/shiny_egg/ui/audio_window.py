"""Project > Audio: the project's songs, the song sets made of them and the
music IDs that load those, then the stock songs, sound effects and samples of
the last build, its audio memory, and an audition of any of them.

The first three tabs are a song's way into the game, in order: Imported
Songs adds it (:meth:`AudioWindow.add_song`, :meth:`AudioWindow.add_track`),
asking nothing but its file; Song Sets puts it in a song set and fits it
(:mod:`shiny_egg.ui.song_sets_tab`); Music IDs gives the song set its music
IDs. An MSU-1 track (:mod:`shiny_egg.project_tracks`) goes the same way. A
song's settings save by themselves as they change; a song set's wait for
Apply.

Everything shown is read off the UI thread (:func:`shiny_egg.project_audio.
reading`) from the last build and the project's ``music/`` folder; besides
those three, the window changes the project only by replacing or reverting a
sample in the overlay. The
audition plays a cold-boot ``.spc`` composed here (:mod:`shiny_egg.audio`) in
the editor's one audition (:class:`~shiny_egg.ui.audition_player.AuditionPlayer`),
which the header's Music row shares: the last Play wins, either Stop stops,
and closing the window stops what it started. ``docs/editor/audio.md`` is the
design.
"""

from __future__ import annotations

from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import (
    APP_NAME,
    audio,
    features,
    level_settings,
    project_audio,
    project_sets,
    project_tracks,
)
from shiny_egg.emu import EmulatorError
from shiny_egg.project_audio import (
    TRACK_TYPE,
    ProjectSong,
    Reading,
    SampleError,
    SampleFile,
    SongTrial,
)
from shiny_egg.project_tracks import RECORDING_SUFFIXES, DecodeError
from shiny_egg.text_search import holds_words
from shiny_egg.ui.audio_parts import (
    HEARD_ALONE,
    KIND_COLORS,
    LOCATE_SAMPLES_TIP,
    SAMPLES_TIP,
    SMW_KEY,
    SPLIT_MARGIN,
    RoomBar,
    TrackFields,
    Waveform,
    fit_columns,
    located_smw,
    pair,
    room_title,
    samples_text,
    selected,
    size_text,
    song_report,
    song_text,
    split_page,
    stock_names,
    unheard_text,
)
from shiny_egg.ui.audition_player import STOPPED, AuditionPlayer, PlaybackError
from shiny_egg.ui.messages import (
    APPLY,
    SECTION_GAP,
    SectionHeader,
    ask_pending,
    button_row,
    close_box,
    confirm,
    failure_text,
    filter_line,
    heading,
    note,
    push_button,
    scrolled,
    section,
    warn,
)
from shiny_egg.ui.project_windows import ProjectWindow
from shiny_egg.ui.reading_overlay import ReadingOverlay
from shiny_egg.ui.settings import (
    load_folder_setting,
    save_folder_setting,
    save_str_setting,
)
from shiny_egg.ui.song_sets_tab import SongSetsTab
from shiny_egg.ui.theme import error_color, follow_theme, paint_error
from shiny_egg.ui.track_decoder import probe
from shiny_egg.wording import and_list, quantity
from shiny_egg.workspace import Workspace
from yi_tools import brr
from yi_tools.audio import BRR_BLOCK, AudioError
from yi_tools.custom_songs import (
    ADDED_SETTINGS,
    HEADER_SETTINGS,
    OWN_SETTINGS,
    SETTINGS,
    TEMPLATES,
    CustomSong,
    CustomSongError,
    SongSet,
    spelled,
)
from yi_tools.custom_songs import TITLE as TITLE_KEY
from yi_tools.features import CUSTOM_AUDIO, MSU1_MUSIC
from yi_tools.item_locks import INHERIT, LOCKED, UNLOCKED, lock_of

TITLE = "Audio"
#: The footer's name for SMW's samples, and what a song lacking one says to
#: do while none are located.
SMW = "SMW samples"
LOCATE_SMW = "Or locate the SMW samples below."
#: The widest a located folder's name is shown, elided in the middle.
SMW_NAME_WIDTH = 140
READING = "Reading the last build..."
#: Over the tabs while a reading takes long enough to be felt.
OVERLAY_MESSAGE = "Reading the project's audio..."
SAMPLE_KEY = "audio/sample_folder"
EXPORT_KEY = "audio/export_folder"
EXPORT_TIP = "Save the song as a .spc file, as it sounds in a level."
#: The folder a song or a recording was last added from, and a samples
#: folder last chosen in.
ADD_KEY = "audio/import_folder"
PACKAGE_FILTER = "AddmusicK songs (*.txt)"
RECORDING_FILTER = f"Recordings ({' '.join(f'*{one}' for one in RECORDING_SUFFIXES)})"
#: On Add MSU-1 Track..., and on it while MSU-1 music is off.
ADD_TRACK_TIP = "Add a recording, for the Song Sets tab to use."
MSU_OFF_TIP = f"Switch {MSU1_MUSIC.name} on in Project > Features to add a recording."
#: On a song's own Play and Export SPC....
PLAY_TIP = "Play the song alone, as it was written."
EXPORT_SONG_TIP = "Save the song alone as a .spc file, as it was written."
SAMPLE_FILTER = "Samples (*.brr *.wav)"
#: How far a sample's pitch goes from its own rate, in semitones.
PITCH_RANGE = 24
NO_SONG = "No song selected"
NO_SAMPLE = "No sample selected"
NO_SONGS = "No songs yet. Add Song... adds an AddmusicK song."
#: The Imported Songs list's Type cells, and its header's tip.
AMK = "AMK"
MSU = "MSU"
TYPE_TIP = f"{AMK}: an AddmusicK song. {MSU}: an {TRACK_TYPE}."
#: The Imported Songs list's Size column, which also marks a song that cannot
#: be built or read; its header's tip, and its cell for one refused.
SIZE_COLUMN = 3
SIZE_TIP = (
    "The audio memory the song's samples and its song data take, as compiled. "
    "An MSU-1 track takes none."
)
REFUSED = "Cannot be built"
#: The Music IDs tab's choice of the stock song, and what an own music ID
#: plays with nothing of the project's on it.
STOCK = "Stock"
NO_SONG_PLAYS = "No song"
#: How many levels a Levels cell names before "...".
LEVELS_SHOWN = 8

#: A replaced sample's Status.
REPLACED = "Replaced"
#: What to do next with a song just added.
PUT_IN_SET = " Put it in a song set on the Song Sets tab."
PENDING_QUESTION = "Apply the changes to {sets}?"
#: How the Music IDs tab tells a song set from a stock song.
SET_KIND = "song set"
#: The Music IDs tab's Pause menu items, by choice; Inherit, a row only while
#: the selected music ID's file holds it, and its tip; the combo's tip, on it
#: while a level can have its own, and for what the game loads itself.
ITEM_LOCKS = {UNLOCKED: "Unlocked", LOCKED: "Locked"}
INHERIT_NAME = "Inherit"
ITEM_LOCK_TIP = (
    "Whether the items in the pause menu can be used in levels with this music ID."
)
INHERIT_TIP = (
    "Leaves the items as they are when the music loads. Entering a level or a room "
    "unlocks them first, so only music that starts during a level, the giant "
    "Bowser's $0C, can keep them locked."
)
LEVEL_LOCK_TIP = (
    f"{ITEM_LOCK_TIP} A level's own choice in Level > Level Header wins over this one."
)
GAME_MODE_LOCK_TIP = "The game loads this music by itself, for no level."
#: What the status line says of a music ID given each.
LOCK_NEWS = {
    UNLOCKED: "unlocks the pause menu items",
    LOCKED: "locks the pause menu items",
}
#: On the Music IDs tab's Set and Song, and on it for what the game loads
#: itself.
SET_AND_SONG_TIP = (
    "The sound set this music ID loads, by its Set ID in the last build, and "
    "what it plays: its stock song, or one of the project's song sets. "
    "Choosing one saves it."
)
GAME_MODE_TIP = (
    "The game loads this music by itself. A song set on the {template} "
    "template replaces it: New Set... in the Song Sets tab makes one."
)
#: A song set of a track alone on an added music ID with Custom audio off,
#: which no build takes.
ADDED_OFF_TIP = (
    f"Turn on {CUSTOM_AUDIO.name} in Project > Features to play this song set on "
    f"music IDs {spelled(ADDED_SETTINGS[0])}-{spelled(ADDED_SETTINGS[-1])}."
)
#: What a music ID with no stock song plays with nothing on it and a Title
#: set, which their levels load, and the tip on Set and
#: Song then.
TITLE_ROW = "{none}; its levels load {name} ({kind}), for {serves}"
TITLE_ROW_TIP = (
    "With no song of its own, this music ID starts no song and loads the "
    "sound set of {serves}, which the song set {name} replaces: in its levels, "
    "any song the game asks for is one of {name}'s. Choose a song set here to "
    "give it its own."
)
BOUND_TIP = (
    "The song set {name} plays for {serves}, which loads this music ID's "
    "sound set: levels with this music ID load it too. Remove the song set "
    "to choose something else here."
)


def game_modes() -> tuple[int, ...]:
    """The settings bound templates serve that no level loads, which the game
    loads by itself: a row each under the music IDs."""
    return tuple(
        one.setting
        for one in TEMPLATES.values()
        if one.bound and one.setting not in SETTINGS
    )


def added_rows(
    plays: Container[int], levels: Mapping[int, int], kept: int | None
) -> tuple[int, ...]:
    """The added music IDs the Music IDs tab lists: each in ``plays``, those
    something of the project's is on, each a level loads by ``levels``, and
    ``kept``, the row selected; and the lowest free one, to use next."""
    loaded = set(levels.values())
    used = [s for s in ADDED_SETTINGS if s in plays or s in loaded]
    free = [s for s in ADDED_SETTINGS if s not in used][:1]
    return tuple(s for s in ADDED_SETTINGS if s in used or s in free or s == kept)


def _row_text(item: QTreeWidgetItem) -> str:
    """Every column of ``item``, as a search reads it."""
    return " ".join(item.text(column) for column in range(item.columnCount()))


#: The Stock Songs column that takes the room left over.
STOCK_NAME = 1


def _levels_text(levels: Sequence[int]) -> str:
    """A Levels cell: the first few levels, then ``...``."""
    shown = ", ".join(f"${level:02X}" for level in levels[:LEVELS_SHOWN])
    return shown + (" ..." if len(levels) > LEVELS_SHOWN else "")


def _header_tips(tree: QTreeWidget, tips: dict[int, str]) -> None:
    """Give ``tree``'s column headers ``tips``, by column."""
    header = tree.headerItem()
    for column, tip in tips.items():
        header.setToolTip(column, tip)


class AudioWindow(ProjectWindow):
    """Project > Audio. ``features_changed`` says a feature was switched on
    from here, so the main window reads the project's features again."""

    TITLE = TITLE
    features_changed = Signal()

    def __init__(self, audition: AuditionPlayer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.resize(1000, 680)
        self._reader = self._reader_for()
        self._reading: Reading | None = None
        #: The song the fields show, as saved; ``None`` for none.
        self._shown_song: CustomSong | None = None
        #: The id of the song to select at the next reading, once.
        self._select: str | None = None
        #: Whether the fields are being filled, not edited.
        self._filling = False
        #: What the next reading's status line says first, once.
        self._news = ""
        self._audition = audition
        self.status = note(READING)
        self.smw_status = QLabel()
        self.locate_button = push_button(
            "&Locate...",
            self.locate_smw_samples,
            "Choose the folder with the Super Mario World samples. Songs that use "
            "them get copies in the project.",
        )
        self._show_smw()
        self.tabs = QTabWidget()
        self.tabs.addTab(self._songs_tab(), "Imported Songs")
        self.sets_tab = SongSetsTab(self)
        self.tabs.addTab(self.sets_tab, "Song Sets")
        self.tabs.addTab(self._settings_tab(), "Music IDs")
        self.tabs.addTab(self._stock_tab(), "Stock Songs")
        self.tabs.addTab(self._sounds_tab(), "Sound Effects")
        self.tabs.addTab(self._samples_tab(), "Samples")
        self.tabs.addTab(self._room_tab(), "Audio Memory")
        self.playing = note(audition.text)
        self._listen(audition.changed, self._show_playing)
        column = QVBoxLayout(self)
        column.addWidget(self.tabs, 1)
        self.playing.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        foot = QHBoxLayout()
        foot.addWidget(self.status, 1)
        foot.addWidget(self.playing, 1)
        foot.addWidget(self._stop_button("&Stop"))
        close = close_box(self)
        # Return ends the editing of a field, and closes nothing.
        close.button(close.StandardButton.Close).setAutoDefault(False)
        foot.addWidget(close)
        column.addLayout(foot)
        # The tabs alone: Stop and Close stay usable.
        self.overlay = ReadingOverlay(self.tabs, OVERLAY_MESSAGE)

    @property
    def reading(self) -> bool:
        """A reading of the project is on its way."""
        return self._reader.reading

    # -- the tabs --------------------------------------------------------------

    def _songs_tab(self) -> QWidget:
        self.project_songs = QTreeWidget()
        self.project_songs.setHeaderLabels(["Name", "Type", "Used by", "Size"])
        self.project_songs.setRootIsDecorated(False)
        _header_tips(
            self.project_songs,
            {
                1: TYPE_TIP,
                2: "The song sets that play the song, and in which slots.",
                SIZE_COLUMN: SIZE_TIP,
            },
        )
        self.project_songs.currentItemChanged.connect(lambda *_: self._song_selected())
        self.project_songs.itemDoubleClicked.connect(
            lambda *_: self.play_project_song()
        )
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.project_songs, 1)
        self.add_track_button = push_button("Add &MSU-1 Track...", self.add_track)
        row = button_row(
            None,
            [
                push_button(
                    "Add S&ong...",
                    self.add_song,
                    "Add an AddmusicK song, for the Song Sets tab to use.",
                ),
                self.add_track_button,
            ],
        )
        column.addLayout(row)
        smw = button_row(None, [])
        smw.insertWidget(0, self.smw_status)
        smw.insertWidget(1, self.locate_button)
        column.addLayout(smw)

        right = QWidget()
        side = QVBoxLayout(right)
        side.setContentsMargins(SPLIT_MARGIN, 0, 0, 0)
        self.song_title = heading(NO_SONG)
        self.song_title.setWordWrap(True)
        self.song_status = note()
        self.song_status.setForegroundRole(QPalette.ColorRole.WindowText)
        #: Whether the song shown cannot be built: its status in the error's
        #: ink.
        self._song_error = False
        follow_theme(self, self._paint_status)
        self.song_body = QWidget()
        body = QVBoxLayout(self.song_body)
        body.setContentsMargins(0, 0, 0, 0)
        form = section(body, "Settings")
        self.song_name = QLineEdit()
        form.addRow("Name", self.song_name)
        self.song_samples = QLabel()
        self.song_samples.setWordWrap(True)
        self.choose_samples_button = push_button(
            "Locate Missing Sa&mples...",
            self.choose_samples,
            LOCATE_SAMPLES_TIP,
        )
        self._samples_row = pair(self.song_samples, self.choose_samples_button)
        # The names missing wrap over the row's whole width.
        self._samples_row.layout().setStretch(0, 1)
        self._samples_row.layout().setStretch(2, 0)
        self._samples_row.setToolTip(SAMPLES_TIP)
        form.addRow("Samples", self._samples_row)
        self._song_form = form
        self.track_fields = TrackFields(form)
        for signal in (
            self.song_name.editingFinished,
            self.track_fields.loop.editingFinished,
            self.track_fields.once.toggled,
            self.track_fields.volume.editingFinished,
        ):
            signal.connect(lambda *_: self._save_fields())
        self.play_song_button = push_button("&Play", self.play_project_song, PLAY_TIP)
        self.export_song_button = push_button(
            "E&xport SPC...", self.export_project_song
        )
        body.addLayout(
            button_row(
                None,
                [
                    self.play_song_button,
                    self._stop_button(),
                    self.export_song_button,
                    push_button(
                        "&Remove...",
                        self.remove_song,
                        "Remove the song from the project.",
                    ),
                ],
            )
        )
        body.addSpacing(SECTION_GAP)
        body.addWidget(SectionHeader("Build report"))
        self.song_report = QPlainTextEdit()
        self.song_report.setReadOnly(True)
        body.addWidget(self.song_report, 1)
        side.addWidget(self.song_title)
        side.addWidget(self.song_status)
        side.addWidget(self.song_body, 1)
        self._show_song()
        return split_page(left, right)

    def _stock_tab(self) -> QWidget:
        self.stock_search = filter_line("Search")
        self.stock_search.textChanged.connect(lambda: self._filter_stock())
        self.stock_songs = QTreeWidget()
        self.stock_songs.setHeaderLabels(
            [
                "Song ID",
                "Name",
                "Set ID",
                "Music ID",
                "Levels",
                "Size",
                "Echo delay",
            ]
        )
        header = self.stock_songs.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(STOCK_NAME, QHeaderView.ResizeMode.Stretch)
        _header_tips(
            self.stock_songs,
            {
                2: "The sound set the song is in: its row in the game's "
                "table of audio data blocks.",
                6: "The longest echo delay the song sets; blank for no echo.",
            },
        )
        self.stock_songs.currentItemChanged.connect(lambda *_: self._enable_stock())
        self.stock_songs.itemDoubleClicked.connect(lambda *_: self.play_stock_song())
        self.play_stock_button = push_button(
            "&Play",
            self.play_stock_song,
            "Play the song as it sounds in a level.",
        )
        self.export_stock_button = push_button(
            "E&xport SPC...", self.export_stock_song, EXPORT_TIP
        )
        page = QWidget()
        column = QVBoxLayout(page)
        column.addWidget(
            note("The stock songs, grouped by the music IDs that load them.")
        )
        column.addWidget(self.stock_search)
        column.addWidget(self.stock_songs, 1)
        column.addLayout(
            button_row(
                None,
                [
                    self.play_stock_button,
                    self._stop_button(),
                    self.export_stock_button,
                ],
            )
        )
        self._enable_stock()
        return page

    def _settings_tab(self) -> QWidget:
        self.settings_list = QTreeWidget()
        self.settings_list.setHeaderLabels(
            ["Music ID", "Set ID", "Set and Song", "Levels"]
        )
        self.settings_list.setRootIsDecorated(False)
        _header_tips(
            self.settings_list,
            {
                1: "The sound set this music ID loads in the last build: its row in "
                "the game's table of audio data blocks.",
                2: "What levels with this music ID play: its stock song, or the "
                "project's song set.",
                3: "The levels that play this music ID.",
            },
        )
        self.settings_list.currentItemChanged.connect(lambda *_: self._show_setting())
        self.setting_song = QComboBox()
        self.setting_song.setToolTip(SET_AND_SONG_TIP)
        self.setting_song.activated.connect(lambda _: self._setting_song_chosen())
        self.item_lock = QComboBox()
        for lock, name in ITEM_LOCKS.items():
            self.item_lock.addItem(name, lock)
        self.item_lock.activated.connect(lambda _: self._item_lock_chosen())
        page = QWidget()
        column = QVBoxLayout(page)
        row = QHBoxLayout()
        # Alt+S is Stop's, under every tab.
        self.setting_song_label = QLabel("S&et and Song")
        self.setting_song_label.setBuddy(self.setting_song)
        row.addWidget(self.setting_song_label)
        row.addWidget(self.setting_song, 1)
        self.item_lock_label = QLabel("&Pause menu items")
        self.item_lock_label.setBuddy(self.item_lock)
        row.addWidget(self.item_lock_label)
        row.addWidget(self.item_lock)
        column.addLayout(row)
        column.addWidget(self.settings_list, 1)
        self._show_setting()
        return page

    def _sounds_tab(self) -> QWidget:
        self.sound_search = filter_line("Search")
        self.sound_search.textChanged.connect(lambda: self._filter_sounds())
        self.sounds = QTreeWidget()
        self.sounds.setHeaderLabels(
            ["ID", "Name", "Voice", "Priority", "Then plays", "Size"]
        )
        _header_tips(
            self.sounds,
            {
                2: "The voice it plays on. A voice plays one sound effect at a time.",
                3: "It replaces the sound effect playing on its voice only "
                "when its priority is as high or higher.",
                4: "Another sound effect it starts along with itself.",
            },
        )
        self.sounds.setRootIsDecorated(False)
        self.sounds.itemDoubleClicked.connect(lambda *_: self.play_sound())
        page = QWidget()
        column = QVBoxLayout(page)
        column.addWidget(note("The stock sound effects. They cannot be changed here."))
        column.addWidget(self.sound_search)
        column.addWidget(self.sounds, 1)
        column.addLayout(
            button_row(
                None,
                [
                    push_button(
                        "&Play",
                        self.play_sound,
                        "Play the sound effect as it sounds in a level.",
                    ),
                    self._stop_button(),
                ],
            )
        )
        return page

    def _samples_tab(self) -> QWidget:
        self.sample_search = filter_line("Search")
        self.sample_search.textChanged.connect(lambda: self._filter_samples())
        self.replaced_only = QCheckBox("&Replaced only")
        self.replaced_only.setToolTip("Show only the samples you replaced.")
        self.replaced_only.toggled.connect(lambda: self._filter_samples())
        self.samples = QTreeWidget()
        self.samples.setHeaderLabels(["Sample", "Size", "Loop start", "Status"])
        self.samples.setRootIsDecorated(False)
        self.samples.currentItemChanged.connect(lambda *_: self._show_sample())
        self.samples.itemDoubleClicked.connect(lambda *_: self.play_sample())
        left = QWidget()
        column = QVBoxLayout(left)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.sample_search)
        column.addWidget(self.replaced_only)
        column.addWidget(self.samples, 1)

        self.sample_title = heading(NO_SAMPLE)
        self.sample_about = note()
        self.waveform = Waveform()
        self.pitch = QSpinBox()
        self.pitch.setRange(-PITCH_RANGE, PITCH_RANGE)
        self.pitch.setSuffix(" semitones")
        self.play_sample_button = push_button(
            "&Play", self.play_sample, "Play the sample at the chosen pitch."
        )
        self.replace_sample_button = push_button(
            "R&eplace...",
            self.replace_sample,
            "Replace the sample with a .brr or .wav file.",
        )
        self.revert_button = push_button(
            "Re&vert",
            self.revert_sample,
            "Put the stock sample back.",
        )
        right = QWidget()
        side = QVBoxLayout(right)
        side.setContentsMargins(SPLIT_MARGIN, 0, 0, 0)
        side.addWidget(self.sample_title)
        side.addWidget(self.sample_about)
        side.addWidget(self.waveform)
        pitch = QHBoxLayout()
        pitch.addWidget(QLabel("Pitch"))
        pitch.addWidget(self.pitch)
        pitch.addWidget(self.play_sample_button)
        pitch.addWidget(self._stop_button())
        pitch.addStretch(1)
        side.addLayout(pitch)
        side.addLayout(
            button_row(None, [self.replace_sample_button, self.revert_button])
        )
        side.addWidget(
            note(
                "A replacement can be no larger than the stock sample, and loops "
                "where the stock sample does."
            )
        )
        side.addStretch(1)
        self._show_sample()
        return split_page(left, right)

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
        column.addWidget(note(legend + "&nbsp;&nbsp;&nbsp; Blank: free"))
        column.addWidget(scroll, 1)
        return page

    # -- reading ---------------------------------------------------------------

    def _entered(self, workspace: Workspace) -> None:
        # What played while it was closed was not heard.
        self._show_playing()
        self._enable_add_track()

    def _subscribe(self, workspace: Workspace) -> None:
        # Project > Features tells the workspace that its inputs changed.
        self._following.follow(
            workspace, changed=self.stale, inputs_changed=self._inputs_changed
        )

    def _inputs_changed(self) -> None:
        """The project's features may be others."""
        self._enable_add_track()
        self._show_item_lock(self._current_setting())

    def _enable_add_track(self) -> None:
        """Offer Add MSU-1 Track... while MSU-1 music is on, which is what
        plays one."""
        on = project_tracks.music_on(self._workspace.project)
        self.add_track_button.setEnabled(on)
        self.add_track_button.setToolTip(ADD_TRACK_TIP if on else MSU_OFF_TIP)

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
            self._not_read,
        )
        self.overlay.begin()

    def _not_read(self, error: Exception) -> None:
        self.overlay.end()
        self.status.setText(
            failure_text(error, (AudioError, CustomSongError, SampleError))
        )

    def _built(self) -> None:
        self.refresh()

    def _leaving(self) -> None:
        self.overlay.end()
        self._shown_song = None
        self.sets_tab.drafts.clear()
        # The row selected is kept listed, of this project alone.
        self.settings_list.clear()

    def say(self, news: str) -> None:
        """Say ``news`` first on the status line of the next reading."""
        self._news = news

    def _show(self, reading: Reading) -> None:
        self.overlay.end()
        self._reading = reading
        said = reading.unread or self._summary(reading)
        self.status.setText(f"{self._news} {said}" if self._news else said)
        self._news = ""
        self._fill_stock(reading)
        self._fill_project(reading)
        self.sets_tab.show_reading(reading)
        self._fill_settings(reading)
        self._fill_sounds(reading)
        self._fill_samples(reading)
        self._fill_room(reading)

    @staticmethod
    def _summary(reading: Reading) -> str:
        on = "on" if reading.map.built.custom else "off"
        return f"Showing the last build, with {CUSTOM_AUDIO.name} {on}."

    def _fill_stock(self, reading: Reading) -> None:
        self.stock_songs.clear()
        if reading.map is not None:
            owners = self._owners(reading)
            named = self._built_names(reading)
            # A row no setting names starts no song: it has no group.
            by_row = {
                row.row: QTreeWidgetItem(
                    [
                        row.name
                        if row.row not in owners
                        else f"{row.name} ({owners[row.row]})"
                    ]
                )
                for row in reading.map.sets
                if row.settings
            }
            self.stock_songs.addTopLevelItems(list(by_row.values()))
            for item in by_row.values():
                item.setFirstColumnSpanned(True)
            for song in reading.map.songs:
                item = QTreeWidgetItem(
                    [
                        f"${song.id:02X}",
                        song.name
                        or next(
                            (
                                named[song.row, one]
                                for one in song.ids
                                if (song.row, one) in named
                            ),
                            "",
                        ),
                        audio.set_id(song.row),
                        audio.settings_text(song.entry_of),
                        _levels_text(song.levels),
                        size_text(song.size),
                        "" if song.echo is None else str(song.echo),
                    ]
                )
                item.setData(0, Qt.ItemDataRole.UserRole, song)
                by_row[song.row].addChild(item)
            for item in by_row.values():
                item.setExpanded(True)
        fit_columns(self.stock_songs, STOCK_NAME)
        self._filter_stock()
        self._enable_stock()

    def _owners(self, reading: Reading) -> dict[int, str]:
        """Each row the last build gave a song set, with what it is:
        ``song set Castle``."""
        sets = reading.set_names
        return {
            one["row"]: f"{SET_KIND} {sets.get(id, id)}"
            for id, one in reading.built_sets.items()
        }

    def _replaced(self, reading: Reading, owners: dict[int, str]) -> dict[int, str]:
        """Each stock row the last build left unnamed, with the project's
        song sets whose rows its settings now load (``owners``,
        :meth:`_owners`): ``the song set Islands``."""
        row_of = reading.map.built.tables.row_of
        return {
            row.set.row: and_list(
                list(dict.fromkeys(f"the {owners[row_of[s]]}" for s in row.set.was))
            )
            for row in reading.map.room
            if row.set.was
        }

    def _built_names(self, reading: Reading) -> dict[tuple[int, int], str]:
        """Each song ID of a song set's row in the last build that plays a
        project's song, by its row and ID, with the song's name. A song is
        named by any song ID that leads to it
        (:attr:`~shiny_egg.audio.SongInfo.ids`)."""
        names = reading.song_names
        found = {}
        for one in reading.built_sets.values():
            for slot in one["slots"]:
                if slot["song"] is not None:
                    found.setdefault(
                        (one["row"], slot["song_id"]),
                        names.get(slot["song"], slot["song"]),
                    )
        return found

    def _fill_project(self, reading: Reading) -> None:
        current = self._current_song()
        kept = self._select or (None if current is None else current.id)
        self._select = None
        # Its rows are the last reading's until they are filled again.
        self.project_songs.blockSignals(True)
        self.project_songs.clear()
        sets = reading.saved_sets
        for row in reading.songs:
            song = row.song
            if song is None:
                cells = [row.path.name, "", ""]
            else:
                kind = MSU if song.track else AMK
                cells = [song.name, kind, project_sets.used_by(sets, song)]
            size, error = self._size_of(row)
            item = QTreeWidgetItem([*cells, size])
            item.setData(0, Qt.ItemDataRole.UserRole, row)
            item.setData(SIZE_COLUMN, Qt.ItemDataRole.UserRole, error)
            self.project_songs.addTopLevelItem(item)
            if song is not None and song.id == kept:
                self.project_songs.setCurrentItem(item)
        if not reading.songs:
            item = QTreeWidgetItem([NO_SONGS])
            self.project_songs.addTopLevelItem(item)
            item.setFirstColumnSpanned(True)
        else:
            fit_columns(self.project_songs)
        self.project_songs.blockSignals(False)
        self._paint_status()
        self._show_song()

    def _fill_settings(self, reading: Reading) -> None:
        """One row per level music ID, the added ones as :func:`added_rows`
        lists them: the Set ID it loads in the last build, what the project
        makes it play, its levels; then one per game mode a bound template
        serves that no level loads, which the game loads by itself
        (:func:`game_modes`)."""
        kept = self._current_setting()
        # The controls above keep the keyboard while the rows are replaced.
        self.settings_list.blockSignals(True)
        self.settings_list.clear()
        plays = self._plays(reading)
        tables = None if reading.map is None else reading.map.built.tables
        # A build without the added music IDs has no row for one.
        rows = {} if tables is None else tables.row_of
        added = added_rows(plays, reading.levels, kept)
        for setting in (*HEADER_SETTINGS, *added, *game_modes()):
            levels = sorted(lv for lv, s in reading.levels.items() if s == setting)
            mode = audio.game_mode(setting)
            item = QTreeWidgetItem(
                [
                    spelled(setting)
                    if setting in SETTINGS
                    else mode[0].upper() + mode[1:],
                    audio.set_id(rows[setting]) if setting in rows else "",
                    self._plays_text(setting, plays.get(setting)),
                    _levels_text(levels),
                ]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, setting)
            self.settings_list.addTopLevelItem(item)
            if setting == kept:
                self.settings_list.setCurrentItem(item)
        self.settings_list.blockSignals(False)
        fit_columns(self.settings_list)
        self._show_setting()

    @staticmethod
    def _plays(reading: Reading) -> dict[int, SongSet]:
        """Each music ID a readable song set plays for, with it."""
        return {
            setting: group for group in reading.saved_sets for setting in group.sent_for
        }

    def _plays_text(self, setting: int, group: SongSet | None) -> str:
        """What music ID ``setting`` plays: the project's song set ``group`` by
        name with the slot it starts, else its stock song as the last build
        names it."""
        if group is not None:
            named = f"{group.name} ({SET_KIND})"
            template = TEMPLATES[group.template]
            if template.bound:
                return f"{named}, for {template.serves}"
            if len(template.slots) == 1:
                return named
            slot = self._entry_slot(group, setting)
            return named if slot is None else f"{named}, starts {slot}"
        if setting in OWN_SETTINGS:
            title = self._title_set()
            if title is None:
                return NO_SONG_PLAYS
            return TITLE_ROW.format(
                none=NO_SONG_PLAYS,
                name=title.name,
                kind=SET_KIND,
                serves=TEMPLATES[title.template].serves,
            )
        if setting not in SETTINGS:
            return self._game_mode_stock(setting)
        stock = stock_names(self._reading)
        if stock is None:
            return STOCK
        return f"{STOCK}: {stock[setting] or 'no song'}"

    def _choice_text(self, setting: int, group: SongSet | None) -> str:
        """Set and Song's item for ``group`` on music ID ``setting``, ``None``
        for its stock song: what it plays (:meth:`_plays_text`) after the Set
        ID it loads where one is known, ``Set $2F: Castle (song set)``. A song
        set's is its row in the last build; the stock one is the music ID's
        row in the build before its song sets, which has none for an added
        music ID without custom audio."""
        reading = self._reading
        if group is not None:
            record = reading.built_sets.get(group.id)
            row = None if record is None else record["row"]
        elif reading.placing is not None:
            row = reading.placing.tables.row_of.get(setting)
        else:
            row = None
        text = self._plays_text(setting, group)
        return text if row is None else f"Set {audio.set_id(row)}: {text}"

    def _title_set(self) -> SongSet | None:
        """The project's song set on the Title template, whose sound set
        :data:`~yi_tools.custom_songs.OWN_SETTINGS` load with no song of
        their own; ``None`` for none."""
        return next(
            (one for one in self._reading.saved_sets if one.template == TITLE_KEY),
            None,
        )

    def _game_mode_stock(self, setting: int) -> str:
        """What the game loads by itself for ``setting`` in the last build:
        the stock song its code asks for first, the first slot's of the
        template that serves it, by name where the reading names it."""
        reading = self._reading
        if reading.map is None:
            return STOCK
        row = reading.map.built.tables.row_of[setting]
        asked = TEMPLATES[audio.bound_to(setting)].slots[0].song_id
        named = next(
            (
                song.name
                for song in reading.map.songs
                if song.row == row and song.id == asked and song.name
            ),
            None,
        )
        return STOCK if named is None else f"{STOCK}: {named}"

    def _entry_slot(self, group: SongSet, setting: int) -> str | None:
        """The name of the slot of ``group`` that music ID ``setting``
        starts: the track's in a set of one alone, else by the stock entry
        songs of the build before its song sets, else by the last build's
        record of it; ``None`` with neither."""
        reading = self._reading
        slot = project_sets.slot_of_track(group, reading.songs_by_id)
        if slot is not None:
            return slot.name
        if reading.placing is not None:
            return project_sets.entry_slot(
                group, setting, reading.placing.entry_songs
            ).name
        start = project_audio.built_start(reading.built_sets.get(group.id), setting)
        if start is None:
            return None
        return TEMPLATES[group.template].slot(start["key"]).name

    def _current_setting(self) -> int | None:
        return selected(self.settings_list)

    def _show_setting(self) -> None:
        """Offer the selected music ID's choices: its stock song and each of
        the project's song sets music IDs load, one whose track cannot play
        there disabled with the reason as its tip (:meth:`_set_refused`). An
        item's data is the set's id, ``None`` for the stock song."""
        setting = self._current_setting()
        self._show_item_lock(setting)
        combo = self.setting_song
        combo.clear()
        combo.setEnabled(setting is not None)
        combo.setToolTip(SET_AND_SONG_TIP)
        if setting is None:
            return
        reading = self._reading
        playing = self._plays(reading).get(setting)
        # What the game loads by itself, and a music ID a bound template's
        # set takes, show what plays and offer nothing.
        if setting not in SETTINGS or (
            playing is not None and TEMPLATES[playing.template].bound
        ):
            combo.addItem(self._choice_text(setting, playing))
            combo.setEnabled(False)
            if playing is None:
                tip = GAME_MODE_TIP.format(
                    template=TEMPLATES[audio.bound_to(setting)].name
                )
            elif setting in SETTINGS:
                tip = BOUND_TIP.format(
                    name=playing.name, serves=TEMPLATES[playing.template].serves
                )
            else:
                tip = f"The song set {playing.name} plays here."
            combo.setToolTip(tip)
            return
        combo.addItem(self._choice_text(setting, None), None)
        title = self._title_set()
        if setting in OWN_SETTINGS and playing is None and title is not None:
            combo.setToolTip(
                TITLE_ROW_TIP.format(
                    serves=TEMPLATES[title.template].serves, name=title.name
                )
            )
        for one in reading.saved_sets:
            # A set on a template that serves one thing of the game alone
            # plays for no music ID.
            if TEMPLATES[one.template].bound:
                continue
            combo.addItem(self._choice_text(setting, one), one.id)
            refused = self._set_refused(one, setting)
            if refused is not None:
                item = combo.model().item(combo.count() - 1)
                item.setEnabled(False)
                item.setToolTip(refused)
        combo.setCurrentIndex(combo.findData(None if playing is None else playing.id))

    def _show_item_lock(self, setting: int | None) -> None:
        """Show whether ``setting`` locks the pause menu's items, the project's
        choice or else the game's; nothing for none or a game mode. Inherit
        is a row only while ``setting`` holds it. While Advanced level
        settings is on, its tip says a level's own wins."""
        combo = self.item_lock
        level = setting in SETTINGS
        combo.setEnabled(level)
        lock = lock_of(self._reading.item_locks, setting) if level else None
        combo.removeItem(combo.findData(INHERIT))
        if lock == INHERIT:
            combo.addItem(INHERIT_NAME, INHERIT)
            combo.setItemData(
                combo.count() - 1, INHERIT_TIP, Qt.ItemDataRole.ToolTipRole
            )
        combo.setCurrentIndex(combo.findData(lock) if level else -1)
        if level and level_settings.feature_on(self._workspace):
            tip = LEVEL_LOCK_TIP
        elif setting is not None and not level:
            tip = GAME_MODE_LOCK_TIP
        else:
            tip = ITEM_LOCK_TIP
        combo.setToolTip(tip)

    def _set_refused(self, group: SongSet, setting: int) -> str | None:
        """Why ``group``, a set of a track alone, cannot play it for music ID
        ``setting``; ``None`` where it can, and for any other set."""
        songs = self._reading.songs_by_id
        slot = project_sets.slot_of_track(group, songs)
        if slot is None:
            return None
        if setting in ADDED_SETTINGS and not self._reading.custom:
            return ADDED_OFF_TIP
        project = self._workspace.project
        try:
            project_audio.check_track(
                project,
                replace(group, settings=(setting,)),
                songs[group.slots[slot.key]],
                project.music_dir,
            )
        except CustomSongError as error:
            return str(error)
        return None

    def _setting_song_chosen(self) -> None:
        """Make the selected music ID play the song set chosen, writing the
        files of those that change."""
        setting = self._current_setting()
        chosen = self.setting_song.currentData()
        # As their files are now, which a change made since the reading shown
        # wrote.
        rows = project_audio.listed_sets(self._workspace.project)
        saved = [row.group for row in rows if row.group is not None]
        changed = project_audio.repointed(saved, setting, chosen)
        if not changed:
            return
        if chosen is not None:
            plays = f"{self._reading.set_names[chosen]} ({SET_KIND})"
        else:
            plays = "no song" if setting in OWN_SETTINGS else "its stock song"
        project = self._workspace.project
        try:
            drafts = self.sets_tab.drafts
            for one in changed:
                project_sets.save_set(project, one)
                # A draft never changes the music IDs: it takes the new ones.
                draft = drafts.get(one.id)
                if draft is not None:
                    drafts[one.id] = replace(draft, settings=one.settings)
        except OSError as error:
            self._music_id_not_changed(setting, error)
        else:
            self._news = f"Music ID {spelled(setting)} now plays {plays}."
        self._workspace.inputs_changed()
        self.refresh()

    def _item_lock_chosen(self) -> None:
        """Write the selected music ID's lock of the pause menu's items as
        chosen."""
        setting = self._current_setting()
        lock = self.item_lock.currentData()
        try:
            if not project_audio.set_item_lock(self._workspace.project, setting, lock):
                return
        except OSError as error:
            self._music_id_not_changed(setting, error)
        else:
            self._news = f"Music ID {spelled(setting)} now {LOCK_NEWS[lock]}."
        self._workspace.inputs_changed()
        self.refresh()

    def _music_id_not_changed(self, setting: int, error: OSError) -> None:
        warn(self, f"Music ID {spelled(setting)} was not changed.", str(error))

    def _size_of(self, row: ProjectSong) -> tuple[str, bool]:
        """A song's Size cell, and whether it says the song cannot be built."""
        song = row.song
        if song is None:
            return row.problem, True
        if song.track:
            return "", False
        trial = self._reading.trials[song.id]
        if trial.refused is not None:
            return REFUSED, True
        return (
            f"{trial.samples:,} sample bytes, {trial.sequence:,} song bytes",
            False,
        )

    def _status_of(self, row: ProjectSong) -> tuple[str, bool]:
        """The selected song's status, beside the list, and whether it says the
        song cannot be built."""
        song = row.song
        if song is None:
            return row.problem, True
        reading = self._reading
        if song.track:
            played = project_sets.naming(reading.saved_sets, song) is not None
            built = reading.tracks.get(song.id)
            return project_tracks.track_text(song, played, built), False
        trial = reading.trials[song.id]
        text = song_text(trial)
        if project_audio.lacks_smw_sample(trial.missing) and located_smw() is None:
            text = f"{text} {LOCATE_SMW}"
        return text, trial.refused is not None

    def _fill_sounds(self, reading: Reading) -> None:
        self.sounds.clear()
        if reading.map is not None:
            for sound in reading.map.sounds:
                item = QTreeWidgetItem(
                    [
                        f"${sound.id:02X}",
                        sound.name,
                        str(sound.voice),
                        str(sound.priority),
                        f"${sound.chain:02X}" if sound.chain else "",
                        size_text(sound.size),
                    ]
                )
                item.setData(0, Qt.ItemDataRole.UserRole, sound)
                self.sounds.addTopLevelItem(item)
        fit_columns(self.sounds)
        self._filter_sounds()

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
                    size_text(size),
                    f"{file.loop:,}",
                    REPLACED if replaced else "",
                ]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, file)
            self.samples.addTopLevelItem(item)
            if file == kept:
                self.samples.setCurrentItem(item)
        fit_columns(self.samples)
        self._filter_samples()
        self._show_sample()

    def _fill_room(self, reading: Reading) -> None:
        while self.room_column.count():
            taken = self.room_column.takeAt(0)
            if taken.widget() is not None:
                taken.widget().deleteLater()
        if reading.map is None:
            return
        title = (
            f"Layout with {CUSTOM_AUDIO.name} on"
            if reading.map.built.custom
            else "Stock layout"
        )
        self.room_column.addWidget(heading(title))
        names = reading.song_names
        sets = reading.set_names
        line = project_audio.music_rom_line(reading, sets)
        if line is not None:
            self.room_column.addWidget(note(line))
        owners = self._owners(reading)
        replaced = self._replaced(reading, owners)
        for row in reading.map.room:
            title = room_title(row, owners.get(row.set.row), replaced.get(row.set.row))
            self.room_column.addWidget(QLabel(title))
            self.room_column.addWidget(RoomBar(row))
        for id, built in reading.built_sets.items():
            line = project_sets.built_set_line(sets.get(id, id), built, names)
            self.room_column.addWidget(note(line))
        for id in reading.tracks:
            line = project_tracks.track_line(names.get(id, id))
            self.room_column.addWidget(note(line))
        self.room_column.addStretch(1)

    # -- searching -------------------------------------------------------------

    def _filter_stock(self) -> None:
        """Show the stock songs holding the search's words, in any column or
        their group's title, and the groups that hold one."""
        query = self.stock_search.text()
        for at in range(self.stock_songs.topLevelItemCount()):
            group = self.stock_songs.topLevelItem(at)
            title = group.text(0)
            found = False
            for index in range(group.childCount()):
                child = group.child(index)
                hit = holds_words(f"{title} {_row_text(child)}", query)
                child.setHidden(not hit)
                found = found or hit
            group.setHidden(bool(query.split()) and not found)

    def _filter_sounds(self) -> None:
        query = self.sound_search.text()
        for at in range(self.sounds.topLevelItemCount()):
            item = self.sounds.topLevelItem(at)
            item.setHidden(not holds_words(_row_text(item), query))

    def _filter_samples(self) -> None:
        query = self.sample_search.text()
        only = self.replaced_only.isChecked()
        for at in range(self.samples.topLevelItemCount()):
            item = self.samples.topLevelItem(at)
            item.setHidden(
                not holds_words(_row_text(item), query)
                or (only and item.text(3) != REPLACED)
            )

    # -- the selection ---------------------------------------------------------

    def _current_row(self) -> ProjectSong | None:
        return selected(self.project_songs)

    def _current_song(self) -> CustomSong | None:
        row = self._current_row()
        return None if row is None else row.song

    def _current_stock_song(self) -> audio.SongInfo | None:
        return selected(self.stock_songs)

    def _current_sample(self) -> SampleFile | None:
        return selected(self.samples)

    def _paint_status(self) -> None:
        paint_error(self.song_status, self._song_error)
        palette = self.project_songs.palette()
        ink = error_color(palette, QPalette.ColorRole.Base)
        plain = palette.brush(QPalette.ColorRole.Text)
        for at in range(self.project_songs.topLevelItemCount()):
            item = self.project_songs.topLevelItem(at)
            error = item.data(SIZE_COLUMN, Qt.ItemDataRole.UserRole)
            item.setForeground(SIZE_COLUMN, ink if error else plain)

    def _song_selected(self) -> None:
        """Show the song selected, once what was typed of the one before is
        saved."""
        self._save_fields()
        self._show_song()

    def _show_song(self) -> None:
        row = self._current_row()
        song = None if row is None else row.song
        self.song_body.setEnabled(song is not None)
        if row is None:
            self.song_title.setText(NO_SONG)
        else:
            self.song_title.setText(row.path.name if song is None else song.name)
        if song is None:
            self._shown_song = None
            self.song_name.clear()
        elif self._typing(song.id):
            # A reading landed under what is being typed, which is kept.
            self._shown_song = song
        else:
            self._fill_fields(song)
        self._show_check()

    def _show_check(self) -> None:
        """Say how the shown song compiles, the song sets that play it and
        whether it can be heard alone."""
        row = self._current_row()
        song = None if row is None else row.song
        status, self._song_error = ("", False) if row is None else self._status_of(row)
        lines, report = [status], []
        if song is not None:
            lines += project_sets.plays_in(self._reading.saved_sets, song)
        if song is not None and song.track:
            report = [status]
            if song.id in self._reading.tracks:
                report.append(project_tracks.track_line(song.name))
        elif song is not None:
            trial = self._reading.trials[song.id]
            if trial.refused is None:
                lines.append(unheard_text(trial) or HEARD_ALONE)
            self.song_samples.setText(samples_text(trial))
            self.choose_samples_button.setEnabled(bool(trial.missing))
            self.choose_samples_button.setToolTip(
                LOCATE_SAMPLES_TIP if trial.missing else samples_text(trial)
            )
            report = song_report(trial)
        self.song_status.setText("\n".join(lines))
        paint_error(self.song_status, self._song_error)
        self.song_report.setPlainText("\n".join(report))
        self._enable_song_play(song)

    def _enable_song_play(self, song: CustomSong | None) -> None:
        """Enable Play and Export SPC... for a ``song`` that can be heard,
        with the reason on each that cannot be used."""
        no_play = None if song is None or song.track else self._unheard(song)
        no_export = (
            f"An {TRACK_TYPE} is a recording, not a song the sound chip plays."
            if song is not None and song.track
            else no_play
        )
        for button, reason, tip in (
            (self.play_song_button, no_play, PLAY_TIP),
            (self.export_song_button, no_export, EXPORT_SONG_TIP),
        ):
            button.setEnabled(reason is None)
            button.setToolTip(tip if reason is None else reason)

    def _unheard(self, song: CustomSong) -> str | None:
        """Why the AddmusicK ``song`` cannot be heard alone; ``None``
        for one that can."""
        trial: SongTrial = self._reading.trials[song.id]
        return song_text(trial) if trial.refused is not None else unheard_text(trial)

    def _fill_fields(self, song: CustomSong) -> None:
        """Put ``song``'s settings, as saved, in the fields of its type."""
        self._shown_song = song
        fields = self.track_fields
        self._filling = True
        self._song_form.setRowVisible(self._samples_row, not song.track)
        fields.show_rows(song.track)
        self.song_name.setText(song.name)
        if song.track:
            fields.once.setChecked(song.loop is None)
            fields.loop.setValue(song.loop or 0)
            fields.volume.setValue(song.volume)
        self._filling = False

    def _typing(self, id: str) -> bool:
        """Whether the fields show song ``id`` with something typed that is
        not saved yet."""
        song = self._shown_song
        return (
            song is not None
            and song.id == id
            and (self.song_name.text() != song.name or self._edited(song) != song)
        )

    def _enable_stock(self) -> None:
        song = self._current_stock_song()
        self.play_stock_button.setEnabled(song is not None)
        self.export_stock_button.setEnabled(song is not None)

    def _show_sample(self) -> None:
        item = self.samples.currentItem()
        file = self._current_sample()
        for button in (self.play_sample_button, self.replace_sample_button):
            button.setEnabled(file is not None)
        self.revert_button.setEnabled(file is not None and item.text(3) == REPLACED)
        if file is None:
            self.sample_title.setText(NO_SAMPLE)
            self.sample_about.setText("")
            self.waveform.show_sample((), None)
            return
        self.sample_title.setText(file.title)
        self.sample_about.setText(
            f"{item.text(1)}, loop start {item.text(2)}, "
            f"{'replaced' if item.text(3) == REPLACED else 'stock'}"
        )
        try:
            decoded = brr.decode(self._workspace.read_file(file.relative))
        except (OSError, brr.BrrError):
            self.waveform.show_sample((), None)
            return
        loop = file.loop // BRR_BLOCK * brr.BLOCK_SAMPLES if decoded.loops else None
        self.waveform.show_sample(tuple(decoded.pcm), loop)

    # -- songs ---------------------------------------------------------------

    def _edited(self, song: CustomSong) -> CustomSong:
        """``song`` as the fields have it."""
        changed = replace(song, name=self.song_name.text().strip() or song.name)
        if not song.track:
            return changed
        fields = self.track_fields
        return replace(
            changed,
            loop=fields.loop_point(),
            volume=fields.volume.value(),
        )

    def _save_fields(self) -> bool:
        """Save what the fields change of the shown song, an empty name put
        back as saved: ``False`` when it could not be written, said, the
        fields as saved again."""
        song = self._shown_song
        if self._filling or song is None:
            return True
        edited = self._edited(song)
        if edited == song:
            self._fill_fields(song)
            return True
        try:
            project_audio.save(self._workspace.project, edited)
        except (CustomSongError, OSError) as error:
            # First: the warning takes the keyboard, which ends the editing
            # of a field again.
            self._fill_fields(song)
            warn(self, f"{song.name} was not saved.", str(error))
            return False
        self._fill_fields(edited)
        self._workspace.inputs_changed()
        self.refresh()
        return True

    def remove_song(self) -> None:
        song = self._current_song()
        group = project_sets.naming(self._reading.saved_sets, song)
        if group is not None:
            warn(
                self,
                f"{song.name} was not removed.",
                f"The song set {group.name} plays it. Choose another song for "
                "its slot in the Song Sets tab first.",
            )
            return
        if not confirm(
            self,
            f"Remove {song.name}?",
            "Its files are deleted from the project.",
            "Remove",
        ):
            return
        # What plays holds its recording open, which Windows does not delete.
        self._audition.release(self, self._audition_failed)
        try:
            project_audio.remove(self._workspace.project, song)
        except OSError as error:
            # Some of its files may be gone: the list is read again.
            warn(self, "The song was not removed.", str(error))
        # Its fields have nothing left to save.
        self._shown_song = None
        self._workspace.inputs_changed()
        self.refresh()

    def add_song(self) -> None:
        """Add Song..., and File > Add Song...: an AddmusicK song brought
        into the project, its samples found in its own folder, then in the
        SMW samples folder located. One that names a sample nobody has is
        added too, its status naming it."""
        self.tabs.setCurrentIndex(0)
        chosen = self._choose_music("Add Song", PACKAGE_FILTER)
        if chosen is None:
            return
        save_folder_setting(ADD_KEY, chosen)
        project = self._workspace.project
        try:
            package = project_audio.read_package(chosen, located_smw())
            song = project_audio.song_for(
                package, project_audio.new_id(project, package)
            )
            project_audio.add(project, package, song)
        except (CustomSongError, OSError) as error:
            warn(self, f"{chosen.name} was not added.", str(error))
            return
        smw = len(package.taken)
        self._added(
            song,
            (
                f" {quantity(smw, 'sample')} {'comes' if smw == 1 else 'come'} from "
                "the SMW samples folder."
                if smw
                else ""
            )
            + PUT_IN_SET,
        )
        self._offer_custom_audio()
        self.refresh()

    def add_track(self) -> None:
        """Add MSU-1 Track...: a recording the decoder reads, brought into
        the project, in no song set."""
        chosen = self._choose_music("Add MSU-1 Track", RECORDING_FILTER)
        if chosen is None:
            return
        save_folder_setting(ADD_KEY, chosen)
        project = self._workspace.project
        try:
            found = probe(chosen)
            package = project_tracks.recording(chosen)
            track = project_audio.song_for(
                package, project_audio.new_id(project, package)
            )
            project_audio.add(project, package, track)
        except (CustomSongError, DecodeError, OSError) as error:
            warn(self, f"{chosen.name} was not added.", str(error))
            return
        self._added(
            track,
            f" It is {project_tracks.clock(found.seconds)} long, at "
            f"{found.rate:,} Hz.{PUT_IN_SET}",
        )
        self.refresh()

    def _added(self, song: CustomSong, more: str) -> None:
        """Say that ``song`` was added, then ``more``, and select it at the
        next reading."""
        self._news = f"Added {song.name}.{more}"
        self._select = song.id
        self._workspace.inputs_changed()

    def _choose_music(self, title: str, kinds: str) -> Path | None:
        """The file to add, of ``kinds``, ``None`` if canceled; a method so
        the tests can replace it."""
        chosen, _ = QFileDialog.getOpenFileName(
            self, f"{APP_NAME} - {title}", str(load_folder_setting(ADD_KEY)), kinds
        )
        return Path(chosen) if chosen else None

    def choose_samples(self) -> None:
        """Locate Missing Samples... beside Samples: the samples the shown song
        lacks copied from the folder chosen into its own, right away."""
        song = self._current_song()
        chosen = self._choose_samples_folder()
        if chosen is None:
            return
        save_folder_setting(ADD_KEY, chosen)
        try:
            project_audio.take_samples(self._workspace.project, song, chosen)
        except (CustomSongError, OSError) as error:
            warn(self, "The samples were not copied.", str(error))
            return
        self._news = f"Copied {song.name}'s samples from {chosen.name}."
        self._workspace.inputs_changed()
        self.refresh()

    def _choose_samples_folder(self) -> Path | None:
        """The folder with a song's samples, ``None`` if canceled; a method
        so the tests can replace it."""
        chosen = QFileDialog.getExistingDirectory(
            self,
            f"{APP_NAME} - Locate Missing Samples",
            str(load_folder_setting(ADD_KEY)),
        )
        return Path(chosen) if chosen else None

    def _offer_custom_audio(self) -> None:
        """Offer to switch on what builds a song, where it is off."""
        workspace = self._workspace
        project = workspace.project
        if project_audio.custom_audio(project) or not confirm(
            self,
            f"Switch {CUSTOM_AUDIO.name} on?",
            "AddmusicK songs play in the game only with it on.",
            "Switch On",
        ):
            return
        try:
            features.enable(project, CUSTOM_AUDIO.id, workspace.view().changes)
        except features.FeatureError as error:
            warn(self, f"{CUSTOM_AUDIO.name} stays off.", str(error))
            return
        self.features_changed.emit()

    # -- samples ---------------------------------------------------------------

    def replace_sample(self) -> None:
        file = self._current_sample()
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
        """The sample to replace with, ``None`` if canceled; a method so the
        tests can replace it."""
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            f"{APP_NAME} - Replace Sample",
            str(load_folder_setting(SAMPLE_KEY)),
            SAMPLE_FILTER,
        )
        return Path(chosen) if chosen else None

    # -- playing ---------------------------------------------------------------

    def _stock_spc(self) -> tuple[str, Callable[[], bytes]] | None:
        """The shown stock song's title and what composes its ``.spc``."""
        song = self._current_stock_song()
        if song is None:
            return None
        tables = self._reading.map.built.tables
        route = next(one for one in self._reading.map.sets if one.row == song.row).route
        title = song.name or f"song ${song.id:02X}"
        return title, lambda: audio.song_image(tables, route, song.id, title)

    def _project_spc(self, song: CustomSong) -> tuple[str, Callable[[], bytes]]:
        """The title of the AddmusicK ``song``, which can be heard, and what
        composes its ``.spc``, the song alone."""
        tried = self._reading.trials[song.id]
        tables, layout = tried.tables, tried.layout
        return song.name, lambda: audio.alone_image(tables, layout, song.name)

    def play_stock_song(self) -> None:
        found = self._stock_spc()
        if found is not None:
            self.play_bytes(*found)

    def play_project_song(self) -> None:
        song = self._current_song()
        if song is None:
            return
        if song.track:
            self.play_track(song)
            return
        reason = self._unheard(song)
        if reason is not None:
            # A double click in the list: Play itself is disabled.
            warn(self, f"{song.name} cannot be played yet.", reason)
            return
        self.play_bytes(*self._project_spc(song))

    def export_stock_song(self) -> None:
        """Save the shown stock song as a ``.spc`` file."""
        self._export(*self._stock_spc())

    def export_project_song(self) -> None:
        """Save the shown AddmusicK song as a ``.spc`` file."""
        self._export(*self._project_spc(self._current_song()))

    def _export(self, title: str, image: Callable[[], bytes]) -> None:
        """Write ``image``'s ``.spc`` where the person chooses."""
        try:
            data = image()
        except AudioError as error:
            warn(self, f"{title} cannot be exported.", str(error))
            return
        chosen = self._choose_spc(title)
        if chosen is None:
            return
        try:
            chosen.write_bytes(data)
        except OSError as error:
            warn(self, f"{chosen.name} was not written.", str(error))
            return
        save_folder_setting(EXPORT_KEY, chosen)
        self.status.setText(f"Exported {chosen.name}.")

    def _choose_spc(self, title: str) -> Path | None:
        """Where to save ``title``'s ``.spc``, ``None`` if canceled; a method
        so the tests can replace it."""
        name = "".join(c for c in title if c not in '<>:"/\\|?*').strip() or "song"
        chosen, _ = QFileDialog.getSaveFileName(
            self,
            f"{APP_NAME} - Export SPC",
            str(load_folder_setting(EXPORT_KEY) / f"{name}.spc"),
            "SPC files (*.spc)",
        )
        if not chosen:
            return None
        path = Path(chosen)
        return path if path.suffix else path.with_suffix(".spc")

    def play_sound(self) -> None:
        sound = selected(self.sounds)
        if sound is None:
            return
        tables = self._reading.map.built.tables
        self.play_bytes(
            f"sound effect ${sound.id:02X} {sound.name}",
            lambda: audio.sound_image(tables, sound.id, sound.name),
        )

    def play_sample(self) -> None:
        file = self._current_sample()
        if file is None:
            return
        self.play_bytes(
            file.title,
            lambda: audio.sample_image(
                self._workspace.read_file(file.relative), file.loop, self.pitch.value()
            ),
        )

    def play_track(self, track: CustomSong) -> None:
        """Play the project's ``track``: its recording."""
        path = self._workspace.project.music_dir / track.id / track.source
        self._audition.play_recording(self, track.name, path, self._audition_failed)

    def play_bytes(self, title: str, image: Callable[[], bytes]) -> None:
        """Play the ``.spc`` ``image`` makes, named ``title``."""
        try:
            data = image()
        except (AudioError, OSError) as error:
            warn(self, f"{title} cannot be played.", str(error))
            return
        self._audition.play(self, title, data, self._audition_failed)

    # -- SMW's samples -----------------------------------------------------------

    def _show_smw(self) -> None:
        """Say which SMW samples folder is located, and how much of the pack
        it holds when not all of it."""
        folder = located_smw()
        if folder is None:
            self.smw_status.setText(f"{SMW}: not located")
            self.smw_status.setToolTip("")
            return
        found = project_audio.smw_samples_found(folder)
        count = project_audio.SMW_SAMPLES
        held = "" if found == count else f" ({found} of {count} found)"
        name = self.smw_status.fontMetrics().elidedText(
            folder.name, Qt.TextElideMode.ElideMiddle, SMW_NAME_WIDTH
        )
        self.smw_status.setText(f"{SMW}: {name}{held}")
        self.smw_status.setToolTip(str(folder))

    def locate_smw_samples(self) -> None:
        """Remember the SMW samples folder chosen, and give the project's
        songs that lack samples it holds copies of them."""
        chosen = self._choose_smw_folder()
        if chosen is None:
            return
        save_str_setting(SMW_KEY, str(chosen))
        self._show_smw()
        workspace = self._workspace
        try:
            given = project_audio.add_smw_samples(workspace.project, chosen)
        except OSError as error:
            warn(self, "The SMW samples were not copied.", str(error))
            return
        if given:
            self._news = f"Added SMW samples for {quantity(len(given), 'song')}."
            workspace.inputs_changed()
        self.refresh()

    def _choose_smw_folder(self) -> Path | None:
        """The SMW samples folder, ``None`` if canceled; a method so the
        tests can replace it."""
        start = located_smw() or Path.home()
        chosen = QFileDialog.getExistingDirectory(
            self, f"{APP_NAME} - SMW Samples Folder", str(start)
        )
        return Path(chosen) if chosen else None

    def _stop_button(self, text: str = "Stop") -> QPushButton:
        """A Stop: one beside Close, which has the key, and one beside each
        Play."""
        return push_button(text, self.stop, "Stop what is playing.")

    def stop(self) -> None:
        """Stop what plays, whoever started it."""
        self._audition.stop(self._audition_failed)

    def _audition_failed(self, error: Exception) -> None:
        warn(
            self,
            STOPPED,
            failure_text(error, (EmulatorError, PlaybackError)),
        )

    def settle(self) -> bool:
        """Save what is typed of a song, then ask what to do with the drafts
        of song sets, if any: Apply, Discard or Cancel. ``True`` to go on:
        there were none, they were applied, or dropped."""
        if not self._save_fields():
            return False
        sets = self.sets_tab.drafts
        if not sets:
            return True
        names = self._reading.set_names
        drafted = [id for id in names if id in sets]
        what = names[drafted[0]] if len(drafted) == 1 else f"{len(drafted)} song sets"
        answer = self._ask_pending(PENDING_QUESTION.format(sets=what))
        if answer is None:
            return False
        if answer == APPLY:
            applied = self.sets_tab.save([sets[id] for id in drafted])
            self.refresh()
            return applied
        sets.clear()
        self.sets_tab.show_reading(self._reading)
        return True

    def _ask_pending(self, message: str) -> int | None:
        """:func:`~shiny_egg.ui.messages.ask_pending`; a method so a test can
        answer."""
        return ask_pending(self, message)

    def reject(self) -> None:
        """Close, once the drafts are settled: Close, Esc, and the title
        bar's close, which Qt sends here."""
        if self.settle():
            super().reject()

    def done(self, result: int) -> None:  # noqa: D102 - Qt override
        # What it started stops with it; the header's goes on.
        self._audition.release(self, self._audition_failed)
        super().done(result)
