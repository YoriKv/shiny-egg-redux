"""A level's ten-byte header as its fields.

The header is fields of unequal widths packed high bit first;
``DATA_header_bit_length`` (:attr:`LevelSnapshot.header_bits`) holds each
field's bits, and the bits past the last field are no field's.
``docs/yi/level-data-engine.md`` "Data format" lists the fields;
``docs/yi/level-canvas.md`` "What the header changes" says what the ones the
canvas depends on do.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence

#: Each field by its place in the header.
BACKGROUND_COLOR = 0
BG1_TILESET = 1
BG1_PALETTE = 2
BG2_TILESET = 3
BG2_PALETTE = 4
BG3_TILESET = 5
BG3_PALETTE = 6
SPRITE_TILESET = 7
SPRITE_PALETTE = 8
MODE_FIELD = 9
ANIMATION_TILESET = 10
ANIMATION_PALETTE = 11
SCROLL_RATE = 12
MUSIC = 13
ITEM_MEMORY = 14

#: The level mode whose settings place the camera from the player before
#: the objects are loaded (``CODE_load_levelmode_09_settings``).
MODE_CAMERA_BEFORE_OBJECTS = 0x09

#: A background color from this up chooses a gradient, not CGRAM color 0
#: (``CODE_hdma_and_gradient_init``).
GRADIENT_COLORS = 0x10

#: The BG1 tileset under which a width byte is never a leftward size.
UNSIGNED_WIDTH_TILESET = 2


def widths(bits: bytes) -> bytes:
    """Each field's width in bits, in order: ``bits`` is the cartridge's
    table, which ends at its first zero."""
    return bits[: bits.index(0)]


def position(index: int, bits: bytes) -> tuple[int, int]:
    """Where field ``index`` sits: its first bit, counted from 0 at the high
    bit of the header's first byte, and its width."""
    sizes = widths(bits)
    return sum(sizes[:index]), sizes[index]


def fields(header: bytes, bits: bytes) -> tuple[int, ...]:
    """Every field of ``header``, in order."""
    packed = int.from_bytes(header, "big")
    left = len(header) * 8
    found = []
    for width in widths(bits):
        left -= width
        found.append(packed >> left & (1 << width) - 1)
    return tuple(found)


def packed(values: Sequence[int], bits: bytes, header: bytes) -> bytes:
    """:func:`fields`' inverse: ``values`` packed into a header as long as
    ``header``, whose bits past the last field are kept."""
    sizes = widths(bits)
    if len(values) != len(sizes):
        raise ValueError(f"a header has {len(sizes)} fields, not {len(values)}")
    left = len(header) * 8 - sum(sizes)
    word = int.from_bytes(header, "big") & (1 << left) - 1
    for index, (value, width) in enumerate(zip(values, sizes, strict=True)):
        if not 0 <= value < 1 << width:
            raise ValueError(f"field {index} holds {width} bits, not {value}")
        word |= value << left + sum(sizes[index + 1 :])
    return word.to_bytes(len(header), "big")


def pictured(header: bytes, bits: bytes) -> bytes:
    """``header`` with the field no picture depends on, Music, cleared: two
    alike in this draw a level, an object and a sprite the same. Item Memory
    is not such a field: a Chomp Rock's palette row reads it
    (``init_chomp_rock``)."""
    values = list(fields(header, bits))
    values[MUSIC] = 0
    return packed(values, bits, header)


def unsigned_widths(header: bytes, bits: bytes) -> bool:
    """Whether the loader reads this level's width bytes as 1 to 256
    (:attr:`shiny_egg.objects.LevelStream.unsigned_widths`)."""
    return fields(header, bits)[BG1_TILESET] == UNSIGNED_WIDTH_TILESET
