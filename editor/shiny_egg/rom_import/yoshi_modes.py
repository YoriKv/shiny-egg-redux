"""The Yoshi modes of the ROM import, a part of the Level settings kind
(:mod:`shiny_egg.rom_import.level_settings`): the list names modes by number, so
the two are imported together or not at all.

**An image built by this editor with Advanced level Yoshi settings holds
them** (:mod:`yi_tools.advanced_level_yoshi_settings`) at the place its
identification gives (:func:`read`): the default, which becomes the project's,
and the added ones, which replace its own. The ROM holds no names: an added
mode keeps the name of the project's mode of its number where the two move
Yoshi alike, else it is named by its number.

**Any other image has a default alone**, each number an operand of the
SuperFX's code (:func:`read_operands`). One that cannot be read there is
skipped by name and is the cartridge's (:func:`taken`).

The whole game's settings are :mod:`shiny_egg.rom_import.yoshi_game`'s, which
reads its numbers the same way, and :mod:`shiny_egg.rom_import.ground_tables`'.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace

from shiny_egg import yoshi_modes as model
from shiny_egg.rom_import.identify import identity
from shiny_egg.rom_import.kind import PUT_BACK, Item
from yi_tools.features import ADVANCED_LEVEL_YOSHI_SETTINGS
from yi_tools.foreign import CannotLocate, Holding, Range, Rom, Site
from yi_tools.yoshi_modes import (
    BUILT,
    DEFAULT_NAME,
    VALUES,
    Mode,
    Value,
    YoshiModesError,
    checked,
    checked_number,
    read_built,
)

#: A number for each of some settings, or why the image's is not taken.
type Numbers = tuple[int | str, ...]

NAME = "Mode {number}"
SUBJECT = "Yoshi mode {name}"


def read(rom: Rom, at: int) -> tuple[model.Modes, tuple[Range, ...]]:
    """The modes of ``rom``, whose table is at bus ``at``, named by their
    numbers, and the image range they were read from;
    :class:`~yi_tools.foreign.CannotLocate` for ones a build does not make."""
    try:
        built = read_built(rom.read, at)
        names = (DEFAULT_NAME, *map(_numbered, range(1, len(built.modes))))
        default, *added = (
            checked(replace(mode, name=name))
            for mode, name in zip(built.modes, names, strict=True)
        )
    except YoshiModesError as error:
        raise CannotLocate(f"{BUILT}: {error}") from None
    start, length = built.span
    offset = rom.offset(start)
    return model.Modes(default, tuple(added)), ((offset, offset + length),)


def _numbered(number: int) -> str:
    return NAME.format(number=number)


def read_operands(
    rom: Rom, values: Iterable[Value]
) -> tuple[Numbers, tuple[Range, ...]]:
    """Each of ``values`` as the instruction that loads it in ``rom`` holds it
    (:attr:`yi_tools.yoshi_modes.Value.operand`), or why it is not taken: an
    instruction the image rewrote, or a number outside its limits; and the
    image ranges of the numbers read."""
    found = identity(rom, ADVANCED_LEVEL_YOSHI_SETTINGS)
    moved = found.state is Holding.HELD
    numbers: list[int | str] = []
    claims: list[Range] = []
    for value in values:
        operand = value.operand
        site = Site(operand.label, operand.at, operand.length)
        at = rom.site_offset(site) + (operand.moved if moved else 0)
        if rom.image[at] != operand.opcode:
            numbers.append(
                f"the code at {site} that loads it is not the game's: its opcode "
                f"is ${rom.image[at]:02X}, not ${operand.opcode:02X}"
            )
            continue
        span = at + 1, at + 1 + operand.length
        claims.append(span)
        try:
            number = operand.decoded(rom.image[slice(*span)])
            numbers.append(checked_number(value, number))
        except YoshiModesError as error:
            numbers.append(str(error))
    return tuple(numbers), tuple(claims)


def taken(
    values: Sequence[Value],
    theirs: Numbers,
    stock: Numbers,
    subject: Callable[[Value], str],
) -> tuple[tuple[int, ...], tuple[Item, ...]]:
    """``values`` as the import leaves the project: the image's, and the stock
    cartridge's for one not taken, with a line for each, named by
    ``subject``."""
    numbers, skipped = [], []
    for value, number, held in zip(values, theirs, stock, strict=True):
        if isinstance(number, str):
            skipped.append(Item(subject(value), number))
            number = held
        numbers.append(number)
    return tuple(numbers), tuple(skipped)  # type: ignore[arg-type]


def default_alone(
    theirs: Numbers, stock: Numbers
) -> tuple[model.Modes, tuple[Item, ...]]:
    """The modes of an image without the feature, whose default's numbers are
    ``theirs``, and a line for each the cartridge's stands for."""
    subject = SUBJECT.format(name=DEFAULT_NAME)
    values, skipped = taken(
        VALUES, theirs, stock, lambda value: f"{subject}, {value.name}"
    )
    return model.Modes(Mode(DEFAULT_NAME, values)), skipped


def wanted(theirs: model.Modes, have: model.Modes) -> model.Modes:
    """The modes a project that has ``have`` is left with by an image that
    holds ``theirs``."""
    kept = {
        number: mode.name
        for number, mode in enumerate(have.added, 1)
        if number <= len(theirs.added)
        and mode.values == theirs.added[number - 1].values
    }
    names = set(kept.values())
    added = []
    for number, mode in enumerate(theirs.added, 1):
        name = kept.get(number, mode.name)
        while number not in kept and name in names:
            name += "'"
        names.add(name)
        added.append(replace(mode, name=name))
    return model.Modes(theirs.default, tuple(added))


def lands(have: model.Modes, want: model.Modes, stock: Numbers) -> tuple[Item, ...]:
    """What changes of a project's modes, a line each; ``stock`` is the
    cartridge's default."""
    said = []
    if have.default.values != want.default.values:
        detail = PUT_BACK if want.default.values == stock else "the ROM's numbers"
        said.append(Item(_subject(want.default), detail))
    for number, mode in enumerate(want.added, 1):
        if have.added[number - 1 : number] != (mode,):
            said.append(Item(_subject(mode), f"added, mode ${number:02X} of the ROM"))
    said += (
        Item(_subject(mode), "removed: the ROM has no such mode")
        for mode in have.added[len(want.added) :]
    )
    return tuple(said)


def _subject(mode: Mode) -> str:
    return SUBJECT.format(name=mode.name)


def differences(want: model.Modes, built: Sequence[Numbers]) -> tuple[str, ...]:
    """What differs between ``built``, the numbers of each of a build's modes,
    and what the plan made the project hold, a line each."""
    if len(want.all) != len(built):
        return (
            f"The built cartridge has {len(built) - 1} added Yoshi modes; the "
            f"project has {len(want.added)}",
        )
    return tuple(
        f"{_subject(mode)}: the built cartridge has other settings"
        for mode, numbers in zip(want.all, built, strict=True)
        if mode.values != numbers
    )
