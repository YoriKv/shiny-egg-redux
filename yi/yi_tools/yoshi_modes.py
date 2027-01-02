"""The settings Yoshi's movement runs on, and Yoshi modes, named sets of some.

A :class:`Mode` holds a signed number for each of :data:`VALUES`. The default
mode, number 0, is the source's own :data:`VALUES_FILE`, which every build
assembles; :func:`read_default` reads it. The added modes, 1 up, are one file
the assembler includes with Advanced level Yoshi settings on, :data:`MODES`, which
:func:`fragment` writes and :func:`parse` reads back; a level names one by
its number (:attr:`yi_tools.advanced_level_settings.LevelSettings.yoshi_mode`).
:func:`files` writes both.

The rest is the whole game's: every mode shares it, and every build assembles
it. It is the numbers of :data:`GAME_VALUES` in :data:`GAME_FILE`
(:func:`read_game`, :func:`game_files`; :attr:`Value.scope` tells them from a
mode's), and the four tables by ground type and slope of :data:`TABLES`, a
file each (:func:`read_tables`, :func:`table_files`).

:func:`read_built` reads the modes out of a built cartridge.

The format and what the settings do is ``docs/yi/yoshi-movement.md``.
Standard library only.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path, PurePosixPath

from yi_tools import asm_data
from yi_tools.paths import DEFAULTS, GAME_FOLDER

#: A file's bytes by its path relative to the source root.
type Read = Callable[[PurePosixPath], bytes]
#: The numbers of each of :data:`TABLES`, by :meth:`Table.index`.
type Tables = tuple[tuple[int, ...], ...]

#: The ground types in the tables' order (``!EXRAM_YI_Player_GroundTypeLo``).
GROUND_TYPES = ("normal", "water", "soap", "ice", "snow", "mud", "skis")
#: The slopes of a ground type, by the high nibble of
#: ``!EXRAM_YI_Player_GroundAngleLo``.
SLOPES = 16
#: The numbers an added mode may have: a level names it with a byte.
ADDED = range(1, 0x100)

_FOLDER = PurePosixPath(GAME_FOLDER, "Tables/Yoshi")
#: The file with the default mode's numbers, defines.
VALUES_FILE = _FOLDER / "ModeValues.asm"
#: The file with the numbers every mode shares, defines.
GAME_FILE = _FOLDER / "WholeGame.asm"
#: The added modes' file on the include path, and the source's own copy.
INCLUDED = PurePosixPath("YoshiModes/Modes.asm")
MODES = PurePosixPath(GAME_FOLDER, DEFAULTS) / INCLUDED

#: The highest speed a setting may hold, 8 pixels a frame.
_TOP = 0x0800
_RIGHT, _LEFT, _EITHER = (0, _TOP), (-_TOP, 0), (-_TOP, _TOP)


class YoshiModesError(ValueError):
    """Modes the cartridge cannot carry, or a file of them that cannot be
    read, named."""


class Scope(Enum):
    """What a setting belongs to."""

    #: Each mode has its own.
    MODE = "mode"
    #: Every mode shares it.
    GAME = "game"


class Unit(Enum):
    """What a number counts. A speed is negative upward and to the left."""

    SPEED = "1/256 pixel a frame"
    ADDED = "1/256 pixel a frame, added each frame"
    FRAMES = "frames"


@dataclass(frozen=True)
class Operand:
    """A SuperFX instruction that holds a number: a label of
    ``SuperFX/Banks/Bank0B.asm``, the instruction's offset from it, and its
    first byte, which the number follows."""

    label: str
    at: int
    opcode: int
    #: The bytes the number takes.
    length: int
    #: What the instruction holds past the number: the rest of an opcode in
    #: ``SUB #n``, and the carry the flutter's addition leaves out.
    over: int = 0
    #: How far a build with Advanced level Yoshi settings moves it, its label
    #: with it.
    moved: int = 0

    def encoded(self, number: int) -> bytes:
        """The bytes after :attr:`opcode` that hold ``number``."""
        held = (number + self.over) % (1 << 8 * self.length)
        return held.to_bytes(self.length, "little")

    def decoded(self, held: bytes) -> int:
        """The number the bytes after :attr:`opcode` hold, signed."""
        bits = 8 * self.length
        number = int.from_bytes(held, "little") - self.over
        return _signed(number % (1 << bits), bits)


@dataclass(frozen=True)
class Value:
    """One of the settings that is a number."""

    id: str
    name: str
    #: The heading it goes under.
    group: str
    unit: Unit
    #: Its define in its scope's file, without the ``!``.
    define: str
    low: int
    high: int
    #: The instruction that loads it; for a mode's, in a build without
    #: Advanced level Yoshi settings. With them its word in the mode's header
    #: is the number.
    operand: Operand
    scope: Scope = Scope.MODE

    @property
    def bits(self) -> int:
        """Its width in its file: a mode's is a word, the game's a byte."""
        return 16 if self.scope is Scope.MODE else 8


@dataclass(frozen=True)
class Table:
    """One of the ground tables: a number for each ground type, slope and
    column, in 1/256 pixel a frame, negative to the left."""

    id: str
    name: str
    label: str
    file: PurePosixPath
    #: Its ground types, the first of :data:`GROUND_TYPES`.
    types: int
    columns: tuple[str, ...]
    #: The lowest and highest number of each column.
    limits: tuple[tuple[int, int], ...]

    @property
    def cells(self) -> int:
        """Its numbers."""
        return self.types * SLOPES * len(self.columns)

    def index(self, ground: int, slope: int, column: int) -> int:
        """Where the number of a ground type, slope and column is."""
        return (ground * SLOPES + slope) * len(self.columns) + column


#: A mode's numbers, in the order of its header and :attr:`Mode.values`.
VALUES = (
    Value(
        "jump_speed",
        "Jump speed",
        "Jump",
        Unit.SPEED,
        "Define_YI_Yoshi_JumpSpeed",
        -2048,
        0,
        Operand("CODE_0BE090", 0x21, 0xF0, 2),
    ),
    Value(
        "jump_x_speed_limit",
        "Jump X speed limit",
        "Jump",
        Unit.SPEED,
        "Define_YI_Yoshi_JumpXSpeedLimit",
        0,
        2048,
        Operand("CODE_0BE0D0", 0x00, 0xF4, 2),
    ),
    Value(
        "fall_speed_limit",
        "Fall speed limit",
        "Gravity",
        Unit.SPEED,
        "Define_YI_Yoshi_FallSpeedLimit",
        0,
        2048,
        Operand("CODE_0BCE27", 0x05, 0xF0, 2),
    ),
    Value(
        "water_entry_limit",
        "Water entry speed limit",
        "Water",
        Unit.SPEED,
        "Define_YI_Yoshi_WaterEntryLimit",
        128,
        1536,
        Operand("CODE_0BCB8E", 0x1A, 0xF0, 2),
    ),
    Value(
        "flutter_end_speed",
        "Flutter end speed",
        "Flutter",
        Unit.SPEED,
        "Define_YI_Yoshi_FlutterEndSpeed",
        -2048,
        0,
        Operand("CODE_0BCDBE", 0x00, 0xF0, 2),
    ),
    Value(
        "extended_flutter_end_speed",
        "Extended flutter end speed",
        "Flutter",
        Unit.SPEED,
        "Define_YI_Yoshi_ExtendedFlutterEndSpeed",
        -2048,
        0,
        Operand("CODE_0BCDBE", 0x08, 0xF0, 2),
    ),
    Value(
        "gravity_held",
        "Gravity, jump held",
        "Gravity",
        Unit.ADDED,
        "Define_YI_Yoshi_GravityHeld",
        0,
        127,
        Operand("CODE_0BCE0A", 0x11, 0xA7, 1),
    ),
    Value(
        "gravity_released",
        "Gravity, jump released",
        "Gravity",
        Unit.ADDED,
        "Define_YI_Yoshi_GravityReleased",
        0,
        1024,
        Operand("CODE_0BCE24", 0x00, 0xF0, 2),
    ),
    Value(
        "flutter_start_speed",
        "Flutter start speed",
        "Flutter",
        Unit.SPEED,
        "Define_YI_Yoshi_FlutterStartSpeed",
        0,
        768,
        Operand("CODE_0BCD88", 0x0A, 0xF0, 2),
    ),
    Value(
        "flutter_lift",
        "Flutter lift",
        "Flutter",
        Unit.ADDED,
        "Define_YI_Yoshi_FlutterLift",
        -64,
        -4,
        Operand("CODE_0BCDF1", 0x04, 0xA7, 1, over=0x01),
    ),
    Value(
        "reflutter_delay",
        "Delay between flutters",
        "Flutter",
        Unit.FRAMES,
        "Define_YI_Yoshi_ReflutterDelay",
        0,
        60,
        Operand("CODE_0BCDFA", 0x05, 0xA0, 1),
    ),
    Value(
        "water_jump_speed",
        "Water jump speed",
        "Water",
        Unit.SPEED,
        "Define_YI_Yoshi_WaterJumpSpeed",
        -2048,
        -256,
        Operand("CODE_0BCA50", 0x1D, 0xF0, 2),
    ),
    Value(
        "water_rise_limit",
        "Water rise speed limit",
        "Water",
        Unit.SPEED,
        "Define_YI_Yoshi_WaterRiseLimit",
        -768,
        -64,
        Operand("CODE_0BCA99", 0x07, 0xF3, 2),
    ),
    Value(
        "pound_fall_speed",
        "Ground pound fall speed",
        "Ground pound",
        Unit.SPEED,
        "Define_YI_Yoshi_PoundFallSpeed",
        512,
        3072,
        Operand("CODE_0BC930", 0x00, 0xF0, 2),
    ),
)
#: The numbers every mode shares, in the order :func:`read_game` gives them.
GAME_VALUES = (
    Value(
        "buoyancy",
        "Buoyancy",
        "Water",
        Unit.ADDED,
        "Define_YI_Yoshi_Buoyancy",
        -64,
        -4,
        Operand("CODE_0BCA2D", 0x03, 0xA3, 1),
        Scope.GAME,
    ),
    Value(
        "surface_sink",
        "Sinking at the surface",
        "Water",
        Unit.ADDED,
        "Define_YI_Yoshi_SurfaceSink",
        1,
        8,
        Operand("CODE_0BCA97", 0x00, 0xA3, 1, moved=-1),
        Scope.GAME,
    ),
    Value(
        "surface_rise_limit",
        "Rise speed limit at the surface",
        "Water",
        Unit.SPEED,
        "Define_YI_Yoshi_SurfaceRiseLimit",
        -128,
        -16,
        Operand("CODE_0BCA90", 0x00, 0xA0, 1, moved=-1),
        Scope.GAME,
    ),
    Value(
        "pound_hold",
        "Down held before it starts",
        "Ground pound",
        Unit.FRAMES,
        "Define_YI_Yoshi_PoundHold",
        1,
        15,
        Operand("CODE_0BE004", 0x28, 0x3E, 1, over=0x60),
        Scope.GAME,
    ),
)
#: The ground tables, in the order :func:`read_tables` gives them.
TABLES = (
    Table(
        "max_speed",
        "Max speed",
        "DATA_yoshi_max_speed_table",
        _FOLDER / "MaxSpeed.asm",
        6,
        ("Right", "Left"),
        (_RIGHT, _LEFT),
    ),
    Table(
        "acceleration",
        "Acceleration",
        "DATA_yoshi_acceleration_table",
        _FOLDER / "Acceleration.asm",
        6,
        ("Right", "Right, turning", "Left", "Left, turning"),
        (_RIGHT, _RIGHT, _LEFT, _LEFT),
    ),
    Table(
        "coast_speed",
        "Coast speed",
        "DATA_yoshi_coast_speed_table",
        _FOLDER / "CoastSpeed.asm",
        7,
        ("Speed",),
        (_EITHER,),
    ),
    Table(
        "friction",
        "Friction",
        "DATA_yoshi_friction_table",
        _FOLDER / "Friction.asm",
        7,
        ("At or above the coast speed", "Below it"),
        (_LEFT, _RIGHT),
    ),
)

#: A mode's header, its numbers a word each.
HEADER_BYTES = 2 * len(VALUES)
#: What an added mode takes of the default patch freespace, which the build's
#: patches and the levels' settings share: its header and the header's address.
MODE_BYTES = HEADER_BYTES + 2
#: The built modes' label: the address of each one's header, by number.
BUILT = "YI_YoshiModes"
#: The default mode's header; the added ones' follow it, up to :data:`BUILT`.
HEADERS = "YI_YoshiModes_Mode0"


@dataclass(frozen=True)
class Mode:
    """A mode: its name, which the ROM does not hold, and a number for each
    of :data:`VALUES`."""

    name: str
    values: tuple[int, ...]


#: The default mode's name.
DEFAULT_NAME = "Default"


def checked(mode: Mode) -> Mode:
    """``mode``; refuses, by its name and the setting, a name that is empty,
    has blanks at an end or holds more than one line, and a number outside its
    setting's limits."""
    if not mode.name or mode.name != mode.name.strip() or not mode.name.isprintable():
        raise YoshiModesError(
            f"a Yoshi mode is named {mode.name!r}; a name is one line of text"
        )
    for value, number in zip(VALUES, mode.values, strict=True):
        _check(f"Yoshi mode {mode.name!r}: {value.name}", number, value.low, value.high)
    return mode


def _check(where: str, number: int, low: int, high: int) -> None:
    if not low <= number <= high:
        raise YoshiModesError(f"{where} is {number}; it is {low} to {high}")


# -- a file of defines ------------------------------------------------------------


def _read_values(
    values: tuple[Value, ...], file: PurePosixPath, reads: Read
) -> tuple[int, ...]:
    """The number ``file`` gives each of ``values``, signed."""
    defines = asm_data.defines(reads(file).decode("utf-8"), str(file))
    if missing := [one.define for one in values if one.define not in defines]:
        raise YoshiModesError(f"{file} does not define !{', !'.join(missing)}")
    return tuple(_signed(defines[one.define], one.bits) for one in values)


def _with_values(
    values: tuple[Value, ...],
    numbers: tuple[int, ...],
    file: PurePosixPath,
    reads: Read,
) -> str:
    """``file``'s text giving ``values`` the ``numbers``, a changed one
    written in the base the file has it in; refused by name for one the file
    gives twice."""
    text = reads(file).decode("utf-8")
    before = _read_values(values, file, reads)
    for value, old, number in zip(values, before, numbers, strict=True):
        if number != old:
            try:
                text = asm_data.with_define(
                    text, value.define, number, value.bits // 4, str(file)
                )
            except asm_data.AsmDataError as error:
                raise YoshiModesError(str(error)) from None
    return text


# -- the whole game's settings ----------------------------------------------------


def checked_number(value: Value, number: int) -> int:
    """``number``, one for ``value``; refuses, by name, one outside its
    limits."""
    _check(f"{value.group}: {value.name}", number, value.low, value.high)
    return number


def checked_game(numbers: tuple[int, ...]) -> tuple[int, ...]:
    """``numbers``, one for each of :data:`GAME_VALUES`; refuses, by name, one
    outside its limits."""
    for value, number in zip(GAME_VALUES, numbers, strict=True):
        checked_number(value, number)
    return numbers


def read_game(reads: Read) -> tuple[int, ...]:
    """The whole game's settings of a source root, its files by ``reads``,
    checked; a file that cannot be read is refused by name."""
    try:
        return checked_game(_read_values(GAME_VALUES, GAME_FILE, reads))
    except asm_data.AsmDataError as error:
        raise YoshiModesError(str(error)) from None
    except YoshiModesError as error:
        raise YoshiModesError(f"{GAME_FILE}: {error}") from None


def game_files(numbers: tuple[int, ...], reads: Read) -> dict[PurePosixPath, str]:
    """:data:`GAME_FILE` holding ``numbers``, by its path, where that differs
    from what ``reads`` gives."""
    text = _with_values(GAME_VALUES, checked_game(numbers), GAME_FILE, reads)
    return _changed({GAME_FILE: text}, reads)


def checked_tables(tables: Tables) -> Tables:
    """``tables``, one for each of :data:`TABLES`; refuses, by its table,
    ground type, slope and column, a number outside its column's limits."""
    for table, numbers in zip(TABLES, tables, strict=True):
        if len(numbers) != table.cells:
            raise YoshiModesError(
                f"{table.name} has {len(numbers)} numbers, not {table.cells}"
            )
        columns = len(table.columns)
        for at, number in enumerate(numbers):
            ground, slope = divmod(at // columns, SLOPES)
            where = (
                f"{table.name}, {GROUND_TYPES[ground]} ground, slope {slope}, "
                f"{table.columns[at % columns]}"
            )
            _check(where, number, *table.limits[at % columns])
    return tables


def read_tables(reads: Read) -> Tables:
    """The ground tables of a source root, its files by ``reads``, checked;
    a file that cannot be read is refused by name."""
    try:
        runs = [
            asm_data.run(
                reads(table.file).decode("utf-8"), table.label, None, str(table.file)
            )
            for table in TABLES
        ]
    except asm_data.AsmDataError as error:
        raise YoshiModesError(str(error)) from None
    return checked_tables(
        tuple(tuple(_signed(one.number) for one in run.values) for run in runs)
    )


def table_files(tables: Tables, reads: Read) -> dict[PurePosixPath, str]:
    """The files of :data:`TABLES` holding ``tables``, by path, only the
    changed numbers rewritten, where they differ from what ``reads`` gives."""
    written = {
        table.file: asm_data.rewritten(
            reads(table.file).decode("utf-8"),
            table.label,
            None,
            {at * 2: _word(number) for at, number in enumerate(numbers)},
            str(table.file),
        )
        for table, numbers in zip(TABLES, checked_tables(tables), strict=True)
    }
    return _changed(written, reads)


def _changed(
    written: dict[PurePosixPath, str], reads: Read
) -> dict[PurePosixPath, str]:
    return {
        path: text
        for path, text in written.items()
        if text.encode("utf-8") != reads(path)
    }


def _signed(number: int, bits: int = 16) -> int:
    return number - (1 << bits) if number >> bits - 1 else number


def _word(number: int) -> int:
    return number & 0xFFFF


# -- the default mode -------------------------------------------------------------


def read_default(reads: Read) -> Mode:
    """The default mode of a source root, its files by ``reads``, checked;
    a file that cannot be read as one is refused by name."""
    try:
        values = _read_values(VALUES, VALUES_FILE, reads)
    except asm_data.AsmDataError as error:
        raise YoshiModesError(str(error)) from None
    return checked(Mode(DEFAULT_NAME, values))


# -- the added modes --------------------------------------------------------------

_HEADING = (
    "; Written by yi_tools.yoshi_modes: the Yoshi modes a build with Advanced level",
    "; Yoshi settings adds (docs/yi/yoshi-movement.md).",
)
_NAME_LINE = re.compile(r'^; Mode \$([0-9A-F]{2}): "(.+)"$')
_MODE_LINE = re.compile(
    rf"^%YOSHI_MODE\(\$([0-9A-F]{{2}})((?:, \$[0-9A-F]{{4}}){{{len(VALUES)}}})\)$"
)


def fragment(modes: Iterable[Mode]) -> str:
    """The file of the added ``modes``, checked, numbered from 1 in their
    order. :func:`parse` reads it back."""
    modes = tuple(checked(mode) for mode in modes)
    if len(modes) > len(ADDED):
        raise YoshiModesError(
            f"there are {len(modes)} added Yoshi modes; a build has at most "
            f"{len(ADDED)}"
        )
    lines = list(_HEADING)
    for number, mode in zip(ADDED, modes, strict=False):
        values = "".join(f", ${_word(one):04X}" for one in mode.values)
        lines.append(f'; Mode ${number:02X}: "{mode.name}"')
        lines.append(f"%YOSHI_MODE(${number:02X}{values})")
    return "\n".join(lines) + "\n"


def parse(text: str) -> tuple[Mode, ...]:
    """The added modes :func:`fragment` wrote as ``text``, checked. It reads
    only what that writes, other comments and blank lines besides; anything
    else is refused by its line number, so nothing a hand edit added is
    dropped unseen."""
    modes: list[Mode] = []
    name: tuple[int, str] | None = None
    for number, line in enumerate(text.splitlines(), 1):
        following = len(modes) + 1
        if found := _NAME_LINE.match(line):
            name = int(found[1], 16), found[2]
        elif not line.strip() or line.startswith(";"):
            continue
        elif (
            (found := _MODE_LINE.match(line))
            and int(found[1], 16) == following
            and name is not None
            and name[0] == following
        ):
            words = found[2].removeprefix(", $").split(", $")
            mode = Mode(name[1], tuple(_signed(int(word, 16)) for word in words))
            try:
                modes.append(checked(mode))
            except YoshiModesError as error:
                raise YoshiModesError(f"line {number}: {error}") from None
        else:
            raise YoshiModesError(
                f"line {number} is not a line of the Yoshi modes as yi_tools "
                f"writes them: {line.strip()!r}"
            )
    return tuple(modes)


def read(reads: Read) -> tuple[Mode, tuple[Mode, ...]]:
    """The default mode and the added modes of a source root, its files by
    ``reads``; a file that cannot be read is refused by name."""
    default = read_default(reads)
    try:
        return default, parse(reads(MODES).decode("utf-8"))
    except YoshiModesError as error:
        raise YoshiModesError(f"{MODES}: {error}") from None


def read_tree(src_dir: Path) -> tuple[Mode, tuple[Mode, ...]]:
    """:func:`read` of the source root ``src_dir``."""
    return read(lambda path: (src_dir / path).read_bytes())


def files(
    default: Mode, added: Iterable[Mode], reads: Read
) -> dict[PurePosixPath, str]:
    """The files that differ from what ``reads`` gives once the source root
    holds ``default`` as its default mode and the ``added`` ones, by path:
    :data:`VALUES_FILE`, only its changed numbers rewritten, and
    :data:`MODES`."""
    default = checked(replace(default, name=DEFAULT_NAME))
    added = tuple(added)
    written = {VALUES_FILE: _with_values(VALUES, default.values, VALUES_FILE, reads)}
    if added != read(reads)[1]:
        written[MODES] = fragment(added)
    return _changed(written, reads)


# -- a built cartridge ------------------------------------------------------------


@dataclass(frozen=True)
class Built:
    """The modes a cartridge holds, by number, the default first, and the bus
    address and length of the bytes they were read from. The ROM holds no
    names: every mode's is empty."""

    modes: tuple[Mode, ...]
    span: tuple[int, int]


def read_built(read: Callable[[int, int], bytes], at: int) -> Built:
    """The modes of a cartridge whose :data:`BUILT` is at bus ``at``, a run
    of its bytes by ``read``, a bus address and a length. The headers are one
    after another up to that table (``YoshiModes_Load.asm``), so its first
    address counts them; a table that names any others is refused. The numbers
    are the cartridge's, unchecked."""

    def words(address: int, count: int) -> tuple[int, ...]:
        data = read(address, 2 * count)
        return tuple(
            int.from_bytes(data[one : one + 2], "little")
            for one in range(0, 2 * count, 2)
        )

    end = at & 0xFFFF
    start = words(at, 1)[0]
    headers = tuple(range(start, end, HEADER_BYTES))
    if (
        start < 0x8000
        or not 0 < len(headers) <= 1 + len(ADDED)
        or headers[-1] + HEADER_BYTES != end
        or words(at, len(headers)) != headers
    ):
        raise YoshiModesError(f"the Yoshi modes at ${at:06X} are not a build's")
    bank = at & 0xFF0000
    modes = tuple(
        Mode("", tuple(map(_signed, words(bank | header, len(VALUES)))))
        for header in headers
    )
    return Built(modes, (bank | start, len(modes) * MODE_BYTES))
