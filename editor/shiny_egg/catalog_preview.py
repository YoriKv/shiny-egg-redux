"""What the object and sprite lists' pictures are made of.

A row's picture is the game's: an object loaded in an empty copy of the
current level, its Layer 1 cropped to the cells it stamped; a sprite captured
alone in that empty level, with what :data:`COMPANIONS` says it needs
stamped beside it. :class:`CatalogBasis` is what every picture is a
function of, so a picture is kept until it changes. ``docs/editor/editing.md``
"The lists' pictures" is the design.

**An object is drawn at its home plot** (:func:`home_plot`), one of
:data:`PLOTS`, the boxes of cells a load of several objects lays them out in
(:func:`plotted_stream`). A record's decorations are drawn from numbers the
seeded generator restarts at each record from its own ID, cell and size
(``docs/yi/investigating.md``), whatever the other records are, so an object
at its home plot draws the same with others in the other plots as alone, as
long as nothing it stamps or reads reaches another plot: what
:func:`plotted_pictures` checks. One that does not prove so is drawn alone
at its home plot, and where it does not prove so there either, alone at
:data:`CELL` (:func:`object_picture`).

Qt-free.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from shiny_egg.edit import Level
from shiny_egg.header import pictured
from shiny_egg.invisible import invisible
from shiny_egg.level import CELL_SIDE, Layer1
from shiny_egg.level_snapshot import (
    CELLS_TALL,
    CELLS_WIDE,
    SCREEN_CELLS,
    LevelSnapshot,
    cell_of,
)
from shiny_egg.objects import LevelObject, LevelStream, serialize
from shiny_egg.preview import DATA_FILE, layer, names_beside, patched
from shiny_egg.project import Project
from shiny_egg.raster import BYTES_PER_PIXEL, Raster
from shiny_egg.sprite_catalog import SPECIAL, stock
from shiny_egg.sprite_properties import TABLES, WORD
from shiny_egg.sprites import LevelSprite, SpriteStream
from shiny_egg.sprites import serialize as serialize_sprites
from yi_tools.rom_map import rom_offset

#: Where the one record is placed: the middle of the level, so an object has
#: room to reach on every side and the capture's player, far up and left of
#: a sprite, stays in the level.
CELL = (CELLS_WIDE // 2, CELLS_TALL // 2)


@dataclass(frozen=True)
class Plot:
    """A box of cells an object is laid out in, its record at ``x``, ``y``."""

    left: int
    top: int
    x: int
    y: int

    def holds(self, cells: Collection[int]) -> bool:
        """Whether every one of ``cells`` lies :data:`PLOT_MARGIN` or more
        inside the box."""
        width, height = PLOT_SIZE
        return all(
            self.left + PLOT_MARGIN <= x < self.left + width - PLOT_MARGIN
            and self.top + PLOT_MARGIN <= y < self.top + height - PLOT_MARGIN
            for x, y in map(cell_of, cells)
        )


#: A plot's size in cells: three screens across and four down, so the
#: level's 16 by 8 screens hold five by two. Most objects as a click places
#: them stamp inside one.
PLOT_SIZE = (3 * SCREEN_CELLS, 4 * SCREEN_CELLS)
#: Where in its plot a record is placed: a screen's top-left cell, as
#: :data:`CELL` is, with a screen of room left of it and two above.
PLOT_RECORD = (SCREEN_CELLS, 2 * SCREEN_CELLS)
#: The cells a footprint keeps from its plot's edge, so that no two plots'
#: footprints are neighbours: a stamp reads the cells beside its own
#: (``docs/yi/level-data-engine.md`` "Behavioural patterns").
PLOT_MARGIN = 2
#: Every plot of a level, in rows; a load of several objects holds one in
#: each at most.
PLOTS = tuple(
    Plot(left, top, left + PLOT_RECORD[0], top + PLOT_RECORD[1])
    for top in range(0, CELLS_TALL - PLOT_SIZE[1] + 1, PLOT_SIZE[1])
    for left in range(0, CELLS_WIDE - PLOT_SIZE[0] + 1, PLOT_SIZE[0])
)


def home_plot(extended: bool, id: int) -> Plot:
    """The plot an object is drawn at, alone or with others: one fixed per
    object, so its picture is the same either way."""
    return PLOTS[(id + (0x100 if extended else 0)) % len(PLOTS)]


@dataclass(frozen=True)
class Companion:
    """An object record a sprite needs stamped beside it to be drawn: as a
    click places it, ``dx``, ``dy`` cells from the sprite."""

    extended: bool
    id: int
    dx: int
    dy: int


#: What a sprite's picture needs stamped beside it, by sprite ID; nothing
#: for one not named. The Boo Guys carrying a bomb scan their row for a
#: marker tile and hang without one (``docs/yi/sprite-capture.md``): extended
#: object $0F's markers, where level $7A puts them round its records at
#: cells $2B and $31. The scan reads the one nine cells away; the two
#: behind it are inside the art key's window
#: (``shiny_egg.emu.art_session.ART_WINDOW``), so the art is not kept under the
#: key of the sprite alone, which hangs.
COMPANIONS: Mapping[int, tuple[Companion, ...]] = {
    0x105: tuple(Companion(True, 0x0F, dx, 0) for dx in (-9, 2, 4)),
    0x106: tuple(Companion(True, 0x0F, dx, 0) for dx in (-4, -2, 9)),
}


@dataclass(frozen=True)
class CatalogBasis:
    """The current tab's level as its pictures see it: two that are equal
    give the same pictures."""

    project: Project
    #: How many builds have replaced the project's ROM this session.
    builds: int
    level: int
    world: int
    #: What the asks load. Compared by :attr:`pictured_header`.
    header: bytes = field(compare=False)
    seed: int
    #: The part of the patch set a picture depends on
    #: (:attr:`shiny_egg.ui.preview_set.PreviewSet.drawn_set`).
    patches: Mapping[int, bytes]
    #: The document the header is read from, for its records' sizes; not
    #: part of the basis.
    document: Level = field(compare=False, repr=False)
    #: :attr:`patches` but the asset set and the level settings' set, and the
    #: asset set alone: what a shared sprite picture is kept under
    #: (:mod:`shiny_egg.sprite_pictures`). Not part of the basis.
    code_patches: Mapping[int, bytes] = field(
        default_factory=dict, compare=False, repr=False
    )
    asset_patches: Mapping[int, bytes] = field(
        default_factory=dict, compare=False, repr=False
    )
    #: :attr:`header` less what no picture depends on
    #: (:func:`shiny_egg.header.pictured`).
    pictured_header: bytes = field(init=False, repr=False)

    def __post_init__(self) -> None:
        less = pictured(self.header, self.document.header_bits)
        object.__setattr__(self, "pictured_header", less)


def sprite_level(basis: CatalogBasis, id: int) -> bytes:
    """The level's header and the records :data:`COMPANIONS` gives sprite
    ``id``, about :data:`CELL`: none for most sprites."""
    x, y = CELL
    return _stream(
        basis,
        tuple(
            basis.document.new(companion.extended, companion.id).moved(
                x + companion.dx, y + companion.dy
            )
            for companion in COMPANIONS.get(stock(id), ())
        ),
    )


def empty_stream(basis: CatalogBasis) -> bytes:
    """The level's header alone: the empty copy every picture is taken in."""
    return _stream(basis, ())


def object_stream(basis: CatalogBasis, extended: bool, id: int) -> bytes:
    """The level's header and one record, the object as a click places it,
    at :data:`CELL`."""
    item = basis.document.new(extended, id).moved(*CELL)
    return _stream(basis, (item,))


def plotted_stream(basis: CatalogBasis, objects: Sequence[tuple[bool, int]]) -> bytes:
    """The level's header and a record of each of ``objects``, as a click
    places it, at its :func:`home_plot`; no two may share one."""
    plots = [home_plot(*object) for object in objects]
    if len(set(plots)) != len(plots):
        raise ValueError(f"{objects} share a plot")
    return _stream(
        basis,
        tuple(
            basis.document.new(*object).moved(plot.x, plot.y)
            for object, plot in zip(objects, plots, strict=True)
        ),
    )


def plotted_pictures(
    snapshot: LevelSnapshot, plots: Sequence[Plot]
) -> dict[int, Raster | None]:
    """The pictures of a load of :func:`plotted_stream`, by record index, of
    the records proven drawn as alone: each record's Layer 1 cropped to the
    cells it stamped, ``None`` where the picture shows nothing of it. A
    record is proven when the loader stamped every record, without stopping,
    and its footprint is not empty and :meth:`Plot.holds` it; none is
    otherwise."""
    footprints = snapshot.footprints
    if (
        snapshot.off_grid is not None
        or snapshot.pages_spent is not None
        or len(footprints) != len(plots)
    ):
        return {}
    proven = [
        index
        for index, (footprint, plot) in enumerate(zip(footprints, plots, strict=True))
        if footprint and plot.holds(footprint)
    ]
    if not proven:
        return {}
    layer = Layer1(snapshot)
    hidden = invisible(footprints, layer.draws)
    raster = layer.render()
    return {
        index: None if index in hidden else cropped(raster, footprints[index])
        for index in proven
    }


def sprite_stream(id: int) -> bytes:
    """One record of sprite ``id`` at :data:`CELL`, and the terminator."""
    return serialize_sprites(SpriteStream((LevelSprite(id, *CELL),)))


def captured(id: int) -> bool:
    """Whether sprite ``id`` is captured at all: special sprites never are."""
    return id < SPECIAL


def property_starts(rom: Path) -> tuple[int, ...]:
    """The ROM offset of each sprite property table
    (:data:`shiny_egg.sprite_properties.TABLES`, in its order), read from the
    symbol files beside the built ROM at ``rom``."""
    sources = [table.source for table in TABLES]
    names = names_beside(rom, sources)
    return tuple(rom_offset(names[source.symbols[0]]) for source in sources)


def with_properties(
    patches: Mapping[int, bytes],
    starts: Sequence[int],
    id: int,
    words: Sequence[int],
) -> dict[int, bytes]:
    """``patches`` with sprite ``id``'s row of each property table, at
    ``starts`` (:func:`property_starts`), holding ``words`` in their order:
    what a load shows once those words are built."""
    rows = {
        start + id * WORD: word.to_bytes(WORD, "little")
        for start, word in zip(starts, words, strict=True)
    }
    return layer(patches, rows)


def shows_alike(a: Mapping[int, bytes], b: Mapping[int, bytes], rom: bytes) -> bool:
    """Whether a load over the patch set ``a`` shows the bytes one over
    ``b`` does, ``rom`` the built ROM's: the runs that differ are written
    over the ROM's bytes they span and compared. A differing run of the data
    file is not weighed: they are not alike."""
    differing = [
        (at, run)
        for one, other in ((a, b), (b, a))
        for at, run in one.items()
        if other.get(at) != run
    ]
    if not differing:
        return True
    if any(at & DATA_FILE for at, _ in differing):
        return False
    low = min(at for at, _ in differing)
    high = max(at + len(run) for at, run in differing)
    if high > len(rom):
        return False
    window = rom[low:high]
    return patched(window, low, a) == patched(window, low, b)


def _stream(basis: CatalogBasis, objects: tuple[LevelObject, ...]) -> bytes:
    return serialize(
        LevelStream(
            basis.header, objects, unsigned_widths=basis.document.unsigned_widths
        )
    )


def object_picture(snapshot: LevelSnapshot) -> Raster | None:
    """Layer 1 of a load of :func:`object_stream`, cropped to the cells its
    record stamped; ``None`` when it stamped none or the picture shows
    nothing of it (:func:`shiny_egg.invisible.invisible`)."""
    if not snapshot.footprints or not snapshot.footprints[0]:
        return None
    footprint = snapshot.footprints[0]
    layer = Layer1(snapshot)
    if invisible((footprint,), layer.draws):
        return None
    return cropped(layer.render(), footprint)


def cropped(raster: Raster, cells: Collection[int]) -> Raster:
    """The part of ``raster``, a level's picture, in the box round
    ``cells``, :func:`~shiny_egg.level_snapshot.cell_index` numbers."""
    xs, ys = zip(*map(cell_of, cells), strict=True)
    left, top = min(xs) * CELL_SIDE, min(ys) * CELL_SIDE
    width = (max(xs) + 1) * CELL_SIDE - left
    height = (max(ys) + 1) * CELL_SIDE - top
    stride, row = raster.stride, width * BYTES_PER_PIXEL
    pixels = bytearray()
    for y in range(top, top + height):
        at = y * stride + left * BYTES_PER_PIXEL
        pixels += raster.pixels[at : at + row]
    return Raster(width, height, pixels)
