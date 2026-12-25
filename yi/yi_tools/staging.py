"""Assemble on the machine's own disk.

Under WSL a checkout on a Windows drive is reached over 9p, where every file
open or failed lookup is a round trip to the Windows side. A build opens the
source tree on every pass and looks each ``incbin`` up along the include path,
and those round trips, not the assembling, are most of its time. So a staged
build copies what it reads -- the source root, the assets root and the
compile cache -- to local scratch, builds there, and copies back what it
leaves: the ROM, its symbols, a failure log, the new cache entries and the
kept audio assemblies.

The copy runs many files at once, because it is bound by each file's round
trip rather than by bandwidth. Staging is skipped where it would not pay
(:func:`staging_would_help`).
"""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

#: Where the Windows drives are mounted under WSL.
INTEROP_ROOT = "/mnt/"

#: Files copied at once.
COPY_WORKERS = 16


def is_wsl() -> bool:
    if os.name == "nt":
        return False
    try:
        return "microsoft" in Path("/proc/sys/kernel/osrelease").read_text().lower()
    except OSError:
        return False


def staging_would_help(*paths: Path) -> bool:
    """Whether building from a local copy of ``paths`` is faster: under WSL,
    with one of them on a Windows drive and scratch space that is not."""
    if not is_wsl():
        return False
    if not any(str(path.resolve()).startswith(INTEROP_ROOT) for path in paths):
        return False
    return not str(Path(tempfile.gettempdir()).resolve()).startswith(INTEROP_ROOT)


def copy_tree(source: Path, destination: Path) -> list[Path]:
    """Copy the files under ``source`` to ``destination``, many at once, and
    return their paths relative to ``source``. A missing ``source`` copies
    nothing. A copy keeps its file's modification time: the compile step
    knows an unchanged file by its stamp (:func:`yi_tools.packed.price`)."""
    files: list[Path] = []
    for root, _dirs, names in os.walk(source):
        here = Path(root)
        (destination / here.relative_to(source)).mkdir(parents=True, exist_ok=True)
        files += [(here / name).relative_to(source) for name in names]
    with ThreadPoolExecutor(COPY_WORKERS) as pool:
        list(
            pool.map(
                lambda path: shutil.copy2(source / path, destination / path), files
            )
        )
    return files


@contextmanager
def scratch(
    enabled: bool, on_progress: Callable[[str], None] | None = None
) -> Iterator[Path | None]:
    """A local scratch folder for the block, removed after it; ``None`` when
    not ``enabled``."""
    if not enabled:
        yield None
        return
    root = Path(tempfile.mkdtemp(prefix="yi-build-"))
    try:
        if on_progress:
            on_progress(f"staging the build in {root}")
        yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)


@contextmanager
def staged_source(
    src_dir: Path, on_progress: Callable[[str], None] | None = None
) -> Iterator[Path]:
    """``src_dir``, or a local copy of it for the block where that is faster
    (:func:`staging_would_help`)."""
    with scratch(staging_would_help(src_dir), on_progress) as root:
        if root is None:
            yield src_dir
            return
        copy_tree(src_dir, root / "src")
        yield root / "src"
