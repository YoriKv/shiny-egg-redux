"""Every file the cartridge holds compressed, and how the build compiles it.

The source ``incbin``\\ s each one by the name of its stream --
``Graphics/GFX_573C00.lz2`` -- and the assets root keeps it decompressed,
under the same path with a ``.bin`` suffix, because that is the form a person
or the editor changes. The build compiles each back into the stream the
source names, in a directory of its own that the assembler reaches through the
include path (:func:`compile_assets`).

==========  ===============================================  ============
format      decoder                                          stored
==========  ===============================================  ============
LC_LZ2      ``CODE_lz2_decompress`` (:mod:`yi_tools.lz2`)    raw only
LC_LZ16     ``CODE_lz16_decompress`` (:mod:`yi_tools.lz16`)  raw + shipped
==========  ===============================================  ============

**The format is the file's extension**, except for the streams the source
names ``.lz2`` that are LZ16 (:data:`LZ16_NAMED_LZ2`).

**Byte-exactness.** A raw file whose SHA-1 is still the one extraction
recorded is unedited, and compiles to the cartridge's own stream: an LZ2 file
by :func:`yi_tools.lz2.encode`, the packer's parse, which reproduces every
shipped LZ2 stream, so LZ2 files are stored raw only; an LZ16 file by the
shipped stream extraction keeps under :data:`~yi_tools.assets.SHIPPED`,
because no LZ16 encoder here reproduces them. An edited file is encoded as
small as the codec can: it cannot match the cartridge, and it has to fit.

**Room.** The source places every compressed stream back to back in one run
(:data:`RUN_FILE`) that the shipped streams fill to the byte, and the pointer
tables follow by label, so a file may grow only by what others shrink.
:func:`compile_assets` refuses a total past the room by naming the files that
grew, before the assembler would fail at the address.

**Expandable graphics** (:data:`yi_tools.features.EXPANDABLE_GRAPHICS`) makes
room: with it on, an unedited file compiles to its smallest stream as well,
and the run may use the free bytes after it (:func:`free_bytes`). With
Expandable levels on too, the level data has what the streams leave
(:meth:`Room.end`, :class:`yi_tools.level_layout.AfterGraphics`).

**Remove unused assets** (:data:`yi_tools.features.REMOVE_UNUSED_ASSETS`)
leaves out the files :mod:`yi_tools.unused_assets` declares (:func:`removal`):
they are not compiled, the run is laid out without them (:func:`run_layout`)
and starts where they no longer are, and their bytes count among the free
bytes after it (:func:`run_free_bytes`). The build shadows each with a file of
no bytes and points each removed row at its stand-in (:func:`write_removal`).

**Added files** (:mod:`yi_tools.added_graphics`): with Expandable graphics on,
the LZ16 files, LZ2 files and tilemaps the source's records file declares are
compiled too, each from its raw file as an edited file of its format is, and
laid out after the cartridge's last stream, their rows after the LZ16 table's
(:func:`added`). With MSU-1 data on too the LZ16 and LZ2 files are in its data
file instead, stored decoded: they are not compiled or in the run, and their
rows are file rows; the tilemaps are streams still
(:func:`yi_tools.added_graphics.in_run`).

**The stream store** (:data:`STORE_VARIABLE`): a folder that environment
variable names holds compiled streams by content key, shared by every compile
step that is told of it. A step whose own cache cannot serve a file takes the
stream from the store before encoding it, and puts each stream it encodes
there; steps that miss one key together wait for the one that encodes it.
Unset, nothing is written outside the output directory. The test
suites set it, so a run's builds encode each stream once.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path, PurePosixPath

from yi_tools import added_graphics, asm_lex, lz2, lz16
from yi_tools.added_graphics import AddedFile
from yi_tools.assets import (
    EXTRACT,
    SHIPPED,
    AssetError,
    Sizes,
    declared_number,
    free_bytes_span,
    missing_text,
    read_state,
)
from yi_tools.features import EXPANDABLE_GRAPHICS, REMOVE_UNUSED_ASSETS
from yi_tools.file_lock import try_lock, unlock
from yi_tools.paths import GAME_FOLDER
from yi_tools.unused_assets import (
    LZ2_TABLE,
    LZ16_TABLE,
    RemovedSlot,
    removed_files,
    removed_slots,
)

#: Compiled streams and their manifest, inside a build's output directory:
#: the cartridge's rule, and Expandable graphics' (:func:`compiled_dir`).
COMPILED_DIR = ".compiled"
EXPANDED_DIR = ".compiled-expandable"
_MANIFEST = "manifest.json"

#: The environment variable that names the stream store, the folder of
#: compiled streams by content key that compile steps share.
STORE_VARIABLE = "YI_STREAM_STORE"
#: How often a step waiting for another to encode a stream looks again, in
#: seconds.
CLAIM_POLL = 0.05

#: Files the compile step works on at once. A warm step is bound by each
#: file's round trip to the disk, most so across the WSL boundary; encoding
#: holds the GIL, so more workers do not speed a cold one.
WORKERS = 4

#: What a raw file is called in place of its stream's extension.
RAW_SUFFIX = ".bin"

#: Where the source places the run of compressed streams, within the game
#: folder, and the define there that counts the free bytes after it.
RUN_FILE = "Banks/Bank57.asm"
FREE_BYTES_DEFINE = "Define_YI_CompressedStreams_FreeBytes"
#: The labels at the run's first stream and one past its last. The first
#: stream is not at a fixed address: Remove unused assets starts the run at
#: the bank's first byte.
RUN_START = "DATA_compressed_streams_start"
RUN_END = "DATA_compressed_streams_end"
#: The label the fill after the run ends at, which nothing before moves, and
#: the byte it is filled with (:func:`run_layout`).
FILL_END = "DATA_5F9380"
FILL_BYTE = 0xFF
#: Where the pointer tables that address each stream are, within the game
#: folder, and their labels.
POINTER_FILE = "Banks/Bank06.asm"
POINTER_TABLES = (LZ2_TABLE, LZ16_TABLE)
#: Where the build writes what Remove unused assets needs, inside its output
#: directory: a file of no bytes at each removed file's path, and
#: :data:`STAND_INS`, which the source includes for the pointer rows.
REMOVED_DIR = ".unused-assets"
STAND_INS = "RemoveUnusedAssets/StandIns.asm"


class Format(Enum):
    LZ2 = "lz2"
    LZ16 = "lz16"

    @property
    def keeps_shipped(self) -> bool:
        """Whether the shipped stream is kept beside the raw file: only where
        the encoder does not reproduce it."""
        return self is Format.LZ16


#: Streams the source names ``.lz2`` that are LZ16: the four orphaned files
#: in the LZ2 pointer table's slots ``$2C``-``$2F`` (``DATA_589AE6`` in
#: ``Banks/Bank57.asm``), which no LZ2 loader reaches and which decode only as
#: LZ16.
LZ16_NAMED_LZ2 = frozenset(
    PurePosixPath(f"Graphics/GFX_{address}.lz2")
    for address in ("589AE6", "589D4F", "589FC4", "58A2CD")
)

#: The extensions of a compressed stream's name, in lower case.
_PACKED_SUFFIXES = (".lz2", ".lz16")


@dataclass(frozen=True)
class Packed:
    """One compressed file."""

    #: The path the source ``incbin``\\ s, which the compiled stream takes.
    relative: PurePosixPath
    format: Format

    @classmethod
    def of(cls, relative: PurePosixPath) -> Packed:
        """The compressed file the source names ``relative``: its format is
        the extension, but for :data:`LZ16_NAMED_LZ2`."""
        if relative in LZ16_NAMED_LZ2:
            return cls(relative, Format.LZ16)
        return cls(relative, Format(relative.suffix[1:].lower()))

    @property
    def raw_relative(self) -> PurePosixPath:
        """Where the raw form lives in the assets root."""
        return self.relative.with_suffix(RAW_SUFFIX)

    @property
    def shipped_relative(self) -> PurePosixPath:
        """Where the shipped stream lives in the assets root, for a format
        that keeps one."""
        return PurePosixPath(SHIPPED) / self.relative

    def decode(self, stream: bytes) -> bytes:
        """The raw form of a whole shipped stream; :class:`ValueError` if the
        stream is not exactly one structure of this format."""
        if self.format is Format.LZ2:
            raw, end = lz2.decode(stream)
        else:
            raw, end = lz16.decode(stream, lz16.rows_in(stream))
        if end != len(stream):
            raise ValueError(
                f"{self.relative}: the {self.format.value} structure is "
                f"{end} of its {len(stream)} bytes"
            )
        return raw

    def compile(
        self, raw: bytes, shipped: bytes | None, edited: bool, smallest: bool = False
    ) -> bytes:
        """The stream for ``raw``: the cartridge's if it is not ``edited``,
        else the smallest encoding. With ``smallest`` an unedited file takes
        the smallest too, the cartridge's stream among the candidates."""
        if self.format is Format.LZ2:
            if not (edited or smallest):
                return lz2.encode(raw)
            return min(lz2.encode(raw), lz2.encode_smallest(raw), key=len)
        if edited:
            return lz16.encode(raw)
        assert shipped is not None
        return min(shipped, lz16.encode(raw), key=len) if smallest else shipped

    def stream(
        self, raw: bytes, shipped: bytes | None, sha1: str, smallest: bool
    ) -> bytes:
        """The stream the compile step writes for ``raw``, whose file
        extraction recorded as ``sha1``: :meth:`compile`, edited when the
        bytes are not those extraction read. The one rule for a build and
        for the editor's preview of an edit not yet saved."""
        edited = hashlib.sha1(raw).hexdigest() != sha1
        return self.compile(raw, shipped, edited, smallest)


def registry(
    src_dir: Path, features: Sequence[str] = ()
) -> dict[PurePosixPath, Packed]:
    """Every compressed file the source ``incbin``\\ s, by that path, and with
    Expandable graphics among ``features`` each file it adds
    (:func:`added`). Without ``features``, the cartridge's files: what
    extraction cuts."""
    found: dict[PurePosixPath, Packed] = {}
    for asm in sorted((src_dir / GAME_FOLDER).rglob("*.asm")):
        for path in asm_lex.incbins(asm.read_text(encoding="utf-8", errors="replace")):
            relative = PurePosixPath(path)
            if relative.suffix.lower() in _PACKED_SUFFIXES:
                found[relative] = Packed.of(relative)
    for one in streamed(src_dir, features):
        found[one.relative] = Packed(one.relative, Format(one.kind.suffix))
    return found


def added(src_dir: Path, features: Sequence[str]) -> tuple[AddedFile, ...]:
    """The graphics files a build of ``src_dir`` with ``features`` adds: those its
    records file declares (:func:`yi_tools.added_graphics.read`) with
    Expandable graphics on, else none; a build without it that declares
    one fails the assembly."""
    if not expandable(features):
        return ()
    return added_graphics.read(src_dir)


def streamed(src_dir: Path, features: Sequence[str]) -> tuple[AddedFile, ...]:
    """The added files a build of ``src_dir`` with ``features`` compiles and
    places in the run (:func:`added`): all but those the MSU-1 data file
    holds (:func:`yi_tools.added_graphics.in_run`)."""
    return added_graphics.in_run(added(src_dir, features), features)


def _codec_digest() -> str:
    """What a compiled stream depends on besides its inputs: the code that
    made it."""
    digest = hashlib.sha1()
    for source in CODEC_SOURCES:
        digest.update(source.read_bytes())
    return digest.hexdigest()


#: The source files :func:`_codec_digest` reads. A frozen app keeps its modules
#: compiled in an archive, so its build ships these beside it
#: (``packaging/build.py``).
CODEC_SOURCES = (Path(lz2.__file__), Path(lz16.__file__), Path(__file__))


@dataclass(frozen=True)
class Room:
    """What the compiled streams need, and what the run they are placed in
    holds."""

    #: The compiled streams' total, the added files' included where the run
    #: holds them.
    used: int
    #: The shipped streams' total: the run as the cartridge fills it. An
    #: added file ships none.
    shipped: int
    #: The free bytes after the run (:func:`free_bytes`).
    free: int
    #: Whether the run may use the free bytes: Expandable graphics is on.
    expandable: bool

    @property
    def room(self) -> int:
        return self.shipped + (self.free if self.expandable else 0)

    @property
    def over(self) -> int:
        """The bytes the streams need past the room; none or fewer fits."""
        return self.used - self.room

    def end(self, fill_end: int) -> int:
        """The bus address the streams end at, the run's fill ending at
        ``fill_end`` (:func:`fill_end`): the run and its free bytes are
        :attr:`shipped` and :attr:`free` bytes together, in banks of
        ``$40-$5F``, whose 64 KB follow each other on the bus."""
        return fill_end - self.shipped - self.free + self.used


@dataclass
class Compiled:
    """One compile step."""

    #: The directory the assembler's include path reaches the streams through.
    root: Path
    #: What the streams need and what their run has.
    room: Room
    #: The files compiled afresh this time; the rest came from the cache.
    compiled: list[PurePosixPath] = field(default_factory=list)
    reused: int = 0
    #: Each stream's size beside what extraction recorded for its file; an
    #: added file's record is :attr:`AddedFile.sizes`.
    sizes: dict[PurePosixPath, tuple[int, Sizes]] = field(default_factory=dict)
    #: The added files among :attr:`sizes`, by the stream's path.
    added: dict[PurePosixPath, AddedFile] = field(default_factory=dict)

    def resized(self, sizes: Mapping[PurePosixPath, int]) -> Compiled:
        """This step with the streams of ``sizes`` that size instead: what
        a step over those streams measures, for :func:`check_room`."""
        found = {
            relative: (sizes.get(relative, size), expected)
            for relative, (size, expected) in self.sizes.items()
        }
        used = sum(size for size, _ in found.values())
        return replace(self, room=replace(self.room, used=used), sizes=found)


def expandable(features: Sequence[str]) -> bool:
    """Whether ``features`` has Expandable graphics on."""
    return EXPANDABLE_GRAPHICS.on(features)


def compiled_dir(features: Sequence[str]) -> str:
    """The cache a build with ``features`` on compiles into, inside its output
    directory. Each rule keeps its own, so switching the feature encodes
    nothing again."""
    return EXPANDED_DIR if expandable(features) else COMPILED_DIR


def free_bytes(src_dir: Path) -> int:
    """The free bytes after the run of compressed streams, as the source
    declares them (:data:`FREE_BYTES_DEFINE` in :data:`RUN_FILE`)."""
    path = src_dir / GAME_FOLDER / RUN_FILE
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise AssetError(f"{path} is missing from the source") from None
    return declared_number(text, FREE_BYTES_DEFINE, path)


def fill_end(src_dir: Path) -> int:
    """The bus address of :data:`FILL_END`, where the fill after the run
    ends: the address :data:`RUN_FILE` places the cartridge's free bytes at,
    and :func:`free_bytes` more."""
    path = src_dir / GAME_FOLDER / RUN_FILE
    text = path.read_text(encoding="utf-8", errors="replace")
    return free_bytes_span(text, FREE_BYTES_DEFINE, path)[1]


#: A line inside the run that places no byte, besides a define's assignment.
_BANKCROSS = re.compile(r"\s*check\s+bankcross\s+\w+\s*", re.IGNORECASE)


@dataclass(frozen=True)
class RunLayout:
    """How the source lays the run of compressed streams out: each stream in
    the order it is placed, with the labels at its start, and each pointer
    table's entries as the labels they name (:func:`run_layout`)."""

    streams: tuple[tuple[PurePosixPath, tuple[str, ...]], ...]
    #: A row is the label of the stream it names, or an added file's file
    #: row, the number the build writes
    #: (:data:`yi_tools.added_graphics.FILE_ROW` over its offset in the
    #: MSU-1 data file).
    tables: dict[str, tuple[str | int, ...]]

    def lay_out(
        self, streams: Mapping[PurePosixPath, bytes], start: int, end: int
    ) -> tuple[bytes, dict[str, bytes]]:
        """The bytes from bus address ``start`` (:data:`RUN_START`) up to
        ``end`` (:data:`FILL_END`) as the assembler places ``streams``: back
        to back in the source's order, then :data:`FILL_BYTE` up to ``end``;
        and each pointer table as its ``dl`` entries, each the address of the
        stream its label is at, or a file row as it is. :class:`ValueError`
        for streams that pass ``end``."""
        run = bytearray()
        at: dict[str, int] = {}
        for relative, labels in self.streams:
            for label in labels:
                at[label] = start + len(run)
            run += streams[relative]
        if start + len(run) > end:
            raise ValueError(
                f"the compressed streams are {len(run):,} bytes, past the "
                f"{end - start:,} up to {FILL_END}"
            )
        run += bytes([FILL_BYTE]) * (end - start - len(run))
        tables = {
            table: b"".join(
                (row if isinstance(row, int) else at[row]).to_bytes(3, "little")
                for row in entries
            )
            for table, entries in self.tables.items()
        }
        return bytes(run), tables

    def removal(self, features: Sequence[str]) -> Removal:
        """What ``features`` leave out of this run
        (:mod:`yi_tools.unused_assets`). :class:`ValueError` for a removed
        stream another row still names, or a stand-in that is removed."""
        slots = removed_slots(features)
        by_label = {label: one for one, labels in self.streams for label in labels}
        streams = {
            by_label[self.tables[table][number]]: one
            for (table, number), one in slots.items()
        }
        for table, entries in self.tables.items():
            for number, label in enumerate(entries):
                kept = (table, number) not in slots
                if kept and isinstance(label, str) and by_label[label] in streams:
                    raise ValueError(
                        f"{streams[by_label[label]].name} is removed, and "
                        f"{table}'s row ${number:02X} still names its stream"
                    )
        stand_ins = {}
        for one in slots.values():
            if (one.table, one.stand_in) in slots:
                raise ValueError(f"{one.name}'s stand-in is removed too")
            stand_ins[one] = self.tables[one.table][one.stand_in]
        return Removal(streams, stand_ins, removed_files(features))

    def without(self, removal: Removal) -> RunLayout:
        """This run as a build with ``removal`` lays it out: each removed
        stream gone, its labels on the next stream as the assembler places
        them (past the last, on none), and each removed row naming its
        stand-in."""
        streams: list[tuple[PurePosixPath, tuple[str, ...]]] = []
        carried: tuple[str, ...] = ()
        for relative, labels in self.streams:
            if relative in removal.streams:
                carried += labels
                continue
            streams.append((relative, carried + labels))
            carried = ()
        named = {
            (one.table, one.slot): label for one, label in removal.stand_ins.items()
        }
        tables = {
            table: tuple(
                named.get((table, number), label)
                for number, label in enumerate(entries)
            )
            for table, entries in self.tables.items()
        }
        return RunLayout(tuple(streams), tables)


@dataclass(frozen=True)
class Removal:
    """What a build's features leave out (:meth:`RunLayout.removal`); false
    when nothing."""

    #: Each removed compressed file, by the path the source ``incbin``\ s.
    streams: dict[PurePosixPath, RemovedSlot] = field(default_factory=dict)
    #: The label each removed row names instead: its stand-in's.
    stand_ins: dict[RemovedSlot, str] = field(default_factory=dict)
    #: The removed uncompressed files, by path in the assets root.
    files: frozenset[PurePosixPath] = frozenset()

    def __bool__(self) -> bool:
        return bool(self.streams or self.files)


def run_layout(src_dir: Path, features: Sequence[str] = ()) -> RunLayout:
    """How ``src_dir`` lays the run out (:func:`layout_of`), read from
    :data:`RUN_FILE` and :data:`POINTER_FILE`, as a build with ``features``
    places it: with the files it adds (:func:`added`) and without those it
    leaves out (:meth:`RunLayout.without`)."""
    layout = _with_added(src_dir, features)
    if not REMOVE_UNUSED_ASSETS.on(features):
        return layout
    return layout.without(layout.removal(features))


def _with_added(src_dir: Path, features: Sequence[str]) -> RunLayout:
    """:func:`run_layout` before anything is left out."""
    game = src_dir / GAME_FOLDER
    files = added(src_dir, features)
    in_file = added_graphics.in_file(features)
    return layout_of(
        (game / RUN_FILE).read_text(encoding="utf-8", errors="replace"),
        (game / POINTER_FILE).read_text(encoding="utf-8", errors="replace"),
        game / RUN_FILE,
        files,
        added_graphics.offsets(files) if in_file else None,
    )


def removal(src_dir: Path, features: Sequence[str]) -> Removal:
    """What a build of ``src_dir`` with ``features`` leaves out."""
    if not REMOVE_UNUSED_ASSETS.on(features):
        return Removal()
    return _with_added(src_dir, features).removal(features)


def freed_bytes(assets_dir: Path, removed: Removal) -> int:
    """The bytes ``removed`` frees: each removed stream as the cartridge
    ships it, and each removed uncompressed file."""
    state = read_state(assets_dir).compressed if removed.streams else {}
    return sum(state[relative].shipped for relative in removed.streams) + sum(
        _input_stamp(assets_dir, relative)[0] for relative in removed.files
    )


def run_free_bytes(src_dir: Path, assets_dir: Path, features: Sequence[str]) -> int:
    """The free bytes after the run as a build with ``features`` lays it out:
    the source's (:func:`free_bytes`) and what Remove unused assets frees
    (:func:`freed_bytes`)."""
    return free_bytes(src_dir) + freed_bytes(assets_dir, removal(src_dir, features))


def write_removal(
    src_dir: Path, output_dir: Path, features: Sequence[str]
) -> Path | None:
    """Write what a build with ``features`` needs to leave files out into
    ``output_dir``/:data:`REMOVED_DIR`, and return that root for the include
    path, ahead of the compiled streams and the assets: a file of no bytes
    at each removed file's path, which its ``incbin`` then reads, and
    :data:`STAND_INS`, which points each removed row at its stand-in. With
    nothing removed the folder is cleared and ``None`` returned."""
    root = output_dir / REMOVED_DIR
    if root.exists():
        shutil.rmtree(root)
    found = removal(src_dir, features)
    if not found:
        return None
    for relative in (*found.streams, *found.files):
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        (root / relative).write_bytes(b"")
    lines = [
        "; Written by yi_tools.packed.write_removal: the row of each compressed",
        "; file Remove unused assets leaves out names its stand-in",
        "; (yi_tools/unused_assets.py).",
        "pushpc",
    ]
    for one, label in sorted(
        found.stand_ins.items(), key=lambda item: (item[0].table, item[0].slot)
    ):
        lines += [
            f"org {one.table}+${one.slot:02X}*3",
            f"\tdl {label}\t\t; {one.name}, by its stand-in ${one.stand_in:02X}",
        ]
    lines.append("pullpc")
    stand_ins = root / STAND_INS
    stand_ins.parent.mkdir(parents=True, exist_ok=True)
    stand_ins.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return root


def layout_of(
    run_text: str,
    pointer_text: str,
    where: Path | str = RUN_FILE,
    added: Sequence[AddedFile] = (),
    offsets: Mapping[str, int] | None = None,
) -> RunLayout:
    """How the source lays the run out: the ``incbin``\\ s from
    :data:`RUN_START` to :data:`RUN_END` in ``run_text``, :data:`RUN_FILE`'s
    text read from ``where``, and the entries of :data:`POINTER_TABLES` in
    ``pointer_text``, :data:`POINTER_FILE`'s. The ``added`` files' streams
    are where the run places them
    (:data:`yi_tools.added_graphics.STREAMS_MACRO`), and their rows, with a
    gap's, are each kind's :attr:`~yi_tools.added_graphics.AddedKind.rows_table`'s
    (:func:`yi_tools.added_graphics.rows`): the LZ16 table's continued, and the
    added LZ2 files' and tilemaps' own tables, each a key of
    :attr:`RunLayout.tables` when a file of its kind is declared. With
    ``offsets``, their parts' offsets in the MSU-1 data file, the run places
    only the tilemaps' streams and each other file's row is its file row. A
    line inside the run that is not a label, an ``incbin``, a comment or one
    that places nothing raises :class:`ValueError` naming it, as does a table
    entry that names no stream, and added files a text places no site
    for."""
    streams: list[tuple[PurePosixPath, tuple[str, ...]]] = []
    labels: list[str] = []
    inside = False
    placed = False
    placing = tuple(one for one in added if offsets is None or one.kind.streamed)
    for number, line in enumerate(run_text.splitlines(), 1):
        label, code = asm_lex.split_label(asm_lex.code(line))
        code = code.strip()
        if label == RUN_START:
            inside = True
        if not inside or (label is None and not code):
            continue
        if label is not None:
            if label == RUN_END:
                break
            labels.append(label)
            if not code:
                continue
        incbin = asm_lex.incbin(code)
        if incbin is not None:
            streams.append((PurePosixPath(incbin), tuple(labels)))
            labels = []
        elif code == added_graphics.STREAMS_MACRO:
            placed = True
            for one in placing:
                streams.append((one.relative, (*labels, one.label)))
                labels = []
        elif not (_BANKCROSS.fullmatch(code) or asm_lex.assignment(code)):
            raise ValueError(f"{where}:{number}: {code!r} inside the run of streams")
    else:
        raise ValueError(f"{where} has no run from {RUN_START} to {RUN_END}")
    if added and not placed:
        raise ValueError(f"{where}'s run places no added graphics files")
    if added and added_graphics.ROWS_MACRO not in pointer_text:
        raise ValueError(f"{POINTER_FILE} writes no added graphics files' rows")
    named = {label for _, at in streams for label in at}
    tables: dict[str, tuple[str | int, ...]] = {
        table: dl_entries(pointer_text, table) for table in POINTER_TABLES
    }
    for kind in added_graphics.KINDS:
        found = added_graphics.rows(added, kind, offsets)
        if found:
            tables[kind.rows_table] = tables.get(kind.rows_table, ()) + found
    for table, entries in tables.items():
        stray = sorted({row for row in entries if isinstance(row, str)} - named)
        if stray:
            raise ValueError(
                f"{POINTER_FILE}'s {table} names {', '.join(stray)}, no stream "
                f"of the run"
            )
    return RunLayout(tuple(streams), tables)


def dl_entries(text: str, table: str) -> tuple[str, ...]:
    """The operands of each ``dl`` line after ``table``'s label in ``text``,
    :data:`POINTER_FILE`'s, up to the first line that is neither one, a
    comment nor blank (:func:`asm_lex.table`)."""
    found = asm_lex.table(text, table, "dl")
    if found is None:
        raise ValueError(f"{POINTER_FILE} has no table {table}")
    return tuple(found)


#: A file's stamp: its size and modification time in nanoseconds, as the
#: manifest's JSON holds it.
Stamp = list[int]


def _read(assets_dir: Path, relative: PurePosixPath) -> bytes:
    try:
        return (assets_dir / relative).read_bytes()
    except FileNotFoundError:
        raise AssetError(missing_text(assets_dir, relative)) from None


def _stamp(path: Path) -> Stamp | None:
    """``path``'s stamp; ``None`` if there is no file."""
    try:
        found = path.stat()
    except FileNotFoundError:
        return None
    return [found.st_size, found.st_mtime_ns]


def _input_stamp(assets_dir: Path, relative: PurePosixPath) -> Stamp:
    stamp = _stamp(assets_dir / relative)
    if stamp is None:
        raise AssetError(missing_text(assets_dir, relative))
    return stamp


def price(
    src_dir: Path,
    assets_dir: Path,
    output_dir: Path,
    features: Sequence[str] = (),
    on_progress: Callable[[str], None] | None = None,
) -> Compiled:
    """Compile every compressed file of ``assets_dir`` that ``src_dir``
    ``incbin``\\ s into ``output_dir``/:func:`compiled_dir`, and measure the
    streams against their run without ruling on it (:attr:`Compiled.room`).

    ``features`` are the ids of the features the build has on
    (:mod:`yi_tools.features`). With Expandable graphics among them an
    unedited file is compiled to its smallest stream too; with Remove unused
    assets, the files it leaves out are not compiled, and their bytes count
    as free (:func:`run_free_bytes`).

    A stream is cached under a key of its inputs' bytes, its format, its
    file's extraction SHA-1, the rule and the codec's code, so an unchanged
    file is not encoded again and a changed file or encoder is never served
    stale. The manifest also records the stamps of each stream and its
    inputs: while they hold, the file is reused without being read.
    :data:`WORKERS` files are worked on at once; the results, and the error
    raised, are those of working in order. A file the cache cannot serve is
    taken from the stream store when it holds the key, and a file encoded is
    put there (:data:`STORE_VARIABLE`); either is reported as compiled
    afresh. Nothing is written to ``assets_dir``. One compile step runs at a
    time in a process: two at once on one cache would each rewrite the
    streams the other has not recorded, under a reader of the other's.

    ``on_progress`` is told of each file compiled afresh as a count of the
    files finished, reused ones included, against the whole; it is called
    from the worker threads, one call at a time and in ascending count.
    """
    with _PRICING:
        return _price(src_dir, assets_dir, output_dir, features, on_progress)


_PRICING = threading.Lock()


@dataclass(frozen=True)
class _Outcome:
    """One file's part of a compile step."""

    size: int
    compiled: bool
    #: What the manifest records for the file: its content key, its inputs'
    #: stamps and its stream's.
    record: dict


def warm(output_dir: Path, features: Sequence[str] = ()) -> bool:
    """Whether ``output_dir``/:func:`compiled_dir` holds a manifest made under
    this codec and ``features``' rule: a compile step there reuses what it
    records, where on a cold cache it encodes every file."""
    found = _manifest(output_dir / compiled_dir(features) / _MANIFEST)
    return found.get("basis") == _basis(_codec_digest(), expandable(features))


def _basis(codec: str, smallest: bool) -> str:
    """What a manifest's records are good for: the codec's code and the
    rule."""
    return hashlib.sha1(f"{codec} {smallest}".encode()).hexdigest()


def _manifest(path: Path) -> dict:
    """The manifest at ``path``; empty when missing or unreadable."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def _price(
    src_dir: Path,
    assets_dir: Path,
    output_dir: Path,
    features: Sequence[str],
    on_progress: Callable[[str], None] | None,
) -> Compiled:
    state = read_state(assets_dir)
    removed = removal(src_dir, features)
    files = sorted(
        item
        for item in registry(src_dir, features).items()
        if item[0] not in removed.streams
    )
    declared = {one.relative: one for one in streamed(src_dir, features)}
    expected_of = {
        **state.compressed,
        **{relative: one.sizes for relative, one in declared.items()},
    }
    smallest = expandable(features)
    root = output_dir / compiled_dir(features)
    root.mkdir(parents=True, exist_ok=True)
    manifest_path = root / _MANIFEST
    codec = _codec_digest()
    basis = _basis(codec, smallest)
    store = _store()
    loaded = _manifest(manifest_path)
    # Records made under another codec or rule hold nothing this step can use.
    records: dict[str, dict] = (
        loaded.get("files", {}) if loaded.get("basis") == basis else {}
    )
    finished = 0
    counting = threading.Lock()

    def work(item: tuple[PurePosixPath, Packed]) -> _Outcome:
        nonlocal finished
        relative, packed = item
        expected = expected_of.get(relative)
        if expected is None:
            raise AssetError(
                f"{assets_dir} has no {relative}: the source reads a "
                f"compressed file its extraction did not -- extract again: "
                f"{EXTRACT}"
            )
        outcome = _compile_one(
            packed,
            expected,
            assets_dir,
            root,
            records.get(str(relative)),
            codec,
            smallest,
            declared.get(relative),
            store,
        )
        if on_progress:
            with counting:
                finished += 1
                if outcome.compiled:
                    on_progress(f"compressing assets: {finished} of {len(files)}")
        return outcome

    compiled: list[PurePosixPath] = []
    reused = 0
    sizes: dict[PurePosixPath, tuple[int, Sizes]] = {}
    try:
        first: BaseException | None = None
        for (relative, _), done in zip(files, _spread(work, files), strict=True):
            error = done.exception()
            if error is not None:
                first = first or error
                continue
            outcome = done.result()
            if outcome is None:
                continue
            records[str(relative)] = outcome.record
            if outcome.compiled:
                compiled.append(relative)
            else:
                reused += 1
            sizes[relative] = (outcome.size, expected_of[relative])
        if first is not None:
            raise first
    finally:
        manifest_path.write_text(
            json.dumps({"basis": basis, "files": records}, indent=0, sort_keys=True),
            encoding="utf-8",
        )
    room = Room(
        used=sum(size for size, _ in sizes.values()),
        shipped=sum(expected.shipped for _, expected in sizes.values()),
        free=free_bytes(src_dir) + freed_bytes(assets_dir, removed),
        expandable=smallest,
    )
    return Compiled(root, room, compiled, reused, sizes, declared)


def _store() -> Path | None:
    """The stream store :data:`STORE_VARIABLE` names, created if missing;
    ``None`` when it is unset."""
    named = os.environ.get(STORE_VARIABLE)
    if not named:
        return None
    store = Path(named)
    store.mkdir(parents=True, exist_ok=True)
    return store


@contextmanager
def _claimed(store: Path, key: str) -> Iterator[None]:
    """Hold ``key`` of ``store`` for the block, after any other step that
    holds it: of the steps that miss a key together, one encodes the stream
    and the rest take it from the store. An OS lock on ``<key>.lock``, which
    goes with its process."""
    fd = os.open(store / f"{key}.lock", os.O_RDWR | os.O_CREAT)
    try:
        while not try_lock(fd):
            time.sleep(CLAIM_POLL)
        try:
            yield
        finally:
            unlock(fd)
    finally:
        os.close(fd)


def _from_store(store: Path, key: str) -> bytes | None:
    """The stream ``store`` holds under ``key``; ``None`` if none."""
    try:
        return (store / key).read_bytes()
    except FileNotFoundError:
        return None


def _to_store(store: Path, key: str, stream: bytes) -> None:
    """Put ``stream`` in ``store`` under ``key``, whole or not at all: written
    under a name of its own and moved into place, so a reader never sees part
    of it and two steps publishing one key are harmless."""
    handle, temporary = tempfile.mkstemp(dir=store, prefix=f"{key}.", suffix=".part")
    with os.fdopen(handle, "wb") as written:
        written.write(stream)
    try:
        os.replace(temporary, store / key)
    except PermissionError:
        # Windows refuses to replace a file another process has open: one
        # that is reading the same key, which is then already in place.
        os.unlink(temporary)
        if not (store / key).exists():
            raise


def _compile_one(
    packed: Packed,
    expected: Sizes,
    assets_dir: Path,
    root: Path,
    record: dict | None,
    codec: str,
    smallest: bool,
    added: AddedFile | None,
    store: Path | None,
) -> _Outcome:
    """``packed``'s stream in ``root``: reused untouched while its stamps and
    its inputs' match ``record``, reused after reading while its content key
    does, otherwise compiled afresh: taken from ``store`` when it holds the
    key, else encoded and put there. An ``added`` file has no shipped
    stream, and its raw file is held to the length its record declares."""
    raw_path = assets_dir / packed.raw_relative
    if added is None:
        inputs = [_input_stamp(assets_dir, packed.raw_relative)]
        if inputs[0][0] != expected.raw:
            raise AssetError(
                f"{raw_path} is {inputs[0][0]:,} bytes; the game reads {expected.raw:,}"
            )
    else:
        found = _stamp(raw_path)
        if found is None:
            raise AssetError(added_graphics.missing_text(added, raw_path))
        if found[0] != expected.raw:
            raise AssetError(added_graphics.length_text(added, raw_path, found[0]))
        inputs = [found]
    shipped_kept = packed.format.keeps_shipped and added is None
    if shipped_kept:
        inputs.append(_input_stamp(assets_dir, packed.shipped_relative))
    target = root / packed.relative
    stream = _stamp(target)
    if record and stream and record["inputs"] == inputs and record["stream"] == stream:
        return _Outcome(stream[0], False, record)
    raw = _read(assets_dir, packed.raw_relative)
    shipped = _read(assets_dir, packed.shipped_relative) if shipped_kept else None
    # Everything :meth:`Packed.stream` reads, so the key alone determines
    # the stream, in any output directory and from any assets root.
    key = hashlib.sha1(codec.encode())
    key.update(b"smallest" if smallest else b"shipped")
    key.update(f" {packed.format.value} {expected.sha1} ".encode())
    key.update(hashlib.sha1(raw).digest())
    key.update(hashlib.sha1(shipped or b"").digest())
    key_text = key.hexdigest()
    fresh = not (record and stream and record["key"] == key_text)
    if fresh:
        if store is None:
            made = packed.stream(raw, shipped, expected.sha1, smallest)
        elif (made := _from_store(store, key_text)) is None:
            with _claimed(store, key_text):
                made = _from_store(store, key_text)
                if made is None:
                    made = packed.stream(raw, shipped, expected.sha1, smallest)
                    _to_store(store, key_text, made)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(made)
        stream = _stamp(target)
        assert stream is not None
    return _Outcome(
        stream[0], fresh, {"key": key_text, "inputs": inputs, "stream": stream}
    )


def _spread(
    work: Callable[[tuple[PurePosixPath, Packed]], _Outcome],
    items: list[tuple[PurePosixPath, Packed]],
) -> list[Future]:
    """``work`` over ``items``, :data:`WORKERS` at a time, each item's future
    in order, all done. Once one raises, the items after it are skipped (their
    result ``None``) and those before it still run, so the first error in
    order is the one working in order would raise."""
    failed = len(items)
    lock = threading.Lock()

    def run(index: int) -> _Outcome | None:
        nonlocal failed
        if index > failed:
            return None
        try:
            return work(items[index])
        except BaseException:
            with lock:
                failed = min(failed, index)
            raise

    with ThreadPoolExecutor(WORKERS) as pool:
        return [pool.submit(run, index) for index in range(len(items))]


def compile_assets(
    src_dir: Path,
    assets_dir: Path,
    output_dir: Path,
    on_progress: Callable[[str], None] | None = None,
    features: Sequence[str] = (),
) -> Compiled:
    """:func:`price`, refusing streams that need more room than their run has
    by naming the files that grew."""
    result = price(src_dir, assets_dir, output_dir, features, on_progress)
    check_room(result)
    if on_progress:
        compiled = len(result.compiled)
        on_progress(f"compressed assets: {compiled} compiled, {result.reused} cached")
    return result


def check_room(result: Compiled) -> None:
    """Refuse compressed streams that need more room than their run has,
    naming the files that grew (:class:`AssetError`)."""
    room = result.room
    if room.over <= 0:
        return
    grown = sorted(
        (
            (size - expected.shipped, relative.with_suffix(RAW_SUFFIX))
            for relative, (size, expected) in result.sizes.items()
            if size > expected.shipped
        ),
        reverse=True,
    )
    added = {relative.with_suffix(RAW_SUFFIX) for relative in result.added}
    listed = ", ".join(
        f"{path} +{growth:,}{' (added)' if path in added else ''}"
        for growth, path in grown
    )
    name = EXPANDABLE_GRAPHICS.name
    if room.expandable:
        hint = f", the {room.free:,} free bytes after them included"
    elif room.over <= room.free:
        hint = f"; switching {name} on makes them fit"
    else:
        hint = (
            f"; {name} adds {room.free:,} bytes and compresses every file "
            f"again, smaller"
        )
    raise AssetError(
        f"the compressed assets need {room.over:,} bytes more than the "
        f"{room.room:,} the source places them in{hint}; grown: {listed}"
    )
