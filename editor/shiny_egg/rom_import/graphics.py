"""The Graphics and Tilemaps kinds of the ROM import: every file under
``assets/Graphics/`` and ``assets/Tilemaps/``, as the windows of those names
list them, the Mode 7 character sets under ``assets/Tilemaps/`` among the
graphics (:func:`is_graphics`). One reading of the image serves both.

**The compressed files are found as the game finds them.** The two pointer
tables are where the operands of the ``LDA.l`` instructions that read them
point (:data:`READERS`), less the byte of a row each reads; they must agree.
``CODE_0DF25C`` reads LZ16 rows through the LZ2 table's operand, past its
last row, so the LZ16 table must also follow the LZ2 table. Each row then
leads to a stream, decoded in the format the build compiles that file to
(:class:`yi_tools.packed.Packed`) and bounded by what a 16-bit index reaches:
an LZ2 stream up to its terminator, which must decode to the file's length;
an LZ16 stream for the rows the file holds, as the stream says nothing of its
own length. A stream that does not decode, or decodes to another length,
leaves its file unread, said in the plan.

**LZ2 slots** ``$2C``-``$2F`` (:data:`yi_tools.packed.LZ16_NAMED_LZ2`) are
dead data: LZ16 streams no loader asks for. Their rows are claimed, as the
build writes them, and their streams are not read: nothing a hack puts there
changes the game, and the import leaves them the cartridge's.

**The uncompressed files** are in no table the game reads. The title
screen's skies, logo and islands are found through the operands of the code
that loads them (:data:`TITLE`); the rest are read where the stock cartridge
has them, the fixed addresses the build also places them at (:data:`AT_HOME`).

**The plan** makes every file of the kind the image's: one equal to the
stock cartridge's, one the image's data does not decode for and a dead
slot's put back a project's edit of it; a changed one lands unless the
project holds it already. A graphics file lands as the overlay's indexed PNG, under
the palette of the picture it replaces or the grey ramp; a tilemap as its
raw bytes. Expandable graphics is asked for when the compressed files would
not fit the cartridge's run, by the compile step's own rule (:func:`room`):
the kind's own as the image has them, every other as the project holds it
once the kinds planned before are applied, so Tilemaps prices Graphics'
files too.

Qt-free.
"""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path, PurePosixPath

from shiny_egg import graphics
from shiny_egg.asset_preview import incbin_labels
from shiny_egg.graphics_catalog import (
    MODE7_CHARACTERS,
    GraphicsFile,
    by_relative,
    file_name,
    left_out,
)
from shiny_egg.graphics_layouts import cells, grey_ramp
from shiny_egg.graphics_pictures import write_picture
from shiny_egg.graphics_png import Color, GraphicsError, read_png
from shiny_egg.project import ASSETS_NAME, TARGET, Project
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading
from shiny_egg.tilemap_catalog import RAW
from shiny_egg.wording import quantity
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools import lz2, lz16
from yi_tools.assets import read_state
from yi_tools.features import EXPANDABLE_GRAPHICS, REMOVE_UNUSED_ASSETS, checked
from yi_tools.foreign import CannotLocate, Range, Rom, Site
from yi_tools.level_layout import AfterGraphics
from yi_tools.packed import (
    LZ16_NAMED_LZ2,
    POINTER_TABLES,
    RUN_END,
    Format,
    Packed,
    Room,
    expandable,
    removal,
    run_free_bytes,
    run_layout,
)
from yi_tools.paths import SRC_DIR

LZ2_TABLE, LZ16_TABLE = POINTER_TABLES
#: A pointer table's row: a ``dl``.
POINTER = 3
#: What a plan says of a changed file the project's build leaves out.
LEFT_OUT = f"{REMOVE_UNUSED_ASSETS.name} leaves it out of the build"

#: Each ``LDA.l`` that reads a pointer table, the table, and the byte of a
#: row its operand names.
READERS: tuple[tuple[Site, str, int], ...] = (
    (Site("CODE_decompress_lc_lz2", 0x01), LZ2_TABLE, 0),
    (Site("CODE_decompress_lc_lz2", 0x08), LZ2_TABLE, 2),
    (Site("CODE_lz2_decompress_to_sram", 0x0E), LZ2_TABLE, 0),
    (Site("CODE_lz2_decompress_to_sram", 0x15), LZ2_TABLE, 2),
    (Site("CODE_0DF25C", 0x00), LZ2_TABLE, 0),
    (Site("CODE_0DF25C", 0x07), LZ2_TABLE, 2),
    (Site("CODE_119178", 0x07), LZ2_TABLE, 0),
    (Site("CODE_119178", 0x0E), LZ2_TABLE, 2),
    (Site("CODE_17CDCF", 0x18), LZ2_TABLE, 0),
    (Site("CODE_17CDCF", 0x1F), LZ2_TABLE, 2),
    (Site("CODE_00B509", 0x20), LZ16_TABLE, 0),
    (Site("CODE_00B509", 0x27), LZ16_TABLE, 2),
    (Site("CODE_10E5B2", 0x03), LZ16_TABLE, 0),
    (Site("CODE_10E5B2", 0x0A), LZ16_TABLE, 2),
    (Site("CODE_17CEC1", 0x03), LZ16_TABLE, 0),
    (Site("CODE_17CEC1", 0x0A), LZ16_TABLE, 2),
)
#: The readers Expandable graphics' LZ2 hook replaces with a ``JSL
#: CODE_AddedGraphics_LZ2Source`` and ``NOP``\ s (``docs/yi/added-graphics.md``):
#: in an image that holds the ``JSL`` at the first, the other LZ2 readers
#: locate the table.
HOOKED = (Site("CODE_decompress_lc_lz2", 0x01), Site("CODE_decompress_lc_lz2", 0x08))
#: The ``JSL`` opcode.
JSL = 0x22

#: The reader that reaches LZ16 rows (``$6A``, ``$AD``-``$AF``, by
#: ``DATA_0DF19B``) through the LZ2 table's operand, past its last row.
THROUGH_LZ2 = Site("CODE_0DF25C", 0x00)

#: What an LZ2 stream of unknown bytes may decode to before it is refused:
#: what its 16-bit copy offsets reach.
LZ2_LIMIT = lz2.MAX_SIZE


@dataclass(frozen=True)
class Slot:
    """One row of a pointer table, and the compressed file it holds."""

    table: str
    number: int
    packed: Packed

    @property
    def name(self) -> str:
        """As the Graphics and Tilemaps windows name it: ``LZ2 $2C``."""
        return file_name(self.table, self.number)

    @property
    def dead(self) -> bool:
        """An LZ16 stream in an LZ2 slot, which no loader asks for."""
        return self.packed.relative in LZ16_NAMED_LZ2


@cache
def slots() -> tuple[Slot, ...]:
    """Every row of both tables, as the source lays the run out
    (:func:`yi_tools.packed.run_layout`)."""
    layout = run_layout(SRC_DIR)
    by_label = {label: one for one, labels in layout.streams for label in labels}
    return tuple(
        Slot(table, number, Packed.of(by_label[label]))
        for table in POINTER_TABLES
        for number, label in enumerate(layout.tables[table])
    )


def _rows(table: str) -> int:
    return sum(one.table == table for one in slots())


@cache
def _mode7() -> frozenset[PurePosixPath]:
    """The Mode 7 character sets' raw paths in the assets root: graphics
    files the pointer table files among the tilemaps."""
    return frozenset(
        one.packed.raw_relative
        for one in slots()
        if one.table == LZ2_TABLE and one.number in MODE7_CHARACTERS
    )


def is_graphics(relative: PurePosixPath) -> bool:
    """Whether the file at ``relative``, in the assets root, is a graphics
    file, as the graphics catalogue lists them, rather than a tilemap."""
    return relative.parts[0] == "Graphics" or relative in _mode7()


#: The uncompressed graphics files, which code reaches at fixed addresses
#: (``FXDATA_...`` offsets, DMA sources) that the build never moves, and
#: their sizes. Each is read at the label the source ``incbin``\ s it under
#: (:func:`_home_labels`).
AT_HOME: dict[PurePosixPath, int] = {
    PurePosixPath("Graphics/GFX_520000.bin"): 0x10000,
    PurePosixPath("Graphics/SuperFX/DATA_530000.bin"): 0x8000,
    PurePosixPath("Graphics/SuperFX/DATA_538000.bin"): 0x4000,
    PurePosixPath("Graphics/GFX_53C000.bin"): 0x4000,
    PurePosixPath("Graphics/SuperFX/DATA_540000.bin"): 0x8000,
    PurePosixPath("Graphics/SuperFX/DATA_548000.bin"): 0x8000,
    PurePosixPath("Graphics/SuperFX/DATA_550000.bin"): 0x8000,
    PurePosixPath("Graphics/SuperFX/DATA_558000.bin"): 0x8000,
    PurePosixPath("Graphics/SuperFX/DATA_560000.bin"): 0x8000,
    PurePosixPath("Graphics/GFX_568000.bin"): 0x6800,
    PurePosixPath("Graphics/GFX_56E800.bin"): 0x1800,
    PurePosixPath("Graphics/SuperFX/DATA_570000.bin"): 0x3C00,
    PurePosixPath(f"Graphics/GFX_1BPPFont_{TARGET.romid}.bin"): 0xC00,
    PurePosixPath("Graphics/GFX_1BPPMesaageBoxPictures.bin"): 0x2000,
}


@cache
def _home_labels() -> dict[PurePosixPath, str]:
    """The label each file of :data:`AT_HOME` is at."""
    found = incbin_labels(SRC_DIR, AT_HOME)
    return {path: label for path, (label, _) in found.items()}


#: The title screen's tilemaps and what ``CODE_gm_load_title_screen`` reads
#: them through. The skies: ``DATA_title_screen_tilemap_ptr_table``'s two
#: rows, by its ``LDA.w table+1,y`` and ``LDA.w table,y`` in the data bank
#: the code runs with, the table's own. The logo: an immediate address and
#: bank. The islands: an immediate address and bank, world 6's an immediate
#: distance past worlds 1-5's.
SKY_TABLE = "DATA_title_screen_tilemap_ptr_table"
SKY_READS = ((Site("CODE_178275", 0x0C, 2), 1), (Site("CODE_178275", 0x12, 2), 0))
SKIES = (
    PurePosixPath("Tilemaps/DATA_0FF800.bin"),
    PurePosixPath("Tilemaps/DATA_5F9380.bin"),
)
LOGO = PurePosixPath("Tilemaps/DATA_0FFC80.bin")
LOGO_READS = (Site("CODE_178275", 0x27, 2), Site("CODE_178275", 0x2D, 1))
ISLANDS = (
    PurePosixPath("Tilemaps/DATA_5F9800.bin"),
    PurePosixPath("Tilemaps/DATA_5F9C00.bin"),
)
ISLAND_READS = (
    Site("CODE_178408", 0x06, 2),
    Site("CODE_17841B", 0x1C, 2),
    Site("CODE_1783E6", 0x0B, 2),
)
TITLE = (*SKIES, LOGO, *ISLANDS)


def _title_size(path: PurePosixPath) -> int:
    """A title tilemap's bytes, from its cells
    (:data:`shiny_egg.tilemap_catalog.RAW`)."""
    kind, (width, height) = RAW[path.stem]
    return width * height * kind.cell_bytes


def names() -> dict[PurePosixPath, str]:
    """Every file by its raw path within the assets root, as its window
    names it."""
    found = {one.packed.raw_relative: one.name for one in slots()}
    found.update({one: one.stem for one in AT_HOME})
    found.update({one: one.stem for one in TITLE})
    return found


# -- locating ------------------------------------------------------------------


def tables(rom: Rom) -> dict[str, int]:
    """Where each pointer table is in ``rom``'s image, from its readers
    (those of :data:`HOOKED` left out where the image holds the hook);
    :class:`CannotLocate` when one's code is not stock's or they disagree."""
    found: dict[str, dict[int, list[str]]] = {table: {} for table in POINTER_TABLES}
    hooked = rom.image[rom.site_offset(HOOKED[0])] == JSL
    for site, table, byte in READERS:
        if hooked and site in HOOKED:
            continue
        at = rom.offset(rom.operand(site) - byte)
        found[table].setdefault(at, []).append(str(site))
    out: dict[str, int] = {}
    for table in POINTER_TABLES:
        if table == LZ16_TABLE:
            past = out[LZ2_TABLE] + _rows(LZ2_TABLE) * POINTER
            found[table].setdefault(past, []).append(
                f"{THROUGH_LZ2} past {LZ2_TABLE}'s last row"
            )
        if len(found[table]) > 1:
            said = "; ".join(
                f"{', '.join(sites)} at image offset ${at:X}"
                for at, sites in found[table].items()
            )
            raise CannotLocate(f"the readers of {table} disagree: {said}")
        out[table] = next(iter(found[table]))
        if out[table] + _rows(table) * POINTER > rom.size:
            raise CannotLocate(f"{table} runs past the image's end")
    return out


def _pointer(image: bytes, at: int) -> int:
    return int.from_bytes(image[at : at + POINTER], "little")


class _WrongLength(ValueError):
    """A stream that decodes whole to a length the file cannot take, with
    the range it read."""

    def __init__(self, message: str, reached: Range) -> None:
        super().__init__(message)
        self.reached = reached


def decode(rom: Rom, address: int, format: Format, size: int) -> tuple[bytes, Range]:
    """The file of ``size`` bytes the stream at bus ``address`` holds in
    ``format``, and the image range the decoder reads. ``ValueError`` for a
    stream that does not decode within what a 16-bit index reaches,
    :class:`_WrongLength` for one that decodes to another length."""
    at, data = rom.stream(address)
    if format is Format.LZ2:
        raw, end = lz2.decode(data, LZ2_LIMIT)
        if len(raw) != size:
            raise _WrongLength(
                f"its stream decodes to {len(raw):,} bytes and the file is {size:,}",
                (at, at + end),
            )
    else:
        raw, end = lz16.decode(data, size // lz16.ROW_BYTES)
    return raw, (at, at + end)


@dataclass(frozen=True)
class _Shape:
    """The stock cartridge's compressed files: each slot's length, and the
    dead slots' streams as it places them."""

    sizes: Mapping[Slot, int]
    dead: tuple[Range, ...]


_SHAPES: dict[bytes, _Shape] = {}


def _shape(rom: Rom) -> _Shape:
    """The shape of ``rom``'s stock cartridge, its streams measured from one
    start to the next in the image the source lays out."""
    key = hashlib.sha1(rom.stock_image).digest()
    if key in _SHAPES:
        return _SHAPES[key]
    stock = Rom.stock(rom.stock_image, rom.labels)
    at = tables(stock)
    starts = {
        one: stock.offset(_pointer(stock.image, at[one.table] + one.number * POINTER))
        for one in slots()
    }
    ends = sorted({*starts.values(), stock.stock_offset(RUN_END)})
    sizes: dict[Slot, int] = {}
    dead: list[Range] = []
    for one, start in starts.items():
        end = ends[ends.index(start) + 1]
        if one.dead:
            dead.append((start, end))
            continue
        sizes[one] = len(one.packed.decode(stock.image[start:end]))
    shape = _Shape(sizes, tuple(dead))
    _SHAPES[key] = shape
    return shape


@dataclass(frozen=True)
class _Found:
    """Both kinds' files read out of one image."""

    #: Each file's bytes, or why it cannot be read.
    files: Mapping[PurePosixPath, bytes | str]
    #: The ranges each file's reading claims.
    claims: Mapping[PurePosixPath, tuple[Range, ...]]
    #: The table readers' operands and the dead slots' rows.
    shared: tuple[Range, ...]
    #: The stock cartridge's dead streams.
    dead: tuple[Range, ...]


_FOUND: OrderedDict[bytes, _Found] = OrderedDict()
_LOCK = threading.Lock()
#: Images whose reading is kept: an import's, the stock one, a build's.
_KEPT = 4


def found(rom: Rom) -> _Found:
    """Both kinds' files out of ``rom``, read once for the two kinds;
    :class:`CannotLocate` when the pointer tables cannot be found."""
    key = hashlib.sha1(rom.image).digest() + hashlib.sha1(rom.stock_image).digest()
    with _LOCK:
        if key in _FOUND:
            _FOUND.move_to_end(key)
            return _FOUND[key]
        reading = _read(rom)
        _FOUND[key] = reading
        while len(_FOUND) > _KEPT:
            _FOUND.popitem(last=False)
        return reading


def _read(rom: Rom) -> _Found:
    shape = _shape(rom)
    at = tables(rom)
    files: dict[PurePosixPath, bytes | str] = {}
    claims: dict[PurePosixPath, tuple[Range, ...]] = {}
    shared: list[Range] = [rom.operand_span(site) for site, _, _ in READERS]
    for one in slots():
        row = at[one.table] + one.number * POINTER
        rows = (row, row + POINTER)
        if one.dead:
            shared.append(rows)
            continue
        relative = one.packed.raw_relative
        address = _pointer(rom.image, row)
        try:
            raw, reached = decode(rom, address, one.packed.format, shape.sizes[one])
        except _WrongLength as error:
            files[relative] = str(error)
            claims[relative] = (rows, error.reached)
            continue
        except CannotLocate as error:
            files[relative] = f"its pointer leads nowhere: {error}"
            claims[relative] = (rows,)
            continue
        except ValueError as error:
            files[relative] = (
                f"its stream at ${address:06X} does not decode as "
                f"{one.packed.format.value.upper()}: {error}"
            )
            claims[relative] = (rows,)
            continue
        files[relative] = raw
        claims[relative] = (rows, reached)
    labels = _home_labels()
    for relative, size in AT_HOME.items():
        start = rom.offset(rom.address(labels[relative]))
        files[relative] = rom.image[start : start + size]
        claims[relative] = ((start, start + size),)
    for relative, (address, sites) in _title(rom).items():
        if isinstance(address, str):
            files[relative] = address
            continue
        size = _title_size(relative)
        try:
            start = rom.offset(address)
            if start + size > rom.size:
                raise CannotLocate(f"${address:06X} runs past the image's end")
        except CannotLocate as error:
            files[relative] = f"cannot be located: {error}"
            continue
        files[relative] = rom.image[start : start + size]
        claims[relative] = (*sites, (start, start + size))
    return _Found(files, claims, tuple(shared), shape.dead)


def _title(rom: Rom) -> dict[PurePosixPath, tuple[int | str, tuple[Range, ...]]]:
    """Each title tilemap's bus address, or why its code cannot be read;
    and the ranges its locating read."""
    out: dict[PurePosixPath, tuple[int | str, tuple[Range, ...]]] = {}
    try:
        table_bank = rom.address(SKY_TABLE) & 0xFF0000
        found_at = {rom.operand(site) - byte for site, byte in SKY_READS}
        if len(found_at) > 1:
            raise CannotLocate(
                f"the readers of {SKY_TABLE} disagree: "
                + ", ".join(str(site) for site, _ in SKY_READS)
            )
        table = rom.offset(table_bank | found_at.pop())
        operands = tuple(rom.operand_span(site) for site, _ in SKY_READS)
        for row, relative in enumerate(SKIES):
            at = table + row * POINTER
            out[relative] = (_pointer(rom.image, at), (*operands, (at, at + POINTER)))
    except CannotLocate as error:
        out.update(dict.fromkeys(SKIES, (f"cannot be located: {error}", ())))
    try:
        low, bank = (rom.operand(site) for site in LOGO_READS)
        out[LOGO] = (
            bank << 16 | low,
            tuple(rom.operand_span(site) for site in LOGO_READS),
        )
    except CannotLocate as error:
        out[LOGO] = (f"cannot be located: {error}", ())
    try:
        low, bank, past = (rom.operand(site) for site in ISLAND_READS)
        spans = tuple(rom.operand_span(site) for site in ISLAND_READS)
        first = (bank & 0xFF) << 16 | low
        for relative, address in zip(ISLANDS, (first, first + past), strict=True):
            out[relative] = (address, spans)
    except CannotLocate as error:
        out.update(dict.fromkeys(ISLANDS, (f"cannot be located: {error}", ())))
    return out


# -- the kinds -----------------------------------------------------------------


@dataclass(frozen=True)
class Files:
    """One kind's files, by raw path within the assets root: their bytes,
    or why they cannot be read."""

    files: Mapping[PurePosixPath, bytes | str]


@dataclass(frozen=True)
class _Payload:
    """What a kind's plan writes, and the files of its folder the project's
    build leaves out, which it neither imports nor compares."""

    staged: dict[Path, bytes | None]
    left_out: frozenset[PurePosixPath]


def _overlay(relative: PurePosixPath) -> Path:
    return Path(ASSETS_NAME, *relative.parts)


class _Kind:
    """The files of one window: the graphics files, or the tilemaps."""

    id: str
    title: str
    graphics: bool

    def owns(self, relative: PurePosixPath) -> bool:
        """Whether the file at ``relative``, in the assets root, is this
        kind's."""
        return is_graphics(relative) is self.graphics

    def read(self, rom: Rom) -> Reading:
        reading = found(rom)
        mine = {
            relative: data
            for relative, data in reading.files.items()
            if self.owns(relative)
        }
        claims = [*reading.shared]
        for relative, ranges in reading.claims.items():
            if self.owns(relative):
                claims += ranges
        return Reading(Files(mine), tuple(claims), self._homes(reading))

    def _homes(self, reading: _Found) -> tuple[Range, ...]:
        return ()

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        lands: list[Item] = []
        skipped: list[Item] = []
        replaces: list[Path] = []
        staged: dict[Path, bytes | None] = {}
        named = names()
        mine: Files = theirs.content  # type: ignore[assignment]
        cartridge: Files = stock.content  # type: ignore[assignment]
        gone = frozenset(one.path for one in left_out(view.project))
        for relative in sorted(self._dead()):
            held = [path for path in self._paths(view, relative) if view.holds(path)]
            if held:
                staged.update(dict.fromkeys(held))
                replaces += held
                lands.append(Item(named[relative], f"{PUT_BACK}: no loader reads it"))
        for relative, data in sorted(mine.files.items()):
            subject = named[relative]
            if relative in gone:
                if data != cartridge.files[relative]:
                    skipped.append(Item(subject, f"{LEFT_OUT}: not imported"))
                continue
            held = [path for path in self._paths(view, relative) if view.holds(path)]
            if isinstance(data, str):
                skipped.append(Item(subject, f"cannot be read: {data}"))
                staged.update(dict.fromkeys(held))
                replaces += held
                continue
            if data == cartridge.files[relative]:
                if held:
                    staged.update(dict.fromkeys(held))
                    replaces += held
                    lands.append(Item(subject, PUT_BACK))
                continue
            if self._now(view, relative) == data:
                continue
            staged.update(self._stage(view, relative, data))
            replaces += held
            lands.append(Item(subject, self._detail(view, relative, data)))
        features, problems = (), ()
        if staged:
            features, problems = needs(view, self.owns, mine.files, cartridge.files)
        return KindPlan(
            lands=tuple(lands),
            skipped=tuple(skipped),
            replaces=tuple(replaces),
            features=features,
            problems=problems,
            payload=_Payload(staged, gone),
        )

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        for path, data in plan.payload.staged.items():  # type: ignore[attr-defined]
            workspace.stage(path, data)

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        named = names()
        out = []
        gone = plan.payload.left_out  # type: ignore[attr-defined]
        # A file the image's own data could not be read for is the
        # cartridge's. A file the build leaves out is not compared: its row
        # reads its stand-in.
        for relative, data in sorted(theirs.files.items()):  # type: ignore[attr-defined]
            if relative in gone:
                continue
            if isinstance(data, str):
                data = stock.files[relative]  # type: ignore[attr-defined]
            other = built.files.get(relative)  # type: ignore[attr-defined]
            if isinstance(other, str):
                out.append(f"{named[relative]}: the build's cannot be read: {other}")
            elif other != data:
                out.append(f"{named[relative]}: differs")
        return tuple(out)

    def _dead(self) -> set[PurePosixPath]:
        """The dead slots' files of this kind, which no reading holds."""
        return {
            one.packed.raw_relative
            for one in slots()
            if one.dead and self.owns(one.packed.raw_relative)
        }

    # What differs between the two kinds.

    def _paths(self, view: WorkspaceView, relative: PurePosixPath) -> tuple[Path, ...]:
        return (_overlay(relative),)

    def _now(self, view: WorkspaceView, relative: PurePosixPath) -> bytes:
        return view.read_file(_overlay(relative))

    def _stage(
        self, view: WorkspaceView, relative: PurePosixPath, data: bytes
    ) -> dict[Path, bytes | None]:
        return {_overlay(relative): data}

    def _detail(self, view: WorkspaceView, relative: PurePosixPath, data: bytes) -> str:
        stock = view.project.stock(_overlay(relative))
        differ = sum(one != other for one, other in zip(data, stock, strict=True))
        return f"{quantity(differ, 'byte')} of {len(data):,} changed"


class Graphics(_Kind):
    """The files of the Graphics window, each landing as the overlay's
    indexed PNG."""

    id = "graphics"
    title = "Graphics"
    graphics = True

    def _homes(self, reading: _Found) -> tuple[Range, ...]:
        return reading.dead

    @staticmethod
    def _file(view: WorkspaceView, relative: PurePosixPath) -> GraphicsFile:
        return by_relative(view.project)[_overlay(relative)]

    def _paths(self, view, relative):
        file = self._file(view, relative)
        return (file.picture_relative, file.relative)

    def _now(self, view, relative):
        try:
            return graphics.raw(view, self._file(view, relative))
        except GraphicsError:
            # An unreadable picture is replaced.
            return b""

    def _stage(self, view, relative, data):
        file = self._file(view, relative)
        staged: dict[Path, bytes | None] = {
            file.picture_relative: write_picture(
                file, file.layout.decode(data), _palette(view, file)
            )
        }
        if view.holds(file.relative):
            staged[file.relative] = None
        return staged

    def _detail(self, view, relative, data):
        file = self._file(view, relative)
        theirs = cells(file.layout, file.layout.decode(data), file.size)
        stock = cells(file.layout, graphics.baseline(view.project, file), file.size)
        differ = sum(one != other for one, other in zip(theirs, stock, strict=True))
        return f"{quantity(differ, 'tile')} changed"


def _palette(view: WorkspaceView, file: GraphicsFile) -> list[Color]:
    """The palette a picture is written under: that of the picture it
    replaces, else the grey ramp."""
    if view.holds(file.picture_relative):
        try:
            hint = read_png(view.read_file(file.picture_relative)).palette
        except GraphicsError:
            hint = b""
        if hint:
            return [tuple(hint[at : at + 3]) for at in range(0, len(hint), 3)]
    return list(grey_ramp(file.layout))


class Tilemaps(_Kind):
    """The files of the Tilemaps window, each landing as its raw bytes."""

    id = "tilemaps"
    title = "Tilemaps"
    graphics = False


GRAPHICS = Graphics()
TILEMAPS = Tilemaps()


# -- room ----------------------------------------------------------------------


def needs(
    view: WorkspaceView,
    owns: Callable[[PurePosixPath], bool],
    theirs: Mapping[PurePosixPath, bytes | str],
    stock: Mapping[PurePosixPath, bytes | str],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The features the import of ``theirs``, the files of the kind that
    ``owns`` them, needs that the project as ``view`` reads it has off, and
    why it would not build even with them."""
    project = view.project
    raws = _after(view, owns, theirs, stock)
    on = expandable(project.feature_state)
    need = room(project, raws, expandable=False).over > 0
    features = (EXPANDABLE_GRAPHICS.id,) if need and not on else ()
    if not (need or on):
        return features, ()
    found = room(project, raws, expandable=True)
    if found.over <= 0:
        return features, ()
    return features, (
        f"the compressed graphics and tilemaps need {found.over:,} bytes more "
        f"than the {found.room:,} the cartridge has for them with "
        f"{EXPANDABLE_GRAPHICS.name}",
    )


def _after(
    view: WorkspaceView,
    owns: Callable[[PurePosixPath], bool],
    theirs: Mapping[PurePosixPath, bytes | str],
    stock: Mapping[PurePosixPath, bytes | str],
) -> dict[Packed, bytes]:
    """Each compressed file the project would hold after the import, as a
    build reads it: of the kind that ``owns`` it, the image's where it was
    read and changed, every other the cartridge's; elsewhere the project's
    own edit, and each file the project added (no image has one). Files
    left the cartridge's are left out."""
    files = by_relative(view.project)
    out: dict[Packed, bytes] = {
        Packed.of(file.stream): graphics.raw(view, file)
        for file in set(files.values())
        if file.added
    }
    for one in slots():
        relative = one.packed.raw_relative
        if owns(relative):
            data = theirs.get(relative)
            if isinstance(data, bytes) and data != stock[relative]:
                out[one.packed] = data
            continue
        path = _overlay(relative)
        file = files.get(path)
        if file is not None and view.holds(file.picture_relative):
            out[one.packed] = graphics.raw(view, file)
        elif view.holds(path):
            out[one.packed] = view.read_file(path)
    return out


#: Stream sizes already measured, by the file, its bytes' SHA-1 and whether
#: the smallest stream was asked for.
_MEASURED: dict[tuple[PurePosixPath, str, bool], int] = {}


def room(project: Project, raws: Mapping[Packed, bytes], expandable: bool) -> Room:
    """What the compressed files need, ``raws`` in place of the extracted
    ones, against their run, by the compile step's rule
    (:meth:`yi_tools.packed.Packed.stream`): an edited file at its smallest
    stream, an unedited one at the cartridge's, or with ``expandable`` at
    its smallest too. Those are measured only when the cartridge's would not
    fit, as each costs an encoding. A file the project added (among ``raws``
    with no extraction record) counts only with ``expandable``, at its
    smallest: a build without Expandable graphics refuses it rather than
    pricing it."""
    state = read_state(project.assets).compressed
    added = {one: data for one, data in raws.items() if one.relative not in state}
    raws = {one: data for one, data in raws.items() if one not in added}
    grown = (
        sum(_measure(one, data, None, True) for one, data in added.items())
        if expandable
        else 0
    )
    features = project.feature_state
    gone = removal(project.source, features).streams
    packed = [one.packed for one in slots() if one.packed.relative not in gone]
    shipped = sum(state[one.relative].shipped for one in packed)
    free = run_free_bytes(project.source, project.assets, features)
    edited = {
        one: data
        for one, data in raws.items()
        if hashlib.sha1(data).hexdigest() != state[one.relative].sha1
    }
    used = grown + sum(
        _measure(one, edited[one], None, True)
        if one in edited
        else state[one.relative].shipped
        for one in packed
    )
    found = Room(used, shipped, free, expandable)
    if not expandable or found.over <= 0:
        return found
    used = grown
    for one in packed:
        if one in edited:
            used += _measure(one, edited[one], None, True)
            continue
        raw = (project.assets / one.raw_relative).read_bytes()
        cartridge = (
            (project.assets / one.shipped_relative).read_bytes()
            if one.format.keeps_shipped
            else None
        )
        used += _measure(one, raw, cartridge, False)
    return Room(used, shipped, free, expandable)


def _measure(one: Packed, raw: bytes, shipped: bytes | None, edited: bool) -> int:
    key = (one.relative, hashlib.sha1(raw).hexdigest(), edited)
    if key not in _MEASURED:
        _MEASURED[key] = len(one.compile(raw, shipped, edited, smallest=True))
    return _MEASURED[key]


def after_graphics(view: WorkspaceView) -> AfterGraphics:
    """The room the compressed graphics and tilemaps leave the level data in
    a build with Expandable levels and Expandable graphics, as the project
    would hold them once the kinds planned so far are applied: the build's
    own compile step over the project as saved, with Expandable graphics on
    whether or not it is yet (:func:`shiny_egg.graphics.compiled_with`),
    each file ``view`` holds measured again as ``view`` reads it."""
    project = view.project
    features = (*project.feature_state, EXPANDABLE_GRAPHICS.id)
    compiled, end = graphics.compiled_with(project, checked(features))
    state = read_state(project.assets).compressed
    sizes = {}
    for one, raw in _after(view, lambda _: False, {}, {}).items():
        if one.relative not in compiled.sizes:
            continue
        if (
            one.relative in compiled.added
            or hashlib.sha1(raw).hexdigest() != state[one.relative].sha1
        ):
            sizes[one.relative] = _measure(one, raw, None, True)
            continue
        shipped = (
            (project.assets / one.shipped_relative).read_bytes()
            if one.format.keeps_shipped
            else None
        )
        sizes[one.relative] = _measure(one, raw, shipped, False)
    return AfterGraphics.of(compiled.resized(sizes).room, end)
