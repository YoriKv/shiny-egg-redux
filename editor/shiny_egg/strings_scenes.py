"""The intro story, the ending and the credits as a person edits them: the
markup of each, the problems an edit is refused for, and its preview.

The bytes are :mod:`yi_tools.scene_text`'s; the font, the glyph tokens and
the drawing are :mod:`shiny_egg.strings_font`'s, as all three draw with the
message font. :mod:`shiny_egg.strings_kinds` puts them in the
window. ``docs/editor/strings.md`` is the design, ``docs/yi/text.md`` the
formats. Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence

from shiny_egg.raster import Raster
from shiny_egg.strings_font import (
    GLYPH_ROWS,
    HEX_CONTROL,
    LINE_GAP,
    PAPER,
    RULE,
    Codec,
    Font,
    MarkupError,
    bits,
    fill,
    pieces,
)
from yi_tools.scene_text import (
    BIG,
    CLEAR,
    COLUMN,
    INTRO_END,
    NEXT_PAGE,
    ROW,
    SECOND_LINE,
    Code,
    CreditsLine,
    EndingItem,
    Glyph,
    IntroItem,
    Letter,
)

_NUMBERS = re.compile(r"(\w+)((?: +\d+)*)")


def token_numbers(name: str, word: str, count: int, number: int) -> list[int] | None:
    """The ``count`` numbers of ``[word n ...]``, ``None`` for another token."""
    found = _NUMBERS.fullmatch(name)
    if found is None or found[1].lower() != word:
        return None
    values = [int(value) for value in found[2].split()]
    if len(values) != count or any(value > 0xFF for value in values):
        raise MarkupError(
            f"line {number}: [{word}] takes {count} number(s), each 0 to 255"
        )
    return values


# -- the intro story ------------------------------------------------------------

#: Each intro control's token: ``[clear n]``, ``[row n]``, ``[column n]``,
#: ``[big]``.
INTRO_WORDS = {CLEAR: "clear", ROW: "row", COLUMN: "column"}
BIG_WORD = "big"
#: The intro's lines: four, eight rows of the buffer apart, each 256 pixels
#: as two 128-pixel bands the screen shows side by side.
INTRO_LINES = 4
INTRO_LINE_ROWS = 8
INTRO_BAND = 128
INTRO_WIDTH = 2 * INTRO_BAND
#: How far apart the screen shows two lines: a line's eight rows of the
#: buffer are 24 of the screen, where its glyphs show their 12 rows.
INTRO_LINE_PITCH = 24
#: The column after which a glyph's advance moves the next to the next band.
INTRO_WRAP = 0x7F
#: The bytes the intro reads as its controls, not glyphs.
INTRO_CODES = frozenset({CLEAR, ROW, COLUMN, BIG, INTRO_END})


def intro_runs(items: Sequence[IntroItem]) -> list[list[int]]:
    """The body's runs of glyphs, each a line of text it draws."""
    runs: list[list[int]] = [[]]
    for item in items:
        if isinstance(item, Glyph):
            runs[-1].append(item.code)
        elif runs[-1]:
            runs.append([])
    return [run for run in runs if run]


def intro_markup(items: Sequence[IntroItem], codec: Codec) -> str:
    """An intro body as markup: a line of the field for each run of text and
    the controls before it, the controls after the last on a line of their
    own. :func:`parse_intro` runs the lines on as one."""
    lines: list[str] = []
    line: list[str] = []
    run: list[int] = []
    for item in items:
        if isinstance(item, Glyph):
            run.append(item.code)
            continue
        if run:
            line.append(codec.spell(run))
            lines.append("".join(line))
            line, run = [], []
        if item.byte == BIG:
            line.append(f"[{BIG_WORD}]")
        else:
            line.append(f"[{INTRO_WORDS[item.byte]} {item.parameter}]")
    line.append(codec.spell(run))
    lines.append("".join(line))
    return "\n".join(one for one in lines if one)


def parse_intro(text: str, font: Font) -> tuple[IntroItem, ...]:
    """The intro body ``text`` spells; its lines run on as one."""
    items: list[IntroItem] = []
    for number, line in enumerate(text.split("\n"), 1):
        for kind, piece in pieces(line, number):
            if kind == "text":
                codes = font.codec.encode(
                    piece, number, INTRO_CODES, "a control of the intro, not a glyph"
                )
                items += [Glyph(code) for code in codes]
                continue
            if piece.lower() == BIG_WORD:
                items.append(Code(BIG))
                continue
            if (glyphs := font.codec.glyphs_named(piece)) is not None:
                items += [Glyph(code) for code in glyphs]
                continue
            for byte, word in INTRO_WORDS.items():
                if (values := token_numbers(piece, word, 1, number)) is not None:
                    items.append(Code(byte, values[0]))
                    break
            else:
                raise MarkupError(f"line {number}: [{piece}] is not a token")
    return tuple(items)


def _intro_glyphs(
    items: Sequence[IntroItem], font: Font
) -> Iterator[tuple[int, int, int, bool, int]]:
    """Each glyph the body draws: its code, the pixel of the line it starts
    at, its row, whether it is big, and how many bands it has wrapped."""
    x = row = 0
    band = 0
    big = False
    for item in items:
        match item:
            case Code(byte, parameter) if byte == ROW:
                row = parameter
            case Code(byte, parameter) if byte == COLUMN:
                x, band = parameter, 0
            case Code(byte) if byte == BIG:
                big = True
            case Glyph(code):
                yield code, band * INTRO_BAND + x, row, big, band
                x += font.widths[code] * (2 if big else 1)
                if x >= INTRO_WRAP:
                    x &= INTRO_WRAP
                    band += 1


def intro_problems(items: Sequence[IntroItem], font: Font) -> list[str]:
    """Why the game would not draw the intro body ``items`` as written."""
    problems = []
    for item in items:
        if not isinstance(item, Code) or item.parameter is None:
            continue
        if item.byte == CLEAR and item.parameter >= INTRO_LINES:
            problems.append(f"[clear {item.parameter}]: the lines are 0 to 3")
        if item.byte == COLUMN and item.parameter >= INTRO_BAND:
            problems.append(f"[column {item.parameter}]: the columns are 0 to 127")
        if item.byte == ROW and item.parameter % INTRO_LINE_ROWS:
            problems.append(
                f"[row {item.parameter}]: a line starts at row 0, 8, 16 or 24"
            )
    for code, _x, row, big, band in _intro_glyphs(items, font):
        tall = INTRO_LINE_ROWS * (2 if big else 1)
        if band > 1:
            problems.append(
                f"The text runs past the line's {INTRO_WIDTH} pixels "
                f"(at {font.codec.character(code)!r})"
            )
            break
        if row + tall > INTRO_LINES * INTRO_LINE_ROWS:
            problems.append(f"[row {row}] puts the glyphs below the four lines")
            break
    return problems


def intro_picture(items: Sequence[IntroItem], font: Font) -> Raster:
    """The four lines as the screen shows them, :data:`INTRO_LINE_PITCH`
    apart and 256 pixels wide, the body's glyphs at their columns: a big
    glyph twice the size, from its line down."""
    height = INTRO_LINES * INTRO_LINE_PITCH
    raster = Raster.blank(INTRO_WIDTH, height)
    fill(raster, 0, 0, INTRO_WIDTH, height, PAPER)
    for code, x, row, big, _band in _intro_glyphs(items, font):
        scale = 2 if big else 1
        top = row // INTRO_LINE_ROWS * INTRO_LINE_PITCH
        bits(raster, font.glyph(code), x, top, scale, scale)
    return raster


# -- the ending ------------------------------------------------------------------

LINE2_WORD = "line2"
PAGE_WORD = "page"
#: A line of the ending: 192 pixels, the second starting where the first's
#: room ends.
ENDING_LINE = 192


def ending_markup(items: Sequence[EndingItem], codec: Codec) -> str:
    """The ending as markup: ``[line2]`` on a line of its own before the
    second line, ``[page]`` after a page."""
    pieces: list[str] = []
    run: list[int] = []
    for item in items:
        if isinstance(item, Glyph):
            run.append(item.code)
            continue
        pieces.append(codec.spell(run))
        run = []
        if item.byte == SECOND_LINE:
            pieces.append(f"\n[{LINE2_WORD}]")
        elif item.byte == NEXT_PAGE:
            pieces.append(f"[{PAGE_WORD}]\n")
        else:
            pieces.append(f"[${item.byte:02X}FF]\n")
    pieces.append(codec.spell(run))
    return "".join(pieces).strip("\n")


def parse_ending(text: str, font: Font) -> tuple[EndingItem, ...]:
    """The ending ``text`` spells. The field's line breaks are only layout:
    ``[line2]`` and ``[page]`` place the text."""
    items: list[EndingItem] = []
    for number, line in enumerate(text.split("\n"), 1):
        for kind, piece in pieces(line, number):
            if kind == "text":
                items += [Glyph(code) for code in font.codec.encode(piece, number)]
            elif piece.lower() == LINE2_WORD:
                items.append(Code(SECOND_LINE))
            elif piece.lower() == PAGE_WORD:
                items.append(Code(NEXT_PAGE))
            elif hexed := HEX_CONTROL.fullmatch(piece):
                items.append(Code(int(hexed[1], 16)))
            elif (glyphs := font.codec.glyphs_named(piece)) is not None:
                items += [Glyph(code) for code in glyphs]
            else:
                raise MarkupError(f"line {number}: [{piece}] is not a token")
    return tuple(items)


def ending_pages(items: Sequence[EndingItem]) -> list[list[list[int]]]:
    """Each page's lines, each a list of glyph codes."""
    pages: list[list[list[int]]] = [[[]]]
    for item in items:
        if isinstance(item, Glyph):
            pages[-1][-1].append(item.code)
        elif item.byte == SECOND_LINE:
            pages[-1].append([])
        else:
            pages.append([[]])
    if pages[-1] == [[]]:
        pages.pop()
    return pages


def ending_problems(items: Sequence[EndingItem], font: Font) -> list[str]:
    """Why the game would not draw the ending as written."""
    problems = []
    for page_number, page in enumerate(ending_pages(items), 1):
        if len(page) > 2:
            problems.append(f"Page {page_number} has {len(page)} lines: a page has 2")
        for line_number, line in enumerate(page, 1):
            width = sum(font.widths[code] for code in line)
            if width > ENDING_LINE:
                problems.append(
                    f"Page {page_number} line {line_number} is {width} pixels: "
                    f"a line has {ENDING_LINE}"
                )
    return problems


def ending_picture(items: Sequence[EndingItem], font: Font) -> Raster:
    """Each page's two lines, a rule between pages."""
    pages = ending_pages(items)
    page_height = 2 * GLYPH_ROWS + 3 * LINE_GAP
    height = max(len(pages), 1) * page_height
    raster = Raster.blank(ENDING_LINE, height)
    fill(raster, 0, 0, ENDING_LINE, height, PAPER)
    for index, page in enumerate(pages):
        top = index * page_height
        if index:
            fill(raster, 0, top, ENDING_LINE, 1, RULE)
        for line_index, line in enumerate(page[:2]):
            x = 0
            for code in line:
                bits(
                    raster,
                    font.glyph(code),
                    x,
                    top + LINE_GAP + line_index * (GLYPH_ROWS + LINE_GAP),
                )
                x += font.widths[code]
    return raster


# -- the credits ------------------------------------------------------------------

#: What a space between two letters adds to the first's advance: the gap
#: the stock pages put between words.
CREDITS_SPACE = 8
#: The x a line without ``[at x y]`` is centered on, and how far below the
#: line before it goes.
CREDITS_CENTRE = 128
CREDITS_LINE_STEP = 16
#: A letter's sprites: 8 pixels wide, two tiles down; the glyph sits 4 rows
#: into them (``FXCODE_09ECD8``).
LETTER_WIDTH = 8
LETTER_ROWS = 16
LETTER_TOP = 4
SCREEN_WIDTH = 256
#: The letters a page may have: two sprites each, and the loop that draws a
#: page fills the 128 entries of the OAM buffer it clears (``CODE_00CBB5``).
CREDITS_LETTERS = 64
AT_WORD = "at"
#: ``[gap n]``: n pixels of blank after the letter before it.
GAP_WORD = "gap"


def _extra(letter: Letter, font: Font) -> int:
    return letter.advance - font.widths[letter.code]


def credits_markup(lines: Sequence[CreditsLine], font: Font) -> str:
    """A page as markup: a line of the field a line of the page, each
    ``[at x y]`` first; after a letter whose advance is past its width, a
    space for the stock word gap and ``[gap n]`` for any other."""
    out = []
    for line in lines:
        pieces = [f"[{AT_WORD} {line.x} {line.y}]"]
        run: list[int] = []
        for letter in line.letters:
            run.append(letter.code)
            extra = _extra(letter, font)
            if not extra:
                continue
            pieces.append(font.codec.spell(run))
            run = []
            if extra == CREDITS_SPACE:
                pieces.append(" ")
            else:
                pieces.append(f"[{GAP_WORD} {extra}]")
        pieces.append(font.codec.spell(run))
        out.append("".join(pieces))
    return "\n".join(out)


def _gap(extras: list[int], extra: int, number: int) -> None:
    """``extra`` pixels more after the last letter of ``extras``'."""
    if not extras:
        raise MarkupError(
            f"line {number}: a gap before the first letter; move the line with "
            f"[{AT_WORD} x y]"
        )
    extras[-1] += extra


def parse_credits(text: str, font: Font) -> tuple[CreditsLine, ...]:
    """The page ``text`` spells. Each letter advances by its width, a space
    after it adding :data:`CREDITS_SPACE` and ``[gap n]`` ``n``; a line with no
    ``[at x y]`` is centered on :data:`CREDITS_CENTRE`,
    :data:`CREDITS_LINE_STEP` below the line before."""
    lines: list[CreditsLine] = []
    for number, line in enumerate(text.split("\n"), 1):
        at: list[int] | None = None
        codes: list[int] = []
        extras: list[int] = []
        for kind, piece in pieces(line, number):
            if kind == "text":
                # A space is a gap, so the table's text is read between them.
                for word in re.split("( )", piece):
                    if word == " ":
                        _gap(extras, CREDITS_SPACE, number)
                    elif word:
                        found = font.codec.encode(word, number)
                        codes += found
                        extras += [0] * len(found)
                continue
            if (values := token_numbers(piece, AT_WORD, 2, number)) is not None:
                if codes or at is not None:
                    raise MarkupError(f"line {number}: [{AT_WORD} x y] must come first")
                at = values
            elif (gap := token_numbers(piece, GAP_WORD, 1, number)) is not None:
                if gap[0] == 0:
                    raise MarkupError(f"line {number}: [{GAP_WORD} 0] adds no space")
                _gap(extras, gap[0], number)
            elif (glyphs := font.codec.glyphs_named(piece)) is not None:
                codes += glyphs
                extras += [0] * len(glyphs)
            else:
                raise MarkupError(f"line {number}: [{piece}] is not a token")
        letters = []
        for code, extra in zip(codes, extras, strict=True):
            advance = font.widths[code] + extra
            if not 0 <= advance <= 0xFF:
                raise MarkupError(
                    f"line {number}: an advance of {advance} pixels, past 255"
                )
            letters.append(Letter(code, advance))
        if at is None:
            if not lines:
                raise MarkupError(
                    f"line {number}: the first line needs [{AT_WORD} x y]"
                )
            span = _span(letters, font)
            at = [max(CREDITS_CENTRE - span // 2, 0), lines[-1].y + CREDITS_LINE_STEP]
        lines.append(CreditsLine(at[0], at[1], tuple(letters)))
    return tuple(lines)


def _span(letters: Sequence[Letter], font: Font) -> int:
    if not letters:
        return 0
    return (
        sum(letter.advance for letter in letters[:-1]) + font.widths[letters[-1].code]
    )


def _letters(line: CreditsLine) -> Iterator[tuple[int, int]]:
    """Each letter's code and x, before the game's 8-bit wrap."""
    x = line.x
    for letter in line.letters:
        yield letter.code, x
        x += letter.advance


def credits_problems(lines: Sequence[CreditsLine], font: Font) -> list[str]:
    """Why the game would not draw the page as written."""
    problems = []
    count = sum(len(line.letters) for line in lines)
    if count > CREDITS_LETTERS:
        problems.append(
            f"The page has {count} letters: the game draws {CREDITS_LETTERS}"
        )
    for number, line in enumerate(lines, 1):
        for code, x in _letters(line):
            if code == 0xFF:
                problems.append(f"Line {number}: glyph $FF cannot be a credits letter")
            if x + LETTER_WIDTH > SCREEN_WIDTH:
                problems.append(
                    f"Line {number} runs past the screen's right edge at "
                    f"{font.codec.character(code)!r}"
                )
                break
    return problems


def credits_picture(lines: Sequence[CreditsLine], font: Font) -> Raster:
    """The page's letters at their places on the screen."""
    height = max((line.y for line in lines), default=0) + LETTER_ROWS + LINE_GAP
    raster = Raster.blank(SCREEN_WIDTH, height)
    fill(raster, 0, 0, SCREEN_WIDTH, height, PAPER)
    for line in lines:
        for code, x in _letters(line):
            bits(raster, font.glyph(code), x % SCREEN_WIDTH, line.y + LETTER_TOP)
    return raster
