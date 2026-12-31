"""The labels the editor reads from a built ROM's symbol files before it
knows a build is owed, and the ROM that lacks any of them.

A project's ROM may come from another version of the editor: its symbols
then lack each label added or renamed since. The readers that run before a
build is known current -- the preview's gathers, the stage map, the stage
stats and the level music they show, the debug switch -- each name what they
read; :func:`asked` is their union, by pass, for a ROM built with given
features. A ROM that lacks any of them is not one the editor can read: as
the project opens it is disowned (:func:`shiny_egg.build.disown`), and the
project opens as one not built yet. ``docs/editor/project-overlay.md`` has
the opening.

Left out: what runs only on a ROM a build just confirmed current (the
emulator worker, a load), and the labels the asset preview reads per file
from the tree, which it asks only once a graphics or tilemap file differs
from the ROM's, and the copies of the audio tables a build with songs
writes, whose absence means the cartridge's are read
(:func:`yi_tools.audio.table_addresses`).

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

from shiny_egg import (
    audio,
    custom_tiles_preview,
    settings_preview,
    stage_stats,
    stages,
    yoshi_preview,
)
from shiny_egg.build import built_features
from shiny_egg.preview import labels, tables
from shiny_egg.project import Project
from shiny_egg.stage_names import NAME_LABELS
from yi_tools import packed
from yi_tools.audio import TABLE_LABELS
from yi_tools.emu.game import DEBUG_SWITCH
from yi_tools.features import (
    ADVANCED_LEVEL_SETTINGS,
    ADVANCED_LEVEL_YOSHI_SETTINGS,
    CUSTOM_TILES,
)
from yi_tools.rom_map import labels_beside


class Asked(NamedTuple):
    """Labels by the pass whose symbol file holds them."""

    main: frozenset[str]
    superfx: frozenset[str]


#: What every built ROM is asked for, less the preview's tables.
MAIN_LABELS = (
    *stages.TABLE_LABELS,
    *stage_stats.LABELS,
    *audio.ENTRY_SONGS,
    *TABLE_LABELS,
    packed.RUN_START,
    packed.RUN_END,
    packed.FILL_END,
    *packed.POINTER_TABLES,
    DEBUG_SWITCH,
)
SUPERFX_LABELS = (*NAME_LABELS, *yoshi_preview.OPERANDS)
#: What a ROM built with a feature is asked for besides, by its id: main
#: pass's labels, then the SuperFX pass's.
BY_FEATURE: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    CUSTOM_TILES.id: (
        custom_tiles_preview.MAIN_LABELS,
        custom_tiles_preview.SUPERFX_LABELS,
    ),
    ADVANCED_LEVEL_SETTINGS.id: (
        settings_preview.LABELS,
        (),
    ),
    ADVANCED_LEVEL_YOSHI_SETTINGS.id: (
        yoshi_preview.MODE_LABELS,
        (),
    ),
}


def asked(features: Iterable[str]) -> Asked:
    """The labels a ROM built with ``features``, ids, is read for before a
    build is known current."""
    features = tuple(features)
    held = tables(features)
    main = {*MAIN_LABELS, *labels(table for table in held if not table.superfx)}
    superfx = {*SUPERFX_LABELS, *labels(table for table in held if table.superfx)}
    if ADVANCED_LEVEL_YOSHI_SETTINGS.id not in features:
        superfx |= yoshi_preview.MODE_OPERANDS
    for feature in features:
        more_main, more_superfx = BY_FEATURE.get(feature, ((), ()))
        main.update(more_main)
        superfx.update(more_superfx)
    return Asked(frozenset(main), frozenset(superfx))


def _lacking_in(rom: Path, names: Iterable[str], superfx: bool) -> set[str]:
    """Those of ``names`` the pass's symbol file beside ``rom`` lacks: one
    reading for a file that lacks none, one more for each it lacks."""
    wanted, lacked = set(names), set()
    while wanted:
        try:
            labels_beside(rom, wanted, superfx=superfx)
        except KeyError as error:
            name = error.args[0]
            lacked.add(name)
            wanted.discard(name)
        else:
            break
    return lacked


def lacking(project: Project) -> tuple[str, ...]:
    """The labels of :func:`asked` that ``project``'s built ROM lacks, by
    the features it was built with, sorted; none for a project not built."""
    if not project.built:
        return ()
    found = asked(built_features(project))
    return tuple(
        sorted(
            _lacking_in(project.rom, found.main, superfx=False)
            | _lacking_in(project.rom, found.superfx, superfx=True)
        )
    )
