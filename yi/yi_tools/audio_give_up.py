"""Giving up stock sounds for room: a project's song set with ``give_up_sounds``
takes the memory of the global pack's samples it names, whose sounds are
silent in its levels (``docs/yi/audio-songs.md``).

**The candidates** (:func:`candidates`) in a level set are the global
pack's samples that, after the world map, only sound effects and voice-7
presets select: no song the level keeps.

**The tail** is a stream of its own (:func:`tail_stream`): the entries any
set gives up and their samples as the world map leaves them, a copy of
what the global pack writes there. With any such set, every row that has
the global pack gets the tail in its last slot (:func:`with_tail`), so a
route through stock rows leaves audio RAM as before, and a giving-up set's
row leaves that slot empty. Entering its level sends its stream
alone, which writes the tail's other entries back as well (another such
set may have taken them); leaving it for any row with the tail sends the
tail again, by the uploads' positional diff. The global pack is in slot 0,
so when one upload sends it and the set's stream both, it goes first
(:func:`yi_tools.audio.send_order`) and the stream writes over it.

**The giant Baby Bowser's fight** follows the small one's room without the
global pack: its row sends the Bowser pack in its place, so a set on that
room would leave its sounds silent in the fight. Its row, the stock one and a
Baby Bowser set's alike, has a tail in its last slot too (:attr:`Tail.fight`),
which goes after the Bowser pack. So it holds only the entries that pack does
not write (:func:`fight_entries`): the tail itself where that is all of them,
no tail where it is none, else a second stream.

**In the set's levels** (:func:`given_up`) the samples' memory is free to
its layout and their entries point at a silent sample.

:func:`check_routes` simulates every route into and out of such a set over
the build's rows and raises when one keeps less than it should.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import cache

from yi_tools import audio, audio_layout
from yi_tools.audio import Tables
from yi_tools.audio_layout import SILENCE
from yi_tools.custom_songs import BOWSER, MAP, TO_MAP
from yi_tools.paths import GAME_FOLDER, SRC_DIR
from yi_tools.song_names import define_names

#: What the tail and the fight's are called in the songs' fragment and files.
TAIL_NAME, FIGHT_NAME = "GivenUpSounds", "GivenUpSoundsFight"
SOUND_IDS = f"{GAME_FOLDER}/Constants/SoundIDs.asm"


class NotGivenUp(ValueError):
    """Entries a song set cannot give up in its stock set, by name."""


@dataclass(frozen=True)
class Candidate:
    """A stock sample a song set may give up in a level set."""

    #: The directory entries that point at it, all given up together.
    entries: tuple[int, ...]
    #: Its ``(start, end)`` in audio RAM.
    sample: tuple[int, int]
    #: The sound effects that select it.
    sounds: tuple[int, ...]
    #: Whether a voice-7 preset selects it.
    voice7: bool

    @property
    def size(self) -> int:
        return self.sample[1] - self.sample[0]


@dataclass(frozen=True)
class GivenUp:
    """What a song set with ``give_up_sounds`` takes in its stock set."""

    entries: tuple[int, ...]
    #: Their samples' ``(start, end)`` runs: the memory its songs may take.
    samples: tuple[tuple[int, int], ...]
    #: The sound effects that select any of them.
    sounds: tuple[int, ...]
    #: Whether a voice-7 preset selects one.
    voice7: bool

    @property
    def gained(self) -> int:
        """The bytes its songs gain, less the silent sample it places."""
        return sum(end - start for start, end in self.samples) - len(SILENCE)


@dataclass(frozen=True)
class Tail:
    """A tail's stream, its block ID, the block of the pack the rows with
    which send it, and the entries it holds."""

    block: int
    stream: bytes
    pack: int
    entries: tuple[int, ...]
    name: str = TAIL_NAME
    #: The tail the fight's rows send, those with the Bowser pack: this one's
    #: own block where it holds the same, ``None`` where it holds nothing.
    fight: Tail | None = None

    @property
    def label(self) -> str:
        """Its stream's label in the songs' fragment."""
        return f"CustomAudio_{self.name}"

    @property
    def streams(self) -> tuple[Tail, ...]:
        """Each tail with a stream of its own, in block order: this one, and
        the fight's where it is another."""
        if self.fight is None or self.fight.block == self.block:
            return (self,)
        return (self, self.fight)

    def on(self, row: Sequence[int]) -> tuple[int, ...]:
        """``row`` with the tail its pack asks for (:func:`with_tail`)."""
        row = with_tail(row, self.pack, self.block)
        if self.fight is None:
            return row
        return with_tail(row, self.fight.pack, self.fight.block)


def tail_for(tables: Tables, block: int, entries: Sequence[int]) -> Tail:
    """The tail of ``entries``, its stream ``block``, and the fight's, whose
    stream is the block after it where it needs its own."""
    held = tuple(sorted(entries))
    stays = set(fight_entries(tables))
    kept = tuple(e for e in held if e in stays)
    bowser_pack = tables.rows[tables.row_of[BOWSER]][0]
    stream = tail_stream(tables, held)
    fight = None
    if kept == held:
        fight = Tail(block, stream, bowser_pack, held)
    elif kept:
        fight = Tail(
            block + 3, tail_stream(tables, kept), bowser_pack, kept, FIGHT_NAME
        )
    return Tail(block, stream, tables.global_pack, held, fight=fight)


def built_tail(tables: Tables, setting: int = MAP) -> int | None:
    """The tail's block in the tables of a build that has one, read back:
    the last slot of ``setting``'s row (the world map's; :data:`BOWSER`'s for
    the fight's), when every chunk its block writes is inside the global
    pack's; ``None`` for a build without."""
    pack = tables.global_pack
    last = tables.rows[tables.row_of[setting]][-1]
    if last == audio.EMPTY:
        return None
    spans = [(c.dest, c.end) for c in tables.streams[pack].chunks]
    chunks = tables.streams[last].chunks
    inside = all(any(a <= c.dest and c.end <= b for a, b in spans) for c in chunks)
    return last if inside else None


def without_tail(tables: Tables) -> Tables:
    """``tables`` without a built tail and the fight's (:func:`built_tail`):
    its rows as the build without them would have them, for songs to be placed
    in as the build places them."""
    tails = {built_tail(tables), built_tail(tables, BOWSER)} - {None}
    if not tails:
        return tables
    rows = tuple(
        (*row[:-1], audio.EMPTY) if row[-1] in tails else row for row in tables.rows
    )
    streams = {b: one for b, one in tables.streams.items() if b not in tails}
    return replace(tables, rows=rows, streams=streams)


def released_in(tables: Tables, setting: int) -> tuple[tuple[int, int], ...]:
    """The stock samples the song set on ``setting`` gave up, in the tables of a
    build read back: the tail's entries its row does not send the tail for
    and whose directory words another block than the pack and the tail
    wrote last. None in a build without a tail."""
    tail = built_tail(tables)
    if tail is None or tail in tables.rows[tables.row_of[setting]]:
        return ()
    pack = tables.global_pack
    aram, _ = audio.residency(tables, (*TO_MAP, setting))
    world_map, _ = audio.residency(tables, TO_MAP)
    found = []
    for entry, start in audio.directory_entries(world_map).items():
        at = tables.addresses.entry_at(entry)
        if world_map.writer[at] == tail and aram.writer[at] not in (pack, tail):
            found.append((start, start + audio.sample_size(world_map, start)))
    return tuple(sorted(found))


def candidates(tables: Tables, setting: int) -> tuple[Candidate, ...]:
    """The samples a song set in ``setting``'s set may give up, largest first:
    each the global pack's, entries and sample, inside no other sample, and
    selected after the world map by sound effects and voice-7 presets alone,
    or by a song the set's own upload replaces. :class:`NotGivenUp` for a set
    without the global pack."""
    tables = without_tail(tables)
    pack = tables.global_pack
    if pack not in tables.rows[tables.row_of[setting]]:
        raise NotGivenUp(f"setting ${setting:02X}'s set keeps no global pack")
    aram, uploads = audio.residency(tables, (*TO_MAP, setting))
    replaced = audio_layout.replaced_songs(tables, aram, set(uploads[-1].blocks))
    use = audio.sample_use(aram).selected
    groups: dict[int, list[int]] = {}
    for entry, start in audio.directory_entries(aram).items():
        at = tables.addresses.entry_at(entry)
        if {aram.writer[a] for a in range(at, at + 4)} == {pack}:
            groups.setdefault(start, []).append(entry)
    spans = {start: (start, start + audio.sample_size(aram, start)) for start in groups}
    found = []
    for start, entries in groups.items():
        first, end = spans[start]
        loops = [aram.word(tables.addresses.entry_at(e) + 2) for e in entries]
        users = [by for e in entries for by in use.get(e, ())]
        if (
            {aram.writer[a] for a in range(first, end)} != {pack}
            or any(not first <= loop <= end for loop in loops)
            or any(a < end and first < b for a, b in spans.values() if a != first)
            or any(by.startswith("song ") and by not in replaced for by in users)
        ):
            continue
        sounds = sorted({int(by[7:], 16) for by in users if by.startswith("sound ")})
        found.append(
            Candidate(
                tuple(sorted(entries)), (first, end), tuple(sounds), "voice 7" in users
            )
        )
    return tuple(sorted(found, key=lambda c: (-c.size, c.entries)))


def given_up(tables: Tables, setting: int, entries: Sequence[int]) -> GivenUp:
    """What giving ``entries`` up takes in ``setting``'s set: refused by
    name (:class:`NotGivenUp`) for an entry that is no candidate there
    (:func:`candidates`) and for some but not all of a sample's entries."""
    found = {e: one for one in candidates(tables, setting) for e in one.entries}
    if missing := [e for e in entries if e not in found]:
        raise NotGivenUp(
            f"stock sample entries {audio.hex_ids(missing)} cannot be given up in "
            f"setting ${setting:02X}'s set: a song the level keeps plays them, or "
            "they are not the global pack's"
        )
    chosen = {found[e] for e in entries}
    for one in chosen:
        if not set(one.entries) <= set(entries):
            raise NotGivenUp(
                f"stock sample entries {audio.hex_ids(one.entries)} share one "
                "sample: give up all of them or none"
            )
    return GivenUp(
        tuple(sorted(entries)),
        tuple(sorted(one.sample for one in chosen)),
        tuple(sorted({s for one in chosen for s in one.sounds})),
        any(one.voice7 for one in chosen),
    )


def stock_runs(tables: Tables, entries: Iterable[int]) -> list[tuple[int, int]]:
    """The runs of ``entries`` and their samples as the world map leaves
    them."""
    world_map, _ = audio.residency(tables, TO_MAP)
    return audio.entry_runs(world_map, entries)


def world_map_memory(tables: Tables) -> bytearray:
    """Audio RAM as the world map leaves it."""
    world_map, _ = audio.residency(tables, TO_MAP)
    return world_map.memory


def tail_stream(tables: Tables, entries: Sequence[int]) -> bytes:
    """The tail: ``entries`` and their samples as the world map leaves
    them."""
    written = [False] * audio.ARAM_SIZE
    for first, last in stock_runs(tables, entries):
        written[first:last] = [True] * (last - first)
    jump = tables.streams[tables.global_pack].jump
    return stream_bytes(tables.addresses, world_map_memory(tables), written, jump)


def stream_bytes(
    addresses: audio.EngineAddresses,
    memory: bytes | bytearray,
    written: Sequence[bool],
    jump: int,
) -> bytes:
    """An upload stream of the bytes of ``memory`` that ``written`` marks,
    ending with the engine's start ``jump``. A chunk stays inside one of the
    engine's regions, as the stock streams' do, so the tooling names each
    (:meth:`yi_tools.audio.EngineAddresses.kind`)."""
    borders = sorted({at for start, end, _ in addresses.regions for at in (start, end)})
    out = bytearray()
    for first, last in audio.runs_of(at for at, held in enumerate(written) if held):
        cuts = [first, *(at for at in borders if first < at < last), last]
        for start, end in zip(cuts, cuts[1:], strict=False):
            out += (end - start).to_bytes(2, "little") + start.to_bytes(2, "little")
            out += memory[start:end]
    return bytes(out + bytes(2) + jump.to_bytes(2, "little"))


def with_tail(row: Sequence[int], pack: int, tail: int) -> tuple[int, ...]:
    """``row`` with ``tail`` in its last slot, which is empty; ``row`` itself
    without ``pack``. A song set that gives sounds up leaves it empty.
    The last slot keeps the order the row's other blocks are sent in
    (:func:`yi_tools.audio.send_order`): the tail, sent with others, goes
    second, after ``pack``."""
    row = tuple(row)
    if pack not in row:
        return row
    if row[-1] != audio.EMPTY:
        raise RuntimeError(f"block set {list(row)} has no empty slot for the tail")
    return (*row[:-1], tail)


@cache
def sound_names() -> Mapping[int, str]:
    """Each sound ID's name in ``SoundIDs.asm``, its words spaced."""
    return define_names((SRC_DIR / SOUND_IDS).read_text(encoding="latin-1"), "Sound")


def sound_list(sounds: Iterable[int], voice7: bool) -> list[str]:
    """``sounds`` by their names, an unnamed one as ``sound $B7``, and the
    voice-7 preset as an ambient sound."""
    names = sound_names()
    found = [names.get(sound, f"sound ${sound:02X}") for sound in sounds]
    if voice7:
        found.append("an ambient sound")
    return found


def report_line(given: GivenUp) -> str:
    """What giving the sounds up gains and which go silent, in a line."""
    return (
        f"Stock sounds given up, {given.gained:,} bytes freed: "
        f"{', '.join(sound_list(given.sounds, given.voice7))}"
    )


# --- The routes -----------------------------------------------------------------


def check_routes(
    tables: Tables,
    songs: Tables,
    giving_up: Mapping[int, tuple[int, GivenUp]],
    answered: Mapping[int, Sequence[int]] | None = None,
) -> None:
    """Raise unless every route through a set that gives sounds up keeps
    what it should. ``tables`` is the build the sets were placed in,
    ``songs`` the same with their streams, the tail and the rows, and
    ``giving_up`` each such set by a setting that loads it, with its stock
    set and what it gives up; its other settings share its row. ``answered``
    has, by the same setting, the song IDs a set's stream points at its own
    songs (a Boss set's clear, ``$05``), whose pointers it takes from the
    songs its level keeps.

    - **Into it**, from a reset, the world map and any row or none: what its
      set's level keeps after the world map is as entering that stock level
      by the same route leaves it, but for the given-up entries and samples
      and the pointers it answers, and those entries point at
      :data:`SILENCE`. The same from its own level through the giant Baby
      Bowser's fight, as a death there goes.
    - **Out of it**, to any row: what that row's blocks write is as on the
      route that skips the set, but for what a set on it gives up. The
      songs its level keeps are not compared: a set's stream leaves the
      pointers of songs it does not carry as :func:`yi_tools.audio_songs.
      upload_stream` says, whether it gives sounds up or not.
    - **On into the giant Baby Bowser's fight** (:data:`BOWSER`), whose row
      sends no global pack: every entry and sample the stock fight keeps of
      the pack (:func:`fight_entries`) is as the stock build's route through
      the stock level leaves it, by the stock row and by a set's."""
    firsts = first_settings(songs)
    by_row = {songs.row_of[setting]: held[1] for setting, held in giving_up.items()}
    fights = {tables.row_of[BOWSER], songs.row_of[BOWSER]}
    for setting, (song_set, given) in giving_up.items():
        own = songs.row_of[setting]
        others = [s for s in firsts if songs.row_of[s] != own]
        stock = replace(
            songs, row_of={**songs.row_of, setting: tables.row_of[song_set]}
        )
        pointers = [
            (at, at + 2)
            for at in map(
                tables.addresses.song_pointer_at, (answered or {}).get(setting, ())
            )
        ]
        keep = runs_without(
            kept_runs(tables, song_set), [*taken(tables, given), *pointers]
        )
        for before in [(), *((s,) for s in others), (setting, BOWSER)]:
            route = (*TO_MAP, *before, setting)
            aram, _ = audio.residency(songs, route)
            reference, _ = audio.residency(stock, route)
            same_in(aram, reference, keep, route)
            for entry in given.entries:
                at = tables.addresses.entry_at(entry)
                start = aram.word(at)
                if (
                    aram.word(at + 2) != start
                    or bytes(aram.memory[start : start + len(SILENCE)]) != SILENCE
                ):
                    raise RuntimeError(
                        f"{_named(route)}: entry ${entry:02X} is not silent"
                    )
        for after in others:
            route = (*TO_MAP, setting, after)
            aram, _ = audio.residency(songs, route)
            straight, _ = audio.residency(songs, (*TO_MAP, after))
            written = written_by(songs, after, by_row.get(songs.row_of[after]))
            same_in(aram, straight, written, route)
        reference, _ = audio.residency(tables, (*TO_MAP, song_set, BOWSER))
        fight_keeps = audio.entry_runs(reference, fight_entries(tables))
        for row in sorted(fights):
            route = (*TO_MAP, setting, BOWSER)
            fight = replace(songs, row_of={**songs.row_of, BOWSER: row})
            aram, _ = audio.residency(fight, route)
            same_in(aram, reference, fight_keeps, route)


def fight_entries(tables: Tables) -> tuple[int, ...]:
    """The global pack's directory entries the giant Baby Bowser's fight
    keeps: those the Bowser pack, which its row sends instead, does not
    write."""
    pack = tables.global_pack
    aram, _ = audio.residency(tables, (*TO_MAP, BOWSER))
    return tuple(
        entry
        for entry in audio.directory_entries(aram)
        if aram.writer[tables.addresses.entry_at(entry)] == pack
    )


def first_settings(tables: Tables) -> list[int]:
    """The first setting of each row a setting loads, in row order."""
    held = map(tables.settings_of, range(len(tables.rows)))
    return [settings[0] for settings in held if settings]


def written_by(
    tables: Tables, setting: int, given: GivenUp | None
) -> list[tuple[int, int]]:
    """The runs the blocks of ``setting``'s row write, but for what a set
    there takes of the stock sounds (``given``)."""
    written = [
        (chunk.dest, chunk.end)
        for block in tables.row_blocks(tables.row_of[setting])
        for chunk in tables.streams[block].chunks
    ]
    return written if given is None else runs_without(written, taken(tables, given))


def taken(tables: Tables, given: GivenUp) -> list[tuple[int, int]]:
    """The runs a set that gives ``given`` up may write over: the samples
    and the entries."""
    entries = map(tables.addresses.entry_at, given.entries)
    return [*given.samples, *((at, at + 4) for at in entries)]


def kept_runs(tables: Tables, at: int | audio_layout.Where) -> list[tuple[int, int]]:
    """What ``at``'s set keeps after its route (a bare setting's, the world
    map): the chunks of the blocks of its row songs do not take the place
    of, and the songs it keeps (:func:`yi_tools.audio_layout.kept_songs`)."""
    at = audio_layout.where(at)
    base = audio_layout.base_tables(tables, at)
    taken = set(audio_layout.replaced(tables, at))
    found = [
        (chunk.dest, chunk.end)
        for block in base.row_blocks(base.row_of[at.setting])
        if block not in taken
        for chunk in base.streams[block].chunks
    ]
    return found + audio_layout.kept_songs(tables, at)


def runs_without(
    runs: Iterable[tuple[int, int]], taken: Iterable[tuple[int, int]]
) -> list[tuple[int, int]]:
    """``runs`` less the bytes of ``taken``, as runs."""
    held = [False] * audio.ARAM_SIZE
    for start, end in runs:
        held[start:end] = [True] * (end - start)
    for start, end in taken:
        held[start:end] = [False] * (end - start)
    return audio.runs_of(at for at, on in enumerate(held) if on)


def same_in(
    aram: audio.Aram,
    reference: audio.Aram,
    runs: Iterable[tuple[int, int]],
    route: Sequence[int],
) -> None:
    """Raise, naming ``route`` and the first byte, unless ``aram`` holds
    what ``reference`` does in ``runs``."""
    for start, end in runs:
        if aram.memory[start:end] != reference.memory[start:end]:
            at = next(
                a for a in range(start, end) if aram.memory[a] != reference.memory[a]
            )
            raise RuntimeError(
                f"{_named(route)}: ${at:04X} is not as it should be, in "
                f"{audio.hex_span(start, end)}"
            )


def _named(route: Sequence[int]) -> str:
    return "the route " + " ".join(f"${s:02X}" for s in route)
