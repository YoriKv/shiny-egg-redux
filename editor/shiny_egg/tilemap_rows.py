"""What the Tilemaps window lists and offers, beside the drawing
(:mod:`shiny_egg.tilemaps`): the colors a tilemap can be drawn under, each
file's standing in the project, and the words the list shows.

A :class:`PaletteChoice` is a whole CGRAM, 256 colors as 512 bytes, as the
drawing reads them. The choices are Automatic's pick
(:func:`automatic_choice`), then the current level's CGRAM, then the palette
catalogue's BG2 or BG3 entries placed where the level loader places them,
then the screen's own colors where its palette program is read, then a grey
ramp.

**A file is deleted by making it blank**, every byte 0 (:func:`make_blank`),
with Expandable graphics on, staged as Revert stages the stock file: its
row stays, the game loads it blank, and its LZ2 stream shrinks to a few
bytes. **A tilemap the project added** has no stock file: its status is
added, Copy to Project Overlay and Revert refuse it, and Delete takes it away
(:mod:`shiny_egg.tilemap_added`).

Qt-free; ``docs/editor/tilemaps.md`` is the design.
"""

from __future__ import annotations

import struct
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg import code_tilemaps, level_colors, palette_map, palettes
from shiny_egg.code_tilemaps import CodeTilemapError, Declared, InCode, by_label
from shiny_egg.graphics import (
    GraphicsError,
    State,
    Status,
    deleting,
    missing,
    needs_expandable,
    no_stock,
)
from shiny_egg.graphics_rows import AUTOMATIC as AUTOMATIC
from shiny_egg.graphics_rows import GREY
from shiny_egg.header import BG2_PALETTE, BG3_PALETTE
from shiny_egg.palette_map import COLORS, ROW
from shiny_egg.project import Project, Stamp, overlay_stamps
from shiny_egg.raster import bgr555_word
from shiny_egg.text_search import holds_words
from shiny_egg.tilemap_catalog import (
    IN_CODE,
    Group,
    Kind,
    Scene,
    TilemapFile,
    not_deletable,
)
from shiny_egg.tilemaps import (
    LevelKey,
    NotDrawn,
    Shown,
    Sources,
    file_size,
    inferred_size,
    level_screen,
    placement,
    scenes,
)
from shiny_egg.workspace import Reads, Workspace

LEVEL_CURRENT = "Current level"
#: The catalogue family a layer's entries come from, and the header field
#: that picks one.
FAMILIES = {
    2: (palettes.BG2_FAMILY, BG2_PALETTE),
    3: (palettes.BG3_FAMILY, BG3_PALETTE),
}
#: The Yoshi color a level's colors are modelled with.
YOSHI = 0
#: The brightest five-bit channel.
WHITE = 31


@dataclass(frozen=True)
class PaletteChoice:
    """One set of colors the picker offers: its name, unique among the
    choices, the heading it is listed under, CGRAM as 512 bytes, and each
    color's blob offset, ``None`` for one with no source."""

    name: str
    heading: str
    cgram: bytes
    offsets: tuple[int | None, ...]

    @classmethod
    def of(
        cls, name: str, heading: str, offsets: Sequence[int | None], blob: bytes
    ) -> PaletteChoice:
        """The choice whose colors are the blob's at ``offsets``
        (:func:`cgram`)."""
        return cls(name, heading, cgram(offsets, blob), tuple(offsets))


def cgram(offsets: Sequence[int | None], blob: bytes) -> bytes:
    """CGRAM from each entry's blob offset (:func:`palette_map.resolved`),
    black where nothing writes an entry."""
    return b"".join(
        struct.pack("<H", 0 if offset is None else palette_map.word(blob, offset))
        for offset in offsets
    )


def level_offsets(
    values: Sequence[int], world: int, known: Sources
) -> list[int | None]:
    """The blob offset of each color a level whose header holds ``values``
    loads in ``world``."""
    return palette_map.modelled(values, world, YOSHI, known.tables)


def grey(shown: Shown) -> bytes:
    """Every palette of ``shown``'s layer as greys, black to white by color
    index; a Mode 7 map's in rows of sixteen, as its character sets hold
    them."""
    count = ROW if shown.mode7 else shown.palette_colors
    last = count - 1
    words = []
    for entry in range(COLORS):
        index = (entry - shown.first) % count
        level = index * WHITE // last
        words.append(bgr555_word(level, level, level))
    return struct.pack(f"<{COLORS}H", *words)


def entry_names(known: Sources, layer: int) -> tuple[str, ...]:
    """The palette catalogue's titles of ``layer``'s entries, by header
    value."""
    title, _ = FAMILIES[layer]
    family = palettes.family(palettes.catalogue(known.tables), title)
    return tuple(entry.title for entry in family.entries)


def catalogue_choices(shown: Shown, known: Sources, blob: bytes) -> list[PaletteChoice]:
    """Each BG2 or BG3 palette the level loader can select, for a file on
    that layer: on a level's scene, that level's colors with the entry
    selected; on any other, the entry and the loader's fixed colors where
    the level loader writes them, black elsewhere."""
    if shown.layer not in FAMILIES:
        return []
    heading, header_field = FAMILIES[shown.layer]
    scene = shown.scene
    found = []
    for value, name in enumerate(entry_names(known, shown.layer)):
        if scene.fields is not None:
            values = list(scene.fields)
            values[header_field] = value
            offsets = level_offsets(values, scene.world, known)
        else:
            slot = palette_map.BG2 if shown.layer == 2 else palette_map.BG3
            pointers = known.tables.bg2 if shown.layer == 2 else known.tables.bg3
            offsets = palette_map.resolved(
                [
                    write
                    for write in palette_map.writes(
                        palette_map.program(
                            known.tables.layout, palette_map.LEVEL_PROGRAM
                        )
                    )
                    if write.slot in (None, slot)
                ],
                {slot: pointers[value]},
            )
        found.append(PaletteChoice.of(name, heading, offsets, blob))
    return found


def scene_colors(scene: Scene, known: Sources, blob: bytes) -> PaletteChoice | None:
    """The colors ``scene``'s palette program writes, where the catalogue
    reads one and every slot it reads (:attr:`Scene.palette_slots`); else
    its palette catalogue entry's (:attr:`Scene.screen_colors`), where it
    names one, or its own copies' (:attr:`Scene.color_copies`); ``None``
    otherwise."""
    if scene.screen_colors:
        return _entry_colors(scene, known, blob, scene.screen_colors)
    if scene.color_copies:
        copies = palette_map.writes(known.tables.copies[scene.color_copies])
        offsets = palette_map.resolved(copies, {})
        return PaletteChoice.of(f"{scene.screen}'s colors", "Screens", offsets, blob)
    if scene.palette is None:
        return None
    found = palette_map.writes(palette_map.program(known.tables.layout, scene.palette))
    slots = dict(scene.palette_slots)
    if any(write.slot is not None and write.slot not in slots for write in found):
        return None
    return PaletteChoice.of(
        f"{scene.screen}'s colors",
        "Screens",
        palette_map.resolved(found, slots),
        blob,
    )


def mode7_colors(scene: Scene, known: Sources, blob: bytes) -> PaletteChoice:
    """The colors a Mode 7 map on ``scene`` is drawn under: its palette
    catalogue entry's (:attr:`Scene.colors`), each row at its CGRAM place,
    named as :func:`scene_colors` names a screen's."""
    return _entry_colors(scene, known, blob, scene.colors)


def _entry_colors(
    scene: Scene, known: Sources, blob: bytes, title: str
) -> PaletteChoice:
    """The palette catalogue's entry ``title`` as ``scene``'s colors, each
    row at its CGRAM place."""
    (entry,) = [
        one
        for family in palettes.catalogue(known.tables)
        for one in family.entries
        if one.title == title
    ]
    return PaletteChoice.of(
        f"{scene.screen}'s colors", "Screens", palettes.cgram_offsets(entry), blob
    )


def palette_choices(
    shown: Shown,
    known: Sources,
    blob: bytes,
    level: tuple[bytes, Sequence[int | None]] | None,
) -> list[PaletteChoice]:
    """Every set of colors ``shown`` can be drawn under, Automatic's first
    (:func:`automatic_choice`), as the picker lists them: ``level``, the
    current level's CGRAM and its colors' blob offsets, where there is one;
    the catalogue's entries; the scene's own colors; the grey ramp."""
    found = []
    if level is not None:
        words, offsets = level
        found.append(PaletteChoice(LEVEL_CURRENT, LEVEL_CURRENT, words, tuple(offsets)))
    found += catalogue_choices(shown, known, blob)
    if shown.mode7:
        own = mode7_colors(shown.scene, known, blob)
    else:
        own = scene_colors(shown.scene, known, blob)
    if own is not None:
        found.append(own)
    found.append(PaletteChoice(GREY, GREY, grey(shown), (None,) * COLORS))
    return found


def automatic_choice(
    shown: Shown, choices: Sequence[PaletteChoice], is_current: bool, known: Sources
) -> str:
    """The name of the choice of ``choices`` Automatic draws ``shown`` under:
    the current level's colors where ``shown`` is that level's scene
    (``is_current``); on another level's scene, the entry its header selects;
    the screen's own colors where they are read; else the grey ramp."""
    names = [choice.name for choice in choices]
    scene = shown.scene
    if is_current:
        return LEVEL_CURRENT
    if scene.fields is not None and shown.layer in FAMILIES:
        _, header_field = FAMILIES[shown.layer]
        return entry_names(known, shown.layer)[scene.fields[header_field]]
    own = f"{scene.screen}'s colors"
    return own if own in names else GREY


# -- the list ------------------------------------------------------------------


def is_level_current(scene: Scene, current: LevelKey | None) -> bool:
    """Whether ``scene`` is the current level's (``current``), as
    :func:`scenes` puts it first: the scene whose colors are the current
    level's CGRAM, for :func:`automatic_choice`."""
    if current is None:
        return False
    number, values, world, _, _ = current
    return (
        scene.screen == level_screen(number)
        and scene.fields == tuple(values)
        and scene.world == world
    )


@dataclass(frozen=True)
class PaletteOffer:
    """What the palette picker offers a file drawn: every choice, the name
    of the one Automatic stands for, and the one it is drawn under."""

    choices: list[PaletteChoice]
    automatic: str
    choice: PaletteChoice


def offer_palettes(
    shown: Shown,
    scene: Scene,
    known: Sources,
    colors: level_colors.WorkspaceColors,
    read_saved: Callable[[Path], bytes],
    current: level_colors.LevelCurrent | None,
    chosen: str,
) -> PaletteOffer:
    """The choices ``shown``, on ``scene``, is offered (:func:`palette_choices`),
    from ``colors``' blob, else the project's as saved (``read_saved``) where
    the workspace's cannot be read; Automatic's pick, the current level's
    colors where ``scene`` is ``current``'s; and the choice named
    ``chosen``, else Automatic's."""
    level = current.with_offsets if current is not None else None
    blob = palettes.read_blob(read_saved) if colors.problem else colors.blob
    choices = palette_choices(shown, known, blob, level)
    key = current.scene_key if current is not None else None
    automatic = automatic_choice(
        shown, choices, level is not None and is_level_current(scene, key), known
    )
    names = {choice.name: choice for choice in choices}
    return PaletteOffer(choices, automatic, names.get(chosen, names[automatic]))


def first_placement(
    file: TilemapFile, known: Sources, current: LevelKey | None = None
) -> tuple[Scene | None, Shown | NotDrawn]:
    """The scene ``file`` is drawn on first and how, or why it is not drawn:
    the first of :func:`scenes` (the current level, ``current``, first where
    it loads the file) it is drawn on, else the first's reason."""
    found = scenes(file, known, current)
    if not found:
        return None, NotDrawn("the editor does not know which layer shows it")
    reasons = []
    for scene in found:
        shown = placement(file, scene, known)
        if isinstance(shown, Shown):
            return scene, shown
        reasons.append(shown)
    return found[0], reasons[0]


def dimensions(file: TilemapFile, known: Sources) -> tuple[int, int, bool]:
    """``file``'s cells wide and tall, and whether a loader or a layer says
    so; from its length alone (:func:`tilemaps.inferred_size`) otherwise."""
    fixed = file_size(file)
    if fixed is not None:
        return *fixed, True
    _, shown = first_placement(file, known)
    if isinstance(shown, Shown):
        return *shown.size, True
    return *inferred_size(file), False


def cell_text(file: TilemapFile, known: Sources) -> str:
    """The list's words for a file's cells and length."""
    wide, tall, said = dimensions(file, known)
    kind = "" if file.kind is Kind.SCREEN else ", Mode 7"
    if file.code is not None:
        kind = ", in code"
    guess = "" if said else " (inferred)"
    return f"{wide}×{tall}{guess}, {file.size:,} bytes{kind}"


def groups(files: Sequence[TilemapFile]) -> list[Group]:
    """The groups that hold one of ``files``, in :class:`Group`'s order: what
    the group picker offers after "All groups"."""
    held = {file.group for file in files}
    return [group for group in Group if group in held]


def screen_text(scene: Scene) -> str:
    """How the screen picker names ``scene``: its screen, capitalized."""
    return scene.screen[:1].upper() + scene.screen[1:]


def placement_text(shown: Shown) -> str:
    """The line under a drawing while the pointer is off it: the screen,
    the layer and mode, and the cells drawn."""
    wide, tall = shown.size
    return (
        f"{screen_text(shown.scene)}, BG{shown.layer} in mode {shown.mode}: "
        f"{wide}×{tall} cells of {shown.side}×{shown.side} pixels"
    )


def matches(
    file: TilemapFile,
    query: str,
    group: Group | None = None,
    status: Status | None = None,
) -> bool:
    """Whether ``file`` is in ``group`` (any, for ``None``) and its name,
    purpose and the word of its ``status`` where one is given (``deleted``)
    hold every word of ``query``, any case."""
    if group is not None and file.group is not group:
        return False
    said = "" if status is None else status.state.value
    return holds_words(f"{file.name} {file.purpose} {said}", query)


def status(source: Reads, file: TilemapFile) -> Status:
    """Whether the overlay holds ``file`` as ``source``, a workspace, reads
    it, a staged edit included, and how it stands against stock:
    :attr:`Status.changed` counts the cells that differ. A file Delete takes
    that reads as every byte 0 and differs from stock is deleted. A tilemap
    the project added is added, or unreadable without its raw form or of
    another length. A tilemap in code (:mod:`shiny_egg.code_tilemaps`) is
    stock or edited by its tile words in its document against the stock
    document's, or unreadable where its document cannot be read."""
    project = source.project
    if file.code is not None:
        return _code_status(source, file.code)
    if file.added:
        if not source.holds(file.relative):
            return Status(State.UNREADABLE, reason=missing(file.relative))
        size = len(source.read_file(file.relative))
        if size != file.size:
            return Status(State.UNREADABLE, reason=_length(file, size))
        return Status(State.ADDED)
    if source.pending(file.relative):
        have = source.read_file(file.relative)
        if have == project.stock(file.relative):
            return Status(State.STOCK)
    else:
        held = project.overlay / file.relative
        if not held.is_file():
            return Status(State.STOCK)
        have = held.read_bytes()
    if len(have) != file.size:
        return Status(State.UNREADABLE, reason=_length(file, len(have)))
    stock = project.stock(file.relative)
    width = file.cell_bytes
    changed = sum(
        have[at : at + width] != stock[at : at + width]
        for at in range(0, file.size, width)
    )
    if not changed:
        return Status(State.COPIED)
    if have.count(0) == len(have) and not_deletable(file) is None:
        return Status(State.DELETED, changed)
    return Status(State.EDITED, changed)


def _code_status(source: Reads, code: InCode) -> Status:
    label = code.entry.label
    try:
        have = by_label(code_tilemaps.read(code.declared, source))[label]
        shipped = by_label(code_tilemaps.stock(code.declared, source.project))[label]
        changed = code_tilemaps.changed(have, shipped)
    except CodeTilemapError as error:
        return Status(State.UNREADABLE, reason=str(error))
    return Status(State.EDITED, changed) if changed else Status(State.STOCK)


def _length(file: TilemapFile, size: int) -> str:
    """Why ``file``, held at ``size`` bytes, cannot be read."""
    return f"{file.relative.name} is {size:,} bytes; the game reads {file.size:,}"


def status_text(status: Status) -> str:
    """A tilemap's :class:`Status` as the list says it: cells, not tiles."""
    if status.state is State.EDITED:
        return f"edited ({status.changed} cell{'s' if status.changed != 1 else ''})"
    return str(status)


def copy_to_overlay(project: Project, files: Sequence[TilemapFile]) -> None:
    """Put each stock file of ``files`` in the overlay as its ``.bin``,
    unchanged, in one save: so it can be opened from the file explorer
    before it is edited. Refused, before anything is written, for a tilemap
    the project added, which has no stock file, and for a file the overlay
    already holds, and for a tilemap in code, which is no file."""
    for file in files:
        if file.added:
            raise no_stock(file.name, "copied to the overlay")
        if file.code is not None:
            raise GraphicsError(f"{file.name} cannot be copied: {IN_CODE}")
        if (project.overlay / file.relative).is_file():
            raise GraphicsError(
                f"{file.name}: {project.name}'s overlay already holds "
                f"{file.relative.as_posix()}"
            )
    project.save({file.relative: project.stock(file.relative) for file in files})


def revert(workspace: Workspace, files: Sequence[TilemapFile]) -> None:
    """Put the stock file back for each of ``files``, staged a file at a time
    (:meth:`Workspace.put`): the project's save takes the overlay's copy
    away. A tilemap in code has its stock tile words staged in its document
    (:func:`shiny_egg.code_tilemaps.revert`). Refused, before anything is
    staged, for a tilemap the project added, which has no stock file."""
    for file in files:
        if file.added:
            raise no_stock(file.name, "reverted")
    in_code: dict[Declared, list[str]] = {}
    for file in files:
        if file.code is not None:
            in_code.setdefault(file.code.declared, []).append(file.code.entry.label)
        else:
            workspace.put(file.relative, workspace.project.stock(file.relative))
    for declared, labels in in_code.items():
        code_tilemaps.revert(workspace, declared, labels)


def make_blank(workspace: Workspace, files: Sequence[TilemapFile]) -> None:
    """Delete each of ``files`` by making it blank: every byte 0, staged as
    Revert stages the stock file (:meth:`Workspace.put`), so the project's
    save writes it. Its row stays and the game loads it blank. Refused,
    before anything is staged, with Expandable graphics off
    (:func:`~shiny_egg.graphics.needs_expandable`), for a file
    :func:`not_deletable` refuses and for a tilemap the project added, which
    :func:`shiny_egg.tilemap_added.delete` takes away."""
    needs_expandable(workspace.project, deleting([file.name for file in files]))
    for file in files:
        if (reason := not_deletable(file)) is not None:
            raise GraphicsError(f"{file.name} cannot be deleted: {reason}")
        if file.added:
            raise no_stock(file.name, "made blank")
    for file in files:
        workspace.put(file.relative, bytes(file.size))


def stamps(project: Project, files: Sequence[TilemapFile]) -> dict[Path, Stamp]:
    """``(size, mtime_ns)`` of each of ``files`` the overlay holds, by
    absolute path: a window compares two sweeps to notice an edit made
    outside (:func:`~shiny_egg.project.overlay_stamps`). A tilemap in code
    is no file of its own and has none."""
    return overlay_stamps(
        project.overlay / file.relative for file in files if file.code is None
    )
