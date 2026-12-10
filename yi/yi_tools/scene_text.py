"""The text of the intro story, the ending and the credits, as rows and bytes.

Three kinds beside bank ``$51``'s (:mod:`yi_tools.asm_text`), each a run of
bodies in a table file of its own that its bank includes, read and written
through the same seams (:func:`asm_text.body`, :func:`asm_text.body_rewritten`,
:func:`asm_text.bodies`), each with a codec of its own:

- **The intro story** (``Tables/Text/IntroStory.asm``, in ``Banks/Bank0F.asm``
  beside its timeline, drawn by ``FXCODE_09E9AF``): :func:`intro`,
  :func:`intro_bytes`, :func:`intro_rows`.
- **The ending** (``Tables/Text/EndingText.asm``, in ``Banks/Bank0D.asm``,
  drawn by ``FXCODE_09F7BC``): :func:`ending`, :func:`ending_bytes`,
  :func:`ending_rows`.
- **The credits** (``Tables/Text/Credits.asm``, in ``Banks/Bank00.asm`` beside
  their page table, OAM letters): :func:`credits_page`, :func:`credits_bytes`,
  :func:`credits_rows`, and the letter byte of a font code
  (:func:`letter_byte`, :func:`letter_code`).

Each kind's bodies run to the end of their table file; the bank closes them
with a label of no bytes (:data:`INTRO_LAST`, :data:`ENDING_LAST`,
:data:`CREDITS_LAST`). The home they sit in is fixed in size, and where a
build places them is :mod:`yi_tools.strings_layout`'s.
``docs/yi/text.md`` is the formats. Standard library only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from yi_tools import asm_lex
from yi_tools.asm_text import TextError, quoted

#: Each kind's table file, holding its bodies and nothing else, and the bank
#: file that includes it, within the game folder.
INTRO_FILE = PurePosixPath("Tables/Text/IntroStory.asm")
INTRO_BANK = PurePosixPath("Banks/Bank0F.asm")
#: In :data:`INTRO_BANK`.
INTRO_TIMELINE = "DATA_intro_story_timeline"
INTRO_FIRST = "DATA_0FCF78"
INTRO_LAST = "DATA_intro_story_end"
ENDING_FILE = PurePosixPath("Tables/Text/EndingText.asm")
ENDING_BANK = PurePosixPath("Banks/Bank0D.asm")
ENDING = "DATA_ending_text"
ENDING_LAST = "DATA_ending_text_end"
CREDITS_FILE = PurePosixPath("Tables/Text/Credits.asm")
CREDITS_BANK = PurePosixPath("Banks/Bank00.asm")
CREDITS_FIRST = "DATA_00CC5C"
CREDITS_LAST = "DATA_credits_end"
#: In :data:`CREDITS_BANK`.
CREDITS_PAGES = "DATA_credits_page_ptrs"


@dataclass(frozen=True)
class Glyph:
    """A glyph of the message font, by its code."""

    code: int


@dataclass(frozen=True)
class Code:
    """A control: its byte and, for one that takes it, its parameter."""

    byte: int
    parameter: int | None = None


# -- the intro story --------------------------------------------------------------

#: ``$FE n``: clear line ``n``; ``$FD y``: draw from row ``y``; ``$FC x``:
#: from column ``x``; ``$FB``: glyphs twice the size from here on.
CLEAR, ROW, COLUMN, BIG, INTRO_END = 0xFE, 0xFD, 0xFC, 0xFB, 0xFF
_PARAMETERS = {CLEAR, ROW, COLUMN}

type IntroItem = Glyph | Code


_TIMELINE_END = 0xFFFF


def intro_pages(text: str) -> tuple[tuple[str, ...], ...]:
    """The bodies of each page of the intro story, by label, as
    :data:`INTRO_TIMELINE` in ``text`` (:data:`INTRO_BANK`'s text) runs them: ``$0000``
    ends a page and ``$FFFF`` the story."""
    pages: list[tuple[str, ...]] = []
    page: list[str] = []
    for entry in _timeline_words(text):
        if entry == _TIMELINE_END:
            if page:
                pages.append(tuple(page))
            return tuple(pages)
        if entry == 0:
            pages.append(tuple(page))
            page = []
        elif isinstance(entry, str):
            page.append(entry)
        else:
            raise TextError(f"{INTRO_BANK}: {INTRO_TIMELINE} holds ${entry:04X}")
    raise TextError(f"{INTRO_BANK}: {INTRO_TIMELINE} has no $FFFF end")


def _timeline_words(text: str) -> list[str | int]:
    """The timeline's entries: a label, or a number."""
    written = asm_lex.table(text, INTRO_TIMELINE, "dw")
    if written is None:
        raise TextError(f"{INTRO_BANK} has no {INTRO_TIMELINE}")
    return [
        value if (number := asm_lex.number(value)) is None else number
        for value in written
    ]


def intro(data: bytes) -> tuple[IntroItem, ...]:
    """An intro body's items, its ``$FF`` end left out."""
    items: list[IntroItem] = []
    at = 0
    while at < len(data):
        byte = data[at]
        if byte == INTRO_END:
            if at != len(data) - 1:
                raise TextError(f"{len(data) - at - 1} byte(s) follow the $FF end")
            return tuple(items)
        if byte in _PARAMETERS:
            if at + 1 >= len(data):
                raise TextError(f"${byte:02X} at the end has no parameter")
            items.append(Code(byte, data[at + 1]))
            at += 2
            continue
        items.append(Code(byte) if byte == BIG else Glyph(byte))
        at += 1
    raise TextError("an intro body with no $FF end")


def intro_bytes(items: Sequence[IntroItem]) -> bytes:
    """``items`` as the bytes of a body, ``$FF`` appended."""
    out = bytearray()
    for item in items:
        match item:
            case Glyph(code):
                if code in _PARAMETERS | {BIG, INTRO_END}:
                    raise TextError(f"${code:02X} is a control, not a glyph")
                out.append(code)
            case Code(byte, parameter):
                out.append(byte)
                if parameter is not None:
                    out.append(parameter)
    out.append(INTRO_END)
    return bytes(out)


def _rows(values: Sequence[str]) -> list[str]:
    """``db`` values as rows: a quoted run on a row of its own, the bytes
    between runs together, as the source writes them."""
    rows: list[list[str]] = []
    for value in values:
        if value.startswith('"') or not rows or rows[-1][-1].startswith('"'):
            rows.append([value])
        else:
            rows[-1].append(value)
    return ["\tdb " + ",".join(row) for row in rows]


def _glyph_values(items: Sequence[Glyph | Code], names: Mapping[int, str]) -> list[str]:
    """Glyph runs as :func:`asm_text.quoted` writes them, each control and
    parameter as ``$XX``."""
    values: list[str] = []
    run = bytearray()
    for item in items:
        if isinstance(item, Glyph):
            run.append(item.code)
            continue
        values += quoted(bytes(run), names)
        run.clear()
        values.append(f"${item.byte:02X}")
        if item.parameter is not None:
            values.append(f"${item.parameter:02X}")
    values += quoted(bytes(run), names)
    return values


def intro_rows(items: Sequence[IntroItem], names: Mapping[int, str]) -> list[str]:
    """The rows of an intro body: text runs quoted on rows of their own, the
    controls between them on one row, ``$FF`` last."""
    return _rows([*_glyph_values(items, names), f"${INTRO_END:02X}"])


# -- the ending --------------------------------------------------------------------

#: ``$FF $0A``: the page's second line, the byte after it drawn as a glyph;
#: ``$FF $FF``: the end; ``$FF`` then any other byte: the next page, ``$09``
#: in the text.
ESCAPE, SECOND_LINE, NEXT_PAGE = 0xFF, 0x0A, 0x09

type EndingItem = Glyph | Code


def ending(data: bytes) -> tuple[EndingItem, ...]:
    """The ending's items, its ``$FFFF`` end left out. The byte after a
    second-line control is a glyph, whatever it is, as the renderer draws
    it."""
    items: list[EndingItem] = []
    at = 0
    while at < len(data):
        byte = data[at]
        if byte != ESCAPE:
            items.append(Glyph(byte))
            at += 1
            continue
        if at + 1 >= len(data):
            raise TextError("a $FF at the end with no byte after it")
        control = data[at + 1]
        if control == ESCAPE:
            if at + 2 != len(data):
                raise TextError(f"{len(data) - at - 2} byte(s) follow the $FFFF end")
            return tuple(items)
        items.append(Code(control))
        at += 2
        if control == SECOND_LINE:
            if at >= len(data):
                raise TextError("a second line at the end, with no glyph")
            items.append(Glyph(data[at]))
            at += 1
    raise TextError("ending text with no $FFFF end")


def ending_bytes(items: Sequence[EndingItem]) -> bytes:
    """``items`` as the ending's bytes, ``$FFFF`` appended; a glyph ``$FF``
    only after a second-line control, where the renderer draws it."""
    out = bytearray()
    after_line = False
    for item in items:
        match item:
            case Glyph(code):
                if code == ESCAPE and not after_line:
                    raise TextError("glyph $FF is drawn only right after [line2]")
                out.append(code)
                after_line = False
            case Code(control):
                if after_line:
                    raise TextError("[line2] is followed by a glyph, not a control")
                if control == ESCAPE:
                    raise TextError("$FFFF is the end, not a control")
                out += bytes((ESCAPE, control))
                after_line = control == SECOND_LINE
    if after_line:
        raise TextError("[line2] at the end, with no glyph after it")
    return bytes(out) + bytes((ESCAPE, ESCAPE))


def ending_rows(items: Sequence[EndingItem], names: Mapping[int, str]) -> list[str]:
    """The ending's rows: each run of glyphs a ``db`` row, each control a
    ``dw`` row of its own, ``$FFFF`` last."""
    rows: list[str] = []
    run = bytearray()

    def close() -> None:
        if run:
            rows.append("\tdb " + ",".join(quoted(bytes(run), names)))
            run.clear()

    for item in items:
        if isinstance(item, Glyph):
            run.append(item.code)
        else:
            close()
            rows.append(f"\tdw ${item.byte:02X}{ESCAPE:02X}")
    close()
    rows.append("\tdw $FFFF")
    return rows


# -- the credits --------------------------------------------------------------------

#: ``$FF $00`` ends a page, ``$FF $01`` starts a line, a header word after.
CREDITS_ESCAPE, PAGE_END, NEW_LINE = 0xFF, 0x00, 0x01
#: The letter byte's bit that picks OBJ palette 7, which shows the font's
#: codes ``$80``-``$FF``.
HIGH_CODES = 0x10


def letter_byte(code: int) -> int:
    """The letter byte that shows font code ``code``: the OBJ tile
    ``FXCODE_09ECD8`` drew it at, eight glyphs a 64-pixel block, and bit 4
    for codes ``$80`` and up."""
    low = code & 0x7F
    tile = (low >> 3 & 7) * 32 + (low >> 6) * 8 + (low & 7)
    return tile | (HIGH_CODES if code & 0x80 else 0)


def letter_code(byte: int) -> int:
    """The font code letter byte ``byte`` shows (:func:`letter_byte`)."""
    tile = byte & ~HIGH_CODES & 0xFF
    code = (tile >> 3 & 1) * 64 + (tile >> 5) * 8 + (tile & 7)
    return code | (0x80 if byte & HIGH_CODES else 0)


#: The one code whose letter byte is the escape: no page can show it.
UNWRITABLE = 0xFF


@dataclass(frozen=True)
class Letter:
    """A letter: its font code, and how far it moves the next one."""

    code: int
    advance: int


@dataclass(frozen=True)
class CreditsLine:
    """A line of a page: where it starts, and its letters."""

    x: int
    y: int
    letters: tuple[Letter, ...]


def credits_page(data: bytes) -> tuple[CreditsLine, ...]:
    """A page's lines. Only ``$FF $00`` and ``$FF $01`` are read: no stock
    page moves down or on by a control, and the editor writes neither."""
    lines: list[CreditsLine] = []
    at = 0
    while True:
        if at + 2 > len(data):
            raise TextError("a credits page that ends inside a line header")
        x, y = data[at], data[at + 1]
        at += 2
        letters: list[Letter] = []
        while True:
            if at + 2 > len(data):
                raise TextError("a credits page with no $FF $00 end")
            byte, after = data[at], data[at + 1]
            at += 2
            if byte != CREDITS_ESCAPE:
                letters.append(Letter(letter_code(byte), after))
                continue
            if after not in (PAGE_END, NEW_LINE):
                raise TextError(f"credits control $FF ${after:02X} is not read here")
            break
        lines.append(CreditsLine(x, y, tuple(letters)))
        if after == PAGE_END:
            if at != len(data):
                raise TextError(f"{len(data) - at} byte(s) follow the page's end")
            return tuple(lines)


def credits_bytes(lines: Sequence[CreditsLine]) -> bytes:
    """A page of ``lines`` as bytes."""
    if not lines:
        raise TextError("a credits page has a line at least")
    out = bytearray()
    for index, line in enumerate(lines):
        if index:
            out += bytes((CREDITS_ESCAPE, NEW_LINE))
        out += bytes((line.x, line.y))
        for letter in line.letters:
            if letter.code == UNWRITABLE:
                raise TextError("font code $FF cannot be a credits letter")
            out += bytes((letter_byte(letter.code), letter.advance))
    out += bytes((CREDITS_ESCAPE, PAGE_END))
    return bytes(out)


def credits_rows(lines: Sequence[CreditsLine]) -> list[str]:
    """A page's rows: its bytes as ``dw`` words, eight a row, as the source
    writes them."""
    data = credits_bytes(lines)
    words = [data[at] | data[at + 1] << 8 for at in range(0, len(data), 2)]
    return [
        "\tdw " + ",".join(f"${word:04X}" for word in words[at : at + 8])
        for at in range(0, len(words), 8)
    ]
