"""Which three graphics files Layer 1 has, and which BG1 palette, at each cell
of a level, from its Graphic/Palette Changers.

A changer swaps the files or the palette when the camera reaches it, and each
lasts until the next one that names the slot or a palette
(``docs/yi/layer1-changer.md``). What one loads is its row of the project's
table with Custom sprites on (:func:`read_rows`), and with it off what the
cartridge's does: its ID is a tileset or a palette. The cartridge keeps no map
of where each holds, so the canvas sweeps the camera from the entrance out
along one axis: ``docs/editor/rendering.md`` has the rule.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, NamedTuple

from shiny_egg.changer_regions import Bands, layer1_rows
from shiny_egg.header import BG1_PALETTE, BG1_TILESET, fields
from shiny_egg.sprites import LevelSprite, parse
from yi_tools import layer1_changer
from yi_tools.layer1_changer import FIRST, IDS, KEEP, OWN, SLOTS, Rows
from yi_tools.level_data import HEADER_LENGTH

if TYPE_CHECKING:
    from shiny_egg.workspace import Reads

#: Layer 1's slots in VRAM, in bytes (``DATA_03D60F``).
SLOTS_AT = (0x0000, 0x1000, 0xE000)


class Kind(Enum):
    """What a changer swaps: chosen by its record's column, even or odd."""

    TILESET = 0
    PALETTE = 1


def read_rows(reads: Reads, patched: Iterable[int]) -> Rows:
    """What each changer loads with Custom sprites on, as Save would leave the
    table, those a sprite patch has (``patched``) left out.
    :class:`~yi_tools.changer_tables.ChangerError` for a table file
    that cannot be read, by line."""
    return layer1_changer.in_force(layer1_rows(reads), patched)


@dataclass(frozen=True)
class Swap:
    """What a changer placed in a level puts in effect, each a number,
    :data:`~yi_tools.layer1_changer.KEEP` or
    :data:`~yi_tools.layer1_changer.OWN`."""

    x: int
    y: int
    #: The LZ2 file of each of Layer 1's slots.
    files: tuple[int, ...] = (KEEP,) * SLOTS
    #: What it writes to the header's BG1 Tileset, which the tile animation
    #: reads.
    tileset: int = KEEP
    palette: int = KEEP
    #: The cartridge's own code, which loads no files where its tileset is the
    #: one in effect.
    stock: bool = False


def swaps(rows: Rows | None, sprites: Iterable[LevelSprite]) -> tuple[Swap, ...]:
    """What the changers among a level's sprite records change, in stream
    order, by ``rows`` as :func:`read_rows` gives them; ``None`` with Custom
    sprites off, where they are the cartridge's. One that changes nothing is
    left out."""
    found = []
    stock = rows is None
    table = layer1_changer.STOCK if stock else rows
    for sprite in sprites:
        row = table[sprite.id - FIRST] if sprite.id in IDS else None
        if row is None:
            continue
        x, y = sprite.x, sprite.y
        if Kind(x & 1) is Kind.PALETTE:
            swap = Swap(x, y, palette=layer1_changer.palette(row), stock=stock)
        else:
            tileset = layer1_changer.tileset(sprite.id, row)
            swap = Swap(x, y, layer1_changer.files(row), tileset, stock=stock)
        if any(word != KEEP for word in (*swap.files, swap.palette)):
            found.append(swap)
    return tuple(found)


def stream_swaps(rows: Rows | None, stream: bytes) -> tuple[Swap, ...]:
    """:func:`swaps` of a sprite file."""
    return swaps(rows, parse(stream).sprites)


class Wanted(NamedTuple):
    """The numbers a load is asked for the pictures and colors of, each
    ascending (:class:`shiny_egg.emu.protocol.LoadLevel`)."""

    files: tuple[int, ...]
    palettes: tuple[int, ...]
    tilesets: tuple[int, ...]


def wanted(found: Iterable[Swap]) -> Wanted:
    """What ``found`` name: all a sweep of them can put in effect."""
    found = tuple(found)

    def numbers(words: Iterable[int]) -> tuple[int, ...]:
        return tuple(sorted(set(words) - {KEEP, OWN}))

    return Wanted(
        numbers(word for swap in found for word in swap.files),
        numbers(swap.palette for swap in found),
        numbers(swap.tileset for swap in found),
    )


class Effect(NamedTuple):
    """What Layer 1 has at a cell: each a number, or
    :data:`~yi_tools.layer1_changer.OWN` for what the level's load put
    there."""

    files: tuple[int, ...]
    tileset: int
    palette: int


#: Where no changer changed anything.
UNCHANGED = Effect((OWN,) * SLOTS, OWN, OWN)


class Regions(Bands[Effect]):
    """What is in effect at each cell of a level whose header names
    ``tileset`` and ``palette``: each slot, the tileset and the palette swept
    apart, among the changers that do not keep it."""

    def __init__(
        self,
        found: Iterable[Swap],
        tileset: int,
        palette: int,
        entrance: tuple[int, int],
    ) -> None:
        found = tuple(found)
        super().__init__(((swap.x, swap.y) for swap in found), entrance)
        start = self._start

        def sweep(word_of: Callable[[Swap], int]) -> list[int]:
            placed = (
                ((swap.x, swap.y), word)
                for swap in found
                if (word := word_of(swap)) != KEEP
            )
            return self._swept(placed, OWN)

        slots = [
            sweep(lambda swap, slot=slot: swap.files[slot]) for slot in range(SLOTS)
        ]
        tilesets = sweep(lambda swap: swap.tileset)
        if any(swap.stock for swap in found):
            loaded = _still_own(tilesets, tileset, start)
            slots = [
                [
                    OWN if index == OWN else file
                    for index, file in zip(loaded, slot, strict=True)
                ]
                for slot in slots
            ]
        named = [OWN if index == tileset else index for index in tilesets]
        colors = _still_own(sweep(lambda swap: swap.palette), palette, start)
        self.bands = tuple(
            Effect(tuple(three), index, one)
            for *three, index, one in zip(*slots, named, colors, strict=True)
        )
        self.found: frozenset[Effect] = frozenset(self.bands)

    @property
    def uniform(self) -> bool:
        """Whether the level's own hold everywhere: nothing to swap."""
        return self.found == {UNCHANGED}


def _still_own(values: list[int], own: int, start: int) -> list[int]:
    """Swept palettes, or the cartridge's tilesets, ``values`` with the
    header's number ``own`` as the level's own where no other was loaded before
    it, out from ``start``: a changer that names the number in effect loads
    nothing, and World 6 has its dark files and palette under plain ones'
    numbers."""
    values = list(values)
    for way in (range(start, len(values)), range(start - 1, -1, -1)):
        before = OWN
        for at in way:
            if values[at] == own and before == OWN:
                values[at] = OWN
            before = values[at]
    return values


def level_regions(
    found: Iterable[Swap],
    stream: bytes,
    header_bits: bytes,
    entrance: tuple[int, int],
) -> Regions:
    """The regions of a level from its object file ``stream``, whose header
    names its own BG1 tileset and palette, read by ``header_bits``."""
    header = fields(stream[:HEADER_LENGTH], header_bits)
    return Regions(found, header[BG1_TILESET], header[BG1_PALETTE], entrance)
