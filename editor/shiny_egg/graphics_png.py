"""PNG as the graphics files are spelled in a project: an indexed picture
written, and any common PNG read back.

Standard library only: the format is a signature, a run of length-tagged
CRC'd chunks and one zlib stream of filtered scanlines, a hundred lines of
``struct`` and ``zlib``.

- :func:`write_indexed` writes colour type 3, 8 bits a pixel, not interlaced:
  the pixel value is the color index, ``PLTE`` the palette the picture was
  drawn under and nothing more, color 0 an ordinary entry with no ``tRNS``.
  A ``tEXt`` record under :data:`KEYWORD` says what the picture is.
- :func:`read_png` reads colour types 0, 2, 3, 4 and 6, bit depths 1-8 for
  the indexed and greyscale kinds and 8 for the rest, no interlace, every CRC
  checked.
- :func:`match_pixels` is the base-aware rule a flattened picture is read
  back by.
- :func:`retext` rewrites a picture's record and nothing else.

``docs/editor/graphics.md`` is the design. Qt-free.
"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass

#: One color as a picture holds it: 8-bit red, green, blue.
Color = tuple[int, int, int]

BLACK: Color = (0, 0, 0)

#: The ``tEXt`` keyword a written picture records what it is under.
KEYWORD = b"shiny-egg"

#: Colour type 3: the pixel value is an index into ``PLTE``.
INDEXED = 3

_SIGNATURE = b"\x89PNG\r\n\x1a\n"
#: Colour type -> samples a pixel.
_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


class GraphicsError(Exception):
    """A graphics file, or a picture of one, that cannot be read or written."""


@dataclass(frozen=True)
class Png:
    """A decoded PNG: one byte a sample, unfiltered and unpacked."""

    width: int
    height: int
    color_type: int
    #: Rows of samples, :attr:`channels` bytes a pixel.
    rows: list[bytes]
    #: The record under :data:`KEYWORD`, or the empty string.
    text: str
    #: ``PLTE`` as read, three bytes a color; empty without one.
    palette: bytes = b""

    @property
    def channels(self) -> int:
        return _CHANNELS[self.color_type]

    @property
    def indexed(self) -> bool:
        return self.color_type == INDEXED

    def record(self) -> dict[str, str]:
        """The :data:`KEYWORD` record as fields: ``name=...;layout=...``."""
        return dict(part.split("=", 1) for part in self.text.split(";") if "=" in part)


def write_indexed(
    width: int,
    height: int,
    indices: bytes,
    palette: Sequence[Color],
    text: str = "",
) -> bytes:
    """``indices``, ``width`` a row, as an indexed PNG with ``palette`` as its
    ``PLTE`` and ``text`` recorded under :data:`KEYWORD`."""
    if len(indices) != width * height:
        raise GraphicsError(
            f"{len(indices):,} pixels are not a {width} x {height} picture"
        )
    if not palette or len(palette) > 256:
        raise GraphicsError(f"a PLTE holds 1 to 256 colors, not {len(palette)}")
    if indices and max(indices) >= len(palette):
        raise GraphicsError(
            f"the picture uses color {max(indices)}; its palette has {len(palette)}"
        )
    plte = b"".join(bytes(color) for color in palette)
    chunks = [(b"PLTE", plte)]
    if text:
        chunks.append((b"tEXt", KEYWORD + b"\0" + text.encode("latin-1")))
    scanlines = (indices[row * width : (row + 1) * width] for row in range(height))
    return _write(width, height, INDEXED, scanlines, chunks)


def _write(width, height, color_type, scanlines, extra) -> bytes:
    """A PNG of 8-bit samples out of unfiltered scanlines, ``extra`` chunks
    between the header and the image data."""
    header = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    image = zlib.compress(b"".join(b"\0" + line for line in scanlines), 9)
    chunks = [(b"IHDR", header), *extra, (b"IDAT", image), (b"IEND", b"")]
    return _SIGNATURE + b"".join(_chunk(kind, data) for kind, data in chunks)


def _chunk(kind: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)


def retext(data: bytes, change: Callable[[str], str]) -> bytes:
    """PNG ``data`` with its :data:`KEYWORD` record as ``change`` makes it,
    every other chunk as it is. Data without the record, or that is not a
    whole PNG, is handed back as it is: reading the picture is the build's
    to refuse."""
    if not data.startswith(_SIGNATURE):
        return data
    at = len(_SIGNATURE)
    while at + 8 <= len(data):
        (length,) = struct.unpack(">I", data[at : at + 4])
        kind = data[at + 4 : at + 8]
        end = at + 12 + length
        body = data[at + 8 : end - 4]
        if end > len(data):
            return data
        if kind == b"tEXt" and body.startswith(KEYWORD + b"\0"):
            text = body[len(KEYWORD) + 1 :].decode("latin-1")
            chunk = _chunk(kind, KEYWORD + b"\0" + change(text).encode("latin-1"))
            return data[:at] + chunk + data[end:]
        at = end
    return data


def read_png(data: bytes) -> Png:
    """The picture ``data`` holds; :class:`GraphicsError` saying why for one
    this does not read or a file that is not a whole PNG."""
    if not data.startswith(_SIGNATURE):
        raise GraphicsError("it is not a PNG file")
    at = len(_SIGNATURE)
    header = None
    image = bytearray()
    text = ""
    plte = b""
    while at < len(data):
        if at + 8 > len(data):
            raise GraphicsError("the PNG is cut short")
        (length,) = struct.unpack(">I", data[at : at + 4])
        kind = data[at + 4 : at + 8]
        body = data[at + 8 : at + 8 + length]
        crc = data[at + 8 + length : at + 12 + length]
        if len(body) != length or len(crc) != 4:
            raise GraphicsError("the PNG is cut short")
        if struct.unpack(">I", crc)[0] != (zlib.crc32(kind + body) & 0xFFFFFFFF):
            raise GraphicsError(
                f"the PNG's {kind.decode('latin-1')} chunk fails its CRC: it is corrupt"
            )
        at += 12 + length
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            image += body
        elif kind == b"PLTE":
            plte = bytes(body)
        elif kind == b"tEXt" and body.startswith(KEYWORD + b"\0"):
            text = body[len(KEYWORD) + 1 :].decode("latin-1")
        elif kind == b"IEND":
            break
    if header is None:
        raise GraphicsError("the PNG has no header")
    width, height, depth, color_type, compression, filter_method, interlace = header
    if color_type not in _CHANNELS:
        raise GraphicsError(f"PNG color type {color_type} is not one this reads")
    if compression or filter_method:
        raise GraphicsError("the PNG uses a compression or filter this does not read")
    if interlace:
        raise GraphicsError("the PNG is interlaced; save it without interlacing")
    if depth not in (1, 2, 4, 8) or (depth != 8 and color_type not in (0, INDEXED)):
        raise GraphicsError(f"PNG bit depth {depth} is not one this reads")
    channels = _CHANNELS[color_type]
    bits = channels * depth
    stride = (width * bits + 7) // 8
    step = max(1, bits // 8)
    try:
        raw = zlib.decompress(bytes(image))
    except zlib.error as error:
        raise GraphicsError(f"the PNG's image data is corrupt: {error}") from None
    if len(raw) != (stride + 1) * height:
        raise GraphicsError("the PNG's image data is not the size its header says")
    # A sub-byte grey sample is a fraction of white, so it is scaled to the
    # byte it stands for; an indexed one is an index and is not.
    scale = 255 // ((1 << depth) - 1) if color_type == 0 and depth < 8 else 1
    rows: list[bytes] = []
    previous = bytes(stride)
    for y in range(height):
        start = y * (stride + 1)
        line = _unfilter(
            raw[start], raw[start + 1 : start + 1 + stride], previous, step
        )
        previous = line
        if depth < 8:
            line = _unpack(line, depth, width)
            if scale != 1:
                line = bytes(sample * scale for sample in line)
        rows.append(line)
    return Png(width, height, color_type, rows, text, plte)


def _unfilter(kind: int, line: bytes, previous: bytes, step: int) -> bytes:
    """One scanline with its filter undone."""
    if kind == 0:
        return line
    out = bytearray(line)
    if kind == 1:
        for i in range(step, len(out)):
            out[i] = (out[i] + out[i - step]) & 0xFF
    elif kind == 2:
        for i in range(len(out)):
            out[i] = (out[i] + previous[i]) & 0xFF
    elif kind == 3:
        for i in range(len(out)):
            left = out[i - step] if i >= step else 0
            out[i] = (out[i] + ((left + previous[i]) >> 1)) & 0xFF
    elif kind == 4:
        for i in range(len(out)):
            a = out[i - step] if i >= step else 0
            b = previous[i]
            c = previous[i - step] if i >= step else 0
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            predicted = a if pa <= pb and pa <= pc else b if pb <= pc else c
            out[i] = (out[i] + predicted) & 0xFF
    else:
        raise GraphicsError(f"PNG scanline filter {kind} does not exist: it is corrupt")
    return bytes(out)


def _unpack(line: bytes, depth: int, width: int) -> bytes:
    """One sample a byte out of a scanline packed ``depth`` bits a sample."""
    per_byte = 8 // depth
    mask = (1 << depth) - 1
    out = bytearray()
    for byte in line:
        for n in range(per_byte):
            out.append((byte >> (8 - depth * (n + 1))) & mask)
    return bytes(out[:width])


def rgba_line(line: bytes, channels: int, width: int) -> bytes:
    """One decoded scanline as RGBA, whatever its colour type gave: grey is
    read into all three channels, a picture without alpha is opaque."""
    if channels == 4:
        return line
    out = bytearray(width * 4)
    for x in range(width):
        sample = line[x * channels : (x + 1) * channels]
        color = (sample[0],) * 3 if channels <= 2 else sample[:3]
        out[x * 4 : x * 4 + 3] = bytes(color)
        out[x * 4 + 3] = sample[-1] if channels == 2 else 255
    return bytes(out)


def match_pixels(
    rows: Sequence[bytes],
    baseline: bytes,
    palette: Sequence[Color],
    *,
    color_0_drawn: bool,
) -> bytes:
    """RGBA scanlines as color indices, each pixel read **base-aware**: a
    pixel whose color is still what ``palette`` gives the ``baseline`` index
    at that position keeps that index -- so two indices sharing a color
    survive the round trip, color 0 included -- and any other takes the
    nearest by :func:`redmean` of colors 1 up, color 0 being the transparent
    one, or of every color where ``color_0_drawn``. A fully transparent
    pixel is index 0. ``baseline`` is the picture the pixels are read over,
    row-major."""
    width = len(rows[0]) // 4 if rows else 0
    out = bytearray(len(rows) * width)
    nearest: dict[Color, int] = {}
    first = 0 if color_0_drawn else 1
    at = 0
    for line in rows:
        for x in range(width):
            pixel = line[x * 4 : x * 4 + 4]
            if pixel[3] == 0:
                index = 0
            else:
                color = (pixel[0], pixel[1], pixel[2])
                index = baseline[at]
                if palette[index] != color:
                    index = nearest_index(color, palette, nearest, first)
            out[at] = index
            at += 1
    return bytes(out)


def nearest_index(
    color: Color, palette: Sequence[Color], cache: dict[Color, int], first: int = 0
) -> int:
    """Which of ``palette`` from index ``first`` up is nearest ``color`` by
    :func:`redmean`, the lowest index among equals. ``cache`` is one the
    caller keeps for one palette and one ``first``, so a picture asks each
    color once."""
    if color not in cache:
        cache[color] = min(
            range(first, len(palette)), key=lambda n: redmean(color, palette[n])
        )
    return cache[color]


def redmean(a: Color, b: Color) -> int:
    """Squared distance weighted the way the eye is, in integers."""
    mean = (a[0] + b[0]) // 2
    dr, dg, db = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    return ((512 + mean) * dr * dr >> 8) + 4 * dg * dg + ((767 - mean) * db * db >> 8)
