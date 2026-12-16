"""The header's Music row: each setting named by the song it starts in the
last build, and a Play beside the combo that hears the level's music.

The build's audio is read off the UI thread
(:func:`shiny_egg.project_audio.build_music`) when the rows are first filled
and again whenever the ROM on disk changed: until it lands a setting reads
``(reading the build)``, and with no build ``(not built)``. A project's song
on a setting names it whatever the build holds.

**Play** hears the setting the level holds through the editor's one
audition (:class:`~shiny_egg.ui.audition_player.AuditionPlayer`): the
project's song as its last build wrote it, a project's track as its
recording, else the setting's entry song from a cold boot
(:func:`shiny_egg.project_audio.music_play`). While its music plays the
button reads Stop; another window's Play takes the audition over and the
button reads Play again. Disabled, its tooltip says why. The
music stops as the level changes and as the window closes, if it is still
the header's. ``docs/editor/header.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QToolButton

from shiny_egg import project_audio
from shiny_egg.emu import EmulatorError
from shiny_egg.project import Project
from shiny_egg.project_audio import LevelMusic, MusicChoice, Playable
from shiny_egg.ui.audition_player import AuditionPlayer, PlaybackError
from shiny_egg.ui.messages import failure_text, warn
from shiny_egg.ui.reader import Reader
from yi_tools.audio import AudioError

#: A setting's name while the build is read, when it could not be, and with
#: no build.
READING_BUILD = "(reading the cartridge)"
UNREAD_BUILD = "(cartridge not read)"
NOT_BUILT = "(not built)"
#: The button's faces and tooltips.
PLAY = "Play"
STOP = "Stop"
PLAY_TIP = "Play {title}, as it starts in a level with this setting."
STOP_TIP = "Stop {title}."
READING_TIP = "Reading the music from the built cartridge."
UNREAD_TIP = "Cannot read the music from the built cartridge: {reason}"

#: The build stamp before anything was asked.
_UNASKED = object()


class HeaderMusic(QObject):
    """The Music row's names and its Play button. ``changed`` is called when
    the build's audio lands or could not be read, for the rows to fill
    again."""

    def __init__(
        self, audition: AuditionPlayer, changed: Callable[[], None], parent: QObject
    ) -> None:
        super().__init__(parent)
        self._audition = audition
        self._changed = changed
        self._reader = Reader(self)
        self._project: Project | None = None
        #: The ROM's stamp the reading is of, ``None`` for no build.
        self._stamp: object = _UNASKED
        #: The build's music; ``None`` until read, or with no build.
        self.music: LevelMusic | None = None
        self.unread: Exception | None = None
        #: Counts the changes of what the names are made of.
        self.version = 0
        #: The setting the button plays, and what it hears or why it cannot.
        self._playable: Playable | str = ""
        self.button = QToolButton()
        self.button.setText(PLAY)
        self.button.clicked.connect(self.toggle)
        audition.changed.connect(self._show_button)
        self._show_button()

    # -- the build's names -----------------------------------------------------

    def set_project(self, project: Project | None) -> None:
        """Read ``project``'s build from here on; what played stops."""
        self.release()
        self._project = project
        self._reader.forget()
        self._stamp = _UNASKED
        self.music = None
        self.unread = None
        self.version += 1

    @property
    def reading(self) -> bool:
        return self._reader.reading

    def follow_build(self) -> None:
        """Read the build's audio again if the ROM changed since it was."""
        project = self._project
        stamp = project_audio.build_stamp(project)
        if stamp == self._stamp:
            return
        self._stamp = stamp
        self.music = None
        self.unread = None
        self.version += 1
        if stamp is None:
            self._reader.forget()
            return
        self._reader.ask(
            lambda: project_audio.build_music(project), self._read, self._failed
        )

    def _read(self, music: LevelMusic) -> None:
        self.music = music
        self.version += 1
        self._changed()

    def _failed(self, error: Exception) -> None:
        self.unread = error
        self.version += 1
        self._changed()

    def name(self, setting: int, choice: MusicChoice | None) -> str:
        """Setting ``setting``'s name in the combo."""
        if choice is None and self.music is None:
            if self._stamp is None:
                return NOT_BUILT
            return READING_BUILD if self.unread is None else UNREAD_BUILD
        entry = None if self.music is None else self.music.entries[setting]
        return project_audio.music_name(entry, choice)

    def detail(self, setting: int, choice: MusicChoice | None) -> str:
        """The note under the combo for ``setting`` held."""
        if choice is None and self.music is None:
            return ""
        entry = None if self.music is None else self.music.entries[setting]
        return project_audio.music_detail(entry, choice)

    # -- the button ------------------------------------------------------------

    def show(self, setting: int, choice: MusicChoice | None) -> None:
        """The button for the level holding ``setting``."""
        song = choice is not None and choice.song is not None
        if self.music is None and not song and self._stamp is not None:
            if self.unread is not None:
                self._playable = UNREAD_TIP.format(
                    reason=failure_text(self.unread, (AudioError, OSError))
                )
            else:
                self._playable = READING_TIP
        else:
            self._playable = project_audio.music_play(
                self._project, setting, self.music, choice
            )
        self._show_button()

    def _show_button(self) -> None:
        button = self.button
        playable = self._playable
        if self._audition.playing(self):
            button.setText(STOP)
            button.setEnabled(True)
            title = playable.title if isinstance(playable, Playable) else "the music"
            button.setToolTip(STOP_TIP.format(title=title))
            return
        button.setText(PLAY)
        button.setEnabled(isinstance(playable, Playable))
        button.setToolTip(
            PLAY_TIP.format(title=playable.title)
            if isinstance(playable, Playable)
            else playable
        )

    def toggle(self) -> None:
        """Play the level's music, or stop it while it plays."""
        if self._audition.playing(self):
            self._audition.stop(self._audition_failed)
            return
        playable = self._playable
        if not isinstance(playable, Playable):
            return
        if playable.recording is not None:
            self._audition.play_recording(
                self, playable.title, playable.recording, self._audition_failed
            )
            return
        try:
            data = playable.image()
        except (AudioError, OSError) as error:
            warn(self.button, f"{playable.title} cannot be played.", str(error))
            return
        self._audition.play(self, playable.title, data, self._audition_failed)

    def release(self) -> None:
        """Stop the music if the header started it: it left that level."""
        self._audition.release(self, self._audition_failed)

    def close(self) -> None:
        """Stop what the header plays, and end the reader's thread."""
        self.release()
        self._reader.close()
        self._stamp = _UNASKED

    def _audition_failed(self, error: Exception) -> None:
        warn(
            self.button,
            "The audition stopped.",
            failure_text(error, (EmulatorError, PlaybackError)),
        )
