"""A project's custom sprites: normal-sprite IDs given rows of their own, a
free ID's or a stock sprite's replaced.

A custom sprite is one file, ``<project>/sprites/<ID>.json``, beside the
overlay and not in it, as a patch is; the file and its rows are
:mod:`yi_tools.custom_sprites`' (``docs/yi/custom-sprites.md``). There is no
manifest: every file of the folder is built. :func:`listed` reads the folder
for Project > Sprites, a file it cannot read a row with its reason, so a file
edited by hand marks its row and not the list; the build reads it with
:func:`yi_tools.custom_sprites.read_folder`, which refuses one by name.

**Sprite patches** (:data:`yi_tools.patches.SPRITE`) are the project's
patches: :func:`supplied` is the entry points the enabled ones give each ID,
and :func:`coded` the new command sprites they give code.

**What the cartridge on disk was built with** is the build state's
``sprites``, each file's SHA-256 by ID (:func:`built`), and its
``sprite_patches``, each ID's enabled sprite patches (:func:`built_patches`);
:func:`unbuilt` is the IDs whose file or sprite patches have changed since,
which have no art of theirs to show.

What Project > Sprites may choose is
:mod:`shiny_egg.custom_sprite_choices`'. ``docs/editor/custom-sprites.md`` is
the design. Qt-free.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from shiny_egg import sprite_catalog
from shiny_egg.project import Project
from yi_tools.custom_sprites import (
    STUB,
    SUFFIX,
    CustomSprite,
    CustomSpriteError,
    file_name,
    read,
    sprite_id,
    write,
)
from yi_tools.custom_sprites import slot as slot_of
from yi_tools.features import CUSTOM_SPRITES
from yi_tools.patches import ENTRIES, SPRITE

if TYPE_CHECKING:
    # The patches read the custom sprites a sprite patch may be for.
    from shiny_egg import patches as project_patches


@dataclass(frozen=True)
class ProjectSprite:
    """One file of the project's sprites folder, as listed."""

    path: Path
    #: What it holds; ``None`` for a file that cannot be read.
    sprite: CustomSprite | None
    #: Why the build would refuse it; ``""`` for nothing.
    problem: str = ""


def listed(project: Project) -> tuple[ProjectSprite, ...]:
    """Every ``.json`` of the project's sprites folder, by name, each read:
    one that cannot be is listed with the reason the build refuses it with."""
    found = []
    for path in sorted(project.sprites_dir.glob(f"*{SUFFIX}")):
        try:
            found.append(ProjectSprite(path, read(path)))
        except (CustomSpriteError, UnicodeDecodeError) as error:
            found.append(ProjectSprite(path, None, str(error)))
    return tuple(found)


def readable(project: Project) -> tuple[CustomSprite, ...]:
    """The custom sprites of the project's files that can be read, by ID:
    what the catalog lays over its own (:func:`shiny_egg.sprite_catalog.use_custom`)."""
    return tuple(row.sprite for row in listed(project) if row.sprite is not None)


def is_on(project: Project) -> bool:
    """Whether ``project`` has the feature, which carries both kinds of
    changer too, on."""
    return CUSTOM_SPRITES.on(project.feature_state)


def refresh_catalog(
    project: Project | None,
    changers: Iterable[int] = (),
    unpatched: Iterable[int] = (),
) -> None:
    """Make ``project``'s custom sprites, sprite nicknames and coded new
    command sprites the catalog's; none for ``None``. ``changers`` are its
    Sprite Graphics Changers and ``unpatched`` the IDs either kind of changer's
    table keeps a sprite patch from (:func:`shiny_egg.sprite_graphics_changers.ids`,
    :func:`shiny_egg.changer_kinds.unpatched`), which the caller reads from the
    workspace: a table is an edited file, pending until Save, where the others
    are on disk."""
    sprite_catalog.use_custom(() if project is None else readable(project))
    sprite_catalog.use_nicknames({} if project is None else project.sprite_nicknames)
    sprite_catalog.use_coded(() if project is None else coded(project))
    sprite_catalog.use_changers(changers, unpatched)


def enabled_patches(project: Project) -> tuple[project_patches.ProjectPatch, ...]:
    """The patches the next build of ``project`` applies."""
    # Imported here: the patches read the custom sprites.
    from shiny_egg import patches as project_patches

    return project_patches.enabled(project)


def coded(project: Project) -> frozenset[int]:
    """The new command sprites (:data:`shiny_egg.sprite_catalog.NEW_COMMANDS`)
    an enabled sprite patch of ``project`` gives code."""
    rows = enabled_patches(project)
    return frozenset(id for id in sprite_catalog.NEW_COMMANDS if supplied(rows, id))


# -- changing the folder -----------------------------------------------------------


def _path(project: Project, id: int) -> Path:
    return project.sprites_dir / file_name(id)


def new(project: Project, sprite: CustomSprite) -> Path:
    """Write ``sprite`` as a new file; refused by name for an ID that is no
    normal sprite's or whose file the folder holds."""
    sprite_id(Path(sprite.filename))
    if _path(project, sprite.id).exists():
        raise CustomSpriteError(
            f"{project.name} already has a custom sprite {sprite.filename}"
        )
    project.sprites_dir.mkdir(parents=True, exist_ok=True)
    return write(project.sprites_dir, sprite)


def save(project: Project, sprite: CustomSprite) -> Path:
    """Rewrite ``sprite``'s file, the keys it does not know kept."""
    return write(project.sprites_dir, sprite)


def becomes(id: int) -> str:
    """What a record placing custom sprite ``id`` is once it is removed: the
    stock sprite in that ID, or nothing for a stub."""
    if slot_of(id).kind == STUB:
        return "nothing: no sprite has this ID"
    return f"the stock sprite there, {sprite_catalog.bundled(id).name}"


# -- sprite patches -------------------------------------------------------------


def sprite_patches(
    rows: Iterable[project_patches.ProjectPatch], id: int
) -> tuple[project_patches.ProjectPatch, ...]:
    """The sprite patches among ``rows`` for ID ``id``, enabled or not."""
    return tuple(
        row for row in rows if row.header.kind == SPRITE and row.header.targets == (id,)
    )


def supplied(rows: Iterable[project_patches.ProjectPatch], id: int) -> tuple[str, ...]:
    """The entry points the enabled sprite patches among ``rows`` give ID
    ``id``, in :data:`yi_tools.patches.ENTRIES` order."""
    found = {
        entry
        for row in sprite_patches(rows, id)
        if row.enabled
        for entry in row.entries
    }
    return tuple(entry for entry in ENTRIES if entry in found)


# -- what was built ------------------------------------------------------------


def digests(project: Project) -> dict[str, str]:
    """Each file of the sprites folder's SHA-256, by its stem: what a build
    of the project now records (:func:`built`)."""
    return {
        path.stem: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(project.sprites_dir.glob(f"*{SUFFIX}"))
    }


def built(project: Project) -> dict[str, str]:
    """What the cartridge on disk was built with: each sprite file's
    SHA-256 by stem; none for a build state that does not say."""
    return dict(project.build_state.get("sprites", {}))


def as_built(project: Project) -> tuple[CustomSprite, ...]:
    """The custom sprites whose file is as the cartridge on disk was built
    with: what wrote that cartridge's rows, as far as the folder still
    holds it."""
    then, now = built(project), digests(project)
    return tuple(
        row.sprite
        for row in listed(project)
        if row.sprite is not None and then.get(row.path.stem) == now.get(row.path.stem)
    )


def patch_digests(
    rows: Iterable[project_patches.ProjectPatch],
) -> dict[str, list[list[str]]]:
    """Each ID's enabled sprite patches among ``rows``, in apply order, as
    each one's id and its file's SHA-256, by the ID's three hex digits: what
    a build of them records (:func:`built_patches`)."""
    found: dict[str, list[list[str]]] = {}
    for row in rows:
        if row.enabled and row.header.kind == SPRITE:
            sha = hashlib.sha256(row.path.read_bytes()).hexdigest()
            for target in row.header.targets:
                found.setdefault(f"{target:03X}", []).append([row.id, sha])
    return found


def built_patches(project: Project) -> dict[str, list[list[str]]]:
    """What the cartridge on disk was built with: each ID's sprite patches,
    as :func:`patch_digests`; none for a build state that does not say."""
    return dict(project.build_state.get("sprite_patches", {}))


def unbuilt(
    project: Project, rows: Iterable[project_patches.ProjectPatch]
) -> frozenset[int]:
    """The IDs the ROM draws otherwise than the next build would: each
    custom sprite's whose file differs from what the cartridge on disk was
    built with, a file added or removed since included, and each whose
    enabled sprite patches among ``rows``, :func:`shiny_egg.patches.listed`,
    differ from the ones it was built with, one added, edited, switched off
    or retargeted since included. Every ID of the folder and of an enabled
    sprite patch for a build that does not say."""
    files = {stem for stem in _moved(digests(project), built(project)) if _is_id(stem)}
    code = _moved(patch_digests(rows), built_patches(project))
    return frozenset(int(stem, 16) for stem in files | code)


def _moved[T](now: dict[str, T], then: dict[str, T]) -> set[str]:
    return {key for key in {*now, *then} if now.get(key) != then.get(key)}


def _is_id(stem: str) -> bool:
    try:
        sprite_id(Path(f"{stem}{SUFFIX}"))
    except CustomSpriteError:
        return False
    return True
