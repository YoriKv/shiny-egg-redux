"""The ROM and labels an emulator command runs on, and how it reads a target
by them: shared by ``yi emu run`` and ``yi emu sweep``."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from yi_tools.build import output_path, symbol_files
from yi_tools.paths import relative_or_absolute
from yi_tools.rom_versions import DEFAULT_VERSION
from yi_tools.symbols import SymbolTable, load_symbol_file, parse_target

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


def resolver(symbols: SymbolTable | None) -> Callable[[str], int]:
    """``resolve(target)`` by ``symbols``. Without them only addresses are
    accepted, and a label fails by saying where labels come from."""
    if symbols is not None:
        return symbols.resolve

    def addresses_only(target: str) -> int:
        base, offset = parse_target(target)
        if isinstance(base, str):
            raise ValueError(f"{target!r} names a label; {NO_LABELS}")
        return base + offset

    return addresses_only
