"""Added files: LZ16 files, LZ2 graphics files and LZ2 tilemaps the
cartridge does not ship.

With Expandable graphics on (:data:`yi_tools.features.EXPANDABLE_GRAPHICS`),
a source tree may declare files of three kinds (:class:`AddedKind`): LZ16
files numbered past the LZ16 table's last row (:data:`LZ16`), LZ2 files
numbered past the highest number a stock loader passes the LZ2 branch of
``CODE_decompress_gfx_file`` (:data:`LZ2`), and tilemaps numbered past the
LZ2 table's last row (:data:`TILEMAP`). They are declared in one file,
:data:`RECORDS`: the source's own holds none, and an editor project's
overlay replaces it at the same path. ``Banks/Bank06.asm`` and
``Banks/Bank57.asm`` both include it: the first writes each kind's rows, for
every number up to the highest of that kind declared, a number no line
declares naming the kind's gap stream; the second places each file's
stream at the end of the run of compressed streams. The kinds' rows share
the patch freespace after the LZ16 table, :data:`ROWS_ROOM` rows. The
compile step encodes each file from its raw file (:mod:`yi_tools.packed`).
``docs/yi/added-graphics.md`` has the format.

**With MSU-1 data on too** (:func:`in_file`) the files of a kind not
:attr:`AddedKind.streamed` are parts of the data file instead
(:mod:`yi_tools.msu`, :func:`filed`), stored decoded (:func:`parts`), and
their streams are not compiled or placed: each such file's row is a file
row, :data:`FILE_ROW` over the part's offset, which the build hands the
assembler as :data:`OFFSETS` (:func:`write_offsets`). A tilemap is a stream
either way (:func:`in_run`).

A file's name, paths and label follow from its kind and number
(:class:`AddedFile`); its description, the project's words for it, is the
line's comment, which the assembler skips (:func:`description_refusal`).
:func:`fragment` writes the records file and :func:`parse` reads it back,
refusing any line :func:`fragment` would not write; :func:`read` is the file
as a source tree holds it. :func:`identify` tells the feature in a built
image.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from yi_tools import lz16
from yi_tools.assets import AssetError, Sizes
from yi_tools.features import EXPANDABLE_GRAPHICS, MSU1
from yi_tools.msu import FILE_ROW, MsuFile, Part, lay_out
from yi_tools.paths import DEFAULTS, GAME_FOLDER, write_overlay
from yi_tools.sites import (
    JML,
    JSL,
    LDA_LONG_X,
    CannotLocate,
    Holding,
    Hook,
    Identified,
    Site,
    Step,
    agreed,
    hook_ranges,
    hooked,
    listed,
)
from yi_tools.unused_assets import LZ2_TABLE, LZ16_TABLE

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

#: The records file as the include path names it, and as a source tree holds
#: it, relative to the source root.
INCLUDED = PurePosixPath("AddedGraphics/Files.asm")
RECORDS = PurePosixPath(GAME_FOLDER, DEFAULTS) / INCLUDED

#: The lines that place the files: their rows, right after the LZ16 table's
#: last in ``Banks/Bank06.asm``, and their streams, inside the run of
#: compressed streams in ``Banks/Bank57.asm`` (:func:`yi_tools.packed.layout_of`).
ROWS_MACRO = "%ADDED_GRAPHICS_ROWS()"
STREAMS_MACRO = "%ADDED_GRAPHICS_STREAMS()"

#: The bytes a row takes, a ``dl``.
ROW_BYTES = 3
#: A row is a file row by :data:`yi_tools.msu.FILE_ROW`: the run of
#: compressed streams is in banks ``$40``-``$5F``.

#: Each file's offset in the MSU-1 data file, as the include path names it
#: and as a source tree holds it, none; and a build's include root for its
#: own (:func:`write_offsets`).
OFFSETS = PurePosixPath("AddedGraphics/Offsets.asm")
DEFAULT_OFFSETS = PurePosixPath(GAME_FOLDER, DEFAULTS) / OFFSETS
OFFSETS_DIR = ".added-graphics"
#: The rows the kinds together may take: the patch freespace after the LZ16
#: table, 342 bytes (``%PATCH_FREESPACE($06FEAA, 342, $FF)`` in
#: ``Banks/Bank06.asm``), which gives way to them.
ROWS_ROOM = 114


@dataclass(frozen=True)
class AddedKind:
    """One kind of added file: what its number continues, the lengths its
    raw file may be, how its name, paths and label are spelled, and whether
    MSU-1 data may keep it in its data file."""

    #: As a name and a refusal say it: ``LZ16``, ``LZ2``, ``tilemap``.
    format: str
    #: The numbers a file of the kind may take, ``first`` to ``last``.
    first: int
    last: int
    #: The legal raw lengths in bytes, ascending, and in a person's words.
    lengths: tuple[int, ...]
    lengths_text: str
    #: The stock table whose numbers the kind's continue: what a level's
    #: graphics slot of this format, or its tilemaps setting, loads through.
    table: str
    #: The label the kind's rows follow in the build, and the key of
    #: :attr:`yi_tools.packed.RunLayout.tables` they are under: the LZ16
    #: table itself, whose rows they continue, or the added LZ2 files' or
    #: tilemaps' own table, whose first row is :attr:`first`'s.
    rows_table: str
    #: The label each row no line declares names: number ``$00``'s stream of
    #: the kind, so every row up to the highest decodes.
    gap: str
    #: The records file's macro for a line of the kind, and the key it
    #: passes ``Features/AddedGraphics.asm``, which names the kind's
    #: ``!AddedGraphics_<key>...`` defines.
    macro: str
    key: str
    #: How :attr:`AddedFile.name` starts.
    name_prefix: str
    #: How the stream's file name starts, and its suffix (the format's
    #: extension, :class:`yi_tools.packed.Format`'s value).
    stem: str
    suffix: str
    #: What the label says after ``DATA_added_``.
    label_stem: str
    #: The folder of the raw file and the stream, and the hex digits a
    #: number is spelled with.
    folder: str = "Graphics"
    digits: int = 2
    #: Whether a file of the kind is a stream in the ROM with MSU-1 data on
    #: too: never a part of the data file, its row never a file row.
    streamed: bool = False
    #: A kind the data file keeps: its offset define's stem after
    #: ``AddedGraphics_Offset_`` (:func:`offsets_fragment`).
    offset_stem: str | None = None

    @property
    def numbers(self) -> range:
        return range(self.first, self.last + 1)

    def spelled(self, number: int) -> str:
        """``number`` as the records file, a name and a refusal write it:
        ``$BB``, ``$0109``."""
        return f"${number:0{self.digits}X}"

    def legal_length(self, length: int) -> bool:
        """Whether a raw file of ``length`` bytes is one of the kind's."""
        return length in self.lengths

    def file(self, number: int, length: int) -> AddedFile:
        return AddedFile(number, length, self)

    def file_name(self, number: int) -> str:
        """As a window names the kind's file ``number``: ``LZ16 $BB``,
        ``Added LZ2 $BE``, ``Added tilemap $0109``."""
        return f"{self.name_prefix} {self.spelled(number)}"

    def label(self, number: int) -> str:
        """The label the kind's file ``number``'s stream is placed under,
        which its row names: ``DATA_added_lz16_BB``."""
        return f"DATA_added_{self.label_stem}_{number:0{self.digits}X}"


_TILE_ROW = lz16.ROW_BYTES * lz16.TILE_ROWS

#: Added LZ16 files: the rows of ``DATA_lz16_compressed_gfx_ptrs`` past the
#: cartridge's last, up to the last a byte holds below ``$FF``. **A raw
#: length is whole rows of tiles**, 512 to 8,192 bytes in steps of 512
#: (:func:`yi_tools.lz16.rows_for`): ``CODE_lz16_decompress`` draws a
#: picture 128 pixels wide, a row of tiles at a time, and the plot hardware
#: keeps it consecutive tiles for 128 rows at most. Every stock LZ16 file is
#: such a length, so a duplicate keeps its source's.
LZ16 = AddedKind(
    format="LZ16",
    first=0xBB,
    last=0xFE,
    lengths=tuple(range(_TILE_ROW, lz16.ROW_BYTES * lz16.MAX_ROWS + 1, _TILE_ROW)),
    lengths_text="512 to 8,192 bytes in steps of 512",
    table=LZ16_TABLE,
    rows_table=LZ16_TABLE,
    gap="DATA_5CBA89",
    macro="ADDED_GRAPHICS",
    key="LZ16",
    name_prefix="LZ16",
    stem="GFX_LZ16_",
    suffix="lz16",
    label_stem="lz16",
    offset_stem="LZ16_",
)
#: Added LZ2 files: numbers no stock path passes the LZ2 branch of
#: ``CODE_decompress_gfx_file``, read from their own table through the hook
#: ``CODE_AddedGraphics_LZ2Source``. A raw length is a Layer 1 file's, 4,096
#: bytes of 4bpp tiles, or a Layer 3 file's, 2,048 bytes of 2bpp tiles: the
#: length of every file the tileset tables of those layers name, and the
#: length decides the shape.
LZ2 = AddedKind(
    format="LZ2",
    first=0xBE,
    last=0xFE,
    lengths=(0x800, 0x1000),
    lengths_text="2,048 or 4,096 bytes",
    table=LZ2_TABLE,
    rows_table="DATA_added_lz2_gfx_ptrs",
    gap="DATA_573C00",
    macro="ADDED_LZ2_GRAPHICS",
    key="LZ2",
    name_prefix="Added LZ2",
    stem="GFX_LZ2_ADDED_",
    suffix="lz2",
    label_stem="lz2",
    offset_stem="LZ2_ADDED_",
)
#: Added tilemaps: the rows of ``DATA_lz2_compressed_gfx_ptrs`` past the
#: cartridge's last, which ``CODE_lz2_decompress_to_sram`` reads a 16-bit
#: number from through the hook ``CODE_AddedGraphics_TilemapSource``; a
#: level's tilemaps setting names them. Up to the last the rows' room holds
#: when every row is a tilemap's. A raw length is Layer 2's, 4,096 bytes of
#: 32x64 words, or Layer 3's, 2,048 bytes of 32x32 words: the length of every
#: file the tileset tables of those layers name. A tilemap is a stream in the
#: ROM with MSU-1 data on too.
TILEMAP = AddedKind(
    format="tilemap",
    first=0x0109,
    last=0x0109 + ROWS_ROOM - 1,
    lengths=(0x800, 0x1000),
    lengths_text="2,048 or 4,096 bytes",
    table=LZ2_TABLE,
    rows_table="DATA_added_tilemap_ptrs",
    gap="DATA_573C00",
    macro="ADDED_TILEMAP",
    key="Tilemap",
    name_prefix="Added tilemap",
    stem="TILEMAP_ADDED_",
    suffix="lz2",
    folder="Tilemaps",
    label_stem="tilemap",
    digits=4,
    streamed=True,
)
#: The kinds, in the order the records file, the rows and the streams hold
#: them.
KINDS = (LZ16, LZ2, TILEMAP)

#: The longest description a file may have, in characters.
DESCRIPTION_LENGTH = 80


def description_refusal(text: str) -> str | None:
    """Why ``text`` cannot be a file's description, or ``None`` where it
    can: one line of printable characters, none of them leading or trailing
    whitespace, at most :data:`DESCRIPTION_LENGTH`. Any printable character
    stands, quotes, semicolons, ``%``, ``!`` and non-ASCII among them: the
    assembler skips the comment it is."""
    if len(text) > DESCRIPTION_LENGTH:
        return (
            f"a description is at most {DESCRIPTION_LENGTH} characters; it is "
            f"{len(text)}"
        )
    if text != text.strip():
        return "a description starts and ends with no space"
    if not text.isprintable():
        return "a description is one line of printable characters"
    return None


class AddedGraphicsError(ValueError):
    """Added files the cartridge cannot carry, or a records file line
    :func:`fragment` would not write, named."""


@dataclass(frozen=True)
class AddedFile:
    """One added file: its number, its raw length in bytes, its kind and
    its description, ``""`` for none. The description is the project's words
    and nothing the build reads."""

    number: int
    length: int
    kind: AddedKind = LZ16
    description: str = ""

    @property
    def order(self) -> tuple[int, int]:
        """Where the file stands in the records file: its kind, then its
        number."""
        return KINDS.index(self.kind), self.number

    @property
    def name(self) -> str:
        """As a window names the file (:meth:`AddedKind.file_name`)."""
        return self.kind.file_name(self.number)

    @property
    def relative(self) -> PurePosixPath:
        """The stream's path, as the build ``incbin``\\ s it from the compile
        cache."""
        kind = self.kind
        return PurePosixPath(
            f"{kind.folder}/{kind.stem}{self.number:0{kind.digits}X}.{kind.suffix}"
        )

    @property
    def raw_relative(self) -> PurePosixPath:
        """The raw file's path in the assets root."""
        return self.relative.with_suffix(".bin")

    @property
    def label(self) -> str:
        """The label the stream is placed under, which its row names."""
        return self.kind.label(self.number)

    @property
    def sizes(self) -> Sizes:
        """What the compile step holds the file to, in the form extraction
        records a stock file's: the declared raw length, no shipped stream,
        and no SHA-1, so it is never the cartridge's and is always encoded."""
        return Sizes(self.length, 0, "")


def added_length(
    where: str,
    file: int,
    kind: AddedKind,
    features: Iterable[str],
    declared: Iterable[AddedFile],
    refused: type[ValueError],
) -> int:
    """The raw length of added file ``file`` of ``kind``, which ``where``
    names; the error ``refused`` without Expandable graphics among
    ``features``, or where ``declared`` does not hold it."""
    if not EXPANDABLE_GRAPHICS.on(features):
        raise refused(
            f"{where} names {kind.file_name(file)}, which only a build with "
            f"{EXPANDABLE_GRAPHICS.name} on carries"
        )
    for one in declared:
        if one.kind == kind and one.number == file:
            return one.length
    raise refused(
        f"{where} names {kind.file_name(file)}, which the project does not declare"
    )


def lz2_length(
    where: str,
    file: int,
    features: Iterable[str],
    declared: Iterable[AddedFile],
    stock_length: Callable[[int], int],
    refused: type[ValueError],
) -> tuple[str, int]:
    """LZ2 file ``file``, which ``where`` names, as a refusal names it, and its
    raw length: ``stock_length``'s for a stock number, else
    :func:`added_length`'s."""
    if file < LZ2.first:
        return f"LZ2 ${file:02X}", stock_length(file)
    return LZ2.file_name(file), added_length(
        where, file, LZ2, features, declared, refused
    )


def refusal(one: AddedFile) -> str | None:
    """Why ``one`` alone cannot be an added file, naming it, or ``None``
    where it can: its number, its length and its description."""
    kind = one.kind
    if one.number not in kind.numbers:
        return (
            f"file {kind.spelled(one.number)} is not a number an added "
            f"{kind.format} file takes, {kind.spelled(kind.first)}-"
            f"{kind.spelled(kind.last)}"
        )
    if not kind.legal_length(one.length):
        return (
            f"{one.name} is {one.length:,} bytes; an added {kind.format} file "
            f"is {kind.lengths_text}"
        )
    if (refused := description_refusal(one.description)) is not None:
        return f"{one.name}: {refused}"
    return None


def row_counts(files: Iterable[AddedFile]) -> dict[AddedKind, int]:
    """The rows each kind's files take: from the kind's first number up to
    the highest of ``files`` of that kind, none for a kind with no file."""
    highest: dict[AddedKind, int] = {}
    for one in files:
        highest[one.kind] = max(highest.get(one.kind, one.number), one.number)
    return {
        kind: highest[kind] - kind.first + 1 if kind in highest else 0 for kind in KINDS
    }


def rows_refusal(files: Iterable[AddedFile]) -> str | None:
    """Why the rows of ``files`` do not fit :data:`ROWS_ROOM`, naming the
    rows each kind holds; ``None`` when they do."""
    counts = row_counts(files)
    total = sum(counts.values())
    if total <= ROWS_ROOM:
        return None
    held = " and ".join(
        f"{count} for {kind.format} {kind.spelled(kind.first)}-"
        f"{kind.spelled(kind.first + count - 1)}"
        for kind, count in counts.items()
        if count
    )
    return (
        f"the added files take {total} rows, {held}; the freespace after the "
        f"LZ16 table holds {ROWS_ROOM}"
    )


def highest_fitting(files: Iterable[AddedFile], kind: AddedKind) -> int:
    """The highest number a new file of ``kind`` may take beside ``files``
    with the rows still in :data:`ROWS_ROOM`: the other kinds' rows as they
    are. Below ``kind.first`` when no number fits."""
    others = [one for one in files if one.kind != kind]
    spare = ROWS_ROOM - sum(row_counts(others).values())
    return min(kind.last, kind.first + spare - 1)


def checked(files: Iterable[AddedFile]) -> tuple[AddedFile, ...]:
    """``files`` in the records file's order (:attr:`AddedFile.order`).
    Refuses, by name, a number outside its kind's, a file given twice, a
    length its kind refuses, a description :func:`description_refusal`
    refuses, and rows past :data:`ROWS_ROOM` (:func:`rows_refusal`)."""
    seen: dict[tuple[int, int], AddedFile] = {}
    for one in files:
        if (refused := refusal(one)) is not None:
            raise AddedGraphicsError(refused)
        if one.order in seen:
            raise AddedGraphicsError(f"{one.name} is given twice")
        seen[one.order] = one
    if (refused := rows_refusal(seen.values())) is not None:
        raise AddedGraphicsError(refused)
    return tuple(seen[order] for order in sorted(seen))


def rows(
    files: Iterable[AddedFile],
    kind: AddedKind,
    offsets: Mapping[str, int] | None = None,
) -> tuple[str | int, ...]:
    """``kind``'s rows the build writes, ``kind.first`` up to the highest
    number of ``kind`` in ``files``: each file's own, and the label of the
    kind's gap for a number between that none takes. A file's own is its
    stream's label, or with ``offsets``, the parts' offsets in the MSU-1 data
    file by :func:`part_name`, for a kind not :attr:`AddedKind.streamed` the
    file row as a number: :data:`FILE_ROW` over its offset."""
    filed_rows = offsets is not None and not kind.streamed
    given: dict[int, str | int] = {
        one.number: FILE_ROW | offsets[part_name(one)] if filed_rows else one.label
        for one in checked(files)
        if one.kind == kind
    }
    if not given:
        return ()
    return tuple(
        given.get(number, kind.gap) for number in range(kind.first, max(given) + 1)
    )


def in_file(features: Iterable[str]) -> bool:
    """Whether a build with ``features`` keeps the added files of a kind not
    :attr:`AddedKind.streamed` in the MSU-1 data file: Expandable graphics
    and MSU-1 data both on."""
    features = tuple(features)
    return EXPANDABLE_GRAPHICS.on(features) and MSU1.on(features)


def filed(files: Iterable[AddedFile]) -> tuple[AddedFile, ...]:
    """Those of ``files`` the MSU-1 data file may keep: of a kind not
    :attr:`AddedKind.streamed`."""
    return tuple(one for one in files if not one.kind.streamed)


def in_run(
    files: Iterable[AddedFile], features: Iterable[str]
) -> tuple[AddedFile, ...]:
    """Those of ``files`` a build with ``features`` compiles and places in
    the run of compressed streams: every one, or with :func:`in_file` those
    of a :attr:`AddedKind.streamed` kind."""
    keep = in_file(features)
    return tuple(one for one in files if not keep or one.kind.streamed)


def part_name(one: AddedFile) -> str:
    """The name of ``one``'s part of the MSU-1 data file: its raw file's
    path."""
    return one.raw_relative.as_posix()


#: What the parts of added files hold, as :func:`yi_tools.msu.owner` says it.
PART_OWNER = "added graphics"


def is_part(name: str) -> bool:
    """Whether ``name`` is the name of an added file's part of the MSU-1
    data file (:func:`part_name`)."""
    return name in _PART_NAMES


#: Every name :func:`part_name` gives, for every number of each kind the
#: data file may keep.
_PART_NAMES = frozenset(
    part_name(kind.file(number, kind.lengths[0]))
    for kind in KINDS
    if not kind.streamed
    for number in kind.numbers
)


def missing_text(one: AddedFile, path: Path) -> str:
    """Why a build stops when ``one``'s raw file, at ``path``, is missing."""
    return f"{path} is missing: {INCLUDED} declares {one.name}"


def length_text(one: AddedFile, path: Path, length: int) -> str:
    """Why a build stops when ``one``'s raw file, at ``path``, is ``length``
    bytes, which is not what the records file declares."""
    return (
        f"{path} is {length:,} bytes; {INCLUDED} declares {one.name} as {one.length:,}"
    )


def part(one: AddedFile, raw: bytes) -> Part:
    """``one``'s part of the MSU-1 data file: its raw length, a
    little-endian word, then its raw bytes, stored decoded."""
    return Part(part_name(one), len(raw).to_bytes(2, "little") + raw)


def parts(files: Iterable[AddedFile], assets_dir: Path) -> tuple[Part, ...]:
    """The parts of ``files`` the data file keeps (:func:`filed`), read from
    ``assets_dir``, in the records file's order: the LZ16 files, then the LZ2
    files. A raw file missing, or of another length than its line declares,
    is refused by name (:class:`~yi_tools.assets.AssetError`)."""
    found = []
    for one in filed(checked(files)):
        path = assets_dir / one.raw_relative
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            raise AssetError(missing_text(one, path)) from None
        if len(raw) != one.length:
            raise AssetError(length_text(one, path, len(raw)))
        found.append(part(one, raw))
    return tuple(found)


def in_part(data: bytes, row: int) -> bytes:
    """The raw bytes of the file a file row ``row`` names, read from the
    MSU-1 data file's bytes ``data``: its part's length word, then that many
    bytes. :class:`ValueError` for a ROM row, or a part past the file's end,
    which is not that row's file."""
    if not row & FILE_ROW:
        raise ValueError(f"${row:06X} is a ROM address, not a file row")
    at = row & (FILE_ROW - 1)
    length = int.from_bytes(data[at : at + 2], "little")
    if at + 2 + length > len(data):
        raise ValueError(
            f"the file row ${row:06X} names {length:,} bytes past the "
            f"{len(data):,}-byte MSU-1 data file's end"
        )
    return data[at + 2 : at + 2 + length]


def offsets(files: Iterable[AddedFile]) -> dict[str, int]:
    """Each part's offset in the MSU-1 data file of ``files`` alone, by
    :func:`part_name`, which their lengths decide: what :func:`parts` laid
    out answers, without reading a raw file."""
    return dict(
        lay_out(part(one, bytes(one.length)) for one in filed(checked(files))).offsets
    )


def offsets_fragment(files: Iterable[AddedFile], laid: MsuFile) -> str:
    """:data:`OFFSETS` for ``files`` in ``laid``: a define a file the data
    file keeps (:func:`filed`), its part's offset."""
    lines = [
        "; Written by yi_tools.added_graphics: each added graphics file's offset",
        "; in the MSU-1 data file (docs/yi/added-graphics.md).",
    ]
    for one in filed(checked(files)):
        lines.append(
            f"!AddedGraphics_Offset_{one.kind.offset_stem}"
            f"{one.number:0{one.kind.digits}X} = "
            f"${laid.offsets[part_name(one)]:06X}"
        )
    return "\n".join(lines) + "\n"


def write_offsets(
    output_dir: Path, files: Iterable[AddedFile], laid: MsuFile | None
) -> Path | None:
    """Write :data:`OFFSETS` for ``files`` in ``laid`` into
    ``output_dir``/:data:`OFFSETS_DIR` and return that root for the include
    path, ahead of the source's; with no file the data file keeps
    (:func:`filed`) or no ``laid``, clear the folder and return ``None``."""
    files = filed(files)
    text = None if laid is None or not files else offsets_fragment(files, laid)
    return write_overlay(output_dir, OFFSETS_DIR, OFFSETS, text)


def fragment(files: Iterable[AddedFile]) -> str:
    """The records file for ``files``: a line a file, the LZ16 files, the
    LZ2 files, then the tilemaps, each ascending by number, written with its
    kind's macro, the number in its kind's digits, and, where it has one,
    its description as a comment. :func:`parse` reads it back."""
    lines = [
        "; Written by yi_tools.added_graphics: the graphics files a build",
        "; with Expandable graphics adds (docs/yi/added-graphics.md).",
    ]
    for one in checked(files):
        line = f"%{one.kind.macro}({one.kind.spelled(one.number)}, ${one.length:04X})"
        lines.append(f"{line} ; {one.description}" if one.description else line)
    return "\n".join(lines) + "\n"


_LINE = re.compile(
    r"^%([A-Z0-9_]+)\(\$([0-9A-F]{2}|[0-9A-F]{4}), \$([0-9A-F]{4})\)(?: ; (.+))?$"
)
_BY_MACRO = {kind.macro: kind for kind in KINDS}


def parse(text: str) -> tuple[AddedFile, ...]:
    """The files :func:`fragment` wrote as ``text``. It reads only what that
    writes, comments and blank lines besides; any other line, a number
    outside its kind's, a file given again or out of the order
    :func:`fragment` writes, a length its kind refuses, a description
    :func:`description_refusal` refuses, and the line whose
    rows pass :data:`ROWS_ROOM`, is refused by its line number, so nothing
    a hand edit added is dropped unseen."""
    found: list[AddedFile] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith(";"):
            continue
        given = _LINE.match(line)
        kind = _BY_MACRO.get(given[1]) if given else None
        if given is None or kind is None or len(given[2]) != kind.digits:
            raise AddedGraphicsError(
                f"line {number} is not a line of the added graphics files as "
                f"yi_tools writes them: {line.strip()!r}"
            )
        one = AddedFile(int(given[2], 16), int(given[3], 16), kind, given[4] or "")
        if (refused := refusal(one)) is not None:
            raise AddedGraphicsError(f"line {number}: {refused}")
        if found and one.order == found[-1].order:
            raise AddedGraphicsError(f"line {number} gives {one.name} again")
        if found and one.order < found[-1].order:
            raise AddedGraphicsError(
                f"line {number} gives {one.name} after {found[-1].name}; the "
                f"LZ16 files come first, then the LZ2 files, then the "
                f"tilemaps, each in ascending order"
            )
        found.append(one)
        if (refused := rows_refusal(found)) is not None:
            raise AddedGraphicsError(f"line {number}: {refused}")
    return tuple(found)


def read(src_dir: Path) -> tuple[AddedFile, ...]:
    """The files the records file of the source root ``src_dir`` declares
    (:data:`RECORDS`), :func:`parse` refusing by line what it would not
    write. The source ships the file, so a tree without it is refused by
    name."""
    path = src_dir / RECORDS
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise AddedGraphicsError(
            f"{path} is missing: the source ships it, holding no file"
        ) from None
    try:
        return parse(text)
    except AddedGraphicsError as error:
        raise AddedGraphicsError(f"{path}: {error}") from None


# -- identifying the feature in an image ------------------------------------------

#: The LZ2 hook (``docs/yi/added-graphics.md``): a ``JSL`` to
#: :data:`LZ2_SOURCE` in place of ``CODE_decompress_lc_lz2``'s two reads of
#: the LZ2 table and the code between them, which other LZ2 readers locate
#: the table without.
LZ2_HOOK = Hook(Site("CODE_decompress_lc_lz2", 0x01), 17)
#: The hook's routine and its bytes.
LZ2_SOURCE = "CODE_AddedGraphics_LZ2Source"
LZ2_SOURCE_LENGTH = 43
#: The routine's ``.Added`` branch's reads of an added LZ2 file's row, each
#: with the byte of a row it names: its operands are :data:`LZ2`'s rows
#: table less the rows of the numbers below the first.
ADDED_READS: tuple[tuple[Step, int], ...] = (
    # .Added: LDA.l DATA_added_lz2_gfx_ptrs-(!AddedGraphics_LZ2First*3),x
    (Step(LZ2_SOURCE, 0x17, LDA_LONG_X), 0),
    # LDA.l DATA_added_lz2_gfx_ptrs-(!AddedGraphics_LZ2First*3)+$02,x
    (Step(LZ2_SOURCE, 0x1E, LDA_LONG_X), 2),
)

#: The tilemaps' hook (``docs/yi/added-graphics.md``): a ``JSL`` to
#: :data:`TILEMAP_SOURCE` in place of ``CODE_lz2_decompress_to_sram``'s two
#: reads of the LZ2 table and the code between them, after its ``TAX``.
TILEMAP_HOOK = Hook(Site("CODE_lz2_decompress_to_sram", 0x0E), 17)
#: The hook's routine and its bytes.
TILEMAP_SOURCE = "CODE_AddedGraphics_TilemapSource"
TILEMAP_SOURCE_LENGTH = 23
#: Its ``BCC`` to the stock table's reads, for a number that is no tilemap's:
#: branching the other way, the same opcodes after it would be those reads.
TILEMAP_BRANCH = Step(TILEMAP_SOURCE, 0x03, 0x90, 1)
#: The routine's reads of an added tilemap's row, each
#: with the byte of a row it names: its operands are :data:`TILEMAP`'s rows
#: table less the rows of the numbers below the first.
TILEMAP_READS: tuple[tuple[Step, int], ...] = (
    # LDA.l DATA_added_tilemap_ptrs-(!AddedGraphics_TilemapFirst*3),x
    (Step(TILEMAP_SOURCE, 0x05, LDA_LONG_X), 0),
    # LDA.l DATA_added_tilemap_ptrs-(!AddedGraphics_TilemapFirst*3)+$02,x
    (Step(TILEMAP_SOURCE, 0x0C, LDA_LONG_X), 2),
)


#: The file rows' hook, with MSU-1 data on too (``docs/yi/added-graphics.md``):
#: a ``JML`` to :data:`FILE_ROW_CODE` in place of the six instructions
#: ``CODE_decompress_gfx_file`` opens with after its ``STX``, and the
#: routine's bytes.
FILE_ROW_HOOK = Hook(Site("CODE_decompress_gfx_file", 0x02), 11, JML)
FILE_ROW_CODE = "CODE_AddedGraphics_FileRow"
FILE_ROW_LENGTH = 102


def _rows_table(
    rom: Rom,
    hook: Hook,
    reads: tuple[tuple[Step, int], ...],
    kind: AddedKind,
) -> tuple[int, int]:
    """The routine ``hook`` reaches, as an image offset, and the address of
    ``kind``'s rows table its ``reads`` agree on; :class:`CannotLocate`
    saying why where they cannot be found."""
    routine = rom.hook(hook.site, JSL)
    tables = listed(
        (rom.step_operand(routine, step) - byte + kind.first * ROW_BYTES, str(step))
        for step, byte in reads
    )
    return rom.offset(routine), agreed(tables, kind.rows_table)


def identify(rom: Rom) -> Identified:
    """Whether ``rom`` holds the feature: a ``JSL`` at the LZ2 hook and at the
    tilemaps', each to a routine whose two reads of its added rows agree. Its
    own: the hooks and the routines; and with MSU-1 data the file rows' hook
    and its routine where :data:`FILE_ROW_HOOK` holds a ``JML``. Its places:
    :data:`LZ2`'s rows table and :data:`TILEMAP`'s, whose rows the readers of
    the added files claim."""
    hooks = (LZ2_HOOK, TILEMAP_HOOK)
    found = hooked(rom, hooks, EXPANDABLE_GRAPHICS.name)
    if found is not None:
        return found
    sites = hook_ranges(rom, hooks)
    try:
        rom.step_operand(rom.hook(TILEMAP_HOOK.site, JSL), TILEMAP_BRANCH)
        lz2, lz2_rows = _rows_table(rom, LZ2_HOOK, ADDED_READS, LZ2)
        tilemap, tilemap_rows = _rows_table(rom, TILEMAP_HOOK, TILEMAP_READS, TILEMAP)
    except CannotLocate as error:
        return Identified(Holding.PARTLY, str(error), sites, sites)
    ranges = (
        *sites,
        (lz2, lz2 + LZ2_SOURCE_LENGTH),
        (tilemap, tilemap + TILEMAP_SOURCE_LENGTH),
    )
    places = {LZ2.rows_table: lz2_rows, TILEMAP.rows_table: tilemap_rows}
    file_hook = rom.site_offset(FILE_ROW_HOOK.site)
    if rom.image[file_hook] == FILE_ROW_HOOK.opcode:
        file_site = (file_hook, file_hook + FILE_ROW_HOOK.displaced)
        file_code = rom.offset(rom.hook(FILE_ROW_HOOK.site, FILE_ROW_HOOK.opcode))
        sites = (*sites, file_site)
        ranges = (*ranges, file_site, (file_code, file_code + FILE_ROW_LENGTH))
    return Identified(Holding.HELD, "", sites, ranges, places)
