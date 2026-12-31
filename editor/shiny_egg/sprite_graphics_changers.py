"""The project's Sprite Graphics Changers: command sprites that load graphics
files into the level's six sprite slots, and a sprite palette, as the camera
reaches them.

**The document is one table file** (:data:`TABLE`, whose format is
:mod:`yi_tools.sprite_graphics_changer`'s): a row for each command sprite of
:data:`IDS`, a word a sprite slot and one for the sprite palette, so a row is
all there is to a clone. Its name is the sprite's nickname. With Custom
sprites on ``$1F5`` is a changer, unless an enabled sprite patch has the ID
and its row changes nothing, and any of the others is one while its row holds
words; with it off there is none (:func:`ids`, by
:func:`yi_tools.sprite_graphics_changer.in_force`, which a build asks too).

**Rows are read as Save would leave the file** (:func:`read`) and changed one
at a time (:func:`edit`), each one step of the project's history. The table is
one of the preview layer's (:data:`shiny_egg.preview.SPRITE_GRAPHICS_CHANGERS`), so a
test run has a clone made or changed since the build.

``docs/editor/sprites-window.md`` "Sprite Graphics Changers" is the design;
``docs/yi/sprite-graphics-changer.md`` has the game's side. Qt-free.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from typing import TYPE_CHECKING

from shiny_egg import (
    changer_model,
    changer_regions,
    custom_sprite_choices,
    patches,
    sprite_catalog,
)
from shiny_egg.asset_loading import sprite_rows
from shiny_egg.changer_model import (
    KEEP_PALETTE_SAID,
    KEEP_SAID,
    palette_said,
)
from shiny_egg.custom_sprites import is_on
from shiny_egg.graphics_catalog import GraphicsFile
from shiny_egg.level_graphics import SLOTS as LEVEL_SLOTS
from shiny_egg.levels import level_ids, read_sprites, sprite_file
from shiny_egg.preview import SPRITE_GRAPHICS_CHANGERS
from shiny_egg.project_history import edit_files
from shiny_egg.sprites import parse as parse_sprites
from yi_tools.sprite_graphics_changer import (
    FIRST,
    IDS,
    KEEP,
    NO_ROWS,
    OWN,
    PALETTE,
    SLOT_LENGTH,
    STOCK,
    ChangerError,
    Row,
    Rows,
    changers,
    edited,
    files,
    fragment,
    in_force,
    palette,
    patched_ids,
    spelled,
    takes_length,
    takes_patch,
)

if TYPE_CHECKING:
    from shiny_egg.project import Project
    from shiny_egg.workspace import Reads, Workspace

__all__ = [
    "FIRST",
    "IDS",
    "KEEP_PALETTE_SAID",
    "KEEP_SAID",
    "PALETTE",
    "SLOT_LENGTH",
    "STOCK",
    "changers",
    "edited",
    "files",
    "palette",
    "palette_said",
]

#: What one is called.
NAME = sprite_catalog.CHANGER.name
#: The table file, overlay-relative.
TABLE = SPRITE_GRAPHICS_CHANGERS.path
#: Whether its files are LZ16 ones.
LZ16 = True
#: The heading of the spriteset's slots among
#: :data:`shiny_egg.level_graphics.SLOTS`, and what each is called there.
SPRITE_SLOTS = "Sprites"
SLOT_NAMES = tuple(info.name for info in LEVEL_SLOTS if info.group == SPRITE_SLOTS)
#: What the slots are together, what the sprite palette is called, and each
#: word of a row.
TILES = "Sprite tiles"
PALETTE_NAME = "Sprite palette"
WORD_NAMES = (*SLOT_NAMES, PALETTE_NAME)
#: Said of every changer: its files and palette are its ID's, not a record's.
SHARED = "Every level that places it loads the same files and palette."
#: The steps of the project's history a changer is made, emptied and edited by.
MADE = "Make {id} a Sprite Graphics Changer"
EMPTIED = "Empty {id}"
EDITED = "Edit {id}'s Sprite Graphics"
#: Why no other ID may become a changer.
NONE_FREE = "Every command sprite from $1F5 to $1FF is in use."


def read(reads: Reads) -> Rows:
    """The table as ``reads`` has it, whatever the feature;
    :class:`ChangerError` naming the file and line for one that is not
    as :mod:`yi_tools.sprite_graphics_changer` writes it."""
    return changer_regions.sprite_rows(reads)


def beside_patches(rows: Rows, project: Project) -> Rows:
    """``rows`` as ``project``'s next build has them, beside its enabled
    patches (:func:`~yi_tools.sprite_graphics_changer.in_force`)."""
    return in_force(rows, patched_ids(patches.enabled(project)))


def rows_held(reads: Reads) -> Rows:
    """The table the catalog is made from: with the feature off no changer,
    and :data:`STOCK` for a table that cannot be read, so ``$1F5``, whose
    row the source ships, stays a changer there."""
    if not is_on(reads.project):
        return NO_ROWS
    try:
        return read(reads)
    except ChangerError:
        return STOCK


def ids(reads: Reads) -> frozenset[int]:
    """The command sprites that are changers: none with the feature off."""
    return frozenset(changers(beside_patches(rows_held(reads), reads.project)))


def unpatched(reads: Reads) -> frozenset[int]:
    """The command sprites whose row keeps a sprite patch from them."""
    rows = rows_held(reads)
    return frozenset(id for id in IDS if not takes_patch(rows, id))


def row_of(rows: Rows, id: int) -> Row:
    """``id``'s row; ``None`` for one that is no changer."""
    return rows[id - FIRST] if id in IDS else None


def leaves_patch(id: int, row: Row) -> bool:
    """Whether ``id`` with ``row`` may have a sprite patch
    (:func:`~yi_tools.sprite_graphics_changer.takes_patch`)."""
    return takes_patch(with_row(STOCK, id, row), id)


def with_row(rows: Rows, id: int, row: Row) -> Rows:
    """``rows`` with ``row`` for ``id``, and every other as it is."""
    at = id - FIRST
    return (*rows[:at], row, *rows[at + 1 :])


def free(rows: Rows, patched: Collection[int]) -> int | None:
    """The lowest ID a clone may take: one that is no changer and has no
    sprite patch, on or off (``patched``); ``None`` for none."""
    return next(
        (id for id in IDS if row_of(rows, id) is None and id not in patched), None
    )


def edit(workspace: Workspace, id: int, row: Row) -> None:
    """Give ``id`` ``row`` in ``workspace`` as one step of the project's
    history: a changer made, edited, or emptied for ``None``. The other rows
    stay as the file has them."""
    rows = read(workspace)
    if row is None:
        step = EMPTIED
    elif row_of(rows, id) is None:
        step = MADE
    else:
        step = EDITED
    edit_files(
        workspace,
        {TABLE: fragment(with_row(rows, id, row))},
        step.format(id=spelled(id)),
    )


def naming(rows: Rows, number: int) -> tuple[int, ...]:
    """The changers that load LZ16 file ``number``."""
    return tuple(
        id for id, row in zip(IDS, rows, strict=True) if row and number in files(row)
    )


def placed_in(reads: Reads, wanted: Iterable[int]) -> dict[int, tuple[int, ...]]:
    """The levels that place each command sprite of ``wanted``, ascending, as
    ``reads`` has the level files the overlay holds: the only ones that can,
    since the cartridge's own levels place none of :data:`IDS`."""
    found: dict[int, set[int]] = {id: set() for id in wanted}
    for level in level_ids(reads.project):
        if not reads.holds(sprite_file(level)):
            continue
        for sprite in parse_sprites(read_sprites(reads.read_file, level)).sprites:
            if sprite.id in found:
                found[sprite.id].add(level)
    return {id: tuple(sorted(levels)) for id, levels in found.items() if levels}


def fits(file: GraphicsFile) -> bool:
    """Whether a slot may load ``file``: one as long as the slot, past whose
    end the game would otherwise read."""
    return takes_length(file.size)


def offered(reads: Reads) -> tuple[tuple[GraphicsFile, ...], ...]:
    """The files each slot may load, those a custom sprite may name that fit:
    the same for all six."""
    one = tuple(file for file in custom_sprite_choices.graphics(reads) if fits(file))
    return (one,) * len(SLOT_NAMES)


def file_of(reads: Reads, number: int) -> GraphicsFile | None:
    """The LZ16 file ``number`` names, ``$00`` among them, which is a file
    here and not the common page; ``None`` for one the catalog lacks."""
    return changer_model.file_of(reads, LZ16, number)


def said(reads: Reads, word: int) -> str:
    """What a slot's ``word`` does, in a person's words."""
    file = None if word in (KEEP, OWN) else file_of(reads, word)
    return changer_model.said(word, file)


def said_short(word: int) -> str:
    """:func:`said` with a file by its type and number alone: ``LZ16 $4E``."""
    return changer_model.said_short(LZ16, word)


def loads(row: tuple[int, ...]) -> tuple[tuple[str, int], ...]:
    """Each slot ``row`` changes, by name, and its word; none for a row that
    keeps every slot."""
    return tuple(
        (name, word)
        for name, word in zip(SLOT_NAMES, files(row), strict=True)
        if word != KEEP
    )


def loads_palette(row: tuple[int, ...]) -> int | None:
    """The word of the sprite palette ``row`` changes; ``None`` for a row that
    keeps it."""
    return None if palette(row) == KEEP else palette(row)


def tilesets(reads: Reads) -> tuple[tuple[int, ...], ...]:
    """The six files of each sprite tileset a level's header may name, as a
    row's slots."""
    return sprite_rows(reads.project)


def tileset_of(row: tuple[int, ...], held: Sequence[tuple[int, ...]]) -> int | None:
    """The lowest of the tilesets ``held`` whose files are ``row``'s;
    ``None`` for none."""
    return changer_model.tileset_of(files(row), held)
