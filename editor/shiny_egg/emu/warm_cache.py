"""The warm states beside a ROM: each level's game-mode load, one file per
level and world in a folder beside the ROM, so a level entered in an earlier
session loads as a repeat load does; and beside each, the level's playing
machine run from it, so its sprite art does not run the fade-in again.
Disposable.

Runs in the child, and needs no core. ``docs/editor/emulator-worker.md`` has
the files and what each is keyed by.
"""

from __future__ import annotations

import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.emu import keyed_file
from shiny_egg.emu.keyed_file import Miss
from yi_tools.level_data import WORLDS

#: The folder beside the ROM.
WARM_CACHE_SUFFIX = ".warm-states"
#: The version of what a game-mode load keeps and of the files' layout. Raise
#: it with any change to either, here or in ``Session._arrive``: a file made
#: by another version is then not used.
WARM_VERSION = 1
_MAGIC = b"shiny-egg warm\n"
#: The version of what a level's playing machine is and of its file. Raise it
#: with any change to either, here or in ``ArtCapture._playing``: a playing
#: file made by another version is then not used, and the warm states stay.
PLAY_VERSION = 1
_PLAY_MAGIC = b"shiny-egg play\n"
#: The name of a file this module writes: a level, a world, and ``.play``
#: for a playing machine's.
_NAME = re.compile(r"([0-9A-F]{2})-([0-9])(\.play)?")
#: The world, the BG3 flag, then the lengths of the header, the state, VRAM,
#: CGRAM, the registers and the gradient, whose bytes follow in that order.
_LAYOUT = struct.Struct("<BB6I")


@dataclass(frozen=True)
class Warm:
    """A level as its game-mode load left it, its VRAM's animated strips on
    their first frame (:mod:`shiny_egg.emu.tile_animation`)."""

    header: bytes
    world: int
    state: bytes
    vram: bytes
    cgram: bytes
    registers: bytes
    gradient: bytes
    bg3_tilemap_loaded: bool


def warm_file(folder: Path, level: int, world: int) -> Path:
    """The file of ``level`` in ``world`` in the folder beside the ROM."""
    return folder / f"{level:02X}-{world}"


def play_file(folder: Path, level: int, world: int) -> Path:
    """The file of ``level``'s playing machine in ``world``, beside its warm
    state's."""
    return folder / f"{level:02X}-{world}.play"


def prune(folder: Path, levels: frozenset[int]) -> str:
    """Delete everything in ``folder`` that is not a warm state's or a
    playing machine's file of one of ``levels`` in a world, stray temp files
    of a killed write included. What happened, in words."""
    try:
        entries = list(folder.iterdir())
    except FileNotFoundError:
        return "no warm-state folder"
    except OSError as error:
        return f"the warm-state folder could not be read ({error})"
    removed, failed = 0, []
    for entry in entries:
        named = _NAME.fullmatch(entry.name)
        if (
            named is not None
            and int(named[1], 16) in levels
            and 1 <= int(named[2]) <= WORLDS
        ):
            continue
        try:
            entry.unlink()
        except OSError as error:
            failed.append(f"{entry.name} ({error})")
        else:
            removed += 1
    said = f"{removed} files removed from the warm-state folder"
    if failed:
        said += f"; not removed: {', '.join(failed)}"
    return said


def play_key(warm_key: bytes) -> bytes:
    """A playing machine's key: its warm state's, and :data:`PLAY_VERSION`."""
    return keyed_file.key(warm_key, b"play %d" % PLAY_VERSION)


def read(path: Path, key: bytes) -> tuple[Warm | None, str]:
    """The warm state a file holds, when it is whole and made under ``key``;
    else ``None`` and why."""
    body, miss = keyed_file.read(path, _MAGIC, key)
    if miss is Miss.MISSING:
        return None, f"no warm state in {path.name}"
    if isinstance(miss, OSError):
        return None, f"the warm state could not be read ({miss})"
    if miss is Miss.DAMAGED:
        return None, f"the warm state in {path.name} is damaged"
    if miss is Miss.OTHER_KEY:
        return None, f"the warm state in {path.name} was made under another key"
    return _decode(zlib.decompress(body)), f"the warm state from {path.name}"


def write(path: Path, key: bytes, warm: Warm) -> str:
    """Write the file whole or not at all, making the folder. A failure costs
    the next session this level's game-mode load and nothing else. What
    happened, in words."""
    return _write(path, _MAGIC, key, zlib.compress(_encode(warm), 1), "warm state")


def read_play(path: Path, key: bytes) -> tuple[bytes | None, str]:
    """The playing machine a file holds, when it is whole and made under
    ``key``; else ``None`` and why."""
    body, miss = keyed_file.read(path, _PLAY_MAGIC, key)
    if miss is Miss.MISSING:
        return None, f"no playing machine in {path.name}"
    if isinstance(miss, OSError):
        return None, f"the playing machine could not be read ({miss})"
    if miss is Miss.DAMAGED:
        return None, f"the playing machine in {path.name} is damaged"
    if miss is Miss.OTHER_KEY:
        return None, f"the playing machine in {path.name} was made under another key"
    return body, f"the playing machine from {path.name}"


def write_play(path: Path, key: bytes, state: bytes) -> str:
    """Write a playing machine's file whole or not at all, making the
    folder, uncompressed: the savestate is close to incompressible. A
    failure costs the next session the run to play and nothing else. What
    happened, in words."""
    return _write(path, _PLAY_MAGIC, key, state, "playing machine")


def _write(path: Path, magic: bytes, key: bytes, body: bytes, what: str) -> str:
    try:
        path.parent.mkdir(exist_ok=True)
    except OSError as error:
        return f"the {what} was not written ({error})"
    error = keyed_file.write(path, magic, key, body)
    if error is not None:
        return f"the {what} was not written ({error})"
    return f"the {what} was written to {path.name}"


def _encode(warm: Warm) -> bytes:
    parts = (
        warm.header,
        warm.state,
        warm.vram,
        warm.cgram,
        warm.registers,
        warm.gradient,
    )
    return b"".join(
        (
            _LAYOUT.pack(
                warm.world, warm.bg3_tilemap_loaded, *(len(part) for part in parts)
            ),
            *parts,
        )
    )


def _decode(body: bytes) -> Warm:
    world, bg3, *lengths = _LAYOUT.unpack_from(body)
    at = _LAYOUT.size
    parts = []
    for length in lengths:
        parts.append(body[at : at + length])
        at += length
    header, state, vram, cgram, registers, gradient = parts
    return Warm(header, world, state, vram, cgram, registers, gradient, bool(bg3))
