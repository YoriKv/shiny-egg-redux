"""What is in the project's last build, bank by bank, and where its free bytes
are.

Read from the build alone: :attr:`Project.rom`, the two symbol files beside
it and the build state. The banks are the ROM map's
(:func:`yi_tools.rom_map.banks`), read through the project so an overlaid
map wins. Four kinds of run are laid over them, each from labels the build
wrote:

- **level data**: a run of level files back to back, from the first label of
  the run to the next label that is not a level file's;
- **graphics**: the run of compressed streams
  (:data:`yi_tools.packed.RUN_START` to :data:`~yi_tools.packed.RUN_END`);
- **free**: each run of free bytes either pass labeled
  (:func:`yi_tools.symbols.free_runs`);
- **text**: the text Expandable strings moved and the fill it left in each
  home (:data:`yi_tools.symbols.MOVED_TEXT_LABEL`,
  :data:`~yi_tools.symbols.TEXT_FILL_LABEL`).

Everything else is ``other``, and is not materialized: a bank is the ground
its runs lie on. Runs are measured in image offsets, and one that crosses a
bank is split there, so every segment lies inside one bank.

**The MSU-1 data file** a build with MSU-1 data writes beside the ROM is a
bar of its own (:class:`DataFile`), from the build state's record of its
parts (:func:`shiny_egg.build.built_data_file`): the stamp, then each part,
its kind what :func:`_part_owner` says it holds.

Qt-free: :mod:`shiny_egg.ui.memory_map_dialog` paints what this produces.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.build import built_data_file, needs_build
from shiny_egg.project import TARGET, Project
from shiny_egg.wording import quantity
from yi_tools import added_graphics, audio_songs, msu, rom_map
from yi_tools.build_outputs import symbol_files
from yi_tools.packed import RUN_END, RUN_START
from yi_tools.paths import GAME_FOLDER
from yi_tools.strings_layout import CREDITS_POOL, HOMES, TAIL_FILE
from yi_tools.symbols import (
    BANK_MARKER_LABEL,
    FREE_BYTES_LABEL,
    MOVED_TEXT_LABEL,
    SUPERFX_CLAIMED_LABEL,
    TEXT_FILL_LABEL,
    SymbolFile,
    SymbolTable,
    load_symbol_file,
)

LEVEL_DATA = "level"
GRAPHICS = "graphics"
FREE = "free"
TEXT = "text"
OTHER = "other"
#: The data file's stamp, the kind of its first segment.
STAMP = "stamp"

#: What each run of moved text holds, by its file's name.
_MOVED = {
    TAIL_FILE: "the intro story, the ending, the file select's text and the "
    "boot screens",
    CREDITS_POOL: "the credits pages moved out of their original place",
}


@dataclass(frozen=True)
class Segment:
    """One run of the image inside one bank."""

    kind: str
    #: The label the run starts at.
    name: str
    #: Where it starts in the image.
    offset: int
    size: int
    #: A note for the reader, or nothing.
    detail: str = ""

    @property
    def end(self) -> int:
        return self.offset + self.size


@dataclass(frozen=True)
class Bank:
    """One bank as the source names it, and the runs laid over it."""

    bank: rom_map.Bank
    #: Lowest first; none overlaps another.
    segments: tuple[Segment, ...]

    @property
    def number(self) -> int:
        return self.bank.number

    @property
    def offset(self) -> int:
        return self.bank.offset

    @property
    def size(self) -> int:
        return self.bank.size

    @property
    def label(self) -> str:
        return f"${self.number:02X}"

    @property
    def free(self) -> int:
        return _total(self.segments, FREE)

    def address(self, offset: int) -> int:
        """The bus address of an image offset in this bank."""
        return self.bank.address(offset)

    def segment_at(self, offset: int) -> Segment | None:
        """The run an image offset is in, or ``None`` for ``other``."""
        return next(
            (one for one in self.segments if one.offset <= offset < one.end), None
        )


@dataclass(frozen=True)
class Named:
    """A label and the address the source gives it."""

    name: str
    address: int


@dataclass(frozen=True)
class DataFile:
    """The MSU-1 data file of a project's last build: the stamp, then each
    part, as segments measured in offsets into the file, each part's kind
    its owner (:func:`_part_owner`) and its name the part's. It has
    no capacity: its size is what its parts take."""

    segments: tuple[Segment, ...]

    @property
    def size(self) -> int:
        return self.segments[-1].end

    def segment_at(self, offset: int) -> Segment:
        return next(one for one in self.segments if one.offset <= offset < one.end)

    @property
    def kinds(self) -> dict[str, int]:
        """Each kind's bytes, in the order the file first holds it."""
        found: dict[str, int] = {}
        for one in self.segments:
            found[one.kind] = found.get(one.kind, 0) + one.size
        return found


def _part_owner(name: str) -> str:
    """What the part named ``name`` holds, in a person's words, by the
    feature that names it: ``added graphics``
    (:func:`yi_tools.added_graphics.is_part`), ``imported songs``
    (:func:`yi_tools.audio_songs.is_part`). :class:`ValueError` for a name
    no feature gives a part."""
    if added_graphics.is_part(name):
        return added_graphics.PART_OWNER
    if audio_songs.is_part(name):
        return audio_songs.PART_OWNER
    raise ValueError(f"no feature puts a part named {name!r} in the MSU-1 data file")


def data_file(parts: Iterable[tuple[str, int]]) -> DataFile:
    """The data file of ``parts``, each a part's name and length in the
    file's order after the stamp."""
    segments = [Segment(STAMP, STAMP, 0, msu.STAMP_BYTES)]
    for name, length in parts:
        at = segments[-1].end
        segments.append(Segment(_part_owner(name), name, at, length))
    return DataFile(tuple(segments))


@dataclass(frozen=True)
class MemoryMap:
    """Every bank of a project's last build, in image order, and its MSU-1
    data file, ``None`` for a build without one."""

    banks: tuple[Bank, ...]
    #: The main pass's labels, less the free bytes' own and the bank markers,
    #: by which a byte is named (:meth:`named`).
    names: SymbolTable
    data_file: DataFile | None = None

    @property
    def size(self) -> int:
        return sum(bank.size for bank in self.banks)

    @property
    def free(self) -> int:
        return sum(bank.free for bank in self.banks)

    @property
    def level_data(self) -> int:
        return _total(self._segments, LEVEL_DATA)

    @property
    def graphics(self) -> int:
        return _total(self._segments, GRAPHICS)

    @property
    def _segments(self) -> Iterable[Segment]:
        return (one for bank in self.banks for one in bank.segments)

    def bank_at(self, offset: int) -> Bank:
        found = bisect_right([bank.offset for bank in self.banks], offset) - 1
        return self.banks[found]

    def named(self, offset: int) -> Named | None:
        """What an image offset is named by: a free run's own label in a free
        run, and anywhere else the nearest main-pass label at or below it in
        its bank; ``None`` when the bank has none below."""
        bank = self.bank_at(offset)
        run = bank.segment_at(offset)
        if run is not None and run.kind == FREE:
            return Named(run.name, bank.address(run.offset))
        found = self.names.label_at(bank.address(offset))
        if found is None:
            return None
        return Named(found.name, bank.address(offset) - found.offset)


@dataclass(frozen=True)
class Reading:
    """What the window shows of a project: its last build's map, or ``None``
    with no build, and whether the project has changed since."""

    map: MemoryMap | None
    stale: bool


def read(project: Project) -> Reading:
    """``project``'s last build and whether a build is owed. Seconds of
    reading on a large tree: the window calls it off the UI thread."""
    if not project.built:
        return Reading(None, stale=True)
    return Reading(memory_map(project), needs_build(project))


def memory_map(project: Project) -> MemoryMap:
    """Lay out ``project``'s last build. The ROM and its symbol files must be
    there (:func:`read` asks)."""
    text = project.read(Path(GAME_FOLDER, rom_map.rom_map_file(TARGET)))
    skeleton = rom_map.banks(text.decode("utf-8"), TARGET.size)
    main_path, superfx_path = symbol_files(project.rom)
    main, superfx = load_symbol_file(main_path), load_symbol_file(superfx_path)
    free = [
        Segment(FREE, one.name, one.start, one.end - one.start)
        for one in rom_map.free_spans(main, superfx)
    ]
    free_at = {one.offset: one for one in free}
    runs = [
        *(_level_run(run, free_at.get(run.end)) for run in rom_map.level_runs(main)),
        _graphics(main),
        *free,
        *_text(main),
    ]
    names = SymbolTable(
        SymbolFile(
            labels=[
                (name, address)
                for name, address in main.labels
                if not FREE_BYTES_LABEL.match(name)
                and not SUPERFX_CLAIMED_LABEL.match(name)
                and not BANK_MARKER_LABEL.match(name)
                and not MOVED_TEXT_LABEL.match(name)
            ]
        )
    )
    parts = built_data_file(project)
    return MemoryMap(
        _by_bank(runs, skeleton), names, None if parts is None else data_file(parts)
    )


def _graphics(main: SymbolFile) -> Segment:
    found = dict(main.labels)
    start, end = rom_map.image_span(found[RUN_START], found[RUN_END])
    return Segment(GRAPHICS, RUN_START, start, end - start)


def _text(main: SymbolFile) -> list[Segment]:
    """The runs of moved text and the homes' fills the build labeled; an
    empty one is none."""
    halves: dict[tuple[str, str], dict[str, int]] = {}
    for name, address in main.labels:
        for kind, pattern in (("moved", MOVED_TEXT_LABEL), ("fill", TEXT_FILL_LABEL)):
            if found := pattern.match(name):
                halves.setdefault((kind, found[1]), {})[found[2]] = address
    homes = {home.name: home.what for home in HOMES}
    found = []
    for (kind, name), pair in sorted(halves.items()):
        start, end = rom_map.image_span(pair["start"], pair["end"])
        if end == start:
            continue
        size = quantity(end - start, "byte")
        if kind == "moved":
            label = f"MOVED_TEXT_{name}_start"
            detail = f"{_MOVED[name]}, moved by Expandable strings, {size}"
        else:
            label = f"TEXT_FILL_{name}_start"
            detail = f"the old place of {homes[name]}, now filler, {size}"
        found.append(Segment(TEXT, label, start, end - start, detail))
    return found


def _level_run(run: rom_map.LevelRun, free: Segment | None) -> Segment:
    """One run of level files, named by its first, saying what follows it
    when that is free bytes."""
    files = sum(len(names) for names in run.files)
    size = run.end - run.start
    detail = f"{quantity(files, 'level file')}, {quantity(size, 'byte')}"
    if free is not None:
        detail += f", then {quantity(free.size, 'free byte')}"
    return Segment(LEVEL_DATA, run.files[0][0], run.start, size, detail)


def _by_bank(
    runs: list[Segment], skeleton: tuple[rom_map.Bank, ...]
) -> tuple[Bank, ...]:
    """Cut the runs into banks, splitting any that crosses one."""
    rows: dict[int, list[Segment]] = {bank.offset: [] for bank in skeleton}
    starts = sorted(rows)
    for one in runs:
        at = one.offset
        while at < one.end:
            bank = skeleton[bisect_right(starts, at) - 1]
            stop = min(one.end, bank.end)
            rows[bank.offset].append(
                Segment(one.kind, one.name, at, stop - at, one.detail)
            )
            at = stop
    made = []
    for bank in skeleton:
        segments = sorted(rows[bank.offset], key=lambda one: one.offset)
        for before, after in zip(segments, segments[1:], strict=False):
            if before.end > after.offset:
                raise ValueError(f"{before.name} overlaps {after.name}")
        made.append(Bank(bank, tuple(segments)))
    return tuple(made)


def _total(segments: Iterable[Segment], kind: str) -> int:
    return sum(one.size for one in segments if one.kind == kind)
