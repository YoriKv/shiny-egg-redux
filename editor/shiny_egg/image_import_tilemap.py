"""Import Image against a tilemap: a picture made the cells of a box of the
Tilemap Editor's layer on view, rewriting characters of the graphics files
that layer draws, with the engine (:mod:`shiny_egg.image_import`) the level
import runs.

- A :class:`Target` is the layer as read once when the dialog opens
  (:func:`target`): its words, each tile number's character where it is a
  graphics file's, which are blank, its colors and their sources, and the
  characters other tilemaps draw (:func:`others_use`).
- :func:`box` is the cells the picture covers, :func:`spec` the box as the
  engine's layer: one run of the layer's 1024 tile numbers, of which
  :func:`free` gives those an :class:`Overwrite` lets the import write and
  :func:`reserved` the rest. :func:`rows` and :func:`settings` are the
  engine's other arguments.
- :func:`plan` rules on the engine's :class:`~shiny_egg.image_import.Result`:
  the tilemap's new bytes, the characters written by
  :data:`~shiny_egg.layer_area.TileKey`, a made palette's colors as blob
  edits, the limits and the warnings. Staging it is the window's.

Qt-free, and knows no window; ``docs/editor/image-import.md`` "Against a
tilemap" is the design.
"""

from __future__ import annotations

import struct
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from functools import cache

from shiny_egg import palettes
from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.graphics_source import CHARACTER_BYTES, VramFiles, character_file
from shiny_egg.image_import import (
    Dither,
    EdgeColors,
    LayerSpec,
    Result,
    Row,
    Settings,
)
from shiny_egg.image_import_detail import LOSSLESS
from shiny_egg.image_import_level import Limit, colors_off
from shiny_egg.layer_area import LAYOUTS, TileKey, character
from shiny_egg.raster import rgb
from shiny_egg.tilemap_catalog import Kind, Scene, TilemapFile
from shiny_egg.tilemap_edit import CellCodec
from shiny_egg.tilemap_layers import LayerPicture
from shiny_egg.tilemap_tools import Box
from shiny_egg.tilemaps import LevelKey, Shown, Sources, placement, scenes
from shiny_egg.tiles import CHARACTER_SIDE, TILE_NUMBER, character_address

#: The step of the window's history an import is, and the step of the
#: project's its made colors are.
LABEL = "Import Image"
COLORS_LABEL = "Import Image Colors"
#: The tile numbers a word can name: the engine's one run.
TILES = TILE_NUMBER + 1
#: Where a 16x16 cell's characters lie from the tile number its word names.
CORNERS = (0, 1, 16, 17)


class Overwrite(Enum):
    """Which characters an import may write, safest first: those the
    picture's area uses now and nothing else uses, and blank ones no
    tilemap uses; any no tilemap uses outside the area; or any this tilemap
    does not use outside the area, whatever other tilemaps draw. "No
    tilemap" is every tilemap the catalogue lists, on the scenes that show
    it (:func:`others_use`)."""

    AREA_AND_BLANK = auto()
    UNUSED = auto()
    THIS_TILEMAP = auto()


@dataclass(frozen=True)
class Target:
    """A tilemap's layer as an import reads it: its name, its size in
    cells, a cell's side in pixels, its bits a pixel, how its file's bytes
    are cells and those bytes; each tile number's character where it is a
    graphics file's (a number of the same key as a lower one has none),
    and which of those are blank; the CGRAM it is drawn under, palette row
    0's first color and the colors of a row, each CGRAM color's blob
    offset (``None`` for one with no source, or none at all); and for each
    character another tilemap draws, those tilemaps' names."""

    name: str
    size: tuple[int, int]
    side: int
    depth: int
    codec: CellCodec
    data: bytes
    keys: Mapping[int, TileKey]
    blank: frozenset[int]
    cgram: bytes
    first: int
    row_colors: int
    offsets: tuple[int | None, ...] | None
    others: Mapping[TileKey, tuple[str, ...]]

    def word(self, cell: tuple[int, int]) -> int:
        return self.codec.value(self.data, cell)

    def cells(self) -> Iterable[tuple[int, int]]:
        wide, tall = self.size
        return ((x, y) for y in range(tall) for x in range(wide))


def target(
    picture: LayerPicture,
    vram: VramFiles,
    file_bytes: Callable[[GraphicsFile], bytes],
    offsets: Sequence[int | None] | None,
    others: Mapping[TileKey, tuple[str, ...]],
) -> Target:
    """``picture``'s layer as an import reads it: each tile number's
    character found as :func:`shiny_egg.layer_area.read_tilemap` finds a
    cell's, in ``vram`` and checked against ``file_bytes``, each file's
    bytes as the layer was drawn over them; ``offsets`` are the colors'
    blob offsets and ``others`` :func:`others_use`'s. A Mode 7 map
    raises."""
    shown = picture.slot.shown
    if shown.mode7:
        raise ValueError(f"{picture.slot.file.name} is a Mode 7 map")
    tiles = picture.layer.tiles
    file_bytes = cache(file_bytes)
    keys: dict[int, TileKey] = {}
    held: set[TileKey] = set()
    blank = set()
    for number in range(TILES):
        data = tiles.raw(number)
        found = character_file(vram, tiles.address(number), data, file_bytes)
        if found is None or found[1] % len(data):
            continue
        key = (found[0], found[1] // len(data))
        if key in held:
            continue
        held.add(key)
        keys[number] = key
        if not any(data):
            blank.add(number)
    first, row_colors = picture.palette_rows
    return Target(
        picture.slot.file.name,
        picture.size,
        shown.side,
        shown.depth,
        picture.codec,
        picture.data,
        keys,
        frozenset(blank),
        picture.cgram,
        first,
        row_colors,
        None if offsets is None else tuple(offsets),
        dict(others),
    )


def characters(word: int, side: int) -> tuple[int, ...]:
    """The tile numbers of the characters ``word`` draws: one for an 8x8
    cell; for a 16x16 one, the next across and the two sixteen on, summed
    as the hardware sums them."""
    number = word & TILE_NUMBER
    if side == CHARACTER_SIDE:
        return (number,)
    return tuple((number + corner) & TILE_NUMBER for corner in CORNERS)


# -- what other tilemaps draw -----------------------------------------------------


def others_use(
    known: Sources,
    files: Iterable[TilemapFile],
    data_of: Callable[[TilemapFile], bytes],
    own: TilemapFile,
    shown_level: LevelKey | None,
) -> dict[TileKey, tuple[str, ...]]:
    """Each character some tilemap of ``files`` but ``own`` draws, with
    those tilemaps' names: on each scene :func:`~shiny_egg.tilemaps.scenes`
    gives a file (``shown_level`` the current level) where it is shown on a
    layer and not as a Mode 7 map, each of its words' characters
    (:func:`characters`), where the scene's load
    (:meth:`~shiny_egg.graphics_source.VramFiles.of_scene`) put a file of
    that depth's layout there, on a character's boundary. The bytes are not
    compared: a character the game later writes over still counts as used.
    ``files`` are :attr:`Sources.files` and
    :func:`~shiny_egg.tilemaps.code_files`; ``data_of`` reads a file's
    bytes (an open file's as its document holds them)."""
    loads: dict[Scene, VramFiles] = {}
    found: dict[TileKey, set[str]] = {}
    for file in files:
        if file == own or file.kind is Kind.MODE7:
            continue
        data: bytes | None = None
        for scene in scenes(file, known, shown_level):
            shown = placement(file, scene, known)
            if not isinstance(shown, Shown) or shown.mode7:
                continue
            if data is None:
                data = data_of(file)
            vram = loads.get(scene)
            if vram is None:
                vram = loads[scene] = VramFiles.of_scene(
                    known.graphics, known.read, scene
                )
            for key in _drawn(shown, data, vram):
                found.setdefault(key, set()).add(file.name)
    return {key: tuple(sorted(names)) for key, names in found.items()}


def _drawn(shown: Shown, data: bytes, vram: VramFiles) -> set[TileKey]:
    """The characters of graphics files ``data``'s words draw where
    ``shown`` places them over ``vram``."""
    codec = CellCodec.of(shown)
    wide, tall = shown.size
    words = {codec.value(data, (x, y)) for y in range(tall) for x in range(wide)}
    numbers = {number for word in words for number in characters(word, shown.side)}
    size = shown.depth * 8
    found = set()
    for number in numbers:
        held = vram.file_at(character_address(shown.characters, number, shown.depth))
        if held is None:
            continue
        file, offset = held
        if CHARACTER_BYTES.get(file.layout) == size and not offset % size:
            found.add((file, offset // size))
    return found


# -- the engine's arguments -------------------------------------------------------


def box(target: Target, size: tuple[int, int], left: int, top: int) -> Box:
    """The cells a picture ``size`` pixels wide and tall covers with its
    top-left at cell ``left``, ``top``, clipped to the layer."""
    wide, tall = target.size
    side = target.side
    across = min(left + -(-size[0] // side), wide) - left
    down = min(top + -(-size[1] // side), tall) - top
    return Box(left, top, across, down)


def spec(target: Target, box: Box) -> LayerSpec:
    """``box`` as the engine's layer: its cells, of ``target``'s side and
    depth, every row's colors but 0, one run of every tile number."""
    return LayerSpec(
        target.name,
        box.width,
        box.height,
        LAYOUTS[target.depth * 8],
        2**target.depth - 1,
        ((0, TILES),),
        target.side,
    )


def free(target: Target, box: Box, overwrite: Overwrite) -> frozenset[int]:
    """The tile numbers an import into ``box`` may write as ``overwrite``
    says: of those whose character is a file's, none this tilemap draws
    outside ``box``; with :attr:`Overwrite.THIS_TILEMAP` that alone; with
    :attr:`~Overwrite.UNUSED` none another tilemap draws either; with
    :attr:`~Overwrite.AREA_AND_BLANK` of those, only the ones ``box``
    draws now and the blank ones."""
    inside = set(box.cells())
    outside: set[int] = set()
    within: set[int] = set()
    for cell in target.cells():
        drawn = characters(target.word(cell), target.side)
        (within if cell in inside else outside).update(drawn)
    found = set(target.keys) - outside
    if overwrite is Overwrite.THIS_TILEMAP:
        return frozenset(found)
    found = {number for number in found if target.keys[number] not in target.others}
    if overwrite is Overwrite.UNUSED:
        return frozenset(found)
    return frozenset(found & (within | target.blank))


def reserved(target: Target, box: Box, overwrite: Overwrite) -> frozenset[int]:
    """Every tile number of the run :func:`free` does not give."""
    return frozenset(range(TILES)) - free(target, box, overwrite)


def unsourced(target: Target, values: Collection[int]) -> tuple[int, ...]:
    """Those palette rows of ``values`` a color past 0 of which has no blob
    offset: a made palette cannot write them."""
    offsets = target.offsets
    return tuple(
        value
        for value in sorted(values)
        if offsets is None
        or any(offsets[at] is None for at in _indexes(target, value)[1:])
    )


def rows(target: Target, values: Collection[int], make: bool) -> tuple[Row, ...]:
    """The engine's rows for the palette rows ``values``, each one's colors
    as ``target``'s CGRAM holds them, color 0 included; with ``make``, only
    those a made palette can write (:func:`unsourced`)."""
    left_out = set(unsourced(target, values)) if make else set()
    return tuple(
        Row(value, tuple(_color(target, at) for at in _indexes(target, value)))
        for value in sorted(values)
        if value not in left_out
    )


def _indexes(target: Target, value: int) -> range:
    """The CGRAM colors of palette row ``value``."""
    start = target.first + value * target.row_colors
    return range(start, start + target.row_colors)


def _word(target: Target, at: int) -> int:
    return struct.unpack_from("<H", target.cgram, 2 * at)[0]


def _color(target: Target, at: int) -> tuple[int, int, int]:
    return rgb(_word(target, at))


def settings(
    size: tuple[int, int],
    front: bool,
    *,
    dither: Dither = Dither.OFF,
    make_palette: bool = False,
    detail: int = LOSSLESS,
    fit: bool = False,
    edge_colors: EdgeColors = EdgeColors.OFF,
) -> Settings:
    """The engine's settings for a box (:func:`box`): the picture at its
    top-left cell, scaled to ``size``, not repeated, every word's priority
    bit ``front``."""
    return Settings(
        width=size[0],
        height=size[1],
        dither=dither,
        make_palette=make_palette,
        detail=detail,
        fit=fit,
        front=front,
        edge_colors=edge_colors,
    )


# -- the verdict ------------------------------------------------------------------


@dataclass(frozen=True)
class Plan:
    """What an import into a box makes and needs: the tilemap's whole bytes
    with the box's cells the result's words, and each character written by
    its key, its 64 color indices row by row (``None`` and none where the
    cells do not fit); a made palette's colors that differ from the CGRAM,
    as edits of the palette blob (:data:`shiny_egg.palettes.Edits`); the
    limits and the warnings."""

    data: bytes | None
    tiles: Mapping[TileKey, bytes]
    colors: palettes.Edits
    limits: tuple[Limit, ...]
    warnings: tuple[str, ...]

    @property
    def passes(self) -> bool:
        return all(limit.passed for limit in self.limits)


def colors_limit(target: Target, values: Collection[int], make: bool) -> Limit:
    """Whether the palette rows ``values`` can be imported with: matched,
    any; made, at least one :func:`rows` keeps. Ruled before the engine
    runs, which takes no rows."""
    if not values:
        return Limit("Colors", False, "no palette row is checked")
    kept = [row.value for row in rows(target, values, make)]
    if not kept:
        return Limit(
            "Colors",
            False,
            "no checked palette row has colors the project holds to make",
        )
    if make:
        return Limit("Colors", True, f"made in palette {_rows_said(kept)}")
    return Limit("Colors", True, f"matches palette {_rows_said(kept)}")


def _rows_said(values: Sequence[int]) -> str:
    noun = "row" if len(values) == 1 else "rows"
    return f"{noun} {', '.join(str(value) for value in values)}"


def plan(
    target: Target,
    box: Box,
    result: Result,
    overwrite: Overwrite,
    values: Collection[int],
    make: bool,
) -> Plan:
    """The engine's ``result`` for ``box`` of ``target``, run with
    :func:`rows` of ``values`` and ``make`` and clear of :func:`reserved`
    for ``overwrite``, as what the import writes and the verdict. A word
    naming a character the engine did not write, or one written outside
    :func:`free`, raises: the engine names only what it wrote."""
    colors = colors_limit(target, values, make)
    limits = [_cells(result)]
    warnings = []
    left_out = unsourced(target, values) if make else ()
    if left_out and colors.passed:
        warnings.append(
            f"Palette {_rows_said(left_out)} {'has' if len(left_out) == 1 else 'have'}"
            f" colors the project does not hold, so the made palette leaves "
            f"{'it' if len(left_out) == 1 else 'them'} out"
        )
    if not result.fits:
        return Plan(None, {}, {}, (*limits, colors), tuple(warnings))
    allowed = free(target, box, overwrite)
    written = set(result.written)
    if not written <= allowed:
        raise ValueError(
            f"the engine wrote tile numbers {sorted(written - allowed)}, not free"
        )
    words = struct.unpack(f"<{box.count}H", result.tilemap)
    placed = {}
    for word, (x, y) in zip(words, _rows_of(box), strict=True):
        named = set(characters(word, target.side))
        if not named <= written:
            raise ValueError(f"a word names tile numbers {sorted(named - written)}")
        placed[box.left + x, box.top + y] = word
    data = target.codec.written(target.data, placed)
    (sheet,) = result.sheets
    picture = result.spec.layout.decode(sheet)
    tiles = {target.keys[number]: character(picture, number) for number in written}
    edits = _edits(target, result) if make else {}
    if make and colors.passed:
        changed = len(edits)
        colors = Limit(
            "Colors",
            True,
            f"{colors.text}; {changed} color{'' if changed == 1 else 's'} "
            f"change in the project",
        )
    shared = sorted({name for key in tiles for name in target.others.get(key, ())})
    if shared:
        warnings.append(
            f"Writes over cells that {', '.join(shared)} also "
            f"{'draws' if len(shared) == 1 else 'draw'}"
        )
    return Plan(data, tiles, edits, (*limits, colors), tuple(warnings))


def _rows_of(box: Box) -> Iterable[tuple[int, int]]:
    """``box``'s cells from its own top-left, row-major, as the engine's
    tilemap lays them."""
    return ((x, y) for y in range(box.height) for x in range(box.width))


def _cells(result: Result) -> Limit:
    """Whether ``result``'s distinct cells fit the free characters, at what
    Detail, and how far the colors drawn are from the picture's
    (:func:`~shiny_egg.image_import_level.colors_off`), worded as the level
    import's Cells line."""
    report = result.report
    if report.fits:
        text = (
            f"{report.distinct} different tiles use {report.characters} cells "
            f"of {report.available} free, detail {report.detail}"
        )
    elif report.characters > report.available:
        text = (
            f"{report.distinct} different tiles need {report.characters} "
            f"cells at detail {report.detail}; {report.available} are free"
        )
    else:
        text = (
            f"{report.distinct} different tiles do not fit the "
            f"{report.available} free cells at detail {report.detail}"
        )
    return Limit("Cells", report.fits, f"{text}; {colors_off(report.error)}")


def _edits(target: Target, result: Result) -> dict[int, int]:
    """``result``'s made rows as edits of the palette blob: each color past
    0 that differs from the CGRAM, at its blob offset."""
    edits = {}
    for row in result.rows:
        for index, at in enumerate(_indexes(target, row.value)):
            word = palettes.color(*row.colors[index])
            if index and word != _word(target, at):
                offset = target.offsets[at]
                if offset is None:
                    raise ValueError(f"CGRAM color {at} has no source to write")
                edits[offset] = word
    return edits
