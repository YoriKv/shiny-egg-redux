"""What the sprites are called, and what kind each is, read once from the
bundled metadata.

``resources/sprite-metadata.json`` was seeded from the disassembly's sprite
constants and is hand-maintained from then on, the source of truth: per
sprite a name, a description and a :class:`SpriteKind`. Keys are the ID as three
hex digits. ``docs/editor/sprites.md`` "The catalog".

Qt-free.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from functools import cache

from shiny_egg import resources
from yi_tools.level_data import FIRST_SPECIAL_SPRITE

#: The first ID the spawn loop hands to the special-sprite table rather than
#: the normal one (``CODE_check_newspr_xoffset``'s ``SBC #$01BA``).
SPECIAL = FIRST_SPECIAL_SPRITE


class SpriteKind(Enum):
    """What a record is to an editor."""

    #: A normal sprite: something with a picture of its own.
    SPRITE = "sprite"
    #: A special sprite that spawns others while it runs.
    GENERATOR = "generator"
    #: A special sprite that places nothing: a graphic or palette changer, a
    #: scroll controller, a generator's stop, a trigger.
    COMMAND = "command"


@dataclass(frozen=True)
class SpriteInfo:
    name: str
    description: str
    kind: SpriteKind


@cache
def _catalog() -> dict[int, SpriteInfo]:
    stored = json.loads(resources.read_bytes("sprite-metadata.json"))
    return {
        int(key, 16): SpriteInfo(
            entry["name"], entry["description"], SpriteKind(entry["kind"])
        )
        for key, entry in stored["sprites"].items()
    }


def info(id: int) -> SpriteInfo:
    """What is known of sprite ``id``. An ID the catalog lacks, which a file
    written elsewhere may hold, is ``Unknown`` of the kind its range is
    dispatched as."""
    found = _catalog().get(id)
    if found is not None:
        return found
    return SpriteInfo(
        "Unknown",
        "The catalog has no sprite of this ID.",
        SpriteKind.SPRITE if id < SPECIAL else SpriteKind.COMMAND,
    )


def offered() -> tuple[int, ...]:
    """Every sprite that may be added, ascending."""
    return tuple(sorted(_catalog()))


def named(id: int) -> str:
    """Sprite ``id`` as a list names it: ``$ID  Name``."""
    return f"${id:03X}  {info(id).name}"
