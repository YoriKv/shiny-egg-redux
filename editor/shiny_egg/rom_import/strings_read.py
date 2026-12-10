"""The reading of the ROM import's Strings kind: the text Project > Strings
edits, out of any image.

**Found as the game finds it** (the sites below): bank ``$51``'s message
pointer table through ``CODE_show_message_box``'s ``LDA.l`` and the bank its
``LDA.w #`` hands the renderer, the continue prompt through
``CODE_gm3f_load_game_over``'s word and bank, the level-name table through
``CODE_render_stage_intro_level_name``'s word and bank, the intro story's
timeline through its two readers and its bodies' bank through
``CODE_0FCCF5``, the ending through ``CODE_0DF3A4``'s word and
``CODE_0DF4F7``'s bank, and the credits' page table through the WRAM copy
of bank ``$00``'s block that ``CODE_00CBB5`` reads, mapped back to the image
by the copy ``CODE_008062`` makes.

**Each entry is decoded as the game reads it**, to the end the game stops
at, within what the reader reaches: a message to a control word ``$61FF``
or above (written ``$FFFF``, the one the editor writes, since every one
ends it alike), a level name to ``$FD`` within its 64 bytes, an intro body
to ``$FF``, the ending to ``$FFFF``, a credits page to ``$FF $00``. Then it
must read back through the editor's own codec (:mod:`yi_tools.asm_text`,
:mod:`yi_tools.scene_text`) to its bytes, or the entry is unreadable, said
in the plan, and claims nothing.

**The content is what each slot shows**, never where: a message slot's
bytes (``None`` for a ``$0000`` slot), each level-name slot's, the intro
story's timeline as its bodies and page breaks, the ending's bytes, each
credits slot's page. Which slots share a body is not content: the game
shows the same either way. How that content lands on the project's bodies
is :mod:`shiny_egg.rom_import.strings`'.

**Homes**: bank ``$51``'s text block, from the message table to the end of
the level names' sentinel, and the three ``%TEXT_FILL`` homes, which a
build of this editor relocates; a stale or unread byte in them is not a
change of the image's that no kind imports.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from shiny_egg.rom_import.kind import Reading
from shiny_egg.stages import slot_label
from shiny_egg.strings import NAME_BYTES
from yi_tools import asm_text, scene_text, strings_layout
from yi_tools.asm_text import TextError
from yi_tools.foreign import CannotLocate, Range, Rom, Site
from yi_tools.level_data import SLOTS

# -- the sites -------------------------------------------------------------------

#: ``LDA.l DATA_message_box_text_ptrs,x`` and the ``LDA.w #`` of the bank
#: the renderer reads the bodies in.
MESSAGE_TABLE = Site("CODE_show_message_box", 0x1A)
MESSAGE_BANK = Site("CODE_show_message_box", 0x22, 2)
#: The continue prompt, which no slot shows: its word and bank.
PROMPT = Site(
    "CODE_gm3f_load_game_over", 0x2B, 2, Site("CODE_gm3f_load_game_over", 0x32, 2)
)
#: The level-name table, handed to the GSU as R10 and its bank as R0.
NAME_TABLE = Site(
    "CODE_render_stage_intro_level_name",
    0x17,
    2,
    Site("CODE_render_stage_intro_level_name", 0x11, 2),
)
#: The two ``LDA.w DATA_intro_story_timeline,x``, in their own bank, and
#: the bank the bodies are read in.
TIMELINE_READERS = (Site("CODE_0FCCF5", 0x03, 2), Site("CODE_0FCC83", 0x0B, 2))
INTRO_BANK = Site("CODE_0FCCF5", 0x10, 2)
#: The ending's word, stored as its first page's, and its bank.
ENDING_TEXT = Site("CODE_0DF3A4", 0x2E, 2, Site("CODE_0DF4F7", 0x01, 2))
#: ``LDA.l`` of the page table's WRAM copy, and the bank of the pages.
CREDITS_TABLE = Site("CODE_00CBB5", 0x1C)
CREDITS_BANK = Site("CODE_00CBB5", 0x22, 2)
#: The copy of bank ``$00``'s block to WRAM: its destination, its source
#: and its length. Read through, not claimed: the build writes no text
#: there.
COPY_TO = Site("CODE_008062", 0x0A, 2, Site("CODE_008062", 0x0F, 1))
COPY_FROM = Site("CODE_008062", 0x13, 2, Site("CODE_008062", 0x18, 1))
COPY_LENGTH = Site("CODE_008062", 0x1C, 2)

#: The sites whose operands the build writes.
CLAIMED_SITES = (
    MESSAGE_TABLE,
    MESSAGE_BANK,
    PROMPT,
    NAME_TABLE,
    *TIMELINE_READERS,
    INTRO_BANK,
    ENDING_TEXT,
    CREDITS_TABLE,
    CREDITS_BANK,
)

#: The entries of each table.
MESSAGE_SLOTS = 300
CREDITS_SLOTS = 35
#: The first message control word that ends a message (``CODE_09BA84``).
FIRST_END = 0x61
_TIMELINE_END = 0xFFFF
_TIMELINE_REACH = 0x400
_WIDE_BANKS = range(0x40, 0x60)


class _Unreadable(ValueError):
    """An entry that does not parse as the game reads it, or not back
    through the editor's codec."""


# -- the content -----------------------------------------------------------------

#: An entry: its bytes as the game reads them, or why it cannot be read.
type Entry = bytes | str


@dataclass(frozen=True)
class Strings:
    """What every slot of the text shows."""

    #: Each message slot's message, ``$FFFF`` included; ``None`` for a
    #: ``$0000`` slot.
    messages: tuple[Entry | None, ...]
    #: The continue prompt's message.
    prompt: Entry
    names: tuple[Entry, ...]
    #: The intro story's timeline: a body's bytes, ``None`` for a page break;
    #: or why it cannot be read.
    intro: tuple[Entry | None, ...] | str
    ending: Entry
    #: Each credits slot's page.
    credits: tuple[Entry, ...]


# -- decoding --------------------------------------------------------------------


def _message_length(data: bytes) -> int:
    """The bytes of the message ``data`` starts with, its end included: the
    renderer reads a glyph a byte and a control a word, a picture's 7 bytes
    after it, to a command of :data:`FIRST_END` or above."""
    at = 0
    while at < len(data):
        if data[at] != asm_text.CONTROL:
            at += 1
            continue
        if at + 2 > len(data):
            break
        command = data[at + 1]
        at += 2
        if command >= FIRST_END:
            return at
        if command == asm_text.PICTURE:
            at += asm_text.PICTURE_PARAMETERS
    raise _Unreadable("no end within what the renderer reaches")


def message_entry(data: bytes) -> tuple[bytes, int]:
    """The message ``data`` starts with, its end written ``$FFFF``, and the
    bytes it takes in the image."""
    length = _message_length(data)
    found = data[: length - 2] + bytes((asm_text.CONTROL, asm_text.END))
    _codec(found, asm_text.message, asm_text.message_bytes)
    return found, length


def _name_length(data: bytes) -> int:
    """``FXCODE_09E92F``'s reading: ``$FF x``, ``$FE y x`` and the glyph
    after each always drawn, to ``$FD``, within :data:`NAME_BYTES`."""
    data = data[:NAME_BYTES]
    if not data or data[0] != asm_text.FIRST_LINE:
        raise _Unreadable("it does not start with $FF")
    at = 3
    while at < len(data):
        code = data[at]
        if code == asm_text.NAME_END:
            return at + 1
        at += 4 if code == asm_text.NEXT_LINE else 1
    raise _Unreadable(f"no $FD within the {NAME_BYTES} bytes the renderer reaches")


def _intro_length(data: bytes) -> int:
    at = 0
    while at < len(data):
        byte = data[at]
        if byte == scene_text.INTRO_END:
            return at + 1
        at += 2 if byte in (scene_text.CLEAR, scene_text.ROW, scene_text.COLUMN) else 1
    raise _Unreadable("no $FF end within what the renderer reaches")


def _ending_length(data: bytes) -> int:
    at = 0
    while at + 1 < len(data):
        if data[at] != scene_text.ESCAPE:
            at += 1
            continue
        control = data[at + 1]
        if control == scene_text.ESCAPE:
            return at + 2
        at += 3 if control == scene_text.SECOND_LINE else 2
    raise _Unreadable("no $FFFF end within what the renderer reaches")


def _credits_length(data: bytes) -> int:
    """``CODE_00CBE2``'s reading: a header word, letter and advance pairs,
    ``$FF`` then ``$00`` the end, ``$01`` a header, ``$02`` a byte more."""
    at = 2
    while at + 1 < len(data):
        if data[at] != scene_text.CREDITS_ESCAPE:
            at += 2
            continue
        control = data[at + 1]
        at += 2
        if control == scene_text.PAGE_END:
            return at
        at += {scene_text.NEW_LINE: 2, 2: 1}.get(control, 0)
    raise _Unreadable("no $FF $00 end within the block copied to WRAM")


def _codec(data: bytes, decode, encode) -> None:
    """Refuse ``data`` unless the editor's codec reads it and writes it back
    to the same bytes."""
    try:
        same = encode(decode(data)) == data
    except TextError as error:
        raise _Unreadable(f"the editor does not write it: {error}") from None
    if not same:
        raise _Unreadable("the editor would write it back as other bytes")


def _within(rom: Rom, address: int) -> tuple[int, bytes]:
    """:meth:`Rom.stream` cut where a 64 KB bank wraps for the GSU."""
    at, data = rom.stream(address)
    if (address >> 16) & 0x7F in _WIDE_BANKS:
        data = data[: 0x10000 - (address & 0xFFFF)]
    return at, data


def _entry(rom: Rom, address: int, measure, decode, encode, claims: list[Range]):
    """The entry at bus ``address``: its bytes, or why it cannot be read."""
    try:
        at, data = _within(rom, address)
        length = measure(data)
        found = data[:length]
        _codec(found, decode, encode)
    except (_Unreadable, CannotLocate) as error:
        return str(error)
    claims.append((at, at + length))
    return found


def _message(rom: Rom, address: int, claims: list[Range]) -> Entry:
    try:
        at, data = _within(rom, address)
        found, length = message_entry(data)
    except (_Unreadable, CannotLocate) as error:
        return str(error)
    claims.append((at, at + length))
    return found


def _words(rom: Rom, address: int, count: int, claims: list[Range]) -> list[int]:
    data = rom.read(address, count * 2)
    at = rom.offset(address)
    claims.append((at, at + count * 2))
    return [int.from_bytes(data[i : i + 2], "little") for i in range(0, len(data), 2)]


def _bank(rom: Rom, site: Site) -> int:
    return rom.operand(site) & 0xFF


# -- reading and comparing ---------------------------------------------------------


def read(rom: Rom) -> Reading:
    """The text of ``rom`` and the ranges it read."""
    claims = [span for site in CLAIMED_SITES for span in rom.target_spans(site)]
    bank = _bank(rom, MESSAGE_BANK)
    messages = tuple(
        None if word == 0 else _message(rom, bank << 16 | word, claims)
        for word in _words(rom, rom.operand(MESSAGE_TABLE), MESSAGE_SLOTS, claims)
    )
    prompt = _message(rom, rom.target(PROMPT), claims)
    table = rom.target(NAME_TABLE)
    bank = table >> 16
    names = tuple(
        _entry(
            rom,
            bank << 16 | word,
            _name_length,
            asm_text.level_name,
            asm_text.level_name_bytes,
            claims,
        )
        for word in _words(rom, table, SLOTS, claims)
    )
    ending = _entry(
        rom,
        rom.target(ENDING_TEXT),
        _ending_length,
        scene_text.ending,
        scene_text.ending_bytes,
        claims,
    )
    content = Strings(
        messages, prompt, names, _intro(rom, claims), ending, _credits(rom, claims)
    )
    return Reading(content, tuple(claims), _homes(rom))


#: What the plan and :func:`compare` call the intro story as a whole.
INTRO_STORY = "Intro story"


def intro_subject(page: int, body: int) -> str:
    """What the plan and :func:`compare` call a body of the intro story,
    both counted from 1."""
    return f"{INTRO_STORY} page {page}, body {body}"


def intro_pages(timeline: Sequence[Entry | None]) -> list[list[Entry]]:
    """``timeline``'s bodies by page, a page break ending one; a break at
    its end opens none."""
    pages: list[list[Entry]] = [[]]
    for entry in timeline:
        if entry is None:
            pages.append([])
        else:
            pages[-1].append(entry)
    return pages if pages[-1] else pages[:-1]


def compare(
    theirs: Strings,
    stock: Strings,
    built: Strings,
    skipped: Collection[str] = (),
    unchecked: Collection[str] = (),
) -> tuple[str, ...]:
    """The entries of ``built`` that differ from what the import made the
    project hold, named as the plan names them: ``theirs``, the image's, or
    ``stock``'s where the image's could not be read or the plan names the
    entry in ``skipped``. One in ``unchecked``, a skipped slot showing
    another slot's text, is not compared."""
    lines: list[str] = []

    def differ(subject: str, one: object, base: object, other: object) -> None:
        if subject in unchecked:
            return
        wanted = base if isinstance(one, str) or subject in skipped else one
        if wanted != other:
            lines.append(f"{subject} differs")

    for slot, (one, base, other) in enumerate(
        zip(theirs.messages, stock.messages, built.messages, strict=True)
    ):
        differ(f"Message slot ${slot:03X}", one, base, other)
    differ("The continue prompt", theirs.prompt, stock.prompt, built.prompt)
    for slot, (one, base, other) in enumerate(
        zip(theirs.names, stock.names, built.names, strict=True)
    ):
        differ(f"Level name {slot_label(slot)}", one, base, other)
    # An intro story imported runs the cartridge's pages, as the plan
    # imports none that runs others.
    intro = theirs.intro
    if isinstance(intro, str) or INTRO_STORY in skipped:
        intro = stock.intro
    assert not isinstance(intro, str) and not isinstance(stock.intro, str)
    mine = intro_pages(intro)
    held = None if isinstance(built.intro, str) else intro_pages(built.intro)
    if held is None or [len(page) for page in mine] != [len(page) for page in held]:
        lines.append(f"{INTRO_STORY} differs")
    else:
        for number, (page, base_page, other_page) in enumerate(
            zip(mine, intro_pages(stock.intro), held, strict=True)
        ):
            for index, (one, base, other) in enumerate(
                zip(page, base_page, other_page, strict=True)
            ):
                differ(intro_subject(number + 1, index + 1), one, base, other)
    differ("Ending text", theirs.ending, stock.ending, built.ending)
    for slot, (one, base, other) in enumerate(
        zip(theirs.credits, stock.credits, built.credits, strict=True)
    ):
        differ(f"Credits slot {slot}", one, base, other)
    return tuple(lines)


def _intro(rom: Rom, claims: list[Range]) -> tuple[Entry | None, ...] | str:
    """The timeline its readers agree on, each body read in the bank
    ``CODE_0FCCF5`` gives the renderer."""
    rom.locate(((site, 0) for site in TIMELINE_READERS), "the intro story's timeline")
    table = rom.target(TIMELINE_READERS[0])
    try:
        at, data = rom.stream(table)
    except CannotLocate as error:
        return str(error)
    words = []
    for index in range(0, min(len(data), _TIMELINE_REACH) - 1, 2):
        word = int.from_bytes(data[index : index + 2], "little")
        if word == _TIMELINE_END:
            break
        words.append(word)
    else:
        return "its timeline has no $FFFF end"
    claims.append((at, at + 2 * len(words) + 2))
    bank = _bank(rom, INTRO_BANK)
    return tuple(
        None
        if word == 0
        else _entry(
            rom,
            bank << 16 | word,
            _intro_length,
            scene_text.intro,
            scene_text.intro_bytes,
            claims,
        )
        for word in words
    )


def _credits(rom: Rom, claims: list[Range]) -> tuple[Entry, ...]:
    """Each slot's page, read where the WRAM copy of bank ``$00``'s block
    has it in the image."""
    to = rom.target(COPY_TO)
    source = rom.target(COPY_FROM)
    length = rom.operand(COPY_LENGTH)

    def in_image(address: int) -> int:
        if not to <= address < to + length:
            raise CannotLocate(f"${address:06X} is outside the block copied to WRAM")
        return source + address - to

    table = in_image(rom.operand(CREDITS_TABLE))
    bank = _bank(rom, CREDITS_BANK)
    block_end = rom.offset(source) + length
    pages = []
    for word in _words(rom, table, CREDITS_SLOTS, claims):
        try:
            address = in_image(bank << 16 | word)
            at = rom.offset(address)
            data = rom.image[at:block_end]
            length_ = _credits_length(data)
            found = data[:length_]
            _codec(found, scene_text.credits_page, scene_text.credits_bytes)
        except (_Unreadable, CannotLocate) as error:
            pages.append(str(error))
            continue
        claims.append((at, at + length_))
        pages.append(found)
    return tuple(pages)


def _homes(rom: Rom) -> tuple[Range, ...]:
    """Bank ``$51``'s text block, from the message table to the end of the
    last level name, and the three homes, in the stock image."""
    stock = Rom.stock(rom.stock_image, rom.labels)
    start = stock.offset(stock.operand(MESSAGE_TABLE))
    table = stock.target(NAME_TABLE)
    bank = table >> 16
    reached: list[Range] = []
    for word in _words(stock, table, SLOTS, []):
        _entry(
            stock,
            bank << 16 | word,
            _name_length,
            asm_text.level_name,
            asm_text.level_name_bytes,
            reached,
        )
    homes = [(start, max(end for _, end in reached))]
    for home in strings_layout.HOMES:
        homes.append(
            (
                stock.stock_offset(home.first),
                stock.stock_offset(f"TEXT_FILL_{home.name}_end"),
            )
        )
    return tuple(homes)
