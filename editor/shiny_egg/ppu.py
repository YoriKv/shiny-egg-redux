"""The PPU registers that place and blend Layers 2 and 3 and the backdrop, as
one block of bytes.

:attr:`shiny_egg.level_snapshot.LevelSnapshot.registers` holds them in the
order of :class:`Registers`' fields, a byte each, the value the register was
last written with: the worker encodes them, :mod:`shiny_egg.background` reads
them. Qt-free. ``docs/yi/bg23-rendering.md`` says what each holds in a level.
"""

from __future__ import annotations

from dataclasses import astuple, dataclass, fields

#: The two screens a layer can be enabled on.
MAIN, SUB = "main", "sub"
#: Each BG mode's bits a pixel for BG1, BG2 and BG3; ``None`` where the
#: layer is not a picture (mode 2's BG3 is offsets) or not there.
DEPTHS: dict[int, tuple[int | None, int | None, int | None]] = {
    0: (2, 2, 2),
    1: (4, 4, 2),
    2: (4, 4, None),
    3: (8, 4, None),
    4: (8, 2, None),
    5: (4, 2, None),
    6: (4, None, None),
    7: (None, None, None),
}


@dataclass(frozen=True)
class Registers:
    """A byte each, named for the register, in the block's order."""

    #: ``$2105``: the BG mode in bits 0-2, mode 1's BG3 priority in bit 3,
    #: and a 16 by 16 tile size per layer in bits 4-7.
    bgmode: int
    #: ``$2108``, ``$2109``: a tilemap's word address in bits 2-7, in 1 KB
    #: words, and its size in bits 0-1.
    bg2sc: int
    bg3sc: int
    #: ``$210B``, ``$210C``: a nibble a layer, its characters' word address
    #: in 4 KB words; BG1 and BG3 in the low nibble.
    bg12nba: int
    bg34nba: int
    #: ``$212C``, ``$212D``: the layers on the main screen and the subscreen.
    tm: int
    ts: int
    #: ``$2130``: bit 1 adds the subscreen, not the fixed color.
    cgwsel: int
    #: ``$2131``: bit 7 subtracts, bit 6 halves, bits 0-5 the layers color
    #: math applies to, the backdrop in bit 5.
    cgadsub: int
    #: ``$2132``: the fixed color COLDATA's writes left, red, green and
    #: blue of 0 to 31.
    fixed_red: int
    fixed_green: int
    fixed_blue: int

    @classmethod
    def decode(cls, block: bytes) -> Registers:
        if len(block) != LENGTH:
            raise ValueError(f"a register block is {LENGTH} bytes, not {len(block)}")
        return cls(*block)

    def encode(self) -> bytes:
        return bytes(astuple(self))

    @property
    def mode(self) -> int:
        """The BG mode, 0 to 7."""
        return self.bgmode & 7

    def large_tiles(self, layer: int) -> bool:
        """Whether BG ``layer``'s tilemap words are 16 by 16 tiles."""
        return bool(self.bgmode >> (3 + layer) & 1)

    def tilemap(self, layer: int) -> tuple[int, int, int]:
        """BG ``layer``'s tilemap: its byte address in VRAM, and its width
        and height in tilemap words, 32 or 64 each."""
        return screen((self.bg2sc, self.bg3sc)[layer - 2])

    def characters(self, layer: int) -> int:
        """BG ``layer``'s characters' byte address in VRAM."""
        return character_base(self.bg12nba if layer < 3 else self.bg34nba, layer)

    def enabled(self, layer: int, screen: str) -> bool:
        """Whether BG ``layer`` is on ``screen``, :data:`MAIN` or :data:`SUB`."""
        return bool((self.tm if screen == MAIN else self.ts) >> (layer - 1) & 1)

    @property
    def backdrop_math(self) -> bool:
        return bool(self.cgadsub & 0x20)

    @property
    def subtracts(self) -> bool:
        return bool(self.cgadsub & 0x80)

    @property
    def halves(self) -> bool:
        return bool(self.cgadsub & 0x40)

    @property
    def adds_subscreen(self) -> bool:
        return bool(self.cgwsel & 0x02)

    @property
    def fixed(self) -> tuple[int, int, int]:
        """The fixed color, red, green and blue of 0 to 31."""
        return self.fixed_red, self.fixed_green, self.fixed_blue


LENGTH = len(fields(Registers))


def screen(sc: int) -> tuple[int, int, int]:
    """A BGnSC value's tilemap: its byte address in VRAM, and its width and
    height in tilemap words, 32 or 64 each."""
    return (sc & 0xFC) << 9, 64 if sc & 1 else 32, 64 if sc & 2 else 32


def character_base(nba: int, layer: int) -> int:
    """BG ``layer``'s characters' byte address in VRAM, from the BG12NBA or
    BG34NBA value ``nba``: odd layers in the low nibble."""
    return (nba >> (4 * (1 - layer % 2)) & 0xF) << 13
