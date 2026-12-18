"""A tilemap file drawn as a screen shows it: on the layer that reads it,
over the graphics its screen's load leaves in VRAM.

A :class:`~shiny_egg.tilemap_catalog.Scene` is a load: its
``DATA_scene_gfx_layout`` program writes graphics (and tilemaps) to VRAM, and
its ``DATA_scene_register_layout`` row sets the BG mode and where each layer
reads its tilemap and characters; an HDMA table may set some of them again
part-way down the screen (:attr:`~shiny_egg.tilemap_catalog.Scene.bands`).
:func:`placement` finds the layer whose tilemap address, by the row or a
band, is where the scene writes the file; :func:`render` builds the
scene's VRAM from the project's own files, the file last, and draws it with
:class:`shiny_egg.background.Layer`. VRAM the scene's program does not write
is zero, so a tile number that reaches it draws blank.

A Mode 7 map is drawn alone at its own size on BG1, from the characters its
scene's load unpacks into VRAM's high lane and the scene's Mode 7 colors
(:attr:`~shiny_egg.tilemap_catalog.Scene.colors`), with
:class:`shiny_egg.mode7.Mode7Layer`.

Qt-free; ``docs/editor/tilemaps.md`` is the design.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import PurePosixPath

from shiny_egg import (
    code_tilemaps,
    graphics,
    graphics_catalog,
    palette_map,
    title_tiles,
)
from shiny_egg.asset_loading import Loading, ProgramEntry, loading
from shiny_egg.background import Layer, first_color
from shiny_egg.code_tilemaps import InCode, by_label
from shiny_egg.graphics_catalog import (
    ADDED_RECORDS,
    GraphicsFile,
    file_name,
    table_of,
)
from shiny_egg.graphics_layouts import MODE7, MODE7_PIXELS, mode7_lane
from shiny_egg.graphics_source import VramFiles
from shiny_egg.header import BG2_PALETTE, BG2_TILESET, BG3_PALETTE, BG3_TILESET
from shiny_egg.header import fields as header_fields
from shiny_egg.header_guide import saved_headers
from shiny_egg.level_settings import (
    RECORDS,
    LevelSettingsError,
    every_loaded_graphics,
    every_loaded_tilemaps,
)
from shiny_egg.mode7 import Mode7Layer, write_characters, write_map
from shiny_egg.palette_map import BG_MODE, ROW_BYTES, PaletteTables, row_offset
from shiny_egg.ppu import DEPTHS, character_base, screen
from shiny_egg.project import Project
from shiny_egg.raster import Raster
from shiny_egg.tilemap_catalog import (
    MODE7_MAP,
    MODE7_MAP_SIZE,
    RAW,
    Group,
    Kind,
    LevelTables,
    Scene,
    TilemapFile,
    by_name,
    catalogue_in,
    level_placements,
    level_scene,
    level_tables,
    level_tilemaps,
    program_tilemaps,
    scene_loads,
    tilemap_name,
    with_title_loads,
)
from shiny_egg.tiles import (
    CHARACTER_SIDE,
    H_FLIP,
    PRIORITY,
    TILE_NUMBER,
    V_FLIP,
    VRAM_BYTES,
    character_address,
    palette_row,
)
from shiny_egg.workspace import Reads, saved

#: Mode 7: its one layer's mode, and its bits a pixel.
MODE7_MODE = 7
MODE7_DEPTH = 8
#: The depths :class:`shiny_egg.tiles.Tiles` draws.
DRAWN_DEPTHS = (2, 4)
#: A screen of tilemap words is 32 by 32.
SCREEN = 32
#: The world a level's representative is loaded in.
WORLD = 1
#: The header field that picks the palette a level's BG2 or BG3 file is
#: drawn under.
LEVEL_PALETTES = {Group.LEVEL_BG2: BG2_PALETTE, Group.LEVEL_BG3: BG3_PALETTE}
#: Where in a level's tilemaps setting a level's BG2 or BG3 file is named.
SETTING_INDEX = {Group.LEVEL_BG2: 0, Group.LEVEL_BG3: 1}

#: A level as :func:`scenes` takes the current one: its number, header
#: fields, world, graphics setting and tilemaps setting
#: (:attr:`shiny_egg.level_colors.LevelCurrent.scene_key`).
type LevelKey = tuple[
    int, Sequence[int], int, Sequence[int | None] | None, Sequence[int | None] | None
]


@dataclass(frozen=True)
class Shown:
    """Where a scene puts a file and how its layer reads it."""

    scene: Scene
    layer: int
    mode: int
    #: The tilemap's VRAM byte address.
    address: int
    #: The file's cells drawn, wide by tall (:func:`drawn_size`).
    size: tuple[int, int]
    #: The tile side in pixels, 8 or 16.
    side: int
    characters: int
    depth: int
    #: For a Mode 7 map, how many characters its scene's load unpacks, from
    #: character 0.
    loaded: int = 0

    @property
    def mode7(self) -> bool:
        return self.mode == MODE7_MODE

    @property
    def first(self) -> int:
        return first_color(self.mode, self.layer)

    @property
    def palette_colors(self) -> int:
        return 1 << self.depth


@dataclass(frozen=True)
class NotDrawn:
    """Why a file is not drawn on a scene, as a person reads it."""

    reason: str

    def __str__(self) -> str:
        return self.reason


def register_row(tables: PaletteTables, scene: Scene) -> bytes:
    """``scene``'s ``DATA_scene_register_layout`` row, with what its code
    writes over it (:attr:`Scene.registers`)."""
    start = tables.scene_layouts[scene.row]
    row = bytearray(tables.scene_registers[start : start + ROW_BYTES])
    for register, value in scene.registers:
        row[row_offset(register)] = value
    return bytes(row)


def register_rows(tables: PaletteTables, scene: Scene) -> list[bytes]:
    """``scene``'s register row, then the row as each of its HDMA bands
    (:attr:`Scene.bands`) leaves it, top band first."""
    row = register_row(tables, scene)
    found = [row]
    for band in scene.bands:
        changed = bytearray(row)
        for register, value in band:
            changed[row_offset(register)] = value
        found.append(bytes(changed))
    return found


def addresses(file: TilemapFile, scene: Scene, read: Loading) -> list[int]:
    """The VRAM byte addresses ``scene`` writes ``file`` to, in order."""
    found = []
    if file.id is not None:
        found += [
            address
            for _, address in program_tilemaps(scene, read, frozenset([file.id]))
        ]
    found += [address for name, address in scene.placements if name == file.name]
    return [address * 2 for address in found]


def placement(file: TilemapFile, scene: Scene, known: Sources) -> Shown | NotDrawn:
    """How ``scene`` shows ``file``: the first place it writes the file that
    a layer's tilemap covers, by the register row or one of its HDMA bands
    (:func:`register_rows`), the file drawn from there. Else why it is not
    drawn. A Mode 7 map is shown on BG1 where the scene first writes it, at
    its own size. A tilemap in code is shown on its declared layer where
    the scene's register row puts that layer's tilemap at the declared
    address, as the cells it covers (:attr:`~shiny_egg.code_tilemaps.InCode.box`)."""
    if file.code is not None:
        return _code_placement(file, file.code, scene, known)
    found = addresses(file, scene, known.read)
    if not found:
        raise ValueError(f"{scene.screen} does not load {file.name}")
    if file.kind is Kind.MODE7:
        return Shown(
            scene,
            1,
            MODE7_MODE,
            found[0],
            file_size(file),
            CHARACTER_SIDE,
            0,
            MODE7_DEPTH,
            loaded_characters(scene, known),
        )
    rows = register_rows(known.tables, scene)
    named = dict(scene.layers).get(file.name)
    layers = (1, 2, 3) if named is None else (named,)
    for address in found:
        for row in rows:
            for layer in layers:
                # BG1SC, BG2SC or BG3SC
                base, wide, tall = screen(row[row_offset(0x2106 + layer)])
                if base <= address < base + wide * tall * 2:
                    return _shown(file, scene, row, layer, address, wide, tall)
    where = ", ".join(f"${address // 2:04X}" for address in found)
    return NotDrawn(
        f"no layer of {scene.screen} shows VRAM {where}, where this file is "
        f"loaded, and the editor cannot yet follow what moves a layer there"
    )


def _code_placement(
    file: TilemapFile, code: InCode, scene: Scene, known: Sources
) -> Shown | NotDrawn:
    declared = code.declared
    row = register_row(known.tables, scene)
    base, wide, tall = screen(row[row_offset(0x2106 + declared.layer)])
    if base != declared.tilemap * 2:
        return NotDrawn(
            f"BG{declared.layer} of {scene.screen} reads its tilemap at "
            f"${base // 2:04X}, not ${declared.tilemap:04X}"
        )
    box = code.box
    address = (declared.tilemap + box.top * SCREEN + box.left) * 2
    return _shown(file, scene, row, declared.layer, address, wide, tall)


def _shown(
    file: TilemapFile,
    scene: Scene,
    row: bytes,
    layer: int,
    address: int,
    wide: int,
    tall: int,
) -> Shown | NotDrawn:
    mode = row[BG_MODE] & 7
    depth = DEPTHS[mode][layer - 1]
    if depth not in DRAWN_DEPTHS:
        shown = "not shown" if depth is None else f"{depth} bits a pixel"
        return NotDrawn(
            f"BG{layer} in mode {mode} is {shown}: the editor does not draw it yet"
        )
    nba = row[row_offset(0x210C if layer == 3 else 0x210B)]
    if file.code is not None:
        size, side = file.code.box.size, file.code.declared.side
    else:
        large = bool(row[BG_MODE] >> (3 + layer) & 1)
        size = drawn_size(file.cells, wide, tall)
        side = CHARACTER_SIDE * (2 if large else 1)
    return Shown(
        scene, layer, mode, address, size, side, character_base(nba, layer), depth
    )


def drawn_size(cells: int, wide: int, tall: int) -> tuple[int, int]:
    """The cells of a file of ``cells`` words a ``wide`` by ``tall`` layer
    shows: the whole layer, or as much of it as the file fills, its first
    screen's rows, its first screen, or its first row of screens."""
    if cells >= wide * tall:
        return wide, tall
    screens, rest = divmod(cells, SCREEN * SCREEN)
    if screens == 0:
        return SCREEN, rest // SCREEN
    if rest == 0 and screens == 1:
        return SCREEN, SCREEN
    if rest == 0 and screens * SCREEN == wide:
        return wide, SCREEN
    raise ValueError(
        f"a tilemap of {cells} words on a {wide} by {tall} layer: not a "
        f"screen's rows, a screen or a row of screens"
    )


def file_size(file: TilemapFile) -> tuple[int, int] | None:
    """A file's cells wide by tall as a loader copies it, where that is not
    the layer's (:func:`placement`): a Mode 7 map's, and a tilemap in
    code's, the cells it covers."""
    if file.code is not None:
        return file.code.box.size
    if file.id == MODE7_MAP:
        return MODE7_MAP_SIZE
    if file.id is None:
        return RAW[file.name][1]
    return None


def inferred_size(file: TilemapFile) -> tuple[int, int]:
    """A file's cells from its length alone: 32 wide, as many rows as it
    holds. Only a guess where nothing places it."""
    return SCREEN, file.cells // SCREEN


# -- the scenes a file is shown on --------------------------------------------

#: The files :func:`sources` reads as the workspace has them: the added
#: files' records, the level settings' and the title's tile slots'. A window
#: that keeps :class:`Sources` reads them again when one moves.
STAGED_INPUTS = (ADDED_RECORDS, RECORDS, title_tiles.GRAPHICS)


@dataclass(frozen=True)
class Sources:
    """What drawing a tilemap reads besides the files, read once: the
    tilemap and graphics catalogues, the loaders' tables, the palette tables,
    every saved level's header fields, and the graphics and tilemaps settings
    a load of each level lays over them
    (:func:`shiny_egg.level_settings.every_loaded_graphics`,
    :func:`~shiny_egg.level_settings.every_loaded_tilemaps`), the catalogues'
    added files and the settings as the workspace has them; the title's
    scenes carry what the tile slots load (:attr:`title`). Read again
    (:func:`sources_in`) when the project's source, extraction, features or
    saved levels move, or the staged added files, settings or tile slots
    do."""

    files: tuple[TilemapFile, ...]
    graphics: tuple[GraphicsFile, ...]
    read: Loading
    tables: PaletteTables
    levels: LevelTables
    headers: Mapping[int, tuple[int, ...]]
    settings: Mapping[int, tuple[int | None, ...]]
    tilemaps: Mapping[int, tuple[int | None, ...]]
    #: What the title's scenes in :attr:`files` load for the tile slots and
    #: keep for them (:func:`shiny_egg.title_tiles.loads_in`).
    title: title_tiles.Loads = title_tiles.Loads()


def sources(project: Project) -> Sources:
    """:func:`sources_in` of ``project`` as saved."""
    return sources_in(saved(project))


def sources_in(reads: Reads) -> Sources:
    """The :class:`Sources` of ``reads``' project: the added files and the
    level settings as ``reads`` has them, a staged change included, so they
    agree with the scenes and the files drawn through it; the source, the
    palette tables and the level headers as saved. A records file that
    cannot be read lays no graphics setting over a level: the level pane's
    gather says why (``docs/editor/level-graphics.md``). The title's scenes
    carry the tile slots as ``reads`` has them, under the project's
    features (:func:`shiny_egg.title_tiles.loads_in`)."""
    project = reads.project
    tables = palette_map.read_tables(project.read)
    try:
        settings = every_loaded_graphics(reads)
        tilemaps = every_loaded_tilemaps(reads)
    except LevelSettingsError:
        settings, tilemaps = {}, {}
    files = graphics_catalog.catalogue_in(reads)
    title = title_tiles.loads_in(reads, files)
    return Sources(
        with_title_loads(catalogue_in(reads), title.extra, title.reserved),
        files,
        loading(project),
        tables,
        level_tables(project),
        {
            level: header_fields(header, tables.header_bits)
            for level, header in saved_headers(project).items()
        },
        settings,
        tilemaps,
        title,
    )


def retitled(known: Sources, title: title_tiles.Loads) -> Sources:
    """``known`` with its title scenes loading ``title`` and keeping its
    ranges, for tile slots or features that moved."""
    files = with_title_loads(known.files, title.extra, title.reserved)
    return replace(known, files=files, title=title)


def representative(
    file: TilemapFile, known: Sources, current: LevelKey | None
) -> Scene | None:
    """For a level's BG2 or BG3 file, the saved level that shows it under
    its tilemaps setting with the palette the levels showing it pair it
    with most, the first by number; where no level shows it, a stand-in:
    for a tilemap the project added, the current level (``current``), else
    the first saved level, with the file in place of its layer's
    (:func:`_in_place`); for any other, a level with the file's tileset set
    (:func:`_stand_in`). ``None`` for any other file."""
    palette = LEVEL_PALETTES.get(file.group)
    if palette is None:
        return None
    using = [
        (level, values)
        for level, values in sorted(known.headers.items())
        if file.name
        in dict(level_placements(known.levels, values, known.tilemaps.get(level)))
    ]
    if not using:
        return _in_place(file, known, current) if file.added else _stand_in(file, known)
    common = Counter(values[palette] for _, values in using).most_common(1)[0][0]
    number, values = next(
        (level, values) for level, values in using if values[palette] == common
    )
    return level(
        known,
        values,
        WORLD,
        level_screen(number),
        known.settings.get(number),
        known.tilemaps.get(number),
    )


def _in_place(
    file: TilemapFile, known: Sources, current: LevelKey | None
) -> Scene | None:
    """For a tilemap the project added that no level's setting names:
    the current level (``current``), else the first saved level, that loads
    a tilemap on the file's layer once its setting names the file there,
    with the file in place. ``None`` where no level loads one there."""
    at = SETTING_INDEX[file.group]
    levels = [] if current is None else [current]
    levels += [
        (number, values, WORLD, known.settings.get(number), known.tilemaps.get(number))
        for number, values in sorted(known.headers.items())
    ]
    for number, values, world, loaded, tilemaps in levels:
        setting = list(tilemaps or (None, None))
        setting[at] = file.id
        if file.name in dict(level_placements(known.levels, values, setting)):
            screen = (
                f"{level_screen(number)} with {file.name} as its Layer {at + 2} "
                f"tilemap, which no level's setting names"
            )
            return level(known, values, world, screen, loaded, setting)
    return None


def _stand_in(file: TilemapFile, known: Sources) -> Scene:
    """For a level's file no saved level shows: the first saved level that
    loads a BG2 and BG3 tilemap, its tileset field set to the file's first
    tileset, so its graphics are that tileset's row's."""
    tileset = (
        (BG2_TILESET, file.bg2_tilesets)
        if file.group is Group.LEVEL_BG2
        else (BG3_TILESET, file.bg3_tilesets)
    )
    field, tilesets = tileset
    for number, values in sorted(known.headers.items()):
        if level_placements(known.levels, values):
            changed = list(values)
            changed[field] = tilesets[0]
            noun = "BG2" if field == BG2_TILESET else "BG3"
            screen = (
                f"{level_screen(number)} with {noun} tileset ${tilesets[0]:02X}, "
                f"which no level uses"
            )
            return level(known, changed, WORLD, screen, None)
    raise ValueError("no saved level loads a BG2 tilemap")


def level_screen(level: int) -> str:
    return f"level ${level:02X}"


def level(
    known: Sources,
    values: Sequence[int],
    world: int,
    screen: str,
    graphics: Sequence[int | None] | None,
    tilemaps: Sequence[int | None] | None = None,
) -> Scene:
    """The scene of a level whose header holds ``values``, in ``world``,
    under its graphics setting ``graphics`` and tilemaps setting
    ``tilemaps``."""
    return level_scene(
        known.read,
        known.tables,
        known.levels,
        values,
        world,
        screen,
        graphics=graphics,
        tilemaps=tilemaps,
    )


def scenes(
    file: TilemapFile, known: Sources, shown: LevelKey | None = None
) -> tuple[Scene, ...]:
    """The scenes ``file`` is shown on, the one to draw it on first: the
    current level (``shown``, :attr:`~shiny_egg.level_colors.LevelCurrent.scene_key`)
    where it loads the file under its tilemaps setting, a level's file's
    :func:`representative`, then the screens of :attr:`TilemapFile.scenes`."""
    found = []
    if shown is not None:
        number, values, world, graphics, tilemaps = shown
        if file in level_tilemaps((file,), known.read, known.levels, values, tilemaps):
            found.append(
                level(known, values, world, level_screen(number), graphics, tilemaps)
            )
    picked = representative(file, known, shown)
    if picked is not None and picked.screen not in [one.screen for one in found]:
        found.append(picked)
    return (*found, *file.scenes)


# -- drawing -------------------------------------------------------------------


def _entries(scene: Scene, known: Sources):
    """``scene``'s load, each entry with its one file
    (:func:`~shiny_egg.tilemap_catalog.scene_loads`), ``None`` for a
    tilemap."""
    return [
        (entry, loaded[0])
        for entry, loaded in scene_loads(scene, known.graphics, known.read)
    ]


def loaded_characters(scene: Scene, known: Sources) -> int:
    """How many Mode 7 characters ``scene``'s load unpacks, from character
    0: to the end of the last Mode 7 file it writes."""
    ends = [
        (entry.destination + 2 * file.size) // MODE7_PIXELS
        for entry, file in _entries(scene, known)
        if file is not None and file.layout is MODE7
    ]
    if not ends:
        raise ValueError(f"{scene.screen} unpacks no Mode 7 characters")
    return max(ends)


def offered_characters(shown: Shown, known: Sources) -> frozenset[int] | None:
    """The characters the picker offers on ``shown``'s layer, numbered from
    its character base in its depth: on a resident scene's layer of words
    (:attr:`~shiny_egg.tilemap_catalog.Scene.resident`), those with at least
    one byte a graphics file of the load writes
    (:meth:`~shiny_egg.graphics_source.VramFiles.of_scene`) or the scene
    keeps for a later one (:attr:`~shiny_egg.tilemap_catalog.Scene.reserved`)
    and none a tilemap it writes, its program's or a placement, covers;
    ``None``, every character a word can name, anywhere else and on a Mode 7
    map. An address wraps at VRAM's end, as :class:`~shiny_egg.tiles.Tiles`
    reads it."""
    scene = shown.scene
    if not scene.resident or shown.mode7:
        return None
    files = VramFiles.of_scene(known.graphics, known.read, scene)
    named = by_name(known.files)
    numbered = {file.id: file for file in known.files if file.id is not None}
    covered = bytearray(VRAM_BYTES)
    kept = bytearray(VRAM_BYTES)
    for word, length in scene.reserved:
        for at in range(word * 2, word * 2 + length):
            kept[at % VRAM_BYTES] = 1

    def mark(address: int, file: TilemapFile) -> None:
        _place(covered, address * 2, file, lambda _: b"\x01" * file.size)

    for number, address in program_tilemaps(scene, known.read, frozenset(numbered)):
        mark(address, numbered[number])
    for name, address in scene.placements:
        mark(address, named[name])
    span = shown.depth * 8
    found = set()
    for number in range(TILE_NUMBER + 1):
        start = character_address(shown.characters, number, shown.depth)
        held = [(start + n) % VRAM_BYTES for n in range(span)]
        if any(kept[at] or files.file_at(at) for at in held) and not any(
            covered[at] for at in held
        ):
            found.add(number)
    return frozenset(found)


def vram(reads: Reads, known: Sources, file: TilemapFile, shown: Shown) -> bytes:
    """VRAM as ``shown``'s scene leaves it, as far as its load is read here:
    every file its load writes (:func:`~shiny_egg.tilemap_catalog.scene_loads`),
    then the tilemaps it places, then
    ``file`` where it is shown, graphics and tilemaps alike as ``reads``
    has them -- a workspace or its view for the edits staged, as Save would
    leave them; :func:`~shiny_egg.workspace.saved` for the disk. A Mode 7
    character set is unpacked into the high lane, the rows its unpack ORs in
    with it (:func:`~shiny_egg.graphics_layouts.mode7_lane`), and a Mode 7
    map copied into the low lane a row of the plane at a time
    (:func:`~shiny_egg.mode7.write_map`). Everything else is zero."""
    tilemap = reads.read_file
    scene = shown.scene
    named = by_name(known.files)
    image = bytearray(VRAM_BYTES)
    for entry, graphic in _entries(scene, known):
        if graphic is None:
            _place(image, entry.destination * 2, _tilemap(scene, entry, named), tilemap)
        elif graphic.layout is MODE7:
            lane = mode7_lane(graphics.raw(reads, graphic), graphic.rows)
            write_characters(image, entry.destination, lane)
        elif entry.lz16:
            write_wrapped(
                image, entry.destination * 2, graphics.raw(reads, graphic)[: entry.size]
            )
        else:
            write_wrapped(image, entry.destination * 2, graphics.raw(reads, graphic))
    for name, address in scene.placements:
        _place(image, address * 2, named[name], tilemap)
    if file.code is not None:
        _write_code(image, file.code, reads)
    else:
        _place(image, shown.address, file, tilemap)
    return bytes(image)


def _write_code(image: bytearray, code: InCode, reads: Reads) -> None:
    """``code``'s tile words, as ``reads`` gives its document, where its
    records write them."""
    tilemap = by_label(code_tilemaps.read(code.declared, reads))[code.entry.label]
    for record in tilemap.records:
        for address, word in zip(record.addresses, record.words, strict=True):
            image[address * 2 : address * 2 + 2] = word.to_bytes(2, "little")


def code_data(reads: Reads, file: TilemapFile) -> bytes:
    """A tilemap in code's words as ``reads`` gives its document, laid as
    :func:`cell_index` reads a tilemap of its box's size
    (:func:`~shiny_egg.code_tilemaps.laid`)."""
    code = file.code
    tilemap = by_label(code_tilemaps.read(code.declared, reads))[code.entry.label]
    return code_tilemaps.laid(code.declared, tilemap)


def tilemap_data(reads: Reads, file: TilemapFile) -> bytes:
    """``file``'s bytes as ``reads`` gives them: a tilemap in code's as
    :func:`code_data` lays them."""
    if file.code is not None:
        return code_data(reads, file)
    return reads.read_file(file.relative)


def code_files(known: Sources, reads: Reads) -> tuple[TilemapFile, ...]:
    """The tilemaps in code (:data:`~shiny_egg.code_tilemaps.DECLARED`) as
    list rows, after the files: each on the scenes that ``known`` places
    files on and that show it (:attr:`Scene.shows`), its cells and length as
    ``reads`` gives its document."""
    found = []
    every = tuple(dict.fromkeys(scene for one in known.files for scene in one.scenes))
    for declared in code_tilemaps.DECLARED:
        group = Group(declared.group)
        for tilemap in code_tilemaps.read(declared, reads):
            entry = tilemap.entry
            shown_on = tuple(scene for scene in every if entry.label in scene.shows)
            code = InCode(declared, entry, code_tilemaps.box(declared, tilemap))
            found.append(
                TilemapFile(
                    PurePosixPath(code.key.as_posix()),
                    entry.name,
                    None,
                    Kind.SCREEN,
                    len(tilemap.words) * 2,
                    group,
                    entry.purpose,
                    scenes=shown_on,
                    code=code,
                )
            )
    return tuple(found)


def _tilemap(
    scene: Scene, entry: ProgramEntry, named: Mapping[str, TilemapFile]
) -> TilemapFile:
    """The tilemap of a program entry no listed graphics file has
    (:func:`_entries`): refused by name where no listed tilemap has it
    either, as where the catalogues were read otherwise than the scene."""
    number = scene.byte(entry.number)
    name = tilemap_name(number)
    if entry.lz16 or name not in named:
        raise ValueError(
            f"{scene.screen} loads {file_name(table_of(entry.lz16), number)}, "
            f"which is neither a graphics file nor a tilemap of the project"
        )
    return named[name]


def _place(image: bytearray, address: int, file: TilemapFile, tilemap) -> None:
    """``file``, as ``tilemap`` reads it, into ``image`` from byte
    ``address``: a Mode 7 map a row of the plane at a time, any other
    whole."""
    data = tilemap(file.relative)
    if file.kind is Kind.MODE7:
        write_map(image, address, data, file_size(file)[0])
    else:
        write_wrapped(image, address, data)


def write_wrapped(image: bytearray, address: int, data: bytes) -> None:
    """``data`` into ``image`` from ``address``, wrapping at its end as VRAM
    addresses do."""
    for start in range(0, len(data), VRAM_BYTES):
        chunk = data[start : start + VRAM_BYTES]
        at = (address + start) % VRAM_BYTES
        head = chunk[: VRAM_BYTES - at]
        image[at : at + len(head)] = head
        image[: len(chunk) - len(head)] = chunk[len(head) :]


def tilemap_layer(
    reads: Reads, known: Sources, file: TilemapFile, shown: Shown, cgram: bytes
) -> Layer | Mode7Layer:
    """``shown``'s layer over the VRAM its scene leaves with ``file`` in
    it, as ``reads`` has the files (:func:`vram`), colored from ``cgram``,
    the 512 bytes of CGRAM."""
    return shown_layer(vram(reads, known, file, shown), cgram, shown)


def shown_layer(image: bytes, cgram: bytes, shown: Shown) -> Layer | Mode7Layer:
    """``shown``'s layer over the VRAM ``image``, colored from ``cgram``."""
    if shown.mode7:
        return Mode7Layer(image, cgram, shown.address, shown.size)
    return Layer(
        image,
        cgram,
        shown.address,
        shown.size,
        shown.side,
        shown.characters,
        shown.depth,
        shown.first,
    )


def render(
    reads: Reads, known: Sources, file: TilemapFile, shown: Shown, cgram: bytes
) -> Raster:
    """``file`` as ``shown``'s layer draws it under ``cgram``, the 512
    bytes of CGRAM, every word whatever its priority: 16 by 16 tiles as
    four characters, flips applied, color 0 of every palette transparent."""
    return tilemap_layer(reads, known, file, shown, cgram).render()


# -- a cell ----------------------------------------------------------------------


def cell_index(size: tuple[int, int], column: int, row: int) -> int:
    """The cell at ``column``, ``row`` of a tilemap ``size`` cells wide and
    tall, as an index into its file: a 32 by 32 screen after another, left
    to right then down."""
    wide, tall = size
    if not (0 <= column < wide and 0 <= row < tall):
        raise ValueError(f"no cell {column}, {row} in a {wide} by {tall} tilemap")
    across = max(wide // SCREEN, 1)
    screen_number = row // SCREEN * across + column // SCREEN
    return screen_number * SCREEN * SCREEN + row % SCREEN * SCREEN + column % SCREEN


def describe(
    file: TilemapFile, data: bytes, size: tuple[int, int], column: int, row: int
) -> str:
    """The cell at ``column``, ``row`` of ``data``, ``file``'s bytes, as the
    line under a preview says it: a word's tile number, palette, priority
    and flips, or a Mode 7 cell's character."""
    if file.kind is Kind.MODE7:
        wide, tall = size
        if not (0 <= column < wide and 0 <= row < tall):
            raise ValueError(f"no cell {column}, {row} in a {wide} by {tall} map")
        return f"cell {column}, {row}: tile ${data[row * wide + column]:02X}"
    at = cell_index(size, column, row) * 2
    word = data[at] | data[at + 1] << 8
    parts = [
        f"cell {column}, {row}: tile ${word & TILE_NUMBER:03X}",
        f"palette {palette_row(word)}",
    ]
    if word & PRIORITY:
        parts.append("priority")
    flips = [name for bit, name in ((H_FLIP, "across"), (V_FLIP, "down")) if word & bit]
    if flips:
        parts.append("flipped " + " and ".join(flips))
    return ", ".join(parts)


def describe_tile(number: int, mode7: bool, file: str | None) -> str:
    """Character ``number`` of a picker as the line says it: its tile
    number, two digits on a Mode 7 map and three on a layer of words as
    :func:`describe` spells them, and the graphics file ``file`` that holds
    it, where one does."""
    text = f"tile ${number:02X}" if mode7 else f"tile ${number:03X}"
    return text if file is None else f"{text}, {file}"
