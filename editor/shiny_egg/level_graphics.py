"""What Level > Level Graphics offers and shows: a level's thirteen graphics
slots in a person's words, the files that fit each, and VRAM as the level
will hold it with the files chosen.

- **The slots** (:data:`SLOTS`) are a level graphics setting's, in
  ``CODE_load_level_gfx``'s order under four headings (:data:`GROUPS`): each
  is filled from one tileset table's row, and written by one entry of the
  level's scene program (:func:`slot_entry`).
- **What fits a slot** (:func:`slot_fit`, :func:`offered`) is read from the
  source and the catalogue, never written down here: a file of the table
  the slot's program entry decompresses from (LZ2 or LZ16), and of a kind,
  depth and length some file the slot's tileset tables name has. A setting
  naming any other file is kept and said (:func:`misfit`).
  :func:`unused_groups` is where each file nothing loads is offered.
- **VRAM** (:func:`read`, :func:`column`) is the level's scene program, entry
  by entry in VRAM order, as bands of characters, and what lies between them
  as captioned lines (:class:`Gap`). Its bytes are the tab's picture's
  VRAM, with each band whose file is not the one the picture was loaded with
  written over a character at a time, only where the capture still holds the
  outgoing file's character (:func:`compose`); with no picture, the files
  alone. The file a picture was loaded with is read from its header and from
  the settings list as its load had it (:func:`drawn_graphics`).
- **A selection's marks** (:func:`marks`) place the characters the level
  pane's selected records draw on the column by their VRAM addresses: a
  band's cell, or a count for a gap.

``docs/editor/level-graphics.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg import graphics, graphics_catalog
from shiny_egg.asset_loading import (
    MODE_PROGRAMS,
    SETTING_DIRECT_PAGE,
    TILESET_TABLES,
    Loading,
    ProgramEntry,
    header_files,
    level_direct_page,
    loading,
    program_files,
)
from shiny_egg.graphics_catalog import (
    LZ16_TABLE,
    GraphicsFile,
    by_slot,
    catalogue,
    table_of,
)
from shiny_egg.graphics_layouts import PLANAR_2BPP, PLANAR_4BPP, Layout
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.header import (
    BG1_TILESET,
    BG2_TILESET,
    BG3_TILESET,
    MODE_FIELD,
    SPRITE_TILESET,
)
from shiny_egg.level_settings import Graphics
from shiny_egg.preview import patched
from shiny_egg.settings_preview import LIST, ROOM_END, built_room
from shiny_egg.tiles import VRAM_BYTES
from shiny_egg.workspace import Reads
from yi_tools.advanced_level_settings import FILES, GRAPHICS_SLOTS, decode
from yi_tools.rom_map import rom_offset

#: The scene program ``CODE_load_level_gfx`` runs, which a setting's slots
#: are entries of.
LEVEL_PROGRAM = 0x0000
#: VRAM is this many words; a band's address is a word's.
VRAM_WORDS = VRAM_BYTES // 2


@dataclass(frozen=True)
class SlotInfo:
    """One slot of a level graphics setting."""

    #: Its index in the setting, the direct-page byte ``$10`` + it.
    slot: int
    #: The heading it is listed under.
    group: str
    #: What it holds, in a person's words.
    name: str
    #: The tileset table that fills it (:data:`TILESET_TABLES`), and which of
    #: a row's files it takes.
    table: str
    file: int
    #: The header field that picks the row.
    field: int


#: The headings, each with the tileset table it is filled from, the header
#: field that picks the row and its slots' noun.
_GROUPS = (
    ("Layer 1", "bg1", BG1_TILESET, "Layer 1 tiles"),
    ("Layer 2", "bg2", BG2_TILESET, "Layer 2 tiles"),
    ("Layer 3", "bg3", BG3_TILESET, "Layer 3 tiles"),
    ("Sprites", "sprites", SPRITE_TILESET, "Sprite tiles"),
)
#: The headings the slots are listed under, in order.
GROUPS = tuple(group for group, _, _, _ in _GROUPS)


def _slots() -> tuple[SlotInfo, ...]:
    found = []
    for group, table, field, noun in _GROUPS:
        for file in range(TILESET_TABLES[table][2]):
            found.append(
                SlotInfo(len(found), group, f"{noun} {file + 1}", table, file, field)
            )
    return tuple(found)


#: The thirteen slots, in the setting's order.
SLOTS = _slots()
assert len(SLOTS) == GRAPHICS_SLOTS


def file_name(lz16: bool, number: int) -> str:
    """A compressed file named as the catalogue names it: ``LZ16 $3C``."""
    return graphics_catalog.file_name(table_of(lz16), number)


# -- what fits a slot -----------------------------------------------------------


def slot_entry(read: Loading, slot: int) -> ProgramEntry:
    """The entry of the level's scene program that decompresses slot
    ``slot``'s file: the one naming direct-page byte ``$10`` + ``slot``."""
    for entry in read.programs[LEVEL_PROGRAM]:
        if entry.slot == slot:
            return entry
    raise GraphicsError(
        f"the level's scene program has no entry for direct-page byte "
        f"${SETTING_DIRECT_PAGE + slot:02X}"
    )


@dataclass(frozen=True)
class Fit:
    """What a slot takes: a file of :attr:`table` whose kind, layout and
    length are among those of the files its tileset tables name."""

    table: str
    kinds: frozenset
    layouts: frozenset[Layout]
    sizes: frozenset[int]

    def holds(self, file: GraphicsFile) -> bool:
        """Whether ``file`` fits: a setting can name it (``$00``-``$FE``)
        and it is of the table, kind, layout and length."""
        return (
            file.table == self.table
            and bool(file.ids)
            and file.ids[0] in FILES
            and file.kind in self.kinds
            and file.layout in self.layouts
            and file.size in self.sizes
        )

    @property
    def text(self) -> str:
        """What the slot takes, in words: ``LZ2 4bpp tiles of 4,096
        bytes``."""
        table = "LZ16" if self.table == LZ16_TABLE else "LZ2"
        layouts = " or ".join(sorted(layout.label for layout in self.layouts))
        sizes = " or ".join(f"{size:,}" for size in sorted(self.sizes))
        return f"{table} {layouts} of {sizes} bytes"


def slot_fit(files: Sequence[GraphicsFile], read: Loading, slot: int) -> Fit:
    """What slot ``slot`` takes: the table its program entry decompresses
    from, and the kinds, layouts and lengths of the files of ``files`` the
    tileset tables that fill it name for it (BG1's World 6 twin with BG1's).
    """
    info = SLOTS[slot]
    tables = ("bg1", "dark") if info.table == "bg1" else (info.table,)
    numbers = {row[info.file] for name in tables for row in read.rows[name]}
    table = table_of(slot_entry(read, slot).lz16)
    known = by_slot(files)
    named = [known[(table, number)] for number in numbers if (table, number) in known]
    if not named:
        raise GraphicsError(
            f"no file the tileset tables name for {info.name.lower()} is in "
            f"the catalogue"
        )
    return Fit(
        table,
        frozenset(one.kind for one in named),
        frozenset(one.layout for one in named),
        frozenset(one.size for one in named),
    )


def offered(files: Sequence[GraphicsFile], fit: Fit) -> tuple[GraphicsFile, ...]:
    """Every file of ``files`` that fits (:meth:`Fit.holds`), in catalogue
    order."""
    return tuple(one for one in files if fit.holds(one))


def unused_groups(
    files: Sequence[GraphicsFile], read: Loading
) -> dict[GraphicsFile, tuple[str, ...]]:
    """Each file of ``files`` nothing loads (:attr:`GraphicsFile.unused`),
    with the headings (:data:`GROUPS`) of the slots that offer it, in order:
    none for a file no slot takes."""
    unused = [one for one in files if one.unused]
    if not unused:
        return {}
    fits = [slot_fit(files, read, info.slot) for info in SLOTS]
    return {
        one: tuple(
            dict.fromkeys(
                info.group
                for info, fit in zip(SLOTS, fits, strict=True)
                if fit.holds(one)
            )
        )
        for one in unused
    }


def slot_file_name(files: Sequence[GraphicsFile], fit: Fit, number: int) -> str:
    """File ``number`` of the slot's table, named as the catalogue names
    it (``Added LZ2 $BE``); a number no file of ``files`` has, by its
    table (``LZ2 $C0``)."""
    held = by_slot(files).get((fit.table, number))
    return graphics_catalog.file_name(fit.table, number) if held is None else held.name


def misfit(files: Sequence[GraphicsFile], fit: Fit, number: int) -> str | None:
    """Why file ``number`` of the slot's table is not offered for a slot
    that takes ``fit``; ``None`` when it fits."""
    held = by_slot(files).get((fit.table, number))
    if held is None:
        return "the project has no such file"
    if fit.holds(held):
        return None
    return f"this slot takes {fit.text}"


# -- the picture's own files ----------------------------------------------------

#: The symbol file's list labels by ROM stamp: read once per build.
_room: tuple[tuple[str, int, int], dict[str, int] | None] | None = None


def listed_graphics(data: bytes, level: int) -> Graphics | None:
    """The graphics setting the settings list ``data`` gives ``level``, its
    entries from ``YI_AdvancedLevelSettings_Records`` on
    (``docs/yi/advanced-level-settings.md``): a slot of ``$FF`` the
    header's; ``None`` for a level the list has no graphics entry for."""
    for one in decode(data):
        if one.level == level:
            return one.graphics
    return None


def drawn_graphics(
    rom: Path, patches: Mapping[int, bytes], level: int
) -> Graphics | None:
    """The graphics setting a load of ``level`` from the ROM at ``rom`` laid
    with ``patches`` written over it: the settings list as that load read
    it. ``None`` for a ROM built without the feature, whose symbol file has
    no list, and for a level the list has nothing for."""
    global _room
    stat = rom.stat()
    stamp = (str(rom), stat.st_size, stat.st_mtime_ns)
    if _room is None or _room[0] != stamp:
        _room = stamp, built_room(rom)
    names = _room[1]
    if names is None:
        return None
    at, end = rom_offset(names[LIST]), rom_offset(names[ROOM_END])
    with rom.open("rb") as held:
        held.seek(at)
        window = held.read(end - at)
    return listed_graphics(patched(window, at, patches), level)


# -- VRAM ------------------------------------------------------------------------

#: What lies in VRAM the level's scene program does not write, where it is
#: known, by word address: Layer 1's tilemap (``docs/yi/level-canvas.md``),
#: Layers 2 and 3's (``docs/yi/bg23-rendering.md`` §2), and the sprite
#: tiles past the sprite set's six files (``docs/editor/graphics.md``).
OTHER_VRAM = (
    (0x3400, 0x3800, "Layer 3's tilemap"),
    (0x3800, 0x4000, "Layer 2's tilemap"),
    (0x5C00, 0x6000, "sprite tiles the game streams as the level runs"),
    (0x6800, 0x7000, "Layer 1's tilemap"),
)
#: A run of VRAM nothing here accounts for.
UNLOADED = "not loaded with the level's graphics"

#: The bytes of a character of each layout a band is drawn in.
DRAWN = {PLANAR_4BPP: PLANAR_4BPP.tile_bytes, PLANAR_2BPP: PLANAR_2BPP.tile_bytes}


@dataclass(frozen=True)
class Placed:
    """One entry of a scene program and what it decompresses: the file
    numbers it may be, and the catalogue's file where it is one."""

    entry: ProgramEntry
    numbers: tuple[int, ...]
    file: GraphicsFile | None

    @property
    def length(self) -> int | None:
        """The bytes it writes: an LZ16 entry's own count, an LZ2 entry its
        file's; ``None`` for a file not known."""
        if self.entry.lz16:
            return self.entry.size
        return None if self.file is None else self.file.size


def placed(
    files: Sequence[GraphicsFile],
    read: Loading,
    fields: Sequence[int],
    world: int,
    graphics: Sequence[int | None] | None,
) -> tuple[int, tuple[Placed, ...]]:
    """The scene program a level whose header holds ``fields`` runs in
    ``world`` under ``graphics``, and each of its entries with what it
    decompresses (:func:`shiny_egg.asset_loading.level_direct_page`)."""
    program, page = level_direct_page(read, fields, world, graphics=graphics)
    known = by_slot(files)
    found = []
    for entry, (lz16, numbers) in zip(
        read.programs[program], program_files(read, program, page), strict=True
    ):
        table = table_of(lz16)
        file = known.get((table, numbers[0])) if len(numbers) == 1 else None
        found.append(Placed(entry, tuple(numbers), file))
    return program, tuple(found)


def compose(
    captured: bytes | None,
    was: Sequence[Placed] | None,
    now: Sequence[Placed],
    file_bytes: Callable[[GraphicsFile], bytes],
) -> bytes:
    """VRAM with ``now``'s files: ``captured``, the picture's, with each
    entry whose file is not ``was``'s at the same place, the one the picture
    was loaded with, written over a character at a time where the capture
    still holds the outgoing file's character, so what the game wrote over
    it stays. With no capture, ``now``'s files alone, in program order.
    ``file_bytes`` is a file's bytes as a build loads them."""
    vram = bytearray(VRAM_BYTES if captured is None else captured)
    for at, one in enumerate(now):
        file, length = one.file, one.length
        if file is None or length is None or file.layout not in DRAWN:
            continue
        start = one.entry.destination * 2
        data = file_bytes(file)[:length]
        if captured is None:
            vram[start : start + len(data)] = data
            continue
        outgoing = was[at].file
        if outgoing == file or outgoing is None:
            continue
        old = file_bytes(outgoing)
        size = DRAWN[file.layout]
        for offset in range(0, len(data) - size + 1, size):
            here = start + offset
            if vram[here : here + size] == old[offset : offset + size]:
                vram[here : here + size] = data[offset : offset + size]
    return bytes(vram)


@dataclass(frozen=True)
class Band:
    """One program entry's run of VRAM, drawn: its word address, the slot
    it is (``None`` for a file every level of its program loads), its
    file, and its bytes as VRAM holds them."""

    start: int
    slot: int | None
    file: GraphicsFile
    data: bytes

    @property
    def end(self) -> int:
        return self.start + len(self.data) // 2

    @property
    def caption(self) -> str:
        """What the band is: its slot, or fixed, and its file."""
        what = "Fixed" if self.slot is None else SLOTS[self.slot].name
        return f"{what} · {self.file.name}"


@dataclass(frozen=True)
class Gap:
    """A run of VRAM not drawn, from word ``start`` to before ``end``, and
    what it holds."""

    start: int
    end: int
    text: str


def column(
    program: int,
    now: Sequence[Placed],
    vram: bytes,
    level_slots: bool,
) -> tuple[Band | Gap, ...]:
    """VRAM in word order: a :class:`Band` of ``vram`` for each entry of
    ``now`` that decompresses one file of 4bpp or 2bpp characters, a
    :class:`Gap` saying what each other entry writes, and one for each run
    between them, named by :data:`OTHER_VRAM` in the level's own program. A
    direct-page entry is its slot where ``level_slots``, else fixed."""
    found: list[Band | Gap] = []
    for one in now:
        entry = one.entry
        slot = entry.slot if level_slots else None
        start, length = entry.destination, one.length
        named = (
            one.file.name
            if one.file is not None
            else " or ".join(file_name(entry.lz16, number) for number in one.numbers)
        )
        what = "Fixed" if slot is None else SLOTS[slot].name
        if one.file is None or length is None:
            reason = (
                "the project has no such file"
                if len(one.numbers) == 1
                else "the game picks which"
            )
            words = (length or 0) // 2
            found.append(Gap(start, start + words, f"{what} · {named}: {reason}"))
            continue
        if one.file.layout not in DRAWN:
            found.append(
                Gap(
                    start,
                    start + length // 2,
                    f"{what} · {named}: {one.file.layout.label}, not drawn",
                )
            )
            continue
        at = start * 2
        found.append(Band(start, slot, one.file, vram[at : at + length]))
    found.sort(key=lambda one: one.start)
    covered = [(one.start, one.end) for one in found]
    found.extend(_gaps(covered, program == LEVEL_PROGRAM))
    found.sort(key=lambda one: one.start)
    return tuple(found)


@dataclass(frozen=True)
class Marks:
    """Where a selection's characters lie in a :func:`column`, each part by
    its index there: a band's cells that cover one, and how many lie in
    each gap."""

    cells: Mapping[int, frozenset[int]]
    gaps: Mapping[int, int]
    #: How many distinct characters, by address.
    characters: int


NO_MARKS = Marks({}, {}, 0)


def marks(column: Sequence[Band | Gap], addresses: Iterable[int]) -> Marks:
    """Where the characters at the VRAM byte ``addresses`` lie in
    ``column``, which covers all of VRAM: each on the cell of the band that
    covers its word, whatever bytes are there now, else counted for the gap
    that holds it."""
    cells: dict[int, set[int]] = {}
    gaps: dict[int, int] = {}
    held = set(addresses)
    for address in held:
        word = address // 2
        index = next(
            (at for at, one in enumerate(column) if one.start <= word < one.end), None
        )
        if index is None:
            raise ValueError(f"no part of the column holds VRAM ${word:04X}")
        one = column[index]
        if isinstance(one, Band):
            cell = (word - one.start) * 2 // DRAWN[one.file.layout]
            cells.setdefault(index, set()).add(cell)
        else:
            gaps[index] = gaps.get(index, 0) + 1
    return Marks(
        {index: frozenset(found) for index, found in cells.items()}, gaps, len(held)
    )


def _gaps(covered: Sequence[tuple[int, int]], known: bool) -> list[Gap]:
    """A :class:`Gap` for each run of VRAM's words ``covered`` leaves, split
    where :data:`OTHER_VRAM` names a part when ``known``."""
    marks = sorted(covered)
    runs = []
    at = 0
    for start, end in marks:
        if start > at:
            runs.append((at, start))
        at = max(at, end)
    if at < VRAM_WORDS:
        runs.append((at, VRAM_WORDS))
    found = []
    named = OTHER_VRAM if known else ()
    for start, end in runs:
        at = start
        for low, high, text in named:
            low, high = max(low, start), min(high, end)
            if low >= high:
                continue
            if low > at:
                found.append(Gap(at, low, UNLOADED))
            found.append(Gap(low, high, text))
            at = high
        if at < end:
            found.append(Gap(at, end, UNLOADED))
    return found


# -- one reading ------------------------------------------------------------------


@dataclass(frozen=True)
class Picture:
    """A tab's picture, as composing VRAM needs it: its VRAM, the header
    fields of the document it shows, and the ROM and patch set it was
    loaded with."""

    vram: bytes
    fields: tuple[int, ...]
    rom: Path
    patches: Mapping[int, bytes]


@dataclass(frozen=True)
class Asked:
    """What the window asks of one reading: the level, its header's fields
    and world, the setting a load would lay (``None`` for the header's
    files) and the picture, if the tab has one."""

    level: int
    fields: tuple[int, ...]
    world: int
    graphics: Graphics | None
    picture: Picture | None


@dataclass(frozen=True)
class Reading:
    """One reading for the window: the catalogue, what the loaders read,
    each slot's fit and the files it offers, the header's file for each
    slot, and VRAM as :func:`column` lays it out."""

    asked: Asked
    files: tuple[GraphicsFile, ...]
    loading: Loading
    fits: tuple[Fit, ...]
    offered: tuple[tuple[GraphicsFile, ...], ...]
    header: tuple[int, ...]
    column: tuple[Band | Gap, ...]


def _raw_or_nothing(reads: Reads, file: GraphicsFile) -> bytes:
    """``file``'s bytes as ``reads`` has them; none for one it cannot read,
    which Project > Graphics says is unreadable: no character of it is
    matched or drawn."""
    try:
        return graphics.raw(reads, file)
    except GraphicsError:
        return b""


def read(reads: Reads, asked: Asked) -> Reading:
    """What the window shows for ``asked``, read through ``reads``: run off
    the UI thread."""
    project = reads.project
    files = catalogue(project)
    load = loading(project)
    fits = tuple(slot_fit(files, load, slot) for slot in range(GRAPHICS_SLOTS))
    program, now = placed(files, load, asked.fields, asked.world, asked.graphics)
    captured = was = None
    shot = asked.picture
    if shot is not None:
        then = drawn_graphics(shot.rom, shot.patches, asked.level)
        before, was = placed(files, load, shot.fields, asked.world, then)
        # A picture of another program shares no entry with this one.
        captured = shot.vram if before == program else None
    held: dict[GraphicsFile, bytes] = {}

    def file_bytes(file: GraphicsFile) -> bytes:
        if file not in held:
            held[file] = _raw_or_nothing(reads, file)
        return held[file]

    vram = compose(captured, was, now, file_bytes)
    return Reading(
        asked,
        files,
        load,
        fits,
        tuple(offered(files, fit) for fit in fits),
        header_files(load, asked.fields, asked.world),
        column(program, now, vram, program == LEVEL_PROGRAM),
    )


def hooked(fields: Sequence[int]) -> bool:
    """Whether a level whose header holds ``fields`` is loaded by
    ``CODE_load_level_gfx``, which the setting hooks: every level mode but
    those with loaders of their own (:data:`MODE_PROGRAMS`)."""
    return fields[MODE_FIELD] not in MODE_PROGRAMS
