"""The PPU's picture, out of a Mesen savestate and into a PNG and back, with
the crops, enlargements and side-by-side views a comparison is made of;
standard library only.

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

    def crop(self, left: int, top: int, right: int, bottom: int) -> Frame:
        """The rectangle from ``(left, top)`` up to, not including,
        ``(right, bottom)``."""
        if not (0 <= left < right <= self.width and 0 <= top < bottom <= self.height):
            raise ValueError(
                f"no rectangle {left},{top},{right},{bottom} in a "
                f"{self.width}x{self.height} frame"
            )
        stride = self.width * 2
        return Frame(
            right - left,
            bottom - top,
            b"".join(
                self.pixels[y * stride + left * 2 : y * stride + right * 2]
                for y in range(top, bottom)
            ),
        )

    def zoom(self, factor: int) -> Frame:
        """Every pixel repeated ``factor`` times each way."""
        if factor < 1:
            raise ValueError(f"zoom factor {factor}: it must be 1 or more")
        stride = self.width * 2
        rows = []
        for y in range(self.height):
            line = self.pixels[y * stride : (y + 1) * stride]
            rows.append(
                b"".join(line[x : x + 2] * factor for x in range(0, stride, 2)) * factor
            )
        return Frame(self.width * factor, self.height * factor, b"".join(rows))

    def _row(self, y: int) -> bytes:
        return self.pixels[y * self.width * 2 : (y + 1) * self.width * 2]


def beside(
    *frames: Frame, gap: int = 2, color: tuple[int, int, int] = (255, 0, 0)
) -> Frame:
    """``frames``, of one height, left to right with a ``gap``-pixel divider
    of 8-bit RGB ``color`` between them."""
    if not frames:
        raise ValueError("no frames to lay side by side")
    heights = sorted({frame.height for frame in frames})
    if len(heights) > 1:
        raise ValueError(
            f"frames side by side differ in height: {', '.join(map(str, heights))}"
        )
    r, g, b = (c >> 3 for c in color)
    divider = struct.pack("<H", r | g << 5 | b << 10) * gap
    return Frame(
        sum(frame.width for frame in frames) + gap * (len(frames) - 1),
        heights[0],
        b"".join(
            divider.join(frame._row(y) for frame in frames) for y in range(heights[0])
        ),
    )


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


#: Bytes a pixel takes by PNG color type: RGB and RGBA, 8 bits a channel.
_PNG_PIXEL_BYTES = {2: 3, 6: 4}


def frame_from_png(data: bytes) -> Frame:
    """The frame of an 8-bit RGB or RGBA non-interlaced PNG, alpha dropped:
    exactly the frame back for one :meth:`Frame.png` wrote, each channel
    taken to 5 bits."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG: no PNG signature")
    at, idat, header = 8, [], None
    while at < len(data):
        length, kind = struct.unpack_from(">I4s", data, at)
        body = data[at + 8 : at + 8 + length]
        at += 12 + length
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
    width, height, depth, color_type, compression, filtering, interlace = header
    bpp = _PNG_PIXEL_BYTES.get(color_type)
    if depth != 8 or bpp is None or compression or filtering or interlace:
        raise ValueError(
            f"a PNG of bit depth {depth}, color type {color_type}, "
            f"interlace {interlace}: only 8-bit RGB (2) or RGBA (6), not interlaced"
        )
    raw = zlib.decompress(b"".join(idat))
    stride = width * bpp
    previous = bytes(stride)
    words = []
    for y in range(height):
        start = y * (stride + 1)
        kind, line = raw[start], bytearray(raw[start + 1 : start + 1 + stride])
        if kind > 4:
            raise ValueError(f"PNG row {y} has filter type {kind}: 0 to 4")
        for x in range(stride if kind else 0):
            left = line[x - bpp] if x >= bpp else 0
            up = previous[x]
            if kind == 1:
                line[x] = (line[x] + left) & 0xFF
            elif kind == 2:
                line[x] = (line[x] + up) & 0xFF
            elif kind == 3:
                line[x] = (line[x] + (left + up) // 2) & 0xFF
            elif kind == 4:
                corner = previous[x - bpp] if x >= bpp else 0
                guess = left + up - corner
                near = min(left, up, corner, key=lambda v: abs(guess - v))
                line[x] = (line[x] + near) & 0xFF
        words += (
            line[x] >> 3 | (line[x + 1] >> 3) << 5 | (line[x + 2] >> 3) << 10
            for x in range(0, stride, bpp)
        )
        previous = line
    return Frame(width, height, struct.pack(f"<{len(words)}H", *words))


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
