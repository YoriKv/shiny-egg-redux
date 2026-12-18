"""What Project > World Map shows beside the tables: a world's rows and their
words, where each stage's Yoshi and walk lie on the map band, what is under
a pixel of it, and where a gesture leaves a point.

Points here are pixels of the band :func:`shiny_egg.world_map.map_picture`
draws; :func:`shiny_egg.world_map.band_pixel` and ``table_point`` turn them
into the tables' words. A point's marker is drawn :data:`ANCHOR` from it.
``docs/editor/world-map.md`` "The window" is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from shiny_egg import palettes, raster
from shiny_egg.levels import label
from shiny_egg.marks import Box
from shiny_egg.palette_map import ROW, word
from shiny_egg.palettes import BACKGROUND_ROWS, Family
from shiny_egg.stages import WORLD_ONE_PLACES, StageMap, slot_label
from shiny_egg.tilemap_rows import cgram
from shiny_egg.world_map import (
    BAND_HEIGHT,
    BODY,
    MAP_PLACES,
    PATH_YOSHI_COLOR_COUNT,
    STANDING_YOSHI_WORDS,
    WALK_POINTS,
    YOSHI_COLOR_NAMES,
    WorldMap,
    band_pixel,
    settled_x,
    table_point,
)
from yi_tools.level_data import SLOTS_PER_WORLD, WORLDS

#: A world's bonus tile: no record, offered read-only.
BONUS_PLACE = 9
BONUS = "Bonus game"
#: The band's width: the map's two screens.
BAND_WIDTH = 512
#: How far round a walk point's marker a press takes it, in band pixels.
POINT_REACH = 3
#: Where a point's marker is drawn from the point: the middle of the
#: Yoshi's body, so a walk point's marker is where the body's middle passes
#: and a stage's walk starts inside its box.
ANCHOR = ((BODY[0] + BODY[2]) // 2, (BODY[1] + BODY[3]) // 2)
#: The places the path Yoshi's palettes 8 and 9 hold: ``$7C1F`` placeholders.
PLACEHOLDERS = frozenset({8, 9})
#: Why the intro's and Welcome's Yoshi color is not offered.
ALWAYS_GREEN = "Always played with Green Yoshi, whatever is set here (unverified)."


def world_of(slot: int) -> int:
    """The world ``slot`` is in, 1 to 6."""
    return slot // SLOTS_PER_WORLD + 1


def first_slot(world: int) -> int:
    return (world - 1) * SLOTS_PER_WORLD


def stage_slots(world: int) -> tuple[int, ...]:
    """World ``world``'s stages, which stand on the map."""
    return tuple(range(first_slot(world), first_slot(world) + MAP_PLACES))


def is_bonus(slot: int) -> bool:
    return slot % SLOTS_PER_WORLD == BONUS_PLACE


def world_slots(found: WorldMap, world: int) -> tuple[int, ...]:
    """The rows of world ``world``: each slot with an entrance record, and
    its bonus tile, in place order."""
    return tuple(
        slot
        for slot in range(first_slot(world), first_slot(world) + SLOTS_PER_WORLD)
        if found.entrance(slot) is not None or is_bonus(slot)
    )


def offered_slots(found: WorldMap) -> tuple[int, ...]:
    """What a clear can unlock, as Unlocks offers it: every slot with a record
    or a bonus tile."""
    return tuple(
        slot for world in range(1, WORLDS + 1) for slot in world_slots(found, world)
    )


def slot_name(slot: int, stage_map: StageMap) -> str:
    """The cartridge's name for ``slot``'s stage; ``""`` for none."""
    return next((stage.name for stage in stage_map.stages if stage.slot == slot), "")


def slot_text(slot: int, stage_map: StageMap) -> str:
    """``slot`` as Unlocks says it: ``1-2 Watch Out Below!``."""
    return f"{slot_label(slot)} {slot_name(slot, stage_map)}".rstrip()


def level_text(level: int, stage_map: StageMap) -> str:
    """A level as Plays says it: the picker's short name, its ID in it;
    its plain label while the stage map is not read."""
    return stage_map.short_name(level) if stage_map.stages else label(level)


def yoshi_name(color: int) -> str:
    return YOSHI_COLOR_NAMES[color]


def path_yoshi_name(color: int) -> str:
    """A path Yoshi palette has no name: its number, the placeholders said."""
    if color in PLACEHOLDERS:
        return f"Palette {color} (placeholder)"
    return f"Palette {color}"


def always_green(slot: int) -> bool:
    """The intro and Welcome: played green whatever their byte holds."""
    return slot in WORLD_ONE_PLACES


def page_levels(stage_levels: Iterable[int], levels: Iterable[int]) -> list[int]:
    """The levels a checkpoint page offers: the stage's levels first, then
    every level."""
    stage_levels = list(dict.fromkeys(stage_levels))
    return [*stage_levels, *sorted(set(levels) - set(stage_levels))]


# -- the band ------------------------------------------------------------------


@dataclass(frozen=True)
class Hit:
    """A stage's Yoshi, or one of its walk points (``point``, from 0)."""

    slot: int
    point: int | None = None


def dot_pixel(found: WorldMap, slot: int) -> tuple[int, int]:
    return band_pixel(*found.dot(slot))


def body_box(found: WorldMap, slot: int) -> Box:
    """Where ``slot``'s Yoshi body is drawn on the band, as x, y, width and
    height."""
    x, y = dot_pixel(found, slot)
    left, top, right, bottom = BODY
    return x + left, y + top, right - left, bottom - top


def anchored(pixel: tuple[int, int]) -> tuple[int, int]:
    """A point's band pixel as its marker is drawn: :data:`ANCHOR` past it."""
    return pixel[0] + ANCHOR[0], pixel[1] + ANCHOR[1]


def unanchored(pixel: tuple[int, int]) -> tuple[int, int]:
    """:func:`anchored`'s inverse: the point whose marker is at ``pixel``."""
    return pixel[0] - ANCHOR[0], pixel[1] - ANCHOR[1]


def dot_marker(found: WorldMap, slot: int) -> tuple[int, int]:
    """Where ``slot``'s Yoshi's marker is: its body's middle."""
    return anchored(dot_pixel(found, slot))


def walk_pixels(found: WorldMap, slot: int) -> list[tuple[int, int]]:
    """``slot``'s used walk points' markers on the band, in order."""
    points = found.walk(slot)[: found.walk_used(slot)]
    return [anchored(band_pixel(x, y, walk=True)) for x, y in points]


def path(found: WorldMap, slot: int) -> list[tuple[int, int]]:
    """The line a clear's walk follows, as markers: the Yoshi's, then each
    used point's."""
    return [dot_marker(found, slot), *walk_pixels(found, slot)]


def hop(found: WorldMap, slot: int) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """Baby Mario's hop after ``slot``'s walk: its last point's marker to
    the next stage's Yoshi's; none after a world's 8th stage, nor from a
    stage with no walk."""
    place = slot % SLOTS_PER_WORLD
    if place >= MAP_PLACES - 1 or not found.walk_used(slot):
        return None
    return path(found, slot)[-1], dot_marker(found, slot + 1)


def _inside(box: Box, pixel: tuple[int, int]) -> bool:
    x, y, width, height = box
    return x <= pixel[0] < x + width and y <= pixel[1] < y + height


def hit(
    found: WorldMap, world: int, pixel: tuple[int, int], selected: int | None
) -> Hit | None:
    """What a press at ``pixel`` takes: a walk point of the stage
    ``selected`` first, then any stage's walk point, then a Yoshi, the
    selected one first; ``None`` over nothing."""
    slots = stage_slots(world)
    ordered = sorted(slots, key=lambda slot: slot != selected)
    for slot in ordered:
        for point, (x, y) in enumerate(walk_pixels(found, slot)):
            if max(abs(x - pixel[0]), abs(y - pixel[1])) <= POINT_REACH:
                return Hit(slot, point)
    for slot in ordered:
        if _inside(body_box(found, slot), pixel):
            return Hit(slot)
    return None


def held_in_band(pixel: tuple[int, int]) -> tuple[int, int]:
    """``pixel`` moved onto the band."""
    return (
        max(0, min(BAND_WIDTH - 1, pixel[0])),
        max(0, min(BAND_HEIGHT - 1, pixel[1])),
    )


def placed(target: Hit, pixel: tuple[int, int]) -> tuple[int, int]:
    """The tables' point ``target`` takes with its marker put at band pixel
    ``pixel``: the marker held on the band, a dot's x where the camera
    settles. The band lies below row 0, so a walk point never lands on
    ``0, 0``."""
    walk = target.point is not None
    x, y = table_point(*unanchored(held_in_band(pixel)), walk=walk)
    return (x, y) if walk else (settled_x(x), y)


def point_of(found: WorldMap, target: Hit) -> tuple[int, int]:
    """The band pixel ``target``'s marker is at."""
    if target.point is None:
        return dot_marker(found, target.slot)
    return walk_pixels(found, target.slot)[target.point]


def nudged(found: WorldMap, target: Hit, by: tuple[int, int]) -> tuple[int, int]:
    """The tables' point ``target`` takes moved ``by`` band pixels. A dot's
    x steps over the odd ones the camera runs past."""
    x, y = point_of(found, target)
    x, y = x + by[0], y + by[1]
    dot_x = table_point(*unanchored((x, y)))[0]
    if target.point is None and by[0] and settled_x(dot_x) != dot_x:
        x += 1 if by[0] > 0 else -1
    return placed(target, (x, y))


def describe(found: WorldMap, target: Hit | None) -> str:
    """What ``target`` is, in the line under the map, with its words."""
    if target is None:
        return ""
    name = slot_label(target.slot)
    if target.point is None:
        x, y = found.dot(target.slot)
        return f"{name}'s Yoshi: x {x}, y {y}"
    x, y = found.walk(target.slot)[target.point]
    return f"{name}'s walk point {target.point + 1} of {WALK_POINTS}: x {x}, y {y}"


#: Every path Yoshi palette, as the Path Yoshi column offers them.
PATH_YOSHI_CHOICES = tuple(range(PATH_YOSHI_COLOR_COUNT))


def yoshi_palettes(
    families: Iterable[Family], blob: bytes
) -> tuple[tuple[int, ...], ...]:
    """Each Yoshi color's palette as words of ``blob``, by color, from the
    palette catalogue's Yoshi family."""
    return _palette_words(families, palettes.YOSHI_FAMILY, blob)


def path_yoshi_palettes(
    families: Iterable[Family], blob: bytes
) -> tuple[tuple[int, ...], ...]:
    """Each path Yoshi palette as words of ``blob``, by its number, from the
    palette catalogue's world map Yoshi family."""
    return _palette_words(families, palettes.MAP_YOSHI_FAMILY, blob)


#: The first of the two OBJ colors a standing Yoshi's body tile wears, by
#: the tile's number (``docs/yi/world-map.md`` §5).
STANDING_BODY_COLORS = {0x60: 4, 0x66: 6}


def standing_yoshi_palettes(
    families: Iterable[Family], blob: bytes
) -> dict[int, tuple[tuple[int, ...], ...]]:
    """Each standing Yoshi look's two colors as words of ``blob``, by world,
    then look: its OBJ row's in the world's map colors of the palette
    catalogue's World maps family."""
    found = {}
    entries = palettes.family(families, palettes.WORLD_MAP_FAMILY).entries
    for world, entry in enumerate(entries, 1):
        offsets = {
            cgram: offset
            for row, places in zip(entry.rows, entry.cgram, strict=True)
            for offset, cgram in zip(row, places, strict=True)
        }
        found[world] = tuple(
            tuple(word(blob, offsets[cgram]) for cgram in _look_colors(tile))
            for tile in STANDING_YOSHI_WORDS
        )
    return found


def icon_palette_name(row: int) -> str:
    """A level panel picture's BG palette row, as Icon Palette names it."""
    return f"Row {row}"


def icon_palette_colors(
    families: Iterable[Family], blob: bytes
) -> dict[int, tuple[tuple[int, ...], ...]]:
    """Each BG palette row's sixteen colors as words of ``blob``, by world,
    then row: the world's map screen colors of the palette catalogue's World
    maps family, black where the screen writes none, as the Pixel Editor's
    level icon pens draw them (``tilemap_rows.scene_colors``)."""
    entries = palettes.family(families, palettes.WORLD_MAP_FAMILY).entries
    found = {}
    for world, entry in enumerate(entries, 1):
        colors = raster.words(cgram(palettes.cgram_offsets(entry), blob))
        found[world] = tuple(
            colors[row * ROW : (row + 1) * ROW] for row in range(BACKGROUND_ROWS)
        )
    return found


def _look_colors(tile: int) -> tuple[int, int]:
    """The CGRAM entries a standing Yoshi's tile word ``tile`` wears: its
    OBJ row (the attribute's palette bits) and its body's two colors."""
    first = (BACKGROUND_ROWS + (tile >> 9 & 7)) * ROW + STANDING_BODY_COLORS[
        tile & 0xFF
    ]
    return first, first + 1


def _palette_words(
    families: Iterable[Family], title: str, blob: bytes
) -> tuple[tuple[int, ...], ...]:
    return tuple(
        tuple(word(blob, offset) for offset in entry.offsets)
        for entry in palettes.family(families, title).entries
    )
