"""What a project holds of audio: its own songs, and the samples it replaced.

**Songs** are :mod:`yi_tools.custom_songs`' files in ``<project>/music/``,
beside the overlay as the sprites folder is: ``<id>.json`` and the package
``<id>/`` as it arrived, and a folder of shared samples a song may name. There
is no list file. :func:`listed` reads the folder for the Audio window, a file
it cannot read a row with its reason; the build reads it with
:func:`yi_tools.custom_songs.read_folder`, which refuses one by name.

**An import** (:func:`read_package`) compiles an AddmusicK ``.txt`` where it
is, keeping the bytes of every file the compile read: the package is those
files, copied into ``music/<id>/`` at their places (:func:`add`), and the
samples found in the shared folder go to a folder of that name beside the
songs. Nothing else of the folder the ``.txt`` was in comes along. A
``.spc`` is not offered: the build refuses a ``.spc`` song.

**What a song does in a build** (:func:`trial`) is the build's own compile
step, :func:`yi_tools.audio_songs.prepare` and
:func:`~yi_tools.audio_songs.place_songs`, over the cartridge on disk: its
report, its room, its echo, or the refusal the build would give, by name.
Measured against the last build's tables, which a build lays out again for
the songs it carries.

**A replaced sample** is a ``.brr`` written over the stock one's file in the
overlay (``assets/SPC700/Samples/<pack>/NN.brr``), as any asset is, and
reverting it takes the overlay's copy away (:func:`replacement`). A
replacement keeps the stock file's size: the audio banks place their streams
by hand-counted ``incbin`` splits, so a pack that changes size moves every
stream after it off its bank (``docs/plan-audio.md``, step 2). A shorter
sample is padded after its end block, which the DSP never reads; a longer
one is refused by name, as the build refuses an overlay sample of another
size (:func:`check_samples`). The loop start is the pack's directory's, so a
replacement that loops must loop there; a ``.wav`` is encoded not looping.

**The header's music** names each level setting by the project's song on it,
else by the song it starts in the last build (:func:`build_music`, read
again when the ROM changes), and says what Play there hears
(:func:`music_play`): the ``.spc`` the build wrote for a project song, a
track's recording, else the entry song from a cold boot.

**A track** is a song whose source is a recording: :mod:`shiny_egg.project_tracks`
has what is its own. Nothing here compiles or places one.

``docs/editor/audio.md`` is the design. Qt-free.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path, PurePosixPath

from shiny_egg import audio
from shiny_egg.header import MUSIC, fields
from shiny_egg.header_guide import saved_headers
from shiny_egg.project import ASSETS_NAME, Project
from shiny_egg.stages import rom_header_bits
from shiny_egg.wording import DATA_FILE, plural
from yi_tools import audio_songs, brr, mml, wav
from yi_tools.audio import BRR_BLOCK, AudioError
from yi_tools.custom_songs import (
    AS_WRITTEN,
    MML,
    OWN_SETTINGS,
    SUFFIX,
    CustomSong,
    CustomSongError,
    read,
    spelled,
    write,
)
from yi_tools.features import CUSTOM_AUDIO, MSU1_MUSIC

# --- Songs ----------------------------------------------------------------------


@dataclass(frozen=True)
class ProjectSong:
    """One file of the music folder, as listed."""

    path: Path
    #: What it holds; ``None`` for a file that cannot be read.
    song: CustomSong | None
    problem: str | None = None


def listed(project: Project) -> tuple[ProjectSong, ...]:
    """Every ``.json`` of the music folder, by name."""
    folder = project.music_dir
    if not folder.is_dir():
        return ()
    found = []
    for path in sorted(folder.glob(f"*{SUFFIX}")):
        try:
            found.append(ProjectSong(path, read(path)))
        except (CustomSongError, UnicodeDecodeError, OSError) as error:
            found.append(ProjectSong(path, None, str(error)))
    return tuple(found)


def stamps(project: Project) -> dict[str, tuple[int, int]]:
    """Each file under the music folder, by its path in it, with its size
    and modification time: what a build of it is fingerprinted by."""
    folder = project.music_dir
    if not folder.is_dir():
        return {}
    found = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            stat = path.stat()
            found[path.relative_to(folder).as_posix()] = (
                stat.st_size,
                stat.st_mtime_ns,
            )
    return found


def free_setting(songs: Iterable[CustomSong]) -> int | None:
    """The first setting of its own no song takes, ``None`` when both are
    taken."""
    taken = {song.setting for song in songs}
    return next((s for s in OWN_SETTINGS if s not in taken), None)


def save(project: Project, song: CustomSong) -> Path:
    """Write ``song``'s settings file."""
    project.music_dir.mkdir(parents=True, exist_ok=True)
    return write(project.music_dir, song)


def remove(project: Project, song: CustomSong) -> None:
    """Take ``song``'s file and package out of the music folder, and the
    shared samples folder it names when no other song names it."""
    folder = project.music_dir
    (folder / song.filename).unlink()
    shutil.rmtree(folder / song.id, ignore_errors=True)
    if song.samples is not None and not any(
        row.song is not None and row.song.samples == song.samples
        for row in listed(project)
    ):
        shutil.rmtree(folder / song.samples, ignore_errors=True)


def custom_audio(project: Project) -> bool:
    return CUSTOM_AUDIO.id in project.feature_state


def streams_in_file(project: Project) -> bool:
    """Whether ``project``'s next build keeps its songs' streams in the MSU-1
    data file (:func:`yi_tools.audio_songs.in_file`)."""
    return audio_songs.in_file(project.feature_state)


def built_line(id: str, built: dict) -> str:
    """A song's line on Project > Audio's Room tab, from what its build
    recorded (:func:`built_songs`): its audio RAM, then where its stream's
    bytes are."""
    stream = built["stream"]
    where = f"in the {DATA_FILE}" if built.get("in_file") else "in the cartridge"
    return (
        f"{id}: {built['used']:,} of {built['room']:,} bytes in "
        f"{spelled(built['set'])}'s set (sequence {built['sequence']:,}, "
        f"samples {built['samples']:,}); stream: {stream:,} "
        f"{plural(stream, 'byte')} {where}"
    )


# --- Importing ------------------------------------------------------------------


@dataclass(frozen=True)
class Package:
    """An AddmusicK package as it arrived: the files its compile read, by
    their place in the package, and those found in the shared folder, by
    name."""

    source: str
    files: dict[str, bytes]
    #: The shared folder's name and the files read from it.
    library: str | None
    shared: dict[str, bytes]
    title: str


_ID_CHARS = re.compile(r"[^A-Za-z0-9_-]+")


def read_package(path: Path, library: Path | None = None) -> Package:
    """The package of the ``.txt`` at ``path``: the files a compile of it
    reads, from its folder and from the shared samples folder ``library``.
    Refused by name for a file that is not a ``.txt``, MML that does not
    compile, and a sample named outside the package's folder."""
    if path.suffix.lower() != MML:
        raise CustomSongError(f"{path.name} is not an AddmusicK {MML} song")
    package = path.parent.resolve()
    files: dict[str, bytes] = {path.name: path.read_bytes()}
    shared: dict[str, bytes] = {}

    def read_file(relative: str) -> bytes | None:
        own = (package / relative).resolve()
        if own.is_file():
            if not own.is_relative_to(package):
                raise CustomSongError(
                    f"{path.name} names {relative}, outside its own folder"
                )
            data = own.read_bytes()
            files[own.relative_to(package).as_posix()] = data
            return data
        if library is not None:
            found = library / PurePosixPath(relative).name
            if found.is_file():
                shared[found.name] = found.read_bytes()
                return shared[found.name]
        return None

    text = files[path.name].decode("utf-8", errors="replace")
    try:
        compiled = mml.compile_mml(text, read_file, path.name, audio_songs.TARGET)
    except mml.MmlError as error:
        raise CustomSongError(f"{path.name}: {error}") from None
    return Package(
        path.name,
        files,
        library.name if shared and library is not None else None,
        shared,
        compiled.meta.title.strip() or path.stem,
    )


def new_id(project: Project, package: Package) -> str:
    """An id for ``package`` no song of the project has: its file's stem,
    letters, digits, ``-`` and ``_``."""
    stem = _ID_CHARS.sub("-", Path(package.source).stem).strip("-_") or "song"
    taken = {path.stem for path in project.music_dir.glob(f"*{SUFFIX}")} | {
        path.name for path in project.music_dir.glob("*") if path.is_dir()
    }
    found, n = stem, 2
    while found in taken:
        found, n = f"{stem}-{n}", n + 1
    return found


def song_for(package: Package, id: str, setting: int, base: int = 0x00) -> CustomSong:
    """The settings ``package`` arrives with: its title, ``setting``, in the
    set of ``base`` for a setting of its own, echo as written."""
    return CustomSong(
        id,
        package.title,
        package.source,
        setting,
        base if setting in OWN_SETTINGS else setting,
        AS_WRITTEN,
        package.library,
    )


def stage(folder: Path, package: Package, song: CustomSong) -> None:
    """Write ``package`` and ``song``'s file into the music folder
    ``folder``: the package's files under ``<id>/``, the shared ones in
    their folder, a file already there kept."""
    for relative, data in package.files.items():
        target = folder / song.id / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    if song.samples is not None:
        for name, data in package.shared.items():
            target = folder / song.samples / name
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
    folder.mkdir(parents=True, exist_ok=True)
    write(folder, song)


def add(project: Project, package: Package, song: CustomSong) -> None:
    """Bring ``package`` into the project as ``song``; refused by name when
    its id or its setting is taken."""
    taken = [row.song for row in listed(project) if row.song is not None]
    if (project.music_dir / song.filename).exists() or (
        project.music_dir / song.id
    ).exists():
        raise CustomSongError(f"the project has a song {song.id} already")
    for other in taken:
        if other.setting == song.setting:
            raise CustomSongError(
                f"{other.filename} plays for setting {spelled(song.setting)} "
                "already: a setting has one song"
            )
    stage(project.music_dir, package, song)


# --- In a build -----------------------------------------------------------------


@dataclass(frozen=True)
class Trial:
    """A song compiled and placed as the build would, over the cartridge on
    disk: :attr:`placed` has its report and layout; or why it would be
    refused."""

    song: CustomSong
    placed: audio_songs.Placed | None = None
    refused: str | None = None
    #: What the compile said, kept when the placing refused.
    compiled: tuple[str, ...] = ()
    #: Whether it was placed or refused; ``False`` for a song only compiled,
    #: as the cartridge on disk has no custom audio to place it in.
    measured: bool = True


def trial(folder: Path, song: CustomSong, built, in_file: bool = False) -> Trial:
    """``song`` of the music folder ``folder`` compiled and placed in the
    built cartridge ``built`` (:class:`shiny_egg.audio.Built`), as a build
    with custom-audio does, its stream reported in the MSU-1 data file when
    ``in_file`` (:func:`streams_in_file`); a cartridge without it compiles
    and places nothing."""
    try:
        (prepared,) = audio_songs.prepare(folder, (song,))
    except CustomSongError as error:
        return Trial(song, refused=str(error))
    if built is None or not built.custom:
        return Trial(song, compiled=prepared.report, measured=False)
    try:
        audio_songs.check_sets(built.tables, (prepared,))
        (placed,) = audio_songs.place_songs(
            built.tables, built.entry_songs, (prepared,), in_file
        )
    except CustomSongError as error:
        return Trial(song, refused=str(error), compiled=prepared.report)
    return Trial(song, placed, compiled=prepared.report)


# --- Samples ----------------------------------------------------------------------

#: The sample files, relative to the overlay, and the sound sources that
#: name each pack's, relative to it too.
SAMPLES_DIR = PurePosixPath(ASSETS_NAME, "SPC700", "Samples")
SOUND_SOURCES = PurePosixPath("YI", "SPC700")
_INCBIN = re.compile(r'^(\w+):\s*\n\s*incbin "Samples/(\w+)/(\w+\.brr)"', re.M)
_ENTRY = re.compile(r"dw\s+(\w+)\s*:\s*dw\s+(\w+)\+\$([0-9A-Fa-f]+)")


class SampleError(ValueError):
    """A sample that cannot replace a stock one, said in a sentence that
    names it."""


@dataclass(frozen=True)
class SampleFile:
    """One stock sample's file and what its pack says of it."""

    pack: str
    name: str
    #: Its loop start in its pack's directory, as a byte offset.
    loop: int

    @property
    def relative(self) -> Path:
        """Its path relative to the overlay."""
        return Path(SAMPLES_DIR / self.pack / self.name)

    @property
    def title(self) -> str:
        return f"{self.pack}/{self.name}"


def sample_files(
    names: Callable[[Path], list[str]], read_file: Callable[[Path], bytes]
) -> tuple[SampleFile, ...]:
    """Every sample a sound source places, by pack and file: ``names`` lists
    a folder relative to the overlay, ``read_file`` reads a file there."""
    found = []
    for source in names(Path(SOUND_SOURCES)):
        if not source.endswith(".asm"):
            continue
        text = read_file(Path(SOUND_SOURCES) / source).decode("latin-1")
        loops = {
            label: int(offset, 16)
            for label, again, offset in _ENTRY.findall(text)
            if label == again
        }
        for label, pack, name in _INCBIN.findall(text):
            if label in loops:
                found.append(SampleFile(pack, name, loops[label]))
    return tuple(sorted(set(found), key=lambda one: (one.pack, one.name)))


def read_sample(given: Path) -> brr.Sample:
    """A ``.brr`` as it is, in the raw form or AddmusicK's (told by its
    length), or a ``.wav`` encoded not looping; refused by name for another
    kind of file or one that cannot be read."""
    suffix = given.suffix.lower()
    try:
        if suffix == ".wav":
            return brr.encode(wav.read(given).pcm)
        if suffix == ".brr":
            data = given.read_bytes()
            return brr.parse(
                data, addmusick=len(data) % BRR_BLOCK == brr.ADDMUSICK_HEADER
            )
    except (brr.BrrError, wav.WavError) as error:
        raise SampleError(f"{given.name}: {error}") from None
    raise SampleError(f"{given.name} is neither a .brr nor a .wav")


def replacement(stock: bytes, file: SampleFile, given: brr.Sample, name: str) -> bytes:
    """``given``, the sample ``name`` read, as the file that replaces
    ``file``'s ``stock`` bytes: padded to their size after its end block.
    Refused by name when it is longer, or loops anywhere but where the pack's
    directory says."""
    if len(given.data) > len(stock):
        raise SampleError(
            f"{name} is {len(given.data):,} bytes, past the {len(stock):,} of "
            f"{file.title}: a replaced sample keeps its pack's size until the "
            "audio banks follow their labels"
        )
    if given.loops:
        if given.loop is not None and given.loop != file.loop:
            raise SampleError(
                f"{name} loops from byte {given.loop:,}; {file.title}'s pack loops "
                f"it from byte {file.loop:,}"
            )
        try:
            brr.check_loop(file.loop, len(given.data))
        except brr.BrrError:
            blocks = len(given.data) // BRR_BLOCK
            raise SampleError(
                f"{name} loops, and {file.title}'s pack loops it from byte "
                f"{file.loop:,}, which is not one of its {blocks} blocks"
            ) from None
    return given.data + bytes(len(stock) - len(given.data))


def check_samples(project: Project) -> None:
    """Refuse, by name, an overlay sample whose size is not its stock
    file's: the build would place the streams after it wrong."""
    overlay = project.overlay / SAMPLES_DIR
    if not overlay.is_dir():
        return
    wrong = []
    for path in sorted(overlay.rglob("*.brr")):
        relative = Path(path.relative_to(project.overlay))
        try:
            stock = len(project.stock(relative))
        except FileNotFoundError:
            wrong.append(f"{relative.as_posix()} (no stock sample)")
            continue
        if path.stat().st_size != stock:
            wrong.append(
                f"{relative.as_posix()} ({path.stat().st_size:,} bytes, not {stock:,})"
            )
    if wrong:
        raise SampleError(
            f"{project.name}'s overlay holds samples a build cannot place: "
            f"{', '.join(wrong)}; a replaced sample keeps its stock file's size"
        )


# --- The header's music ----------------------------------------------------------

#: A setting that starts no song, as the header names it, and its note.
NO_SONG = "No song"
STARTS_NO_SONG = (
    "Starts no song: the level is silent until the game's code asks for one."
)
#: Why a setting cannot be played before the project is built.
UNBUILT = "Build the project to hear its music."


@dataclass(frozen=True)
class MusicChoice:
    """What a music setting plays in the project: a song's name or the
    stock one's, and whether a level may be given it."""

    name: str | None
    available: bool = True
    detail: str = ""
    #: The project's song on the setting; ``None`` for none.
    song: CustomSong | None = None


def music_choices(project: Project) -> dict[int, MusicChoice]:
    """The settings the project's songs change: a song's on its setting,
    and, under custom audio, a setting of its own no song takes, which plays
    the title's set over what a level keeps."""
    songs = [row.song for row in listed(project) if row.song is not None]
    found = {song.setting: _choice(project, song) for song in songs}
    if custom_audio(project):
        for setting in OWN_SETTINGS:
            found.setdefault(
                setting,
                MusicChoice(
                    None,
                    available=False,
                    detail=f"Under custom audio, {spelled(setting)} plays only a "
                    "project song: none is on it.",
                ),
            )
    return found


def _choice(project: Project, song: CustomSong) -> MusicChoice:
    """The project's ``song`` on its setting: a song, or a track."""
    feature, named = (
        (MSU1_MUSIC, MSU1_MUSIC.name) if song.track else (CUSTOM_AUDIO, "custom audio")
    )
    built = feature.id in project.feature_state
    return MusicChoice(
        f"{song.name} (project {'track' if song.track else 'song'})",
        detail=f"music/{song.filename}"
        + ("" if built else f": built only with {named} on"),
        song=song,
    )


@dataclass(frozen=True)
class LevelMusic:
    """A build's audio and each level setting's entry song in it
    (:func:`shiny_egg.audio.entry_songs`)."""

    built: audio.Built
    entries: dict[int, audio.EntrySong | None]

    def image(self, setting: int) -> bytes:
        """A ``.spc`` of ``setting``'s entry song, over the audio RAM its
        level's route leaves."""
        entry = self.entries[setting]
        return audio.song_image(
            self.built.tables, audio.level_route(setting), entry.id, entry.name
        )


def build_stamp(project: Project) -> tuple[int, int] | None:
    """The built ROM's size and modification time, what :func:`build_music`
    is read again by; ``None`` while the project is not built."""
    if not project.built:
        return None
    stat = project.rom.stat()
    return stat.st_size, stat.st_mtime_ns


def build_music(project: Project) -> LevelMusic | None:
    """``project``'s :class:`LevelMusic`, read again only when its build
    changed; ``None`` while it is not built. Raises
    :class:`~yi_tools.audio.AudioError` or ``OSError`` for a build whose
    audio cannot be read."""
    stamp = build_stamp(project)
    return None if stamp is None else _build_music(project.rom, stamp)


@lru_cache(maxsize=2)
def _build_music(rom: Path, stamp: tuple[int, int]) -> LevelMusic:
    built = audio.read(rom)
    return LevelMusic(built, audio.entry_songs(built))


def music_name(entry: audio.EntrySong | None, choice: MusicChoice | None) -> str:
    """A level setting's name: the project's song on it, else the song it
    starts (``entry``)."""
    if choice is not None:
        return choice.name or f"{NO_SONG} (unavailable)"
    return NO_SONG if entry is None else entry.name


def music_detail(entry: audio.EntrySong | None, choice: MusicChoice | None) -> str:
    """The note under the header's combo for a setting held."""
    if choice is not None:
        return choice.detail
    return STARTS_NO_SONG if entry is None else ""


def music_names(project: Project) -> dict[int, str]:
    """Each level setting's name, as the header's combo reads it; empty
    while the project is not built."""
    music = build_music(project)
    if music is None:
        return {}
    choices = music_choices(project)
    return {
        setting: music_name(entry, choices.get(setting))
        for setting, entry in music.entries.items()
    }


@dataclass(frozen=True)
class Playable:
    """A setting's music to hear: its title and its ``.spc``, made on
    asking; or a track's recording."""

    title: str
    image: Callable[[], bytes] | None = None
    recording: Path | None = None


def music_play(
    project: Project,
    setting: int,
    music: LevelMusic | None,
    choice: MusicChoice | None,
) -> Playable | str:
    """What a level of ``setting`` plays, to hear, or why it cannot be heard:
    the project's song on it as its last build placed it (the ``.spc`` the
    build wrote), a track's recording as it arrived, else the setting's
    entry song in the build ``music``, ``None`` while the project is not
    built."""
    if choice is not None and choice.song is not None:
        song = choice.song
        if song.track:
            return Playable(
                song.name, recording=project.music_dir / song.id / song.source
            )
        spc = audio.song_spc(project.rom, song.id)
        if not custom_audio(project):
            return (
                f"{song.name} is built only with {CUSTOM_AUDIO.name} on: switch "
                "it on and build the project to hear it."
            )
        if not project.built or not spc.is_file():
            return f"{song.name} is not built yet: build the project to hear it."
        return Playable(song.name, spc.read_bytes)
    if choice is not None:
        return choice.detail
    if music is None:
        return UNBUILT
    entry = music.entries[setting]
    if entry is None:
        return f"{spelled(setting)} starts no song."
    return Playable(entry.name, lambda: music.image(setting))


def digest(files: dict[str, tuple[int, int]]) -> str:
    """:func:`stamps` as one line each, hashed: what a fingerprint folds in."""
    folded = hashlib.sha256()
    for name, (size, mtime) in sorted(files.items()):
        folded.update(f"music/{name}:{size}:{mtime}\n".encode())
    return folded.hexdigest()


# --- The window's reading ---------------------------------------------------------


@dataclass(frozen=True)
class Reading:
    """What Project > Audio shows of a project, read off the UI thread."""

    #: The built cartridge's audio; ``None`` with :attr:`unread` saying why.
    map: audio.AudioMap | None
    unread: str | None
    songs: tuple[ProjectSong, ...]
    #: Each readable song as the build would take it, by id.
    trials: dict[str, Trial]
    #: What the build on disk made of each song, by id.
    built: dict[str, dict]
    samples: tuple[SampleFile, ...]
    custom: bool
    #: What the build on disk made of each track, by id (:func:`built_tracks`).
    tracks: dict[str, dict] = field(default_factory=dict)


def built_songs(project: Project) -> dict[str, dict]:
    """What the build on disk made of each song, by id, as its state
    records it (``shiny_egg.build._songs_built``)."""
    return dict(project.build_state.get("songs", {}))


def built_tracks(project: Project) -> dict[str, dict]:
    """What the build on disk made of each track, by song id, as its state
    records it (:func:`shiny_egg.project_tracks.built_record`)."""
    return {one["id"]: one for one in project.build_state.get("tracks", ())}


def level_music(project: Project) -> dict[int, int]:
    """Each level's music setting, as its saved header has it; none before
    a build gives the header's layout."""
    bits = rom_header_bits(project)
    if bits is None:
        return {}
    return {
        level: fields(header, bits)[MUSIC]
        for level, header in saved_headers(project).items()
    }


def reading(project: Project, read_file: Callable[[Path], bytes]) -> Reading:
    """Everything the window shows of ``project``, its overlay files read
    by ``read_file`` as Save would leave them."""
    songs = listed(project)
    built_map, unread = None, None
    if not project.built:
        unread = "The project is not built: build it to read its audio."
    else:
        try:
            built_map = audio.gather(project.rom, read_file, level_music(project))
        except (AudioError, OSError, KeyError) as error:
            unread = f"The built cartridge's audio cannot be read: {error}"
    built = built_map.built if built_map is not None else None
    trials = {
        row.song.id: trial(project.music_dir, row.song, built, streams_in_file(project))
        for row in songs
        if row.song is not None and not row.song.track
    }
    return Reading(
        built_map,
        unread,
        songs,
        trials,
        built_songs(project),
        sample_files(project.names, read_file),
        custom_audio(project),
        built_tracks(project),
    )
