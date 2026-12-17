"""Where in a level each BG1 tileset and palette is in effect, from its
Graphic/Palette Changers.

A changer swaps the BG1 tileset or palette when the camera reaches it, and
the swap lasts until the next one (``docs/yi/rendering-pipeline.md`` §1.1).
The cartridge keeps no map of where each holds, so the canvas sweeps the
camera from the entrance out along one axis: ``docs/editor/rendering.md``
has the rule.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from shiny_egg.header import BG1_PALETTE, BG1_TILESET, fields
from shiny_egg.level_snapshot import CELLS_TALL, CELLS_WIDE
from shiny_egg.sprites import LevelSprite, parse
from yi_tools.level_data import FIRST_SPECIAL_SPRITE, HEADER_LENGTH

#: The Graphic/Palette Changers' IDs: index ``id - $1BA``.
CHANGERS = range(FIRST_SPECIAL_SPRITE, FIRST_SPECIAL_SPRITE + 16)

#: A BG1 tileset and palette.
type Pair = tuple[int, int]


class Kind(Enum):
    """What a changer swaps: chosen by its record's column, even or odd."""

    TILESET = 0
    PALETTE = 1


@dataclass(frozen=True)
class Changer:
    kind: Kind
    #: The tileset or palette it puts in effect.
    index: int
    x: int
    y: int


def changers(sprites: Iterable[LevelSprite]) -> tuple[Changer, ...]:
    """The changers among a level's sprite records, in stream order."""
    return tuple(
        Changer(Kind(sprite.x & 1), sprite.id - CHANGERS.start, sprite.x, sprite.y)
        for sprite in sprites
        if sprite.id in CHANGERS
    )


def stream_changers(stream: bytes) -> tuple[Changer, ...]:
    """The changers of a sprite file."""
    return changers(parse(stream).sprites)


def wanted(found: Iterable[Changer]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """The tileset indexes and the palette indexes ``found`` names, each
    ascending: what a load is asked to capture. The worker skips the
    header's own, which its warm state already shows."""
    found = tuple(found)
    tilesets, palettes = (
        tuple(sorted({changer.index for changer in found if changer.kind is kind}))
        for kind in (Kind.TILESET, Kind.PALETTE)
    )
    return tilesets, palettes


class Regions:
    """The BG1 tileset and palette in effect at each cell of a level.

    The changers lie along one axis: vertical when they spread further down
    than across, else horizontal. From the entrance's position on it, the
    header's values hold out to the first changer on each side; past that,
    each changer's value holds from it outward to the next. Tilesets and
    palettes are swept apart."""

    def __init__(
        self,
        found: Iterable[Changer],
        tileset: int,
        palette: int,
        entrance: tuple[int, int],
    ) -> None:
        found = tuple(found)
        self.tileset, self.palette = tileset, palette
        spread = [
            max(values) - min(values) if values else 0
            for values in (
                [changer.x for changer in found],
                [changer.y for changer in found],
            )
        ]
        #: Whether the regions are bands of rows, not of columns.
        self.vertical = spread[1] > spread[0]
        axis = 1 if self.vertical else 0
        length = CELLS_TALL if self.vertical else CELLS_WIDE
        start = entrance[axis]
        tilesets, palettes = (
            _swept(
                [
                    ((changer.x, changer.y)[axis], changer.index)
                    for changer in found
                    if changer.kind is kind
                ],
                header,
                start,
                length,
            )
            for kind, header in ((Kind.TILESET, tileset), (Kind.PALETTE, palette))
        )
        #: The pair in effect at each row (vertical) or column.
        self.bands: tuple[Pair, ...] = tuple(zip(tilesets, palettes, strict=True))
        self.pairs: frozenset[Pair] = frozenset(self.bands)

    @property
    def header(self) -> Pair:
        return self.tileset, self.palette

    @property
    def uniform(self) -> bool:
        """Whether the header's pair holds everywhere: nothing to swap."""
        return self.pairs == {self.header}

    def at(self, x: int, y: int) -> Pair:
        """The tileset and palette in effect at cell ``x``, ``y``."""
        return self.bands[y if self.vertical else x]


def level_regions(
    found: Iterable[Changer],
    stream: bytes,
    header_bits: bytes,
    entrance: tuple[int, int],
) -> Regions:
    """The regions of a level from its object file ``stream``, whose header
    names its own BG1 tileset and palette, read by ``header_bits``."""
    header = fields(stream[:HEADER_LENGTH], header_bits)
    return Regions(found, header[BG1_TILESET], header[BG1_PALETTE], entrance)


def _swept(
    placed: list[tuple[int, int]], header: int, start: int, length: int
) -> list[int]:
    """The value in effect at each position ``0 .. length - 1``, from
    ``placed``'s (position, value) pairs in stream order: ``header`` at
    ``start``. Up from it, each pair at or past ``start`` in ascending order
    takes every position at and past its own; down, each before ``start``
    in descending order every position at and before its own. Of two at one
    position, the later in the stream holds."""
    values = [header] * length
    up = sorted((pair for pair in placed if pair[0] >= start), key=lambda p: p[0])
    for position, value in up:
        values[position:] = [value] * (length - position)
    down = sorted((pair for pair in placed if pair[0] < start), key=lambda p: -p[0])
    for position, value in down:
        values[: position + 1] = [value] * (position + 1)
    return values
