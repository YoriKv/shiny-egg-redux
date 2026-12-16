"""Project > Strings: the text of bank ``$51`` as a person edits it.

**The document is the text of** ``YI/SuperFX/Banks/Bank51.asm`` as the
workspace reads it, read and written through :mod:`yi_tools.asm_text`: an
edit rewrites one body's rows or one pointer's ``dw`` row and nothing else,
staged and recorded as one step on the workspace's history (:func:`apply`).

- **The catalogue** (:func:`read_text`): every message body with the slots
  that show it, the 300 message slots, and every level-name slot a stage
  plays.
- **The markup** (:func:`markup`, :func:`parse_markup`): a message as lines
  of text and ``[token]`` s, a line of the field a line of the window.
- **What the game draws** (:func:`message_lines`, :func:`message_picture`,
  :func:`name_picture`) with the font and widths the source holds, and the
  **problems** an edit is refused for.
- **The budgets** are :mod:`shiny_egg.strings_budget`'s.

``docs/editor/strings.md`` is the design; the game's formats are
``docs/yi/superfx.md`` §3.17 and §3.18. Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.level_budget import TEXT_BANK_FILE, TEXT_DOCUMENT
from shiny_egg.project import STRINGS_TABLE
from shiny_egg.project_history import record_files
from shiny_egg.raster import BYTES_PER_PIXEL, Raster
from shiny_egg.stages import FONT_TABLE, slot_label
from shiny_egg.strings_font import (
    GLYPH_ROWS,
    GLYPHS,
    HEX_CONTROL,
    HEX_GLYPH,
    LINE_GAP,
    LINES_GROUP,
    OTHERS_GROUP,
    PAPER,
    PICTURES,
    RULE,
    TOKEN,
    WIDTHS_FILE,
    Codec,
    Font,
    MarkupError,
    Token,
    bits,
    fill,
)
from shiny_egg.workspace import Workspace
from yi_tools import asm_lex, asm_text
from yi_tools.asm_text import (
    LINE_COMMANDS,
    Control,
    Glyph,
    Item,
    NameLine,
    Picture,
    TextError,
)
from yi_tools.level_data import SLOTS_PER_WORLD

#: The file the text is edited in, and the bank file that places it and its
#: tail.
DOCUMENT = TEXT_DOCUMENT
BANK = TEXT_BANK_FILE
#: What the window reads, besides the document: the font and the
#: project's character table.
SOURCES = (FONT_TABLE, WIDTHS_FILE, GLYPHS, PICTURES, STRINGS_TABLE)

#: The column the message renderer wraps at: after a glyph that ends there or
#: past it, the next goes to the next row (``CODE_09B534``'s ``$82``).
WRAP_COLUMN = 0x82
#: The level name's area: eight 16 x 16 sprites across, two down
#: (``CODE_render_stage_intro_level_name``'s OAM rows).
NAME_WIDTH = 128
NAME_HEIGHT = 32
#: The screen shows the second row of sprites this much lower than the
#: area has it: the rows' OAM y are ``$38`` and ``$50`` (``$0D1B``).
NAME_SPRITE_ROWS = 16
NAME_ROW_GAP = 8
#: The bytes of a name the renderer can reach: its offset is six bits.
NAME_BYTES = 64
#: The row a further line of a name may start at and still show a whole glyph.
NAME_LAST_ROW = NAME_HEIGHT - GLYPH_ROWS
#: The width the pictures bitmap is stored at.
PICTURES_WIDTH = 128

#: The slot a "none" message is, and the body of it.
EMPTY = "DATA_message_box_empty"


# -- the markup -----------------------------------------------------------------


#: The control words with a name (``docs/yi/superfx.md`` §3.18); any other
#: is ``[$XXFF]``.
CONTROL_TOKENS: tuple[Token, ...] = tuple(
    Token(name, command=command, label=label, group=group)
    for name, command, label, group in (
        ("row1", 0x05, "Line 1 of the window", LINES_GROUP),
        ("row2", 0x06, "Line 2 of the window", LINES_GROUP),
        ("row3", 0x07, "Line 3 of the window", LINES_GROUP),
        ("row4", 0x08, "Line 4 of the window", LINES_GROUP),
        ("line", 0x0E, "Start a new line below the window, to scroll in", LINES_GROUP),
        ("next", 0x09, "The next line of the window", LINES_GROUP),
        ("wait", 0x0A, "Wait for a button, with a sound when pressed", LINES_GROUP),
        ("pause", 0x0F, "Wait for a button", LINES_GROUP),
        ("scroll", 0x12, "Scroll the window up 2 pixels", LINES_GROUP),
        ("scroll1", 0x11, "Scroll the window up 1 pixel", LINES_GROUP),
        ("scroll3", 0x13, "Scroll the window up 3 pixels", LINES_GROUP),
        ("scroll4", 0x14, "Scroll the window up 4 pixels", LINES_GROUP),
        ("hscroll", 0x10, "Move the window's lines up one line", LINES_GROUP),
        ("clear", 0x00, "Clear the window", LINES_GROUP),
        ("clear1", 0x01, "Clear line 1", LINES_GROUP),
        ("clear2", 0x02, "Clear line 2", LINES_GROUP),
        ("clear3", 0x03, "Clear line 3", LINES_GROUP),
        ("clear4", 0x04, "Clear line 4", LINES_GROUP),
        ("font0", 0x30, "Glyphs at normal size", OTHERS_GROUP),
        ("font1", 0x31, "Glyphs twice as wide and tall", OTHERS_GROUP),
        ("font2", 0x32, "Glyphs three times as wide and tall", OTHERS_GROUP),
        ("font3", 0x33, "Glyphs four times as wide and tall", OTHERS_GROUP),
        ("fonty0", 0x34, "Glyphs at normal height", OTHERS_GROUP),
        ("fonty1", 0x35, "Glyphs twice as tall", OTHERS_GROUP),
        ("fonty2", 0x36, "Glyphs three times as tall", OTHERS_GROUP),
        ("fonty3", 0x37, "Glyphs four times as tall", OTHERS_GROUP),
        ("fontx0", 0x38, "Glyphs at normal width", OTHERS_GROUP),
        ("fontx1", 0x39, "Glyphs twice as wide", OTHERS_GROUP),
        ("fontx2", 0x3A, "Glyphs three times as wide", OTHERS_GROUP),
        ("fontx3", 0x3B, "Glyphs four times as wide", OTHERS_GROUP),
        ("lives100", 0x3D, "The lives' hundreds digit, or a space", OTHERS_GROUP),
        ("lives10", 0x3E, "The lives' tens digit, or a space", OTHERS_GROUP),
        ("lives1", 0x3F, "The lives' units digit", OTHERS_GROUP),
        ("prompt", 0x50, "Two answers on line 4; wait for one", OTHERS_GROUP),
        ("prompt2", 0x51, "Two answers on lines 2 and 3; wait for one", OTHERS_GROUP),
        (
            "promptab",
            0x52,
            "Like prompt, and switch the egg-throw controls on Yes",
            OTHERS_GROUP,
        ),
    )
)
#: Control ``$60``'s token: ``[picture XX XX XX XX XX XX XX]``.
PICTURE_TOKEN = Token(
    "picture",
    command=asm_text.PICTURE,
    label="A picture: source x, y (two bytes), width, height, x, y",
    group=OTHERS_GROUP,
)
#: The tokens a message has besides the character table's glyph tokens.
CONTROLS = (*CONTROL_TOKENS, PICTURE_TOKEN)
_BY_NAME = {token.name.lower(): token for token in CONTROLS}
_BY_COMMAND = {token.command: token for token in CONTROL_TOKENS}
#: The waits: a message stops there for a button.
WAITS = frozenset({0x0A, 0x0F, 0x50, 0x51, 0x52})

_REPEAT = re.compile(r"(.+?)\*(\d+)")


def _default_line(last: int | None) -> int:
    """The line command a field line is when it names none, after the line
    command ``last``: rows 1 to 4 in turn, then new lines below."""
    if last is None:
        return 0x05
    if 0x05 <= last < 0x08:
        return last + 1
    return 0x0E


def _item_text(item: Control | Picture) -> str:
    match item:
        case Control(command):
            token = _BY_COMMAND.get(command)
            return f"[{token.name}]" if token else f"[${command:02X}FF]"
        case Picture(parameters):
            return f"[picture {' '.join(f'{byte:02X}' for byte in parameters)}]"
    raise TypeError(item)


def _spelled(items: Sequence[Item], codec: Codec) -> str:
    """``items`` as markup on one line: each run of glyphs as ``codec``
    spells it, a run of one control word as ``[name*N]``."""
    pieces: list[str] = []
    at = 0
    while at < len(items):
        item = items[at]
        if isinstance(item, Picture):
            pieces.append(_item_text(item))
            at += 1
            continue
        end = at + 1
        while end < len(items) and (
            (isinstance(item, Glyph) and isinstance(items[end], Glyph))
            or items[end] == item
        ):
            end += 1
        if isinstance(item, Glyph):
            pieces.append(codec.spell([one.code for one in items[at:end]]))
        else:
            text = _item_text(item)
            pieces.append(text if end == at + 1 else f"{text[:-1]}*{end - at}]")
        at = end
    return "".join(pieces)


def markup(items: Sequence[Item], codec: Codec) -> str:
    """``items`` as a person types them: a line of text for each line the
    message starts, its line control left out where it is the one a line in
    that place takes (rows 1 to 4, then new lines), written first where it is
    not. What comes before the first line control is written before it, on
    the first line. :func:`parse_markup` reads it back to ``items``."""
    if not items:
        return ""
    starts = [
        at
        for at, item in enumerate(items)
        if isinstance(item, Control) and item.command in LINE_COMMANDS
    ]
    if not starts:
        raise TextError("a message that starts no line cannot be written as markup")
    lines: list[str] = []
    last: int | None = None
    for index, at in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(items)
        command = items[at].command
        prefix = _spelled(items[:at], codec) if index == 0 else ""
        explicit = bool(prefix) or command != _default_line(last)
        line = prefix + (_item_text(items[at]) if explicit else "")
        lines.append(line + _spelled(items[at + 1 : end], codec))
        last = command
    if lines == [""]:
        lines = [_item_text(items[starts[0]])]
    return "\n".join(lines)


def _token(name: str, codec: Codec) -> list[Item]:
    """The items a token's text between its brackets spells."""
    words = name.split()
    if not words:
        raise MarkupError("[] is empty")
    if words[0].lower() == PICTURE_TOKEN.name:
        if len(words) != 1 + asm_text.PICTURE_PARAMETERS or not all(
            re.fullmatch(r"[0-9A-Fa-f]{2}", word) for word in words[1:]
        ):
            raise MarkupError(
                f"[{name}]: a picture takes {asm_text.PICTURE_PARAMETERS} bytes, "
                f"each two hex digits"
            )
        return [Picture(bytes(int(word, 16) for word in words[1:]))]
    if len(words) != 1:
        raise MarkupError(f"[{name}] is not a token")
    if repeat := _REPEAT.fullmatch(name):
        count = int(repeat[2])
        if count < 1:
            raise MarkupError(f"[{name}]: a repeat count must be 1 or more")
        return _token(repeat[1], codec) * count
    if hexed := HEX_CONTROL.fullmatch(name):
        command = int(hexed[1], 16)
        if command in (asm_text.END, asm_text.PICTURE):
            raise MarkupError(f"[{name}]: ${command:02X} is not a plain control")
        return [Control(command)]
    if hexed := HEX_GLYPH.fullmatch(name):
        code = int(hexed[1], 16)
        if code == asm_text.CONTROL:
            raise MarkupError(f"[{name}]: $FF starts a control word")
        return [Glyph(code)]
    if (glyphs := codec.glyphs_named(name)) is not None:
        return [Glyph(code) for code in glyphs]
    token = _BY_NAME.get(name.lower())
    if token is None:
        raise MarkupError(f"[{name}] is not a token")
    return [Control(token.command)]


def _line_items(
    line: str, codec: Codec, number: int, reserved: frozenset[int] = frozenset()
) -> list[Item]:
    items: list[Item] = []
    at = 0
    for found in TOKEN.finditer(line):
        items += _characters(line[at : found.start()], codec, number, reserved)
        items += _token(found[1], codec)
        at = found.end()
    items += _characters(line[at:], codec, number, reserved)
    return items


def _characters(
    text: str, codec: Codec, number: int, reserved: frozenset[int]
) -> list[Item]:
    """The glyphs of ``text``; ``reserved`` is what a level name keeps for
    its codes, empty for a message."""
    for bracket in "[]":
        if bracket in text:
            raise MarkupError(f"line {number}: an unmatched {bracket}")
    codes = codec.encode(text, number, reserved, "a level name's code, not a glyph")
    return [Glyph(code) for code in codes]


#: The bytes a level name reads as its codes, not glyphs.
NAME_CODES = frozenset({asm_text.FIRST_LINE, asm_text.NEXT_LINE, asm_text.NAME_END})


def name_glyphs(text: str, codec: Codec, number: int) -> bytes:
    """The glyphs a level name's line ``number`` of ``text`` spells:
    characters and glyph tokens, no controls."""
    glyphs = bytearray()
    for item in _line_items(text, codec, number, NAME_CODES):
        if not isinstance(item, Glyph):
            raise MarkupError(f"line {number}: a level name can hold only glyphs")
        glyphs.append(item.code)
    return bytes(glyphs)


def _is_line(item: Item) -> bool:
    return isinstance(item, Control) and item.command in LINE_COMMANDS


def parse_markup(text: str, codec: Codec) -> tuple[Item, ...]:
    """The message ``text`` spells, its characters through ``codec``: each
    line of it starts with the line control it names first, or, naming none
    anywhere, the one a line in its place takes (:func:`markup`)."""
    if not text:
        return ()
    items: list[Item] = []
    last: int | None = None
    for number, line in enumerate(text.split("\n"), 1):
        found = _line_items(line, codec, number)
        if not any(_is_line(item) for item in found):
            found.insert(0, Control(_default_line(last)))
        items += found
        for item in found:
            if _is_line(item):
                last = item.command
    return tuple(items)


# -- what the game draws ------------------------------------------------------------


@dataclass(frozen=True)
class Line:
    """One line the message draws: its glyphs, each with its horizontal and
    vertical scale, or the picture it draws; whether it waits for a button
    after it."""

    glyphs: tuple[tuple[int, int, int], ...] = ()
    picture: Picture | None = None
    waits: bool = False
    #: The window's row 1 to 4 a line starts at with ``[row1]``-``[row4]``;
    #: 0 for any other line.
    row: int = 0


#: ``[row1]``-``[row4]``.
FIRST_ROW = 0x05
ROW_COMMANDS = range(FIRST_ROW, FIRST_ROW + 4)
#: How far apart the window's rows are, and where a picture goes: its top
#: is its y less :data:`PICTURE_RAISE` below the top of row 1's glyphs
#: (``CODE_09B9F4`` adds 15 to the y).
ROW_PITCH = 16
PICTURE_RAISE = 4


def message_lines(items: Sequence[Item]) -> list[Line]:
    """The lines ``items`` draws, top to bottom in the order they come: a
    line at each line control and each picture."""
    lines: list[Line] = []
    glyphs: list[tuple[int, int, int]] = []
    waits = False
    started = False
    row = 0
    across = down = 1

    def close() -> None:
        nonlocal glyphs, waits, row
        if started:
            lines.append(Line(tuple(glyphs), None, waits, row))
        glyphs, waits, row = [], False, 0

    for item in items:
        match item:
            case Control(command) if command in LINE_COMMANDS:
                close()
                started = True
                row = command - FIRST_ROW + 1 if command in ROW_COMMANDS else 0
            case Control(command) if 0x30 <= command <= 0x3B:
                size = (command - 0x30) % 4 + 1
                if command < 0x38:
                    down = size
                if command < 0x34 or command >= 0x38:
                    across = size
            case Control(command) if command in WAITS:
                waits = True
            case Picture():
                close()
                lines.append(Line((), item, False))
                started = False
            case Glyph(code):
                started = True
                glyphs.append((code, across, down))
    close()
    return lines


def line_width(line: Line, font: Font) -> int:
    """The pixels ``line``'s glyphs advance across."""
    return sum(font.widths[code] * across for code, across, _down in line.glyphs)


def overruns(line: Line, font: Font) -> bool:
    """Whether a glyph of ``line`` would go to the next row: one after a
    glyph that reaches :data:`WRAP_COLUMN`."""
    return (
        sum(font.widths[code] * across for code, across, _ in line.glyphs[:-1])
        >= WRAP_COLUMN
    )


def message_problems(items: Sequence[Item], font: Font) -> list[str]:
    """Why the game would not draw ``items`` as written."""
    problems = []
    for number, line in enumerate(message_lines(items), 1):
        if overruns(line, font):
            problems.append(
                f"Line {number} is {line_width(line, font)} pixels: past "
                f"{WRAP_COLUMN}, the game moves the rest to the next row"
            )
    return problems


def name_advances(line: NameLine, font: Font) -> list[int]:
    """How far each glyph of a level-name line moves the next. In USA V1.0
    ``FXCODE_09E92F`` keeps the line's control byte as the first glyph's
    code for its advance, so the first glyph advances by the width of
    ``$FF`` (the first line) or ``$FE`` (a further one)."""
    control = asm_text.FIRST_LINE if line.row is None else asm_text.NEXT_LINE
    return [
        font.widths[control if index == 0 else code]
        for index, code in enumerate(line.glyphs)
    ]


def name_problems(lines: Sequence[NameLine], font: Font) -> list[str]:
    """Why the game would not draw a level name of ``lines`` whole."""
    problems = []
    size = len(asm_text.level_name_bytes(lines))
    if size > NAME_BYTES:
        problems.append(f"The name is {size} bytes: the game reads only {NAME_BYTES}")
    for number, line in enumerate(lines, 1):
        if not line.glyphs:
            problems.append(f"Line {number} is empty: a line needs a character")
        end = line.column + sum(name_advances(line, font))
        if end > NAME_WIDTH:
            problems.append(
                f"Line {number} ends at pixel {end}, past the name's "
                f"{NAME_WIDTH}-pixel width"
            )
        if (line.row or 0) > NAME_LAST_ROW:
            problems.append(
                f"Line {number} starts at row {line.row}: past {NAME_LAST_ROW}, "
                f"its glyphs fall outside the name's {NAME_HEIGHT} rows"
            )
    return problems


#: How wide a message's preview is: the wrap column, and room for the last
#: glyph of a line, which may end past it.
PREVIEW_WIDTH = WRAP_COLUMN + 16


def _picture_rows(picture: Picture, font: Font) -> list[bytes]:
    """The rows of the picture's source rectangle, a byte per eight pixels."""
    x, low, high, width, height = picture.parameters[:5]
    stride = PICTURES_WIDTH // 8
    first = (low | high << 8) * stride + x // 8
    span = (width + 7) // 8
    return [
        font.pictures[first + row * stride : first + row * stride + span]
        for row in range(height)
    ]


def _message_layout(lines: Sequence[Line], heights: Sequence[int]) -> list[int]:
    """Each line's top in a message's preview, and the preview's height
    last: lines :data:`LINE_GAP` apart, a picture at its own y in the window
    (``CODE_09B9F4``), over the rows rather than as a line of its own."""
    tops = []
    y = window = LINE_GAP
    bottom = 0
    for line, tall in zip(lines, heights, strict=True):
        if line.row:
            window = y - (line.row - 1) * ROW_PITCH
        if line.picture is not None:
            top = window + line.picture.parameters[6] - PICTURE_RAISE
            tops.append(top)
            y = max(y, top + tall + LINE_GAP)
        else:
            tops.append(y)
            y += tall + LINE_GAP
        bottom = max(bottom, tops[-1] + tall + LINE_GAP)
    return [*tops, max(y, bottom, GLYPH_ROWS)]


def message_picture(items: Sequence[Item], font: Font) -> Raster:
    """The lines ``items`` draws, top to bottom, :data:`PREVIEW_WIDTH`
    wide and 16 pixels apart as the window has them, a picture where the
    window puts it, a rule in the gap under a line the message waits
    after."""
    lines = message_lines(items)
    heights = [
        line.picture.parameters[4]
        if line.picture
        else GLYPH_ROWS * max((down for *_, down in line.glyphs), default=1)
        for line in lines
    ]
    *tops, height = _message_layout(lines, heights)
    raster = Raster.blank(PREVIEW_WIDTH, height)
    fill(raster, 0, 0, raster.width, raster.height, PAPER)
    for line, tall, top in zip(lines, heights, tops, strict=True):
        if line.picture is not None:
            for row, data in enumerate(_picture_rows(line.picture, font)):
                for at, byte in enumerate(data):
                    bits(
                        raster,
                        bytes((byte,)),
                        line.picture.parameters[5] + 8 * at,
                        top + row,
                    )
            continue
        x = 0
        for code, across, down in line.glyphs:
            bits(
                raster,
                font.glyph(code),
                x,
                top + tall - GLYPH_ROWS * down,
                across,
                down,
            )
            x += font.widths[code] * across
        if line.waits:
            fill(raster, 0, top + tall + LINE_GAP // 2 - 1, raster.width, 1, RULE)
    return raster


def name_picture(lines: Sequence[NameLine], font: Font) -> Raster:
    """A level name as the screen shows it: laid out in the
    :data:`NAME_WIDTH` by :data:`NAME_HEIGHT` area, the first line at the
    top, each further line at its row and each at its column, and the area's
    second row of sprites :data:`NAME_ROW_GAP` lower."""
    area = Raster.blank(NAME_WIDTH, NAME_HEIGHT)
    for line in lines:
        x = line.column
        for code, advance in zip(line.glyphs, name_advances(line, font), strict=True):
            bits(area, font.glyph(code), x, line.row or 0)
            x += advance
    raster = Raster.blank(NAME_WIDTH, NAME_HEIGHT + NAME_ROW_GAP)
    fill(raster, 0, 0, raster.width, raster.height, PAPER)
    row_bytes = NAME_WIDTH * BYTES_PER_PIXEL
    for row in range(NAME_HEIGHT):
        shown = row + (NAME_ROW_GAP if row >= NAME_SPRITE_ROWS else 0)
        for column in range(NAME_WIDTH):
            at = row * row_bytes + column * BYTES_PER_PIXEL
            if area.pixels[at + 3]:
                fill(raster, column, shown, 1, 1, area.pixels[at : at + 4])
    return raster


# -- the catalogue -----------------------------------------------------------------

_ADDRESS_LABEL = re.compile(r"DATA_[0-9A-F]{6}")
_LABEL_LINE = re.compile(r"^([A-Za-z_]\w*):", re.M)


def _group(text: str, at: int) -> list[str]:
    """The labels of the run of label lines starting at ``at``."""
    labels = []
    for line in text[at:].split("\n"):
        found = asm_lex.label(asm_lex.code(line))
        if found is None:
            break
        labels.append(found)
    return labels


def title(labels: Sequence[str]) -> str:
    """A body's labels as a person reads them: its named label in words,
    else its label."""
    named = next(
        (label for label in labels if not _ADDRESS_LABEL.fullmatch(label)), None
    )
    if named is None:
        return labels[0]
    words = re.sub(r"^DATA_(msg_)?", "", named).replace("_", " ")
    return words[:1].upper() + words[1:]


@dataclass(frozen=True)
class Message:
    """One message body."""

    labels: tuple[str, ...]
    items: tuple[Item, ...]
    #: Its bytes, ``$FFFF`` included.
    size: int
    #: The message slots that show it.
    slots: tuple[int, ...]

    @property
    def label(self) -> str:
        """The label it is edited by."""
        return self.labels[0]

    @property
    def title(self) -> str:
        return title(self.labels)


@dataclass(frozen=True)
class Name:
    """One level-name slot a stage plays, and its body."""

    slot: int
    label: str
    lines: tuple[NameLine, ...]
    #: The other slots that point at the same body.
    shared: tuple[int, ...] = ()

    @property
    def world(self) -> int:
        return self.slot // SLOTS_PER_WORLD + 1

    @property
    def place(self) -> str:
        return slot_label(self.slot)


@dataclass(frozen=True)
class Text:
    """The document as read."""

    messages: tuple[Message, ...]
    #: Each message slot's body label; ``None`` for ``$0000``.
    slots: tuple[str | None, ...]
    names: tuple[Name, ...]
    #: The text block's bytes.
    size: int

    def message(self, label: str) -> Message:
        """The message any of whose labels is ``label``."""
        return next(one for one in self.messages if label in one.labels)

    def shows(self, slot: int) -> Message | None:
        """What slot ``slot`` shows; ``None`` for none."""
        target = self.slots[slot]
        if target is None or target == EMPTY:
            return None
        return self.message(target)


def read_text(text: str, table: Mapping[str, int]) -> Text:
    """The catalogue of ``text``, the document, its strings read through
    ``table``."""
    slots = tuple(
        entry.target for entry in asm_text.pointers(text, asm_text.MESSAGE_POINTERS)
    )
    names = asm_text.pointers(text, asm_text.NAME_POINTERS)
    # The bodies are every run of labels from the table's end to the names'.
    bodies: list[asm_text.Body] = []
    at = asm_text.pointers(text, asm_text.MESSAGE_POINTERS)[-1].end
    while (found := _LABEL_LINE.search(text, at)) is not None:
        if asm_text.NAME_POINTERS in _group(text, found.start()):
            break
        body = asm_text.body(text, found[1], table)
        bodies.append(body)
        at = body.end
    messages = []
    for body in bodies:
        if EMPTY in body.labels:
            continue
        messages.append(
            Message(
                body.labels,
                asm_text.message(body.data),
                len(body.data),
                tuple(at for at, target in enumerate(slots) if target in body.labels),
            )
        )
    by_target: dict[str, list[int]] = {}
    for slot, entry in enumerate(names):
        if entry.target is None:
            raise TextError(f"{asm_text.TEXT_FILE}: level-name slot {slot} is $0000")
        by_target.setdefault(entry.target, []).append(slot)
    named = []
    for slot, entry in enumerate(names):
        body = asm_text.body(text, entry.target, table)
        if asm_text.NAME_SENTINEL in body.labels:
            continue
        named.append(
            Name(
                slot,
                entry.target,
                asm_text.level_name(body.data),
                tuple(other for other in by_target[entry.target] if other != slot),
            )
        )
    return Text(tuple(messages), slots, tuple(named), asm_text.block_size(text))


def first_line(items: Sequence[Item], codec: Codec) -> str:
    """The text of the first line ``items`` draws, glyphs it cannot spell
    as plain text left out."""
    lines = message_lines(items)
    if not lines:
        return ""
    return codec.plain([code for code, *_ in lines[0].glyphs]).strip()


def plain_lines(items: Sequence[Item], codec: Codec) -> list[str]:
    """The text of each line ``items`` draws, its glyphs as the markup
    spells them, its controls left out; a picture's line is empty."""
    return [
        codec.spell([code for code, *_ in line.glyphs]).strip()
        for line in message_lines(items)
    ]


# -- edits ------------------------------------------------------------------


def apply(
    workspace: Workspace, text: str, label: str, document: Path = DOCUMENT
) -> bool:
    """Make ``document``, bank ``$51``'s unless named, ``text`` as one undo
    step called ``label``; none, and ``False``, when it already is."""
    before = workspace.read_file(document)
    after = text.encode("utf-8")
    if after == before:
        return False
    workspace.put(document, after)
    record_files(workspace, {document: before}, label)
    return True


def rewritten(text: str, body: asm_text.Body, data: bytes, rows: list[str]) -> str:
    """``text`` with ``body``'s rows made ``rows``, which write ``data``;
    ``text`` itself when ``body`` already holds ``data``, so a field left as
    it was shown records nothing, whatever rows the source writes it in."""
    if data == body.data:
        return text
    return asm_text.body_rewritten(text, body, rows)


def with_message(text: str, label: str, items: Sequence[Item], font: Font) -> str:
    """``text`` with the body ``label`` heads made ``items``."""
    body = asm_text.body(text, label, font.table)
    return rewritten(
        text,
        body,
        asm_text.message_bytes(items),
        asm_text.message_rows(items, font.names),
    )


def with_name(text: str, label: str, lines: Sequence[NameLine], font: Font) -> str:
    """``text`` with the level name ``label`` heads made ``lines``."""
    body = asm_text.body(text, label, font.table)
    return rewritten(
        text,
        body,
        asm_text.level_name_bytes(lines),
        asm_text.level_name_rows(lines, font.names),
    )


def with_slot(text: str, slot: int, label: str | None) -> str:
    """``text`` with message slot ``slot`` showing the body ``label``, the
    empty message for ``None``."""
    return asm_text.pointer_rewritten(
        text, asm_text.MESSAGE_POINTERS, slot, label or EMPTY
    )
