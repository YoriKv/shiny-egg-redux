"""MSU-1 data: the file a build with :data:`yi_tools.features.MSU1` writes
beside its ROM, and the feature in an image.

**The file is a stamp, then parts back to back.** A part is a name and its
bytes (:class:`Part`), and :func:`lay_out` puts the parts in the order given
and answers each one's offset in the file (:class:`MsuFile`). The stamp is
:data:`STAMP_BYTES` at offset 0: :data:`MARK`, then the first
:data:`HASH_BYTES` of the SHA-1 of everything after the stamp. The ROM holds
the same bytes and its boot check compares them all, so two builds with the
same parts share a file and any other file fails.

**The build writes three things**: before assembling, the stamp as asm on the
include path (:func:`write_stamp`), ahead of the source's own, which is the
stamp of a file of no parts; after, the file beside the ROM as
:func:`msu_path` names it (:func:`write_beside`). ``docs/yi/msu1.md`` has the
file and the ROM's side.

:func:`identify` tells the feature in an image.

Standard library only.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from yi_tools.features import MSU1
from yi_tools.paths import DEFAULTS, GAME_FOLDER, replace_file, write_overlay
from yi_tools.sites import (
    JSL,
    CannotLocate,
    Holding,
    Hook,
    Identified,
    Site,
    Step,
    hooked,
)

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

#: The stamp's first bytes, the same in every build's file.
MARK = b"YIMSUDAT"
#: The bytes of the parts' SHA-1 the stamp keeps after :data:`MARK`.
HASH_BYTES = 8
#: The stamp's length: ``!MSU1_StampBytes`` in ``Features/MSU1.asm``.
STAMP_BYTES = len(MARK) + HASH_BYTES

#: The stamp's asm as the include path names it, and as a source tree holds
#: it, relative to the source root.
INCLUDED = PurePosixPath("MSU1/Stamp.asm")
DEFAULT = PurePosixPath(GAME_FOLDER, DEFAULTS) / INCLUDED
#: A build's include root for the stamp, inside its output directory.
STAMP_DIR = ".msu1"


#: Bit 23 of a row of a table a loader reads, a ``dl``: set, a file row,
#: whose low 23 bits are an offset into the file; clear, a ROM address, in a
#: bank below ``$80`` in every such table. ``!AddedGraphics_FileRow`` and
#: ``!CustomAudio_FileRow`` in ``Features/``.
FILE_ROW = 1 << 23
#: The bytes the file may hold: what a file row's 23 bits reach.
LIMIT = FILE_ROW


@dataclass(frozen=True)
class Part:
    """What a feature puts in the file: a name the offsets are given by, and
    its bytes."""

    name: str
    data: bytes


@dataclass(frozen=True)
class MsuFile:
    """The file laid out: its bytes, and each part's offset in them by
    name."""

    data: bytes
    offsets: Mapping[str, int]

    @property
    def stamp(self) -> bytes:
        return self.data[:STAMP_BYTES]


def lay_out(parts: Iterable[Part]) -> MsuFile:
    """The file of ``parts``, in their order after the stamp. :class:`MsuError`
    naming the first part that ends past :data:`LIMIT`."""
    parts = tuple(parts)
    offsets: dict[str, int] = {}
    at = STAMP_BYTES
    for part in parts:
        if part.name in offsets:
            raise ValueError(f"two parts of the MSU-1 file are named {part.name!r}")
        offsets[part.name] = at
        at += len(part.data)
        if at > LIMIT:
            raise MsuError(
                f"{part.name} ends {at:,} bytes into the MSU-1 data file, past "
                f"the {LIMIT:,} its rows reach"
            )
    body = b"".join(part.data for part in parts)
    stamp = MARK + hashlib.sha1(body).digest()[:HASH_BYTES]
    return MsuFile(stamp + body, offsets)


def msu_path(rom: Path) -> Path:
    """Where the file of the ROM at ``rom`` is: beside it, under its name with
    the extension ``.msu``, which is where an emulator looks."""
    return rom.with_name(f"{rom.stem}.msu")


def owner(name: str) -> str:
    """What the part named ``name`` holds, in a person's words, by the
    feature that names it: ``added graphics``
    (:func:`yi_tools.added_graphics.is_part`), ``imported songs``
    (:func:`yi_tools.audio_songs.is_part`). :class:`ValueError` for a name
    no feature gives a part."""
    # Imported here: the features that lay parts out import this module.
    from yi_tools import added_graphics, audio_songs

    if added_graphics.is_part(name):
        return added_graphics.PART_OWNER
    if audio_songs.is_part(name):
        return audio_songs.PART_OWNER
    raise ValueError(f"no feature puts a part named {name!r} in the MSU-1 data file")


#: The head of ``MSU1/Stamp.asm``, under and over a rule as the source's
#: files have.
_HEAD = (
    "MSU1/Stamp.asm -- the stamp the MSU-1 data file starts with, which the "
    "boot check compares.",
    "",
    "Features/MSU1.asm includes this from the include path: a build with "
    "MSU-1 data writes its own into its",
    "output directory (yi_tools/msu.py); Features/Defaults/ holds the stamp "
    "of a file of no parts.",
)
_RULE = ";" + "#" * 109


def fragment(stamp: bytes) -> str:
    """``MSU1/Stamp.asm`` for ``stamp``: its bytes as ``db``."""
    assert len(stamp) == STAMP_BYTES
    head = [f";# {line}".rstrip() for line in _HEAD]
    spelled = ",".join(f"${byte:02X}" for byte in stamp)
    return "\n".join([_RULE, *head, _RULE, "", f"\tdb {spelled}", ""])


def write_stamp(output_dir: Path, laid: MsuFile | None) -> Path | None:
    """Write ``laid``'s stamp into ``output_dir``/:data:`STAMP_DIR` and
    return that root for the include path, ahead of the source's own; with
    none, clear the folder and return ``None``."""
    text = None if laid is None else fragment(laid.stamp)
    return write_overlay(output_dir, STAMP_DIR, INCLUDED, text)


class MsuError(Exception):
    """The data file beside the ROM could not be written, said for a
    person."""


def write_beside(rom: Path, laid: MsuFile | None) -> Path | None:
    """Write ``laid`` at :func:`msu_path` of ``rom``, beside and renamed over
    it, and return the path; with none, remove a file an earlier build left
    there and return ``None``: the build owns the name.

    :class:`MsuError` when another program holds the file open, which on
    Windows keeps it from being replaced or removed: an emulator running the
    ROM does. The ROM is then this build's and the file the last one's."""
    path = msu_path(rom)
    try:
        if laid is None:
            path.unlink(missing_ok=True)
            return None
        replace_file(path, lambda written: written.write_bytes(laid.data))
    except PermissionError:
        raise MsuError(
            f"{path.name} is open in another program: close it and build again"
        ) from None
    return path


# -- identifying the feature in an image ------------------------------------------

#: The boot check's hook: a ``JSL`` to :data:`BOOT_CHECK` in place of
#: ``CODE_yi_reset``'s to ``CODE_0082D0``.
BOOT_HOOK = Hook(Site("CODE_yi_reset", 0x54), 4)
BOOT_CHECK = "CODE_MSU1_BootCheck"
#: The bytes of the feature's code and data from :data:`BOOT_CHECK` on: the
#: boot check, the readers, the screen and its messages.
CODE_LENGTH = 639
#: The boot check's two compares, ``CMP.l <table>,x``: the ID's, then the
#: stamp's, whose operand is the place :data:`STAMP` the image holds it at.
CMP_LONG_X = 0xDF
ID_COMPARE = Step(BOOT_CHECK, 0x09, CMP_LONG_X)
STAMP_COMPARE = Step(BOOT_CHECK, 0x24, CMP_LONG_X)
STAMP = "DATA_MSU1_Stamp"

_NAME = MSU1.name


def identify(rom: Rom) -> Identified:
    """Whether ``rom`` holds the feature: a ``JSL`` at the boot hook to a
    routine with both compares. Its own: the hook and the code. Its place:
    :data:`STAMP`, the stamp the image's file must start with."""
    found = hooked(rom, (BOOT_HOOK,), _NAME)
    if found is not None:
        return found
    at = rom.site_offset(BOOT_HOOK.site)
    sites = ((at, at + BOOT_HOOK.displaced),)
    try:
        routine = rom.hook(BOOT_HOOK.site, JSL)
        rom.step_operand(routine, ID_COMPARE)
        stamp = rom.step_operand(routine, STAMP_COMPARE)
        start = rom.offset(routine)
    except CannotLocate as error:
        return Identified(Holding.PARTLY, str(error), sites, sites)
    ranges = (*sites, (start, start + CODE_LENGTH))
    return Identified(Holding.HELD, "", sites, ranges, {STAMP: stamp})
