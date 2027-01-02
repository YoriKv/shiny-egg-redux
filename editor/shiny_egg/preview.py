"""Data edited in ASM source shown before a build puts it in the ROM.

A **patch set** is a plain mapping of headerless ROM offset to the bytes to
write there; a key with :data:`DATA_FILE` set is instead an offset into the
MSU-1 data file beside the ROM (:func:`in_data_file`), so a set carries both
wherever it travels, and only what writes it splits them. :func:`patched`
writes the ROM's alone. :func:`source_patches` makes one from :data:`TABLES`: each is a
run of literal data in a source file, read as the workspace would save it and
compared with what the built ROM holds at the run's labels, so after a build
the set is empty by construction. A build records beside the ROM the bytes
of the tables its patches wrote (:func:`held_by_build`), and the gather
leaves them out, so a patch's bytes are shown as built. :class:`Gather`
keeps one project's set between gathers. :func:`layer` merges two sets. The
tables are the palette blob, the world map's Yoshi colors, map positions,
walk points, level icon palettes, and entrance and midway tables, the
sprites' property tables, Yoshi's ground tables, the BG scroll rates, the
tilemaps in code, the autoscroll tracks, the tail's only in a ROM built with
Expandable levels, and the Sprite Graphics Changers, only in one built with
theirs (:func:`tables`). A change only to tables no picture is loaded for
(:data:`UNDRAWN`) loads no picture again.
``docs/editor/preview.md`` is the design.

Qt-free.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from yi_tools import asm_data
from yi_tools.features import CUSTOM_SPRITES, EXPANDABLE_LEVELS
from yi_tools.layer1_changer import TABLE as LAYER1_LABEL
from yi_tools.layer1_changer import TABLE_END as LAYER1_END
from yi_tools.layer1_changer import TABLE_FILE as LAYER1_FILE
from yi_tools.rom_map import labels_beside, rom_offset
from yi_tools.scroll_settings import END as SCROLL_RATES_END
from yi_tools.scroll_settings import FILE as SCROLL_RATES_FILE
from yi_tools.scroll_settings import TABLES as SCROLL_RATE_TABLES
from yi_tools.sprite_graphics_changer import TABLE as CHANGERS_LABEL
from yi_tools.sprite_graphics_changer import TABLE_END as CHANGERS_END
from yi_tools.sprite_graphics_changer import TABLE_FILE as CHANGERS_FILE
from yi_tools.yoshi_modes import TABLES as GROUND_TABLES


class PreviewError(ValueError):
    """A table whose source no longer lays out the bytes the ROM holds."""


@dataclass(frozen=True)
class SourceTable:
    """A run of literal data the layer previews: an overlay-relative source
    file and the labels the run lies between."""

    path: Path
    start: str
    end: str
    #: The overlay-relative constants file the run's ``!Name`` values are
    #: read from; ``None`` for a run written in numbers only.
    constants: Path | None = None
    #: The ``namespace`` the source puts the labels in, which the symbols
    #: spell ``<namespace>_<label>``; empty for none.
    namespace: str = ""
    #: The labels are the SuperFX pass's, read from its symbol file.
    superfx: bool = False
    #: For a table file, which holds its run and nothing after it: the bank
    #: file that includes it, overlay-relative, whose label after the
    #: include is ``end``. The run is then read to the end of :attr:`path`,
    #: and ``end`` only in the built ROM's symbols. ``None`` for a run that
    #: ends at ``end`` in its own file.
    bank: Path | None = None

    @property
    def symbols(self) -> tuple[str, str]:
        """The run's two labels as the built ROM's symbols spell them."""
        if not self.namespace:
            return self.start, self.end
        return f"{self.namespace}_{self.start}", f"{self.namespace}_{self.end}"

    @property
    def files(self) -> tuple[Path, ...]:
        """The files the run is read from: its own, then its constants."""
        return (self.path,) if self.constants is None else (self.path, self.constants)

    def defines(self, read: Callable[[Path], bytes]) -> dict[str, int]:
        """The values of the run's ``!Name`` defines, its constants file as
        ``read`` gives it."""
        if self.constants is None:
            return {}
        return asm_data.defines(
            read(self.constants).decode("utf-8"), self.constants.as_posix()
        )

    def run(self, text: str, known: Mapping[str, int]) -> asm_data.Run:
        """The run in ``text``, its file's, its ``!Name`` values ``known``'s."""
        return asm_data.run(text, self.start, self.run_end, self.path.as_posix(), known)

    @property
    def run_end(self) -> str | None:
        """The end label the run is read to in its file: ``None`` for the end
        of a table file (:attr:`bank`)."""
        return None if self.bank is not None else self.end

    def data(self, read: Callable[[Path], bytes]) -> bytes:
        """The bytes the run emits, its files as ``read`` gives them."""
        return self.run(read(self.path).decode("utf-8"), self.defines(read)).data


#: Where the table files the banks include lie: each holds one table's run
#: and nothing after it.
TABLES_DIR = Path("YI/Tables")
_BANKS = Path("YI/Banks")


def _table_file(
    path: str, bank: Path, start: str, end: str, superfx: bool = False
) -> SourceTable:
    return SourceTable(TABLES_DIR / path, start, end, bank=bank, superfx=superfx)


#: ``DATA_master_palette_rom_blob``, every color the game loads by offset:
#: up to the bank's label after it, ``DATA_5FFA5E``, which a boss key's glow
#: reads.
PALETTE_BLOB = _table_file(
    "MasterPalette.asm",
    _BANKS / "Bank57.asm",
    "DATA_master_palette_rom_blob",
    "DATA_5FFA5E",
)

# The world map's tables the game reads from ROM on the map or as a level is
# chosen (``docs/editor/world-map.md``). Each run ends where the bank puts
# the address label of the next table.
_BANK02 = _BANKS / "Bank02.asm"
_BANK17 = _BANKS / "Bank17.asm"


def _world_map(file: str, bank: Path, start: str, end: str) -> SourceTable:
    return _table_file(f"WorldMap/{file}.asm", bank, start, end)


YOSHI_COLORS = _world_map(
    "YoshiLevelColors", _BANK02, "DATA_yoshi_level_colors", "CODE_028048"
)
PATH_YOSHI_COLORS = _world_map(
    "MapYoshiLevelColors", _BANK17, "DATA_map_yoshi_level_colors", "DATA_17C6D8"
)
DOTS_X = _world_map(
    "YoshiDotsX", _BANK17, "DATA_worldmap_yoshi_xcoords_by_world", "DATA_17BE0E"
)
DOTS_Y = _world_map(
    "YoshiDotsY", _BANK17, "DATA_worldmap_yoshi_ycoords_by_world", "DATA_17BE6E"
)
WALK_X = _world_map(
    "YoshiWalkX", _BANK17, "DATA_worldmap_yoshi_walk_xcoords", "DATA_17B901"
)
WALK_Y = _world_map(
    "YoshiWalkY", _BANK17, "DATA_worldmap_yoshi_walk_ycoords", "DATA_17BA81"
)
STANDING_YOSHIS = _world_map(
    "StandingYoshiTiles", _BANK17, "DATA_map_standing_yoshi_tiles", "DATA_17BEE2"
)
STANDING_YOSHIS_WORLD6 = _world_map(
    "StandingYoshiTilesWorld6",
    _BANK17,
    "DATA_map_standing_yoshi_tiles_world6",
    "DATA_17BEF2",
)
#: Each place's level panel picture's palette word, twelve a world.
LEVEL_ICON_PALETTES = _world_map(
    "LevelIconPalettes", _BANK17, "DATA_map_level_icon_palettes", "DATA_17DCDF"
)

# The entrance and midway tables and their index tables, which the game reads
# from ROM as a level is chosen. The records' last byte is written as a
# ``!Define_YI_LevelID_*``, and the file's labels are in a namespace.
ENTRANCES_FILE = Path("YI/Routines/DATATABLE_YI_LevelDataPtrsAndEntranceData.asm")
#: The values of the ``!Define_YI_LevelID_*`` the entrance records are
#: written with.
LEVEL_IDS = Path("YI/Constants/LevelIDs.asm")
_ENTRANCES_NAMESPACE = "YI_LevelDataPtrsAndEntranceData"


def _entrances(start: str, end: str) -> SourceTable:
    return SourceTable(ENTRANCES_FILE, start, end, LEVEL_IDS, _ENTRANCES_NAMESPACE)


ENTRANCE_INDEXES = _entrances("DATA_level_entrance_indexes", "DATA_17F471")
ENTRANCES = _entrances("DATA_map_level_entrances", "DATA_17F551")
MIDWAY_INDEXES = _entrances("DATA_level_midway_entrance_indexes", "DATA_17F5DB")
MIDWAYS = _entrances("DATA_map_level_midway_entrances", "Ptrs")
#: The tables the stages are grouped and named by
#: (:func:`shiny_egg.stages.read_stage_map`).
STAGE_TABLES = (ENTRANCE_INDEXES, ENTRANCES, MIDWAY_INDEXES, MIDWAYS)

# The per-sprite property tables the SuperFX program's bank $0A includes, a
# word per normal sprite, each up to the bank's ``_end`` label after it: the
# SuperFX pass's labels (``docs/editor/sprite-properties.md``).
#: The bank file that includes them, and holds what else the editor reads
#: beside them (:data:`shiny_egg.sprite_properties.HITBOX_SHAPES`).
SPRITE_PROPERTIES_BANK = Path("YI/SuperFX/Banks/Bank0A.asm")


def _sprite_table(file: str, start: str) -> SourceTable:
    return _table_file(
        f"Sprites/{file}.asm",
        SPRITE_PROPERTIES_BANK,
        start,
        f"{start}_end",
        superfx=True,
    )


SPRITE_COLLISION = _sprite_table("CollisionFlags", "DATA_sprite_collision_flags_table")
SPRITE_TERRAIN = _sprite_table("TerrainFlags", "DATA_sprite_terrain_flags_table")
SPRITE_RENDER = _sprite_table("RenderControl", "DATA_sprite_render_control_table")
SPRITE_PRIORITY = _sprite_table("PriorityAttr", "DATA_sprite_priority_attr_table")
SPRITE_GRAVITY = _sprite_table("Gravity", "DATA_sprite_gravity_table")
SPRITE_GFX_FILE = _sprite_table("GfxFile", "DATA_sprite_gfx_file_table")
SPRITE_SPIT_GRAPHIC = _sprite_table("SpitGraphic", "DATA_sprite_spit_graphic_table")
#: The tables :mod:`shiny_egg.sprite_properties` edits.
SPRITE_TABLES = (
    SPRITE_COLLISION,
    SPRITE_TERRAIN,
    SPRITE_RENDER,
    SPRITE_PRIORITY,
    SPRITE_GRAVITY,
    SPRITE_GFX_FILE,
    SPRITE_SPIT_GRAPHIC,
)

# The tables Yoshi's movement reads by ground type and slope
# (:data:`yi_tools.yoshi_modes.TABLES`), each up to the label after its include
# in the SuperFX program's bank $0A.
YOSHI_GROUND = tuple(
    SourceTable(
        Path(table.file),
        table.label,
        end,
        superfx=True,
        bank=SPRITE_PROPERTIES_BANK,
    )
    for table, end in zip(
        GROUND_TABLES,
        ("DATA_0AEDAB", "DATA_0AF0B3", "DATA_0AF193", "DATA_0AF353"),
        strict=True,
    )
)

# The autoscrollers' tables of ``YI/Tables/Autoscroll/``, which bank $03
# includes (``docs/editor/autoscroll.md``): the starts and the checkpoints'
# home, each up to the label after its include, and the tail, assembled only
# with Expandable levels on, so a row only for a ROM built with it.
_BANK03 = _BANKS / "Bank03.asm"
AUTOSCROLL_STARTS = _table_file(
    "Autoscroll/Starts.asm", _BANK03, "DATA_autoscroller_indices", "DATA_03D6C5"
)
AUTOSCROLL_CHECKPOINTS = _table_file(
    "Autoscroll/Checkpoints.asm",
    _BANK03,
    "DATA_autoscroller_values",
    "CODE_init_autoscroller",
)
AUTOSCROLL_TAIL = _table_file(
    "Autoscroll/Tail.asm",
    _BANK03,
    "DATA_autoscroller_tail",
    "DATA_autoscroller_tail_end",
)
# The Sprite Graphics Changers' rows (:mod:`shiny_egg.sprite_graphics_changers`),
# which the feature's own file includes, so a row only for a ROM built with it.
SPRITE_GRAPHICS_CHANGERS = SourceTable(
    Path(CHANGERS_FILE),
    CHANGERS_LABEL,
    CHANGERS_END,
    bank=Path("YI/Features/SpriteGraphicsChanger.asm"),
)
# The Graphic/Palette Changers' rows (:mod:`shiny_egg.layer1_changers`), of the
# same feature.
LAYER1_CHANGERS = SourceTable(
    Path(LAYER1_FILE),
    LAYER1_LABEL,
    LAYER1_END,
    bank=Path("YI/Features/Layer1Changer.asm"),
)
# The mini-battles' result banners, tilemaps in code that bank $11 includes
# (``docs/editor/tilemaps.md``), up to the routine after the include.
MINI_BATTLE_BANNERS = _table_file(
    "MiniBattle/ResultBanners.asm",
    _BANKS / "Bank11.asm",
    "DATA_mini_battle_result_banners",
    "CODE_11942C",
)
# The other tilemaps in code: the score screen's, and the world map's level
# panel's (``docs/editor/tilemaps.md``).
_BANK01 = _BANKS / "Bank01.asm"
SCORE_BOARD = _table_file(
    "ScoreScreen/Board.asm", _BANK01, "DATA_score_screen_board", "DATA_01B659"
)
SCORE_LINES = _table_file(
    "ScoreScreen/Separators.asm", _BANK01, "DATA_score_screen_sep_tiles", "CODE_01B6B9"
)
SCORE_FRAME = _table_file(
    "ScoreScreen/BoardFrame.asm",
    _BANK01,
    "DATA_score_screen_board_frame",
    "CODE_01B9BA",
)
LEVEL_PANEL = _world_map(
    "LevelPanel", _BANK17, "DATA_map_panel_world_tabs", "CODE_17E00F"
)
CLOSED_LEVEL_BOXES = _world_map(
    "ClosedLevelBoxes", _BANK17, "DATA_map_closed_level_box_top", "DATA_17C9EA"
)
CONTROLS_TABS = _world_map(
    "ControlsTabs", _BANK17, "DATA_map_controls_tab_1", "DATA_17E83D"
)
MINI_BATTLE_MENU = _world_map(
    "MiniBattleMenu", _BANK17, "DATA_mini_battle_menu_tab", "DATA_17EF28"
)
# The BG scroll settings' rates (``docs/editor/scroll-settings.md``).
SCROLL_RATES = SourceTable(
    Path(SCROLL_RATES_FILE),
    SCROLL_RATE_TABLES[0].label,
    SCROLL_RATES_END,
    bank=_BANKS / "Bank04.asm",
)
_BANK10 = _BANKS / "Bank10.asm"
SCRATCH_CARDS = _table_file(
    "BonusGames/ScratchAndMatchCards.asm",
    _BANK10,
    "DATA_scratch_and_match_card_1",
    "DATA_10B624",
)
SCRATCH_SCORES = _table_file(
    "BonusGames/ScratchAndMatchScores.asm",
    _BANK10,
    "DATA_scratch_and_match_score_3",
    "DATA_10BC80",
)
#: Every run of tilemaps in code
#: (:data:`shiny_egg.code_tilemap_runs.DECLARED`).
CODE_TILEMAPS = (
    MINI_BATTLE_BANNERS,
    SCORE_BOARD,
    SCORE_LINES,
    SCORE_FRAME,
    LEVEL_PANEL,
    CLOSED_LEVEL_BOXES,
    CONTROLS_TABS,
    MINI_BATTLE_MENU,
    SCRATCH_CARDS,
    SCRATCH_SCORES,
)
#: The tables no picture is loaded again for: a set that moves only their
#: bytes is carried by a test run alone.
UNDRAWN: frozenset[SourceTable] = frozenset(
    (
        AUTOSCROLL_STARTS,
        AUTOSCROLL_CHECKPOINTS,
        AUTOSCROLL_TAIL,
        # Run by a changer as it is played; the editor captures a sprite, or
        # Layer 1, with the files in effect itself.
        SPRITE_GRAPHICS_CHANGERS,
        LAYER1_CHANGERS,
        *CODE_TILEMAPS,
        # Read as a level restarts from a middle ring; a load enters it anew.
        MIDWAY_INDEXES,
        MIDWAYS,
        # Read by the world map's code alone.
        PATH_YOSHI_COLORS,
        DOTS_X,
        DOTS_Y,
        WALK_X,
        WALK_Y,
        STANDING_YOSHIS,
        STANDING_YOSHIS_WORLD6,
        LEVEL_ICON_PALETTES,
        # Read as Yoshi is played.
        *YOSHI_GROUND,
        # Read as the camera moves: Camera Preview takes them from the project,
        # and the sprites BG2 places (``sprite_art.SCROLLED_BY_BG2``) are
        # asked for again under them.
        SCROLL_RATES,
    )
)

#: The source data the layer previews in every ROM.
TABLES: tuple[SourceTable, ...] = (
    PALETTE_BLOB,
    YOSHI_COLORS,
    PATH_YOSHI_COLORS,
    DOTS_X,
    DOTS_Y,
    WALK_X,
    WALK_Y,
    STANDING_YOSHIS,
    STANDING_YOSHIS_WORLD6,
    LEVEL_ICON_PALETTES,
    ENTRANCE_INDEXES,
    ENTRANCES,
    MIDWAY_INDEXES,
    MIDWAYS,
    *SPRITE_TABLES,
    *YOSHI_GROUND,
    SCROLL_RATES,
    AUTOSCROLL_STARTS,
    AUTOSCROLL_CHECKPOINTS,
    *CODE_TILEMAPS,
)
#: Every table some ROM holds: :data:`TABLES`, and those of a feature.
EVERY_TABLE: tuple[SourceTable, ...] = (
    *TABLES,
    AUTOSCROLL_TAIL,
    SPRITE_GRAPHICS_CHANGERS,
    LAYER1_CHANGERS,
)
#: The feature each table that is no part of :data:`TABLES` is built with.
FEATURE_TABLES = {
    AUTOSCROLL_TAIL: EXPANDABLE_LEVELS,
    SPRITE_GRAPHICS_CHANGERS: CUSTOM_SPRITES,
    LAYER1_CHANGERS: CUSTOM_SPRITES,
}


def tables(features: Iterable[str]) -> tuple[SourceTable, ...]:
    """The tables a ROM built with ``features``, ids, holds the labels of:
    :data:`TABLES`, and those of :data:`FEATURE_TABLES` its features carry."""
    features = tuple(features)
    return (
        *TABLES,
        *(table for table, feature in FEATURE_TABLES.items() if feature.on(features)),
    )


def labels(tables: Iterable[SourceTable] = TABLES) -> set[str]:
    """The labels :func:`source_patches` needs the addresses of, as the
    symbols spell them."""
    return {name for table in tables for name in table.symbols}


def names_beside(rom: Path, tables: Iterable[SourceTable] = TABLES) -> dict[str, int]:
    """The addresses of ``tables``' labels, each read from its pass's symbol
    file beside ``rom``: what :func:`source_patches` is given."""
    tables = tuple(tables)
    names = labels_beside(rom, labels(table for table in tables if not table.superfx))
    superfx = labels(table for table in tables if table.superfx)
    if superfx:
        names |= labels_beside(rom, superfx, superfx=True)
    return names


def constants(path: Path) -> set[Path]:
    """The constants files :data:`EVERY_TABLE`'s runs in the file at
    ``path`` read their ``!Name`` values from: what :func:`masked` reads
    beside it."""
    return {
        table.constants
        for table in EVERY_TABLE
        if table.path == path and table.constants is not None
    }


def masked(read: Callable[[Path], bytes], path: Path) -> str:
    """The file at ``path`` as ``read`` gives it, with the lines of each of
    :data:`EVERY_TABLE`'s runs in it written as what the run emits: its
    length and each label inside it at its byte. Two texts that mask alike
    differ only in values the layer shows, whatever their lines and
    comments, so neither needs a build to be seen. A run that cannot be
    read, under its constants file as ``read`` gives it, leaves the text
    whole, since its change is layout the layer does not show."""
    text = read(path).decode("utf-8", errors="replace")
    spans: list[tuple[int, int, str]] = []
    for table in EVERY_TABLE:
        if table.path != path:
            continue
        try:
            found = table.run(text, table.defines(read))
        except asm_data.AsmDataError:
            return text
        labels = "".join(
            f" {name}@{at}" for name, at in found.labels.items() if name != table.start
        )
        spans.append((*found.lines, f"# {len(found.data)} bytes{labels}\n"))
    pieces, at = [], 0
    for start, end, shape in sorted(spans):
        pieces += [text[at:start], shape]
        at = end
    return "".join([*pieces, text[at:]])


def source_patches(
    read: Callable[[Path], bytes],
    rom: bytes,
    names: Mapping[str, int],
    tables: Iterable[SourceTable] = TABLES,
) -> dict[int, bytes]:
    """Each table's bytes as ``read`` gives its file, where they differ from
    ``rom``'s at the table's labels in ``names``: one patch per run of
    differing bytes. A table whose source is no longer the length the ROM
    has between its labels is refused by name."""
    patches: dict[int, bytes] = {}
    for table in tables:
        data = table.data(read)
        start, end = (names[name] for name in table.symbols)
        at = rom_offset(start)
        length = end - start
        if len(data) != length:
            raise PreviewError(
                f"{table.path.as_posix()} lays out {len(data)} bytes from "
                f"{table.start} to {table.end}, and the ROM {length}: build "
                f"the project to see it"
            )
        patches.update(differing(rom, at, data))
    return patches


#: The end of the name of the record beside a built ROM of the bytes of
#: :data:`TABLES` that the build did not take from their source: ``<romid>``
#: then this, as the SuperFX pass's symbol file is named.
HELD_SUFFIX = "-patch-held.json"


def held_file(rom: Path) -> Path:
    """The record of the bytes the build of ``rom`` did not take from the
    tables' source (:func:`held_by_build`), beside it."""
    return rom.with_name(f"{rom.stem}{HELD_SUFFIX}")


def held_by_build(
    read: Callable[[Path], bytes],
    rom: Path,
    tables: Iterable[SourceTable] = TABLES,
) -> dict[int, int]:
    """The runs of ``tables``' bytes, offset to length, where the ROM at
    ``rom``, just built from the files ``read`` gives, holds other bytes
    than their source emits: what the build's patches wrote there."""
    tables = tuple(tables)
    found = source_patches(read, rom.read_bytes(), names_beside(rom, tables), tables)
    return {at: len(run) for at, run in found.items()}


def write_held(rom: Path, held: Mapping[int, int]) -> None:
    """Record ``held`` beside ``rom``: a JSON list of ``[offset, length]``."""
    held_file(rom).write_text(
        json.dumps(sorted([at, length] for at, length in held.items())) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def read_held(rom: Path) -> frozenset[int]:
    """The offsets of the bytes the build of ``rom`` recorded it did not take
    from the tables' source: none for a ROM without the record, one an editor
    before it built."""
    path = held_file(rom)
    if not path.is_file():
        return frozenset()
    runs = json.loads(path.read_text(encoding="utf-8"))
    return frozenset(at + index for at, length in runs for index in range(length))


def _runs(length: int, wanted: Callable[[int], bool]) -> Iterator[tuple[int, int]]:
    """Each longest run of the indexes below ``length`` that are ``wanted``:
    its first, and the one past its last."""
    first = None
    for index in range(length + 1):
        inside = index < length and wanted(index)
        if inside and first is None:
            first = index
        elif not inside and first is not None:
            yield first, index
            first = None


def without(patches: Mapping[int, bytes], held: frozenset[int]) -> dict[int, bytes]:
    """``patches`` less every byte at an offset in ``held``, a run split
    where it crosses them."""
    if not held:
        return dict(patches)
    out: dict[int, bytes] = {}
    for at, run in patches.items():
        for first, end in _runs(len(run), lambda n, at=at: at + n not in held):
            out[at + first] = run[first:end]
    return out


def differing(rom: bytes, at: int, data: bytes) -> dict[int, bytes]:
    """``data`` as patches over ``rom`` from offset ``at``: one per run of
    bytes that differ, none where they agree."""
    built = rom[at : at + len(data)]
    if built == data:
        return {}
    return {
        at + first: data[first:end]
        for first, end in _runs(len(data), lambda n: data[n] != built[n])
    }


#: The bit of a set's key that makes it an offset into the MSU-1 data file
#: beside the ROM, in its other bits, rather than a ROM offset. Both stay
#: below it: a file row's bits reach :data:`yi_tools.msu.LIMIT`.
DATA_FILE = 1 << 31


def to_data_file(patches: Mapping[int, bytes]) -> dict[int, bytes]:
    """``patches`` by offset into the data file, keyed as a set holds them."""
    return {DATA_FILE | offset: data for offset, data in patches.items()}


def in_data_file(patches: Mapping[int, bytes]) -> dict[int, bytes]:
    """The data file's patches of the set ``patches``, by offset into it."""
    return {key ^ DATA_FILE: data for key, data in patches.items() if key & DATA_FILE}


def in_rom(patches: Mapping[int, bytes]) -> dict[int, bytes]:
    """The ROM's patches of the set ``patches``."""
    return {key: data for key, data in patches.items() if not key & DATA_FILE}


class Gather:
    """One project's patch set, :attr:`patches`, kept between gathers: the
    built ROM's bytes and labels are read once, so a build makes a new one,
    and a file's tables again only when it, or a constants file they read,
    reads otherwise than at the last gather, so a change to anything else
    costs a read and no parse."""

    def __init__(self, tables: Iterable[SourceTable] = TABLES) -> None:
        self._tables = tuple(tables)
        #: Each table file, by the files its tables are read from.
        self._inputs: dict[Path, tuple[Path, ...]] = {}
        for table in self._tables:
            held = self._inputs.get(table.path, ())
            self._inputs[table.path] = tuple(dict.fromkeys([*held, *table.files]))
        #: The built ROM's bytes, its tables' label addresses, and the bytes
        #: its build's patches hold (:func:`read_held`).
        self._built: tuple[bytes, dict[str, int], frozenset[int]] | None = None
        #: Each table file's inputs as the last gather read them, and each of
        #: its tables' patches; ``None`` for tables that could not be
        #: previewed.
        self._files: dict[
            Path,
            tuple[tuple[bytes, ...], dict[SourceTable, dict[int, bytes]] | None],
        ] = {}
        self.patches: dict[int, bytes] = {}

    def gather(self, read: Callable[[Path], bytes], rom: Path | None) -> None:
        """Make :attr:`patches` the tables as ``read`` gives their files
        against the ROM at ``rom`` and its symbol files, less the bytes its
        build's patches hold (:func:`read_held`), or empty for no built ROM
        (``None``). A table that cannot be previewed leaves the
        set empty and raises :class:`PreviewError`, once for each reading
        of its file."""
        if rom is None:
            self._files = {}
            self.patches = {}
            return
        if self._built is None:
            self._built = (
                rom.read_bytes(),
                names_beside(rom, self._tables),
                read_held(rom),
            )
        built, names, holds = self._built
        refused = None
        for path, inputs in self._inputs.items():
            source = tuple(read(one) for one in inputs)
            held = self._files.get(path)
            if held is not None and held[0] == source:
                continue
            tables = [table for table in self._tables if table.path == path]
            given = dict(zip(inputs, source, strict=True))
            try:
                found = {
                    table: without(
                        source_patches(given.__getitem__, built, names, (table,)),
                        holds,
                    )
                    for table in tables
                }
            except asm_data.AsmDataError as error:
                found, refused = None, PreviewError(str(error))
                refused.__cause__ = error
            except PreviewError as error:
                found, refused = None, error
            self._files[path] = source, found
        refusing = any(found is None for _, found in self._files.values())
        self.patches = {} if refusing else self._laid(lambda table: True)
        if refused is not None:
            raise refused

    @property
    def drawn(self) -> dict[int, bytes]:
        """:attr:`patches` less the :data:`UNDRAWN` tables': the part a
        level's picture depends on."""
        if not self.patches:
            return {}
        return self._laid(lambda table: table not in UNDRAWN)

    def _laid(self, chosen: Callable[[SourceTable], bool]) -> dict[int, bytes]:
        """The patches of the ``chosen`` tables, none of whose files is
        refused."""
        return {
            at: run
            for _, found in self._files.values()
            for table, patches in found.items()
            if chosen(table)
            for at, run in patches.items()
        }

    def shown(self, table: SourceTable, patches: Mapping[int, bytes]) -> bytes | None:
        """``table``'s bytes as a load that carried ``patches`` read them:
        the built ROM's with ``patches`` written over; ``None`` while no
        built ROM has been read."""
        if self._built is None:
            return None
        rom, names, _ = self._built
        start, end = (names[name] for name in table.symbols)
        at = rom_offset(start)
        return patched(rom[at : at + end - start], at, patches)

    def tables_shown(
        self, tables: Iterable[SourceTable], patches: Mapping[int, bytes]
    ) -> tuple[bytes, ...] | None:
        """Each of ``tables``' bytes as :meth:`shown` gives them: two sets
        that give the same show those tables alike. ``None`` while no built
        ROM has been read."""
        if self._built is None:
            return None
        return tuple(self.shown(table, patches) for table in tables)


def patched(window: bytes, at: int, patches: Mapping[int, bytes]) -> bytes:
    """``window``, the ROM's bytes from offset ``at``, with each run of
    ``patches`` (by ROM offset) written over the part of it that falls
    inside. A data file's patch (:data:`DATA_FILE`) falls inside no ROM
    window."""
    end = at + len(window)
    data = bytearray(window)
    for offset, run in patches.items():
        low, high = max(offset, at), min(offset + len(run), end)
        if low < high:
            data[low - at : high - at] = run[low - offset : high - offset]
    return bytes(data)


def layer(patches: Mapping[int, bytes], over: Mapping[int, bytes]) -> dict[int, bytes]:
    """``patches`` with every run of ``over`` written over it, later winning
    where they overlap. A run wholly inside an earlier one is spliced into
    it, keeping its key; any other overlap trims the earlier run back to the
    bytes the later one leaves and adds the later one beside it."""
    out = dict(patches)
    for at, run in over.items():
        run = bytes(run)
        end = at + len(run)
        held = [
            (base, data)
            for base, data in out.items()
            if base < end and at < base + len(data)
        ]
        if len(held) == 1 and held[0][0] <= at and held[0][0] + len(held[0][1]) >= end:
            base, data = held[0]
            spliced = bytearray(data)
            spliced[at - base : end - base] = run
            out[base] = bytes(spliced)
            continue
        for base, data in held:
            del out[base]
            if base < at:
                out[base] = data[: at - base]
            if base + len(data) > end:
                out[end] = data[end - base :]
        out[at] = run
    return out
