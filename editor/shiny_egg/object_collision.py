"""What one object's cells are to the player, from a picture's snapshot: the
Properties page's collision paragraph.

The cells are the ones the record stamped that no later record stamped over
(:func:`shiny_egg.marks.shown_and_buried` over
:attr:`~shiny_egg.level_snapshot.LevelSnapshot.footprints`), each read as the
level holds it (:func:`shiny_egg.level.cell_word`) and classified by
:mod:`shiny_egg.collision`, as the overlay draws it. ``docs/editor/objects.md``
has the design; the tags are ``docs/yi/superfx.md`` §3.3.2's.

Qt-free.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from shiny_egg.collision import (
    ENTRY_BITS,
    Fill,
    Group,
    cell_fill,
    cell_group,
    cell_tag,
    page_entry,
    pipe_entry_bits,
)
from shiny_egg.level import cell_word
from shiny_egg.level_snapshot import LevelSnapshot
from shiny_egg.marks import shown_and_buried
from shiny_egg.wording import quantity

#: Each secondary tag a page carries, as ``docs/yi/superfx.md`` §3.3.2 names
#: it, and what it does to the player in a sentence.
TAGS: Mapping[int, tuple[str, str]] = {
    1: ("snow", "puffs snow when stood on, under BG1 tileset 4"),
    2: ("soap", "soap underfoot"),
    3: ("squishy block", "dents when stood on or bumped from below"),
    4: ("mud", "mud underfoot, splashing"),
    5: ("lava", "kills the player on any contact"),
    6: ("coin", "collected on contact"),
    7: ("sprite block", "hit from below, releases the sprite the tile picks"),
    8: ("breakable", "broken by a head hit, a ground pound or a sprite"),
    9: ("train track", "Train Yoshi's rails"),
    10: ("hurt", "hurts the player on any contact"),
    11: ("post", "a ground pound drives it in"),
    12: ("stairs, rising right", "walked along as a stair"),
    13: ("stairs, rising left", "walked along as a stair"),
    14: ("falling rock", "falls as a rock platform when stood on"),
    15: ("switch block", "solid only while the ! switch runs"),
    16: ("Super Baby Mario block", "solid only while Baby Mario is Super"),
    17: ("donut lift", "drops as a donut lift when stood on"),
    18: ("number platform", "sets off a number platform when stood on"),
    19: ("waterfall", "splashes the player and pushes them down"),
    20: (
        "pipe",
        "entered from the directions the tile allows; a Shy Guy placed on it"
        " spawns more Shy Guys",
    ),
    21: ("snowy tree", "drops a burst of snow when touched"),
    22: ("switch coin", "a coin while the ! switch runs"),
    23: ("ice", "ice underfoot"),
    24: ("unstable snow platform", "falls as a snow platform when stood on"),
    25: ("hurts from above", "hurts the player standing on it"),
    26: ("icicle", "hurts the player from below"),
    27: ("spikes", "kills the player on any contact"),
}

#: The ``DATA_0AEBBC`` bits a pipe mouth is entered by, as the player comes.
_ENTRIES = (
    (0x04, "from above"),
    (0x08, "from below"),
    (0x03, "from the side"),
)
#: The fills listed, in the order the overlay's legend lists them
#: (``docs/editor/canvas.md``). An exit's fill is its door's or pipe
#: mouth's, which its group names.
_FILLS = (Fill.SOLID, Fill.SEMI_SOLID, Fill.SLOPE, Fill.PASSAGE, Fill.COIN)


@dataclass(frozen=True)
class Summary:
    #: How many of its cells each fill and each group has, those present,
    #: in the overlay's order: a cell counts for its fill and its group.
    classes: tuple[tuple[Fill | Group, int], ...]
    #: The ways its pipe mouths are entered, as :data:`_ENTRIES` words.
    entries: tuple[str, ...]
    #: The secondary tags of its cells, ascending.
    tags: tuple[int, ...]
    #: How many of the cells it stamped a later record stamped over.
    buried: int

    @property
    def touched(self) -> bool:
        """Whether any of its cells is anything to the player."""
        return bool(self.classes or self.tags)

    def words(self) -> str:
        """The paragraph: the classes and their counts, a line a tag, then
        the cells buried."""
        lines = []
        if self.touched:
            parts = []
            for kind, count in self.classes:
                part = f"{kind.value} {count}"
                if kind is Group.PIPE:
                    ways = " or ".join(self.entries)
                    part += f" (entered {ways})" if ways else " (not entered)"
                parts.append(part)
            if parts:
                lines.append(" \N{MIDDLE DOT} ".join(parts))
            for tag in self.tags:
                name, sentence = TAGS[tag]
                lines.append(f"{name[:1].upper()}{name[1:]}: {sentence}.")
        else:
            lines.append("No collision.")
        if self.buried:
            lines.append(f"{quantity(self.buried, 'cell')} under later objects.")
        return "\n".join(lines)


def object_collision(record: int, snapshot: LevelSnapshot) -> Summary | None:
    """What object ``record``, its index in the stream ``snapshot`` was
    taken of, is to the player; ``None`` for a record past where the loader
    stopped."""
    footprints = snapshot.footprints
    if record >= len(footprints):
        return None
    shown, buried = shown_and_buried(footprints, {record})
    fills: Counter[Fill] = Counter()
    groups: Counter[Group] = Counter()
    tags: set[int] = set()
    entry_bits = 0
    for cell in shown:
        word = cell_word(snapshot, cell)
        entry = page_entry(snapshot, word)
        bits = pipe_entry_bits(snapshot, word)
        entry_bits |= bits
        fill, group = cell_fill(entry, bits), cell_group(entry)
        if fill is not None and fill is not Fill.EXIT:
            fills[fill] += 1
        if group is not None:
            groups[group] += 1
        if tag := cell_tag(snapshot, word):
            tags.add(tag)
    classes = [(fill, fills[fill]) for fill in _FILLS if fills[fill]]
    classes += [(group, groups[group]) for group in Group if groups[group]]
    entries = tuple(words for bit, words in _ENTRIES if entry_bits & ENTRY_BITS & bit)
    return Summary(tuple(classes), entries, tuple(sorted(tags)), len(buried))
