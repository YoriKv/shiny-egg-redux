"""What the header's fields and their values are called, read once from the
bundled metadata.

The cartridge has no names. ``resources/header-metadata.json`` is written by
hand and is the source of truth: per field, in header order, a label, a hint,
its group, how many values it offers where that is fewer than its bits hold,
and a name and an optional detail for each value that has one. Keys are the
value as two hex digits. It holds no widths: those are the cartridge's
(:mod:`shiny_egg.header`). ``docs/editor/header.md`` is the design.

Qt-free.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache

from shiny_egg import resources

#: The two groups: what the canvas shows, and what changes only the play.
PICTURE = "picture"
PLAY = "play"


@dataclass(frozen=True)
class ValueInfo:
    name: str
    #: A longer note, shown while the value is held; ``""`` for none.
    detail: str = ""


@dataclass(frozen=True)
class FieldInfo:
    label: str
    hint: str
    #: :data:`PICTURE` or :data:`PLAY`.
    group: str
    #: The values that have a name.
    values: dict[int, ValueInfo]
    #: How many values the field offers, from 0, where its table in the
    #: cartridge is shorter than its bits hold; ``None`` for all of them.
    offered: int | None = None

    def offers(self, width: int) -> range:
        """The values offered, for a field ``width`` bits wide."""
        return range(1 << width if self.offered is None else self.offered)


@cache
def fields() -> tuple[FieldInfo, ...]:
    """Every field, in header order."""
    stored = json.loads(resources.read_bytes("header-metadata.json"))
    return tuple(
        FieldInfo(
            entry["label"],
            entry["hint"],
            entry["group"],
            {
                int(key, 16): ValueInfo(**value)
                for key, value in entry["values"].items()
            },
            entry.get("offered"),
        )
        for entry in stored["fields"]
    )


def field(index: int) -> FieldInfo:
    """What is known of the header's field ``index``."""
    return fields()[index]
