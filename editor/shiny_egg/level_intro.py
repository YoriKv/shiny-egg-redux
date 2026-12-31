"""The numbers of Yoshi's movement the level intro runs on: his jump onto the
entrance of a level entered from the world map (``docs/yi/yoshi-movement.md``
"The level intro").

:data:`NUMBERS` is each number that moves him in it, and :func:`written` the
patch set that gives a built ROM's image some of them. The emulator behind the
canvas enters its base level by the intro, so its ROM has the original game's
in memory, whatever the project's are: a project's could leave it without a
level (:mod:`shiny_egg.emu.session`).

What the project's own do is found by running them: the canvas's child enters
1-1 on them (``Session.check_intro``), and :func:`missed` rules on where Yoshi
is as the player gets control, against where the original game's numbers put
him.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum

from shiny_egg.yoshi_preview import place
from yi_tools.rom_map import rom_offset
from yi_tools.yoshi_modes import TABLES, VALUES, Table, Tables, Value


@dataclass(frozen=True)
class IntroNumber:
    """One number the intro runs on: a mode's setting, the default's, or the
    first cell of a ground table, which is flat normal ground's in the
    table's first column."""

    setting: Value | Table
    #: The original game's.
    original: int


_SETTINGS = {one.id: one for one in (*VALUES, *TABLES)}
NUMBERS = (
    IntroNumber(_SETTINGS["gravity_held"], 0x28),
    IntroNumber(_SETTINGS["fall_speed_limit"], 0x400),
    IntroNumber(_SETTINGS["max_speed"], 0x300),
    IntroNumber(_SETTINGS["coast_speed"], 0),
    IntroNumber(_SETTINGS["friction"], -0x20),
)
#: The original game's, in the order of :data:`NUMBERS`.
ORIGINAL = tuple(one.original for one in NUMBERS)


def written(
    image: bytes, names: Mapping[str, int], numbers: Sequence[int] = ORIGINAL
) -> dict[int, bytes]:
    """The patch set, by headerless ROM offset, that gives ``image``, a built
    ROM with the labels ``names``, ``numbers`` for :data:`NUMBERS`. An
    instruction that is not the build's is left as it is
    (:func:`shiny_egg.yoshi_preview.place`)."""
    found: dict[int, bytes] = {}
    for one, number in zip(NUMBERS, numbers, strict=True):
        if isinstance(one.setting, Table):
            at = rom_offset(names[one.setting.label])
            found[at] = number.to_bytes(2, "little", signed=True)
        else:
            found |= place(image, names, one.setting, number)
    return found


def intro_numbers(values: Sequence[int], tables: Tables) -> tuple[int, ...]:
    """:data:`NUMBERS` of the default mode's ``values`` and the ground
    ``tables``."""
    return tuple(
        tables[TABLES.index(one.setting)][0]
        if isinstance(one.setting, Table)
        else values[VALUES.index(one.setting)]
        for one in NUMBERS
    )


def changed_settings(numbers: Sequence[int]) -> tuple[str, ...]:
    """The names of the settings whose number, of ``numbers``, is not the
    original game's."""
    return tuple(
        f"{one.setting.name} on flat Normal ground"
        if isinstance(one.setting, Table)
        else one.setting.name
        for one, number in zip(NUMBERS, numbers, strict=True)
        if number != one.original
    )


# -- where he ends ---------------------------------------------------------------

#: Frames watched from the one that gives the player control, no button held:
#: driven off the level's edge, he dies within them.
WATCHED_FRAMES = 90
#: The pixels from the original game's place he may stand at. Of the numbers
#: that leave him standing in every level the map enters, the farthest puts him
#: 33 away in 1-1.
NEAR = 40


class Miss(Enum):
    """How he missed the entrance."""

    DIED = "died"
    AIRBORNE = "airborne"
    AWAY = "away"


@dataclass(frozen=True)
class Place:
    """Yoshi as the player gets control: his position in pixels, whether he is
    in the air, and whether he dies within :data:`WATCHED_FRAMES`."""

    x: int
    y: int
    airborne: bool
    dies: bool


@dataclass(frozen=True)
class Missed:
    """The entrance missed: how, and how many pixels to the right of it he
    was, negative to the left."""

    how: Miss
    right: int


def missed(found: Place, original: Place) -> Missed | None:
    """How ``found`` misses the entrance the original game's numbers put him
    at, ``original``; ``None`` where he stands at it."""
    right = found.x - original.x
    if found.dies and not original.dies:
        return Missed(Miss.DIED, right)
    if found.airborne and not original.airborne:
        return Missed(Miss.AIRBORNE, right)
    if max(abs(right), abs(found.y - original.y)) > NEAR:
        return Missed(Miss.AWAY, right)
    return None
