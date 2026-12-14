"""The game's audio as a project's built cartridge holds it, for
Project > Audio...: the block sets and the settings that upload them, the
songs of each set's music blocks, the sound effects, and what each set
leaves in audio RAM; and the ``.spc`` images that play one song or one sound
from a cold boot (:func:`yi_tools.spc.cold_boot`).

**Read from the build.** Everything here is :mod:`yi_tools.audio`'s reading
of the ROM on disk and its three symbol files (:func:`read`), so a window
shows what was last built, a build with custom-audio's planned layout and
the project's songs included. A stock song has its name
(:mod:`yi_tools.song_names`, by its block and ID), and is placed by what the
tables say plays it: the settings that upload its set and start it
(``DATA_01B24B``), the code events that pass a setting of their own
(:data:`yi_tools.audio.EVENTS`), and the role ``Constants/MusicIDs.asm``
gives its ID; a sound is named by ``Constants/SoundIDs.asm``'s define.

**A level setting's song** (:func:`entry_songs`) is its entry song where its
level's route leaves it: the block whose upload last wrote that ID's
pointer holds it, so setting ``$0B`` plays the world map's song ``$02``.

**Room** is each set's audio RAM after its route (:func:`yi_tools.audio.row_routes`),
run by run as the uploads leave it, and the bytes a project's song may take
there, which is the build's own measure (:func:`yi_tools.audio_layout.free_runs`).
A build with custom-audio is read in the layout it planned, its songs'
rows included.

``docs/editor/audio.md`` is the design. Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from yi_tools import audio, audio_layout, spc
from yi_tools.audio import Aram, AudioError, Tables
from yi_tools.audio_plan import read_rom
from yi_tools.custom_songs import spelled
from yi_tools.rom_map import labels_beside, rom_offset
from yi_tools.song_names import song_name

#: The defines that name the song IDs and the sound IDs, relative to the
#: overlay.
MUSIC_IDS = Path("YI/Constants/MusicIDs.asm")
SOUND_IDS = Path("YI/Constants/SoundIDs.asm")
#: Each setting's entry song, which ``CODE_01B25E`` reads, and a build with
#: songs' copy of it, which it reads instead.
ENTRY_SONGS = ("DATA_01B24B", "CODE_01B25E")
CUSTOM_ENTRY_SONGS = "CustomAudio_EntrySongs"
#: The settings a level header holds.
LEVEL_SETTINGS = range(0x10)
#: The route a sound effect is played after: 1-1's, whose level pack holds
#: the one effect sample past the global pack.
SOUND_ROUTE = (audio.RESET, audio.EVENT_NAMES["map"], 0x00)
#: The folder beside a built ROM that holds each project song's ``.spc``,
#: its level's audio RAM from a cold start playing it.
SONG_SPC_DIR = "music"

#: What a run of audio RAM holds, as :func:`room` names it.
ENGINE = "engine and tables"
SOUNDS = "sound effects"
KEPT = "kept songs"
SAMPLES = "samples"
SEQUENCES = "the set's songs"
ECHO = "echo buffer"
FREE = "free"
KINDS = (ENGINE, SOUNDS, KEPT, SAMPLES, SEQUENCES, ECHO, FREE)
_ENGINE_KINDS = {
    "engine code": ENGINE,
    "note table": ENGINE,
    "song pointers": ENGINE,
    "sample directory": ENGINE,
    "instrument table": ENGINE,
    "SFX data and code": SOUNDS,
    "SFX chain table": SOUNDS,
}

_DEFINE = re.compile(r"^!Define_YI_(Music|Sound)ID([0-9A-F]{2})_(\w+)\s*=", re.M)
_WORD = re.compile(r"[A-Z]?[a-z]+|[0-9]+[a-z]*|[A-Z]+(?![a-z])")


@dataclass(frozen=True)
class Built:
    """A built cartridge's audio: its tables, each setting's entry song, and
    whether its sound engine is custom-audio's."""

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
    try:
        labels = labels_beside(rom, (CUSTOM_ENTRY_SONGS, *ENTRY_SONGS))
    except KeyError:
        labels = labels_beside(rom, ENTRY_SONGS)
    start = labels.get(CUSTOM_ENTRY_SONGS, labels[ENTRY_SONGS[0]])
    at = rom_offset(start)
    size = labels[ENTRY_SONGS[1]] - labels[ENTRY_SONGS[0]]
    return Built(tables, bytes(image[at : at + size]))


# --- Names ----------------------------------------------------------------------


def define_names(text: str, kind: str) -> dict[int, str]:
    """Each ID's name from a constants file's ``!Define_YI_<kind>IDxx_Name``
    lines, ``kind`` ``Music`` or ``Sound``, its words spaced:
    ``MapAndLevelTheme`` reads ``Map and level theme``."""
    found = {}
    for which, number, name in _DEFINE.findall(text):
        if which == kind:
            words = _WORD.findall(name.replace("_", " ")) or [name]
            spaced = " ".join(
                w if w.isupper() or i == 0 else w.lower() for i, w in enumerate(words)
            )
            found[int(number, 16)] = spaced
    return found


def level_route(setting: int) -> tuple[int, ...]:
    """The uploads that leave a level of ``setting`` in audio RAM: the reset,
    the world map, its own set."""
    return (audio.RESET, audio.EVENT_NAMES["map"], setting)


def song_spc(rom: Path, song_id: str) -> Path:
    """Where a build of ``rom`` writes project song ``song_id``'s ``.spc``."""
    return rom.parent / SONG_SPC_DIR / f"{song_id}.spc"


def setting_name(setting: int) -> str:
    """A setting as the window names it: its number, and the event that
    passes it where one does."""
    event = audio.EVENTS.get(setting)
    if event is None:
        return spelled(setting)
    return f"{spelled(setting)} {event.split(' (', 1)[0]}"


# --- The model ------------------------------------------------------------------


@dataclass(frozen=True)
class SetInfo:
    """A block-set row and the settings that upload it."""

    row: int
    blocks: tuple[int, ...]
    settings: tuple[int, ...]
    #: The uploads from a cold start that reach it.
    route: tuple[int, ...]

    @property
    def name(self) -> str:
        settings = ", ".join(setting_name(s) for s in self.settings) or "no setting"
        return f"Row {self.row}: {settings}"


@dataclass(frozen=True)
class SongInfo:
    """A song a music block holds, as its set plays it."""

    row: int
    block: int
    id: int
    #: Its name (:mod:`yi_tools.song_names`); ``""`` for a song not stock.
    name: str
    #: ``MusicIDs.asm``'s role of its ID; ``""`` for none.
    role: str
    #: The settings of its row that start it as they are entered.
    entry_of: tuple[int, ...]
    #: The levels whose header names one of those settings.
    levels: tuple[int, ...]
    #: The bytes of song data it reaches.
    size: int
    #: Its echo delay, ``None`` without echo.
    echo: int | None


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
    #: Whether port 3 can ask for it; else only a chain starts it.
    asked: bool


@dataclass(frozen=True)
class RoomRow:
    """A set's audio RAM after its route: ``(start, end, kind)`` runs, ``end``
    exclusive, the echo buffer laid over what it covers; and the bytes a
    project's song may take there, ``None`` for a set no song can play in."""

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


def sets(tables: Tables) -> tuple[SetInfo, ...]:
    routes = audio.row_routes(tables)
    return tuple(
        SetInfo(
            row,
            tuple(tables.row_blocks(row)),
            tuple(tables.settings_of(row)),
            tuple(routes[row]),
        )
        for row in range(len(tables.rows))
        if tables.settings_of(row)
    )


def songs(
    built: Built,
    rows: Sequence[SetInfo],
    music_names: Mapping[int, str],
    levels: Mapping[int, int],
) -> tuple[SongInfo, ...]:
    """Each song of each set's music blocks; ``levels`` is each level's
    music setting."""
    tables = built.tables
    song_blocks = set(tables.song_blocks())
    found = []
    for row in rows:
        for block in row.blocks:
            if block not in song_blocks:
                continue
            for walked in audio.songs_of(tables, block):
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
                        song_name(block, walked.id) or "",
                        music_names.get(walked.id, ""),
                        starts,
                        tuple(sorted(lv for lv, s in levels.items() if s in starts)),
                        len(walked.reached),
                        max(walked.echo_delays, default=None),
                    )
                )
    return tuple(found)


@dataclass(frozen=True)
class EntrySong:
    """The song a level setting starts as its level is entered."""

    setting: int
    #: The block whose stream holds it, and its ID there.
    block: int
    id: int
    #: Its name; for a song not stock, its ID and block.
    name: str


def entry_songs(built: Built) -> dict[int, EntrySong | None]:
    """Each level setting's entry song, ``None`` for a setting that starts
    none (``$00`` in ``DATA_01B24B``). One whose ID its route leaves no song
    at raises :class:`~yi_tools.audio.AudioError`."""
    found: dict[int, EntrySong | None] = {}
    for setting in LEVEL_SETTINGS:
        song = built.entry_songs[setting]
        if song == 0:
            found[setting] = None
            continue
        aram, _ = audio.residency(built.tables, level_route(setting))
        if audio.song_pointer(aram, song) is None:
            raise AudioError(
                f"setting {spelled(setting)} starts song ${song:02X}, which its "
                "route leaves no pointer to"
            )
        block = aram.writer[aram.addresses.song_pointer_at(song)]
        name = song_name(block, song) or f"Song ${song:02X} of block ${block:02X}"
        found[setting] = EntrySong(setting, block, song, name)
    return found


def sounds(tables: Tables, sound_names: Mapping[int, str]) -> tuple[SoundInfo, ...]:
    """Every sound ID that has a script, in the ARAM a level leaves."""
    aram, _ = audio.residency(tables, SOUND_ROUTE)
    priorities = tables.addresses.sfx_code
    asked = audio.reachable_sfx(aram)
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
                sfx in asked and sfx in audio.PORT_SFX_IDS,
            )
        )
    return tuple(found)


def room(tables: Tables, rows: Sequence[SetInfo]) -> tuple[RoomRow, ...]:
    return tuple(_room_row(tables, row) for row in rows)


def _room_row(tables: Tables, row: SetInfo) -> RoomRow:
    aram, uploads = audio.residency(tables, row.route)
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
                named = _ENGINE_KINDS.get(kind, ENGINE)
            for at in range(chunk.dest, chunk.end):
                if aram.writer[at] == block:
                    kinds[at] = named
    end_page = tables.addresses.echo_end_page
    for delay in audio.resident_echo(aram):
        start, end = audio.echo_buffer(delay, end_page)
        kinds[start:end] = [ECHO] * (end - start)
    runs = []
    start = 0
    for at in range(1, audio.ARAM_SIZE + 1):
        if at == audio.ARAM_SIZE or kinds[at] != kinds[start]:
            runs.append((start, at, kinds[start]))
            start = at
    song_room = largest = None
    setting = row.settings[0]
    try:
        free = audio_layout.free_runs(tables, setting)
    except audio_layout.LayoutError:
        pass
    else:
        song_room = sum(end - start for start, end in free)
        largest = max((end - start for start, end in free), default=0)
    return RoomRow(row, tuple(runs), song_room, largest)


def gather(
    rom: Path,
    read_file: Callable[[Path], bytes],
    levels: Mapping[int, int],
) -> AudioMap:
    """The audio of the ROM at ``rom``: names from ``read_file`` (a path
    relative to the overlay, as the project reads one), ``levels`` each
    level's music setting."""
    built = read(rom)
    music_names = define_names(read_file(MUSIC_IDS).decode("latin-1"), "Music")
    sound_names = define_names(read_file(SOUND_IDS).decode("latin-1"), "Sound")
    rows = sets(built.tables)
    return AudioMap(
        built,
        rows,
        songs(built, rows, music_names, levels),
        sounds(built.tables, sound_names),
        room(built.tables, rows),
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
    tables: Tables, setting: int, layout: audio_layout.Layout, title: str
) -> bytes:
    """A ``.spc`` of a song placed by :func:`yi_tools.audio_layout.place` in
    ``setting``'s audio RAM, played as the set's level starts it."""
    aram, _ = audio.residency(tables, level_route(setting))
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
