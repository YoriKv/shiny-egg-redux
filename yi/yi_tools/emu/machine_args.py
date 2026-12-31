"""The ROM and labels an emulator command runs on, and how it reads a target
by them and by the source's memory defines: shared by ``yi emu run`` and
``yi emu sweep``."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from yi_tools.build_outputs import output_path, symbol_files
from yi_tools.paths import SRC_DIR, relative_or_absolute
from yi_tools.rom_versions import DEFAULT_VERSION
from yi_tools.symbols import SymbolTable, load_symbol_file, parse_target
from yi_tools.symbols_memory import MemoryMap, canonical, memory_map

#: What writes the default ROM and its symbol files.
BUILD_COMMAND = "uv run yi build --symbols"
#: Where labels come from, for a run that has none.
NO_LABELS = (
    "labels come from --sym or the two symbol files beside the ROM, "
    f"which `{BUILD_COMMAND}` writes"
)


def machine_files(rom: Path | None, sym: list[Path]) -> tuple[Path, SymbolTable | None]:
    """The ROM an emulator command loads and the labels it reads targets by.

    No ``rom`` is the default build's, which must be there with both of its
    symbol files. ``sym`` is the main pass's symbol file, then optionally the
    SuperFX pass's; without it a ROM takes the two beside it when both are
    there, and no labels otherwise."""
    if len(sym) > 2:
        raise ValueError("--sym takes the main symbol file, then the SuperFX one")
    if rom is None:
        rom = output_path(DEFAULT_VERSION)
        for needed in (rom, *(() if sym else symbol_files(rom))):
            if not needed.is_file():
                raise FileNotFoundError(
                    f"{relative_or_absolute(needed)} does not exist: build it "
                    f"with `{BUILD_COMMAND}`, or name a ROM"
                )
    if not sym and all(path.is_file() for path in symbol_files(rom)):
        sym = list(symbol_files(rom))
    if not sym:
        return rom, None
    return rom, SymbolTable(*(load_symbol_file(path) for path in sym))


def resolver(
    symbols: SymbolTable | None, src_dir: Path = SRC_DIR
) -> Callable[[str], int]:
    """``resolve(target)`` by ``symbols``, and a ``!define`` (``!NAME``,
    ``!NAME+N``) by the memory map of ``src_dir``, as ``yi symbol`` reads it,
    at its canonical address. Without labels only addresses and the defines
    that need none are accepted, and a label fails by saying where labels
    come from."""
    memory: list[MemoryMap] = []

    def define(target: str) -> int:
        name, offset = parse_target(target.strip()[1:])
        if not isinstance(name, str):
            raise ValueError(f"{target!r}: a ! is followed by a define's name")
        if not memory:
            memory.append(memory_map(src_dir, symbols.names if symbols else None))
        if name not in memory[0].defines:
            raise ValueError(
                f"no memory define !{name} in {relative_or_absolute(src_dir)}"
            )
        addr = memory[0].defines[name].addr
        if addr is None:
            needs = "" if symbols else f"; it may need labels: {NO_LABELS}"
            raise ValueError(f"!{name} does not evaluate to an address{needs}")
        return canonical(addr) + offset

    def resolve(target: str) -> int:
        if target.strip().startswith("!"):
            return define(target)
        if symbols is not None:
            return symbols.resolve(target)
        base, offset = parse_target(target)
        if isinstance(base, str):
            raise ValueError(f"{target!r} names a label; {NO_LABELS}")
        return base + offset

    return resolve
