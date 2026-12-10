"""The emulator the person already has: which kind it is, and starting it on
a ROM.

Test > Test ROM Externally opens the project's built ROM in it and leaves it;
Test > Test Level Externally starts it with a harness script beside the ROM
(:mod:`shiny_egg.external_run`), which only Mesen and BizHawk run. The kind
is read from the executable's name, the one thing there is to go on without
running it: an emulator renamed is one the editor treats as any other.

Two hosts spell a launch differently. **macOS**: an emulator is an ``.app``
bundle, opened with ``open -a``, or run by the program inside it when the
harness needs the environment passed *(unverified)*. **WSL**: the emulator is
usually a Windows program reached through interop, which reads Windows paths
(``wslpath -w``) and sees only the environment ``WSLENV`` names.

Qt-free.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping, Sequence
from enum import Enum
from pathlib import Path

from yi_tools.staging import is_wsl

__all__ = ["Kind", "LaunchError", "kind_of", "launch", "start"]


class LaunchError(Exception):
    """The emulator could not be started, said for the person who chose it."""


class Kind(Enum):
    """What an external emulator is, as far as the editor asks it things."""

    MESEN = "Mesen"
    BIZHAWK = "BizHawk"
    OTHER = "other"


#: Executable names, without their extension and lowercased: Mesen's builds,
#: and the prefix of BizHawk's (``EmuHawk.exe``, ``EmuHawkMono.sh``).
MESEN_NAMES = frozenset({"mesen", "mesence"})
BIZHAWK_PREFIX = "emuhawk"


def kind_of(executable: Path) -> Kind:
    stem = executable.stem.lower()
    if stem in MESEN_NAMES:
        return Kind.MESEN
    if stem.startswith(BIZHAWK_PREFIX):
        return Kind.BIZHAWK
    return Kind.OTHER


def launch(executable: Path, rom: Path) -> None:
    """Open ``rom`` in ``executable`` and leave it running, outliving the
    editor: Test ROM Externally."""
    if executable.suffix == ".app":
        command = ["open", "-a", str(executable), str(rom)]
    else:
        command = [str(executable), host_path(executable, rom)]
    _popen(executable, command, {})


def start(
    executable: Path, arguments: Sequence[str | Path], environment: Mapping[str, str]
) -> subprocess.Popen:
    """Start ``executable`` with ``arguments``, a path among them spelled
    for the emulator's host, and ``environment`` over the editor's own; the
    process, left running past the editor. A bundle is run by the program
    inside it, so the environment reaches it."""
    program = executable
    if executable.suffix == ".app":
        program = executable / "Contents" / "MacOS" / executable.stem
    command = [str(program)] + [
        host_path(executable, part) if isinstance(part, Path) else part
        for part in arguments
    ]
    return _popen(executable, command, environment)


def host_path(executable: Path, file: Path) -> str:
    """``file`` as ``executable`` opens it: a Windows path for a Windows
    program run from WSL."""
    if not (is_wsl() and executable.suffix.lower() == ".exe"):
        return str(file)
    return subprocess.run(
        ["wslpath", "-w", str(file)], capture_output=True, text=True, check=True
    ).stdout.strip()


def _popen(
    executable: Path, command: list[str], environment: Mapping[str, str]
) -> subprocess.Popen:
    if not executable.exists():
        raise LaunchError(f"There is no emulator at {executable}.")
    env = None
    if environment:
        env = {**os.environ, **environment}
        if is_wsl() and executable.suffix.lower() == ".exe":
            shared = ":".join(environment)
            before = os.environ.get("WSLENV")
            env["WSLENV"] = f"{before}:{shared}" if before else shared
    try:
        return subprocess.Popen(
            command,
            cwd=executable.parent,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            # POSIX only: the emulator stays when the editor's process group
            # ends. Windows does not end a GUI child with its parent.
            start_new_session=os.name != "nt",
        )
    except OSError as error:
        raise LaunchError(
            f"{executable.name} could not be started: {error.strerror or error}."
        ) from error
