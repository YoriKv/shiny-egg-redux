"""A project's Advanced level settings: what its levels have beyond their
headers, the graphics file each slot loads and the file each of Layer 2's
and Layer 3's tilemaps decompresses (Level > Level Graphics), how the
player arrives from the world map (an entrance's Arrival), where a
restart after touching each middle ring enters
(:mod:`shiny_egg.ring_checkpoints`), the added music ID a level loads in
place of its header's, whether the pause menu's items are locked in it
in place of its music ID's rule and the Yoshi mode it is played in (the
header window's Music, Pause Menu Items and Yoshi Mode rows), and where its
Rotating Doors lead (their Properties page).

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
  for its tilemaps, :func:`yoshi_mode` and :func:`set_yoshi_mode` for its
  Yoshi mode. Each keeps the level's other settings.
- A level names its Yoshi mode by number, which moves as another mode is
  deleted (:mod:`shiny_egg.yoshi_modes`): it is the project's to change, not
  a tab's, whose own undo steps would bring back a number that moved.
- A level's ring checkpoints, music, pause menu items and doors are its tab's
  (:data:`TAB_FIELDS`): :func:`stage_tab_part` writes what its document
  carries into the staged file, that level's part alone, and
  :func:`tab_part_unsaved`,
  :func:`discard_tab_part` and :func:`save_tab_part` are that part's for its
  tab's Save and Discard. :func:`rebased` keeps a project step of the file's
  other settings undoable across them.
- :func:`every_loaded_music` is the one rule for the added music ID a level
  loads, and :func:`every_loaded_doors` for the warps of its Rotating Doors;
  :func:`with_duplicated` is what Level > Duplicate Level copies, and
  :func:`without_file_settings` what Level > Revert Level takes away.
- :func:`with_settings` and :func:`set_settings` make every level's
  settings a given set, as File > Import ROM does.
- A file :func:`~yi_tools.advanced_level_settings.parse` refuses is a
  :class:`LevelSettingsError`, naming the file and its line: the editor does
  not rewrite a file it cannot read.

``docs/editor/level-graphics.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from shiny_egg.exits import ARRIVALS
from shiny_egg.project import Project
from shiny_egg.project_history import (
    Change,
    FileContent,
    FilesChange,
    edit_files,
    record_files,
)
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
from yi_tools.features import (
    ADVANCED_LEVEL_SETTINGS,
    ADVANCED_LEVEL_YOSHI_SETTINGS,
    CUSTOM_AUDIO,
)
from yi_tools.paths import DEFAULTS, GAME_FOLDER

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
#: The undo step a level's Yoshi mode edit is recorded as.
YOSHI_MODE_LABEL = "Change Level's Yoshi Mode"
#: The undo step a ring's checkpoint edit in its level's tab is.
CHECKPOINT_LABEL = "Change Ring Checkpoint"
#: The settings of a level that its tab edits, its document carrying them:
#: the rest are the project's to change.
TAB_FIELDS = ("checkpoints", "music", "pause_items_locked", "doors")
#: The settings that go with the level's files, so a revert of the files takes
#: them away and a duplicate copies them: the three Level > Level Header edits
#: beside the header's own fields, and where the Rotating Doors lead.
FILE_FIELDS = ("music", "pause_items_locked", "doors", "yoshi_mode")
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


def _each(reads: Reads, field: str) -> dict[int, Any]:
    """The setting ``field`` of each level that has one, by level, whatever
    the features."""
    return {
        level: value
        for level, one in read_settings(reads).items()
        if (value := getattr(one, field)) is not None
    }


def level_graphics(reads: Reads, level: int) -> Graphics | None:
    """``level``'s graphics setting as ``reads`` has it; ``None`` for a level
    without one."""
    held = read_settings(reads).get(level)
    return None if held is None else held.graphics


def feature_on(reads: Reads) -> bool:
    """Whether the next build of ``reads``' project has the feature that
    reads the settings."""
    return ADVANCED_LEVEL_SETTINGS.id in reads.project.feature_state


def yoshi_feature_on(reads: Reads) -> bool:
    """Whether the next build of ``reads``' project has the feature that adds
    Yoshi modes and reads a level's."""
    return ADVANCED_LEVEL_YOSHI_SETTINGS.id in reads.project.feature_state


def loaded_graphics(reads: Reads, level: int) -> Graphics | None:
    """The graphics setting a load of ``level`` lays over its header's
    files (:func:`shiny_egg.asset_loading.level_direct_page`): its own while
    the project's feature is on, else ``None``."""
    return level_graphics(reads, level) if feature_on(reads) else None


def _shown[T](
    loaded: Callable[[Reads, int], T | None], reads: Reads | None, level: int | None
) -> T | None:
    if reads is None or level is None:
        return None
    try:
        return loaded(reads, level)
    except LevelSettingsError:
        return None


def shown_graphics(reads: Reads | None, level: int | None) -> Graphics | None:
    """:func:`loaded_graphics` for a reader beside the canvas, the current
    level's: ``None`` with no workspace or level, and for a records file that
    cannot be read, whose reason the level pane's gather says in the status bar
    (:mod:`shiny_egg.settings_preview`)."""
    return _shown(loaded_graphics, reads, level)


def every_loaded_graphics(reads: Reads) -> dict[int, Graphics]:
    """Each level's graphics setting a load of it lays over its header's
    files, by level: none while the project's feature is off."""
    if not feature_on(reads):
        return {}
    return _each(reads, "graphics")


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
        return _each(reads, "map_arrival")
    except LevelSettingsError:
        return None


def music_on(project: Project) -> bool:
    """Whether the next build of ``project`` loads a level's added music ID:
    Advanced level settings names it, and Custom audio has it."""
    return {ADVANCED_LEVEL_SETTINGS.id, CUSTOM_AUDIO.id} <= set(project.feature_state)


def every_loaded_music(reads: Reads) -> dict[int, int]:
    """The added music ID of each level that has one, by level, which a load
    of it takes in place of its header's: none while :func:`music_on` is
    false. Any other level loads its header's."""
    if not music_on(reads.project):
        return {}
    return _each(reads, "music")


def every_loaded_doors(reads: Reads) -> dict[int, bytes]:
    """The warps of the Rotating Doors of each level that has its own, by
    level, as the table they stand in for has them
    (:data:`shiny_egg.stages.DOOR_WARPS`): none while the project's feature is
    off, or while the records file cannot be read, whose reason the level
    pane's gather says in the status bar (:mod:`shiny_egg.settings_preview`).
    Any other level's doors take that table's."""
    if not feature_on(reads):
        return {}
    try:
        held = _each(reads, "doors")
    except LevelSettingsError:
        return {}
    return {
        level: b"".join(door.payload() for door in doors)
        for level, doors in held.items()
    }


def _changed(project: Project, data: bytes, level: int, **changed: object) -> bytes:
    """The records file ``data`` with ``level``'s settings ``changed``, its
    others and every other level's kept, or without the level's entry when
    it is left with no setting."""
    settings = _settings_of(data)
    settings[level] = replace(settings.get(level, LevelSettings(level)), **changed)
    return _file(project, settings)


def _file(project: Project, settings: Mapping[int, LevelSettings]) -> bytes:
    """The records file of ``settings``, a level left with none out of it:
    the stock file for no level."""
    kept = [one for one in settings.values() if one != LevelSettings(one.level)]
    if not kept:
        return project.stock(RECORDS)
    return fragment(kept).encode("utf-8")


def _with(reads: Reads, level: int, **changed: object) -> bytes:
    """:func:`_changed` of the records file as ``reads`` has it."""
    return _changed(reads.project, reads.read_file(RECORDS), level, **changed)


def _set(workspace: Workspace, data: bytes, label: str) -> None:
    """Make the records file ``data`` in ``workspace``, staged for Save, as
    one step of the project's history called ``label``; none when nothing
    changes."""
    before = workspace.read_file(RECORDS)
    workspace.put(RECORDS, data)
    record_files(workspace, {RECORDS: before}, label)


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
    _set(workspace, with_graphics(workspace, level, graphics), CHANGE_LABEL)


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
    _set(workspace, with_map_arrival(workspace, level, arrival), ARRIVAL_LABEL)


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
    return _shown(loaded_tilemaps, reads, level)


def every_loaded_tilemaps(reads: Reads) -> dict[int, Tilemaps]:
    """Each level's tilemaps setting a load of it lays over its tilesets'
    files, by level: none while the project's feature is off."""
    if not feature_on(reads):
        return {}
    return _each(reads, "tilemaps")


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
    _set(workspace, with_tilemaps(workspace, level, tilemaps), TILEMAPS_LABEL)


def yoshi_mode(reads: Reads, level: int) -> int:
    """The number of ``level``'s Yoshi mode as ``reads`` has it, 0 for the
    default."""
    held = read_settings(reads).get(level)
    return 0 if held is None else held.yoshi_mode or 0


def every_loaded_yoshi_mode(reads: Reads) -> dict[int, int]:
    """The number of each level's added Yoshi mode, by level: none while
    Advanced level Yoshi settings is off. Any other level is played in the
    default."""
    if not yoshi_feature_on(reads):
        return {}
    return _each(reads, "yoshi_mode")


def set_yoshi_mode(workspace: Workspace, level: int, mode: int) -> None:
    """Make ``level``'s Yoshi mode ``mode``, a number, 0 for the default, in
    ``workspace``, staged for Save, as one step of the project's history
    called :data:`YOSHI_MODE_LABEL`; none when nothing changes."""
    _set(workspace, _with(workspace, level, yoshi_mode=mode or None), YOSHI_MODE_LABEL)


def with_yoshi_modes(reads: Reads, modes: Mapping[int, int | None]) -> bytes:
    """The records file's bytes with each level of ``modes`` naming the Yoshi
    mode of that number, ``None`` for the default, every other setting
    kept."""
    settings = read_settings(reads)
    for level, mode in modes.items():
        settings[level] = replace(settings[level], yoshi_mode=mode)
    return _file(reads.project, settings)


def with_duplicated(reads: Reads, source: int, target: int) -> bytes:
    """The records file's bytes with ``target`` given what goes with a copy of
    ``source``'s files: its graphics setting and its :data:`FILE_FIELDS`,
    or none where it has none. ``target``'s other settings are kept."""
    held = read_settings(reads).get(source, LevelSettings(source))
    copied = {name: getattr(held, name) for name in ("graphics", *FILE_FIELDS)}
    return _with(reads, target, **copied)


def without_file_settings(reads: Reads, level: int) -> bytes:
    """The records file's bytes with ``level`` given none of
    :data:`FILE_FIELDS`, its other settings kept: it plays its header's
    music, whose ID says whether the pause menu's items are locked, in the
    default Yoshi mode, and its Rotating Doors lead where the game's do."""
    return _with(reads, level, **dict.fromkeys(FILE_FIELDS))


def without_doors(reads: Reads, level: int) -> bytes:
    """The records file's bytes with ``level``'s Rotating Doors leading where
    the game's do, its other settings kept."""
    return _with(reads, level, doors=None)


def holds_file_settings(
    reads: Reads, level: int, fields: Iterable[str] = FILE_FIELDS
) -> bool:
    """Whether ``level`` has one of ``fields``, whatever the
    features; none in a records file that cannot be read."""
    try:
        held = read_settings(reads).get(level)
    except LevelSettingsError:
        return False
    return held is not None and any(getattr(held, name) is not None for name in fields)


def tab_part(settings: Mapping[int, LevelSettings], level: int) -> LevelSettings:
    """``level``'s settings of ``settings`` that its tab edits
    (:data:`TAB_FIELDS`) and no other."""
    held = settings.get(level, LevelSettings(level))
    return LevelSettings(level, **{name: getattr(held, name) for name in TAB_FIELDS})


def _with_tab_part(project: Project, data: bytes, part: LevelSettings) -> bytes:
    """The records file ``data`` with its level's :func:`tab_part` made
    ``part``."""
    changed = {name: getattr(part, name) for name in TAB_FIELDS}
    return _changed(project, data, part.level, **changed)


def stage_tab_part(workspace: Workspace, part: LevelSettings) -> None:
    """Make its level's :func:`tab_part` ``part`` in the staged records file,
    as its tab's edit stages its files: no step of the project's history.
    Nothing changes when it is the file's already."""
    data = workspace.read_file(RECORDS)
    if tab_part(_settings_of(data), part.level) != part:
        workspace.put(RECORDS, _with_tab_part(workspace.project, data, part))


def tab_part_unsaved(workspace: Workspace, level: int) -> bool:
    """Whether ``level``'s :func:`tab_part` as Save would leave it differs
    from the one on disk. A file that cannot be read holds none a tab
    staged."""
    if not workspace.unsaved_file(RECORDS):
        return False
    try:
        return tab_part(read_settings(workspace), level) != _on_disk(workspace, level)
    except LevelSettingsError:
        return False


def _on_disk(workspace: Workspace, level: int) -> LevelSettings:
    return tab_part(_settings_of(workspace.project.read(RECORDS)), level)


def discard_tab_part(workspace: Workspace, level: int) -> None:
    """Put ``level``'s :func:`tab_part` back as it is on disk in the staged
    file, its other settings and every other level's as they are staged."""
    if tab_part_unsaved(workspace, level):
        stage_tab_part(workspace, _on_disk(workspace, level))


def save_tab_part(workspace: Workspace, level: int) -> None:
    """Write ``level``'s :func:`tab_part` as it is staged to the file on
    disk, the rest of it as it is there; what else is staged stays staged. A
    :class:`~shiny_egg.project.ProjectError` or ``OSError`` writes nothing."""
    if not tab_part_unsaved(workspace, level):
        return
    project = workspace.project
    staged = workspace.read_file(RECORDS)
    part = tab_part(_settings_of(staged), level)
    written = _with_tab_part(project, project.read(RECORDS), part)
    project.save({RECORDS: None if written == project.stock(RECORDS) else written})
    workspace.inputs_changed()
    workspace.put(RECORDS, staged)


def rebased(change: Change, reads: Reads) -> Change:
    """``change``, to undo or redo, with the records file's before and after
    carrying each level's :func:`tab_part` as ``reads`` has it now: a step of
    another setting stays undoable after a tab changed its level's. A level
    whose part the step itself changes (a duplicate's music) keeps the
    step's. Any other change as it is."""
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
    before, after = _settings_of(item.before), _settings_of(item.after)
    held = read_settings(reads)
    for level in before.keys() | after.keys() | held.keys():
        if tab_part(before, level) != tab_part(after, level):
            continue
        now = {name: getattr(tab_part(held, level), name) for name in TAB_FIELDS}
        for settings in (before, after):
            one = settings.get(level, LevelSettings(level))
            settings[level] = replace(one, **now)
    project = reads.project
    return FileContent(item.path, _file(project, before), _file(project, after))


def with_settings(reads: Reads, settings: Iterable[LevelSettings]) -> bytes:
    """The records file's bytes holding exactly ``settings``: the stock file
    for none. Settings the cartridge cannot carry are a
    :class:`~yi_tools.advanced_level_settings.SettingsError` naming them."""
    given = advanced_level_settings.checked(settings)
    if not given:
        return reads.project.stock(RECORDS)
    return fragment(given).encode("utf-8")


def set_settings(
    workspace: Workspace,
    settings: Iterable[LevelSettings],
    modes: Mapping[Path, str],
) -> None:
    """Make every level's settings ``settings`` in ``workspace``, and
    ``modes`` the texts of the Yoshi modes' files they name, staged for
    Save, as one step of the project's history called :data:`IMPORT_LABEL`;
    none when nothing changes."""
    records = with_settings(workspace, settings).decode("utf-8")
    edit_files(workspace, {**modes, RECORDS: records}, IMPORT_LABEL)
