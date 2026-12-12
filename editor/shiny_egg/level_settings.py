"""A project's Advanced level settings: what its levels have beyond their
headers, the graphics file each slot loads and the file each of Layer 2's
and Layer 3's tilemaps decompresses (Level > Level Graphics), and how the
player arrives from the world map (an entrance's Arrival).

The settings live in the overlay's copy of the records include,
:data:`RECORDS`, at the path the source ships its empty one: the merge carries
it into the build tree, where the include path finds it. The file is the text
:func:`yi_tools.advanced_level_settings.fragment` writes and
:func:`~yi_tools.advanced_level_settings.parse` reads. Every reading here goes
through a :class:`~shiny_egg.workspace.Reads`, so a staged edit counts.

- :func:`read_settings` is every level's settings, :func:`level_graphics` one
  level's graphics setting, :func:`loaded_graphics` the one a load of it lays
  over its header's files: none while the project's feature is off.
- :func:`with_graphics` is the file's new text for one level's graphics
  changed or cleared, and :func:`set_graphics` stages it as one step of the
  project's history; :func:`map_arrival`, :func:`with_map_arrival` and
  :func:`set_map_arrival` are the same for its map arrival, and
  :func:`level_tilemaps`, :func:`with_tilemaps` and :func:`set_tilemaps`
  for its tilemaps. Each keeps the level's other settings.
  :func:`with_settings` and :func:`set_settings` make every level's
  settings a given set, as File > Import ROM does.
- A file :func:`~yi_tools.advanced_level_settings.parse` refuses is a
  :class:`LevelSettingsError`, naming the file and its line: the editor does
  not rewrite a file it cannot read.

``docs/editor/level-graphics.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import replace
from pathlib import Path

from shiny_egg.exits import ARRIVALS
from shiny_egg.project_history import record_files
from shiny_egg.workspace import Reads, Workspace
from yi_tools import advanced_level_settings
from yi_tools.advanced_level_settings import (
    GRAPHICS_SLOTS,
    TILEMAP_LAYERS,
    LevelSettings,
    SettingsError,
    fragment,
    parse,
)
from yi_tools.build import DEFAULTS
from yi_tools.features import ADVANCED_LEVEL_SETTINGS
from yi_tools.paths import GAME_FOLDER

#: The records file, overlay-relative: the source's own, which holds no
#: entry, under :data:`yi_tools.paths.DEFAULTS` in the game folder.
RECORDS = Path(GAME_FOLDER, DEFAULTS, *advanced_level_settings.RECORDS.parts)

#: A level's graphics setting: the file each of the thirteen slots loads,
#: ``None`` for a slot that keeps the file its header gives.
type Graphics = tuple[int | None, ...]
#: A level's tilemaps setting: the file Layer 2's tilemap and Layer 3's
#: decompress, ``None`` for a layer that keeps the file its tileset gives.
type Tilemaps = tuple[int | None, ...]

#: The undo step a graphics edit is recorded as.
CHANGE_LABEL = "Change Level Graphics"
#: The undo step a map arrival edit is recorded as.
ARRIVAL_LABEL = "Change Map Arrival"
#: The undo step a tilemaps edit is recorded as.
TILEMAPS_LABEL = "Change Level Tilemaps"
#: The undo step a whole set of settings is written as: File > Import ROM's.
IMPORT_LABEL = "Import Level Settings"
#: How a level without a map arrival is entered from the map: the game's own.
INTRO = "Jumps in from the left"
#: The map arrivals the cartridge carries, by name.
MAP_ARRIVALS = {state: ARRIVALS[state] for state in advanced_level_settings.ARRIVALS}


class LevelSettingsError(ValueError):
    """The records file cannot be read: why, by the file's path and line."""


#: The last file parsed and what it held: every reader of a load asks, and
#: the file seldom changes.
_parsed: tuple[bytes, dict[int, LevelSettings]] | None = None


def read_settings(reads: Reads) -> dict[int, LevelSettings]:
    """Every level's settings as ``reads`` has the records file, by level.
    A file :func:`~yi_tools.advanced_level_settings.parse` refuses is a
    :class:`LevelSettingsError`."""
    global _parsed
    data = reads.read_file(RECORDS)
    held = _parsed
    if held is not None and held[0] == data:
        return dict(held[1])
    try:
        found = {one.level: one for one in parse(data.decode("utf-8"))}
    except (SettingsError, UnicodeDecodeError) as error:
        raise LevelSettingsError(
            f"{RECORDS.as_posix()} cannot be read: {error}"
        ) from None
    _parsed = data, found
    return dict(found)


def level_graphics(reads: Reads, level: int) -> Graphics | None:
    """``level``'s graphics setting as ``reads`` has it; ``None`` for a level
    without one."""
    held = read_settings(reads).get(level)
    return None if held is None else held.graphics


def feature_on(reads: Reads) -> bool:
    """Whether the next build of ``reads``' project has the feature that
    reads the settings."""
    return ADVANCED_LEVEL_SETTINGS.id in reads.project.feature_state


def loaded_graphics(reads: Reads, level: int) -> Graphics | None:
    """The graphics setting a load of ``level`` lays over its header's
    files (:func:`shiny_egg.asset_loading.level_direct_page`): its own while
    the project's feature is on, else ``None``."""
    return level_graphics(reads, level) if feature_on(reads) else None


def shown_graphics(reads: Reads | None, level: int | None) -> Graphics | None:
    """:func:`loaded_graphics` for a reader beside the canvas, the current
    level's: ``None`` with no workspace or level, and for a records file that
    cannot be read, whose reason the level pane's gather says in the status bar
    (:mod:`shiny_egg.settings_preview`)."""
    if reads is None or level is None:
        return None
    try:
        return loaded_graphics(reads, level)
    except LevelSettingsError:
        return None


def every_loaded_graphics(reads: Reads) -> dict[int, Graphics]:
    """Each level's graphics setting a load of it lays over its header's
    files, by level: none while the project's feature is off."""
    if not feature_on(reads):
        return {}
    return {
        level: one.graphics
        for level, one in read_settings(reads).items()
        if one.graphics is not None
    }


def map_arrival(reads: Reads, level: int) -> int | None:
    """``level``'s map arrival as ``reads`` has it, an arrival state; ``None``
    for a level that arrives as the game does, by the level intro."""
    held = read_settings(reads).get(level)
    return None if held is None else held.map_arrival


def map_arrivals(reads: Reads, on: bool) -> dict[int, int] | None:
    """Each level's map arrival a load from the map gives it, by level, while
    the project's feature is ``on`` (:func:`feature_on`, which a caller that
    asks often keeps); ``None`` while it is off, or while the records file
    cannot be read, whose reason the level pane's gather says in the status
    bar (:mod:`shiny_egg.settings_preview`)."""
    if not on:
        return None
    try:
        held = read_settings(reads)
    except LevelSettingsError:
        return None
    return {
        level: one.map_arrival
        for level, one in held.items()
        if one.map_arrival is not None
    }


def _with(reads: Reads, level: int, **changed: object) -> bytes:
    """The records file's bytes with ``level``'s settings ``changed``, its
    others and every other level's kept, or without the level's entry when
    it is left with no setting."""
    settings = read_settings(reads)
    one = replace(settings.get(level, LevelSettings(level)), **changed)
    if one == LevelSettings(level):
        settings.pop(level, None)
    else:
        settings[one.level] = one
    if not settings:
        return reads.project.stock(RECORDS)
    return fragment(settings.values()).encode("utf-8")


def with_graphics(reads: Reads, level: int, graphics: Sequence[int | None]) -> bytes:
    """The records file's bytes with ``level``'s graphics setting made
    ``graphics``, its other settings and every other level's kept. A setting
    whose every slot is ``None`` is no graphics setting, and a level with no
    setting no entry; a file left with no entry is the stock file, which
    :meth:`~shiny_egg.workspace.Workspace.put` takes out of the overlay. A
    setting the cartridge cannot carry is a
    :class:`~yi_tools.advanced_level_settings.SettingsError` naming it."""
    graphics = tuple(graphics)
    if len(graphics) != GRAPHICS_SLOTS:
        raise SettingsError(
            f"level ${level:02X}'s graphics name {len(graphics)} files; there "
            f"are {GRAPHICS_SLOTS} slots"
        )
    kept = None if all(file is None for file in graphics) else graphics
    return _with(reads, level, graphics=kept)


def set_graphics(
    workspace: Workspace,
    level: int,
    graphics: Sequence[int | None],
) -> None:
    """Make ``level``'s graphics setting ``graphics`` in ``workspace``, staged
    for Save, as one step of the project's history called
    :data:`CHANGE_LABEL`; none when nothing changes. Every ``None`` clears
    the level's entry."""
    before = workspace.read_file(RECORDS)
    workspace.put(RECORDS, with_graphics(workspace, level, graphics))
    record_files(workspace, {RECORDS: before}, CHANGE_LABEL)


def with_map_arrival(reads: Reads, level: int, arrival: int | None) -> bytes:
    """The records file's bytes with ``level``'s map arrival made ``arrival``,
    ``None`` for the level intro, its other settings and every other
    level's kept;
    as :func:`with_graphics` for a level left with no setting. An arrival the
    cartridge cannot carry is a
    :class:`~yi_tools.advanced_level_settings.SettingsError` naming it."""
    return _with(reads, level, map_arrival=arrival)


def set_map_arrival(workspace: Workspace, level: int, arrival: int | None) -> None:
    """Make ``level``'s map arrival ``arrival`` in ``workspace``, staged for
    Save, as one step of the project's history called :data:`ARRIVAL_LABEL`;
    none when nothing changes."""
    before = workspace.read_file(RECORDS)
    workspace.put(RECORDS, with_map_arrival(workspace, level, arrival))
    record_files(workspace, {RECORDS: before}, ARRIVAL_LABEL)


def level_tilemaps(reads: Reads, level: int) -> Tilemaps | None:
    """``level``'s tilemaps setting as ``reads`` has it; ``None`` for a level
    without one."""
    held = read_settings(reads).get(level)
    return None if held is None else held.tilemaps


def with_tilemaps(reads: Reads, level: int, tilemaps: Sequence[int | None]) -> bytes:
    """The records file's bytes with ``level``'s tilemaps setting made
    ``tilemaps``, Layer 2's file then Layer 3's, its other settings and
    every other level's kept; as :func:`with_graphics` for a setting whose
    both files are ``None``, which is no tilemaps setting. A setting the
    cartridge cannot carry is a
    :class:`~yi_tools.advanced_level_settings.SettingsError` naming it."""
    tilemaps = tuple(tilemaps)
    if len(tilemaps) != TILEMAP_LAYERS:
        raise SettingsError(
            f"level ${level:02X}'s tilemaps name {len(tilemaps)} files; there "
            f"are {TILEMAP_LAYERS} layers"
        )
    kept = None if all(file is None for file in tilemaps) else tilemaps
    return _with(reads, level, tilemaps=kept)


def set_tilemaps(
    workspace: Workspace, level: int, tilemaps: Sequence[int | None]
) -> None:
    """Make ``level``'s tilemaps setting ``tilemaps`` in ``workspace``,
    staged for Save, as one step of the project's history called
    :data:`TILEMAPS_LABEL`; none when nothing changes."""
    before = workspace.read_file(RECORDS)
    workspace.put(RECORDS, with_tilemaps(workspace, level, tilemaps))
    record_files(workspace, {RECORDS: before}, TILEMAPS_LABEL)


def with_settings(reads: Reads, settings: Iterable[LevelSettings]) -> bytes:
    """The records file's bytes holding exactly ``settings``: the stock file
    for none. Settings the cartridge cannot carry are a
    :class:`~yi_tools.advanced_level_settings.SettingsError` naming them."""
    given = advanced_level_settings.checked(settings)
    if not given:
        return reads.project.stock(RECORDS)
    return fragment(given).encode("utf-8")


def set_settings(workspace: Workspace, settings: Iterable[LevelSettings]) -> None:
    """Make every level's settings ``settings`` in ``workspace``, staged for
    Save, as one step of the project's history called :data:`IMPORT_LABEL`;
    none when nothing changes."""
    before = workspace.read_file(RECORDS)
    workspace.put(RECORDS, with_settings(workspace, settings))
    record_files(workspace, {RECORDS: before}, IMPORT_LABEL)
