"""What every kind of text in Project > Strings is spelled and drawn with:
the message font, the glyph tokens, the pieces of a line of markup, and the
drawing of glyphs.

Bank ``$51``'s messages and names (:mod:`shiny_egg.strings`) and the intro
story, the ending and the credits (:mod:`shiny_egg.strings_scenes`) all draw
with the message font, so they share this. Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.project import ASSETS_NAME, TARGET
from shiny_egg.raster import BYTES_PER_PIXEL, Raster
from shiny_egg.stages import FONT_TABLE
from yi_tools import asm_data, asm_text
from yi_tools.paths import GAME_FOLDER

#: The glyph widths, a byte each, between two labels of the GSU program.
WIDTHS_FILE = Path(GAME_FOLDER, "SuperFX", "Banks", "Bank09.asm")
WIDTHS = ("DATA_09BC2F", "DATA_09BD2F")
#: The font's 256 glyphs, and the pictures control ``$60`` draws from.
GLYPHS = Path(ASSETS_NAME, "Graphics", f"GFX_1BPPFont_{TARGET.romid}.bin")
PICTURES = Path(ASSETS_NAME, "Graphics", "GFX_1BPPMesaageBoxPictures.bin")

#: A glyph's rows and the bytes of one.
GLYPH_ROWS = 12


# -- the font -------------------------------------------------------------------


@dataclass(frozen=True)
class Font:
    """What the text is spelled and drawn with."""

    #: Each character's byte (``Main.txt``), and each byte's character.
    table: Mapping[str, int]
    names: Mapping[int, str]
    #: Each glyph's 12 rows, a byte a row, the leftmost pixel in bit 7.
    glyphs: bytes
    #: Each glyph's advance in pixels.
    widths: bytes
    #: The pictures, :data:`PICTURES_WIDTH` pixels wide.
    pictures: bytes

    def glyph(self, code: int) -> bytes:
        return self.glyphs[code * GLYPH_ROWS : (code + 1) * GLYPH_ROWS]


def read_font(read: Callable[[Path], bytes]) -> Font:
    """The font, each file as ``read`` gives it."""
    table = asm_text.font(read(FONT_TABLE).decode("utf-8"))
    widths = asm_data.run(
        read(WIDTHS_FILE).decode("utf-8"), *WIDTHS, WIDTHS_FILE.as_posix()
    ).data
    return Font(table, asm_text.characters(table), read(GLYPHS), widths, read(PICTURES))


# -- the markup -----------------------------------------------------------------


@dataclass(frozen=True)
class Token:
    """A ``[name]`` the markup spells something with."""

    name: str
    #: What it stands for: glyph bytes, or one control's command.
    glyphs: bytes = b""
    command: int | None = None
    #: In words, for its button's tip.
    label: str = ""
    #: The token palette's group.
    group: str = ""


GLYPHS_GROUP = "Glyphs"
LINES_GROUP = "Lines and pages"
OTHERS_GROUP = "Others"

#: The font's glyphs with no character in ``Main.txt`` that are named,
#: several bytes first so the longest spells them. The rest are ``[$XX]``.
GLYPH_TOKENS: tuple[Token, ...] = tuple(
    Token(name, bytes(codes), label=label, group=GLYPHS_GROUP)
    for name, codes, label in (
        ("Select", (0x20, 0x21, 0x22), "Select button"),
        ("L", (0x23, 0x24, 0x25), "L button"),
        ("R", (0x28, 0x29, 0x2A), "R button"),
        ("Start", (0x31, 0x32, 0x33), "Start button"),
        ("A", (0x18, 0x19), "A button"),
        ("B", (0x1A, 0x1B), "B button"),
        ("Y", (0x1C, 0x1D), "Y button"),
        ("X", (0x1E, 0x1F), "X button"),
        ("dpad", (0xCA, 0xCB), "+Control Pad"),
        ("cloudarrow", (0x34, 0x35), "Arrow cloud"),
        ("qcloud", (0xF4, 0xF5), "? cloud"),
        ("star", (0xF6, 0xF7), "Star"),
        ("switch", (0xF8, 0xF9), "! switch"),
        ("yoshi", (0xD5, 0xD6), "Little Yoshi"),
        ("left", (0x2D,), "Left arrow"),
        ("right", (0x2E,), "Right arrow"),
        ("up", (0x2F,), "Up arrow"),
        ("down", (0x30,), "Down arrow"),
        ("upoutline", (0x2C,), "Up arrow, outlined"),
        ("down2", (0xFA,), "Down arrow, outlined"),
        ("cursorr", (0xD4,), "Cursor, pointing right"),
        ("cursorl", (0xF2,), "Cursor, pointing left"),
        ("lquote", (0xD1,), "Quotation mark"),
        ("rquote", (0xD2,), "Quotation mark"),
    )
)


class MarkupError(ValueError):
    """Markup that spells nothing."""


#: A token in markup: what is between its brackets.
TOKEN = re.compile(r"\[([^\[\]]*)\]")
#: A glyph or a control written by number: ``$XX`` and ``$XXFF``.
HEX_GLYPH = re.compile(r"\$([0-9A-Fa-f]{2})")
HEX_CONTROL = re.compile(r"\$([0-9A-Fa-f]{2})FF", re.I)
_BY_GLYPH_NAME = {token.name.lower(): token.glyphs for token in GLYPH_TOKENS}


def glyph_token_at(codes: Sequence[int], at: int) -> Token | None:
    """The glyph token ``codes`` spell from ``at``, the longest first."""
    for token in GLYPH_TOKENS:
        if tuple(codes[at : at + len(token.glyphs)]) == tuple(token.glyphs):
            return token
    return None


def spell(codes: Sequence[int], names: Mapping[int, str]) -> str:
    """Glyph codes as markup: characters, glyph tokens, ``[$XX]``."""
    pieces: list[str] = []
    at = 0
    while at < len(codes):
        if (token := glyph_token_at(codes, at)) is not None:
            pieces.append(f"[{token.name}]")
            at += len(token.glyphs)
            continue
        pieces.append(names.get(codes[at], f"[${codes[at]:02X}]"))
        at += 1
    return "".join(pieces)


def glyphs_named(name: str) -> bytes | None:
    """The glyphs a glyph token's name spells, ``[$XX]`` included; ``None``
    for another token."""
    if hexed := HEX_GLYPH.fullmatch(name):
        return bytes((int(hexed[1], 16),))
    return _BY_GLYPH_NAME.get(name.lower())


def pieces(line: str, number: int) -> Iterator[tuple[str, str]]:
    """Line ``number`` of markup as ``("text", characters)`` and
    ``("token", what is between the brackets)``."""
    at = 0
    for found in TOKEN.finditer(line):
        yield "text", _plain(line[at : found.start()], number)
        yield "token", found[1].strip()
        at = found.end()
    yield "text", _plain(line[at:], number)


def _plain(text: str, number: int) -> str:
    for bracket in "[]":
        if bracket in text:
            raise MarkupError(f"line {number}: a {bracket} with no token")
    return text


def table_codes(text: str, table: Mapping[str, int], number: int) -> list[int]:
    """The glyph codes ``table`` gives line ``number``'s characters."""
    missing = sorted({character for character in text if character not in table})
    if missing:
        raise MarkupError(
            f"line {number}: the font has no {', '.join(map(repr, missing))}"
        )
    return [table[character] for character in text]


# -- drawing ---------------------------------------------------------------------

INK = bytes((0x10, 0x10, 0x10, 0xFF))
PAPER = bytes((0xF8, 0xF8, 0xF0, 0xFF))
RULE = bytes((0xA0, 0xA0, 0xA0, 0xFF))
#: The pixels between two lines of a preview, and around a wait's rule.
LINE_GAP = 4


def fill(raster: Raster, x: int, y: int, width: int, height: int, color: bytes):
    """The rectangle at ``(x, y)`` in ``color``, cut to the raster: a row's
    span written at once."""
    left, right = max(x, 0), min(x + width, raster.width)
    if right <= left:
        return
    span = color * (right - left)
    for row in range(max(y, 0), min(y + height, raster.height)):
        at = (row * raster.width + left) * BYTES_PER_PIXEL
        raster.pixels[at : at + len(span)] = span


def bits(
    raster: Raster, rows: bytes, x: int, y: int, across: int = 1, down: int = 1
) -> None:
    """``rows``, a byte a row of eight pixels, drawn in :data:`INK` at
    ``(x, y)``, each pixel ``across`` by ``down``."""
    for row, byte in enumerate(rows):
        for bit in range(8):
            if byte >> (7 - bit) & 1:
                fill(raster, x + bit * across, y + row * down, across, down, INK)


def glyph_picture(codes: bytes, font: Font) -> Raster:
    """``codes`` side by side, each at its width, ink on paper."""
    width = max(sum(font.widths[code] for code in codes), 1)
    raster = Raster.blank(width, GLYPH_ROWS)
    fill(raster, 0, 0, width, GLYPH_ROWS, PAPER)
    x = 0
    for code in codes:
        bits(raster, font.glyph(code), x, 0)
        x += font.widths[code]
    return raster
