"""One song for the custom-audio driver placed in a level's audio RAM: where
each piece of it goes, and the bytes to write there.

**What is free.** A level's block set uploads a level sample pack and a music
block over what the world map left; a custom song takes their place. Free is
every byte from the engine's code (:func:`low`) that nothing the level keeps
needs (:func:`free_runs`): not the engine's code and tables, the sample
directory and instrument table, the song pointers, the chunks of a block the
level's upload did not send (the global pack), the songs a level keeps from
the world map and their echo buffers, or the page the IPL ROM can shadow. A
build with custom-audio lays audio RAM out so that this is one run
(:mod:`yi_tools.audio_plan`). The song's instrument rows follow the music
block's, which the kept songs play (:func:`first_row`), and its samples take
directory entries from past the global pack's (:func:`first_entry`).

**The echo buffer** is the song's largest echo delay of 2 KB pages, ending at
a page the song names with ``$FB $00`` before each ``$F7``
(:data:`yi_tools.audio.OPTION_ECHO_END`). A delay that leaves too little room
is shortened until the song fits, and the layout says which it got.

**The song.** Its phrase list, one run of patterns, its tracks (a track another
continues runs on into it) and subroutines are placed with its samples, largest
first, into the free runs; a piece that fits nowhere is refused by name.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from yi_tools import audio
from yi_tools.audio import Tables
from yi_tools.sequence import Call, Command, Compiled, Drum, Event, encode_track

#: The first byte of the page the IPL ROM shadows when it is mapped in.
TOP = 0xFFC0
#: The bytes of a pattern: eight track pointers.
PATTERN_SIZE = 16
#: A phrase list loop that never runs out (``CODE_music_global_loop_dbnz``).
FOREVER = 0x00FF


class LayoutError(ValueError):
    """A song this layout cannot place, by what does not fit."""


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
class Layout:
    """A song placed: every write, the echo it got, and the room it used."""

    song_id: int
    pieces: tuple[Piece, ...]
    #: The delay the song asks for and the one it got, ``None`` without echo.
    echo_asked: int | None
    echo_delay: int | None
    #: ``(start, end)`` of the echo buffer, ``end`` exclusive.
    echo_buffer: tuple[int, int] | None
    #: The free bytes, and those the song's pieces take, the echo buffer not
    #: counted in either.
    room: int
    used: int
    #: Each line a person is told.
    report: tuple[str, ...]

    def write(self, memory: bytearray) -> None:
        for piece in self.pieces:
            memory[piece.address : piece.end] = piece.data


def low(tables: Tables) -> int:
    """The first ARAM byte past the engine's zero page, stack and variables:
    where its code starts."""
    boot = tables.addresses.boot
    return next(c.dest for c in tables.engine.chunks if c.dest <= boot < c.end)


def first_entry(tables: Tables, setting: int) -> int:
    """The first directory entry a song in ``setting``'s level takes: the
    first its upload's sample pack writes, else past those of the blocks the
    level keeps (a pack the world map sent already)."""
    _, uploads = _level(tables, setting)
    directory = tables.addresses.directory
    sent = _table_chunks(tables, uploads[-1].blocks, "sample directory")
    if sent:
        return (min(chunk.dest for chunk in sent) - directory) // 4
    kept = [
        b for b in tables.row_blocks(uploads[-1].row) if b not in uploads[-1].blocks
    ]
    end = max(chunk.end for chunk in _table_chunks(tables, kept, "sample directory"))
    return (end - directory) // 4


def first_row(tables: Tables, setting: int) -> int:
    """The first instrument row a song in ``setting``'s level takes: past the
    rows its upload's music block writes, which the songs every level keeps
    play."""
    _, uploads = _level(tables, setting)
    rows = _table_chunks(tables, uploads[-1].blocks, "instrument table")
    end = max(chunk.end for chunk in rows)
    return -(-(end - tables.addresses.instruments) // audio.INSTRUMENT_SIZE)


def _table_chunks(
    tables: Tables, blocks: Iterable[int], kind: str
) -> list[audio.Chunk]:
    return [
        chunk
        for block in blocks
        for chunk in tables.streams[block].chunks
        if tables.kind(tables.streams[block], chunk) == kind
    ]


def _level(tables: Tables, setting: int) -> tuple[audio.Aram, list[audio.Upload]]:
    """ARAM after a reset, the world map and ``setting``, refused unless the
    last upload sends blocks a song can take the place of."""
    aram, uploads = audio.residency(
        tables, [audio.RESET, audio.EVENT_NAMES["map"], setting]
    )
    sent = set(uploads[-1].blocks)
    if tables.engine.block in sent or not sent:
        raise LayoutError(
            f"setting ${setting:02X} uploads no level blocks after the world map "
            "for a song to take the place of"
        )
    return aram, uploads


def free_runs(tables: Tables, setting: int) -> list[tuple[int, int]]:
    """The free bytes of ``setting``'s audio RAM, reached from a reset by the
    world map, as ``(start, end)`` runs, ``end`` exclusive."""
    addresses = tables.addresses
    aram, uploads = _level(tables, setting)
    sent = set(uploads[-1].blocks)
    reserved = [(0, low(tables)), (TOP, audio.ARAM_SIZE)]
    reserved += [(start, end) for start, end, _ in addresses.regions]
    for block in tables.row_blocks(tables.row_of[setting]):
        if block not in sent:
            reserved += [(c.dest, c.end) for c in tables.streams[block].chunks]
    # A song the world map left whole and the level's upload missed is kept:
    # the next level's upload need not send its block again, whether or not
    # this level's music block took its pointer.
    world_map, _ = audio.residency(tables, [audio.RESET, audio.EVENT_NAMES["map"]])
    replaced = set()
    for song in audio.SONG_IDS:
        pointer = addresses.song_pointer_at(song)
        if aram.writer[pointer] in sent:
            replaced.add(f"song ${song:02X}")
        walked, stale = audio.resident_song(world_map, song)
        if walked is None or stale:
            continue
        block = world_map.writer[pointer]
        if any(aram.writer[at] != block for at in walked.reached):
            continue
        reserved += audio.runs_of(walked.reached)
        if aram.writer[pointer] == block:
            reserved += [
                audio.echo_buffer(delay, addresses.echo_end_page)
                for delay in walked.echo_delays
            ]
    # The samples the sounds and the kept songs select, which a block set
    # without the global pack (Bowser's) leaves where the world map put them.
    for entry, by in audio.sample_use(aram).selected.items():
        at = addresses.entry_at(entry)
        if set(by) <= replaced or aram.writer[at] in sent:
            continue
        start = aram.word(at)
        reserved.append((start, start + audio.sample_size(aram, start)))
    free = [True] * audio.ARAM_SIZE
    for start, end in reserved:
        free[start:end] = [False] * (end - start)
    return audio.runs_of(at for at, open_ in enumerate(free) if open_)


def place(tables: Tables, setting: int, song: Compiled, song_id: int = 0x01) -> Layout:
    """``song`` placed in ``setting``'s audio RAM as song ``song_id``, with
    the longest echo delay up to the one it asks for that lets it fit."""
    if tables.addresses.commands is not audio.CUSTOM_HANDLERS:
        raise LayoutError("the build's sound engine is not the custom-audio one")
    entry, row = first_entry(tables, setting), first_row(tables, setting)
    _check(song, tables.addresses, entry, row)
    runs = free_runs(tables, setting)
    room = sum(end - start for start, end in runs)
    asked = song.echo
    delays = [None] if not asked else range(asked, -1, -1)
    failure: LayoutError | None = None
    for delay in delays:
        for buffer in _echo_windows(runs, delay):
            try:
                pieces, used = _pack(
                    tables,
                    song,
                    song_id,
                    _without(runs, buffer),
                    delay,
                    buffer,
                    entry,
                    row,
                )
            except LayoutError as why:
                failure = why
                continue
            report = []
            if asked and delay != asked:
                report.append(
                    f"echo delay {asked} asked, {delay} given: the "
                    f"{0x800 * asked:,}-byte buffer leaves the song too little room"
                )
            return Layout(
                song_id,
                tuple(pieces),
                asked,
                delay,
                buffer,
                room,
                used,
                tuple(report),
            )
    if failure is None:
        raise LayoutError(
            "the echo buffer: no free run holds a page-aligned one, even at delay 0"
        )
    raise failure


def _check(
    song: Compiled, addresses: audio.EngineAddresses, entry: int, row: int
) -> None:
    size = audio.INSTRUMENT_SIZE
    capacity = (addresses.instruments_end - addresses.instruments) // size - row
    if len(song.instruments) > capacity:
        raise LayoutError(
            f"instrument rows: {len(song.instruments)} rows, {capacity} fit after "
            f"the level's {row} ({len(song.instruments) - capacity} over)"
        )
    entries = len(addresses.entries) - entry
    if len(song.directory) > entries:
        raise LayoutError(
            f"sample directory: {len(song.directory)} entries, {entries} fit from "
            f"${entry:02X} ({len(song.directory) - entries} over)"
        )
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
    size = 0x800 * delay or 4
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
    song: Compiled,
    song_id: int,
    runs: list[tuple[int, int]],
    delay: int | None,
    buffer: tuple[int, int] | None,
    entry: int,
    row: int,
) -> tuple[list[Piece], int]:
    """Every write of ``song`` placed in ``runs``, and the bytes of them the
    runs hold."""
    addresses = tables.addresses
    end_page = None if buffer is None else (buffer[0] >> 8) + 8 * (delay or 0)
    tracks = tuple(_for_layout(t, end_page, delay, row) for t in song.tracks)
    subroutines = tuple(_for_layout(s, end_page, delay, row) for s in song.subroutines)

    def encode(events, subroutine_at=lambda _: 0) -> bytes:
        return encode_track(events, subroutine_at, audio.CUSTOM_HANDLERS)

    # Each track chain runs on: a continued track has no terminator.
    following = {previous: track for track, previous in song.continuations}
    continued = set(following.values())
    chains = []
    for first in range(len(tracks)):
        if first in continued:
            continue
        chain = [first]
        while chain[-1] in following:
            chain.append(following[chain[-1]])
        chains.append(chain)

    def chain_bytes(chain, subroutine_at=lambda _: 0) -> tuple[bytes, list[int]]:
        out, starts = b"", []
        for n, track in enumerate(chain):
            starts.append(len(out))
            data = encode(tracks[track], subroutine_at)
            out += data if n == len(chain) - 1 else data[:-1]
        return out, starts

    phrases = 2 * len(song.order) + (4 if song.loop is not None else 0) + 2
    sizes: list[tuple[str, int]] = [
        ("the phrase list", phrases),
        ("the patterns", PATTERN_SIZE * len(song.patterns)),
    ]
    sizes += [(f"track {c[0]}", len(chain_bytes(c)[0])) for c in chains]
    sizes += [(f"subroutine {n}", len(encode(s))) for n, s in enumerate(subroutines)]
    sizes += [(f"sample {s.name}", len(s.data)) for s in song.samples]
    at = _allocate(sizes, runs)

    subroutine_at = {n: at[f"subroutine {n}"] for n in range(len(subroutines))}
    track_at: dict[int, int] = {}
    pieces = []
    for chain in chains:
        data, starts = chain_bytes(chain, subroutine_at.__getitem__)
        base = at[f"track {chain[0]}"]
        track_at |= {track: base + s for track, s in zip(chain, starts, strict=True)}
        pieces.append(Piece(f"track {chain[0]}", base, data))
    for n, events in enumerate(subroutines):
        pieces.append(
            Piece(
                f"subroutine {n}",
                at[f"subroutine {n}"],
                encode(events, subroutine_at.__getitem__),
            )
        )
    pattern_base = at["the patterns"]
    patterns = b"".join(
        _word(0 if t is None else track_at[t]) for p in song.patterns for t in p
    )
    pieces.append(Piece("the patterns", pattern_base, patterns))
    phrase_base = at["the phrase list"]
    phrase = b"".join(_word(pattern_base + PATTERN_SIZE * p) for p in song.order)
    if song.loop is not None:
        phrase += _word(FOREVER) + _word(phrase_base + 2 * song.loop)
    phrase += _word(0)
    pieces.append(Piece("the phrase list", phrase_base, phrase))
    sample_at = {}
    for sample in song.samples:
        sample_at[sample.name] = at[f"sample {sample.name}"]
        pieces.append(
            Piece(f"sample {sample.name}", sample_at[sample.name], sample.data)
        )
    for n, index in enumerate(song.directory):
        sample = song.samples[index]
        start = sample_at[sample.name]
        pieces.append(
            Piece(
                f"entry ${entry + n:02X}",
                addresses.entry_at(entry + n),
                _word(start) + _word(start + sample.loop),
            )
        )
    rows = addresses.instruments + audio.INSTRUMENT_SIZE * row
    for n, instrument in enumerate(song.instruments):
        pieces.append(
            Piece(
                f"row {row + n}",
                rows + audio.INSTRUMENT_SIZE * n,
                instrument.record(entry),
            )
        )
    pieces.append(
        Piece(
            "the song pointer", addresses.song_pointer_at(song_id), _word(phrase_base)
        )
    )
    return pieces, sum(size for _, size in sizes)


def _for_layout(
    events: Sequence[Event], end_page: int | None, delay: int | None, row: int
) -> tuple[Event, ...]:
    """``events`` with each row moved past the level's, and each echo command
    given the buffer's end page and no longer a delay than it holds."""
    out: list[Event] = []
    for event in events:
        if isinstance(event, Command) and event.op == audio.SET_INSTRUMENT:
            event = Command(event.op, (event.args[0] + row,))
        elif isinstance(event, Command) and event.op == audio.ECHO_PARAMS:
            if end_page is None:
                raise LayoutError("an echo command in a song that sets no echo delay")
            out.append(Command(audio.OPTION, (audio.OPTION_ECHO_END, end_page)))
            event = Command(event.op, (min(event.args[0], delay), *event.args[1:]))
        out.append(event)
    return tuple(out)


def _allocate(
    sizes: Sequence[tuple[str, int]], runs: Sequence[tuple[int, int]]
) -> dict[str, int]:
    """Each piece's address, largest first, each in the smallest free run it
    fits."""
    left = [list(run) for run in runs]
    at = {}
    for name, size in sorted(sizes, key=lambda item: -item[1]):
        fits = [run for run in left if run[1] - run[0] >= size]
        if not fits:
            total = sum(s for _, s in sizes)
            room = sum(end - start for start, end in runs)
            largest = max((end - start for start, end in left), default=0)
            over = f", {total - room:,} over" if total > room else ""
            raise LayoutError(
                f"{name}: {size:,} bytes, and the largest free run left is "
                f"{largest:,} ({size - largest:,} over); the song's pieces are "
                f"{total:,} bytes in {room:,} free{over}"
            )
        run = min(fits, key=lambda r: r[1] - r[0])
        at[name] = run[0]
        run[0] += size
    return at


def _word(value: int) -> bytes:
    return value.to_bytes(2, "little")
