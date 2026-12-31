"""The project's Graphic/Palette Changers, command sprites ``$1BA``-``$1C9``:
the graphics files each loads into Layer 1's three slots, where a level places
it in an even column, and its Layer 1 palette, where in an odd one.

**The document is one table file** (:data:`TABLE`, whose format is
:mod:`yi_tools.layer1_changer`'s): a row for each of :data:`IDS`, always there.
The source's own rows (:data:`STOCK`) are what the original game's load, so an
ID is edited while its row is another, and is put back by its stock row. A
sprite patch may have an unedited ID (:func:`leaves_patch`). With Custom
sprites off the stock rows are in effect (:func:`rows_held`).

**Rows are read as Save would leave the file** (:func:`read`) and changed one
at a time (:func:`edit`), each one step of the project's history. The table is
one of the preview layer's (:data:`shiny_egg.preview.LAYER1_CHANGERS`), so an
edit needs no build.

What it shares with the Sprite Graphics Changers is
:mod:`shiny_egg.changer_model`; the window's section and the properties panel
read either module by the same names. ``docs/editor/sprites-window.md``
"Graphic/Palette Changers" is the design; ``docs/yi/layer1-changer.md`` has the
game's side. Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from shiny_egg import changer_model, changer_regions, level_graphics, patches
from shiny_egg.asset_loading import loading
from shiny_egg.changer_model import palette_said
from shiny_egg.custom_sprites import is_on
from shiny_egg.graphics_catalog import GraphicsFile, catalogue_in
from shiny_egg.level_graphics import SLOTS as LEVEL_SLOTS
from shiny_egg.preview import LAYER1_CHANGERS
from shiny_egg.project_history import edit_files
from yi_tools.changer_tables import patched_ids
from yi_tools.layer1_changer import (
    FILES,
    FIRST,
    IDS,
    PALETTE,
    SLOT_LENGTH,
    STOCK,
    TILESETS,
    ChangerError,
    Row,
    Rows,
    edited,
    files,
    fragment,
    in_force,
    palette,
    spelled,
    takes_length,
    takes_patch,
)

if TYPE_CHECKING:
    from shiny_egg.project import Project
    from shiny_egg.workspace import Reads, Workspace

__all__ = [
    "IDS",
    "PALETTE",
    "SLOT_LENGTH",
    "STOCK",
    "edited",
    "palette",
    "palette_said",
]

#: What one is called.
NAME = "Graphic/Palette Changer"
#: The table file, overlay-relative.
TABLE = LAYER1_CHANGERS.path
#: Whether its files are LZ16 ones, not LZ2.
LZ16 = False
#: Layer 1's slots among :data:`shiny_egg.level_graphics.SLOTS`, and what each
#: is called there.
SLOTS = tuple(info for info in LEVEL_SLOTS if info.table == "bg1")
SLOT_NAMES = tuple(info.name for info in SLOTS)
#: What the slots are together, what the palette is called, and each word of a
#: row.
TILES = "Layer 1 tiles"
PALETTE_NAME = "Layer 1 palette"
WORD_NAMES = (*SLOT_NAMES, PALETTE_NAME)
#: Said of every changer: which part it loads, and that both are its ID's, not
#: a record's.
SHARED = (
    "Placed in an even column, it loads the files. Placed in an odd column, it "
    "loads the palette. Every level that places it, the original game's included, "
    "loads the same."
)
#: The step of the project's history a changer is edited by.
EDITED = "Edit {id}'s Layer 1 Graphics"


def read(reads: Reads) -> Rows:
    """The table as ``reads`` has it, whatever the feature;
    :class:`ChangerError` naming the file and line for one that is not
    as :mod:`yi_tools.layer1_changer` writes it."""
    return changer_regions.layer1_rows(reads)


def beside_patches(rows: Rows, project: Project) -> Rows:
    """``rows`` as ``project``'s next build has them, beside its enabled
    patches (:func:`~yi_tools.layer1_changer.in_force`)."""
    return in_force(rows, patched_ids(patches.enabled(project)))


def rows_held(reads: Reads) -> Rows:
    """What each changer loads: :data:`STOCK` with the feature off, and for a
    table that cannot be read."""
    if not is_on(reads.project):
        return STOCK
    try:
        return read(reads)
    except ChangerError:
        return STOCK


def unpatched(reads: Reads) -> frozenset[int]:
    """The command sprites whose row keeps a sprite patch from them."""
    return frozenset(edited(rows_held(reads)))


def row_of(rows: Rows, id: int) -> Row:
    """``id``'s row; ``None`` for one that is no changer."""
    return rows[id - FIRST] if id in IDS else None


def with_row(rows: Rows, id: int, row: tuple[int, ...]) -> Rows:
    """``rows`` with ``row`` for ``id``, and every other as it is."""
    at = id - FIRST
    return (*rows[:at], row, *rows[at + 1 :])


def leaves_patch(id: int, row: tuple[int, ...]) -> bool:
    """Whether ``id`` with ``row`` may have a sprite patch
    (:func:`~yi_tools.layer1_changer.takes_patch`)."""
    return takes_patch(with_row(STOCK, id, row), id)


def edit(workspace: Workspace, id: int, row: tuple[int, ...]) -> None:
    """Give ``id`` ``row`` in ``workspace`` as one step of the project's
    history. The other rows stay as the file has them."""
    edit_files(
        workspace,
        {TABLE: fragment(with_row(read(workspace), id, row))},
        EDITED.format(id=spelled(id)),
    )


def naming(rows: Rows, number: int) -> tuple[int, ...]:
    """The changers that load LZ2 file ``number``."""
    return tuple(
        id for id, row in zip(IDS, rows, strict=True) if row and number in files(row)
    )


def fits(file: GraphicsFile) -> bool:
    """Whether the build takes ``file`` in a slot
    (:func:`yi_tools.layer1_changer.check`)."""
    return bool(file.ids) and file.ids[0] in FILES and takes_length(file.size)


def offered(reads: Reads) -> tuple[tuple[GraphicsFile, ...], ...]:
    """The files each slot may load: those Level Graphics offers there
    (:func:`shiny_egg.level_graphics.slot_fit`) that the build takes."""
    held, read = catalogue_in(reads), loading(reads.project)
    return tuple(
        tuple(
            file
            for file in level_graphics.offered(
                held, level_graphics.slot_fit(held, read, info.slot)
            )
            if fits(file)
        )
        for info in SLOTS
    )


def file_of(reads: Reads, number: int) -> GraphicsFile | None:
    """The LZ2 file ``number`` names; ``None`` for one the catalog lacks."""
    return changer_model.file_of(reads, LZ16, number)


def said(reads: Reads, word: int) -> str:
    """What a slot's ``word`` does, in a person's words."""
    file = file_of(reads, word) if word in FILES else None
    return changer_model.said(word, file)


def said_short(word: int) -> str:
    """:func:`said` with a file by its type and number alone: ``LZ2 $0A``."""
    return changer_model.said_short(LZ16, word)


def tilesets(reads: Reads) -> tuple[tuple[int, ...], ...]:
    """The three files of each BG1 tileset a level's header may name, as a
    row's slots: the same whatever ``reads``."""
    return TILESETS


def tileset_of(row: tuple[int, ...], held: Sequence[tuple[int, ...]]) -> int | None:
    """The one of the tilesets ``held`` whose files are ``row``'s; ``None``
    for none."""
    return changer_model.tileset_of(files(row), held)
