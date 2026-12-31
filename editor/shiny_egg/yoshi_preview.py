"""Yoshi's movement settings shown before a build puts them in the ROM: the
numbers of every mode the built ROM holds and the whole game's, beside the
ground tables, which are rows of :data:`shiny_egg.preview.TABLES`.

:func:`place` is the one description of where a built ROM holds a number: a
mode's word in its header with Advanced level Yoshi settings on, an instruction's
operand otherwise (:class:`yi_tools.yoshi_modes.Operand`). The level intro's
numbers are placed by it too (:mod:`shiny_egg.level_intro`).

**A mode is its number.** The built ROM's mode ``n`` is given the numbers of the
project's mode ``n``, so a level naming it plays the project's, whatever was
edited, added or deleted since the build. An added mode past the ROM's last has
no header until a build, and its levels play the default
(:mod:`shiny_egg.settings_preview`).

No picture depends on any of it. ``docs/editor/preview.md`` is the design.
Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from pathlib import Path, PurePosixPath

from shiny_egg.preview import differing, read_held, without
from yi_tools import yoshi_modes as model
from yi_tools.rom_map import labels_beside, labels_held_beside, rom_offset
from yi_tools.yoshi_modes import (
    BUILT,
    GAME_FILE,
    GAME_VALUES,
    HEADER_BYTES,
    HEADERS,
    MODES,
    VALUES,
    VALUES_FILE,
    Scope,
    Value,
    YoshiModesError,
)

type Read = Callable[[Path], bytes]

#: The files whose numbers are shown, overlay-relative.
FILES = (Path(VALUES_FILE), Path(GAME_FILE), Path(MODES))
#: The SuperFX's labels :func:`place` counts from: in every ROM, and in one
#: without the modes' headers besides.
OPERANDS = frozenset(one.operand.label for one in GAME_VALUES)
MODE_OPERANDS = frozenset(one.operand.label for one in VALUES)
#: The labels a ROM built with Advanced level Yoshi settings is asked for.
MODE_LABELS = (HEADERS, BUILT)
_NUMBERS = re.compile(
    rf"^(!(?:{'|'.join(one.define for one in (*VALUES, *GAME_VALUES))}) = )\S+",
    re.MULTILINE,
)


def names_beside(rom: Path) -> dict[str, int]:
    """The addresses :func:`place` counts from, by label, from the symbol
    files beside ``rom``: the modes' only in a ROM that holds them."""
    held = labels_held_beside(rom, MODE_LABELS)
    operands = OPERANDS if HEADERS in held else OPERANDS | MODE_OPERANDS
    return held | labels_beside(rom, operands, superfx=True)


def modes_held(names: Mapping[str, int]) -> int:
    """How many modes, the default counted, a ROM with the labels ``names``
    has headers for: none without Advanced level Yoshi settings."""
    if HEADERS not in names:
        return 0
    return (names[BUILT] - names[HEADERS]) // HEADER_BYTES


def place(
    image: bytes, names: Mapping[str, int], value: Value, number: int, mode: int = 0
) -> dict[int, bytes]:
    """The patch set that gives ``image``, a built ROM with the labels
    ``names``, ``number`` for ``value``, of ``mode`` where it is a mode's.
    Empty where the instruction that holds it is not the build's, one of the
    project's patches having replaced it."""
    if value.scope is Scope.MODE and HEADERS in names:
        header = rom_offset(names[HEADERS]) + mode * HEADER_BYTES
        at = header + 2 * VALUES.index(value)
        return {at: number.to_bytes(2, "little", signed=True)}
    operand = value.operand
    at = rom_offset(names[operand.label]) + operand.at
    if image[at] != operand.opcode:
        return {}
    held = (number + operand.over) % (1 << 8 * operand.length)
    return {at + 1: held.to_bytes(operand.length, "little")}


def yoshi_patches(
    read: Read, image: bytes, names: Mapping[str, int]
) -> dict[int, bytes]:
    """Every number as ``read`` gives the files, where it differs from
    ``image``'s: a patch for each. A file that cannot be read is a
    :class:`~yi_tools.yoshi_modes.YoshiModesError`."""

    def source(path: PurePosixPath) -> bytes:
        return read(Path(path))

    default, added = model.read(source)
    shown = (default, *added)[: max(modes_held(names), 1)]
    numbers = [
        (mode, value, number)
        for mode, held in enumerate(shown)
        for value, number in zip(VALUES, held.values, strict=True)
    ]
    numbers += (
        (0, value, number)
        for value, number in zip(GAME_VALUES, model.read_game(source), strict=True)
    )
    found: dict[int, bytes] = {}
    for mode, value, number in numbers:
        for at, data in place(image, names, value, number, mode).items():
            found |= differing(image, at, data)
    return found


def held_by_build(read: Read, rom: Path) -> dict[int, int]:
    """:func:`shiny_egg.preview.held_by_build` for these numbers."""
    found = yoshi_patches(read, rom.read_bytes(), names_beside(rom))
    return {at: len(run) for at, run in found.items()}


def masked(read: Read, path: Path) -> str:
    """:func:`shiny_egg.preview.masked` for the file at ``path``, one of
    :data:`FILES`: the text without its numbers, or how many modes it adds. A
    file that cannot be read is its whole text."""
    text = read(path).decode("utf-8", errors="replace")
    try:
        if path == Path(MODES):
            return f"{len(model.parse(text))} added modes\n"
        if path == Path(GAME_FILE):
            model.read_game(lambda _: text.encode("utf-8"))
        else:
            model.read_default(lambda _: text.encode("utf-8"))
    except YoshiModesError:
        return text
    return _NUMBERS.sub(r"\1", text)


class YoshiGather:
    """One project's set, :attr:`patches`, kept between gathers: the built
    ROM's bytes and labels are read once per build (:meth:`forget`), and the
    files compared again only when one reads otherwise."""

    def __init__(self) -> None:
        #: The built ROM's bytes, its labels, and the bytes its build's
        #: patches hold.
        self._built: tuple[bytes, dict[str, int], frozenset[int]] | None = None
        self._last: tuple[bytes, ...] | None = None
        self.patches: dict[int, bytes] = {}

    def forget(self) -> None:
        """The built ROM was replaced: the next gather reads it anew."""
        self._built = None
        self._last = None

    def gather(self, read: Read, rom: Path | None) -> None:
        """Make :attr:`patches` the numbers as ``read`` gives their files
        against the ROM at ``rom``, less the bytes its build's patches hold,
        or empty for no built ROM (``None``). A file that cannot be read
        leaves the set empty and raises
        :class:`~yi_tools.yoshi_modes.YoshiModesError`, once for each reading
        of the files."""
        if rom is None:
            self.forget()
            self.patches = {}
            return
        if self._built is None:
            self._built = rom.read_bytes(), names_beside(rom), read_held(rom)
        source = tuple(read(path) for path in FILES)
        if source == self._last:
            return
        self._last = source
        self.patches = {}
        image, names, held = self._built
        given = dict(zip(FILES, source, strict=True))
        self.patches = without(yoshi_patches(given.__getitem__, image, names), held)
