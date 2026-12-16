"""A project's Advanced level settings: what its levels have beyond their
headers, the graphics file each slot loads and the file each of Layer 2's
and Layer 3's tilemaps decompresses (Level > Level Graphics), how the
player arrives from the world map (an entrance's Arrival), and where a
restart after touching each middle ring enters
(:mod:`shiny_egg.ring_checkpoints`).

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
- A level's ring checkpoints are its tab's: :func:`stage_checkpoints` writes
  what its document carries into the staged file, that level's checkpoints
  alone, and :func:`checkpoints_unsaved`, :func:`discard_checkpoints` and
  :func:`save_checkpoints` are the level's part of the file for its tab's
  Save and Discard. :func:`rebased` keeps a project step of the file's other
  settings undoable across them.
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
from shiny_egg.project import Project
from shiny_egg.project_history import Change, FileContent, FilesChange, record_files
from shiny_egg.workspace import Reads, Workspace
from yi_tools import advanced_level_settings
from yi_tools.advanced_level_settings import (
    GRAPHICS_SLOTS,
    TILEMAP_LAYERS,
    Checkpoint,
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
#: The undo step a ring's checkpoint edit in its level's tab is.
CHECKPOINT_LABEL = "Change Ring Checkpoint"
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
    return _settings_of(reads.read_file(RECORDS))


def _settings_of(data: bytes) -> dict[int, LevelSettings]:
    """Every level's settings as the records file ``data`` holds them."""
    global _parsed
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


def loaded_tilemaps(reads: Reads, level: int) -> Tilemaps | None:
    """The tilemaps setting a load of ``level`` lays over its tilesets'
    files (:func:`shiny_egg.tilemap_catalog.level_tilemap_files`): its own
    while the project's feature is on, else ``None``."""
    return level_tilemaps(reads, level) if feature_on(reads) else None


def shown_tilemaps(reads: Reads | None, level: int | None) -> Tilemaps | None:
    """:func:`loaded_tilemaps` for a reader beside the canvas, as
    :func:`shown_graphics` is."""
    if reads is None or level is None:
        return None
    try:
        return loaded_tilemaps(reads, level)
    except LevelSettingsError:
        return None


def every_loaded_tilemaps(reads: Reads) -> dict[int, Tilemaps]:
    """Each level's tilemaps setting a load of it lays over its tilesets'
    files, by level: none while the project's feature is off."""
    if not feature_on(reads):
        return {}
    return {
        level: one.tilemaps
        for level, one in read_settings(reads).items()
        if one.tilemaps is not None
    }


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


def _checkpoints(data: bytes, level: int) -> tuple[Checkpoint, ...] | None:
    held = _settings_of(data).get(level)
    return None if held is None else held.checkpoints


def _with_checkpoints(
    project: Project, data: bytes, level: int, checkpoints: tuple[Checkpoint, ...]
) -> bytes:
    """The records file ``data`` with ``level``'s checkpoints made
    ``checkpoints``, its other settings and every other level's kept."""
    settings = _settings_of(data)
    one = replace(
        settings.get(level, LevelSettings(level)), checkpoints=checkpoints or None
    )
    if one == LevelSettings(level):
        settings.pop(level, None)
    else:
        settings[level] = one
    if not settings:
        return project.stock(RECORDS)
    return fragment(sorted(settings.values(), key=_level)).encode("utf-8")


def _level(one: LevelSettings) -> int:
    return one.level


def stage_checkpoints(
    workspace: Workspace, level: int, checkpoints: tuple[Checkpoint, ...]
) -> None:
    """Make ``level``'s checkpoints ``checkpoints`` in the staged records
    file, as its tab's edit stages its files: no step of the project's
    history. Nothing changes when they are the file's already."""
    data = workspace.read_file(RECORDS)
    if _checkpoints(data, level) != (checkpoints or None):
        workspace.put(
            RECORDS, _with_checkpoints(workspace.project, data, level, checkpoints)
        )


def checkpoints_unsaved(workspace: Workspace, level: int) -> bool:
    """Whether ``level``'s checkpoints as Save would leave them differ from
    those on disk. A file that cannot be read holds none a tab staged."""
    if not workspace.unsaved_file(RECORDS):
        return False
    try:
        return _checkpoints(workspace.read_file(RECORDS), level) != _checkpoints(
            workspace.project.read(RECORDS), level
        )
    except LevelSettingsError:
        return False


def discard_checkpoints(workspace: Workspace, level: int) -> None:
    """Put ``level``'s checkpoints back as they are on disk in the staged
    file, its other settings and every other level's as they are staged."""
    if checkpoints_unsaved(workspace, level):
        on_disk = _checkpoints(workspace.project.read(RECORDS), level) or ()
        workspace.put(
            RECORDS,
            _with_checkpoints(
                workspace.project, workspace.read_file(RECORDS), level, on_disk
            ),
        )


def save_checkpoints(workspace: Workspace, level: int) -> None:
    """Write ``level``'s checkpoints as they are staged to the file on disk,
    the rest of it as it is there; what else is staged stays staged. A
    :class:`~shiny_egg.project.ProjectError` or ``OSError`` writes nothing."""
    if not checkpoints_unsaved(workspace, level):
        return
    project = workspace.project
    staged = workspace.read_file(RECORDS)
    written = _with_checkpoints(
        project, project.read(RECORDS), level, _checkpoints(staged, level) or ()
    )
    project.save({RECORDS: None if written == project.stock(RECORDS) else written})
    workspace.inputs_changed()
    workspace.put(RECORDS, staged)


def rebased(change: Change, reads: Reads) -> Change:
    """``change``, to undo or redo, with the records file's before and after
    carrying the checkpoints ``reads`` has now: a step of another setting
    stays undoable after a tab changed a ring's checkpoint. No step that
    changes checkpoints is crossed: they are the tabs', the population is
    no step, and File > Import ROM's goes as it opens the project again. Any
    other change as it is."""
    if not isinstance(change, FilesChange):
        return change
    files = []
    for item in change.files:
        if item.path == RECORDS:
            try:
                item = _rebased(item, reads)
            except LevelSettingsError:
                pass
        files.append(item)
    return replace(change, files=tuple(files))


def _rebased(item: FileContent, reads: Reads) -> FileContent:
    held = _every_checkpoint(read_settings(reads))
    stock = reads.project.stock(RECORDS)
    return FileContent(
        item.path,
        _carrying(item.before, held, stock),
        _carrying(item.after, held, stock),
    )


def _every_checkpoint(
    settings: dict[int, LevelSettings],
) -> dict[int, tuple[Checkpoint, ...]]:
    return {
        level: one.checkpoints for level, one in settings.items() if one.checkpoints
    }


def _carrying(
    data: bytes, held: dict[int, tuple[Checkpoint, ...]], stock: bytes
) -> bytes:
    """The records file ``data`` with every level's checkpoints ``held``'s;
    ``stock``, the stock file, for none."""
    settings = {
        level: replace(one, checkpoints=held.get(level))
        for level, one in _settings_of(data).items()
    }
    for level, checkpoints in held.items():
        settings.setdefault(level, LevelSettings(level, checkpoints=checkpoints))
    kept = [one for one in settings.values() if one != LevelSettings(one.level)]
    if not kept:
        return stock
    return fragment(sorted(kept, key=_level)).encode("utf-8")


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
