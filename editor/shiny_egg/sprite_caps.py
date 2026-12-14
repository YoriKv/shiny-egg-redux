"""How many of a sprite the game handles: some stop working past a count,
which the cartridge guards with a RAM counter or flag.

A **placement** cap is a counter the level never resets: past it, the extras
placed in the level do not work. An **alive** limit is a guard cleared when
the guarded sprite goes: only that many at once, and any number placed, as
the stock levels place several far apart. ``docs/editor/sprite-caps.md`` is
the design; ``docs/yi/sprites/`` cites each guard.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from shiny_egg import sprite_catalog
from shiny_egg.edit import Level
from shiny_egg.sprites import LevelSprite


class CapKind(Enum):
    PLACEMENT = "placement"
    ALIVE = "alive"


@dataclass(frozen=True)
class Cap:
    """A group of sprite IDs sharing one guard, and the count it allows."""

    ids: frozenset[int]
    limit: int
    kind: CapKind


#: Each group, its guard read in the disassembly, each Init named; a group
#: not confirmed there is not an entry. Every guard is cleared when a room
#: loads (``CODE_clear_basic_states``), so a level is the scope of each.
CAPS: tuple[Cap, ...] = (
    # Group of Incoming Chomps: YI_NorSpr0A7_GroupOfIncomingChomps_Init
    # despawns while !RAM_YI_Level_NorSpr_IncomingChompsPlacedFlagLo is set
    # and sets it; nothing clears it.
    Cap(frozenset({0x0A7}), 1, CapKind.PLACEMENT),
    # The BG3 sprites: CODE_028183 (the Falling Wall, the Grey Rotating
    # Wooden Board and the Large Wheel through CODE_02813E), and the Large
    # Seesaw's and the Balloon Pump's own copies, despawn while
    # !RAM_YI_Level_NorSpr_BG3SpriteActiveFlagLo is set; each clears it as
    # it goes off-screen.
    Cap(frozenset({0x036, 0x03D, 0x050, 0x051, 0x073}), 1, CapKind.ALIVE),
    # Poochy: YI_NorSpr0FF_Poochy_Init on !RAM_YI_Level_NorSpr_PoochyExistsFlag,
    # cleared as he falls out or at a Poochy stop.
    Cap(frozenset({0x0FF}), 1, CapKind.ALIVE),
    # Eggo-Dil: YI_NorSpr0EE_EggoDil_Init on !RAM_YI_Level_NorSpr_EggoDilState,
    # cleared by its face's Main as it goes off-screen.
    Cap(frozenset({0x0EE}), 1, CapKind.ALIVE),
    # Rotating Doors: YI_NorSpr01F_RotatingDoors_Init moves itself into
    # sprite slot 4 and despawns when that slot is taken.
    Cap(frozenset({0x01F}), 1, CapKind.ALIVE),
)

_BY_ID = {id: cap for cap in CAPS for id in cap.ids}


def cap(id: int) -> Cap | None:
    """Sprite ``id``'s cap; ``None`` for a sprite with none."""
    return _BY_ID.get(sprite_catalog.stock(id))


@dataclass(frozen=True)
class Count:
    """A cap and how many records of its group a level places."""

    cap: Cap
    placed: int

    @property
    def exceeded(self) -> bool:
        """More are placed than a placement cap lets work. An alive limit
        is never exceeded by placing."""
        return self.cap.kind is CapKind.PLACEMENT and self.placed > self.cap.limit

    @property
    def line(self) -> str:
        """The Properties row."""
        limit, placed = self.cap.limit, self.placed
        if self.cap.kind is CapKind.PLACEMENT:
            return f"{placed}/{limit} placed \N{EM DASH} extras may not spawn"
        return f"{limit} at a time \N{MIDDLE DOT} {placed} placed"

    @property
    def badge(self) -> str:
        return f"{self.placed}/{self.cap.limit}"

    @property
    def said(self) -> str:
        """An exceeded cap in words, for the status line."""
        return (
            f"{self.placed} placed where the game handles {self.cap.limit},"
            f" so extras may not spawn"
        )


def counts(sprites: Iterable[LevelSprite]) -> dict[int, Count]:
    """The count of each capped sprite ID among ``sprites``, by ID: its
    group's records, the ID's own and the rest of its group's; a clone
    counts in its base's group (:func:`shiny_egg.sprite_catalog.stock`)."""
    placed: dict[Cap, int] = {}
    ids = set()
    for sprite in sprites:
        found = cap(sprite.id)
        if found is not None:
            placed[found] = placed.get(found, 0) + 1
            ids.add(sprite.id)
    return {id: Count(cap(id), placed[cap(id)]) for id in ids}


def caps(document: Level) -> dict[int, Count]:
    """:func:`counts` of ``document``'s sprite records."""
    return counts(placed.sprite for placed in document.sprites)
