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
can select, the world map's Yoshis' and the Mode 7 scenes', derived from the
copy programs, the pointer tables and the copy loops as the source gives them
(:mod:`shiny_egg.palette_map`);
entries that read the same
blob bytes say so, since an edit reaches every level that selects either.
``docs/editor/palettes.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from shiny_egg import palette_map
from shiny_egg.background import fixed_colors
from shiny_egg.header import (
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
#: Gradient keyframes a row of a gradient entry shows, as the source lays
#: them out.
GRADIENT_ROW = 8
#: The titles of the families other modules look up or set apart.
BG2_FAMILY = "BG2 palettes"
BG3_FAMILY = "BG3 palettes"
YOSHI_FAMILY = "Yoshi palettes"
MAP_YOSHI_FAMILY = "World map Yoshi palettes"
BACKDROP_FAMILY = "Backdrop colors"
GRADIENT_FAMILY = "Gradients"
MODE7_FAMILY = "Mode 7 palettes"
#: The Mode 7 family's entries, by the scene that loads each.
TITLE_ISLAND = "Title screen island"
TITLE_ISLAND_FINAL = "Title screen island, final world open"
RAPHAEL = "Raphael the Raven's moon"
HOOKBILL = "Giant Hookbill the Koopa"
BOWSER = "Giant Baby Bowser"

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
    load into (or of the source, for a gradient)."""

    title: str
    rows: tuple[tuple[int, ...], ...]
    #: What loads it, in words.
    selected_by: str
    #: The titles of the other entries that read any of its bytes.
    shares: tuple[str, ...] = ()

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
    raise ValueError(f"the palette catalogue has no family {title!r}")


def catalogue(tables: PaletteTables) -> tuple[Family, ...]:
    """Every palette the in-level loaders select, by family, and the world
    map's Yoshis'."""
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
                    f"Map Yoshi palette {index}",
                    (tuple(pointer + WORD * n for n in range(MAP_YOSHI_RUN)),),
                    f"Map Yoshi palette {index}",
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
    ]
    return _shared(families)


def _mode7(tables: PaletteTables) -> Family:
    """The Mode 7 scenes' colors, each row at its CGRAM place: the title
    screen's island, CGRAM 0-15 as ``CODE_00BAEA`` fills them for each
    variant; Raphael's moon, the rows of ``CODE_load_levelmode_09_settings``;
    the giant Hookbill's, CGRAM 1-15 of ``CODE_019291`` (its other copies are
    sprite rows); the giant Baby Bowser's, CGRAM 1-15 of ``CODE_0DD69D``, his
    steady colors (he fades in to them). Every row is of sixteen, or of
    fifteen after color 0."""
    title = palette_map.writes(
        palette_map.program(tables.layout, palette_map.TITLE_PROGRAM)
    )
    islands = []
    for variant, (name, selected_by) in enumerate(
        (
            (TITLE_ISLAND, "the title screen"),
            (TITLE_ISLAND_FINAL, "the title screen, once the final world is open"),
        )
    ):
        found = palette_map.resolved(title, palette_map.title_slots(tables, variant))
        islands.append(Entry(name, (_offsets(found[:ROW]),), selected_by))
    raphael = tables.copies["raphael"]
    hookbill = tables.copies["hookbill"][0]
    bowser = tables.copies["bowser"][0]
    return Family(
        MODE7_FAMILY,
        (
            *islands,
            Entry(
                RAPHAEL,
                tuple(_run(copy.source, copy.colors) for copy in raphael),
                "Raphael the Raven's fight in 5-8",
            ),
            Entry(
                HOOKBILL,
                (_run(hookbill.source, hookbill.colors),),
                "the giant Hookbill the Koopa",
            ),
            Entry(
                BOWSER,
                (_run(bowser.source, bowser.colors),),
                "the giant Baby Bowser",
            ),
        ),
    )


def cgram_offsets(entry: Entry) -> list[int | None]:
    """Each CGRAM color's blob offset as ``entry`` loads it, ``None`` for
    one it does not: its rows from CGRAM row 0, each at the end of its
    sixteen."""
    found: list[int | None] = [None] * COLORS
    for number, row in enumerate(entry.rows):
        start = (number + 1) * ROW - len(row)
        found[start : start + len(row)] = row
    return found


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
    label = field(BACKGROUND_COLOR).label
    entries = []
    for index, table in enumerate(tables.gradients):
        value = GRADIENT_COLORS + index
        keys = [table + WORD * key for key in range(GRADIENT_KEYFRAMES)]
        entries.append(
            Entry(
                f"Gradient ${value:02X}",
                tuple(
                    tuple(keys[at : at + GRADIENT_ROW])
                    for at in range(0, len(keys), GRADIENT_ROW)
                ),
                f"{label} ${value:02X}, bottom first",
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


def hex_rgb(word: int) -> str:
    """A color as ``#rrggbb``."""
    return "#{:02x}{:02x}{:02x}".format(*rgb(word))


def tip(swatch: Swatch) -> str:
    """A swatch's tooltip: where it is, its blob offset, its color."""
    source = (
        "No source: not loaded from the blob as modelled, so not editable"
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
    return tuple(
        tuple(
            _shown(offset, 0, blob, edited, f"{entry.title}, row {row}, color {at}")
            for at, offset in enumerate(offsets)
        )
        for row, offsets in enumerate(entry.rows)
    )
