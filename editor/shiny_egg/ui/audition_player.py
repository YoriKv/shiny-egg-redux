"""The editor's one audition: a ``.spc`` played in the audition child
(:class:`~shiny_egg.emu.AuditionSupervisor`), or a track's recording played
by Qt's media player, for whichever window asks.

The main window keeps it and hands it to Project > Audio and the header's
Music row. **The last Play wins**: it replaces what plays, whoever started
it, and the window that asked is the owner until the next Play or a Stop.
**Any Stop stops**, and a window leaving its subject stops only what it owns
(:meth:`AuditionPlayer.release`), whichever of the two plays. The child
starts at the first Play of a ``.spc`` and the media player at the first of
a recording, which it repeats from its start; both close with the project.
``docs/editor/audio.md`` is the design.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from shiny_egg.emu import AuditionSupervisor
from shiny_egg.ui.reader import Reader

#: What a window says as what it played fails, over the reason.
STOPPED = "The audition stopped."


class PlaybackError(Exception):
    """A recording the media player could not play, its reason Qt's."""


class AuditionPlayer(QObject):
    """The audition child, started on the first :meth:`play`, and who asked
    for what plays. ``changed`` says :attr:`owner` or :attr:`text` changed."""

    changed = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._supervisor: AuditionSupervisor | None = None
        #: Qt's player of a recording, and its output; made at the first.
        self._media: QMediaPlayer | None = None
        self._output: QAudioOutput | None = None
        #: Who hears a recording's failure.
        self._media_failed: Callable[[Exception], None] | None = None
        #: Plays and stops, in the order asked, off the UI thread.
        self._player = Reader(self)
        self._spc_dir = tempfile.TemporaryDirectory(prefix="shiny-egg-audition-")
        #: Who asked for what plays; ``None`` while nothing does.
        self.owner: object | None = None
        #: What plays, in words: ``Starting <title>...``, ``Playing <title>``,
        #: ``""`` for silence.
        self.text = ""

    def playing(self, owner: object) -> bool:
        """Whether what plays, or is starting, is ``owner``'s."""
        return self.owner is not None and self.owner is owner

    def play(
        self,
        owner: object,
        title: str,
        data: bytes,
        failed: Callable[[Exception], None],
    ) -> None:
        """Play the ``.spc`` ``data``, named ``title``, in place of what plays:
        ``owner``'s until the next Play or a Stop. ``failed`` hears a child
        lost on the way."""
        self._stop_media()
        path = Path(self._spc_dir.name) / "audition.spc"
        path.write_bytes(data)
        if self._supervisor is None:
            self._supervisor = AuditionSupervisor()
        supervisor = self._supervisor
        self._set(owner, f"Starting {title}...")
        self._player.ask(
            lambda: supervisor.play(path),
            lambda _: self._set(owner, f"Playing {title}"),
            lambda error: self._failed(error, failed),
        )

    def play_recording(
        self,
        owner: object,
        title: str,
        path: Path,
        failed: Callable[[Exception], None],
    ) -> None:
        """Play the recording at ``path``, named ``title``, from its start and
        again at its end, in place of what plays: ``owner``'s until the next
        Play or a Stop. ``failed`` hears a recording Qt cannot play."""
        if self._supervisor is not None:
            supervisor = self._supervisor
            self._player.ask(
                supervisor.stop,
                lambda _: None,
                lambda error: self._failed(error, failed),
            )
        if self._media is None:
            self._output = QAudioOutput(self)
            self._media = QMediaPlayer(self)
            self._media.setAudioOutput(self._output)
            self._media.setLoops(QMediaPlayer.Loops.Infinite)
            self._media.errorOccurred.connect(self._media_error)
        self._media_failed = failed
        self._media.setSource(QUrl.fromLocalFile(str(path)))
        self._media.play()
        self._set(owner, f"Playing {title}")

    def _media_error(self, _error, reason: str) -> None:
        self._stop_media()
        self._set(None, "")
        self._media_failed(PlaybackError(reason))

    def _stop_media(self) -> None:
        if self._media is not None:
            self._media.stop()
            # Stopped, it still holds the recording open.
            self._media.setSource(QUrl())

    def stop(self, failed: Callable[[Exception], None]) -> None:
        """Stop what plays, whoever started it."""
        supervisor = self._supervisor
        self._stop_media()
        self._set(None, "")
        if supervisor is None:
            return
        self._player.ask(
            supervisor.stop, lambda _: None, lambda error: self._failed(error, failed)
        )

    def release(self, owner: object, failed: Callable[[Exception], None]) -> None:
        """Stop what plays if it is ``owner``'s: it left what it played."""
        if self.playing(owner):
            self.stop(failed)

    def close(self) -> None:
        """Silence, and the child closed: the next Play starts another."""
        # Waited for: a Play in flight would start the child closed below.
        self._player.wait_and_close()
        self._stop_media()
        if self._supervisor is not None:
            self._supervisor.close()
            self._supervisor = None
        self._set(None, "")

    def _set(self, owner: object | None, text: str) -> None:
        self.owner, self.text = owner, text
        self.changed.emit()

    def _failed(self, error: Exception, failed: Callable[[Exception], None]) -> None:
        self._set(None, "")
        failed(error)
