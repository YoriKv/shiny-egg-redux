"""A project's BG scroll settings, as the BG Scroll Settings window edits them:
how fast Layers 2, 3 and 4 follow the camera in the levels whose header picks
each. :mod:`yi_tools.scroll_settings` is the format.

- :func:`read` reads them as Save would leave them, and :func:`stock` are the
  original game's, which a reset puts back.
- :func:`with_setting` answers the files an edit changes, by path, for one
  step of the project's history
  (:func:`shiny_egg.project_history.edit_files`).
- :func:`edited_bg2_rates` is what of an edit sprite art is asked for under.
- :func:`mode` is how a rate moves its layer, and :func:`across` and
  :func:`down` a rate in words.
- :func:`edited_names` name the settings whose rates are not the original
  game's, after the project's rates.
- :func:`notes` are what the game does with a setting beside its rates: its own
  code for one of them, and the levels whose tilesets change BG3's.

``docs/editor/scroll-settings.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from enum import Enum
from pathlib import Path, PurePosixPath

from shiny_egg.header import BG1_TILESET, BG3_TILESET
from shiny_egg.parallax import (
    CAMERA_BG3_TILESET,
    DRIFTING_ACROSS_TILESET,
    DRIFTING_TILESET,
    STILL_BG3_X_TILESET,
    STILL_BG3_Y_TILESET,
)
from shiny_egg.project import Project
from shiny_egg.sprite_art import BUILT_RATES
from shiny_egg.wording import levels_named
from shiny_egg.workspace import Reads
from yi_tools import scroll_settings as model
from yi_tools.scroll_settings import (
    BG2_X,
    BG2_Y,
    BG3_Y,
    FOLLOW,
    STILL,
    WITH_CAMERA,
    WORD,
    Setting,
    Settings,
    follows_camera,
    signed,
    word,
)

#: The settings' file, overlay-relative.
FILE = Path(model.FILE)


def _posix(read: Callable[[Path], bytes]) -> Callable[[PurePosixPath], bytes]:
    return lambda path: read(Path(path))


def read(reads: Reads) -> Settings:
    """The project's settings as ``reads`` has their file; one that cannot be
    read as them is a :class:`~yi_tools.scroll_settings.ScrollSettingsError`."""
    return model.read(_posix(reads.read_file))


def stock(project: Project) -> Settings:
    """The original game's settings."""
    return model.read(_posix(project.stock))


def files(reads: Reads, settings: Settings) -> dict[Path, str]:
    """The files that change as the project's settings become ``settings``, by
    path."""
    written = model.files(settings, _posix(reads.read_file))
    return {Path(path): text for path, text in written.items()}


def with_setting(reads: Reads, number: int, setting: Setting) -> dict[Path, str]:
    """The files' changes that make setting ``number`` ``setting``."""
    held = read(reads)
    return files(reads, (*held[:number], setting, *held[number + 1 :]))


def edited_bg2_rates(shown: bytes, built: bytes, number: int) -> bytes:
    """BG2's X and Y rates in setting ``number`` of ``shown``, the tables'
    bytes, as sprite art is asked for under them: none where ``built`` has the
    same (:data:`~shiny_egg.sprite_art.BUILT_RATES`)."""
    now, then = (
        b"".join(
            word(data, table, number).to_bytes(WORD, "little")
            for table in (BG2_X, BG2_Y)
        )
        for data in (shown, built)
    )
    return BUILT_RATES if now == then else now


# -- a rate ------------------------------------------------------------------------


class Mode(Enum):
    """How a rate moves its layer."""

    STILL = "Still"
    RATE = "Rate"
    FOLLOW = "Follows Camera"


#: The modes each axis has.
MODES = {"X": (Mode.STILL, Mode.RATE), "Y": (Mode.STILL, Mode.RATE, Mode.FOLLOW)}


def mode(axis: str, rate: int) -> Mode:
    """``rate``'s mode on ``axis``: on Y the top bit is the camera's Y, on X a
    rate below 0."""
    if rate == STILL:
        return Mode.STILL
    return Mode.FOLLOW if axis == "Y" and follows_camera(rate) else Mode.RATE


def in_mode(axis: str, wanted: Mode, original: int) -> int:
    """The rate that puts ``axis`` in mode ``wanted``: a rate starts as
    ``original``, the original game's, where that is one, else at the
    camera's speed."""
    if wanted is Mode.STILL:
        return STILL
    if wanted is Mode.FOLLOW:
        return FOLLOW
    return original if mode(axis, original) is Mode.RATE else WITH_CAMERA


def multiplier(rate: int) -> float:
    """``rate`` as the part of the camera's speed it is."""
    return signed(rate) / WITH_CAMERA


def from_multiplier(number: float) -> int:
    """The rate nearest ``number`` times the camera's speed."""
    return round(number * WITH_CAMERA) & 0xFFFF


#: A speed's words, by its rate.
_SPEEDS = {
    0x0000: "not at all",
    0x0100: "with the camera",
    0x0080: "at half the camera's speed",
    0x0040: "at a quarter of the camera's speed",
    0x0020: "at an eighth of the camera's speed",
}


def across(rate: int) -> str:
    """How an X rate scrolls its layer, as a clause."""
    speed = signed(rate)
    if speed == -WITH_CAMERA:
        return "at the camera's speed, the other way"
    size = abs(speed)
    said = _SPEEDS.get(size, f"at {size / WITH_CAMERA:.2g} times the camera's speed")
    return said if speed >= 0 else f"{said}, the other way"


def down(rate: int) -> str:
    """How a Y rate scrolls its layer, as a clause."""
    return _SPEEDS[WITH_CAMERA] if follows_camera(rate) else across(rate)


# -- a setting's name ---------------------------------------------------------------


def edited_names(reads: Reads) -> dict[int, str]:
    """The name of each setting whose BG2 or BG3 rates are not the original
    game's, by number, after the rates it has now (:func:`rates_name`). Any
    other keeps the header catalog's name, or the one from its levels."""
    shown = slice(BG3_Y + 1)
    return {
        number: rates_name(held)
        for number, (held, original) in enumerate(
            zip(read(reads), stock(reads.project), strict=True)
        )
        if held[shown] != original[shown]
    }


def rates_name(setting: Setting) -> str:
    """A setting named after its BG2 and BG3 rates as the header catalog
    names one: ``BG2 H/2 V/4, BG3 none``. BG4's are not in it."""
    return (
        f"BG2 {_layer_name(setting.bg2_x, setting.bg2_y)}, "
        f"BG3 {_layer_name(setting.bg3_x, setting.bg3_y)}"
    )


def _layer_name(x: int, y: int) -> str:
    if x == y == STILL:
        return "none"
    back = " reversed" if signed(x) < 0 else ""
    size = WITH_CAMERA if follows_camera(y) else y
    return f"H{_part(abs(signed(x)))}{back} V{_part(size)}"


def _part(size: int) -> str:
    """A rate of ``size`` after its axis: ``/2`` for half the camera's speed,
    ``x1.2`` for one that is no whole part of it."""
    if size == STILL:
        return " none"
    if WITH_CAMERA % size == 0:
        return f"/{WITH_CAMERA // size}"
    return f"x{size / WITH_CAMERA:.3g}"


# -- beside the rates --------------------------------------------------------------

#: The setting ``CODE_04FD67`` holds the camera's Y under, and the one the game
#: switches to itself (``docs/yi/bg23-rendering.md`` §5.1).
HELD_CAMERA = 0x0D
GAMES_OWN = 0x0F
HELD_CAMERA_SAID = (
    "The camera does not follow Yoshi up or down in a level with this setting. "
    "That is the game's code, not these rates."
)
GAMES_OWN_SAID = "The game also switches to this setting itself, as in the intro."
#: What a tileset changes of BG3's rates: the header field, its value and how
#: that reads after the levels holding one (``docs/yi/bg23-rendering.md``
#: §5.2).
TILESETS_SAID = (
    (
        BG1_TILESET,
        STILL_BG3_X_TILESET,
        "BG3's X rate is not used with BG1 tileset $03, which holds BG3 still "
        "across: {levels}.",
    ),
    (
        BG3_TILESET,
        STILL_BG3_Y_TILESET,
        "BG3's Y rate is not used with BG3 tileset $1C: {levels}.",
    ),
    (
        BG3_TILESET,
        CAMERA_BG3_TILESET,
        "BG3's rates are not used with BG3 tileset $2D, which moves BG3 with the "
        "camera: {levels}.",
    ),
    (
        BG3_TILESET,
        DRIFTING_ACROSS_TILESET,
        "BG3 also drifts across by itself with BG3 tileset $01, and its Y rate is "
        "not used: {levels}.",
    ),
    (
        BG3_TILESET,
        DRIFTING_TILESET,
        "BG3 also drifts by itself with BG3 tileset $1A: {levels}.",
    ),
)


def notes(number: int, held: Mapping[int, Sequence[int]]) -> tuple[str, ...]:
    """What the game does with setting ``number`` beside its rates, a sentence
    each: ``held`` are the header fields of each level using it."""
    said = []
    if number == HELD_CAMERA:
        said.append(HELD_CAMERA_SAID)
    if number == GAMES_OWN:
        said.append(GAMES_OWN_SAID)
    for field, tileset, sentence in TILESETS_SAID:
        levels = [level for level, one in sorted(held.items()) if one[field] == tileset]
        if levels:
            said.append(sentence.format(levels=levels_named(levels)))
    return tuple(said)
