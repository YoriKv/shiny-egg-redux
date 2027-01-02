"""What every kind of text in Project > Strings is spelled and drawn with:
the character table's codec and the stock table's glyph tokens, the pieces
of a line of markup, the message font, and the drawing of glyphs.

Bank ``$51``'s messages and names (:mod:`shiny_egg.strings`) and the intro
story, the ending and the credits (:mod:`shiny_egg.strings_scenes`) all draw
with the message font, so they share this. Qt-free.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from shiny_egg.project import ASSETS_NAME, TARGET
from shiny_egg.raster import BYTES_PER_PIXEL, Raster
from yi_tools import asm_data, asm_text
from yi_tools.paths import GAME_FOLDER

#: The font table the game's text is written in, relative to the overlay.
FONT_TABLE = Path(GAME_FOLDER) / asm_text.FONT_FILE
#: The glyph widths, a byte each, between two labels of the GSU program.
WIDTHS_FILE = Path(GAME_FOLDER, "SuperFX", "Banks", "Bank09.asm")
WIDTHS = ("DATA_09BC2F", "DATA_09BD2F")
#: The font's 256 glyphs, and the pictures control ``$60`` draws from.
GLYPHS = Path(ASSETS_NAME, "Graphics", f"GFX_1BPPFont_{TARGET.romid}.bin")
PICTURES = Path(ASSETS_NAME, "Graphics", "GFX_1BPPMsgBoxPictures.bin")

#: A glyph's rows and the bytes of one.
GLYPH_ROWS = 12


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

#: The font's glyphs with no character in ``Main.txt`` that the stock
#: table names; the rest are ``[$XX]``.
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
        ("lquote", (0xD1,), "Opening quotation mark"),
        ("rquote", (0xD2,), "Closing quotation mark"),
    )
)


class MarkupError(ValueError):
    """Markup that spells nothing."""


#: A token in markup: what is between its brackets.
TOKEN = re.compile(r"\[([^\[\]]*)\]")
#: A glyph or a control written by number: ``$XX`` and ``$XXFF``.
HEX_GLYPH = re.compile(r"\$([0-9A-Fa-f]{2})")
HEX_CONTROL = re.compile(r"\$([0-9A-Fa-f]{2})FF", re.I)


@dataclass(frozen=True)
class TableEntry:
    """One entry of a character table: the glyph bytes it matches and the
    text they are, a glyph token's ``[name]`` or plain characters; a
    token's description, for its menu."""

    key: bytes
    text: str
    description: str = ""

    @property
    def token(self) -> str | None:
        """The name of the glyph token the entry is; ``None`` for text."""
        if self.text.startswith("[") and self.text.endswith("]"):
            return self.text[1:-1]
        return None


@dataclass(frozen=True)
class Codec:
    """What markup spells glyph bytes with: a character table's entries.
    Spelling bytes takes the longest key that matches, any byte none
    covers being ``[$XX]``; reading text takes the longest text that
    matches, the shortest key for it and the first of those in the table's
    order. A glyph token ``[name]`` is matched in any case."""

    entries: tuple[TableEntry, ...]
    _by_key: dict[bytes, TableEntry] = field(init=False, compare=False, repr=False)
    _by_text: dict[str, bytes] = field(init=False, compare=False, repr=False)
    _by_name: dict[str, bytes] = field(init=False, compare=False, repr=False)
    _longest_key: int = field(init=False, compare=False, repr=False)
    _longest_text: int = field(init=False, compare=False, repr=False)

    def __post_init__(self) -> None:
        by_key: dict[bytes, TableEntry] = {}
        by_text: dict[str, bytes] = {}
        by_name: dict[str, bytes] = {}
        for entry in self.entries:
            if not entry.key or not entry.text or entry.key in by_key:
                raise ValueError(f"a character table's entry {entry!r} is no entry")
            by_key[entry.key] = entry
            if (name := entry.token) is not None:
                by_name[name.lower()] = entry.key
            elif (held := by_text.get(entry.text)) is None or len(entry.key) < len(
                held
            ):
                by_text[entry.text] = entry.key
        object.__setattr__(self, "_by_key", by_key)
        object.__setattr__(self, "_by_text", by_text)
        object.__setattr__(self, "_by_name", by_name)
        object.__setattr__(self, "_longest_key", max(map(len, by_key), default=0))
        object.__setattr__(self, "_longest_text", max(map(len, by_text), default=0))

    @functools.cached_property
    def tokens(self) -> tuple[Token, ...]:
        """The glyph tokens, in the table's order, for the token menus."""
        return tuple(
            Token(entry.token, entry.key, label=entry.description, group=GLYPHS_GROUP)
            for entry in self.entries
            if entry.token is not None
        )

    def _matches(self, codes: Sequence[int]) -> Iterator[tuple[TableEntry | None, int]]:
        """Each entry ``codes`` spell in turn, the longest key first, with
        the byte it starts at; ``None`` for a byte no entry covers."""
        data = bytes(codes)
        at = 0
        while at < len(data):
            for length in range(min(self._longest_key, len(data) - at), 0, -1):
                if (entry := self._by_key.get(data[at : at + length])) is not None:
                    yield entry, at
                    at += length
                    break
            else:
                yield None, at
                at += 1

    def spell(self, codes: Sequence[int]) -> str:
        """Glyph codes as markup: the entries' text, ``[$XX]`` for a byte
        none covers."""
        return "".join(
            f"[${codes[at]:02X}]" if entry is None else entry.text
            for entry, at in self._matches(codes)
        )

    def plain(self, codes: Sequence[int], missing: str = "") -> str:
        """Glyph codes as plain text: a glyph token's bytes and a byte no
        entry covers are each ``missing``."""
        pieces = []
        for entry, _at in self._matches(codes):
            if entry is None:
                pieces.append(missing)
            elif entry.token is None:
                pieces.append(entry.text)
            else:
                pieces.append(missing * len(entry.key))
        return "".join(pieces)

    def character(self, code: int) -> str:
        """The plain text of the one byte ``code``, else ``$XX``: what a
        problem names a glyph by."""
        entry = self._by_key.get(bytes((code,)))
        return entry.text if entry and entry.token is None else f"${code:02X}"

    def encode(
        self,
        text: str,
        number: int,
        reserved: Collection[int] = (),
        role: str = "",
    ) -> list[int]:
        """The glyph codes line ``number``'s characters ``text`` spell. A
        character no entry covers raises, naming each; so does text spelling
        a byte of ``reserved``, which the kind's ``role`` keeps."""
        codes: list[int] = []
        missing: list[str] = []
        at = 0
        while at < len(text):
            for length in range(min(self._longest_text, len(text) - at), 0, -1):
                piece = text[at : at + length]
                if (key := self._by_text.get(piece)) is not None:
                    if held := sorted(set(key) & set(reserved)):
                        raise MarkupError(
                            f"line {number}: {piece!r} is ${held[0]:02X}, {role}"
                        )
                    codes += key
                    at += length
                    break
            else:
                if text[at] not in missing:
                    missing.append(text[at])
                at += 1
        if missing:
            raise MarkupError(
                f"line {number}: the character table has no "
                f"{', '.join(map(repr, sorted(missing)))}"
            )
        return codes

    def glyphs_named(self, name: str) -> bytes | None:
        """The glyphs a glyph token's name spells, ``[$XX]`` included;
        ``None`` for another token."""
        if hexed := HEX_GLYPH.fullmatch(name):
            return bytes((int(hexed[1], 16),))
        return self._by_name.get(name.lower())


def stock_codec(table: str) -> Codec:
    """The stock character table: ``Main.txt``'s text ``table``, a
    character a line, then :data:`GLYPH_TOKENS`."""
    return Codec(
        tuple(
            TableEntry(bytes((code,)), character)
            for character, code in asm_text.font(table).items()
        )
        + tuple(
            TableEntry(token.glyphs, f"[{token.name}]", token.label)
            for token in GLYPH_TOKENS
        )
    )


# -- the font -------------------------------------------------------------------


@dataclass(frozen=True)
class Font:
    """What the text is spelled and drawn with."""

    #: Each character's byte in ``Main.txt``, and each byte's character:
    #: what the source rows are read and written through.
    table: Mapping[str, int]
    names: Mapping[int, str]
    #: Each glyph's 12 rows, a byte a row, the leftmost pixel in bit 7.
    glyphs: bytes
    #: Each glyph's advance in pixels.
    widths: bytes
    #: The pictures, :data:`PICTURES_WIDTH` pixels wide.
    pictures: bytes
    #: What the markup is spelled with: the project's character table.
    codec: Codec

    def glyph(self, code: int) -> bytes:
        return self.glyphs[code * GLYPH_ROWS : (code + 1) * GLYPH_ROWS]


def font_of(read: Callable[[Path], bytes], codec: Codec) -> Font:
    """The font, each file as ``read`` gives it, its markup spelled with
    ``codec``."""
    table = asm_text.font(read(FONT_TABLE).decode("utf-8"))
    widths = asm_data.run(
        read(WIDTHS_FILE).decode("utf-8"), *WIDTHS, WIDTHS_FILE.as_posix()
    ).data
    return Font(
        table, asm_text.characters(table), read(GLYPHS), widths, read(PICTURES), codec
    )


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
            raise MarkupError(f"line {number}: an unmatched {bracket}")
    return text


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
