"""The file select's text and the score rows as a person edits them: the
markup of each, the problems an edit is refused for, and its preview. The
boot screens are the intro story's format, :mod:`shiny_egg.strings_scenes`'.

The bytes are :mod:`yi_tools.screen_text`'s; the file select draws with the
message font, so its markup is the character table's
(:mod:`shiny_egg.strings_font`). A score row is tile offsets, spelled by
:data:`SCORE_CHARACTERS`. :mod:`shiny_egg.strings_kinds` puts them in the
window. ``docs/editor/strings.md`` is the design, ``docs/yi/text.md`` the
formats. Qt-free.
"""

from __future__ import annotations

import string
from collections.abc import Iterator, Sequence

from shiny_egg.raster import Raster
from shiny_egg.strings_font import (
    GLYPH_ROWS,
    HEX_GLYPH,
    PAPER,
    RULE,
    Codec,
    Font,
    MarkupError,
    bits,
    fill,
    pieces,
)
from shiny_egg.strings_scenes import token_numbers
from yi_tools.scene_text import Glyph
from yi_tools.screen_text import ESCAPE, MenuItem, Place

# -- the file select ----------------------------------------------------------------

AT_WORD = "at"
#: The GSU's band a title or a prompt is drawn in: glyphs past it are not
#: shown.
MENU_WIDTH = 128
#: The rows each routine clears and draws in: a title's 16 from row 0
#: (``FXCODE_09EB9E``), a prompt's 48 from row 16 (``FXCODE_09EC41``).
TITLE_ROWS = (0, 16)
PROMPT_ROWS = (16, 48)


def menu_markup(items: Sequence[MenuItem], codec: Codec) -> str:
    """A title or a prompt as markup: each ``[at x y]`` starting a line of
    the field, the glyphs after it as the character table spells them."""
    lines: list[str] = []
    run: list[int] = []
    for item in items:
        if isinstance(item, Glyph):
            run.append(item.code)
            continue
        if lines:
            lines[-1] += codec.spell(run)
        elif run:
            lines.append(codec.spell(run))
        run = []
        lines.append(f"[{AT_WORD} {item.x} {item.y}]")
    if lines:
        lines[-1] += codec.spell(run)
    else:
        lines.append(codec.spell(run))
    return "\n".join(lines)


def parse_menu(text: str, font: Font) -> tuple[MenuItem, ...]:
    """The title or prompt ``text`` spells; its lines run on as one."""
    items: list[MenuItem] = []
    for number, line in enumerate(text.split("\n"), 1):
        for kind, piece in pieces(line, number):
            if kind == "text":
                codes = font.codec.encode(
                    piece, number, (ESCAPE,), "the escape, not a glyph"
                )
                items += [Glyph(code) for code in codes]
            elif (values := token_numbers(piece, AT_WORD, 2, number)) is not None:
                items.append(Place(*values))
            elif (glyphs := font.codec.glyphs_named(piece)) is not None:
                if ESCAPE in glyphs:
                    raise MarkupError(
                        f"line {number}: [{piece}] is $FF, the escape, not a glyph"
                    )
                items += [Glyph(code) for code in glyphs]
            else:
                raise MarkupError(f"line {number}: [{piece}] is not a token")
    return tuple(items)


def _menu_glyphs(
    items: Sequence[MenuItem], font: Font
) -> Iterator[tuple[int, int, int]]:
    """Each glyph's code, column and row."""
    x = y = 0
    for item in items:
        if isinstance(item, Place):
            x, y = item.x, item.y
            continue
        yield item.code, x, y
        x += font.widths[item.code]


def menu_problems(items: Sequence[MenuItem], font: Font, title: bool) -> list[str]:
    """Why the game would not draw the title (``title``) or prompt
    ``items`` as written."""
    if not items or not isinstance(items[0], Place):
        return [f"The text starts with [{AT_WORD} x y], where it is drawn"]
    top, rows = TITLE_ROWS if title else PROMPT_ROWS
    problems = []
    for item in items:
        if not isinstance(item, Place):
            continue
        if item.x >= MENU_WIDTH:
            problems.append(
                f"[{AT_WORD} {item.x} {item.y}]: the columns are 0 to {MENU_WIDTH - 1}"
            )
        if not top <= item.y <= top + rows - GLYPH_ROWS:
            problems.append(
                f"[{AT_WORD} {item.x} {item.y}]: a {'title' if title else 'prompt'}'s "
                f"rows are {top} to {top + rows - GLYPH_ROWS}"
            )
    for code, x, _y in _menu_glyphs(items, font):
        if x + font.widths[code] > MENU_WIDTH:
            problems.append(
                f"The text runs past column {MENU_WIDTH - 1} "
                f"(at {font.codec.character(code)!r})"
            )
            break
    return problems


def menu_picture(items: Sequence[MenuItem], font: Font, title: bool) -> Raster:
    """The rows the routine draws in, the glyphs at their places."""
    top, rows = TITLE_ROWS if title else PROMPT_ROWS
    raster = Raster.blank(MENU_WIDTH, rows)
    fill(raster, 0, 0, MENU_WIDTH, rows, PAPER)
    for code, x, y in _menu_glyphs(items, font):
        bits(raster, font.glyph(code), x, y - top)
    return raster


# -- the score rows -------------------------------------------------------------------

#: What a score row's offsets spell: a letter ``2 * (letter - 'A')``, a
#: digit ``$50 + 2 * digit``, the filler dot and the space.
SCORE_CHARACTERS = {
    **{letter: 2 * at for at, letter in enumerate(string.ascii_uppercase)},
    **{digit: 0x50 + 2 * at for at, digit in enumerate(string.digits)},
    ".": 0x36,
    " ": 0x4E,
}
_SCORE_TEXT = {byte: character for character, byte in SCORE_CHARACTERS.items()}
#: A tile of the preview: the row's tiles are 8 pixels wide, and a glyph of
#: the message font stands in for each.
SCORE_TILE = 8
SCORE_ROWS_HIGH = 16


def score_markup(data: bytes) -> str:
    """A score row as markup: its letters, digits, dots and spaces, any
    other offset ``[$XX]``."""
    return "".join(_SCORE_TEXT.get(byte, f"[${byte:02X}]") for byte in data)


def parse_score(text: str) -> bytes:
    """The score row ``text`` spells; a letter in either case. Its lines
    run on as one."""
    out = bytearray()
    for number, line in enumerate(text.split("\n"), 1):
        for kind, piece in pieces(line, number):
            if kind == "token":
                if not (hexed := HEX_GLYPH.fullmatch(piece)):
                    raise MarkupError(
                        f"line {number}: [{piece}] is not a token: a score row's "
                        f"other tiles are [$XX]"
                    )
                out.append(int(hexed[1], 16))
                continue
            missing = sorted(
                {one for one in piece.upper() if one not in SCORE_CHARACTERS}
            )
            if missing:
                raise MarkupError(
                    f"line {number}: a score row has no "
                    + ", ".join(repr(one) for one in missing)
                    + ": its text is A-Z, 0-9, '.' and ' ', the rest [$XX]"
                )
            out += bytes(SCORE_CHARACTERS[one] for one in piece.upper())
    return bytes(out)


def score_problems(data: bytes, length: int) -> list[str]:
    """Why the game would not draw the row ``data``, read for ``length``
    bytes, as written."""
    if len(data) == length:
        return []
    return [f"The row has {len(data)} tiles: the game draws {length}"]


def score_picture(data: bytes, font: Font) -> Raster:
    """The row a tile a character, each letter, digit and dot drawn in the
    message font and any other tile a gray block: the game's own tiles are
    the pause screen's graphics."""
    width = max(len(data), 1) * SCORE_TILE
    raster = Raster.blank(width, SCORE_ROWS_HIGH)
    fill(raster, 0, 0, width, SCORE_ROWS_HIGH, PAPER)
    top = (SCORE_ROWS_HIGH - GLYPH_ROWS) // 2
    for at, byte in enumerate(data):
        character = _SCORE_TEXT.get(byte)
        if character is None:
            fill(raster, at * SCORE_TILE + 1, top, SCORE_TILE - 2, GLYPH_ROWS, RULE)
        elif character != " ":
            bits(raster, font.glyph(font.table[character]), at * SCORE_TILE, top)
    return raster
