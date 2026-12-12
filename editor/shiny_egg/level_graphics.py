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
  as captioned lines (:class:`Gap`), Layer 2's and Layer 3's tilemaps named
  with the file a load decompresses there (:mod:`shiny_egg.level_tilemaps`).
  Its bytes are the tab's picture's VRAM, with each band whose file is not
  the one the picture was loaded with written over a character at a time,
  only where the capture still holds the outgoing file's character
  (:func:`compose`); with no picture, the files alone. The file a picture
  was loaded with is read from its header and from the settings list as
  its load had it (:func:`drawn_graphics`).
- **The tile animation** (:func:`animated`) is the runs of VRAM the
  header's Animation Tileset writes as the level plays, in every program:
  runs inside a band (:attr:`Band.animated`), or where no file is loaded a band
  of their own drawn from the picture (:class:`AnimatedBand`), or a gap.
- **A selection's marks** (:func:`marks`) place the characters the level
  pane's selected records draw on the column by their VRAM addresses: a
  band's cell, or a count for a gap.

``docs/editor/level-graphics.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from shiny_egg import graphics, graphics_catalog, header_catalog, level_tilemaps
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
    ANIMATION_TILESET,
    BG1_TILESET,
    BG2_TILESET,
    BG3_TILESET,
    MODE_FIELD,
    SPRITE_TILESET,
)
from shiny_egg.level_settings import Graphics, Tilemaps
from shiny_egg.level_tilemaps import TilemapsReading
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


#: Why a slot's file number is no file to offer or open.
NO_SUCH_FILE = "the project has no such file"


def slot_file(
    files: Sequence[GraphicsFile], fit: Fit, number: int
) -> GraphicsFile | None:
    """File ``number`` of the slot's table, as ``files`` has it; ``None``
    for a number it has no file of."""
    return by_slot(files).get((fit.table, number))


def slot_file_name(files: Sequence[GraphicsFile], fit: Fit, number: int) -> str:
    """File ``number`` of the slot's table, named as the catalogue names
    it (``Added LZ2 $BE``); a number no file of ``files`` has, by its
    table (``LZ2 $C0``)."""
    held = slot_file(files, fit, number)
    return graphics_catalog.file_name(fit.table, number) if held is None else held.name


def misfit(files: Sequence[GraphicsFile], fit: Fit, number: int) -> str | None:
    """Why file ``number`` of the slot's table is not offered for a slot
    that takes ``fit``; ``None`` when it fits."""
    held = slot_file(files, fit, number)
    if held is None:
        return NO_SUCH_FILE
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
#: A tilemap's line of :data:`OTHER_VRAM` with the file loaded there, and
#: what it says for none.
LOADED_TILEMAP = "{text} · {file}"
NONE_LOADED = "no file loaded"

#: The bytes of a character of each layout a band is drawn in.
DRAWN = {PLANAR_4BPP: PLANAR_4BPP.tile_bytes, PLANAR_2BPP: PLANAR_2BPP.tile_bytes}


# -- the tile animation -----------------------------------------------------------


@dataclass(frozen=True)
class Animated:
    """A run of VRAM words the level's tile animation writes, from ``start``
    to before ``end``, and what it is in a person's words."""

    start: int
    end: int
    text: str


#: The default slots the animator writes after every handler but ``$04``'s
#: (``DATA_default_tile_anim_vram_ptrs``), $80 bytes each.
DEFAULT_SLOTS = (
    (0x1400, 0x1440, "coins"),
    (0x1440, 0x1480, "! switch blocks"),
    (0x1480, 0x14C0, "! switch coins"),
    (0x14C0, 0x1500, "star blocks"),
)
#: The handler that draws nothing, not even the default slots.
NO_ANIMATION = 0x04
#: The level mode under which handler ``$06`` writes :data:`_MODE_0A_06`.
_MODE_0A = 0x0A
_MODE_0A_06 = ((0x7F00, 0x8000),)
#: The word runs each handler of ``DATA_tile_animation_ptrs`` writes itself,
#: by Animation Tileset value; ``$0B``, ``$0D``, ``$0E`` and ``$11`` run
#: others' and are composed from them.
_AT_1000 = ((0x1000, 0x1400),)
_AT_2F00 = ((0x2F00, 0x3000),)
_OWN: dict[int, tuple[tuple[int, int], ...]] = {
    0x00: _AT_1000,
    0x01: _AT_2F00,
    0x02: _AT_1000,
    0x03: _AT_2F00,
    NO_ANIMATION: (),
    0x05: _AT_2F00,
    0x06: _AT_2F00,
    0x07: ((0x1000, 0x1200),),
    0x08: ((0x1000, 0x1080), (0x1100, 0x1180)),
    0x09: _AT_2F00,
    0x0A: _AT_2F00,
    0x0C: ((0x1000, 0x1200),),
    0x0F: _AT_2F00,
    0x10: ((0x2F00, 0x2F40), (0x2F80, 0x2FC0)),
}
_OWN[0x0B] = _OWN[0x02] + _AT_2F00
_OWN[0x0D] = _OWN[0x07] + _AT_2F00
_OWN[0x0E] = _OWN[0x0C] + _AT_2F00
_OWN[0x11] = _OWN[0x03] + _OWN[0x0C]


def animation_name(value: int) -> str:
    """Animation Tileset ``value`` as the header names it:
    ``Animation Tileset $07 Fort lava-water (BG1 tiles)``."""
    held = header_catalog.field(ANIMATION_TILESET).values.get(value)
    name = "" if held is None else f" {held.name}"
    return f"Animation Tileset ${value:02X}{name}"


def animated(fields: Sequence[int]) -> tuple[Animated, ...]:
    """The runs of VRAM the tile animation of a level whose header holds
    ``fields`` writes, in word order: its handler's, and the default slots.
    A value with no handler raises: the cartridge would jump to no code."""
    value = fields[ANIMATION_TILESET]
    if value not in _OWN:
        raise GraphicsError(f"Animation Tileset ${value:02X} has no animation routine")
    own = _OWN[value]
    if value == 0x06 and fields[MODE_FIELD] == _MODE_0A:
        own = _MODE_0A_06
    name = animation_name(value)
    found = [Animated(start, end, name) for start, end in own]
    if value != NO_ANIMATION:
        found.extend(Animated(start, end, text) for start, end, text in DEFAULT_SLOTS)
    return tuple(sorted(found, key=lambda one: one.start))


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
    #: The runs of it the tile animation writes over, in word order, each
    #: stretch of adjacent runs one, named by all of theirs (:func:`animated`).
    animated: tuple[Animated, ...] = ()

    @property
    def end(self) -> int:
        return self.start + len(self.data) // 2

    @property
    def layout(self) -> Layout:
        return self.file.layout

    @property
    def drawn_with(self) -> GraphicsFile:
        """The file whose palette rows the band is drawn under: its own."""
        return self.file

    @property
    def caption(self) -> str:
        """What the band is: its slot, or fixed, and its file."""
        what = "Fixed" if self.slot is None else SLOTS[self.slot].name
        return f"{what} · {self.file.name}"


@dataclass(frozen=True)
class AnimatedBand:
    """A run of VRAM only the tile animation writes, drawn: its word
    address, the depth a layer reads it at (:data:`CHARACTER_RUNS`), its
    bytes as the picture holds them, the file of that depth beside it whose
    palette rows it is drawn under, and what the animation's runs there
    are. Every cell is animated."""

    start: int
    layout: Layout
    data: bytes
    drawn_with: GraphicsFile
    animation: tuple[str, ...]

    @property
    def end(self) -> int:
        return self.start + len(self.data) // 2

    @property
    def caption(self) -> str:
        return ANIMATED.format(what=", ".join(self.animation))


@dataclass(frozen=True)
class Gap:
    """A run of VRAM not drawn, from word ``start`` to before ``end``, and
    what it holds."""

    start: int
    end: int
    text: str


#: One part of :func:`column`.
Part = Band | AnimatedBand | Gap


def column(
    program: int,
    now: Sequence[Placed],
    vram: bytes,
    level_slots: bool,
    animation: Sequence[Animated] = (),
    loaded: Mapping[int, str] | None = None,
    captured: bool = False,
) -> tuple[Part, ...]:
    """VRAM in word order: a :class:`Band` of ``vram`` for each entry of
    ``now`` that decompresses one file of 4bpp or 2bpp characters, a
    :class:`Gap` saying what each other entry writes, and one for each run
    between them, named by :data:`OTHER_VRAM` in the level's own program,
    with the file ``loaded`` gives for the part starting at that word
    (:data:`LOADED_TILEMAP`). A direct-page entry is its slot where
    ``level_slots``, else fixed. The runs of ``animation`` are a band's
    :attr:`Band.animated` runs, and in a gap a part of their own: an
    :class:`AnimatedBand` of ``vram`` where it is ``captured``, a
    picture's, and a layer reads it at one depth (:data:`CHARACTER_RUNS`),
    else a gap (:data:`ANIMATED`)."""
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
            reason = NO_SUCH_FILE if len(one.numbers) == 1 else "the game picks which"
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
    found.extend(_gaps(covered, program == LEVEL_PROGRAM, loaded or {}))
    found.sort(key=lambda one: one.start)
    bands = [one for one in found if isinstance(one, Band)]
    depths = CHARACTER_RUNS.get(program, ()) if captured else ()
    laid: list[Part] = []
    for one in found:
        if isinstance(one, Band):
            laid.append(_animated_band(one, animation))
            continue
        for part in _animated_gaps(one, animation):
            if isinstance(part, Gap):
                laid.append(part)
                continue
            low, high, runs = part
            layout = _depth(depths, low, high)
            what = _texts(runs)
            if layout is None:
                laid.append(Gap(low, high, ANIMATED.format(what=", ".join(what))))
                continue
            laid.append(
                AnimatedBand(
                    low,
                    layout,
                    vram[low * 2 : high * 2],
                    _beside(bands, low, layout).file,
                    what,
                )
            )
    return tuple(laid)


#: A run's caption where the tile animation writes it and no file is loaded.
ANIMATED = "Animated tiles · {what}"

#: The runs of VRAM a background reads as characters of one depth and no
#: other, by scene program, from the BG mode and character bases of its
#: level modes' rows of ``DATA_scene_register_layout``
#: (``docs/yi/bg23-rendering.md`` §3). Program ``$0000``'s modes read BG1's
#: and BG2's 4bpp characters from ``$7000``, on past VRAM's end to
#: ``$2FFF``, and BG3's 2bpp ones from ``$2000``; mode ``$0A``'s BG mode 0
#: reads every layer's 2bpp characters from ``$7000``, on to ``$0FFF``. Mode
#: ``$09``'s mode 7 reads the animation's runs as no characters at all.
CHARACTER_RUNS: dict[int, tuple[tuple[int, int, Layout], ...]] = {
    LEVEL_PROGRAM: ((0x0000, 0x2000, PLANAR_4BPP), (0x7000, 0x8000, PLANAR_4BPP)),
    MODE_PROGRAMS[0x0A]: (
        (0x0000, 0x1000, PLANAR_2BPP),
        (0x7000, 0x8000, PLANAR_2BPP),
    ),
}


def _depth(
    depths: Sequence[tuple[int, int, Layout]], low: int, high: int
) -> Layout | None:
    """The depth of ``depths`` the words ``low`` to before ``high`` lie in
    whole; ``None`` where none holds them."""
    for start, end, layout in depths:
        if start <= low and high <= end:
            return layout
    return None


def _beside(bands: Sequence[Band], word: int, layout: Layout) -> Band:
    """The band of ``layout`` nearest before ``word``, else nearest after:
    the one an animated run there is drawn under the rows of."""
    same = [one for one in bands if one.layout is layout]
    before = [one for one in same if one.end <= word]
    if before:
        return before[-1]
    after = [one for one in same if one.start >= word]
    if after:
        return after[0]
    raise GraphicsError(f"no {layout.label} band to draw VRAM ${word:04X} beside")


def _texts(runs: Iterable[Animated]) -> tuple[str, ...]:
    """What ``runs`` are, each text once, in order."""
    return tuple(dict.fromkeys(one.text for one in runs))


def _animated_band(band: Band, animation: Sequence[Animated]) -> Band:
    """``band`` with the runs of it ``animation`` writes, each stretch of
    adjacent runs one."""
    stretches: list[tuple[int, int, list[Animated]]] = []
    for one in animation:
        low, high = max(one.start, band.start), min(one.end, band.end)
        if low >= high:
            continue
        if stretches and stretches[-1][1] == low:
            stretches[-1] = (stretches[-1][0], high, [*stretches[-1][2], one])
        else:
            stretches.append((low, high, [one]))
    if not stretches:
        return band
    runs = tuple(
        Animated(low, high, ", ".join(_texts(touching)))
        for low, high, touching in stretches
    )
    return replace(band, animated=runs)


def _animated_gaps(
    gap: Gap, animation: Sequence[Animated]
) -> list[Gap | tuple[int, int, list[Animated]]]:
    """``gap`` split where ``animation``'s runs write it: the rest gaps, and
    each stretch of adjacent runs its first word, the word past it and the
    runs."""
    stretches: list[tuple[int, int, list[Animated]]] = []
    for one in animation:
        low, high = max(one.start, gap.start), min(one.end, gap.end)
        if low >= high:
            continue
        if stretches and stretches[-1][1] == low:
            stretches[-1] = (stretches[-1][0], high, [*stretches[-1][2], one])
        else:
            stretches.append((low, high, [one]))
    if not stretches:
        return [gap]
    found: list[Gap | tuple[int, int, list[Animated]]] = []
    at = gap.start
    for low, high, runs in stretches:
        if low > at:
            found.append(Gap(at, low, gap.text))
        found.append((low, high, runs))
        at = high
    if at < gap.end:
        found.append(Gap(at, gap.end, gap.text))
    return found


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


def marks(column: Sequence[Part], addresses: Iterable[int]) -> Marks:
    """Where the characters at the VRAM byte ``addresses`` lie in
    ``column``, which covers all of VRAM: each on the cell of the band, a
    file's or the animation's, that covers its word, whatever bytes are
    there now, else counted for the gap that holds it."""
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
        if isinstance(one, Gap):
            gaps[index] = gaps.get(index, 0) + 1
        else:
            cell = (word - one.start) * 2 // DRAWN[one.layout]
            cells.setdefault(index, set()).add(cell)
    return Marks(
        {index: frozenset(found) for index, found in cells.items()}, gaps, len(held)
    )


def _gaps(
    covered: Sequence[tuple[int, int]], known: bool, loaded: Mapping[int, str]
) -> list[Gap]:
    """A :class:`Gap` for each run of VRAM's words ``covered`` leaves, split
    where :data:`OTHER_VRAM` names a part when ``known``, a part ``loaded``
    has a file for named with it."""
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
        for part, high, text in named:
            if part in loaded:
                text = LOADED_TILEMAP.format(text=text, file=loaded[part])
            low, high = max(part, start), min(high, end)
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
    #: The tilemaps setting a load would take, ``None`` for the tileset's.
    tilemaps: Tilemaps | None = None


@dataclass(frozen=True)
class Reading:
    """One reading for the window: the catalogue, what the loaders read,
    each slot's fit and the files it offers, the header's file for each
    slot, VRAM as :func:`column` lays it out, and the two tilemaps'
    reading."""

    asked: Asked
    files: tuple[GraphicsFile, ...]
    loading: Loading
    fits: tuple[Fit, ...]
    offered: tuple[tuple[GraphicsFile, ...], ...]
    header: tuple[int, ...]
    column: tuple[Part, ...]
    tilemaps: TilemapsReading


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
    maps = level_tilemaps.read(project, asked.fields, asked.tilemaps)
    loaded = {
        layer.address: NONE_LOADED
        if number is None
        else level_tilemaps.tilemap_file_name(maps.files, number)
        for layer, number in zip(level_tilemaps.LAYERS, maps.loaded, strict=True)
    }
    return Reading(
        asked,
        files,
        load,
        fits,
        tuple(offered(files, fit) for fit in fits),
        header_files(load, asked.fields, asked.world),
        column(
            program,
            now,
            vram,
            program == LEVEL_PROGRAM,
            animated(asked.fields),
            loaded,
            captured=captured is not None,
        ),
        maps,
    )


def hooked(fields: Sequence[int]) -> bool:
    """Whether a level whose header holds ``fields`` is loaded by
    ``CODE_load_level_gfx``, which the setting hooks: every level mode but
    those with loaders of their own (:data:`MODE_PROGRAMS`)."""
    return fields[MODE_FIELD] not in MODE_PROGRAMS
