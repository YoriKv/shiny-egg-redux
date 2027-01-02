"""Where the checkout keeps things, the names a source root is made of, the
command-line options that name the trees and IDs, how a file in one is
replaced, and how a build writes a derived fragment.

**A file in a tree is replaced, never rewritten** (:func:`replace_file`): the
editor's build trees hard-link the checkout's files, so writing into one in
place would write into every tree that links it.

A leaf: it imports nothing of this package, so any module may name a path
through it. :mod:`yi_tools.build` names the three trees too, for the callers
that read them there.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath

#: The ``yi/`` package directory, where the committed asar binaries live, and
#: the repository root above it. In the frozen editor both are the bundle's
#: data root (PyInstaller's ``sys._MEIPASS``, this package's parent there),
#: where ``packaging/build.py`` puts ``src/``, the assembler and
#: ``mesen-cores/`` as they sit in a checkout.
WORK_ROOT = Path(__file__).resolve().parent.parent
#: Whether this is the frozen editor, whose person has no checkout and no
#: ``yi`` command.
FROZEN: bool = getattr(sys, "frozen", False)
REPOSITORY = WORK_ROOT if FROZEN else WORK_ROOT.parent

#: The checkout's source root, assets root and build output.
SRC_DIR = WORK_ROOT / "src"
ASSETS_DIR = WORK_ROOT / "assets"
BUILD_DIR = WORK_ROOT / "build"

#: The two halves of a source root. Fixed names: the game folder is passed as
#: ``MainFolder`` and the framework reaches it as ``../<MainFolder>/``, and the
#: entry point is reached from the game folder as ``../Global/``.
GAME_FOLDER = "YI"
GLOBAL_FOLDER = "Global"

#: The source's own copy of each file a build may write onto the include path,
#: relative to the game folder. It is searched after every other root, so a
#: copy a build writes shadows it; beside the file that includes it, asar
#: would find it before the include path.
DEFAULTS = "Features/Defaults"

#: What a symbol-emitting build adds to the SuperFX program's symbol file name.
SUPERFX_SYMBOLS_SUFFIX = "-superfx"
#: And to the sound engine's, whose labels are ARAM addresses.
ENGINE_SYMBOLS_SUFFIX = "-spc700"

#: What a file being written is called until it is renamed over its place:
#: ``.<name>`` and this. Nothing names it, so asar never reads one.
PARTIAL_SUFFIX = ".partial"


def add_source_argument(parser: argparse.ArgumentParser) -> None:
    """``--src`` on a command's parser, defaulting to the checkout's."""
    parser.add_argument(
        "--src",
        type=Path,
        default=SRC_DIR,
        help="source root holding YI/ and Global/ (default yi/src)",
    )


def add_tree_arguments(
    parser: argparse.ArgumentParser, assets: str, output: str | None = None
) -> None:
    """``--src``, ``--assets`` and, given ``output``, ``--output-dir`` on a
    command's parser, defaulting to the checkout's. ``assets`` and ``output``
    say what the command does with each."""
    add_source_argument(parser)
    parser.add_argument(
        "--assets", type=Path, default=ASSETS_DIR, help=f"{assets} (default yi/assets)"
    )
    if output is not None:
        parser.add_argument(
            "--output-dir",
            type=Path,
            default=BUILD_DIR,
            help=f"{output} (default yi/build)",
        )


def hex_id(text: str) -> int:
    """An argparse ``type`` for an ID written in hex, ``$113``, ``0x113`` or
    ``113``: refused by name when it is not."""
    try:
        return int(text.removeprefix("$").removeprefix("0x"), 16)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is no hex ID") from None


def write_overlay(
    output_dir: Path, folder: str, fragment: PurePosixPath, text: str | None
) -> Path | None:
    """Clear ``output_dir``/``folder``, a build's include root of one derived
    fragment, and write ``text`` to ``fragment`` under it; that root, or
    ``None`` with no ``text``, so the source's own fragment is read."""
    root = output_dir / folder
    if root.exists():
        shutil.rmtree(root)
    if text is None:
        return None
    path = root / fragment
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return root


def relative_or_absolute(path: Path, start: Path | None = None) -> str:
    """``path`` spelled from ``start`` (the working directory by default), or
    absolute where Windows has no relative spelling (another drive)."""
    try:
        return os.path.relpath(path, start)
    except ValueError:
        return str(path)


def replace_file(destination: Path, write: Callable[[Path], None]) -> None:
    """Make ``destination`` what ``write`` puts at the path it is given: a
    file beside it, renamed over it, so a reader sees the old file or the new
    one and never a missing or a partial one. A rename replaces the directory
    entry: another hard link to the old file keeps the old bytes, never
    written through. A write or rename that fails removes the file beside
    and raises."""
    beside = destination.with_name(_partial_name(destination.name))
    beside.unlink(missing_ok=True)
    try:
        write(beside)
        os.replace(beside, destination)
    except BaseException:
        beside.unlink(missing_ok=True)
        raise


def publish(path: Path, data: bytes) -> None:
    """Make ``path`` hold ``data``, where other processes may write or read it
    at the same time: written beside it under a name of its own and moved into
    place, so a reader never sees part of it. Windows refuses to replace a
    file another process has open: that one stays, and only a ``path`` that is
    not there raises."""
    handle, beside = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".part"
    )
    with os.fdopen(handle, "wb") as file:
        file.write(data)
    try:
        os.replace(beside, path)
    except PermissionError:
        os.unlink(beside)
        if not path.exists():
            raise


def emptied(folder: Path) -> Path:
    """``folder``, made and empty: what an earlier build left there goes."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    return folder


def is_partial(path: Path | PurePosixPath) -> bool:
    """Whether ``path`` is named as :func:`replace_file`'s file being written:
    one a killed process left, when nothing is writing."""
    name = path.name.removesuffix(PARTIAL_SUFFIX)[1:]
    return bool(name) and path.name == _partial_name(name)


def _partial_name(name: str) -> str:
    return f".{name}{PARTIAL_SUFFIX}"
