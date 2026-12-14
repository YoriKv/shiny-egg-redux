"""WAV files as samples: integer PCM of 8, 16, 24 or 32 bits read into
16-bit mono, and 16-bit mono written. The limits are in
``docs/yi/audio-samples.md``. :func:`layout` reads a file's format and where
its samples are without reading them, for an MSU-1 track
(:mod:`yi_tools.msu_music`).

Ported from shiny-egg (GPL-3.0). Stdlib-only and Qt-free.
"""

from __future__ import annotations

import io
import struct
import sys
import wave
from array import array
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

#: The DSP's output rate, written when no other is given.
DSP_RATE = 32000

_PCM = 0x0001
_EXTENSIBLE = 0xFFFE
#: Format tags a WAV is met with that this reader refuses, by name.
_FORMATS = {
    0x0002: "Microsoft ADPCM",
    0x0003: "32-bit float",
    0x0006: "A-law",
    0x0007: "µ-law",
    0x0011: "IMA ADPCM",
    0x0055: "MP3",
}


class WavError(ValueError):
    """A WAV file this reader cannot read."""


@dataclass(frozen=True)
class Wav:
    #: 16-bit mono: stereo is the mean of the channels.
    pcm: list[int]
    #: As the file states it; never resampled.
    rate: int
    #: The file's own channels and bits a sample.
    channels: int
    bits: int


def read(path: Path) -> Wav:
    """The WAV at ``path``, or :class:`WavError` naming it and what it holds."""
    try:
        return parse(path.read_bytes())
    except WavError as error:
        raise WavError(f"{path}: {error}") from None


def parse(data: bytes) -> Wav:
    """A WAV file's bytes: integer PCM of 8, 16, 24 or 32 bits, mono or
    stereo."""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise WavError("not a RIFF WAVE file")
    fmt = body = None
    at = 12
    while at + 8 <= len(data):
        tag, size = struct.unpack_from("<4sI", data, at)
        at += 8
        if tag == b"fmt ":
            fmt = data[at : at + size]
        elif tag == b"data":
            if at + size > len(data):
                raise WavError(
                    f"the data chunk states {size:,} bytes; the file holds "
                    f"{len(data) - at:,} after its header"
                )
            body = data[at : at + size]
        at += size + (size & 1)
    if fmt is None or body is None:
        raise WavError(f"no {'fmt' if fmt is None else 'data'} chunk")
    if len(fmt) < 16:
        raise WavError(f"a {len(fmt)}-byte fmt chunk")
    tag, channels, rate, _, align, bits = struct.unpack_from("<HHIIHH", fmt)
    if tag == _EXTENSIBLE and len(fmt) >= 26:
        tag = struct.unpack_from("<H", fmt, 24)[0]
    if tag != _PCM:
        name = _FORMATS.get(tag, f"format ${tag:04X}")
        raise WavError(f"{name}, not integer PCM: save it as PCM")
    if bits not in (8, 16, 24, 32):
        raise WavError(f"{bits}-bit PCM; 8, 16, 24 and 32 are read")
    if channels not in (1, 2):
        raise WavError(f"{channels} channels; mono and stereo are read")
    width = bits // 8
    if align != width * channels:
        raise WavError(
            f"a block of {align} bytes for {channels} channel(s) of {bits} bits"
        )
    if len(body) % align:
        raise WavError(
            f"{len(body):,} bytes of data, not a whole number of {align}-byte frames"
        )
    pcm = _to16(body, width)
    if channels == 2:
        pcm = [
            (left + right) >> 1
            for left, right in zip(pcm[0::2], pcm[1::2], strict=True)
        ]
    return Wav(pcm, rate, channels, bits)


@dataclass(frozen=True)
class Layout:
    """A WAV file's format and where its samples are, as :func:`layout`
    reads it from the chunks' heads alone."""

    #: The format tag, the extensible one's sub-format where it has one.
    tag: int
    channels: int
    rate: int
    bits: int
    #: The data chunk's first byte and its bytes.
    data_at: int
    data_size: int

    @property
    def what(self) -> str:
        """The format in words: ``44,100 Hz 16-bit stereo PCM``."""
        if self.tag != _PCM:
            return _FORMATS.get(self.tag, f"format ${self.tag:04X}")
        voices = {1: "mono", 2: "stereo"}.get(self.channels, f"{self.channels}-channel")
        return f"{self.rate:,} Hz {self.bits}-bit {voices} PCM"


def layout(path: Path) -> Layout:
    """The format of the WAV at ``path`` and where its samples are, read
    without reading them: a file of any size. :class:`WavError` naming it
    for one that is not a RIFF WAVE file with a format and a data chunk."""
    try:
        with path.open("rb") as file:
            head = file.read(12)
            if len(head) < 12 or head[:4] != b"RIFF" or head[8:12] != b"WAVE":
                raise WavError("not a RIFF WAVE file")
            size = path.stat().st_size
            fmt = data = None
            at = 12
            while at + 8 <= size and (fmt is None or data is None):
                file.seek(at)
                tag, length = struct.unpack("<4sI", file.read(8))
                at += 8
                if tag == b"fmt ":
                    fmt = file.read(length)
                elif tag == b"data":
                    if at + length > size:
                        raise WavError(
                            f"the data chunk states {length:,} bytes; the file "
                            f"holds {size - at:,} after its header"
                        )
                    data = at, length
                at += length + (length & 1)
    except WavError as error:
        raise WavError(f"{path}: {error}") from None
    if fmt is None or data is None or len(fmt) < 16:
        raise WavError(f"{path}: no {'data' if fmt else 'fmt'} chunk")
    tag, channels, rate, _, _, bits = struct.unpack_from("<HHIIHH", fmt)
    if tag == _EXTENSIBLE and len(fmt) >= 26:
        tag = struct.unpack_from("<H", fmt, 24)[0]
    return Layout(tag, channels, rate, bits, *data)


def _to16(body: bytes, width: int) -> list[int]:
    """Little-endian samples of ``width`` bytes as 16-bit values, their top
    16 bits (8-bit samples are unsigned)."""
    if width == 1:
        return [(byte - 128) << 8 for byte in body]
    if width == 2:
        values = array("h", body)
        if sys.byteorder == "big":
            values.byteswap()
        return values.tolist()
    if width == 4:
        values = array("i", body)
        if sys.byteorder == "big":
            values.byteswap()
        return [value >> 16 for value in values]
    return [
        int.from_bytes(body[at + 1 : at + 3], "little", signed=True)
        for at in range(0, len(body), 3)
    ]


def to_bytes(pcm: Sequence[int], rate: int = DSP_RATE) -> bytes:
    """16-bit mono PCM as a WAV file."""
    values = array("h", pcm)
    if sys.byteorder == "big":
        values.byteswap()
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(values.tobytes())
    return out.getvalue()


def write(path: Path, pcm: Sequence[int], rate: int = DSP_RATE) -> None:
    path.write_bytes(to_bytes(pcm, rate))
