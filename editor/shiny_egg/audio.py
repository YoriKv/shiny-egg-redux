"""The game's audio as a project's built cartridge holds it, for
Project > Audio...: the block sets and the settings that upload them, the
songs of each set's music blocks, the sound effects, and what each set
leaves in audio RAM; and the ``.spc`` images that play one song or one sound
from a cold boot (:func:`yi_tools.spc.cold_boot`).

**Read from the build.** Everything here is :mod:`yi_tools.audio`'s reading
of the ROM on disk and its three symbol files (:func:`read`), so a window
shows what was last built, a build with custom-audio's planned layout and
the project's song sets included. A stock song has its name
(:mod:`yi_tools.song_names`, by its block and ID), and is placed by what the
tables say plays it: the settings that upload its set and start it
(``DATA_01B24B``) and the code events that pass a setting of their own
(:data:`yi_tools.audio.EVENTS`); a sound is named by
``Constants/SoundIDs.asm``'s define. A stock song a project song set's
stream writes back (:attr:`yi_tools.custom_songs.Template.own_songs`) keeps
its stock name (:func:`names_with`).

**A level setting's song** (:func:`entry_songs`) is its entry song where its
level's route leaves it: the block whose upload last wrote that ID's
pointer holds it, so setting ``$0B`` plays the world map's song ``$02``.

**Room** is each set's audio RAM after its route (:func:`yi_tools.audio.row_routes`),
run by run as the uploads leave it, and the bytes a project's songs may take
there, which is the build's own measure (:func:`yi_tools.audio_layout.free_runs`).
A build with custom-audio is read in the layout it planned, its song sets'
rows included; a song set's row counts the stock samples it gave up as free
(:func:`yi_tools.audio_give_up.released_in`). A row no setting names, a
song set's that no music ID loads or a stock set's whose every setting
the build gave a song set, is reached and measured as a level of a stock
setting given it (:func:`through`). A row a game mode loads that a bound
template serves (:attr:`yi_tools.custom_songs.Template.bound`) is reached
and measured along that template's route, as its set is placed
(:func:`placed_at`). Every row is measured as the build measures a song set:
in the stage before the sets, whose world map is the stock one
(:func:`room`'s ``placing``); a project song set's row over the stock row
it replaces (:func:`room`'s ``over``).

``docs/editor/audio.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from shiny_egg.wording import and_list, plural
from yi_tools import audio, audio_give_up, audio_layout, audio_songs, spc
from yi_tools.audio import Aram, AudioError, Tables
from yi_tools.audio_plan import read_rom
from yi_tools.audio_songs import ENTRY_SONGS
from yi_tools.custom_songs import (
    ADDED_SETTINGS,
    HEADER_SETTINGS,
    SETTINGS,
    TEMPLATES,
    TO_MAP,
    spelled,
)
from yi_tools.rom_map import labels_beside, labels_held_beside, rom_offset
from yi_tools.song_names import define_names, song_name

#: The defines that name the sound IDs, relative to the overlay.
SOUND_IDS = Path("YI/Constants/SoundIDs.asm")
#: A build with song sets' copy of each setting's entry song, which it reads
#: in place of :data:`~yi_tools.audio_songs.ENTRY_SONGS`.
CUSTOM_ENTRY_SONGS = audio.CUSTOM_TABLE_LABELS[-1]
#: What a run of audio RAM holds, as :func:`room` names it and Project >
#: Audio's legend says it: the engine and its tables, the sound effects, the
#: songs block ``$1C`` keeps in every level, samples, the sound set's own
#: songs, the echo buffer.
ENGINE = "Engine"
SOUNDS = "Sound effects"
KEPT = "Always-loaded songs"
SAMPLES = "Samples"
SEQUENCES = "Songs"
ECHO = "Echo"
FREE = "Free"
_ENGINE_KINDS = {
    "engine code": ENGINE,
    "note table": ENGINE,
    "song pointers": ENGINE,
    "sample directory": ENGINE,
    "instrument table": ENGINE,
    "SFX data and code": SOUNDS,
    "SFX chain table": SOUNDS,
}


@dataclass(frozen=True)
class Built:
    """A built cartridge's audio: its tables, each setting's entry song, those
    of the added music IDs where the build has them, and whether its sound
    engine is custom-audio's."""

    tables: Tables
    entry_songs: bytes

    @property
    def custom(self) -> bool:
        return self.tables.addresses.commands is audio.CUSTOM_HANDLERS


def read(rom: Path) -> Built:
    """The audio of the ROM at ``rom``, by the three symbol files and the
    MSU-1 data file beside it (:func:`yi_tools.audio_plan.read_rom`).
    :class:`~yi_tools.audio.AudioError` or ``OSError`` when it cannot be
    read."""
    tables = read_rom(rom)
    image = rom.read_bytes()
    labels = labels_beside(rom, ENTRY_SONGS)
    held = labels_held_beside(rom, (CUSTOM_ENTRY_SONGS, audio.CUSTOM_ENTRY_SONGS_END))
    start = held.get(CUSTOM_ENTRY_SONGS, labels[ENTRY_SONGS[0]])
    size = labels[ENTRY_SONGS[1]] - labels[ENTRY_SONGS[0]]
    if audio.CUSTOM_ENTRY_SONGS_END in held:
        size = held[audio.CUSTOM_ENTRY_SONGS_END] - start
    at = rom_offset(start)
    return Built(tables, bytes(image[at : at + size]))


# --- Names ----------------------------------------------------------------------


def level_route(setting: int) -> tuple[int, ...]:
    """The uploads that leave a level of ``setting`` in audio RAM: the reset,
    the world map, its own set."""
    return (*TO_MAP, setting)


#: The route a sound effect is played after: 1-1's, whose level pack holds
#: the one effect sample past the global pack.
SOUND_ROUTE = level_route(0x00)


def set_id(row: int) -> str:
    """A block-set row as the window names it, its Set ID: ``$0D``."""
    return f"${row:02X}"


def settings_text(settings: Sequence[int]) -> str:
    """Music IDs in a list: ``$08, $0E``; blank for none."""
    return ", ".join(spelled(s) for s in settings)


def through(tables: Tables, row: int, setting: int) -> Tables:
    """``tables`` with ``setting`` sending ``row``: how a row no setting
    names, such as a project song set's that no music ID loads, is reached
    and measured, as a level of the stock setting whose set it is or is built
    on. A song set's row is its stock set's with its stream in place of the
    set's own upload, so its route is that set's."""
    return replace(tables, row_of={**tables.row_of, setting: row})


def bound_to(setting: int) -> str | None:
    """The key of the template that serves ``setting`` alone, which game
    code uploads (:attr:`~yi_tools.custom_songs.Template.bound`); ``None``
    for none."""
    return next(
        (key for key, one in TEMPLATES.items() if one.bound and one.setting == setting),
        None,
    )


def placed_at(setting: int) -> int | audio_layout.Where:
    """Where a song set for ``setting`` is placed, and its sound set
    measured: its bound template's place
    (:func:`yi_tools.audio_songs.where`), else ``setting`` as a level's."""
    key = bound_to(setting)
    return setting if key is None else audio_songs.where(key)


def game_mode(setting: int) -> str | None:
    """What the game runs when its own code loads ``setting``, in words: a
    bound template's :attr:`~yi_tools.custom_songs.Template.serves`, else
    the event's (:data:`yi_tools.audio.EVENTS`), ``the credits``; ``None``
    for a setting only a level header names."""
    key = bound_to(setting)
    if key is not None:
        return TEMPLATES[key].serves
    event = audio.EVENTS.get(setting)
    return None if event is None else f"the {event.split(' (', 1)[0]}"


def _named(tables: Tables, row: int) -> tuple[int, ...]:
    """The settings that name ``row``: a custom-audio build's added ones only
    in use, as every unused one is on the title's row."""
    unused = row == tables.row_of[audio.RESET]
    return tuple(
        s for s in tables.settings_of(row) if s in audio.SETTINGS or not unused
    )


def _measured_by(settings: Sequence[int]) -> int:
    """The setting of ``settings``, a row's, that it is reached and measured
    by: one a bound template serves, else the first."""
    return next((s for s in settings if bound_to(s) is not None), settings[0])


def _route(tables: Tables, row: int, setting: int) -> tuple[int, ...]:
    """The uploads from a cold start that reach ``row`` by ``setting``: its
    bound template's route, else the reset, the world map and ``setting``,
    cut where the row is reached (:func:`yi_tools.audio.row_routes`)."""
    key = bound_to(setting)
    if key is not None:
        return TEMPLATES[key].route
    return tuple(audio.row_routes(tables)[row])


# --- The model ------------------------------------------------------------------


@dataclass(frozen=True)
class SetInfo:
    """A block-set row and the settings that upload it."""

    row: int
    blocks: tuple[int, ...]
    settings: tuple[int, ...]
    #: The uploads from a cold start that reach it: for a row no setting
    #: names, through :attr:`base` (:func:`through`).
    route: tuple[int, ...]
    #: For a row no setting names, the stock setting it is reached and
    #: measured by; ``None`` for a row a setting names.
    base: int | None = None
    #: For a stock row no setting names, every setting that named it before
    #: the song sets, all of which the build gave one; ``()`` for any other
    #: row.
    was: tuple[int, ...] = ()

    def tables(self, tables: Tables) -> Tables:
        """``tables`` as this row is reached in: :func:`through` its
        :attr:`base` for a row no setting names."""
        return tables if self.base is None else through(tables, self.row, self.base)

    @property
    def setting(self) -> int:
        """The setting that reaches it in :meth:`tables`: of those that name
        it, one a bound template serves, else the first."""
        return _measured_by(self.settings) if self.base is None else self.base

    @property
    def name(self) -> str:
        """``Set $03: Music IDs $00, $0D``, ``Set $0D: the credits``, ``Set
        $0B: Music ID $0C and the giant Baby Bowser's fight`` (the music IDs a
        level may load, then the game modes whose code loads it,
        :func:`game_mode`); for a stock row by what loaded it before the
        songs (:attr:`was`), ``Set $02: the stock sound set of the world
        map``; else ``Set $0E: no music ID``."""
        if self.was:
            return (
                f"Set {set_id(self.row)}: the stock sound set of {loaded_by(self.was)}"
            )
        if not self.settings:
            return f"Set {set_id(self.row)}: no music ID"
        return f"Set {set_id(self.row)}: {loaded_by(self.settings)}"


def loaded_by(settings: Sequence[int]) -> str:
    """What loads a row by ``settings``, in words: ``Music IDs $00, $0D``,
    ``Music ID $0C and the giant Baby Bowser's fight``."""
    music_ids = [s for s in settings if s in SETTINGS]
    parts = []
    if music_ids:
        parts.append(f"{plural(len(music_ids), 'Music ID')} {settings_text(music_ids)}")
    parts += [mode for s in settings if (mode := game_mode(s)) is not None]
    return and_list(parts)


#: A song's name by the block whose upload wrote its pointer and its ID;
#: ``None`` for a song not stock: :func:`yi_tools.song_names.song_name`, or
#: :func:`names_with`'s.
Names = Callable[[int, int], str | None]


def names_with(placing: Tables, streams: Mapping[int, str]) -> Names:
    """:func:`~yi_tools.song_names.song_name`, and for each of ``streams``,
    a project song set's stream block with its template's key, whose
    template writes stock songs back (``own_songs``): each song ID of the
    block but the set's own named as the stock music block it replaces
    names it, the song block of its template's setting's row in
    ``placing``, the build before its songs."""
    stock: dict[int, tuple[int, tuple[int, ...]]] = {}
    song_blocks = set(placing.song_blocks())
    for block, key in streams.items():
        template = TEMPLATES[key]
        if template.own_songs is None:
            continue
        row = placing.row_of[template.setting]
        (replaced,) = [b for b in placing.row_blocks(row) if b in song_blocks]
        stock[block] = (replaced, template.own_songs)

    def named(block: int, song: int) -> str | None:
        found = song_name(block, song)
        if found is None and block in stock and song not in stock[block][1]:
            found = song_name(stock[block][0], song)
        return found

    return named


@dataclass(frozen=True)
class SongInfo:
    """A song a music block holds, as its set plays it."""

    row: int
    block: int
    id: int
    #: Its name (:mod:`yi_tools.song_names`); ``""`` for a song not stock.
    name: str
    #: The settings of its row that start it as they are entered.
    entry_of: tuple[int, ...]
    #: The levels that load one of those settings.
    levels: tuple[int, ...]
    #: The bytes of song data it reaches.
    size: int
    #: Its echo delay, ``None`` without echo.
    echo: int | None
    #: Every song ID of its block whose pointer leads to it, :attr:`id`
    #: first: a project song is named by any of them.
    ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class SoundInfo:
    id: int
    #: ``SoundIDs.asm``'s name; ``""`` for none.
    name: str
    #: The voice its priority byte claims, and its priority there.
    voice: int
    priority: int
    #: The sound ``DATA_sfx_chain_table`` starts with it, 0 for none.
    chain: int
    #: The bytes of its script.
    size: int


@dataclass(frozen=True)
class RoomRow:
    """A set's audio RAM after its route: ``(start, end, kind)`` runs, ``end``
    exclusive, the echo buffer laid over what it covers; and the bytes a
    project's songs may take there, ``None`` for a set no song can play in."""

    set: SetInfo
    runs: tuple[tuple[int, int, str], ...]
    song_room: int | None
    largest: int | None


@dataclass(frozen=True)
class AudioMap:
    built: Built
    sets: tuple[SetInfo, ...]
    songs: tuple[SongInfo, ...]
    sounds: tuple[SoundInfo, ...]
    room: tuple[RoomRow, ...]
    #: Each level setting's entry song (:func:`entry_songs`).
    entries: dict[int, EntrySong | None]


def sets(
    tables: Tables,
    bases: Mapping[int, int],
    own: Container[int],
    placing: Tables,
) -> tuple[SetInfo, ...]:
    """Each row a setting names, and each of ``bases``' rows no setting
    names, reached by the stock setting it gives (:func:`through`); a row
    a bound template's setting reaches, along that template's route. A row
    of ``bases`` not of ``own``, the project's song sets' rows,
    is a stock row, and names what named it in ``placing``, the tables
    before the songs (:attr:`SetInfo.was`)."""
    found = []
    for row in range(len(tables.rows)):
        settings = _named(tables, row)
        if settings:
            route = _route(tables, row, _measured_by(settings))
            found.append(SetInfo(row, tuple(tables.row_blocks(row)), settings, route))
        elif row in bases:
            route = _route(through(tables, row, bases[row]), row, bases[row])
            was = () if row in own else _named(placing, row)
            found.append(
                SetInfo(row, tuple(tables.row_blocks(row)), (), route, bases[row], was)
            )
    return tuple(found)


def songs(
    built: Built,
    rows: Sequence[SetInfo],
    levels: Mapping[int, int],
    names: Names,
) -> tuple[SongInfo, ...]:
    """Each song of each set's music blocks, named by ``names``; ``levels``
    is each level's music setting."""
    tables = built.tables
    song_blocks = set(tables.song_blocks())
    found = []
    for row in rows:
        for block in row.blocks:
            if block not in song_blocks:
                continue
            # A project song set's stream points the song IDs it does not keep
            # from the world map at the song itself
            # (yi_tools.audio_songs.upload_stream): one song, listed by the
            # ID its settings start.
            entries = {
                built.entry_songs[s] for s in row.settings if s < len(built.entry_songs)
            }
            walks = audio.songs_of(tables, block)
            same: dict[int, list[int]] = {}
            for walked in sorted(
                walks, key=lambda one: (one.id not in entries, one.id)
            ):
                same.setdefault(walked.address, []).append(walked.id)
            for walked in walks:
                name = names(block, walked.id)
                ids = same[walked.address]
                if name is None and ids[0] != walked.id:
                    continue
                starts = tuple(
                    s
                    for s in row.settings
                    if s < len(built.entry_songs) and built.entry_songs[s] == walked.id
                )
                found.append(
                    SongInfo(
                        row.row,
                        block,
                        walked.id,
                        name or "",
                        starts,
                        tuple(sorted(lv for lv, s in levels.items() if s in starts)),
                        len(walked.reached),
                        max(walked.echo_delays, default=None),
                        (walked.id, *(one for one in ids if one != walked.id)),
                    )
                )
    return tuple(found)


@dataclass(frozen=True)
class EntrySong:
    """The song a level setting starts as its level is entered."""

    #: The block whose stream holds it, and its ID there.
    block: int
    id: int
    #: Its name; for a song not stock, its ID and block.
    name: str
    #: Whether it is a stock song, which :attr:`name` names.
    stock: bool = True


def entry_songs(built: Built, names: Names = song_name) -> dict[int, EntrySong | None]:
    """Each level setting's entry song, named by ``names``, ``None`` for one
    of the header's that starts none (``$00`` in ``DATA_01B24B``) and for one
    whose ID its song set gives an MSU-1 track, which has no song on the sound
    chip (its pointer ``$0000``, :func:`yi_tools.audio_songs.upload_stream`);
    an added one only where the build has a song on it. One whose ID its route
    leaves no pointer to raises :class:`~yi_tools.audio.AudioError`."""
    found: dict[int, EntrySong | None] = {}
    added = [
        s
        for s in ADDED_SETTINGS
        if s < len(built.entry_songs) and built.entry_songs[s] != 0
    ]
    for setting in (*HEADER_SETTINGS, *added):
        song = built.entry_songs[setting]
        if song == 0:
            found[setting] = None
            continue
        aram, _ = audio.residency(built.tables, level_route(setting))
        pointer = aram.addresses.song_pointer_at(song)
        if aram.written(pointer, 2) and aram.word(pointer) == 0:
            found[setting] = None
            continue
        if audio.song_pointer(aram, song) is None:
            raise AudioError(
                f"setting {spelled(setting)} starts song ${song:02X}, which its "
                "route leaves no pointer to"
            )
        block = aram.writer[pointer]
        name = names(block, song)
        found[setting] = EntrySong(
            block,
            song,
            name or f"Song ${song:02X} of block ${block:02X}",
            name is not None,
        )
    return found


def sounds(tables: Tables, sound_names: Mapping[int, str]) -> tuple[SoundInfo, ...]:
    """Every sound ID that has a script, in the ARAM a level leaves."""
    aram, _ = audio.residency(tables, SOUND_ROUTE)
    priorities = tables.addresses.sfx_code
    found = []
    for sfx in audio.SFX_IDS:
        script = audio.walk_sfx(aram, sfx)
        if script is None:
            continue
        priority = aram.byte(priorities + sfx - 1)
        found.append(
            SoundInfo(
                sfx,
                sound_names.get(sfx, ""),
                priority >> 4,
                priority & 0x0F,
                audio.chained(aram, sfx),
                len(script.reached),
            )
        )
    return tuple(found)


def room(
    tables: Tables,
    rows: Sequence[SetInfo],
    over: Mapping[int, int],
    placing: Tables,
) -> tuple[RoomRow, ...]:
    """Each row's audio RAM in ``tables``, and the bytes a song may take
    there, measured in ``placing``, the tables a build places its songs over:
    a stock world map's route even where the project has a World map set. A
    row of ``over`` is measured over the row it gives (a project song set's
    row, over the stock row it replaces, as its build measured it), any other
    over itself."""
    return tuple(
        _room_row(tables, row, over.get(row.row, row.row), placing) for row in rows
    )


def _room_row(tables: Tables, row: SetInfo, over: int, placing: Tables) -> RoomRow:
    tables = row.tables(tables)
    aram, uploads = audio.residency(tables, row.route)
    kinds = _written_kinds(tables, aram, uploads)
    end_page = tables.addresses.echo_end_page
    for delay in audio.resident_echo(aram):
        start, end = audio.echo_buffer(delay, end_page)
        kinds[start:end] = [ECHO] * (end - start)
    song_room = largest = None
    setting = row.setting
    # A bound template's set gives no stock sounds up.
    released = () if bound_to(setting) else audio_give_up.released_in(tables, setting)
    try:
        free = audio_layout.free_runs(
            through(placing, over, setting), placed_at(setting), released
        )
    except audio_layout.LayoutError:
        pass
    else:
        song_room = sum(end - start for start, end in free)
        largest = max((end - start for start, end in free), default=0)
    return RoomRow(row, _kind_runs(kinds), song_room, largest)


def template_runs(
    tables: Tables, template: str, free: Sequence[tuple[int, int]]
) -> tuple[tuple[int, int, str], ...]:
    """The audio RAM a song set on ``template`` is placed in, as
    :attr:`RoomRow.runs` has a sound set's: ``free`` where the songs may go
    (:attr:`yi_tools.audio_layout.Fit.free`), all else what the template's
    route leaves there, what no upload wrote the engine's."""
    at = audio_songs.where(template)
    base = audio_layout.base_tables(tables, at)
    aram, uploads = audio.residency(base, at.route)
    kinds = [
        ENGINE if kind == FREE else kind for kind in _written_kinds(base, aram, uploads)
    ]
    for start, end in free:
        kinds[start:end] = [FREE] * (end - start)
    return _kind_runs(kinds)


def _written_kinds(
    tables: Tables, aram: Aram, uploads: Sequence[audio.Upload]
) -> list[str]:
    """What each byte of ``aram`` holds by the chunk that wrote it,
    :data:`FREE` where none did; the last of ``uploads`` sent the sound set's
    own songs."""
    sent = set(uploads[-1].blocks)
    kinds: list[str] = [FREE] * audio.ARAM_SIZE
    for block in {w for w in aram.writer if w is not None}:
        stream = tables.streams[block]
        for chunk in stream.chunks:
            kind = tables.kind(stream, chunk)
            if kind == audio.SAMPLES:
                named = SAMPLES
            elif kind == audio.SONG_DATA:
                named = SEQUENCES if block in sent else KEPT
            else:
                named = _ENGINE_KINDS[kind]
            for at in range(chunk.dest, chunk.end):
                if aram.writer[at] == block:
                    kinds[at] = named
    return kinds


def _kind_runs(kinds: Sequence[str]) -> tuple[tuple[int, int, str], ...]:
    """``kinds``, a byte's each, as ``(start, end, kind)`` runs."""
    runs = []
    start = 0
    for at in range(1, audio.ARAM_SIZE + 1):
        if at == audio.ARAM_SIZE or kinds[at] != kinds[start]:
            runs.append((start, at, kinds[start]))
            start = at
    return tuple(runs)


def gather(
    built: Built,
    read_file: Callable[[Path], bytes],
    levels: Mapping[int, int],
    bases: Mapping[int, int],
    names: Names,
    over: Mapping[int, int],
    placing: Tables,
) -> AudioMap:
    """The audio ``built`` (:func:`read`): sound names from ``read_file`` (a
    path relative to the overlay, as the project reads one), song names
    from ``names``, ``levels`` each level's music setting, ``bases`` the
    rows no setting names that are shown all the same, each with the stock
    setting it is reached by (:func:`sets`), whose songs are no setting's
    and are not listed; ``over`` and ``placing`` as :func:`room` takes
    them, ``over``'s rows the project's own (:func:`sets`' ``own``)."""
    sound_names = define_names(read_file(SOUND_IDS).decode("latin-1"), "Sound")
    rows = sets(built.tables, bases, over, placing)
    return AudioMap(
        built,
        rows,
        songs(built, [row for row in rows if row.settings], levels, names),
        sounds(built.tables, sound_names),
        room(built.tables, rows, over, placing),
        entry_songs(built, names),
    )


# --- Images to play -------------------------------------------------------------


def song_image(tables: Tables, route: Sequence[int], song: int, title: str) -> bytes:
    """A ``.spc`` that boots the engine over what ``route`` leaves and plays
    song ``song`` there."""
    aram, _ = audio.residency(tables, route)
    return _image(tables, aram, song=song, title=title)


def sound_image(tables: Tables, sound: int, title: str) -> bytes:
    """A ``.spc`` that boots the engine over what 1-1 leaves and plays sound
    effect ``sound``."""
    aram, _ = audio.residency(tables, SOUND_ROUTE)
    return _image(tables, aram, sound=sound, title=title)


def laid_out_image(
    tables: Tables,
    template: str,
    layout: audio_layout.Layout,
    title: str,
    song: int,
) -> bytes:
    """A ``.spc`` of a set of songs on ``template`` placed by
    :func:`yi_tools.audio_layout.place_set` where
    :func:`yi_tools.audio_songs.where` says, over what the template's route
    leaves, playing song ID ``song`` of it."""
    at = audio_songs.where(template)
    aram, _ = audio.residency(audio_layout.base_tables(tables, at), at.route)
    layout.write(aram.memory)
    return _image(tables, aram, song=song, title=title)


def alone_image(tables: Tables, layout: audio_layout.Layout, title: str) -> bytes:
    """A ``.spc`` of a song placed by :func:`yi_tools.audio_songs.place_alone`,
    over the engine and its tables with nothing else in audio RAM."""
    aram = audio.alone(tables, tables.engine.block)
    layout.write(aram.memory)
    return _image(tables, aram, song=layout.song_id, title=title)


def sample_image(sample: bytes, loop: int, semitones: int = 0) -> bytes:
    """A ``.spc`` that plays the BRR ``sample`` alone, ``semitones`` from its
    own rate, looping from byte ``loop`` as its end block says
    (:func:`yi_tools.spc.sample_image`)."""
    pitch = round(spc.UNIT_PITCH * 2 ** (semitones / 12))
    try:
        return spc.write(spc.sample_image(sample, loop, min(pitch, spc.MAX_PITCH)))
    except spc.SpcError as error:
        raise AudioError(str(error)) from None


def _image(
    tables: Tables,
    aram: Aram,
    song: int | None = None,
    sound: int | None = None,
    title: str = "",
) -> bytes:
    # The tag is latin-1: a name in another script plays under a lossy one.
    latin = title.encode("latin-1", "replace").decode("latin-1")
    tags = spc.Tags(title=latin[:32], game="Yoshi's Island")
    try:
        snapshot = spc.cold_boot(
            bytes(aram.memory), tables.addresses.boot, song, sound, tags
        )
    except spc.SpcError as error:
        raise AudioError(str(error)) from None
    return spc.write(snapshot)
