"""Which levels use each header value, and the header window's words for it.

The names of the values are partly inferred and some fields have none
(:mod:`shiny_egg.header_catalog`); which of the project's levels hold a value
is a fact of its files. It is read from every level's header as Save would
leave it: the saved files, read once (:func:`saved_headers`), under the
documents open in the editor. The same headers say which palettes the other
levels pair a tileset with (:func:`matching_palettes`).
``docs/editor/header.md`` "Names from usage" and "Matching palettes" are the
design.

Qt-free.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence

from shiny_egg import catalog
from shiny_egg.header import (
    ANIMATION_PALETTE,
    ANIMATION_TILESET,
    BG1_PALETTE,
    BG1_TILESET,
    BG2_PALETTE,
    BG2_TILESET,
    BG3_PALETTE,
    BG3_TILESET,
    SPRITE_PALETTE,
    SPRITE_TILESET,
    fields,
    position,
)
from shiny_egg.levels import label, level_ids, read_objects
from shiny_egg.objects import HEADER_LENGTH, LevelObject
from shiny_egg.palette_map import DARK_WORLD
from shiny_egg.project import Project
from shiny_egg.stages import Stage, StageMap

#: The groups an unnamed value's row is named after.
NAMING_GROUPS = 3
#: The records the tileset 2 question lists before it counts the rest.
LISTED_RECORDS = 8

#: An unnamed value no level uses.
UNUSED = "Unused"

#: Each tileset field, and the palette field paired with it.
PAIRED_PALETTES = {
    BG1_TILESET: BG1_PALETTE,
    BG2_TILESET: BG2_PALETTE,
    BG3_TILESET: BG3_PALETTE,
    SPRITE_TILESET: SPRITE_PALETTE,
    ANIMATION_TILESET: ANIMATION_PALETTE,
}

#: Per field, each value used and the levels that hold it, ascending.
type Usage = tuple[dict[int, tuple[int, ...]], ...]


def saved_headers(project: Project) -> dict[int, bytes]:
    """Every level's header as its saved file has it."""
    return {
        level: read_objects(project.read, level)[:HEADER_LENGTH]
        for level in level_ids(project)
    }


def usage(headers: Mapping[int, bytes], bits: bytes) -> Usage:
    """Which of ``headers``' levels hold each value of each field."""
    found: list[dict[int, list[int]]] = []
    for level in sorted(headers):
        for index, value in enumerate(fields(headers[level], bits)):
            if index == len(found):
                found.append({})
            found[index].setdefault(value, []).append(level)
    return tuple(
        {value: tuple(levels) for value, levels in sorted(held.items())}
        for held in found
    )


def matching_palettes(
    headers: Mapping[int, bytes],
    bits: bytes,
    level: int,
    tileset: int,
    stage_map: StageMap,
) -> tuple[tuple[int, tuple[int, ...]], ...]:
    """Each value of the palette paired with field ``tileset`` that the
    other levels of ``headers`` holding ``level``'s tileset hold, with those
    levels ascending: most levels first, then by value. For BG1 only the
    levels on ``level``'s side of World 6 count, where both values select
    others."""
    return paired_palettes(
        {other: header for other, header in headers.items() if other != level},
        bits,
        tileset,
        (fields(headers[level], bits)[tileset],),
        stage_map.world_of(level) == DARK_WORLD,
        stage_map,
    )


def paired_palettes(
    headers: Mapping[int, bytes],
    bits: bytes,
    tileset: int,
    held: Collection[int],
    dark: bool,
    stage_map: StageMap,
) -> tuple[tuple[int, tuple[int, ...]], ...]:
    """Each value of the palette paired with field ``tileset`` that the
    levels of ``headers`` holding one of the tilesets ``held`` hold, as
    :func:`matching_palettes` orders them. For BG1 only the levels of World 6
    count with ``dark``, and only the others without."""
    paired = PAIRED_PALETTES[tileset]
    found: dict[int, list[int]] = {}
    for other in sorted(headers):
        if tileset == BG1_TILESET and (stage_map.world_of(other) == DARK_WORLD) != dark:
            continue
        values = fields(headers[other], bits)
        if values[tileset] in held:
            found.setdefault(values[paired], []).append(other)
    return tuple(
        sorted(
            ((value, tuple(levels)) for value, levels in found.items()),
            key=lambda match: (-len(match[1]), match[0]),
        )
    )


def _groups(
    levels: Iterable[int], stage_map: StageMap
) -> list[tuple[Stage | int, list[int]]]:
    """``levels`` under the first stage that holds each, in slot order, then
    those no stage reaches, each its own group, by ID."""
    grouped: dict[Stage | int, list[int]] = {}
    for level in levels:
        held = stage_map.stages_of(level)
        grouped.setdefault(held[0] if held else level, []).append(level)
    slots = {stage: place for place, stage in enumerate(stage_map.stages)}
    order = sorted(
        grouped,
        key=lambda key: (0, slots[key]) if isinstance(key, Stage) else (1, key),
    )
    return [(key, grouped[key]) for key in order]


def _name(group: Stage | int) -> str:
    """A group shortly: a stage's label, or a level's ID."""
    return group.label if isinstance(group, Stage) else label(group)


def usage_name(levels: Sequence[int], stage_map: StageMap) -> str:
    """A name for a value with none, from the levels that hold it: the
    groups of most of them first, as many as :data:`NAMING_GROUPS`, and how
    many more; :data:`UNUSED` for none."""
    if not levels:
        return UNUSED
    counted = Counter(
        {_name(group): len(held) for group, held in _groups(levels, stage_map)}
    ).most_common()
    names = ", ".join(name for name, _ in counted[:NAMING_GROUPS])
    more = len(counted) - NAMING_GROUPS
    return f"{names} +{more}" if more > 0 else names


def value_text(value: int, width: int, name: str) -> str:
    """A value's row: ``$0C  Name``, the hex as many digits as the field's
    widest value has."""
    return f"${value:0{-(-width // 4)}X}  {name}"


def bits_text(index: int, bits: bytes) -> str:
    """Where field ``index`` sits: ``Header bits 5-8 (4 bits, $0-$F)``."""
    first, width = position(index, bits)
    return (
        f"Header bits {first}-{first + width - 1} ({width} bits,"
        f" ${0:0{-(-width // 4)}X}-${(1 << width) - 1:X})"
    )


def reread_question(
    changes: Sequence[tuple[int, LevelObject, LevelObject]],
) -> tuple[str, str]:
    """What is asked before a change across BG1 tileset 2 that reads
    ``changes`` differently, and the records a line each as the properties
    panel names them: the first :data:`LISTED_RECORDS` and how many more."""
    noun = "object" if len(changes) == 1 else "objects"
    lines = [
        f"{index}: {catalog.info(was.extended, was.id).name} (${was.id:02X})"
        f" at ({was.x}, {was.y}), width {was.width} -> {now.width}"
        for index, was, now in changes[:LISTED_RECORDS]
    ]
    more = len(changes) - LISTED_RECORDS
    if more > 0:
        lines.append(f"+{more} more")
    return (
        f"This changes the width of {len(changes)} {noun}.",
        "Under BG1 tileset $02 a width reaches 1 to 256 cells to the right;"
        " under any other, a width of $80 or more reaches left. The stored"
        " widths stay the same, so these objects change:\n\n" + "\n".join(lines),
    )


def examples(
    curated: Sequence[int], holding: Sequence[int], stage_map: StageMap
) -> tuple[tuple[int, str], ...]:
    """The levels of ``curated`` that still hold the value, ``holding``
    being those that do, each with the label of the first stage that holds
    it, ``""`` for none."""
    return tuple(
        (level, held[0].label if (held := stage_map.stages_of(level)) else "")
        for level in curated
        if level in holding
    )
