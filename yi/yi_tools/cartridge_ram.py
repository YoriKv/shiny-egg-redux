"""The cartridge RAM a build declares: the original 32 KB, or more.

The SuperFX's RAM, which holds the save files too, is as large as the
internal header says (``!Define_YI_CartridgeRAM``, ``RomMap/``). A build of
another size than the original's is given that define; one of the original
size is given none, and is the stock cartridge. ``YI/Memory/SRAM_Added.asm``
names what a larger size adds, and ``docs/yi/superfx.md`` has what is known
of it.

A feature states the least it needs as
:attr:`yi_tools.features.Feature.cartridge_ram`;
:func:`yi_tools.features.checked_ram` holds a build to it.
"""

from __future__ import annotations

#: The original cartridge's, in KB, and every size a build may have.
STOCK_RAM = 32
RAM_SIZES = (STOCK_RAM, 64, 128)

#: The bank it starts at on both CPUs' buses, and a bank's size.
RAM_BANK = 0x70
_BANK = 0x10000

#: The asar define a build's size is given as, in KB.
RAM_DEFINE = "Define_YI_CartridgeRAM"

#: Where the internal header holds the size, ``$00:FFBD``, by image offset, and
#: the byte there for each size: the RAM is 1 KB shifted left by it.
HEADER_OFFSET = 0x7FBD
HEADER_BYTES = {size: size.bit_length() - 1 for size in RAM_SIZES}


def ram_defines(size: int) -> tuple[tuple[str, str], ...]:
    """The asar defines of a build with ``size`` KB; none for the original."""
    return () if size == STOCK_RAM else ((RAM_DEFINE, str(size)),)


def declared_ram(image: bytes) -> int | None:
    """The size in KB the header of ``image`` declares, or ``None`` for one a
    build cannot have."""
    held = image[HEADER_OFFSET]
    return next((size for size, byte in HEADER_BYTES.items() if byte == held), None)


def ram_name(size: int) -> str:
    """``size`` as a person reads it: ``64 KB``."""
    return f"{size} KB"


def ram_addresses(size: int) -> str:
    """The addresses ``size`` KB gives past the original's, or the original's
    own for that size: ``$70:8000-$FFFF and bank $71``."""
    at, end = 0 if size == STOCK_RAM else STOCK_RAM * 1024, size * 1024
    found = []
    while at < end:
        bank, first = divmod(at, _BANK)
        last = min(end - bank * _BANK, _BANK) - 1
        name = f"${RAM_BANK + bank:02X}"
        whole = first == 0 and last == _BANK - 1
        found.append(f"bank {name}" if whole else f"{name}:{first:04X}-${last:04X}")
        at = bank * _BANK + last + 1
    return " and ".join(found)
