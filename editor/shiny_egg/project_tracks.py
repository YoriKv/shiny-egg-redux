"""A project's tracks: the songs of its music folder whose source is a
recording, which the MSU-1 plays in place of its set's entry song with
MSU-1 music on (:mod:`yi_tools.msu_music`): a stock setting's, or on a
setting of its own, ``$0E`` or ``$0F``, the entry song of the set it names.

**The recording is kept as it arrived**, in ``music/<id>/`` beside its
``<id>.json``, whatever its format: :func:`recording` makes it a
:class:`~shiny_egg.project_audio.Package` of one file, which the import adds
as it adds an AddmusicK package.

**The ``.pcm`` beside the ROM is the only decoded copy.** Before a build,
the window's decoder (a :data:`Decode`, Qt's, which only ``shiny_egg.ui``
may import) writes each track whose file was not made from its recording
(:func:`stale`) through :func:`yi_tools.msu_music.write_pcm`
(:func:`decode_stale`), once the files of tracks renumbered are renamed.
The build then keeps every file and writes only
the loop points; a build without the decoder writes a recording that is a
44.1 kHz 16-bit stereo WAV and refuses any other by name.

**The loop point is a sample of the 44.1 kHz decoded audio.** A recording
at another rate is given its loop point in its own samples, stored rescaled
(:func:`stored_loop`).

``docs/editor/audio.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.project import Project
from shiny_egg.project_audio import Package, listed
from shiny_egg.wording import plural
from yi_tools.custom_songs import (
    OWN_SETTINGS,
    STOCK_SETTINGS,
    CustomSong,
    CustomSongError,
    checked,
    read_folder,
    set_for,
)
from yi_tools.features import MSU1_MUSIC
from yi_tools.msu_music import (
    ENTRY_SONGS_FILE,
    FRAME_BYTES,
    HEADER_BYTES,
    RATE,
    Track,
    current,
    entry_songs,
    pcm_path,
    renumber,
    tracks,
    write_pcm,
)

#: The recordings File > Import Music offers, by suffix: what Qt's decoder
#: reads. Another file is refused by the decoder, by name.
RECORDING_SUFFIXES = (".ogg", ".oga", ".opus", ".mp3", ".flac", ".wav", ".m4a")
#: A recording's format as the window names it, by suffix.
FORMATS = {
    ".ogg": "Ogg",
    ".oga": "Ogg",
    ".opus": "Opus",
    ".mp3": "MP3",
    ".flac": "FLAC",
    ".wav": "WAV",
    ".m4a": "AAC",
}

#: A decoder: the samples of the recording at a path, 44.1 kHz 16-bit
#: stereo little-endian bytes in order; :class:`DecodeError` for one it
#: cannot read.
type Decode = Callable[[Path], Iterable[bytes]]


class DecodeError(Exception):
    """A recording the decoder cannot read, its reason the decoder's."""


def is_recording(path: Path) -> bool:
    """Whether ``path`` is offered as a recording rather than a package."""
    return path.suffix.lower() in RECORDING_SUFFIXES


def format_name(source: str) -> str:
    """A recording's format, as the window names it: by its suffix."""
    suffix = Path(source).suffix.lower()
    return FORMATS.get(suffix, suffix.lstrip(".").upper())


def music_on(project: Project) -> bool:
    return MSU1_MUSIC.id in project.feature_state


# --- Importing ------------------------------------------------------------------


@dataclass(frozen=True)
class Recording:
    """What the decoder says of a recording: its own rate and channels, and
    its length in its own samples."""

    rate: int
    channels: int
    frames: int

    @property
    def seconds(self) -> float:
        return self.frames / self.rate


def recording(path: Path) -> Package:
    """The recording at ``path`` as a package of one file, kept as it
    arrived, titled by its name."""
    return Package(path.name, {path.name: path.read_bytes()}, None, {}, path.stem)


def track_for(
    package: Package,
    id: str,
    name: str,
    setting: int,
    loop: int | None,
    volume: int,
    base: int,
) -> CustomSong:
    """The track ``package``, :func:`recording`'s, arrives as: in the set of
    ``base`` for a setting of its own."""
    return CustomSong(
        id,
        name,
        package.source,
        setting,
        set_for(setting, base),
        loop=loop,
        volume=volume,
    )


def stored_loop(loop: int, rate: int) -> int:
    """A loop point given in the samples of a recording at ``rate``, as the
    sample of the 44.1 kHz decoded audio it is, rounded."""
    return (loop * RATE + rate // 2) // rate


def track_sets(project: Project) -> tuple[int, ...]:
    """The stock settings that start a song (``DATA_01B24B``, as the overlay
    or the source holds it): those a track may replace, and the sets a
    track on a setting of its own may play in."""
    held = project.overlay if (project.overlay / ENTRY_SONGS_FILE).is_file() else None
    starts = entry_songs(held or project.source)
    return tuple(s for s in STOCK_SETTINGS if starts[s])


def track_settings(project: Project) -> tuple[int, ...]:
    """The settings a track may take: one of its own, or a stock one that
    starts a song (:func:`track_sets`)."""
    return (*OWN_SETTINGS, *track_sets(project))


# --- In a build -----------------------------------------------------------------


def project_tracks(project: Project, rom: Path, src_dir: Path) -> tuple[Track, ...]:
    """``project``'s tracks for the ROM at ``rom`` built from ``src_dir``, as
    the build numbers them; none without MSU-1 music, whose build refuses
    them by name. Refused by name as the build refuses them."""
    if not music_on(project):
        return ()
    songs = checked(read_folder(project.music_dir))
    return tracks(
        project.music_dir, [song for song in songs if song.track], rom, src_dir
    )


def stale(found: Sequence[Track]) -> tuple[Track, ...]:
    """The tracks of ``found`` whose file beside the ROM was not made from
    their recording: what is decoded before a build."""
    return tuple(track for track in found if not current(track))


def decode_stale(
    found: Sequence[Track],
    decode: Decode,
    on_progress: Callable[[str], None] | None = None,
) -> None:
    """Bring the files beside the ROM in line with ``found``'s numbering
    (:func:`yi_tools.msu_music.renumber`), so a track renumbered keeps its
    file, then write the file of each of :func:`stale` ``found`` from
    ``decode``'s samples of its recording, saying which;
    :class:`CustomSongError` naming the song and the decoder's reason for a
    recording it cannot read."""
    if found:
        renumber(found[0].rom, found)
    todo = stale(found)
    if todo:
        todo[0].rom.parent.mkdir(parents=True, exist_ok=True)
    for count, track in enumerate(todo, 1):
        song = track.song
        if on_progress:
            on_progress(f"decoding {song.name}: {count} of {len(todo)}")
        try:
            write_pcm(track, decode(track.source))
        except DecodeError as error:
            raise CustomSongError(
                f"{song.filename}: {song.source} cannot be decoded: {error}"
            ) from None


def built_record(found: Sequence[Track]) -> list[dict]:
    """What the build state records of a build's tracks
    (:attr:`yi_tools.build.BuildResult.tracks`): each one's song, number,
    setting and file size."""
    return [
        {
            "id": track.song.id,
            "number": track.number,
            "setting": track.setting,
            "bytes": track.path.stat().st_size,
        }
        for track in found
    ]


def files_missing(project: Project) -> bool:
    """Whether a track file the build on disk recorded is missing beside the
    ROM: a level of its setting would play the chip's song."""
    return any(
        not pcm_path(project.rom, one["number"]).is_file()
        for one in project.build_state.get("tracks", ())
    )


def clock(seconds: float) -> str:
    """A length in seconds as ``3:05.20``."""
    minutes, rest = divmod(seconds, 60)
    return f"{int(minutes)}:{rest:05.2f}"


def length(built: dict) -> float:
    """A built track's length in seconds, from its file's size."""
    return (built["bytes"] - HEADER_BYTES) / FRAME_BYTES / RATE


def track_text(song: CustomSong, built: dict | None) -> str:
    """A track's line in the window's Build column: what it is, then the
    build's file."""
    loop = "plays once" if song.loop is None else f"loops from {song.loop:,}"
    said = f"{format_name(song.source)} recording, {loop}, volume {song.volume}"
    if built is None:
        return f"{said} (not built yet)"
    return f"{said}; {clock(length(built))} long"


def track_line(rom: Path, built: dict) -> str:
    """A track's line on the Audio Memory tab, from what its build recorded."""
    size = built["bytes"]
    return (
        f"{built['id']}: a track, using no audio memory; "
        f"{size:,} {plural(size, 'byte')} in "
        f"{pcm_path(rom, built['number']).name} beside the ROM"
    )


def tracks_listed(project: Project) -> tuple[CustomSong, ...]:
    """The project's readable songs that are tracks."""
    return tuple(
        row.song for row in listed(project) if row.song is not None and row.song.track
    )
