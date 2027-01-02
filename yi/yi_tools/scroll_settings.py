"""The BG scroll settings: how fast Layers 2, 3 and 4 follow the camera.

A level's header picks one of :data:`SETTINGS` settings, each a
:class:`Setting`, its six rates. The source holds them as six tables of words,
:data:`TABLES`, one after another in :data:`FILE`, which every build assembles.
:func:`read` reads them, :func:`files` writes them back changing only the
numbers that differ, and :func:`read_built` reads them out of a built
cartridge.

Any word is a rate: 8.8 fixed point, :data:`STILL` leaving the layer where it
is, and on Y a word with its top bit set (:func:`follows_camera`) putting the
layer on the camera's Y. ``docs/yi/bg23-rendering.md`` §5 is the math.
Standard library only.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import NamedTuple

from yi_tools import asm_data
from yi_tools.paths import GAME_FOLDER

#: A file's bytes by its path relative to the source root.
type Read = Callable[[PurePosixPath], bytes]

#: The tables' file.
FILE = PurePosixPath(GAME_FOLDER, "Tables/BGScrollRates.asm")
#: How many settings there are: the header's field is 5 bits.
SETTINGS = 32
WORD = 2
#: A table's bytes.
TABLE_BYTES = SETTINGS * WORD

#: The rate that leaves a layer where it is.
STILL = 0x0000
#: The rate that moves a layer with the camera.
WITH_CAMERA = 0x0100
#: The word written for a Y that is the camera's.
FOLLOW = 0xFFFF
_TOP_BIT = 0x8000


class ScrollSettingsError(ValueError):
    """Settings the cartridge cannot carry, or a file of them that cannot be
    read, named."""


class Setting(NamedTuple):
    """A setting's rates, a word each, in the order of :data:`TABLES`."""

    bg2_x: int
    bg2_y: int
    bg3_x: int
    bg3_y: int
    bg4_x: int
    bg4_y: int


#: Every setting, by number.
type Settings = tuple[Setting, ...]


@dataclass(frozen=True)
class Table:
    """One of the tables: a word a setting for one axis of a layer."""

    layer: str
    axis: str
    label: str

    @property
    def name(self) -> str:
        return f"{self.layer} {self.axis}"


#: The tables in the order the source has them, and :class:`Setting` too.
TABLES = tuple(
    Table(layer, axis, f"DATA_{layer.lower()}_{axis.lower()}_scroll_rates")
    for layer in ("BG2", "BG3", "BG4")
    for axis in ("X", "Y")
)
BG2_X, BG2_Y, BG3_X, BG3_Y, BG4_X, BG4_Y = range(len(TABLES))
#: All the tables' bytes, and the bank's label after them.
BYTES = len(TABLES) * TABLE_BYTES
END = "DATA_04FCEE"


def follows_camera(rate: int) -> bool:
    """Whether ``rate``, a Y rate, puts the layer on the camera's Y."""
    return bool(rate & _TOP_BIT)


def signed(rate: int) -> int:
    """``rate`` as the multiply takes it."""
    return rate - 0x10000 if rate & _TOP_BIT else rate


def word(data: bytes, table: int, setting: int) -> int:
    """The rate of ``setting`` in ``table``, by its place in :data:`TABLES`,
    of ``data``, the tables' bytes from the first."""
    at = table * TABLE_BYTES + setting * WORD
    return int.from_bytes(data[at : at + WORD], "little")


def decode(data: bytes) -> Settings:
    """The settings of the tables' bytes."""
    if len(data) != BYTES:
        raise ScrollSettingsError(
            f"the BG scroll rates are {len(data)} bytes, not {BYTES}"
        )
    return tuple(
        Setting(*(word(data, table, setting) for table in range(len(TABLES))))
        for setting in range(SETTINGS)
    )


def encode(settings: Settings) -> bytes:
    """The tables' bytes holding ``settings``."""
    return b"".join(
        setting[table].to_bytes(WORD, "little")
        for table in range(len(TABLES))
        for setting in checked(settings)
    )


def checked(settings: Settings) -> Settings:
    """``settings``; refuses another number of them than :data:`SETTINGS`,
    and, by its setting and table, a rate that is no word."""
    if len(settings) != SETTINGS:
        raise ScrollSettingsError(
            f"there are {len(settings)} BG scroll settings, not {SETTINGS}"
        )
    for number, setting in enumerate(settings):
        for table, rate in zip(TABLES, setting, strict=True):
            if not 0 <= rate <= 0xFFFF:
                raise ScrollSettingsError(
                    f"BG scroll setting ${number:02X}: {table.name} is {rate}; "
                    f"it is $0000 to $FFFF"
                )
    return settings


def _text(reads: Read) -> str:
    return reads(FILE).decode("utf-8")


def read(reads: Read) -> Settings:
    """The settings of a source root, its files by ``reads``; a file that
    cannot be read as the tables is refused by name."""
    try:
        run = asm_data.run(_text(reads), TABLES[0].label, None, str(FILE))
    except asm_data.AsmDataError as error:
        raise ScrollSettingsError(str(error)) from None
    places = {table.label: at * TABLE_BYTES for at, table in enumerate(TABLES)}
    if run.labels != places or any(one.width != WORD for one in run.values):
        raise ScrollSettingsError(
            f"{FILE} is not {len(TABLES)} tables of {SETTINGS} words, each "
            f"under its label"
        )
    try:
        return decode(run.data)
    except ScrollSettingsError as error:
        raise ScrollSettingsError(f"{FILE}: {error}") from None


def files(settings: Settings, reads: Read) -> dict[PurePosixPath, str]:
    """:data:`FILE` holding ``settings``, by its path, only the changed rates
    rewritten, where that differs from what ``reads`` gives."""
    held, wanted = encode(read(reads)), encode(settings)
    if held == wanted:
        return {}
    numbers = {
        at: int.from_bytes(wanted[at : at + WORD], "little")
        for at in range(0, BYTES, WORD)
    }
    text = asm_data.rewritten(_text(reads), TABLES[0].label, None, numbers, str(FILE))
    return {FILE: text}


def read_built(read: Callable[[int, int], bytes], at: int) -> Settings:
    """The settings of a cartridge whose first table is at bus ``at``, a run
    of its bytes by ``read``, a bus address and a length."""
    return decode(read(at, BYTES))
