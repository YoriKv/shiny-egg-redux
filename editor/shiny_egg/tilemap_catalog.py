"""Every file under ``assets/Tilemaps/``: what it is, which screens load it,
and where.

:func:`catalogue` lists one :class:`TilemapFile` per tilemap file. The facts
come from the project's own source, read as :mod:`shiny_egg.graphics_catalog`
reads it (and with :mod:`shiny_egg.asset_loading`'s readers):

- **Which slot a file has**: the ``dl`` entries of
  ``DATA_lz2_compressed_gfx_ptrs`` after the graphics name a label
  ``Banks/Bank57.asm`` ``incbin``\\ s under ``Tilemaps/``. The slot is the
  file number every loader uses. The title screen's five uncompressed files
  are named in :data:`RAW`.
- **Which screens load it** (:class:`Scene`): a level's BG2 and BG3, through
  ``DATA_bg2_tilemap_indices`` / ``DATA_bg2_tilemap_gfx_entries`` and
  ``DATA_bg3_tilemap_table``; and the scene programs of
  ``DATA_scene_gfx_layout`` that name a tilemap, directly or by a
  direct-page byte their loader or a per-variant table fills
  (:data:`SCENES`), and the states their own code brings them to after
  (:class:`Ending`: a mini-battle's result wallpaper). The code that passes
  a file number itself (:func:`shiny_egg.asset_loading.file_loaders`) names
  a file and nothing of where it lands, said in the words of
  :data:`LOADERS`.
- **What is not a tilemap**: the Mode 7 character sets
  :data:`MODE7_CHARACTERS` sit in the same table and folder and are left
  out: they are graphics files, in the graphics catalogue.
- **A tilemap the project added** (:data:`yi_tools.added_graphics.TILEMAP`)
  is listed from the records file
  (:data:`~shiny_egg.graphics_catalog.ADDED_RECORDS`) as the workspace or
  its view has it, as the graphics catalogue lists the added graphics
  files (:func:`catalogue_in`), after the cartridge's files
  (:func:`added_tilemap`).

Qt-free; ``docs/editor/tilemaps.md`` is the design.
"""

from __future__ import annotations

import enum
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from shiny_egg import palettes
from shiny_egg.asset_loading import (
    LOADER_FILES,
    MODE_PROGRAMS,
    TABLES_FILE,
    Joined,
    Loading,
    ProgramEntry,
    Reading,
    SliceEntry,
    direct_byte,
    file_loaders,
    level_direct_page,
    listing,
    loader_direct_page,
    loader_key,
    loading,
    program_files,
    run_data,
    stream_slots,
    text_from,
)
from shiny_egg.code_tilemaps import InCode
from shiny_egg.graphics_catalog import (
    ADDED_PURPOSE,
    ADDED_RECORDS,
    FIXED_PLACE,
    LZ2_TABLE,
    MODE7_CHARACTERS,
    GraphicsFile,
    added_records,
    by_slot,
    file_name,
    scene_entries,
)
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.header import BG2_TILESET, BG3_TILESET, MODE_FIELD
from shiny_egg.palette_map import PaletteTables
from shiny_egg.project import ASSETS_NAME, Project
from shiny_egg.workspace import Reads, saved
from yi_tools import asm_lex
from yi_tools.added_graphics import TILEMAP, AddedFile

#: The folder the catalogue lists, within the assets root.
FOLDER = PurePosixPath("Tilemaps")

#: The banks the catalogue reads, within the game folder.
BANKS = tuple(
    PurePosixPath(f"Banks/Bank{bank}.asm")
    for bank in ("00", "01", "02", "04", "06", "0C", "0F", "10", "11", "17", "57")
)
BANK00, BANK01 = BANKS[0], BANKS[1]

#: Where ``CODE_load_bg2_tilemap`` and ``CODE_load_bg3_tilemap`` write a
#: level's tilemaps, VRAM word addresses.
BG2_TILEMAP = 0x3800
BG3_TILEMAP = 0x3400
#: A ``DATA_bg2_tilemap_gfx_entries`` type that scrolls BG2 in waves
#: (``CODE_load_bg2_tilemap_wavy``).
WAVY = 0x04


class Kind(enum.Enum):
    """How a file's bytes are cells."""

    #: Two bytes a cell: the tile, palette, priority and flips.
    SCREEN = "tilemap"
    #: A byte a cell, the character: Mode 7's map.
    MODE7 = "Mode 7 map"

    @property
    def cell_bytes(self) -> int:
        return 2 if self is Kind.SCREEN else 1


class Group(enum.Enum):
    """What a file is for, as the window filters it."""

    LEVEL_BG2 = "Level BG2"
    LEVEL_BG3 = "Level BG3"
    LEVEL_SCENE = "Level scenes"
    WORLD_MAP = "World map"
    BONUS = "Bonus games"
    MINI_BATTLES = "Mini-battles"
    SCORE_AND_PAUSE = "Score and pause screens"
    TITLE = "Title screen"
    CUTSCENES = "Cutscenes"
    CREDITS = "Credits"
    BOSSES = "Bosses"
    UNUSED = "Unused"


@dataclass(frozen=True)
class Scene:
    """A screen as its load leaves VRAM: the scene program it runs, the file
    numbers in the direct page, the ``DATA_scene_register_layout`` row
    ``CODE_init_scene_regs`` copies (the entry of
    ``DATA_scene_layout_indices``, X halved) and the tilemaps written outside
    the program, by name, with their VRAM word addresses, in the order they
    are written."""

    #: In a person's words: "World 3's map".
    screen: str
    group: Group
    #: ``None`` for a screen that runs none: it loads its :attr:`slices` and
    #: :attr:`extra` over the level's graphics.
    program: int | None
    direct_page: tuple[tuple[int, int], ...]
    row: int
    placements: tuple[tuple[str, int], ...] = ()
    #: The ``DATA_scene_palette_layout`` program its colors come from, or
    #: ``None`` where the catalogue does not run it.
    palette: int | None = None
    #: For one variant of several: the screens said together, with ``{}``
    #: for the variants' words ("the world maps of worlds {}"), and its own.
    family: str = ""
    variant: str = ""
    #: A level's header fields and world, for a level's scene.
    fields: tuple[int, ...] | None = None
    world: int = 1
    #: What an HDMA table writes over the row part-way down the screen: each
    #: band's PPU registers with their values, top band first.
    bands: tuple[tuple[tuple[int, int], ...], ...] = ()
    #: The pointer slots its palette program's indirect copies read, each
    #: with its blob offset.
    palette_slots: tuple[tuple[int, int], ...] = ()
    #: For a Mode 7 scene, the palette catalogue's entry of its colors
    #: (:data:`shiny_egg.palettes.MODE7_FAMILY`), which its map is drawn
    #: under.
    colors: str = ""
    #: For a screen whose palette program the catalogue does not run here,
    #: the palette catalogue's entry of its whole CGRAM, which its layers
    #: are drawn under.
    screen_colors: str = ""
    #: For a screen that copies its colors in a loop of its own and has no
    #: palette catalog entry, the copies' key in
    #: :attr:`~shiny_egg.palette_map.PaletteTables.copies`.
    color_copies: str = ""
    #: What the screen's own code writes over its register row once it is
    #: loaded, each register with its value (:class:`Ending`).
    registers: tuple[tuple[int, int], ...] = ()
    #: The tilemaps in code (:mod:`shiny_egg.code_tilemaps`) it shows, by
    #: label.
    shows: tuple[str, ...] = ()
    #: For an :class:`Ending`, the screen a file's description says in its
    #: place: the variant's own.
    described: str = ""
    #: Where two layers read one tilemap, the layer each placement is shown
    #: on, by name: the first layer whose tilemap covers it otherwise.
    layers: tuple[tuple[str, int], ...] = ()
    #: Every character the screen's layers draw is written by its load, and
    #: nothing writes characters afterward: the picker offers only the
    #: load's (:func:`shiny_egg.tilemaps.offered_characters`).
    resident: bool = False
    #: The LZ2 graphics files written after its program, each file number
    #: with its VRAM word, in order (:func:`scene_loads`): the title's tile
    #: slots (:mod:`shiny_egg.title_tiles`).
    extra: tuple[tuple[int, int], ...] = ()
    #: The pieces of uncompressed graphics files its code writes, each the
    #: file's name, its first byte and length, and its VRAM word.
    slices: tuple[tuple[str, int, int, int], ...] = ()
    #: The VRAM kept for files loaded later than its program, each run's
    #: word with its byte length: a resident scene's picker offers its
    #: characters, whatever is there (the title's tile slots).
    reserved: tuple[tuple[int, int], ...] = ()

    def byte(self, number: int) -> int:
        """The file number program entry ``number`` names: itself, or the
        direct-page byte's for ``$F0`` up."""
        byte = direct_byte(number)
        return number if byte is None else dict(self.direct_page)[byte]


#: The screen ``CODE_gm05_load_cutscene`` loads.
OPENING = "the opening cutscene"


@dataclass(frozen=True)
class SceneSpec:
    """A screen other than a level that loads tilemaps (:data:`SCENES`)."""

    screen: str
    group: Group
    program: int
    #: The loader of :data:`shiny_egg.asset_loading.SCENES` whose immediates
    #: fill the direct page.
    loader: str
    #: The routine whose ``LDX.b #`` before ``JSL CODE_init_scene_regs``
    #: picks the register row; empty where no routine does, with that X.
    rows_routine: str
    row_x: int | None = None
    #: Per-variant tables: each label, the label after it, the first
    #: direct-page byte its variant's bytes fill, and how many.
    variants: tuple[tuple[str, str, int, int], ...] = ()
    #: Several variants said together, ``{}`` for their words.
    plural: str = ""
    #: Direct-page bytes set some other way.
    direct_page: tuple[tuple[int, int], ...] = ()
    placements: tuple[tuple[str, int], ...] = ()
    #: The palette program its loader runs (``LDX.w #`` before
    #: ``CODE_load_palettes``), where it is read.
    palette: int | None = None
    #: Per-variant tables of pointers the palette program's slots are filled
    #: from: each label, the label after it, the first slot it fills, and
    #: how many words a variant.
    palette_slots: tuple[tuple[str, str, int, int], ...] = ()
    #: HDMA tables that write the row's registers part-way down the screen:
    #: each label, the label after it, the first register a line writes,
    #: and how many.
    bands: tuple[tuple[str, str, int, int], ...] = ()
    #: :attr:`Scene.colors`.
    colors: str = ""
    #: :attr:`Scene.screen_colors`.
    screen_colors: str = ""
    #: The states its own code brings some variants to as the screen ends.
    endings: tuple[Ending, ...] = ()
    #: :attr:`Scene.layers`.
    layers: tuple[tuple[str, int], ...] = ()
    #: :attr:`Scene.resident`.
    resident: bool = False
    #: :attr:`Scene.shows`, one a variant; empty for none.
    shows: tuple[tuple[str, ...], ...] = ()
    #: :attr:`Scene.screen_colors`, one a variant; empty for one entry for
    #: all.
    variant_colors: tuple[str, ...] = ()


@dataclass(frozen=True)
class Ending:
    """A state a screen's code brings it to after its load, for the variants
    that reach it: a :class:`Scene` of its own for each
    (:func:`scenes`), the load's with its tilemaps placed and its registers
    set."""

    #: Said after the variant's screen: "as Yoshi wins".
    words: str
    variants: tuple[int, ...]
    placements: tuple[tuple[str, int], ...]
    #: :attr:`Scene.registers`.
    registers: tuple[tuple[int, int], ...]
    #: :attr:`Scene.shows`.
    shows: tuple[str, ...]


#: The mini-battles that are fought, by their entry of
#: ``DATA_bandit_minigame_init_ptrs``: against the Bandit, and between two
#: players, whose setup sets ``$10F2`` (``CODE_11810A`` for ``$0B``,
#: ``CODE_init_mini_battle_watermelon_spit_2p`` for ``$0A``). Entries 3, 7
#: and 8 start no battle (``docs/yi/level-data-engine.md``).
ONE_PLAYER_BATTLES = (0x00, 0x01, 0x02, 0x04, 0x05, 0x06, 0x09)
TWO_PLAYER_BATTLES = (0x0A, 0x0B)
#: A mini-battle's end (``CODE_bonus_game_state_dispatcher``):
#: ``CODE_119169`` writes the result wallpaper, LZ2 ``$9D`` when the winner
#: (``$10E6``) is Yoshi or player 1 and ``$9E`` otherwise, at VRAM word
#: ``$3C00``; ``CODE_1192B6`` then points BG2 at it, 32 by 32
#: (BG2SC ``$3C``); ``CODE_119305`` queues the banner
#: (``DATA_mini_battle_banner_offsets``).
RESULT_WALLPAPER = 0x3C00
_RESULT_BG2 = ((0x2108, 0x3C),)
MINI_BATTLE_ENDINGS = tuple(
    Ending(
        words, battles, ((f"LZ2 ${file:02X}", RESULT_WALLPAPER),), _RESULT_BG2, (label,)
    )
    for words, battles, file, label in (
        ("as Yoshi wins", ONE_PLAYER_BATTLES, 0x9D, "DATA_mini_battle_banner_you_win"),
        (
            "as the Bandit wins",
            ONE_PLAYER_BATTLES,
            0x9E,
            "DATA_mini_battle_banner_you_lose",
        ),
        (
            "as player 1 wins",
            TWO_PLAYER_BATTLES,
            0x9D,
            "DATA_mini_battle_banner_player_1_wins",
        ),
        (
            "as player 2 wins",
            TWO_PLAYER_BATTLES,
            0x9E,
            "DATA_mini_battle_banner_player_2_wins",
        ),
    )
)


#: The title screen's two versions: ``CODE_load_title_screen_gfx``,
#: ``CODE_1781A4`` and ``CODE_00BAEA`` pick one file and the colors each by
#: the same test, ``$011A`` = ``$80`` or the final world open. Its island is
#: a Mode 7 map ``CODE_1781A4`` copies to word ``$0800`` of the plane. Its
#: row puts BG1 and BG2 on one tilemap at ``$3C00``: BG1 shows the sky's
#: rows in 16x16 tiles, BG2 the logo's in 8x8 (its vertical scroll brings
#: them to the top). Its palette program is not run here: its colors are
#: its palette catalogue entry's. It is resident: the characters below the
#: sky's keep what the screen before left, and those past the logo's are
#: the nametable.
_TITLE = dict(
    group=Group.TITLE,
    program=0x004F,
    loader="CODE_load_title_screen_gfx",
    rows_routine="CODE_1781A4",
    resident=True,
)
#: The title's logo, on BG2 in both versions.
TITLE_LOGO = "DATA_0FFC80"
#: The title's two scenes, the day island's and the night one's.
TITLE_SCENE = "the title screen"
TITLE_FINAL_SCENE = "the title screen with World 6's sky"
#: The tilemaps in code each world's map shows: the tabs and its own top edge
#: on every one, World 3's and World 4's fort top on theirs, and what every
#: world shares on World 1's.
MAP_SHOWS = tuple(
    ("DATA_map_panel_world_tabs", f"DATA_map_panel_top_world_{world}", *own)
    for world, own in enumerate(
        (
            (
                "DATA_map_panel_middle_row",
                "DATA_map_closed_level_box_top",
                "DATA_map_closed_castle_box_top",
                "DATA_map_controls_tab_1",
                "DATA_mini_battle_menu_tab",
            ),
            (),
            ("DATA_map_panel_fort_top_world_3",),
            ("DATA_map_panel_fort_top_world_4",),
            (),
            (),
        ),
        1,
    )
)

#: The bonus games by ``CurrentBonusGame``, halved: the palette catalog's
#: entry of each, and the tilemaps in code it shows.
BONUS_COLORS = tuple(
    f"Bonus game: {name}"
    for name in (
        "Flip Cards",
        "Scratch And Match",
        "Drawing Lots",
        "Match Cards",
        "Roulette",
        "Slot Machine",
    )
)
BONUS_SHOWS = (
    (),
    (
        "DATA_scratch_and_match_card_1",
        "DATA_scratch_and_match_card_2",
        "DATA_scratch_and_match_score_1",
        "DATA_scratch_and_match_score_2",
        "DATA_scratch_and_match_score_3",
    ),
    *((),) * 4,
)

#: The registers the score and pause screens' code sets over the level's: mode
#: 1 with BG3 on top, BG1's tilemap at ``$6800`` and BG3's at ``$3400``,
#: BG1's characters at ``$7000`` and BG3's at ``$2000``. They say every one
#: their tilemaps are drawn by, so the row under them does not matter.
_OVER_A_LEVEL = (
    (0x2105, 0x09),
    (0x2107, 0x69),
    (0x2109, 0x34),
    (0x210B, 0x77),
    (0x210C, 0x02),
)
#: ``GFX_568000``'s piece both screens write BG3's characters from.
_SCORE_LETTERS = ("GFX_568000", 0x5000, 0x0800, 0x2800)
#: The screens that load over a level and place no tilemap file, only
#: tilemaps in code: the stage clear score screen, whose graphics
#: ``CODE_01B728`` queues and whose colors ``CODE_01B9BA`` copies, and the
#: pause screen (``CODE_pause_load_gfx``).
SCREENS: tuple[Scene, ...] = (
    Scene(
        "the score screen",
        Group.SCORE_AND_PAUSE,
        None,
        (),
        0,
        registers=_OVER_A_LEVEL,
        color_copies="score",
        slices=(
            _SCORE_LETTERS,
            ("GFX_520000", 0x1E00, 0x0100, 0x1000),
            ("GFX_520000", 0x1EC0, 0x0100, 0x1100),
        ),
        shows=(
            "DATA_score_screen_board",
            "DATA_score_screen_board_frame",
            "DATA_score_screen_sep_tiles",
            "DATA_points_separator_tiles",
        ),
    ),
    Scene(
        "the pause screen",
        Group.SCORE_AND_PAUSE,
        None,
        (),
        0,
        registers=_OVER_A_LEVEL,
        screen_colors=palettes.PAUSE_SCREEN,
        slices=(_SCORE_LETTERS,),
        extra=((0x4F, 0x2C00),),
        shows=("DATA_points_separator_tiles",),
    ),
)

#: The screens other than levels whose loads place tilemaps.
SCENES: tuple[SceneSpec, ...] = (
    SceneSpec(
        TITLE_SCENE,
        **_TITLE,
        direct_page=((0x10, 0x1F),),
        placements=(
            ("DATA_0FF800", 0x3C00),
            (TITLE_LOGO, 0x3E40),
            ("DATA_5F9800", 0x0800),
        ),
        colors=palettes.TITLE_ISLAND,
        screen_colors=palettes.TITLE_SCREEN,
        layers=(("DATA_0FF800", 1), (TITLE_LOGO, 2)),
    ),
    SceneSpec(
        TITLE_FINAL_SCENE,
        **_TITLE,
        direct_page=((0x10, 0x68),),
        placements=(
            ("DATA_5F9380", 0x3C00),
            (TITLE_LOGO, 0x3E40),
            ("DATA_5F9C00", 0x0800),
        ),
        colors=palettes.TITLE_ISLAND_FINAL,
        screen_colors=palettes.TITLE_SCREEN_FINAL,
        layers=(("DATA_5F9380", 1), (TITLE_LOGO, 2)),
    ),
    SceneSpec(
        OPENING,
        Group.CUTSCENES,
        0x0079,
        "CODE_gm05_load_cutscene",
        "CODE_gm05_load_cutscene",
        palette=0x50,
    ),
    SceneSpec(
        "the prologue",
        Group.CUTSCENES,
        0x0000,
        "CODE_gm38_load_intro_cutscene",
        "CODE_gm38_load_intro_cutscene",
        placements=(("LZ2 $A8", 0x3800), ("LZ2 $A9", 0x3400)),
    ),
    SceneSpec(
        "World {}'s map",
        Group.WORLD_MAP,
        0x00A2,
        "CODE_load_world_map_gfx",
        "CODE_gm20_prepare_overworld",
        plural="the world maps of worlds {}",
        variants=(
            ("DATA_00B3F4", "DATA_00B409", 0x10, 2),
            ("DATA_00B409", "CODE_load_world_map_gfx", 0x15, 8),
        ),
        # CODE_load_world_map_palettes.
        palette=0x6E,
        palette_slots=(
            ("DATA_00BB0B", "DATA_00BB17", 0x10, 1),
            ("DATA_00BB17", "CODE_load_world_map_palettes", 0x12, 4),
        ),
        # HDMA channel 7 (DATA_17A42E) writes BG1SC and BG2SC: the level
        # panel reads the row's, the map below it each world's two files.
        bands=(("DATA_17A433", "DATA_17A43A", 0x2107, 2),),
        shows=MAP_SHOWS,
    ),
    SceneSpec(
        "bonus game {}",
        Group.BONUS,
        0x00F3,
        "CODE_gm2a_load_bonus_game",
        "CODE_gm2a_load_bonus_game",
        plural="bonus games {}",
        variants=(
            ("DATA_109AB8", "DATA_109AC4", 0x10, 2),
            ("DATA_109AC4", "DATA_109AD0", 0x12, 2),
            ("DATA_109AD0", "DATA_109ADC", 0x14, 2),
        ),
        variant_colors=BONUS_COLORS,
        shows=BONUS_SHOWS,
    ),
    SceneSpec(
        "the mini-battle {}",
        Group.MINI_BATTLES,
        0x0122,
        "CODE_load_per_world_variant_gfx",
        "CODE_11801A",
        plural="the mini-battles {}",
        variants=(
            ("DATA_00B46E", "DATA_00B47A", 0x10, 1),
            ("DATA_00B47A", "DATA_00B486", 0x11, 1),
            ("DATA_00B486", "DATA_00B492", 0x12, 1),
            ("DATA_00B492", "CODE_load_per_world_variant_gfx", 0x13, 1),
        ),
        screen_colors=palettes.MINI_BATTLES,
        endings=MINI_BATTLE_ENDINGS,
    ),
    SceneSpec(
        "the credits",
        Group.CREDITS,
        0x01C3,
        "CODE_gm1b_load_credits",
        "CODE_gm1b_load_credits",
    ),
    SceneSpec(
        "level $6B, the one in level mode $0A",
        Group.LEVEL_SCENE,
        0x018A,
        "CODE_load_levelmode_0A_gfx",
        "CODE_load_levelmode_0A_gfx",
    ),
    SceneSpec(
        "Raphael the Raven's fight in 5-8",
        Group.BOSSES,
        0x0154,
        "CODE_load_levelmode_09_settings",
        # Its row is level mode $09's, through DATA_levelmode_index.
        "",
        row_x=0x16,
        colors=palettes.RAPHAEL,
    ),
)

#: The opening cutscene's frames, which its stork loads one at a time. The
#: phrase names the screen, so a frame the screen's program places too is not
#: said as the screen as well.
_FRAMES = (Group.CUTSCENES, "opening cutscene frames")
#: What the tilemaps each caller of the decompressors names
#: (:func:`shiny_egg.asset_loading.file_loaders`) are, by the label it is
#: said by (:func:`~shiny_egg.asset_loading.loader_key`): its routine where it
#: passes an immediate, the table it reads otherwise. Each a group and a
#: phrase, or ``None`` for one :data:`SCENES` places. A caller that names a
#: tilemap and is not here is refused by name.
LOADERS: dict[str, tuple[Group, str] | None] = {
    "DATA_00B3F4": None,
    "CODE_gm38_load_intro_cutscene": None,
    "CODE_01E88F": (
        Group.LEVEL_SCENE,
        "level mode $0A's BG2, loaded by code no level reaches",
    ),
    "CODE_key_from_boss_state_02_post_pickup_glow": (
        Group.BOSSES,
        "loaded into BG3 as a boss's key unlocks the door",
    ),
    "CODE_068362": (Group.BOSSES, "loaded into BG3 by a boss room's script"),
    "CODE_0181FB": (Group.BOSSES, "Hookbill the Koopa's fight, BG3"),
    "DATA_0CDA9A": (
        Group.BOSSES,
        "possibly shown over a boss room as Kamek appears",
    ),
    **dict.fromkeys(
        (
            "CODE_0FC2E8",
            "CODE_0FC34D",
            "CODE_0FC3C5",
            "CODE_0FC430",
            "CODE_0FC4BD",
            "CODE_0FC517",
            "CODE_0FC57A",
        ),
        _FRAMES,
    ),
    "DATA_10E5F6": (Group.CREDITS, "the credits' scenery, swapped in as they roll"),
    "CODE_119169": None,
    "DATA_mini_battle_score_tilemaps": (
        Group.MINI_BATTLES,
        "a mini-battle's score screen, BG3 in 8x8 tiles",
    ),
}
#: The files nothing can load: no table, scene program or loader names
#: them. A file only a header value no shipped level selects names (BG2
#: tileset $0C's, say) is not here: a level may select it.
UNUSED: dict[int, str] = {
    0xE2: "nothing loads it; a blank fill",
    0xE3: "nothing loads it; a blank fill",
}

#: The uncompressed files, by name: their kind and size in cells, as the
#: loader that copies them says (``CODE_1781A4``: the skies $480 bytes, the
#: logo $380, the islands 32 rows of 32 bytes).
RAW: dict[str, tuple[Kind, tuple[int, int]]] = {
    "DATA_0FF800": (Kind.SCREEN, (32, 18)),
    "DATA_5F9380": (Kind.SCREEN, (32, 18)),
    "DATA_0FFC80": (Kind.SCREEN, (32, 14)),
    "DATA_5F9800": (Kind.MODE7, (32, 32)),
    "DATA_5F9C00": (Kind.MODE7, (32, 32)),
}
#: Raphael's Mode 7 map: ``CODE_mode7_dma_tilemap`` writes 64 rows of 64.
MODE7_MAP = 0xBD
MODE7_MAP_SIZE = (64, 64)
#: The title screen's islands, each with the version that shows it.
ISLANDS = {
    "DATA_5F9800": "the title screen's island",
    "DATA_5F9C00": "the title screen's island once the final world is open",
}


@dataclass(frozen=True)
class TilemapFile:
    """One tilemap file under ``assets/Tilemaps/``."""

    #: Where it is, within the assets root: ``Tilemaps/DATA_5BFCA8.bin``.
    path: PurePosixPath
    #: How a window names it: ``LZ2 $BE``, or an uncompressed file's name.
    name: str
    #: Its slot in ``DATA_lz2_compressed_gfx_ptrs``; ``None`` uncompressed.
    id: int | None
    kind: Kind
    size: int
    group: Group
    #: What loads it, in a phrase a person reads.
    purpose: str
    #: The level BG2 and BG3 tilesets whose rows name it.
    bg2_tilesets: tuple[int, ...] = ()
    bg3_tilesets: tuple[int, ...] = ()
    #: The screens other than levels whose loads place it.
    scenes: tuple[Scene, ...] = ()
    #: The project added it (:func:`added_tilemap`): the cartridge has no
    #: stock file of it, and the overlay's raw form is the file.
    added: bool = False
    #: For a tilemap in code (:mod:`shiny_egg.code_tilemaps`), what it is;
    #: :attr:`path` is then its document's and its label, and no file.
    code: InCode | None = None

    @property
    def relative(self) -> Path:
        """Its path relative to the overlay: ``assets/Tilemaps/...bin``; for
        a tilemap in code, :attr:`InCode.key`, which is no file."""
        if self.code is not None:
            return self.code.key
        return Path(ASSETS_NAME, *self.path.parts)

    @property
    def cell_bytes(self) -> int:
        return self.kind.cell_bytes

    @property
    def cells(self) -> int:
        return self.size // self.cell_bytes


@dataclass(frozen=True)
class LevelTables:
    """What a level's tilemap loaders read: the BG2 file and its entry type
    by BG2 tileset, and the BG3 file and its action byte by BG3 tileset (0
    for none; tileset 0 loads none and has no action)."""

    bg2: tuple[tuple[int, int], ...]
    bg3: tuple[int, ...]
    bg3_actions: tuple[int, ...] = ()
    #: ``DATA_04FB6E`` to ``DATA_04FC6E``: the BG2 X, BG2 Y, BG3 X and BG3 Y
    #: scroll rates of each BG scroll setting
    #: (:func:`shiny_egg.parallax.rates`).
    scroll_rates: bytes = b""

    def bg3_off(self, tileset: int) -> bool:
        """Whether BG3 tileset ``tileset`` takes BG3 off the main and sub
        screens as the level loads: its row loads a file, so
        ``CODE_load_bg3_tilemap`` reaches its action byte (but for tileset
        :data:`BG3_COPIED`, which never does), and the byte sends it to
        ``CODE_01EAA0``: ``$FF``, or ``$88`` up, past the special routines."""
        return (
            bool(self.bg3[tileset])
            and tileset != BG3_COPIED
            and self.bg3_actions[tileset] >= BG3_OFF_ACTIONS
        )

    def bg3_behavior(self, tileset: int) -> str | None:
        """What BG3 tileset ``tileset`` does to a level's Layer 3 file
        besides drawing it, a phrase a person reads; ``None`` for a plain
        one, which draws the file as it is, scrolled by the BG scroll
        setting alone, once the level's tilemaps setting names it. Tileset
        0 loads no file. Else its row's action byte decides (``0`` leaves
        the screens, the scroll and the HDMA as the level mode has them),
        then :data:`BG3_BEHAVIORS`, what the code decides. A row whose file
        is 0 loads the setting's file, so it is plain where its action is
        (``docs/yi/advanced-level-settings.md``)."""
        if tileset == 0:
            return "draws no Layer 3 file"
        action = self.bg3_actions[tileset]
        if self.bg3_off(tileset):
            return "takes Layer 3 off the screen"
        if action >= BG3_SPECIAL_ACTIONS:
            return "runs a Layer 3 effect of its own"
        if action:
            return "splits Layer 3 into bands that scroll and show by their own rule"
        return BG3_BEHAVIORS.get(tileset)

    def bg3_plainest(self) -> int:
        """The lowest plain BG3 tileset (:meth:`bg3_behavior`): every plain
        one draws the same."""
        return next(
            one for one in range(len(self.bg3)) if self.bg3_behavior(one) is None
        )


#: The BG3 tileset whose tilemap ``CODE_load_bg3_tilemap`` copies to work
#: RAM and queues, skipping its action byte.
BG3_COPIED = 0x16
#: The least action byte of ``DATA_bg3_tilemap_table`` that takes BG3 off:
#: ``$80``-``$87`` are ``DATA_bg3_special_routine``'s.
BG3_OFF_ACTIONS = 0x88
#: The least action byte that runs a routine of
#: ``DATA_bg3_special_routine`` (water, mist, the sun) rather than an offset
#: into ``DATA_01E9AE``'s bands.
BG3_SPECIAL_ACTIONS = 0x80
#: The BG3 tilesets the code, not their row of ``DATA_bg3_tilemap_table``,
#: gives a behavior of their own, each a phrase a person reads
#: (``docs/yi/bg23-rendering.md``). Tileset ``$01`` has one too, and an
#: action byte besides.
BG3_BEHAVIORS = {
    0x01: "moves Layer 3 by itself as the level runs",
    # CODE_01C1D7 shakes BG3 with Layer 1.
    0x09: "shakes Layer 3 with Layer 1",
    # CODE_108C9A mirrors Layer 1 into BG3's tilemap as the camera moves.
    0x0A: "writes Layer 1 over Layer 3's tilemap as the camera moves",
    # CODE_load_bg3_tilemap copies the file to work RAM, not to VRAM.
    BG3_COPIED: "does not load the Layer 3 file to the screen",
    # CODE_04FE43: a frame count and an offset taken at the load.
    0x1A: "moves Layer 3 by itself as the level runs",
    # CODE_04FF06: BG3's position from $60B0 and $60B2.
    0x1C: "sets Layer 3's position by its own rule",
    # CODE_04FE43: BG3 on the camera plus an eighth of a frame count.
    0x2D: "moves Layer 3 by itself as the level runs",
}


def catalogue(project: Project) -> tuple[TilemapFile, ...]:
    """:func:`catalogue_in` of ``project`` as saved."""
    return catalogue_in(saved(project))


def catalogue_in(reads: Reads) -> tuple[TilemapFile, ...]:
    """Every file under ``assets/Tilemaps/`` of the project's assets root:
    the compressed ones by slot, then the uncompressed by name, then the
    tilemaps the records file declares as ``reads`` has it, a staged change
    included, by number (:func:`added_tilemap`). A file the source and the
    tables here do not account for is refused by name. The cartridge's
    files are read again only when the extraction or a source file they
    come from moves, the added ones only when the records do."""
    return _with_added(_read(reads.project)[0], reads.read_file(ADDED_RECORDS))


def level_tables(project: Project) -> LevelTables:
    """What ``project``'s level tilemap loaders read, as :func:`catalogue`."""
    return _read(project)[1]


def _read_catalogue(
    project: Project, texts: Mapping[PurePosixPath, str]
) -> tuple[tuple[TilemapFile, ...], LevelTables]:
    return _catalogue(listing(project.assets / FOLDER), texts, loading(project))


def _join_added(
    files: tuple[TilemapFile, ...], records: str
) -> tuple[TilemapFile, ...]:
    added = tuple(
        added_tilemap(one) for one in added_records(records) if one.kind is TILEMAP
    )
    return (*files, *added)


#: The cartridge's files and the level tables, and the files joined with
#: the added tilemaps.
_read = Reading((*BANKS, TABLES_FILE, *LOADER_FILES), _read_catalogue)
_with_added = Joined(_join_added)

#: The group an added tilemap is listed in, by its length: Layer 2's 32x64
#: words, Layer 3's 32x32 (``docs/yi/added-graphics.md``).
ADDED_GROUPS = {0x1000: Group.LEVEL_BG2, 0x800: Group.LEVEL_BG3}
assert set(ADDED_GROUPS) == set(TILEMAP.lengths)


def added_tilemap(one: AddedFile) -> TilemapFile:
    """The catalog's entry for the added tilemap ``one``: screen words of
    its length, at its number, named and pathed by
    :data:`~yi_tools.added_graphics.TILEMAP`, in the group of the layer its
    length is (:data:`ADDED_GROUPS`), its purpose its description or, with
    none, :data:`~shiny_egg.graphics_catalog.ADDED_PURPOSE`."""
    return TilemapFile(
        path=one.raw_relative,
        name=one.name,
        id=one.number,
        kind=Kind.SCREEN,
        size=one.length,
        group=ADDED_GROUPS[one.length],
        purpose=one.description or ADDED_PURPOSE,
        added=True,
    )


def by_name(files: Sequence[TilemapFile]) -> dict[str, TilemapFile]:
    return {one.name: one for one in files}


def tilemap_name(number: int) -> str:
    """Tilemap ``number`` as the catalog names it: ``LZ2 $D9`` for a row
    of the cartridge's table, ``Added tilemap $0109`` for an added one."""
    if number in TILEMAP.numbers:
        return TILEMAP.file_name(number)
    return file_name(LZ2_TABLE, number)


def not_deletable(file: TilemapFile) -> str | None:
    """Why Delete does not take ``file``, or ``None`` where it does: an LZ2
    file, whose stream a blank file shrinks to a few bytes, and a tilemap the
    project added, which Delete takes away. The title screen's uncompressed
    files sit at fixed places, so blanking one frees nothing, and a tilemap
    in code is no file."""
    if file.code is not None:
        return IN_CODE
    return None if file.id is not None else FIXED_PLACE


#: Why a tilemap in code is not deleted, duplicated or copied.
IN_CODE = "it is part of the game's code, not a file: edit its tiles instead"


# -- reading the source --------------------------------------------------------


def _data(texts: Mapping[PurePosixPath, str], start: str, end: str) -> bytes:
    """The bytes from label ``start`` to ``end`` in whichever bank holds it.
    A ``: dw LABEL`` pointer reads as zero: only offsets past it matter."""
    for text in texts.values():
        if asm_lex.label_lines(text, start):
            text = re.sub(r"[ \t]*:[ \t]*dw[ \t]+[A-Za-z_]\w*", "\n\tdw $0000", text)
            return run_data(text, start, end)
    raise GraphicsError(f"the source has no table {start}")


def _level_tables(texts: Mapping[PurePosixPath, str]) -> LevelTables:
    indices = _data(texts, "DATA_bg2_tilemap_indices", "DATA_bg2_tilemap_gfx_entries")
    entries = _data(texts, "DATA_bg2_tilemap_gfx_entries", "CODE_load_bg2_tilemap")
    bg2 = []
    for at in range(0, len(indices), 2):
        offset = indices[at] | indices[at + 1] << 8
        bg2.append((entries[offset + 1], entries[offset]))
    rows = _data(texts, "DATA_bg3_tilemap_table", "DATA_01E9AE")
    bg3 = [0] + [rows[at] | rows[at + 1] << 8 for at in range(0, len(rows) - 2, 3)]
    actions = [0] + [rows[at + 2] for at in range(0, len(rows) - 2, 3)]
    rates = _data(texts, "DATA_04FB6E", "DATA_04FC6E")
    return LevelTables(tuple(bg2), tuple(bg3), tuple(actions), rates)


def scene_row(texts: Mapping[PurePosixPath, str], routine: str) -> int:
    """The X ``routine`` passes ``CODE_init_scene_regs`` first: the last
    ``LDX.b #`` before the call."""
    text = text_from(texts, routine, "routine")
    call = text.index("JSL.l CODE_init_scene_regs")
    found = re.findall(r"LDX\.b\s+#\$([0-9A-Fa-f]{2})", text[:call])
    if not found:
        raise GraphicsError(f"{routine} sets no X before CODE_init_scene_regs")
    return int(found[-1], 16)


def _variants(
    texts: Mapping[PurePosixPath, str], spec: SceneSpec
) -> list[dict[int, int]]:
    """Each variant's direct-page bytes from ``spec``'s tables: as many as
    its shortest table holds."""
    tables = [
        (_data(texts, start, end), first, width)
        for start, end, first, width in spec.variants
    ]
    count = min(len(data) // width for data, _, width in tables)
    return [
        {
            first + at: data[variant * width + at]
            for data, first, width in tables
            for at in range(width)
        }
        for variant in range(count)
    ]


def _palette_slots(
    texts: Mapping[PurePosixPath, str], spec: SceneSpec
) -> list[tuple[tuple[int, int], ...]]:
    """Each variant's palette pointer slots from ``spec``'s tables: as many
    as its shortest table holds."""
    tables = [
        (_data(texts, start, end), first, words)
        for start, end, first, words in spec.palette_slots
    ]
    count = min(len(data) // (2 * words) for data, _, words in tables)
    return [
        tuple(
            (
                first + 2 * at,
                int.from_bytes(data[2 * (variant * words + at) :][:2], "little"),
            )
            for data, first, words in tables
            for at in range(words)
        )
        for variant in range(count)
    ]


def hdma_bands(
    texts: Mapping[PurePosixPath, str], start: str, end: str, register: int, width: int
) -> tuple[tuple[tuple[int, int], ...], ...]:
    """The bands of the HDMA table at ``start`` that writes ``width``
    registers from ``register`` a line: each band's registers with their
    values, to the table's end byte."""
    data = _data(texts, start, end)
    found = []
    at = 0
    while data[at]:
        if data[at] > 0x80:
            raise GraphicsError(f"{start} writes a line at a time: not read")
        values = data[at + 1 : at + 1 + width]
        found.append(tuple((register + n, value) for n, value in enumerate(values)))
        at += 1 + width
    return tuple(found)


def scenes(texts: Mapping[PurePosixPath, str], read: Loading) -> tuple[Scene, ...]:
    """Every screen of :data:`SCENES`, a :class:`Scene` per variant."""
    found = []
    for spec in SCENES:
        stored = read.set_by[(spec.program, spec.loader)]
        base = {byte: min(numbers) for byte, numbers in stored.items()}
        base.update(spec.direct_page)
        row = (
            spec.row_x if not spec.rows_routine else scene_row(texts, spec.rows_routine)
        )
        variants = _variants(texts, spec) if spec.variants else [{}]
        bands = tuple(
            band for table in spec.bands for band in hdma_bands(texts, *table)
        )
        slots = _palette_slots(texts, spec) if spec.palette_slots else None
        if slots is not None and len(slots) < len(variants):
            raise GraphicsError(
                f"{spec.palette_slots[0][0]} fills the palette of {len(slots)} "
                f"variants of {spec.screen.format('...')}, not {len(variants)}"
            )
        # Variants that load alike are one scene, said together.
        alike: dict[tuple, list[int]] = {}
        for number, variant in enumerate(variants):
            loads = (
                tuple(sorted({**base, **variant}.items())),
                () if slots is None else slots[number],
                tuple(number in ending.variants for ending in spec.endings),
                spec.shows[number] if spec.shows else (),
                spec.variant_colors[number]
                if spec.variant_colors
                else spec.screen_colors,
            )
            alike.setdefault(loads, []).append(number)
        for loads, numbers in alike.items():
            direct_page, palette_slots, ends, shows, screen_colors = loads
            if spec.group is Group.MINI_BATTLES:
                words = ", ".join(f"${number:02X}" for number in numbers)
            else:
                words = ", ".join(str(number + 1) for number in numbers)
            screen = (spec.screen if len(numbers) == 1 else spec.plural).format(words)
            loaded = Scene(
                screen,
                spec.group,
                spec.program,
                direct_page,
                row // 2,
                spec.placements,
                spec.palette,
                spec.plural,
                words if spec.variants else "",
                bands=bands,
                palette_slots=palette_slots,
                colors=spec.colors,
                screen_colors=screen_colors,
                layers=spec.layers,
                resident=spec.resident,
                shows=shows,
            )
            found.append(loaded)
            found += [
                replace(
                    loaded,
                    screen=f"{screen} {ending.words}",
                    placements=loaded.placements + ending.placements,
                    registers=ending.registers,
                    shows=ending.shows,
                    described=screen,
                )
                for ending, reached in zip(spec.endings, ends, strict=True)
                if reached
            ]
    return tuple(found)


def scene_loads(
    scene: Scene, files: Sequence[GraphicsFile], read: Loading
) -> list[tuple[ProgramEntry | SliceEntry, tuple[GraphicsFile | None, ...]]]:
    """Every file ``scene``'s load writes in order, as
    :func:`~shiny_egg.graphics_catalog.scene_entries` gives its program's,
    each direct-page byte the one number the scene puts there, then its
    :attr:`~Scene.slices`, each a :class:`~shiny_egg.asset_loading.SliceEntry`,
    and each of its :attr:`~Scene.extra` files as an LZ2 entry of its own. A
    slice's or extra file that ``files``, the graphics catalog, lacks raises
    :class:`GraphicsError`. The one walk of a scene's load: its drawing, its
    VRAM's files and its picker read it."""
    placed = {byte: [number] for byte, number in scene.direct_page}
    found: list[tuple[ProgramEntry | SliceEntry, tuple[GraphicsFile | None, ...]]] = []
    if scene.program is not None:
        found += scene_entries(files, read, scene.program, placed)

    def held(file: GraphicsFile | None, name: str) -> GraphicsFile:
        if file is None:
            raise GraphicsError(
                f"{scene.screen} loads {name}, which is not in the graphics catalog"
            )
        return file

    named = {one.path.stem: one for one in files} if scene.slices else {}
    for name, offset, length, word in scene.slices:
        file = held(named.get(name), name)
        found.append((SliceEntry(word, length, offset), (file,)))
    known = by_slot(files)
    for number, word in scene.extra:
        file = held(known.get((LZ2_TABLE, number)), file_name(LZ2_TABLE, number))
        found.append((ProgramEntry(number, False, word, None), (file,)))
    return found


def with_title_loads(
    files: Sequence[TilemapFile],
    extra: tuple[tuple[int, int], ...],
    reserved: tuple[tuple[int, int], ...],
) -> tuple[TilemapFile, ...]:
    """``files`` with every title scene (:func:`title_loaded`) given
    ``extra`` and ``reserved``."""
    return tuple(
        replace(
            one,
            scenes=tuple(title_loaded(scene, extra, reserved) for scene in one.scenes),
        )
        if any(scene.group is Group.TITLE for scene in one.scenes)
        else one
        for one in files
    )


def title_loaded(
    scene: Scene,
    extra: tuple[tuple[int, int], ...],
    reserved: tuple[tuple[int, int], ...],
) -> Scene:
    """``scene`` given ``extra`` and ``reserved`` where it is a title scene
    (:attr:`Group.TITLE`, :mod:`shiny_egg.title_tiles`); any other as it
    is."""
    if scene.group is not Group.TITLE:
        return scene
    return replace(scene, extra=extra, reserved=reserved)


def program_tilemaps(
    scene: Scene, read: Loading, tilemap_ids: frozenset[int]
) -> list[tuple[int, int]]:
    """Each tilemap ``scene``'s program writes, by file number, with its VRAM
    word address."""
    if scene.program is None:
        return []
    return [
        (scene.byte(entry.number), entry.destination)
        for entry in read.programs[scene.program]
        if not entry.lz16 and scene.byte(entry.number) in tilemap_ids
    ]


# -- a level's scene -----------------------------------------------------------


def level_tilemap_files(
    levels: LevelTables,
    fields: Sequence[int],
    tilemaps: Sequence[int | None] | None = None,
) -> tuple[int | None, int | None]:
    """The file numbers ``CODE_load_bg2_tilemap`` and
    ``CODE_load_bg3_tilemap`` decompress for a level whose header holds
    ``fields`` under its tilemaps setting ``tilemaps`` (Layer 2's file, then
    Layer 3's; ``None`` for the tileset's), ``None`` for a layer that loads
    none: BG3 tileset ``$00``, a tileset's Layer 3 file of 0, and both layers in the
    level modes with their own scene programs
    (:data:`~shiny_egg.asset_loading.MODE_PROGRAMS`), which ``CODE_01B118``
    skips them for (``docs/yi/advanced-level-settings.md``)."""
    if fields[MODE_FIELD] in MODE_PROGRAMS:
        return None, None
    bg2, bg3 = (None, None) if tilemaps is None else tilemaps
    if bg2 is None:
        bg2 = levels.bg2[fields[BG2_TILESET]][0]
    tileset = fields[BG3_TILESET]
    if bg3 is None:
        bg3 = levels.bg3[tileset]
    # Tileset $00 loads no file, setting or not; its row's file 0 is none.
    return bg2, (bg3 if tileset and bg3 else None)


def level_placements(
    levels: LevelTables,
    fields: Sequence[int],
    tilemaps: Sequence[int | None] | None = None,
) -> tuple[tuple[str, int], ...]:
    """The tilemaps a level whose header holds ``fields`` loads outside its
    scene program under its tilemaps setting ``tilemaps``, by name, with
    their VRAM word addresses: its BG2 file (``CODE_load_bg2_tilemap``) and
    its BG3 file (``CODE_load_bg3_tilemap``), as
    :func:`level_tilemap_files` gives them."""
    bg2, bg3 = level_tilemap_files(levels, fields, tilemaps)
    return tuple(
        (tilemap_name(number), address)
        for number, address in ((bg2, BG2_TILEMAP), (bg3, BG3_TILEMAP))
        if number is not None
    )


def level_scene(
    read: Loading,
    tables: PaletteTables,
    levels: LevelTables,
    fields: Sequence[int],
    world: int,
    screen: str,
    *,
    graphics: Sequence[int | None] | None,
    tilemaps: Sequence[int | None] | None = None,
) -> Scene:
    """The :class:`Scene` a level whose header holds ``fields`` loads in
    ``world`` under its graphics setting ``graphics`` and tilemaps setting
    ``tilemaps``: its scene program and direct page
    (:func:`shiny_egg.asset_loading.level_direct_page`), its level mode's
    register row (``DATA_levelmode_index``), and its BG2 and BG3 tilemaps
    where ``CODE_load_bg2_tilemap`` and ``CODE_load_bg3_tilemap`` write them
    (:func:`level_placements`)."""
    program, placed = level_direct_page(read, fields, world, graphics=graphics)
    return Scene(
        screen,
        Group.LEVEL_BG2,
        program,
        tuple(sorted((byte, min(numbers)) for byte, numbers in placed.items())),
        tables.levelmode_index[fields[MODE_FIELD]] // 2,
        level_placements(levels, fields, tilemaps),
        fields=tuple(fields),
        world=world,
    )


def level_tilemaps(
    files: Sequence[TilemapFile],
    read: Loading,
    levels: LevelTables,
    fields: Sequence[int],
    tilemaps: Sequence[int | None] | None = None,
) -> frozenset[TilemapFile]:
    """The files of ``files`` (:func:`catalogue`) a level whose header holds
    ``fields`` loads under its tilemaps setting ``tilemaps``: its BG2 and BG3
    tilemaps (:func:`level_placements`), or its mode's own (level mode
    ``$0A``'s BG2 file and program, ``$09``'s Mode 7 map)."""
    mode = fields[MODE_FIELD]
    names = {name for name, _ in level_placements(levels, fields, tilemaps)}
    offset = MODE_PROGRAMS.get(mode)
    if offset is not None:
        for lz16, numbers in program_files(
            read, offset, loader_direct_page(read, offset)
        ):
            if not lz16:
                names.update(tilemap_name(number) for number in numbers)
    return frozenset(one for one in files if one.name in names)


# -- the catalogue -------------------------------------------------------------


def _catalogue(
    held: tuple[tuple[PurePosixPath, int], ...],
    texts: Mapping[PurePosixPath, str],
    read: Loading,
) -> tuple[tuple[TilemapFile, ...], LevelTables]:
    slots = {
        path: slot.number
        for path, slot in stream_slots(texts, FOLDER).items()
        if slot.table == LZ2_TABLE
    }
    ids = frozenset(slots.values()) - MODE7_CHARACTERS
    levels = _level_tables(texts)
    every = scenes(texts, read)
    uses: dict[str, list[tuple[Group, str, str, str]]] = {}
    placed_in: dict[str, list[Scene]] = {}

    def use(name: str, group: Group, phrase: str, family="", variant="") -> None:
        uses.setdefault(name, []).append((group, phrase, family, variant))

    bg2: dict[int, list[int]] = {}
    for tileset, (number, _) in enumerate(levels.bg2):
        bg2.setdefault(number, []).append(tileset)
    bg3: dict[int, list[int]] = {}
    for tileset, number in enumerate(levels.bg3):
        if number:
            bg3.setdefault(number, []).append(tileset)
    for number, tilesets in bg2.items():
        wavy = any(levels.bg2[one][1] == WAVY for one in tilesets)
        phrase = _tilesets("BG2 tileset", tilesets) + (
            ", scrolled in waves" if wavy else ""
        )
        use(tilemap_name(number), Group.LEVEL_BG2, f"a level's BG2: {phrase}")
    for number, tilesets in bg3.items():
        use(
            tilemap_name(number),
            Group.LEVEL_BG3,
            f"a level's BG3: {_tilesets('BG3 tileset', tilesets)}",
        )
    for scene in every:
        names = [tilemap_name(n) for n, _ in program_tilemaps(scene, read, ids)]
        names += [name for name, _ in scene.placements]
        for name in dict.fromkeys(names):
            # An island is said as itself, not as the screen.
            if name not in ISLANDS:
                use(
                    name,
                    scene.group,
                    scene.described or scene.screen,
                    scene.family,
                    scene.variant,
                )
            placed_in.setdefault(name, []).append(scene)
    for name, phrase in ISLANDS.items():
        use(name, Group.TITLE, phrase)
    for one in file_loaders(texts):
        mine = [n for table, n in one.files if table == LZ2_TABLE and n in ids]
        if not mine:
            continue
        key = loader_key(one)
        if key not in LOADERS:
            raise GraphicsError(
                f"{key} loads {tilemap_name(mine[0])} ({one.where}), and the "
                f"tilemap catalog does not say what it is"
            )
        if LOADERS[key] is None:
            continue
        group, phrase = LOADERS[key]
        for number in mine:
            if LOADERS[key] is _FRAMES:
                said = uses.get(tilemap_name(number), [])
                said[:] = [one for one in said if one[1] != OPENING]
            if phrase not in [said[1] for said in uses.get(tilemap_name(number), [])]:
                use(tilemap_name(number), group, phrase)
    for number, phrase in UNUSED.items():
        use(tilemap_name(number), Group.UNUSED, phrase)

    files = []
    for path, size in held:
        number = slots.get(path)
        if number in MODE7_CHARACTERS:
            continue
        if number is None:
            known = RAW.get(path.stem)
            if known is None:
                raise GraphicsError(
                    f"{path} is in the assets root, and nothing in the source or "
                    f"the tilemap catalog says what it is"
                )
            name, kind = path.stem, known[0]
        else:
            name = tilemap_name(number)
            kind = Kind.MODE7 if number == MODE7_MAP else Kind.SCREEN
        said = uses.get(name)
        if not said:
            raise GraphicsError(
                f"{path} ({name}): nothing in the source or the tilemap "
                f"catalog loads it"
            )
        files.append(
            TilemapFile(
                path,
                name,
                number,
                kind,
                size,
                said[0][0],
                _purpose(said),
                tuple(bg2.get(number, ())) if number is not None else (),
                tuple(bg3.get(number, ())) if number is not None else (),
                tuple(placed_in.get(name, ())),
            )
        )
    files.sort(key=lambda one: (one.id is None, one.id or 0, one.name))
    return tuple(files), levels


def _tilesets(noun: str, tilesets: list[int]) -> str:
    plural = "s" if len(tilesets) > 1 else ""
    return f"{noun}{plural} {', '.join(f'${one:02X}' for one in tilesets)}"


def _purpose(said: list[tuple[Group, str, str, str]]) -> str:
    """The phrases in a line, each once, the variants of one screen said
    together: "the world maps of worlds 1, 2"."""
    families: dict[str, list[str]] = {}
    for _, _, family, variant in said:
        if family:
            families.setdefault(family, []).append(variant)
    phrases = []
    for _, phrase, family, _ in said:
        if family and len(set(families[family])) > 1:
            phrase = family.format(", ".join(dict.fromkeys(families[family])))
        phrases.append(phrase)
    return "; ".join(dict.fromkeys(phrases))
