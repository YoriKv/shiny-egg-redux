"""The game's colors as the source holds them, and every palette in them.

Every color is a BGR555 word of ``DATA_master_palette_rom_blob``
(:data:`shiny_egg.preview.PALETTE_BLOB`), ``dw`` lines under labels that do
not align with palettes, so a color is addressed by its **byte offset into
the blob** and never by label. **The document is the text of
``Tables/MasterPalette.asm``**, the blob's file that ``Bank57.asm`` includes,
as the workspace reads it: an edit is ``{offset: word}``
written into it in place (:func:`applied`), staged and recorded on the
workspace's own history (:func:`edit`), and what a project has edited is
its file's difference from the stock one (:func:`differences`).

**The catalogue** (:func:`catalogue`) is every palette the in-level loader
can select, the world map's Yoshis', the title's Mode 7 scene's, the
animation palettes', each boss's and every screen that is not a level, derived from
the copy programs, the pointer tables and the copy loops as the source gives
them (:mod:`shiny_egg.palette_map`);
entries that read the same
blob bytes say so, since an edit reaches every level that selects either.
``docs/editor/palettes.md`` is the design.

Qt-free.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from shiny_egg import boss_palettes, palette_map
from shiny_egg.background import fixed_colors
from shiny_egg.boss_palettes import BOSSES, BossPalette
from shiny_egg.header import (
    ANIMATION_PALETTE,
    BACKGROUND_COLOR,
    BG1_PALETTE,
    BG2_PALETTE,
    BG3_PALETTE,
    GRADIENT_COLORS,
    MODE_FIELD,
    SPRITE_PALETTE,
    fields,
    widths,
)
from shiny_egg.header_catalog import field
from shiny_egg.palette_map import (
    BG1,
    BG1_TAIL,
    BG1_TAIL_STEP,
    BG2,
    BG3,
    COLORS,
    GRADIENT_KEYFRAMES,
    LEVEL_MODE_0A,
    LEVEL_MODE_0A_PROGRAM,
    LEVEL_PROGRAM,
    MAP_YOSHI_RUN,
    ROW,
    SEGMENT,
    SPRITE,
    WORD,
    YOSHI,
    PaletteTables,
    Write,
)
from shiny_egg.preview import PALETTE_BLOB
from shiny_egg.project_history import record_files
from shiny_egg.raster import bgr555_word, five_bits, rgb
from shiny_egg.workspace import Workspace
from yi_tools import asm_data

#: The file the colors are edited in.
DOCUMENT = PALETTE_BLOB.path
#: The largest color: bit 15 is no channel's.
MAX_COLOR = 0x7FFF
#: The titles of the families other modules look up or set apart.
BG2_FAMILY = "BG2 palettes"
BG3_FAMILY = "BG3 palettes"
YOSHI_FAMILY = "Yoshi palettes"
MAP_YOSHI_FAMILY = "World Map Yoshi palettes"
BACKDROP_FAMILY = "Backdrop colors"
GRADIENT_FAMILY = "Gradients"
MODE7_FAMILY = "Mode 7 palettes"
ANIMATION_FAMILY = "Palette animations"
#: What a boss's family's title starts with, its name after it.
BOSS_PREFIX = "Boss: "
SCREEN_FAMILY = "System screens"
BONUS_FAMILY = "Bonus games"
MINI_BATTLE_FAMILY = "Mini-battles"
WORLD_MAP_FAMILY = "World maps"
#: The Mode 7 family's entries.
TITLE_ISLAND = "Title screen island"
TITLE_ISLAND_FINAL = "Title screen island, final world open"
#: The title island's objects, the SuperFX's, in OBJ palette 7.
TITLE_OBJECTS = "Title screen objects"
TITLE_OBJECTS_FINAL = "Title screen objects, final world open"
#: Where the title objects' colors are: CGRAM 241-255.
TITLE_OBJECT_COLORS = range(241, 256)
#: The bosses' Mode 7 entries, in their families.
RAPHAEL = "Raphael the Raven's moon"
HOOKBILL = "Giant Hookbill the Koopa"
BOWSER = "Giant Baby Bowser"
#: The Mini-battles family's entry, every battle's colors.
MINI_BATTLES = "Mini-battle"

type Edits = Mapping[int, int]


def blob(text: str) -> bytes:
    """The blob as :data:`DOCUMENT`'s text ``text`` emits it."""
    return blob_run(text).data


def blob_run(text: str) -> asm_data.Run:
    """The blob's run in :data:`DOCUMENT`'s text ``text``: its bytes and where
    its labels fall, which the gradient tables are read by."""
    return PALETTE_BLOB.run(text, {})


def read_blob(read: Callable[[Path], bytes]) -> bytes:
    """The blob, its file as ``read`` gives it."""
    return PALETTE_BLOB.data(read)


def color(red: int, green: int, blue: int) -> int:
    """8-bit red, green and blue as the nearest BGR555 color."""
    return bgr555_word(five_bits(red), five_bits(green), five_bits(blue))


def applied(text: str, edits: Edits) -> str:
    """:data:`DOCUMENT`'s text with the word at each blob offset of ``edits``
    made its color, every other character kept."""
    for offset, word in edits.items():
        if not 0 <= word <= MAX_COLOR:
            raise ValueError(f"{word:#x} at blob offset {offset:#x} is no color")
    return asm_data.rewritten(
        text, PALETTE_BLOB.start, PALETTE_BLOB.run_end, edits, DOCUMENT.as_posix()
    )


def differences(text: str, stock: str) -> dict[int, int]:
    """The edits that make ``stock``'s blob ``text``'s, by blob offset."""
    return changed(blob(text), blob(stock))


def changed(have: bytes, was: bytes) -> dict[int, int]:
    """The edits that make the blob ``was`` the blob ``have``, by offset."""
    if len(have) != len(was):
        raise ValueError(
            f"{DOCUMENT.as_posix()} lays out a blob of {len(have):#x} bytes, "
            f"the stock one {len(was):#x}"
        )
    return {
        at: int.from_bytes(have[at : at + WORD], "little")
        for at in range(0, len(have), WORD)
        if have[at : at + WORD] != was[at : at + WORD]
    }


def edits(workspace: Workspace) -> dict[int, int]:
    """What ``workspace``'s project, as Save would leave it, has changed of
    the stock colors."""
    return differences(
        workspace.read_file(DOCUMENT).decode("utf-8"),
        workspace.project.stock(DOCUMENT).decode("utf-8"),
    )


def stage(workspace: Workspace, changes: Edits) -> None:
    """Make ``changes`` in ``workspace`` without an undo step: a preview that
    a later :func:`record` covers."""
    text = workspace.read_file(DOCUMENT).decode("utf-8")
    workspace.put(DOCUMENT, applied(text, changes).encode("utf-8"))


def record(workspace: Workspace, before: bytes, label: str) -> None:
    """One undo step called ``label``, from ``before`` to what the document
    reads now; none when they are the same."""
    record_files(workspace, {DOCUMENT: before}, label)


def edit(workspace: Workspace, changes: Edits, label: str) -> None:
    """Make ``changes`` in ``workspace`` as one undo step called ``label``."""
    before = workspace.read_file(DOCUMENT)
    stage(workspace, changes)
    record(workspace, before, label)


@dataclass(frozen=True)
class Entry:
    """One palette: its colors' blob offsets, a row each of CGRAM's they
    load into (a frame, for an animation; the one row of keyframes, for a
    gradient)."""

    title: str
    rows: tuple[tuple[int, ...], ...]
    #: What loads it, in words.
    selected_by: str
    #: The titles of the other entries that read any of its bytes.
    shares: tuple[str, ...] = ()
    #: Each color's CGRAM entry, a row each of :attr:`rows`; empty for an
    #: entry whose rows are not placed one by one (:func:`cgram_offsets`).
    cgram: tuple[tuple[int, ...], ...] = ()
    #: Whether its rows are colors a tile is drawn under; a gradient's
    #: keyframes, or colors cycled through one row, are not.
    is_row: bool = True
    #: Whether its colors are one gradient's keyframes, in one row, which
    #: the gradient window edits (:mod:`shiny_egg.gradients`).
    is_gradient: bool = False

    @property
    def offsets(self) -> tuple[int, ...]:
        return tuple(offset for row in self.rows for offset in row)


@dataclass(frozen=True)
class Family:
    title: str
    entries: tuple[Entry, ...]


def family(families: Iterable[Family], title: str) -> Family:
    """The family of ``families`` titled ``title``."""
    for one in families:
        if one.title == title:
            return one
    raise ValueError(f"the palette catalog has no family {title!r}")


def catalogue(tables: PaletteTables) -> tuple[Family, ...]:
    """Every palette the in-level loaders select, by family, the world
    map's Yoshis', and those of the scenes that are not a level's load."""
    level = palette_map.last_writes(
        palette_map.writes(palette_map.program(tables.layout, LEVEL_PROGRAM))
    )

    def cells(slot: int, step: int = 0) -> list[tuple[int, int]]:
        return [
            (write.entry, write.offset + step)
            for write in level.values()
            if write.slot == slot
        ]

    bg1 = cells(BG1) + cells(BG1_TAIL, BG1_TAIL_STEP)
    families = [
        _backdrops(tables),
        _pointed("BG1 palettes", BG1_PALETTE, tables.bg1, bg1, ""),
        _pointed(
            "BG1 palettes, World 6", BG1_PALETTE, tables.bg1_dark, bg1, ", World 6"
        ),
        _pointed(BG2_FAMILY, BG2_PALETTE, tables.bg2, cells(BG2), ""),
        _pointed(BG3_FAMILY, BG3_PALETTE, tables.bg3, cells(BG3), ""),
        _pointed("Sprite palettes", SPRITE_PALETTE, tables.sprite, cells(SPRITE), ""),
        Family(
            YOSHI_FAMILY,
            tuple(
                Entry(
                    f"Yoshi color {index}",
                    _rows(cells(YOSHI), pointer),
                    f"Yoshi color {index}",
                )
                for index, pointer in enumerate(tables.yoshi)
            ),
        ),
        Family(
            MAP_YOSHI_FAMILY,
            tuple(
                Entry(
                    f"World Map Yoshi palette {index}",
                    (tuple(pointer + WORD * n for n in range(MAP_YOSHI_RUN)),),
                    f"World Map Yoshi palette {index}",
                )
                for index, pointer in enumerate(tables.map_yoshi)
            ),
        ),
        Family("Fixed colors", _literals(level.values(), set(), "every level")),
        Family(
            "Level mode $0A",
            _literals(
                palette_map.last_writes(
                    palette_map.writes(
                        palette_map.program(tables.layout, LEVEL_MODE_0A_PROGRAM)
                    )
                ).values(),
                {write.offset for write in level.values() if write.slot is None},
                f"{field(MODE_FIELD).label} ${LEVEL_MODE_0A:02X}",
            ),
        ),
        _gradients(tables),
        _mode7(tables),
        _animations(tables),
        *_bosses(tables),
        _screens(tables),
        _bonus_games(tables),
        _mini_battles(tables),
        _world_maps(tables),
    ]
    return _shared(families)


def _mode7(tables: PaletteTables) -> Family:
    """The title screen's Mode 7 colors, each row at its CGRAM place: the
    island, CGRAM 0-15 as ``CODE_00BAEA`` fills them for each variant, then
    its objects, CGRAM 241-255 likewise, the SuperFX's plotted over the
    Mode 7 island. The bosses' Mode 7 rows are in their families
    (:func:`_bosses`)."""
    title = palette_map.writes(
        palette_map.program(tables.layout, palette_map.TITLE_PROGRAM)
    )
    islands = []
    objects = []
    for variant, (name, objects_name, selected_by) in enumerate(
        (
            (TITLE_ISLAND, TITLE_OBJECTS, "the title screen"),
            (
                TITLE_ISLAND_FINAL,
                TITLE_OBJECTS_FINAL,
                "the title screen, once the final world is open",
            ),
        )
    ):
        found = palette_map.resolved(title, palette_map.title_slots(tables, variant))
        islands.append(Entry(name, (_offsets(found[:ROW]),), selected_by))
        objects.append(
            Entry(
                objects_name,
                (_offsets([found[at] for at in TITLE_OBJECT_COLORS]),),
                f"the island's objects on {selected_by}",
                cgram=(tuple(TITLE_OBJECT_COLORS),),
            )
        )
    return Family(MODE7_FAMILY, (*islands, *objects))


def cgram_offsets(entry: Entry) -> list[int | None]:
    """Each CGRAM color's blob offset as ``entry`` loads it, ``None`` for
    one it does not: each color at its :attr:`Entry.cgram` entry, or, for an
    entry without, its rows from CGRAM row 0, each at the end of its
    sixteen."""
    found: list[int | None] = [None] * COLORS
    if entry.cgram:
        for row, places in zip(entry.rows, entry.cgram, strict=True):
            for offset, place in zip(row, places, strict=True):
                found[place] = offset
        return found
    for number, row in enumerate(entry.rows):
        start = (number + 1) * ROW - len(row)
        found[start : start + len(row)] = row
    return found


# -- the families of the screens that are not a level ---------------------------


def _animations(tables: PaletteTables) -> Family:
    """An entry each Animation Palette value whose routine copies colors:
    a row each frame of each run, as ``DATA_animation_palette_ptr``'s
    routine copies them (:func:`palette_map.animations`)."""
    label = field(ANIMATION_PALETTE).label
    entries = []
    for value, runs in enumerate(tables.animations):
        if not runs:
            continue
        rows: list[tuple[int, ...]] = []
        places: list[tuple[int, ...]] = []
        notes = []
        for run in runs:
            first = len(rows) + 1
            for frame in run.frames:
                rows.append(_run(frame, run.colors))
                places.append(tuple(run.entry + n for n in range(run.colors)))
            if run.when:
                notes.append(f"rows {first}-{len(rows)} with {run.when}")
        name = f"{label} ${value:02X}"
        selected_by = name + (f"; {', '.join(notes)}" if notes else "")
        entries.append(Entry(name, tuple(rows), selected_by, cgram=tuple(places)))
    return Family(ANIMATION_FAMILY, tuple(entries))


#: The bosses' entries that :func:`palette_map.copy_loop` reads.
HOOKBILL_LIMBS = "Giant Hookbill the Koopa's head and limbs"
HOOKBILL_TREES = "Hookbill the Koopa's room, the trees"
MESSAGE_BOX = "Boss intro message box"
BOWSER_FACE = "Giant Baby Bowser's face"
BOWSER_SHELL = "Giant Baby Bowser's shell"
BOWSER_FUR = "Giant Baby Bowser's fur"


def _bosses(tables: PaletteTables) -> list[Family]:
    """A family a boss (:data:`shiny_egg.boss_palettes.BOSSES`): the colors
    its copy loops load (:func:`_looped`), then its other palettes."""
    looped = _looped(tables)
    return [
        Family(
            BOSS_PREFIX + boss.name,
            (
                *looped.get(boss.name, ()),
                *(_boss_palette(palette, tables) for palette in boss.palettes),
            ),
        )
        for boss in BOSSES
    ]


def _looped(tables: PaletteTables) -> dict[str, tuple[Entry, ...]]:
    """The entries read from the bosses' plain copy loops, by boss: the
    message box of a boss's intro (``CODE_0181FB``), under Kamek, who speaks
    in it; the giant Hookbill's Mode 7 row and his sprite rows
    (``CODE_019291``); Raphael's moon, the rows of
    ``CODE_load_levelmode_09_settings``; the giant Baby Bowser's Mode 7 row
    (``CODE_0DD69D``, his steady colors, which he fades in to) and his three
    others (``init_bowser_room_kamek``). A Mode 7 row is of sixteen, or of
    fifteen after color 0, and is at its CGRAM place from row 0."""
    _, limbs, trees = tables.copies["hookbill"]
    (box,) = tables.copies["message_box"]
    room = {copy.destination: copy for copy in tables.copies["bowser_room"]}
    hookbill = "the giant Hookbill the Koopa"
    giant_bowser = "the giant Baby Bowser"
    return {
        boss_palettes.KAMEK: (
            _copied(MESSAGE_BOX, box, "Hookbill the Koopa's and Baby Bowser's intros"),
        ),
        boss_palettes.HOOKBILL: (
            _mode7_rows(HOOKBILL, tables.copies["hookbill"][:1], hookbill),
            _copied(HOOKBILL_LIMBS, limbs, hookbill),
            _copied(HOOKBILL_TREES, trees, hookbill),
        ),
        boss_palettes.RAPHAEL: (
            _mode7_rows(
                RAPHAEL, tables.copies["raphael"], "Raphael the Raven's fight in 5-8"
            ),
        ),
        boss_palettes.BABY_BOWSER: (
            _mode7_rows(BOWSER, tables.copies["bowser"][:1], giant_bowser),
            *(
                _copied(title, room[entry], giant_bowser)
                for title, entry in (
                    (BOWSER_FACE, 0x61),
                    (BOWSER_SHELL, 0x71),
                    (BOWSER_FUR, 0xE1),
                )
            ),
        ),
    }


def _mode7_rows(
    title: str, copies: Sequence[palette_map.Copy], selected_by: str
) -> Entry:
    return Entry(
        title, tuple(_run(copy.source, copy.colors) for copy in copies), selected_by
    )


def _boss_palette(palette: BossPalette, tables: PaletteTables) -> Entry:
    """A boss's palette, each row at its CGRAM place; one whose colors go to
    no CGRAM entry of their own is no palette row."""
    placed = all(run.entry is not None for run in palette.runs)
    return Entry(
        palette.title,
        tuple(
            _run(source, run.colors)
            for source, run in zip(
                tables.bosses[palette.title], palette.runs, strict=True
            )
        ),
        palette.selected_by,
        cgram=tuple(
            tuple(range(run.entry, run.entry + run.colors)) for run in palette.runs
        )
        if placed
        else (),
        is_row=placed,
        is_gradient=palette.is_gradient,
    )


def _copied(title: str, copy: palette_map.Copy, selected_by: str) -> Entry:
    """A copy loop's run as an entry of one row at its CGRAM place."""
    return Entry(
        title,
        (_run(copy.source, copy.colors),),
        selected_by,
        cgram=(tuple(copy.destination + n for n in range(copy.colors)),),
    )


#: The System screens family's entries.
TITLE_SCREEN = "Title screen"
TITLE_SCREEN_FINAL = "Title screen, final world open"
BOOT_SCREEN = "Nintendo Presents"
CUTSCENE = "Story cutscene"
RETRY_SCREEN = "Retry screen"
STORYBOOK = "Storybook intro"
PAUSE_SCREEN = "Pause screen"


def _screens(tables: PaletteTables) -> Family:
    """Each screen that is not a level, as its whole CGRAM: its program run
    with its slots filled as its routine fills them, or its own copy loop."""
    screens = tables.screens
    title = palette_map.screen_writes(screens["title"], tables)
    entries = [
        _screen(
            name,
            title,
            palette_map.title_slots(tables, variant),
            selected_by,
            over=tables.run_over["title"],
        )
        for variant, (name, selected_by) in enumerate(
            (
                (TITLE_SCREEN, "the title screen"),
                (TITLE_SCREEN_FINAL, "the title screen, once the final world is open"),
            )
        )
    ]
    for name, key, selected_by in (
        (BOOT_SCREEN, "boot", "the boot screen"),
        (CUTSCENE, "cutscene", "the story cutscenes"),
        (RETRY_SCREEN, "retry", "the retry screen after Baby Mario is lost"),
    ):
        entries.append(
            _screen(
                name, palette_map.screen_writes(screens[key], tables), {}, selected_by
            )
        )
    for name, key, selected_by in (
        (STORYBOOK, "storybook", "the storybook of a new game's intro"),
        (PAUSE_SCREEN, "pause", "the pause screen"),
    ):
        found = palette_map.writes(tables.copies[key])
        entries.append(_screen(name, found, {}, selected_by))
    return Family(SCREEN_FAMILY, tuple(entries))


def _bonus_games(tables: PaletteTables) -> Family:
    """Each bonus game's CGRAM as ``CODE_gm2a_load_bonus_game`` loads it,
    less Yoshi's row, which is the current Yoshi's (the Yoshi palettes),
    and the colors its rotation writes over."""
    bonus = palette_map.screen_writes(tables.screens["bonus"], tables)
    return Family(
        BONUS_FAMILY,
        tuple(
            _screen(
                f"Bonus game: {name}",
                bonus,
                palette_map.bonus_slots(tables, game),
                f"the bonus game {name}",
                leave=palette_map.BONUS_YOSHI,
                over=tables.run_over["bonus"],
            )
            for game, name in enumerate(tables.bonus_names)
        ),
    )


def _mini_battles(tables: PaletteTables) -> Family:
    """Every mini-battle's CGRAM, one load for all of them: program ``$C2``
    as ``CODE_load_yoshi_color_palette`` runs it, then colors 1-15 as
    ``CODE_11823C`` copies them once the opening message closes; less
    Yoshi's row, which is the current Yoshi's (the Yoshi palettes), and the
    color the battle's own code writes at ``$C5``."""
    found = palette_map.screen_writes(tables.screens["mini_battle"], tables)
    found += palette_map.writes(tables.copies["mini_battle"])
    return Family(
        MINI_BATTLE_FAMILY,
        (
            _screen(
                MINI_BATTLES,
                found,
                {},
                "every mini-battle",
                leave=palette_map.MINI_BATTLE_YOSHI,
                over=tables.run_over["mini_battle"],
            ),
        ),
    )


def _world_maps(tables: PaletteTables) -> Family:
    """Each world's map as ``CODE_load_world_map_palettes`` loads it."""
    found = palette_map.screen_writes(tables.screens["world_map"], tables)
    worlds = len(tables.map_backdrops)
    return Family(
        WORLD_MAP_FAMILY,
        tuple(
            _screen(
                f"World {world} map",
                found,
                palette_map.map_slots(tables, world),
                f"the world map on World {world}",
            )
            for world in range(1, worlds + 1)
        ),
    )


def _screen(
    title: str,
    found: Sequence[Write],
    slots: Mapping[int, int],
    selected_by: str,
    leave: int | None = None,
    over: frozenset[int] = frozenset(),
) -> Entry:
    """The colors ``found`` leave in CGRAM from the blob, a row each CGRAM
    row, at their places: the last write of each entry, its slot's from
    ``slots``, less those read through slot ``leave`` and the entries
    ``over``, which the screen writes over."""
    rows: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for entry, write in sorted(palette_map.last_writes(found).items()):
        if (
            write.offset is None
            or (write.slot is not None and write.slot == leave)
            or entry in over
        ):
            continue
        base = 0 if write.slot is None else slots[write.slot]
        rows[entry // ROW].append((entry, base + write.offset))
    return Entry(
        title,
        tuple(tuple(offset for _, offset in rows[row]) for row in sorted(rows)),
        selected_by,
        cgram=tuple(tuple(entry for entry, _ in rows[row]) for row in sorted(rows)),
    )


def _offsets(found: Sequence[int | None]) -> tuple[int, ...]:
    """``found``'s offsets, every one of them written."""
    if None in found:
        raise ValueError("a Mode 7 palette row has a color nothing loads")
    return tuple(offset for offset in found if offset is not None)


def _run(start: int, colors: int) -> tuple[int, ...]:
    return tuple(start + WORD * n for n in range(colors))


def _rows(
    cells: Sequence[tuple[int, int]], base: int = 0
) -> tuple[tuple[int, ...], ...]:
    """``cells``, CGRAM entry and offset from ``base``, by offset: a row
    each run of one CGRAM row."""
    rows: list[list[int]] = []
    last = None
    for entry, offset in sorted(cells, key=lambda cell: cell[1]):
        if entry // ROW != last:
            rows.append([])
            last = entry // ROW
        rows[-1].append(base + offset)
    return tuple(tuple(row) for row in rows)


def _pointed(
    title: str,
    header_field: int,
    pointers: Sequence[int],
    cells: Sequence[tuple[int, int]],
    suffix: str,
) -> Family:
    label = field(header_field).label
    return Family(
        title,
        tuple(
            Entry(
                f"{label} ${index:02X}{suffix}",
                _rows(cells, pointer),
                f"{label} ${index:02X}{suffix}",
            )
            for index, pointer in enumerate(pointers)
        ),
    )


def _backdrops(tables: PaletteTables) -> Family:
    """One entry of every backdrop color, a row of :data:`ROW`."""
    count = 1 << widths(tables.header_bits)[BACKGROUND_COLOR]
    offsets = [palette_map.BACKDROPS + WORD * value for value in range(count)]
    label = field(BACKGROUND_COLOR).label
    return Family(
        BACKDROP_FAMILY,
        (
            Entry(
                "Backdrop colors",
                tuple(
                    tuple(offsets[at : at + ROW]) for at in range(0, len(offsets), ROW)
                ),
                f"{label} $00-${count - 1:02X}, a color each",
            ),
        ),
    )


def _literals(
    found: Iterable[Write], leave: set[int | None], selected_by: str
) -> tuple[Entry, ...]:
    """The colors of ``found`` read from the blob directly, less offsets in
    ``leave``: an entry each run of consecutive offsets."""
    cells = sorted(
        (write.offset, write.entry)
        for write in found
        if write.slot is None and write.offset is not None and write.offset not in leave
    )
    runs: list[list[tuple[int, int]]] = []
    for offset, entry in cells:
        if not runs or offset != runs[-1][-1][0] + WORD:
            runs.append([])
        runs[-1].append((offset, entry))
    entries = []
    for run in runs:
        first, last = run[0][1], run[-1][1]
        title = (
            f"CGRAM rows {first // ROW}-{last // ROW}, "
            f"colors {min(e % ROW for _, e in run)}-{max(e % ROW for _, e in run)}"
        )
        entries.append(
            Entry(title, _rows([(entry, offset) for offset, entry in run]), selected_by)
        )
    return tuple(entries)


def _gradients(tables: PaletteTables) -> Family:
    """Each gradient of ``DATA_bg_gradient_ptrs``, its keyframes one row."""
    label = field(BACKGROUND_COLOR).label
    entries = []
    for index, table in enumerate(tables.gradients):
        value = GRADIENT_COLORS + index
        entries.append(
            Entry(
                f"Gradient ${value:02X}",
                (_run(table, GRADIENT_KEYFRAMES),),
                f"{label} ${value:02X}, bottom first",
                is_row=False,
                is_gradient=True,
            )
        )
    return Family(GRADIENT_FAMILY, tuple(entries))


def _shared(families: Sequence[Family]) -> tuple[Family, ...]:
    """``families`` with each entry naming the others that read its bytes."""
    readers: dict[int, list[str]] = defaultdict(list)
    for family in families:
        for entry in family.entries:
            for offset in set(entry.offsets):
                readers[offset].append(entry.title)
    out = []
    for family in families:
        entries = []
        for entry in family.entries:
            others = {
                title
                for offset in entry.offsets
                for title in readers[offset]
                if title != entry.title
            }
            entries.append(replace(entry, shares=tuple(sorted(others))))
        out.append(replace(family, entries=tuple(entries)))
    return tuple(out)


# -- what the Palettes window shows ---------------------------------------------

#: CGRAM's rows the backgrounds read; the sprites read the rest.
BACKGROUND_ROWS = 8


@dataclass(frozen=True)
class Swatch:
    """A color as the Palettes window shows it: its word, the blob offset
    it is edited at (``None`` for a color with no source, which cannot be),
    where it is, in words, and whether the project has changed it."""

    word: int
    offset: int | None
    place: str
    edited: bool = False


def hex_channels(red: int, green: int, blue: int) -> str:
    """8-bit red, green and blue as ``#rrggbb``."""
    return f"#{red:02x}{green:02x}{blue:02x}"


def hex_rgb(word: int) -> str:
    """A BGR555 color as ``#rrggbb``."""
    return hex_channels(*rgb(word))


_HEX_RGB = re.compile(r"#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})", re.IGNORECASE)


def parsed_rgb(text: str) -> int | None:
    """The nearest BGR555 color to ``text``, ``#rrggbb`` or ``rrggbb`` in
    any case with space around it allowed; ``None`` for any other text."""
    found = _HEX_RGB.fullmatch(text.strip())
    return color(*(int(part, 16) for part in found.groups())) if found else None


def tip(swatch: Swatch) -> str:
    """A swatch's tooltip: where it is, its blob offset, its color."""
    source = (
        "Cannot be changed here: where the game loads it from is not known"
        if swatch.offset is None
        else f"Blob offset ${swatch.offset:04X}{', edited' if swatch.edited else ''}"
    )
    return f"{swatch.place}\n{source}\n${swatch.word:04X}  {hex_rgb(swatch.word)}"


def line(swatch: Swatch | None) -> str:
    """The selected color, in one line."""
    if swatch is None:
        return "No color selected."
    edited = ", edited" if swatch.edited else ""
    return (
        f"{swatch.place}: blob offset ${swatch.offset:04X}{edited}, "
        f"${swatch.word:04X} {hex_rgb(swatch.word)}"
    )


def _shown(
    offset: int | None, captured: int, blob: bytes, edited: Edits, place: str
) -> Swatch:
    if offset is None:
        return Swatch(captured, None, place)
    return Swatch(palette_map.word(blob, offset), offset, place, offset in edited)


def level_swatches(
    header: bytes,
    header_bits: bytes,
    world: int,
    captured: bytes,
    cgram: bytes,
    blob: bytes,
    tables: PaletteTables,
    edited: Edits,
) -> tuple[Swatch, ...]:
    """CGRAM's :data:`~shiny_egg.palette_map.COLORS` colors of a level
    whose header is ``header``, in ``world``: each entry ``cgram``, the
    capture, confirms against ``captured``, the blob the capture was loaded
    with (:func:`~shiny_egg.palette_map.provenance`), is ``blob``'s color
    at its offset, the document's; any other is the captured color, with
    no source."""
    offsets = palette_map.provenance(
        fields(header, header_bits), world, captured, cgram, tables
    )
    out = []
    for entry in range(COLORS):
        row, column = divmod(entry, ROW)
        part = "Background" if row < BACKGROUND_ROWS else "Sprites"
        place = f"CGRAM ${entry:02X}, {part} row {row}, color {column}"
        word = int.from_bytes(cgram[WORD * entry : WORD * entry + WORD], "little")
        out.append(_shown(offsets[entry], word, blob, edited, place))
    return tuple(out)


def gradient_swatches(
    background: int,
    captured: bytes,
    gradient: bytes,
    blob: bytes,
    tables: PaletteTables,
    edited: Edits,
) -> tuple[Swatch, ...]:
    """The keyframes of the gradient background color ``background``
    selects, bottom first: each ``gradient``, the capture's fixed-color
    streams, confirms against ``captured`` at the document's color, any
    other as the stream has it on the keyframe's line, with no source."""
    offsets = palette_map.gradient_provenance(background, captured, gradient, tables)
    lines = fixed_colors(gradient)
    out = []
    for key, offset in enumerate(offsets):
        red, green, blue = lines[len(lines) - 1 - SEGMENT * key]
        place = (
            f"Gradient ${background:02X}, keyframe {key + 1} of "
            f"{GRADIENT_KEYFRAMES} from the bottom"
        )
        out.append(_shown(offset, bgr555_word(red, green, blue), blob, edited, place))
    return tuple(out)


def entry_swatches(
    entry: Entry, blob: bytes, edited: Edits
) -> tuple[tuple[Swatch, ...], ...]:
    """``entry``'s colors, a row each of its rows, as ``blob`` holds them."""
    places = entry.cgram or tuple(() for _ in entry.rows)
    return tuple(
        tuple(
            _shown(offset, 0, blob, edited, _place(entry, row, at, cgram))
            for at, (offset, cgram) in enumerate(
                zip(offsets, cgram_row or (None,) * len(offsets), strict=True)
            )
        )
        for row, (offsets, cgram_row) in enumerate(zip(entry.rows, places, strict=True))
    )


def _place(entry: Entry, row: int, at: int, cgram: int | None) -> str:
    """Where a color of an entry is, in words: its CGRAM entry where the
    entry says, its keyframe in a gradient."""
    if entry.is_gradient:
        return f"{entry.title}, keyframe {at + 1} of {len(entry.offsets)}"
    where = f"color {at}" if cgram is None else f"CGRAM ${cgram:02X}"
    return f"{entry.title}, row {row}, {where}"
