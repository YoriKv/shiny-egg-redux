"""Where a build places the level files: the cartridge's runs, and Expandable
levels' rule for a run that has outgrown its room.

**A pool is a run of level files** that the source ``incbin``\\ s back to back,
declared once in ``YI/LevelPools/<name>.asm``: its labels and files in the
cartridge's order and its room, ``!LevelPool_<name>_Room``, the bytes from the
run's start to the end of the free bytes after it. The stock build asserts the
room against what it assembles (``%LEVEL_DATA_POOL_END``), so the number
cannot rot; :func:`pools` reads the files, and nothing here restates them.
:func:`lay_out` refuses a run over its room before asar does, naming it.

**A tail is the free bytes at the end of a bank** the level data may move
into: :data:`TAILS`, in the order they are filled, each declaring its room as
``!LevelTail_<name>_Room`` in ``Banks/<name>.asm``.

**Some levels have no file of their own in the cartridge** (:data:`DERIVED`):
two share one object stream, one has an object stream whose exit list is the
next file's first byte, two have a sprite pointer into another level's
sprite list's ``$FFFF``, two (``$DA``, ``$DB``) are empty slots whose
pointers land in free bytes, and the cartridge has no row for those
Additional level IDs adds (:data:`yi_tools.level_data.ADDED_LEVELS`).
Extraction derives a file for each, which the stock build does not read;
with Expandable levels on, the pointer table names them instead, and
:func:`plan` places each in its level's run, or, for a file that belongs to
no run, as it places a file a run gives up. An added level's files are
placed only with Additional level IDs on too, and a build without it refuses
one that holds data (:func:`lay_out`).

**A level file of no bytes is blank** (:data:`yi_tools.level_data.
BLANK_OBJECTS`, :data:`~yi_tools.level_data.BLANK_SPRITES`): with Expandable
levels on, :func:`plan` places no bytes for it, and :func:`write` emits every
blank file's label at one shared blank stream at the start of the first
tail. The stock build cannot place one, and :func:`lay_out` refuses it by
name.

**Bank ``$51``'s tail is shared with the text before it**: the message and
level-name text (:mod:`yi_tools.asm_text`) ends where the tail starts, and
the ``%FREE_BYTES`` after the tail gives way to it as it does to level data.
So the bytes the text block has grown by (:func:`text_growth`) come off that
tail's room in Expandable levels' plan (:func:`with_text`), and either build
refuses by name text past the whole tail.

**A run may count its room from a block ahead of it**: a bank that sets
``!LevelPool_<name>_Start`` to a label after ``%LEVEL_DATA_POOL`` has the
data from that label to the run counted in the room, so the block can change
length. Bank ``$10``'s is the title screen's (:data:`TITLE_BLOCK`): its list
pointers and its object and slot lists. :func:`pools` measures the block as
the source has it (:func:`block_size`) and takes it off the run's room
(:attr:`Pool.ahead`); the generated file declares the room with it.

**Expandable strings claims room too** (:class:`Claim`, worked out by
:mod:`yi_tools.strings_layout`): the text it moves after bank ``$51``'s
tail (the intro story, the ending, the file select's, the boot screens')
comes off that tail's room with the text block's
growth, and the credits pages it moves to the end of a run come off that
run's room. A run keeps the room it declares (the generated file says so to
``%LEVEL_DATA_POOL_END``); its level files have that room less the claim.

**Expandable levels** (:data:`yi_tools.features.EXPANDABLE_LEVELS`) treats
all the level data's room as one area: every file stays in its home run, in
source order, while the run fits its room. A run over its room gives up the
fewest bytes it can (:func:`giving_up`); those files and the derived files of
no run go largest first, each to the first with room of the runs' free bytes
(after the run's own files), then the tails (:func:`_spread`).
:attr:`Plan.moved` names every file placed outside its home run. :func:`write`
emits the result as the asm the bank files ``incsrc`` behind the feature's
define; what a run leaves goes to the ``%FREE_BYTES`` after it, which fills it
with ``$FF``.

**With Expandable graphics on too**, the bytes from the end of the compressed
streams to :data:`yi_tools.packed.FILL_END` are one further tail
(:class:`AfterGraphics`, :data:`AFTER_TAIL`), filled after the others. The
graphics are placed first and the level data has what they leave, so the
tail is worked out from the compile step's own measure
(:class:`yi_tools.packed.Room`). Its files are placed each where the last
ended, and an object file may cross from one bank into the next: the 65816
reads it through a pointer whose sum carries into the bank byte, and in
``$40-$5F`` the next bank is the next 64 KB of the image
(:func:`yi_tools.rom_map.carried_reach`). A sprite file never crosses: the
SuperFX reads it inside one bank. So the files are ordered to fill each
bank to its border, an object file crossing it (:func:`_after_graphics`);
only when sprite files alone are left and none fits does the next start at
the next bank's first byte, the gap before it ``$FF`` in a labelled free
run (``docs/yi/building.md``). Every other run and tail ends inside its
bank, so nothing placed there can cross.

Standard library only.
"""

from __future__ import annotations

import os
import re
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath

from yi_tools import asm_data, asm_lex, asm_text, packed
from yi_tools.assets import (
    AssetError,
    declared_number,
    free_bytes_span,
    missing_text,
)
from yi_tools.features import (
    ADDITIONAL_LEVEL_IDS,
    EXPANDABLE_GRAPHICS,
    EXPANDABLE_LEVELS,
)
from yi_tools.level_data import (
    ADDED_LEVELS,
    BLANK_OBJECTS,
    BLANK_SPRITES,
    LEVEL_FILE_LABEL,
    LEVEL_FOLDER,
    SPRITE_TERMINATOR,
    level_file,
    level_label,
)
from yi_tools.msu_music import reserved
from yi_tools.paths import GAME_FOLDER

#: Where the pools are declared, within the game folder.
POOL_FOLDER = "LevelPools"
#: The banks whose tails take level data, in the order they are filled. A
#: tail's region is :func:`tail_name` of its bank.
TAILS = ("Bank51", "Bank50")
#: The bank whose tail follows the text block.
TEXT_BANK = "Bank51"
#: What ``Banks/Bank57.asm``'s ``%LEVEL_DATA_TAIL`` calls the tail after the
#: compressed streams.
AFTER_GRAPHICS = "AfterGraphics"
#: The generated asm, inside a build's output directory: the include root,
#: and the folder under it the bank files name.
GENERATED_DIR = ".level-layout"
GENERATED_FOLDER = "ExpandableLevels"

POOL = "pool"
TAIL = "tail"
#: What a refusal calls the block ahead of a run.
AHEAD_NAME = "title screen's object lists"


class LayoutError(AssetError):
    """Level data a build cannot place, or a pool declaration it cannot
    read."""


@dataclass(frozen=True)
class Derived:
    """A level file extraction derives because the cartridge has none."""

    level: int
    #: ``obj`` or ``spr``.
    kind: str
    #: The stock file it starts from, by name without ``.bin``, or ``None``.
    source: str | None
    #: The bytes after the source's.
    suffix: bytes
    #: The stock file whose place it takes in its run, which a build with
    #: Expandable levels then leaves out ...
    supersedes: str | None = None
    #: ... or the stock file whose run it joins, at the run's end. A file
    #: with neither belongs to no run.
    joins: str | None = None

    @property
    def label(self) -> str:
        return level_label(self.level, self.kind)

    @property
    def relative(self) -> PurePosixPath:
        """Where it lives in the assets root."""
        return level_file(self.label)

    @property
    def anchor(self) -> str | None:
        """The stock file that says which run it belongs to; ``None`` for
        none."""
        return self.supersedes or self.joins

    def derive(self, stored: Mapping[PurePosixPath, bytes]) -> bytes:
        """Its bytes, from the stock files as extraction stores them."""
        start = b""
        if self.source is not None:
            start = stored[level_file(self.source)]
        return start + self.suffix


#: Every derived level file, each with why the cartridge has none. The only
#: place in Python these levels are named.
DERIVED: tuple[Derived, ...] = (
    # Its object stream ends with no exit list: the next file's first byte,
    # which has bit 7 set, reads as none.
    Derived(0x7D, "obj", "DATA_169D23", b"\xff", supersedes="DATA_169D23"),
    # It shares its object stream with $D0.
    Derived(0xBF, "obj", "DATA_11DC0F", b"", supersedes="DATA_11DC0F"),
    # It shares its object stream with $BF.
    Derived(0xD0, "obj", "DATA_11DC0F", b"", joins="DATA_11DC0F"),
    # Its sprite pointer is the $FFFF that ends level $51's sprite list.
    Derived(0x19, "spr", None, SPRITE_TERMINATOR, joins="DATA_level_19_obj"),
    # Its sprite pointer is the $FFFF that ends level $C4's sprite list.
    Derived(0xCB, "spr", None, SPRITE_TERMINATOR, joins="DATA_level_CB_obj"),
    # Empty slots, whose pointers land in free bytes, and the levels
    # Additional level IDs adds: blank.
    *(
        Derived(level, kind, None, b"")
        for level in (0xDA, 0xDB, *ADDED_LEVELS)
        for kind in ("obj", "spr")
    ),
)


def derived_files(stored: Mapping[PurePosixPath, bytes]) -> dict[PurePosixPath, bytes]:
    """Every derived file by its path in the assets root, from the stock
    files as extraction stores them."""
    return {derived.relative: derived.derive(stored) for derived in DERIVED}


# -- the pools, as the source declares them ---------------------------------


@dataclass(frozen=True)
class Entry:
    """One file of a run: its label, which is its file's name, and the labels
    of no bytes that sit right after it."""

    label: str
    aliases: tuple[str, ...] = ()

    @property
    def relative(self) -> PurePosixPath:
        return level_file(self.label)


@dataclass(frozen=True)
class Pool:
    name: str
    #: The bytes its level files and the text moved to it may take: the
    #: room it declares less :attr:`reserved`.
    room: int
    entries: tuple[Entry, ...]
    #: The bytes at the end of its free bytes a feature's code takes
    #: (:func:`yi_tools.msu_music.reserved`).
    reserved: int = 0
    #: The bytes of the block ahead of the run its room counts from
    #: (:func:`block_size`), which :attr:`room` is without.
    ahead: int = 0


_LABEL = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):")
_INCBIN = re.compile(r'^[ \t]+incbin[ \t]+"([^"]+)"[ \t]*(?:;.*)?$')


def _pool(path: Path) -> Pool:
    name = path.stem
    text = path.read_text(encoding="utf-8")
    room = declared_number(text, f"LevelPool_{name}_Room", path, LayoutError)
    entries: list[Entry] = []
    pending: str | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith(";") or stripped.startswith("!"):
            continue
        if label := _LABEL.match(line):
            if pending is not None:
                _alias(entries, pending, f"{path}:{number}")
            pending = label[1]
            continue
        incbin = _INCBIN.match(line)
        if incbin is None:
            raise LayoutError(f"{path}:{number}: not a label or an incbin: {stripped}")
        relative = PurePosixPath(incbin[1])
        if pending is None or relative != level_file(pending):
            raise LayoutError(
                f"{path}:{number}: {relative} is not under a label of its own name"
            )
        entries.append(Entry(pending))
        pending = None
    if pending is not None:
        _alias(entries, pending, str(path))
    return Pool(name, room, tuple(entries))


def _alias(entries: list[Entry], label: str, where: str) -> None:
    """Make ``label``, a label of no bytes, an alias of the last file."""
    if not entries:
        raise LayoutError(f"{where}: {label} labels no file")
    last = entries[-1]
    entries[-1] = Entry(last.label, (*last.aliases, label))


def pools(src_dir: Path, features: Sequence[str] = ()) -> tuple[Pool, ...]:
    """Every pool the source declares, by file name, each less what a
    feature of ``features`` reserves of it (MSU-1 music's code in bank
    ``$00``'s, :func:`yi_tools.msu_music.reserved`)."""
    folder = src_dir / GAME_FOLDER / POOL_FOLDER
    found = tuple(_pool(path) for path in sorted(folder.glob("*.asm")))
    if not found:
        raise LayoutError(f"{folder} declares no level pools")
    taken = reserved(src_dir, features)
    measured = []
    for pool in found:
        ahead = block_size(src_dir, pool.name)
        less = taken.get(pool.name, 0)
        if ahead > pool.room - less:
            raise LayoutError(
                f"the {AHEAD_NAME} are {bytes_text(ahead)}, past the "
                f"{pool.room - less:,} bytes of {pool.name}'s room"
            )
        measured.append(
            replace(pool, room=pool.room - less - ahead, reserved=less, ahead=ahead)
        )
    return tuple(measured)


_PINNED = re.compile(r"^\s*!LevelPool_(\w+)_Start\s*=\s*(\w+)", re.MULTILINE)
_INCSRC = re.compile(r'^\s*incsrc\s+"([^"]+)"\s*$')


def block_size(src_dir: Path, name: str) -> int:
    """The bytes of the block ahead of run ``name`` that its room counts
    from, as its bank's file pins it (``!LevelPool_<name>_Start``): from
    that label on, its labels, ``dw`` lines and table files up to the first
    line that is none of these; none for a run that pins nothing. The bank
    is the run's name up to a ``_``: ``Bank15_A`` and ``Bank15_B`` are
    ``Banks/Bank15.asm``'s."""
    path = src_dir / GAME_FOLDER / "Banks" / f"{name.split('_')[0]}.asm"
    text = path.read_text(encoding="utf-8")
    pinned = [label for run, label in _PINNED.findall(text) if run == name]
    if not pinned:
        return 0
    found = re.search(rf"^{pinned[0]}:", text, re.MULTILINE)
    if found is None:
        raise LayoutError(f"{path} has no label {pinned[0]}")
    size = 0
    for line in text[found.end() :].splitlines():
        code = asm_lex.code(line).strip()
        if not code or asm_lex.label(code) is not None:
            continue
        if code.startswith("dw "):
            size += 2 * len(code[3:].split(","))
        elif included := _INCSRC.match(code):
            table = src_dir / GAME_FOLDER / included[1]
            table_text = table.read_text(encoding="utf-8")
            first = re.search(r"^(\w+):", table_text, re.MULTILINE)
            if first is None:
                raise LayoutError(f"{table} has no label")
            size += len(asm_data.run(table_text, first[1], None, str(table)).data)
        else:
            return size
    return size


#: What a tail's region name starts with.
TAIL_PREFIX = "Tail_"


def tail_name(bank: str) -> str:
    """The region, and the generated file, of ``bank``'s tail."""
    return f"{TAIL_PREFIX}{bank}"


#: The region of the tail after the compressed streams.
AFTER_TAIL = tail_name(AFTER_GRAPHICS)


def is_sprite_file(label: str) -> bool:
    """Whether the level file ``label`` is a sprite list; the files the
    source labels by address are object streams."""
    found = LEVEL_FILE_LABEL.fullmatch(label)
    return found is not None and found[2] == "spr"


def tail_rooms(src_dir: Path) -> dict[str, int]:
    """Each tail's free bytes, as its bank declares them, by region, in fill
    order."""
    rooms = {}
    for bank in TAILS:
        path = src_dir / GAME_FOLDER / "Banks" / f"{bank}.asm"
        rooms[tail_name(bank)] = declared_number(
            path.read_text(encoding="utf-8"),
            f"LevelTail_{bank}_Room",
            path,
            LayoutError,
        )
    return rooms


#: Where the bank file places the text block and its tail's free bytes: the
#: text's address, then the address the free bytes start at.
_TEXT_PLACES = re.compile(
    r"%InsertNextPreCompiledCodeBlock\(\$([0-9A-Fa-f]+),[^\n]*\n"
    rf"\s*%LEVEL_DATA_TAIL\({TEXT_BANK}\)\s*\n"
    rf"(?:\s*%MOVED_TEXT\({TAIL_PREFIX}{TEXT_BANK}\)\s*\n)?"
    rf"\s*%FREE_BYTES\(\$([0-9A-Fa-f]+),\s*!LevelTail_{TEXT_BANK}_Room\b"
)


def stock_text_size(bank: str) -> int:
    """The cartridge's bytes of the text block, from the text of
    ``Banks/Bank51.asm``: where its free bytes start less where the text
    does."""
    found = _TEXT_PLACES.findall(bank)
    if len(found) != 1:
        raise LayoutError(
            f"Banks/{TEXT_BANK}.asm places the text and its tail {len(found)} "
            f"times, not once"
        )
    text, free = found[0]
    return int(free, 16) - int(text, 16)


def tail_spans(src_dir: Path) -> dict[str, tuple[int, int]]:
    """Each tail's bus addresses, from the start of its free bytes to their
    end, as its bank file places them, by region, in fill order; for bank
    ``$51``'s, from the start of the text block before it, which grows into
    it."""
    spans = {}
    for bank in TAILS:
        path = src_dir / GAME_FOLDER / "Banks" / f"{bank}.asm"
        text = path.read_text(encoding="utf-8")
        start, end = free_bytes_span(text, f"LevelTail_{bank}_Room", path, LayoutError)
        if bank == TEXT_BANK:
            start -= stock_text_size(text)
        spans[tail_name(bank)] = (start, end)
    return spans


def text_growth(src_dir: Path) -> int:
    """The bytes ``src_dir``'s text block has grown by past the cartridge's;
    below zero, shrunk by."""
    game = src_dir / GAME_FOLDER
    bank = (game / "Banks" / f"{TEXT_BANK}.asm").read_text(encoding="utf-8")
    text = (game / asm_text.TEXT_FILE).read_text(encoding="utf-8")
    return asm_text.block_size(text) - stock_text_size(bank)


@dataclass(frozen=True)
class Claim:
    """The room Expandable strings' text takes from the level data's."""

    #: The bytes of the text moved after :data:`TEXT_BANK`'s tail
    #: (:data:`yi_tools.strings_layout.TAIL_HOMES`), which come off it.
    tail: int = 0
    #: The bytes of the credits pages moved to the end of a run, by the
    #: run's name, which come off its room.
    pools: Mapping[str, int] = field(default_factory=dict)


#: What a build without Expandable strings claims.
NO_CLAIM = Claim()


def with_text(
    rooms: Mapping[str, int], growth: int, claim: Claim = NO_CLAIM
) -> dict[str, int]:
    """``rooms`` (:func:`tail_rooms`) with :data:`TEXT_BANK`'s tail less the
    text block's ``growth`` and ``claim``'s; :class:`LayoutError` when the
    text alone is past the tail."""
    name = tail_name(TEXT_BANK)
    taken = growth + claim.tail
    if taken > rooms[name]:
        what = f"the text in bank $51 has grown by {bytes_text(growth)}"
        if claim.tail:
            what += (
                f" and the text Expandable strings moves after it takes "
                f"{bytes_text(claim.tail)}"
            )
        raise LayoutError(
            f"{what}, {bytes_text(taken - rooms[name])} past the {rooms[name]:,} free "
            f"bytes after it"
        )
    return {**rooms, name: rooms[name] - taken}


@dataclass(frozen=True)
class AfterGraphics:
    """The bytes after the compressed streams, which a build with Expandable
    levels and Expandable graphics gives the level data: from the bus address
    the streams end at to :data:`yi_tools.packed.FILL_END`'s, which the
    graphics and the level data share, the graphics placed first."""

    start: int
    end: int
    #: The bytes the compressed streams take, and the bytes from their
    #: run's start to :attr:`end`, which the two share.
    graphics: int
    shared: int

    @classmethod
    def of(cls, room: packed.Room, fill_end: int) -> AfterGraphics:
        """What the streams of ``room``, their fill ending at bus address
        ``fill_end``, leave; nothing when they need more than they have."""
        start = min(room.end(fill_end), fill_end)
        return cls(start, fill_end, room.used, room.shipped + room.free)

    @property
    def room(self) -> int:
        """The bytes the level data has there."""
        return self.end - self.start

    def describe(self) -> str:
        """The share, as a refusal says it."""
        return (
            f"the compressed graphics take {self.graphics:,} of the "
            f"{self.shared:,} bytes they share with the level data up to "
            f"{packed.FILL_END}"
        )


def after_graphics(src_dir: Path, room: packed.Room) -> AfterGraphics:
    """What the compressed streams of ``room`` (:func:`yi_tools.packed.
    price`) leave the level data in ``src_dir``'s cartridge."""
    return AfterGraphics.of(room, packed.fill_end(src_dir))


# -- the plan ----------------------------------------------------------------


@dataclass(frozen=True)
class Region:
    """A pool or a tail as a build fills it."""

    name: str
    kind: str
    #: The bytes its level files may take: a run's declared room less what
    #: the text claims of it (:attr:`claimed`).
    room: int
    #: The files placed in it, in order: a run's own that it keeps, then
    #: those Expandable levels' plan moves into it (:attr:`Plan.moved`).
    entries: tuple[Entry, ...]
    used: int
    claimed: int = 0
    #: The bytes a feature's code takes of a run's room
    #: (:attr:`Pool.reserved`), which :attr:`room` is without.
    reserved: int = 0
    #: The bytes of the block ahead of a run (:attr:`Pool.ahead`), which
    #: :attr:`room` is without.
    ahead: int = 0
    #: Where each of :attr:`entries` starts, as bus addresses: the tail
    #: after the compressed streams only.
    starts: tuple[int, ...] = ()
    #: The bytes left before the sprite files moved to a bank's first byte.
    gaps: int = 0

    @property
    def free(self) -> int:
        return self.room - self.used - self.gaps

    @property
    def over(self) -> int:
        """The bytes its files need past its room; none or fewer fits."""
        return self.used - self.room


@dataclass(frozen=True)
class Plan:
    """Where every level file goes."""

    #: Whether it is Expandable levels' plan, or the cartridge's.
    expandable: bool
    #: The pools, then the tails (the latter only in Expandable levels' plan).
    regions: tuple[Region, ...]
    #: Each file's size, by label.
    sizes: Mapping[str, int]
    #: Each file's region, by label; a blank file's is the region of the
    #: blank stream (Expandable levels' plan only).
    placed: Mapping[str, str]
    #: The files of no bytes, in source order: Expandable levels' plan stacks
    #: their labels at the blank stream; the cartridge's cannot build them.
    blank: tuple[Entry, ...] = ()
    #: The room after the compressed streams, with Expandable graphics on
    #: too; its tail (:data:`AFTER_TAIL`) is the last of :attr:`regions`.
    after: AfterGraphics | None = None
    #: The labels of the files placed outside their home run
    #: (:func:`home_runs`), the derived files of no run with them, in
    #: :attr:`regions`' order: Expandable levels' plan only.
    moved: tuple[str, ...] = ()

    def region(self, name: str) -> Region:
        return next(region for region in self.regions if region.name == name)

    @property
    def pools(self) -> tuple[Region, ...]:
        return tuple(region for region in self.regions if region.kind == POOL)

    @property
    def tails(self) -> tuple[Region, ...]:
        return tuple(region for region in self.regions if region.kind == TAIL)

    @property
    def overflowing(self) -> tuple[Region, ...]:
        """The pools over their room: none in a plan a build can use."""
        return tuple(region for region in self.pools if region.over > 0)

    @property
    def over(self) -> int:
        """The bytes the pools need past their rooms, together."""
        return sum(region.over for region in self.overflowing)


#: The size of a level file, by its path in the assets root.
type Sizer = Callable[[PurePosixPath], int]


def file_sizes(assets_dir: Path) -> Sizer:
    """The sizes of the level files in ``assets_dir``; a file missing from
    it raises :class:`LayoutError`."""

    def size(relative: PurePosixPath) -> int:
        try:
            return (assets_dir / relative).stat().st_size
        except FileNotFoundError:
            raise LayoutError(missing_text(assets_dir, relative)) from None

    return size


def _with_derived(
    found: Sequence[Pool], added: bool
) -> tuple[list[tuple[Pool, list[Entry]]], list[Entry]]:
    """Each pool's entries as a build with Expandable levels has them: a
    superseded file replaced, a joining one added at its run's end; and the
    derived files that belong to no run, an added level's only if
    ``added``."""
    entries = [(pool, list(pool.entries)) for pool in found]
    loose: list[Entry] = []
    for derived in DERIVED:
        if derived.level in ADDED_LEVELS and not added:
            continue
        if derived.anchor is None:
            loose.append(Entry(derived.label))
            continue
        home = next(
            (
                (pool, held)
                for pool, held in entries
                if any(entry.label == derived.anchor for entry in pool.entries)
            ),
            None,
        )
        if home is None:
            raise LayoutError(f"no level pool holds {derived.anchor}")
        held = home[1]
        if derived.supersedes:
            at = next(
                index
                for index, entry in enumerate(held)
                if entry.label == derived.supersedes
            )
            held[at] = Entry(derived.label, held[at].aliases)
        else:
            held.append(Entry(derived.label))
    return entries, loose


def _homes(
    found: Sequence[Pool], expandable: bool, added: bool = False
) -> tuple[list[tuple[Pool, list[Entry]]], list[Entry]]:
    """Each of ``found`` with its entries, and the files of no run: as a build
    with Expandable levels has them if ``expandable``, with Additional level
    IDs' too if ``added``, else as the cartridge's."""
    if expandable:
        return _with_derived(found, added)
    return [(pool, list(pool.entries)) for pool in found], []


def home_runs(found: Sequence[Pool], expandable: bool) -> dict[str, str]:
    """Each level file's run of ``found`` by label, as a build with Expandable
    levels has them if ``expandable``, else as the cartridge's; a file of no
    run is absent."""
    homes = _homes(found, expandable)[0]
    return {entry.label: pool.name for pool, held in homes for entry in held}


def placed_labels(
    found: Sequence[Pool], expandable: bool, *, added: bool = False
) -> tuple[str, ...]:
    """The label of every level file a build places, in source order: the
    runs' files, and with Expandable levels the derived files of no run, an
    added level's only with Additional level IDs (``added``)."""
    homes, loose = _homes(found, expandable, added)
    return tuple(entry.label for _pool, held in homes for entry in held) + tuple(
        entry.label for entry in loose
    )


def plan(
    src_dir: Path,
    assets_dir: Path,
    expandable: bool,
    claim: Claim = NO_CLAIM,
    after: AfterGraphics | None = None,
    features: Sequence[str] = (),
) -> Plan:
    """:func:`arrange` of the pools ``src_dir`` declares, less what
    ``features`` reserve of them (:func:`pools`), and with ``expandable``
    its tails, bank ``$51``'s less what its text grew by and ``claim``
    (:func:`with_text`), then those ``after`` the compressed graphics, each
    file's size read from the assets root ``assets_dir``; the added levels'
    files with Additional level IDs among ``features``."""
    rooms = {}
    if expandable:
        rooms = with_text(tail_rooms(src_dir), text_growth(src_dir), claim)
    return arrange(
        pools(src_dir, features),
        rooms,
        file_sizes(assets_dir),
        expandable,
        claim,
        after,
        added=ADDITIONAL_LEVEL_IDS.on(features),
    )


def arrange(
    found: Sequence[Pool],
    rooms: Mapping[str, int],
    size: Sizer,
    expandable: bool,
    claim: Claim = NO_CLAIM,
    after: AfterGraphics | None = None,
    *,
    added: bool = False,
) -> Plan:
    """Where every level file goes in a build whose pools are ``found``, less
    what ``claim`` takes of them, and whose tails have ``rooms``
    (:func:`tail_rooms`, less the text's; the cartridge's plan reads none),
    then ``after``'s, each file's size asked of ``size``: Expandable levels'
    layout if ``expandable``, else the cartridge's, whose pools may be over
    their room (:attr:`Plan.over`) or hold a blank file (:attr:`Plan.blank`);
    Expandable levels' places the added levels' files only if ``added``,
    with Additional level IDs on. Reads nothing.

    Expandable levels' plan raises :class:`LayoutError` saying by how many bytes
    the level data is over when the runs' free bytes and the tails cannot take
    what the pools give up.
    """
    homes, loose = _homes(found, expandable, added)
    every = [entry for _pool, held in homes for entry in held] + loose
    sizes = {entry.label: size(entry.relative) for entry in every}
    blank = tuple(entry for entry in every if not sizes[entry.label])
    runs: list[Region] = []
    given: list[Entry] = []
    for pool, held in homes:
        if expandable:
            held = [entry for entry in held if sizes[entry.label]]
        claimed = claim.pools.get(pool.name, 0)
        room = pool.room - claimed
        kept = list(held)
        if expandable:
            gone = giving_up([sizes[entry.label] for entry in held], room)
            given += [held[at] for at in gone]
            kept = [entry for at, entry in enumerate(held) if at not in gone]
        used = sum(sizes[entry.label] for entry in kept)
        runs.append(
            Region(
                pool.name,
                POOL,
                room,
                tuple(kept),
                used,
                claimed,
                pool.reserved,
                ahead=pool.ahead,
            )
        )
    if not expandable:
        placed = {entry.label: run.name for run in runs for entry in run.entries}
        return Plan(False, tuple(runs), sizes, placed, blank)
    given += [entry for entry in loose if sizes[entry.label]]
    reserved = BLANK_STREAM_LENGTH if blank else 0
    try:
        regions = _spread(runs, rooms, given, sizes, reserved, after)
    except LayoutError as error:
        if claim == NO_CLAIM:
            raise
        taken = claim.tail + sum(claim.pools.values())
        raise LayoutError(
            f"{error}, once the text moved by Expandable strings has "
            f"taken {bytes_text(taken)} of it"
        ) from None
    placed = {
        entry.label: region.name for region in regions for entry in region.entries
    }
    placed |= {entry.label: tail_name(TAILS[0]) for entry in blank}
    away = {entry.label for entry in given}
    moved = tuple(
        entry.label
        for region in regions
        for entry in region.entries
        if entry.label in away
    )
    return Plan(True, tuple(regions), sizes, placed, blank, after, moved)


def giving_up(sizes: Sequence[int], room: int) -> tuple[int, ...]:
    """Which of the level files of ``sizes`` leave a run of ``room`` bytes,
    by index, ascending: none while they fit; else those that leave the
    most bytes that fit kept, the small files kept where there is a choice.

    An exact subset sum: the sums the files reach, largest first and the
    earlier first among equals, as bitsets of ``room + 1`` bits; then from
    the highest reached, back from the smallest file, each kept whenever the
    rest of the sum is reached without it."""
    if sum(sizes) <= room:
        return ()
    order = sorted(range(len(sizes)), key=lambda index: (-sizes[index], index))
    mask = (1 << room + 1) - 1
    reach = [1]
    for index in order:
        reach.append((reach[-1] | reach[-1] << sizes[index]) & mask)
    target = reach[-1].bit_length() - 1
    gone = []
    for step in range(len(order), 0, -1):
        size = sizes[order[step - 1]]
        if size <= target and reach[step - 1] >> (target - size) & 1:
            target -= size
        else:
            gone.append(order[step - 1])
    return tuple(sorted(gone))


def leaving(sizes: Sequence[int], room: int) -> tuple[int, ...]:
    """Which of the pages of ``sizes`` leave a home of ``room`` bytes, by
    index, in the order they leave: none while they fit; else the largest,
    the earlier first among equals, until the rest fit."""
    left = sum(sizes)
    gone = []
    for index in sorted(range(len(sizes)), key=lambda index: (-sizes[index], index)):
        if left <= room:
            break
        gone.append(index)
        left -= sizes[index]
    return tuple(gone)


#: The bytes of the blank stream, which every blank file's label names.
BLANK_STREAM_LENGTH = len(BLANK_OBJECTS) + len(BLANK_SPRITES)


def _spread(
    runs: Sequence[Region],
    tails: Mapping[str, int],
    moving: Sequence[Entry],
    sizes: Mapping[str, int],
    reserved: int,
    after: AfterGraphics | None,
) -> list[Region]:
    """``runs``, holding the files each keeps, then the tails of ``tails``
    and ``after``'s, with ``moving`` placed largest first, the earlier first
    among equals: each in the first with room of the runs' free bytes, in
    order, then the tails of ``tails``, after ``reserved`` bytes at the
    start of the first (the blank stream), each after what is there; what
    none takes after the compressed streams (:func:`_after_graphics`)."""
    blank_home = tail_name(TAILS[0])
    if reserved > tails[blank_home]:
        raise LayoutError(
            f"the blank stream needs {reserved} bytes, and {blank_home} has "
            f"{tails[blank_home]:,}"
        )
    free = {run.name: run.free for run in runs} | dict(tails)
    free[blank_home] -= reserved
    held = {run.name: list(run.entries) for run in runs} | {name: [] for name in tails}
    rest: list[Entry] = []
    for entry in sorted(moving, key=lambda entry: -sizes[entry.label]):
        size = sizes[entry.label]
        name = next((name for name in free if free[name] >= size), None)
        if name is None:
            rest.append(entry)
            continue
        held[name].append(entry)
        free[name] -= size
    placed: list[Entry] = []
    starts: list[int] = []
    at = 0
    if after:
        placed, starts, at = _after_graphics(after, rest, sizes)
    unplaced = [entry for entry in rest if entry not in placed]
    if unplaced:
        need = sum(sizes[entry.label] for entry in unplaced)
        left = sum(free.values()) + (after.end - at if after else 0)
        if need > left:
            what = (
                f"the {sum(run.free for run in runs):,} free bytes the runs "
                f"leave, the {sum(tails.values()):,} at the end of "
                f"{' and '.join(TAILS)}"
            )
            if after:
                what += f" and the {after.room:,} after the compressed graphics"
            shared = f"; {after.describe()}" if after else ""
            raise LayoutError(
                f"the level data is {need - left:,} bytes over the room it has: "
                f"the runs that outgrew their banks give up more than {what} "
                f"can take{shared}"
            )
        first = unplaced[0]
        raise LayoutError(
            f"the level data does not fit: {first.label} "
            f"({sizes[first.label]:,} bytes) fits in no run or tail with room "
            f"for it, though {left:,} bytes are free across them"
        )
    regions = [
        replace(run, entries=tuple(held[run.name]), used=run.room - free[run.name])
        for run in runs
    ]
    regions += [
        Region(name, TAIL, room, tuple(held[name]), room - free[name])
        for name, room in tails.items()
    ]
    if after:
        used = sum(sizes[entry.label] for entry in placed)
        regions.append(
            Region(
                AFTER_TAIL,
                TAIL,
                after.room,
                tuple(placed),
                used,
                starts=tuple(starts),
                gaps=at - after.start - used,
            )
        )
    return regions


def _after_graphics(
    after: AfterGraphics, files: Sequence[Entry], sizes: Mapping[str, int]
) -> tuple[list[Entry], list[int], int]:
    """``files`` placed after the compressed streams, ordered so no bank
    border wastes room, each where the last ended: before each border the
    largest sprite file that ends inside the bank; else the object file that
    crosses it, the smallest larger than the bytes left, or with none the
    largest; else, with only sprite files left, the next starts at the
    border. The files placed in order, their starts, and the bus address the
    last ends at: placing stops at a file that would end past
    :attr:`AfterGraphics.end`, or at that end, the files left unplaced."""
    sprites = [entry for entry in files if is_sprite_file(entry.label)]
    objects = [entry for entry in files if not is_sprite_file(entry.label)]
    placed: list[Entry] = []
    starts: list[int] = []
    at = end = after.start
    while sprites or objects:
        border = min(((at >> 16) + 1) << 16, after.end)
        room = border - at
        pick = next((entry for entry in sprites if sizes[entry.label] <= room), None)
        if pick is None and objects:
            crossing = [entry for entry in objects if sizes[entry.label] > room]
            pick = (
                min(crossing, key=lambda entry: sizes[entry.label])
                if crossing
                else objects[0]
            )
        if pick is None:
            if border == after.end:
                break
            at = border
            continue
        if at + sizes[pick.label] > after.end:
            break
        (sprites if pick in sprites else objects).remove(pick)
        placed.append(pick)
        starts.append(at)
        at = end = at + sizes[pick.label]
    return placed, starts, end


# -- the generated asm -------------------------------------------------------


def _lines(entries: Sequence[Entry]) -> list[str]:
    lines = []
    for entry in entries:
        lines += [f"{entry.label}:", f'\tincbin "{entry.relative}"']
        lines += [f"{alias}:" for alias in entry.aliases]
        lines.append("")
    return lines


def _blank_lines(blank: Sequence[Entry]) -> list[str]:
    """The blank stream: every blank object file's label, stacked, at
    :data:`BLANK_OBJECTS`, and every blank sprite file's at
    :data:`BLANK_SPRITES`, each file's aliases with it."""
    kinds: dict[str, list[str]] = {"obj": [], "spr": []}
    for entry in blank:
        match = LEVEL_FILE_LABEL.fullmatch(entry.label)
        if match is None:
            raise LayoutError(f"{entry.label} is empty and is not a level's own file")
        kinds[match[2]] += [
            f"{entry.label}:",
            *(f"{alias}:" for alias in entry.aliases),
        ]
    return [
        "; The blank stream: every level file of no bytes names it.",
        *kinds["obj"],
        *asm_lex.db_rows(BLANK_OBJECTS),
        *kinds["spr"],
        *asm_lex.db_rows(BLANK_SPRITES),
        "",
    ]


def write(found: Plan, output_dir: Path) -> Path:
    """Emit ``found``, Expandable levels' plan, as the asm the bank files
    ``incsrc``: per pool its room, the files it keeps, then those moved into
    it, per tail the files moved there, the tail after the compressed streams as
    :func:`_after_lines` places it. Into ``output_dir``/:data:`GENERATED_DIR`,
    replacing what an earlier build left; that directory is returned for the
    include path."""
    assert found.expandable
    root = output_dir / GENERATED_DIR
    folder = root / GENERATED_FOLDER
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for region in found.regions:
        lines = [
            f"; Written by yi_tools/level_layout.py for a build with "
            f"{EXPANDABLE_LEVELS.name} on: {region.used:,} of {region.room:,} bytes.",
            "",
        ]
        if region.kind == POOL:
            declared = region.room + region.claimed + region.reserved + region.ahead
            lines += [f"!LevelPool_{region.name}_Room = {declared}", ""]
        elif region.name == tail_name(TAILS[0]) and found.blank:
            lines += _blank_lines(found.blank)
        if region.name == AFTER_TAIL:
            lines += _after_lines(found, region)
        elif region.kind == POOL:
            moved = set(found.moved)
            own = [entry for entry in region.entries if entry.label not in moved]
            lines += _lines(own)
            if len(own) < len(region.entries):
                lines += ["; Moved here from other runs.", ""]
                lines += _lines(region.entries[len(own) :])
        else:
            lines += _lines(region.entries)
        (folder / f"{region.name}.asm").write_text(
            "\n".join(lines), encoding="utf-8", newline="\n"
        )
    return root


def _after_lines(found: Plan, region: Region) -> list[str]:
    """The tail after the compressed streams: asserted to start where they
    end, each file at its start, the bytes before a sprite file moved to a
    bank's first byte a labelled free run, each sprite file asserted to end
    in the bank it starts in, and the whole asserted inside its room."""
    after = found.after
    assert after is not None
    lines = [
        f"!LevelTail_{AFTER_GRAPHICS}_Room = {region.room}",
        f'assert pc() == ${after.start:06X}, "The compressed streams do not end '
        f'where yi_tools/packed.py measured them to, ${after.start:06X}."',
        "",
    ]
    at = after.start
    for entry, start in zip(region.entries, region.starts, strict=True):
        if start != at:
            lines += [
                "%FREE_BYTES_START()",
                f"\tfillbyte $FF : fill ${start:06X}-pc()",
                "%FREE_BYTES_END()",
            ]
        lines += _lines([entry])
        if is_sprite_file(entry.label):
            lines += [
                f'assert (pc()-1)>>16 == {entry.label}>>16, "{entry.label} '
                f"crosses a bank border, which the SuperFX does not read a "
                f'sprite list across."',
                "",
            ]
        at = start + found.sizes[entry.label]
    lines.append(
        f'assert pc() <= ${after.end:06X}, "{region.name} is past its '
        f'{region.room:,} bytes."'
    )
    return lines


def stock_blank(assets_dir: Path) -> list[str]:
    """The labels of ``assets_dir``'s level files of no bytes that the stock
    build reads: every one but a derived file. One listing, no source; a
    root with no level files has none of no bytes, and asar names what is
    missing."""
    folder = assets_dir / LEVEL_FOLDER
    if not folder.is_dir():
        return []
    derived = {one.relative.name for one in DERIVED}
    with os.scandir(folder) as found:
        return sorted(
            Path(entry.name).stem
            for entry in found
            if entry.name.endswith(".bin")
            and entry.name not in derived
            and not entry.stat().st_size
        )


def unbuilt_added(assets_dir: Path) -> list[str]:
    """The labels of ``assets_dir``'s added levels' files
    (:data:`yi_tools.level_data.ADDED_LEVELS`) that hold data, which only a
    build with Additional level IDs reads. A file missing holds none."""
    held = []
    for derived in DERIVED:
        if derived.level not in ADDED_LEVELS:
            continue
        try:
            size = (assets_dir / derived.relative).stat().st_size
        except FileNotFoundError:
            continue
        if size:
            held.append(derived.label)
    return held


def bytes_text(count: int) -> str:
    """``count`` bytes, in words."""
    return f"{count:,} byte" if count == 1 else f"{count:,} bytes"


def overflowing_text(over: Sequence[Region]) -> str:
    """The runs of ``over`` as a refusal names them: each by the bytes it is
    over, and the room the credits, MSU-1 music's code and the title
    screen's object lists take of it."""
    return ", ".join(
        f"{run.name} by {bytes_text(run.over)}" + _taken(run) for run in over
    )


def _taken(run: Region) -> str:
    taken = [
        f"the {what} take {bytes_text(count)} of it"
        for what, count in (
            ("credits", run.claimed),
            ("MSU-1 music's code and tracks", run.reserved),
            (AHEAD_NAME, run.ahead),
        )
        if count
    ]
    return f" ({' and '.join(taken)})" if taken else ""


def lay_out(
    src_dir: Path,
    assets_dir: Path,
    output_dir: Path,
    features: Sequence[str],
    claim: Claim,
    graphics: packed.Room,
) -> tuple[Plan, Path] | None:
    """The compile step's part for the level files, with ``claim`` the room
    Expandable strings' text takes and ``graphics`` what the compile step
    measured of the compressed streams, which a build with Expandable
    graphics on too needs: with Expandable levels on, :func:`plan` (with
    :func:`after_graphics` then) and :func:`write`, returning the plan and
    the include root; otherwise
    nothing, as the stock build reads the pools as declared, once
    :class:`LayoutError` has refused by name a blank file there, which the
    stock pointer table would point into the next file, a run over its
    room, and bank ``$51``'s text past its tail, which asar would refuse
    less plainly. Either refuses by name, without Additional level IDs, an
    added level's file that holds data (:func:`unbuilt_added`), which the
    build would leave out."""
    if not ADDITIONAL_LEVEL_IDS.on(features) and (held := unbuilt_added(assets_dir)):
        raise LayoutError(
            f"{', '.join(held)}: an added level, "
            f"${ADDED_LEVELS.start:02X}-${ADDED_LEVELS.stop - 1:02X}, is built "
            f"only with {ADDITIONAL_LEVEL_IDS.name} on"
        )
    if not EXPANDABLE_LEVELS.on(features):
        with_text(tail_rooms(src_dir), text_growth(src_dir), claim)
        if blank := stock_blank(assets_dir):
            raise LayoutError(
                f"{', '.join(blank)}: a level file of no bytes is a blank level, "
                f"which only a build with {EXPANDABLE_LEVELS.name} can place"
            )
        if over := plan(src_dir, assets_dir, False, claim, None, features).overflowing:
            raise LayoutError(
                f"the level data is over its runs' room: {overflowing_text(over)}; "
                f"only a build with {EXPANDABLE_LEVELS.name} can move what does "
                f"not fit"
            )
        return None
    after = None
    if EXPANDABLE_GRAPHICS.on(features):
        after = after_graphics(src_dir, graphics)
    found = plan(src_dir, assets_dir, True, claim, after, features)
    return found, write(found, output_dir)
