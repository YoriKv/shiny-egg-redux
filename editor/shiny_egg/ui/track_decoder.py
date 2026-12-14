"""Qt's audio decoder, for a project's tracks: a recording of any format it
reads, as the 44.1 kHz 16-bit stereo samples the MSU-1 plays
(:func:`decode`, the build's :data:`~shiny_egg.project_tracks.Decode`), and
what the import dialog shows of one (:func:`probe`).

:class:`QAudioDecoder` resamples and converts the channels itself when given
the format. It runs on the calling thread in an event loop of its own, so the
build's thread decodes as the UI thread does; it needs no window, and runs
on the offscreen platform. A file it cannot read is a
:class:`~shiny_egg.project_tracks.DecodeError` with the decoder's reason.
``docs/editor/audio.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from PySide6.QtCore import QEventLoop, QUrl
from PySide6.QtMultimedia import QAudioDecoder, QAudioFormat

from shiny_egg.project_tracks import DecodeError, Recording
from yi_tools.msu_music import CHANNELS, RATE


def _buffers(
    path: Path, format: QAudioFormat | None
) -> Iterator[tuple[int, int, int, bytes]]:
    """Each buffer the decoder makes of ``path``, in ``format`` or the
    recording's own: its rate, its channels, its frames and its bytes."""
    decoder = QAudioDecoder()
    if format is not None:
        decoder.setAudioFormat(format)
    decoder.setSource(QUrl.fromLocalFile(str(path.resolve())))
    loop = QEventLoop()
    ready: list[tuple[int, int, int, bytes]] = []
    state = {"done": False, "error": None}

    def take() -> None:
        buffer = decoder.read()
        held = buffer.format()
        ready.append(
            (
                held.sampleRate(),
                held.channelCount(),
                buffer.frameCount(),
                bytes(buffer.constData()),
            )
        )
        loop.quit()

    def finish() -> None:
        state["done"] = True
        loop.quit()

    def fail(_error) -> None:
        state["error"] = decoder.errorString() or "the decoder cannot read it"
        loop.quit()

    decoder.bufferReady.connect(take)
    decoder.finished.connect(finish)
    decoder.error.connect(fail)
    decoder.start()
    try:
        while True:
            # The error of a file it cannot open comes within start().
            if state["error"] is not None:
                raise DecodeError(state["error"])
            while ready:
                yield ready.pop(0)
            if state["done"]:
                return
            loop.exec()
    finally:
        decoder.stop()
        decoder.deleteLater()


def _wanted() -> QAudioFormat:
    wanted = QAudioFormat()
    wanted.setSampleRate(RATE)
    wanted.setChannelCount(CHANNELS)
    wanted.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    return wanted


def decode(path: Path) -> Iterator[bytes]:
    """The samples of the recording at ``path``: 44.1 kHz 16-bit stereo
    little-endian bytes, a buffer at a time."""
    for rate, channels, _, data in _buffers(path, _wanted()):
        if (rate, channels) != (RATE, CHANNELS):
            raise DecodeError(
                f"the decoder gave {rate:,} Hz with {channels} channels, not the "
                f"{RATE:,} Hz stereo asked for"
            )
        yield data


def probe(path: Path) -> Recording:
    """The recording at ``path``: its own rate and channels, and its length
    in its own samples, read by decoding it whole."""
    found = None
    total = 0
    for rate, channels, frames, _ in _buffers(path, None):
        found = rate, channels
        total += frames
    if found is None:
        raise DecodeError("it holds no audio")
    return Recording(*found, total)
