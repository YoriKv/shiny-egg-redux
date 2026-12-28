"""What a project holds of audio: its own songs, and the samples it replaced.

**Songs** are :mod:`yi_tools.custom_songs`' files in ``<project>/music/``,
beside the overlay as the sprites folder is: ``<id>.json`` and the package
``<id>/`` as it arrived, with every sample the song plays. There is no list
file. :func:`listed` reads the folder for the Audio window, a file it cannot
read a row with its reason; the build reads it with
:func:`yi_tools.custom_songs.read_folder`, which refuses one by name.

**Adding a song** (:func:`read_package`) compiles an AddmusicK ``.txt`` where
it is, keeping the bytes of every file the compile read: the package is those
files, copied into ``music/<id>/`` at their places (:func:`add`). Nothing else
of the folder the ``.txt`` was in comes along. A sample nobody found does not
stop it: the song is added without it, and :func:`take_samples` copies it
into the song's own folder from one that has it. No song reads another's
folder. A ``.spc`` is not offered: the build refuses a ``.spc`` song.

**A song set** is :mod:`yi_tools.custom_songs`' ``<id>.set.json`` beside
the songs: added songs in one sound set, each filling a slot of its template,
with the settings that fit them into audio memory. It is the only way an
added song plays. :func:`listed_sets` reads them for the window;
:mod:`shiny_egg.project_sets` has the rest of what the window does with
them.

**What plays for a music ID** is each song set's ``settings``:
:func:`repointed` moves a music ID from one, or from its stock song, to
another, as the Music IDs tab does. Whether a music ID locks the pause menu's
items is its own, whatever plays there: :mod:`yi_tools.item_locks`' file beside
the sets, which :func:`set_item_lock` changes.

**What a song set does in a build** (:func:`set_trial`) is the build's own
compile step, :func:`yi_tools.audio_songs.compile_song`,
:func:`~yi_tools.audio_songs.prepared_set` and
:func:`~yi_tools.audio_songs.place_songs`, over the cartridge on disk: its
report, its room, its echo, or the refusal the build would give, by name.
A build sizes its instrument and sample tables for the song sets it carries,
so a set is placed in the tables a build of the project as it is now would
have, that set as it is tried (:class:`Placing`), worked out from the last
build's. **A song by itself** (:func:`trial`) is compiled, and placed to be
heard over the engine alone (:func:`~yi_tools.audio_songs.place_alone`), in
tables sized for it, which says nothing of how it fits in a song set.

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

**The header's music** names each level setting by the project's song set on
it, else by the song it starts in the last build (:func:`build_music`, read
again when the ROM changes), and says what Play there hears
(:func:`music_play`): the recording of a track the setting starts, else the
song it starts in the last build, from a cold boot.

**A track** is a song whose source is a recording: :mod:`shiny_egg.project_tracks`
has what is its own. Nothing here compiles or places one: a set's trial leaves
it out, and a set of a track alone is only checked (:func:`check_track`).

``docs/editor/audio.md`` is the design. Qt-free.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum, auto
from functools import lru_cache
from pathlib import Path, PurePosixPath

from shiny_egg import audio
from shiny_egg.header import MUSIC, fields
from shiny_egg.header_guide import saved_headers
from shiny_egg.level_settings import LevelSettingsError, every_loaded_music
from shiny_egg.project import ASSETS_NAME, Project
from shiny_egg.stages import rom_header_bits
from shiny_egg.wording import and_list
from shiny_egg.workspace import saved
from yi_tools import audio_songs, brr, mml, msu_music, wav
from yi_tools.audio import BRR_BLOCK, AudioError, Tables, echo_size
from yi_tools.audio_give_up import NotGivenUp, given_up
from yi_tools.audio_layout import Fit, Layout, free_runs, song_bytes
from yi_tools.audio_plan import Need, PlanError, Planner, largest
from yi_tools.build import AUDIO_PLANNED_DIR
from yi_tools.custom_songs import (
    MML,
    OWN_SETTINGS,
    SET_SUFFIX,
    SETTINGS,
    STOCK_SETTINGS,
    SUFFIX,
    TEMPLATES,
    TITLE,
    CustomSong,
    CustomSongError,
    SongSet,
    checked,
    is_song_file,
    only_track,
    parse_set,
    read,
    read_set,
    set_text,
    spelled,
    track_slot,
    write,
)
from yi_tools.features import CUSTOM_AUDIO, MSU1_MUSIC
from yi_tools.item_locks import lock_of, read_locks, write_locks
from yi_tools.mml import smw

# --- Songs ----------------------------------------------------------------------

#: What the window calls a track.
TRACK_TYPE = "MSU-1 track"


@dataclass(frozen=True)
class ProjectSong:
    """One file of the music folder, as listed."""

    path: Path
    #: What it holds; ``None`` for a file that cannot be read.
    song: CustomSong | None
    problem: str | None = None


def listed(project: Project) -> tuple[ProjectSong, ...]:
    """Every ``.json`` of the music folder, by name."""
    found = []
    for path in sorted(project.music_dir.glob(f"*{SUFFIX}")):
        if not is_song_file(path):
            # A song set's file: listed_sets'.
            continue
        try:
            found.append(ProjectSong(path, read(path)))
        except (CustomSongError, OSError) as error:
            found.append(ProjectSong(path, None, str(error)))
    return tuple(found)


def songs_by_id(project: Project) -> dict[str, CustomSong]:
    """The project's readable songs, by id."""
    return {row.song.id: row.song for row in listed(project) if row.song is not None}


@dataclass(frozen=True)
class ProjectSet:
    """One song set's file of the music folder, as listed."""

    path: Path
    #: What it holds; ``None`` for a file that cannot be read.
    group: SongSet | None
    problem: str | None = None


def listed_sets(project: Project) -> tuple[ProjectSet, ...]:
    """Every ``.set.json`` of the music folder, by name."""
    found = []
    for path in sorted(project.music_dir.glob(f"*{SET_SUFFIX}")):
        try:
            found.append(ProjectSet(path, read_set(path)))
        except (CustomSongError, OSError) as error:
            found.append(ProjectSet(path, None, str(error)))
    return tuple(found)


def stamps(project: Project) -> dict[str, tuple[int, int]]:
    """Each file under the music folder, by its path in it, with its size
    and modification time: what a build of it is fingerprinted by."""
    folder = project.music_dir
    found = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            stat = path.stat()
            found[path.relative_to(folder).as_posix()] = (
                stat.st_size,
                stat.st_mtime_ns,
            )
    return found


def save(project: Project, song: CustomSong) -> Path:
    """Write ``song``'s settings file."""
    project.music_dir.mkdir(parents=True, exist_ok=True)
    return write(project.music_dir, song)


def remove(project: Project, song: CustomSong) -> None:
    """Take ``song``'s package and file out of the music folder. ``OSError``
    for a package that cannot be deleted whole: the song stays listed, to
    remove again."""
    folder = project.music_dir
    package = folder / song.id
    if package.exists():
        shutil.rmtree(package)
    (folder / song.filename).unlink()


def custom_audio(project: Project) -> bool:
    return CUSTOM_AUDIO.id in project.feature_state


def streams_in_file(project: Project) -> bool:
    """Whether ``project``'s next build keeps its song sets' streams in the
    MSU-1 data file (:func:`yi_tools.audio_songs.in_file`)."""
    return audio_songs.in_file(project.feature_state)


def music_rom_line(reading: Reading, set_names: Mapping[str, str]) -> str | None:
    """The Audio Memory tab's line on the cartridge's room for the
    project's music, from what its build recorded (:attr:`Reading.music_rom`):
    the bytes of bank ``$50``'s tail the song sets take, of those
    free for them, the tables alone with the streams in the MSU-1 data file;
    a song set on the Title template, named by ``set_names``, frees the
    stock title screen's songs' bytes. ``None`` for a build without song
    sets."""
    if reading.music_rom is None:
        return None
    used, free = reading.music_rom
    title = next(
        (
            set_names.get(id, id)
            for id, one in reading.built_sets.items()
            if one["template"] == TITLE
        ),
        None,
    )
    if any(one["in_file"] for one in reading.built_sets.values()):
        text = (
            "ROM for music: the songs are in the MSU-1 data file, which holds up "
            f"to 8 MB; the tables that play them take {used:,} of the {free:,} "
            "bytes the cartridge has free for music."
        )
    else:
        text = (
            f"ROM for music: the project's songs take {used:,} of the {free:,} "
            f"bytes the cartridge has free for them, {free - used:,} left."
        )
    if title is not None:
        text += (
            f" The song set {title} replaces the title screen's stock songs, "
            "which frees their bytes for this music."
        )
    return text


def repointed(
    sets: Sequence[SongSet], setting: int, chosen: str | None
) -> tuple[SongSet, ...]:
    """The song sets of ``sets`` that change when music ID ``setting`` plays
    the one with the id ``chosen``, or its stock song for ``None``: the one
    that played it no longer does, and ``chosen`` does."""
    changed = []
    for one in sets:
        held = setting in one.settings
        if one.id == chosen and not held:
            settings = tuple(sorted((*one.settings, setting)))
        elif one.id != chosen and held:
            settings = tuple(s for s in one.settings if s != setting)
        else:
            continue
        changed.append(replace(one, settings=settings))
    return tuple(changed)


def set_item_lock(project: Project, setting: int, lock: str) -> bool:
    """Write ``lock``, one of :data:`yi_tools.item_locks.FLAGS`, as music ID
    ``setting``'s for the pause menu's items; whether that changed it."""
    locks = read_locks(project.music_dir)
    if lock_of(locks, setting) == lock:
        return False
    write_locks(project.music_dir, {**locks, setting: lock})
    return True


# --- Adding ---------------------------------------------------------------------


@dataclass(frozen=True)
class Package:
    """An AddmusicK package as it arrived: the files its compile read, by
    their place in the package."""

    source: str
    files: dict[str, bytes]
    title: str
    #: The samples its own folder lacks that the folder of samples given
    #: has, by the place in the song's folder where the compiler finds each.
    taken: dict[str, bytes] = field(default_factory=dict)
    #: The samples the song names that neither folder has, by name.
    missing: tuple[str, ...] = ()


_ID_CHARS = re.compile(r"[^A-Za-z0-9_-]+")
#: What the compile of :func:`read_package` reads for a sample nobody has:
#: AddmusicK's two-byte loop start and one silent block that ends it.
_NO_SAMPLE = bytes((0, 0, 0x01)) + bytes(BRR_BLOCK - 1)
#: And for a sample bank nobody has: every slot that same silent block, right
#: after the slots, at $8100.
_NO_BANK = (
    bytes(brr.BANK_HEADER) + bytes((0x00, 0x81) * 2) * brr.BANK_SLOTS + b"\x01"
).ljust(brr.BANK_SIZE, b"\0")


def read_package(path: Path, samples: Path | None = None) -> Package:
    """The package of the ``.txt`` at ``path``: the files a compile of it
    reads from its folder, and the samples that folder lacks, taken by file
    name from the folder ``samples``; one that lacks it too is among the
    package's missing ones. Refused by name for a file that is not a
    ``.txt``, MML that does not compile, and a sample named outside the
    package's folder."""
    if path.suffix.lower() != MML:
        raise CustomSongError(f"{path.name} is not an AddmusicK song ({MML})")
    package = path.parent.resolve()
    files: dict[str, bytes] = {path.name: path.read_bytes()}
    taken: dict[str, bytes] = {}
    missing: dict[str, None] = {}
    tried: set[str] = set()

    def outside(relative: str) -> bool:
        return not (package / relative).resolve().is_relative_to(package)

    def refusal(relative: str) -> CustomSongError:
        return CustomSongError(
            f"{path.name} uses {relative}, which is outside its folder: "
            "copy it into the song's folder"
        )

    def read_file(relative: str) -> bytes | None:
        own = (package / relative).resolve()
        if own.is_file():
            if outside(relative):
                raise refusal(relative)
            data = own.read_bytes()
            files[own.relative_to(package).as_posix()] = data
            return data
        tried.add(relative)
        # Under samples/ is the last place the compiler tries.
        if not relative.startswith("samples/"):
            return None
        name = PurePosixPath(relative).name
        if samples is not None and (samples / name).is_file():
            # As the song names it, where that is a place the compiler tries
            # inside the song's folder.
            place = relative.removeprefix("samples/")
            if place not in tried or outside(place):
                place = relative
            if outside(place):
                raise refusal(place)
            taken[place] = (samples / name).read_bytes()
            return taken[place]
        missing[name] = None
        return _NO_BANK if name.endswith(brr.BANK_SUFFIX) else _NO_SAMPLE

    text = files[path.name].decode("utf-8", errors="replace")
    try:
        compiled = mml.compile_mml(text, read_file, path.name, audio_songs.TARGET)
    except mml.MmlError as error:
        raise CustomSongError(f"{path.name}: {error}") from None
    return Package(
        path.name,
        files,
        compiled.meta.title.strip() or path.stem,
        taken,
        tuple(missing),
    )


def free_id(text: str, fallback: str, taken: Iterable[str]) -> str:
    """``text`` as an id, in letters, digits, ``-`` and ``_``, ``fallback``
    where it has none of them; numbered where ``taken`` holds it in any case,
    as file names may ignore it."""
    stem = _ID_CHARS.sub("-", text).strip("-_") or fallback
    held = {one.casefold() for one in taken}
    found, n = stem, 2
    while found.casefold() in held:
        found, n = f"{stem}-{n}", n + 1
    return found


def new_id(project: Project, package: Package) -> str:
    """An id for ``package`` no song of the project has, made of its file's
    stem."""
    taken = {path.stem for path in project.music_dir.glob(f"*{SUFFIX}")} | {
        path.name for path in project.music_dir.glob("*") if path.is_dir()
    }
    return free_id(Path(package.source).stem, "song", taken)


def song_for(package: Package, id: str) -> CustomSong:
    """The song ``package`` arrives as, named by its title."""
    return CustomSong(id, package.title, package.source)


def stage(folder: Path, package: Package, song: CustomSong) -> None:
    """Write ``package`` and ``song``'s file into the music folder
    ``folder``: the package's files and the samples taken for it under
    ``<id>/``."""
    for relative, data in package.files.items():
        target = folder / song.id / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    keep_samples(folder, song, package)
    folder.mkdir(parents=True, exist_ok=True)
    write(folder, song)


def keep_samples(folder: Path, song: CustomSong, package: Package) -> None:
    """Write the samples taken for ``package``, ``song``'s, into its own
    folder in the music folder ``folder``, a file already there kept."""
    for place, data in package.taken.items():
        target = folder / song.id / place
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


def add(project: Project, package: Package, song: CustomSong) -> None:
    """Bring ``package`` into the project as ``song``, whose id is
    :func:`new_id`'s."""
    stage(project.music_dir, package, song)


def take_samples(project: Project, song: CustomSong, folder: Path) -> None:
    """Copy the samples ``song`` names and its own folder lacks from
    ``folder`` into its own. Refused by name when ``folder`` holds none of
    them."""
    package = read_package(project.music_dir / song.id / song.source, folder)
    if not package.taken:
        raise CustomSongError(
            f"{folder.name} has none of the samples {song.name} needs: "
            f"{', '.join(package.missing)}"
        )
    keep_samples(project.music_dir, song, package)


# --- SMW's samples ---------------------------------------------------------------

#: How many samples the "Super Mario World Samples" pack holds that an
#: AddmusicK song may play (:data:`yi_tools.mml.smw.SAMPLE_FILES`).
SMW_SAMPLES = len(smw.SAMPLE_FILES)


def smw_samples_found(folder: Path) -> int:
    """How many of SMW's samples ``folder`` holds, by their pack names."""
    return sum((folder / name).is_file() for name in smw.SAMPLE_FILES.values())


def lacks_smw_sample(missing: Sequence[str]) -> bool:
    """Whether SMW's pack has one of the samples ``missing``."""
    return any(name in smw.SAMPLE_FILES.values() for name in missing)


def add_smw_samples(project: Project, smw: Path) -> tuple[CustomSong, ...]:
    """Give each AddmusicK song of ``project`` that lacks samples the SMW
    samples folder ``smw`` holds copies of them in its own folder
    (:func:`read_package`). A song that does not compile even so is left
    alone. The songs given samples."""
    given = []
    for row in listed(project):
        song = row.song
        if song is None or song.track:
            continue
        try:
            package = read_package(project.music_dir / song.id / song.source, smw)
        except (CustomSongError, OSError):
            continue
        if package.taken:
            keep_samples(project.music_dir, song, package)
            given.append(song)
    return tuple(given)


# --- In a build -----------------------------------------------------------------


class Unmeasured(Enum):
    """Why a song or song set was only compiled: there is no built audio
    with custom audio to place it in."""

    #: The project is not built, or built without custom audio.
    NO_CUSTOM_AUDIO = auto()
    #: The project is built and its audio cannot be read.
    UNREADABLE = auto()


def _unmeasured(built: audio.Built | None, unreadable: bool) -> Unmeasured | None:
    """Why nothing can be placed in ``built``; ``None`` where it can."""
    if built is not None and built.custom:
        return None
    return Unmeasured.UNREADABLE if unreadable else Unmeasured.NO_CUSTOM_AUDIO


@dataclass(frozen=True)
class Placing(audio.Built):
    """The built audio a project's songs and song sets are placed over
    (:func:`placed_over`), and what gives its tables as a build of other
    sets lays them out."""

    #: ``None`` in a build without custom audio.
    planner: Planner | None = None
    #: What each saved song set a build would take needs of the tables, by id
    #: (:func:`set_need`).
    needs: Mapping[str, Need] = field(default_factory=dict)

    @classmethod
    def over(cls, built: audio.Built) -> Placing:
        """``built`` to place over. Raises :class:`~yi_tools.audio.AudioError`
        for a custom-audio build whose layout cannot be read back: one of
        another version of the editor, or one with song sets that no build
        state records, as a failed build leaves it."""
        try:
            planner = Planner(built.tables) if built.custom else None
        except (AudioError, PlanError) as error:
            raise AudioError(str(error)) from error
        except ValueError as error:
            # A row or block that does not hold what layout_of unpacks.
            raise AudioError("its audio layout cannot be worked out") from error
        return cls(built.tables, built.entry_songs, planner)

    def set_tables(self, prepared: audio_songs.PreparedSet) -> Tables:
        """The tables a build of the saved sets has with ``prepared`` as it
        is here in place of its saved self; refused by name, as the build
        refuses it, for a set no build lays out."""
        needs = {**self.needs, prepared.group.id: self.need(prepared)}
        return self.planner.tables_for(largest(needs.values()))

    def need(self, prepared: audio_songs.PreparedSet) -> Need:
        """What ``prepared`` needs of the tables; refused by name for a set
        no build lays out (:func:`yi_tools.audio_songs.check_sets`)."""
        audio_songs.check_sets(self.tables, (prepared,))
        return audio_songs.need(self.tables, self.planner, (prepared,))

    def alone_tables(self, prepared: audio_songs.Prepared) -> Tables:
        """The tables sized for ``prepared`` heard alone."""
        return self.planner.tables_for(
            audio_songs.alone_need(self.tables, self.planner, prepared)
        )


@dataclass(frozen=True)
class SongTrial:
    """An AddmusicK song by itself: compiled, and placed to be heard alone
    (:func:`yi_tools.audio_songs.place_alone`). Whether it fits in the
    project is its song sets' :class:`Trial`'s to say."""

    #: Why it does not compile, and the samples it names that its own folder
    #: lacks.
    refused: str | None = None
    missing: tuple[str, ...] = ()
    #: The bytes of its song data and of its samples, and the echo delay it
    #: is written with, ``None`` for no echo.
    sequence: int = 0
    samples: int = 0
    echo: int | None = None
    #: What the compile said.
    compiled: tuple[str, ...] = ()
    #: Its layout alone, and the tables it is in; or why that does not fit;
    #: or why it was not placed.
    layout: Layout | None = None
    tables: Tables | None = None
    misfit: str | None = None
    unmeasured: Unmeasured | None = None


def trial(
    folder: Path, song: CustomSong, built: Placing | None, *, unreadable: bool
) -> SongTrial:
    """``song`` of the music folder ``folder`` compiled, and placed alone
    over the built audio ``built``, its tables sized for the song. With
    ``built`` ``None`` or without custom audio it is only compiled,
    :attr:`SongTrial.unmeasured` saying why: ``unreadable`` when the project
    is built and ``built`` is ``None`` as its audio cannot be read
    (:attr:`Reading.unreadable`)."""
    try:
        prepared = audio_songs.compile_song(folder, song)
    except CustomSongError as error:
        return SongTrial(str(error), _missing(folder, song))
    sequence, samples = song_bytes(prepared.compiled)
    found = SongTrial(
        sequence=sequence,
        samples=samples,
        echo=prepared.compiled.echo,
        compiled=prepared.report,
        unmeasured=_unmeasured(built, unreadable),
    )
    if found.unmeasured is not None:
        return found
    tables = built.alone_tables(prepared)
    try:
        layout = audio_songs.place_alone(tables, prepared)
        return replace(found, layout=layout, tables=tables)
    except CustomSongError as error:
        return replace(found, misfit=str(error))


def _missing(folder: Path, song: CustomSong) -> tuple[str, ...]:
    """The samples ``song`` names that its own folder lacks; none where its
    file cannot be read that far."""
    try:
        return read_package(folder / song.id / song.source).missing
    except (CustomSongError, OSError):
        return ()


@dataclass(frozen=True)
class Trial:
    """A song set compiled and placed as a build of the project would
    (:class:`Placing`): :attr:`placed` has its report and layout, in
    :attr:`tables`; or why it would be refused; or for a set of a track alone
    neither, as it has nothing on the sound chip."""

    group: SongSet
    placed: audio_songs.Placed | None = None
    tables: Tables | None = None
    refused: str | None = None
    #: What the refusal says beside its reason, a line each
    #: (:attr:`yi_tools.custom_songs.CustomSongError.details`).
    details: tuple[str, ...] = ()
    #: What the compile said, kept when the placing refused.
    compiled: tuple[str, ...] = ()
    #: How its songs take its template's free audio RAM, placed or refused
    #: for its room or echo; ``None`` for one not placed or refused for
    #: anything else.
    fit: Fit | None = None
    #: The audio RAM it is placed in, before it takes any
    #: (:func:`shiny_egg.audio.template_runs`); ``None`` for one with no
    #: tables to be placed in.
    template: tuple[tuple[int, int, str], ...] | None = None
    #: Why it was only compiled; ``None`` for a set placed or refused, or of
    #: a track alone.
    unmeasured: Unmeasured | None = None
    #: The track one of its slots names, ``None`` for none; whether that is
    #: all it has (:func:`yi_tools.custom_songs.only_track`); and whether the
    #: project has MSU-1 music on, which a set with a track needs.
    track: CustomSong | None = None
    alone: bool = False
    msu_music: bool = True


def report_lines(trial: Trial, built: dict | None) -> list[str]:
    """Every line the build reports of a song set, the built one first; of
    one refused, the reason and its details, then what the compile said."""
    if built is not None:
        return list(built["report"])
    if trial.placed is not None:
        return list(trial.placed.report)
    if trial.refused is None:
        return list(trial.compiled)
    lines = [f"Cannot be built: {trial.refused}"]
    lines += [f"  - {one}" for one in trial.details]
    if trial.compiled:
        lines += ["", *trial.compiled]
    return lines


def fit_line(name: str, fit: Fit) -> str:
    """The line over what song set ``name`` takes of its template's free audio
    memory, its echo buffer counted in: the bytes left, or those it needs past
    the free ones, or what fits in no piece of them."""
    if fit.over > 0:
        return (
            f"{name}: {fit.total:,} bytes ({fit.breakdown}), {fit.over:,} more "
            f"than the {fit.room:,} free."
        )
    if fit.echo_unplaced:
        return f"{name}: its echo buffer ({fit.echo:,} bytes) fits in no free piece."
    if fit.unplaced:
        piece = fit.unplaced[0]
        return f"{name}: {piece.name} ({piece.size:,} bytes) fits in no free piece."
    return (
        f"{name}: {fit.total:,} of {fit.room:,} free bytes ({fit.breakdown}), "
        f"{-fit.over:,} left."
    )


def check_track(
    project: Project, group: SongSet, track: CustomSong, folder: Path
) -> None:
    """Refuse by name, as ``project``'s build does, a ``group`` that cannot
    play its ``track``, of the music folder ``folder``, for one of its music
    IDs, or whose recording is gone (:func:`yi_tools.msu_music.tracks`)."""
    msu_music.tracks(folder, (track,), (group,), project.rom, project.source)


def set_trial(
    group: SongSet,
    songs: Mapping[str, tuple[Path, CustomSong]],
    built: Placing | None,
    in_file: bool = False,
    *,
    unreadable: bool,
    project: Project,
) -> Trial:
    """The song set ``group`` of ``project`` compiled, each song with the echo its slot
    gives, and placed as a build of the project's saved sets with this one
    as it is here does (:meth:`Placing.set_tables`), its stream reported in
    the MSU-1 data file when ``in_file`` (:func:`streams_in_file`); ``built``
    and ``unreadable`` as :func:`trial` has them. Its songs are found in
    ``songs``, each by id with the music folder its package is in: refused by
    name, as the build refuses it, for a file of it that cannot be read back
    (:func:`yi_tools.custom_songs.parse_set`), for a slot that names no song
    of them and a track the set cannot play
    (:func:`yi_tools.custom_songs.checked`, :func:`check_track`) and for a
    song that does not compile. Its compile lines are each song's, named by
    its file."""
    try:
        track, alone = _checked(group, songs)
        if track is not None:
            check_track(project, group, track, songs[track.id][0])
        held = Trial(
            group,
            track=track,
            alone=alone,
            msu_music=MSU1_MUSIC.id in project.feature_state,
        )
        if alone:
            return held
        prepared = _prepared(group, songs, track)
    except CustomSongError as error:
        return Trial(group, refused=error.reason, details=error.details)
    compiled = tuple(
        f"{one.song.filename}: {line}" for one in prepared.songs for line in one.report
    )
    why = _unmeasured(built, unreadable)
    if why is not None:
        return replace(held, compiled=compiled, unmeasured=why)
    try:
        tables = built.set_tables(prepared)
    except CustomSongError as error:
        return Trial(
            group, refused=error.reason, details=error.details, compiled=compiled
        )
    try:
        (placed,) = audio_songs.place_songs(
            tables, built.entry_songs, (prepared,), in_file
        )
    except CustomSongError as error:
        fit = error.fit if isinstance(error, audio_songs.DoesNotFit) else None
        free = _free_runs(tables, group) if fit is None else fit.free
        return Trial(
            group,
            refused=error.reason,
            details=error.details,
            compiled=compiled,
            fit=fit,
            template=audio.template_runs(tables, group.template, free),
        )
    fit = placed.layout.fit
    return replace(
        held,
        placed=placed,
        tables=tables,
        compiled=compiled,
        fit=fit,
        template=audio.template_runs(tables, group.template, fit.free),
    )


def _free_runs(tables: Tables, group: SongSet) -> list[tuple[int, int]]:
    """The audio RAM of ``tables`` free to ``group``'s songs, with that of the
    stock sounds it gives up, unless those are what it is refused for."""
    released = ()
    if group.give_up_sounds:
        try:
            released = given_up(tables, group.set, group.give_up_sounds).samples
        except NotGivenUp:
            pass
    return free_runs(tables, audio_songs.where(group.template), released)


def _checked(
    group: SongSet, songs: Mapping[str, tuple[Path, CustomSong]]
) -> tuple[CustomSong | None, bool]:
    """The track of ``songs`` a slot of ``group`` names, ``None`` for none,
    and whether it is all the set has; refused for a file that cannot be read
    back and for the slots, as :func:`set_trial` says."""
    parse_set(Path(group.filename), set_text(group))
    by_id = {id: song for id, (_, song) in songs.items()}
    checked(by_id.values(), (group,))
    slot = track_slot(group, by_id)
    track = None if slot is None else by_id[group.slots[slot]]
    return track, only_track(group, by_id)


def _prepared(
    group: SongSet,
    songs: Mapping[str, tuple[Path, CustomSong]],
    track: CustomSong | None,
) -> audio_songs.PreparedSet:
    """``group``, which :func:`_checked` took, compiled but for its
    ``track``, its songs found in ``songs``; refused for one that does not
    compile."""
    left_out = (None, None if track is None else track.id)
    ids = dict.fromkeys(id for id in group.cast().values() if id not in left_out)
    compiled = {id: audio_songs.compile_song(*songs[id]) for id in ids}
    return audio_songs.prepared_set(group, compiled, track)


def set_need(
    group: SongSet, songs: Mapping[str, tuple[Path, CustomSong]], placing: Placing
) -> Need | None:
    """What the saved ``group`` needs of a build's tables; ``None`` for a set
    of a track alone, which has nothing in them, and for one the build refuses
    before it lays them out, which :func:`set_trial` says of that set and
    which sizes no other's."""
    try:
        track, alone = _checked(group, songs)
        return None if alone else placing.need(_prepared(group, songs, track))
    except CustomSongError:
        return None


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
    raise SampleError(f"{given.name} is not a .brr or .wav file")


def replacement(stock: bytes, file: SampleFile, given: brr.Sample, name: str) -> bytes:
    """``given``, the sample ``name`` read, as the file that replaces
    ``file``'s ``stock`` bytes: padded to their size after its end block.
    Refused by name when it is longer, or loops anywhere but where the pack's
    directory says."""
    if len(given.data) > len(stock):
        raise SampleError(
            f"{name} is {len(given.data):,} bytes, larger than the stock "
            f"sample's {len(stock):,}"
        )
    if given.loops:
        if given.loop is not None and given.loop != file.loop:
            raise SampleError(
                f"{name} loops from byte {given.loop:,}; it must loop from byte "
                f"{file.loop:,}, as the stock sample does"
            )
        try:
            brr.check_loop(file.loop, len(given.data))
        except brr.BrrError:
            raise SampleError(
                f"{name} loops, but is too short to loop from byte "
                f"{file.loop:,}, as the stock sample does"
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
            f"{project.name} has replaced samples that cannot be built: "
            f"{', '.join(wrong)}; a replaced sample must keep the stock size"
        )


# --- The header's music ----------------------------------------------------------

#: A setting that starts no song, as the header names it, and its note.
NO_SONG = "No song"
#: The name of a music ID of the project's own with nothing on it.
NEEDS_SET = f"{NO_SONG} (needs a song set)"
STARTS_NO_SONG = (
    "Starts no song: the level is silent until the game's code asks for one."
)
#: Why a setting cannot be played before the project is built.
UNBUILT = "Build the project to hear its music."


@dataclass(frozen=True)
class MusicChoice:
    """What a music setting plays in the project: a song set's name or the
    stock song's, and whether a level may be given it."""

    name: str | None
    available: bool = True
    detail: str = ""
    #: The project's song set on the setting; ``None`` for none.
    group: SongSet | None = None
    #: The track that is all the set has, which the setting starts whatever
    #: the build holds; ``None`` for none.
    track: CustomSong | None = None


def music_choices(project: Project) -> dict[int, MusicChoice]:
    """The settings the project's music changes: a song set's, and, under
    custom audio, a setting of its own that has none, which plays the title's
    set over what a level keeps."""
    found = {}
    songs = songs_by_id(project)
    for row in listed_sets(project):
        group = row.group
        if group is None:
            continue
        slot = track_slot(group, songs)
        alone = only_track(group, songs)
        needed = []
        if not alone and not custom_audio(project):
            needed.append("custom audio")
        if slot is not None and MSU1_MUSIC.id not in project.feature_state:
            needed.append(MSU1_MUSIC.name)
        built = f": built only with {and_list(needed)} on" if needed else ""
        serves = TEMPLATES[group.template].serves
        choice = MusicChoice(
            f"{group.name} (project song set)",
            detail=f"music/{group.filename}"
            + (f", for {serves}" if serves else "")
            + built,
            group=group,
            track=songs[group.slots[slot]] if alone else None,
        )
        # A bound template's setting a level header names too ($0C) loads
        # its set.
        found.update(dict.fromkeys(set(group.sent_for) & set(SETTINGS), choice))
    if custom_audio(project):
        for setting in OWN_SETTINGS:
            found.setdefault(
                setting,
                MusicChoice(
                    None,
                    available=False,
                    detail=f"Music ID {spelled(setting)} is a spare one with no "
                    "music of its own. To use it in a level, choose a song set "
                    "for it on the Music IDs tab of Project > Audio.",
                ),
            )
    return found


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

    def set_image(self, group: SongSet, setting: int, song: int, title: str) -> bytes:
        """A ``.spc`` of song ``song`` of the built song set ``group``, over
        the audio RAM its template's route leaves, or a level's of music ID
        ``setting`` for a set music IDs load."""
        template = TEMPLATES[group.template]
        route = template.route if template.bound else audio.level_route(setting)
        return audio.song_image(self.built.tables, route, song, title)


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
    if stamp is None:
        return None
    streams = tuple(set_streams(built_sets(project)).items())
    return _build_music(project.rom, stamp, streams)


def planned_rom(rom: Path) -> Path:
    """The ROM of the stage before its song sets of the build of ``rom``
    (:data:`~yi_tools.build.AUDIO_PLANNED_DIR`), which a build that built
    any keeps."""
    return rom.parent / AUDIO_PLANNED_DIR / rom.name


@lru_cache(maxsize=2)
def _build_music(
    rom: Path, stamp: tuple[int, int], streams: tuple[tuple[int, str], ...]
) -> LevelMusic:
    built = _built_audio(rom, stamp)
    if not streams:
        return LevelMusic(built, audio.entry_songs(built))
    placing = _built_audio(planned_rom(rom), stamp)
    names = audio.names_with(placing.tables, dict(streams))
    return LevelMusic(built, audio.entry_songs(built, names))


def music_name(entry: audio.EntrySong | None, choice: MusicChoice | None) -> str:
    """A level setting's name: the project's song set on it, else the song it
    starts (``entry``)."""
    if choice is not None:
        return choice.name or NEEDS_SET
    return NO_SONG if entry is None else entry.name


def music_detail(entry: audio.EntrySong | None, choice: MusicChoice | None) -> str:
    """The note under the header's combo for a setting held."""
    if choice is not None:
        return choice.detail
    return STARTS_NO_SONG if entry is None else ""


def music_names(project: Project) -> dict[int, str]:
    """Each level setting's name, as the header's combo reads it, one with no
    song in the build included; empty while the project is not built."""
    music = build_music(project)
    if music is None:
        return {}
    choices = music_choices(project)
    return {
        setting: music_name(music.entries.get(setting), choices.get(setting))
        for setting in sorted(music.entries.keys() | choices.keys())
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
    the song the project's song set on it starts in the build ``music``, as
    its build's record says, a track's recording as it arrived; else the
    setting's entry song there. A set of a track alone needs no build.
    ``music`` is ``None`` while the project is not built."""
    if choice is not None and choice.track is not None:
        return _recording(project, choice.track)
    if choice is not None and choice.group is not None:
        return _set_play(project, setting, music, choice.group)
    if choice is not None:
        return choice.detail
    if music is None:
        return UNBUILT
    entry = music.entries.get(setting)
    if entry is None:
        return f"{spelled(setting)} starts no song."
    return Playable(entry.name, lambda: music.image(setting))


def _recording(project: Project, track: CustomSong) -> Playable:
    return Playable(track.name, recording=project.music_dir / track.id / track.source)


def _set_play(
    project: Project, setting: int, music: LevelMusic | None, group: SongSet
) -> Playable | str:
    """The song ``setting`` starts in the build ``music`` of the song set
    ``group``, to hear, or why it cannot be heard."""
    if not custom_audio(project):
        return (
            f"{group.name} is built only with {CUSTOM_AUDIO.name} on: switch "
            "it on and build the project to hear it."
        )
    start = built_start(built_sets(project).get(group.id), setting)
    if music is None or start is None:
        return f"{group.name} is not built yet: build the project to hear it."
    song = songs_by_id(project).get(start["song"])
    if song is not None and song.track:
        return _recording(project, song)
    title = start["song"] if song is None else song.name
    return Playable(
        title, lambda: music.set_image(group, setting, start["song_id"], title)
    )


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
    #: The built audio a song set is placed over; ``None`` with :attr:`map`.
    placing: Placing | None
    #: Whether the project is built and its audio cannot be read, as
    #: :attr:`unread` says.
    unreadable: bool
    songs: tuple[ProjectSong, ...]
    #: Each readable AddmusicK song by itself (:func:`trial`), by id.
    trials: dict[str, SongTrial]
    samples: tuple[SampleFile, ...]
    custom: bool
    #: What the build on disk made of each track, by id (:func:`built_tracks`).
    tracks: dict[str, dict] = field(default_factory=dict)
    #: The music ID each saved level loads (:func:`level_music`).
    levels: dict[int, int] = field(default_factory=dict)
    #: The project's song sets (:func:`listed_sets`); each readable one as
    #: the build would take it (:func:`set_trial`), by id; and what the build
    #: on disk made of each (:func:`built_sets`).
    sets: tuple[ProjectSet, ...] = ()
    set_trials: dict[str, Trial] = field(default_factory=dict)
    built_sets: dict[str, dict] = field(default_factory=dict)
    #: The bytes of ROM the build on disk's music took, of those free for
    #: it (:func:`built_music_rom`).
    music_rom: tuple[int, int] | None = None
    #: The project's locks of the pause menu's items, by music ID, those that
    #: differ from the game's (:func:`yi_tools.item_locks.read_locks`).
    item_locks: dict[int, str] = field(default_factory=dict)

    @property
    def saved_songs(self) -> tuple[CustomSong, ...]:
        """The project's readable songs, tracks among them."""
        return tuple(row.song for row in self.songs if row.song is not None)

    @property
    def saved_sets(self) -> tuple[SongSet, ...]:
        """The project's readable song sets."""
        return tuple(row.group for row in self.sets if row.group is not None)

    @property
    def songs_by_id(self) -> dict[str, CustomSong]:
        """The project's readable songs, by id."""
        return {song.id: song for song in self.saved_songs}

    @property
    def song_names(self) -> dict[str, str]:
        """Each readable song's name, by id."""
        return {song.id: song.name for song in self.saved_songs}

    @property
    def set_names(self) -> dict[str, str]:
        """Each readable song set's name, by id."""
        return {group.id: group.name for group in self.saved_sets}


def built_sets(project: Project) -> dict[str, dict]:
    """What the build on disk made of each song set, by id, as its state
    records it (``shiny_egg.build._sets_built``); none in a state written
    before sets."""
    return project.build_state.get("sets", {})


def built_echo(record: dict) -> int:
    """The bytes of the echo buffer of a built song set, ``record`` its build's
    (:func:`built_sets`)."""
    _, delay = record["echo"]
    return 0 if delay is None else echo_size(delay)


def built_total(record: dict) -> int:
    """The bytes of audio memory a built song set takes, ``record`` its
    build's: its songs' and its echo buffer's."""
    return record["used"] + built_echo(record)


def built_start(record: dict | None, setting: int) -> dict | None:
    """The slot that ``setting`` starts, as ``record``, a built song set's
    (:func:`built_sets`; ``None`` for a set not built), has it; ``None`` for
    a set not built, or built without that setting."""
    song = None if record is None else record["entries"].get(str(setting))
    if song is None:
        return None
    return next(
        one
        for one in record["slots"]
        if one["song_id"] == song and one["song"] is not None
    )


def built_music_rom(project: Project) -> tuple[int, int] | None:
    """The bytes of bank ``$50``'s tail the build on disk's song sets took,
    and those free for them, as its state records them
    (``shiny_egg.build``'s ``music_rom``); ``None`` for a build without
    song sets, or one whose state was written before it was recorded."""
    found = project.build_state.get("music_rom")
    return None if found is None else (found[0], found[1])


def built_tracks(project: Project) -> dict[str, dict]:
    """What the build on disk made of each track, by song id, as its state
    records it (:func:`shiny_egg.project_tracks.built_record`)."""
    return {one["id"]: one for one in project.build_state.get("tracks", ())}


def placed_over(project: Project) -> Placing:
    """The built audio a song set of ``project`` is placed over, as its build
    places sets: the build's stage before them (:func:`planned_rom`) when the
    build on disk built any, else the final build's. Raises
    :class:`~yi_tools.audio.AudioError` or ``OSError`` for one that cannot be
    read, or whose layout cannot (:meth:`Placing.over`)."""
    rom = project.rom
    if built_sets(project):
        rom = planned_rom(rom)
    return _placing(rom, build_stamp(project))


@lru_cache(maxsize=1)
def _placing(rom: Path, stamp: tuple[int, int]) -> Placing:
    return Placing.over(_built_audio(rom, stamp))


@lru_cache(maxsize=2)
def _built_audio(rom: Path, stamp: tuple[int, int]) -> audio.Built:
    """The audio of ``rom``, a ROM of the build whose :func:`build_stamp` is
    ``stamp``: read again only when that build changed."""
    return audio.read(rom)


def set_streams(sets_built: Mapping[str, dict]) -> dict[int, str]:
    """Each built song set's stream block, with its template's key, from
    ``sets_built``, their records (:func:`built_sets`)."""
    return {one["block"]: one["template"] for one in sets_built.values()}


def stock_rows(built: Sequence[dict], placing: audio.Built) -> dict[int, int]:
    """Each built song set's row, ``built`` their records, with the stock
    row of its template's setting in ``placing``, the build before its
    sets: the row its build placed it over and measured it by
    (:func:`shiny_egg.audio.room`). Measured on its own row, a project's
    stream would leave whole what the stock blocks it replaces overwrite (a
    level's songs, the world map's themes), and those would count as kept."""
    return {one["row"]: placing.tables.row_of[one["set"]] for one in built}


def level_music(project: Project) -> dict[int, int]:
    """The music setting each saved level loads: the added one of its
    settings (:func:`~shiny_egg.level_settings.every_loaded_music`; a records
    file that cannot be read gives none), else its header's; none before a
    build gives the header's layout."""
    bits = rom_header_bits(project)
    if bits is None:
        return {}
    try:
        added = every_loaded_music(saved(project))
    except LevelSettingsError:
        added = {}
    return {
        level: added.get(level, fields(header, bits)[MUSIC])
        for level, header in saved_headers(project).items()
    }


def shown_rows(built: Sequence[dict], placing: audio.Built) -> dict[int, int]:
    """The rows the window shows though no setting may name them, each with
    the stock setting it is reached by (:func:`shiny_egg.audio.through`):
    each built song set's own row, ``built`` their records, by the set it is
    built on; and each stock set's row, by its setting in
    ``placing``, the build before its sets, which every setting the build
    gave a song set may leave unnamed: a stock music ID's, and a
    bound template's (:attr:`~yi_tools.custom_songs.Template.bound`). Rows
    a setting names are shown in any case."""
    found = {one["row"]: one["set"] for one in built}
    bound = [one.setting for one in TEMPLATES.values() if one.bound]
    for setting in dict.fromkeys((*STOCK_SETTINGS, *bound)):
        found.setdefault(placing.tables.row_of[setting], setting)
    return found


def reading(project: Project, read_file: Callable[[Path], bytes]) -> Reading:
    """Everything the window shows of ``project``, its overlay files read
    by ``read_file`` as Save would leave them."""
    songs = listed(project)
    sets = listed_sets(project)
    built_map, placing, unread, levels = None, None, None, {}
    sets_built = built_sets(project)
    if not project.built:
        unread = "Build the project to see its audio."
    else:
        try:
            levels = level_music(project)
            final = _built_audio(project.rom, build_stamp(project))
            placing = placed_over(project)
            records = list(sets_built.values())
            built_map = audio.gather(
                final,
                read_file,
                levels,
                shown_rows(records, placing),
                audio.names_with(placing.tables, set_streams(sets_built)),
                stock_rows(records, placing),
                placing.tables,
            )
        except (AudioError, OSError, KeyError) as error:
            placing = None
            unread = f"The last build's audio cannot be read: {error}"
    unreadable = project.built and placing is None
    in_folder = {
        row.song.id: (project.music_dir, row.song)
        for row in songs
        if row.song is not None
    }
    if placing is not None and placing.custom:
        needs = {
            row.group.id: need
            for row in sets
            if row.group is not None
            and (need := set_need(row.group, in_folder, placing)) is not None
        }
        placing = replace(placing, needs=needs)
    trials = {
        row.song.id: trial(project.music_dir, row.song, placing, unreadable=unreadable)
        for row in songs
        if row.song is not None and not row.song.track
    }
    set_trials = {
        row.group.id: set_trial(
            row.group,
            in_folder,
            placing,
            streams_in_file(project),
            unreadable=unreadable,
            project=project,
        )
        for row in sets
        if row.group is not None
    }
    return Reading(
        built_map,
        unread,
        placing,
        unreadable,
        songs,
        trials,
        sample_files(project.names, read_file),
        custom_audio(project),
        built_tracks(project),
        levels,
        sets,
        set_trials,
        sets_built,
        built_music_rom(project),
        read_locks(project.music_dir),
    )
