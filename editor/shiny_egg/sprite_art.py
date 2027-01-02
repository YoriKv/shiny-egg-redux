"""What the game drew for one sprite record, as a picture.

The emulator worker (:mod:`shiny_egg.emu`) makes the cartridge draw a record
and fills one of these; the sprite plane lays it over the level. It holds
bytes and nothing that needs a core. ``docs/editor/sprites.md`` is the design.

Qt-free.
"""

from __future__ import annotations

import struct
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from shiny_egg.raster import BYTES_PER_PIXEL, Raster


@dataclass(frozen=True)
class InEffect:
    """What a level's sprites draw with at a place in it: its header's and its
    graphics setting's, or what a Sprite Graphics Changer before it loaded
    (:mod:`shiny_egg.sprite_regions`)."""

    #: The graphics file in each of the six sprite slots.
    files: bytes
    #: The header's Sprite Palette value whose colors CGRAM rows 14 and 15 hold.
    palette: int


#: What is in effect at each record where a Sprite Graphics Changer makes it
#: other than the level's own, of a level where none does.
NO_CHANGES: Mapping[int, InEffect] = MappingProxyType({})

#: The sprites whose art depends on how BG2 follows the camera, by stock ID: a
#: custom sprite counts as its base. An edit of BG2's rates in the level's
#: BG scroll setting captures these again and no other
#: (``docs/editor/scroll-settings.md``, before a build).
SCROLLED_BY_BG2 = frozenset(
    (
        0x083,  # Bowser Fight Cloud
        0x0A6,  # Incoming Chomp
        0x0A7,  # Incoming Chomp, a group
        0x0AA,  # Background Shy Guy
    )
)
#: BG2's rates in a level's BG scroll setting, as art is asked for under them:
#: the X word, then the Y word. None where they are the built ROM's.
BUILT_RATES = b""


@dataclass(frozen=True)
class SpriteArt:
    """Every OAM entry the record's sprite drew, and those of the sprites it
    spawned, composited back to front."""

    #: Where the picture's top-left pixel is, from the top-left pixel of the
    #: cell the record names. Signed: a sprite draws above and left of its
    #: cell as readily as below and right.
    x: int
    y: int
    #: Transparent where nothing was drawn. Never empty: a record that drew
    #: nothing has no art at all.
    raster: Raster
    #: The game does not show this while the record is left alone: it is
    #: what the record becomes once the player wakes or reveals it.
    hidden: bool = False
    #: The CGRAM entries its OAM pieces draw with: every non-zero color
    #: index of every character, covered or not
    #: (:func:`shiny_egg.sprite_compose.compose`). Empty for art not
    #: composed from pieces.
    colors: frozenset[int] = field(default=frozenset())
    #: The characters its OAM pieces draw, each as the VRAM byte address of
    #: its first byte, the CGRAM row it is drawn in (8-15) and its 32 bytes
    #: as the capture's VRAM held them, blank ones (every pixel color 0)
    #: left out: where its graphics come from
    #: (:mod:`shiny_egg.graphics_source`). Empty for art not composed from
    #: pieces.
    characters: frozenset[tuple[int, int, bytes]] = field(default=frozenset())


#: The bytes of :func:`color_mask`: a bit for each of CGRAM's 256 entries.
MASK_BYTES = 32


def color_mask(colors: Iterable[int]) -> bytes:
    """CGRAM entries as :data:`MASK_BYTES` bytes, entry ``n`` bit ``n % 8``
    of byte ``n // 8``."""
    mask = 0
    for entry in colors:
        if not 0 <= entry < MASK_BYTES * 8:
            raise ValueError(f"no CGRAM entry {entry}")
        mask |= 1 << entry
    return mask.to_bytes(MASK_BYTES, "little")


def mask_colors(mask: bytes) -> frozenset[int]:
    """The CGRAM entries a :func:`color_mask` holds."""
    if len(mask) != MASK_BYTES:
        raise ValueError(f"a color mask is {MASK_BYTES} bytes, not {len(mask)}")
    bits = int.from_bytes(mask, "little")
    return frozenset(entry for entry in range(MASK_BYTES * 8) if bits >> entry & 1)


#: A character of :attr:`SpriteArt.characters` as :func:`pack_characters`
#: writes it: its VRAM byte address, its CGRAM row and its 32 bytes.
CHARACTER = struct.Struct("<HB32s")


def pack_characters(characters: Iterable[tuple[int, int, bytes]]) -> bytes:
    """:attr:`SpriteArt.characters` as bytes, a :data:`CHARACTER` each, in
    order."""
    return b"".join(CHARACTER.pack(*one) for one in sorted(characters))


def unpack_characters(packed: bytes) -> frozenset[tuple[int, int, bytes]]:
    """The characters :func:`pack_characters` wrote."""
    if len(packed) % CHARACTER.size:
        raise ValueError(f"{len(packed)} bytes are not whole characters")
    return frozenset(CHARACTER.iter_unpack(packed))


#: The header :func:`pack_placed` writes before the pixels: x, y, width and
#: height.
PLACED = struct.Struct("<hhHH")


def pack_placed(art: SpriteArt) -> bytes:
    """``art``'s place, size and pixels, as the caches beside the ROM keep
    them: a :data:`PLACED` header, then the pixels."""
    raster = art.raster
    return PLACED.pack(art.x, art.y, raster.width, raster.height) + raster.pixels


def unpack_placed(body: bytes, at: int) -> tuple[int, int, Raster, int]:
    """The x, y and raster :func:`pack_placed` wrote at ``at`` in ``body``,
    and where its bytes end."""
    x, y, width, height = PLACED.unpack_from(body, at)
    start = at + PLACED.size
    end = start + width * height * BYTES_PER_PIXEL
    return x, y, Raster(width, height, bytearray(body[start:end])), end
