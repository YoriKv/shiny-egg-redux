"""Every graphics file: those under ``assets/Graphics/`` and the Mode 7
character sets the pointer table files among the tilemaps
(:data:`MODE7_CHARACTERS`, under ``assets/Tilemaps/``); what each is, how its
bytes are pixels, and what the game loads it for.

:func:`catalogue` lists one :class:`GraphicsFile` per extracted file. The
facts come from the project's own source, read as other editor modules read
tables (``yi_tools.asm_data``):

- **Which pointer-table slot a file has**: the ``dl`` entries of
  ``DATA_lz2_compressed_gfx_ptrs`` and ``DATA_lz16_compressed_gfx_ptrs``
  name a label, and ``Banks/Bank57.asm`` ``incbin``\\ s the file under it
  (:func:`shiny_egg.asset_loading.stream_slots`).
  ``DATA_noncompressed_gfx_ptrs`` holds addresses, and a raw file's slots are
  those inside it, from the address its name spells.
- **What it is for**: ``DATA_bg1_tileset_files`` and its World 6 twin,
  ``DATA_bg2_tileset_files``, ``DATA_bg3_tilesets_files``,
  ``DATA_spriteset_files``, ``DATA_00B409``, the per-world variant tables,
  and the scene programs of ``DATA_scene_gfx_layout``: a program's own file
  numbers, and the direct-page bytes its loader sets with an immediate
  before running it (:func:`shiny_egg.asset_loading.loading`). A file none
  of these names is said by the code that passes its number itself
  (:func:`shiny_egg.asset_loading.file_loaders`), in the words of
  :data:`LOADERS`, or, when nothing loads it, by :data:`PHRASES`.
- **Its layout**: :mod:`shiny_egg.graphics_layouts`. A file a BG3 tileset row
  names is 2bpp: every level scene's BG3 is Mode 1's, which is 2bpp. A Mode 7
  character set is :data:`~shiny_egg.graphics_layouts.MODE7`, and the rows
  its unpacking ORs into each character (:data:`MODE7_ROWS`) are read from
  the source too.

**A file the project added** (:mod:`yi_tools.added_graphics`) is listed
from the records file (:data:`ADDED_RECORDS`) as the workspace or its view
has it, a staged change included (:func:`catalogue_in`; :func:`catalogue`
reads it as saved), whatever the features: an LZ16 or LZ2 file of
its kind's table, with no stock file and no use, its purpose the
description the project gave it (:func:`added_file`). An added tilemap is
the tilemap catalog's.

**A file the project's features leave out is not listed**
(:func:`left_out`, :mod:`yi_tools.unused_assets`): with Remove unused assets
on, the French and German files and the LZ16 streams in LZ2 slots are in no
catalogue, so no window offers to show, edit, import or export one.

Qt-free; ``docs/editor/graphics.md`` is the design.
"""

from __future__ import annotations

import enum
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from shiny_egg.asset_loading import (
    LOADER_FILES,
    SCENES,
    STREAMS_FILE,
    TABLES_FILE,
    Joined,
    Loading,
    ProgramEntry,
    Reading,
    Slot,
    direct_byte,
    file_loaders,
    level_direct_page,
    listing,
    loader_key,
    loading,
    program_entries,
    program_files,
    run_data,
    scene_programs,
    stream_slots,
)
from shiny_egg.graphics_layouts import (
    BITMAP_1BPP,
    CHUNKY,
    FONT_1BPP,
    MODE7,
    MODE7_CHARACTER,
    MODE7_PIXELS,
    PLANAR_2BPP,
    PLANAR_4BPP,
    Layout,
)
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.project import ASSETS_NAME, TARGET, Project
from shiny_egg.workspace import Reads, saved
from yi_tools import added_graphics
from yi_tools.added_graphics import LZ2, LZ16, AddedFile, AddedGraphicsError, AddedKind
from yi_tools.assets import SHIPPED
from yi_tools.packed import POINTER_TABLES, Format, dl_entries
from yi_tools.unused_assets import removed_files, removed_slots

#: The folder the catalogue lists, within the assets root.
FOLDER = PurePosixPath("Graphics")
#: The tilemaps' folder, which holds the Mode 7 character sets.
MODE7_FOLDER = PurePosixPath("Tilemaps")
#: What the overlay holds a file's picture as, at the file's own path.
PICTURE_SUFFIX = ".png"

#: The added files' records file (:data:`yi_tools.added_graphics.RECORDS`),
#: overlay-relative.
ADDED_RECORDS = Path(*added_graphics.RECORDS.parts)

LZ2_TABLE, LZ16_TABLE = POINTER_TABLES
RAW_TABLE = "DATA_noncompressed_gfx_ptrs"

#: The mini-battles ``CODE_load_per_world_variant_gfx`` loads for, by its
#: entry (``$03A7`` halved, which ``DATA_bandit_minigame_init_ptrs``
#: dispatches on); an entry with no named init is said by number.
MINI_BATTLES = {
    4: "gather coins",
    5: "pop balloons",
    6: "pop balloons",
    9: "seed spitting",
    10: "seed spitting for two",
}

#: What the files each caller of the decompressors names
#: (:func:`shiny_egg.asset_loading.file_loaders`) are, by the label it is
#: said by (:func:`~shiny_egg.asset_loading.loader_key`): its routine where it
#: passes an immediate, the table it reads otherwise. A phrase for every file,
#: one by file number, or ``None`` for a table this catalogue reads itself.
#: The phrase is a file's purpose where no table names it. A caller that
#: names a graphics file and is not here is refused by name.
LOADERS: dict[str, str | dict[int, str] | None] = {
    "DATA_bg1_tileset_files": None,
    "DATA_00B409": None,
    "YI_NorSpr00D_GoalRing_Main": "the GOAL! ring's lettering",
    "DATA_0F81A7": "the BONUS CHALLENGE sign",
    "CODE_pause_load_gfx": "the pause screen",
    "CODE_key_from_boss_state_02_post_pickup_glow": "a boss's key as it unlocks "
    "the door",
    "CODE_06833D": "Salvo the Slime's fight",
    "CODE_068347": "Salvo the Slime's fight",
    "CODE_hookbill_init_graphics": "Hookbill the Koopa's body",
    "CODE_hookbill_init_graphics_2": "Hookbill the Koopa's body",
    "DATA_019D0B": {
        0xB7 + at: f"the giant Hookbill the Koopa: Mode 7 tiles "
        f"{64 * at}-{64 * at + 63}"
        for at in range(2)
    },
    "DATA_0DD2F2": {
        **dict.fromkeys(
            (0x5D, 0x5F, 0x60),
            "a giant boss's cutscene tiles (unverified)",
        ),
        **{
            0xB3 + at: f"the giant Baby Bowser: Mode 7 tiles {64 * at}-{64 * at + 63}"
            for at in range(4)
        },
    },
    "DATA_0DF19B": "the giant Baby Bowser's room (unverified)",
    "CODE_0DF383": "the ending scene's tiles (unverified)",
    "CODE_0FC3C5": "opening cutscene scenery",
    "CODE_0FC430": "opening cutscene scenery",
    # Loaded again over the scaled Kamek; the scene's program names it first.
    "CODE_intro_kamek_racing_main": (
        "the stork's wings and Kamek on his broom in the opening cutscene"
    ),
    "CODE_intro_falling_baby_main": {
        # Also BG1 tileset $02's second file, which is what its purpose says.
        0x09: "the pot in Kamek's castle in the opening cutscene",
        0x4B: "Kamek's opening cutscene frames",
    },
    "DATA_10E588": "the credits' swapped-in tiles",
    "DATA_10E59E": "the credits' swapped-in tiles",
}

#: Said first in the purpose of a file nothing loads (:attr:`GraphicsFile.unused`).
UNUSED = "Unused"
#: The purpose of a file the project added (:attr:`GraphicsFile.added`) that
#: has no description.
ADDED_PURPOSE = "Added by this project"

#: What the files nothing loads are, by table and slot: no table, scene
#: program or caller of the decompressors names them. Their purpose is
#: :data:`UNUSED` and the phrase. The French and German files are the other
#: two columns of an English, French and German table,
#: ``DATA_00B400``, that nothing reads.
PHRASES: dict[tuple[str, int], str] = {
    **{
        (LZ2_TABLE, number): "an LZ16 stream in an LZ2 slot"
        for number in range(0x2C, 0x30)
    },
    (LZ2_TABLE, 0x55): "a 2bpp set of clouds and hills",
    (LZ2_TABLE, 0x5A): "a 2bpp X-pattern filler",
    (LZ2_TABLE, 0x6C): "the world map's controls panel in French",
    (LZ2_TABLE, 0x6D): "the world map's controls panel in German",
    (LZ2_TABLE, 0x6E): "the bonus games' title in German, first half",
    (LZ2_TABLE, 0x6F): "the bonus games' title in German, second half",
    (LZ2_TABLE, 0x70): "a variant of the GOAL! ring's lettering",
    (LZ2_TABLE, 0x71): "the mini-battles' panel in French",
    (LZ2_TABLE, 0x72): "the mini-battles' panel in German",
    (LZ2_TABLE, 0xB2): "128 Mode 7 tiles of flat color",
    (LZ16_TABLE, 0x0F): "a large rock texture",
    (LZ16_TABLE, 0x69): "sprite pieces no sprite set names",
    **{(LZ16_TABLE, number): "an X-pattern filler" for number in range(0x91, 0x95)},
    (LZ16_TABLE, 0xB5): "the title and world map tiles in French",
    (LZ16_TABLE, 0xB6): "the world map tiles in French",
    (LZ16_TABLE, 0xB7): "the title and world map tiles in German",
    (LZ16_TABLE, 0xB8): "the world map tiles in German",
    (LZ16_TABLE, 0xB9): "the bonus games' menu in French",
    (LZ16_TABLE, 0xBA): "the bonus games' menu in German",
}

#: The LZ2 files in the tilemap slots that are Mode 7 characters:
#: ``CODE_decompress_lc_lz2`` sends every number from ``$B1`` up through
#: ``DATA_00B601``, all but ``$BD`` (Raphael's map) to a character unpack
#: (``docs/yi/mode7.md``); the giant bosses' loaders run ``FXCODE_08AA5F``, the
#: same unpack, over ``DATA_0DD2F2``'s ``$B3``-``$B6`` and ``DATA_019D0B``'s
#: ``$B7``-``$B8``. ``$B2`` is one nothing loads.
MODE7_CHARACTERS = frozenset(range(0xB1, 0xBD))
#: The Mode 7 files whose unpack ORs a row into each character
#: (``CODE_mode7_cpc_unpack_chars_palrows``), with the table of a byte a
#: character it reads, and the label after the table.
MODE7_ROWS = {
    0xBB: ("DATA_mode7_raphael_char_palrows_bb", "DATA_mode7_raphael_char_palrows_bc"),
    0xBC: ("DATA_mode7_raphael_char_palrows_bc", "CODE_mode7_cpc_unpack_chars_palrows"),
}
#: What the Mode 7 plane a scene program draws is, by the program's first
#: byte, as a person reads it.
MODE7_PLANES = {
    0x004F: "the title screen's island",
    0x0154: "Raphael the Raven's moon in 5-8",
}

#: The LZ2 files no BG3 tileset row names that are 2bpp: ``$55`` and ``$5A``,
#: which nothing loads, by their pictures; ``$56``, which the world maps'
#: program writes to BG3's characters in BG mode 1; the rest, which a scene
#: other than a level draws on a 2bpp layer, on the old Shiny Egg's word
#: (unverified).
SCENE_2BPP = frozenset({0x1C, 0x1D, 0x1E, 0x1F, 0x27, 0x50, 0x55, 0x56, 0x5A})


class Use(enum.Enum):
    """What names a file for loading: a table, a loader or a scene program."""

    BG1 = "bg1"
    WORLD6_BG1 = "dark"
    BG2 = "bg2"
    BG3 = "bg3"
    SPRITES = "sprites"
    WORLD_MAP = "world"
    MINI_BATTLES = "variant"
    SCENE = "scene"
    YOSHI = "yoshi"


class Kind(enum.Enum):
    """What a file is, as a window says it."""

    LZ2 = "LZ2 graphics"
    LZ16 = "LZ16 graphics"
    LZ16_IN_LZ2 = "LZ16 stream in an LZ2 slot"
    RAW = "raw graphics"
    SUPERFX = "SuperFX bitmap"
    FONT = "message font"
    PICTURES = "message-box pictures"


@dataclass(frozen=True)
class GraphicsFile:
    """One graphics file."""

    #: Where it is, within the assets root: ``Graphics/GFX_573C00.bin``.
    path: PurePosixPath
    #: How a window names it: the table slot, or the file's own name.
    name: str
    #: The pointer table it has a slot in, or ``None``.
    table: str | None
    #: Its slots in :attr:`table`: one, or the raw directory's entries in it.
    ids: tuple[int, ...]
    kind: Kind
    #: How its bytes are pixels.
    layout: Layout
    #: Its length in bytes, as extracted.
    size: int
    #: What the game loads it for, in a phrase.
    purpose: str
    #: What names it for loading.
    uses: frozenset[Use] = frozenset()
    #: For a Mode 7 file whose unpack ORs a row into each character
    #: (:data:`MODE7_ROWS`), that byte for each character, ``$00``-``$40``:
    #: how the game draws it, never what the file stores. Empty otherwise.
    rows: bytes = b""
    #: Nothing loads it: its purpose is :data:`UNUSED` and what it is
    #: (:data:`PHRASES`, :data:`_UNREAD`), and a picture
    #: of its size put over it costs the game nothing.
    unused: bool = False
    #: The project added it (:func:`added_file`): the cartridge has no stock
    #: file of it, and the overlay's picture is the file.
    added: bool = False
    #: A compressed file's stream, within the assets root:
    #: ``Graphics/GFX_573C00.lz2``. ``None`` for an uncompressed file.
    stream: PurePosixPath | None = None

    @property
    def relative(self) -> Path:
        """Its raw form, relative to the overlay: ``assets/Graphics/...bin``."""
        return Path(ASSETS_NAME, *self.path.parts)

    @property
    def picture_relative(self) -> Path:
        """Its picture, relative to the overlay: the raw form's path with
        :data:`PICTURE_SUFFIX`."""
        return self.relative.with_suffix(PICTURE_SUFFIX)

    @property
    def shape(self) -> tuple[int, int]:
        """Its picture's width and height."""
        return self.layout.shape(self.size)

    @property
    def color_0_drawn(self) -> bool:
        """Whether color index 0 is a color the game draws, so a picture
        brought in may match it; elsewhere it is the transparent color. A
        1bpp file's two colors are paper and ink, and a Mode 7 file unpacked
        with :attr:`rows` ORs its row into index 0, so index 0 of a
        character in rows 1-4 is a nonzero byte, drawn."""
        return self.layout in (FONT_1BPP, BITMAP_1BPP) or bool(self.rows)

    @property
    def colors(self) -> int:
        """How many color indices its pixels may take."""
        return self.layout.colors


#: The uncompressed file every level reads: Yoshi's frames, and on the
#: ``CODE_load_level_gfx`` path the pages ``CODE_init_tileset_animation``
#: copies its default animated tiles from.
EVERY_LEVEL = "GFX_520000"


def catalogue(project: Project) -> tuple[GraphicsFile, ...]:
    """:func:`catalogue_in` of ``project`` as saved."""
    return catalogue_in(saved(project))


def catalogue_in(reads: Reads) -> tuple[GraphicsFile, ...]:
    """Every file under ``assets/Graphics/`` of the project's assets root,
    and every Mode 7 character set under ``assets/Tilemaps/``, that its next
    build reads, in table order: LZ2, LZ16, the raw directory's, then the
    rest by path; with each file the records file declares as ``reads`` has
    it (:data:`ADDED_RECORDS`, a staged change included), after its table's
    cartridge files. A file the source does not account for is refused by
    name; a file the project's features leave out (:func:`left_out`) is not
    listed.

    The cartridge's files are read again only when the extraction or a
    source file they come from has moved (the overlay's copy where there is
    one), and the added files only when the records do, so a merge or a
    window may ask as often as it likes."""
    project = reads.project
    gone = set(left_out(project))
    listed = _with_added(_read(project), reads.read_file(ADDED_RECORDS))
    return tuple(one for one in listed if one not in gone)


def left_out(
    project: Project, features: Sequence[str] | None = None
) -> tuple[GraphicsFile, ...]:
    """The cartridge's files under ``assets/Graphics/`` a build of
    ``project`` with ``features`` on leaves out
    (:mod:`yi_tools.unused_assets`), in table order; by default the features
    the project asks for."""
    if features is None:
        features = project.feature_state
    slots, files = removed_slots(features), removed_files(features)
    if not (slots or files):
        return ()
    return tuple(
        one
        for one in _read(project)
        if one.path in files or (one.table, one.ids[0] if one.ids else None) in slots
    )


def overlay_paths(file: GraphicsFile) -> tuple[Path, ...]:
    """Where, relative to the overlay, a project may hold an edit of
    ``file``: its raw form, its picture, and a compressed file's shipped
    stream."""
    paths = [file.relative, file.picture_relative]
    if file.stream is not None:
        paths.append(Path(ASSETS_NAME, SHIPPED, *file.stream.parts))
    return tuple(paths)


#: Why a file outside the compressed tables cannot be deleted.
FIXED_PLACE = "it sits at a fixed place in the cartridge, so blanking it frees nothing"


def not_deletable(file: GraphicsFile) -> str | None:
    """Why Delete does not take ``file``, or ``None`` where it does: a file
    of a compressed table, whose stream a blank picture shrinks to a few
    bytes, and a file the project added. The raw directory's pages, the
    SuperFX bitmaps, the font and the message-box pictures sit at fixed
    places, so blanking one frees nothing."""
    return None if file.table in (LZ2_TABLE, LZ16_TABLE) else FIXED_PLACE


#: The added kinds that are graphics files, each to the :class:`Kind` a
#: window calls it: LZ16 and LZ2, not :data:`~yi_tools.added_graphics.TILEMAP`,
#: whose files are the tilemap catalog's
#: (:func:`shiny_egg.tilemap_catalog.added_tilemap`).
GRAPHICS_KINDS: dict[AddedKind, Kind] = {LZ16: Kind.LZ16, LZ2: Kind.LZ2}


def added_layout(kind: AddedKind, length: int) -> Layout:
    """How an added file of ``kind`` and ``length`` raw bytes is pixels: an
    LZ16 file's planar 4bpp; an LZ2 file's by its length, Layer 3's 2bpp for
    the shorter, Layer 1's 4bpp for the longer
    (``docs/yi/added-graphics.md``)."""
    if kind is LZ2 and length == min(LZ2.lengths):
        return PLANAR_2BPP
    return PLANAR_4BPP


def added_file(one: AddedFile) -> GraphicsFile:
    """The catalogue's entry for the added file ``one``: a file of its
    kind's table (:attr:`~yi_tools.added_graphics.AddedKind.table`) at its
    number, in :func:`added_layout`, its length the record's, named and
    pathed by its kind and number, its purpose its description or, with
    none, :data:`ADDED_PURPOSE`."""
    return GraphicsFile(
        path=one.raw_relative,
        name=one.name,
        table=one.kind.table,
        ids=(one.number,),
        kind=GRAPHICS_KINDS[one.kind],
        layout=added_layout(one.kind, one.length),
        size=one.length,
        purpose=one.description or ADDED_PURPOSE,
        added=True,
        stream=one.relative,
    )


def added_records(text: str) -> tuple[AddedFile, ...]:
    """The added files the records file ``text`` declares, or
    :class:`GraphicsError` naming the file and the line it refuses."""
    try:
        return added_graphics.parse(text)
    except AddedGraphicsError as error:
        raise GraphicsError(
            f"{ADDED_RECORDS.as_posix()} cannot be read: {error}"
        ) from None


def _read_catalogue(
    project: Project, texts: Mapping[PurePosixPath, str]
) -> tuple[GraphicsFile, ...]:
    held = listing(project.assets / FOLDER) + listing(project.assets / MODE7_FOLDER)
    return _catalogue(held, texts, loading(project))


def _join_added(
    files: tuple[GraphicsFile, ...], records: str
) -> tuple[GraphicsFile, ...]:
    added = tuple(
        added_file(one) for one in added_records(records) if one.kind in GRAPHICS_KINDS
    )
    # Each after its table's cartridge files, by number: an added LZ2 file's
    # number is past every LZ2 file of the folders the catalogue lists.
    return tuple(sorted((*files, *added), key=_order)) if added else files


#: The cartridge's files, and those joined with the added files.
_read = Reading((TABLES_FILE, STREAMS_FILE, *LOADER_FILES), _read_catalogue)
_with_added = Joined(_join_added)


def by_slot(files: Sequence[GraphicsFile]) -> dict[tuple[str, int], GraphicsFile]:
    """``files`` by their table and number."""
    return {(one.table, one.ids[0]): one for one in files if one.ids}


def scene_entries(
    files: Sequence[GraphicsFile],
    read: Loading,
    program: int,
    placed: Mapping[int, Sequence[int]],
) -> list[tuple[ProgramEntry, tuple[GraphicsFile | None, ...]]]:
    """Each entry of the scene program at ``program`` in the order it runs
    them, ``placed`` the file numbers each direct-page byte may hold, with
    the file of ``files`` (:func:`catalogue`, with ``read``
    :func:`shiny_egg.asset_loading.loading`'s) each file number it may
    decompress is, ``None`` for a number no listed file has: a tilemap."""
    known = by_slot(files)
    return [
        (
            entry,
            tuple(known.get((table_of(lz16), value)) for value in numbers),
        )
        for entry, (lz16, numbers) in zip(
            read.programs[program], program_files(read, program, placed), strict=True
        )
    ]


def level_entries(
    files: Sequence[GraphicsFile],
    read: Loading,
    fields: Sequence[int],
    world: int,
    *,
    graphics: Sequence[int | None] | None,
) -> list[tuple[ProgramEntry, tuple[GraphicsFile | None, ...]]]:
    """:func:`scene_entries` of the scene program a level whose header holds
    ``fields`` (:func:`shiny_egg.header.fields`) runs in ``world`` (1 to 6),
    with ``graphics`` its graphics setting as a load lays it over the
    header's rows. A direct-page entry's numbers are those its tileset rows
    put there (BG1's from the World 6 twin in World 6, as
    ``CODE_load_level_gfx`` takes it) under the setting, or its mode's loader
    stores (:func:`shiny_egg.asset_loading.level_direct_page`)."""
    return scene_entries(
        files, read, *level_direct_page(read, fields, world, graphics=graphics)
    )


def level_files(
    files: Sequence[GraphicsFile],
    read: Loading,
    fields: Sequence[int],
    world: int,
    *,
    graphics: Sequence[int | None] | None,
) -> frozenset[GraphicsFile]:
    """The files of ``files`` a level whose header holds ``fields`` loads in
    ``world`` under its graphics setting ``graphics``: what its scene program
    decompresses (:func:`level_entries`), and :data:`EVERY_LEVEL`. Files a
    sprite or an object loads as it runs are not among them: only the header
    and the setting say what a level loads."""
    found = {one for one in files if one.name == EVERY_LEVEL}
    for _, loaded in level_entries(files, read, fields, world, graphics=graphics):
        found.update(one for one in loaded if one is not None)
    return frozenset(found)


def by_relative(project: Project) -> dict[Path, GraphicsFile]:
    """:func:`by_relative_in` of ``project`` as saved."""
    return by_relative_in(saved(project))


def by_relative_in(reads: Reads) -> dict[Path, GraphicsFile]:
    """:func:`catalogue_in` by each file's raw path and picture path,
    relative to the overlay."""
    found = {}
    for one in catalogue_in(reads):
        found[one.relative] = one
        found[one.picture_relative] = one
    return found


def _catalogue(
    held: tuple[tuple[PurePosixPath, int], ...],
    by_file: Mapping[PurePosixPath, str],
    read: Loading,
) -> tuple[GraphicsFile, ...]:
    slots = stream_slots(by_file, FOLDER)
    slots.update(
        (path, slot)
        for path, slot in stream_slots(by_file, MODE7_FOLDER).items()
        if slot.table == LZ2_TABLE and slot.number in MODE7_CHARACTERS
    )
    text = by_file[LOADER_FILES[0]]
    rows = {number: run_data(text, *labels) for number, labels in MODE7_ROWS.items()}
    try:
        written = dl_entries(by_file[TABLES_FILE], RAW_TABLE)
    except ValueError as error:
        raise GraphicsError(f"the graphics tables cannot be read: {error}") from None
    raw = [int(value.lstrip("$"), 16) for value in written]
    uses = _uses(read, text)
    named = _loaded_by(
        file_loaders(by_file), {(slot.table, slot.number) for slot in slots.values()}
    )
    files = []
    for path, size in held:
        slot = slots.get(path)
        if slot is not None:
            files.append(_compressed(path, size, slot, uses, rows, named))
        elif path.parts[0] == FOLDER.name:
            files.append(_uncompressed(path, size, raw))
    files.sort(key=_order)
    return tuple(files)


_TABLE_ORDER = {LZ2_TABLE: 0, LZ16_TABLE: 1, RAW_TABLE: 2, None: 3}


def _order(one: GraphicsFile) -> tuple:
    """Where ``one`` stands in the catalogue: by table, then slot, then
    path."""
    return _TABLE_ORDER[one.table], one.ids, str(one.path)


#: The name a compressed file goes by, by its pointer table.
_TABLE_NAMES = {LZ2_TABLE: "LZ2", LZ16_TABLE: "LZ16"}


def table_of(lz16: bool) -> str:
    """The pointer table a compressed file's number indexes."""
    return LZ16_TABLE if lz16 else LZ2_TABLE


def file_name(table: str, number: int) -> str:
    """Compressed file ``number`` of pointer table ``table``, as the Graphics
    and Tilemaps windows name it: ``LZ2 $2C``, ``LZ16 $3C``."""
    return f"{_TABLE_NAMES[table]} ${number:02X}"


def _loaded_by(found, held: set[tuple[str, int]]) -> dict[tuple[str, int], str]:
    """What :data:`LOADERS` says of each file of ``held`` (by table and
    number) a caller of the decompressors of ``found`` names; a caller that
    names one and has no phrase for it is refused by name."""
    said: dict[tuple[str, int], list[str]] = defaultdict(list)
    for one in found:
        mine = [file for file in one.files if file in held]
        if not mine:
            continue
        key = loader_key(one)
        if key not in LOADERS:
            raise GraphicsError(
                f"{key} loads {file_name(*mine[0])} ({one.where}), and the "
                f"graphics catalog does not say what it is"
            )
        phrases = LOADERS[key]
        if phrases is None:
            continue
        for file in mine:
            phrase = phrases if isinstance(phrases, str) else phrases.get(file[1])
            if phrase is None:
                raise GraphicsError(
                    f"{key} loads {file_name(*file)} ({one.where}), and the "
                    f"graphics catalog does not say what it is"
                )
            said[file].append(phrase)
    return {file: "; ".join(dict.fromkeys(phrases)) for file, phrases in said.items()}


def _compressed(path, size, slot: Slot, uses, rows, named) -> GraphicsFile:
    table, number, packed = slot
    lz2 = table == LZ2_TABLE
    if lz2 and packed.format is Format.LZ16:
        kind = Kind.LZ16_IN_LZ2
    else:
        kind = Kind.LZ2 if lz2 else Kind.LZ16
    mode7 = lz2 and number in MODE7_CHARACTERS
    two_bpp = kind is Kind.LZ2 and (("bg3", number) in uses or number in SCENE_2BPP)
    space = "lz2" if lz2 else "lz16"
    if mode7:
        layout = MODE7
        phrases = _mode7_phrases(uses, number, size)
    else:
        layout = PLANAR_2BPP if two_bpp else PLANAR_4BPP
        phrases = _phrases(uses, space, number)
    loaded = named.get((table, number))
    phrase = PHRASES.get((table, number))
    unused = not phrases and loaded is None and phrase is not None
    if phrases:
        purpose = "; ".join(phrases)
    elif loaded is not None:
        purpose = loaded
    elif unused:
        purpose = f"{UNUSED}: {phrase}"
    else:
        purpose = "no loader found"
    return GraphicsFile(
        path=path,
        name=file_name(table, number),
        table=table,
        ids=(number,),
        kind=kind,
        layout=layout,
        size=size,
        purpose=purpose,
        uses=_named_by(uses, space, number),
        rows=rows.get(number, b"") if mode7 else b"",
        unused=unused,
        stream=packed.relative,
    )


#: The files outside the compressed tables, by name: what each is, its
#: layout and what reads it.
_UNCOMPRESSED: dict[str, tuple[Kind, Layout, str]] = {
    "GFX_520000": (
        Kind.RAW,
        PLANAR_4BPP,
        "Yoshi's frames, the animated tiles' frames, frames Baby Mario and "
        "some sprites load as they move, and pieces of the pause and score "
        "screens",
    ),
    # Streamed by CODE_irq_story_cutscene_credits.
    "GFX_53C000": (
        Kind.RAW,
        PLANAR_4BPP,
        "tiles loaded during the story cutscenes and the credits",
    ),
    "GFX_568000": (
        Kind.RAW,
        PLANAR_2BPP,
        "BG3's animated tiles and the pause and score screens' text",
    ),
    "GFX_56E800": (
        Kind.RAW,
        PLANAR_4BPP,
        "the pause screen's sprites and BG1's animated tiles",
    ),
    "DATA_530000": (
        Kind.SUPERFX,
        CHUNKY,
        "the world map's level pictures and textures the SuperFX draws with",
    ),
    "DATA_538000": (Kind.SUPERFX, CHUNKY, "a texture the SuperFX draws with"),
    **{
        f"DATA_5{half}": (
            Kind.SUPERFX,
            CHUNKY,
            "sprite bodies the SuperFX draws into the dynamic tiles",
        )
        for half in ("40000", "48000", "50000", "58000")
    },
    # DATA_map_character_base.
    "DATA_560000": (
        Kind.SUPERFX,
        CHUNKY,
        "the background map characters the SuperFX draws",
    ),
    "DATA_570000": (
        Kind.SUPERFX,
        CHUNKY,
        "the file select and world map icons in French and German",
    ),
    # Drawn by CODE_09B534.
    f"GFX_1BPPFont_{TARGET.romid}": (
        Kind.FONT,
        FONT_1BPP,
        "the message font: 256 glyphs the SuperFX draws text with",
    ),
    # Drawn by CODE_09BA2C.
    "GFX_1BPPMsgBoxPictures": (
        Kind.PICTURES,
        BITMAP_1BPP,
        "the pictures message boxes show, drawn by the SuperFX",
    ),
}
#: The uncompressed files nothing reads, by name: their purpose is
#: :data:`UNUSED` and their phrase, and they are :attr:`GraphicsFile.unused`.
_UNREAD = frozenset({"DATA_570000"})
#: What names an uncompressed file for loading, where a window needs it.
_UNCOMPRESSED_USES = {"GFX_520000": frozenset({Use.YOSHI})}

_ADDRESS = re.compile(r"_([0-9A-F]{6})$")


def _uncompressed(path: PurePosixPath, size: int, raw: list[int]) -> GraphicsFile:
    known = _UNCOMPRESSED.get(path.stem)
    if known is None:
        raise GraphicsError(
            f"{path} is in the assets root, and nothing in the source or the "
            f"catalog says what it is"
        )
    kind, layout, purpose = known
    unused = path.stem in _UNREAD
    if unused:
        purpose = f"{UNUSED}: {purpose}"
    ids: tuple[int, ...] = ()
    if found := _ADDRESS.search(path.stem):
        start = int(found[1], 16)
        ids = tuple(
            number
            for number, address in enumerate(raw)
            if start <= address < start + size
        )
    table = RAW_TABLE if ids else None
    return GraphicsFile(
        path,
        path.stem,
        table,
        ids,
        kind,
        layout,
        size,
        purpose,
        _UNCOMPRESSED_USES.get(path.stem, frozenset()),
        unused=unused,
    )


# -- reading the source --------------------------------------------------------


#: A file's uses, by (what names it, file number): one entry each.
Uses = dict[tuple[str, int], list[str]]


def _uses(read: Loading, text: str) -> Uses:
    """Every naming of a file in the loaders' tables and scene programs.
    The keys' first half is the number space: each tileset table's own,
    ``lz2`` and ``lz16`` for a scene program's."""
    uses: Uses = defaultdict(list)
    bg1 = read.rows["bg1"]
    for name in ("bg1", "bg2", "bg3", "sprites"):
        for row, numbers in enumerate(read.rows[name]):
            for slot, number in enumerate(numbers):
                uses[(name, number)].append(f"{row}:{slot}")
    for row, numbers in enumerate(read.rows["dark"]):
        for slot, number in enumerate(numbers):
            if number != bg1[row][slot]:
                uses[("dark", number)].append(f"{row}:{slot}")
    for at, number in enumerate(
        run_data(text, "DATA_00B409", "CODE_load_world_map_gfx")
    ):
        uses[("world", number)].append(str(at // 8 + 1))
    for label, end in (("DATA_00B46E", "DATA_00B47A"), ("DATA_00B47A", "DATA_00B486")):
        for at, number in enumerate(run_data(text, label, end)):
            uses[("variant", number)].append(str(at))
    for offset, (number, lz16, destination, _) in program_entries(scene_programs(text)):
        space = "lz16" if lz16 else "lz2"
        where = f"${destination:04X}"
        byte = direct_byte(number)
        if byte is None:
            uses[(space, number)].append(f"${offset:04X}:{where}")
            continue
        for label, _ in SCENES.get(offset, ()):
            for value in sorted(read.set_by[(offset, label)].get(byte, ())):
                uses[(space, value)].append(f"{label}:{where}")
    return uses


def _phrases(uses: Uses, space: str, number: int) -> list[str]:
    """What the tables say of file ``number`` of ``space`` (``lz2`` or
    ``lz16``), a phrase per table."""
    if space == "lz16":
        tables = (("bg2", "BG2 tileset"), ("sprites", "sprite set"))
    else:
        tables = (
            ("bg1", "BG1 tileset"),
            ("dark", "World 6's BG1 tileset"),
            ("bg3", "BG3 tileset"),
        )
    phrases = [
        _sets_phrase(uses[(key, number)])
        if key == "sprites"
        else _rows_phrase(noun, uses[(key, number)])
        for key, noun in tables
        if (key, number) in uses
    ]
    if space == "lz16":
        if worlds := uses.get(("world", number)):
            plural = "s" if len(set(worlds)) > 1 else ""
            phrases.append(
                f"the world map's sprite tiles for world{plural} "
                f"{', '.join(sorted(set(worlds)))}"
            )
        if entries := uses.get(("variant", number)):
            games = dict.fromkeys(
                MINI_BATTLES.get(entry, f"variant ${entry:02X}")
                for entry in sorted({int(one) for one in entries})
            )
            phrases.append(f"the bandit mini-battles: {', '.join(games)}")
    scenes: dict[str, list[str]] = defaultdict(list)
    for one in uses.get((space, number), ()):
        loader, where = one.split(":")
        scenes[_screen(loader)].append(where)
    phrases.extend(
        f"{screen} (VRAM {', '.join(dict.fromkeys(where))})"
        for screen, where in scenes.items()
    )
    return phrases


def _mode7_phrases(uses: Uses, number: int, size: int) -> list[str]:
    """What the scene programs say of Mode 7 file ``number`` of ``size``
    bytes: the plane each draws (:data:`MODE7_PLANES`) and the characters
    the file fills there, a character every 64 VRAM words."""
    programs = {f"${offset:04X}": offset for offset in SCENES}
    programs.update(
        (label, offset) for offset, loaders in SCENES.items() for label, _ in loaders
    )
    phrases = []
    for one in uses.get(("lz2", number), ()):
        loader, where = one.split(":")
        first = int(where.lstrip("$"), 16) // MODE7_PIXELS
        last = first + size // MODE7_CHARACTER - 1
        phrases.append(f"{MODE7_PLANES[programs[loader]]}: Mode 7 tiles {first}-{last}")
    return list(dict.fromkeys(phrases))


def _screen(loader: str) -> str:
    """The screen a scene's naming in :func:`_uses` is for: a loader's own,
    or, for a file a program names directly (``$offset``), every screen its
    loaders load."""
    screens = {
        f"${offset:04X}": " and ".join(screen for _, screen in loaders)
        for offset, loaders in SCENES.items()
    }
    screens.update(
        (label, screen) for loaders in SCENES.values() for label, screen in loaders
    )
    return screens[loader]


#: The tables that may name a file of each number space, as :class:`Use`.
_TABLES = {
    "lz2": (Use.BG1, Use.WORLD6_BG1, Use.BG3),
    "lz16": (Use.BG2, Use.SPRITES, Use.WORLD_MAP, Use.MINI_BATTLES),
}


def _named_by(uses: Uses, space: str, number: int) -> frozenset[Use]:
    """What names file ``number`` of ``space`` for loading."""
    named = {use for use in _TABLES[space] if (use.value, number) in uses}
    if (space, number) in uses:
        named.add(Use.SCENE)
    return frozenset(named)


#: The most sprite sets a purpose lists; a file more of them name is said
#: as shared, with their count.
LISTED_SETS = 20


def _sets_phrase(rows: list[str]) -> str:
    """The sprite sets naming a file, whichever of a set's six files it is:
    ``sprite sets $04, $0B``, or ``shared by 55 sprite sets`` past
    :data:`LISTED_SETS`."""
    sets = sorted({int(one.split(":")[0]) for one in rows})
    if len(sets) > LISTED_SETS:
        return f"shared by {len(sets)} sprite sets"
    plural = "s" if len(sets) > 1 else ""
    return f"sprite set{plural} {', '.join(f'${one:02X}' for one in sets)}"


def _rows_phrase(noun: str, rows: list[str]) -> str:
    """``noun`` and the rows naming a file, with which of a row's files it
    is: ``BG1 tilesets $00, $08 (file 1)``."""
    by_slot: dict[int, list[int]] = defaultdict(list)
    for one in rows:
        row, slot = (int(part) for part in one.split(":"))
        by_slot[slot].append(row)
    parts = []
    for slot, numbers in sorted(by_slot.items()):
        numbers = sorted(set(numbers))
        if len(numbers) > 6:
            parts.append(f"{len(numbers)} {noun}s (file {slot + 1})")
        else:
            listed = ", ".join(f"${row:02X}" for row in numbers)
            plural = "s" if len(numbers) > 1 else ""
            parts.append(f"{noun}{plural} {listed} (file {slot + 1})")
    return "; ".join(parts)
