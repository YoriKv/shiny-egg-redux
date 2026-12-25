"""What a placed sprite does, as geometry over the level: the zone that wakes
or triggers it, how far it travels, the ring it orbits, where the game
moves it. The canvas draws a selected sprite's marks and the properties
panel says them in words; ``docs/editor/sprite-behavior.md`` is the design.

Each entry is read off the sprite's own code: the comparison, constant or
probe that makes the geometry is named beside it, and its sprite's doc
under ``docs/yi/sprites/`` has the account. Two sources:

- **static** geometry, a constant of the code placed at the record's cell;
- **probes**, measured from the level by the rule the sprite's Init uses,
  ported cell for cell: they read the last picture's Layer 1 cells and
  collision table (:class:`~shiny_egg.level_snapshot.LevelSnapshot`).

A zone is where Yoshi's middle has to be, the point every distance check
measures to: ``!EXRAM_YI_Player_CenterXLo``, the player's X plus 8, and
``!EXRAM_YI_Player_CenterYLo``, his Y plus 20 standing. A sprite's own
middle is its position plus its hitbox shape's centre offset
(``DATA_sprite_hitbox_shapes``), 8 and 8 for every sprite here.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from shiny_egg import sprite_catalog
from shiny_egg.collision import PIPE, cell_tag
from shiny_egg.level import CELL_SIDE, HEIGHT, cell_word
from shiny_egg.level_snapshot import CELLS_TALL, CELLS_WIDE, LevelSnapshot, cell_index
from shiny_egg.sprites import LevelSprite

#: A box as x, y, width and height, in level pixels.
Box = tuple[int, int, int, int]
Point = tuple[int, int]


@dataclass(frozen=True)
class Zone:
    """Where Yoshi's middle wakes or triggers the sprite: ``box``, with its
    edges inside it. ``open_below``: the check has no lower bound, and the
    box runs to the level's bottom."""

    box: Box
    label: str
    words: str
    open_below: bool = False


@dataclass(frozen=True)
class Extent:
    """How far the sprite travels: a straight line from ``start`` to
    ``end``, through the middle of its cell."""

    start: Point
    end: Point
    label: str
    words: str


@dataclass(frozen=True)
class Ring:
    """The circle a part of the sprite rides: ``centre`` and ``radius``."""

    centre: Point
    radius: int
    label: str
    words: str


@dataclass(frozen=True)
class Ghost:
    """Where the game holds the sprite, which is not its cell: ``box``."""

    box: Box
    label: str
    words: str


type Mark = Zone | Extent | Ring | Ghost


def _middle(record: LevelSprite) -> Point:
    """The middle of the record's cell: the sprite's middle as spawned
    (``CODE_check_new_sprites`` puts it at the cell's pixel)."""
    return record.x * CELL_SIDE + 8, record.y * CELL_SIDE + 8


def _cells(pixels: int) -> str:
    """``pixels`` in words: as cells where it is a whole or half number of
    them (``2 cells``, ``2½ cells``), else in pixels."""
    if pixels % (CELL_SIDE // 2):
        return f"{pixels} pixels"
    whole, half = divmod(pixels // (CELL_SIDE // 2), 2)
    if (whole, half) == (1, 0):
        return "1 cell"
    return f"{whole or ''}{'½' if half else ''} cells"


def _span(low: int, high: int) -> tuple[int, int]:
    """An inclusive range as a start and a length."""
    return low, high - low + 1


def _word(snapshot: LevelSnapshot, x: int, y: int) -> int:
    """The cell word at cell ``x``, ``y``. Off the level it is the page-0
    word ``$0001`` the probes' off-screen default reads
    (``CODE_bg_unit_offscreen_default``)."""
    if not (0 <= x < CELLS_WIDE and 0 <= y < CELLS_TALL):
        return 0x0001
    return cell_word(snapshot, cell_index(x, y))


# -- zones ---------------------------------------------------------------------


def _on_pipe(record: LevelSprite, snapshot: LevelSnapshot) -> bool:
    """``CODE_0EB8B7`` on the cell below: a pipe's top word ``$79F1`` or
    ``$79F2``, or a page whose tag is the pipe's."""
    word = _word(snapshot, record.x, record.y + 1)
    return word in (0x79F1, 0x79F2) or cell_tag(snapshot, word) == PIPE


def _wild_piranha(record: LevelSprite, snapshot: LevelSnapshot | None) -> list[Mark]:
    """``CODE_05A11E``, the idle state: each distance plus ``$70`` under
    ``$E0``. ``init_wild_piranha`` moves the plant half a cell right when
    the cell below is a pipe's (``CODE_0EB8B7``), so the probe needs the
    level."""
    if snapshot is None:
        return []
    cx, cy = _middle(record)
    shifted = _on_pipe(record, snapshot)
    if shifted:
        cx += 8
    x, width = _span(cx - 0x6F, cx + 0x70)
    y, height = _span(cy - 0x6F, cy + 0x70)
    where = " It stands on a pipe, so it sits half a cell right." if shifted else ""
    return [
        Zone(
            (x, y, width, height),
            "wakes within",
            f"Wakes when Yoshi comes within {_cells(0x70)} of it, either way.{where}",
        )
    ]


def _middle_ring(record: LevelSprite, _: LevelSnapshot | None) -> list[Mark]:
    """``main_middle_ring``: armed with Yoshi's side while he is outside the
    taller box (X ``+$20`` under ``$41``, Y ``+$38`` under ``$89``), taken
    when he is inside this one (Y ``+$28`` under ``$46``) on the other
    side."""
    cx, cy = _middle(record)
    x, width = _span(cx - 0x20, cx + 0x20)
    y, height = _span(cy - 0x1D, cy + 0x28)
    return [
        Zone(
            (x, y, width, height),
            "checkpoint",
            "Taken when Yoshi passes through this box from one side to the "
            "other; standing in it takes nothing.",
        )
    ]


def _dangling_fang(record: LevelSprite, _: LevelSnapshot | None) -> list[Mark]:
    """``CODE_07B080``: X ``+$80`` under ``$100``, and Yoshi more than
    ``$20`` below its middle, with no lower bound."""
    cx, cy = _middle(record)
    x, width = _span(cx - 0x7F, cx + 0x80)
    top = cy + 0x21
    return [
        Zone(
            (x, top, width, HEIGHT - top),
            "drops",
            f"Lets go when Yoshi is below it, more than {_cells(0x20)} down and "
            f"within {_cells(0x80)} across.",
            open_below=True,
        )
    ]


#: The words of the cell an icicle has to be spawned on (``CODE_0C80E4``).
ICICLE_WORDS = frozenset((0x8E00, 0x8E01, 0x8E02))


def _falling_icicle(record: LevelSprite, snapshot: LevelSnapshot | None) -> list[Mark]:
    """``CODE_0C8039``: X ``+$60`` under ``$C0``, and Yoshi's middle lower
    than ``$20`` above the icicle's, which is its Y while it hangs
    (``DATA_0C8000``'s first offset, 0). ``CODE_0C80E4`` despawns an
    icicle whose own cell is not an icicle's, so the probe needs the
    level."""
    if snapshot is None or _word(snapshot, record.x, record.y) not in ICICLE_WORDS:
        return []
    cx = record.x * CELL_SIDE + 8
    cy = record.y * CELL_SIDE
    x, width = _span(cx - 0x5F, cx + 0x60)
    top = cy - 0x1F
    return [
        Zone(
            (x, top, width, HEIGHT - top),
            "drops",
            f"Falls when Yoshi is below its top half and within {_cells(0x60)} across.",
            open_below=True,
        )
    ]


# -- extents -------------------------------------------------------------------


def _across(reach: int, label: str, verb: str) -> Callable[..., list[Mark]]:
    def marks(record: LevelSprite, _: LevelSnapshot | None) -> list[Mark]:
        cx, cy = _middle(record)
        return [
            Extent(
                (cx - reach, cy),
                (cx + reach, cy),
                label,
                f"{verb} {_cells(reach)} either way of its cell.",
            )
        ]

    return marks


def _down(reach: int, label: str, verb: str) -> Callable[..., list[Mark]]:
    def marks(record: LevelSprite, _: LevelSnapshot | None) -> list[Mark]:
        cx, cy = _middle(record)
        return [
            Extent(
                (cx, cy - reach),
                (cx, cy + reach),
                label,
                f"{verb} {_cells(reach)} either way of its cell.",
            )
        ]

    return marks


# -- rings ---------------------------------------------------------------------


def _mace(record: LevelSprite, _: LevelSnapshot | None) -> list[Mark]:
    """``CODE_0D8065``: the chain's points at radius ``$FFE9`` and that
    plus ``$FFC8``, round the mace's middle; the ball is the second."""
    radius = 23 + 56
    return [
        Ring(
            _middle(record),
            radius,
            "ball circles",
            f"The ball's middle circles {_cells(radius)} out.",
        )
    ]


#: ``DATA_04C42F``: the four platforms' radius, wide and tight.
WIDE, TIGHT = 0x28, 0x18


def _platforms(record: LevelSprite, _: LevelSnapshot | None) -> list[Mark]:
    """``main_four_rotating_platforms``: ``$056`` takes the tight radius,
    ``$064`` the tight one when bit 4 of its Y is clear, the rest the wide
    one, through ``CODE_04C433``. ``init_four_rotating_platforms`` lifts
    the sprite 8 pixels first, and the tops of the platforms' 16-pixel
    tiles ride the ring round its X plus 8 and that Y: their middles ride
    it round the hub, 8 pixels lower (``CODE_04C4C7``)."""
    y = record.y * CELL_SIDE - 8
    words = ""
    id = sprite_catalog.stock(record.id)
    if id == 0x056:
        radius = TIGHT
    elif id == 0x064:
        radius = WIDE if y & 0x10 else TIGHT
        words = " On an even row the ring is wide, on an odd one tight."
    else:
        radius = WIDE
    return [
        Ring(
            (record.x * CELL_SIDE + 8, y + 8),
            radius,
            "orbit",
            f"The platforms ride a ring {_cells(radius)} out.{words}",
        )
    ]


# -- ghosts --------------------------------------------------------------------


def _arrow_sign(record: LevelSprite, _: LevelSnapshot | None) -> list[Mark]:
    """``CODE_0F89C6``: each of the position's words ``AND #$FFE0`` plus 8,
    the middle of its two-by-two block of cells."""
    x = (record.x * CELL_SIDE & ~0x1F) + 8
    y = (record.y * CELL_SIDE & ~0x1F) + 8
    across = "right" if x > record.x * CELL_SIDE else "left"
    down = "down" if y > record.y * CELL_SIDE else "up"
    return [
        Ghost(
            (x, y, CELL_SIDE, CELL_SIDE),
            "sits at",
            f"The game moves it half a cell {across} and {down}, to the middle "
            f"of its two-by-two block of cells.",
        )
    ]


#: Each sprite ID with marks, and what makes them.
ENTRIES: dict[int, Callable[[LevelSprite, LevelSnapshot | None], list[Mark]]] = {
    0x04F: _middle_ring,
    0x054: _wild_piranha,
    0x055: _platforms,
    0x056: _platforms,
    0x064: _platforms,
    0x066: _wild_piranha,
    # init_red_platform: the limits are its X plus and minus $28.
    0x089: _across(0x28, "sweeps", "Sweeps"),
    # init_pink_platform: its Y plus and minus $20.
    0x08A: _down(0x20, "sweeps", "Rises and sinks"),
    0x101: _mace,
    0x102: _mace,
    # DATA_lava_drop_x_endpoint_offset, on X and on Y.
    0x12F: _across(0x30, "patrols", "Runs"),
    0x130: _down(0x30, "patrols", "Runs"),
    0x13D: _dangling_fang,
    # CODE_07B35F: turned back at its spawn X plus and minus $20.
    0x13F: _across(0x20, "swims", "Swims"),
    0x140: _across(0x20, "swims", "Swims"),
    0x15E: _platforms,
    0x190: _falling_icicle,
    0x197: _arrow_sign,
    0x198: _arrow_sign,
}


def marks(record: LevelSprite, level: LevelSnapshot | None) -> tuple[Mark, ...]:
    """What ``record`` does, as geometry in level pixels; none for a sprite
    no entry covers. ``level`` is the last picture's snapshot, which a probe
    reads; with none, a sprite that needs one has no marks."""
    entry = ENTRIES.get(sprite_catalog.stock(record.id))
    return () if entry is None else tuple(entry(record, level))
