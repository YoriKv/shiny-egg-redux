"""Work RAM and SuperFX RAM offsets, by the ``!define`` that names them in the
source.

The emulator helpers index ``wram`` and ``gsuram`` by offset. Their constants
come from here rather than from copies of the defines: :func:`wram` and
:func:`gsuram` evaluate ``YI/Memory/`` of the source root once per process
(:data:`yi_tools.paths.SRC_DIR`, which the frozen editor carries as ``src/``)
and fail by name on a define that is not there or not in that memory.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

from yi_tools.paths import SRC_DIR
from yi_tools.symbols_memory import GSU_RAM_BANK, WRAM_BANK, canonical, memory_map

#: Where the RAM and SRAM defines live, relative to the source root.
SOURCES = ("YI/Memory",)


@cache
def _addresses(src_dir: Path) -> dict[str, int | None]:
    defines = memory_map(src_dir, sources=SOURCES).defines
    return {name: define.addr for name, define in defines.items()}


def _address(name: str, src_dir: Path) -> int:
    """The canonical address ``!name`` evaluates to."""
    addr = _addresses(src_dir).get(name)
    if addr is None:
        raise LookupError(f"!{name} is not an evaluable define of {src_dir}/YI/Memory")
    return canonical(addr)


def wram(name: str, src_dir: Path = SRC_DIR) -> int:
    """``!name`` as an offset into ``wram``: ``$7E:0000`` is 0, ``$7F:0000``
    is ``$10000``, and the low mirror is ``$7E``."""
    return offset("wram", _address(name, src_dir), f"!{name}")


def gsuram(name: str, src_dir: Path = SRC_DIR) -> int:
    """``!name`` as an offset into ``gsuram``, the SuperFX RAM banks
    ``$70`` and, on a 128 KB cartridge, ``$71``; the 65816 also reaches the
    first 8 KB through ``$6000-$7FFF``."""
    return offset("gsuram", _address(name, src_dir), f"!{name}")


def offset(memory: str, addr: int, define: str) -> int:
    """``define``, at the canonical address ``addr``, as an offset into
    ``memory``: ``wram`` and ``gsuram`` take the defines in them, ``bus``
    any. A define in another memory, or another memory, raises by name."""
    bank = addr >> 16
    if memory == "wram":
        if bank not in (WRAM_BANK, WRAM_BANK + 1):
            raise ValueError(f"{define} is ${addr:06X}, not in work RAM")
        return addr - (WRAM_BANK << 16)
    if memory == "gsuram":
        if bank not in (GSU_RAM_BANK, GSU_RAM_BANK + 1):
            raise ValueError(f"{define} is ${addr:06X}, not in the SuperFX RAM")
        return addr - (GSU_RAM_BANK << 16)
    if memory == "bus":
        return addr
    raise ValueError(
        f"{define} names a place on the bus, in wram or in gsuram, not in {memory}"
    )
