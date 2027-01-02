"""The graphics files as a project holds them: their pictures, what changed,
and the overlay's PNG of each written, imported, exported and taken away.

**The overlay's PNG is the project's truth for a file.** A file is held as an
indexed PNG at its own path with a ``.png`` suffix
(:mod:`shiny_egg.graphics_pictures`), which a person may edit in any image
editor; :func:`shiny_egg.build.merge` converts it back to the raw form the
compile step compresses. An overlay ``.bin`` of a file is still read, and
:func:`import_png` and :func:`copy_to_overlay` replace it with a PNG.

**A palette is never a fact about a file.** Every function that draws or
writes a picture is handed one; :func:`grey_ramp` always draws.

**A file reads as Save would leave it.** :func:`picture`, :func:`raw`,
:func:`changed_tiles`, :func:`status` and :func:`export_png` read through a
:class:`~shiny_egg.workspace.Reads` -- a workspace, its view, or
:func:`~shiny_egg.workspace.saved` for the disk alone -- so a picture the
editor window staged (:func:`stage_picture`) is the file's picture;
:class:`WithPictures` reads pictures not staged yet as if they were.
:func:`copy_to_overlay`, :func:`import_png`, :func:`make_blank` and
:func:`revert` write straight to the overlay through :meth:`Project.save`;
the caller first unstages the file's pending picture and raw form, which
they replace, and then calls
:meth:`shiny_egg.workspace.Workspace.inputs_changed`.

**A file is deleted by making it blank**, every pixel index 0
(:func:`make_blank`), with Expandable graphics on: its row stays, the
game loads it blank, and its compressed stream shrinks to a few bytes.
:func:`status` says ``deleted`` for a file
:func:`~shiny_egg.graphics_catalog.not_deletable` takes that reads blank
where its stock file is not.

**A file the project added has no stock file** (:mod:`shiny_egg.graphics_added`
has the operations that add and delete one): its overlay picture is the file.
:func:`status` says it is ``added`` and :func:`changed_tiles` finds nothing
changed; :func:`baseline`, :func:`copy_to_overlay` and :func:`revert`
refuse it by name; a flattened :func:`import_png` over it is matched against
its picture, else a blank one.

Qt-free; ``docs/editor/graphics.md`` is the design.
"""

from __future__ import annotations

import enum
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg.build import hold_priced
from shiny_egg.graphics_catalog import (
    ADDED_RECORDS,
    FOLDER,
    MODE7_FOLDER,
    GraphicsFile,
    added_records,
    by_relative,
    catalogue,
    not_deletable,
)
from shiny_egg.graphics_layouts import cells, grey_ramp
from shiny_egg.graphics_pictures import (
    checked_size,
    indices,
    palette_for,
    read_picture,
    write_picture,
)
from shiny_egg.graphics_png import (
    Color,
    GraphicsError,
    match_pixels,
    read_png,
    rgba_line,
)
from shiny_egg.project import (
    ASSETS_NAME,
    Project,
    Stamp,
    file_stamps,
    overlay_stamps,
)
from shiny_egg.raster import Raster
from shiny_egg.wording import quantity
from shiny_egg.workspace import Reads, Workspace, saved
from yi_tools.added_graphics import filed, in_file, part
from yi_tools.features import EXPANDABLE_GRAPHICS
from yi_tools.level_data import LEVEL_FOLDER
from yi_tools.level_layout import AfterGraphics
from yi_tools.packed import Compiled, Room, fill_end

__all__ = [
    "Color",
    "GraphicsError",
    "GraphicsFile",
    "State",
    "Status",
    "baseline",
    "catalogue",
    "changed_tiles",
    "copy_to_overlay",
    "export_png",
    "grey_ramp",
    "import_png",
    "in_data_file",
    "make_blank",
    "missing",
    "needs_expandable",
    "no_stock",
    "picture",
    "raster",
    "revert",
    "room",
    "room_stamps",
    "stage_picture",
    "stamps",
    "status",
]


def _error(file: GraphicsFile, error: Exception) -> GraphicsError:
    return GraphicsError(f"{file.name} ({file.path}): {error}")


def missing(relative: Path) -> str:
    """Why an added file the overlay holds no copy of at ``relative``, its
    picture or a tilemap's raw form, cannot be read."""
    return (
        f"the overlay holds no {relative.as_posix()}, which is the file: put "
        f"it back, or delete the file"
    )


def picture(reads: Reads, file: GraphicsFile) -> bytes:
    """``file``'s picture as ``reads`` has it: the overlay's PNG, else the
    overlay's raw form, else the stock file. :class:`GraphicsError` naming
    the file for a PNG that cannot be read as its picture, and for an added
    file the overlay holds neither of."""
    try:
        if reads.holds(file.picture_relative):
            return read_picture(file, reads.read_file(file.picture_relative))
        if file.added and not reads.holds(file.relative):
            raise GraphicsError(missing(file.picture_relative))
        return file.layout.decode(reads.read_file(file.relative))
    except (GraphicsError, ValueError) as error:
        raise _error(file, error) from None


def raw(reads: Reads, file: GraphicsFile) -> bytes:
    """``file``'s bytes as a build loads them, of ``reads``: the overlay's
    PNG converted, else the overlay's raw form, else the stock file."""
    if reads.holds(file.picture_relative) or file.added:
        return file.layout.encode(picture(reads, file), file.size)
    return reads.read_file(file.relative)


def raw_or_nothing(reads: Reads, file: GraphicsFile) -> bytes:
    """:func:`raw`; no bytes for a file it cannot read, which Project >
    Graphics says is unreadable: no character of it is matched or drawn."""
    try:
        return raw(reads, file)
    except GraphicsError:
        return b""


@dataclass(frozen=True)
class WithPictures:
    """``reads`` with each file of ``pictures`` read as that picture, as
    :func:`stage_picture` and Save would leave it, through :func:`raw`: its
    raw form encoded from the picture, and no overlay PNG. What draws the
    editor window's unsaved paint reads through it; like a workspace view,
    another thread may."""

    reads: Reads
    pictures: Mapping[GraphicsFile, bytes]

    @property
    def project(self) -> Project:
        return self.reads.project

    def _painted(self, relative: Path) -> GraphicsFile | None:
        return next(
            (
                file
                for file in self.pictures
                if relative in (file.relative, file.picture_relative)
            ),
            None,
        )

    def pending(self, relative: Path) -> bool:
        return self._painted(relative) is not None or self.reads.pending(relative)

    def holds(self, relative: Path) -> bool:
        file = self._painted(relative)
        if file is None:
            return self.reads.holds(relative)
        return relative == file.relative

    def read_file(self, relative: Path) -> bytes:
        file = self._painted(relative)
        if file is None:
            return self.reads.read_file(relative)
        if relative != file.relative:
            raise FileNotFoundError(relative)
        return file.layout.encode(self.pictures[file], file.size)


def no_stock(name: str, verb: str) -> GraphicsError:
    """Why the added file ``name`` cannot be ``verb``: it has no stock
    file."""
    return GraphicsError(
        f"{name} cannot be {verb}: this project added it, and the original "
        f"game has no stock file of it; Delete removes it"
    )


def needs_expandable(project: Project, doing: str) -> None:
    """Refuse with Expandable graphics off what needs it -- adding a file,
    deleting one -- as ``doing`` says it (``delete LZ16 $0F``), naming the
    feature and Project > Features."""
    if EXPANDABLE_GRAPHICS.id not in project.feature_state:
        raise GraphicsError(
            f"Turn on {EXPANDABLE_GRAPHICS.name} in Project > Features to {doing}"
        )


def deleting(names: Sequence[str]) -> str:
    """How :func:`needs_expandable` says a delete of the files ``names``:
    the one file by name, else how many."""
    named = names[0] if len(names) == 1 else f"{len(names)} files"
    return f"delete {named}"


def baseline(project: Project, file: GraphicsFile) -> bytes:
    """The stock file's picture, whatever the overlay holds. Refused for a
    file the project added, which has none."""
    if file.added:
        raise no_stock(file.name, "compared with stock")
    return file.layout.decode(project.stock(file.relative))


def blank(file: GraphicsFile) -> bytes:
    """A picture of ``file``'s size, every pixel index 0."""
    width, height = file.shape
    return bytes(width * height)


def changed_tiles(reads: Reads, file: GraphicsFile) -> set[int]:
    """The cells (:attr:`Layout.cell` blocks, in reading order) where the
    picture of ``file`` ``reads`` has differs from the stock one; none for
    a file the project added, which has no stock one."""
    held = picture(reads, file)
    if file.added:
        return set()
    return _differing(file, held, baseline(reads.project, file))


def _differing(file: GraphicsFile, held: bytes, stock: bytes) -> set[int]:
    """The cells where the pictures ``held`` and ``stock`` of ``file``
    differ."""
    pairs = zip(
        cells(file.layout, held, file.size),
        cells(file.layout, stock, file.size),
        strict=True,
    )
    return {index for index, (a, b) in enumerate(pairs) if a != b}


def is_blank(pixels: bytes) -> bool:
    """Whether every pixel of the picture ``pixels`` is index 0."""
    return pixels.count(0) == len(pixels)


def raster(file: GraphicsFile, pixels: bytes, palette: Sequence[Color]) -> Raster:
    """``pixels``, a picture of ``file``, drawn under ``palette``: index ``n``
    as ``palette[n]``, color 0 included, every pixel opaque."""
    width, height = file.shape
    entries = palette_for(file, palette)
    tables = [
        bytes(color[channel] for color in entries).ljust(256, b"\0")
        for channel in range(3)
    ]
    out = bytearray(width * height * 4)
    for channel, table in enumerate(tables):
        out[channel::4] = pixels.translate(table)
    out[3::4] = b"\xff" * (width * height)
    return Raster(width, height, out)


def export_png(reads: Reads, file: GraphicsFile, palette: Sequence[Color]) -> bytes:
    """The picture of ``file`` ``reads`` has, as an indexed PNG under
    ``palette``: what the overlay would hold, to be written anywhere."""
    return write_picture(file, picture(reads, file), palette)


def copy_to_overlay(
    project: Project, file: GraphicsFile, palette: Sequence[Color]
) -> Path:
    """Put ``file`` in the overlay as its PNG, under ``palette``, unchanged:
    so it can be opened from the file explorer before it is edited. Refused
    when the overlay already holds it, as a picture or a raw form, and for a
    file the project added, which has no stock picture. Hands back where it
    was written."""
    if file.added:
        raise no_stock(file.name, "copied to the overlay")
    for held in (file.picture_relative, file.relative):
        if (project.overlay / held).is_file():
            raise GraphicsError(
                f"{file.name}: {project.name}'s overlay already holds {held.as_posix()}"
            )
    project.save(
        {file.picture_relative: write_picture(file, baseline(project, file), palette)}
    )
    return project.overlay / file.picture_relative


def import_png(
    project: Project, file: GraphicsFile, data: bytes, palette: Sequence[Color]
) -> None:
    """Make the PNG ``data``, from anywhere, the overlay's picture of
    ``file``, and take away an overlay raw form of it.

    An indexed picture is read straight, an index past the layout's colors
    refused. One some editor flattened to grayscale, RGB or RGBA is read
    base-aware against the project's current picture under ``palette``
    (:func:`shiny_egg.graphics_png.match_pixels`), or against the stock one
    where the overlay's own picture is the flattened one being brought in;
    a changed opaque pixel never takes color 0 unless the file draws it
    (:attr:`~shiny_egg.graphics_catalog.GraphicsFile.color_0_drawn`).
    It must be the file's own size; one that records another layout is
    refused, one that records another file's name is not, since that is a
    thing to do on purpose. The picture written carries ``palette`` as its
    hint.
    """
    pixels = png_pixels(file, data, lambda: _base(project, file), palette)
    project.save(
        {
            file.picture_relative: write_picture(file, pixels, palette),
            file.relative: None,
        }
    )


def png_pixels(
    file: GraphicsFile,
    data: bytes,
    base: Callable[[], bytes],
    palette: Sequence[Color],
) -> bytes:
    """The PNG ``data`` as a picture of ``file``: an indexed one read
    straight, one flattened matched against ``base()`` under ``palette``
    (:func:`import_png`'s rules). :class:`GraphicsError` naming the file."""
    try:
        png = read_png(data)
        checked_size(file, png)
        if png.indexed:
            return indices(file, png)
        rows = [rgba_line(line, png.channels, png.width) for line in png.rows]
        return match_pixels(
            rows,
            base(),
            palette_for(file, palette),
            color_0_drawn=file.color_0_drawn,
        )
    except GraphicsError as error:
        raise _error(file, error) from None


def _base(project: Project, file: GraphicsFile) -> bytes:
    """The picture a flattened import is matched against: the project's,
    else stock's where the overlay's own PNG cannot be read as a picture --
    a person who saved it flattened in place has nothing else to import --
    or, for a file the project added, a blank one."""
    try:
        return picture(saved(project), file)
    except GraphicsError:
        return blank(file) if file.added else baseline(project, file)


def stage_picture(
    workspace: Workspace, file: GraphicsFile, pixels: bytes, palette: Sequence[Color]
) -> None:
    """Make ``file`` read as ``pixels`` in ``workspace``, the editor window's
    edit: the overlay's PNG under ``palette`` staged, and an overlay raw form
    on disk staged away. Pixels the saved project already reads as hold no
    change of either, so a file painted back to stock with nothing of it on
    disk is stock again, not copied."""
    project = workspace.project
    try:
        as_saved = picture(saved(project), file)
    except GraphicsError:
        as_saved = None
    if pixels == as_saved:
        workspace.unstage(file.picture_relative)
        workspace.unstage(file.relative)
        return
    workspace.stage(file.picture_relative, write_picture(file, pixels, palette))
    if (project.overlay / file.relative).is_file():
        workspace.stage(file.relative, None)
    else:
        workspace.unstage(file.relative)


def make_blank(
    project: Project,
    files: Sequence[GraphicsFile],
    palette: Callable[[GraphicsFile], Sequence[Color]],
) -> None:
    """Delete each of ``files`` by making it blank: the overlay's picture of
    it every pixel index 0, written under ``palette(file)``, and an overlay
    raw form of it taken away, all in one save. Its row stays and the game
    loads it blank; :func:`revert` puts the stock file back. Refused, before
    anything is written, with Expandable graphics off
    (:func:`needs_expandable`), for a file
    :func:`~shiny_egg.graphics_catalog.not_deletable` refuses and for one
    the project added, which Delete takes away instead
    (:func:`shiny_egg.graphics_added.delete`)."""
    needs_expandable(project, deleting([file.name for file in files]))
    for file in files:
        if file.added:
            raise no_stock(file.name, "made blank")
        if (reason := not_deletable(file)) is not None:
            raise GraphicsError(f"{file.name} cannot be deleted: {reason}")
    changes: dict[Path, bytes | None] = {}
    for file in files:
        changes[file.picture_relative] = write_picture(file, blank(file), palette(file))
        changes[file.relative] = None
    project.save(changes)


def revert(project: Project, file: GraphicsFile) -> None:
    """Put the stock file back: take the overlay's picture and raw form of
    ``file`` away. Refused for a file the project added, which has no stock
    file: :func:`delete` takes it away."""
    if file.added:
        raise no_stock(file.name, "reverted")
    project.save({file.picture_relative: None, file.relative: None})


def stamps(project: Project) -> dict[Path, Stamp]:
    """``(size, mtime_ns)`` of every picture and raw form of a cataloged
    file the overlay holds, by absolute path
    (:func:`~shiny_egg.project.overlay_stamps`): a window compares two sweeps
    to notice an edit made outside."""
    return overlay_stamps(project.overlay / path for path in by_relative(project))


def room_stamps(project: Project) -> dict[Path, Stamp]:
    """``(size, mtime_ns)`` of every file the overlay holds under
    ``assets/Graphics`` and ``assets/Tilemaps``, by absolute path: what
    :func:`room` prices, graphics and tilemaps alike. None held, nothing to
    price; two sweeps that differ, a measure to take again."""
    return file_stamps(
        project.overlay / ASSETS_NAME / folder for folder in (FOLDER, MODE7_FOLDER)
    )


def moved(now: Mapping[Path, Stamp], before: Mapping[Path, Stamp]) -> set[Path]:
    """The paths whose stamp differs between two sweeps: written, made or
    taken away."""
    return {
        path for path in now.keys() | before.keys() if now.get(path) != before.get(path)
    }


def changed_outside(changes: Sequence[tuple[str, str]]) -> str:
    """The line a window says a sweep in: each file's name and its status
    now."""
    said = "; ".join(f"{name}, now {status}" for name, status in changes)
    return f"Changed outside the editor: {said}."


class State(enum.Enum):
    STOCK = "stock"
    COPIED = "copied"
    EDITED = "edited"
    #: A file the project added: its picture is the file.
    ADDED = "added"
    #: A file made blank, whose stock file is not: deleted, its row kept.
    DELETED = "deleted"
    UNREADABLE = "unreadable"


@dataclass(frozen=True)
class Status:
    """What the project holds of a file, as a window says it."""

    state: State
    #: How many cells differ from stock, for an edited or deleted file.
    changed: int = 0
    #: Why the overlay's copy cannot be read, for an unreadable one.
    reason: str = ""

    def __str__(self) -> str:
        if self.state is State.COPIED:
            return "copied (same as stock)"
        if self.state is State.EDITED:
            return f"edited ({quantity(self.changed, 'tile')})"
        if self.state is State.UNREADABLE:
            return f"unreadable: {self.reason}"
        if self.state in (State.ADDED, State.DELETED):
            return self.state.value
        return "stock"


def status(reads: Reads, file: GraphicsFile) -> Status:
    """Whether the overlay holds ``file`` as ``reads`` has it, and how it
    stands against stock; a file the project added is added, or
    unreadable. A file Delete takes that reads blank, every pixel index 0,
    and differs from stock is deleted."""
    png = reads.holds(file.picture_relative)
    raw = reads.holds(file.relative)
    if not (png or raw):
        if file.added:
            return Status(State.UNREADABLE, reason=missing(file.picture_relative))
        return Status(State.STOCK)
    if png and raw:
        return Status(
            State.UNREADABLE,
            reason=f"the overlay holds both {file.picture_relative.name} and "
            f"{file.relative.name}; remove one",
        )
    size = len(reads.read_file(file.relative)) if raw else file.size
    if size != file.size:
        return Status(
            State.UNREADABLE,
            reason=f"{file.relative.name} is {size:,} bytes; the game reads "
            f"{file.size:,}",
        )
    try:
        held = picture(reads, file)
    except GraphicsError as error:
        return Status(State.UNREADABLE, reason=str(error).split(": ", 1)[1])
    if file.added:
        return Status(State.ADDED)
    changed = _differing(file, held, baseline(reads.project, file))
    if not changed:
        return Status(State.COPIED)
    if is_blank(held) and not_deletable(file) is None:
        return Status(State.DELETED, len(changed))
    return Status(State.EDITED, len(changed))


def room(project: Project) -> Room:
    """What the project's compressed graphics and tilemaps need as saved --
    a staged edit is not priced -- against the room the next build gives
    them: the build's own compile step over the merged tree, under the
    features the project asks for, into its build cache
    (:func:`shiny_egg.build.hold_priced`, which raises
    :class:`~shiny_egg.build.UnpricedUntilBuilt` on a cold cache while a
    build is owed). :attr:`Room.over` above zero is a build that will be
    refused."""
    with hold_priced(project, project.feature_state) as (_, compiled):
        return compiled.room


def in_data_file(project: Project) -> int | None:
    """The bytes the project's added files, as saved, take in its next
    build's MSU-1 data file, each its part
    (:func:`yi_tools.added_graphics.part`); ``None`` where that build keeps
    them in the run of streams instead, as :func:`room` counts them: without
    both Expandable graphics and MSU-1 data
    (:func:`yi_tools.added_graphics.in_file`)."""
    if not in_file(project.feature_state):
        return None
    text = project.read(ADDED_RECORDS).decode("utf-8")
    return sum(
        len(part(one, bytes(one.length)).data) for one in filed(added_records(text))
    )


def compiled_with(
    project: Project, features: Sequence[str], *, fill_cold: bool = False
) -> tuple[Compiled, int]:
    """The build's own compile step over ``project``'s merged tree as saved,
    with ``features`` on, into its build cache, and the bus address the fill
    after the streams ends at (:func:`yi_tools.packed.fill_end`): what the
    room the compressed graphics leave the level data is worked out from
    (:func:`after_graphics`). A cold cache is filled only with ``fill_cold``
    (:func:`shiny_egg.build.hold_priced`)."""
    with hold_priced(project, features, fill_cold=fill_cold) as (merged, compiled):
        return compiled, fill_end(merged.tree)


def after_graphics(project: Project, *, fill_cold: bool = False) -> AfterGraphics:
    """The room the project's compressed graphics and tilemaps, as saved,
    leave the level data in a build with Expandable levels and Expandable
    graphics (:class:`yi_tools.level_layout.AfterGraphics`), cold cache as
    :func:`compiled_with` has it. Kept while the features, the extraction and
    the overlay's files under ``assets/`` but the level files are as they
    were, as the level budget is read again on every save and a merge is
    felt."""
    key = (project.root, frozenset(project.feature_state), _asset_stamps(project))
    if key not in _AFTER:
        compiled, end = compiled_with(
            project, project.feature_state, fill_cold=fill_cold
        )
        _AFTER.clear()
        _AFTER[key] = AfterGraphics.of(compiled.room, end)
    return _AFTER[key]


_AFTER: dict[tuple, AfterGraphics] = {}


def _asset_stamps(project: Project) -> tuple:
    """When the project's assets were extracted, and the stamp of every file
    its overlay holds under ``assets/`` but the level files, and of its
    added graphics' records file."""
    root = project.overlay / ASSETS_NAME
    levels = root / LEVEL_FOLDER
    found = overlay_stamps([project.overlay / ADDED_RECORDS])
    for path, stamp in file_stamps([root]).items():
        if levels not in path.parents:
            found[path] = stamp
    return (project.extracted(), tuple(sorted(found.items())))
