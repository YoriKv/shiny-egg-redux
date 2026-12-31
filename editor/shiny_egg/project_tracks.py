"""A project's tracks: the songs of its music folder whose source is a
recording, which the MSU-1 plays with MSU-1 music on
(:mod:`yi_tools.msu_music`) where a song set's slot names it, for each of the
set's music IDs. One no set plays is not built.

**The recording is kept as it arrived**, in ``music/<id>/`` beside its
``<id>.json``, whatever its format: :func:`recording` makes it a
:class:`~shiny_egg.project_audio.Package` of one file, which Add MSU-1
Track... adds as Add Song... adds an AddmusicK package.

**The ``.pcm`` beside the ROM is the only decoded copy.** Before a build,
the window's decoder (a :data:`Decode`, Qt's, which only ``shiny_egg.ui``
may import) writes each track whose file was not made from its recording
(:func:`stale`) through :func:`yi_tools.msu_music.write_pcm`
(:func:`decode_stale`), once the files of tracks renumbered are renamed.
The build then keeps every file and writes only
the loop points; a build without the decoder writes a recording that is a
44.1 kHz 16-bit stereo WAV and refuses any other by name.

**The loop point is a sample of the 44.1 kHz decoded audio**, whatever the
recording's own rate.

``docs/editor/audio.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.project import Project
from shiny_egg.project_audio import Package, listed_sets, songs_by_id
from yi_tools.custom_songs import (
    CustomSong,
    CustomSongError,
    SongSet,
    checked,
    read_folder,
    read_sets,
    track_slot,
)
from yi_tools.features import MSU1_MUSIC
from yi_tools.msu_music import (
    FRAME_BYTES,
    HEADER_BYTES,
    RATE,
    Track,
    current,
    pcm_path,
    renumber,
    tracks,
    write_pcm,
)
from yi_tools.progress import Progress

#: The recordings Add MSU-1 Track... offers, by suffix: what Qt's decoder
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


def format_name(source: str) -> str:
    """A recording's format, as the window names it: by its suffix."""
    suffix = Path(source).suffix.lower()
    return FORMATS.get(suffix, suffix.lstrip(".").upper())


def music_on(project: Project) -> bool:
    return MSU1_MUSIC.id in project.feature_state


# --- Adding ---------------------------------------------------------------------


@dataclass(frozen=True)
class Recording:
    """What the decoder says of a recording: its own rate, and its length in
    its own samples."""

    rate: int
    frames: int

    @property
    def seconds(self) -> float:
        return self.frames / self.rate


def recording(path: Path) -> Package:
    """The recording at ``path`` as a package of one file, kept as it
    arrived, titled by its name."""
    return Package(path.name, {path.name: path.read_bytes()}, path.stem)


# --- In a build -----------------------------------------------------------------


def project_tracks(project: Project, rom: Path, src_dir: Path) -> tuple[Track, ...]:
    """The tracks ``project``'s song sets play, for the ROM at ``rom`` built
    from ``src_dir``, as the build numbers them; none without MSU-1 music,
    whose build refuses such a set by name. Refused by name as the build
    refuses them."""
    if not music_on(project):
        return ()
    sets = read_sets(project.music_dir)
    songs = checked(read_folder(project.music_dir), sets)
    return tracks(project.music_dir, songs, sets, rom, src_dir)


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
            line = f"Decoding {song.name}: {count} of {len(todo)}"
            on_progress(Progress(line, (count - 1) / len(todo)))
        try:
            write_pcm(track, decode(track.source))
        except DecodeError as error:
            raise CustomSongError(
                f"{song.filename}: {song.source} cannot be decoded: {error}"
            ) from None


def built_record(found: Sequence[Track]) -> list[dict]:
    """What the build state records of a build's tracks
    (:attr:`yi_tools.build.BuildResult.tracks`): each one's song, number and
    file size."""
    return [
        {
            "id": track.song.id,
            "number": track.number,
            "bytes": track.path.stat().st_size,
        }
        for track in found
    ]


def files_missing(project: Project) -> bool:
    """Whether a track file the build on disk recorded is missing beside the
    ROM: a level that plays it would play the chip's song, or none."""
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


def track_text(song: CustomSong, played: bool, built: dict | None) -> str:
    """A track's Status in the window: its format, loop and volume, then its
    length once built. One no song set plays (``played``) is only ready, as
    an AddmusicK song is: a build leaves it out."""
    loop = "plays once" if song.loop is None else f"loops from {song.loop:,}"
    said = f"{format_name(song.source)}, {loop}, volume {song.volume}"
    if not played:
        return f"Ready: {said}."
    if built is None:
        return f"{said}. Not built yet."
    return f"{said}, {clock(length(built))} long."


def track_line(name: str) -> str:
    """A built track's line on the Audio Memory tab."""
    return f"{name}: an MSU-1 track, which uses no audio memory."


def sets_with_track(project: Project) -> tuple[SongSet, ...]:
    """The project's readable song sets that play a track, which only a build
    with MSU-1 music carries."""
    songs = songs_by_id(project)
    return tuple(
        row.group
        for row in listed_sets(project)
        if row.group is not None and track_slot(row.group, songs) is not None
    )
