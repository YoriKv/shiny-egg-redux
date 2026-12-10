"""Locating and running the asar assembler.

asar reports some failures on stdout rather than by exit status, so a run is
judged on both: a non-zero status or any ``error:`` line fails it, and so does
a missing-org warning (:data:`_LOST_POSITION`). Anything less strict lets a
half-assembled ROM through as a success.

**A run that fails leaves everything it said in a log.** The exception carries
the first :data:`MESSAGE_ERRORS` error lines; the log, named in the message and
on :attr:`AsarError.log_path`, holds the command, the working directory, the
exit status and both streams whole.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from yi_tools.paths import WORK_ROOT

#: The binary for each platform: a PE, a statically linked Linux ELF, and a
#: universal (x86_64 + arm64) Mach-O, since upstream ships no macOS build.
WINDOWS_BINARY = "asar.exe"
LINUX_BINARY = "asar"
MACOS_BINARY = "asar-macos"

#: What a failed run's output is written to, in the directory the caller names.
#: One file, overwritten by the next failure: a build stops at its first failed
#: pass, so the run worth reading is always the latest.
FAILURE_LOG = "asar-failure.log"

#: How many ``error:`` lines the exception's message carries.
MESSAGE_ERRORS = 20

#: ``asar.exe`` is a console program; without this, Windows gives each run a
#: console window of its own.
_NO_WINDOW: dict[str, int] = (
    {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
)

_ERROR_LINE = re.compile(r"(^|\s)error:")
#: asar has lost its position and writes each byte at ``$008000``, file offset
#: 0, over the last. Under ``check bankcross off`` its sfxrom mapper loses the
#: position after every byte in banks $00-$3F. Only a warning to asar.
_LOST_POSITION = re.compile(r"\(Wmissing_org\)")

#: Passes run concurrently, so two failures can race for the one log file.
_LOG_LOCK = threading.Lock()


class AsarError(RuntimeError):
    """A run of the assembler that did not produce what was asked for.

    :attr:`log_path` is where that run's whole output went, or ``None`` for a
    failure that is a statement about a run rather than output from one.
    """

    def __init__(self, message: str, log_path: Path | None = None) -> None:
        super().__init__(message)
        self.log_path = log_path


def asar_binary(
    root: Path = WORK_ROOT, platform: str = sys.platform, os_name: str = os.name
) -> Path:
    """The committed asar build for this platform.

    macOS is asked for by name: a Mach-O and an ELF are both "the one without
    an extension", and Darwin reaching ``asar`` would fail at its first build
    rather than here.
    """
    if os_name == "nt":
        name = WINDOWS_BINARY
    elif platform == "darwin":
        name = MACOS_BINARY
    else:
        name = LINUX_BINARY
    if not (root / name).is_file():
        raise FileNotFoundError(
            f"no asar binary for {platform}: looked for {name} in {root}"
        )
    return root / name


def _write_log(
    log_path: Path, asar_bin: Path, args: list[str], cwd: Path, status: str, text: str
) -> Path | None:
    """Write a failed run's output; ``None`` when it cannot be written, so the
    assembler's failure is reported rather than the logger's."""
    when = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        with _LOG_LOCK:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text(
                f"{when}\n"
                f"command: {asar_bin} {' '.join(args)}\n"
                f"cwd:     {cwd}\n"
                f"status:  {status}\n\n"
                f"{text.rstrip()}\n",
                encoding="utf-8",
            )
    except OSError:
        return None
    return log_path


def _log_line(log: Path | None) -> str:
    return "" if log is None else f"\n  log:     {log}"


def run_asar(asar_bin: Path, args: list[str], cwd: Path, log_dir: Path) -> None:
    """Run asar once in ``cwd``; on failure write :data:`FAILURE_LOG` under
    ``log_dir`` and raise :class:`AsarError`."""
    log_path = log_dir / FAILURE_LOG
    try:
        proc = subprocess.run(
            [str(asar_bin), *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            errors="replace",
            **_NO_WINDOW,
        )
    except OSError as exc:
        log = _write_log(log_path, asar_bin, args, cwd, "did not launch", str(exc))
        raise AsarError(
            f"failed to launch asar ({asar_bin}): {exc}{_log_line(log)}", log
        ) from exc

    combined = f"{proc.stdout}\n{proc.stderr}"
    lines = combined.split("\n")
    errors = [
        line
        for line in lines
        if _ERROR_LINE.search(line) or _LOST_POSITION.search(line)
    ]
    if proc.returncode != 0 or errors:
        detail = "\n".join(errors[:MESSAGE_ERRORS]) if errors else combined.strip()
        log = _write_log(
            log_path, asar_bin, args, cwd, f"exit {proc.returncode}", combined
        )
        raise AsarError(
            f"asar failed (exit {proc.returncode})\n"
            f"  command: {asar_bin} {' '.join(args)}\n"
            f"  cwd:     {cwd}{_log_line(log)}\n{detail}",
            log,
        )
