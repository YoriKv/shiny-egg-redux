"""The compile step's part for a project's songs and song sets
(:mod:`yi_tools.custom_songs`) in a build with custom-audio: the songs the
sets play compiled, each set placed in the audio RAM of its template's set
(:data:`~yi_tools.custom_songs.TEMPLATES`, :func:`where`), and written as an
upload stream with the table rows that make the game send it
(``docs/yi/audio-songs.md``). A song no set plays builds nothing.

**Compiled** (:func:`prepare`): a package with :data:`TARGET`, the
custom-audio driver with the table limits a row's and an entry's byte allow,
then cut to what it plays (:func:`played_only`): the rows its ``$E0``
commands select, the samples those rows play, one directory entry per
distinct sample. Its echo is each set's own (:func:`prepared_set`). A
``.spc`` is refused by name: its driver is recognized against the stock
engine, which a custom-audio build does not assemble. A slot may name an
MSU-1 track (:func:`~yi_tools.custom_songs.track_slot`), which is not
compiled: :mod:`yi_tools.msu_music` plays it, and the stream points the slot's
song ID at no song. A set of a track alone
(:func:`~yi_tools.custom_songs.only_track`) has nothing here.

**Placed** (:func:`place_songs`): a set's songs together, by
:func:`yi_tools.audio_layout.place_set` over its set's audio RAM, as its
template's route and base row leave it, each at the song IDs of the slots
that play it; a slot without one of its own is the set's entry song
(``DATA_01B24B``). A sample the set holds without them is played from there
and not stored again (:func:`with_resident`). The tables were sized for the
sets' rows and entries, those samples' too (:func:`need`). An echo delay the
room cannot give is refused by name rather than shortened.

**Placed alone** (:func:`place_alone`): a song by itself, to be heard as it
was written, over the engine and nothing else (:data:`ALONE`). No build does
it.

**The stream** (:func:`upload_stream`) stands for the set's own upload after
the world map's, which it replaces in the set's row: the bytes that upload
writes into the engine's tables (the instrument rows the kept songs play,
the directory entries, the note table, the song pointers), then the songs'
pieces over them. Every other song pointer the route defined names the
world map's song where the set keeps that one whole (the pointer the
world map left, or one a later block wrote made the world map's again),
else the first slot's song: the stock set's other songs are not carried, and
game code may ask for them (a boss room's Kamek and fight themes). A set
whose template has ``own_songs`` (the world map's, the intro's) writes back
the songs its replaced block held that it keeps, with their rows and
pointers, and points every other song ID at its first slot's song. It
touches nothing of the global pack or the songs kept from the world map, so
the row's other blocks and it may go in either order
(:func:`yi_tools.audio.send_order`); a set that gives sounds up writes over
global pack samples, and the pack goes first
(:mod:`yi_tools.audio_give_up`).

**The row**: every set has its own, its template's base row with the
replaced blocks replaced by the stream's one, so the positional diff against
``!RAM_YI_Global_LoadedSPCBlocks`` sends it, and only it, after the world map
or any level set with the global pack. Each setting of the set's
``settings`` has its index point at the row and its entry song be a slot's
(:func:`entry_songs_of`), its item flag staying the music ID's
(:mod:`yi_tools.item_locks`). A set no setting names is built and placed all the
same. A bound template's set points its setting's index at the row and
leaves its entry song and item flag as they are; :func:`check_bound_routes`
checks the routes into and out of it. A Title set (:func:`is_title`) takes no
row: the reset's sends its stream in the stock title's place, which keeps the
samples of the sounds the title plays
(:attr:`~yi_tools.audio_layout.Where.sounds`).

**The tables** (:func:`fragment`): the five the game reads a setting's upload
and song by, copied from the build after the stream, with the sets' streams
and rows added, and the defines ``CODE_upload_music_data`` and
``CODE_01B25E`` read them by pointed at the copies; with a Title set the
stock title's stream is left out and its entry names an empty stream.
:func:`write` puts the fragment and the streams into the build's output
directory, on the include path ahead of
``Features/Defaults/CustomAudio/Songs.asm``.

**With MSU-1 data on too** (:func:`in_file`) the streams are parts of the
data file instead (:func:`parts`), after the added graphics files, each its
bytes alone, as the upload ends itself; a set's entry in the copied stream
pointers is a file row, :data:`yi_tools.msu.FILE_ROW` over its part's
offset, and only the copies are in the ROM. ``CODE_SPC700Upload`` reads a
file row's bytes from the file (``Features/CustomAudioMSU1.asm``).

Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from functools import partial
from pathlib import Path, PurePosixPath

from yi_tools import audio, audio_layout, brr, mml
from yi_tools.audio import Tables
from yi_tools.audio_give_up import (
    FIGHT_NAME,
    TAIL_NAME,
    GivenUp,
    NotGivenUp,
    Tail,
    check_routes,
    first_settings,
    given_up,
    kept_runs,
    report_line,
    same_in,
    stock_runs,
    stream_bytes,
    tail_for,
    taken,
    with_tail,
    without_tail,
    world_map_memory,
    written_by,
)
from yi_tools.audio_plan import Need, Planner, largest
from yi_tools.audio_plan import Plan as AudioPlan
from yi_tools.custom_songs import (
    AS_WRITTEN,
    NO_ECHO,
    OWN_SETTINGS,
    SPC,
    TEMPLATES,
    TO_MAP,
    CustomSong,
    CustomSongError,
    Slot,
    SongSet,
    library,
    package,
    spelled,
    track_slot,
)
from yi_tools.features import CUSTOM_AUDIO, MSU1
from yi_tools.mml.target import CUSTOM
from yi_tools.msu import FILE_ROW, Part
from yi_tools.paths import write_overlay
from yi_tools.rom_map import rom_offset
from yi_tools.sequence import (
    LOCAL,
    STOCK,
    Command,
    Compiled,
    Instrument,
    Sample,
    strip_echo,
)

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


@dataclass(frozen=True)
class PreparedSet:
    """A set's songs compiled, before they are placed: one row and stream
    for them all."""

    group: SongSet
    #: Each song a slot plays, once, in the order of the first slot that
    #: plays it, with the echo the set gives it.
    songs: tuple[Prepared, ...]
    #: The MSU-1 track a slot names, which is not among them; ``None`` for
    #: none.
    track: CustomSong | None = None


def prepare(
    folder: Path, songs: Iterable[CustomSong], sets: Iterable[SongSet]
) -> tuple[PreparedSet, ...]:
    """Each of ``sets``, its slots' songs among ``songs``
    (:func:`yi_tools.custom_songs.checked`), from the music folder
    ``folder``, compiled (:func:`compile_song`), none of them a track alone
    (:func:`~yi_tools.custom_songs.only_track`). A song no set plays is not
    compiled."""
    by_id = {song.id: song for song in songs}
    each = []
    for group in sets:
        slot = track_slot(group, by_id)
        each.append((group, None if slot is None else by_id[group.slots[slot]]))
    played = dict.fromkeys(id for group, track in each for id in _played(group, track))
    compiled = {id: compile_song(folder, by_id[id]) for id in played}
    return tuple(prepared_set(group, compiled, track) for group, track in each)


def _played(group: SongSet, track: CustomSong | None) -> tuple[str, ...]:
    """The id of each song ``group`` plays but its ``track``, in the order of
    the first slot that plays it."""
    left_out = (None, None if track is None else track.id)
    return tuple(
        dict.fromkeys(id for id in group.cast().values() if id not in left_out)
    )


def prepared_set(
    group: SongSet, compiled: Mapping[str, Prepared], track: CustomSong | None = None
) -> PreparedSet:
    """``group`` with its songs, by id in ``compiled``
    (:func:`compile_song`), each given the echo the set's file says, and the
    ``track`` one of its slots names."""
    return PreparedSet(
        group,
        tuple(_with_echo(compiled[id], group) for id in _played(group, track)),
        track,
    )


def compile_song(folder: Path, song: CustomSong) -> Prepared:
    """``song``, from the music folder ``folder``, compiled for
    :data:`TARGET` and cut to what it plays, its echo as written; refused by
    name for a ``.spc``, a missing package or samples folder, and MML that
    does not compile."""
    if song.kind == SPC:
        raise CustomSongError(
            f"{song.filename}: a {SPC} song is not built yet: its driver is "
            "recognized against the stock sound engine, which a custom-audio "
            "build does not assemble"
        )
    source = package(folder, song)
    try:
        compiled = mml.compile_file(source, TARGET, library(folder, song))
    except mml.MmlError as error:
        raise CustomSongError(f"{song.filename}: {error}") from None
    compiled, cut = played_only(compiled)
    compiled, trims = trimmed(compiled)
    return Prepared(song, compiled, (*compiled.report, *cut, *trims))


def _with_echo(item: Prepared, group: SongSet) -> Prepared:
    """``item`` with the echo ``group`` gives it, and a line saying what
    changed."""
    echo, compiled = group.song_echo(item.song.id), item.compiled
    if echo == AS_WRITTEN:
        return item
    if echo == NO_ECHO:
        dry = strip_echo(compiled)
        lines = dry.report[len(compiled.report) :]
        compiled = replace(dry, report=compiled.report)
    else:
        assert isinstance(echo, int)
        if compiled.echo is None or compiled.echo <= echo:
            return item
        lines = (f"Echo delay lowered from {compiled.echo} to {echo} by its slot",)
        compiled = replace(compiled, echo=echo)
    return replace(item, compiled=compiled, report=(*item.report, *lines))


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
            "Unused instrument rows: "
            f"{len(song.instruments) - len(instruments)} left out"
        )
    played = {(s.data, s.loop) for s in samples}
    unplayed = [s for s in song.samples if (s.data, s.loop) not in played]
    if unplayed:
        lines.append(
            f"Unplayed samples: {len(unplayed)} left out "
            f"({sum(len(s.data) for s in unplayed):,} bytes)"
        )
    shared = len(song.samples) - len(unplayed) - len(samples)
    if shared:
        lines.append(f"Duplicate samples: {shared} merged")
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


def trimmed(song: Compiled) -> tuple[Compiled, tuple[str, ...]]:
    """``song`` with each sample cut to what the DSP plays of it
    (:func:`yi_tools.brr.trimmed`), every row and entry as it was; a line
    saying what went, none when nothing did."""
    samples = []
    cut = []
    for sample in song.samples:
        data = brr.trimmed(sample.data, sample.loop)
        if len(data) < len(sample.data):
            cut.append(len(sample.data) - len(data))
            loop = sample.loop if sample.loop < len(data) else 0
            sample = replace(sample, data=data, loop=loop)
        samples.append(sample)
    if not cut:
        return song, ()
    return replace(song, samples=tuple(samples)), (
        f"Samples trimmed to what plays: {len(cut)} "
        f"({sum(cut):,} unheard bytes at the end)",
    )


# --- The sets -----------------------------------------------------------------


def where(template: str) -> audio_layout.Where:
    """Where a set on the template ``template`` is placed: its
    setting, reached by its route, keeping what it keeps
    (:class:`~yi_tools.custom_songs.Template`)."""
    held = TEMPLATES[template]
    return audio_layout.Where(
        held.setting,
        held.before,
        held.keep,
        held.global_pack,
        held.keep_songs,
        held.own_songs,
        held.sounds,
    )


def check_sets(tables: Tables, prepared: Iterable[PreparedSet]) -> None:
    """Refuse by name, before anything is laid out for them, a set whose
    rows or entries reach past what a row's byte can name
    (:data:`INDEX_LIMIT`)."""
    for item in prepared:
        group = item.group
        songs = [one.compiled for one in item.songs]
        rows, entries = _taken(songs)
        row, entry = _ends(tables, where(group.template), songs)
        if row > INDEX_LIMIT or entry > INDEX_LIMIT:
            raise CustomSongError(
                f"{group.filename}: {rows} instrument rows and {entries} directory "
                f"entries reach row {row - 1} and entry ${entry - 1:02X}; a row "
                f"names entries and an $E0 rows below ${INDEX_LIMIT:02X}"
            )


def _taken(songs: Sequence[Compiled]) -> tuple[int, int]:
    """The instrument rows and directory entries ``songs`` take in one set."""
    held = [audio_layout.Member(one, ()) for one in songs]
    return (
        sum(len(one.instruments) for one in songs),
        len(audio_layout.shared_samples(held)[0]),
    )


def _ends(
    tables: Tables, at: audio_layout.Where, songs: Sequence[Compiled]
) -> tuple[int, int]:
    """The instrument row and directory entry past those of ``songs`` placed
    at ``at``."""
    rows, entries = _taken(songs)
    return (
        audio_layout.first_row(tables, at) + rows,
        audio_layout.first_entry(tables, at) + entries,
    )


def need(
    tables: Tables, plan: AudioPlan | Planner, prepared: Iterable[PreparedSet]
) -> Need:
    """The rows and entries past ``plan``'s first ones that the sets take,
    each from its stock set's first
    (:func:`yi_tools.audio_layout.first_row`,
    :func:`~yi_tools.audio_layout.first_entry`)."""
    return _need(
        plan,
        [
            _ends(
                tables,
                where(item.group.template),
                [one.compiled for one in item.songs],
            )
            for item in prepared
        ],
    )


def _need(plan: AudioPlan | Planner, ends: Iterable[tuple[int, int]]) -> Need:
    """The rows and entries past ``plan``'s first ones up to ``ends``."""
    return largest(
        Need(max(0, row - plan.first_row), max(0, entry - plan.first_entry))
        for row, entry in ends
    )


# --- Placing ------------------------------------------------------------------


@dataclass(frozen=True)
class Cast:
    """A slot of a set as placed: the song ID it answers and what plays."""

    slot: Slot
    song_id: int
    #: The imported song's or track's id, ``None`` for a slot that keeps the
    #: route's song (:data:`yi_tools.custom_songs.KEPT`).
    song: str | None
    #: The slot whose song it plays by alias, ``None`` for none.
    via: str | None
    #: The echo the set gives that song (:meth:`yi_tools.custom_songs.SongSet.
    #: echo_of`), ``None`` for a slot that keeps the route's.
    echo: str | int | None


@dataclass(frozen=True)
class Placed:
    """A set placed: its stream, and where the game finds it."""

    group: SongSet
    #: The song ID of its first slot that plays an AddmusicK song, which
    #: every song ID the stream does not keep falls back to.
    song_id: int
    #: Its stream's block ID and its row, both new.
    block: int
    row: int
    #: The row's four slots.
    slots: tuple[int, int, int, int]
    layout: audio_layout.Layout
    stream: bytes
    #: The bytes of its sequences (phrase list, patterns, tracks and
    #: subroutines) and of its samples, in audio RAM: its songs' together,
    #: each distinct sample once.
    sequence: int
    samples: int
    #: Every line a person is told of it.
    report: tuple[str, ...]
    #: What it gives up of the stock sounds, ``None`` for nothing.
    given_up: GivenUp | None = None
    #: The tail every row with the global pack sends, when any set gives
    #: sounds up (:mod:`yi_tools.audio_give_up`); the same for every set.
    tail: Tail | None = None
    #: The song ID each of its settings starts, where it is not
    #: :attr:`song_id`.
    entries: tuple[tuple[int, int], ...] = ()
    #: Each slot as placed, in its template's order.
    cast: tuple[Cast, ...] = ()
    #: Each song's id, sequence bytes and sample bytes.
    member_bytes: tuple[tuple[str, int, int], ...] = ()

    @property
    def label(self) -> str:
        """Its stream's label in the fragment, by its block."""
        return f"CustomAudio_Stream{self.block:02X}"

    def entry_of(self, setting: int) -> int:
        """The song ID ``setting`` starts when it loads this row."""
        return dict(self.entries).get(setting, self.song_id)


def casting(group: SongSet, entry_songs: bytes) -> tuple[Cast, ...]:
    """Each slot of ``group``'s template as it places: what plays as its file
    and its template's defaults say, a slot without a song ID of its own
    answering its setting's entry song."""
    played = group.cast()
    return tuple(
        Cast(
            slot,
            entry_songs[group.set] if slot.song_id is None else slot.song_id,
            played[slot.key],
            group.via(slot.key),
            group.echo_of(slot.key),
        )
        for slot in TEMPLATES[group.template].slots
    )


def entry_songs_of(
    group: SongSet, cast: Sequence[Cast], entry_songs: bytes
) -> tuple[tuple[int, int], ...]:
    """The song ID each setting of a set starts: the stock entry song of a
    stock setting where a slot that plays a song answers it, else the first
    slot's; :data:`~yi_tools.custom_songs.OWN_SETTINGS`, which have no
    stock song, the first slot's."""
    answered = {one.song_id for one in cast if one.song is not None}
    found = []
    for setting in group.settings:
        if setting not in OWN_SETTINGS and entry_songs[setting] in answered:
            found.append((setting, entry_songs[setting]))
        else:
            found.append((setting, cast[0].song_id))
    return tuple(found)


def place_songs(
    tables: Tables,
    entry_songs: bytes,
    prepared: Sequence[PreparedSet],
    in_file: bool = False,
) -> tuple[Placed, ...]:
    """Each set of ``prepared`` placed in the build of ``tables`` (laid out
    for them; a tail it has read back is left out, :func:`without_tail`),
    whose ``DATA_01B24B`` is ``entry_songs``, with the room of the stock
    sounds it gives up where its file asks (:func:`given_up`), the samples
    it holds already played from there (:func:`with_resident`), the rest
    downsampled where its file asks and it does not fit (:func:`fit_set`),
    its stream reported in the MSU-1 data file when ``in_file``: refused by
    name for a set over its room or an echo delay the room cannot give
    (:class:`DoesNotFit`, with how far it fits), a stock
    instrument that plays a sound it gives up, and entries it cannot give up
    in its set. With any that gives sounds up, the rows send the tail of
    every entry any gives up, and every route through one is checked
    (:func:`yi_tools.audio_give_up.check_routes`)."""
    tables = without_tail(tables)
    found = []
    pooled = sorted({e for item in prepared for e in item.group.give_up_sounds})
    # Each set adds a stream, and a row but a Title set, which the reset's
    # row sends in the title's stream's place.
    rows_added = 0
    for n, item in enumerate(prepared):
        group, songs = item.group, item.songs
        at = where(group.template)
        block = 3 * (len(tables.streams) + n) + 1
        if is_title(group):
            row_here = tables.row_of[audio.RESET]
        else:
            row_here = len(tables.rows) + rows_added
            rows_added += 1
        cast = casting(group, entry_songs)
        given = None
        if group.give_up_sounds:
            try:
                given = given_up(tables, group.set, group.give_up_sounds)
            except NotGivenUp as why:
                raise CustomSongError(f"{group.filename}: {why}") from None
            for one in songs:
                _check_stock_rows(group, one, given)
        songs = with_resident(tables, at, songs, given)
        ids = {
            one.song.id: tuple(c.song_id for c in cast if c.song == one.song.id)
            for one in songs
        }
        silent = [
            c.song_id
            for c in cast
            if item.track is not None and c.song == item.track.id
        ]

        def laid(lay, compiled, songs=songs, ids=ids, given=given, at=at):
            return lay(
                tables,
                at,
                [
                    audio_layout.Member(c, ids[one.song.id], _label(one.song))
                    for one, c in zip(songs, compiled, strict=True)
                ],
                released=() if given is None else given.samples,
                silenced=() if given is None else given.entries,
            )

        compiled, layout, halved = fit_set(
            group,
            songs,
            partial(laid, audio_layout.place_set),
            partial(laid, audio_layout.sketch),
        )
        held = [audio_layout.Member(c, ()) for c in compiled]
        distinct = audio_layout.shared_samples(held)[0]
        restored = (
            () if given is None else [e for e in pooled if e not in given.entries]
        )
        each = tuple(
            (one.song.id, *audio_layout.song_bytes(c))
            for one, c in zip(songs, compiled, strict=True)
        )
        gave = () if given is None else (report_line(given),)
        placed = Placed(
            group,
            layout.song_id,
            block,
            row_here,
            _slots(tables, at, block),
            layout,
            upload_stream(tables, at, layout, given, restored, silent),
            sum(size for _, size, _ in each),
            sum(len(s.data) for s in distinct),
            (),
            given,
            entries=entry_songs_of(group, cast, entry_songs),
            cast=cast,
            member_bytes=each,
        )
        final = [
            replace(one, compiled=c) for one, c in zip(songs, compiled, strict=True)
        ]
        report = _report(placed, final, item.track, (*halved, *gave), in_file)
        found.append(replace(placed, report=report))
    streams = len(found)
    if any(one.given_up is not None for one in found):
        found = _with_tail(tables, found)
        streams += len(tails_of(found))
    if any(TEMPLATES[one.group.template].bound for one in found):
        check_bound_routes(tables, songs_tables(tables, found), found)
    if (
        3 * (len(tables.streams) + streams) - 2 > 0xFF
        or len(tables.rows) + rows_added > 0x40
    ):
        raise CustomSongError(
            f"{len(found)} song sets: the tables' byte indexes reach no more "
            "streams or rows"
        )
    return tuple(found)


#: Where a song is placed to be heard alone: the reset's set, the title's
#: song, samples and instrument rows all the song's to take, so the engine
#: and its tables are all that stays. No template: a set cannot name it.
ALONE = audio_layout.Where(
    audio.RESET, before=(), keep=(0,), keep_songs=False, all_rows=True
)


def alone_need(tables: Tables, plan: AudioPlan | Planner, item: Prepared) -> Need:
    """The rows and entries past ``plan``'s first ones that ``item`` takes at
    :data:`ALONE`, as :func:`need` has a set's."""
    song = _with_stock_samples(tables, item.compiled)
    return _need(plan, [_ends(tables, ALONE, [song])])


def place_alone(tables: Tables, item: Prepared) -> audio_layout.Layout:
    """``item`` placed at :data:`ALONE` in the build of ``tables`` as song
    ``$01``, its echo as written and its samples whole, a stock sample it
    plays placed with its own; refused by name when that does not fit."""
    name = item.song.filename
    try:
        layout = audio_layout.place(
            tables, ALONE, _with_stock_samples(tables, item.compiled)
        )
    except audio_layout.LayoutError as why:
        raise CustomSongError(
            f"{name}: does not fit in audio memory by itself: {why}"
        ) from None
    if layout.echo_delay != layout.echo_asked:
        raise CustomSongError(
            f"{name}: does not fit in audio memory by itself with its echo delay "
            f"{layout.echo_asked}; the longest that fits is {layout.echo_delay}"
        )
    return layout


def _with_stock_samples(tables: Tables, song: Compiled) -> Compiled:
    """``song`` with each stock sample its rows play (the global pack's, which
    a level keeps) as one of its own."""
    entries = sorted({r.value for r in song.instruments if r.source == STOCK})
    if not entries:
        return song
    aram, _ = audio.residency(tables, TO_MAP)
    samples, directory = list(song.samples), list(song.directory)
    own = {}
    for entry in entries:
        at = aram.addresses.entry_at(entry)
        start, loop = aram.word(at), aram.word(at + 2)
        data = bytes(aram.memory[start : start + audio.sample_size(aram, start)])
        own[entry] = len(directory)
        directory.append(len(samples))
        samples.append(Sample(f"stock ${entry:02X}", data, loop - start))
    return replace(
        song,
        samples=tuple(samples),
        directory=tuple(directory),
        instruments=tuple(
            replace(r, source=LOCAL, value=own[r.value]) if r.source == STOCK else r
            for r in song.instruments
        ),
    )


def _playback(sample: Sample) -> tuple[bytes, int | None]:
    """What the DSP plays of ``sample``, by which one stands for another: its
    blocks cut as a song's are (:func:`yi_tools.brr.trimmed`), and its loop,
    ``None`` for one that does not loop, whatever loop address it is given."""
    data = brr.trimmed(sample.data, sample.loop)
    return data, sample.loop if brr.Sample(data).loops else None


def with_resident(
    tables: Tables,
    at: audio_layout.Where,
    songs: Sequence[Prepared],
    given: GivenUp | None = None,
) -> tuple[Prepared, ...]:
    """``songs`` of a set placed at ``at``, less each sample that plays as one
    the set holds without them (:func:`_playback`, :func:`yi_tools.
    audio_layout.resident_samples`): the rows that play it name that one's
    entry instead, their envelope and tuning as written, and a line says so.
    A sample ``given`` gives up is not there to play; one a set before ``at``'s
    gave up is back (:mod:`yi_tools.audio_give_up`)."""
    released = () if given is None else given.samples
    held: dict[tuple[bytes, int | None], int] = {}
    for entry, sample in audio_layout.resident_samples(tables, at, released).items():
        held.setdefault(_playback(sample), entry)
    return tuple(_playing(item, held) for item in songs)


def _playing(item: Prepared, held: Mapping[tuple[bytes, int | None], int]) -> Prepared:
    """``item`` with each sample ``held`` has the like of played from the entry
    it gives."""
    song = item.compiled
    entry_of = [held.get(_playback(sample)) for sample in song.samples]
    if not any(entry is not None for entry in entry_of):
        return item

    def swapped(row: Instrument) -> Instrument:
        if row.source != LOCAL:
            return row
        entry = entry_of[song.directory[row.value]]
        return row if entry is None else replace(row, source=STOCK, value=entry)

    compiled, _ = played_only(
        replace(song, instruments=tuple(swapped(row) for row in song.instruments))
    )
    lines = tuple(
        f"{sample.name}: uses the stock sample, {len(sample.data):,} bytes saved"
        for sample, entry in zip(song.samples, entry_of, strict=True)
        if entry is not None
    )
    return replace(item, compiled=compiled, report=(*item.report, *lines))


def _label(song: CustomSong) -> str:
    """What the names of ``song``'s pieces in a set's layout start with."""
    return f"{song.filename}: "


def _check_stock_rows(group: SongSet, item: Prepared, given: GivenUp) -> None:
    """Refuse by name a set with a song whose stock instrument plays a sample
    the set gives up: the sample is not there in its levels."""
    for n, row in enumerate(item.compiled.instruments):
        if row.source == STOCK and row.value in given.entries:
            raise CustomSongError(
                f"{group.filename}: instrument row {n} of {item.song.filename} "
                f"plays stock sample ${row.value:02X}, which give_up_sounds gives "
                "up; turn it off or play another instrument"
            )


def _with_tail(tables: Tables, found: Sequence[Placed]) -> list[Placed]:
    """``found`` with the tail: each set's row sending it in its last slot,
    or that slot empty for a set that gives sounds up; every route through
    such a set checked, and that no other set's stream writes over a tail its
    row sends."""
    pooled = sorted({e for one in found if one.given_up for e in one.given_up.entries})
    tail = tail_for(tables, 3 * (len(tables.streams) + len(found)) + 1, pooled)
    placed = [
        replace(
            one,
            slots=tail.on(one.slots)
            if one.given_up is None
            else with_tail(one.slots, tail.pack, audio.EMPTY),
            tail=tail,
        )
        for one in found
    ]
    songs = songs_tables(tables, placed)
    for one in placed:
        written = [False] * audio.ARAM_SIZE
        for chunk in audio.read_stream(b"", FILE_ROW, one.block, one.stream).chunks:
            written[chunk.dest : chunk.end] = [True] * (chunk.end - chunk.dest)
        sent = {held.block for held in tail.streams}.intersection(one.slots)
        _check_apart(songs, one.group.filename, sent, written)
    check_routes(
        tables,
        songs,
        {
            one.group.settings[0]: (one.group.set, one.given_up)
            for one in placed
            # A set no setting loads is on no route.
            if one.given_up is not None and one.group.settings
        },
        {
            one.group.settings[0]: [c.song_id for c in one.cast if c.song is not None]
            for one in placed
            if one.group.settings
        },
    )
    return placed


def check_bound_routes(tables: Tables, songs: Tables, placed: Sequence[Placed]) -> None:
    """Raise unless every route through a set on a bound template
    (:attr:`~yi_tools.custom_songs.Template.bound`) keeps what it should.
    ``tables`` is the build the songs were placed in, ``songs`` the same
    with their streams, the tail and the rows (:func:`songs_tables`); each
    route is also taken with the stock rows of the settings before the
    set's on its template's route, where a set of the project takes them (a
    Baby Bowser set before the credits, a World map set before either).

    - **Into it**, by its template's route, and with any other row between
      the world map and the rest (:func:`_routes_into`): what its set keeps
      (the blocks it keeps and the songs from the world map, :func:`yi_tools.
      audio_give_up.kept_runs`; with :attr:`~yi_tools.audio_layout.Where.
      own_songs` the instrument rows those songs play too) is as the same
      route leaves it through the base row, and its stream was sent.
    - **Out of it**, to any row: what that row's blocks write is as on the
      route that skips the set, but for what a song on it gives up. With
      :attr:`~yi_tools.audio_layout.Where.own_songs`, also as the base row
      leaves it, and so is every song that reads whole after the base row
      (its sequence, pointer, directory entries and samples) but the stock
      songs the set took the place of (:func:`_read_after`)."""
    firsts = first_settings(songs)
    giving = {one.row: one.given_up for one in placed if one.given_up is not None}
    for one in placed:
        template = TEMPLATES[one.group.template]
        if not template.bound:
            continue
        at = where(one.group.template)
        stock = {
            s: tables.row_of[s]
            for s in at.before
            if songs.row_of[s] != tables.row_of[s]
        }
        variants = [songs]
        if stock:
            variants.append(replace(songs, row_of={**songs.row_of, **stock}))
        held = audio_layout.base_tables(tables, at)
        base = held.rows[held.row_of[at.setting]]
        # The base row sends the tail as a stock row does: a route from a
        # set that gives sounds up has it restored.
        tail = tail_of(placed)
        if tail is not None:
            base = tail.on(base)
        keep = [*kept_runs(tables, at), *audio_layout.sound_runs(tables, at)]
        if at.own_songs is not None:
            rows = tables.addresses.instruments
            last = rows + audio.INSTRUMENT_SIZE * audio_layout.first_row(tables, at)
            keep = [*keep, (rows, last)]
        # A set reached by no setting before its own (the title's) is left
        # for the settings game code uploads next, the intro and the world
        # map, and read after them as after its base row.
        reads = at.own_songs is not None or not at.before
        exits = (
            firsts if at.before else [audio.EVENT_NAMES[n] for n in ("intro", "map")]
        )
        for variant in variants:
            reference_tables = replace(
                variant,
                # The base row's streams are the stock ones: a Title set's
                # takes the title's block.
                streams={**variant.streams, **tables.streams},
                rows=(*variant.rows, base),
                row_of={**variant.row_of, at.setting: len(variant.rows)},
            )
            # The world map's own set is not entered from itself, nor the
            # title's from a row it shares (music IDs $0E and $0F): the
            # same row uploads nothing.
            others = [
                s
                for s in firsts
                if variant.row_of[s] != one.row
                or at.setting not in (audio.EVENT_NAMES["map"], audio.RESET)
            ]
            for route in _routes_into(at, others):
                aram, uploads = audio.residency(variant, route)
                reference, _ = audio.residency(reference_tables, route)
                same_in(aram, reference, keep, route)
                if one.block not in uploads[-1].blocks:
                    raise RuntimeError(
                        f"{one.group.filename}: the route "
                        f"{' '.join(spelled(s) for s in route)} does not send its "
                        "stream"
                    )
            for after in firsts:
                if variant.row_of[after] == one.row:
                    continue
                route = (*at.route, after)
                aram, _ = audio.residency(variant, route)
                straight, _ = audio.residency(variant, (*at.before, after))
                there = giving.get(variant.row_of[after])
                written = written_by(variant, after, there)
                same_in(aram, straight, written, route)
                if reads and after in exits:
                    reference, _ = audio.residency(reference_tables, route)
                    read = _read_after(tables, at, reference)
                    same_in(aram, reference, [*written, *read], route)


def _routes_into(
    at: audio_layout.Where, others: Sequence[int]
) -> list[tuple[int, ...]]:
    """The routes :func:`check_bound_routes` enters ``at``'s set by: its
    template's, and with each of ``others`` between the world map and the
    rest of it; for the world map's own set, the map, one of ``others``,
    and the map again. None for a set its route does not reach by the
    world map (the intro's, after the title alone), but the reset's own
    set, the title's, which a game over's quit also uploads: the world
    map, one of ``others``, and the reset's setting again."""
    route = at.route
    world_map = audio.EVENT_NAMES["map"]
    if at.setting == audio.RESET:
        return [route, *((audio.RESET, world_map, s, audio.RESET) for s in others)]
    if world_map not in route:
        return [route]
    cut = route.index(world_map) + 1
    rest = route[cut:] or (world_map,)
    return [route, *((*route[:cut], s, *rest) for s in others)]


def _read_after(
    tables: Tables, at: audio_layout.Where, reference: audio.Aram
) -> list[tuple[int, int]]:
    """The runs of every song that reads whole in ``reference``, a route
    through ``at``'s base row and on, with its pointer, directory entries
    and samples: but a song of :attr:`~yi_tools.audio_layout.Where.
    own_songs` (with none, any song) whose pointer a block ``at``'s set
    replaces wrote, which the set's song takes the place of."""
    addresses = tables.addresses
    replaced = set(audio_layout.replaced(tables, at))
    found = []
    names = set()
    for song in audio.SONG_IDS:
        pointer = addresses.song_pointer_at(song)
        if not reference.written(pointer, 2):
            continue
        answered = at.own_songs is None or song in at.own_songs
        if answered and reference.writer[pointer] in replaced:
            continue
        walked, stale = audio.resident_song(reference, song)
        if walked is None or stale:
            continue
        found += [*audio.runs_of(walked.reached), (pointer, pointer + 2)]
        names.add(f"song ${song:02X}")
    selected = audio.sample_use(reference).selected
    played = [entry for entry, by in selected.items() if not names.isdisjoint(by)]
    return found + audio.entry_runs(reference, played)


def tail_of(placed: Iterable[Placed]) -> Tail | None:
    """The tail ``placed`` send, ``None`` when no set gives sounds up."""
    return next((one.tail for one in placed if one.tail is not None), None)


def tails_of(placed: Iterable[Placed]) -> tuple[Tail, ...]:
    """Each tail of ``placed`` with a stream of its own, in block order
    (:attr:`yi_tools.audio_give_up.Tail.streams`)."""
    tail = tail_of(placed)
    return () if tail is None else tail.streams


#: The stock title's stream with a Title set: no chunk, and the jump
#: (Banks/Bank50.asm's ``YI_SPCTitle``).
TITLE_LABEL = "YI_SPCTitle"
EMPTY_STREAM = bytes(4)


def is_title(group: SongSet) -> bool:
    """Whether ``group`` is on the template of the reset's setting,
    the Title template: its stream goes in the reset's row, in the title's
    stream's place."""
    return TEMPLATES[group.template].setting == audio.RESET


def title_of(placed: Iterable[Placed]) -> Placed | None:
    """The Title set among ``placed``, ``None`` for none."""
    return next((one for one in placed if is_title(one.group)), None)


def songs_tables(tables: Tables, placed: Sequence[Placed]) -> Tables:
    """``tables`` as the build with ``placed`` has them: their streams and the
    tails', the stock rows sending the tail, and each set's row."""
    streams = dict(tables.streams)
    for block, data in [
        *((one.block, one.stream) for one in placed),
        *((tail.block, tail.stream) for tail in tails_of(placed)),
    ]:
        streams[block] = audio.read_stream(b"", FILE_ROW, block, data)
    # A Title set's stream is sent in the title's place, whose block names an
    # empty stream (fragment).
    title = title_of(placed)
    if title is not None:
        stock = audio.title_block(tables)
        assert stock is not None
        streams[stock] = audio.read_stream(b"", FILE_ROW, stock, title.stream[-4:])
    row_of = dict(tables.row_of)
    for one in placed:
        for setting in one.group.sent_for:
            row_of[setting] = one.row
    return replace(
        tables,
        streams=streams,
        rows=_block_sets(tables.rows, placed),
        row_of=row_of,
    )


def _block_sets(
    stock: Iterable[tuple[int, ...]], placed: Sequence[Placed]
) -> tuple[tuple[int, ...], ...]:
    """The block-set rows of the build with ``placed``: the ``stock`` ones
    sending the tail, the reset's a Title set's, then each other set's."""
    tail, title = tail_of(placed), title_of(placed)
    rows = [row if tail is None else tail.on(row) for row in stock]
    if title is not None:
        rows[title.row] = title.slots
    return (*rows, *(one.slots for one in placed if one is not title))


# --- Downsampling to fit ------------------------------------------------------

#: The most times a sample is halved to fit: to a quarter of its rate.
HALVINGS = 2


class DoesNotFit(CustomSongError):
    """A set refused for its room or its echo, with how far its songs ``fit``
    as last tried, after any downsampling, at the echo delay they ask for."""

    def __init__(
        self, reason: str, details: Sequence[str], fit: audio_layout.Fit
    ) -> None:
        super().__init__(reason, details)
        self.fit = fit


def fit_set(
    group: SongSet,
    items: Sequence[Prepared],
    place: Callable[[tuple[Compiled, ...]], audio_layout.Layout],
    measure: Callable[[tuple[Compiled, ...]], audio_layout.Fit],
) -> tuple[tuple[Compiled, ...], audio_layout.Layout, tuple[str, ...]]:
    """``items``, ``group``'s songs, as ``place`` lays them out together,
    with the lines that say which samples were halved to fit: none for songs
    that fit as they are. With ``downsample`` in ``group``'s file, songs
    whose pieces do not fit, or that get a shorter echo delay than they ask
    for, have the rate of their largest sample halved, in every song that
    plays it, and are placed again, until they fit or no sample can be halved
    further (:func:`_halve_largest`). Refused by name when they do not fit
    (:class:`DoesNotFit`), its details the bytes needed and free as
    ``measure`` has them, that downsampling was not enough, and each song's
    bytes."""
    where = f"the {TEMPLATES[group.template].name} template's audio memory"
    originals = tuple(item.compiled for item in items)
    compiled = originals
    halvings: dict[tuple[bytes, int], int] = {}
    spent: set[tuple[bytes, int]] = set()
    while True:
        layout = None
        try:
            layout = place(compiled)
        except audio_layout.NoRoom:
            pass
        except audio_layout.LayoutError as why:
            raise CustomSongError(
                f"{group.filename}: does not fit in {where}: {why}"
            ) from None
        if layout is not None and layout.echo_delay == layout.echo_asked:
            return compiled, layout, _halving_lines(items, compiled, halvings)
        smaller = (
            _halve_largest(originals, compiled, halvings, spent)
            if group.downsample
            else None
        )
        if smaller is not None:
            compiled = smaller
            continue
        fit = measure(compiled)
        if layout is None:
            what = "does not fit"
            details = _room_lines(fit)
        else:
            what = f"echo delay {layout.echo_asked} does not fit"
            details = [
                f"longest echo delay that fits: {layout.echo_delay}",
                f'give its slots echo {layout.echo_delay} or "{NO_ECHO}"',
            ]
        if group.downsample:
            details.append("samples downsampled as far as they go")
        details += _song_lines(items, compiled)
        raise DoesNotFit(f"{group.filename}: {what} in {where}", details, fit)


def _room_lines(fit: audio_layout.Fit) -> list[str]:
    """What a refusal says of the room ``fit`` lacks, which no echo delay
    makes up: the bytes needed and free, and the first thing that found no
    run."""
    free = (
        f"{fit.over:,} more than the {fit.room:,} free"
        if fit.over > 0
        else f"{fit.room:,} free"
    )
    if fit.echo_unplaced:
        name, size = f"echo buffer, delay {fit.echo_asked}", fit.echo_unplaced
    else:
        name, size = fit.unplaced[0].name, fit.unplaced[0].size
    lines = [
        f"needs {fit.total:,} bytes ({fit.breakdown}), {free}",
        f"{name}: {size:,} bytes, fits in no free piece",
    ]
    if fit.echo_asked is not None:
        lines.append("does not fit at any echo delay")
    return lines


def _song_lines(items: Sequence[Prepared], compiled: Sequence[Compiled]) -> list[str]:
    """A set's songs and their bytes, for a refusal."""
    lines = [
        _song_line(item.song, *audio_layout.song_bytes(song))
        for item, song in zip(items, compiled, strict=True)
    ]
    if len(items) > 1:
        lines.append("a sample two songs play counts once")
    return lines


def _named(one: CustomSong | SongSet) -> str:
    """A song or a set as a person is told it: ``Room (room.json)``."""
    return f"{one.name} ({one.filename})"


def _song_line(song: CustomSong, sequence: int, samples: int) -> str:
    """A song and its bytes."""
    return f"{_named(song)}: {audio_layout.breakdown(sequence, samples)}"


def _key(sample: Sample) -> tuple[bytes, int]:
    return sample.data, sample.loop


def _halve_largest(
    originals: Sequence[Compiled],
    compiled: Sequence[Compiled],
    halvings: dict[tuple[bytes, int], int],
    spent: set[tuple[bytes, int]],
) -> tuple[Compiled, ...] | None:
    """``compiled`` with its largest sample halved once more, from
    ``originals``', in every song that plays it, and the tuning of each row
    that plays it scaled by the rate kept from the original's, so every note
    sounds at its pitch: the DSP's pitch is the note's times the row's
    multiplier (``CODE_spc_pitch_table_interpolate``), and a sample with
    fewer samples a period needs a step as much smaller. ``None`` when no
    sample can be halved further. A sample is told by its original bytes
    and loop; ``halvings`` counts each one's halvings and ``spent`` holds
    those that cannot shrink, both updated: a sample whose loop starts past
    its end, one that halving leaves no smaller, and one that would take a
    row's tuning to 0."""
    # Each distinct original sample, the songs and indexes that play it, in
    # the order the songs list them.
    where: dict[tuple[bytes, int], list[tuple[int, int]]] = {}
    for n, song in enumerate(originals):
        for at, sample in enumerate(song.samples):
            where.setdefault(_key(sample), []).append((n, at))
    while True:
        open_ = [
            key for key in where if key not in spent and halvings.get(key, 0) < HALVINGS
        ]
        if not open_:
            return None
        order = list(where)

        def size(key):
            n, at = where[key][0]
            return len(compiled[n].samples[at].data)

        # The largest, the first of equals: the same build picks the same.
        pick = max(open_, key=lambda key: (size(key), -order.index(key)))
        times = halvings.get(pick, 0) + 1
        n, at = where[pick][0]
        found = _halved(originals[n].samples[at], times)
        if found is None or len(found[0].data) >= size(pick):
            spent.add(pick)
            continue
        sample, ratio = found
        changed = list(compiled)
        for n, at in where[pick]:
            original = originals[n]
            rows = list(changed[n].instruments)
            for r, row in enumerate(original.instruments):
                if row.source == LOCAL and original.directory[row.value] == at:
                    rows[r] = replace(row, tuning=round(row.tuning * ratio))
                    if rows[r].tuning < 1 <= row.tuning:
                        break
            else:
                samples = list(changed[n].samples)
                samples[at] = replace(sample, name=original.samples[at].name)
                changed[n] = replace(
                    changed[n], samples=tuple(samples), instruments=tuple(rows)
                )
                continue
            break
        else:
            halvings[pick] = times
            return tuple(changed)
        spent.add(pick)


def _halved(sample: Sample, times: int) -> tuple[Sample, Fraction] | None:
    """``sample`` at its rate halved ``times`` times, its loop kept on a
    block (:func:`yi_tools.brr.resample`), and the ratio of the rate kept;
    ``None`` for a sample whose loop starts past its end."""
    decoded = brr.decode(sample.data)
    loop = None
    if decoded.loops:
        loop = sample.loop // audio.BRR_BLOCK * brr.BLOCK_SAMPLES
        if loop >= len(decoded.pcm):
            return None
    resampled = brr.resample(decoded.pcm, Fraction(1, 2**times), loop)
    encoded = brr.encode(resampled.pcm, resampled.loop)
    return Sample(sample.name, encoded.data, encoded.loop or 0), resampled.ratio


def _halving_lines(
    items: Sequence[Prepared],
    compiled: Sequence[Compiled],
    halvings: Mapping[tuple[bytes, int], int],
) -> tuple[str, ...]:
    """A line for each sample of ``items`` halved into ``compiled``'s, in the
    songs' order, each naming its song."""
    lines = []
    for item, song in zip(items, compiled, strict=True):
        for before, after in zip(item.compiled.samples, song.samples, strict=True):
            times = halvings.get(_key(before))
            if times is None:
                continue
            how = "halved" if times == 1 else "halved twice"
            lines.append(
                f"{before.name} ({item.song.name}): quality {how}, "
                f"{len(before.data):,} to {len(after.data):,} bytes"
            )
    return tuple(lines)


def _report(
    placed: Placed,
    songs: Sequence[Prepared],
    track: CustomSong | None,
    changes: Sequence[str],
    in_file: bool,
) -> tuple[str, ...]:
    """Every line a person is told of ``placed``, whose ``songs`` are as they
    were placed, in sections a blank line apart; ``track`` is the track it
    plays, ``changes`` what was halved and given up to fit the set."""
    group, layout = placed.group, placed.layout
    template = TEMPLATES[group.template]
    # A bound template's set plays for what the game runs, not a music ID.
    loaded = (
        f"Plays for: {template.serves}"
        if template.bound
        else f"Music IDs: {', '.join(map(spelled, group.settings)) or 'none'}"
    )
    delay = "off" if layout.echo_delay is None else f"delay {layout.echo_delay}"
    head = [
        _named(group),
        f"Template: {template.name}",
        loaded,
        f"Memory: {layout.fit.total:,} of {layout.room:,} bytes "
        f"({layout.fit.breakdown})",
        f"Echo: {delay}",
        f"{'MSU-1 data file' if in_file else 'ROM'}: {len(placed.stream):,} bytes",
    ]
    by_id = {one.song.id: one.song for one in songs}
    slots = ["Slots"]
    for one in placed.cast:
        if one.song is None:
            plays = "stock song"
        elif track is not None and one.song == track.id:
            plays = f"{_named(track)}, MSU-1 track"
        elif one.via is not None:
            plays = f"same as {template.slot(one.via).name}"
        else:
            plays = _named(by_id[one.song])
            if one.echo == NO_ECHO:
                plays += ", echo off"
            elif one.echo != AS_WRITTEN:
                plays += f", echo delay {one.echo} at most"
        slots.append(f"  {one.slot.name}: {plays}")
    each = ["Songs"]
    for one, (_, sequence, samples) in zip(songs, placed.member_bytes, strict=True):
        each.append(f"  {_song_line(one.song, sequence, samples)}")
        each += [f"    - {line}" for line in one.report]
    lines = [*head, "", *slots, "", *each]
    if changes:
        lines += ["", "Changes to fit", *(f"  - {line}" for line in changes)]
    return tuple(lines)


def _slots(
    tables: Tables, at: audio_layout.Where, block: int
) -> tuple[int, int, int, int]:
    """``at``'s base row with the blocks songs take the place of
    (:func:`yi_tools.audio_layout.replaced`) replaced by ``block``, in the
    first of their slots."""
    base = audio_layout.base_tables(tables, at)
    sent = set(audio_layout.replaced(tables, at))
    slots, placed = [], False
    for slot in base.rows[base.row_of[at.setting]]:
        if slot in sent:
            slots.append(audio.EMPTY if placed else block)
            placed = True
        else:
            slots.append(slot)
    assert placed
    return (slots[0], slots[1], slots[2], slots[3])


def upload_stream(
    tables: Tables,
    setting: int | audio_layout.Where,
    layout: audio_layout.Layout,
    given: GivenUp | None = None,
    restored: Sequence[int] = (),
    silent: Sequence[int] = (),
) -> bytes:
    """The stream that leaves ``setting``'s audio RAM, after its route
    (:class:`~yi_tools.audio_layout.Where`; a bare setting's, the world
    map), as the blocks it replaces and ``layout`` would: what those blocks
    write in the engine's tables, the stock entries ``restored`` and their
    samples as the world map leaves them (the tail's that the song keeps, which another
    song may have taken), ``layout``'s pieces, which write over what a song
    that gives sounds up takes (``given``), and every other song pointer the
    route defined: the world map's for a song the level keeps whole (left
    alone where the set's upload did not write it), else ``layout``'s song,
    so no song ID game code asks for reads stale data. The song IDs
    ``silent`` name no song: their pointers are ``$0000``, for which
    ``CODE_music_load_song`` plays nothing. With
    :attr:`~yi_tools.audio_layout.Where.own_songs`, the songs kept
    (:func:`~yi_tools.audio_layout.kept_songs`) are written back as the
    replaced blocks wrote them."""
    addresses = tables.addresses
    spot = audio_layout.where(setting)
    setting = spot.setting
    base = audio_layout.base_tables(tables, spot)
    aram, _ = audio.residency(base, spot.route)
    sent = audio_layout.replaced(tables, spot)
    world_map, _ = audio.residency(tables, TO_MAP)
    memory = bytearray(audio.ARAM_SIZE)
    written = [False] * audio.ARAM_SIZE
    for start, end, _ in addresses.regions:
        for at in range(start, end):
            if aram.writer[at] in sent:
                memory[at] = aram.memory[at]
                written[at] = True
    # The songs a set with Where.own_songs keeps (the world map's jingles)
    # were written by a block it replaces: the stream writes them back, so
    # no block of its row is sent for them and the order of the sends does
    # not matter.
    kept = audio_layout.kept_songs(tables, spot) if spot.own_songs is not None else []
    # The samples of the sounds that play while the set is resident (the
    # title's file menu's) were written by a block it replaces too.
    for start, end in [*kept, *audio_layout.sound_runs(tables, spot)]:
        for at in range(start, end):
            if aram.writer[at] in sent:
                memory[at] = aram.memory[at]
                written[at] = True
    returned = stock_runs(tables, restored)
    if returned:
        stock, pack = world_map_memory(tables), tables.global_pack
        for start, end in returned:
            if any(aram.writer[at] != pack for at in range(start, end)):
                raise RuntimeError(
                    f"setting ${setting:02X}'s set does not keep the global pack's "
                    f"{audio.hex_span(start, end)} for a song to write back"
                )
            memory[start:end] = stock[start:end]
            written[start:end] = [True] * (end - start)
    for piece in layout.pieces:
        memory[piece.address : piece.end] = piece.data
        written[piece.address : piece.end] = [True] * len(piece.data)
    own_at = addresses.song_pointer_at(layout.song_id)
    own = bytes(memory[own_at : own_at + 2])
    answered = {song for song, _ in layout.pointers}
    held = {at for start, end in kept for at in range(start, end)}
    for song in audio.SONG_IDS:
        pointer = addresses.song_pointer_at(song)
        if song in silent:
            memory[pointer : pointer + 2] = bytes(2)
            written[pointer : pointer + 2] = [True, True]
            continue
        if song in answered or not aram.written(pointer, 2):
            continue
        if spot.own_songs is not None:
            # A song the set keeps has its pointer written back above;
            # every other is the first slot's song.
            if pointer in held:
                continue
            memory[pointer : pointer + 2] = own
            written[pointer : pointer + 2] = [True, True]
            continue
        walked, stale = audio.resident_song(world_map, song)
        whole = (
            spot.keep_songs
            and walked is not None
            and not stale
            and all(aram.writer[at] == world_map.writer[at] for at in walked.reached)
        )
        if whole and aram.writer[pointer] == world_map.writer[pointer]:
            # The world map's pointer, which the route since missed; one a
            # set on the way wrote (row 9's $05 before the giant's fight) is
            # written back.
            continue
        # Game code asks a level for songs it does not start (a boss room's
        # Kamek and fight themes): a song not kept whole is this one again.
        memory[pointer : pointer + 2] = (
            world_map.word(pointer).to_bytes(2, "little") if whole else own
        )
        written[pointer : pointer + 2] = [True, True]
    apart = list(written)
    # The global pack, in slot 0, goes before the stream (audio_give_up), and
    # what the stream writes back is the pack's own bytes.
    for start, end in [*(taken(tables, given) if given else ()), *returned]:
        apart[start:end] = [False] * (end - start)
    kept_blocks = set(base.row_blocks(base.row_of[setting])).difference(sent)
    _check_apart(base, f"setting ${setting:02X}'s song stream", kept_blocks, apart)
    return stream_bytes(addresses, memory, written, tables.streams[sent[-1]].jump)


def _check_apart(
    tables: Tables, stream: str, others: Iterable[int], written: Sequence[bool]
) -> None:
    """Raise when ``stream``, which writes the bytes ``written`` marks, writes
    one that ``others``, blocks of its row, do: the order they are sent in
    would then matter."""
    for block in sorted(others):
        for chunk in tables.streams[block].chunks:
            if any(written[chunk.dest : chunk.end]):
                raise RuntimeError(
                    f"{stream} writes over block ${block:02X}'s chunk at "
                    f"${chunk.dest:04X}, which its row also sends"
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
    pass's ``labels`` they are read from: the entry songs the cartridge's,
    then the copy's past them, the added settings'."""
    names = audio.table_addresses(labels.get)

    def span(start: str, end: str, held: Mapping[str, int]) -> bytes:
        at = rom_offset(held[start])
        return bytes(image[at : at + held[end] - held[start]])

    entry_songs = span(*ENTRY_SONGS, labels)
    copy = span(audio.CUSTOM_TABLE_LABELS[-1], audio.CUSTOM_ENTRY_SONGS_END, labels)
    entry_songs += copy[len(entry_songs) :]
    return Stock(
        tuple(stream.address for stream in tables.streams.values()),
        tables.rows,
        span("DATA_item_denial_table", "DATA_spc_block_set_indexes", names),
        span("DATA_spc_block_set_indexes", "CODE_set_level_music", names),
        entry_songs,
    )


def tables_size(stock: Stock, placed: Sequence[Placed]) -> int:
    """The bytes of the fragment's copies of the tables."""
    title = title_of(placed) is not None
    return (
        3 * (len(stock.pointers) + len(placed) + len(tails_of(placed)))
        + sum(map(len, _block_sets(stock.rows, placed)))
        + len(stock.item_denial)
        + len(stock.set_indexes)
        + len(stock.entry_songs)
        # The empty stream in the stock title's place.
        + len(EMPTY_STREAM) * title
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
    refused by name past
    ``free``, what the sound engine, the stock title's stream unless a Title
    set takes its place, and ``levels`` bytes of level data leave of it."""
    held = [] if in_file else streams_of(placed)
    used = sum(len(data) for _, data in held) + tables_size(stock, placed)
    if used > free:
        each = ", ".join(f"{name} {len(data):,}" for name, data in held)
        titled = title_of(placed) is not None
        held_by = ["the sound engine"]
        if not titled:
            held_by.append("the stock title's songs")
        if levels:
            held_by.append(f"{levels:,} bytes of level data")
        verb = "leaves" if len(held_by) == 1 else "leave"
        what = (
            f"the song sets' streams ({each}) and the tables that send them"
            if held
            else "the tables that send the song sets"
        )
        hint = (
            ""
            if titled
            else "; a song set on the Title template frees the stock title's bytes"
        )
        raise CustomSongError(
            f"{what} take {used:,} bytes of bank $50's tail, {used - free:,} past "
            f"the {free:,} {' and '.join(held_by)} {verb} free{hint}"
        )
    return used


def fragment(
    stock: Stock, placed: Sequence[Placed], offsets: Mapping[str, int] | None = None
) -> str:
    """The include of a build with ``placed``: the defines at the copies,
    and the macro that places the streams and the copies; with ``offsets``,
    each part's offset in the MSU-1 data file by name (:func:`part_name`),
    no stream, and each set's entry a file row over its part's. With a
    Title set the stock title's stream is not placed
    (``!CustomAudio_StockTitle``): its entry names an empty stream, and the
    reset's row sends the set's."""
    tails = tails_of(placed)
    title = title_of(placed)
    set_indexes = bytearray(stock.set_indexes)
    entry_songs = bytearray(stock.entry_songs)
    for one in placed:
        # A bound template's setting (custom_songs.Template.bound) takes the
        # row alone: game code asks for its songs.
        for setting in one.group.sent_for:
            set_indexes[setting + 1] = 4 * one.row
        for setting in one.group.settings:
            entry_songs[setting] = one.entry_of(setting)
    lines = [
        "; The songs of a custom-audio build and the copies of the tables that send "
        "them, written by the build",
        "; (yi_tools/audio_songs.py). Features/Defaults/CustomAudio/Songs.asm says "
        "what this is.",
        "",
    ]
    lines += [f"!AudioTable_{name} = CustomAudio_{name}" for name in DEFINES]
    lines.append(f"!CustomAudio_StockTitle = !{'FALSE' if title else 'TRUE'}")
    lines += ["", "macro CustomAudioSongs()"]
    if offsets is None:
        for one in placed:
            lines += [
                f"{one.label}:\t\t; {one.group.filename}",
                f'\tincbin "{_bin(one)}"',
            ]
        for tail in tails:
            lines += [f"{tail.label}:", f'\tincbin "{_tail_bin(tail)}"']
    pointer = {
        one.block: (
            f"\tdl {one.label}"
            if offsets is None
            else f"\tdl ${FILE_ROW | offsets[part_name(one)]:06X}\t\t; "
            f"{one.group.filename}, a file row"
        )
        for one in placed
    }
    if title is not None:
        # The stream ends as the set's does, starting the engine.
        lines += [f"{TITLE_LABEL}:\t\t; empty: {title.group.filename} takes its place"]
        lines += [_db((*EMPTY_STREAM[:2], *title.stream[-2:]))]
        pointer[stock.rows[title.row][1]] = f"\tdl {TITLE_LABEL}"
    lines.append("CustomAudio_StreamPointers:")
    lines += [
        pointer.get(3 * n + 1, f"\tdl ${address:06X}")
        for n, address in enumerate(stock.pointers)
    ]
    lines += [pointer[one.block] for one in placed]
    lines += [
        f"\tdl {tail.label}"
        if offsets is None
        else f"\tdl ${FILE_ROW | offsets[_tail_part(tail)]:06X}\t\t; "
        f"{tail.name}, a file row"
        for tail in tails
    ]
    lines.append("CustomAudio_BlockSets:")
    lines += [_db(row) for row in _block_sets(stock.rows, placed)]
    for name, data in (
        ("ItemDenial", stock.item_denial),
        ("BlockSetIndexes", set_indexes),
        ("EntrySongs", entry_songs),
    ):
        lines += [f"CustomAudio_{name}:", _db(data)]
    lines += [f"{audio.CUSTOM_ENTRY_SONGS_END}:", "endmacro", ""]
    return "\n".join(lines)


def _db(data: Iterable[int]) -> str:
    return "\tdb " + ",".join(f"${value:02X}" for value in data)


def _bin(one: Placed) -> str:
    return f"CustomAudio/Stream{one.block:02X}.bin"


def _tail_bin(tail: Tail) -> str:
    return f"CustomAudio/{tail.name}.bin"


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
        for tail in tails_of(placed):
            (root / _tail_bin(tail)).write_bytes(tail.stream)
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
    """The name of ``one``'s part of the MSU-1 data file: its set's id under
    :data:`PART_PREFIX`."""
    return f"{PART_PREFIX}{one.group.id}"


def _tail_part(tail: Tail) -> str:
    """The name of a tail's part (:mod:`yi_tools.audio_give_up`): a space,
    which no set's id has, keeps it from any set's."""
    return f"{PART_PREFIX}tail {tail.name}"


def is_part(name: str) -> bool:
    """Whether ``name`` is a set's part's name (:func:`part_name`)."""
    return name.startswith(PART_PREFIX)


def parts(placed: Sequence[Placed]) -> tuple[Part, ...]:
    """The parts of ``placed``, in their order, then the tails': each its
    stream's bytes, which end themselves."""
    found = [Part(part_name(one), one.stream) for one in placed]
    found += [Part(_tail_part(tail), tail.stream) for tail in tails_of(placed)]
    return tuple(found)


def streams_of(placed: Sequence[Placed]) -> list[tuple[str, bytes]]:
    """Each stream of ``placed`` in the order the fragment places them, the
    tails' last, with what it is."""
    found = [(one.group.filename, one.stream) for one in placed]
    what = {
        TAIL_NAME: "the given-up sounds' tail",
        FIGHT_NAME: "the given-up sounds' tail for Baby Bowser's fight",
    }
    found += [(what[tail.name], tail.stream) for tail in tails_of(placed)]
    return found
