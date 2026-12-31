"""Import Image as a level gives it and takes it: the colors the layer
draws with, the verdict on every limit before anything is staged, and the
files and settings staged as one step.

- :func:`converted` runs the engine (:func:`shiny_egg.image_import.convert`),
  here or wherever the :data:`~shiny_egg.image_import.Engine` it is given
  runs it, with the level's colors for the palette values the layer owns,
  as the level's header loads them from the palette blob the workspace has
  (a staged color edit counts), and draws the layer and the backdrop under
  it.
- :func:`plan` runs the engine as :func:`converted` does, or takes its run,
  and rules on each :class:`Limit`: the level's mode, the two features, the
  characters, where the colors go, the added files' numbers and rows, and
  the streams' room, priced without saving; and says what the level does
  to the layer as it runs (:attr:`Plan.warnings`). A palette made from the
  picture goes to the palette entry :func:`destination` finds, or over the
  level's own where the person asks for it.
- :func:`apply` stages a :class:`Plan` that passes as one step of the
  project's history: the added files (the graphics files and a tilemap),
  the level's graphics and tilemaps settings naming them, a made
  palette's colors, and the level's header selecting them and, with Layer
  3's characters (:data:`WITH_LAYER3`), turning Layer 3 off, or for Layer
  3, setting a BG3 tileset that draws it plainly.

What a layer is to a level (its slots, its palette values, its header
fields) is a :class:`Home`, so Layer 3 is another value.
``docs/editor/image-import.md`` is the design. Qt-free.
"""

from __future__ import annotations

import math
import struct
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from shiny_egg import graphics, palette_map, palettes, tilemap_added
from shiny_egg.added_files import declared_in
from shiny_egg.asset_loading import loading
from shiny_egg.graphics_added import changers_naming, naming, replacing, sprites_naming
from shiny_egg.graphics_catalog import GraphicsFile, added_file, table_of
from shiny_egg.graphics_png import Color, GraphicsError
from shiny_egg.header import (
    ANIMATION_PALETTE,
    BG1_TILESET,
    BG2_PALETTE,
    BG2_TILESET,
    BG3_PALETTE,
    BG3_TILESET,
    MODE_FIELD,
    SCROLL_RATE,
    packed,
)
from shiny_egg.header import fields as header_fields
from shiny_egg.header_catalog import field as header_field
from shiny_egg.image_import import (
    CELL,
    LAYER2,
    LAYER2_LAYER3,
    LAYER3,
    Engine,
    LayerSpec,
    Picture,
    Result,
    Row,
    Settings,
    convert,
    convert_drawn,
)
from shiny_egg.image_import_converter import Sizer, compressed_sizes
from shiny_egg.level import CHARACTER_BASE
from shiny_egg.level_colors import LevelCurrent
from shiny_egg.level_graphics import SLOTS, animated, hooked, slot_entry
from shiny_egg.level_settings import (
    RECORDS,
    feature_on,
    level_graphics,
    level_tilemaps,
    with_graphics,
    with_tilemaps,
)
from shiny_egg.levels import level_ids, object_file, read_objects, read_sprites
from shiny_egg.objects import HEADER_LENGTH
from shiny_egg.palette_map import PaletteTables, scene_layers
from shiny_egg.parallax import rates
from shiny_egg.project_history import content, put_content, record_files
from shiny_egg.raster import rgb
from shiny_egg.sprites import parse as parse_sprites
from shiny_egg.tilemap_catalog import WAVY, LevelTables, added_tilemap, level_tables
from shiny_egg.tilemap_rows import YOSHI, cgram
from shiny_egg.tiles import VRAM_BYTES
from shiny_egg.workspace import Reads, Workspace
from yi_tools.added_graphics import (
    LZ2,
    LZ16,
    TILEMAP,
    AddedFile,
    AddedKind,
    in_file,
    in_run,
    rows_refusal,
)
from yi_tools.advanced_level_settings import GRAPHICS_SLOTS, TILEMAP_LAYERS
from yi_tools.features import (
    ADVANCED_LEVEL_SETTINGS,
    EXPANDABLE_GRAPHICS,
    checked,
)

#: The undo step an import is recorded as.
LABEL = "Import Image"
#: Where Expandable graphics and Advanced level settings are switched on.
FEATURES_MENU = "Project > Features"
#: The most levels a line names before it counts the rest.
NAMED_LEVELS = 8


@dataclass(frozen=True)
class Home:
    """Where a layer lives in a level: for each of the layer's files
    (:attr:`LayerSpec.sheets`, in order) the kind of added file it is and
    the graphics setting's slot naming it, the tilemaps setting's place of
    its tilemap, the palette values it owns, the header field selecting
    their colors, the catalog's family of the entries that field selects,
    an entry a value (:func:`shiny_egg.palettes.catalogue`), the VRAM
    byte its tile number 0 is at, and which BG it is, 2 or 3."""

    spec: LayerSpec
    kinds: tuple[AddedKind, ...]
    slots: tuple[int, ...]
    tilemap: int
    palettes: tuple[int, ...]
    palette_field: int
    family: str
    base: int
    layer: int


#: The VRAM byte BG3's tile number 0 is at: BG34NBA's word ``$2000``.
BG3_CHARACTER_BASE = 0x4000
#: Each layer the import fills, by its spec. Layer 2: its two LZ16 slots,
#: BG2's in ``CODE_load_level_gfx``'s order, and palettes 6 and 7, which
#: BG2Palette fills; with Layer 3's characters, Layer 3's two LZ2 slots
#: after them (``docs/yi/layer-characters.md``). BG2 reads BG1's character
#: base. Layer 3: its two LZ2 slots, palettes 0 to 3, which BG3Palette
#: fills.
_LAYER2_HOME = Home(
    LAYER2,
    (LZ16, LZ16),
    (3, 4),
    0,
    (6, 7),
    BG2_PALETTE,
    palettes.BG2_FAMILY,
    CHARACTER_BASE,
    2,
)
_LAYER3_HOME = Home(
    LAYER3,
    (LZ2, LZ2),
    (5, 6),
    1,
    (0, 1, 2, 3),
    BG3_PALETTE,
    palettes.BG3_FAMILY,
    BG3_CHARACTER_BASE,
    3,
)
HOMES = {
    LAYER2: _LAYER2_HOME,
    LAYER2_LAYER3: replace(
        _LAYER2_HOME,
        spec=LAYER2_LAYER3,
        kinds=(*_LAYER2_HOME.kinds, *_LAYER3_HOME.kinds),
        slots=(*_LAYER2_HOME.slots, *_LAYER3_HOME.slots),
    ),
    LAYER3: _LAYER3_HOME,
}
#: The layers the dialog offers, and each one's spec with Layer 3's
#: characters, which turns Layer 3 off for the level.
LAYERS = (LAYER2, LAYER3)
WITH_LAYER3 = {LAYER2: LAYER2_LAYER3}


@dataclass(frozen=True)
class Limit:
    """One thing the import needs, passed or not, in the words the dialog
    shows, and where a failed one is put right: the menu, ``None`` for
    none."""

    name: str
    passed: bool
    text: str
    fix: str | None = None


@dataclass(frozen=True)
class Destination:
    """Where a made palette's colors are written: the header value whose
    palette entry takes them, the header's new value (``None`` where it
    stays), and who else reads that entry: the other levels whose header
    selects it and the catalog's other entries that read its colors."""

    value: int
    header: int | None
    levels: tuple[int, ...] = ()
    shares: tuple[str, ...] = ()


@dataclass(frozen=True)
class Plan:
    """What importing a picture into a level's layer makes and needs, all
    worked out before anything is staged: the engine's result (its layer's
    spec, and the rows it matched), every limit, the warnings, and what
    :func:`apply` stages: the added files (each sheet's, then the tilemap),
    their raw bytes, the ones the level's earlier import made that they
    replace, a made palette's colors as edits of the palette blob (``{offset: word}``,
    :func:`shiny_egg.palettes.stage`), the level's header fields it sets
    (``{field: value}``: the palette field for a made palette, the BG3
    tileset to turn Layer 3 off or to draw it plainly), the graphics
    setting's slots it sets back to the header's file, and the added files
    it takes away (:func:`released`). With a limit failed, there are no files and no
    colors."""

    level: int
    result: Result
    limits: tuple[Limit, ...]
    warnings: tuple[str, ...]
    files: tuple[AddedFile, ...] = ()
    raws: Mapping[AddedFile, bytes] = field(default_factory=dict)
    replaced: tuple[AddedFile, ...] = ()
    colors: Mapping[int, int] = field(default_factory=dict)
    header: Mapping[int, int] = field(default_factory=dict)
    unset: tuple[int, ...] = ()
    released: tuple[AddedFile, ...] = ()

    @property
    def passed(self) -> bool:
        return all(limit.passed for limit in self.limits)


# -- the colors -------------------------------------------------------------------


@dataclass(frozen=True)
class Converted:
    """The engine's run of a picture against a level, the layer it draws,
    and the backdrop it is drawn over: CGRAM's color 0 as the level loads
    it, which shows where no layer draws."""

    result: Result
    drawn: Picture
    backdrop: Color


def converted(
    reads: Reads,
    level: LevelCurrent,
    spec: LayerSpec,
    picture: Picture,
    settings: Settings,
    engine: Engine = convert_drawn,
) -> Converted:
    """``picture`` run through ``engine`` as ``settings`` say with
    ``level``'s colors, clear of the tiles its animation writes
    (:func:`reserved`), and drawn."""
    loaded = _loaded(reads, palette_map.read_tables(reads.read_file), level)
    result, drawn = engine(
        picture, spec, _rows(loaded, spec), settings, reserved(level.fields, spec)
    )
    return Converted(result, drawn, rgb(struct.unpack_from("<H", loaded)[0]))


def _convert(
    loaded: bytes,
    level: LevelCurrent,
    spec: LayerSpec,
    picture: Picture,
    settings: Settings,
) -> Result:
    """The engine's run of ``picture`` into ``level``'s layer of ``spec``
    with ``loaded``'s colors (:func:`_rows`), clear of the tiles its
    animation writes (:func:`reserved`)."""
    return convert(
        picture, spec, _rows(loaded, spec), settings, reserved(level.fields, spec)
    )


def _rows(loaded: bytes, spec: LayerSpec) -> tuple[Row, ...]:
    """The rows of each palette value ``spec``'s layer owns, their colors
    as ``loaded``, the level's CGRAM (:func:`_loaded`), has them."""
    stride = spec.row_length
    return tuple(
        Row(
            value,
            tuple(
                rgb(word)
                for word in struct.unpack_from(
                    f"<{stride}H", loaded, 2 * value * stride
                )
            ),
        )
        for value in HOMES[spec].palettes
    )


def _loaded(reads: Reads, tables: PaletteTables, level: LevelCurrent) -> bytes:
    """CGRAM as a load of ``level`` (its header's fields as its document
    holds them) fills it from the palette blob ``reads`` has
    (:func:`shiny_egg.palette_map.modelled`)."""
    blob = palettes.read_blob(reads.read_file)
    return cgram(palette_map.modelled(level.fields, level.world, YOSHI, tables), blob)


# -- the verdict ------------------------------------------------------------------


#: What turning Layer 3 off loses.
LAYER3_HIDDEN = "Layer 3's picture is no longer drawn in this level"
#: What every Layer 3 picture meets as the level runs
#: (``docs/yi/layer-characters.md``).
LAYER3_MESSAGE_BOX = (
    "A message box writes over rows of Layer 3 while it is open, and puts them back"
)

#: The sprites whose boss fight loads its own graphics over Layer 3 while
#: the level is shown (``docs/yi/layer-characters.md``): Hookbill
#: (``CODE_hookbill_init_graphics``, ``CODE_0181FB``), Salvo
#: (``CODE_06833D``, ``CODE_068362``) and Baby Bowser, whom the Kamek of
#: his room (``YI_NorSpr08E_BowserRoomKamek_Init``) spawns.
HOOKBILL, SALVO, BIGGER_BOO, NAVAL_PIRANHA = 0x0AE, 0x02D, 0x016, 0x171
BOWSER_ROOM_KAMEK, BABY_BOWSER = 0x08E, 0x134
#: Each boss's sprites, with what its fight loads over Layer 2 with Layer
#: 3's characters and over a Layer 3 picture.
BOSS_WARNINGS = (
    (
        frozenset({HOOKBILL}),
        "Hookbill's fight loads his graphics over the cells taken from Layer 3",
        "Hookbill's fight loads his graphics and Kamek's message board over Layer 3",
    ),
    (
        frozenset({SALVO}),
        "Salvo's fight loads its graphics over the cells taken from Layer 3",
        "Salvo's fight loads its graphics and tilemap over Layer 3",
    ),
    (
        frozenset({BOWSER_ROOM_KAMEK, BABY_BOWSER}),
        "Baby Bowser's fight loads his graphics over the cells taken from Layer 3",
        "Baby Bowser's fight loads Kamek's message board and his graphics over Layer 3",
    ),
)

#: Kamek before a boss fight (``YI_NorSpr048_CutsceneKamek_Init``).
KAMEK = 0x048
#: The bosses that spawn :data:`KAMEK`, with bit 4 of the X they give him
#: (a placed Kamek's is his column's lowest bit). Naval Piranha's Kamek comes
#: from the Piranha Plant its init spawns.
KAMEK_SPAWNERS = {
    SALVO: 1,
    HOOKBILL: 1,
    BIGGER_BOO: 0,
    NAVAL_PIRANHA: 1,
    BOWSER_ROOM_KAMEK: 1,
    BABY_BOWSER: 1,
}
#: Where Kamek's spell (``CODE_0CDF4B``) writes the giant boss's tilemap,
#: by 2 x (world - 1) + that bit: ``DATA_0CDAB2``'s VRAM words, LZ2 ``$D8``
#: to :data:`KAMEK_BG2` and ``$FA`` to :data:`KAMEK_BG3` (``DATA_0CDA9A``).
KAMEK_BG2, KAMEK_BG3 = 0x3E00, 0x3600
KAMEK_SPELL = (
    KAMEK_BG2,
    KAMEK_BG2,
    KAMEK_BG2,
    KAMEK_BG2,
    KAMEK_BG3,
    KAMEK_BG3,
    KAMEK_BG2,
    KAMEK_BG3,
    KAMEK_BG2,
    KAMEK_BG3,
    KAMEK_BG3,
    KAMEK_BG3,
)
#: What the spell draws over: BG2's tilemap rows 48-63, BG3's rows 16-31.
KAMEK_LAYER2 = "Kamek's spell draws the giant boss over the bottom quarter of Layer 2"
KAMEK_LAYER3 = "Kamek's spell draws the giant boss over the lower half of Layer 3"


def plan(
    reads: Reads,
    level: LevelCurrent,
    spec: LayerSpec,
    picture: Picture,
    settings: Settings,
    result: Result | None = None,
    *,
    new_files: bool = False,
    own_palette: bool = False,
    sizer: Sizer = compressed_sizes,
) -> Plan:
    """``picture`` imported into ``level``'s layer of ``spec`` as
    ``settings`` say, ruled on against ``reads``' project; ``result`` is
    the engine's run of them where it was made already (:attr:`Converted.result`),
    else it is run as :func:`converted` runs it. With ``new_files`` every
    file of the import is a new one, and the files an earlier import for the
    level made stay as they are (:func:`_files`). With ``own_palette`` a
    made palette is written over the level's own entry
    (:func:`destination`). ``sizer`` compresses the
    import's own files to price the room. A records file that cannot be
    read is a :class:`~shiny_egg.level_settings.LevelSettingsError`."""
    home = HOMES[spec]
    tables = palette_map.read_tables(reads.read_file)
    if result is None:
        result = _convert(_loaded(reads, tables, level), level, spec, picture, settings)
    project = reads.project
    going = (
        destination(reads, tables, level, home, own_palette)
        if settings.make_palette
        else None
    )
    limits = [
        _mode(level.fields, tables, home),
        _feature(
            EXPANDABLE_GRAPHICS.id in project.feature_state, EXPANDABLE_GRAPHICS.name
        ),
        _feature(feature_on(reads), ADVANCED_LEVEL_SETTINGS.name),
        characters(result),
        _colors(going, home),
    ]
    header: dict[int, int] = {}
    if going is not None and going.header is not None:
        header[home.palette_field] = going.header
    warnings: tuple[str, ...] = ()
    if spec in WITH_LAYER3.values():
        limits.append(_slots_free(reads, level.level, HOMES[LAYER3]))
        limit, off = _layer3(level_tables(project), level.fields)
        limits.append(limit)
        if off is not None:
            header[BG3_TILESET] = off
            warnings += (LAYER3_HIDDEN,)
    elif spec is LAYER3:
        limits.append(_slots_free(reads, level.level, HOMES[LAYER2_LAYER3]))
        limit, plain = _bg3_tileset(level_tables(project), level.fields)
        limits.append(limit)
        if plain is not None:
            header[BG3_TILESET] = plain
        warnings += (*_screens(level.fields, tables), LAYER3_MESSAGE_BOX)
    warnings += bosses(read_sprites(reads.read_file, level.level), level.world, spec)
    fields = list(level.fields)
    for at, value in header.items():
        fields[at] = value
    warnings = (
        _warnings(reads, tables, fields, home, result if going is not None else None)
        + warnings
    )
    if going is not None and (going.levels or going.shares):
        warnings += (_shared(going, home, own_palette),)
    base = Plan(level.level, result, (), warnings)
    unset, released_files = released(reads, level.level, home)
    if new_files:
        released_files = ()
    files, replaced, refused = _files(
        reads, level.level, home, released_files, new_files
    )
    if refused:
        limits += [Limit("Files", False, refused), _unmeasured("the files")]
        return replace(base, limits=tuple(limits))
    limits.append(Limit("Files", True, _counted(len(files), len(replaced))))
    if not result.fits:
        limits.append(_unmeasured("the cells"))
        return replace(base, limits=tuple(limits))
    raws = dict(zip(files, (*result.sheets, result.tilemap), strict=True))
    limits.append(_room(reads, files, raws, released_files, sizer))
    return replace(
        base,
        limits=tuple(limits),
        files=files,
        raws=raws,
        replaced=replaced,
        colors={}
        if going is None
        else _edits(reads, tables, level, home, going.value, fields, result),
        header=header,
        unset=unset,
        released=released_files,
    )


def reserved(fields: Sequence[int], spec: LayerSpec) -> frozenset[int]:
    """The tile numbers of ``spec``'s layer that the tile animation of a
    level whose header holds ``fields`` writes as the level runs
    (:func:`shiny_egg.level_graphics.animated`), which the import never
    lays a character at nor reads."""
    base = HOMES[spec].base
    size = spec.layout.tile_bytes
    runs = animated(fields)
    found = set()
    for first, count in spec.sheets:
        for tile in range(first, first + count):
            start = (base + tile * size) % VRAM_BYTES // 2
            end = start + size // 2
            if any(run.start < end and start < run.end for run in runs):
                found.add(tile)
    return frozenset(found)


def _layer3(tables: LevelTables, fields: Sequence[int]) -> tuple[Limit, int | None]:
    """Whether a level of header ``fields`` draws Layer 3, and the BG3
    tileset that turns it off where it does: the lowest whose row takes BG3
    off the screens (:meth:`~shiny_egg.tilemap_catalog.LevelTables.bg3_off`),
    ``None`` where the level's own already does."""
    tileset = fields[BG3_TILESET]
    if tables.bg3_off(tileset):
        return Limit(
            "Layer 3", True, f"Layer 3 is already off (BG3 tileset ${tileset:02X})"
        ), None
    off = next(one for one in range(len(tables.bg3)) if tables.bg3_off(one))
    return Limit(
        "Layer 3", True, f"turned off for this level (BG3 tileset ${off:02X})"
    ), off


def _slots_free(reads: Reads, level: int, other: Home) -> Limit:
    """Whether Layer 3's two slots are free of the files the level's
    import into ``other``'s layer made: Layer 2's with Layer 3's
    characters, or Layer 3's; one import holds them at a time."""
    graphics_setting = level_graphics(reads, level)
    held = _described(reads, level, other)
    taken = graphics_setting is not None and any(
        (LZ2, graphics_setting[slot]) in held for slot in HOMES[LAYER3].slots
    )
    if not taken:
        return Limit(
            "Layer 3's slots",
            True,
            f"no {other.spec.name} picture of this level holds them",
        )
    if other.layer == 3:
        return Limit(
            "Layer 3's slots",
            False,
            "they hold this level's Layer 3 picture: import Layer 2 without "
            "Use Layer 3's cells, or set the slots back in Level > Level "
            "Graphics",
        )
    return Limit(
        "Layer 3's slots",
        False,
        "they hold this level's Layer 2 picture, imported with Use Layer 3's "
        "cells: import Layer 2 again without it first",
    )


def _bg3_tileset(
    tables: LevelTables, fields: Sequence[int]
) -> tuple[Limit, int | None]:
    """The BG3 tileset a Layer 3 picture is drawn under, said with how it
    scrolls, and the header's new value: the level's own where it is plain
    (:meth:`~shiny_egg.tilemap_catalog.LevelTables.bg3_behavior`), else the
    plainest, ``None`` where it stays."""
    tileset = fields[BG3_TILESET]
    behavior = tables.bg3_behavior(tileset)
    chosen = tileset if behavior is None else tables.bg3_plainest()
    scroll = rates(
        tables.scroll_rates, fields[SCROLL_RATE], fields[BG1_TILESET], chosen
    )
    scrolls = _scrolls(scroll.bg3_x, scroll.bg3_y)
    if behavior is None:
        return Limit("Layer 3", True, f"BG3 tileset ${tileset:02X}, {scrolls}"), None
    return Limit(
        "Layer 3",
        True,
        f"BG3 tileset ${chosen:02X}, {scrolls}; the level's ${tileset:02X} {behavior}",
    ), chosen


def _scrolls(across: int, down: int) -> str:
    """How BG3 follows the camera at these scroll rates
    (:class:`~shiny_egg.parallax.Rates`), as a clause."""
    x, y = _speed(across), _speed(down)
    if x == y:
        return "stays still" if across == 0 else f"scrolls {x}"
    return f"scrolls across {x} and down {y}"


#: A scroll rate's words, by its 8.8 value.
_SPEEDS = {
    0x0000: "not at all",
    0x0100: "with the camera",
    0x0080: "at half the camera's speed",
    0x0040: "at a quarter of the camera's speed",
    0x0020: "at an eighth of the camera's speed",
}


def _speed(rate: int) -> str:
    # A Y rate with its top bit set puts the layer on the camera
    # (FXCODE_0993B3).
    if rate & 0x8000:
        return _SPEEDS[0x0100]
    return _SPEEDS.get(rate, f"at {rate / 0x100:.2g} times the camera's speed")


#: CGADSUB's bits for BG1 to BG4 and the sprites: those of the layers color
#: math mixes the subscreen into; the backdrop's is past them.
LAYERS_MATH = 0x1F


def _screens(fields: Sequence[int], tables: PaletteTables) -> tuple[str, ...]:
    """What the level mode's screens do to a Layer 3 picture: drawn on the
    subscreen alone it shows through color math, behind the other layers;
    on the main screen color math may mix the subscreen into it."""
    mode = fields[MODE_FIELD]
    layers = scene_layers(fields, tables)
    if not layers.on_main(3):
        if layers.math & LAYERS_MATH:
            return (
                f"Level mode ${mode:02X} draws Layer 3 behind the other layers, "
                f"mixed into their colors by color math",
            )
        return (
            f"Level mode ${mode:02X} draws Layer 3 behind the other layers: "
            f"the picture shows only where none of them draws",
        )
    if layers.mixed(3):
        return (
            f"Level mode ${mode:02X} mixes the layers behind Layer 3 into the "
            f"picture's colors by color math",
        )
    return ()


def bosses(sprites: bytes, world: int, spec: LayerSpec) -> tuple[str, ...]:
    """What the boss fights of a level whose sprite file is ``sprites``,
    played in ``world`` (1 to 6), load over the layer of ``spec``:
    :data:`BOSS_WARNINGS` by the sprites it holds, and where Kamek's spell
    draws the giant boss (:data:`KAMEK_SPELL`), for each Kamek placed or
    spawned (:data:`KAMEK_SPAWNERS`)."""
    if not 1 <= world <= len(KAMEK_SPELL) // 2:
        raise ValueError(f"there is no world {world}")
    placed = parse_sprites(sprites).sprites
    held = {one.id for one in placed}
    found: list[str] = []
    if spec is not LAYER2:
        found += [
            both if spec is LAYER2_LAYER3 else layer3
            for ids, both, layer3 in BOSS_WARNINGS
            if ids & held
        ]
    bits = {one.x & 1 for one in placed if one.id == KAMEK}
    bits |= {bit for one, bit in KAMEK_SPAWNERS.items() if one in held}
    drawn = {KAMEK_SPELL[2 * (world - 1) + bit] for bit in bits}
    if KAMEK_BG2 in drawn and spec is not LAYER3:
        found.append(KAMEK_LAYER2)
    if KAMEK_BG3 in drawn and spec is LAYER3:
        found.append(KAMEK_LAYER3)
    return tuple(found)


def characters(result: Result) -> Limit:
    """Whether ``result``'s distinct cells fit the layer's characters, at
    what Detail, and how far the colors drawn are from the picture's
    (:func:`colors_off`)."""
    report = result.report
    if report.fits:
        text = (
            f"{report.distinct} different tiles use {report.characters} cells "
            f"of {report.available}, detail {report.detail}"
        )
    elif report.characters > report.available:
        text = (
            f"{report.distinct} different tiles need {report.characters} "
            f"cells at detail {report.detail}; {result.spec.name} has "
            f"{report.available}"
        )
    else:
        text = (
            f"{report.distinct} different tiles do not fit {result.spec.name}'s "
            f"{report.available} cells at detail {report.detail}"
        )
    return Limit("Cells", report.fits, f"{text}; {colors_off(report.error)}")


#: A step of ``d`` in each channel, a gray's, is a
#: :func:`~shiny_egg.graphics_png.redmean` of about ``_GRAY * d * d``.
_GRAY = 9


def colors_off(error: float) -> str:
    """The mean :func:`~shiny_egg.graphics_png.redmean` error of a pixel
    as a person reads it: the step in each channel a gray of that error
    would take, a percentage of a channel's range."""
    if not error:
        return "colors exact"
    share = 100 * math.sqrt(error / _GRAY) / 255
    return (
        f"colors off by {round(share)}%" if share >= 0.5 else "colors off by under 1%"
    )


def destination(
    reads: Reads,
    tables: PaletteTables,
    level: LevelCurrent,
    home: Home,
    own: bool = False,
) -> Destination:
    """Where a palette made for ``level``'s layer of ``home`` is written:
    the entry the level selects already, where no other level's header
    selects it and no other palette of the catalog reads its colors, or
    with ``own`` whoever else reads it; else the lowest free one, which no
    header selects and no other palette reads, with the header set to it;
    else, with none free, the level's own entry. The others that read the
    level's own entry are named. Every level's header is read as ``reads``
    has it, ``level``'s as its document holds it."""
    entries = _entries(tables, home)
    selecting = _selecting(reads, tables, level, home)
    current = level.fields[home.palette_field]
    held = entries[current]
    if not own and (selecting[current] != {level.level} or held.shares):
        for value, entry in enumerate(entries):
            if not selecting.get(value) and not entry.shares:
                return Destination(value, value)
    others = tuple(sorted(selecting[current] - {level.level}))
    return Destination(current, None, others, held.shares)


def _entries(tables: PaletteTables, home: Home) -> tuple[palettes.Entry, ...]:
    """The entries ``home``'s palette field selects, an entry a value."""
    return palettes.family(palettes.catalogue(tables), home.family).entries


def _selecting(
    reads: Reads, tables: PaletteTables, level: LevelCurrent, home: Home
) -> dict[int, set[int]]:
    """The levels whose header selects each value of ``home``'s palette
    field, ``level``'s as its document holds it."""
    found: dict[int, set[int]] = defaultdict(set)
    for number in level_ids(reads.project):
        if number != level.level:
            header = read_objects(reads.read_file, number)[:HEADER_LENGTH]
            found[header_fields(header, tables.header_bits)[home.palette_field]].add(
                number
            )
    found[level.fields[home.palette_field]].add(level.level)
    return found


def _colors(going: Destination | None, home: Home) -> Limit:
    """Where the import's colors come from, or go."""
    if going is None:
        return Limit("Colors", True, "matches the level's colors")
    entry = _entry_name(going.value, home)
    if going.header is not None:
        return Limit("Colors", True, f"{entry}, which no level uses")
    if not (going.levels or going.shares):
        return Limit("Colors", True, f"{entry}, which no other level uses")
    return Limit("Colors", True, f"the level's own {entry}, {_readers(going)}")


def _entry_name(value: int, home: Home) -> str:
    return f"{header_field(home.palette_field).label} ${value:02X}"


def _readers(going: Destination) -> str:
    """Who else reads ``going``'s entry, as a clause."""
    said = []
    if going.levels:
        names = ", ".join(f"${one:02X}" for one in going.levels[:NAMED_LEVELS])
        more = len(going.levels) - NAMED_LEVELS
        if more > 0:
            names += f" and {more} more"
        said.append(
            f"which levels {names} also use"
            if len(going.levels) > 1
            else f"which level {names} also uses"
        )
    if going.shares:
        verb = "read" if len(going.shares) > 1 else "reads"
        said.append(f"whose colors {', '.join(going.shares)} also {verb}")
    return " and ".join(said)


def _shared(going: Destination, home: Home, chosen: bool) -> str:
    """The warning that a made palette changes what else reads the level's
    own entry, written over as the person ``chosen`` it, else as no entry is
    free."""
    written = (
        f"written over the level's own {_entry_name(going.value, home)}, "
        f"{_readers(going)}: their colors change too"
    )
    if chosen:
        return f"The made palette is {written}"
    return (
        f"No {header_field(home.palette_field).label} entry is free, so the made "
        f"palette is {written}"
    )


def _edits(
    reads: Reads,
    tables: PaletteTables,
    level: LevelCurrent,
    home: Home,
    value: int,
    fields: Sequence[int],
    result: Result,
) -> dict[int, int]:
    """``result``'s rows as edits of the palette blob ``reads`` has, at
    the offsets a load of ``level`` with header ``fields`` reads them from,
    each one of the entry of ``home``'s family for ``value``: the colors
    that differ."""
    entry = _entries(tables, home)[value]
    offsets = palette_map.modelled(fields, level.world, YOSHI, tables)
    held = set(entry.offsets)
    blob = palettes.read_blob(reads.read_file)
    stride = home.spec.row_length
    edits = {}
    for row in result.rows:
        for index in range(1, stride):
            offset = offsets[row.value * stride + index]
            if offset not in held:
                raise ValueError(
                    f"palette {row.value} color {index} is not loaded from "
                    f"{entry.title}"
                )
            word = palettes.color(*row.colors[index])
            if palette_map.word(blob, offset) != word:
                edits[offset] = word
    return edits


def _counted(files: int, replaced: int) -> str:
    """The passed Files limit's text: how many files the import writes and
    how many of them replace the last import's."""
    if not replaced:
        return f"{files} new files"
    if replaced == files:
        return f"{files} files, all replaced"
    return f"{files} files, {replaced} of them replaced"


def _unmeasured(what: str) -> Limit:
    return Limit("Room", False, f"not measured: {what} do not fit")


def _mode(fields: Sequence[int], tables: PaletteTables, home: Home) -> Limit:
    """Whether a level of header ``fields`` takes the settings, draws
    ``home``'s layer in 16x16 cells (:meth:`~shiny_egg.palette_map.SceneLayers.cells`)
    and, for Layer 3, draws it at all."""
    mode = fields[MODE_FIELD]
    name = home.spec.name
    if not hooked(fields):
        return Limit(
            "Level mode",
            False,
            f"level mode ${mode:02X} loads its own graphics and tilemaps and "
            f"takes no setting",
        )
    layers = scene_layers(fields, tables)
    if not layers.cells(home.layer):
        return Limit(
            "Level mode",
            False,
            f"level mode ${mode:02X} does not draw {name} in 16 x 16 tiles",
        )
    if home.layer == 3 and not (layers.on_main(3) or layers.on_sub(3)):
        return Limit(
            "Level mode", False, f"level mode ${mode:02X} does not draw {name}"
        )
    return Limit("Level mode", True, f"level mode ${mode:02X} takes the settings")


def _feature(on: bool, name: str) -> Limit:
    if on:
        return Limit(name, True, f"{name} is on")
    return Limit(name, False, f"{name} is off: {FEATURES_MENU}", FEATURES_MENU)


def _files(
    reads: Reads,
    level: int,
    home: Home,
    released_files: Sequence[AddedFile],
    new_files: bool = False,
) -> tuple[tuple[AddedFile, ...], tuple[AddedFile, ...], str]:
    """The added files the import writes, each sheet's then the
    tilemap's, described as the level's; those of them an earlier import
    for the level made, which they replace (:func:`own_files`), none with
    ``new_files``, when each takes the lowest number free; and why there
    are none, ``""`` where there are. ``released_files`` are taken away
    with them."""
    gone = {(one.kind, one.number) for one in released_files}
    declared = tuple(
        one for one in declared_in(reads) if (one.kind, one.number) not in gone
    )
    owned = (
        (None,) * (len(home.kinds) + 1) if new_files else own_files(reads, level, home)
    )
    said = description(level, home)
    wanted = [
        *(
            (kind, home.spec.sheet_length(count))
            for kind, (_, count) in zip(home.kinds, home.spec.sheets, strict=True)
        ),
        (TILEMAP, 2 * home.spec.cells_wide * home.spec.cells_high),
    ]
    taken = {(one.kind, one.number) for one in declared} | gone
    files = []
    for at, (kind, length) in enumerate(wanted):
        held = owned[at]
        if held is None:
            free = [n for n in kind.numbers if (kind, n) not in taken]
            if not free:
                return (), (), f"no {kind.format} number is free"
            number = free[0]
            taken.add((kind, number))
        else:
            number = held.number
        files.append(AddedFile(number, length, kind, said))
    replaced = tuple(one for one in owned if one is not None)
    numbers = {(one.kind, one.number) for one in files}
    every = [one for one in declared if (one.kind, one.number) not in numbers]
    if (refused := rows_refusal((*every, *files))) is not None:
        return (), (), refused
    return tuple(files), replaced, ""


def description(level: int, home: Home) -> str:
    """What an added file the import makes for ``level``'s layer is
    described as, which is how importing again knows it."""
    return f"Level ${level:02X} {home.spec.name} image"


def _described(
    reads: Reads, level: int, home: Home
) -> dict[tuple[AddedKind, int], AddedFile]:
    """The added files ``reads`` declares that are described as the import
    into ``level``'s layer of ``home`` (:func:`description`), by kind and
    number."""
    said = description(level, home)
    return {
        (one.kind, one.number): one
        for one in declared_in(reads)
        if one.description == said
    }


def _named_by_level_alone(reads: Reads, level: int, file: GraphicsFile) -> bool:
    """Whether ``level``'s graphics setting is the only level's that names
    ``file``, and no custom sprite or changer does."""
    return naming(reads, file) == [level] and not (
        sprites_naming(reads.project, file) or changers_naming(reads, file)
    )


def own_files(reads: Reads, level: int, home: Home) -> tuple[AddedFile | None, ...]:
    """The added files an earlier import into ``level``'s layer made, each
    sheet's then the tilemap's, ``None`` for each the level does not hold:
    an added file of the sheet's kind its graphics setting names in that
    sheet's slot alone of the slots of its table (an LZ16 and an LZ2 file
    may share a number), or an added tilemap its tilemaps setting names on
    that layer alone, that no other level's setting and no custom sprite
    names, and that still carries the import's description
    (:func:`description`), so a file a person made is never written over."""
    declared = _described(reads, level, home)
    graphics = level_graphics(reads, level)
    read = loading(reads.project)
    tables = [table_of(slot_entry(read, info.slot).lz16) for info in SLOTS]
    found: list[AddedFile | None] = []
    for slot, kind in zip(home.slots, home.kinds, strict=True):
        number = None if graphics is None else graphics[slot]
        one = declared.get((kind, number))
        file = None if one is None else added_file(one)
        alone = (
            file is not None
            and sum(
                named == number and table == kind.table
                for named, table in zip(graphics, tables, strict=True)
            )
            == 1
            and _named_by_level_alone(reads, level, file)
        )
        found.append(one if alone else None)
    tilemaps = level_tilemaps(reads, level)
    number = None if tilemaps is None else tilemaps[home.tilemap]
    one = declared.get((TILEMAP, number))
    alone = (
        one is not None
        and tilemaps.count(number) == 1
        and tilemap_added.naming(reads, added_tilemap(one)) == [level]
    )
    found.append(one if alone else None)
    return tuple(found)


def released(
    reads: Reads, level: int, home: Home
) -> tuple[tuple[int, ...], tuple[AddedFile, ...]]:
    """What an import into ``level``'s layer of ``home`` gives back of an
    earlier one that took more slots (Layer 3's, :data:`WITH_LAYER3`): the
    graphics setting's slots past ``home``'s naming an added file of that
    slot's kind described as the import's (:func:`description`), set back
    to the header's file; and those files no other level's setting and no
    custom sprite names, taken away. The level's BG3 tileset stays."""
    graphics = level_graphics(reads, level)
    if graphics is None or home.spec not in WITH_LAYER3:
        return (), ()
    wider = HOMES[WITH_LAYER3[home.spec]]
    declared = _described(reads, level, home)
    unset, files = [], []
    for slot, kind in zip(wider.slots, wider.kinds, strict=True):
        one = declared.get((kind, graphics[slot]))
        if slot in home.slots or one is None:
            continue
        unset.append(slot)
        if one not in files and _named_by_level_alone(reads, level, added_file(one)):
            files.append(one)
    return tuple(unset), tuple(files)


def _room(
    reads: Reads,
    files: Sequence[AddedFile],
    raws: Mapping[AddedFile, bytes],
    gone: Sequence[AddedFile],
    sizer: Sizer,
) -> Limit:
    """Whether the compressed streams fit their run with ``files`` given
    ``raws`` and ``gone`` taken away: the project as saved priced by the
    build's own compile step with Expandable graphics on
    (:func:`shiny_egg.graphics.compiled_with`), each of ``files`` the run
    holds compressed by ``sizer`` as an edited file is, in place of a saved
    one of its number. With MSU-1 data on the graphics files are in its data file and
    cost the run nothing."""
    project = reads.project
    features = checked((*project.feature_state, EXPANDABLE_GRAPHICS.id))
    compiled, _ = graphics.compiled_with(project, features, fill_cold=True)
    sizes, grown = {one.relative: 0 for one in gone}, 0
    held = in_run(files, features)
    lengths = sizer(tuple((one.relative, raws[one]) for one in held))
    for one, size in zip(held, lengths, strict=True):
        if one.relative in compiled.sizes:
            sizes[one.relative] = size
        else:
            grown += size
    resized = compiled.resized(sizes)
    room = replace(resized.room, used=resized.room.used + grown)
    filed = " (the graphics files in the MSU-1 data file)" if in_file(features) else ""
    if room.over > 0:
        return Limit(
            "Room",
            False,
            f"the compressed graphics need {room.over:,} bytes more than their "
            f"room{filed}",
        )
    return Limit(
        "Room", True, f"the compressed graphics fit, {-room.over:,} bytes spare{filed}"
    )


def _warnings(
    reads: Reads,
    tables: PaletteTables,
    fields: Sequence[int],
    home: Home,
    made: Result | None,
) -> tuple[str, ...]:
    """What a level of header ``fields`` does to the layer as it runs: its
    BG2 tileset's entry scrolls it in waves, and its animation palette
    writes over the layer's colors, or, for the palette ``made`` from the
    picture, over the colors it draws with."""
    found = []
    tileset = fields[BG2_TILESET]
    if home.layer == 2 and level_tables(reads.project).bg2[tileset][1] == WAVY:
        found.append(
            f"BG2 tileset ${tileset:02X} scrolls {home.spec.name} in waves, so the "
            f"picture is drawn bent: the level's header sets it"
        )
    stride = home.spec.row_length
    owned = (
        {
            value * stride + color
            for value in home.palettes
            for color in range(1, stride)
        }
        if made is None
        else _drawn_colors(made)
    )
    animation = fields[ANIMATION_PALETTE]
    written = sorted(
        {
            entry // stride
            for run in tables.animations[animation]
            if run.copies(fields)
            for entry in range(run.entry, run.entry + run.colors)
            if entry in owned
        }
    )
    if written:
        said = " and ".join(str(value) for value in written)
        noun = "palettes" if len(written) > 1 else "palette"
        label = header_field(ANIMATION_PALETTE).label
        if made is None:
            found.append(
                f"{label} ${animation:02X} rewrites colors of {noun} {said} "
                f"as the level runs: the level's header sets it"
            )
        else:
            found.append(
                f"{label} ${animation:02X} rewrites colors the made palette "
                f"draws with in {noun} {said} as the level runs: set the level's "
                f"header's {label} to $00 to keep them"
            )
    return tuple(found)


def _drawn_colors(result: Result) -> set[int]:
    """The CGRAM entries ``result``'s layer draws with: each cell's row's
    colors its pixels name, 0 never."""
    spec = result.spec
    stride = spec.row_length
    width = spec.width
    canvas = result.canvas
    found: set[int] = set()
    for number, value in enumerate(result.values):
        left = number % spec.cells_wide * CELL
        top = number // spec.cells_wide * CELL
        named = set()
        for y in range(top, top + CELL):
            named.update(canvas[y * width + left : y * width + left + CELL])
        found.update(value * stride + index for index in named if index)
    return found


# -- staging ----------------------------------------------------------------------


def apply(workspace: Workspace, plan: Plan) -> tuple[int, ...]:
    """Stage ``plan`` as one step of the project's history called
    :data:`LABEL`: the level's graphics setting naming each sheet's file in its
    slot, with :attr:`Plan.unset` set back to the header's file, and its
    tilemaps setting naming the tilemap, each keeping the level's other
    slots and layer; then the added files declared and written beside every
    other the workspace declares but :attr:`Plan.released`
    (:func:`shiny_egg.graphics_added.replacing`), the graphics files'
    pictures under the colors of :attr:`Plan.result`'s first row; the made
    palette's colors (:attr:`Plan.colors`), and the level's header fields of
    :attr:`Plan.header` in its object file as the workspace has it. The
    levels whose files the step changed, the level's where its header did,
    whose open tabs are made anew from their files
    (``LevelPane.follow_files``), as an undo or a redo of the step makes
    them. A plan with a limit failed is refused, and so is one
    :func:`~shiny_egg.graphics_added.replacing` refuses, staging nothing."""
    if not plan.passed:
        raise ValueError(f"the import into level ${plan.level:02X} fails a limit")
    home = HOMES[plan.result.spec]
    before = {RECORDS: content(workspace, RECORDS)}
    # The settings go first: a released file is taken away only once the
    # level's setting no longer names it.
    sheets, tilemap = plan.files[:-1], plan.files[-1]
    graphics_setting = list(
        level_graphics(workspace, plan.level) or (None,) * GRAPHICS_SLOTS
    )
    for slot in plan.unset:
        graphics_setting[slot] = None
    for slot, one in zip(home.slots, sheets, strict=True):
        graphics_setting[slot] = one.number
    workspace.put(RECORDS, with_graphics(workspace, plan.level, graphics_setting))
    tilemaps = list(level_tilemaps(workspace, plan.level) or (None,) * TILEMAP_LAYERS)
    tilemaps[home.tilemap] = tilemap.number
    workspace.put(RECORDS, with_tilemaps(workspace, plan.level, tilemaps))
    numbers = {(one.kind, one.number) for one in (*plan.files, *plan.released)}
    files = (
        *(
            one
            for one in declared_in(workspace)
            if (one.kind, one.number) not in numbers
        ),
        *plan.files,
    )
    palette = list(plan.result.rows[0].colors)
    try:
        changes = replacing(workspace, files, plan.raws, lambda file: palette)
    except GraphicsError:
        put_content(workspace, RECORDS, before[RECORDS])
        raise
    for path, data in changes.items():
        before[path] = content(workspace, path)
        put_content(workspace, path, data)
    if plan.colors:
        before[palettes.DOCUMENT] = workspace.read_file(palettes.DOCUMENT)
        palettes.stage(workspace, plan.colors)
    levels: tuple[int, ...] = ()
    if plan.header:
        path = object_file(plan.level)
        stream = workspace.read_file(path)
        before[path] = stream
        bits = palette_map.read_tables(workspace.read_file).header_bits
        values = list(header_fields(stream[:HEADER_LENGTH], bits))
        for at, value in plan.header.items():
            values[at] = value
        header = packed(values, bits, stream[:HEADER_LENGTH])
        workspace.put(path, header + stream[HEADER_LENGTH:])
        levels = (plan.level,)
    record_files(workspace, before, LABEL, levels)
    return levels
