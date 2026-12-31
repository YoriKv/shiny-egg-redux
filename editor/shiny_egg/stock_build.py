"""The stock cartridge with its symbols, which a patch import is converted
against.

An IPS or BPS addresses the stock cartridge, and an asar file names its
addresses; each import (:mod:`yi_tools.patch_import`) takes the stock image and
the stock build's two symbol files. :func:`stock` builds them from the
checkout's source and the extracted assets, no feature and no patch, into
:func:`stock_root` in the application-data directory beside ``projects/``, and
reuses that build while the stamps of its inputs are unchanged
(:func:`shiny_egg.build.roots_digest`). The first build is a minute of asar,
so a caller runs it off the UI thread.

Qt-free.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.build import BuildError, roots_digest
from shiny_egg.project import TARGET, Project, data_dir
from yi_tools.asar import AsarError
from yi_tools.assets import AssetError, read_state
from yi_tools.build import WORKERS as ASSEMBLERS
from yi_tools.build import build_rom
from yi_tools.build_outputs import symbol_files
from yi_tools.progress import Meter, Progress
from yi_tools.symbols import SymbolFile, load_symbol_file

#: The stock build's folder name, in the application-data directory.
STOCK_DIR = "stock-build"

#: The record, in the stock build's folder, of the inputs it was built from.
RECORD = ".stock-build.json"

#: About the seconds each stage of :func:`stock` takes, for its progress.
CHECK_SECONDS, BUILD_SECONDS, READ_SECONDS = 0.3, 8.0, 0.7

#: Where :func:`stock_root` answers when redirected; only :func:`use_stock_root`
#: sets it.
_root: Path | None = None


def use_stock_root(root: Path | None) -> None:
    """Point every later :func:`stock_root` call at ``root``; ``None`` puts
    the platform's back. For tests."""
    global _root
    _root = root


def stock_root() -> Path:
    return _root if _root is not None else data_dir() / STOCK_DIR


@dataclass(frozen=True)
class Stock:
    """The stock cartridge's image and its main and SuperFX symbol files."""

    image: bytes
    symbols: SymbolFile
    superfx: SymbolFile


def stock_seconds() -> float:
    """About the seconds :func:`stock` takes: a whole build where there is
    none on disk."""
    held = (stock_root() / RECORD).is_file()
    return CHECK_SECONDS + READ_SECONDS + (0 if held else BUILD_SECONDS)


def stock(
    project: Project,
    on_progress: Callable[[str], None] | None = None,
    workers: int = ASSEMBLERS,
) -> Stock:
    """The stock cartridge of ``project``'s checkout and assets, built first,
    ``workers`` assembler passes at once, where the one on disk was built
    from other inputs or is missing. ``on_progress`` hears one job, each
    line with the share of it behind (:class:`yi_tools.progress.Progress`)."""
    try:
        read_state(project.assets)
    except AssetError as error:
        raise BuildError(
            f"the game data is not extracted at {project.assets}"
        ) from error
    folder = stock_root()
    rom = folder / TARGET.output_name
    main, superfx = symbol_files(rom)
    record = folder / RECORD
    if on_progress:
        on_progress(Progress("Checking the original game", 0.0))
    wanted = roots_digest(project.roots)
    try:
        held = json.loads(record.read_text(encoding="utf-8")).get("inputs")
    except OSError, ValueError:
        held = None
    owed = held != wanted or not all(path.is_file() for path in (rom, main, superfx))
    meter = Meter(
        on_progress,
        {
            "check": CHECK_SECONDS,
            "build": BUILD_SECONDS if owed else 0.0,
            "read": READ_SECONDS,
        },
    )
    if owed:
        record.unlink(missing_ok=True)
        try:
            build_rom(
                TARGET.id,
                src_dir=project.source,
                assets_dir=project.assets,
                output_dir=folder,
                on_progress=meter.within("build"),
                symbols=True,
                workers=workers,
            )
        except AsarError as error:
            raise BuildError(str(error), error.log_path) from error
        record.write_text(
            json.dumps({"inputs": wanted}) + "\n", encoding="utf-8", newline="\n"
        )
    meter.at("read", "Reading the original game")
    return Stock(rom.read_bytes(), load_symbol_file(main), load_symbol_file(superfx))
