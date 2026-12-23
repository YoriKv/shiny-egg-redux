"""MSU-1 music: a song of the music folder played as an audio track of the
MSU-1 device in place of the sound chip's song, with
:data:`yi_tools.features.MSU1_MUSIC` on (``docs/yi/msu1.md#tracks``).

**A track** is a song whose source is not a package
(:attr:`yi_tools.custom_songs.CustomSong.track`) that a song set's slot names;
one no set plays builds nothing. The tracks are numbered from 1 in the songs'
order (:func:`tracks`). For each setting of the set the track plays in place
of one song ID (:class:`Play`): the slot's. A set of the track alone
(:func:`yi_tools.custom_songs.only_track`) leaves a stock setting its own set,
and gives one no stock level uses
(:data:`~yi_tools.custom_songs.OWN_SETTINGS`) the row and entry song of its
template's stock setting; any other set has a row of its own
(:mod:`yi_tools.audio_songs`). A track's file is
:func:`pcm_path` beside the ROM: :data:`MARK`, the loop point as a 32-bit
little-endian sample, then 44.1 kHz 16-bit stereo little-endian samples.

**The table** (:func:`fragment`): a column per setting of
:data:`COLUMNS` (``!MSU1Music_Settings``), written as
``MSU1Music/Tracks.asm`` on the include path (:func:`write_table`) ahead of
the source's own, which holds none; beside it, for a set of a track alone on a
setting no stock level uses, ``MSU1Music/Settings.asm``
(:func:`settings_fragment`), the defines of those settings' entries in the
three stock tables, or for an added one in a custom-audio build's copies, read
from the source's tables (:func:`stock_tables`). The code and the table take
the last ``!MSU1Music_ReservedBytes`` of bank ``$00``'s free bytes, which
:func:`reserved` takes off bank ``$00``'s level data pool for both planners
(:func:`yi_tools.level_layout.pools`).

**The ``.pcm`` beside the ROM is the only decoded copy**, and its own cache.
A record beside it (:func:`record_path`) says what each was made from: the
source's size and modification time, and the SHA-1 of its bytes, read only
when the stamp moved. A current file (:func:`current`) is never rewritten:
its loop point is its header, rewritten in place (:func:`set_loop`); a track
renumbered is renamed, by the build or first by :func:`renumber`, which the
editor calls before it asks :func:`current`. Anything else is written by
:func:`write_pcm` from the samples, beside and renamed over: the editor
decodes what the standard library cannot, and the build writes a source
that is already a 44.1 kHz 16-bit stereo WAV (:func:`check_files`,
:func:`place_files`). The build removes the track files of its ROM's name
it no longer has, as it removes the ``.msu``; a file another program holds
is :class:`yi_tools.msu.MsuError`.

Standard library only.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from yi_tools import asm_lex
from yi_tools.assets import declared_number
from yi_tools.custom_songs import (
    ADDED_SETTINGS,
    OWN_SETTINGS,
    SPARE_SETTINGS,
    TEMPLATES,
    CustomSong,
    CustomSongError,
    SongSet,
    only_track,
    spelled,
    track_slot,
)
from yi_tools.features import MSU1_MUSIC
from yi_tools.msu import MsuError
from yi_tools.paths import DEFAULTS, GAME_FOLDER, replace_file, write_overlay
from yi_tools.sites import (
    JSL,
    CannotLocate,
    Holding,
    Hook,
    Identified,
    Site,
    hook_ranges,
    hooked,
)
from yi_tools.wav import WavError, layout

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

#: Where the reservation is declared, and the define; the pool it comes off.
SWITCHES = PurePosixPath(GAME_FOLDER, "Features", "Features_YI.asm")
RESERVED_DEFINE = "MSU1Music_ReservedBytes"
RESERVED_POOL = "Bank00"
#: Where each setting's entry song is.
ENTRY_SONGS_FILE = PurePosixPath(GAME_FOLDER, "Banks", "Bank01.asm")
ENTRY_SONGS = "DATA_01B24B"
#: Where each setting's row (``DATA_spc_block_set_indexes``, 1-based) is.
ROWS_FILE = PurePosixPath(GAME_FOLDER, "Banks", "Bank00.asm")
BLOCK_SET_INDEXES = "DATA_spc_block_set_indexes"
#: The table as the include path names it, as the source holds it, and a
#: build's include root for it.
INCLUDED = PurePosixPath("MSU1Music/Tracks.asm")
DEFAULT = PurePosixPath(GAME_FOLDER, DEFAULTS) / INCLUDED
#: The settings the table has a column for, up to the last a level may name;
#: the game's own among them have no track.
COLUMNS = range(ADDED_SETTINGS[-1] + 1)
#: The defines of the entries of the settings no stock level uses, likewise.
SETTINGS_INCLUDED = PurePosixPath("MSU1Music/Settings.asm")
SETTINGS_DEFAULT = PurePosixPath(GAME_FOLDER, DEFAULTS) / SETTINGS_INCLUDED
ROOT_DIR = ".msu1-music"

#: The samples a track holds: the device's rate, width and channels.
RATE = 44_100
BITS = 16
CHANNELS = 2
FRAME_BYTES = CHANNELS * BITS // 8
#: A track file's head: the mark, then the loop point.
MARK = b"MSU1"
HEADER_BYTES = len(MARK) + 4
#: The device's control bits: play, and repeat from the loop point.
PLAY, REPEAT = 0x01, 0x02
#: A fade (``$F1``) steps a track's volume to 0 over this many frames, then
#: stops it: the sound chip's fade is 64 of its music ticks, 78 frames at
#: 1-1's and the world map's tempo, ``$19``.
FADE_FRAMES = 78
#: The transform's sound ducks the chip's music to master volume ``$70``
#: from its songs' ``$C8``; a track is ducked to the same share of its
#: volume (for ``!MSU1Music_DuckFrames``, ``Features/MSU1Music.asm``).
DUCK_LEVEL, DUCK_BASE = 0x70, 0xC8
#: The bytes a WAV's samples are copied in.
CHUNK = 1 << 20

_WAV = ".wav"


def reserved(src_dir: Path, features: Iterable[str]) -> dict[str, int]:
    """The bytes MSU-1 music takes of a level data pool, by the pool's
    name: ``!MSU1Music_ReservedBytes`` of :data:`RESERVED_POOL` with the
    feature on, none without."""
    if not MSU1_MUSIC.on(tuple(features)):
        return {}
    path = src_dir / SWITCHES
    return {
        RESERVED_POOL: declared_number(
            path.read_text(encoding="utf-8"), RESERVED_DEFINE, path
        )
    }


def _table(src_dir: Path, file: PurePosixPath, label: str) -> bytes:
    """The numbers of table ``label`` in ``file`` of ``src_dir``, up to its
    first line that is not a ``db`` of them: the stock settings' entries."""
    path = src_dir / file
    found = asm_lex.table(path.read_text(encoding="utf-8"), label, "db")
    values = [asm_lex.number(written) for written in found or ()]
    if not values or any(value is None for value in values):
        raise ValueError(f"{path} has no {label} of numbers")
    return bytes(value for value in values if value is not None)


def entry_songs(src_dir: Path) -> bytes:
    """``DATA_01B24B``, each stock setting's entry song, as ``src_dir``
    holds it."""
    return _table(src_dir, ENTRY_SONGS_FILE, ENTRY_SONGS)


@dataclass(frozen=True)
class StockTables:
    """What ``src_dir``'s tables give each stock setting: its entry song
    and its row (``DATA_spc_block_set_indexes``, 1-based, its first entry the
    sentinel)."""

    entry_songs: bytes
    block_set_indexes: bytes


def stock_tables(src_dir: Path) -> StockTables:
    """The two tables as ``src_dir`` holds them, each up to the entries
    MSU-1 music's defines take."""
    return StockTables(
        entry_songs(src_dir),
        _table(src_dir, ROWS_FILE, BLOCK_SET_INDEXES),
    )


def pcm_path(rom: Path, number: int) -> Path:
    """Where track ``number`` of the ROM at ``rom`` is: beside it, under its
    name, ``-<number>.pcm``, where an emulator looks."""
    return rom.with_name(f"{rom.stem}-{number}.pcm")


def record_path(rom: Path) -> Path:
    """The record of what each of ``rom``'s track files was made from."""
    return rom.with_name(f".{rom.stem}-tracks.json")


@dataclass(frozen=True)
class Entries:
    """A setting's entries in the three tables the game reads it by
    (:class:`StockTables`)."""

    block_set_index: int
    entry_song: int
    item_denial: int


@dataclass(frozen=True)
class Play:
    """A setting that plays a track, and the song ID the track plays in place
    of there."""

    setting: int
    song_id: int
    #: What the setting's entries become: a stock setting's row and entry song
    #: and the set's item flag, for one no stock level uses with a set of the
    #: track alone; ``None`` for a stock setting, which keeps its own, and for
    #: any other set, whose row :mod:`yi_tools.audio_songs` writes.
    entries: Entries | None = None


@dataclass(frozen=True)
class Track:
    """A track of a build: its song, its number, the settings that play it,
    its recording and its file beside the ROM."""

    song: CustomSong
    number: int
    #: One for each music ID of the sets that name it, none for a set no
    #: level plays.
    plays: tuple[Play, ...]
    source: Path
    #: The ROM it is built for, and its file beside it.
    rom: Path

    @property
    def path(self) -> Path:
        return pcm_path(self.rom, self.number)

    @property
    def settings(self) -> tuple[int, ...]:
        """The settings that play it, ascending."""
        return tuple(sorted(play.setting for play in self.plays))

    @property
    def control(self) -> int:
        """The control it plays with: with repeat unless it plays once."""
        return PLAY if self.song.loop is None else PLAY | REPEAT

    @property
    def header(self) -> bytes:
        """Its file's head: the mark and the loop point (0 for one that
        plays once)."""
        return MARK + (self.song.loop or 0).to_bytes(4, "little")


def tracks(
    music: Path,
    songs: Iterable[CustomSong],
    sets: Iterable[SongSet],
    rom: Path,
    src_dir: Path,
) -> tuple[Track, ...]:
    """The tracks among ``songs`` of the music folder ``music`` that ``sets``
    play (:func:`yi_tools.custom_songs.checked`), numbered from 1 in the
    songs' order, for the ROM at ``rom`` built from ``src_dir``: refused by
    name for a setting that a set of a track alone cannot play it for
    (:func:`_plays_alone`) and a recording not in the song's folder."""
    songs = tuple(songs)
    by_id = {song.id: song for song in songs}
    plays: dict[str, list[Play]] = {}
    stock = None
    for group in sets:
        slot = track_slot(group, by_id)
        if slot is None:
            continue
        if only_track(group, by_id):
            stock = stock or stock_tables(src_dir)
            found_here = _plays_alone(group, slot, stock)
        else:
            song_id = TEMPLATES[group.template].slot(slot).song_id
            assert song_id is not None  # a template of one slot has no other
            found_here = [Play(setting, song_id) for setting in group.settings]
        plays.setdefault(group.slots[slot], []).extend(found_here)
    found = []
    for song in songs:
        if song.id not in plays:
            continue
        source = music / song.id / song.source
        if not source.is_file():
            raise CustomSongError(
                f"{song.filename}: there is no {song.source} in {song.id}/"
            )
        number = len(found) + 1
        found.append(Track(song, number, tuple(plays[song.id]), source, rom))
    return tuple(found)


def _plays_alone(group: SongSet, slot: str, stock: StockTables) -> list[Play]:
    """The plays of ``group``, a set of the track of ``slot`` alone: for a
    stock setting in its own set, for any other in its template's stock
    setting's. Refused by name for a setting that starts no song, or another
    than the slot's, whose level would not start the track."""
    template = TEMPLATES[group.template]
    answered = template.slot(slot).song_id
    found = []
    for setting in group.settings:
        own = setting in OWN_SETTINGS
        base = template.stock if own else setting
        song_id = stock.entry_songs[base]
        if not song_id:
            raise CustomSongError(
                f"{group.filename}: setting {spelled(setting)} starts no song "
                f"({ENTRY_SONGS} holds $00), so its track has none to play in "
                "place of"
            )
        if answered not in (None, song_id):
            raise CustomSongError(
                f"{group.filename}: setting {spelled(setting)} starts song "
                f"{spelled(song_id)}, and the track of slot {slot} plays in place "
                f"of song {spelled(answered)}: a set on the Level template plays "
                "its track in place of the song a setting starts"
            )
        entries = Entries(
            stock.block_set_indexes[base + 1], song_id, int(group.deny_items)
        )
        found.append(Play(setting, song_id, entries if own else None))
    return found


# --- the table ------------------------------------------------------------------


def fragment(found: Sequence[Track]) -> str:
    """``MSU1Music/Tracks.asm`` for ``found``: each column a setting's of
    :data:`COLUMNS`; a setting without a track has song 0. The levels are the
    volume, then the ducked volume (:data:`DUCK_LEVEL` of :data:`DUCK_BASE`);
    the steps a fade's from each, 8.8, over :data:`FADE_FRAMES`."""
    by = _by_setting(found)
    songs = [by[s][1].song_id if s in by else 0 for s in COLUMNS]
    numbers = [by[s][0].number if s in by else 0 for s in COLUMNS]
    controls = [by[s][0].control if s in by else 0 for s in COLUMNS]
    volumes = [by[s][0].song.volume if s in by else 0 for s in COLUMNS]
    ducked = [volume * DUCK_LEVEL // DUCK_BASE for volume in volumes]
    lines = [
        _RULE,
        ";# MSU1Music/Tracks.asm -- the song ID a setting's track plays in place "
        "of, and the track, a column per",
        ";# setting $00-$3F.",
        ";#",
        ";# Features/MSU1Music.asm includes this from the include path: a build "
        "with tracks writes its own into its",
        ";# output directory (yi_tools/msu_music.py); Features/Defaults/ holds "
        "this one with none.",
        _RULE,
        "",
        "MSU1Music_Songs:",
        *_rows("db", songs),
        "MSU1Music_Tracks:",
        *_rows("db", numbers),
        "MSU1Music_Controls:",
        *_rows("db", controls),
        "MSU1Music_Levels:",
        *_rows("db", (*volumes, *ducked)),
        "MSU1Music_Steps:",
        *_rows("dw", [(v << 8) // FADE_FRAMES for v in (*volumes, *ducked)]),
        "",
    ]
    return "\n".join(lines)


_RULE = ";" + "#" * 109


def _by_setting(found: Sequence[Track]) -> dict[int, tuple[Track, Play]]:
    """Each setting that plays one of ``found``, with its track and how it
    plays it."""
    return {play.setting: (track, play) for track in found for play in track.plays}


def _entries(found: Sequence[Track]) -> dict[int, Entries]:
    """Each setting that plays one of ``found`` in a stock setting's set, with
    its entries (:attr:`Play.entries`)."""
    return {
        play.setting: play.entries
        for track in found
        for play in track.plays
        if play.entries is not None
    }


def _rows(directive: str, values: Sequence[int]) -> list[str]:
    """``values`` as lines of ``directive``, ``db`` or ``dw``, sixteen a
    line."""
    digits = 2 if directive == "db" else 4
    return [
        f"\t{directive} " + ",".join(f"${v:0{digits}X}" for v in values[at : at + 16])
        for at in range(0, len(values), 16)
    ]


#: The defines :func:`settings_fragment` writes, each beside the
#: :class:`Entries` attribute it takes: a setting's row, its entry song and its
#: item flag.
SETTINGS_DEFINES = (
    ("BlockSetIndex", "block_set_index"),
    ("EntrySong", "entry_song"),
    ("ItemDenial", "item_denial"),
)


def stock_settings(src_dir: Path) -> dict[str, int]:
    """The defines of ``src_dir``'s own ``MSU1Music/Settings.asm``, the
    cartridge's entries of settings ``$0E`` and ``$0F``, by name."""
    path = src_dir / SETTINGS_DEFAULT
    found = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        held = asm_lex.assignment(asm_lex.code(line).strip())
        if held is not None:
            found[held[0]] = asm_lex.number(held[1])
    names = [_define(name, s) for name, _ in SETTINGS_DEFINES for s in SPARE_SETTINGS]
    held = {name: value for name in names if (value := found.get(name)) is not None}
    if len(held) != len(names):
        raise ValueError(f"{path} does not set each of {', '.join(names)} to a number")
    return held


def _define(name: str, setting: int) -> str:
    return f"MSU1Music_{name}{setting:02X}"


def settings_fragment(found: Sequence[Track], stock: Mapping[str, int]) -> str:
    """``MSU1Music/Settings.asm`` for ``found``: the row, entry song and item
    flag of settings ``$0E`` and ``$0F``, its :attr:`Play.entries` where a
    track has them on the setting, ``stock``'s (:func:`stock_settings`)
    otherwise; and of each added setting a track has them on."""
    by = _entries(found)
    lines = [
        _RULE,
        ";# MSU1Music/Settings.asm -- the row, entry song and item flag of settings "
        "$0E and $0F with MSU-1 music on:",
        ";# for a song set of a track alone on one, a stock setting's row and entry "
        "song and the flag the song set says;",
        ";# the cartridge's otherwise (the title's row, no song, items allowed).",
        ";#",
        ";# Features_YI.asm includes this from the include path: a build with such "
        "a song set writes its own into its",
        ";# output directory (yi_tools/msu_music.py); Features/Defaults/ holds this "
        "one with none. One on an added music",
        ";# ID, $14-$3F, has its entries defined too, which the tables' copies of a "
        "custom-audio build read",
        ";# (CustomAudio/Songs.asm).",
        ";# DATA_item_denial_table, DATA_spc_block_set_indexes (Banks/Bank00.asm) "
        "and DATA_01B24B (Banks/Bank01.asm)",
        ";# read these for the two settings' entries.",
        _RULE,
        "",
    ]
    for name, attribute in SETTINGS_DEFINES:
        for setting in (*SPARE_SETTINGS, *(s for s in ADDED_SETTINGS if s in by)):
            entries = by.get(setting)
            value = (
                stock[_define(name, setting)]
                if entries is None
                else getattr(entries, attribute)
            )
            lines.append(f"!{_define(name, setting)} = ${value:02X}")
    return "\n".join([*lines, ""])


def write_table(output_dir: Path, found: Sequence[Track], src_dir: Path) -> Path | None:
    """Write :func:`fragment` of ``found`` into ``output_dir``/:data:`ROOT_DIR`,
    and :func:`settings_fragment` beside it when a track gives a setting
    entries (:attr:`Play.entries`), the others' ``src_dir``'s, and return that
    root for the include path; with none, clear it and return ``None``, so the
    source's own are read."""
    root = write_overlay(
        output_dir, ROOT_DIR, INCLUDED, fragment(found) if found else None
    )
    if root is not None and _entries(found):
        (root / SETTINGS_INCLUDED).write_text(
            settings_fragment(found, stock_settings(src_dir)),
            encoding="utf-8",
            newline="\n",
        )
    return root


# --- the files beside the ROM ------------------------------------------------------


def _stamp(path: Path) -> list[int]:
    found = path.stat()
    return [found.st_size, found.st_mtime_ns]


def _digest(path: Path) -> str:
    sha1 = hashlib.sha1()
    with path.open("rb") as file:
        while block := file.read(CHUNK):
            sha1.update(block)
    return sha1.hexdigest()


def _read_record(rom: Path) -> dict[str, dict]:
    path = record_path(rom)
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_record(rom: Path, record: Mapping[str, dict]) -> None:
    path = record_path(rom)
    _held(path, lambda: _write_or_remove(path, record))


def _write_or_remove(path: Path, record: Mapping[str, dict]) -> None:
    if not record:
        path.unlink(missing_ok=True)
        return
    text = json.dumps(record, indent=1, sort_keys=True) + "\n"
    replace_file(path, lambda written: written.write_text(text, encoding="utf-8"))


def _held(path: Path, act) -> None:
    """Run ``act`` on ``path``, :class:`MsuError` naming it when another
    program holds it open."""
    try:
        act()
    except PermissionError:
        raise MsuError(
            f"{path.name} is open in another program: close it and build again"
        ) from None


def _made_from(entry: Mapping, source: Path) -> bool:
    """Whether the record ``entry`` is of a file made from ``source``: its
    stamp, else its bytes' SHA-1, which then also takes the new stamp."""
    stamp = _stamp(source)
    if entry.get("source") == stamp:
        return True
    if entry.get("sha1") != _digest(source):
        return False
    entry["source"] = stamp  # type: ignore[index]
    return True


def _intact(entry: Mapping, path: Path) -> bool:
    """Whether the track file at ``path`` is the one ``entry`` recorded."""
    return path.is_file() and entry.get("pcm") == _stamp(path)


def current(track: Track) -> bool:
    """Whether ``track``'s file is there and was made from its recording,
    whatever its loop point."""
    entry = _read_record(track.rom).get(str(track.number))
    return (
        entry is not None
        and _intact(entry, track.path)
        and _made_from(entry, track.source)
    )


def write_pcm(track: Track, samples: Iterable[bytes]) -> Path:
    """Write ``track``'s file from ``samples``, 44.1 kHz 16-bit stereo
    little-endian bytes in order, after its header, beside and renamed over
    it, and record it as made from its recording; its path.
    :class:`ValueError` for samples that are not whole frames."""
    total = 0

    def write(path: Path) -> None:
        nonlocal total
        with path.open("wb") as file:
            file.write(track.header)
            for block in samples:
                file.write(block)
                total += len(block)

    _held(track.path, lambda: replace_file(track.path, write))
    if total % FRAME_BYTES:
        track.path.unlink()
        raise ValueError(f"{total:,} bytes of samples are not whole stereo frames")
    rom = track.rom
    record = _read_record(rom)
    record[str(track.number)] = {
        "source": _stamp(track.source),
        "sha1": _digest(track.source),
        "pcm": _stamp(track.path),
    }
    _write_record(rom, record)
    return track.path


def frames(track: Track) -> int:
    """The sample frames ``track``'s file holds."""
    return (track.path.stat().st_size - HEADER_BYTES) // FRAME_BYTES


def set_loop(track: Track) -> None:
    """Make ``track``'s file's header its loop point, in place, where it
    differs, and record the file as it then is."""
    with track.path.open("rb") as file:
        if file.read(HEADER_BYTES) == track.header:
            return

    def write() -> None:
        with track.path.open("r+b") as file:
            file.write(track.header)

    _held(track.path, write)
    rom = track.rom
    record = _read_record(rom)
    record[str(track.number)]["pcm"] = _stamp(track.path)
    _write_record(rom, record)


def wav_samples(source: Path) -> Iterator[bytes]:
    """The samples of the 44.1 kHz 16-bit stereo WAV at ``source``, in
    :data:`CHUNK` pieces."""
    found = layout(source)
    with source.open("rb") as file:
        file.seek(found.data_at)
        left = found.data_size
        while left:
            block = file.read(min(CHUNK, left))
            left -= len(block)
            yield block


def _wav_frames(track: Track) -> int | None:
    """The frames of ``track``'s recording where it is a WAV the build can
    copy as it is; ``None`` otherwise. Refused by name when they are not
    whole."""
    if track.source.suffix.lower() != _WAV:
        return None
    try:
        found = layout(track.source)
    except WavError:
        return None
    if (found.tag, found.rate, found.bits, found.channels) != (1, RATE, BITS, CHANNELS):
        return None
    if found.data_size % FRAME_BYTES:
        raise CustomSongError(
            f"{track.song.filename}: {track.song.source} holds "
            f"{found.data_size:,} bytes of samples, not whole {FRAME_BYTES}-byte "
            "stereo frames: save it as a WAV again"
        )
    return found.data_size // FRAME_BYTES


@dataclass(frozen=True)
class Files:
    """What a build does to its ROM's track files: those renamed, by the
    number they move from, and those written from a WAV; and the record as
    read, its stamps brought up to date."""

    moved: Mapping[int, Track]
    written: tuple[Track, ...]
    record: Mapping[str, dict]


def _matched(
    found: Sequence[Track], record: Mapping[str, dict]
) -> tuple[set[int], dict[int, Track]]:
    """Of ``found``, the numbers whose file is current, and the files made
    from a track's recording under another number, by that number: what a
    renumbering renames. Each file goes to one track, and a current one stays."""
    rom = found[0].rom
    kept = {
        track.number
        for track in found
        if (entry := record.get(str(track.number)))
        and _intact(entry, track.path)
        and _made_from(entry, track.source)
    }
    moved: dict[int, Track] = {}
    for track in found:
        if track.number in kept:
            continue
        for number, other in record.items():
            if (
                int(number) not in moved
                and int(number) not in kept
                and _intact(other, pcm_path(rom, int(number)))
                and _made_from(other, track.source)
            ):
                moved[int(number)] = track
                break
    return kept, moved


def check_files(found: Sequence[Track]) -> Files:
    """What the build of ``found`` does to the files beside its ROM, read
    from them and their record: a current file is kept, one made from the
    same recording under another number is renamed, and a recording that
    is a 44.1 kHz 16-bit stereo WAV is copied; refused by name for any other
    recording, which the editor decodes first, a WAV that ends inside a
    frame, and a loop point past the end."""
    if not found:
        return Files({}, (), {})
    rom = found[0].rom
    record = _read_record(rom)
    kept, moved = _matched(found, record)
    renamed = {track.number: number for number, track in moved.items()}
    written = []
    for track in found:
        if track.number in kept:
            length: int | None = frames(track)
        elif track.number in renamed:
            path = pcm_path(rom, renamed[track.number])
            length = (path.stat().st_size - HEADER_BYTES) // FRAME_BYTES
        else:
            length = _wav_frames(track)
            if length is None:
                raise CustomSongError(
                    f"{track.song.filename}: {track.song.source} is not a "
                    f"{RATE:,} Hz {BITS}-bit stereo WAV, and its track file "
                    f"{track.path.name} was not made from it: the editor decodes "
                    "other formats"
                )
            written.append(track)
        if track.song.loop is not None and track.song.loop >= max(length, 1):
            raise CustomSongError(
                f"{track.song.filename}: loop {track.song.loop:,} is past the "
                f"end of its {length:,} samples"
            )
    return Files(moved, tuple(written), record)


_TRACK_FILE = re.compile(r"^(.*)-(\d+)\.pcm$")


def place_files(rom: Path, found: Sequence[Track], files: Files) -> None:
    """Make the files beside ``rom`` ``found``'s, as :func:`check_files`
    said: rename, remove every track file of ``rom``'s name and its record
    that the build no longer has, write, then set each loop point."""
    _renumber(rom, found, files.record, files.moved)
    for track in files.written:
        write_pcm(track, wav_samples(track.source))
    for track in found:
        set_loop(track)


def renumber(rom: Path, found: Sequence[Track]) -> None:
    """Bring the track files beside ``rom`` in line with ``found``'s numbers
    as a build would, writing nothing else: rename each file made from a
    track's recording under another number, and remove the files of
    ``rom``'s name, and their records, that ``found`` no longer has. The
    editor calls it before it asks :func:`current`, so a track renumbered is
    not decoded again."""
    record = _read_record(rom)
    _renumber(rom, found, record, _matched(found, record)[1] if found else {})


def _renumber(
    rom: Path,
    found: Sequence[Track],
    read: Mapping[str, dict],
    moved: Mapping[int, Track],
) -> None:
    """Rename the files of ``moved`` to their tracks' numbers, then remove
    every track file of ``rom``'s name and record entry not of ``found``,
    and write the record."""
    record = {key: dict(value) for key, value in read.items()}
    staged = {}
    for number in moved:
        path = pcm_path(rom, number)
        aside = path.with_name(f".{path.name}.moving")
        _held(path, lambda path=path, aside=aside: os.replace(path, aside))
        staged[number] = aside
    entries = {number: record.pop(str(number)) for number in moved}
    for number, track in moved.items():
        _held(
            track.path,
            lambda aside=staged[number], to=track.path: os.replace(aside, to),
        )
        entries[number]["pcm"] = _stamp(track.path)
        record[str(track.number)] = entries[number]
    numbers = {track.number for track in found}
    for path in rom.parent.glob(f"{glob_escape(rom.stem)}-*.pcm"):
        named = _TRACK_FILE.fullmatch(path.name)
        if named and named[1] == rom.stem and int(named[2]) not in numbers:
            _held(path, lambda path=path: path.unlink())
    record = {key: value for key, value in record.items() if int(key) in numbers}
    _write_record(rom, record)


def glob_escape(text: str) -> str:
    """``text`` as a glob pattern that matches only itself."""
    return re.sub(r"([*?\[])", r"[\1]", text)


# -- identifying the feature in an image ------------------------------------------

#: The upload's hook: a ``JSL`` to ``CODE_MSU1Music_Upload``, the block's
#: first routine, in place of ``CODE_upload_music_data``'s
#: ``REP #$20 : STZ.w !RAM_YI_Global_PlayMusicLo`` after the port clear.
UPLOAD_HOOK = Hook(Site("CODE_0085B5", 6), 5)
#: The NMI tail's hooks: a ``JMP.w`` into the block, by the stock bytes it
#: takes the place of.
JMP = 0x4C
TAIL_HOOKS = (
    Hook(Site("CODE_play_music_track", 0, 2), 7),
    Hook(Site("CODE_handle_sound", 0, 2), 7),
    Hook(Site("CODE_00C067", 0, 2), 5),
)
#: The stock label the block ends at.
BLOCK_END = "UNK_00FFA0"


def identify(rom: Rom) -> Identified:
    """Whether ``rom`` holds the feature: a ``JSL`` at the upload's hook to
    the block, and a ``JMP.w`` into it at each of the tail's. Its own: the
    hooks and the block, up to :data:`BLOCK_END`."""
    found = hooked(rom, (UPLOAD_HOOK,), MSU1_MUSIC.name)
    if found is not None:
        return found
    sites = hook_ranges(rom, (UPLOAD_HOOK, *TAIL_HOOKS))
    end = rom.address(BLOCK_END)
    try:
        start = rom.hook(UPLOAD_HOOK.site, JSL)
        for hook in TAIL_HOOKS:
            target = rom.hook(hook.site, JMP) | end & 0xFF0000
            if not start <= target < end:
                raise CannotLocate(
                    f"the jump at {hook.site} is to ${target:06X}, outside "
                    f"{MSU1_MUSIC.name}'s code at ${start:06X}"
                )
    except CannotLocate as error:
        return Identified(Holding.PARTLY, str(error), sites, sites)
    ranges = (*sites, (rom.offset(start), rom.offset(end)))
    return Identified(Holding.HELD, "", sites, ranges)
