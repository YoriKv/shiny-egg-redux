"""The boot cache: the base level's machine, in a file beside the ROM, so the
next open of the same ROM does not boot. Disposable.

Runs in the child, and needs no core. ``docs/editor/emulator-worker.md`` has
the file and what it is keyed by.
"""

from __future__ import annotations

from pathlib import Path

from shiny_egg.emu import keyed_file
from shiny_egg.emu.keyed_file import Miss

#: The file beside the ROM.
BOOT_CACHE_SUFFIX = ".boot-state"
_MAGIC = b"shiny-egg boot\n"


def read(cache: Path, key: bytes) -> tuple[bytes | None, str]:
    """The state a boot cache holds, when it is whole and made under ``key``;
    else ``None`` and why."""
    state, miss = keyed_file.read(cache, _MAGIC, key)
    if miss is Miss.MISSING:
        return None, "no boot cache"
    if isinstance(miss, OSError):
        return None, f"the boot cache could not be read ({miss})"
    if miss is Miss.DAMAGED:
        return None, "the boot cache is damaged"
    if miss is Miss.OTHER_KEY:
        return None, "the boot cache is of another ROM, core or worker"
    return state, ""


def write(cache: Path, key: bytes, state: bytes) -> str:
    """Write the cache whole or not at all. A failure costs the next open its
    boot and nothing else. What happened, in words."""
    error = keyed_file.write(cache, _MAGIC, key, state)
    if error is not None:
        return f"the boot cache was not written ({error})"
    return "the boot cache was written"
