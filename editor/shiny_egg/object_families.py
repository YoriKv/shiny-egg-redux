"""Which setting of its object a record's ID is.

As a sprite's (:mod:`shiny_egg.sprite_families`): a run of object IDs shares
an Init in Bank12, which reads the ID (``$15``) for a setting, and changing
the setting is rewriting the record's ID, its cell and sizes kept. Every
member of a family carries the same sizes in its record, so the rewrite
never changes the record's length. ``docs/yi/sprite-families.md`` cites the
routine of each.

Qt-free.
"""

from __future__ import annotations

from dataclasses import replace

from shiny_egg.objects import LevelObject
from shiny_egg.sprite_families import Family, Member, by_id


def _family(name: str, parameter: str, *members: tuple[int, str]) -> Family:
    return Family(name, parameter, tuple(Member(*each) for each in members))


_PLAIN_SWITCH = ("plain", "!-switch")

#: The standard objects' families. No extended object's is confirmed yet.
STANDARD: tuple[Family, ...] = (
    _family(
        "Checkered Block",
        "Width",
        (0x4B, "4 blocks wide"),
        (0x4C, "6 blocks wide"),
        (0x4D, "8 blocks wide"),
    ),
    _family(
        "Horizontal Coins",
        "Coins",
        *zip((0xC4, 0xC7), _PLAIN_SWITCH, strict=True),
    ),
    _family(
        "Vertical Coins",
        "Coins",
        *zip((0xC5, 0xC8), _PLAIN_SWITCH, strict=True),
    ),
    _family(
        "Diagonal Coins",
        "Coins",
        *zip((0xC6, 0xC9), _PLAIN_SWITCH, strict=True),
    ),
    _family(
        "Moving 3D Stone",
        "Motion",
        (0xF0, "slow"),
        (0xF1, "quick"),
        (0xF2, "slow, reversed"),
        (0xF3, "quick, reversed"),
    ),
    _family("Log Bridge", "Size", (0xD8, "giant"), (0xD9, "normal")),
    _family(
        "Number Platform",
        "Number",
        (0x94, "1"),
        (0x95, "2"),
        (0x96, "3"),
        (0x97, "4"),
    ),
    _family(
        "Colour Block",
        "Hits",
        (0xA0, "three"),
        (0xA1, "two"),
        (0xA2, "one"),
    ),
)

_BY_ID = by_id(STANDARD)


def family(item: LevelObject) -> tuple[Family, int] | None:
    """The family ``item`` is a member of and which member, or ``None``
    for an object in none."""
    found = None if item.extended else _BY_ID.get(item.id)
    return None if found is None else (found, found.index(item.id))


def switched(item: LevelObject, index: int) -> LevelObject:
    """``item`` as its family's member ``index``, its cell and sizes kept."""
    found, _ = family(item)
    return replace(item, id=found.members[index].id)
