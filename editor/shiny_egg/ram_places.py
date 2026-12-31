"""What the test window's RAM Watch reads: a place typed as a RAM
define's name or an address, turned into a range of work RAM or SuperFX RAM
a pump reads (:data:`~shiny_egg.play_request.Read`), and the bytes read
shown as a value or as rows.

Qt-free. ``docs/editor/test-debugging.md`` is the design.
"""

from __future__ import annotations

from dataclasses import dataclass

from yi_tools.emu import ram
from yi_tools.symbols_memory import GSU_RAM_BANK, WRAM_BANK, canonical

#: The bytes a memory's banks span, by the name a pump reads it by. A cartridge
#: with less SuperFX RAM mirrors it over them.
SIZES = {"wram": 0x20000, "gsuram": 0x20000}
#: Bytes a viewer row shows, and the rows it shows.
ROW_BYTES = 16
ROWS = 16


class NotAPlace(ValueError):
    """What was typed names no RAM: said to the person as it is."""


@dataclass(frozen=True)
class Place:
    """A byte of RAM: the memory a pump reads and the offset into it, and
    the address on the 65816's bus, ``$BB:AAAA``."""

    memory: str
    offset: int

    @property
    def address(self) -> int:
        bank = WRAM_BANK if self.memory == "wram" else GSU_RAM_BANK
        return (bank << 16) + self.offset

    def read(self, length: int) -> tuple[str, int, int]:
        """The range of ``length`` bytes from here, cut at the memory's end."""
        return self.memory, self.offset, min(length, SIZES[self.memory] - self.offset)


def place(text: str) -> Place:
    """``text`` as a place: a define of ``YI/Memory`` with or without its
    ``!`` (``RAM_YI_Global_FrameCounterLo``), or an address in hex, with or
    without ``$`` and a bank's colon (``$7E0030``, ``7E:0030``, ``$0030``).
    An address of a bank's low mirror or SuperFX window is the RAM behind
    it. Raises :class:`NotAPlace` naming what is wrong."""
    typed = text.strip()
    if not typed:
        raise NotAPlace("type a RAM define's name or an address")
    name = typed.removeprefix("!")
    if name[0].isalpha() and not _is_hex(name):
        for memory, offset_of in (("wram", ram.wram), ("gsuram", ram.gsuram)):
            try:
                return Place(memory, offset_of(name))
            except ValueError:
                continue
            except LookupError:
                raise NotAPlace(f"!{name} is not a RAM define of the game") from None
        raise NotAPlace(f"!{name} is not in work RAM or the SuperFX RAM")
    digits = typed.removeprefix("$").replace(":", "")
    if not _is_hex(digits) or len(digits) > 6:
        raise NotAPlace(f"{typed} is not an address")
    address = canonical(int(digits, 16))
    bank = address >> 16
    if bank in (WRAM_BANK, WRAM_BANK + 1):
        return Place("wram", address - (WRAM_BANK << 16))
    if bank in (GSU_RAM_BANK, GSU_RAM_BANK + 1):
        return Place("gsuram", address - (GSU_RAM_BANK << 16))
    raise NotAPlace(f"${address:06X} is not in work RAM or the SuperFX RAM")


def _is_hex(text: str) -> bool:
    return bool(text) and all(c in "0123456789abcdefABCDEF" for c in text)


def value(read: bytes, wide: bool) -> str:
    """A watch's bytes as its value: ``$XX (n)`` or ``$XXXX (n)``, little
    endian."""
    number = int.from_bytes(read[: 2 if wide else 1], "little")
    return f"${number:0{4 if wide else 2}X} ({number})"


def rows(start: Place, read: bytes) -> list[str]:
    """A viewer's bytes as rows of :data:`ROW_BYTES`, each led by its
    address."""
    return [
        f"{_bus(start.address + at)}  "
        + " ".join(f"{byte:02X}" for byte in read[at : at + ROW_BYTES])
        for at in range(0, len(read), ROW_BYTES)
    ]


def _bus(address: int) -> str:
    return f"${address >> 16:02X}:{address & 0xFFFF:04X}"
