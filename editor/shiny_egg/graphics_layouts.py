"""How a graphics file's bytes are pixels: each layout's picture, decoded
and encoded.

A **picture** is one byte a pixel, the color index, rows top to bottom
(:attr:`Layout.shape` gives its width and height for a file of a length).
Every layout decodes a file into its picture and encodes the picture back
into exactly the bytes it came from, which the real-asset tests hold over
every extracted file of each layout.

- :data:`PLANAR_4BPP` and :data:`PLANAR_2BPP`: SNES planar characters, 8 x 8,
  sixteen to a row.
- :data:`CHUNKY`: a SuperFX bitmap. Each byte is one pixel of two pictures at
  once, the low nibble and the high: the GSU's texture plotters address a
  pixel as ``row << 8 | column`` (``MERGE``) and take one nibble or the other
  as ``CMODE`` says. Its natural width is that 256-byte row, so the picture is
  256 wide, the low-nibble picture above the high.
- :data:`FONT_1BPP`: the message font, 8 x 12 glyphs of 12 bytes, a byte a
  row with the leftmost pixel in bit 7 (``CODE_09B534`` plots code x 12,
  twelve rows), sixteen glyphs to a row.
- :data:`BITMAP_1BPP`: the message-box pictures, one 1bpp bitmap 128 pixels
  wide, 16 bytes a row, the leftmost pixel in bit 7 (``CODE_09BA2C`` steps
  a row by 16).
- :data:`MODE7`: Mode 7 characters as the file holds them, 8 x 8, 32 bytes a
  character, two pixels a byte with the left in the low nibble, sixteen to a
  row. The game unpacks each nibble into a byte of VRAM's high lane
  (:func:`mode7_lane`), ORing in a row a character for some files.

Qt-free; ``docs/editor/graphics.md`` is the design.
"""

from __future__ import annotations

from dataclasses import dataclass

from shiny_egg.graphics_png import Color, GraphicsError

#: Characters across a tile picture: what every tile editor lays a file out
#: as, and a VRAM row of characters.
COLUMNS = 16
#: A character's side in pixels.
CHARACTER_SIDE = 8

#: A bitplane byte as eight bytes of 0 or 1, the leftmost pixel in the
#: highest, so the planes shifted and ORed are a row's eight color indices.
_SPREAD = tuple(
    sum((byte >> bit & 1) << bit * 8 for bit in range(8)) for byte in range(256)
)
#: Eight bytes of 0 or 1, as an integer, gathered into the byte whose bit 7
#: is the first.
_GATHER = 0x0102040810204080
_LOW_BITS = 0x0101010101010101


def character_rows(data: bytes, at: int, depth: int) -> tuple[bytes, ...]:
    """The eight rows of color indices of the planar character of ``depth``
    bits a pixel (2 or 4) at ``at`` in ``data``. Its bitplanes are
    interleaved in pairs, 0 and 1 then 2 and 3, a row's pair two bytes."""
    if depth == 2:
        return tuple(
            (_SPREAD[data[line]] | _SPREAD[data[line + 1]] << 1).to_bytes(
                CHARACTER_SIDE, "big"
            )
            for line in range(at, at + 16, 2)
        )
    return tuple(
        (
            _SPREAD[data[line]]
            | _SPREAD[data[line + 1]] << 1
            | _SPREAD[data[line + 16]] << 2
            | _SPREAD[data[line + 17]] << 3
        ).to_bytes(CHARACTER_SIDE, "big")
        for line in range(at, at + 16, 2)
    )


@dataclass(frozen=True)
class Layout:
    """One way a file's bytes are pixels."""

    #: The id a picture's record names it by.
    name: str
    #: The layout in words, as a window shows it.
    label: str
    #: How many color indices a pixel may take.
    colors: int
    #: The cell a changed-tiles mark is drawn round: a character or a glyph.
    cell: tuple[int, int]

    def shape(self, length: int) -> tuple[int, int]:
        """The picture's width and height for a file of ``length`` bytes;
        :class:`GraphicsError` for a length this layout cannot hold."""
        raise NotImplementedError

    def decode(self, raw: bytes) -> bytes:
        """``raw`` as its picture."""
        raise NotImplementedError

    def encode(self, picture: bytes, length: int) -> bytes:
        """The ``length`` bytes ``picture`` is; :class:`GraphicsError` for a
        picture of another size or an index past :attr:`colors`."""
        raise NotImplementedError

    def _check(self, picture: bytes, length: int) -> tuple[int, int]:
        width, height = self.shape(length)
        if len(picture) != width * height:
            raise GraphicsError(
                f"{len(picture):,} pixels are not the {width} x {height} picture "
                f"of {self.label}"
            )
        if picture and max(picture) >= self.colors:
            raise GraphicsError(
                f"the picture uses color {max(picture)}; {self.label} hold "
                f"{self.colors} (0-{self.colors - 1})"
            )
        return width, height


@dataclass(frozen=True)
class _Planar(Layout):
    """SNES planar characters: a row's planes interleaved in pairs, 0 and 1
    then 2 and 3, a pair's two bytes adjacent."""

    depth: int = 4

    @property
    def tile_bytes(self) -> int:
        return self.depth * CHARACTER_SIDE

    def shape(self, length: int) -> tuple[int, int]:
        if length % self.tile_bytes:
            raise GraphicsError(
                f"{length:,} bytes are not whole {self.label} of "
                f"{self.tile_bytes} bytes"
            )
        rows = -(-(length // self.tile_bytes) // COLUMNS)
        return COLUMNS * CHARACTER_SIDE, rows * CHARACTER_SIDE

    def decode(self, raw: bytes) -> bytes:
        width, height = self.shape(len(raw))
        out = bytearray(width * height)
        size = self.tile_bytes
        for tile in range(len(raw) // size):
            at = tile * size
            x = tile % COLUMNS * CHARACTER_SIDE
            y = tile // COLUMNS * CHARACTER_SIDE
            for line, row in enumerate(character_rows(raw, at, self.depth)):
                start = (y + line) * width + x
                out[start : start + CHARACTER_SIDE] = row
        return bytes(out)

    def encode(self, picture: bytes, length: int) -> bytes:
        width, _ = self._check(picture, length)
        size = self.tile_bytes
        out = bytearray(length)
        for tile in range(length // size):
            at = tile * size
            x = tile % COLUMNS * CHARACTER_SIDE
            y = tile // COLUMNS * CHARACTER_SIDE
            for line in range(CHARACTER_SIDE):
                start = (y + line) * width + x
                value = int.from_bytes(picture[start : start + CHARACTER_SIDE], "big")
                for plane in range(self.depth):
                    bits = value >> plane & _LOW_BITS
                    out[at + 2 * line + plane % 2 + plane // 2 * 16] = (
                        bits * _GATHER
                    ) >> 56 & 0xFF
        return bytes(out)


@dataclass(frozen=True)
class _Chunky(Layout):
    """A SuperFX bitmap: 256-byte rows, each byte a pixel of the low-nibble
    picture and one of the high-nibble picture."""

    def shape(self, length: int) -> tuple[int, int]:
        if length % 256:
            raise GraphicsError(f"{length:,} bytes are not whole 256-byte rows")
        return 256, 2 * (length // 256)

    def decode(self, raw: bytes) -> bytes:
        return raw.translate(_LOW_NIBBLE) + raw.translate(_HIGH_NIBBLE)

    def encode(self, picture: bytes, length: int) -> bytes:
        self._check(picture, length)
        low, high = picture[:length], picture[length:]
        return bytes(a | b << 4 for a, b in zip(low, high, strict=True))


_LOW_NIBBLE = bytes(byte & 0x0F for byte in range(256))
_HIGH_NIBBLE = bytes(byte >> 4 for byte in range(256))


@dataclass(frozen=True)
class _OneBit(Layout):
    """1bpp: a byte is eight pixels, the leftmost in bit 7. ``glyph`` is the
    height of a record laid :data:`COLUMNS` to a row, or 0 for one bitmap
    :attr:`width` pixels wide."""

    glyph: int = 0
    width: int = 128

    def shape(self, length: int) -> tuple[int, int]:
        if self.glyph:
            if length % self.glyph:
                raise GraphicsError(
                    f"{length:,} bytes are not whole {self.glyph}-byte glyphs"
                )
            rows = -(-(length // self.glyph) // COLUMNS)
            return COLUMNS * CHARACTER_SIDE, rows * self.glyph
        stride = self.width // 8
        if length % stride:
            raise GraphicsError(f"{length:,} bytes are not whole {stride}-byte rows")
        return self.width, length // stride

    def _rows(self, length: int) -> list[tuple[int, int]]:
        """Each byte's place in the picture: the row and the first column."""
        width, _ = self.shape(length)
        if not self.glyph:
            stride = width // 8
            return [(at // stride, at % stride * 8) for at in range(length)]
        return [
            (
                at // self.glyph // COLUMNS * self.glyph + at % self.glyph,
                at // self.glyph % COLUMNS * CHARACTER_SIDE,
            )
            for at in range(length)
        ]

    def decode(self, raw: bytes) -> bytes:
        width, height = self.shape(len(raw))
        out = bytearray(width * height)
        for byte, (row, column) in zip(raw, self._rows(len(raw)), strict=True):
            start = row * width + column
            out[start : start + 8] = _SPREAD[byte].to_bytes(8, "big")
        return bytes(out)

    def encode(self, picture: bytes, length: int) -> bytes:
        width, _ = self._check(picture, length)
        out = bytearray(length)
        for at, (row, column) in enumerate(self._rows(length)):
            start = row * width + column
            value = int.from_bytes(picture[start : start + 8], "big")
            out[at] = (value * _GATHER) >> 56 & 0xFF
        return bytes(out)


#: A Mode 7 character's bytes in its file, and in VRAM's high lane.
MODE7_CHARACTER = 32
MODE7_PIXELS = CHARACTER_SIDE * CHARACTER_SIDE


@dataclass(frozen=True)
class _Mode7(Layout):
    """Mode 7 characters as a file holds them: a character after another,
    its rows top to bottom, a byte two pixels, the left in the low nibble."""

    def shape(self, length: int) -> tuple[int, int]:
        if length % MODE7_CHARACTER:
            raise GraphicsError(
                f"{length:,} bytes are not whole {self.label} of "
                f"{MODE7_CHARACTER} bytes"
            )
        rows = -(-(length // MODE7_CHARACTER) // COLUMNS)
        return COLUMNS * CHARACTER_SIDE, rows * CHARACTER_SIDE

    def decode(self, raw: bytes) -> bytes:
        width, height = self.shape(len(raw))
        out = bytearray(width * height)
        pixels = mode7_lane(raw)
        for tile in range(len(raw) // MODE7_CHARACTER):
            x = tile % COLUMNS * CHARACTER_SIDE
            y = tile // COLUMNS * CHARACTER_SIDE
            at = tile * MODE7_PIXELS
            for line in range(CHARACTER_SIDE):
                start = (y + line) * width + x
                out[start : start + CHARACTER_SIDE] = pixels[
                    at + line * CHARACTER_SIDE : at + (line + 1) * CHARACTER_SIDE
                ]
        return bytes(out)

    def encode(self, picture: bytes, length: int) -> bytes:
        width, _ = self._check(picture, length)
        pixels = bytearray(2 * length)
        for tile in range(length // MODE7_CHARACTER):
            x = tile % COLUMNS * CHARACTER_SIDE
            y = tile // COLUMNS * CHARACTER_SIDE
            at = tile * MODE7_PIXELS
            for line in range(CHARACTER_SIDE):
                start = (y + line) * width + x
                pixels[
                    at + line * CHARACTER_SIDE : at + (line + 1) * CHARACTER_SIDE
                ] = picture[start : start + CHARACTER_SIDE]
        return mode7_packed(bytes(pixels))


def mode7_lane(raw: bytes, rows: bytes = b"") -> bytes:
    """A Mode 7 file's bytes as the game unpacks them into VRAM's high lane:
    each nibble a byte, the low first, ORed with its character's byte of
    ``rows`` where ``rows`` names one (``CODE_mode7_cpc_unpack_chars_palrows``),
    so a character is :data:`MODE7_PIXELS` bytes of 8-bit color."""
    out = bytearray(2 * len(raw))
    out[0::2] = raw.translate(_LOW_NIBBLE)
    out[1::2] = raw.translate(_HIGH_NIBBLE)
    for character, row in enumerate(rows):
        at = character * MODE7_PIXELS
        out[at : at + MODE7_PIXELS] = bytes(
            pixel | row for pixel in out[at : at + MODE7_PIXELS]
        )
    return bytes(out)


def mode7_packed(lane: bytes) -> bytes:
    """:func:`mode7_lane`'s inverse: the file whose unpacking is ``lane``."""
    if lane and max(lane) > 0x0F:
        raise GraphicsError(f"a Mode 7 pixel of color {max(lane)} past 15")
    return bytes(
        low | high << 4 for low, high in zip(lane[0::2], lane[1::2], strict=True)
    )


PLANAR_4BPP: Layout = _Planar("planar-4bpp", "4bpp tiles", 16, (8, 8), depth=4)
PLANAR_2BPP: Layout = _Planar("planar-2bpp", "2bpp tiles", 4, (8, 8), depth=2)
CHUNKY: Layout = _Chunky("superfx-chunky", "SuperFX bitmap", 16, (8, 8))
FONT_1BPP: Layout = _OneBit("font-1bpp", "1bpp glyphs", 2, (8, 12), glyph=12)
BITMAP_1BPP: Layout = _OneBit("bitmap-1bpp", "1bpp bitmap", 2, (8, 8), width=128)
MODE7: Layout = _Mode7("mode7-4bpp", "Mode 7 characters", 16, (8, 8))

#: Every layout, by the name a picture's record gives it.
LAYOUTS: dict[str, Layout] = {
    layout.name: layout
    for layout in (PLANAR_4BPP, PLANAR_2BPP, CHUNKY, FONT_1BPP, BITMAP_1BPP, MODE7)
}


def grey_ramp(layout: Layout) -> tuple[Color, ...]:
    """``layout``'s colors as greys, black to white: a palette any picture of
    it can always be drawn under."""
    last = layout.colors - 1
    return tuple(
        (level, level, level)
        for level in (n * 255 // last for n in range(layout.colors))
    )


def cells(layout: Layout, picture: bytes, length: int) -> list[bytes]:
    """``picture``'s :attr:`Layout.cell` blocks, left to right and top to
    bottom, each its pixels row-major. A block the picture's edge cuts holds
    what of it there is."""
    width, height = layout.shape(length)
    cell_width, cell_height = layout.cell
    found = []
    for top in range(0, height, cell_height):
        for left in range(0, width, cell_width):
            found.append(
                b"".join(
                    picture[y * width + left : y * width + left + cell_width]
                    for y in range(top, min(top + cell_height, height))
                )
            )
    return found
