"""What the graphics and tilemap catalogues both read from a project's
source: which slot names each compressed file, what each scene and each
caller of the decompressors loads, and the cache that reads them again only
when they move.

- **A file's slot** (:func:`stream_slots`): the run of streams
  ``Banks/Bank57.asm`` ``incbin``\\ s and the pointer tables of
  ``Banks/Bank06.asm``, as :func:`yi_tools.packed.layout_of` reads them.
- **What the loaders read** (:class:`Loading`, :func:`loading`): the level
  tileset tables' rows, the scene programs of ``DATA_scene_gfx_layout``
  (:func:`program_entries`), and the direct-page bytes each loader of
  :data:`SCENES` sets with an immediate before running its program; a level's
  program and direct page (:func:`level_direct_page`), its graphics setting
  laid over the header's rows, and what its entries decompress
  (:func:`program_files`).
- **The code that passes a file number itself** (:func:`file_loaders`):
  every caller of the decompressors, as :mod:`yi_tools.loaders` resolves it.
- **The cache** (:class:`Reading`): a value read from source files and the
  assets root, kept by their stamps (:func:`stamp`).

Qt-free; ``docs/editor/graphics.md`` and ``docs/editor/tilemaps.md`` are the
design.
"""

from __future__ import annotations

import functools
import os
import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from shiny_egg.graphics_png import GraphicsError
from shiny_egg.header import (
    BG1_TILESET,
    BG2_TILESET,
    BG3_TILESET,
    MODE_FIELD,
    SPRITE_TILESET,
)
from shiny_egg.palette_map import DARK_WORLD
from shiny_egg.project import Project
from yi_tools import asm_data, asm_lex, loaders
from yi_tools.packed import POINTER_FILE, RAW_SUFFIX, RUN_FILE, Packed, layout_of
from yi_tools.paths import GAME_FOLDER

#: The source files read, within the game folder: the pointer tables, the
#: streams, and the banks the loaders are in: those of the scene programs
#: and of every caller of the decompressors (:func:`file_loaders`). The
#: tileset tables and the scene programs are in the first.
TABLES_FILE = PurePosixPath(POINTER_FILE)
STREAMS_FILE = PurePosixPath(RUN_FILE)
LOADER_FILES = tuple(
    PurePosixPath(f"Banks/Bank{bank}.asm")
    for bank in ("00", "01", "02", "03", "06", "0C", "0D", "0F", "10", "11", "17")
) + (
    PurePosixPath("Features/AddedGraphics.asm"),
    PurePosixPath("Features/SpriteGraphicsChanger.asm"),
    PurePosixPath("Features/Layer1Changer.asm"),
)

#: Each scene program of ``DATA_scene_gfx_layout`` by its first byte: the
#: loaders that run it (``LDY.w #`` the offset, then into
#: ``CODE_load_compressed_gfx_files``), each with the screen it loads, in a
#: person's words, from the game mode or the caller that reaches it
#: (``docs/editor/graphics.md`` has which).
SCENES: dict[int, tuple[tuple[str, str], ...]] = {
    0x0000: (
        ("CODE_load_level_gfx", "every level"),
        ("CODE_gm38_load_intro_cutscene", "the prologue"),
    ),
    0x004F: (("CODE_load_title_screen_gfx", "the title screen"),),
    0x0068: (("CODE_gm00_ninpresents_prep", "the Nintendo Presents screen"),),
    0x006E: (("CODE_gm13_prepare_retry_screen", "the retry screen"),),
    0x0079: (("CODE_gm05_load_cutscene", "the opening cutscene"),),
    0x00A2: (("CODE_load_world_map_gfx", "the world map"),),
    0x00F3: (("CODE_gm2a_load_bonus_game", "the bonus games"),),
    0x0122: (("CODE_load_per_world_variant_gfx", "the bandit mini-battles"),),
    0x0154: (("CODE_load_levelmode_09_settings", "Raphael the Raven's fight in 5-8"),),
    0x018A: (("CODE_load_levelmode_0A_gfx", "level $6B, the one in level mode $0A"),),
    0x01C3: (("CODE_gm1b_load_credits", "the credits"),),
}

#: The tileset tables a level's header selects a row of, by the name
#: :attr:`Loading.rows` keeps them under, each with the label after it and
#: its files a row; ``dark`` is ``DATA_bg1_dark_tileset_files``.
TILESET_TABLES = {
    "bg1": ("DATA_bg1_tileset_files", "DATA_bg1_dark_tileset_files", 3),
    "dark": ("DATA_bg1_dark_tileset_files", "DATA_bg2_tileset_files", 3),
    "bg2": ("DATA_bg2_tileset_files", "DATA_bg3_tilesets_files", 2),
    "bg3": ("DATA_bg3_tilesets_files", "DATA_spriteset_files", 2),
    "sprites": ("DATA_spriteset_files", "CODE_load_level_gfx", 6),
}
#: Where ``CODE_load_level_gfx`` puts each file of the rows it reads: a
#: table's row fills the direct-page bytes from its first, in slot order.
#: A scene program's entry ``$F0 + n`` decompresses the file in byte
#: ``$10 + n``.
DIRECT_PAGE = {"bg1": 0x10, "bg2": 0x13, "bg3": 0x15, "sprites": 0x17}
#: The direct-page byte of slot 0: a scene program's entry ``$F0 + n`` and
#: a level graphics setting's slot ``n`` (as
#: ``CODE_AdvancedLevelSettings_LoadGraphics`` writes it) are byte ``$10 + n``.
SETTING_DIRECT_PAGE = 0x10
#: The first scene program entry number that names a direct-page slot.
FIRST_DIRECT = 0xF0
#: The sprite set's six slots of a level graphics setting.
SPRITE_SLOTS = slice(DIRECT_PAGE["sprites"] - SETTING_DIRECT_PAGE, None)
#: The scene program a level runs, by its header's level mode: ``$0000``
#: (``CODE_load_level_gfx``) but for the modes ``CODE_load_level_data_pointers``
#: hands to their own loaders, which set the direct page themselves.
MODE_PROGRAMS = {0x09: 0x0154, 0x0A: 0x018A}


# -- the cache -----------------------------------------------------------------


def stamp(project: Project, relative: Path) -> tuple[str, int, int]:
    """Where the file ``project`` reads at ``relative`` is, and its size and
    modification time."""
    path = project.overlay / relative
    if not path.is_file():
        path = project.roots[relative.parts[0]].joinpath(*relative.parts[1:])
    stat = path.stat()
    return str(path), stat.st_size, stat.st_mtime_ns


class Reading[T]:
    """A value read from source files of a project, within the game folder,
    and from its assets root: the last one, kept while the assets root, its
    extraction and the stamp of every file (the overlay's copy where there
    is one) hold, so a merge or a window may ask as often as it likes."""

    def __init__(
        self,
        files: Iterable[PurePosixPath],
        read: Callable[[Project, Mapping[PurePosixPath, str]], T],
    ) -> None:
        self._files = tuple(dict.fromkeys(files))
        self._read = read
        self._last: tuple[tuple, T] | None = None

    def __call__(self, project: Project) -> T:
        sources = [Path(GAME_FOLDER, *relative.parts) for relative in self._files]
        key = (
            project.assets,
            project.extracted(),
            *(stamp(project, relative) for relative in sources),
        )
        last = self._last
        if last is not None and last[0] == key:
            return last[1]
        texts = {
            relative: project.read(source).decode("utf-8", "replace")
            for relative, source in zip(self._files, sources, strict=True)
        }
        found = self._read(project, texts)
        self._last = (key, found)
        return found


class Joined[S, T]:
    """A catalogue's stock files (a :class:`Reading`'s value) joined with
    the added files a records file's bytes declare: the last few joins kept
    while the stock value is the same, so a saved project and its
    workspace's view, which differ only in the records, share it."""

    KEPT = 4

    def __init__(self, join: Callable[[S, str], T]) -> None:
        self._join = join
        #: The stock value and the joins kept for it, by the records' bytes:
        #: replaced whole, never changed in place, as readers on other
        #: threads ask too.
        self._last: tuple[S | None, dict[bytes, T]] = (None, {})

    def __call__(self, stock: S, records: bytes) -> T:
        held, found = self._last
        if held is not stock:
            found = {}
        if records in found:
            return found[records]
        joined = self._join(stock, records.decode("utf-8", "replace"))
        kept = list(found.items())[-(self.KEPT - 1) :]
        self._last = (stock, {**dict(kept), records: joined})
        return joined


def listing(folder: Path) -> tuple[tuple[PurePosixPath, int], ...]:
    """Every raw file under ``folder``, within the assets root, with its
    length."""
    found = []
    pending = [folder]
    while pending:
        directory = pending.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.is_dir():
                    pending.append(Path(entry.path))
                elif entry.name.endswith(RAW_SUFFIX):
                    relative = Path(entry.path).relative_to(folder.parent)
                    found.append(
                        (PurePosixPath(relative.as_posix()), entry.stat().st_size)
                    )
    return tuple(sorted(found))


# -- slots ---------------------------------------------------------------------


class Slot(NamedTuple):
    """A compressed file's slot: its pointer table, its number there, and
    the stream the source names."""

    table: str
    number: int
    packed: Packed


def stream_slots(
    texts: Mapping[PurePosixPath, str], folder: PurePosixPath
) -> dict[PurePosixPath, Slot]:
    """Each compressed file under ``folder`` by its raw path, with the slot
    of :data:`yi_tools.packed.POINTER_TABLES` that names it: the run of
    streams in ``texts``' :data:`STREAMS_FILE` and the tables in its
    :data:`TABLES_FILE` (:func:`yi_tools.packed.layout_of`)."""
    try:
        layout = layout_of(
            texts[STREAMS_FILE], texts[TABLES_FILE], STREAMS_FILE.as_posix()
        )
    except ValueError as error:
        raise GraphicsError(f"the graphics tables cannot be read: {error}") from None
    paths = {label: path for path, labels in layout.streams for label in labels}
    slots = {}
    for table, labels in layout.tables.items():
        for number, label in enumerate(labels):
            path = paths[label]
            if path.parts[0] == folder.name:
                slots[path.with_suffix(RAW_SUFFIX)] = Slot(
                    table, number, Packed.of(path)
                )
    return slots


# -- what the loaders read -----------------------------------------------------


class ProgramEntry(NamedTuple):
    """One entry of a ``DATA_scene_gfx_layout`` program."""

    #: The file number, or ``$F0 + n`` for the one in direct-page byte
    #: ``$10 + n``.
    number: int
    lz16: bool
    #: The VRAM word address it is written at.
    destination: int
    #: The bytes an LZ16 entry writes; ``None`` for LZ2, which writes the
    #: whole file.
    size: int | None

    @property
    def offset(self) -> int:
        """The file's first byte written: every entry writes from its
        start."""
        return 0

    @property
    def slot(self) -> int | None:
        """The direct-page slot the entry names, ``n`` for ``$F0 + n``;
        ``None`` for a file number."""
        return self.number - FIRST_DIRECT if self.number >= FIRST_DIRECT else None


class SliceEntry(NamedTuple):
    """A piece of an uncompressed graphics file a screen's own code writes,
    beside :class:`ProgramEntry` in its load."""

    #: The VRAM word address it is written at.
    destination: int
    size: int
    #: Its first byte in the file.
    offset: int


def direct_byte(number: int) -> int | None:
    """The direct-page byte scene program entry ``number`` names, ``$10 + n``
    for ``$F0 + n``; ``None`` for a file number."""
    if number < FIRST_DIRECT:
        return None
    return SETTING_DIRECT_PAGE + number - FIRST_DIRECT


@dataclass(frozen=True)
class Loading:
    """What the loaders read, as data: each tileset table's rows of file
    numbers (:data:`TILESET_TABLES`), each scene program's entries by its
    first byte, and the file numbers each of :data:`SCENES`' loaders stores
    in each direct-page byte, by (offset, loader)."""

    rows: Mapping[str, tuple[tuple[int, ...], ...]]
    programs: Mapping[int, tuple[ProgramEntry, ...]]
    set_by: Mapping[tuple[int, str], Mapping[int, frozenset[int]]]


def _tileset_rows(text: str, name: str) -> tuple[tuple[int, ...], ...]:
    """The rows of the tileset table :data:`TILESET_TABLES` has as ``name``."""
    start, end, width = TILESET_TABLES[name]
    data = run_data(text, start, end)
    return tuple(tuple(data[at : at + width]) for at in range(0, len(data), width))


def _read_loading(_project: Project, texts: Mapping[PurePosixPath, str]) -> Loading:
    text = texts[LOADER_FILES[0]]
    rows = {name: _tileset_rows(text, name) for name in TILESET_TABLES}
    programs: dict[int, list[ProgramEntry]] = defaultdict(list)
    for offset, entry in program_entries(scene_programs(text)):
        programs[offset].append(entry)
    set_by = {
        (offset, label): {
            byte: frozenset(numbers)
            for byte, numbers in _direct_page(texts, label, offset).items()
        }
        for offset, loaders_of in SCENES.items()
        for label, _ in loaders_of
    }
    return Loading(rows, {k: tuple(v) for k, v in programs.items()}, set_by)


#: What ``project``'s loaders read (:class:`Loading`), read again only when
#: a bank they are in moves.
loading = Reading(LOADER_FILES, _read_loading)


def _read_sprite_rows(
    _project: Project, texts: Mapping[PurePosixPath, str]
) -> tuple[tuple[int, ...], ...]:
    return _tileset_rows(texts[LOADER_FILES[0]], "sprites")


#: :attr:`Loading.rows`' ``sprites`` alone, from its one bank: the six files of
#: each sprite tileset.
sprite_rows = Reading(LOADER_FILES[:1], _read_sprite_rows)


def run_data(text: str, start: str, end: str) -> bytes:
    """The bytes of the run of ``text`` from label ``start`` to ``end``
    (:func:`yi_tools.asm_data.run`), :data:`LOADER_FILES`' first's."""
    try:
        return asm_data.run(text, start, end, LOADER_FILES[0].as_posix()).data
    except asm_data.AsmDataError as error:
        raise GraphicsError(f"the graphics tables cannot be read: {error}") from None


def scene_programs(text: str) -> bytes:
    """``DATA_scene_gfx_layout``'s bytes, from ``Banks/Bank00.asm``'s
    ``text``."""
    return run_data(text, "DATA_scene_gfx_layout", "DATA_bg1_tileset_files")


def program_entries(data: bytes) -> Iterable[tuple[int, ProgramEntry]]:
    """``DATA_scene_gfx_layout`` as entries, each with its scene's first
    byte. An LZ16 entry carries two bytes more, the bytes it writes
    (``CODE_decompress_gfx_file`` plots a row of 64 for each 64)."""
    at = start = 0
    while at < len(data):
        number = data[at]
        if number == 0xFF:
            at += 1
            start = at
            continue
        destination = data[at + 1] | data[at + 2] << 8
        lz16 = bool(destination & 0x8000)
        size = data[at + 3] | data[at + 4] << 8 if lz16 else None
        yield start, ProgramEntry(number, lz16, destination & 0x7FFF, size)
        at += 5 if lz16 else 3


def scene_starts(text: str) -> list[int]:
    """The first byte of each scene program in ``DATA_scene_gfx_layout``,
    read from ``Banks/Bank00.asm``'s ``text``."""
    return sorted({start for start, _ in program_entries(scene_programs(text))})


def text_from(texts: Mapping[PurePosixPath, str], label: str, what: str) -> str:
    """The text of whichever of ``texts`` declares ``label``, from its line
    on; ``what`` names the label in the error when none does."""
    for text in texts.values():
        if found := asm_lex.label_lines(text, label):
            return text[found[0] :]
    raise GraphicsError(f"the source has no {what} {label}")


_LOAD = re.compile(r"\s*LDA\.b\s+#\$([0-9A-Fa-f]{2})\s*")
_STORE = re.compile(r"\s*STA\.b\s+\$(1[0-9A-Ca-c])\s*")


def _direct_page(
    texts: Mapping[PurePosixPath, str], label: str, offset: int
) -> dict[int, set[int]]:
    """The file numbers loader ``label`` stores into each direct-page byte
    ``$10``-``$1C`` with an immediate, on its way to running the scene program
    at ``offset``."""
    end = re.compile(rf"\s*LDY\.w\s+#\${offset:04X}\b", re.IGNORECASE)
    stored: dict[int, set[int]] = defaultdict(set)
    value = None
    for line in text_from(texts, label, "loader").splitlines()[1:]:
        line = asm_lex.code(line)
        if end.match(line):
            return stored
        if load := _LOAD.fullmatch(line):
            value = int(load[1], 16)
        elif line.strip().upper().startswith("LDA"):
            value = None
        elif (store := _STORE.fullmatch(line)) and value is not None:
            stored[int(store[1], 16)].add(value)
    raise GraphicsError(f"{label} never runs the scene program at ${offset:04X}")


# -- the code that passes a file number ----------------------------------------

#: The callers of the decompressors whose file numbers
#: :mod:`yi_tools.loaders` cannot resolve, by routine, each with what the
#: catalogues read its numbers from instead.
READ_ELSEWHERE = {
    "CODE_load_compressed_gfx_files": "the scene programs (program_entries)",
    "CODE_01E84F": "a level's BG2 tilemap: DATA_bg2_tilemap_gfx_entries",
    "CODE_load_bg3_tilemap": "a level's BG3 tilemap: DATA_bg3_tilemap_table",
    "CODE_SpriteGraphicsChanger_Main": (
        "a Sprite Graphics Changer's files: DATA_sprite_graphics_changers"
    ),
    "CODE_Layer1Changer_Init": (
        "a Graphic/Palette Changer's files: DATA_layer1_changers"
    ),
}


@functools.lru_cache(maxsize=2)
def _resolved(
    texts: tuple[tuple[PurePosixPath, str], ...],
) -> tuple[loaders.Loader, ...]:
    try:
        return loaders.resolve(dict(texts))
    except loaders.LoadersError as error:
        raise GraphicsError(f"the graphics loaders cannot be read: {error}") from None


def file_loaders(texts: Mapping[PurePosixPath, str]) -> tuple[loaders.Loader, ...]:
    """Every caller of the decompressors in :data:`LOADER_FILES` of
    ``texts``, with the file numbers it passes
    (:func:`yi_tools.loaders.resolve`), resolved once for the same texts.
    A caller whose numbers are not resolved and :data:`READ_ELSEWHERE` does
    not account for is refused by name: the catalogues would miss what it
    loads."""
    found = _resolved(tuple((relative, texts[relative]) for relative in LOADER_FILES))
    for one in found:
        if not one.resolved and one.routine not in READ_ELSEWHERE:
            raise GraphicsError(
                f"{one.routine} passes a file number from what the catalogs "
                f"do not read: {one.reason} ({one.where})"
            )
    return found


def loader_key(loader: loaders.Loader) -> str:
    """The label a catalogue says ``loader``'s files by: the table it reads
    them from, else its routine."""
    return loader.routine if loader.how == loaders.IMMEDIATE else loader.how


# -- a level -------------------------------------------------------------------


def loader_direct_page(read: Loading, offset: int) -> dict[int, list[int]]:
    """The file numbers the first loader of the scene program at ``offset``
    (:data:`SCENES`) puts in each direct-page byte."""
    loader = SCENES[offset][0][0]
    return {
        byte: sorted(numbers) for byte, numbers in read.set_by[(offset, loader)].items()
    }


def level_direct_page(
    read: Loading,
    fields: Sequence[int],
    world: int,
    *,
    graphics: Sequence[int | None] | None,
) -> tuple[int, dict[int, list[int]]]:
    """The scene program a level whose header holds ``fields`` runs in
    ``world`` (:data:`MODE_PROGRAMS`), and the file numbers its loader puts
    in each direct-page byte: the header's tileset rows (BG1's from the World
    6 twin in World 6, as ``CODE_load_level_gfx`` takes it), or what its
    mode's own loader stores. ``graphics`` is the level's graphics setting
    where a load lays one over the rows
    (:func:`shiny_egg.level_settings.loaded_graphics`), as
    ``CODE_AdvancedLevelSettings_LoadGraphics`` does: each slot's file not
    ``None`` in direct-page byte ``$10`` + the slot. The modes with their
    own loaders are not hooked, and take none.

    The one place a level's files are read from its header: every reader of
    what a level loads comes here, or to :func:`level_sprite_files`."""
    offset = MODE_PROGRAMS.get(fields[MODE_FIELD], 0x0000)
    if offset:
        return offset, loader_direct_page(read, offset)
    placed = {
        SETTING_DIRECT_PAGE + slot: [number]
        for slot, number in enumerate(header_files(read, fields, world))
    }
    for slot, number in enumerate(graphics or ()):
        if number is not None:
            placed[SETTING_DIRECT_PAGE + slot] = [number]
    return offset, placed


def header_files(read: Loading, fields: Sequence[int], world: int) -> tuple[int, ...]:
    """The file each slot of a level graphics setting holds by the header's
    tileset rows alone, in slot order (direct page ``$10`` on): what
    ``CODE_load_level_gfx`` puts there for a level whose header holds
    ``fields`` in ``world``, BG1's from the World 6 twin in World 6, before
    any setting and whatever the level mode."""
    files = []
    for name, field in (
        ("dark" if world == DARK_WORLD else "bg1", BG1_TILESET),
        ("bg2", BG2_TILESET),
        ("bg3", BG3_TILESET),
        ("sprites", SPRITE_TILESET),
    ):
        files.extend(read.rows[name][fields[field]])
    return tuple(files)


def level_sprite_files(
    row: bytes, mode: int, graphics: Sequence[int | None] | None
) -> bytes:
    """The six files a level's sprite set loads, where a sprite that spawns
    later finds its file (``!EXRAM_YI_Level_SpritesetFile1``-``6``): ``row``,
    the header's ``DATA_spriteset_files`` row, with the sprite slots of
    ``graphics`` (:func:`level_direct_page`'s) over it, for a level of
    ``mode`` that ``CODE_load_level_gfx`` loads."""
    if graphics is None or mode in MODE_PROGRAMS:
        return row
    return bytes(
        held if over is None else over
        for held, over in zip(row, graphics[SPRITE_SLOTS], strict=True)
    )


def program_files(
    read: Loading, offset: int, placed: Mapping[int, list[int]]
) -> list[tuple[bool, list[int]]]:
    """What each entry of the scene program at ``offset`` decompresses, with
    ``placed`` in the direct page: whether it is LZ16, and the file numbers
    it may be."""
    return [
        (lz16, [number] if (byte := direct_byte(number)) is None else placed[byte])
        for number, lz16, _, _ in read.programs[offset]
    ]
