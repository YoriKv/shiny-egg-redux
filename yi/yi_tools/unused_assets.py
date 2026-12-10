"""What Remove unused assets leaves out of a build: declared once, here, and
read by the build (:mod:`yi_tools.packed`) and the editor alike.

A **group** is assets the game never uses, left out together: uncompressed
files, by their path in the assets root, and compressed files, by their slot
in ``DATA_lz2_compressed_gfx_ptrs`` or ``DATA_lz16_compressed_gfx_ptrs``.
``docs/yi/unused-data.md`` has the findings each group rests on.

**Nothing is renumbered.** A removed compressed file keeps its row in its
pointer table, and the row names a **stand-in**: a slot of the same table
whose stream the decompressor reads in its place. A group's stand-in is the
file the removed one translates or repeats, so it is a stream of the right
format by construction, it decodes to the removed file's length, and it
costs no byte; a loader that ever asked for a removed slot would draw the
English file.

Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import PurePosixPath

from yi_tools.features import REMOVE_UNUSED_ASSETS

#: The pointer tables that address the compressed files, by label; the build
#: reads them as :data:`yi_tools.packed.POINTER_TABLES`.
LZ2_TABLE = "DATA_lz2_compressed_gfx_ptrs"
LZ16_TABLE = "DATA_lz16_compressed_gfx_ptrs"


@dataclass(frozen=True)
class RemovedSlot:
    """One compressed file left out: its slot, and the slot of the same table
    its row names instead."""

    table: str
    slot: int
    stand_in: int

    @property
    def name(self) -> str:
        """As a window names the file: ``LZ2 $6C``."""
        return f"{'LZ2' if self.table == LZ2_TABLE else 'LZ16'} ${self.slot:02X}"


@dataclass(frozen=True)
class Group:
    """Assets the game never uses, left out together."""

    #: What they are, as a person reads it in a sentence.
    name: str
    #: Uncompressed files the build does not assemble, by path in the assets
    #: root.
    files: tuple[PurePosixPath, ...]
    #: Compressed files the build does not assemble.
    slots: tuple[RemovedSlot, ...]


def _slots(table: str, pairs: Iterable[tuple[int, int]]) -> tuple[RemovedSlot, ...]:
    return tuple(RemovedSlot(table, slot, stand_in) for slot, stand_in in pairs)


#: The French and German graphics the USA cartridge carries from the European
#: release, each with its English counterpart as its stand-in.
FRENCH_AND_GERMAN = Group(
    name="the French and German graphics",
    # The file select's and the world maps' icons; the English ones are in
    # DATA_530000 and DATA_538000. No row names it.
    files=(PurePosixPath("Graphics/SuperFX/DATA_570000.bin"),),
    slots=(
        # The world map's controls panel, French then German.
        *_slots(LZ2_TABLE, ((0x6C, 0x4C), (0x6D, 0x4C))),
        # The "BONUS SPIEL" title, in the two halves "BONUS CHALLENGE" is.
        *_slots(LZ2_TABLE, ((0x6E, 0x21), (0x6F, 0x22))),
        # The mini-battles' panel, French then German.
        *_slots(LZ2_TABLE, ((0x71, 0x50), (0x72, 0x50))),
        # The title's and world map's tiles, French then German.
        *_slots(LZ16_TABLE, ((0xB5, 0x74), (0xB6, 0x75), (0xB7, 0x74), (0xB8, 0x75))),
        # The bonus games' menu, French then German.
        *_slots(LZ16_TABLE, ((0xB9, 0x14), (0xBA, 0x14))),
    ),
)

#: Every group, in the order a person reads them.
GROUPS: tuple[Group, ...] = (FRENCH_AND_GERMAN,)


def removed(features: Iterable[str]) -> tuple[Group, ...]:
    """The groups a build with ``features`` on leaves out."""
    return GROUPS if REMOVE_UNUSED_ASSETS.on(features) else ()


def removed_files(features: Iterable[str]) -> frozenset[PurePosixPath]:
    """The uncompressed files a build with ``features`` on leaves out."""
    return frozenset(path for group in removed(features) for path in group.files)


def removed_slots(features: Iterable[str]) -> dict[tuple[str, int], RemovedSlot]:
    """The compressed files a build with ``features`` on leaves out, by
    table and slot."""
    return {
        (one.table, one.slot): one for group in removed(features) for one in group.slots
    }
