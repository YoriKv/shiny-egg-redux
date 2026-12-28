"""A project's own songs, each kept as it arrived in ``music/<id>/`` and named
by ``music/<id>.json``, and the song sets that play them, each in
``music/<id>.set.json`` (``docs/yi/audio-songs.md``).

**A package** is an AddmusicK song: its ``source`` is the ``.txt`` or
``.spc`` in the folder ``<id>`` beside the file, with the samples it names. A
package that plays SMW's stock instruments takes their samples from
``samples``, a folder of shared samples named from the music folder, when its
own folder lacks them. Its file says nothing else: a set plays it, and says
how.

**A track** is a song whose ``source`` is not a package's (:attr:`CustomSong.
track`): a recording, which the MSU-1 device plays in the sound chip's song's
place with MSU-1 music on (:mod:`yi_tools.msu_music`), where a set plays it.
``loop`` is the sample it goes back to at its end (0 when absent) or
``"none"`` for a track that plays once, and ``volume`` 0-255 (255 when
absent).

**A set** (:class:`SongSet`) is what a music ID loads: a template
(:data:`TEMPLATES`), the song ids or aliases that fill its slots, and

- ``settings``, the music settings (Music IDs) that load it, a list of ``$``
  and two hex digits, empty when absent;
- ``echo``, by the key of a slot that names a song: ``"as written"`` (a slot
  left out), ``"none"`` (the song plays dry) or a delay from 0 to 15, the
  most it may have;
- ``downsample``, ``true`` or ``false`` (the default), whether songs that do
  not fit have their largest samples' rate halved until they do
  (:func:`yi_tools.audio_songs.fit_set`);
- ``give_up_sounds``, a list of the global pack's directory entries, each
  ``$`` and two hex digits, whose samples' memory it takes and whose sounds
  are silent in its levels (:mod:`yi_tools.audio_give_up`), empty when
  absent.

A set on a ``bound`` template (:class:`Template`: Baby Bowser, Credits,
World map, Intro, Title) plays for the one setting game code uploads it by, and
has none of :data:`BOUND_KEYS`.

**A set's track** (:func:`track_slot`): one slot of a set on another template
may name a track. A set that gives no other slot (:func:`only_track`) is its
template's stock songs with that slot's replaced, and has nothing on the
sound chip; in any other set the chip holds no song for that slot, and no
other slot may play it.

:func:`read` and :func:`read_set` refuse by name a file that breaks a rule and
keep the keys they do not know. :func:`migrate` rewrites a folder of the
earlier form, where a package's file held the settings it now takes from a
set.

**Two sets on one setting** are refused by name (:func:`checked`; a bound
template's setting counted as its set's), as are two sets on one bound
template, a set slot that names no imported song, and a track where a set
cannot play one. What a song needs of a build is
:mod:`yi_tools.audio_songs`' and :mod:`yi_tools.msu_music`'s.

Standard library only.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

#: The suffix of a song's settings file.
SUFFIX = ".json"
#: The settings a level header names: four bits.
HEADER_SETTINGS = range(0x10)
#: The added settings, past the game's own ``$10``-``$13``: a level names one
#: by Advanced level settings' music
#: (:mod:`yi_tools.advanced_level_settings`), and only a build with
#: custom-audio has them (``Features/Defaults/CustomAudio/Songs.asm``).
ADDED_SETTINGS = range(0x14, 0x40)
#: Every setting a level may name. Any may load any song set.
SETTINGS = (*HEADER_SETTINGS, *ADDED_SETTINGS)
#: The header's settings no stock level uses (``docs/yi/audio-layout.md``),
#: whose entries the cartridge's tables have.
SPARE_SETTINGS = (0x0E, 0x0F)
#: The settings no stock level uses.
OWN_SETTINGS = (*SPARE_SETTINGS, *ADDED_SETTINGS)
#: The settings stock levels use.
STOCK_SETTINGS = tuple(s for s in SETTINGS if s not in OWN_SETTINGS)
#: The cartridge's item flags of :data:`HEADER_SETTINGS`
#: (``DATA_item_denial_table``), ``1`` where the pause menu's items are locked.
STOCK_ITEM_DENIAL = bytes((0, 0, 0, 1, 0, 1, 0, 1, 1, 1, 0, 0, 1, 0, 0, 0))
#: The music folder's file of the music IDs' item flags
#: (:mod:`yi_tools.item_locks`), no song's or set's name.
ITEM_LOCKS_FILE = "items.ids.json"
#: The setting whose stock set the Level and Boss templates are placed for:
#: 1-1's.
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
PACKAGE_KEYS = ("samples",)
TRACK_KEYS = ("loop", "volume")
#: The keys this module reads.
KEYS = ("name", "source", *PACKAGE_KEYS, *TRACK_KEYS)
#: The keys that say which music IDs play a song, and in which set: a song
#: set's alone.
ID_KEYS = ("settings", "setting", "set")
#: The other keys an earlier package's file held, a song set's but for
#: ``deny_items`` (:data:`ITEM_LOCKS_FILE`'s, which an earlier set's held too);
#: and every key an earlier one held (:func:`migrate`).
SET_OWN_KEYS = ("template", "deny_items", "echo", "downsample", "give_up_sounds")
MOVED_KEYS = (*ID_KEYS, *SET_OWN_KEYS)
#: The command that runs :func:`migrate`, as a refusal names it.
MIGRATE_COMMAND = "uv run yi audio migrate <music folder>"

#: A slot's default that leaves its song ID as the route to the set left it:
#: the world map's song, where the set keeps it whole.
KEPT = "kept"


@dataclass(frozen=True)
class Slot:
    """A song a template's set answers game code with: the song ID it
    answers, and what plays when a set file gives it no song."""

    #: Its key in a set file's ``slots``.
    key: str
    #: As the editor names it.
    name: str
    #: The song ID it answers; ``None`` for the template's setting's entry
    #: song (``DATA_01B24B``).
    song_id: int | None
    #: ``None`` when a set must give it a song; ``"=<key>"`` to play
    #: another slot's song; :data:`KEPT` to leave the route's song.
    default: str | None = None


#: The Level template's one slot: the song its set's level starts, ``$01``
#: in 1-1's.
SONG_SLOT = Slot("song", "Song", None)


#: The settings a reset, the intro (``CODE_gm38_load_intro_cutscene``), the
#: world map, the giant Baby Bowser's fight (``CODE_0DD300``) and the credits
#: (``CODE_gm1b_load_credits``) upload, which
#: :data:`yi_tools.audio.EVENT_NAMES` names, and the small Baby Bowser's
#: room's, from which his fight is reached.
RESET, INTRO, MAP, BOWSER, ENDING = 0x10, 0x11, 0x12, 0x0C, 0x13
BOWSER_ROOM = 0x07
#: The route every unbound template's set is placed for, before its
#: setting: a reset, then the world map.
TO_MAP = (RESET, MAP)


@dataclass(frozen=True)
class Template:
    """What a sound set of imported songs is built on: the stock setting
    whose set it is placed for, the route that reaches it (:attr:`before`
    that setting; :mod:`yi_tools.audio_layout` reads every placement
    through it), what of that set's row stays resident, and the slots it
    answers, the first the song every other song ID the set's stream points
    falls back to (:func:`yi_tools.audio_songs.upload_stream`). A song ID no
    slot answers and a :data:`KEPT` slot are left as the world map's where
    the set keeps that song whole.

    The row it is built on, its base row, is :attr:`setting`'s stock row,
    with the global sample pack in slot 0 where :attr:`global_pack` says;
    the blocks of that row its upload sends after :attr:`before`, less those
    of the slots :attr:`keep` names, are replaced by the set's stream."""

    #: As the editor names it.
    name: str
    setting: int
    slots: tuple[Slot, ...] = (SONG_SLOT,)
    #: The settings uploaded before :attr:`setting`, from a reset.
    before: tuple[int, ...] = TO_MAP
    #: The slots of the base row whose blocks stay in the set's row, sent or
    #: not.
    keep: tuple[int, ...] = ()
    #: Whether the base row sends the global sample pack in slot 0 in place
    #: of the stock row's block there.
    global_pack: bool = False
    #: Whether its set keeps the songs the world map left whole, which game
    #: code asks for in a level (the jingles); not where nothing follows it
    #: but a reset.
    keep_songs: bool = True
    #: Whether it serves :attr:`setting` alone, which game code asks for: a
    #: set on it names no music IDs, and a project has at most one.
    bound: bool = False
    #: A bound template's: what the game runs while its set plays, as the
    #: report names it.
    serves: str = ""
    #: Where the base row's own music block holds songs the set keeps (the
    #: world map's jingles, the intro's): the song IDs whose stock songs the
    #: set's take the place of. Every other song its route leaves whole is
    #: kept, its bytes, pointer and rows written back by the set's stream,
    #: which replaces that block too. ``None`` for a set that keeps the
    #: world map's songs as its route left them.
    own_songs: tuple[int, ...] | None = None
    #: The sound IDs game code asks for while its set is resident whose
    #: samples a block the set replaces holds (the title's): the directory
    #: entries they select and their samples are kept, written back by the
    #: set's stream.
    sounds: tuple[int, ...] = ()
    #: An unbound template's: the stock setting whose set a music ID no stock
    #: level uses plays when the set has only a track (:func:`only_track`):
    #: one that starts the first slot's song and holds a stock song for each
    #: slot.
    stock: int = DEFAULT_SET
    #: What it is for, in a sentence or two the editor shows as a tooltip.
    about: str = ""

    def slot(self, key: str) -> Slot:
        return next(one for one in self.slots if one.key == key)

    @property
    def route(self) -> tuple[int, ...]:
        """The settings uploaded from a reset to its set's: :attr:`before`,
        then :attr:`setting`."""
        return (*self.before, self.setting)


#: A template's key in a set's file, and the template.
LEVEL = "level"
BOSS = "boss"
BABY_BOWSER = "baby_bowser"
CREDITS = "credits"
WORLD_MAP = "world_map"
INTRO_KEY = "intro"
TITLE = "title"
#: The sounds the game asks for while the title's set is resident, from
#: power-on or a game over's quit to the intro or the world map: the Coin
#: (``$09``: ``CODE_gm01_boot_controller_check``, and the file menu as an
#: item is chosen), the file menu's cursor (``$57``), a copied file
#: (``$32``, ``CODE_17A03A``, which starts ``$B5`` with it) and an erased
#: one (``$5A``, ``CODE_17A1B0``). They play the title's directory entries
#: ``$03``, ``$06`` and ``$01``.
TITLE_SOUNDS = (0x09, 0x32, 0x57, 0x5A)
#: The world map's themes, World 1 to World 7: ``CODE_17A780`` asks for
#: ``$08`` plus the worlds unlocked, and one more once 6-8 is cleared.
MAP_THEMES = tuple(range(0x09, 0x10))
TEMPLATES = {
    LEVEL: Template(
        "Level",
        DEFAULT_SET,
        about=(
            "A song for a level. It loads with the game's sound effects and "
            "the short jingles the world map leaves loaded, such as the goal "
            "and player down jingles."
        ),
    ),
    # The songs a boss room's code asks for while it runs
    # (docs/yi/audio-songs.md "The Boss template").
    BOSS: Template(
        "Boss",
        DEFAULT_SET,
        (
            Slot("room", "Boss room", 0x01),
            Slot("kamek", "Kamek arrives", 0x09, "=room"),
            Slot("fight", "Boss fight", 0x0A, "=room"),
            Slot("fight_no_intro", "Boss fight, no intro", 0x0C, "=fight"),
            Slot("phase_cue", "Phase cue", 0x0B, "=fight"),
            Slot("clear", "Boss clear", 0x05, KEPT),
        ),
        stock=BOWSER_ROOM,
        about=(
            "The songs of a boss room: the room's music, Kamek's arrival, "
            "the fight and the music when the boss is beaten. The game "
            "switches between them without loading."
        ),
    ),
    # The giant Baby Bowser's fight and the cinema after it
    # (docs/yi/audio-songs.md "The Baby Bowser template"): the Bowser
    # sample pack stays, as fight sound effects play its samples.
    BABY_BOWSER: Template(
        "Baby Bowser",
        BOWSER,
        (
            Slot("fight", "Giant Baby Bowser", 0x01),
            Slot("clear", "Baby Bowser defeated", 0x0A, "=fight"),
            Slot("rescue", "Luigi's rescue", 0x09, "=fight"),
        ),
        before=(*TO_MAP, BOWSER_ROOM),
        keep=(0,),
        bound=True,
        serves="the giant Baby Bowser's fight",
        about=(
            "The songs of the fight with the giant Baby Bowser and of the "
            "scene after it. The game loads this song set by itself when "
            "the fight starts."
        ),
    ),
    # The staff roll (docs/yi/audio-songs.md "The Credits template"): the
    # global pack sent again in place of the ending's.
    CREDITS: Template(
        "Credits",
        ENDING,
        (
            Slot("part1", "Ending, part 1", 0x01),
            Slot("part2", "Ending, part 2", 0x02, "=part1"),
        ),
        before=(*TO_MAP, BOWSER_ROOM, BOWSER),
        keep=(0,),
        global_pack=True,
        keep_songs=False,
        bound=True,
        serves="the credits",
        about=(
            "The two songs of the credits. The game loads this song set by "
            "itself after Baby Bowser's fight."
        ),
    ),
    # The world map (docs/yi/audio-songs.md "The World map template"): its
    # themes replaced, the jingles every level keeps written back by the
    # stream, which replaces the map's pack and music block both.
    WORLD_MAP: Template(
        "World map",
        MAP,
        (
            Slot("world1", "World 1", MAP_THEMES[0]),
            *(
                Slot(f"world{n + 1}", f"World {n + 1}", song, f"=world{n}")
                for n, song in enumerate(MAP_THEMES[1:], 1)
            ),
        ),
        before=(RESET,),
        keep=(0, 3),
        bound=True,
        serves="the world map",
        own_songs=(0x01, *MAP_THEMES),
        about=(
            "The world map's music, one song for each world or one for all "
            "of them. The short jingles levels play, such as the goal and "
            "player down jingles, stay as they are."
        ),
    ),
    # The intro (docs/yi/audio-songs.md "The Intro template"): the stork's
    # scene and Welcome to Yoshi's Island, after a new game is started.
    INTRO_KEY: Template(
        "Intro",
        INTRO,
        (
            Slot("demo", "Opening scene", 0x01),
            Slot("welcome", "Welcome to Yoshi's Island", 0x02, "=demo"),
        ),
        before=(RESET,),
        keep=(0, 3),
        bound=True,
        serves="the intro",
        own_songs=(0x01, 0x02),
        about=(
            "The music of the opening scene, after a new game is started, "
            "and of the first level, Welcome to Yoshi's Island. The game "
            "loads this song set by itself."
        ),
    ),
    # The title screen and the opening story (docs/yi/audio-songs.md "The
    # Title template"): the reset's row, which sends the engine and then
    # this set's stream in the title's stream's place.
    TITLE: Template(
        "Title",
        RESET,
        (
            Slot("title", "Title screen", 0x01),
            Slot("storybook", "Storybook", 0x02, "=title"),
            Slot("final_world", "Title screen, final world unlocked", 0x03, "=title"),
        ),
        before=(),
        keep=(0,),
        keep_songs=False,
        bound=True,
        serves="the title screen",
        sounds=TITLE_SOUNDS,
        about=(
            "The music of the title screen and of the story the game opens "
            "with at power-on. The game loads this song set by itself at "
            "power-on and after a game over."
        ),
    ),
}


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
_HEX = re.compile(r"^\$([0-9A-Fa-f]{2})$")


class CustomSongError(ValueError):
    """A song that cannot be read or built: ``reason`` in one sentence that
    names its file, and ``details``, a short line each. As text, each detail is
    a line of a list under the reason."""

    def __init__(self, reason: str, details: Sequence[str] = ()) -> None:
        super().__init__("\n".join((reason, *(f"  - {one}" for one in details))))
        self.reason = reason
        self.details = tuple(details)


@dataclass(frozen=True)
class CustomSong:
    """A song of the music folder: an AddmusicK package, or a track."""

    #: The file's stem, which names the package folder too.
    id: str
    name: str
    #: The package's file in its folder, a ``.txt`` or a ``.spc``; or a
    #: track's recording.
    source: str
    #: A package's: the folder of shared samples, from the music folder;
    #: ``None`` for none.
    samples: str | None = None
    #: The file's keys this module does not read, kept as they were.
    extra: Mapping[str, object] = field(default_factory=dict)
    #: A track's: the sample its repeat starts from, ``None`` for a track
    #: that plays once; and its volume.
    loop: int | None = 0
    volume: int = VOLUMES[-1]

    def __post_init__(self) -> None:
        if self.track and self.samples is not None:
            raise ValueError(f"{self.filename}: a track has no samples")

    @property
    def filename(self) -> str:
        return f"{self.id}{SUFFIX}"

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


def spelled_list(settings: Iterable[int]) -> str:
    """Settings as messages write them: ``setting $0E``, ``settings $08 and
    $0E``, ``no setting``."""
    found = [spelled(s) for s in settings]
    if len(found) < 2:
        return f"setting {found[0]}" if found else "no setting"
    return f"settings {', '.join(found[:-1])} and {found[-1]}"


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
    file that is not a JSON object, a name that is not one line of text and a
    source that is not a file name; for a package, a key of the earlier form
    (:data:`MOVED_KEYS`), samples that are not a folder's name, and a track's
    key; for a track, what :func:`_track` says."""
    id = song_id(path)
    held = json_object(path, text)
    name = _name(path, held)
    source = _source(path, id, held)
    if not _is_package(source):
        return _track(path, id, name, source, held)
    if found := [key for key in MOVED_KEYS if key in held]:
        raise CustomSongError(
            f"{path.name}: {_belong(found)} to a song set: the file is in an "
            f"earlier form, which `{MIGRATE_COMMAND}` converts"
        )
    return _package(path, id, name, source, held)


def json_object(path: Path, text: str) -> dict:
    """The JSON object ``text`` holds, refused by name when it is none."""
    try:
        held = json.loads(text)
    except json.JSONDecodeError as error:
        raise CustomSongError(f"{path.name} is not JSON: {error}") from None
    if not isinstance(held, dict):
        raise CustomSongError(f"{path.name} does not hold a JSON object")
    return held


def _name(path: Path, held: dict) -> str:
    name = held.get("name")
    if not isinstance(name, str) or not name.strip() or "\n" in name:
        raise CustomSongError(f"{path.name}: name is not a line of text")
    return name


def _source(path: Path, id: str, held: dict) -> str:
    source = held.get("source")
    if not isinstance(source, str) or not source.strip() or Path(source).name != source:
        raise CustomSongError(
            f"{path.name}: source {json.dumps(source)} is not the name of a file "
            f"in {id}/: a package's {MML} or {SPC}, or a track's recording"
        )
    return source


def _is_package(source: str) -> bool:
    return Path(source).suffix.lower() in (MML, SPC)


def _belong(keys: Sequence[str]) -> str:
    """Keys as a refusal says whose they are: ``echo belongs``."""
    return f"{' and '.join(keys)} belong{'s' if len(keys) == 1 else ''}"


def _package(path: Path, id: str, name: str, source: str, held: dict) -> CustomSong:
    """The package ``held`` declares (:func:`parse`), its keys of the
    earlier form left out."""
    if found := [key for key in TRACK_KEYS if key in held]:
        raise CustomSongError(
            f"{path.name}: {_belong(found)} to a track, and {source} is a package"
        )
    samples = held.get("samples")
    if samples is not None and (not isinstance(samples, str) or not samples.strip()):
        raise CustomSongError(
            f"{path.name}: samples is not the name of a folder of shared samples"
        )
    known = (*KEYS, *MOVED_KEYS)
    return CustomSong(
        id,
        name,
        source,
        samples=samples,
        extra={key: value for key, value in held.items() if key not in known},
    )


def _flag(path: Path, held: dict, key: str) -> bool:
    """``held``'s ``key``, ``false`` when absent, refused by name when it is
    neither true nor false."""
    value = held.get(key, False)
    if type(value) is not bool:
        raise CustomSongError(
            f"{path.name}: {key} {json.dumps(value)} is neither true nor false"
        )
    return value


def _entries(path: Path, written: object) -> tuple[int, ...]:
    """``give_up_sounds``' entries, ascending, refused by name when it is
    not a list of distinct ``$`` and two hex digits."""
    found = _hexes(written)
    if found is None:
        raise CustomSongError(
            f"{path.name}: give_up_sounds {json.dumps(written)} is not a list of "
            'distinct directory entries, each a $ and two hex digits: ["$14"]'
        )
    return found


def _settings(path: Path, held: dict) -> tuple[int, ...]:
    """``held``'s ``settings``, ascending, none when absent, refused by name
    when they are not a list of distinct :data:`SETTINGS`."""
    listed = held.get("settings", [])
    found = _hexes(listed)
    if found is None or not set(found) <= set(SETTINGS):
        raise CustomSongError(
            f"{path.name}: settings {json.dumps(listed)} is not a list of distinct "
            f"settings from {_span(HEADER_SETTINGS)} or {_span(ADDED_SETTINGS)}, "
            'each a $ and two hex digits: ["$0E"]'
        )
    return found


def _span(settings: Sequence[int]) -> str:
    """A run of settings as a refusal says it: ``$00 to $0F``."""
    return f"{spelled(settings[0])} to {spelled(settings[-1])}"


def _hexes(written: object) -> tuple[int, ...] | None:
    """The values of a list of distinct ``$`` and two hex digits, ascending;
    ``None`` for anything else."""
    if not isinstance(written, list):
        return None
    found = [_HEX.fullmatch(one) if isinstance(one, str) else None for one in written]
    values = {int(one[1], 16) for one in found if one is not None}
    return None if len(values) != len(written) else tuple(sorted(values))


def _echo(path: Path, named: str, written: object) -> str | int:
    """An echo, ``named`` as a refusal says which: refused by name when it is
    neither of its words nor a delay."""
    if written in (AS_WRITTEN, NO_ECHO) or (
        type(written) is int and written in ECHO_DELAYS
    ):
        return written
    raise CustomSongError(
        f'{path.name}: {named} {json.dumps(written)} is not "{AS_WRITTEN}", '
        f'"{NO_ECHO}" or a delay from 0 to 15'
    )


def _track(path: Path, id: str, name: str, source: str, held: dict) -> CustomSong:
    """The track ``held`` declares: refused by name for a package's key or a
    song set's, a loop that is neither a sample nor "none", and a volume past
    0-255."""
    if found := [key for key in ID_KEYS if key in held]:
        raise CustomSongError(
            f"{path.name}: {_belong(found)} to a song set: name the track in a "
            "song set's slot, and the set gives it its music IDs"
        )
    for keys, what in ((PACKAGE_KEYS, "a package"), (SET_OWN_KEYS, "a song set")):
        if found := [key for key in keys if key in held]:
            raise CustomSongError(
                f"{path.name}: {_belong(found)} to {what}, and {source} is a "
                "track's recording"
            )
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
        extra={key: value for key, value in held.items() if key not in KEYS},
        loop=None if loop == NO_LOOP else loop,
        volume=volume,
    )


def read_text(path: Path) -> str:
    """``path``'s text, refused by name when it is not UTF-8."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise CustomSongError(f"{path.name} is not UTF-8 text: {error}") from None


def read(path: Path) -> CustomSong:
    """The song in file ``path`` (:func:`parse`)."""
    return parse(path, read_text(path))


def text(song: CustomSong) -> str:
    """``song`` as its file holds it: its keys, then the ones kept."""
    held: dict[str, object] = {"name": song.name, "source": song.source}
    if song.track:
        held["loop"] = NO_LOOP if song.loop is None else song.loop
        held["volume"] = song.volume
    elif song.samples is not None:
        held["samples"] = song.samples
    held.update(song.extra)
    return json.dumps(held, indent=2, ensure_ascii=False) + "\n"


def write(folder: Path, song: CustomSong) -> Path:
    """Write ``song`` to its file in the music folder ``folder``; that
    file."""
    path = folder / song.filename
    path.write_text(text(song), encoding="utf-8", newline="\n")
    return path


def is_song_file(path: Path) -> bool:
    """Whether ``path`` is a song's file by its name: a ``.json`` that is no
    set's (:data:`SET_SUFFIX`) nor :data:`ITEM_LOCKS_FILE`."""
    return (
        path.suffix == SUFFIX
        and not path.name.endswith(SET_SUFFIX)
        and path.name != ITEM_LOCKS_FILE
    )


def read_folder(folder: Path) -> tuple[CustomSong, ...]:
    """The songs of the music folder ``folder``, by id: each ``.json`` in it
    that is a song's (:func:`is_song_file`). A missing folder holds none."""
    if not folder.is_dir():
        return ()
    return tuple(
        sorted(
            (read(path) for path in folder.iterdir() if is_song_file(path)),
            key=lambda song: song.id,
        )
    )


def checked(
    songs: Iterable[CustomSong], sets: Iterable[SongSet] = ()
) -> tuple[CustomSong, ...]:
    """``songs``, refused by name when two of ``sets`` play for one setting,
    a bound template's (:attr:`Template.bound`) counted as its set's, when two
    sets are on one bound template, when a set's slot names no song of
    ``songs``, and when a set names a track it cannot play
    (:func:`_check_track`)."""
    held = tuple(songs)
    groups = tuple(sets)
    by_template: dict[str, list[str]] = {}
    for group in groups:
        if TEMPLATES[group.template].bound:
            by_template.setdefault(group.template, []).append(group.filename)
    for template, files in by_template.items():
        if len(files) > 1:
            raise CustomSongError(
                f"{' and '.join(files)} are both on the {TEMPLATES[template].name} "
                f"template, which plays one set for {TEMPLATES[template].serves}"
            )
    by_setting: dict[int, list[str]] = {}
    for group in groups:
        for setting in group.sent_for:
            by_setting.setdefault(setting, []).append(group.filename)
    for setting, files in sorted(by_setting.items()):
        if len(files) > 1:
            raise CustomSongError(
                f"{' and '.join(files)} both play for setting {spelled(setting)}: "
                "a setting has one song"
            )
    by_id = {song.id: song for song in held}
    for group in groups:
        for key, id in group.cast().items():
            if id is not None and id not in by_id:
                raise CustomSongError(
                    f"{group.filename}: slot {key} names {id}, and the music folder "
                    f"has no song {id}{SUFFIX}"
                )
        _check_track(group, by_id)
    return held


def _check_track(group: SongSet, songs: Mapping[str, CustomSong]) -> None:
    """Refuse by name a track of ``songs`` that ``group`` cannot play: one on
    a bound template, a second, one with an echo, and beside other slots one
    that another slot plays too, as the MSU-1 plays one song ID a setting as a
    track (:mod:`yi_tools.msu_music`)."""
    named = [key for key, id in group.slots.items() if id in songs and songs[id].track]
    if not named:
        return
    slot = named[0]
    track = songs[group.slots[slot]]
    template = TEMPLATES[group.template]
    if template.bound:
        raise CustomSongError(
            f"{group.filename}: slot {slot} names {track.filename}, a track, and a "
            f"set on the {template.name} template plays AddmusicK songs alone"
        )
    if len(named) > 1:
        raise CustomSongError(
            f"{group.filename}: slots {' and '.join(named)} each name a track, and "
            "a set has at most one"
        )
    if slot in group.echo:
        raise CustomSongError(
            f"{group.filename}: echo has {slot}, which names {track.filename}, a "
            "track: a recording has no echo"
        )
    if only_track(group, songs):
        return
    others = [key for key, id in group.cast().items() if id == track.id and key != slot]
    if others:
        raise CustomSongError(
            f"{group.filename}: {_plays(others)} the song of slot {slot}, "
            f"{track.filename}, a track, which plays for one slot alone: give "
            f"{others[0] if len(others) == 1 else 'each'} a song of its own"
        )


def _plays(slots: Sequence[str]) -> str:
    """Slots as a refusal says what they play: ``slot kamek plays``."""
    if len(slots) == 1:
        return f"slot {slots[0]} plays"
    return f"slots {', '.join(slots[:-1])} and {slots[-1]} play"


def track_slot(group: SongSet, songs: Mapping[str, CustomSong]) -> str | None:
    """The slot of ``group`` that names a track, its songs by id in
    ``songs``; ``None`` when none does."""
    return next(
        (key for key, id in group.slots.items() if id in songs and songs[id].track),
        None,
    )


def only_track(group: SongSet, songs: Mapping[str, CustomSong]) -> bool:
    """Whether ``group`` gives one slot, a track: every other slot is then
    its template's stock song, whatever :meth:`SongSet.cast` says of it, and
    nothing of it is on the sound chip."""
    return len(group.slots) == 1 and track_slot(group, songs) is not None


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


# --- Sets ---------------------------------------------------------------------

#: The suffix of a set's file: ``<id>.set.json``, which no song's file or
#: package folder can be named, as a song's id holds no ``.``.
SET_SUFFIX = ".set.json"
#: The keys a set on a bound template's file has not: it plays for no music
#: ID, and its set keeps no global pack or keeps it whole.
BOUND_KEYS = ("settings", "give_up_sounds")
#: The keys a set's file has.
SET_KEYS = (
    "name",
    "template",
    "settings",
    "slots",
    "echo",
    "downsample",
    "give_up_sounds",
)


@dataclass(frozen=True)
class SongSet:
    """A sound set of the songs that fill one template's slots
    (:data:`TEMPLATES`): its own row and stream, which the music IDs
    :attr:`settings` load."""

    #: The file's name before :data:`SET_SUFFIX`.
    id: str
    name: str
    template: str
    #: The music settings that load it, ascending; possibly none.
    settings: tuple[int, ...]
    #: Each slot the file gives, by key: an imported song's id, or
    #: ``"=<key>"`` for the song of another slot. A slot left out takes its
    #: template's default (:meth:`cast`).
    slots: Mapping[str, str] = field(default_factory=dict)
    #: The echo of each slot that names a song and does not play it as
    #: written, by key: :data:`NO_ECHO`, or the longest delay it may have
    #: (:meth:`echo_of`).
    echo: Mapping[str, str | int] = field(default_factory=dict)
    #: Whether its songs' largest samples are halved until the set fits.
    downsample: bool = False
    #: The global pack's directory entries whose samples' memory it takes,
    #: ascending.
    give_up_sounds: tuple[int, ...] = ()
    #: The file's keys this module does not read, kept as they were.
    extra: Mapping[str, object] = field(default_factory=dict)

    @property
    def filename(self) -> str:
        return f"{self.id}{SET_SUFFIX}"

    @property
    def set(self) -> int:
        """The stock setting whose set it is placed for: its template's."""
        return TEMPLATES[self.template].setting

    @property
    def sent_for(self) -> tuple[int, ...]:
        """The settings whose upload sends its row: the music IDs that load
        it, or a bound template's setting (:attr:`Template.bound`)."""
        held = TEMPLATES[self.template]
        return (held.setting,) if held.bound else self.settings

    def cast(self) -> dict[str, str | None]:
        """Each slot of its template, in order, with the id of the song it
        plays, ``None`` for one that keeps the route's song (:data:`KEPT`):
        an alias followed to the song it names, a slot left out given its
        template's default."""
        return {
            key: song for key, (song, _) in _cast(self.template, self.slots).items()
        }

    def via(self, key: str) -> str | None:
        """The slot whose song slot ``key`` plays by alias, ``None`` for one
        that names its own song or keeps the route's."""
        return _cast(self.template, self.slots)[key][1]

    def echo_of(self, key: str) -> str | int | None:
        """The echo of the song slot ``key`` plays, an alias's the slot's
        that names the song; ``None`` for one that keeps the route's song."""
        song = self.cast()[key]
        return None if song is None else self.song_echo(song)

    def song_echo(self, id: str) -> str | int:
        """The echo of the song ``id``, which every slot that names it
        gives."""
        named = next(key for key, song in self.slots.items() if song == id)
        return self.echo.get(named, AS_WRITTEN)


def _cast(
    template: str, given: Mapping[str, str]
) -> dict[str, tuple[str | None, str | None]]:
    """Each slot of ``template``'s, with the song id it plays (``None`` for
    :data:`KEPT`) and the first slot an alias led it to; :class:`ValueError`
    for a slot with no song and no default, an alias to a slot the template
    lacks, and aliases that lead back to themselves."""
    held = TEMPLATES[template]
    keys = [one.key for one in held.slots]
    found: dict[str, tuple[str | None, str | None]] = {}
    for slot in held.slots:
        seen = [slot.key]
        first = None
        key = slot.key
        while True:
            written = key in given
            value = given[key] if written else held.slot(key).default
            if value is None:
                raise ValueError(
                    f"slots gives {key} no song, and the {held.name} template plays "
                    "none in its place"
                )
            if not written and value == KEPT:
                found[slot.key] = (None, first)
                break
            if not value.startswith("="):
                found[slot.key] = (value, first)
                break
            target = value[1:]
            if target not in keys:
                raise ValueError(
                    f"slot {key} plays {json.dumps(value)}, and the {held.name} "
                    f"template has no slot {target}"
                )
            if target in seen:
                raise ValueError(
                    f"slots {' -> '.join([*seen, target])} play each other's song, "
                    "and none names one"
                )
            seen.append(target)
            first = first or target
            key = target
    return found


def set_id(path: Path) -> str:
    """The id a set file's name says, refused by name when it is not
    letters, digits, ``-`` and ``_`` before :data:`SET_SUFFIX`."""
    stem = path.name[: -len(SET_SUFFIX)] if path.name.endswith(SET_SUFFIX) else ""
    if not _ID.fullmatch(stem):
        raise CustomSongError(
            f"{path.name} is not named as a set: letters, digits, - and _ before "
            f"{SET_SUFFIX}, such as castle-bosses{SET_SUFFIX}"
        )
    return stem


def parse_set(path: Path, text: str) -> SongSet:
    """The set ``text`` holds, ``path`` its file: refused by name for a file
    that is not a JSON object, a name that is not one line of text, a
    template that is not one of :data:`TEMPLATES`, settings that are not
    distinct :data:`SETTINGS`, slots that are not an
    object of the template's slot keys each naming a song's id or
    ``"=<slot>"``, a slot with no song and no default, an alias to a slot
    the template lacks or one that leads back to itself, an echo
    :func:`_echoes` refuses, a downsample that is neither true nor false, a
    give_up_sounds that is not a list of entries, on a bound template
    (:attr:`Template.bound`) any of :data:`BOUND_KEYS`, and the earlier form's
    deny_items."""
    return _set(path, json_object(path, text))


def _set(path: Path, held: dict) -> SongSet:
    """The set ``held`` declares (:func:`parse_set`)."""
    id = set_id(path)
    if "deny_items" in held:
        raise CustomSongError(
            f"{path.name}: deny_items belongs in {ITEM_LOCKS_FILE}, by music ID: "
            f"the file is in an earlier form, which `{MIGRATE_COMMAND}` converts"
        )
    name = _name(path, held)
    template = held.get("template")
    if template not in TEMPLATES:
        listed = ", ".join(f'"{key}"' for key in TEMPLATES)
        raise CustomSongError(
            f"{path.name}: template {json.dumps(template)} is not one of {listed}"
        )
    if TEMPLATES[template].bound:
        if found := [key for key in BOUND_KEYS if key in held]:
            raise CustomSongError(
                f"{path.name}: the {TEMPLATES[template].name} template plays for "
                f"{TEMPLATES[template].serves} alone, and {' and '.join(found)} "
                "belong to a set that music IDs load"
            )
    settings = _settings(path, held)
    keys = [one.key for one in TEMPLATES[template].slots]
    given = _by_slot(path, template, held, "slots", "song ids")
    for key, value in given.items():
        if not isinstance(value, str) or not (
            _ID.fullmatch(value) or value.startswith("=")
        ):
            raise CustomSongError(
                f"{path.name}: slot {key} plays {json.dumps(value)}, which is "
                "neither a song's id nor \"=\" and another slot's key"
            )
    try:
        _cast(template, given)
    except ValueError as why:
        raise CustomSongError(f"{path.name}: {why}") from None
    return SongSet(
        id,
        name,
        template,
        settings,
        {key: given[key] for key in keys if key in given},
        _echoes(path, template, given, held),
        downsample=_flag(path, held, "downsample"),
        give_up_sounds=_entries(path, held.get("give_up_sounds", [])),
        extra={key: value for key, value in held.items() if key not in SET_KEYS},
    )


def _by_slot(path: Path, template: str, held: dict, name: str, what: str) -> dict:
    """``held``'s ``name``, an object of slot keys and ``what``, empty when
    absent: refused by name when it is not one, or has a key ``template``
    lacks."""
    given = held.get(name, {})
    if not isinstance(given, dict):
        raise CustomSongError(
            f"{path.name}: {name} is not an object of slot keys and {what}"
        )
    keys = [one.key for one in TEMPLATES[template].slots]
    for key in given:
        if key not in keys:
            raise CustomSongError(
                f"{path.name}: {name} has {json.dumps(key)}, which the "
                f"{TEMPLATES[template].name} template has not: {', '.join(keys)}"
            )
    return given


def _echoes(
    path: Path, template: str, slots: Mapping[str, str], held: dict
) -> dict[str, str | int]:
    """The set's ``echo``, without the slots played as written, in the
    template's order: refused by name for a slot that names no song itself
    (an alias, a default), a value that is neither word nor a delay, and two
    slots that name one song and not one echo, which would be two copies of
    it."""
    given = _by_slot(path, template, held, "echo", "echoes")
    for key, value in given.items():
        if slots.get(key, "=").startswith("="):
            raise CustomSongError(
                f"{path.name}: echo has {key}, a slot that names no song of its own"
            )
        _echo(path, f"echo of {key}", value)
    first: dict[str, str] = {}
    found = {}
    for slot in TEMPLATES[template].slots:
        song = slots.get(slot.key, "=")
        if song.startswith("="):
            continue
        echo = given.get(slot.key, AS_WRITTEN)
        other = first.setdefault(song, slot.key)
        if echo != given.get(other, AS_WRITTEN):
            raise CustomSongError(
                f"{path.name}: slots {other} and {slot.key} both name {song}, with "
                f"different echo: give them one echo, or have {slot.key} play "
                f'"={other}"'
            )
        if echo != AS_WRITTEN:
            found[slot.key] = echo
    return found


def read_set(path: Path) -> SongSet:
    """The set in file ``path`` (:func:`parse_set`)."""
    return parse_set(path, read_text(path))


def set_text(group: SongSet) -> str:
    """``group`` as its file holds it: its keys, then the ones kept."""
    held: dict[str, object] = {
        "name": group.name,
        "template": group.template,
        "settings": [spelled(setting) for setting in group.settings],
        "slots": dict(group.slots),
        "echo": {k: echo for k, echo in group.echo.items() if echo != AS_WRITTEN},
        "downsample": group.downsample,
        "give_up_sounds": [spelled(entry) for entry in group.give_up_sounds],
    }
    if TEMPLATES[group.template].bound:
        for key in BOUND_KEYS:
            del held[key]
    held.update(group.extra)
    return json.dumps(held, indent=2, ensure_ascii=False) + "\n"


def write_set(folder: Path, group: SongSet) -> Path:
    """Write ``group`` to its file in the music folder ``folder``; that
    file."""
    path = folder / group.filename
    path.write_text(set_text(group), encoding="utf-8", newline="\n")
    return path


def read_sets(folder: Path) -> tuple[SongSet, ...]:
    """The sets of the music folder ``folder``, by id: each file named
    ``<id>.set.json``. A missing folder holds none."""
    if not folder.is_dir():
        return ()
    return tuple(
        sorted(
            (
                read_set(path)
                for path in folder.iterdir()
                if path.name.endswith(SET_SUFFIX)
            ),
            key=lambda group: group.id,
        )
    )


# --- The earlier form ---------------------------------------------------------

#: The entries ``"give_up_sounds": true`` gave up: the global pack's last
#: four.
GIVEN_UP = (0x14, 0x15, 0x16, 0x17)


def migrate(folder: Path) -> tuple[Path, ...]:
    """Rewrite the music folder ``folder`` from the earlier form, where a
    package's file held its own settings and a set's its music IDs' item locks,
    into this one; the files written, none for a folder already in it.

    - A package's file keeps its own keys. Its echo goes to every slot that
      names the song and has none; with music IDs, its settings become a
      Level set of the one song, named as it, ``<id>.set.json``
      (``<id>-level`` when that is taken, then ``<id>-level-2``, ...).
    - ``give_up_sounds`` given as ``true`` or ``false`` becomes a list.
    - The music IDs ``deny_items`` locks (:func:`_earlier_denied`) become
      :data:`ITEM_LOCKS_FILE`'s, one it has already keeping its own.

    Every file is read before any is written: one that breaks a rule is
    refused by name and leaves the folder as it was."""
    if not folder.is_dir():
        return ()
    # It imports this module.
    from yi_tools.item_locks import LOCKED, read_locks, write_locks

    held_locks = read_locks(folder)
    denied: set[int] = set()
    paths = sorted(folder.glob(f"*{SUFFIX}"))
    sets: dict[str, SongSet] = {}
    changed: set[str] = set()
    for path in paths:
        if not path.name.endswith(SET_SUFFIX):
            continue
        held = json_object(path, read_text(path))
        earlier = "deny_items" in held
        items = held.pop("deny_items", False)
        given = held.get("give_up_sounds")
        if type(given) is bool:
            held["give_up_sounds"] = _earlier_entries(given)
        group = _set(path, held)
        sets[group.id] = group
        denied.update(_earlier_denied(path, items, group.settings))
        if earlier or type(given) is bool:
            changed.add(group.id)
    songs = []
    for path in paths:
        if not is_song_file(path):
            continue
        found = _earlier(path, read_text(path))
        if found is None:
            continue
        song, own, items = found
        denied.update(items)
        songs.append(song)
        echo = own.echo.get(SONG_SLOT.key, AS_WRITTEN)
        if echo != AS_WRITTEN:
            for id, group in sets.items():
                named = [
                    key
                    for key, played in group.slots.items()
                    if played == song.id and key not in group.echo
                ]
                if named:
                    sets[id] = replace(
                        group, echo={**group.echo, **dict.fromkeys(named, echo)}
                    )
                    changed.add(id)
        if own.settings:
            own = replace(own, id=_free_id(song.id, sets))
            sets[own.id] = own
            changed.add(own.id)
    locks = dict.fromkeys(sorted(denied), LOCKED) | held_locks
    return (
        # First: a set's file written says its own no more.
        *([write_locks(folder, locks)] if locks != held_locks else ()),
        *(write_set(folder, sets[id]) for id in sorted(changed)),
        *(write(folder, song) for song in songs),
    )


def _free_id(id: str, taken: Iterable[str]) -> str:
    """``id``, or the first of ``<id>-level``, ``<id>-level-2``, ... that no
    set of ``taken`` has, in any case: file names may ignore it."""
    held = {one.lower() for one in taken}
    found, n = id, 1
    while found.lower() in held:
        found = f"{id}-level" if n == 1 else f"{id}-level-{n}"
        n += 1
    return found


def _earlier_denied(
    path: Path, given: object, settings: Sequence[int]
) -> tuple[int, ...]:
    """The music IDs ``deny_items`` locked in an earlier file whose
    ``settings`` are given: with ``true`` every one of :data:`OWN_SETTINGS`,
    with ``false`` none, or the ones a list names, refused by name for
    anything else."""
    own = tuple(s for s in settings if s in OWN_SETTINGS)
    if type(given) is bool:
        return own if given else ()
    found = _hexes(given)
    if found is None or not set(found) <= set(own):
        raise CustomSongError(
            f"{path.name}: deny_items {json.dumps(given)} is neither true, false "
            "nor a list of those of its settings no stock level uses"
        )
    return found


def _earlier(
    path: Path, text: str
) -> tuple[CustomSong, SongSet, tuple[int, ...]] | None:
    """The package of a file of the earlier form, its settings as a Level set
    of it under its own id, and the music IDs it locks the pause menu's items
    on; ``None`` for a file of this form.

    A package's ``set``, the stock setting it was built on, is its
    ``deny_items`` on ``$0E`` and ``$0F`` where that setting's stock item flag
    is set. A ``setting`` is ``settings`` of it."""
    id = song_id(path)
    held = json_object(path, text)
    source = _source(path, id, held)
    if not _is_package(source) or not any(key in held for key in MOVED_KEYS):
        parse(path, text)
        return None
    if "setting" in held:
        if "settings" in held:
            raise CustomSongError(
                f"{path.name}: setting and settings are both given; settings "
                "lists every setting that plays it"
            )
        setting = _setting(path, "setting", held.pop("setting"), HEADER_SETTINGS)
        held["settings"] = [spelled(setting)]
    name = _name(path, held)
    song = _package(path, id, name, source, held)
    template = held.get("template", LEVEL)
    if template != LEVEL:
        raise CustomSongError(
            f"{path.name}: template {json.dumps(template)} is not a song's own: "
            f'"{LEVEL}"'
        )
    settings = _settings(path, held)
    if "set" in held:
        set_ = _setting(path, "set", held["set"], STOCK_SETTINGS)
        if found := [key for key in ("template", "deny_items") if key in held]:
            raise CustomSongError(
                f"{path.name}: set and {' and '.join(found)} are both given, and "
                f"{' and '.join(found)} replaced set: remove set"
            )
        held["deny_items"] = bool(STOCK_ITEM_DENIAL[set_])
    denied = _earlier_denied(path, held.get("deny_items", False), settings)
    echo = _echo(path, "echo", held.get("echo", AS_WRITTEN))
    given = held.get("give_up_sounds", [])
    own = SongSet(
        id,
        name,
        LEVEL,
        settings,
        {SONG_SLOT.key: id},
        {} if echo == AS_WRITTEN else {SONG_SLOT.key: echo},
        downsample=_flag(path, held, "downsample"),
        give_up_sounds=_entries(
            path, _earlier_entries(given) if type(given) is bool else given
        ),
    )
    return song, own, denied


def _earlier_entries(given: bool) -> list[str]:
    """What ``give_up_sounds`` given as ``true`` or ``false`` meant."""
    return [spelled(entry) for entry in GIVEN_UP] if given else []
