"""What Level > Level Graphics offers for a level's two tilemaps: the file
Layer 2's tilemap and Layer 3's decompress, in a level's tilemaps setting
(``docs/yi/advanced-level-settings.md``).

- **The layers** (:data:`LAYERS`) are the setting's two files in its order,
  each filled from one tileset table's row: BG2's through
  ``DATA_bg2_tilemap_indices`` and ``DATA_bg2_tilemap_gfx_entries``, BG3's
  from ``DATA_bg3_tilemap_table``, as the tilemap catalogue reads them
  (:class:`~shiny_egg.tilemap_catalog.LevelTables`).
- **What fits a layer** (:func:`tilemap_fit`, :func:`offered`) is read from
  the catalogue, never written down here: a compressed tilemap of a kind and
  decompressed length some file the layer's tileset table names has, since
  the loader DMAs the file whole and an oversized one overruns the next
  tilemap in VRAM. File 0 is not offered for Layer 3, where it loads
  nothing. A setting naming any other file is kept and said
  (:func:`misfit`).
- :func:`read` is one reading of both layers for a level's header, and
  :func:`edit_slot` the file shown on a layer as the Tilemap Editor opens
  it: on the level, else where the file is drawn first.

``docs/editor/level-graphics.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from shiny_egg.graphics_png import GraphicsError
from shiny_egg.header import BG2_TILESET, BG3_TILESET
from shiny_egg.tilemap_catalog import (
    BG2_TILEMAP,
    BG3_TILEMAP,
    Kind,
    LevelTables,
    TilemapFile,
    catalogue_in,
    level_tables,
    level_tilemap_files,
    tilemap_name,
)
from shiny_egg.tilemap_layers import Slot
from shiny_egg.tilemap_rows import first_placement
from shiny_egg.tilemaps import (
    NotDrawn,
    Shown,
    Sources,
    addresses,
    level_screen,
    placement,
)
from shiny_egg.tilemaps import level as level_scene
from shiny_egg.workspace import Reads
from yi_tools.advanced_level_settings import TILEMAP_FILES, TILEMAP_LAYERS


@dataclass(frozen=True)
class TilemapLayer:
    """One file of a level's tilemaps setting."""

    #: Its index in the setting.
    index: int
    #: The layer whose tilemap it is, and what it is in a person's words.
    layer: int
    name: str
    #: The header field that picks the tileset row it is filled from.
    field: int
    #: The VRAM word address its loader writes it to.
    address: int


#: The setting's two files, in its order.
LAYERS = (
    TilemapLayer(0, 2, "Layer 2 tilemap", BG2_TILESET, BG2_TILEMAP),
    TilemapLayer(1, 3, "Layer 3 tilemap", BG3_TILESET, BG3_TILEMAP),
)
assert len(LAYERS) == TILEMAP_LAYERS
#: The file a Layer 3 tilemap of which loads nothing.
NO_FILE = 0
#: Why a setting's file number is no tilemap to offer or open.
NO_SUCH_TILEMAP = "the project has no such tilemap"


@dataclass(frozen=True)
class TilemapFit:
    """What a layer takes: a compressed tilemap whose kind and length are
    among those of the files its tileset table names."""

    layer: TilemapLayer
    kinds: frozenset[Kind]
    sizes: frozenset[int]

    def holds(self, file: TilemapFile) -> bool:
        """Whether ``file`` fits: a setting can name it, the layer loads
        something of it, and it is of the kind and length."""
        return (
            file.id is not None
            and file.id in TILEMAP_FILES
            and not (self.layer.layer == 3 and file.id == NO_FILE)
            and file.kind in self.kinds
            and file.size in self.sizes
        )

    @property
    def text(self) -> str:
        """What the layer takes, in words: ``LZ2 tilemaps of 4,096
        bytes``."""
        sizes = " or ".join(f"{size:,}" for size in sorted(self.sizes))
        return f"LZ2 tilemaps of {sizes} bytes"


def table_files(levels: LevelTables, layer: TilemapLayer) -> frozenset[int]:
    """The file numbers ``layer``'s tileset table names, file 0 (none) left
    out."""
    if layer.layer == 2:
        return frozenset(number for number, _ in levels.bg2)
    return frozenset(number for number in levels.bg3 if number != NO_FILE)


def tilemap_fit(
    files: Sequence[TilemapFile], levels: LevelTables, layer: TilemapLayer
) -> TilemapFit:
    """What ``layer`` takes: the kinds and lengths of the files of ``files``
    its tileset table names."""
    numbers = table_files(levels, layer)
    named = [one for one in files if one.id in numbers]
    if not named:
        raise GraphicsError(
            f"no file the tileset table names for the {layer.name} is in the catalog"
        )
    return TilemapFit(
        layer,
        frozenset(one.kind for one in named),
        frozenset(one.size for one in named),
    )


def offered(files: Sequence[TilemapFile], fit: TilemapFit) -> tuple[TilemapFile, ...]:
    """Every file of ``files`` that fits (:meth:`TilemapFit.holds`), in
    catalogue order."""
    return tuple(one for one in files if fit.holds(one))


def tilemap_file(files: Sequence[TilemapFile], number: int) -> TilemapFile | None:
    """Compressed tilemap ``number`` as ``files`` has it; ``None`` for a
    number it has no file of."""
    return next((one for one in files if one.id == number), None)


def tilemap_file_name(files: Sequence[TilemapFile], number: int) -> str:
    """Tilemap ``number`` as the catalogue names it, else by its table:
    ``LZ2 $E5``."""
    held = tilemap_file(files, number)
    return tilemap_name(number) if held is None else held.name


def misfit(files: Sequence[TilemapFile], fit: TilemapFit, number: int) -> str | None:
    """Why tilemap ``number`` is not offered for a layer that takes
    ``fit``; ``None`` when it fits."""
    held = tilemap_file(files, number)
    if held is None:
        return NO_SUCH_TILEMAP
    if fit.holds(held):
        return None
    return f"this layer takes {fit.text}"


def tileset_file(
    levels: LevelTables, fields: Sequence[int], layer: TilemapLayer
) -> int | None:
    """The file the tileset row ``fields`` picks gives ``layer``; ``None``
    where it gives none: BG3 tileset ``$00``, and the BG3 rows of file 0."""
    if layer.layer == 2:
        return levels.bg2[fields[BG2_TILESET]][0]
    return levels.bg3[fields[BG3_TILESET]] or None


@dataclass(frozen=True)
class TilemapsReading:
    """One reading of a level's two tilemaps: the catalogue, each layer's
    fit and the files it offers, the file the tileset gives each (``None``
    for none) and the file a load of the level decompresses for each under
    its setting (``None`` for none, :func:`level_tilemap_files`)."""

    files: tuple[TilemapFile, ...]
    fits: tuple[TilemapFit, ...]
    offered: tuple[tuple[TilemapFile, ...], ...]
    tileset: tuple[int | None, ...]
    loaded: tuple[int | None, ...]


def read(
    reads: Reads, fields: Sequence[int], tilemaps: Sequence[int | None] | None
) -> TilemapsReading:
    """Both layers for a level whose header holds ``fields``, loaded under
    the tilemaps setting ``tilemaps`` (``None`` for the tileset's files),
    the added tilemaps as ``reads`` has them."""
    files = catalogue_in(reads)
    levels = level_tables(reads.project)
    fits = tuple(tilemap_fit(files, levels, layer) for layer in LAYERS)
    return TilemapsReading(
        files,
        fits,
        tuple(offered(files, fit) for fit in fits),
        tuple(tileset_file(levels, fields, layer) for layer in LAYERS),
        level_tilemap_files(levels, fields, tilemaps),
    )


def edit_slot(
    file: TilemapFile,
    known: Sources,
    level: int,
    fields: Sequence[int],
    world: int,
    graphics: Sequence[int | None] | None,
    tilemaps: Sequence[int | None] | None,
) -> Slot | NotDrawn:
    """``file`` as the Tilemap Editor opens it from a layer of ``level``,
    whose header holds ``fields``, loaded in ``world`` under its graphics
    and tilemaps settings: on that level's scene where its load places the
    file, else on the scene it is drawn on first
    (:func:`~shiny_egg.tilemap_rows.first_placement`); why it is not drawn
    otherwise."""
    scene = level_scene(known, fields, world, level_screen(level), graphics, tilemaps)
    if addresses(file, scene, known.read):
        shown = placement(file, scene, known)
    else:
        _, shown = first_placement(file, known)
    return Slot(file, shown) if isinstance(shown, Shown) else shown
