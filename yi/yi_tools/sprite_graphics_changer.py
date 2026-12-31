"""Sprite Graphics Changers: the graphics files each loads into the level's six
sprite slots, and its sprite palette (``YI/Features/SpriteGraphicsChanger.asm``,
``docs/yi/sprite-graphics-changer.md``).

:data:`TABLE_FILE` holds a row for each command sprite of :data:`IDS`, a
word a slot, a graphics file's number, then one for the sprite palette, each
possibly :data:`KEEP` or :data:`OWN`; a row of :data:`NO_CHANGER` is a command
sprite that is none. :func:`files` and :func:`palette` are a row's two parts.
:func:`in_force` says
which are changers beside a project's sprite patches. :func:`read` and
:func:`fragment` are the file as :data:`Rows`, :func:`data` as the image
holds it. :func:`check` refuses at build time what a build cannot carry.

They come with Custom sprites, whose :func:`yi_tools.custom_sprites.identify`
finds them in an image through :func:`located`;
:func:`rows_in` reads an image's rows. What they share with the Graphic/Palette
Changers is :mod:`yi_tools.changer_tables`'s.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from yi_tools.added_graphics import LZ16, AddedFile, added_length
from yi_tools.changer_tables import (
    KEEP,
    OWN,
    ChangerError,
    from_bytes,
    located_table,
    parse_table,
    patched_ids,
    spelled,
    to_bytes,
    write_table,
)
from yi_tools.features import CUSTOM_SPRITES
from yi_tools.patches import NEW_SPECIAL_SPRITE_IDS, SPRITE, Patch
from yi_tools.paths import GAME_FOLDER
from yi_tools.sites import LDA_LONG_X, Hook, Identified, Site, Step

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

#: The table file, relative to a source root, its label and its end's.
TABLE_FILE = PurePosixPath(GAME_FOLDER, "Tables/Sprites/SpriteGraphicsChangers.asm")
TABLE = "DATA_sprite_graphics_changers"
TABLE_END = "DATA_sprite_graphics_changers_end"

#: The command sprites with a row, and the one that is a changer until a
#: sprite patch has its ID.
IDS = NEW_SPECIAL_SPRITE_IDS
FIRST = IDS.start
#: The level's sprite slots, and the raw bytes of a file one takes.
SLOTS = 6
SLOT_LENGTH = 0x400
#: The index of a row's sprite palette, after its slots, and a row's words.
PALETTE = SLOTS
WORDS = SLOTS + 1
ROW_BYTES = WORDS * 2
TABLE_BYTES = len(IDS) * ROW_BYTES

#: The word that, in the whole row, is no changer.
NO_CHANGER = 0xFFFD
#: The numbers a file may have.
FILES = range(LZ16.last + 1)
#: The sprite palettes a level header's Sprite Palette may name.
PALETTES = range(16)

#: A changer's :data:`WORDS` words; ``None`` for a command sprite that is none.
type Row = tuple[int, ...] | None
#: A row for each of :data:`IDS`, in order.
type Rows = tuple[Row, ...]

#: A changer that changes nothing, and the source's own table.
NEW_ROW: Row = (KEEP,) * WORDS
STOCK: Rows = (NEW_ROW, *(None,) * (len(IDS) - 1))
#: No changer: what a build without Custom sprites has.
NO_ROWS: Rows = (None,) * len(IDS)


def files(row: tuple[int, ...]) -> tuple[int, ...]:
    """The words of a changer's six sprite slots."""
    return row[:SLOTS]


def palette(row: tuple[int, ...]) -> int:
    """The word of a changer's sprite palette."""
    return row[PALETTE]


def takes_length(length: int) -> bool:
    """Whether a slot may load a file of ``length`` raw bytes: past the end of
    a shorter one the game would read on."""
    return length >= SLOT_LENGTH


def checked(rows: Iterable[Row]) -> Rows:
    """``rows`` as a table; :class:`ChangerError`, by ID and slot,
    for one the game would not read as meant."""
    rows = tuple(rows)
    if len(rows) != len(IDS):
        raise ChangerError(
            f"{len(rows)} rows of {TABLE}; there is one for each of the "
            f"{len(IDS)} IDs {spelled(IDS[0])}-{spelled(IDS[-1])}"
        )
    if rows[0] is None:
        raise ChangerError(
            f"{spelled(FIRST)}'s row says it is no Sprite Graphics Changer, and "
            f"only a sprite patch makes it none"
        )
    for id, row in zip(IDS, rows, strict=True):
        if row is None:
            continue
        for slot, word in enumerate(files(row), 1):
            if word not in FILES and word not in (KEEP, OWN):
                raise ChangerError(
                    f"{spelled(id)}'s sprite slot {slot} is ${word:04X}, which is "
                    f"no graphics file"
                )
        if palette(row) not in PALETTES and palette(row) not in (KEEP, OWN):
            raise ChangerError(
                f"{spelled(id)}'s sprite palette is ${palette(row):04X}, which is "
                f"none of ${PALETTES[0]:X}-${PALETTES[-1]:X}"
            )
    return rows


def edited(rows: Rows) -> tuple[int, ...]:
    """The IDs whose row is not the source's: the clones, and :data:`FIRST`
    where it changes anything."""
    return tuple(
        id for id, row, stock in zip(IDS, rows, STOCK, strict=True) if row != stock
    )


def in_force(rows: Rows, patched: Iterable[int]) -> Rows:
    """``rows`` with those of the command sprites that are changers where
    sprite patches give the IDs ``patched`` code: :data:`FIRST`'s is none
    while a patch has the ID and the row changes nothing (:data:`NEW_ROW`).
    Every other row is as the table has it, and a build refuses a patch for its
    ID (:func:`check`)."""
    if rows[0] == NEW_ROW and FIRST in patched:
        return (None, *rows[1:])
    return rows


def takes_patch(rows: Rows, id: int) -> bool:
    """Whether a sprite patch may give command sprite ``id`` code."""
    return not is_changer(in_force(rows, (id,)), id)


def is_changer(rows: Rows, id: int) -> bool:
    """Whether command sprite ``id`` is a changer in ``rows``, which
    :func:`in_force` gave."""
    return id in IDS and rows[id - FIRST] is not None


def changers(rows: Rows) -> tuple[int, ...]:
    """The IDs that are changers in ``rows``, which :func:`in_force` gave."""
    return tuple(id for id in IDS if is_changer(rows, id))


# -- the table file -----------------------------------------------------------------

_HEADER = """\
; The graphics files and the sprite palette each Sprite Graphics Changer loads
; (docs/yi/sprite-graphics-changer.md): a row for each command sprite $1F5-$1FF, a
; word for each of the level's six sprite slots
; (!EXRAM_YI_Level_SpritesetFile1-6), then one for its sprite palette. A slot's is
; the number of an LZ16 file, $0000-$00FE; the palette's is a Sprite Palette of the
; level header's, $0000-$000F. $FFFF keeps what is there, $FFFE puts back the
; level's own, and a row of seven $FFFD is a command sprite that is no changer.
; $1F5's is never that: it is one until a sprite patch has its ID. Every row is
; always here, so a change moves no byte.
; Read with Custom sprites on; included by
; Features/SpriteGraphicsChanger.asm. yi_tools/sprite_graphics_changer.py reads and
; writes this file and refuses a line it would not write.

"""


def _words(rows: Rows) -> list[tuple[int, ...]]:
    return [row or (NO_CHANGER,) * WORDS for row in rows]


def _rows(found: Iterable[tuple[int, ...]]) -> Rows:
    return checked(None if row == (NO_CHANGER,) * WORDS else row for row in found)


def fragment(rows: Iterable[Row]) -> str:
    """The table file for ``rows``."""
    return write_table(_HEADER, TABLE, FIRST, _words(checked(rows)))


def parse(text: str, name: str = "the text") -> Rows:
    """The rows of a table file as :func:`fragment` writes it;
    :class:`ChangerError` by line for any other line."""
    found = parse_table(text, name, TABLE, FIRST, WORDS)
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
    return _rows(from_bytes(found, WORDS))


# -- the build ------------------------------------------------------------------------


def check(
    rows: Rows,
    features: Iterable[str],
    declared: Iterable[AddedFile],
    patches: Iterable[Patch],
) -> None:
    """Refuses, by ID, a changer a build with ``features`` cannot carry: a
    table that is not the source's own without Custom sprites; one (:func:`in_force`)
    whose ID a sprite patch of ``patches`` gives code; and one naming an added
    file that needs Expandable graphics, that ``declared`` does not hold, or
    that is shorter than a slot, whose stream would be read past its end."""
    features = tuple(features)
    if not CUSTOM_SPRITES.on(features):
        if ids := edited(rows):
            raise ChangerError(
                f"{', '.join(map(spelled, ids))}: a Sprite Graphics Changer that "
                f"changes anything, or a clone, is carried only by a build with "
                f"{CUSTOM_SPRITES.name} on"
            )
        return
    patches = tuple(patches)
    rows = in_force(rows, patched_ids(patches))
    for patch in patches:
        if patch.header.kind == SPRITE and is_changer(rows, patch.header.targets[0]):
            raise ChangerError(
                f"patch {patch.path.name} says @sprite "
                f"{spelled(patch.header.targets[0])}, which is a Sprite Graphics "
                f"Changer in this build"
            )
    declared = tuple(declared)
    for id in changers(rows):
        for slot, file in enumerate(files(rows[id - FIRST]), 1):
            if file not in FILES or file < LZ16.first:
                continue
            where = f"Sprite Graphics Changer {spelled(id)}'s sprite slot {slot}"
            length = added_length(where, file, LZ16, features, declared, ChangerError)
            if not takes_length(length):
                raise ChangerError(
                    f"{where} names {LZ16.file_name(file)}, {length:,} bytes; a "
                    f"sprite slot loads {SLOT_LENGTH:,}"
                )


# -- finding them in an image ---------------------------------------------------------

#: The hook: a ``JSL`` in place of ``JSL.l CODE_hdma_and_gradient_init``.
HOOK = Hook(Site("CODE_01B118", 0), 4)
KEEP_LOADED = "CODE_Changers_KeepLoaded"
#: ``CODE_Changers_KeepLoaded``'s bytes, and where in the block it starts
#: ``CODE_SpriteGraphicsChanger_Init``, which follows it, reads the table.
KEEP_LOADED_LENGTH = 79
TABLE_READ = Step(KEEP_LOADED, KEEP_LOADED_LENGTH + 11, LDA_LONG_X)
#: The most bytes of code from :data:`KEEP_LOADED` to the table, which ends the
#: block.
CODE_LIMIT = 0x400


def rows_in(rom: Rom, found: Identified) -> Rows:
    """The rows of an image that carries the changers, ``found`` its
    :func:`yi_tools.custom_sprites.identify`."""
    return from_data(rom.read(found.place(TABLE), TABLE_BYTES))


def located(rom: Rom) -> tuple[int, tuple[int, int]]:
    """The address of an image's table, and the range of the code and table
    :data:`HOOK` leads to; :class:`CannotLocate` for other code there."""
    return located_table(rom, HOOK, TABLE_READ, 0, CODE_LIMIT, TABLE_BYTES, from_data)
