"""A project's own songs: each kept as it arrived, in ``music/<id>/``, with
its settings in ``music/<id>.json`` (``docs/yi/audio-songs.md``).

**The package** is the folder ``<id>`` beside the file: an AddmusicK package
(its ``.txt`` and the samples it names) or a ``.spc``, whichever ``source``
names. A package that plays SMW's stock instruments takes their samples from
``samples``, a folder of shared samples named from the music folder, when its
own folder lacks them.

**The settings**: ``name``; ``setting``, the music setting it plays for, as
``$`` and two hex digits: ``$0E`` or ``$0F``, which no stock level uses, is a
setting of its own, played in the level set of ``set`` (``$00`` when absent);
any other replaces that setting's song in that setting's own set, and
``set`` is that setting or absent. ``echo`` is ``"as written"`` (the default),
``"none"`` (the song plays dry) or a delay from 0 to 15, the most it may
have. :func:`read` and :func:`write` keep the keys they do not know.

**A track** is a song whose ``source`` is not a package's (:attr:`CustomSong.
track`): a recording, which the MSU-1 device plays in the sound chip's song's
place with MSU-1 music on (:mod:`yi_tools.msu_music`). Its ``setting`` and
``set`` follow a package's rule; ``loop`` is the sample it goes back to at
its end (0 when absent) or ``"none"`` for a track that plays once, and
``volume`` 0-255 (255 when absent). ``echo`` and ``samples`` are a
package's and are refused on a track, as ``loop`` and ``volume`` are on a
package.

**Two songs on one setting** are refused by name (:func:`checked`), a track
and an imported song as two imported songs, as is a file that is not a
song's. What a song needs of a build is :mod:`yi_tools.audio_songs`' and
:mod:`yi_tools.msu_music`'s.

Standard library only.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

#: The suffix of a song's settings file.
SUFFIX = ".json"
#: The music settings no stock level uses, free to carry a song of their own
#: under custom audio (``docs/yi/audio-layout.md``).
OWN_SETTINGS = (0x0E, 0x0F)
#: The settings a level header names: four bits.
SETTINGS = range(0x10)
#: The settings stock levels use: those a song may replace, and the sets a
#: song of its own may play in.
STOCK_SETTINGS = tuple(s for s in SETTINGS if s not in OWN_SETTINGS)
#: The set a song of its own plays in when its file names none: 1-1's.
DEFAULT_SET = 0x00
#: The sources a package may be, by suffix.
MML, SPC = ".txt", ".spc"
#: ``echo``'s two words; a number is a cap.
AS_WRITTEN, NO_ECHO = "as written", "none"
ECHO_DELAYS = range(16)
#: A track's ``loop`` for one that plays once and stops; the volume a track
#: plays at, and its loudest.
NO_LOOP = "none"
VOLUMES = range(256)
#: The keys a package has and a track has not, and the other way round.
PACKAGE_KEYS = ("echo", "samples")
TRACK_KEYS = ("loop", "volume")
#: The keys this module reads.
KEYS = ("name", "source", "setting", "set", *PACKAGE_KEYS, *TRACK_KEYS)

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
_HEX = re.compile(r"^\$([0-9A-Fa-f]{2})$")


class CustomSongError(ValueError):
    """A song that cannot be read or built, said in one sentence that names
    its file."""


@dataclass(frozen=True)
class CustomSong:
    #: The file's stem, which names the package folder too.
    id: str
    name: str
    #: The package's file in its folder, a ``.txt`` or a ``.spc``; or a
    #: track's recording.
    source: str
    setting: int
    #: The stock setting whose level set it plays in: :attr:`setting` itself
    #: for a song that replaces one.
    set: int
    #: :data:`AS_WRITTEN`, :data:`NO_ECHO`, or the longest delay it may have.
    echo: str | int = AS_WRITTEN
    #: The folder of shared samples, from the music folder; ``None`` for
    #: none.
    samples: str | None = None
    #: The file's keys this module does not read, kept as they were.
    extra: Mapping[str, object] = field(default_factory=dict)
    #: A track's: the sample its repeat starts from, ``None`` for a track
    #: that plays once; and its volume.
    loop: int | None = 0
    volume: int = VOLUMES[-1]

    @property
    def filename(self) -> str:
        return f"{self.id}{SUFFIX}"

    @property
    def replaces(self) -> bool:
        """Whether it replaces a stock setting's song, rather than playing
        for a setting of its own."""
        return self.setting not in OWN_SETTINGS

    @property
    def kind(self) -> str:
        """:data:`MML` or :data:`SPC`, by its source's suffix; a track's
        own suffix otherwise."""
        return Path(self.source).suffix.lower()

    @property
    def track(self) -> bool:
        """Whether it is a track: its source is not a package's file."""
        return self.kind not in (MML, SPC)


def spelled(setting: int) -> str:
    """A setting as the files and messages write it: ``$0E``."""
    return f"${setting:02X}"


def set_for(setting: int, base: int) -> int:
    """The set a song on ``setting`` plays in: ``base``'s for a setting of
    its own, the setting's own for a stock one."""
    return base if setting in OWN_SETTINGS else setting


def song_id(path: Path) -> str:
    """The id a file's name says, refused by name when it is not letters,
    digits, ``-`` and ``_`` before ``.json``."""
    if path.suffix != SUFFIX or not _ID.fullmatch(path.stem):
        raise CustomSongError(
            f"{path.name} is not named as a song: letters, digits, - and _ "
            f"before {SUFFIX}, such as spider-dance{SUFFIX}"
        )
    return path.stem


def _setting(path: Path, key: str, written: object, allowed: Iterable[int]) -> int:
    found = _HEX.fullmatch(written) if isinstance(written, str) else None
    value = int(found[1], 16) if found else None
    allowed = tuple(allowed)
    if value is None or value not in allowed:
        listed = ", ".join(spelled(s) for s in allowed)
        raise CustomSongError(
            f"{path.name}: {key} {json.dumps(written)} is not one of {listed}, "
            "written as a $ and two hex digits"
        )
    return value


def parse(path: Path, text: str) -> CustomSong:
    """The song ``text`` holds, ``path`` its file: refused by name for a
    file that is not a JSON object, a name that is not one line of text, a
    source that is not a file name, a setting past the header's four bits, a
    set beside a setting it replaces or a set that is not a stock setting
    (:func:`_set`), an echo that is neither word nor a delay, and samples
    that are not a folder's name; for a track, a loop that is neither a
    sample nor "none", a volume past 0-255, and a package's key; for a
    package, a track's key."""
    id = song_id(path)
    try:
        held = json.loads(text)
    except json.JSONDecodeError as error:
        raise CustomSongError(f"{path.name} is not JSON: {error}") from None
    if not isinstance(held, dict):
        raise CustomSongError(f"{path.name} does not hold a JSON object")
    name = held.get("name")
    if not isinstance(name, str) or not name.strip() or "\n" in name:
        raise CustomSongError(f"{path.name}: name is not a line of text")
    source = held.get("source")
    if not isinstance(source, str) or not source.strip() or Path(source).name != source:
        raise CustomSongError(
            f"{path.name}: source {json.dumps(source)} is not the name of a file "
            f"in {id}/: a package's {MML} or {SPC}, or a track's recording"
        )
    setting = _setting(path, "setting", held.get("setting"), SETTINGS)
    if Path(source).suffix.lower() not in (MML, SPC):
        return _track(path, id, name, source, setting, held)
    if found := [key for key in TRACK_KEYS if key in held]:
        raise CustomSongError(
            f"{path.name}: {' and '.join(found)} belong to a track, and "
            f"{source} is a package"
        )
    set_ = _set(path, setting, held)
    echo = held.get("echo", AS_WRITTEN)
    if not (
        echo in (AS_WRITTEN, NO_ECHO) or (type(echo) is int and echo in ECHO_DELAYS)
    ):
        raise CustomSongError(
            f'{path.name}: echo {json.dumps(echo)} is not "{AS_WRITTEN}", '
            f'"{NO_ECHO}" or a delay from 0 to 15'
        )
    samples = held.get("samples")
    if samples is not None and (not isinstance(samples, str) or not samples.strip()):
        raise CustomSongError(
            f"{path.name}: samples is not the name of a folder of shared samples"
        )
    return CustomSong(
        id,
        name,
        source,
        setting,
        set_,
        echo,
        samples,
        {key: value for key, value in held.items() if key not in KEYS},
    )


def _set(path: Path, setting: int, held: dict) -> int:
    """The set a song of ``setting`` plays in: for a setting of its own,
    ``set``, a stock setting, :data:`DEFAULT_SET` when absent; for a stock
    setting, the setting itself, ``set`` absent or naming it."""
    written = held.get("set")
    if setting in OWN_SETTINGS:
        if written is None:
            return DEFAULT_SET
        return _setting(path, "set", written, STOCK_SETTINGS)
    if written is not None and _setting(path, "set", written, SETTINGS) != setting:
        raise CustomSongError(
            f"{path.name}: a song for setting {spelled(setting)} replaces "
            f"that setting's song in its own set: set is {spelled(setting)} "
            "or absent"
        )
    return setting


def _track(
    path: Path, id: str, name: str, source: str, setting: int, held: dict
) -> CustomSong:
    """The track ``held`` declares (:func:`parse`)."""
    if found := [key for key in PACKAGE_KEYS if key in held]:
        raise CustomSongError(
            f"{path.name}: {' and '.join(found)} belong to a package, and "
            f"{source} is a track's recording"
        )
    set_ = _set(path, setting, held)
    loop = held.get("loop", 0)
    if not (loop == NO_LOOP or (type(loop) is int and loop >= 0)):
        raise CustomSongError(
            f"{path.name}: loop {json.dumps(loop)} is neither a sample, from 0, "
            f'nor "{NO_LOOP}"'
        )
    volume = held.get("volume", VOLUMES[-1])
    if type(volume) is not int or volume not in VOLUMES:
        raise CustomSongError(
            f"{path.name}: volume {json.dumps(volume)} is not from 0 to {VOLUMES[-1]}"
        )
    return CustomSong(
        id,
        name,
        source,
        setting,
        set_,
        extra={key: value for key, value in held.items() if key not in KEYS},
        loop=None if loop == NO_LOOP else loop,
        volume=volume,
    )


def read(path: Path) -> CustomSong:
    """The song in file ``path`` (:func:`parse`)."""
    return parse(path, path.read_text(encoding="utf-8"))


def text(song: CustomSong) -> str:
    """``song`` as its file holds it: its keys, then the ones kept."""
    held: dict[str, object] = {
        "name": song.name,
        "source": song.source,
        "setting": spelled(song.setting),
    }
    if not song.replaces:
        held["set"] = spelled(song.set)
    if song.track:
        held["loop"] = NO_LOOP if song.loop is None else song.loop
        held["volume"] = song.volume
        held.update(song.extra)
        return json.dumps(held, indent=2, ensure_ascii=False) + "\n"
    held["echo"] = song.echo
    if song.samples is not None:
        held["samples"] = song.samples
    held.update(song.extra)
    return json.dumps(held, indent=2, ensure_ascii=False) + "\n"


def write(folder: Path, song: CustomSong) -> Path:
    """Write ``song`` to its file in the music folder ``folder``; that
    file."""
    path = folder / song.filename
    path.write_text(text(song), encoding="utf-8", newline="\n")
    return path


def read_folder(folder: Path) -> tuple[CustomSong, ...]:
    """The songs of the music folder ``folder``, by id: each ``.json`` in it.
    A missing folder holds none."""
    if not folder.is_dir():
        return ()
    return tuple(
        sorted(
            (read(path) for path in folder.iterdir() if path.suffix == SUFFIX),
            key=lambda song: song.id,
        )
    )


def checked(songs: Iterable[CustomSong]) -> tuple[CustomSong, ...]:
    """``songs``, refused by name when two play for one setting."""
    held = tuple(songs)
    by_setting: dict[int, list[str]] = {}
    for song in held:
        by_setting.setdefault(song.setting, []).append(song.filename)
    for setting, files in sorted(by_setting.items()):
        if len(files) > 1:
            raise CustomSongError(
                f"{' and '.join(files)} both play for setting {spelled(setting)}: "
                "a setting has one song"
            )
    return held


def package(folder: Path, song: CustomSong) -> Path:
    """The source file of ``song``'s package in the music folder ``folder``,
    refused by name when it is not there."""
    path = folder / song.id / song.source
    if not path.is_file():
        raise CustomSongError(
            f"{song.filename}: its package has no {song.source} in {song.id}/"
        )
    return path


def library(folder: Path, song: CustomSong) -> Path | None:
    """The folder of shared samples ``song`` names, from the music folder
    ``folder``; ``None`` when it names none. Refused by name when it is not
    a folder."""
    if song.samples is None:
        return None
    path = folder / song.samples
    if not path.is_dir():
        raise CustomSongError(
            f"{song.filename}: samples names {song.samples}, which is not a folder "
            "beside the songs"
        )
    return path
