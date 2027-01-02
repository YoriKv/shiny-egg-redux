"""Which byte of the palette blob fills each CGRAM entry of a level.

The editor draws a level from the CGRAM the game's own load leaves, which
says nothing of where a color came from. This is the cartridge's loader
ported to answer that: ``CODE_load_palettes`` walks a copy program of
``DATA_scene_palette_layout`` from a start index (:func:`program`,
:func:`writes`), and ``CODE_load_level_palettes`` and
``CODE_load_levelmode_0A_palettes`` fill the pointer slots its indirect
copies read from the level header (:func:`level_slots`). Another screen's
routine runs the same interpreter from its own start (:func:`screen_load`);
the bosses, the storybook and the pause screen copy from the blob in loops
of their own (:func:`copy_loop`), and the animation palettes every frame
(:func:`animations`). The programs, the pointer tables and the loops are
read from the source text (:func:`read_tables`), so an edit of them is
followed.

**Nothing is offered that the capture does not confirm**
(:func:`provenance`): an entry whose captured color is not the blob's word
at the modeled offset has no source. An animated row, a fade, a palette
changer, a boss's own palette each come back unsourced rather than as a
wrong edit. A match confirms the model was not contradicted; two offsets may
hold one color.

``docs/yi/scene-palettes.md`` is the loader; ``docs/editor/palettes.md`` the
design. Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.background import RAMP_LINES, fixed_colors
from shiny_egg.boss_palettes import BOSSES
from shiny_egg.header import (
    BACKGROUND_COLOR,
    BG1_PALETTE,
    BG1_TILESET,
    BG2_PALETTE,
    BG3_PALETTE,
    GRADIENT_COLORS,
    MODE_FIELD,
    SPRITE_PALETTE,
)
from shiny_egg.preview import PALETTE_BLOB
from shiny_egg.raster import bgr555, words
from yi_tools import asm_data, asm_lex
from yi_tools.emu import ram

#: Colors in a CGRAM row, and in CGRAM.
ROW = 16
COLORS = 256
#: A color's bytes.
WORD = 2

#: Where ``CODE_load_level_palettes`` starts the program, and where
#: ``CODE_load_levelmode_0A_palettes`` does, for a header of
#: :data:`LEVEL_MODE_0A`.
LEVEL_PROGRAM = 0x00
LEVEL_MODE_0A_PROGRAM = 0xD8
LEVEL_MODE_0A = 0x0A

#: A program's source word: the end, and the bit that makes the rest the
#: offset of a slot from :data:`SLOTS`.
END = 0xFFFF
INDIRECT = 0x8000
#: The direct page the pointer slots start at.
SLOTS = 0x10

#: The direct-page slots ``CODE_load_level_palettes`` fills.
BACKDROP = 0x10
BG1 = 0x12
BG2 = 0x14
BG3 = 0x16
SPRITE = 0x18
BG1_TAIL = 0x1A
YOSHI = 0x1C
#: The level-mode ``$0A`` loader's two.
MODE_0A_YOSHI = 0x10
MODE_0A_SPRITE = 0x12

#: The backdrop color a header's background color ``n`` selects is at
#: blob offset ``BACKDROPS + 2n``.
BACKDROPS = 0x130
#: :data:`BG1_TAIL` is the BG1 pointer plus this.
BG1_TAIL_STEP = 0x3C
#: ``CurrentWorld`` that reads ``DATA_bg1_dark_world_palette_ptrs``, as the
#: editor numbers worlds.
DARK_WORLD = 6

#: A gradient table's keyframes, bottom first: ``CODE_0890E7`` reads 24
#: words and ramps between each two over a segment of lines.
GRADIENT_KEYFRAMES = 24
SEGMENT = RAMP_LINES // (GRADIENT_KEYFRAMES - 1)

BANK00 = Path("YI/Banks/Bank00.asm")
BANK01 = Path("YI/Banks/Bank01.asm")
BANK0D = Path("YI/Banks/Bank0D.asm")
BANK0F = Path("YI/Banks/Bank0F.asm")
BANK10 = Path("YI/Banks/Bank10.asm")
BANK11 = Path("YI/Banks/Bank11.asm")
BANK17 = Path("YI/Banks/Bank17.asm")
#: ``!Define_YI_BonusID_*``: each bonus game's ``CurrentBonusGame``.
BONUS_IDS = Path("YI/Constants/BonusIDs.asm")
_BONUS_ID = "Define_YI_BonusID_"
#: The files the palette catalog is read from: the tables, then the blob.
SOURCES = (
    BANK00,
    BANK01,
    BANK0D,
    BANK0F,
    BANK10,
    BANK11,
    BANK17,
    BONUS_IDS,
    PALETTE_BLOB.path,
)

#: ``CODE_00BAEA``, the title screen's colors: the program it runs
#: (``LDX.w #$0026``), and the slots it fills from the variant's pointers in
#: ``DATA_00BAE2`` and ``DATA_00BAE6`` (X 0, or 2 once the final world is
#: open, ``docs/yi/mode7.md``): color 0 from the first, colors 1-15 and 17-31
#: from the same plus a color, 241-255 from the second.
TITLE_PROGRAM = 0x26
TITLE_BACKDROP = 0x10
TITLE_ROWS = 0x12
TITLE_TAIL = 0x14

#: The routines that copy a Mode 7 scene's colors from the blob into the
#: palette mirror themselves, by a key: Raphael's
#: (``CODE_load_levelmode_09_settings``), the giant Hookbill's
#: (``CODE_019291``) and the giant Baby Bowser's (``CODE_0DD69D``).
#: :func:`copy_loop` reads each.
MODE7_COPIES = {
    "raphael": (BANK01, "CODE_load_levelmode_09_settings"),
    "hookbill": (BANK01, "CODE_019291"),
    "bowser": (BANK0D, "CODE_0DD69D"),
}
#: The other routines that copy colors from the blob in a loop of their
#: own: the boss intro's message box (``CODE_0181FB``), the giant Baby
#: Bowser's colors as his room sets them on a return
#: (``init_bowser_room_kamek``), the storybook's sprite half
#: (``CODE_gm38_load_intro_cutscene``'s loop ``CODE_10DAF8``), the pause screen's
#: (``CODE_pause_generate_tilemap``), the mini-battles' colors 1-15 once
#: the opening message closes (``CODE_118216``'s loop ``CODE_11823C``) and the
#: stage clear score screen's (``CODE_01B9BA``).
OWN_COPIES = {
    "message_box": (BANK01, "CODE_0181FB"),
    "bowser_room": (BANK0D, "init_bowser_room_kamek"),
    "storybook": (BANK10, "CODE_10DAF8"),
    "pause": (BANK01, "CODE_pause_generate_tilemap"),
    "mini_battle": (BANK11, "CODE_11823C"),
    "score": (BANK01, "CODE_01B9BA"),
}

#: The routines that run a program of ``DATA_scene_palette_layout`` for a
#: screen that is not a level, by a key: the program starts where the routine's
#: last ``LDX.w #`` before it calls the interpreter says
#: (:func:`screen_load`).
SCREEN_LOADS = {
    "title": (BANK00, "CODE_00BAEA"),
    "boot": (BANK10, "CODE_gm00_ninpresents_prep"),
    "retry": (BANK0F, "CODE_gm13_prepare_retry_screen"),
    "cutscene": (BANK0F, "CODE_gm05_load_cutscene"),
    "world_map": (BANK00, "CODE_load_world_map_palettes"),
    "bonus": (BANK10, "CODE_gm2a_load_bonus_game"),
    "mini_battle": (BANK00, "CODE_load_yoshi_color_palette"),
}
#: The routines that write colors not from the blob over a screen's load
#: every few frames, and how many colors each of their stores to the
#: palette mirror writes, in order, from reading each: the title logo's
#: shimmer (``CODE_178809``), the bonus games' rotation of
#: ``DATA_10A20A`` and ``DATA_10A202`` (``CODE_10A21C``), and the number a
#: mini-battle's setup puts at CGRAM ``$C5`` (``CODE_118194``), which
#: ``CODE_1182DF`` steps as the battle runs. The colors they write over are
#: no screen's (:func:`run_over`).
RUN_OVER = {
    "title": (BANK17, "CODE_178809", (1,)),
    "bonus": (BANK10, "CODE_10A21C", (9, 4)),
    "mini_battle": (BANK11, "CODE_118194", (1,)),
}
#: The interpreter's two entries a screen's routine reaches it by.
_INTERPRETER = re.compile(
    r"\s*(?:JMP\.w\s+CODE_load_palettes|JSL\.l\s+CODE_00BB05)\s*", re.IGNORECASE
)
_LOAD_START = re.compile(r"\s*LDX\.w\s+#\$([0-9A-Fa-f]+)\s*", re.IGNORECASE)
_SCENE_ROW = re.compile(r"\s*LDX\.b\s+#\$([0-9A-Fa-f]+)\s*", re.IGNORECASE)
_INIT_SCENE = re.compile(r"\s*JSL\.l\s+CODE_init_scene_regs\s*", re.IGNORECASE)

#: ``CODE_load_world_map_palettes``' slots: color 0 from
#: ``DATA_00BB0B``'s word of the world, the rest from its four of
#: ``DATA_00BB17``.
MAP_SLOTS = (0x10, 0x12, 0x14, 0x16, 0x18)
#: ``CODE_gm2a_load_bonus_game``'s slots from its four tables, by
#: ``CurrentBonusGame``, and the one from ``DATA_yoshi_palette_ptrs``.
BONUS_SLOTS = (0x10, 0x12, 0x14, 0x16)
BONUS_YOSHI = 0x18
#: ``CODE_load_yoshi_color_palette``'s one slot, from
#: ``DATA_yoshi_palette_ptrs``: the mini-battles' Yoshi row.
MINI_BATTLE_YOSHI = 0x10

#: ``DATA_map_active_yoshi_color_ptr``, a label of the blob each map Yoshi
#: palette, and the label after it: ``CODE_17C6EC`` copies
#: :data:`MAP_YOSHI_RUN` colors from one to CGRAM ``$CD``, and from another
#: to ``$DD`` (``docs/yi/world-map.md`` §5).
MAP_YOSHI_POINTERS = (BANK17, "DATA_map_active_yoshi_color_ptr", "CODE_17C6EC")
MAP_YOSHI_RUN = 3

#: Each table :func:`read_tables` reads, by its field: its file, its label
#: and the label after it.
_TABLES = {
    "layout": (BANK00, "DATA_scene_palette_layout", "DATA_bg1_palette_ptrs"),
    "bg1": (BANK00, "DATA_bg1_palette_ptrs", "DATA_bg1_dark_world_palette_ptrs"),
    "bg1_dark": (
        BANK00,
        "DATA_bg1_dark_world_palette_ptrs",
        "DATA_bg2_palette_ptrs",
    ),
    "bg2": (BANK00, "DATA_bg2_palette_ptrs", "DATA_bg3_palette_ptrs"),
    "bg3": (BANK00, "DATA_bg3_palette_ptrs", "DATA_sprite_palette_ptrs"),
    "sprite": (BANK00, "DATA_sprite_palette_ptrs", "DATA_yoshi_palette_ptrs"),
    "yoshi": (BANK00, "DATA_yoshi_palette_ptrs", "CODE_load_level_palettes"),
    "levelmode_index": (
        BANK01,
        "DATA_levelmode_index",
        "CODE_gm0c_level_fadein_and_name",
    ),
    "scene_layouts": (
        BANK00,
        "DATA_scene_layout_indices",
        "DATA_reg_mirror_mapping",
    ),
    "scene_registers": (
        BANK00,
        "DATA_scene_register_layout",
        "CODE_init_scene_regs",
    ),
    "header_bits": (BANK10, "DATA_header_bit_length", "CODE_unpack_level_header"),
    "title": (BANK00, "DATA_00BAE2", "DATA_00BAE6"),
    "title_tail": (BANK00, "DATA_00BAE6", "CODE_00BAEA"),
    "map_backdrops": (BANK00, "DATA_00BB0B", "DATA_00BB17"),
    "map_rows": (BANK00, "DATA_00BB17", "CODE_load_world_map_palettes"),
    "bonus_0": (BANK10, "DATA_109A88", "DATA_109A94"),
    "bonus_1": (BANK10, "DATA_109A94", "DATA_109AA0"),
    "bonus_2": (BANK10, "DATA_109AA0", "DATA_109AAC"),
    "bonus_3": (BANK10, "DATA_109AAC", "DATA_109AB8"),
}
#: Those of :data:`_TABLES` that are words.
_WORD_TABLES = {
    "bg1",
    "bg1_dark",
    "bg2",
    "bg3",
    "sprite",
    "yoshi",
    "scene_layouts",
    "title",
    "title_tail",
    "map_backdrops",
    "map_rows",
    "bonus_0",
    "bonus_1",
    "bonus_2",
    "bonus_3",
}
#: The bonus games' tables, in :data:`BONUS_SLOTS`' order.
_BONUS_TABLES = ("bonus_0", "bonus_1", "bonus_2", "bonus_3")
_GRADIENTS = "DATA_bg_gradient_ptrs"
_GRADIENT_ROW = re.compile(r"\s*dw\s+(\w+)>>16\s*,\s*(\w+)\s*(?:;.*)?")
#: The byte of a ``DATA_scene_register_layout`` row that, set, has
#: ``CODE_init_scene_regs`` move the backdrop color to CGRAM entry
#: :data:`ROW` and the fixed color, and make entry 0 black.
_MOVES_BACKDROP = 4
#: The PPU registers a ``DATA_scene_register_layout`` row sets, one a byte
#: from its sixth on, in ``DATA_reg_mirror_mapping``'s order: BGMODE, BG1SC
#: to BG3SC, BG12NBA, BG34NBA, W12SEL, W34SEL, WOBJSEL, TM, TS, TMW, TSW,
#: CGWSEL and CGADSUB.
ROW_REGISTERS = (
    0x2105,
    0x2107,
    0x2108,
    0x2109,
    0x210B,
    0x210C,
    0x2123,
    0x2124,
    0x2125,
    0x212C,
    0x212D,
    0x212E,
    0x212F,
    0x2130,
    0x2131,
)
_ROW_REGISTERS_START = 5
#: A ``DATA_scene_register_layout`` row's length.
ROW_BYTES = _ROW_REGISTERS_START + len(ROW_REGISTERS)


def row_offset(register: int) -> int:
    """The byte of a ``DATA_scene_register_layout`` row that sets the PPU
    register ``register``."""
    return _ROW_REGISTERS_START + ROW_REGISTERS.index(register)


#: The bytes of a row that are BGMODE, TM, TS and CGADSUB.
#: ``CODE_irq_normal_level_mode`` puts the last three and BGMODE back every
#: frame for the level area (``docs/yi/bg23-rendering.md`` §3).
BG_MODE = row_offset(0x2105)
_MAIN_SCREEN, _SUB_SCREEN, _COLOR_MATH = (
    row_offset(register) for register in (0x212C, 0x212D, 0x2131)
)
#: BGMODE's mode bits, the mode a level's BG2 and BG3 draw 16x16 cells in,
#: and the bit of each layer's 16x16 tiles; TM's, TS's and CGADSUB's bit
#: of each layer.
_MODE_BITS = 0x07
CELL_MODE = 1
_CELLS = {2: 0x20, 3: 0x40}
_SCREEN_BITS = {2: 0x02, 3: 0x04}


@dataclass(frozen=True)
class PaletteTables:
    """What the loader reads besides the blob, as the source has it. Every
    pointer is a blob offset."""

    #: ``DATA_scene_palette_layout``.
    layout: bytes
    bg1: tuple[int, ...]
    bg1_dark: tuple[int, ...]
    bg2: tuple[int, ...]
    bg3: tuple[int, ...]
    sprite: tuple[int, ...]
    yoshi: tuple[int, ...]
    #: ``DATA_levelmode_index``, ``DATA_scene_layout_indices`` and
    #: ``DATA_scene_register_layout``: a level mode's scene row.
    levelmode_index: bytes
    scene_layouts: tuple[int, ...]
    scene_registers: bytes
    #: ``DATA_header_bit_length``.
    header_bits: bytes
    #: Each gradient table, for background color :data:`GRADIENT_COLORS` up.
    gradients: tuple[int, ...]
    #: Each map Yoshi palette, from :data:`MAP_YOSHI_POINTERS`.
    map_yoshi: tuple[int, ...]
    #: ``DATA_00BAE2`` and ``DATA_00BAE6``: the title screen's pointers, a
    #: word a variant (:data:`TITLE_PROGRAM`).
    title: tuple[int, ...]
    title_tail: tuple[int, ...]
    #: ``DATA_00BB0B`` and ``DATA_00BB17``: each world's map colors, a word
    #: and four words a world (:data:`MAP_SLOTS`).
    map_backdrops: tuple[int, ...]
    map_rows: tuple[int, ...]
    #: Each of :data:`MODE7_COPIES`' and :data:`OWN_COPIES`' copies
    #: (:func:`copy_loop`).
    copies: Mapping[str, tuple[Copy, ...]]
    #: Each bonus game's pointers, by ``CurrentBonusGame``
    #: (:data:`BONUS_SLOTS`).
    bonus: tuple[tuple[int, ...], ...]
    #: Each bonus game's name, by ``CurrentBonusGame`` halved, from its
    #: ``!Define_YI_BonusID_`` define: ``FlipCards`` is "Flip Cards".
    bonus_names: tuple[str, ...]
    #: Each of :data:`SCREEN_LOADS`' programs (:func:`screen_load`).
    screens: Mapping[str, ScreenLoad]
    #: The CGRAM entries :data:`RUN_OVER`'s routines write over, by screen.
    run_over: Mapping[str, frozenset[int]]
    #: Each animation palette's copies, by its header value
    #: (:func:`animations`).
    animations: tuple[tuple[Animated, ...], ...]
    #: Where each run of a boss's palette starts, by the palette's title
    #: (:data:`~shiny_egg.boss_palettes.BOSSES`).
    bosses: Mapping[str, tuple[int, ...]]


def header_bits(read: Callable[[Path], bytes]) -> bytes:
    """:attr:`PaletteTables.header_bits` alone."""
    path, start, end = _TABLES["header_bits"]
    return asm_data.run(read(path).decode("utf-8"), start, end, path.as_posix()).data


def read_tables(read: Callable[[Path], bytes]) -> PaletteTables:
    """The tables, each file as ``read`` gives it."""
    texts: dict[Path, str] = {}

    def text(path: Path) -> str:
        if path not in texts:
            texts[path] = read(path).decode("utf-8")
        return texts[path]

    found: dict[str, object] = {}
    for key, (path, start, end) in _TABLES.items():
        data = asm_data.run(text(path), start, end, path.as_posix()).data
        found[key] = words(data) if key in _WORD_TABLES else data
    blob = PALETTE_BLOB.run(text(PALETTE_BLOB.path), {})
    gradients = tuple(blob.labels[name] for name in _gradient_labels(text(BANK01)))
    path, start, end = MAP_YOSHI_POINTERS
    map_yoshi = tuple(
        _in_blob(blob, name, MAP_YOSHI_RUN, start)
        for name in asm_data.label_words(text(path), start, end, path.as_posix())
    )
    copies = {
        key: copy_loop(text(path), routine, blob)
        for key, (path, routine) in (MODE7_COPIES | OWN_COPIES).items()
    }
    bosses = {
        palette.title: tuple(
            _in_blob(blob, run.label, run.skip // WORD + run.colors, boss.name)
            + run.skip
            for run in palette.runs
        )
        for boss in BOSSES
        for palette in boss.palettes
    }
    bonus = tuple(zip(*(found.pop(key) for key in _BONUS_TABLES), strict=True))
    screens = {
        key: screen_load(text(path), routine)
        for key, (path, routine) in SCREEN_LOADS.items()
    }
    return PaletteTables(
        **found,
        gradients=gradients,
        map_yoshi=map_yoshi,
        copies=copies,
        bonus=bonus,
        bonus_names=_bonus_names(text(BONUS_IDS), len(bonus)),
        screens=screens,
        run_over={
            key: run_over(text(path), routine, counts)
            for key, (path, routine, counts) in RUN_OVER.items()
        },
        animations=animations(text(BANK01), blob),
        bosses=bosses,
    )


_LOAD_X = re.compile(r"\s*LDA\.l\s+(\w+),x\s*", re.IGNORECASE)
_MIRROR = re.compile(
    r"\s*STA\.l\s+YI_Global_PaletteMirror\[\$([0-9A-Fa-f]+)\]\.LowByte,x\s*"
)
#: A store to the palette mirror by its address, under a data bank of
#: ``$70``: ``STA.w $702002,x``.
_MIRROR_ADDRESS = re.compile(r"\s*STA\.[wl]\s+\$70([0-9A-Fa-f]{4}),x\s*")
#: The palette mirror's first byte in the SuperFX RAM, and its size.
MIRROR = ram.gsuram("EXRAM_YI_Global_PaletteMirror")
_COUNT_UP = re.compile(r"\s*CPX\.[bw]\s+#\$([0-9A-Fa-f]+)\s*")
_COUNT_DOWN = re.compile(r"\s*LDX\.[bw]\s+#\$([0-9A-Fa-f]{1,4})\s*")
#: The branch back that ends a copy loop, counted up or down.
_LOOP_END = re.compile(r"\s*B(?:CC|PL)\.b\s+\w+\s*", re.IGNORECASE)
_END = re.compile(r"\s*(?:RTS|RTL)\b.*")


def _routine_code(text: str, routine: str) -> Iterator[str]:
    """Each line of ``text`` after the label ``routine``, its code alone;
    raises unless ``text`` has the routine."""
    found = asm_lex.label_lines(text, routine)
    if not found:
        raise ValueError(f"the source has no routine {routine}")
    for line in text[found[0] :].splitlines()[1:]:
        yield asm_lex.code(line)


def copy_loop(text: str, routine: str, blob: asm_data.Run) -> tuple[Copy, ...]:
    """The colors ``routine`` of ``text`` copies from the blob to the palette
    mirror in its first loop over X that does: each ``LDA.l`` of a blob label
    ``,x`` stored to ``YI_Global_PaletteMirror[$n]``, or to the mirror's
    address, a copy of a row from CGRAM entry ``n``, as many colors as the
    loop runs -- up to a ``CPX #``, or down from an ``LDX #`` to 0. The
    loop ends at its branch back."""
    sources: list[tuple[int, int]] = []
    label = None
    count = None
    for code in _routine_code(text, routine):
        if _END.fullmatch(code) or (sources and _LOOP_END.fullmatch(code)):
            break
        if load := _LOAD_X.fullmatch(code):
            label = load[1]
        elif label is not None and (entry := _mirror_entry(code)) is not None:
            sources.append((_in_blob(blob, label, 1, routine), entry))
            label = None
        elif up := _COUNT_UP.fullmatch(code):
            count = int(up[1], 16) // WORD
        elif (down := _COUNT_DOWN.fullmatch(code)) and not sources:
            count = int(down[1], 16) // WORD + 1
    if not sources or count is None:
        raise ValueError(f"{routine} copies no colors from the blob in a loop")
    return tuple(Copy(offset, False, entry, 1, count) for offset, entry in sources)


def _mirror_entry(code: str) -> int | None:
    """The CGRAM entry a store of ``code`` to the palette mirror starts at,
    ``None`` for any other line."""
    if named := _MIRROR.fullmatch(code):
        return int(named[1], 16)
    if (address := _MIRROR_ADDRESS.fullmatch(code)) is not None:
        at = int(address[1], 16) - MIRROR
        if 0 <= at < WORD * COLORS:
            return at // WORD
    return None


@dataclass(frozen=True)
class ScreenLoad:
    """How a screen's routine runs the palette program: where it starts,
    and the scene ``CODE_init_scene_regs`` is given after it (``X``), whose
    row may move the backdrop color (:func:`moves_scene_backdrop`); ``None``
    for none."""

    start: int
    scene: int | None


def screen_load(text: str, routine: str) -> ScreenLoad:
    """How ``routine`` of ``text`` runs the palette program: the last
    ``LDX.w #`` before it reaches the interpreter (``JMP.w
    CODE_load_palettes`` or ``JSL.l CODE_00BB05``), and the ``LDX.b #``
    before the first ``JSL.l CODE_init_scene_regs`` after, up to its
    return."""
    start = None
    loaded = None
    row = None
    for code in _routine_code(text, routine):
        if loaded is None:
            if given := _LOAD_START.fullmatch(code):
                start = int(given[1], 16)
            elif _INTERPRETER.fullmatch(code):
                if start is None:
                    raise ValueError(f"{routine} runs the palettes from no LDX.w #")
                loaded = start
                if code.strip().upper().startswith("JMP"):
                    return ScreenLoad(loaded, None)
            continue
        if _END.fullmatch(code) or code.strip().upper().startswith("JML"):
            break
        if given := _SCENE_ROW.fullmatch(code):
            row = int(given[1], 16)
        elif _INIT_SCENE.fullmatch(code):
            return ScreenLoad(loaded, row)
    if loaded is None:
        raise ValueError(f"{routine} does not run the palette program")
    return ScreenLoad(loaded, None)


_MIRROR_STORE = re.compile(
    r"\s*STA\.l\s+YI_Global_PaletteMirror\[\$([0-9A-Fa-f]+)\]\.LowByte(?:,x)?\s*"
)


def run_over(text: str, routine: str, counts: Sequence[int]) -> frozenset[int]:
    """The CGRAM entries ``routine`` of ``text`` writes: from each of its
    stores to ``YI_Global_PaletteMirror[$n]`` up to its return, ``n`` on,
    as many as ``counts`` says for the store; raises unless it has as many
    stores as ``counts``."""
    firsts = []
    for code in _routine_code(text, routine):
        if _END.fullmatch(code):
            break
        if store := _MIRROR_STORE.fullmatch(code):
            firsts.append(int(store[1], 16))
    if len(firsts) != len(counts):
        raise ValueError(
            f"{routine} stores to the palette mirror {len(firsts)} times, "
            f"not {len(counts)}"
        )
    return frozenset(
        first + n
        for first, count in zip(firsts, counts, strict=True)
        for n in range(count)
    )


def moves_scene_backdrop(scene: int | None, tables: PaletteTables) -> bool:
    """Whether ``CODE_init_scene_regs`` given ``scene`` moves the backdrop
    color to CGRAM entry :data:`ROW` and makes entry 0 black."""
    if scene is None:
        return False
    row = tables.scene_layouts[scene // WORD]
    return tables.scene_registers[row + _MOVES_BACKDROP] != 0


def _backdrop_moved(found: Sequence[Write]) -> tuple[Write, Write]:
    """The writes that move ``found``'s backdrop color to entry :data:`ROW`
    and make entry 0 black."""
    backdrop = last_writes(found)[0]
    return Write(ROW, backdrop.slot, backdrop.offset), Write(0, None, None)


def screen_writes(load: ScreenLoad, tables: PaletteTables) -> tuple[Write, ...]:
    """Every color a screen's load writes, in order: its program, then the
    backdrop's move where its scene makes one."""
    found = writes(program(tables.layout, load.start))
    if moves_scene_backdrop(load.scene, tables):
        found += _backdrop_moved(found)
    return found


def map_slots(tables: PaletteTables, world: int) -> dict[int, int]:
    """The slots ``CODE_load_world_map_palettes`` fills for ``world``, 1 to
    6."""
    index = world - 1
    rows = len(MAP_SLOTS) - 1
    pointers = (
        tables.map_backdrops[index],
        *tables.map_rows[rows * index : rows * (index + 1)],
    )
    return dict(zip(MAP_SLOTS, pointers, strict=True))


def bonus_slots(tables: PaletteTables, game: int) -> dict[int, int]:
    """The slots ``CODE_gm2a_load_bonus_game`` fills from its tables for
    ``CurrentBonusGame`` ``game`` (a word index, halved): all but Yoshi's,
    :data:`BONUS_YOSHI`."""
    return dict(zip(BONUS_SLOTS, tables.bonus[game], strict=True))


# -- the animation palettes ------------------------------------------------------

#: ``DATA_animation_palette_ptr``, a routine a header Animation Palette
#: value, and the label after it.
ANIMATION_ROUTINES = (BANK01, "DATA_animation_palette_ptr", "CODE_anim_pal_00_noop")


@dataclass(frozen=True)
class Cycle:
    """A run of colors an animation palette routine copies from the blob to
    the palette mirror each frame, one of several frames: from the blob
    labels the Bank01 pointer table ``frames`` names in order, or, with a
    ``count``, from the blob label ``frames`` and each ``step`` bytes on.
    ``skip`` bytes into a frame, ``colors`` colors go to CGRAM entry
    ``entry`` on. A routine that steps its index before it first copies
    starts at table entry ``first``; one that picks a frame from a BCD timer
    in ``timer`` (from, to) shows only the frames its digits reach."""

    frames: str
    colors: int
    entry: int
    count: int = 0
    step: int = 0
    skip: int = 0
    first: int = 0
    timer: tuple[int, int] = ()


#: Each run the animation routines copy, as reading each routine gives it
#: (``docs/editor/palettes.md`` cites them): the frames it picks from, the
#: colors it copies (``CODE_copy_anim_palette_row``'s ``$0E`` halved, or the
#: loop's bound) and where (its ``X`` halved, or the mirror address).
CYCLES = {
    # CODE_anim_pal_01_random_cycle
    "random": Cycle("DATA_01C47F", 13, 0x43),
    # CODE_anim_pal_02_dir_aware_cycle: 4 frames of 3, 6 bytes apart.
    "walk": Cycle("DATA_5FA190", 3, 0x05, count=4, step=6),
    # CODE_anim_pal_03_globalframe_cycle: 4 rows of 16.
    "row7": Cycle("DATA_5FCCEA", 16, 0x70, count=4, step=0x20),
    # CODE_01C584
    "row7_tail": Cycle("DATA_01C574", 15, 0x71),
    # CODE_01C5C1: 8 frames of 8, 16 bytes apart.
    "row7_head": Cycle("DATA_5FDA00", 8, 0x71, count=8, step=0x10),
    # CODE_01C5F2, CODE_01C644, CODE_01C968: 13 colors to row 4 ...
    "row4": Cycle("DATA_01C634", 13, 0x43),
    # ... and CODE_01C644: the next 6 to row 0.
    "row4_row0": Cycle("DATA_01C634", 6, 0x02, skip=0x1A),
    # CODE_01C611
    "row5": Cycle("DATA_01C5EA", 4, 0x53),
    # CODE_01C682
    "row5_b": Cycle("DATA_01C67A", 4, 0x53),
    # CODE_01C6BB: one color to entries 1 and 9.
    "flicker_1": Cycle("DATA_01C6AB", 1, 0x01),
    "flicker_9": Cycle("DATA_01C6AB", 1, 0x09),
    # CODE_01C702
    "row5_c": Cycle("DATA_01C6FA", 4, 0x53),
    # CODE_01C728, CODE_01C783: the index steps from 0 before the first
    # copy.
    "fade_in": Cycle("DATA_01C718", 3, 0x01, first=1),
    "fade_out": Cycle("DATA_01C773", 3, 0x01, first=1),
    # CODE_01C7F2, by the BG3 palette's parity.
    "bg3_even": Cycle("DATA_01C7D2", 3, 0x01),
    "bg3_odd": Cycle("DATA_01C7E2", 3, 0x01),
    # CODE_01C85D, by the BG2 palette's parity: a frame's first 8 or its
    # last 8.
    "bg2_even": Cycle("DATA_01C836", 8, 0x68),
    "bg2_odd": Cycle("DATA_01C836", 8, 0x64, skip=0x10),
    # CODE_01C897
    "row0": Cycle("DATA_01C88F", 3, 0x05),
    # CODE_01C8CB
    "row4_tail": Cycle("DATA_01C8B3", 7, 0x49),
    # CODE_01C912 from CODE_01C906 and CODE_01C955: 16 steps of 4, 8
    # bytes apart, picked by the BCD timer $0B79 from $0320 to $0520.
    "sweep": Cycle("DATA_5FF95E", 4, 0x00, count=16, step=8, timer=(0x320, 0x520)),
    "sweep_b": Cycle("DATA_5FF9DE", 4, 0x00, count=16, step=8, timer=(0x320, 0x520)),
}

#: When a run copies only under a header: a run's condition.
BG1_TILESET_LOW = "BG1 Tileset's low three bits 0"
BG1_TILESET_8 = "BG1 Tileset $08"
BG1_TILESET_NOT_8 = "any other BG1 Tileset"
BG3_EVEN = "an even BG3 Palette"
BG3_ODD = "an odd BG3 Palette"
BG2_EVEN = "an even BG2 Palette"
BG2_ODD = "an odd BG2 Palette"
#: Whether a header's fields meet each condition, ``""`` none
#: (:meth:`Animated.copies`).
_MEETS: dict[str, Callable[[Sequence[int]], bool]] = {
    "": lambda fields: True,
    BG1_TILESET_LOW: lambda fields: fields[BG1_TILESET] & 7 == 0,
    BG1_TILESET_8: lambda fields: fields[BG1_TILESET] == 8,
    BG1_TILESET_NOT_8: lambda fields: fields[BG1_TILESET] != 8,
    BG3_EVEN: lambda fields: fields[BG3_PALETTE] % 2 == 0,
    BG3_ODD: lambda fields: fields[BG3_PALETTE] % 2 == 1,
    BG2_EVEN: lambda fields: fields[BG2_PALETTE] % 2 == 0,
    BG2_ODD: lambda fields: fields[BG2_PALETTE] % 2 == 1,
}

#: The runs each routine of ``DATA_animation_palette_ptr`` copies, its
#: calls' included, each with the header it needs (empty for none).
ANIMATIONS: dict[str, tuple[tuple[str, str], ...]] = {
    "CODE_anim_pal_00_noop": (),
    "CODE_anim_pal_01_random_cycle": (("random", ""),),
    "CODE_anim_pal_02_dir_aware_cycle": (("walk", ""),),
    "CODE_anim_pal_03_globalframe_cycle": (("row7", ""),),
    "CODE_01C584": (("row7_tail", ""),),
    "CODE_01C5BE": (
        ("row4", BG1_TILESET_LOW),
        ("row4_row0", BG1_TILESET_LOW),
        ("row7_head", ""),
    ),
    "CODE_01C5F2": (("row7_head", ""), ("row4", ""), ("row5", "")),
    "CODE_01C62D": (("row7_head", ""), ("row4", ""), ("row5", "")),
    "CODE_01C682": (("row5_b", ""),),
    "CODE_01C6BB": (("flicker_1", ""), ("flicker_9", "")),
    "CODE_01C702": (("row5_c", ""),),
    "CODE_01C728": (("fade_in", ""),),
    "CODE_01C783": (("fade_out", ""),),
    "CODE_01C7F2": (("bg3_even", BG3_EVEN), ("bg3_odd", BG3_ODD)),
    "CODE_01C84E": (
        ("row5_c", BG1_TILESET_8),
        ("row5", BG1_TILESET_NOT_8),
        ("bg2_even", BG2_EVEN),
        ("bg2_odd", BG2_ODD),
    ),
    "CODE_01C897": (("row0", ""),),
    "CODE_01C8CB": (("row4_tail", ""), ("row7_head", "")),
    "CODE_01C906": (
        ("row5_c", BG1_TILESET_8),
        ("row5", BG1_TILESET_NOT_8),
        ("bg2_even", BG2_EVEN),
        ("bg2_odd", BG2_ODD),
        ("sweep", ""),
    ),
    "CODE_01C955": (
        ("row5_c", ""),
        ("row4_tail", ""),
        ("row7_head", ""),
        ("sweep_b", ""),
    ),
    "CODE_01C968": (
        ("walk", ""),
        ("bg2_even", BG2_EVEN),
        ("bg2_odd", BG2_ODD),
        ("row4", ""),
    ),
}


@dataclass(frozen=True)
class Animated:
    """One run of an animation palette, resolved: each frame's first color's
    blob offset, distinct, in the order the routine first reaches them."""

    cycle: str
    frames: tuple[int, ...]
    colors: int
    entry: int
    #: The header it needs, in words; empty for none.
    when: str

    def copies(self, fields: Sequence[int]) -> bool:
        """Whether the run copies under a header of ``fields``; a condition
        :data:`_MEETS` does not know is a :class:`KeyError`."""
        return _MEETS[self.when](fields)


def animations(text: str, blob: asm_data.Run) -> tuple[tuple[Animated, ...], ...]:
    """Each header Animation Palette value's runs, by the routine
    ``DATA_animation_palette_ptr`` of Bank01's ``text`` names for it."""
    path, start, end = ANIMATION_ROUTINES
    routines = asm_data.label_words(text, start, end, path.as_posix())
    out = []
    for routine in routines:
        if routine not in ANIMATIONS:
            raise ValueError(f"{start} names {routine}, whose colors are not read")
        out.append(
            tuple(
                _animated(text, blob, name, when) for name, when in ANIMATIONS[routine]
            )
        )
    return tuple(out)


def _animated(text: str, blob: asm_data.Run, name: str, when: str) -> Animated:
    cycle = CYCLES[name]
    if cycle.count:
        first = _in_blob(blob, cycle.frames, cycle.count * cycle.step // WORD, name)
        steps = _timer_steps(cycle) if cycle.timer else range(cycle.count)
        starts = [first + cycle.step * frame for frame in steps]
    else:
        starts = blob_pointers(text, cycle.frames, blob)
    frames = tuple(dict.fromkeys(start + cycle.skip for start in starts[cycle.first :]))
    for frame in frames:
        if frame + WORD * cycle.colors > len(blob.data):
            raise ValueError(f"{cycle.frames} names a frame past {PALETTE_BLOB.start}")
    return Animated(name, frames, cycle.colors, cycle.entry, when)


#: The bits of a timer's distance from its start that pick a frame, and
#: how far that distance is shifted into a byte offset (``CODE_01C912``'s
#: ``AND.w #$FFE0 : LSR : LSR``).
_TIMER_MASK = 0xFFE0
_TIMER_SHIFT = 2


def _timer_steps(cycle: Cycle) -> list[int]:
    """The frames a BCD timer from ``cycle.timer``'s start to its end
    picks, in order: its distance from the start is taken as binary, so the
    digits skip some."""
    start, end = cycle.timer
    found: dict[int, None] = {}
    for count in range(start, end):
        if any((count >> shift) & 0xF > 9 for shift in (0, 4, 8, 12)):
            continue
        offset = ((count - start) & _TIMER_MASK) >> _TIMER_SHIFT
        found[offset // cycle.step] = None
    return list(found)


_POINTER = re.compile(r"(\w+)(?:\+\$([0-9A-Fa-f]+))?")


def blob_pointers(text: str, table: str, blob: asm_data.Run) -> list[int]:
    """The blob offsets the ``dw`` table ``table`` of ``text`` names, each a
    blob label or a label plus ``$n``, up to its first other line."""
    found = asm_lex.table(text, table, "dw")
    if not found:
        raise ValueError(f"the source has no pointer table {table}")
    out = []
    for written in found:
        pointer = _POINTER.fullmatch(written)
        if pointer is None:
            raise ValueError(f"{table} names {written!r}, not a blob label")
        out.append(_in_blob(blob, pointer[1], 1, table) + int(pointer[2] or "0", 16))
    return out


def title_slots(tables: PaletteTables, variant: int) -> dict[int, int]:
    """The slots ``CODE_00BAEA`` fills for the title screen's ``variant``
    (0, or 1 once the final world is open) before :data:`TITLE_PROGRAM`."""
    first = tables.title[variant]
    return {
        TITLE_BACKDROP: first,
        TITLE_ROWS: first + WORD,
        TITLE_TAIL: tables.title_tail[variant],
    }


def _bonus_names(text: str, games: int) -> tuple[str, ...]:
    """Each bonus game's name from its define, by its ``CurrentBonusGame``;
    raises unless the defines name each of ``games`` once."""
    names: dict[int, str] = {}
    for name, value in asm_data.defines(text, BONUS_IDS.as_posix()).items():
        if name.startswith(_BONUS_ID):
            words_of = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name.removeprefix(_BONUS_ID))
            names[value // WORD] = words_of
    if sorted(names) != list(range(games)):
        raise ValueError(f"{BONUS_IDS.as_posix()} does not name {games} bonus games")
    return tuple(names[game] for game in range(games))


def _in_blob(blob: asm_data.Run, name: str, colors: int, table: str) -> int:
    """The blob offset of label ``name``, which ``table`` points at for a run
    of ``colors``; raises unless the run lies inside the blob."""
    at = blob.labels.get(name)
    if at is None or at + WORD * colors > len(blob.data):
        raise ValueError(
            f"{table} names {name}, not {colors} colors inside {PALETTE_BLOB.start}"
        )
    return at


def _gradient_labels(text: str) -> list[str]:
    """The labels ``DATA_bg_gradient_ptrs`` names, a ``dw L>>16,L`` row each,
    up to the first line that is not one."""
    found = asm_lex.label_lines(text, _GRADIENTS)
    if not found:
        raise ValueError(f"{BANK01.as_posix()} has no label {_GRADIENTS}")
    names = []
    for line in text[found[0] :].splitlines()[1:]:
        row = _GRADIENT_ROW.fullmatch(line)
        if row is None:
            break
        if row[1] != row[2]:
            raise ValueError(f"a row of {_GRADIENTS} names {row[1]} and {row[2]}")
        names.append(row[1])
    if not names:
        raise ValueError(f"{_GRADIENTS} has no rows")
    return names


@dataclass(frozen=True)
class Copy:
    """One entry of a copy program: ``rows`` of ``colors`` from
    ``source``, the first to CGRAM entry ``destination`` and each next row a
    CGRAM row on."""

    #: A blob offset, or the direct-page slot whose pointer is the offset.
    source: int
    slot: bool
    destination: int
    rows: int
    colors: int


def program(layout: bytes, start: int) -> tuple[Copy, ...]:
    """The copies of the program at byte ``start`` of ``layout``, up to its
    end word."""
    copies = []
    at = start
    while (source := int.from_bytes(layout[at : at + WORD], "little")) != END:
        size = layout[at + 3]
        copies.append(
            Copy(
                SLOTS + (source & ~INDIRECT) if source & INDIRECT else source,
                bool(source & INDIRECT),
                layout[at + 2],
                size >> 4,
                size & 0x0F,
            )
        )
        at += 4
    return tuple(copies)


@dataclass(frozen=True)
class Write:
    """A color a load writes: the CGRAM entry, and the blob offset it
    reads, or the offset from ``slot``'s pointer; ``None`` for a color not
    read from the blob."""

    entry: int
    slot: int | None
    offset: int | None


def writes(copies: Sequence[Copy]) -> tuple[Write, ...]:
    """Every color ``copies`` write, in the order they write them: the
    source runs on through a copy and the destination steps a row a row."""
    out = []
    for copy in copies:
        read = 0 if copy.slot else copy.source
        for row in range(copy.rows):
            for column in range(copy.colors):
                out.append(
                    Write(
                        copy.destination + row * ROW + column,
                        copy.source if copy.slot else None,
                        read,
                    )
                )
                read += WORD
    return tuple(out)


def last_writes(found: Sequence[Write]) -> dict[int, Write]:
    """Each CGRAM entry's last write."""
    return {write.entry: write for write in found}


def resolved(found: Sequence[Write], slots: Mapping[int, int]) -> list[int | None]:
    """Each CGRAM entry's blob offset, ``None`` where nothing writes it: the
    last write wins, a slot's offsets from its pointer in ``slots``."""
    out: list[int | None] = [None] * COLORS
    for write in found:
        if write.offset is None:
            out[write.entry] = None
            continue
        base = 0 if write.slot is None else slots[write.slot]
        out[write.entry] = base + write.offset
    return out


def level_program(fields: Sequence[int]) -> int:
    """The program a level header's load runs."""
    mode_0a = fields[MODE_FIELD] == LEVEL_MODE_0A
    return LEVEL_MODE_0A_PROGRAM if mode_0a else LEVEL_PROGRAM


def moves_backdrop(fields: Sequence[int], tables: PaletteTables) -> bool:
    """Whether ``CODE_init_scene_regs``, run after the palettes for a level
    header's mode, moves the backdrop color to CGRAM entry :data:`ROW` and
    makes entry 0 black. Level mode ``$0A`` sets its scene before its
    palettes, so never."""
    mode = fields[MODE_FIELD]
    if mode == LEVEL_MODE_0A:
        return False
    return moves_scene_backdrop(tables.levelmode_index[mode], tables)


@dataclass(frozen=True)
class SceneLayers:
    """How a level mode's scene row draws Layers 2 and 3: BGMODE, the main
    and sub screens' layers and the layers color math applies to."""

    bg_mode: int
    main: int
    sub: int
    math: int

    def cells(self, layer: int) -> bool:
        """Whether ``layer`` (2 or 3) is drawn in 16x16 cells of BG mode 1:
        a word's four characters N, N+1, N+16 and N+17, 4bpp for Layer 2
        and 2bpp for Layer 3. Mode 2 makes BG3 the offset-per-tile table."""
        return (
            self.bg_mode & _MODE_BITS == CELL_MODE and self.bg_mode & _CELLS[layer] != 0
        )

    def on_main(self, layer: int) -> bool:
        return self.main & _SCREEN_BITS[layer] != 0

    def on_sub(self, layer: int) -> bool:
        return self.sub & _SCREEN_BITS[layer] != 0

    def mixed(self, layer: int) -> bool:
        """Whether color math applies to ``layer``'s pixels."""
        return self.math & _SCREEN_BITS[layer] != 0


def scene_layers(fields: Sequence[int], tables: PaletteTables) -> SceneLayers:
    """What a level header's mode's row of ``DATA_scene_register_layout``
    (through ``DATA_levelmode_index``) sets for the level area. The BG3
    tileset's action byte may change the screens after it
    (:meth:`shiny_egg.tilemap_catalog.LevelTables.bg3_behavior`)."""
    row = tables.scene_layouts[tables.levelmode_index[fields[MODE_FIELD]] // WORD]
    registers = tables.scene_registers
    return SceneLayers(
        registers[row + BG_MODE],
        registers[row + _MAIN_SCREEN],
        registers[row + _SUB_SCREEN],
        registers[row + _COLOR_MATH],
    )


def level_writes(fields: Sequence[int], tables: PaletteTables) -> tuple[Write, ...]:
    """Every color a level header's load writes, in order: its program,
    then the backdrop's move (:func:`moves_backdrop`)."""
    found = writes(program(tables.layout, level_program(fields)))
    if moves_backdrop(fields, tables):
        found += _backdrop_moved(found)
    return found


def level_slots(
    fields: Sequence[int], world: int, yoshi: int, tables: PaletteTables
) -> dict[int, int]:
    """The pointer slots a level header's load fills, in ``world`` (1 to
    6) with Yoshi color ``yoshi``."""
    if fields[MODE_FIELD] == LEVEL_MODE_0A:
        return {
            MODE_0A_YOSHI: tables.yoshi[yoshi],
            MODE_0A_SPRITE: tables.sprite[fields[SPRITE_PALETTE]],
        }
    bg1 = (tables.bg1_dark if world == DARK_WORLD else tables.bg1)[fields[BG1_PALETTE]]
    return {
        BACKDROP: BACKDROPS + WORD * fields[BACKGROUND_COLOR],
        BG1: bg1,
        BG2: tables.bg2[fields[BG2_PALETTE]],
        BG3: tables.bg3[fields[BG3_PALETTE]],
        SPRITE: tables.sprite[fields[SPRITE_PALETTE]],
        BG1_TAIL: bg1 + BG1_TAIL_STEP,
        YOSHI: tables.yoshi[yoshi],
    }


def yoshi_slot(fields: Sequence[int]) -> int:
    """The slot a level header's program reads Yoshi's colors through."""
    return MODE_0A_YOSHI if fields[MODE_FIELD] == LEVEL_MODE_0A else YOSHI


def modelled(
    fields: Sequence[int], world: int, yoshi: int, tables: PaletteTables
) -> list[int | None]:
    """Each CGRAM entry's blob offset as a level header's load writes it."""
    found = level_writes(fields, tables)
    return resolved(found, level_slots(fields, world, yoshi, tables))


def word(blob: bytes, offset: int) -> int:
    """The color at ``offset`` of the blob."""
    if not 0 <= offset <= len(blob) - WORD:
        raise IndexError(f"blob offset {offset:#x} is outside its {len(blob):#x}")
    return int.from_bytes(blob[offset : offset + WORD], "little")


def provenance(
    fields: Sequence[int],
    world: int,
    blob: bytes,
    cgram: bytes,
    tables: PaletteTables,
) -> list[int | None]:
    """Each CGRAM entry's blob offset, as :func:`modelled` for a level
    header in ``world``, kept where ``cgram`` holds the blob's word there.
    Yoshi's row is the first Yoshi palette the capture confirms whole; with
    none, it has no source."""
    entries = last_writes(level_writes(fields, tables))
    yoshi_entries = [
        entry for entry, write in entries.items() if write.slot == yoshi_slot(fields)
    ]
    chosen = None
    for yoshi in range(len(tables.yoshi)):
        found = _confirmed(modelled(fields, world, yoshi, tables), blob, cgram)
        if chosen is None:
            chosen = found
        if all(found[entry] is not None for entry in yoshi_entries):
            return found
    assert chosen is not None
    for entry in yoshi_entries:
        chosen[entry] = None
    return chosen


def _confirmed(
    offsets: list[int | None], blob: bytes, cgram: bytes
) -> list[int | None]:
    return [
        offset
        if offset is not None
        and word(blob, offset) == int.from_bytes(cgram[2 * at : 2 * at + 2], "little")
        else None
        for at, offset in enumerate(offsets)
    ]


def gradient_table(background: int, tables: PaletteTables) -> int:
    """The blob offset of the gradient table background color
    ``background`` selects."""
    if background < GRADIENT_COLORS:
        raise ValueError(f"background color ${background:02X} is no gradient")
    return tables.gradients[background - GRADIENT_COLORS]


def gradient_provenance(
    background: int, blob: bytes, gradient: bytes, tables: PaletteTables
) -> list[int | None]:
    """Each keyframe's blob offset, bottom first, kept where the fixed
    color ``gradient`` (:attr:`LevelSnapshot.gradient`) streams on the
    keyframe's line is the keyframe's word: the bottom line, then a
    :data:`SEGMENT` of lines up for each next."""
    table = gradient_table(background, tables)
    lines = fixed_colors(gradient)
    found: list[int | None] = []
    for key in range(GRADIENT_KEYFRAMES):
        offset = table + WORD * key
        value = word(blob, offset)
        color = bgr555(value)
        line = lines[len(lines) - 1 - SEGMENT * key]
        found.append(offset if line == color else None)
    return found
