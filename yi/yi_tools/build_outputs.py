"""Where a build leaves its ROM and its symbol files. Imports no build, so what
reads a built ROM may use it.
"""

from __future__ import annotations

from pathlib import Path

from yi_tools.paths import (
    BUILD_DIR,
    ENGINE_SYMBOLS_SUFFIX,
    SUPERFX_SYMBOLS_SUFFIX,
)
from yi_tools.rom_versions import version as rom_version


def output_path(version_id: str, output_dir: Path = BUILD_DIR) -> Path:
    """Where a build of ``version_id`` into ``output_dir`` lands."""
    return output_dir / rom_version(version_id).output_name


def symbol_files(rom: Path) -> tuple[Path, Path]:
    """The main pass's symbol file of a built ROM, and the SuperFX pass's."""
    return rom.with_suffix(".sym"), rom.with_name(
        f"{rom.stem}{SUPERFX_SYMBOLS_SUFFIX}.sym"
    )


def engine_symbol_file(rom: Path) -> Path:
    """The sound engine pass's symbol file of a built ROM: ARAM labels."""
    return rom.with_name(f"{rom.stem}{ENGINE_SYMBOLS_SUFFIX}.sym")


def engine_symbols_path(version_id: str, output_dir: Path = BUILD_DIR) -> Path:
    """The sound engine pass's symbol file for a ``symbols=True`` build."""
    return engine_symbol_file(output_path(version_id, output_dir))


def symbols_path(version_id: str, output_dir: Path = BUILD_DIR) -> Path:
    """The main pass's symbol file for a ``symbols=True`` build."""
    return symbol_files(output_path(version_id, output_dir))[0]


def superfx_symbols_path(version_id: str, output_dir: Path = BUILD_DIR) -> Path:
    """The SuperFX pass's symbol file for a ``symbols=True`` build."""
    return symbol_files(output_path(version_id, output_dir))[1]
