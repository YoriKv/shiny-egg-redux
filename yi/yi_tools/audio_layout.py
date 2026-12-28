"""Songs for the custom-audio driver placed in a set's audio RAM: where
each piece goes, and the bytes to write there. One song is placed with
:func:`place`; a set's several, in one stream, with :func:`place_set`, which
gives them one copy of each sample they share and one echo buffer.

**Where.** Every function takes the set as a :class:`Where`: the setting,
the route of uploads before it, the slots of its base row that stay
(``keep``), whether the base row carries the global pack, and whether the
world map's songs stay, or the songs the set's own replaced block held but
those it answers (``own_songs``: the world map's, the intro's). A bare
setting is a level's: reset and world map
before it, the stock row, the world map's songs kept. The blocks the base
row's upload sends, less the kept slots', are what a song replaces
(:func:`replaced`).

**What is free.** A set's upload sends its blocks over what the route left;
a custom song takes the replaced blocks' place. Free is every byte from the
engine's code (:func:`low`) that nothing the set keeps needs
(:func:`free_runs`): not the engine's code and tables, the sample directory
and instrument table, the song pointers, the chunks of a block the upload
did not send or keeps (the global pack, the Bowser pack), the samples of
the entries before the songs' first that are written, the songs kept from
the world map and their echo buffers, or the page the IPL ROM can shadow. A
build with custom-audio lays audio RAM out so that this is one run
(:mod:`yi_tools.audio_plan`). The song's instrument rows follow the music
block's, which the kept songs play (:func:`first_row`), and its samples take
directory entries from past the global pack's (:func:`first_entry`).

**Given-up samples.** A song that gives stock sounds up
(:mod:`yi_tools.audio_give_up`) is placed with their bytes ``released`` to
it, a second run, and their entries ``silenced``: pointed at
:data:`SILENCE`, which the layout places as a piece of its own.

**The echo buffer** is the song's largest echo delay of 2 KB pages, ending at
a page the song names with ``$FB $00`` before each ``$F7``
(:data:`yi_tools.audio.OPTION_ECHO_END`). A delay that leaves too little room
is shortened until the song fits, and the layout says which it got.

**The song.** Its phrase list, one run of patterns, its tracks (a track another
continues runs on into it) and subroutines are placed with its samples, largest
first, into the free runs; a piece that fits nowhere is refused by name.
:func:`sketch` says how far songs that are refused fit (:class:`Fit`).

Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace

from yi_tools import audio, brr
from yi_tools.audio import Tables
from yi_tools.custom_songs import TO_MAP
from yi_tools.sequence import (
    LOCAL,
    Call,
    Command,
    Compiled,
    Drum,
    Event,
    Sample,
    encode_track,
)

TOP = audio.TOP
#: The bytes of a pattern: eight track pointers.
PATTERN_SIZE = 16
#: A phrase list loop that never runs out (``CODE_music_global_loop_dbnz``).
FOREVER = 0x00FF
#: A silent sample: one block, its end flag set and its loop flag clear, so
#: a voice keyed on it plays nothing and is released.
SILENCE = bytes((0x01,)) + bytes(8)
_SILENCE = "silence"


class LayoutError(ValueError):
    """A song this layout cannot place, by what does not fit."""


class NoRoom(LayoutError):
    """Songs whose pieces the free runs do not hold: smaller pieces might
    fit, where any other :class:`LayoutError` stays whatever their size."""


@dataclass(frozen=True)
class Piece:
    """Bytes the layout writes, and what they are."""

    name: str
    address: int
    data: bytes

    @property
    def end(self) -> int:
        return self.address + len(self.data)


@dataclass(frozen=True)
class Member:
    """One song of those placed in one stream: the song IDs whose pointer
    names it, and what its pieces' names start with, ``""`` for a song
    placed alone."""

    song: Compiled
    song_ids: tuple[int, ...]
    label: str = ""


#: What a piece that takes free memory is part of: a song's sequence, or a
#: sample.
SONG = "song"
SAMPLE = "sample"


@dataclass(frozen=True)
class Sized:
    """A piece that takes free memory: its name, :data:`SONG` or
    :data:`SAMPLE`, and its bytes."""

    name: str
    kind: str
    size: int


@dataclass(frozen=True)
class Held(Sized):
    """A piece in free memory, from ``start``."""

    start: int

    @property
    def end(self) -> int:
        return self.start + self.size


@dataclass(frozen=True)
class Fit:
    """How songs take the free memory of a set, whether or not they fit. What
    is written into the engine's own tables is no piece of it."""

    #: The ``(start, end)`` runs free before the songs take any.
    free: tuple[tuple[int, int], ...]
    placed: tuple[Held, ...]
    #: Each piece that found no run.
    unplaced: tuple[Sized, ...]
    #: The echo delay asked for, ``None`` for no echo; where its buffer is,
    #: and its bytes where no run holds it.
    echo_asked: int | None
    echo_buffer: tuple[int, int] | None
    echo_unplaced: int = 0

    @property
    def room(self) -> int:
        """The free bytes, those the echo buffer takes among them."""
        return sum(end - start for start, end in self.free)

    @property
    def song(self) -> int:
        """The bytes of the songs' sequences, placed or not."""
        return self._kind(SONG)

    @property
    def samples(self) -> int:
        """The bytes of the samples, placed or not."""
        return self._kind(SAMPLE)

    def _kind(self, kind: str) -> int:
        pieces = (*self.placed, *self.unplaced)
        return sum(one.size for one in pieces if one.kind == kind)

    @property
    def echo(self) -> int:
        """The bytes of the echo buffer, placed or not."""
        if self.echo_buffer is None:
            return self.echo_unplaced
        start, end = self.echo_buffer
        return end - start

    @property
    def total(self) -> int:
        """The bytes of every piece and the echo buffer."""
        return self.song + self.samples + self.echo

    @property
    def over(self) -> int:
        """The bytes of :attr:`total` past the free ones; negative for those
        left."""
        return self.total - self.room

    @property
    def breakdown(self) -> str:
        return breakdown(self.song, self.samples, self.echo)


def breakdown(song: int, samples: int, echo: int = 0) -> str:
    """The parts of an audio memory total, as a person is told them, the echo
    left out where there is none."""
    parts = f"{song:,} song, {samples:,} samples"
    return f"{parts}, {echo:,} echo" if echo else parts


@dataclass(frozen=True)
class Layout:
    """Songs placed: every write, the echo they got, and the room they used.
    One song's layout is a set's of one member."""

    #: The first member's first song ID: the song every ID the stream does
    #: not keep falls back to.
    song_id: int
    pieces: tuple[Piece, ...]
    #: The delay the song asks for and the one it got, ``None`` without echo.
    echo_asked: int | None
    echo_delay: int | None
    #: ``(start, end)`` of the echo buffer, ``end`` exclusive.
    echo_buffer: tuple[int, int] | None
    #: The free bytes, those the echo buffer takes among them, and those the
    #: songs' pieces take, the echo buffer not counted.
    room: int
    used: int
    #: Where the pieces are in the free memory.
    fit: Fit
    #: Each song ID a member answers, with its phrase list's address.
    pointers: tuple[tuple[int, int], ...] = ()

    def write(self, memory: bytearray) -> None:
        for piece in self.pieces:
            memory[piece.address : piece.end] = piece.data


def low(tables: Tables) -> int:
    """The first ARAM byte past the engine's zero page, stack and variables:
    where its code starts."""
    boot = tables.addresses.boot
    return next(c.dest for c in tables.engine.chunks if c.dest <= boot < c.end)


@dataclass(frozen=True)
class Where:
    """Where songs are placed: the set a route from a reset leaves, and
    what of it stays. The base row is :attr:`setting`'s, with the global
    pack (the world map's first block) in slot 0 where
    :attr:`global_pack` says; the blocks its upload sends after
    :attr:`before`, less those of the slots :attr:`keep` names, are the ones
    the songs take the place of (:func:`replaced`). A bare setting is a
    level's, reached from a reset by the world map, its upload's blocks all
    taken (:func:`where`)."""

    setting: int
    before: tuple[int, ...] = TO_MAP
    keep: tuple[int, ...] = ()
    global_pack: bool = False
    #: Whether the songs the world map left whole stay (:func:`kept_songs`):
    #: not where nothing after the set but a reset asks for one.
    keep_songs: bool = True
    #: Where the base row's own music block holds the songs that stay (the
    #: world map's, the intro's): the song IDs the set answers in their
    #: place; every other song the route leaves whole stays, and the set's
    #: stream writes it back. ``None``: the songs that stay are the world
    #: map's.
    own_songs: tuple[int, ...] | None = None
    #: The sound IDs played while the set is resident whose samples a block
    #: it replaces wrote (the title's): their entries and samples stay
    #: (:func:`sound_runs`), and the songs' entries start past them.
    sounds: tuple[int, ...] = ()
    #: Whether the songs' instrument rows start at row 0, nothing that stays
    #: playing one (:func:`first_row`).
    all_rows: bool = False

    @property
    def route(self) -> tuple[int, ...]:
        return (*self.before, self.setting)


def where(at: int | Where) -> Where:
    """``at``, a setting read as a level's (:class:`Where`)."""
    return at if isinstance(at, Where) else Where(at)


def base_tables(tables: Tables, at: int | Where) -> Tables:
    """``tables`` with ``at``'s setting pointed at its base row: its own, or
    with :attr:`Where.global_pack` a row of its own, the stock one with the
    global pack in slot 0. Other settings keep their rows."""
    at = where(at)
    if not at.global_pack:
        return tables
    row = (tables.global_pack, *tables.rows[tables.row_of[at.setting]][1:])
    return replace(
        tables,
        rows=(*tables.rows, row),
        row_of={**tables.row_of, at.setting: len(tables.rows)},
    )


def first_entry(tables: Tables, setting: int | Where) -> int:
    """The first directory entry a song in ``setting``'s set takes: the
    first the sample pack it replaces writes, else past those of the blocks
    the set keeps (a pack the world map sent already, or one its row
    keeps); past the entries of :attr:`Where.sounds` either way."""
    base, _, uploads, taken = _level(tables, setting)
    directory = base.addresses.directory
    sent = _table_chunks(base, taken, "sample directory")
    if sent:
        first = (min(chunk.dest for chunk in sent) - directory) // 4
    else:
        kept = [b for b in base.row_blocks(uploads[-1].row) if b not in taken]
        end = max(chunk.end for chunk in _table_chunks(base, kept, "sample directory"))
        first = (end - directory) // 4
    entries = sound_entries(tables, setting)
    return max(first, max(entries) + 1) if entries else first


def sound_entries(tables: Tables, setting: int | Where) -> list[int]:
    """The directory entries the sounds of :attr:`Where.sounds` select,
    the sounds they start with them included
    (:func:`yi_tools.audio.chained`), as ``setting``'s route leaves the
    engine's tables."""
    at = where(setting)
    if not at.sounds:
        return []
    aram, _ = audio.residency(base_tables(tables, at), at.route)
    addresses = aram.addresses
    sounds: set[int] = set()
    waiting = list(at.sounds)
    while waiting:
        sound = waiting.pop()
        if sound and sound not in sounds:
            sounds.add(sound)
            waiting.append(audio.chained(aram, sound))
    found = set()
    for sound in sounds:
        script = audio.walk_sfx(aram, sound)
        if script is None:
            raise LayoutError(f"sound ${sound:02X} has no script")
        for row in script.instruments:
            entry = audio.selected_entry(aram, addresses.sfx_instruments, row)
            if entry is not None:
                found.add(entry)
    return sorted(found)


def sound_runs(tables: Tables, setting: int | Where) -> list[tuple[int, int]]:
    """The ``(start, end)`` runs of the entries of :func:`sound_entries`
    and of their samples, as ``setting``'s route leaves them."""
    at = where(setting)
    entries = sound_entries(tables, at)
    if not entries:
        return []
    aram, _ = audio.residency(base_tables(tables, at), at.route)
    return audio.entry_runs(aram, entries)


def first_row(tables: Tables, setting: int | Where) -> int:
    """The first instrument row a song in ``setting``'s set takes: past the
    rows the music block it replaces writes, which the songs it keeps
    play; row 0 with :attr:`Where.all_rows`."""
    if where(setting).all_rows:
        return 0
    base, _, _, taken = _level(tables, setting)
    rows = _table_chunks(base, taken, "instrument table")
    end = max(chunk.end for chunk in rows)
    return -(-(end - base.addresses.instruments) // audio.INSTRUMENT_SIZE)


def _table_chunks(
    tables: Tables, blocks: Iterable[int], kind: str
) -> list[audio.Chunk]:
    return [
        chunk
        for block in blocks
        for chunk in tables.streams[block].chunks
        if tables.kind(tables.streams[block], chunk) == kind
    ]


def replaced(tables: Tables, at: int | Where) -> tuple[int, ...]:
    """The blocks ``at``'s set's upload sends after its route that songs
    take the place of, in slot order (:class:`Where`)."""
    return _level(tables, at)[3]


def _level(
    tables: Tables, at: int | Where
) -> tuple[Tables, audio.Aram, list[audio.Upload], tuple[int, ...]]:
    """The base tables (:func:`base_tables`), ARAM after ``at``'s route,
    its uploads, and the blocks the last one sent that songs take the place
    of; refused unless there are such blocks."""
    at = where(at)
    base = base_tables(tables, at)
    aram, uploads = audio.residency(base, at.route)
    row = base.rows[uploads[-1].row]
    kept = {row[slot] for slot in at.keep}
    taken = tuple(b for b in uploads[-1].blocks if b not in kept)
    if base.engine.block in taken or not taken:
        raise LayoutError(
            f"setting ${at.setting:02X} uploads no level blocks after "
            f"{_route_name(at.before)} for a song to take the place of"
        )
    return base, aram, uploads, taken


def _route_name(before: Sequence[int]) -> str:
    """The settings before a set's, as an error says them."""
    if tuple(before) == TO_MAP:
        return "the world map"
    return "settings " + " ".join(f"${s:02X}" for s in before)


def free_runs(
    tables: Tables, setting: int | Where, released: Sequence[tuple[int, int]] = ()
) -> list[tuple[int, int]]:
    """The free bytes of ``setting``'s audio RAM, reached by its route
    (:class:`Where`; a bare setting's from a reset by the world map), as
    ``(start, end)`` runs, ``end`` exclusive. ``released`` are ``(start,
    end)`` runs of samples a kept block wrote that the song takes the memory
    of: free unless the engine's tables, a kept song or its echo buffer hold
    them."""
    base, aram, uploads, taken = _level(tables, setting)
    addresses = base.addresses
    sent = set(taken)
    # The entries from the first the songs take are theirs: a sample an
    # earlier set left behind one is not kept.
    own = first_entry(tables, setting)
    reserved = [(0, low(base)), (TOP, audio.ARAM_SIZE)]
    reserved += [(start, end) for start, end, _ in addresses.regions]
    reserved += kept_songs(tables, setting)
    # What a block the set keeps wrote, and the samples the sounds select,
    # which a block set without the global pack (Bowser's) leaves where the
    # world map put them: kept unless released.
    kept = []
    for block in base.row_blocks(uploads[-1].row):
        if block not in sent:
            kept += [(c.dest, c.end) for c in base.streams[block].chunks]
    songs_taken = replaced_songs(base, aram, sent)
    for entry, by in audio.sample_use(aram).selected.items():
        at = addresses.entry_at(entry)
        if set(by) <= songs_taken or aram.writer[at] in sent or entry >= own:
            continue
        start = aram.word(at)
        # The Bowser pack points entries $14 and $15 at $FFFF, which no
        # upload writes: no sample to keep.
        if not aram.written(start):
            continue
        kept.append((start, start + audio.sample_size(aram, start)))
    # The samples the set's sounds play, which its stream writes back.
    kept += sound_runs(tables, setting)
    free = [True] * audio.ARAM_SIZE
    for start, end in kept:
        free[start:end] = [False] * (end - start)
    for start, end in released:
        free[start:end] = [True] * (end - start)
    for start, end in reserved:
        free[start:end] = [False] * (end - start)
    return audio.runs_of(at for at, open_ in enumerate(free) if open_)


def resident_samples(
    tables: Tables, setting: int | Where, released: Sequence[tuple[int, int]] = ()
) -> dict[int, Sample]:
    """The stock samples ``setting``'s set holds beside the songs placed in
    it, by directory entry: those whose entry and every byte an upload of its
    route wrote and its stream leaves alone or writes back
    (:func:`sound_runs`), under the first entry the songs take
    (:func:`first_entry`), in no free run (:func:`free_runs`, with
    ``released``). A sample that loops from past its end is none: what it
    plays is whatever follows it."""
    _, aram, _, taken = _level(tables, setting)
    held = [writer is not None and writer not in taken for writer in aram.writer]
    for start, end in sound_runs(tables, setting):
        held[start:end] = [True] * (end - start)
    for start, end in free_runs(tables, setting, released):
        held[start:end] = [False] * (end - start)
    own = first_entry(tables, setting)
    found = {}
    for entry, start in audio.directory_entries(aram).items():
        if entry >= own or not held[start]:
            continue
        end = start + audio.sample_size(aram, start)
        at = aram.addresses.entry_at(entry)
        data = bytes(aram.memory[start:end])
        loop = aram.word(at + 2) - start
        if not all(held[at : at + 4]) or not all(held[start:end]):
            continue
        if brr.Sample(data).loops and not 0 <= loop < len(data):
            continue
        found[entry] = Sample(f"stock ${entry:02X}", data, loop)
    return found


def replaced_songs(tables: Tables, aram: audio.Aram, sent: set[int]) -> set[str]:
    """The songs whose pointer in ``aram`` one of the blocks ``sent`` wrote, as
    :func:`yi_tools.audio.sample_use` names them."""
    return {
        f"song ${song:02X}"
        for song in audio.SONG_IDS
        if aram.writer[tables.addresses.song_pointer_at(song)] in sent
    }


def kept_songs(tables: Tables, setting: int | Where) -> list[tuple[int, int]]:
    """The ``(start, end)`` runs of the songs ``setting``'s set keeps from
    the world map, their pointers, and the echo buffers those it points at
    set: a song the world map left whole and the set's route left whole,
    which the next level's upload need not send again, whether or not the
    set's upload took its pointer. With :attr:`Where.own_songs`, the songs
    its route leaves whole but those and any other ID that leads to one of
    them, which its stream writes back: a project set's stream points the
    spare IDs at its first slot's song."""
    _, aram, _, _ = _level(tables, setting)
    spot = where(setting)
    if not spot.keep_songs:
        return []
    addresses = tables.addresses
    if spot.own_songs is None:
        world_map, _ = audio.residency(tables, TO_MAP)
        answered: tuple[int, ...] = ()
    else:
        world_map, answered = aram, spot.own_songs
    own = {
        walked.address
        for song in answered
        if (walked := audio.resident_song(world_map, song)[0]) is not None
    }
    found = []
    for song in audio.SONG_IDS:
        if song in answered:
            continue
        pointer = addresses.song_pointer_at(song)
        walked, stale = audio.resident_song(world_map, song)
        if walked is None or stale or walked.address in own:
            continue
        block = world_map.writer[pointer]
        if any(aram.writer[at] != block for at in walked.reached):
            continue
        found += audio.runs_of(walked.reached)
        if aram.writer[pointer] == block:
            found.append((pointer, pointer + 2))
            found += [
                audio.echo_buffer(delay, addresses.echo_end_page)
                for delay in walked.echo_delays
            ]
    return found


def place(tables: Tables, setting: int | Where, song: Compiled) -> Layout:
    """``song`` placed in ``setting``'s audio RAM as song ``$01``, with the
    longest echo delay up to the one it asks for that lets it fit."""
    return place_set(tables, setting, (Member(song, (0x01,)),))


def place_set(
    tables: Tables,
    setting: int | Where,
    members: Sequence[Member],
    released: Sequence[tuple[int, int]] = (),
    silenced: Sequence[int] = (),
) -> Layout:
    """``members`` placed together in ``setting``'s audio RAM (a
    :class:`Where`, or a level's setting), as
    :func:`place` places one: their instrument rows one after another from
    the level's, one directory entry and one copy of each distinct sample
    (the same bytes and loop) among them, and one echo buffer, for the
    longest delay any of them asks for that lets them fit, whose delay each
    member's echo commands are capped at. The memory of ``released`` is free
    (:func:`free_runs`), and the directory entries ``silenced`` point at
    :data:`SILENCE`, placed with the songs."""
    if tables.addresses.commands is not audio.CUSTOM_HANDLERS:
        raise LayoutError("the build's sound engine is not the custom-audio one")
    entry, row = first_entry(tables, setting), first_row(tables, setting)
    _check_tables(members, tables.addresses, entry, row)
    for member in members:
        _check_song(member.song)
    runs = free_runs(tables, setting, released)
    room = sum(end - start for start, end in runs)
    asked = _echo_asked(members)
    delays = [None] if asked is None else range(asked, -1, -1)
    failure: LayoutError | None = None
    for delay in delays:
        for buffer in _echo_windows(runs, delay):
            try:
                pieces, placed, pointers = _pack(
                    tables,
                    members,
                    _without(runs, buffer),
                    delay,
                    buffer,
                    entry,
                    row,
                    silenced,
                )
            except LayoutError as why:
                failure = why
                continue
            return Layout(
                members[0].song_ids[0],
                tuple(pieces),
                asked,
                delay,
                buffer,
                room,
                sum(one.size for one in placed),
                Fit(tuple(runs), placed, (), asked, buffer),
                pointers,
            )
    if failure is None:
        raise LayoutError(
            "the echo buffer: no free run holds a page-aligned one, even at delay 0"
        )
    raise failure


def _echo_asked(members: Sequence[Member]) -> int | None:
    """The longest echo delay any of ``members`` asks for, ``None`` for no
    echo."""
    return max((m.song.echo for m in members if m.song.echo is not None), default=None)


def sketch(
    tables: Tables,
    setting: int | Where,
    members: Sequence[Member],
    released: Sequence[tuple[int, int]] = (),
    silenced: Sequence[int] = (),
) -> Fit:
    """How far ``members``, which :func:`place_set` found no room for with
    the echo delay they ask for, fit in ``setting``'s audio RAM: the echo
    buffer at that delay in its first place, and each piece where
    :func:`place_set` tries it, going on past those that find no run."""
    runs = free_runs(tables, setting, released)
    asked = _echo_asked(members)
    buffer = next(_echo_windows(runs, asked), None)
    # A buffer with no place starts at any page: no piece's size depends on it.
    page = None if asked is None else 0 if buffer is None else buffer[0] >> 8
    row = first_row(tables, setting)
    sizes = _sized(members, page, asked, row, silenced)[2]
    placed, missed = _fill(sizes, _without(runs, buffer))
    return Fit(
        tuple(runs),
        placed,
        tuple(one for one, _ in missed),
        asked,
        buffer,
        audio.echo_size(asked) if asked is not None and buffer is None else 0,
    )


def shared_samples(
    members: Sequence[Member],
) -> tuple[list[Sample], list[list[int]]]:
    """The distinct samples of ``members``, the same bytes and loop being
    one, in the order they first appear; and for each member, the index
    among them of each of its directory entries."""
    distinct: list[Sample] = []
    by_bytes: dict[tuple[bytes, int], int] = {}
    entries = []
    for member in members:
        song = member.song
        own = []
        for index in song.directory:
            sample = song.samples[index]
            key = (sample.data, sample.loop)
            if key not in by_bytes:
                by_bytes[key] = len(distinct)
                distinct.append(sample)
            own.append(by_bytes[key])
        entries.append(own)
    return distinct, entries


def _check_tables(
    members: Sequence[Member], addresses: audio.EngineAddresses, entry: int, row: int
) -> None:
    size = audio.INSTRUMENT_SIZE
    capacity = (addresses.instruments_end - addresses.instruments) // size - row
    rows = sum(len(m.song.instruments) for m in members)
    if rows > capacity:
        after = f" after the level's {row}" if row else ""
        raise LayoutError(
            f"instrument rows: {rows} rows, {capacity} fit{after} "
            f"({rows - capacity} over)"
        )
    entries = len(addresses.entries) - entry
    distinct = len(shared_samples(members)[0])
    if distinct > entries:
        raise LayoutError(
            f"sample directory: {distinct} entries, {entries} fit from "
            f"${entry:02X} ({distinct - entries} over)"
        )


def _check_song(song: Compiled) -> None:
    if any(isinstance(e, Drum) for e in song.events()):
        raise LayoutError("drum notes, whose rows the level's drum base picks")
    for at, events in enumerate(song.subroutines):
        for event in events:
            if isinstance(event, Call) and any(
                isinstance(e, Call) for e in song.subroutines[event.target]
            ):
                raise LayoutError(
                    f"subroutine {at} calls subroutine {event.target}, which calls "
                    f"another: deeper than the {audio.CUSTOM_CALL_DEPTH} levels the "
                    "driver keeps"
                )


def longest_echo(runs: Sequence[tuple[int, int]]) -> int | None:
    """The longest echo delay whose buffer ``runs`` hold, ``None`` when not
    even delay 0's."""
    return max(
        (d for d in range(16) if next(_echo_windows(runs, d), None) is not None),
        default=None,
    )


def _echo_windows(
    runs: Sequence[tuple[int, int]], delay: int | None
) -> Iterator[tuple[int, int] | None]:
    """The places the echo buffer at ``delay`` may go: the top and the bottom
    page-aligned window of each free run, the highest run first."""
    if delay is None:
        yield None
        return
    size = audio.echo_size(delay)
    for start, end in reversed(runs):
        top = (end - size) & ~0xFF
        bottom = (start + 0xFF) & ~0xFF
        for low in dict.fromkeys((top, bottom)):
            if start <= low and low + size <= end:
                yield (low, low + size)


def _without(
    runs: Sequence[tuple[int, int]], taken: tuple[int, int] | None
) -> list[tuple[int, int]]:
    if taken is None:
        return list(runs)
    left = []
    for start, end in runs:
        for a, b in ((start, min(end, taken[0])), (max(start, taken[1]), end)):
            if a < b:
                left.append((a, b))
    return left


def _pack(
    tables: Tables,
    members: Sequence[Member],
    runs: list[tuple[int, int]],
    delay: int | None,
    buffer: tuple[int, int] | None,
    entry: int,
    row: int,
    silenced: Sequence[int] = (),
) -> tuple[list[Piece], tuple[Held, ...], tuple[tuple[int, int], ...]]:
    """Every write of ``members`` placed in ``runs``, those of them the runs
    hold, and each song ID's phrase list; with ``silenced``,
    :data:`SILENCE` and those entries pointed at it."""
    addresses = tables.addresses
    page = None if buffer is None else buffer[0] >> 8
    distinct, entries = shared_samples(members)
    sequences, sample_names, sizes = _sized(members, page, delay, row, silenced)
    placed = _allocate(sizes, runs)
    at = {one.name: one.start for one in placed}

    pieces = []
    pointers = []
    for sequence in sequences:
        own, phrase_base = sequence.pieces(at)
        pieces += own
        pointers += [(song_id, phrase_base) for song_id in sequence.member.song_ids]
    for name, sample in zip(sample_names, distinct, strict=True):
        pieces.append(Piece(name, at[name], sample.data))
    for n, (name, sample) in enumerate(zip(sample_names, distinct, strict=True)):
        start = at[name]
        loop = start + sample.loop
        if loop >= audio.ARAM_SIZE:
            raise LayoutError(
                f"{name}: loop offset ${sample.loop:X} from ${start:04X} is past "
                "the end of audio RAM"
            )
        pieces.append(
            Piece(
                f"entry ${entry + n:02X}",
                addresses.entry_at(entry + n),
                _word(start) + _word(loop),
            )
        )
    if silenced:
        quiet = at[_SILENCE]
        pieces.append(Piece(_SILENCE, quiet, SILENCE))
        for n in silenced:
            pieces.append(
                Piece(f"entry ${n:02X}", addresses.entry_at(n), _word(quiet) * 2)
            )
    rows = addresses.instruments + audio.INSTRUMENT_SIZE * row
    n = 0
    for member, own in zip(members, entries, strict=True):
        for instrument in member.song.instruments:
            if instrument.source == LOCAL:
                instrument = replace(instrument, value=own[instrument.value])
            pieces.append(
                Piece(
                    f"row {row + n}",
                    rows + audio.INSTRUMENT_SIZE * n,
                    instrument.record(entry),
                )
            )
            n += 1
    for song_id, phrase_base in pointers:
        name = "the song pointer"
        if len(pointers) > 1:
            name = f"{name} ${song_id:02X}"
        pieces.append(
            Piece(name, addresses.song_pointer_at(song_id), _word(phrase_base))
        )
    return pieces, placed, tuple(pointers)


def _sized(
    members: Sequence[Member],
    page: int | None,
    delay: int | None,
    row: int,
    silenced: Sequence[int],
) -> tuple[list[_Sequence], list[str], list[Sized]]:
    """Each of ``members``' sequence, encoded for an echo buffer of ``delay``
    from ``page`` and rows from ``row``; the piece name of each of their
    distinct samples (:func:`shared_samples`); and every piece that takes free
    memory, :data:`SILENCE` with ``silenced``."""
    distinct, entries = shared_samples(members)
    sequences = []
    sizes = []
    for member in members:
        sequence = _Sequence(member, page, _capped(member.song.echo, delay), row)
        sequences.append(sequence)
        sizes += [Sized(name, SONG, size) for name, size in sequence.sizes()]
        row += len(member.song.instruments)
    names = [_sample_name(members, entries, n) for n in range(len(distinct))]
    sizes += [
        Sized(name, SAMPLE, len(s.data))
        for name, s in zip(names, distinct, strict=True)
    ]
    if silenced:
        sizes.append(Sized(_SILENCE, SAMPLE, len(SILENCE)))
    return sequences, names, sizes


def _sample_name(
    members: Sequence[Member], entries: Sequence[Sequence[int]], n: int
) -> str:
    """The piece name of distinct sample ``n``: as the first member that
    plays it names it."""
    for member, own in zip(members, entries, strict=True):
        if n in own:
            sample = member.song.samples[member.song.directory[own.index(n)]]
            return f"{member.label}sample {sample.name}"
    raise AssertionError(n)


def _capped(asked: int | None, delay: int | None) -> int | None:
    """The longest delay a member that asks for ``asked`` gets in a buffer of
    ``delay``: its own, which its set may have capped, where that is
    shorter."""
    return delay if asked is None or delay is None else min(asked, delay)


class _Sequence:
    """A member's phrase list, patterns, tracks and subroutines, encoded for
    the layout: its rows from ``row``, its echo commands kept in the buffer
    that starts at ``page`` and given no longer a delay than ``delay``."""

    def __init__(
        self, member: Member, page: int | None, delay: int | None, row: int
    ) -> None:
        self.member = member
        song = member.song
        self.tracks = tuple(_for_layout(t, page, delay, row) for t in song.tracks)
        self.subroutines = tuple(
            _for_layout(s, page, delay, row) for s in song.subroutines
        )
        # Each track chain runs on: a continued track has no terminator.
        following = {previous: track for track, previous in song.continuations}
        continued = set(following.values())
        self.chains: list[list[int]] = []
        for first in range(len(self.tracks)):
            if first in continued:
                continue
            chain = [first]
            while chain[-1] in following:
                chain.append(following[chain[-1]])
            self.chains.append(chain)

    def _name(self, name: str) -> str:
        return f"{self.member.label}{name}"

    @staticmethod
    def _encode(events, subroutine_at=lambda _: 0) -> bytes:
        return encode_track(events, subroutine_at, audio.CUSTOM_HANDLERS)

    def _chain_bytes(
        self, chain: Sequence[int], subroutine_at=lambda _: 0
    ) -> tuple[bytes, list[int]]:
        out, starts = b"", []
        for n, track in enumerate(chain):
            starts.append(len(out))
            data = self._encode(self.tracks[track], subroutine_at)
            out += data if n == len(chain) - 1 else data[:-1]
        return out, starts

    def sizes(self) -> list[tuple[str, int]]:
        """Each piece's name and bytes."""
        song = self.member.song
        phrases = 2 * len(song.order) + (4 if song.loop is not None else 0) + 2
        found = [
            (self._name("the phrase list"), phrases),
            (self._name("the patterns"), PATTERN_SIZE * len(song.patterns)),
        ]
        found += [
            (self._name(f"track {c[0]}"), len(self._chain_bytes(c)[0]))
            for c in self.chains
        ]
        found += [
            (self._name(f"subroutine {n}"), len(self._encode(s)))
            for n, s in enumerate(self.subroutines)
        ]
        return found

    def pieces(self, at: dict[str, int]) -> tuple[list[Piece], int]:
        """Its pieces at the addresses ``at`` gives, and its phrase list's."""
        song = self.member.song
        name = self._name
        subroutine_at = {
            n: at[name(f"subroutine {n}")] for n in range(len(self.subroutines))
        }
        track_at: dict[int, int] = {}
        pieces = []
        for chain in self.chains:
            data, starts = self._chain_bytes(chain, subroutine_at.__getitem__)
            base = at[name(f"track {chain[0]}")]
            track_at |= {t: base + s for t, s in zip(chain, starts, strict=True)}
            pieces.append(Piece(name(f"track {chain[0]}"), base, data))
        for n, events in enumerate(self.subroutines):
            pieces.append(
                Piece(
                    name(f"subroutine {n}"),
                    at[name(f"subroutine {n}")],
                    self._encode(events, subroutine_at.__getitem__),
                )
            )
        pattern_base = at[name("the patterns")]
        patterns = b"".join(
            _word(0 if t is None else track_at[t]) for p in song.patterns for t in p
        )
        pieces.append(Piece(name("the patterns"), pattern_base, patterns))
        phrase_base = at[name("the phrase list")]
        phrase = b"".join(_word(pattern_base + PATTERN_SIZE * p) for p in song.order)
        if song.loop is not None:
            phrase += _word(FOREVER) + _word(phrase_base + 2 * song.loop)
        phrase += _word(0)
        pieces.append(Piece(name("the phrase list"), phrase_base, phrase))
        return pieces, phrase_base


def song_bytes(song: Compiled) -> tuple[int, int]:
    """The bytes ``song``'s sequence and its samples take when placed with
    the echo delay it asks for."""
    page = None if song.echo is None else 0
    sequence = _Sequence(Member(song, (0x01,)), page, song.echo, 0)
    return (
        sum(size for _, size in sequence.sizes()),
        sum(len(s.data) for s in song.samples),
    )


def _for_layout(
    events: Sequence[Event], page: int | None, delay: int | None, row: int
) -> tuple[Event, ...]:
    """``events`` with each row moved past the level's, and each echo command
    given no longer a delay than ``delay`` and the end page that starts its
    buffer at ``page``, the echo buffer's first: the engine starts it 8 pages
    a delay step under the end page, and the DSP writes 4 bytes there at
    delay 0 too."""
    out: list[Event] = []
    for event in events:
        if isinstance(event, Command) and event.op == audio.SET_INSTRUMENT:
            event = Command(event.op, (event.args[0] + row,))
        elif isinstance(event, Command) and event.op == audio.ECHO_PARAMS:
            if page is None:
                raise LayoutError("an echo command in a song that sets no echo delay")
            held = min(event.args[0], delay)
            out.append(Command(audio.OPTION, (audio.OPTION_ECHO_END, page + 8 * held)))
            event = Command(event.op, (held, *event.args[1:]))
        out.append(event)
    return tuple(out)


def _allocate(
    sizes: Sequence[Sized], runs: Sequence[tuple[int, int]]
) -> tuple[Held, ...]:
    """Each piece where :func:`_fill` puts it; :class:`NoRoom` for the first
    that fits in no run."""
    placed, missed = _fill(sizes, runs)
    if missed:
        piece, largest = missed[0]
        total = sum(one.size for one in sizes)
        room = sum(end - start for start, end in runs)
        over = f", {total - room:,} over" if total > room else ""
        raise NoRoom(
            f"{piece.name}: {piece.size:,} bytes, and the largest free run left is "
            f"{largest:,} ({piece.size - largest:,} over); the song's pieces are "
            f"{total:,} bytes in {room:,} free{over}"
        )
    return placed


def _fill(
    sizes: Sequence[Sized], runs: Sequence[tuple[int, int]]
) -> tuple[tuple[Held, ...], list[tuple[Sized, int]]]:
    """The pieces placed, largest first, each in the smallest free run it
    fits; and each that fits in none, with the largest run left at its turn."""
    left = [list(run) for run in runs]
    placed, missed = [], []
    for one in sorted(sizes, key=lambda one: -one.size):
        fits = [run for run in left if run[1] - run[0] >= one.size]
        if not fits:
            largest = max((end - start for start, end in left), default=0)
            missed.append((one, largest))
            continue
        run = min(fits, key=lambda r: r[1] - r[0])
        placed.append(Held(one.name, one.kind, one.size, run[0]))
        run[0] += one.size
    return tuple(placed), missed


def _word(value: int) -> bytes:
    return value.to_bytes(2, "little")
