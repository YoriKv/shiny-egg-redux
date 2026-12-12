"""What the header's fields and their values are called, read once from the
bundled metadata.

The cartridge has no names. ``resources/header-metadata.json`` is written by
hand and is the source of truth: per field, in header order, a label, a hint,
its group, how many values it offers where that is fewer than its bits hold,
and a name and an optional detail for each value that has one. Keys are the
value as two hex digits. A field may carry a reference, and then each of
its values carries its :class:`Stack`, the order of the layers it puts on
screen, the SNES background mode it sets, and the levels that show it best.
It holds no widths: those are the cartridge's (:mod:`shiny_egg.header`).
``docs/editor/header.md`` is the design.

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
    #: The value's layers, for a field with a :class:`Reference`; ``None``
    #: for a field without one.
    reference: Stack | None = None


#: The layers a bar can be, each the first word of its text.
LAYERS = ("L1", "L2", "L3", "Sprites")
#: What follows a layer in a priority bar's text.
PRIORITY_MARK = " ★"
#: The most example levels a value names.
EXAMPLES = 3
#: The SNES background modes.
BG_MODES = range(8)


@dataclass(frozen=True)
class Stack:
    """One value's layers as they pile up on screen, front first: a bar per
    text, shown as written."""

    bars: tuple[str, ...]
    #: The layer whose bars are see-through; ``None`` for none.
    blend: str | None = None
    #: A line under the pile; ``""`` for none.
    caption: str = ""
    #: The levels that show the value best, by ID, at most :data:`EXAMPLES`.
    examples: tuple[int, ...] = ()
    #: The SNES background mode the value sets, 0-7; the catalogue reads it
    #: for every value of a field with a reference.
    mode: int = 1

    @staticmethod
    def layer(bar: str) -> str:
        """The layer of ``bar``: its first word."""
        return bar.split(" ", 1)[0]

    @staticmethod
    def priority(bar: str) -> bool:
        """Whether ``bar`` is a layer's priority tiles alone."""
        return bar == Stack.layer(bar) + PRIORITY_MARK


@dataclass(frozen=True)
class Reference:
    """What each of a field's values does, as each value's :class:`Stack`."""

    #: The window's title.
    title: str
    #: The paragraph above the stacks.
    intro: str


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
    #: What each value does, as a table; ``None`` for a field without one.
    reference: Reference | None = None

    def offers(self, width: int) -> range:
        """The values offered, for a field ``width`` bits wide."""
        return range(1 << width if self.offered is None else self.offered)


@cache
def fields() -> tuple[FieldInfo, ...]:
    """Every field, in header order."""
    stored = json.loads(resources.read_bytes("header-metadata.json"))
    return tuple(_field(entry) for entry in stored["fields"])


def _field(entry: dict) -> FieldInfo:
    """One field's entry. A reference whose values' stacks are missing or name
    no layer raises: the file is ours."""
    stored = entry.get("reference")
    reference = None
    if stored is not None:
        reference = Reference(stored["title"], stored["intro"])
    values = {}
    for key, value in entry["values"].items():
        stack = None
        if reference is not None:
            if "reference" not in value:
                raise ValueError(f"{entry['label']} value ${key} has no reference")
            stack = _stack(value["reference"], f"{entry['label']} value ${key}")
        values[int(key, 16)] = ValueInfo(value["name"], value.get("detail", ""), stack)
    return FieldInfo(
        entry["label"],
        entry["hint"],
        entry["group"],
        values,
        entry.get("offered"),
        reference,
    )


def _stack(stored: dict, where: str) -> Stack:
    """A value's stack, every bar on one of :data:`LAYERS`, its blend on a
    layer the stack holds, at most :data:`EXAMPLES` examples, and a mode of
    :data:`BG_MODES`."""
    if "mode" not in stored:
        raise ValueError(f"{where} has no mode")
    stack = Stack(
        tuple(stored["stack"]),
        stored.get("blend"),
        stored.get("caption", ""),
        tuple(int(level, 16) for level in stored.get("examples", ())),
        stored["mode"],
    )
    if stack.mode not in BG_MODES:
        raise ValueError(f"{where} has mode {stack.mode}, not one of 0-7")
    if len(stack.examples) > EXAMPLES:
        raise ValueError(
            f"{where} has {len(stack.examples)} examples, at most {EXAMPLES}"
        )
    layers = {Stack.layer(bar) for bar in stack.bars}
    if not layers <= set(LAYERS):
        raise ValueError(
            f"{where} has a bar on no layer: {sorted(layers - set(LAYERS))}"
        )
    if stack.blend is not None and stack.blend not in layers:
        raise ValueError(f"{where} blends {stack.blend}, which it does not stack")
    return stack


def field(index: int) -> FieldInfo:
    """What is known of the header's field ``index``."""
    return fields()[index]
