"""The compile step's part for a project's songs (:mod:`yi_tools.custom_songs`)
in a build with custom-audio: each compiled, placed in the audio RAM of the
level set it plays in, and written as an upload stream with the table rows
that make the game send it (``docs/yi/audio-songs.md``).

**Compiled** (:func:`prepare`): a package with :data:`TARGET`, the
custom-audio driver with the table limits a row's and an entry's byte allow,
then cut to what it plays (:func:`played_only`): the rows its ``$E0``
commands select, the samples those rows play, one directory entry per
distinct sample. Its echo follows its file. A ``.spc`` is refused by name: its
driver is recognised against the stock engine, which a custom-audio build
does not assemble.

**Placed** (:func:`place_songs`) by :func:`yi_tools.audio_layout.place` over
its set's audio RAM, as a reset, the world map and the set's setting leave
it, as the set's entry song (``DATA_01B24B``). The tables were sized for the
songs' rows and entries (:func:`need`). An echo delay the room cannot give
is refused by name rather than shortened.

**The stream** (:func:`upload_stream`) stands for the set's own upload after
the world map's, which it replaces in the song's row: the bytes that upload
writes into the engine's tables (the instrument rows the kept songs play,
the directory entries, the note table, the song pointers), then the song's
pieces over them. A pointer that upload wrote to a song the stream does not
carry names the world map's song where that one is whole, else no song: the
set's other songs are not carried. It touches nothing of the global pack or
the songs kept from the world map, so the row's other blocks and it may go
in either order, as ``CODE_SPC700Upload`` sends them in neither slot order
nor its reverse.

**The row**: the set's, its own upload's blocks replaced by the stream's
one, so the positional diff against ``!RAM_YI_Global_LoadedSPCBlocks`` sends
it, and only it, after the world map or any level set with the global pack.
The setting's index points at it; a setting of its own also takes its set's
entry song and item flag.

**The tables** (:func:`fragment`): the five the game reads a setting's upload
and song by, copied from the build after the stream, with the songs' streams
and rows added, and the defines ``CODE_upload_music_data`` and
``CODE_01B25E`` read them by pointed at the copies. :func:`write` puts the
fragment and the streams into the build's output directory, on the include
path ahead of ``Features/Defaults/CustomAudio/Songs.asm``.

**With MSU-1 data on too** (:func:`in_file`) the streams are parts of the
data file instead (:func:`parts`), after the added graphics files, each its
bytes alone, as the upload ends itself; a song's entry in the copied stream
pointers is a file row, :data:`yi_tools.msu.FILE_ROW` over its part's
offset, and only the copies are in the ROM. ``CODE_SPC700Upload`` reads a
file row's bytes from the file (``Features/CustomAudioMSU1.asm``).

Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from yi_tools import audio, audio_layout, mml
from yi_tools.audio import Tables
from yi_tools.audio_plan import Need
from yi_tools.audio_plan import Plan as AudioPlan
from yi_tools.custom_songs import (
    AS_WRITTEN,
    NO_ECHO,
    SPC,
    CustomSong,
    CustomSongError,
    library,
    package,
    spelled,
)
from yi_tools.features import CUSTOM_AUDIO, MSU1
from yi_tools.mml.target import CUSTOM
from yi_tools.msu import FILE_ROW, Part
from yi_tools.paths import write_overlay
from yi_tools.rom_map import rom_offset
from yi_tools.sequence import LOCAL, Command, Compiled, strip_echo

#: Under a build's output directory: the include root of the songs' fragment
#: and streams.
ROOT_DIR = ".custom-songs"
FRAGMENT = PurePosixPath("CustomAudio/Songs.asm")
#: A row's first byte and an ``$E0`` operand from ``$80`` mean something else
#: (noise, the drum base), so rows and entries stay below it.
INDEX_LIMIT = 0x80
#: The custom-audio driver, the tables as large as the build lays them out
#: for the songs: their bounds are checked once placed.
TARGET = replace(CUSTOM, instrument_rows=INDEX_LIMIT, local_entries=INDEX_LIMIT)
#: The 65816's copy of ``DATA_01B24B``, each setting's entry song, runs to
#: this label.
ENTRY_SONGS = ("DATA_01B24B", "CODE_01B25E")
#: Each label of a fragment's copies, in :data:`yi_tools.audio.TABLE_LABELS`'
#: order, and the define the code reads each by.
DEFINES = (
    "StreamPointers",
    "BlockSets",
    "ItemDenial",
    "BlockSetIndexes",
    "EntrySongs",
)


@dataclass(frozen=True)
class Prepared:
    """A song compiled, before it is placed."""

    song: CustomSong
    compiled: Compiled
    #: What the compile approximated, dropped or mapped, and what was cut.
    report: tuple[str, ...]


def prepare(folder: Path, songs: Iterable[CustomSong]) -> tuple[Prepared, ...]:
    """Each of ``songs``, from the music folder ``folder``, compiled for
    :data:`TARGET` and cut to what it plays, its echo as its file says;
    refused by name for a ``.spc``, a missing package or samples folder, and
    MML that does not compile."""
    found = []
    for song in songs:
        if song.kind == SPC:
            raise CustomSongError(
                f"{song.filename}: a {SPC} song is not built yet: its driver is "
                "recognised against the stock sound engine, which a custom-audio "
                "build does not assemble"
            )
        source = package(folder, song)
        try:
            compiled = mml.compile_file(source, TARGET, library(folder, song))
        except mml.MmlError as error:
            raise CustomSongError(f"{song.filename}: {error}") from None
        compiled, cut = played_only(compiled)
        compiled, echo = _echo(compiled, song)
        found.append(Prepared(song, compiled, (*compiled.report, *cut, *echo)))
    return tuple(found)


def _echo(compiled: Compiled, song: CustomSong) -> tuple[Compiled, tuple[str, ...]]:
    if song.echo == AS_WRITTEN:
        return compiled, ()
    if song.echo == NO_ECHO:
        dry = strip_echo(compiled)
        return replace(dry, report=compiled.report), dry.report[len(compiled.report) :]
    assert isinstance(song.echo, int)
    if compiled.echo is None or compiled.echo <= song.echo:
        return compiled, ()
    return replace(compiled, echo=song.echo), (
        f"echo delay {compiled.echo} written, capped at {song.echo} by {song.filename}",
    )


def played_only(song: Compiled) -> tuple[Compiled, tuple[str, ...]]:
    """``song`` with only the instrument rows its ``$E0`` commands select
    (row 0 too, which a voice plays until its first), the samples those rows
    play, and one directory entry for each distinct sample: two samples of
    the same bytes and loop are one. The lines say what went."""
    selected = {0} if song.instruments else set()
    selected |= {
        event.args[0]
        for event in song.events()
        if isinstance(event, Command) and event.op == audio.SET_INSTRUMENT
    }
    if any(row >= len(song.instruments) for row in selected):
        raise ValueError(
            f"the song selects row {max(selected)} of its {len(song.instruments)}"
        )
    rows = {old: new for new, old in enumerate(sorted(selected))}
    samples: list = []
    directory: list[int] = []
    by_bytes: dict[tuple[bytes, int], int] = {}
    entry_of: dict[int, int] = {}
    instruments = []
    for old in sorted(selected):
        row = song.instruments[old]
        if row.source == LOCAL:
            sample = song.samples[song.directory[row.value]]
            key = (sample.data, sample.loop)
            if key not in by_bytes:
                by_bytes[key] = len(samples)
                samples.append(sample)
            kept = by_bytes[key]
            if kept not in entry_of:
                entry_of[kept] = len(directory)
                directory.append(kept)
            row = replace(row, value=entry_of[kept])
        instruments.append(row)

    def renumbered(events):
        return tuple(
            Command(e.op, (rows[e.args[0]], *e.args[1:]))
            if isinstance(e, Command) and e.op == audio.SET_INSTRUMENT
            else e
            for e in events
        )

    lines = []
    if len(instruments) < len(song.instruments):
        lines.append(
            f"{len(song.instruments) - len(instruments)} instrument rows no command "
            "selects left out"
        )
    played = {(s.data, s.loop) for s in samples}
    unplayed = [s for s in song.samples if (s.data, s.loop) not in played]
    if unplayed:
        lines.append(
            f"{len(unplayed)} samples no selected row plays left out "
            f"({sum(len(s.data) for s in unplayed):,} bytes)"
        )
    shared = len(song.samples) - len(unplayed) - len(samples)
    if shared:
        lines.append(f"{shared} samples identical to another share its entry")
    return (
        replace(
            song,
            tracks=tuple(renumbered(t) for t in song.tracks),
            subroutines=tuple(renumbered(s) for s in song.subroutines),
            instruments=tuple(instruments),
            directory=tuple(directory),
            samples=tuple(samples),
        ),
        tuple(lines),
    )


# --- The sets -----------------------------------------------------------------


def check_sets(tables: Tables, prepared: Iterable[Prepared]) -> None:
    """Refuse by name a song whose set does not keep the world map's first
    block, the global sample pack, which a song's layout keeps, or uploads
    no level blocks after the world map."""
    (global_pack, *_) = tables.row_blocks(tables.row_of[audio.EVENT_NAMES["map"]])
    for item in prepared:
        song = item.song
        if global_pack not in tables.row_blocks(tables.row_of[song.set]):
            raise CustomSongError(
                f"{song.filename}: setting {spelled(song.set)}'s set does not "
                "keep the global sample pack, which a song's layout keeps"
            )
        try:
            audio_layout.first_entry(tables, song.set)
        except audio_layout.LayoutError as why:
            raise CustomSongError(f"{song.filename}: {why}") from None


def need(tables: Tables, plan: AudioPlan, prepared: Iterable[Prepared]) -> Need:
    """The rows and entries past ``plan``'s first ones that the songs take,
    each from its own set's first (:func:`yi_tools.audio_layout.first_row`,
    :func:`~yi_tools.audio_layout.first_entry`)."""
    rows = entries = 0
    for item in prepared:
        song, compiled = item.song, item.compiled
        rows = max(
            rows,
            audio_layout.first_row(tables, song.set)
            + len(compiled.instruments)
            - plan.first_row,
        )
        entries = max(
            entries,
            audio_layout.first_entry(tables, song.set)
            + len(compiled.directory)
            - plan.first_entry,
        )
    return Need(rows, entries)


# --- Placing ------------------------------------------------------------------


@dataclass(frozen=True)
class Placed:
    """A song placed: its stream, and where the game finds it."""

    song: CustomSong
    #: The song ID it plays as, its set's entry song.
    song_id: int
    #: Its stream's block ID and its row, both new.
    block: int
    row: int
    #: The row's four slots.
    slots: tuple[int, int, int, int]
    layout: audio_layout.Layout
    stream: bytes
    #: The bytes of its sequence (phrase list, patterns, tracks and
    #: subroutines) and of its samples, in audio RAM.
    sequence: int
    samples: int
    #: Every line a person is told of it.
    report: tuple[str, ...]

    @property
    def label(self) -> str:
        """Its stream's label in the fragment."""
        return f"CustomAudio_Setting{self.song.setting:02X}"


def place_songs(
    tables: Tables,
    entry_songs: bytes,
    prepared: Sequence[Prepared],
    in_file: bool = False,
) -> tuple[Placed, ...]:
    """Each of ``prepared`` placed in the build of ``tables`` (laid out for
    them), whose ``DATA_01B24B`` is ``entry_songs``, its stream reported in
    the MSU-1 data file when ``in_file``: refused by name for a song over its
    room, an echo delay the room cannot give, and rows or entries past what
    a row's byte can name."""
    found = []
    for n, item in enumerate(prepared):
        song, compiled = item.song, item.compiled
        song_id = entry_songs[song.set]
        if song_id not in audio.SONG_IDS:
            raise CustomSongError(
                f"{song.filename}: setting {spelled(song.set)} starts no song "
                f"(DATA_01B24B holds ${song_id:02X})"
            )
        try:
            layout = audio_layout.place(tables, song.set, compiled, song_id)
        except audio_layout.LayoutError as why:
            raise CustomSongError(
                f"{song.filename}: does not fit in setting {spelled(song.set)}'s "
                f"audio RAM: {why}"
            ) from None
        if layout.echo_delay != layout.echo_asked:
            raise CustomSongError(
                f"{song.filename}: echo delay {layout.echo_asked} leaves the song "
                f"too little room in setting {spelled(song.set)}'s audio RAM; the "
                f"longest that fits is {layout.echo_delay}: give echo "
                f'{layout.echo_delay} or "{NO_ECHO}"'
            )
        row = audio_layout.first_row(tables, song.set) + len(compiled.instruments)
        entry = audio_layout.first_entry(tables, song.set) + len(compiled.directory)
        if row > INDEX_LIMIT or entry > INDEX_LIMIT:
            raise CustomSongError(
                f"{song.filename}: {len(compiled.instruments)} instrument rows and "
                f"{len(compiled.directory)} directory entries reach row {row - 1} "
                f"and entry ${entry - 1:02X}; a row names entries and an $E0 rows "
                f"below ${INDEX_LIMIT:02X}"
            )
        block = 3 * (len(tables.streams) + n) + 1
        stream = upload_stream(tables, song.set, layout)
        slots = _slots(tables, song.set, block)
        sequence = sum(
            len(p.data) for p in layout.pieces if p.name.startswith(_SEQUENCE)
        )
        samples = sum(len(s.data) for s in compiled.samples)
        found.append(
            Placed(
                song,
                song_id,
                block,
                len(tables.rows) + n,
                slots,
                layout,
                stream,
                sequence,
                samples,
                _report(
                    item, song_id, block, layout, stream, sequence, samples, in_file
                ),
            )
        )
    if found and found[-1].block > 0xFF or len(tables.rows) + len(found) > 0x40:
        raise CustomSongError(
            f"{len(found)} songs: the tables' byte indexes reach no more streams "
            "or rows"
        )
    return tuple(found)


#: The names :func:`yi_tools.audio_layout.place` gives a sequence's pieces.
_SEQUENCE = ("the phrase list", "the patterns", "track ", "subroutine ")


def _report(
    item: Prepared,
    song_id: int,
    block: int,
    layout: audio_layout.Layout,
    stream: bytes,
    sequence: int,
    samples: int,
    in_file: bool,
) -> tuple[str, ...]:
    song, compiled = item.song, item.compiled
    where = (
        f"replaces setting {spelled(song.setting)}'s song"
        if song.replaces
        else f"setting {spelled(song.setting)}, in setting {spelled(song.set)}'s set"
    )
    lines = [
        f"{song.filename} ({song.name}): {where}, as song ${song_id:02X}, "
        f"stream ${block:02X}"
    ]
    lines += [f"  - {line}" for line in item.report]
    lines.append(
        f"  sequence {sequence:,} bytes, samples {samples:,} bytes in "
        f"{len(compiled.directory)} entries and {len(compiled.instruments)} rows: "
        f"{layout.used:,} of {layout.room:,} free bytes of audio RAM"
    )
    if layout.echo_buffer is None:
        lines.append("  echo: none")
    else:
        lines.append(
            f"  echo: delay {layout.echo_delay}, buffer "
            f"{audio.hex_span(*layout.echo_buffer)}"
        )
    where = "in the MSU-1 data file" if in_file else "of ROM"
    lines.append(f"  stream: {len(stream):,} bytes {where}")
    return tuple(lines)


def _slots(tables: Tables, setting: int, block: int) -> tuple[int, int, int, int]:
    """``setting``'s row with the blocks its upload after the world map sends
    replaced by ``block``, in the first of their slots."""
    sent = set(_sent(tables, setting))
    slots, placed = [], False
    for slot in tables.rows[tables.row_of[setting]]:
        if slot in sent:
            slots.append(0xFF if placed else block)
            placed = True
        else:
            slots.append(slot)
    assert placed
    return (slots[0], slots[1], slots[2], slots[3])


def _sent(tables: Tables, setting: int) -> tuple[int, ...]:
    _, uploads = audio.residency(
        tables, (audio.RESET, audio.EVENT_NAMES["map"], setting)
    )
    return uploads[-1].blocks


def upload_stream(tables: Tables, setting: int, layout: audio_layout.Layout) -> bytes:
    """The stream that leaves ``setting``'s audio RAM, after the world map, as
    its own upload and ``layout`` would: what that upload writes in the
    engine's tables, its song pointers to songs it no longer carries made
    the world map's or none, then ``layout``'s pieces."""
    addresses = tables.addresses
    aram, uploads = audio.residency(
        tables, (audio.RESET, audio.EVENT_NAMES["map"], setting)
    )
    sent = uploads[-1].blocks
    world_map, _ = audio.residency(tables, (audio.RESET, audio.EVENT_NAMES["map"]))
    memory = bytearray(audio.ARAM_SIZE)
    written = [False] * audio.ARAM_SIZE
    for start, end, _ in addresses.regions:
        for at in range(start, end):
            if aram.writer[at] in sent:
                memory[at] = aram.memory[at]
                written[at] = True
    for song in audio.SONG_IDS:
        pointer = addresses.song_pointer_at(song)
        if not written[pointer]:
            continue
        walked, stale = audio.resident_song(world_map, song)
        whole = (
            walked is not None
            and not stale
            and all(aram.writer[at] == world_map.writer[at] for at in walked.reached)
        )
        value = world_map.word(pointer) if whole else 0
        memory[pointer : pointer + 2] = value.to_bytes(2, "little")
    for piece in layout.pieces:
        memory[piece.address : piece.end] = piece.data
        written[piece.address : piece.end] = [True] * len(piece.data)
    _check_apart(tables, setting, sent, written)
    # A chunk stays inside one of the engine's regions, as the stock streams'
    # do, so the tooling names each (EngineAddresses.kind).
    borders = sorted({at for start, end, _ in addresses.regions for at in (start, end)})
    out = bytearray()
    for first, last in audio.runs_of(at for at, held in enumerate(written) if held):
        cuts = [first, *(at for at in borders if first < at < last), last]
        for start, end in zip(cuts, cuts[1:], strict=False):
            out += (end - start).to_bytes(2, "little") + start.to_bytes(2, "little")
            out += memory[start:end]
    jump = tables.streams[sent[-1]].jump
    return bytes(out + bytes(2) + jump.to_bytes(2, "little"))


def _check_apart(
    tables: Tables, setting: int, sent: Sequence[int], written: Sequence[bool]
) -> None:
    """Raise when the stream writes a byte another block of its row does:
    the order they are sent in would then matter."""
    for block in tables.row_blocks(tables.row_of[setting]):
        if block in sent:
            continue
        for chunk in tables.streams[block].chunks:
            if any(written[chunk.dest : chunk.end]):
                raise RuntimeError(
                    f"setting ${setting:02X}'s song stream writes over block "
                    f"${block:02X}'s chunk at ${chunk.dest:04X}, which its row "
                    "also sends"
                )


# --- The tables -----------------------------------------------------------------


@dataclass(frozen=True)
class Stock:
    """The five tables as the build without songs has them."""

    #: ``DATA_SPC_ptr``: each stream's bus address, by block order.
    pointers: tuple[int, ...]
    rows: tuple[tuple[int, ...], ...]
    item_denial: bytes
    set_indexes: bytes
    entry_songs: bytes


def read_stock(image: bytes, tables: Tables, labels: Mapping[str, int]) -> Stock:
    """The five tables of the build of ``tables``, whose ``image`` and main
    pass's ``labels`` they are read from."""
    names = audio.table_addresses(labels.get)

    def span(start: str, end: str, held: Mapping[str, int]) -> bytes:
        at = rom_offset(held[start])
        return bytes(image[at : at + held[end] - held[start]])

    return Stock(
        tuple(stream.address for stream in tables.streams.values()),
        tables.rows,
        span("DATA_item_denial_table", "DATA_spc_block_set_indexes", names),
        span("DATA_spc_block_set_indexes", "CODE_set_level_music", names),
        span(*ENTRY_SONGS, labels),
    )


def tables_size(stock: Stock, placed: Sequence[Placed]) -> int:
    """The bytes of the fragment's copies of the tables."""
    return (
        3 * (len(stock.pointers) + len(placed))
        + 4 * (len(stock.rows) + len(placed))
        + len(stock.item_denial)
        + len(stock.set_indexes)
        + len(stock.entry_songs)
    )


def check_room(
    stock: Stock,
    placed: Sequence[Placed],
    free: int,
    levels: int = 0,
    in_file: bool = False,
) -> int:
    """The bytes the streams of ``placed`` and the tables' copies take in
    bank ``$50``'s tail, the copies alone when the streams are ``in_file``,
    refused by name past ``free``, what the sound engine and ``levels``
    bytes of level data leave of it."""
    streams = 0 if in_file else sum(len(one.stream) for one in placed)
    used = streams + tables_size(stock, placed)
    if used > free:
        each = ", ".join(f"{one.song.filename} {len(one.stream):,}" for one in placed)
        held = f" and {levels:,} bytes of level data" if levels else ""
        what = (
            "the tables that send the songs"
            if in_file
            else f"the songs' streams ({each}) and the tables that send them"
        )
        raise CustomSongError(
            f"{what} take {used:,} bytes of bank $50's tail, {used - free:,} past "
            f"the {free:,} the sound engine{held} leave free"
        )
    return used


def fragment(
    stock: Stock, placed: Sequence[Placed], offsets: Mapping[str, int] | None = None
) -> str:
    """The include of a build with ``placed``: the defines at the copies,
    and the macro that places the streams and the copies; with ``offsets``,
    each part's offset in the MSU-1 data file by name (:func:`part_name`),
    no stream, and each song's entry a file row over its part's."""
    item_denial = bytearray(stock.item_denial)
    set_indexes = bytearray(stock.set_indexes)
    entry_songs = bytearray(stock.entry_songs)
    for one in placed:
        setting, base = one.song.setting, one.song.set
        set_indexes[setting + 1] = 4 * one.row
        entry_songs[setting] = one.song_id
        if setting < len(item_denial):
            item_denial[setting] = item_denial[base]
    lines = [
        "; The songs of a custom-audio build and the copies of the tables that send "
        "them, written by the build",
        "; (yi_tools/audio_songs.py). Features/Defaults/CustomAudio/Songs.asm says "
        "what this is.",
        "",
    ]
    lines += [f"!AudioTable_{name} = CustomAudio_{name}" for name in DEFINES]
    lines += ["", "macro CustomAudioSongs()"]
    if offsets is None:
        for one in placed:
            lines += [
                f"{one.label}:\t\t; {one.song.filename}",
                f'\tincbin "{_bin(one)}"',
            ]
    lines.append("CustomAudio_StreamPointers:")
    lines += [f"\tdl ${address:06X}" for address in stock.pointers]
    if offsets is None:
        lines += [f"\tdl {one.label}" for one in placed]
    else:
        lines += [
            f"\tdl ${FILE_ROW | offsets[part_name(one)]:06X}\t\t; {one.song.filename}, "
            "a file row"
            for one in placed
        ]
    lines.append("CustomAudio_BlockSets:")
    rows = [*stock.rows, *(one.slots for one in placed)]
    lines += [_db(row) for row in rows]
    for name, data in (
        ("ItemDenial", item_denial),
        ("BlockSetIndexes", set_indexes),
        ("EntrySongs", entry_songs),
    ):
        lines += [f"CustomAudio_{name}:", _db(data)]
    lines += ["endmacro", ""]
    return "\n".join(lines)


def _db(data: Iterable[int]) -> str:
    return "\tdb " + ",".join(f"${value:02X}" for value in data)


def _bin(one: Placed) -> str:
    return f"CustomAudio/Setting{one.song.setting:02X}.bin"


def write(
    output_dir: Path,
    stock: Stock | None,
    placed: Sequence[Placed],
    offsets: Mapping[str, int] | None = None,
) -> Path | None:
    """The fragment and the streams of ``placed`` under ``output_dir``'s
    :data:`ROOT_DIR`, cleared first, the fragment alone with the parts'
    ``offsets`` in the MSU-1 data file (:func:`fragment`); that root, or
    ``None`` with no songs, so the source's own fragment is read."""
    root = write_overlay(
        output_dir,
        ROOT_DIR,
        FRAGMENT,
        fragment(stock, placed, offsets) if stock is not None and placed else None,
    )
    if root is not None and offsets is None:
        for one in placed:
            (root / _bin(one)).write_bytes(one.stream)
    return root


# --- The MSU-1 data file ----------------------------------------------------------

#: What every part's name starts with: the module's own, which no other
#: feature's part names start with.
PART_PREFIX = "song:"
#: What the parts hold, as :func:`yi_tools.msu.owner` says it.
PART_OWNER = "imported songs"


def in_file(features: Iterable[str]) -> bool:
    """Whether a build with ``features`` keeps its songs' streams in the
    MSU-1 data file: custom-audio and MSU-1 data both on."""
    features = tuple(features)
    return CUSTOM_AUDIO.on(features) and MSU1.on(features)


def part_name(one: Placed) -> str:
    """The name of ``one``'s part of the MSU-1 data file: its song's id under
    :data:`PART_PREFIX`."""
    return f"{PART_PREFIX}{one.song.id}"


def is_part(name: str) -> bool:
    """Whether ``name`` is a song's part's name (:func:`part_name`)."""
    return name.startswith(PART_PREFIX)


def parts(placed: Iterable[Placed]) -> tuple[Part, ...]:
    """The parts of ``placed``, in their order: each its stream's bytes, which
    end themselves."""
    return tuple(Part(part_name(one), one.stream) for one in placed)
