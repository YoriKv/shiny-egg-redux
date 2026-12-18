"""The text of the file select, the boot screens and the score rows, as rows
and bytes.

Three sets beside :mod:`yi_tools.scene_text`'s, each in the bank file whose
code reads it, read and written through the same seams
(:func:`asm_text.body`, :func:`asm_text.body_rewritten`):

- **The file select** (``Banks/Bank17.asm``): the opening text, the menu
  titles and the prompts, each a body code or a pointer table names, drawn
  by the GSU with the message font: :func:`menu_text`,
  :func:`menu_text_bytes`, :func:`menu_text_rows`.
- **The boot screens** (``Banks/Bank10.asm``): the PAL console screen's two
  pages and the controller-error screen, in the intro story's format
  (:func:`yi_tools.scene_text.intro`).
- **The score rows** (``Banks/Bank01.asm``): rows of tile offsets, each read
  for a fixed count of bytes (:data:`SCORE_ROWS`), written as ``db`` rows.

**The file select's and the boot screens' bodies sit in homes of fixed
size**, each closed in its bank by an end label and a ``%TEXT_FILL`` that
fills what the bodies leave, so the code after them stays where it is;
Expandable strings moves the bodies (:mod:`yi_tools.strings_layout`, which
names the homes by the labels here). ``docs/yi/text.md`` is the formats.
Standard library only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from yi_tools import asm_lex
from yi_tools.asm_text import TextError, quoted
from yi_tools.scene_text import Glyph

#: The bank files, within the game folder.
FILE_SELECT_BANK = PurePosixPath("Banks/Bank17.asm")
BOOT_BANK = PurePosixPath("Banks/Bank10.asm")
SCORE_BANK = PurePosixPath("Banks/Bank01.asm")

#: The file select's pointer tables, in :data:`FILE_SELECT_BANK`.
TITLE_POINTERS = "DATA_179AF0"
PROMPT_POINTERS = "DATA_179BB7"

#: The file select's bodies, in :data:`FILE_SELECT_BANK`: the opening text
#: and the first title and prompt, and the end label of no bytes closing
#: each home.
OPENING = "DATA_file_select_opening_text"
OPENING_END = "DATA_file_select_opening_end"
TITLES_FIRST = "DATA_179AF6"
TITLES_END = "DATA_file_select_titles_end"
PROMPTS_FIRST = "DATA_179BCF"
PROMPTS_END = "DATA_file_select_prompts_end"

#: The boot screens' bodies, in :data:`BOOT_BANK`, as the code names them,
#: and the end label closing each home.
PAL_CONSOLE = "DATA_pal_console_text"
PAL_CONSOLE_PAGE2 = "DATA_pal_console_text_page2"
PAL_CONSOLE_END = "DATA_pal_console_text_end"
CONTROLLER_ERROR = "DATA_controller_error_text"
CONTROLLER_ERROR_END = "DATA_controller_error_text_end"
BOOT_BODIES = (PAL_CONSOLE, PAL_CONSOLE_PAGE2, CONTROLLER_ERROR)


# -- the file select ----------------------------------------------------------------

#: ``$FF x y`` moves to column ``x`` and row ``y``; ``$FF $FF`` ends the
#: text; any other byte is a glyph. In a title, ``$FF`` and a byte of
#: :data:`TO_PROMPT` or more leaves for the prompt routine.
ESCAPE = 0xFF
TO_PROMPT = 0x80


@dataclass(frozen=True)
class Place:
    """``$FF x y``: the glyphs after it start at column ``x``, row ``y``."""

    x: int
    y: int


@dataclass(frozen=True)
class PromptStart:
    """``$FF $80`` in a title: ``FXCODE_09EB9E`` leaves for
    ``FXCODE_09EC41``'s start, which clears the prompt's rows and draws the
    rest as a prompt. Any byte of :data:`TO_PROMPT` or more does the same;
    this writes ``$80``."""


type MenuItem = Place | PromptStart | Glyph


def menu_text(data: bytes, title: bool = False) -> tuple[MenuItem, ...]:
    """A title's (``title``) or a prompt's items, its ``$FF $FF`` end left
    out: a title's ``$FF`` and a byte of :data:`TO_PROMPT` or more is a
    :class:`PromptStart`, after which it is read as a prompt."""
    items: list[MenuItem] = []
    at = 0
    while at < len(data):
        if data[at] != ESCAPE:
            items.append(Glyph(data[at]))
            at += 1
            continue
        if at + 1 >= len(data):
            raise TextError("a $FF at the end with no byte after it")
        if data[at + 1] == ESCAPE:
            if at + 2 != len(data):
                raise TextError(f"{len(data) - at - 2} byte(s) follow the $FF $FF end")
            return tuple(items)
        if title and data[at + 1] >= TO_PROMPT:
            items.append(PromptStart())
            title = False
            at += 2
            continue
        if at + 2 >= len(data):
            raise TextError("a $FF x at the end with no row after it")
        items.append(Place(data[at + 1], data[at + 2]))
        at += 3
    raise TextError("file select text with no $FF $FF end")


def menu_text_bytes(items: Sequence[MenuItem]) -> bytes:
    """``items`` as bytes, ``$FF $FF`` appended."""
    out = bytearray()
    for item in items:
        match item:
            case Glyph(code):
                if code == ESCAPE:
                    raise TextError("glyph $FF is the escape, not a glyph")
                out.append(code)
            case Place(x, y):
                if x == ESCAPE:
                    raise TextError("column 255 would end the text")
                out += bytes((ESCAPE, x, y))
            case PromptStart():
                out += bytes((ESCAPE, TO_PROMPT))
    return bytes(out) + bytes((ESCAPE, ESCAPE))


def menu_text_rows(items: Sequence[MenuItem], names: Mapping[int, str]) -> list[str]:
    """The rows of a title or a prompt: each place and each prompt start a
    row of its own, each run of glyphs a row, quoted where ``Main.txt``
    spells it, ``$FF,$FF`` last."""
    rows: list[str] = []
    run = bytearray()

    def close() -> None:
        if run:
            rows.append("\tdb " + ",".join(quoted(bytes(run), names)))
            run.clear()

    for item in items:
        if isinstance(item, Glyph):
            run.append(item.code)
            continue
        close()
        if isinstance(item, PromptStart):
            rows.append(f"\tdb ${ESCAPE:02X},${TO_PROMPT:02X}")
            continue
        rows.append(f"\tdb ${ESCAPE:02X},${item.x:02X},${item.y:02X}")
    close()
    rows.append(f"\tdb ${ESCAPE:02X},${ESCAPE:02X}")
    return rows


# -- the score rows -------------------------------------------------------------------


@dataclass(frozen=True)
class ScoreRow:
    """A row of tile offsets, read for a fixed count of bytes."""

    label: str
    #: What the editor calls it.
    title: str
    #: The bytes its readers read.
    length: int


SCORE_ROWS = (
    ScoreRow("DATA_score_strings", "Stage clear high score", 22),
    ScoreRow("DATA_stars_row_chars", "Stars", 24),
    ScoreRow("DATA_coins_row_chars", "Red coins", 24),
    ScoreRow("DATA_flowers_row_chars", "Flowers", 24),
    ScoreRow("DATA_total_points_row_chars", "Total points", 21),
    ScoreRow("DATA_high_score_row_chars", "Pause high score", 21),
)


def score_row_rows(data: bytes) -> list[str]:
    """A score row's ``db`` rows, sixteen bytes a row."""
    return asm_lex.db_rows(data)
