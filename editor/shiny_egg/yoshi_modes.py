"""A project's Yoshi modes, as Project > Yoshi edits them: the default mode,
the added ones a level names by number, and the whole game's settings, which
every mode shares: numbers and the ground tables.
:mod:`yi_tools.yoshi_modes` is the format, the settings and their limits.

- :func:`read` and :func:`read_game` read them as Save would leave them, and
  :func:`stock` and :func:`stock_game` are the original game's, which a reset
  puts back.
- :func:`with_mode`, :func:`with_added`, :func:`without_mode` and
  :func:`with_game` each answer the files an edit changes, by path, for
  one step of the project's history
  (:func:`shiny_egg.project_history.edit_files`). A mode the build would
  refuse, or named as another is, is a
  :class:`~yi_tools.yoshi_modes.YoshiModesError` naming it.
- A level names its mode by number, so :func:`without_mode` rewrites the
  records file with it: the deleted mode's levels go to the default, and the
  numbers above it move down.
- :func:`missing_modes` are the levels naming a mode the project does not
  have, which the build refuses.

``docs/editor/yoshi.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from shiny_egg.level_settings import (
    RECORDS,
    every_loaded_yoshi_mode,
    read_settings,
    with_yoshi_modes,
)
from shiny_egg.project import Project
from shiny_egg.workspace import Reads
from yi_tools import yoshi_modes as model
from yi_tools.yoshi_modes import (
    GAME_FILE,
    MODE_BYTES,
    MODES,
    SLOPES,
    TABLES,
    VALUES_FILE,
    Mode,
    Table,
    Tables,
    Unit,
    Value,
    YoshiModesError,
)

#: The files the modes are, overlay-relative, the whole game's settings', and
#: both.
MODE_FILES = (Path(VALUES_FILE), Path(MODES))
GAME_FILES = (Path(GAME_FILE), *(Path(table.file) for table in TABLES))
FILES = (*MODE_FILES, *GAME_FILES)

#: The slopes the ground has, steepest falling to the right first, flat in the
#: middle (``docs/yi/yoshi-movement.md`` "On the ground"). The tables' other
#: slopes are never read.
FLAT = 0
REACHED = (12, 13, 14, 15, FLAT, 1, 2, 3, 4)
UNREACHED = tuple(slope for slope in range(SLOPES) if slope not in REACHED)

FRAMES_A_SECOND = 60


@dataclass(frozen=True)
class Modes:
    """A project's modes: the default, then the added ones, whose number is
    their place."""

    default: Mode
    added: tuple[Mode, ...] = ()

    @property
    def all(self) -> tuple[Mode, ...]:
        """Every mode, by number."""
        return (self.default, *self.added)

    @property
    def cost(self) -> int:
        """The bytes the added modes take of the default patch freespace."""
        return len(self.added) * MODE_BYTES


@dataclass(frozen=True)
class Game:
    """The whole game's settings: a number for each of
    :data:`~yi_tools.yoshi_modes.GAME_VALUES`, and the ground tables."""

    values: tuple[int, ...]
    tables: Tables


def _posix(read: Callable[[Path], bytes]) -> Callable[[PurePosixPath], bytes]:
    return lambda path: read(Path(path))


def read(reads: Reads) -> Modes:
    """The project's modes as ``reads`` has their files; a file that cannot
    be read as one is a :class:`~yi_tools.yoshi_modes.YoshiModesError`."""
    return Modes(*model.read(_posix(reads.read_file)))


def read_game(reads: Reads) -> Game:
    """The whole game's settings, as :func:`read`."""
    return _game(_posix(reads.read_file))


def _game(read: Callable[[PurePosixPath], bytes]) -> Game:
    return Game(model.read_game(read), model.read_tables(read))


def stock(project: Project) -> Mode:
    """The original game's default mode."""
    return model.read_default(_posix(project.stock))


def stock_game(project: Project) -> Game:
    """The original game's whole-game settings."""
    return _game(_posix(project.stock))


# -- the edits -------------------------------------------------------------------


def files(reads: Reads, modes: Modes) -> dict[Path, str]:
    """The files that change as the project's modes become ``modes``, by
    path."""
    names: set[str] = set()
    for mode in modes.all:
        if mode.name in names:
            raise YoshiModesError(f"there is already a Yoshi mode named {mode.name!r}")
        names.add(mode.name)
    written = model.files(modes.default, modes.added, _posix(reads.read_file))
    return {Path(path): text for path, text in written.items()}


def with_mode(reads: Reads, number: int, mode: Mode) -> dict[Path, str]:
    """The files' changes that make mode ``number`` ``mode``."""
    default, *added = read(reads).all
    if number:
        added[number - 1] = mode
    else:
        default = mode
    return files(reads, Modes(default, tuple(added)))


def with_added(reads: Reads, mode: Mode) -> dict[Path, str]:
    """The files' changes that add ``mode`` as the last."""
    modes = read(reads)
    return files(reads, Modes(modes.default, (*modes.added, mode)))


def without_mode(reads: Reads, number: int) -> dict[Path, str]:
    """The files' changes that delete the added mode ``number``: its levels
    are played in the default, and every level naming a mode after it names
    the same mode by its new number."""
    modes = read(reads)
    kept = (*modes.added[: number - 1], *modes.added[number:])
    written = files(reads, Modes(modes.default, kept))
    moved = {
        level: None if one.yoshi_mode == number else one.yoshi_mode - 1
        for level, one in read_settings(reads).items()
        if one.yoshi_mode is not None and one.yoshi_mode >= number
    }
    if moved:
        written[RECORDS] = with_yoshi_modes(reads, moved).decode("utf-8")
    return written


def with_game(reads: Reads, game: Game) -> dict[Path, str]:
    """The files' changes that make the whole game's settings ``game``."""
    read = _posix(reads.read_file)
    written = model.game_files(game.values, read) | model.table_files(game.tables, read)
    return {Path(path): text for path, text in written.items()}


def free_name(modes: Modes, base: str) -> str:
    """``base``, or with the first number from 2 no mode's name has."""
    names = {mode.name for mode in modes.all}
    name, number = base, 2
    while name in names:
        name, number = f"{base} {number}", number + 1
    return name


# -- the levels ------------------------------------------------------------------


def levels_in(reads: Reads, number: int) -> list[int]:
    """The levels whose setting names mode ``number``, whatever the
    features."""
    return [
        level
        for level, one in sorted(read_settings(reads).items())
        if one.yoshi_mode == number
    ]


def missing_modes(reads: Reads) -> dict[int, int]:
    """The Yoshi mode of each level that names one the project does not
    have, by level: none while Advanced level Yoshi settings is off, and none
    for modes that cannot be read, which the build refuses by name."""
    named = every_loaded_yoshi_mode(reads)
    if not named:
        return {}
    try:
        count = len(read(reads).added)
    except YoshiModesError:
        return {}
    return {level: number for level, number in named.items() if number > count}


# -- the numbers -------------------------------------------------------------------


def with_value(numbers: tuple[int, ...], at: int, number: int) -> tuple[int, ...]:
    """``numbers`` with the one at ``at`` made ``number``."""
    return (*numbers[:at], number, *numbers[at + 1 :])


def cells(table: Table, numbers: Sequence[int], ground: int, column: int) -> list[int]:
    """The numbers of a ground type's column of ``table``, by slope."""
    return [numbers[table.index(ground, slope, column)] for slope in range(SLOPES)]


def uniform(table: Table, numbers: Sequence[int], ground: int, column: int) -> bool:
    """Whether a ground type's column holds one number on every slope."""
    return len(set(cells(table, numbers, ground, column))) == 1


def with_cells(
    tables: Tables, table: int, ground: int, changed: Mapping[tuple[int, int], int]
) -> Tables:
    """``tables`` with ``changed``, a number by slope and column, in ground
    type ``ground`` of :data:`~yi_tools.yoshi_modes.TABLES`' ``table``."""
    numbers = list(tables[table])
    for (slope, column), number in changed.items():
        numbers[TABLES[table].index(ground, slope, column)] = number
    return (*tables[:table], tuple(numbers), *tables[table + 1 :])


def ground_row(tables: Tables, table: int, ground: int) -> dict[tuple[int, int], int]:
    """A ground type's numbers in ``table``, by slope and column, as
    :func:`with_cells` takes them."""
    held = TABLES[table]
    return {
        (slope, column): tables[table][held.index(ground, slope, column)]
        for slope in range(SLOPES)
        for column in range(len(held.columns))
    }


# -- the words -----------------------------------------------------------------------


def slope_name(slope: int) -> str:
    """A slope as a person reads it."""
    if slope in UNREACHED:
        return f"Slope {slope} (not used)"
    if slope == FLAT:
        return "Flat"
    steps, way = (
        (slope, "Rising") if slope < SLOPES // 2 else (SLOPES - slope, "Falling")
    )
    return f"{way} right, {steps}"


def pixels(number: int) -> str:
    """A speed's size in pixels a frame."""
    return f"{abs(number) / 256:.2f} pixels a frame"


def meaning(value: Value, number: int) -> str:
    """What ``number`` comes to in ``value``'s unit."""
    if value.unit is Unit.FRAMES:
        return f"{number / FRAMES_A_SECOND:.2f} seconds"
    if value.id == "jump_x_speed_limit":
        way = " either way"
    else:
        way = "" if not number else " upward" if number < 0 else " downward"
    each = ", added each frame" if value.unit is Unit.ADDED else ""
    return f"{pixels(number)}{way}{each}"


#: What each setting does, by its id.
TIPS = {
    "jump_speed": "The speed a jump starts with. A larger negative number jumps "
    "higher.",
    "jump_x_speed_limit": "Yoshi's horizontal speed is cut to this as he jumps.",
    "gravity_held": "How fast Yoshi falls faster while jump is held. Lower makes "
    "higher, floatier jumps.",
    "gravity_released": "How fast Yoshi falls faster once jump is let go. Higher "
    "makes a short tap a smaller jump.",
    "fall_speed_limit": "The fastest Yoshi falls. At or under Flutter start speed "
    "he can never flutter.",
    "flutter_start_speed": "How fast Yoshi must fall, with jump held, before a "
    "flutter starts. At or over Fall speed limit he can never flutter.",
    "flutter_lift": "How hard a flutter pushes Yoshi upward.\n"
    "• A fast fall adds more\n"
    "• Max speed is halved while he flutters",
    "flutter_end_speed": "A flutter ends once Yoshi rises faster than this.",
    "extended_flutter_end_speed": (
        "An extended flutter ends once Yoshi rises faster than this."
    ),
    "reflutter_delay": "The wait after a flutter before the next one. At 7 or less, "
    "any new press of jump flutters again.",
    "water_jump_speed": "The speed of a jump out of the water at the surface.",
    "water_rise_limit": "The fastest Yoshi rises under water.",
    "water_entry_limit": "Yoshi's fall is cut to this speed as he enters water.",
    "pound_fall_speed": "The speed of the fall, once the hang is over.",
    "buoyancy": "How hard water lifts Yoshi under the surface.",
    "surface_sink": "How fast Yoshi sinks at the surface. With the rise speed limit "
    "there, this makes him bob.",
    "surface_rise_limit": "The fastest Yoshi rises as he reaches the surface.",
    "pound_hold": "How long Down is held in the air before a ground pound starts.",
}
#: What each ground table does, by its id.
TABLE_TIPS = {
    "max_speed": "The speed Yoshi runs up to with a direction held. Halved:\n"
    "• While his tongue is out or his mouth is busy\n"
    "• While he flutters",
    "acceleration": "What each frame adds to the speed with a direction held. "
    "Turning is for moving the other way.",
    "coast_speed": "The speed friction brings Yoshi to with no direction held: 0 "
    "where the ground does not slide.",
    "friction": "What each frame adds toward the coast speed with no direction held.\n"
    "• Four times as strong while Yoshi ducks\n"
    "• Half while he is dizzy",
}
