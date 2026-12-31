"""What in a project leads to a level Additional level IDs adds
(:data:`yi_tools.level_data.ADDED_LEVELS`), which a build without the feature
does not have: an exit, a level patch, the world map, a level's settings.

One reading for two askers: the feature's way off
(:mod:`shiny_egg.features`), which these hold, and a build without it
(:func:`shiny_egg.build.build`), which they would send into a level it does
not have. The added levels' own files are neither's concern here: a build
without the feature refuses them by name
(:func:`yi_tools.level_layout.lay_out`).

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from types import MappingProxyType

from shiny_egg import level_settings, world_map
from shiny_egg import patches as project_patches
from shiny_egg.levels import level_ids, object_file, read_objects
from shiny_egg.project import Project
from shiny_egg.stages import exits_in, rom_properties
from shiny_egg.workspace import WorkspaceView
from yi_tools.advanced_level_settings import levels_named
from yi_tools.features import ADDITIONAL_LEVEL_IDS
from yi_tools.level_data import ADDED_LEVELS
from yi_tools.patches import LEVEL

#: The workspace's pending files: their bytes, or ``None`` for one waiting to
#: be put back (``Workspace.view().changes``).
type Pending = Mapping[Path, bytes | None]


def leads(project: Project, pending: Pending) -> tuple[str, ...]:
    """What leads to an added level, a sentence each, read from the files as
    Save would leave them with ``pending`` the workspace's pending files: an
    exit of a level the overlay holds, a mini-battle's return among them,
    the enabled level patches, the world map's entrances and midway
    entrances, and the level settings, a middle ring's checkpoint and a
    Rotating Door's exit among them. A level settings file that cannot be
    read is said so."""
    reads = WorkspaceView(project, MappingProxyType(dict(pending)))
    found = []
    has = f"which only a build with {ADDITIONAL_LEVEL_IDS.name} has"
    held = [
        level
        for level in level_ids(project)
        if level not in ADDED_LEVELS and reads.holds(object_file(level))
    ]
    # Never built: no level was loaded, so none was given an exit.
    if held and (properties := rom_properties(project)) is not None:
        sources: dict[int, set[int]] = {}
        for level in held:
            stream = read_objects(reads.read_file, level)
            for item in exits_in(stream, properties):
                led = item.return_level if item.is_battle else item.destination
                if led in ADDED_LEVELS:
                    sources.setdefault(level, set()).add(led)
        if sources:
            found.append(
                f"Levels {_ids(sources)} have exits to levels "
                f"{_ids(set().union(*sources.values()))}, {has}."
            )
    named = {
        patch.name: added
        for patch in project_patches.enabled(project)
        if patch.header.kind == LEVEL
        and (added := set(patch.header.targets) & set(ADDED_LEVELS))
    }
    if named:
        found.append(
            f"Level patches {', '.join(sorted(named))} are for levels "
            f"{_ids(set().union(*named.values()))}, {has}."
        )
    # The cartridge's map plays none: an overlay without the tables reads nothing.
    if any(reads.holds(path) for path in world_map.DOCUMENTS):
        played = world_map.added_played(world_map.read(reads.read_file))
        if played:
            found.append(f"The world map plays levels {_ids(played)}, {has}.")
    try:
        settings = level_settings.read_settings(reads)
    except level_settings.LevelSettingsError as error:
        return (*found, f"The level settings cannot be read: {error}")
    settling = {
        level: added
        for level, one in settings.items()
        if (added := levels_named(one) & set(ADDED_LEVELS))
    }
    if settling:
        found.append(
            f"The settings of levels {_ids(settling)} name levels "
            f"{_ids(set().union(*settling.values()))}, {has}."
        )
    return tuple(found)


def _ids(levels: Iterable[int]) -> str:
    """``levels`` ascending, as a sentence names them."""
    return ", ".join(f"${level:02X}" for level in sorted(levels))
