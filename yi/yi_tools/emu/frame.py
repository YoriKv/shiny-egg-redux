"""The PPU's picture, out of a Mesen savestate and into a PNG, standard library only.

A savestate opens with the PPU's output buffer (``SaveStateManager``:
``GetSaveStateHeader`` then ``SaveVideoData``): ``"MSS"``, the emulator
version, the file-format version and the console type as little-endian
``uint32``, then the frame's byte size, width, height and scale (x100), its
zlib-compressed size, and the compressed RGB555 pixels.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

MAGIC = b"MSS"

#: The scanlines a picture shows, without and with overscan (``SETINI`` bit 2).
SCANLINES = 224
OVERSCAN_SCANLINES = 239
#: Mesen centers a 224-line picture in its 239 rows (``SnesPpu``: the row is
#: ``_scanline + 6``, or ``_scanline - 1`` in an overscan frame).
ROW_PAST_SCANLINE = 6


def row(scanline: int, overscan: bool = False) -> int:
    """The row of a :class:`Frame` that shows ``scanline``, 1 being the
    first the PPU draws."""
    last = OVERSCAN_SCANLINES if overscan else SCANLINES
    if not 1 <= scanline <= last:
        raise ValueError(f"no scanline {scanline} in a picture: 1 to {last}")
    return scanline - 1 if overscan else scanline + ROW_PAST_SCANLINE


@dataclass(frozen=True)
class Frame:
    width: int
    height: int
    #: ``width * height`` little-endian RGB555 words, as the PPU wrote them.
    pixels: bytes

    def rgb(self) -> bytes:
        """8-bit RGB triples, row-major, expanding 5 bits the way Mesen does
        (``ColorUtilities::Rgb555ToArgb``: ``c << 3 | c >> 2``)."""
        out = bytearray(self.width * self.height * 3)
        for i, (word,) in enumerate(struct.iter_unpack("<H", self.pixels)):
            r, g, b = word & 0x1F, (word >> 5) & 0x1F, (word >> 10) & 0x1F
            out[i * 3] = (r << 3) | (r >> 2)
            out[i * 3 + 1] = (g << 3) | (g >> 2)
            out[i * 3 + 2] = (b << 3) | (b >> 2)
        return bytes(out)

    def is_blank(self) -> bool:
        """Whether every pixel is the same color."""
        return len(set(struct.iter_unpack("<H", self.pixels))) <= 1

    def png(self) -> bytes:
        return encode_png(self.width, self.height, self.rgb())


def frame_from_savestate(data: bytes) -> Frame:
    if data[:3] != MAGIC:
        raise ValueError("not a Mesen savestate: no MSS header")
    size, width, height, _scale, compressed = struct.unpack_from("<5I", data, 15)
    pixels = zlib.decompress(data[35 : 35 + compressed])
    if len(pixels) != size or size != width * height * 2:
        raise ValueError(
            f"savestate frame is {len(pixels)} bytes for {width}x{height}, "
            f"header says {size}"
        )
    return Frame(width, height, pixels)


def encode_png(width: int, height: int, rgb: bytes) -> bytes:
    """An 8-bit RGB PNG of ``rgb`` (row-major triples)."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body))
            + kind
            + body
            + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
        )

    stride = width * 3
    raw = b"".join(b"\x00" + rgb[y * stride : (y + 1) * stride] for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )
