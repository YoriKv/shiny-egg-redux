"""Edited graphics and tilemap files shown before a build puts them in the
ROM: the preview layer's second source of patches
(``docs/editor/preview.md``).

**The set is the next build's own answer, diffed against the built ROM.**
:func:`saved_assets` merges the project, prices its compressed files through
the build's own compile step under the project's features into the build's
own cache, and reads how the source lays the run of streams out
(:func:`yi_tools.packed.run_layout`) and where it ``incbin``\\ s each
uncompressed graphics and tilemap file. :meth:`Saved.patches` lays the
streams out and compares that run, its pointer tables (the added LZ2 files'
and the added tilemaps' too, where the built ROM has them) and each
uncompressed file with the built ROM's bytes. Each run of differing bytes is
one patch, so on a ROM just built from the project the set is empty by
construction.

**A file staged and not saved is shown too.** :meth:`Saved.patches` takes
the workspace's staged tilemaps and graphics pictures (:func:`staged_assets`),
each as its raw form: a compressed one is encoded by the compile step's own
rule (:meth:`yi_tools.packed.Packed.stream`) and takes its stream's place, an
uncompressed one its file's, so the set is what a build after Save writes.
Nothing staged is written to the merged tree or the build's cache. The saved
answer is kept between gathers (:class:`AssetGather`), so a stroke costs one
stream's encoding, the layout and the comparison; while the overlay's files
are those the ROM was built from, it is read from the ROM
(:func:`built_saved`), with no merge.

**An added file in the MSU-1 data file is patched there**: with Expandable
graphics and MSU-1 data on, its raw bytes, saved or staged, are compared with
its part of the data file the build wrote, at the offset the build recorded
(:func:`in_data_file`), and each run that differs is a patch of that file
(:data:`~shiny_egg.preview.DATA_FILE`). A part keeps its length: a file the
build did not lay out at its declared length waits on the build its
declaration owes.

**Refused when the build would refuse**: a picture that cannot be converted,
or streams past their room, raise :class:`AssetPreviewError` with the
build's own sentence. **Laid only over a ROM of the same added files**: each
added file lengthens the pointer tables in bank ``$06``, which the set
writes at the built ROM's labels, so while the project declares files the
built ROM does not hold, or no longer declares one it does
(:func:`added_refusal`), the set is refused before a staged file is read.
**Unknown until built** where pricing would fill a
cold compile cache while a build is owed
(:class:`~shiny_egg.build.UnpricedUntilBuilt`).

Qt-free.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Set
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass, field
from functools import cached_property
from itertools import pairwise
from pathlib import Path, PurePosixPath

from shiny_egg.build import (
    ASSET_FOLDERS,
    GRAPHICS_FOLDER,
    TILEMAPS_FOLDER,
    BuildError,
    UnpricedUntilBuilt,
    built_assets,
    built_data_file,
    converted,
    hold_priced,
    overlay_assets,
    tree_as_merged,
)
from shiny_egg.graphics_catalog import (
    ADDED_RECORDS,
    LZ2_TABLE,
    LZ16_TABLE,
    added_records,
    by_relative_in,
    catalogue,
)
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.preview import differing, to_data_file
from shiny_egg.project import ASSETS_NAME, TARGET, Project
from shiny_egg.tilemap_catalog import RAW
from shiny_egg.workspace import WorkspaceView
from yi_tools import asm_lex
from yi_tools.added_graphics import (
    KINDS,
    LZ2,
    ROW_BYTES,
    TILEMAP,
    AddedFile,
    AddedKind,
    filed,
    in_file,
    length_text,
    missing_text,
    part_name,
)
from yi_tools.assets import AssetError, read_state
from yi_tools.msu import FILE_ROW, STAMP_BYTES, msu_path
from yi_tools.packed import (
    FILL_END,
    POINTER_TABLES,
    RAW_SUFFIX,
    RUN_END,
    RUN_START,
    Compiled,
    Packed,
    Room,
    RunLayout,
    added,
    check_room,
    compiled_dir,
    expandable,
    run_free_bytes,
    run_layout,
)
from yi_tools.paths import GAME_FOLDER
from yi_tools.rom_map import labels_beside, labels_held_beside, rom_offset


class AssetPreviewError(ValueError):
    """The project's graphics or tilemaps cannot be shown: what the build
    would refuse them for."""


#: The folders whose ``incbin``\\ s place the uncompressed files, within the
#: game folder, each with whether it is the SuperFX pass's.
_PASSES = (("Banks", False), ("SuperFX/Banks", True))
#: The ``incbin`` of a graphics or tilemap file that may follow a label,
#: plainly or through the macro that names a file by release.
_INCBIN = re.compile(
    r'^\s*(?:incbin\s+"((?:Graphics|Tilemaps)/[^"]+)"'
    r"|%InsertVersionExclusiveFile\([^,]*,\s*incbin,\s*(Graphics/[^,]+),"
    r"\s*!ROMID(\.bin)\s*,)",
    re.IGNORECASE,
)

#: The title screen's tilemaps, which the source ``incbin``\\ s as they are.
UNCOMPRESSED_TILEMAPS = tuple(
    PurePosixPath(f"Tilemaps/{name}.bin") for name in sorted(RAW)
)

#: The kinds of added file whose rows are a table of their own, after the
#: LZ16 table's.
ADDED_TABLES = (LZ2, TILEMAP)

#: Files read at once from the merged tree and the build's cache.
READERS = 8

#: The pending changes to graphics and tilemap files, overlay-relative, in
#: path order: what a gather reads of the workspace beyond the disk.
Held = tuple[tuple[Path, bytes | None], ...]


def held_assets(changes: Mapping[Path, bytes | None]) -> Held:
    """The pending changes to graphics and tilemap files among ``changes``:
    cheap enough to compare at every change to the workspace."""
    return tuple(
        sorted(
            (
                item
                for item in changes.items()
                if any(item[0].is_relative_to(folder) for folder in ASSET_FOLDERS)
            ),
            key=lambda item: item[0],
        )
    )


def held_graphics(view: WorkspaceView) -> Held:
    """The pending changes to graphics files, pictures and raw forms, in
    ``view``: what a tilemap's drawing reads of the workspace beyond the disk
    and its tilemaps. A change under the tilemaps' folder is a graphics
    file's where the catalogue says so (a Mode 7 character set's)."""
    held = held_assets(view.changes)
    if any(relative.is_relative_to(TILEMAPS_FOLDER) for relative, _ in held):
        known = by_relative_in(view)
    else:
        known = {}
    return tuple(item for item in held if _graphics(item[0], known))


def _graphics(relative: Path, known: Mapping[Path, object]) -> bool:
    """Whether the overlay-relative ``relative`` is a graphics file's raw
    form or picture, ``known`` being :func:`by_relative_in`'s."""
    return relative.is_relative_to(GRAPHICS_FOLDER) or relative in known


def staged_assets(view: WorkspaceView) -> dict[PurePosixPath, bytes]:
    """Each graphics and tilemap file a change to is held in ``view``, by its
    raw form's path in the assets root, as Save would leave it raw: a
    tilemap's bytes, a graphics file's picture converted as the merge
    converts it. :class:`AssetPreviewError` with the build's sentence for a
    picture the build would refuse."""
    held = [relative for relative, _ in held_assets(view.changes)]
    if not held:
        return {}
    project = view.project
    known = by_relative_in(view)
    found = {
        _in_assets(relative): view.read_file(relative)
        for relative in held
        if not _graphics(relative, known)
    }
    pictures = [relative for relative in held if _graphics(relative, known)]
    for file in {known[relative] for relative in pictures}:
        if view.holds(file.picture_relative):
            try:
                raw = converted(project, file, view.read_file(file.picture_relative))
            except BuildError as error:
                raise AssetPreviewError(str(error)) from None
        else:
            raw = view.read_file(file.relative)
        found[PurePosixPath(file.path)] = raw
    return found


#: An added file and the kind it is of.
Added = tuple[AddedKind, int]


def built_added(rom: Path, image: bytes) -> frozenset[Added]:
    """The added files the ROM at ``rom`` holds, ``image`` its bytes: each
    whose stream's label its symbol file has, and each LZ16 or LZ2 file a
    build with MSU-1 data keeps in the data file, whose row is a file row
    (``docs/yi/added-graphics.md``)."""
    streams = {
        kind.label(number): (kind, number) for kind in KINDS for number in kind.numbers
    }
    names = labels_held_beside(rom, {*streams, *(kind.rows_table for kind in KINDS)})
    held = {streams[name] for name in names if name in streams}
    # A kind's rows end where the next kind's start.
    for kind, after in pairwise(KINDS):
        if kind.streamed or after.rows_table not in names:
            continue
        # The LZ16 rows continue the LZ16 table, whose first row is file $00's.
        first = 0 if kind.rows_table == kind.table else kind.first
        for number in kind.numbers:
            at = names[kind.rows_table] + (number - first) * ROW_BYTES
            if at >= names[after.rows_table]:
                break
            offset = rom_offset(at)
            if int.from_bytes(image[offset : offset + ROW_BYTES], "little") & FILE_ROW:
                held.add((kind, number))
    return frozenset(held)


def declared_added(read: Callable[[Path], bytes]) -> frozenset[Added]:
    """The added files the records file declares as ``read`` gives it."""
    try:
        files = added_records(read(ADDED_RECORDS).decode("utf-8"))
    except GraphicsError as error:
        raise AssetPreviewError(str(error)) from None
    return frozenset((one.kind, one.number) for one in files)


#: Said of added files the project declares and the built ROM does not
#: hold, and of those it holds and the project no longer declares.
UNBUILT_ADDED = "{names} {verb} not in the built ROM"
REMOVED_ADDED = "{names} {verb} removed since the build"


def added_refusal(declared: Set[Added], built: Set[Added]) -> str | None:
    """Why the asset set is not laid over a ROM holding the added files
    ``built`` while the project declares ``declared``, ``None`` while they
    are the same: a file more or less moves the rows of every table after
    its own in bank ``$06``."""
    unbuilt, removed = _named(declared - built), _named(built - declared)
    clauses = []
    if unbuilt:
        many = len(unbuilt) > 1
        clauses.append(
            UNBUILT_ADDED.format(names=", ".join(unbuilt), verb="are" if many else "is")
        )
        shown = "them" if many else "it"
    if removed:
        many = len(removed) > 1
        clauses.append(
            REMOVED_ADDED.format(
                names=", ".join(removed), verb="were" if many else "was"
            )
        )
        shown = "the change"
    if not clauses:
        return None
    return (
        f"{' and '.join(clauses)}, so the level shows {shown} once the project "
        "is saved and built"
    )


def _named(files: Iterable[Added]) -> list[str]:
    """``files``' names, in the order the records file holds them."""
    return [
        kind.file_name(number)
        for kind, number in sorted(files, key=lambda one: (KINDS.index(one[0]), one[1]))
    ]


def _in_assets(relative: Path) -> PurePosixPath:
    return PurePosixPath(relative.relative_to(ASSETS_NAME).as_posix())


@dataclass(frozen=True)
class Built:
    """The built ROM's bytes and the labels the run and its tables are at."""

    image: bytes
    names: dict[str, int]


@dataclass
class Saved:
    """The next build's answer for the project as saved, against one built
    ROM: what each gather of the same saved inputs shares."""

    project: Project
    #: The compile step's measure of the saved streams, not yet ruled on.
    priced: Compiled
    layout: RunLayout
    #: Whether an unedited file takes its smallest stream: Expandable graphics.
    smallest: bool
    #: The built ROM, read once a set is laid out (:meth:`built`).
    rom: Path
    #: Each compressed stream as the build writes it, by the path the source
    #: ``incbin``\\ s.
    streams: dict[PurePosixPath, bytes]
    #: The uncompressed files the saved project may hold otherwise than the
    #: ROM, by path in the assets root, with their bytes, and the label the
    #: source places each under; any other is as the ROM holds it.
    raws: dict[PurePosixPath, bytes]
    labelled: dict[PurePosixPath, tuple[str, bool]]
    #: The added files a build keeps in the MSU-1 data file, by raw path in
    #: the assets root (:func:`in_data_file`), and the saved raw bytes of
    #: those that may differ from it.
    in_data: dict[PurePosixPath, InFile] = field(default_factory=dict)
    file_raws: dict[PurePosixPath, bytes] = field(default_factory=dict)
    _built: Built | None = None
    _data_file: bytes | None = None
    #: Where each uncompressed file is in the ROM, as it is first needed.
    _placed: dict[PurePosixPath, int] = field(default_factory=dict)
    #: Each staged stream encoded, by its path and raw bytes.
    _encoded: dict[tuple[PurePosixPath, bytes], bytes] = field(default_factory=dict)

    def built(self) -> Built:
        """The built ROM as the set is compared with it, read once."""
        if self._built is None:
            image = self.rom.read_bytes()
            names = labels_beside(self.rom, {RUN_START, FILL_END, *POINTER_TABLES})
            for kind in ADDED_TABLES:
                if kind.rows_table in self.layout.tables:
                    # A ROM built before the first added file of the kind has
                    # no such table: its rows take a build
                    # (``docs/editor/preview.md``).
                    with suppress(KeyError):
                        names.update(labels_beside(self.rom, {kind.rows_table}))
            self._built = Built(image, names)
        return self._built

    @cached_property
    def packed(self) -> dict[PurePosixPath, Packed]:
        """Each compressed file, by its raw form's path in the assets
        root."""
        return {
            relative.with_suffix(RAW_SUFFIX): Packed.of(relative)
            for relative, _ in self.layout.streams
        }

    @cached_property
    def uncompressed(self) -> dict[PurePosixPath, dict[int, bytes]]:
        """The patches of each file of :attr:`raws`, as saved."""
        image = self.built().image
        return {
            path: differing(image, self._at(path), raw)
            for path, raw in self.raws.items()
        }

    def patches(self, staged: Mapping[PurePosixPath, bytes]) -> dict[int, bytes]:
        """The set with each raw file of ``staged`` (by its path in the
        assets root) read as given: what a build after Save writes."""
        streams = dict(self.streams)
        resized = {}
        for path, raw in staged.items():
            packed = self.packed.get(path)
            if packed is not None:
                streams[packed.relative] = self._encode(packed, raw)
                resized[packed.relative] = len(streams[packed.relative])
        try:
            check_room(self.priced.resized(resized))
        except AssetError as error:
            raise AssetPreviewError(str(error)) from None
        image, names = self.built().image, self.built().names
        run, tables = self.layout.lay_out(streams, names[RUN_START], names[FILL_END])
        patches = differing(image, rom_offset(names[RUN_START]), run)
        for table, data in tables.items():
            if table in names:
                patches.update(differing(image, rom_offset(names[table]), data))
        for path, found in self.uncompressed.items():
            if path not in staged:
                patches.update(found)
        for path, raw in staged.items():
            if path not in self.packed and path not in self.in_data:
                patches.update(differing(image, self._at(path), raw))
        for path, held in self.in_data.items():
            raw = staged.get(path, self.file_raws.get(path))
            if raw is not None and held.at is not None:
                patches.update(self._in_data_file(held, raw))
        return patches

    def _in_data_file(self, held: InFile, raw: bytes) -> dict[int, bytes]:
        """The data file's patches of an added file kept there whose raw
        bytes are ``raw``: refused as the build refuses another length."""
        one = held.file
        if len(raw) != one.length:
            path = self.project.assets / one.raw_relative
            raise AssetPreviewError(length_text(one, path, len(raw)))
        if self._data_file is None:
            self._data_file = msu_path(self.rom).read_bytes()
        return to_data_file(differing(self._data_file, held.at, raw))

    def _at(self, path: PurePosixPath) -> int:
        """Where the uncompressed file ``path`` is in the ROM."""
        if path not in self._placed:
            if path not in self.labelled:
                with tree_as_merged(self.project) as tree:
                    self.labelled.update(
                        incbin_labels(tree, {*UNCOMPRESSED_TILEMAPS, path})
                    )
            self._placed.update(_placed(self.labelled, self.rom))
        return self._placed[path]

    def _encode(self, packed: Packed, raw: bytes) -> bytes:
        key = (packed.relative, raw)
        stream = self._encoded.get(key)
        if stream is None:
            sizes = self.priced.sizes[packed.relative][1]
            # An added file has no shipped stream: it is always encoded.
            shipped = (
                (self.project.assets / packed.shipped_relative).read_bytes()
                if packed.format.keeps_shipped
                and packed.relative not in self.priced.added
                else None
            )
            stream = packed.stream(raw, shipped, sizes.sha1, self.smallest)
            self._encoded[key] = stream
        return stream


def saved_assets(project: Project, rom: Path) -> Saved:
    """The next build of ``project`` as saved, against the ROM at ``rom``,
    built with its two symbol files. :class:`AssetPreviewError` with the
    build's own sentence for what the build would refuse;
    :class:`~shiny_egg.build.UnpricedUntilBuilt` on a cold compile cache
    while a build is owed. The merged tree is held from the merge to the
    last file read (:func:`shiny_egg.build.hold_priced`)."""
    try:
        with hold_priced(project, project.feature_state) as (merged, priced):
            return _saved(project, rom, merged.tree, priced)
    except (BuildError, AssetError, GraphicsError) as error:
        raise AssetPreviewError(str(error)) from None


def built_saved(project: Project) -> Saved:
    """:func:`saved_assets` for a project whose overlay's graphics and
    tilemaps are those its ROM was built from (:func:`built_assets`), read
    from that ROM: each stream where its label is, up to the next, measured
    against the extraction's record, or an added file's
    (:attr:`yi_tools.added_graphics.AddedFile.sizes`), with no merge and no
    compile. As sound as the gather's gate that the ROM holds them."""
    rom = project.rom
    features = project.feature_state
    with tree_as_merged(project) as tree:
        layout = run_layout(tree, features)
        free = run_free_bytes(tree, project.assets, features)
        declared = {one.relative: one for one in added(tree, features)}
    image = rom.read_bytes()
    starts = [labels[0] for _, labels in layout.streams]
    names = labels_beside(rom, {RUN_START, FILL_END, RUN_END, *layout.tables, *starts})
    ends = [*starts[1:], RUN_END]
    streams = {
        relative: image[rom_offset(names[start]) : rom_offset(names[end])]
        for (relative, _), start, end in zip(layout.streams, starts, ends, strict=True)
    }
    expected = {
        **read_state(project.assets).compressed,
        **{relative: one.sizes for relative, one in declared.items()},
    }
    sizes = {
        relative: (len(data), expected[relative]) for relative, data in streams.items()
    }
    room = Room(
        used=sum(len(data) for data in streams.values()),
        shipped=sum(sized.shipped for _, sized in sizes.values()),
        free=free,
        expandable=expandable(features),
    )
    return Saved(
        project=project,
        priced=Compiled(
            rom.parent / compiled_dir(features), room, sizes=sizes, added=declared
        ),
        layout=layout,
        smallest=room.expandable,
        rom=rom,
        streams=streams,
        raws={},
        labelled={},
        in_data=in_data_file(project, declared.values()),
        _built=Built(image, names),
    )


def asset_patches(
    project: Project, rom: Path, staged: Mapping[PurePosixPath, bytes] | None = None
) -> dict[int, bytes]:
    """What the next build of ``project`` writes where its graphics and
    tilemaps are, where it differs from the ROM at ``rom``: the run of
    compressed streams and its pointer tables, and each uncompressed file,
    with the raw files of ``staged`` read as given. One patch per run of
    differing bytes."""
    return saved_assets(project, rom).patches(staged or {})


def _saved(project: Project, rom: Path, tree: Path, priced: Compiled) -> Saved:
    features = project.feature_state
    layout = run_layout(tree, features)
    streams = _spread(
        lambda relative: (priced.root / relative).read_bytes(),
        [relative for relative, _ in layout.streams],
    )
    paths = [
        *(
            file.path
            for file in catalogue(project)
            if file.table not in (LZ2_TABLE, LZ16_TABLE)
        ),
        *UNCOMPRESSED_TILEMAPS,
    ]
    labelled = incbin_labels(tree, paths)
    kept = in_data_file(project, added(tree, features))
    return Saved(
        project=project,
        priced=priced,
        layout=layout,
        smallest=expandable(features),
        rom=rom,
        streams=streams,
        raws=_spread(lambda path: (tree / ASSETS_NAME / path).read_bytes(), labelled),
        labelled=labelled,
        in_data=kept,
        file_raws=_spread(
            lambda path: _added_raw(tree, kept[path].file),
            [path for path, held in kept.items() if held.at is not None],
        ),
    )


def _added_raw(tree: Path, one: AddedFile) -> bytes:
    """``one``'s raw bytes in the merged ``tree``, refused as the build
    refuses a missing one."""
    path = tree / ASSETS_NAME / one.raw_relative
    try:
        return path.read_bytes()
    except FileNotFoundError:
        raise AssetPreviewError(missing_text(one, path)) from None


@dataclass(frozen=True)
class InFile:
    """An added file a build keeps in the MSU-1 data file, and where the
    build on disk put its raw bytes in it: ``None`` where that build did
    not lay it out at its declared length, so its edit waits on the build
    its declaration owes."""

    file: AddedFile
    at: int | None


def in_data_file(
    project: Project, files: Iterable[AddedFile]
) -> dict[PurePosixPath, InFile]:
    """Each of the added ``files`` a build of ``project`` keeps in the MSU-1
    data file, by raw path in the assets root: all but the tilemaps
    (:func:`yi_tools.added_graphics.filed`) with Expandable graphics and
    MSU-1 data on (:func:`yi_tools.added_graphics.in_file`), else none.
    Where each is comes from the parts its build recorded
    (:func:`~shiny_egg.build.built_data_file`): its part's offset, past the
    part's length word."""
    if not in_file(project.feature_state):
        return {}
    at: dict[str, tuple[int, int]] = {}
    offset = STAMP_BYTES
    for name, length in built_data_file(project) or ():
        at[name] = offset + 2, length - 2
        offset += length
    found = {}
    for one in filed(files):
        laid = at.get(part_name(one))
        kept = laid is not None and laid[1] == one.length
        found[one.raw_relative] = InFile(one, laid[0] if kept else None)
    return found


def _spread[K, V](read: Callable[[K], V], keys: Iterable[K]) -> dict[K, V]:
    """``read`` of each of ``keys``, :data:`READERS` at a time: a read of a
    mounted drive is bound by its round trip."""
    keys = list(keys)
    with ThreadPoolExecutor(READERS) as pool:
        return dict(zip(keys, pool.map(read, keys), strict=True))


def _placed(
    labelled: Mapping[PurePosixPath, tuple[str, bool]], rom: Path
) -> dict[PurePosixPath, int]:
    """Where in the ROM each file of ``labelled`` is: at its label, read
    from that pass's symbol file."""
    found: dict[PurePosixPath, int] = {}
    for superfx in (False, True):
        mine = {path: label for path, (label, fx) in labelled.items() if fx is superfx}
        if not mine:
            continue
        names = labels_beside(rom, mine.values(), superfx=superfx)
        for path, label in mine.items():
            found[path] = rom_offset(names[label])
    return found


def incbin_labels(
    src_dir: Path, paths: Iterable[PurePosixPath]
) -> dict[PurePosixPath, tuple[str, bool]]:
    """The label the source at ``src_dir`` ``incbin``\\ s each of ``paths``
    (assets-relative) under -- the last label before it, with only labels,
    comments and blank lines between -- and whether that is a label of the
    SuperFX pass. A path no ``incbin`` places raises :class:`ValueError`."""
    wanted = set(paths)
    found: dict[PurePosixPath, tuple[str, bool]] = {}
    for folder, superfx in _PASSES:
        for asm in sorted((src_dir / GAME_FOLDER / folder).glob("*.asm")):
            label = None
            for line in asm.read_text(encoding="utf-8", errors="replace").splitlines():
                code = asm_lex.code(line).strip()
                if not code:
                    continue
                if (named := asm_lex.split_label(code)[0]) is not None:
                    label = named
                    continue
                incbin = _INCBIN.match(code)
                if incbin and label is not None:
                    path = PurePosixPath(
                        incbin[1] or f"{incbin[2].strip()}{TARGET.romid}{incbin[3]}"
                    )
                    if path in wanted:
                        found[path] = (label, superfx)
                label = None
    missing = sorted(str(path) for path in wanted - found.keys())
    if missing:
        raise ValueError(f"no labeled incbin places {', '.join(missing)}")
    return found


class AssetGather:
    """One project's graphics and tilemap patch set, :attr:`patches`, kept
    between gathers.

    Gathered exactly when the overlay's graphics and tilemap files are not
    those the ROM on disk was built from (:func:`overlay_assets` against
    :func:`built_assets`), or a graphics or tilemap file is staged: otherwise the set is
    empty with no merge and no compile, so a file taken out after a build is
    gathered, in this session or the next. Laid only over a ROM holding
    exactly the added files the project declares, staged records file
    included (:func:`added_refusal`); the ROM's are read once per built ROM.
    The saved answer
    (:func:`saved_assets`) is made again only when those files, the features
    or the built ROM moved; the set, again only when that or the staged
    files did. A refusal is raised once and stands in :attr:`refused` until
    the inputs move; :class:`~shiny_egg.build.UnpricedUntilBuilt` is raised
    at every gather until a build fills the cache. Run on one thread at a
    time."""

    def __init__(self, project: Project) -> None:
        self._project = project
        #: The built ROM's size and time, and the added files it holds.
        self._built: tuple[tuple[int, int], frozenset[Added]] | None = None
        #: What the saved answer was last made of, and it, or what refused it.
        self._saved_key: tuple | None = None
        self._saved: Saved | AssetPreviewError | None = None
        #: What the set was last gathered of.
        self._key: tuple | None = None
        self.patches: dict[int, bytes] = {}
        #: What refused the set of the inputs last gathered; ``None`` while
        #: it was made.
        self.refused: AssetPreviewError | None = None

    def gather(self, view: WorkspaceView) -> dict[int, bytes]:
        """:attr:`patches` made against the project's built ROM, with the
        graphics and tilemaps ``view`` holds staged, and returned; empty with no built
        ROM. A set that cannot be gathered leaves it empty and raises
        :class:`AssetPreviewError`, once for each reading of the inputs."""
        project = self._project
        held = overlay_assets(project)
        pending = held_assets(view.changes)
        if not project.built or (not pending and held == built_assets(project)):
            self._key, self._saved_key, self._saved = None, None, None
            self.patches, self.refused = {}, None
            return self.patches
        rom = project.rom.stat()
        built_key = (rom.st_size, rom.st_mtime_ns)
        declared = declared_added(view.read_file)
        refusal = added_refusal(declared, self._built_added(built_key))
        if refusal is not None:
            # Before a staged file is read: one the change removes is gone.
            key = (built_key, declared, pending)
            if key != self._key:
                self._key, self.patches = key, {}
                self.refused = AssetPreviewError(refusal)
                raise self.refused
            return self.patches
        staged = staged_assets(view)
        saved_key = (tuple(sorted(held.items())), project.feature_state, built_key)
        key = (saved_key, tuple(sorted(staged.items())))
        if key == self._key:
            return self.patches
        self._key, self.patches, self.refused = key, {}, None
        if saved_key != self._saved_key:
            self._saved_key = saved_key
            try:
                self._saved = (
                    built_saved(project)
                    if held == built_assets(project)
                    else saved_assets(project, project.rom)
                )
            except AssetPreviewError as error:
                self._saved = error
            except UnpricedUntilBuilt:
                # No answer, so none is kept: asked again, it is made once a
                # build has filled the compile cache.
                self._key = self._saved_key = self._saved = None
                raise
        try:
            if isinstance(self._saved, AssetPreviewError):
                raise self._saved
            self.patches = self._saved.patches(staged)
        except AssetPreviewError as error:
            self.refused = error
            raise
        return self.patches

    def _built_added(self, built_key: tuple[int, int]) -> frozenset[Added]:
        """The added files the built ROM holds (:func:`built_added`), read
        again only when it moved."""
        if self._built is None or self._built[0] != built_key:
            rom = self._project.rom
            self._built = built_key, built_added(rom, rom.read_bytes())
        return self._built[1]
