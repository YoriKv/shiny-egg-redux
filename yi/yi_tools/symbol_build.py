"""Symbol files kept current: built on demand when missing or older than the
source.

A stale symbol file parses and answers in the shape of a right answer, with the
addresses of the build before the edit, so a query checks first
(:func:`stale_symbols`) and builds when it must (:func:`ensure_symbols`).
:func:`load_symbol_table` is the two in one call. Reading the files is
:mod:`yi_tools.symbols`.

**A feature set has its own directory** (:func:`symbols_dir`): the stock
files are the output directory's, a build with features on is in a directory
of its own under it, so a query with features neither serves nor overwrites
the stock files, nor waits on their lock.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from yi_tools.asar import AsarError
from yi_tools.build import build_rom
from yi_tools.build_lock import build_lock
from yi_tools.build_outputs import (
    engine_symbols_path,
    superfx_symbols_path,
    symbols_path,
)
from yi_tools.features import checked, needed_ram
from yi_tools.paths import ASSETS_DIR, BUILD_DIR, SRC_DIR
from yi_tools.rom_versions import version as rom_version
from yi_tools.symbols import SymbolTable, load_symbol_file

#: Under an output directory, the folder of the feature sets' symbol builds.
FEATURES_FOLDER = "features"


def symbols_dir(output_dir: Path, features: Iterable[str]) -> Path:
    """Where the symbol files of a build with ``features`` on live:
    ``output_dir`` itself for none, else a directory of the set's own under
    it, named by its ids in declaration order. Refuses a set that cannot be
    built (:func:`yi_tools.features.checked`)."""
    held = checked(features)
    return output_dir / FEATURES_FOLDER / "+".join(held) if held else output_dir


def list_sources(src_dir: Path) -> dict[str, float]:
    """Every file under ``src_dir``, source-root-relative with forward
    slashes, and its modification time. The one walk of the tree a command
    makes, handed to whatever else needs it (:func:`stale_symbols`,
    :func:`yi_tools.codegraph.load_graph`).

    One listing per directory and one stat per entry, off the listing: the
    checkout is usually across the WSL boundary, where every call is a round
    trip.
    """
    out: dict[str, float] = {}
    prefix = os.path.join(str(src_dir), "")
    pending = [str(src_dir)]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    pending.append(entry.path)
                else:
                    name = entry.path[len(prefix) :].replace("\\", "/")
                    out[name] = entry.stat().st_mtime
    return out


def newer_sources(sources: Mapping[str, float], than: float) -> list[str]:
    """The files of a :func:`list_sources` listing modified after ``than``."""
    return sorted(name for name, mtime in sources.items() if mtime > than)


def stale_symbols(
    version_id: str,
    src_dir: Path = SRC_DIR,
    output_dir: Path = BUILD_DIR,
    sources: Mapping[str, float] | None = None,
    *,
    engine: bool = False,
) -> list[str] | None:
    """The files under ``src_dir`` newer than the target's symbol files in
    ``output_dir``, none when they are current; ``None`` when one is missing.
    The files are the main and SuperFX passes', and with ``engine`` the sound
    engine's too, which only :mod:`yi_tools.audio` reads: a reader of the
    code's labels is not sent to build for it. ``sources`` is the tree's
    listing when the caller has one."""
    files = [
        symbols_path(version_id, output_dir),
        superfx_symbols_path(version_id, output_dir),
    ]
    if engine:
        files.append(engine_symbols_path(version_id, output_dir))
    if not all(path.is_file() for path in files):
        return None
    if sources is None:
        sources = list_sources(src_dir)
    return newer_sources(sources, min(path.stat().st_mtime for path in files))


def ensure_symbols(
    version_id: str,
    src_dir: Path = SRC_DIR,
    assets_dir: Path = ASSETS_DIR,
    output_dir: Path = BUILD_DIR,
    on_progress: Callable[[str], None] | None = None,
    sources: Mapping[str, float] | None = None,
    *,
    engine: bool = False,
    features: Iterable[str] = (),
) -> tuple[Path, Path]:
    """The target's two code symbol files, built with ``features`` on, in
    their directory under ``output_dir`` (:func:`symbols_dir`); built first
    when one is missing or older than any file under ``src_dir`` (``sources``,
    its listing, when the caller has one). With ``engine``, the sound engine's
    file is held to the same (:func:`stale_symbols`).

    A stale file parses and answers in the shape of a right answer, with the
    addresses of the build before the edit, so the check is worth its walk.

    Another build into ``output_dir`` is waited for, and the check made again
    after it: what that build wrote may be current.
    """
    say = on_progress or (lambda _message: None)
    held = checked(features)
    output_dir = symbols_dir(output_dir, held)
    main = symbols_path(version_id, output_dir)
    superfx = superfx_symbols_path(version_id, output_dir)
    if stale_symbols(version_id, src_dir, output_dir, sources, engine=engine) == []:
        return main, superfx
    label = rom_version(version_id).label
    if held:
        label = f"{label} with {', '.join(held)}"
    with build_lock(output_dir, on_progress):
        changed = stale_symbols(version_id, src_dir, output_dir, sources, engine=engine)
        if changed is not None:
            if not changed:
                return main, superfx
            say(
                f"{len(changed)} source file(s) changed since the {label} symbols "
                f"were built, starting with {changed[0]} -- rebuilding them"
            )
        else:
            say(f"no {label} symbols in {output_dir} yet -- building them")
        try:
            build_rom(
                version_id,
                src_dir,
                assets_dir,
                output_dir,
                on_progress,
                symbols=True,
                features=held,
                cartridge_ram=needed_ram(held),
            )
        except AsarError as error:
            if error.log_path is None:
                raise
            # Said here, since the query that asked did not touch the source.
            raise AsarError(
                f"no {label} symbols: the source under {src_dir} does not "
                f"assemble as it is on disk -- the file named below is mid-edit, "
                f"perhaps by someone else\n{error}",
                error.log_path,
            ) from None
    return main, superfx


def load_symbol_table(
    version_id: str,
    src_dir: Path = SRC_DIR,
    assets_dir: Path = ASSETS_DIR,
    output_dir: Path = BUILD_DIR,
    on_progress: Callable[[str], None] | None = None,
    *,
    features: Iterable[str] = (),
) -> SymbolTable:
    """The target's labels in a build with ``features`` on, building its
    symbol files first if they are stale (:func:`ensure_symbols`)."""
    main, superfx = ensure_symbols(
        version_id, src_dir, assets_dir, output_dir, on_progress, features=features
    )
    return SymbolTable(load_symbol_file(main), load_symbol_file(superfx))
