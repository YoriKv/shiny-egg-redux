"""The object loader run alone: a level's Map16 buffer without loading the level.

From any running level, :func:`load_objects` points the parser at an object
stream and calls ``CODE_unpack_header_then_load_objects``. What it leaves in
:data:`BUFFER`, :data:`SCREENS` and the exit table is what a game-mode load of
that stream leaves; VRAM and CGRAM stay the running level's.
``docs/yi/level-canvas.md`` has what this rests on.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence

from yi_tools.emu import ram
from yi_tools.emu.core import FRAME_CYCLES, CallStopped, CpuOnlyCall, MesenCore
from yi_tools.level_data import LEVEL_POINTERS, pointer_offset
from yi_tools.level_data import record_offsets as record_offsets
from yi_tools.rom_map import rom_offset
from yi_tools.symbols import SymbolTable
from yi_tools.symbols_memory import WRAM_BANK

#: The level's Map16 buffer, 64 pages of 256 two-byte cells.
BUFFER = ram.wram("RAM_YI_Level_LevelDataBuffer")
BUFFER_LENGTH = 0x8000
#: The same on the 65816's bus.
BUFFER_BUS = (WRAM_BANK << 16) + BUFFER
#: The screen table in ``gsuram``: one byte per screen, its page in bits 0-5.
SCREENS = ram.gsuram("EXRAM_YI_Level_ScreenIDTable")
SCREEN_COUNT = 0x80
#: The parser's pointer to the stream, three bytes of ``wram``.
POINTER = ram.wram("RAM_YI_Level_LevelDataPtrLo")
#: The parser's offset into the stream, a word of ``wram``.
OFFSET = ram.wram("RAM_YI_Level_ObjectStreamOffsetLo")
#: Frames of 65816 time a load may take; the longest shipped level takes 220.
BUDGET = 900 * FRAME_CYCLES
#: Entries the write log holds for one load; the largest shipped needs 70,798.
LOG_CAPACITY = 0x40000
#: The loader, and where it goes when a screen cannot have a page.
LOADER = "CODE_unpack_header_then_load_objects"
#: What a level load calls once it has unpacked the header itself: the
#: loader's entry past the unpacking, which :func:`load_in_place` steps out of.
STREAM_LOADER = "CODE_load_level_object_stream"
OVERFLOW = "CODE_resolve_screen_overflow"
#: The top of the loader's record loop: passed once per record, then once for
#: the terminator.
RECORD_LOOP = "CODE_108BAF"
#: A page is 256 two-byte cells of :data:`BUFFER`; a screen's byte in
#: :data:`SCREENS` names its page in these bits, page 0 for none.
PAGE_BYTES = 0x200
PAGE_BITS = 0x3F
#: The page cursor: a screen given a page moves it on by one, extended ``$FF``
#: back by one. And the pages taken, a byte each, non-zero when taken; page 0
#: is never marked.
CURSOR = ram.wram("RAM_YI_Level_ScreenPageCursor")
SLOTS = 0x0D4E
PAGE_COUNT = 0x40
#: The extended objects that change the screen table: ``$FB`` gives the screen
#: its cell byte names the page of the record's own screen, ``$FF`` takes the
#: record's screen's page away and clears it.
SHARE_PAGE = 0xFB
FREE_PAGE = 0xFF


class LoaderStopped(Exception):
    """The loader reached :data:`OVERFLOW`, where the cartridge hangs
    (``CODE_109A85``): a screen a record reaches cannot have a page. One of
    the two kinds below says why."""

    def __init__(self, message: str, offset: int) -> None:
        super().__init__(message)
        #: Where the record being stamped at the stop ends.
        self.offset = offset
        #: From :func:`footprints`: the index of that record, and the cells of
        #: each record before it.
        self.record: int | None = None
        self.footprints: list[set[int]] = []


class OffGrid(LoaderStopped):
    """The record leaves the level's grid: it reaches a screen above or below
    the 128 (``$80``) the screen table has."""

    def __init__(self, offset: int) -> None:
        super().__init__(
            f"the record ending at stream offset {offset} leaves the grid", offset
        )


class PagesSpent(LoaderStopped):
    """The level has used up its screen pages: the record reaches a screen
    without a page when the cursor comes around to 0, or it leaves the grid
    after a screen was given page 0, the page of screens without one
    (``docs/yi/level-canvas.md``). The record is where the pages ran out,
    not what spent them."""

    def __init__(self, offset: int) -> None:
        super().__init__(
            "the level has used up its screen pages at the record ending at "
            f"stream offset {offset}",
            offset,
        )


def _pointer_at(symbols: SymbolTable, level: int, kind: str) -> int:
    """The ``rom`` offset of level-data ID ``level``'s ``obj`` or ``spr``
    pointer."""
    return pointer_offset(rom_offset(symbols.names[LEVEL_POINTERS]), level, kind)


def stream_pointer(core: MesenCore, symbols: SymbolTable, level: int) -> int:
    """The address of level-data ID ``level``'s object stream."""
    at = _pointer_at(symbols, level, "obj")
    return int.from_bytes(core.read("rom", at, 3), "little")


def set_stream_pointer(
    core: MesenCore, symbols: SymbolTable, level: int, pointer: int
) -> None:
    """Point level-data ID ``level`` at another object stream, in the mapped
    ROM: a game-mode load of the level then reads that one."""
    at = _pointer_at(symbols, level, "obj")
    core.write("rom", at, pointer.to_bytes(3, "little"))


def sprite_pointer(core: MesenCore, symbols: SymbolTable, level: int) -> int:
    """The address of level-data ID ``level``'s sprite stream."""
    at = _pointer_at(symbols, level, "spr")
    return int.from_bytes(core.read("rom", at, 3), "little")


def set_sprite_pointer(
    core: MesenCore, symbols: SymbolTable, level: int, pointer: int
) -> None:
    """Point level-data ID ``level`` at another sprite stream, in the mapped
    ROM: a game-mode load of the level then spawns from that one."""
    at = _pointer_at(symbols, level, "spr")
    core.write("rom", at, pointer.to_bytes(3, "little"))


def load_objects(
    core: MesenCore, symbols: SymbolTable, pointer: int, cpu_only: bool = False
) -> None:
    """Unpack the header at ``pointer`` and stamp its object stream, from a
    running level. Raises :class:`OffGrid` or :class:`PagesSpent` instead of
    hanging.

    ``cpu_only`` runs it by :meth:`MesenCore.call_cpu_only`: the same bytes,
    several times faster, and a machine fit only for reading and restoring.
    """
    _, stopped = _run_loader(core, symbols, pointer, cpu_only)
    if stopped is not None:
        raise stopped


def _run_loader(
    core: MesenCore, symbols: SymbolTable, pointer: int, cpu_only: bool
) -> tuple[CpuOnlyCall | None, LoaderStopped | None]:
    """The loader run on the stream at ``pointer``: the CPU-only run, marked at
    :data:`RECORD_LOOP` and logging the buffer, or ``None`` under the
    debugger; and where and why it stopped, or ``None``. At :data:`OVERFLOW`,
    X holds the screen that wanted a page: one past the grid left it, one on
    it found the pages spent."""
    core.write("wram", POINTER, pointer.to_bytes(3, "little"))
    loader = symbols.names[LOADER]
    stops = (symbols.names[OVERFLOW],)
    try:
        if not cpu_only:
            core.call(loader, budget=BUDGET, stops=stops)
            return None, None
        run = core.call_cpu_only(
            loader,
            budget=BUDGET,
            stops=stops,
            mark=symbols.names[RECORD_LOOP],
            log=(BUFFER_BUS, BUFFER_BUS + BUFFER_LENGTH),
        )
        return run, None
    except CallStopped as stopped:
        return stopped.run, _stopped(core, stopped)


def _stopped(core: MesenCore, stopped: CallStopped) -> LoaderStopped:
    """The loader at :data:`OVERFLOW`, as the kind of stop it is."""
    offset = core.read_word("wram", OFFSET)
    kind = PagesSpent if _pages_spent(core, stopped.state.x) else OffGrid
    return kind(offset)


def load_in_place(core: MesenCore, symbols: SymbolTable) -> None:
    """From a level load stopped at :data:`STREAM_LOADER`'s entry
    (:func:`yi_tools.emu.game.exit_to_object_loader`), stamp the stream on
    the 65816 alone and leave the machine at the loader's return
    (:meth:`MesenCore.step_out_cpu_only`): the load's own memory there, in a
    fraction of the time, with the clock that much earlier. Raises
    :class:`OffGrid` or :class:`PagesSpent` instead of hanging, the machine
    then fit only for restoring."""
    try:
        core.step_out_cpu_only(budget=BUDGET, stops=(symbols.names[OVERFLOW],))
    except CallStopped as stopped:
        raise _stopped(core, stopped) from None


def _pages_spent(core: MesenCore, screen: int) -> bool:
    """At :data:`OVERFLOW`, asked for ``screen``: whether the level has used
    up its screen pages. Either the cursor came around to 0 for a screen on the
    grid, or a screen was given page 0 before the stop: the cursor has counted
    more pages than :data:`SLOTS` holds taken."""
    if screen < SCREEN_COUNT:
        return True
    taken = sum(1 for slot in core.read("wram", SLOTS, PAGE_COUNT) if slot)
    return core.read_byte("wram", CURSOR) > taken


def footprints(
    core: MesenCore,
    symbols: SymbolTable,
    pointer: int,
    records: Sequence[int],
    terminator: int,
    cpu_only: bool = False,
) -> list[set[int]]:
    """:func:`load_objects`, and the cells each record stamped: per record, the
    offsets into :data:`BUFFER` it wrote, overdrawn cells included. ``records``
    are the stream offsets the records start at and ``terminator`` the offset
    of the ``$FF`` after the last.

    The loader reads a record's first byte before it stamps it, so the read
    stamps of those bytes bound each record's writes in the buffer's write log.

    A stream the loader stops on raises :class:`OffGrid` or
    :class:`PagesSpent` with ``record`` and ``footprints`` filled in.

    ``cpu_only`` runs the loader by :meth:`MesenCore.call_cpu_only`, where the
    passes through :data:`RECORD_LOOP` bound the records instead, and returns
    the same.
    """
    if not cpu_only:
        core.set_write_log_range("wram", BUFFER, BUFFER_LENGTH, LOG_CAPACITY)
        core.reset_access_counters()
    run, stopped = _run_loader(core, symbols, pointer, cpu_only)
    if stopped is not None:
        ends = [*records[1:], terminator]
        if stopped.offset not in ends:
            raise ValueError(
                f"the loader stopped at offset {stopped.offset}, where no record ends"
            )
        stopped.record = ends.index(stopped.offset)
        records = records[: stopped.record + 1]
    if run is not None:
        starts = run.marks
        passes = len(records) + (0 if stopped else 1)
        if len(starts) != passes:
            raise ValueError(
                f"the loader passed {RECORD_LOOP} {len(starts)} times for "
                f"{len(records)} records" + ("" if stopped else " and the terminator")
            )
        writes = [(address - BUFFER_BUS, clock) for address, clock in run.writes]
    else:
        counters = core.access_counters("rom", rom_offset(pointer), terminator + 1)
        starts = [counters[at].read_stamp for at in records]
        if not stopped:
            starts.append(counters[terminator].read_stamp)
        if 0 in starts or starts != sorted(starts):
            raise ValueError(
                "the loader did not read the records at these offsets in order"
            )
        writes = [(address - BUFFER, clock) for address, clock in core.write_log()]
    stamped: list[set[int]] = [set() for _ in starts[:-1]]
    for offset, clock in writes:
        record = bisect_right(starts, clock) - 1
        if 0 <= record < len(stamped):
            stamped[record].add(offset & ~1)
    if stopped:
        stopped.footprints = stamped
        raise stopped
    return stamped


def screen_cells(
    stream: bytes,
    records: Sequence[int],
    stamped: Sequence[set[int]],
    screens: bytes,
) -> list[set[tuple[int, int]]]:
    """Each record's :func:`footprints` as ``(screen, cell)`` pairs, ``cell``
    0-255 in the screen: a write is on the screens its page belonged to when it
    was made. ``screens`` is the table the load left; a write on page 0, the
    page of every screen without one, is on no screen.

    The table changes under the records (``docs/yi/level-canvas.md``): a
    screen gets a free page when a record first reaches it, extended ``$FF``
    takes its screen's page away and clears it, so the page can go to another
    screen, and extended ``$FB`` points a second screen at a page. Read
    backwards from the end, a page belongs to the screen of the next ``$FF``
    that clears it, or to its screens in ``screens``; ``$FB`` adds its screen
    from its own record on. Which page ``$FB`` replaces is not recorded: a
    write on a page that ``$FB`` took from a screen is on no screen.
    """
    owners: dict[int, set[int]] = {}
    for screen, byte in enumerate(screens):
        if byte & PAGE_BITS:
            owners.setdefault(byte & PAGE_BITS, set()).add(screen)
    cells: list[set[tuple[int, int]]] = [set() for _ in stamped]
    for index in range(len(stamped) - 1, -1, -1):
        at = records[index]
        offsets = stamped[index]
        extended = stream[at + 3] if stream[at] == 0 else None
        if extended == FREE_PAGE and offsets:
            # The clear is written after the screen lost the page: it is the
            # freed screen's.
            (page,) = {offset // PAGE_BYTES for offset in offsets}
            freed = stream[at + 1]
            for pages in owners.values():
                pages.discard(freed)
            owners[page] = {freed}
        for offset in offsets:
            page, cell = divmod(offset, PAGE_BYTES)
            for screen in owners.get(page, ()) if page else ():
                cells[index].add((screen, cell // 2))
        if extended == SHARE_PAGE:
            for pages in owners.values():
                pages.discard(stream[at + 2])
    return cells
