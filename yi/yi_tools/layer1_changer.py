"""Graphic/Palette Changers, command sprites ``$1BA``-``$1C9``: the graphics
files each loads into Layer 1's three slots, and its palette
(``YI/Features/Layer1Changer.asm``, ``docs/yi/layer1-changer.md``).

:data:`TABLE_FILE` holds a row for each of :data:`IDS`. As a person edits it a
:data:`Row` is :data:`WORDS` words, an LZ2 file a slot then the palette, each
possibly :data:`KEEP` or :data:`OWN`; :func:`files` and :func:`palette` are its
two parts. The file and the image hold one more, the BG1 tileset
(:func:`tileset`), which the writers derive and the readers check.
:data:`STOCK` is what the cartridge's load, and :func:`edited` says which IDs
have another row. :func:`in_force` says which are changers beside a project's
sprite patches. :func:`read` and :func:`fragment` are the file as :data:`Rows`,
:func:`data` and :func:`from_data` as the image holds it. :func:`check` refuses
at build time what a build cannot carry.

They come with Custom sprites, whose :func:`yi_tools.custom_sprites.identify`
finds them in an image through :func:`located`;
:func:`rows_in` reads an image's rows.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from yi_tools.added_graphics import LZ2, AddedFile, lz2_length
from yi_tools.changer_tables import (
    KEEP,
    OWN,
    ChangerError,
    from_bytes,
    located_table,
    parse_table,
    spelled,
    to_bytes,
    write_table,
)
from yi_tools.features import CUSTOM_SPRITES
from yi_tools.patches import SPRITE, Patch
from yi_tools.paths import GAME_FOLDER
from yi_tools.sites import LDA_LONG_X, Hook, Identified, Site, Step

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

#: The table file, relative to a source root, its label and its end's.
TABLE_FILE = PurePosixPath(GAME_FOLDER, "Tables/Sprites/Layer1Changers.asm")
TABLE = "DATA_layer1_changers"
TABLE_END = "DATA_layer1_changers_end"

#: The command sprites, one a row.
IDS = range(0x1BA, 0x1CA)
FIRST = IDS.start
#: Layer 1's slots, and the raw bytes of a file one takes.
SLOTS = 3
SLOT_LENGTH = 0x1000
#: The index of a row's palette, after its slots, and a row's words as edited.
PALETTE = SLOTS
WORDS = SLOTS + 1
#: A row's words in the file and the image, the derived tileset last.
STORED_WORDS = WORDS + 1
ROW_BYTES = STORED_WORDS * 2
TABLE_BYTES = len(IDS) * ROW_BYTES

#: The first stock number a level load takes for Mode 7's
#: (``CODE_decompress_lc_lz2``), up to the added files'.
FIRST_MODE7 = 0xB1
#: The numbers a file may have: the stock graphics files a level load sends to
#: a slot as they are, and the added LZ2 files.
FILES = frozenset((*range(FIRST_MODE7), *range(LZ2.first, LZ2.last + 1)))
#: The palettes a level header's BG1 Palette may name.
PALETTES = range(32)

#: ``DATA_bg1_tileset_files``: each BG1 tileset's three files.
TILESETS = (
    (0x00, 0x01, 0x40),
    (0x02, 0x03, 0x41),
    (0x08, 0x09, 0x44),
    (0x0A, 0x0B, 0x45),
    (0x04, 0x05, 0x42),
    (0x06, 0x07, 0x43),
    (0x0C, 0x0D, 0x46),
    (0x0E, 0x0F, 0x47),
    (0x30, 0x31, 0x40),
    (0x32, 0x33, 0x41),
    (0x38, 0x39, 0x46),
    (0x3A, 0x3B, 0x45),
    (0x34, 0x35, 0x42),
    (0x36, 0x37, 0x47),
    (0x3C, 0x3D, 0x46),
    (0x3E, 0x3F, 0x47),
)

#: A changer's :data:`WORDS` words; ``None`` only in :func:`in_force`'s
#: answer, for a command sprite a sprite patch has.
type Row = tuple[int, ...] | None
#: A row for each of :data:`IDS`, in order.
type Rows = tuple[Row, ...]

#: The source's own table, what the cartridge's load: the ID's index is its
#: tileset and its palette.
STOCK: Rows = tuple((*files, index) for index, files in enumerate(TILESETS))


def files(row: tuple[int, ...]) -> tuple[int, ...]:
    """The words of a changer's three Layer 1 slots."""
    return row[:SLOTS]


def palette(row: tuple[int, ...]) -> int:
    """The word of a changer's palette."""
    return row[PALETTE]


def takes_length(length: int) -> bool:
    """Whether a slot may load a file of ``length`` raw bytes."""
    return length == SLOT_LENGTH


def tileset(id: int, row: tuple[int, ...]) -> int:
    """The word the game writes to the header's BG1 Tileset, which sprites
    read: the tileset whose files ``row`` has, ``id``'s own if it is one,
    else the lowest; :data:`OWN` where all three are the level's own; else
    :data:`KEEP`."""
    held = files(row)
    if held == TILESETS[id - FIRST]:
        return id - FIRST
    if held in TILESETS:
        return TILESETS.index(held)
    return OWN if held == (OWN,) * SLOTS else KEEP


def checked(rows: Iterable[Row]) -> Rows:
    """``rows`` as a table; :class:`ChangerError`, by ID and slot,
    for one the game would not read as meant."""
    rows = tuple(rows)
    if len(rows) != len(IDS):
        raise ChangerError(
            f"{len(rows)} rows of {TABLE}; there is one for each of the "
            f"{len(IDS)} IDs {spelled(IDS[0])}-{spelled(IDS[-1])}"
        )
    for id, row in zip(IDS, rows, strict=True):
        for slot, word in enumerate(files(row), 1):
            if word not in FILES and word not in (KEEP, OWN):
                raise ChangerError(
                    f"{spelled(id)}'s Layer 1 slot {slot} is ${word:04X}, which is "
                    f"no graphics file it loads"
                )
        if palette(row) not in PALETTES and palette(row) not in (KEEP, OWN):
            raise ChangerError(
                f"{spelled(id)}'s palette is ${palette(row):04X}, which is none of "
                f"${PALETTES[0]:02X}-${PALETTES[-1]:02X}"
            )
    return rows


def is_edited(rows: Rows, id: int) -> bool:
    """Whether changer ``id``'s row is not the source's."""
    return rows[id - FIRST] != STOCK[id - FIRST]


def edited(rows: Rows) -> tuple[int, ...]:
    """The IDs whose row is not the source's."""
    return tuple(id for id in IDS if is_edited(rows, id))


def in_force(rows: Rows, patched: Iterable[int]) -> Rows:
    """``rows`` with those of the command sprites that are changers where
    sprite patches give the IDs ``patched`` code: an unedited one is none
    while a patch has its ID. An edited one stays, and a build refuses a patch
    for its ID (:func:`check`)."""
    patched = frozenset(patched)
    return tuple(
        None if id in patched and not is_edited(rows, id) else row
        for id, row in zip(IDS, rows, strict=True)
    )


def takes_patch(rows: Rows, id: int) -> bool:
    """Whether a sprite patch may give command sprite ``id`` code."""
    return not is_edited(rows, id)


# -- the table file -----------------------------------------------------------------

_HEADER = """\
; The graphics files and the palette each Graphic/Palette Changer loads
; (docs/yi/layer1-changer.md): a row for each command sprite $1BA-$1C9, a word for
; each of Layer 1's three slots, then one for its palette. A slot's is the number of
; an LZ2 file, $0000-$00B0 or an added one, $00BE-$00FE; the palette's is a BG1
; Palette of the level header's, $0000-$001F. $FFFF keeps what is there, $FFFE puts
; back the level's own. The last word is the BG1 Tileset of the header's that has
; the row's three files, which sprites read; it is derived from them, $FFFE where all
; are the level's own and $FFFF where no tileset has them. In the source's table
; row N has tileset N's files and palette N, as the cartridge's load. Every row is
; always here, so a change moves no byte.
; Read with Custom sprites on; included by
; Features/Layer1Changer.asm. yi_tools/layer1_changer.py reads and
; writes this file and refuses a line it would not write.

"""


def _words(rows: Rows) -> list[tuple[int, ...]]:
    return [(*row, tileset(id, row)) for id, row in zip(IDS, rows, strict=True)]


def _rows(found: Iterable[tuple[int, ...]]) -> Rows:
    """The rows of stored ``found``, their tilesets checked."""
    found = tuple(found)
    rows = checked(row[:WORDS] for row in found)
    for id, row, stored in zip(IDS, rows, found, strict=True):
        if stored[WORDS] != tileset(id, row):
            raise ChangerError(
                f"{spelled(id)}'s tileset is ${stored[WORDS]:04X}, where its files "
                f"give ${tileset(id, row):04X}"
            )
    return rows


def fragment(rows: Iterable[Row]) -> str:
    """The table file for ``rows``."""
    return write_table(_HEADER, TABLE, FIRST, _words(checked(rows)))


def parse(text: str, name: str = "the text") -> Rows:
    """The rows of a table file as :func:`fragment` writes it;
    :class:`ChangerError` by line for any other line."""
    found = parse_table(text, name, TABLE, FIRST, STORED_WORDS)
    try:
        return _rows(found)
    except ChangerError as error:
        raise ChangerError(f"{name}: {error}") from None


def read(src_dir: Path) -> Rows:
    """The rows of the source root ``src_dir``. The source ships the file, so
    a tree without it is refused by name."""
    path = src_dir / TABLE_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ChangerError(f"{path} is missing: the source ships it") from None
    return parse(text, str(path))


# -- the image's bytes ----------------------------------------------------------------


def data(rows: Iterable[Row]) -> bytes:
    """The table's :data:`TABLE_BYTES` bytes in an image."""
    return to_bytes(_words(checked(rows)))


def from_data(found: bytes) -> Rows:
    """The rows :data:`TABLE_BYTES` bytes of an image hold."""
    return _rows(from_bytes(found, STORED_WORDS))


# -- the build ------------------------------------------------------------------------


def check(
    rows: Rows,
    features: Iterable[str],
    declared: Iterable[AddedFile],
    patches: Iterable[Patch],
    stock_length: Callable[[int], int],
) -> None:
    """Refuses, by ID, an edited changer a build with ``features`` cannot
    carry: any without Custom sprites; one whose ID a sprite patch of
    ``patches`` gives code; and one naming an added file that needs Expandable
    graphics or that ``declared`` does not hold, or a file whose raw length
    (``stock_length`` for a stock number) is not :data:`SLOT_LENGTH`."""
    features = tuple(features)
    ids = edited(rows)
    if ids and not CUSTOM_SPRITES.on(features):
        raise ChangerError(
            f"{', '.join(map(spelled, ids))}: a Graphic/Palette Changer with files "
            f"or a palette of its own is carried only by a build with "
            f"{CUSTOM_SPRITES.name} on"
        )
    for patch in patches:
        if patch.header.kind == SPRITE and patch.header.targets[0] in ids:
            raise ChangerError(
                f"patch {patch.path.name} says @sprite "
                f"{spelled(patch.header.targets[0])}, a Graphic/Palette Changer "
                f"with files or a palette of its own in this build"
            )
    declared = tuple(declared)
    for id in ids:
        row = rows[id - FIRST]
        if files(row) in TILESETS:
            continue
        for slot, file in enumerate(files(row), 1):
            if file not in FILES:
                continue
            where = f"Graphic/Palette Changer {spelled(id)}'s Layer 1 slot {slot}"
            name, length = lz2_length(
                where, file, features, declared, stock_length, ChangerError
            )
            if not takes_length(length):
                raise ChangerError(
                    f"{where} names {name}, {length:,} bytes; a Layer 1 slot loads "
                    f"a file of {SLOT_LENGTH:,}"
                )


# -- finding them in an image ---------------------------------------------------------

#: The hook: a ``JSL`` in place of ``JSL.l CODE_load_level_gfx``.
HOOK = Hook(Site("CODE_01B0F8", 0), 4)
LOAD_GRAPHICS = "CODE_Layer1Changer_LoadGraphics"
#: Where in the block :data:`LOAD_GRAPHICS` starts ``CODE_Layer1Changer_Init``,
#: which follows it, reads a row's tileset, and how far before the table its
#: operand is: X there is the row's offset and a row more.
TABLE_READ = Step(LOAD_GRAPHICS, 28, LDA_LONG_X)
TABLE_READ_BEFORE = ROW_BYTES - 2 * WORDS
#: The most bytes of code from there to the table, which ends the block.
CODE_LIMIT = 0x500


def rows_in(rom: Rom, found: Identified) -> Rows:
    """The rows of an image that carries the changers, ``found`` its
    :func:`yi_tools.custom_sprites.identify`."""
    return from_data(rom.read(found.place(TABLE), TABLE_BYTES))


def located(rom: Rom) -> tuple[int, tuple[int, int]]:
    """The address of an image's table, and the range of the code and table
    :data:`HOOK` leads to; :class:`CannotLocate` for other code there."""
    return located_table(
        rom, HOOK, TABLE_READ, TABLE_READ_BEFORE, CODE_LIMIT, TABLE_BYTES, from_data
    )
