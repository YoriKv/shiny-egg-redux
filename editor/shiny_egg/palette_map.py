"""Which byte of the palette blob fills each CGRAM entry of a level.

The editor draws a level from the CGRAM the game's own load leaves, which
says nothing of where a color came from. This is the cartridge's loader
ported to answer that: ``CODE_load_palettes`` walks a copy program of
``DATA_scene_palette_layout`` from a start index (:func:`program`,
:func:`writes`), and ``CODE_load_level_palettes`` and
``CODE_load_levelmode_0A_palettes`` fill the pointer slots its indirect
copies read from the level header (:func:`level_slots`). The program and
the pointer tables are read from the source text (:func:`read_tables`), so an
edit of them is followed.

**Nothing is offered that the capture does not confirm**
(:func:`provenance`): an entry whose captured color is not the blob's word
at the modelled offset has no source. An animated row, a fade, a palette
changer, a boss's own palette each come back unsourced rather than as a
wrong edit. A match confirms the model was not contradicted; two offsets may
hold one color.

``docs/yi/scene-palettes.md`` is the loader; ``docs/editor/palettes.md`` the
design. Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.background import RAMP_LINES, fixed_colors
from shiny_egg.header import (
    BACKGROUND_COLOR,
    BG1_PALETTE,
    BG2_PALETTE,
    BG3_PALETTE,
    GRADIENT_COLORS,
    MODE_FIELD,
    SPRITE_PALETTE,
)
from shiny_egg.preview import PALETTE_BLOB
from shiny_egg.raster import bgr555, words
from yi_tools import asm_data, asm_lex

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
BANK10 = Path("YI/Banks/Bank10.asm")
BANK17 = Path("YI/Banks/Bank17.asm")
#: The files the palette catalogue is read from: the tables, then the blob.
SOURCES = (BANK00, BANK01, BANK0D, BANK10, BANK17, PALETTE_BLOB.path)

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
}
_GRADIENTS = "DATA_bg_gradient_ptrs"
_GRADIENT_ROW = re.compile(r"\s*dw\s+(\w+)>>16\s*,\s*(\w+)\s*(?:;.*)?")
#: The byte of a ``DATA_scene_register_layout`` row that, set, has
#: ``CODE_init_scene_regs`` move the backdrop color to CGRAM entry
#: :data:`ROW` and the fixed color, and make entry 0 black.
_MOVES_BACKDROP = 4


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
    #: Each of :data:`MODE7_COPIES`' copies (:func:`copy_loop`).
    copies: Mapping[str, tuple[Copy, ...]]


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
        for key, (path, routine) in MODE7_COPIES.items()
    }
    return PaletteTables(
        **found, gradients=gradients, map_yoshi=map_yoshi, copies=copies
    )


_LOAD_X = re.compile(r"\s*LDA\.l\s+(\w+),x\s*", re.IGNORECASE)
_MIRROR = re.compile(
    r"\s*STA\.l\s+YI_Global_PaletteMirror\[\$([0-9A-Fa-f]+)\]\.LowByte,x\s*"
)
_COUNT_UP = re.compile(r"\s*CPX\.w\s+#\$([0-9A-Fa-f]+)\s*")
_COUNT_DOWN = re.compile(r"\s*LDX\.b\s+#\$([0-9A-Fa-f]+)\s*")
_END = re.compile(r"\s*(?:RTS|RTL)\b.*")


def copy_loop(text: str, routine: str, blob: asm_data.Run) -> tuple[Copy, ...]:
    """The colors ``routine`` of ``text`` copies from the blob to the palette
    mirror in one loop over X, before its first return: each ``LDA.l`` of a
    blob label ``,x`` stored to ``YI_Global_PaletteMirror[$n]`` a copy of a
    row from CGRAM entry ``n``, as many colors as the loop runs -- up to a
    ``CPX.w #``, or down from an ``LDX.b #`` to 0."""
    found = asm_lex.label_lines(text, routine)
    if not found:
        raise ValueError(f"the source has no routine {routine}")
    sources: list[tuple[int, int]] = []
    label = None
    count = None
    for line in text[found[0] :].splitlines()[1:]:
        code = asm_lex.code(line)
        if _END.fullmatch(code):
            break
        if load := _LOAD_X.fullmatch(code):
            label = load[1]
        elif (mirror := _MIRROR.fullmatch(code)) and label is not None:
            sources.append((_in_blob(blob, label, 1, routine), int(mirror[1], 16)))
            label = None
        elif up := _COUNT_UP.fullmatch(code):
            count = int(up[1], 16) // WORD
        elif (down := _COUNT_DOWN.fullmatch(code)) and not sources:
            count = int(down[1], 16) // WORD + 1
    if not sources or count is None:
        raise ValueError(f"{routine} copies no colors from the blob in a loop")
    return tuple(Copy(offset, False, entry, 1, count) for offset, entry in sources)


def title_slots(tables: PaletteTables, variant: int) -> dict[int, int]:
    """The slots ``CODE_00BAEA`` fills for the title screen's ``variant``
    (0, or 1 once the final world is open) before :data:`TITLE_PROGRAM`."""
    first = tables.title[variant]
    return {
        TITLE_BACKDROP: first,
        TITLE_ROWS: first + WORD,
        TITLE_TAIL: tables.title_tail[variant],
    }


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
    row = tables.scene_layouts[tables.levelmode_index[mode] // WORD]
    return tables.scene_registers[row + _MOVES_BACKDROP] != 0


def level_writes(fields: Sequence[int], tables: PaletteTables) -> tuple[Write, ...]:
    """Every color a level header's load writes, in order: its program,
    then the backdrop's move (:func:`moves_backdrop`)."""
    found = writes(program(tables.layout, level_program(fields)))
    if moves_backdrop(fields, tables):
        backdrop = last_writes(found)[0]
        found += (Write(ROW, backdrop.slot, backdrop.offset), Write(0, None, None))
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
