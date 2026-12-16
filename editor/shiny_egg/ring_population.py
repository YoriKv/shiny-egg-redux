"""The stock game's checkpoints given to the middle rings
(:mod:`shiny_egg.ring_checkpoints`), as Advanced level settings is switched
on.

:func:`stock_equivalent` is where the stock game restarts a ring: the
midway record of the stage its level belongs to, at the page its level's
header gives. :func:`populated` gives every ring the records file holds no
checkpoint for that one, once a project: the project records that it was
done (``Project.rings_populated``) and it is :func:`owed` until then.
Switching the feature on does it (:func:`switched_on`), or, for a project
not built yet, its first build (:func:`populate`), which File > Import ROM
runs too; opening a project does it for one from before the setting
(:func:`populate_on_open`). None of them is a step of the project's history.
:func:`without_checkpoints` is the file switching it off writes. An open
level's document carries its rings' checkpoints: whoever writes them here
has its tab follow.

``docs/editor/features.md`` "Lifecycle" is the design. Qt-free.
"""

from __future__ import annotations

from dataclasses import replace

from shiny_egg import header, world_map
from shiny_egg.level_settings import (
    RECORDS,
    LevelSettingsError,
    feature_on,
    read_settings,
    with_settings,
)
from shiny_egg.levels import level_ids, read_objects, read_sprites
from shiny_egg.project import Project
from shiny_egg.ring_checkpoints import Cell, check_rings, default, rings
from shiny_egg.stages import StageMap, rom_header_bits
from shiny_egg.workspace import Reads, Workspace, saved
from shiny_egg.world_map import Midway, WorldMap
from yi_tools.advanced_level_settings import (
    MAX_RINGS,
    Checkpoint,
    LevelSettings,
    SettingsError,
)
from yi_tools.features import ADVANCED_LEVEL_SETTINGS
from yi_tools.level_data import HEADER_LENGTH

#: What the status bar says when the rings were given them.
POPULATED = (
    "Each middle ring now has the original game's checkpoint, which "
    f"{ADVANCED_LEVEL_SETTINGS.name} lets you set per ring"
)


def stock_equivalent(
    level: int, cell: Cell, stages: StageMap, found: WorldMap, page: int
) -> Checkpoint:
    """Where the stock game restarts a ring of ``level`` on ``cell``, its
    level's header giving ``page``: the midway record at that page of the
    stage the level belongs to; of several, the first whose record there
    enters the level itself, else the first. :func:`default` for a level of
    no stage, or a page that stage does not use."""
    records = [_record(found, stage.slot, page) for stage in stages.stages_of(level)]
    record = next(
        (one for one in records if one is not None and one.plays == level),
        records[0] if records else None,
    )
    if record is None:
        return default(level, cell)
    return Checkpoint(*cell, record.plays, record.x, record.y, record.state)


def _record(found: WorldMap, slot: int, page: int) -> Midway | None:
    """Slot ``slot``'s midway record at ``page``; ``None`` for an unused
    one or a page past its records."""
    midways = found.midways_of(slot)
    return midways[page] if page < len(midways) and midways[page].used else None


def populated(reads: Reads, stages: StageMap) -> bytes | None:
    """The records file as ``reads`` has it, each ring that has no stored
    checkpoint given its :func:`stock_equivalent`; ``None`` when no ring
    lacks one, or the project is not built, so its stages and headers
    cannot be read. A level whose rings :func:`check_rings` refuses is left
    as it is: the build says why."""
    project = reads.project
    bits = rom_header_bits(project)
    if bits is None:
        return None
    read = reads.read_file
    found = world_map.read(read)
    settings = read_settings(reads)
    changed = False
    for level in level_ids(project):
        cells = rings(read_sprites(read, level))
        held = settings.get(level, LevelSettings(level))
        stored = held.checkpoints or ()
        kept = {(one.ring_x, one.ring_y) for one in stored}
        missing = [cell for cell in cells if cell not in kept]
        if not missing or len(stored) + len(missing) > MAX_RINGS:
            continue
        try:
            check_rings(level, cells)
        except SettingsError:
            continue
        page = header.fields(read_objects(read, level)[:HEADER_LENGTH], bits)[
            header.ITEM_MEMORY
        ]
        added = tuple(
            stock_equivalent(level, cell, stages, found, page) for cell in missing
        )
        settings[level] = replace(held, checkpoints=(*stored, *added))
        changed = True
    return with_settings(reads, settings.values()) if changed else None


def without_checkpoints(reads: Reads) -> bytes:
    """The records file as ``reads`` has it with no checkpoint: what a build
    without the feature leaves of them, the stock midway records then
    restarting every ring."""
    kept = (replace(one, checkpoints=None) for one in read_settings(reads).values())
    return with_settings(
        reads, (one for one in kept if one != LevelSettings(one.level))
    )


def write(project: Project, data: bytes) -> None:
    """Make ``project``'s records file ``data`` on disk: the stock file put
    back when it is it."""
    project.save({RECORDS: None if data == project.stock(RECORDS) else data})


def owed(reads: Reads) -> bool:
    """Whether ``reads``' project has the feature on and its rings not yet
    given their checkpoints: one from before the setting, or whose
    population waits for a build. False for a file that cannot be read,
    whose reason the level pane says."""
    if not feature_on(reads) or reads.project.rings_populated:
        return False
    try:
        read_settings(reads)
    except LevelSettingsError:
        return False
    return True


def _give(reads: Reads, stages: StageMap) -> bool:
    """Write :func:`populated` of ``reads`` to disk and record that the
    rings were given theirs, a project with no ring to give one included. A
    project not built yet is left owed. Whether it wrote."""
    project = reads.project
    if rom_header_bits(project) is None:
        return False
    data = populated(reads, stages)
    if data is not None:
        write(project, data)
    project.set_rings_populated(True)
    return data is not None


def switched_on(reads: Reads, stages: StageMap) -> None:
    """Give each ring its stock equivalent as the feature is switched on."""
    _give(reads, stages)


def switched_off(reads: Reads) -> None:
    """Drop every checkpoint as the feature is switched off, and the record
    that the rings were given them: the next switch on gives them again."""
    write(reads.project, without_checkpoints(reads))
    reads.project.set_rings_populated(False)


def populate_on_open(project: Project, stages: StageMap) -> bool:
    """Give each ring of ``project``, as saved, its stock equivalent on
    disk when :func:`owed`: done as the project opens, before anything is
    pending, as switching the feature on would have. A file that holds a
    checkpoint already, a project's from before the record was kept, was
    given them: that is recorded and nothing is written. Whether it
    wrote."""
    view = saved(project)
    if not owed(view):
        return False
    if any(one.checkpoints is not None for one in read_settings(view).values()):
        project.set_rings_populated(True)
        return False
    return _give(view, stages)


def populate(workspace: Workspace, stages: StageMap) -> bool:
    """Give each ring its stock equivalent, of ``workspace`` as Save would
    leave it, on disk, as switching the feature on does, and hold no change
    to the records file, whose pending change it carries. No step of the
    project's history. Whether it wrote."""
    if not _give(workspace, stages):
        return False
    workspace.unstage(RECORDS)
    workspace.inputs_changed()
    return True
