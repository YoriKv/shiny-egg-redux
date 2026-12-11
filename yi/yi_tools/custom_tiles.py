"""Custom tiles: Map16 pages and tiles the cartridge does not ship.

With Custom tiles on (:data:`yi_tools.features.CUSTOM_TILES`), a source tree
may declare Map16 pages :data:`FIRST_PAGE` to :data:`LAST_PAGE`, each with
the three bytes of its ``DATA_bg_type_table`` entry, its behaviour, and tiles
in them, each four tilemap words. They are declared in one file,
:data:`RECORDS`: the source's own holds none, and an editor project's overlay
replaces it at the same path. Both passes include it
(``YI/Features/CustomTiles.asm``): the SuperFX pass writes the pages'
collision entries after the stock 168, the main pass the tiles, a page after
another from its tile 0 to its highest, and the 256-entry page offset table,
in the bytes ``DATA_per_tileset_template_table`` leaves in bank ``$4C``.
``docs/yi/custom-tiles.md`` has the format and the layout.

A tile's identity is its cell word, ``page << 8 | tile``, and never moves
when another tile is added or deleted: numbers are explicit, and a hole in a
page, below its highest tile, draws as cell word ``$0000`` does
(:data:`HOLE_WORD`) and takes its bytes all the same.

:func:`fragment` writes the file and :func:`parse` reads it back, refusing by
line number any line :func:`fragment` would not write; :func:`read` is the
file as a source tree holds it, and :func:`checked` the refusals by name.
:func:`region` and :func:`bg_type_entries` are the bytes the build lays, so a
change of tiles or behaviours is a patch of fixed size over a built ROM.

Two standard objects place cell words: :data:`DIRECT_TILE`, one word over a
rectangle, and :data:`TILE_PATTERN`, a pattern of words tiled over it, whose
bytes after the sizes :func:`pack_pattern` writes and :func:`unpack_pattern`
reads.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from yi_tools.level_data import PROPERTIES_READER, pattern_words
from yi_tools.paths import DEFAULTS, GAME_FOLDER
from yi_tools.sites import CannotLocate, Holding, Identified, Site, agreed

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

#: The pages a custom page may be: past ``$A7``, the last page with a stock
#: collision entry (it has no tiles, and stays as it is), up to ``$FF``.
FIRST_PAGE = 0xA8
LAST_PAGE = 0xFF
PAGES = range(FIRST_PAGE, LAST_PAGE + 1)
#: The tiles a page may hold: a cell word's low byte.
TILES = range(0x100)

#: The pages ``DATA_4C32A4`` has an offset for, ``$00``-``$A6``.
STOCK_PAGES = 0xA7
#: The pages ``DATA_bg_type_table`` has a stock entry for, ``$00``-``$A7``.
STOCK_BG_TYPES = 0xA8

#: A tile's bytes in the block data: four tilemap words.
TILE_BYTES = 8
#: A collision entry's bytes.
BG_TYPE_BYTES = 3
#: What a hole in a page draws, each of its four words: stock cell word
#: ``$0000``'s.
HOLE_WORD = 0x18FF

#: The custom region: ``DATA_per_tileset_template_table``'s bytes, which it
#: takes, so the level data after it does not move.
REGION_BYTES = 2696
#: The page offset table, the region's last bytes: a word for each page.
OFFSET_TABLE_BYTES = 0x200
#: The bytes the tiles may take, before the offset table.
ROOM = REGION_BYTES - OFFSET_TABLE_BYTES

#: The labels a session reads the built tables between. The block data and
#: its stock page offsets are the SuperFX pass's (``DATA_4C32A4`` up to
#: ``DATA_4C33F2``, the data up to ``DATA_map16_block_data_end``); the rest
#: is the main pass's, but for the collision table.
BLOCK_DATA_LABEL = "DATA_4C33F2"
REGION_LABEL = "DATA_CustomTiles_Blocks"
OFFSETS_LABEL = "DATA_CustomTiles_PageOffsets"
#: The collision table, SuperFX pass: 256 entries with the feature on, which
#: end where the slope panels start.
BG_TYPES_LABEL = "DATA_bg_type_table"
BG_TYPES_END_LABEL = "DATA_0ABD0A"

#: The direct tile: standard object ``$F7``, whose record is ``F7, screen,
#: cell, width, height`` and the cell word it places, low byte first.
DIRECT_TILE = 0xF7
#: Its ``DATA_object_property_table`` byte: both sizes, and the word after
#: them (:func:`yi_tools.level_data.word_carried`).
DIRECT_TILE_PROPERTY = 0x06
#: The tile pattern: standard object ``$F8``, whose record is ``F8, screen,
#: cell, width, height``, then the pattern (:func:`pack_pattern`), which it
#: tiles over the rectangle from the record's cell.
TILE_PATTERN = 0xF8
#: Its ``DATA_object_property_table`` byte: both sizes, and the pattern after
#: them (:func:`yi_tools.level_data.pattern_carried`).
TILE_PATTERN_PROPERTY = 0x0A
#: A pattern's width and height, in cells: what ``dims``'s nibbles hold.
PATTERN_SIDES = range(1, 17)

#: The declaration file as the include path names it, and as a source tree
#: holds it, relative to the source root.
INCLUDED = PurePosixPath("CustomTiles/Tiles.asm")
RECORDS = PurePosixPath(GAME_FOLDER, DEFAULTS) / INCLUDED

# DATA_bg_type_table's bits the stock decoders understand
# (docs/yi/superfx.md, the per-page attribute encoding).
_SK = 0x04
_BYTE0_UNUSED = 0xC0
_BYTE1_UNUSED = 0x04
_LAST_TAG = 27
_LAST_SLOPE = 0x1F
#: Tag 9, the train track, indexes ``DATA_0AFD94`` by the page less ``$1E``.
_TRAIN_TRACK = 9


class CustomTilesError(ValueError):
    """Pages or tiles the cartridge cannot carry, or a declaration line
    :func:`fragment` would not write, named."""


def _byte(value: int) -> bool:
    return 0 <= value <= 0xFF


@dataclass(frozen=True, order=True)
class Page:
    """A custom page: its number and the three bytes of its collision entry,
    ``DATA_bg_type_table``'s, its behaviour."""

    number: int
    bg_type: tuple[int, int, int]

    @property
    def name(self) -> str:
        """As a window names the page: ``page $A8``."""
        return f"page ${self.number:02X}"


@dataclass(frozen=True, order=True)
class Tile:
    """A custom tile: its page, its number in the page, and its four
    tilemap words, top left, top right, bottom left, bottom right."""

    page: int
    tile: int
    words: tuple[int, int, int, int]

    @property
    def cell_word(self) -> int:
        """What the level buffer holds for it, and an object places."""
        return self.page << 8 | self.tile

    @property
    def name(self) -> str:
        """As a window names the tile: ``tile $A800``."""
        return f"tile ${self.cell_word:04X}"


@dataclass(frozen=True)
class CustomTiles:
    """A declaration: its pages ascending, then its tiles ascending by cell
    word, as :func:`checked` leaves them."""

    pages: tuple[Page, ...] = ()
    tiles: tuple[Tile, ...] = ()

    def tiles_of(self, page: int) -> tuple[Tile, ...]:
        """``page``'s tiles, ascending."""
        return tuple(one for one in self.tiles if one.page == page)

    def page_bytes(self, page: int) -> int:
        """The bytes ``page`` takes in the region: its tiles from 0 to its
        highest, holes included."""
        held = self.tiles_of(page)
        return (held[-1].tile + 1) * TILE_BYTES if held else 0

    @property
    def used(self) -> int:
        """The bytes the tiles take of :data:`ROOM`."""
        return sum(self.page_bytes(one.number) for one in self.pages)


def bg_type_refusal(bg_type: tuple[int, int, int]) -> str | None:
    """Why the stock collision code cannot take ``bg_type`` as a custom
    page's entry, or ``None``: a bit no decoder reads, a tag past 27, a slope
    index past the 32 panels or without SK, or tag 9, the train track, which
    indexes a table by the page."""
    if len(bg_type) != BG_TYPE_BYTES or not all(_byte(one) for one in bg_type):
        return f"{bg_type!r} is not three bytes"
    shape, doors, slope = bg_type
    tag = doors >> 3
    if shape & _BYTE0_UNUSED:
        return f"byte 0 ${shape:02X} sets bits 6-7, which no decoder reads"
    if doors & _BYTE1_UNUSED:
        return f"byte 1 ${doors:02X} sets bit 2, which no decoder reads"
    if tag > _LAST_TAG:
        return f"tag {tag} is past 27, the last any table has"
    if tag == _TRAIN_TRACK:
        return (
            "tag 9, the train track, reads a table by the page, which has no "
            "row for a custom page"
        )
    if shape & _SK and slope > _LAST_SLOPE:
        return f"slope ${slope:02X} is past ${_LAST_SLOPE:02X}, the last panel"
    if not shape & _SK and slope:
        return f"byte 2 ${slope:02X} is a slope, and byte 0 has no SK"
    return None


def _page_refusal(one: Page) -> str | None:
    if one.number not in PAGES:
        return (
            f"page ${one.number:02X} is not a custom page, "
            f"${FIRST_PAGE:02X}-${LAST_PAGE:02X}"
        )
    if (refused := bg_type_refusal(one.bg_type)) is not None:
        return f"{one.name}'s behaviour: {refused}"
    return None


def _tile_refusal(one: Tile) -> str | None:
    if one.tile not in TILES:
        return f"tile ${one.tile:X} of page ${one.page:02X} is not a byte"
    if len(one.words) != 4 or not all(0 <= word <= 0xFFFF for word in one.words):
        return f"{one.name}'s tilemap words {one.words!r} are not four words"
    return None


def checked(pages: Iterable[Page], tiles: Iterable[Tile]) -> CustomTiles:
    """``pages`` and ``tiles`` as a declaration, each ascending. Refuses, by
    name, a page outside :data:`PAGES` or with a behaviour
    :func:`bg_type_refusal` refuses, a page or a tile given twice, a tile of
    a page not given, a page with no tile, and tiles past :data:`ROOM`,
    naming the bytes over."""
    given: dict[int, Page] = {}
    for one in pages:
        if (refused := _page_refusal(one)) is not None:
            raise CustomTilesError(refused)
        if one.number in given:
            raise CustomTilesError(f"{one.name} is given twice")
        given[one.number] = one
    held: dict[int, Tile] = {}
    for one in tiles:
        if (refused := _tile_refusal(one)) is not None:
            raise CustomTilesError(refused)
        if one.page not in given:
            raise CustomTilesError(f"{one.name}'s page ${one.page:02X} is not given")
        if one.cell_word in held:
            raise CustomTilesError(f"{one.name} is given twice")
        held[one.cell_word] = one
    found = CustomTiles(
        tuple(given[number] for number in sorted(given)),
        tuple(held[word] for word in sorted(held)),
    )
    for one in found.pages:
        if not found.tiles_of(one.number):
            raise CustomTilesError(f"{one.name} has no tile")
    if found.used > ROOM:
        raise CustomTilesError(
            f"the tiles take {found.used:,} bytes, {found.used - ROOM:,} over "
            f"the {ROOM:,} the region holds"
        )
    return found


def fragment(declared: CustomTiles) -> str:
    """The declaration file for ``declared``: a page line, then its tiles,
    pages ascending, written with the source's macros. :func:`parse` reads
    it back."""
    found = checked(declared.pages, declared.tiles)
    lines = [
        "; Written by yi_tools.custom_tiles: the Map16 pages and tiles a build",
        "; with Custom tiles adds (docs/yi/custom-tiles.md).",
    ]
    for one in found.pages:
        shape, doors, slope = one.bg_type
        lines.append(
            f"%CUSTOM_TILES_PAGE(${one.number:02X}, ${shape:02X}, ${doors:02X}, "
            f"${slope:02X})"
        )
        for tile in found.tiles_of(one.number):
            words = ", ".join(f"${word:04X}" for word in tile.words)
            lines.append(f"%CUSTOM_TILE(${tile.page:02X}, ${tile.tile:02X}, {words})")
    return "\n".join(lines) + "\n"


_HEX2 = r"\$([0-9A-F]{2})"
_HEX4 = r"\$([0-9A-F]{4})"
_PAGE_LINE = re.compile(rf"^%CUSTOM_TILES_PAGE\({_HEX2}, {_HEX2}, {_HEX2}, {_HEX2}\)$")
_TILE_LINE = re.compile(
    rf"^%CUSTOM_TILE\({_HEX2}, {_HEX2}, {_HEX4}, {_HEX4}, {_HEX4}, {_HEX4}\)$"
)


def parse(text: str) -> CustomTiles:
    """The declaration :func:`fragment` wrote as ``text``. It reads only what
    that writes, comments and blank lines besides; any other line, and a
    page or tile out of order, given twice, of another page than the line
    before declared, or one :func:`checked` refuses, is refused by its line
    number, so nothing a hand edit added is dropped unseen."""
    pages: list[Page] = []
    tiles: list[Tile] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith(";"):
            continue
        if found := _PAGE_LINE.match(line):
            one = Page(int(found[1], 16), tuple(int(found[i], 16) for i in (2, 3, 4)))
            if (refused := _page_refusal(one)) is not None:
                raise CustomTilesError(f"line {number}: {refused}")
            if pages and not _has_tiles(pages[-1], tiles):
                raise CustomTilesError(
                    f"line {number} gives {one.name} after {pages[-1].name}, "
                    f"which has no tile"
                )
            if pages and one.number <= pages[-1].number:
                raise CustomTilesError(
                    f"line {number} gives {one.name} after {pages[-1].name}; "
                    f"the pages are in ascending order, each once"
                )
            pages.append(one)
            continue
        if found := _TILE_LINE.match(line):
            words = tuple(int(found[i], 16) for i in (3, 4, 5, 6))
            one = Tile(int(found[1], 16), int(found[2], 16), words)
            if not pages or one.page != pages[-1].number:
                raise CustomTilesError(
                    f"line {number} gives {one.name}, which is not of the page "
                    f"the line before it declared"
                )
            if tiles and tiles[-1].page == one.page and one.tile <= tiles[-1].tile:
                raise CustomTilesError(
                    f"line {number} gives {one.name} after {tiles[-1].name}; "
                    f"a page's tiles are in ascending order, each once"
                )
            tiles.append(one)
            continue
        raise CustomTilesError(
            f"line {number} is not a line of the custom tiles as yi_tools "
            f"writes them: {line.strip()!r}"
        )
    if pages and not _has_tiles(pages[-1], tiles):
        raise CustomTilesError(f"{pages[-1].name}, the last page, has no tile")
    try:
        return checked(pages, tiles)
    except CustomTilesError as error:
        raise CustomTilesError(f"the declaration: {error}") from None


def _has_tiles(page: Page, tiles: list[Tile]) -> bool:
    """Whether the last of ``tiles``, read in order, is of ``page``."""
    return bool(tiles) and tiles[-1].page == page.number


def read(src_dir: Path) -> CustomTiles:
    """The declaration of the source root ``src_dir`` (:data:`RECORDS`),
    :func:`parse` refusing by line what it would not write. The source ships
    the file, so a tree without it is refused by name."""
    path = src_dir / RECORDS
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise CustomTilesError(
            f"{path} is missing: the source ships it, declaring nothing"
        ) from None
    try:
        return parse(text)
    except CustomTilesError as error:
        raise CustomTilesError(f"{path}: {error}") from None


def pack_pattern(width: int, height: int, words: Iterable[int]) -> bytes:
    """What a tile pattern's record carries after its sizes: ``dims``,
    ``hhhhwwww``, then ``words``, the pattern's cell words row by row from
    the top, each low byte first. Refuses by name a side outside
    :data:`PATTERN_SIDES`, a count of words not ``width * height``, and a
    word that is not one."""
    words = tuple(words)
    for name, side in (("width", width), ("height", height)):
        if side not in PATTERN_SIDES:
            raise CustomTilesError(
                f"a pattern's {name} of {side} is not {PATTERN_SIDES.start}"
                f" to {PATTERN_SIDES.stop - 1} cells"
            )
    if len(words) != width * height:
        raise CustomTilesError(
            f"a pattern {width} by {height} has {width * height} cell words,"
            f" not {len(words)}"
        )
    for word in words:
        if not 0 <= word <= 0xFFFF:
            raise CustomTilesError(f"a pattern's cell word {word} is not a word")
    dims = (height - 1) << 4 | width - 1
    return bytes((dims,)) + _words(*words)


def unpack_pattern(carried: bytes) -> tuple[int, int, tuple[int, ...]]:
    """The width, height and cell words of the pattern ``carried``, the
    bytes :func:`pack_pattern` writes; refuses by name bytes that are not
    exactly one pattern."""
    if not carried:
        raise CustomTilesError("a pattern has no dims byte")
    width = (carried[0] & 0x0F) + 1
    height = (carried[0] >> 4) + 1
    length = 1 + 2 * pattern_words(carried[0])
    if len(carried) != length:
        raise CustomTilesError(
            f"a pattern {width} by {height} takes {length} bytes, not {len(carried)}"
        )
    words = tuple(
        int.from_bytes(carried[at : at + 2], "little") for at in range(1, length, 2)
    )
    return width, height, words


def _words(*words: int) -> bytes:
    return b"".join(word.to_bytes(2, "little") for word in words)


def region(declared: CustomTiles, stock_offsets: bytes, start: int) -> bytes:
    """The :data:`REGION_BYTES` the build lays for ``declared`` at
    :data:`REGION_LABEL`: the tiles, a page after another from its tile 0,
    ``$FF`` up to the offset table, then the table. ``stock_offsets`` is
    ``DATA_4C32A4``'s :data:`STOCK_PAGES` words; ``start`` the region's
    offset from :data:`BLOCK_DATA_LABEL`, where the stock block data ends."""
    found = checked(declared.pages, declared.tiles)
    if len(stock_offsets) != STOCK_PAGES * 2:
        raise ValueError(
            f"{len(stock_offsets)} bytes of stock offsets, not {STOCK_PAGES * 2}"
        )
    blocks = bytearray()
    offsets = {}
    for one in found.pages:
        offsets[one.number] = start + len(blocks)
        held = {tile.tile: tile.words for tile in found.tiles_of(one.number)}
        for number in range(max(held) + 1):
            blocks += _words(*held.get(number, (HOLE_WORD,) * 4))
    blocks += b"\xff" * (ROOM - len(blocks))
    table = stock_offsets + _words(
        *(offsets.get(page, 0) for page in range(STOCK_PAGES, LAST_PAGE + 1))
    )
    return bytes(blocks + table)


def bg_type_entries(declared: CustomTiles) -> bytes:
    """The collision entries of pages :data:`FIRST_PAGE`-:data:`LAST_PAGE`,
    which the build lays after the stock 168: a declared page's bytes, or
    ``$00,$00,$00``."""
    found = checked(declared.pages, declared.tiles)
    given = {one.number: bytes(one.bg_type) for one in found.pages}
    return b"".join(given.get(page, bytes(BG_TYPE_BYTES)) for page in PAGES)


#: Why a page of a built region cannot be declared, by page number.
type Refused = dict[int, str]


def read_region(laid: bytes, start: int, entries: bytes) -> tuple[CustomTiles, Refused]:
    """The declaration a build laid as ``laid``, the :data:`REGION_BYTES`
    :func:`region` writes for a region ``start`` bytes from
    :data:`BLOCK_DATA_LABEL`, and ``entries``, the collision entries
    :func:`bg_type_entries` writes; and the pages it cannot be, each with
    why, their tiles left out.

    A page is declared when its offset is not 0; its tiles run to the next
    declared page's offset, and the last page's to the first eight bytes of
    ``$FF``, the fill, or the offset table. Two things read back otherwise
    than declared, as they are the same bytes: a tile of four
    :data:`HOLE_WORD`\\ s below its page's last is a hole, and a tile of four
    ``$FFFF`` words ending the last page is the fill. A page is refused
    whose offset is not a whole tile of the room or does not come after the
    page before's, whose tiles run past a page's 256, or whose behaviour
    :func:`bg_type_refusal` refuses."""
    if len(laid) != REGION_BYTES or len(entries) != len(PAGES) * BG_TYPE_BYTES:
        raise ValueError(
            f"{len(laid)} bytes of region and {len(entries)} of collision entries"
        )
    table = laid[ROOM:]
    begins = {
        page: int.from_bytes(table[page * 2 : page * 2 + 2], "little") - start
        for page in PAGES
        if table[page * 2 : page * 2 + 2] != bytes(2)
    }
    refused: Refused = {}
    pages: list[Page] = []
    tiles: list[Tile] = []
    order = sorted(begins)
    for index, page in enumerate(order):
        begin = begins[page]
        if not 0 <= begin < ROOM or begin % TILE_BYTES:
            refused[page] = "its offset is not a tile of the custom region"
            continue
        if index + 1 < len(order):
            end = min(begins[order[index + 1]], ROOM)
        else:
            end = begin
            while end < ROOM and laid[end : end + TILE_BYTES] != b"\xff" * TILE_BYTES:
                end += TILE_BYTES
        count = (end - begin) // TILE_BYTES
        if count <= 0:
            refused[page] = "its tiles do not come before the next page's"
            continue
        if count > len(TILES):
            refused[page] = f"its {count} tiles are past a page's {len(TILES)}"
            continue
        at = (page - FIRST_PAGE) * BG_TYPE_BYTES
        bg_type = tuple(entries[at : at + BG_TYPE_BYTES])
        if (why := bg_type_refusal(bg_type)) is not None:  # type: ignore[arg-type]
            refused[page] = f"its behaviour: {why}"
            continue
        pages.append(Page(page, bg_type))  # type: ignore[arg-type]
        for number in range(count):
            at = begin + number * TILE_BYTES
            words = tuple(
                int.from_bytes(laid[at + i : at + i + 2], "little")
                for i in range(0, 8, 2)
            )
            if words == (HOLE_WORD,) * 4 and number < count - 1:
                continue
            tiles.append(Tile(page, number, words))  # type: ignore[arg-type]
    return checked(pages, tiles), refused


# -- identifying the feature in an image ------------------------------------------

#: Where the build puts the two objects: ``UNK_standard_object_padding``,
#: the bytes before ``DATA_object_property_table`` that nothing else names,
#: whose first two words are ``$F7``'s and ``$F8``'s init routine less one,
#: and whose rest holds their code.
OBJECTS_LABEL = "UNK_standard_object_padding"
OBJECTS_END_LABEL = "DATA_object_property_table"
OBJECT_POINTERS = 4
#: The readers of the page offsets: the 65816's two ``LDA.l``, which locate
#: them, and the GSU's column and row builders' ``IWT R6``, which name their
#: low word in bank ``$4C``.
OFFSETS_READERS: tuple[tuple[Site, int], ...] = (
    (Site("CODE_0681A6", 0x0A), 0),
    (Site("CODE_109A49", 0x0D), 0),
)
OFFSETS_WORDS = (Site("CODE_09F9E8", 0x1C, 2), Site("CODE_09FA68", 0x11, 2))
#: The three collision decoders' ``IWT R14`` of the collision table, its low
#: word in the table's own bank.
BG_TYPES_READERS = (
    Site("CODE_0AD0F7", 0x02, 2),
    Site("CODE_0BA6AD", 0x02, 2),
    Site("CODE_0BD381", 0x02, 2),
)
#: ``DATA_per_tileset_template_table``'s readers, which follow it to its new
#: place, each with the byte of a row it names.
TEMPLATE_LABEL = "DATA_per_tileset_template_table"
TEMPLATE_READERS: tuple[tuple[Site, int], ...] = (
    (Site("CODE_109260", 0x02), 0),
    (Site("CODE_109260", 0x0C), 1),
    (Site("CODE_109260", 0x19), 3),
)
#: ``CODE_0681A6``'s reads of a tile's four words from the block data, the
#: page offsets' base, each with the byte of a tile it names.
BLOCK_READERS: tuple[tuple[Site, int], ...] = (
    (Site("CODE_0681A6", 0x1B), 0),
    (Site("CODE_0681A6", 0x21), 2),
    (Site("CODE_0681A6", 0x27), 4),
    (Site("CODE_0681A6", 0x2D), 6),
)

_NAME = "Custom tiles"


def _moved(rom: Rom, sites: Iterable[Site], what: str) -> None:
    """:class:`CannotLocate` where one of ``sites`` names stock's ``what``."""
    stock = [
        str(site)
        for site in sites
        for start, end in (rom.operand_span(site),)
        if rom.image[start:end] == rom.stock_image[start:end]
    ]
    if stock:
        raise CannotLocate(
            f"{_NAME}' objects are in the image, but {', '.join(stock)} "
            f"still read{'s' if len(stock) == 1 else ''} the stock {what}"
        )


def identify(rom: Rom) -> Identified:
    """Whether ``rom`` holds the feature: the objects' init pointers are
    not stock's, and every reader of the page offsets, the collision table
    and the template table names the moved one, readers of one agreeing.
    Stock init pointers are no feature, whatever else the image moves: a
    hack moves tables too. Its own: the pointers and the readers' operands,
    the objects' code, the moved template table, the collision table's
    stock entries and the two objects' property bytes. Its places: the page
    offsets (:data:`OFFSETS_LABEL`), the collision table
    (:data:`BG_TYPES_LABEL`) and the block data (:data:`BLOCK_DATA_LABEL`)."""
    objects = rom.stock_offset(OBJECTS_LABEL)
    pointers = (objects, objects + OBJECT_POINTERS)
    readers = (
        *(site for site, _ in OFFSETS_READERS),
        *OFFSETS_WORDS,
        *BG_TYPES_READERS,
        *(site for site, _ in TEMPLATE_READERS),
    )
    sites = (pointers, *(rom.operand_span(site) for site in readers))
    if rom.image[slice(*pointers)] == rom.stock_image[slice(*pointers)]:
        return Identified(Holding.NONE, hooks=sites)
    try:
        _moved(rom, (site for site, _ in OFFSETS_READERS), "page offsets")
        _moved(rom, OFFSETS_WORDS, "page offsets")
        _moved(rom, BG_TYPES_READERS, "collision table")
        _moved(rom, (site for site, _ in TEMPLATE_READERS), "template table")
        offsets = _agreed_at(rom, OFFSETS_READERS, OFFSETS_LABEL)
        words = {rom.operand(site): [str(site)] for site in OFFSETS_WORDS} | {
            offsets & 0xFFFF: ["the 65816's"]
        }
        agreed(words, OFFSETS_LABEL)
        bank = rom.address(BG_TYPES_LABEL) & 0xFF0000
        bg_types = agreed(
            _listed((bank | rom.operand(site), str(site)) for site in BG_TYPES_READERS),
            BG_TYPES_LABEL,
        )
        template = rom.offset(_agreed_at(rom, TEMPLATE_READERS, TEMPLATE_LABEL))
        blocks = _agreed_at(rom, BLOCK_READERS, BLOCK_DATA_LABEL)
        properties = rom.offset(rom.operand(PROPERTIES_READER))
        stock_types = rom.offset(bg_types)
    except CannotLocate as error:
        return Identified(Holding.PARTLY, str(error), sites, sites)
    ranges = (
        *sites,
        (objects, rom.stock_offset(OBJECTS_END_LABEL)),
        (template, template + REGION_BYTES),
        (stock_types, stock_types + STOCK_BG_TYPES * BG_TYPE_BYTES),
        (properties + DIRECT_TILE, properties + TILE_PATTERN + 1),
    )
    places = {
        OFFSETS_LABEL: offsets,
        BG_TYPES_LABEL: bg_types,
        BLOCK_DATA_LABEL: blocks,
    }
    return Identified(Holding.HELD, "", sites, ranges, places)


def _listed(found: Iterable[tuple[int, str]]) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for address, where in found:
        out.setdefault(address, []).append(where)
    return out


def _agreed_at(rom: Rom, readers: Iterable[tuple[Site, int]], name: str) -> int:
    """The bus address of ``name`` its ``readers`` agree on."""
    return agreed(
        _listed((rom.target(site) - byte, str(site)) for site, byte in readers), name
    )


def read_built(
    rom: Rom, found: Identified
) -> tuple[CustomTiles, Refused, tuple[tuple[int, int], ...]]:
    """The declaration ``rom`` holds, which :func:`identify` found to hold
    the feature (``found``), the pages it cannot be (:func:`read_region`),
    and the image ranges read: the region before the page offsets, and the
    custom pages' entries after the collision table's stock ones."""
    offsets = rom.offset(found.place(OFFSETS_LABEL))
    start = offsets - ROOM
    base = rom.offset(found.place(BLOCK_DATA_LABEL))
    entries = rom.offset(found.place(BG_TYPES_LABEL)) + STOCK_BG_TYPES * BG_TYPE_BYTES
    size = len(PAGES) * BG_TYPE_BYTES
    declared, refused = read_region(
        rom.image[start : start + REGION_BYTES],
        start - base,
        rom.image[entries : entries + size],
    )
    return declared, refused, ((start, start + REGION_BYTES), (entries, entries + size))
