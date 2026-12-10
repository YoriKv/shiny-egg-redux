"""What the objects are called, read once from the bundled metadata.

The cartridge has no names. ``resources/object-metadata.json`` is written by
hand and is the source of truth: per object a name, a description, a category,
for a standard object the sizes it is first placed with, and the BG1 tilesets
its graphics are in. Keys are the object's ID as two hex digits.
``docs/editor/objects.md`` "The catalog".

Qt-free.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache

from shiny_egg import resources


@dataclass(frozen=True)
class ObjectInfo:
    name: str
    description: str
    category: str
    #: The sizes a standard object is first placed with, each used where its
    #: record carries that size; ``None`` for an extended object.
    width: int | None = None
    height: int | None = None
    #: The BG1 tilesets the object's graphics are in; ``None`` for every
    #: tileset, empty for none.
    bg1_tilesets: tuple[int, ...] | None = None

    def in_tileset(self, tileset: int) -> bool:
        """Whether the object's graphics are loaded under BG1 tileset
        ``tileset``."""
        return self.bg1_tilesets is None or tileset in self.bg1_tilesets


def _info(entry: dict) -> ObjectInfo:
    tilesets = entry.pop("bg1_tilesets", None)
    return ObjectInfo(
        **entry, bg1_tilesets=None if tilesets is None else tuple(tilesets)
    )


@cache
def _catalog() -> dict[tuple[bool, int], ObjectInfo]:
    stored = json.loads(resources.read_bytes("object-metadata.json"))
    return {
        (extended, int(key, 16)): _info(entry)
        for extended, section in ((False, "standard"), (True, "extended"))
        for key, entry in stored[section].items()
    }


def info(extended: bool, id: int) -> ObjectInfo:
    """What is known of standard or extended object ``id``."""
    return _catalog()[extended, id]


def named(extended: bool, id: int) -> str:
    """Object ``id`` as a list names it: ``Ext $ID  Name``, without the
    ``Ext`` for a standard object."""
    return f"{'Ext ' if extended else ''}${id:02X}  {info(extended, id).name}"
