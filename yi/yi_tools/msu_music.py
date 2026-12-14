"""MSU-1 music: a song of the music folder played as an audio track of the
MSU-1 device in place of the sound chip's song, with
:data:`yi_tools.features.MSU1_MUSIC` on (``docs/yi/msu1.md#tracks``).

**A track** is a song whose source is not a package
(:attr:`yi_tools.custom_songs.CustomSong.track`). It takes a stock setting's
entry song, ``DATA_01B24B``'s for the setting (:func:`entry_songs`), and is
numbered from 1 in the songs' order (:func:`tracks`). Its file is
:func:`pcm_path` beside the ROM: :data:`MARK`, the loop point as a 32-bit
little-endian sample, then 44.1 kHz 16-bit stereo little-endian samples.

**The table** (:func:`fragment`): a column per setting of :data:`SETTINGS`,
written as ``MSU1Music/Tracks.asm`` on the include path (:func:`write_table`)
ahead of the source's own, which holds none. The code and the table take the
last ``!MSU1Music_ReservedBytes`` of bank ``$00``'s free bytes, which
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
from yi_tools.custom_songs import CustomSong, CustomSongError, spelled
from yi_tools.features import MSU1_MUSIC
from yi_tools.msu import MsuError
from yi_tools.paths import DEFAULTS, GAME_FOLDER, replace_file, write_overlay
from yi_tools.sites import JSL, CannotLocate, Holding, Hook, Identified, Site, hooked
from yi_tools.wav import WavError, layout

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

#: The settings the table has a column for: ``!MSU1Music_Settings``.
SETTINGS = range(0x0E)
#: Where the reservation is declared, and the define; the pool it comes off.
SWITCHES = PurePosixPath(GAME_FOLDER, "Features", "Features_YI.asm")
RESERVED_DEFINE = "MSU1Music_ReservedBytes"
RESERVED_POOL = "Bank00"
#: Where each setting's entry song is.
ENTRY_SONGS_FILE = PurePosixPath(GAME_FOLDER, "Banks", "Bank01.asm")
ENTRY_SONGS = "DATA_01B24B"
#: The table as the include path names it, as the source holds it, and a
#: build's include root for it.
INCLUDED = PurePosixPath("MSU1Music/Tracks.asm")
DEFAULT = PurePosixPath(GAME_FOLDER, DEFAULTS) / INCLUDED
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


def entry_songs(src_dir: Path) -> bytes:
    """``DATA_01B24B``, each setting's entry song, as ``src_dir`` holds it."""
    path = src_dir / ENTRY_SONGS_FILE
    found = asm_lex.table(path.read_text(encoding="utf-8"), ENTRY_SONGS, "db")
    values = [asm_lex.number(written) for written in found or ()]
    if not values or any(value is None for value in values):
        raise ValueError(f"{path} has no {ENTRY_SONGS} of numbers")
    return bytes(value for value in values if value is not None)


def pcm_path(rom: Path, number: int) -> Path:
    """Where track ``number`` of the ROM at ``rom`` is: beside it, under its
    name, ``-<number>.pcm``, where an emulator looks."""
    return rom.with_name(f"{rom.stem}-{number}.pcm")


def record_path(rom: Path) -> Path:
    """The record of what each of ``rom``'s track files was made from."""
    return rom.with_name(f".{rom.stem}-tracks.json")


@dataclass(frozen=True)
class Track:
    """A track of a build: its song, its number, the song ID it plays in
    place of, its recording and its file beside the ROM."""

    song: CustomSong
    number: int
    song_id: int
    source: Path
    #: The ROM it is built for, and its file beside it.
    rom: Path

    @property
    def path(self) -> Path:
        return pcm_path(self.rom, self.number)

    @property
    def setting(self) -> int:
        return self.song.setting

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
    music: Path, songs: Iterable[CustomSong], rom: Path, src_dir: Path
) -> tuple[Track, ...]:
    """The tracks among ``songs`` of the music folder ``music``, numbered
    from 1 in their order, for the ROM at ``rom`` built from ``src_dir``:
    refused by name for a setting that starts no song and a recording not
    in the song's folder."""
    starts = entry_songs(src_dir)
    found = []
    for song in songs:
        if not song.track:
            continue
        song_id = starts[song.setting]
        if not song_id:
            raise CustomSongError(
                f"{song.filename}: setting {spelled(song.setting)} starts no song "
                f"({ENTRY_SONGS} holds $00), so a track has none to play in place of"
            )
        source = music / song.id / song.source
        if not source.is_file():
            raise CustomSongError(
                f"{song.filename}: there is no {song.source} in {song.id}/"
            )
        number = len(found) + 1
        found.append(Track(song, number, song_id, source, rom))
    return tuple(found)


# --- the table ------------------------------------------------------------------


def fragment(found: Sequence[Track]) -> str:
    """``MSU1Music/Tracks.asm`` for ``found``: each column a setting's of
    :data:`SETTINGS`; a setting without a track has song 0. The levels are
    the volume, then the ducked volume (:data:`DUCK_LEVEL` of
    :data:`DUCK_BASE`); the steps a fade's from each, 8.8, over
    :data:`FADE_FRAMES`."""
    by = {track.setting: track for track in found}
    songs = [by[s].song_id if s in by else 0 for s in SETTINGS]
    numbers = [by[s].number if s in by else 0 for s in SETTINGS]
    controls = [by[s].control if s in by else 0 for s in SETTINGS]
    volumes = [by[s].song.volume if s in by else 0 for s in SETTINGS]
    ducked = [volume * DUCK_LEVEL // DUCK_BASE for volume in volumes]
    lines = [
        _RULE,
        ";# MSU1Music/Tracks.asm -- the track a setting's entry song plays as, a "
        "column per setting $00-$0D.",
        ";#",
        ";# Features/MSU1Music.asm includes this from the include path: a build "
        "with tracks writes its own into its",
        ";# output directory (yi_tools/msu_music.py); Features/Defaults/ holds "
        "this one with none.",
        _RULE,
        "",
        "MSU1Music_Songs:",
        _bytes(f"${value:02X}" for value in songs),
        "MSU1Music_Tracks:",
        _bytes(f"${value:02X}" for value in numbers),
        "MSU1Music_Controls:",
        _bytes(f"${value:02X}" for value in controls),
        "MSU1Music_Levels:",
        _bytes(f"${value:02X}" for value in (*volumes, *ducked)),
        "MSU1Music_Steps:",
        "\tdw " + ",".join(f"${(value << 8) // FADE_FRAMES:04X}" for value in volumes),
        "\tdw " + ",".join(f"${(value << 8) // FADE_FRAMES:04X}" for value in ducked),
        "",
    ]
    return "\n".join(lines)


_RULE = ";" + "#" * 109


def _bytes(values: Iterable[str]) -> str:
    return "\tdb " + ",".join(values)


def write_table(output_dir: Path, found: Sequence[Track]) -> Path | None:
    """Write :func:`fragment` of ``found`` into ``output_dir``/:data:`ROOT_DIR`
    and return that root for the include path; with none, clear it and
    return ``None``, so the source's own is read."""
    return write_overlay(
        output_dir, ROOT_DIR, INCLUDED, fragment(found) if found else None
    )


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
    copy as it is; ``None`` otherwise."""
    if track.source.suffix.lower() != _WAV:
        return None
    try:
        found = layout(track.source)
    except WavError:
        return None
    if (found.tag, found.rate, found.bits, found.channels) != (1, RATE, BITS, CHANNELS):
        return None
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
    recording, which the editor decodes first, and a loop point past the
    end."""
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

_NAME = "MSU-1 music"


def identify(rom: Rom) -> Identified:
    """Whether ``rom`` holds the feature: a ``JSL`` at the upload's hook to
    the block, and a ``JMP.w`` into it at each of the tail's. Its own: the
    hooks and the block, up to :data:`BLOCK_END`."""
    found = hooked(rom, (UPLOAD_HOOK,), _NAME)
    if found is not None:
        return found
    sites = tuple(
        (at, at + hook.displaced)
        for hook in (UPLOAD_HOOK, *TAIL_HOOKS)
        for at in (rom.site_offset(hook.site),)
    )
    end = rom.address(BLOCK_END)
    try:
        start = rom.hook(UPLOAD_HOOK.site, JSL)
        for hook in TAIL_HOOKS:
            target = rom.hook(hook.site, JMP) | end & 0xFF0000
            if not start <= target < end:
                raise CannotLocate(
                    f"the jump at {hook.site} is to ${target:06X}, outside "
                    f"{_NAME}'s code at ${start:06X}"
                )
    except CannotLocate as error:
        return Identified(Holding.PARTLY, str(error), sites, sites)
    ranges = (*sites, (rom.offset(start), rom.offset(end)))
    return Identified(Holding.HELD, "", sites, ranges)
