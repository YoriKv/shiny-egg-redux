"""The Yoshi modes of the ROM import, a part of the Level settings kind
(:mod:`shiny_egg.rom_import.level_settings`): the list names modes by number, so
the two are imported together or not at all.

**Only an image built by this editor with Advanced level Yoshi settings holds
them** (:mod:`yi_tools.advanced_level_yoshi_settings`). They are at the place
its identification gives and read by
:func:`yi_tools.yoshi_modes.read_built`: the default, which becomes the
project's, and the added ones, which replace its own. The ROM holds no names:
an added mode keeps the name of the project's mode of its number where the two
move Yoshi alike, else it is named by its number.

The whole game's numbers, and an edited default in an image without the modes,
are operands across the SuperFX's code, and are not read: the project keeps its
own. The ground tables are :mod:`shiny_egg.rom_import.ground_tables`'.

Qt-free.
"""

from __future__ import annotations

from dataclasses import replace

from shiny_egg import yoshi_modes as model
from shiny_egg.rom_import.kind import Item
from yi_tools.foreign import CannotLocate, Range, Rom
from yi_tools.yoshi_modes import (
    BUILT,
    DEFAULT_NAME,
    Mode,
    YoshiModesError,
    checked,
    read_built,
)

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


def wanted(theirs: model.Modes | None, have: model.Modes) -> model.Modes:
    """The modes a project that has ``have`` is left with by an image that
    holds ``theirs``: the project's default and no added one for ``None``."""
    if theirs is None:
        return model.Modes(have.default)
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


def lands(have: model.Modes, want: model.Modes) -> tuple[Item, ...]:
    """What changes of a project's modes, a line each."""
    said = []
    if have.default.values != want.default.values:
        said.append(Item(_subject(want.default), "the ROM's numbers"))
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


def differences(want: model.Modes, built: model.Modes) -> tuple[str, ...]:
    """What differs between a build's modes and what the plan made the
    project hold, a line each."""
    if len(want.added) != len(built.added):
        return (
            f"The built cartridge has {len(built.added)} added Yoshi modes; the "
            f"project has {len(want.added)}",
        )
    return tuple(
        f"{_subject(mode)}: the built cartridge has other settings"
        for mode, other in zip(want.all, built.all, strict=True)
        if mode.values != other.values
    )
