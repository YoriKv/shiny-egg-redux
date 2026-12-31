"""Assembling a project: the disassembly with its overlay laid over the top.

**asar resolves an ``incsrc`` or ``incbin`` beside the file that names it, or
from its working directory, before it looks on the include path.** So an
overlay cannot shadow the disassembly by being put on the include path: the
checkout's own file would be found first. The build therefore **merges** one
tree -- the checkout's ``YI/`` and ``Global/``, the extracted assets, then the
overlay over all three -- and runs :func:`yi_tools.build.build_rom` on it. There
is one build path: a project with an empty overlay and no feature on
assembles exactly what ``uv run yi check`` does, to the same pinned bytes.

The merged tree lives in the project (``build-tree/``) and is **kept between
builds and reconciled**, and a merge that changes nothing touches nothing: a
checkout file is put in only when its size or modification time differs from
the source's and the overlay does not hold its path; an overlay file only when
the record of what it last wrote does not vouch for the tree's
(:data:`OVERLAID_RECORD`); a file no longer in
the source or the overlay is deleted, so taking a file back out of the overlay
puts the stock one back. Checkout files are hard-linked where the filesystem
allows; overlay files are always copied. **Every file is replaced whole**,
written beside its place and renamed over it
(:func:`~yi_tools.paths.replace_file`): a reader sees the old file or the new
one, and a rename over a link never writes into the checkout. ``yi extract``
replaces the checkout's assets the same way, so a re-extracted file is a new
file with a new stamp, and the next reconcile links it in. asar writes nothing
into the tree (:mod:`yi_tools.build` keeps its intermediates beside the ROM).

**A build holds the tree to the end of its assembly** (:func:`hold_tree`), and
so does each reader that merges and then reads it: a merge of a change made
meanwhile waits, so the tree assembled is the tree fingerprinted.

**A reader never fills a cold compile cache while a build is owed**
(:func:`hold_priced`). Pricing the compressed files on a cache no compile step
of their rule has written encodes every one of them, under the hold, where a
build started meanwhile would wait on it with no progress shown; the reader
raises :class:`UnpricedUntilBuilt` instead, and the build pays for the
compile, with its progress on screen. A warm cache is priced as ever: it
encodes only what changed.

**A build with nothing to do is skipped.** The reconcile already measures every
input, so the same measurements, digested, are the fingerprint written beside
the ROM; :func:`build` returns ``rebuilt=False`` when it matches. The features
the cartridge was built with are recorded beside it and asked about too: a
define moves bytes without moving a file. With MSU-1 data on, a ROM without
its data file beside it is a build owed, since it stops at boot.

**A graphics file's picture is converted on the way in.** The overlay holds an
edited graphics file as an indexed PNG beside where its raw form would be
(:mod:`shiny_egg.graphics_pictures`); :func:`_apply` writes the raw form that
picture is into the tree instead of the PNG, and the compile step compresses
it as it would an overlay ``.bin``. The fingerprint takes the PNG's stamp, and
the conversion is remembered by that stamp, so a picture that has not moved is
not decoded again.

**A project's enabled patches** (:mod:`shiny_egg.patches`) go to
:func:`~yi_tools.build.build_rom` in apply order, and are folded into both
digests by id and stamp: the preview layer shows nothing of a patch. The
state records each as applied, by id and the SHA-256 of its file, the sprite
patches by the ID they are for as well, and the bytes of the preview's tables
the patches wrote are recorded beside the ROM
(:func:`shiny_egg.preview.held_by_build`), which the preview leaves out.

**A project's custom sprites** (:mod:`shiny_egg.custom_sprites`) go to
:func:`~yi_tools.build.build_rom` as its sprites folder reads, and are folded
into both digests by file and SHA-256. Their rows are derived at the build,
so they are recorded as held too (:func:`held_rows`), and the state records
each file's SHA-256 and each sprite's base.

**A project's songs and sets** (:mod:`shiny_egg.project_audio`) go to
:func:`~yi_tools.build.build_rom` as its music folder, and the folder's files
are folded into both digests by name and stamp; an overlay sample whose size
is not its stock file's is refused by name before anything runs. What the
build made of each set is recorded in the state, under ``sets``
(:func:`_sets_built`) with the bytes of bank ``$50``'s tail they took of
those free (``music_rom``).

**A project's tracks** (:mod:`shiny_egg.project_tracks`) are songs of the
same folder whose source is a recording, built where a song set plays one.
Before the build runs, the decoder the caller hands :func:`build` writes
each track whose file beside the ROM was not made from its recording; called
without one, the build writes a recording that is a 44.1 kHz 16-bit stereo
WAV and refuses any other by name. The state records each track's number and
file size, and with MSU-1 music on a ROM whose recorded track file is missing
is a build owed: a level that plays it would play the chip's song, or none.

**What the preview layer shows, and a run holds, needs no build to be
seen.** Beside the fingerprint the build records a second digest, of the
inputs less what :mod:`shiny_egg.preview` and :mod:`shiny_egg.asset_preview`
show without a build -- the overlay's graphics and tilemap files, the values
of the preview's tables, and with Advanced level settings on the level
settings' records file (:mod:`shiny_egg.settings_preview`) -- and less the
contents of the overlay's level files, which every load and run is handed
(:func:`levels_since_build`); and the stamps of the graphics, tilemap and
level files. :func:`needs_build_to_show` compares the second digest: a level
shown or run asks it, where File > Build asks :func:`needs_build`.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from shiny_egg import (
    custom_sprites,
    project_audio,
    project_tracks,
    ring_checkpoints,
    yoshi_preview,
)
from shiny_egg import patches as project_patches
from shiny_egg.custom_tiles import RECORDS as TILE_RECORDS
from shiny_egg.graphics_catalog import (
    ADDED_RECORDS,
    GRAPHICS_KINDS,
    PICTURE_SUFFIX,
    GraphicsFile,
    added_file,
    added_records,
    by_relative,
    left_out,
    overlay_paths,
)
from shiny_egg.graphics_pictures import raw_from_picture
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.level_settings import RECORDS, LevelSettingsError, read_settings
from shiny_egg.levels import LEVEL_FOLDER, file_level, level_ids
from shiny_egg.preview import (
    EVERY_TABLE,
    constants,
    held_by_build,
    held_file,
    masked,
    tables,
    write_held,
)
from shiny_egg.project import (
    ASSETS_NAME,
    BUILD_STATE,
    OUTPUT_DIR,
    TARGET,
    Project,
    Stamp,
    data_dir,
    file_stamps,
    prune_empty,
)
from shiny_egg.workspace import saved
from yi_tools.advanced_level_settings import LevelSettings, SettingsError
from yi_tools.asar import AsarError
from yi_tools.assets import AssetError, read_state
from yi_tools.build import WORKERS as ASSEMBLERS
from yi_tools.build import build_rom
from yi_tools.build_outputs import symbol_files
from yi_tools.cartridge_ram import STOCK_RAM
from yi_tools.custom_songs import CustomSongError
from yi_tools.custom_sprites import (
    CustomSprite,
    CustomSpriteError,
    read_folder,
    written,
)
from yi_tools.features import (
    ADDITIONAL_LEVEL_IDS,
    ADVANCED_LEVEL_SETTINGS,
    CUSTOM_SPRITES,
    CUSTOM_TILES,
    MSU1,
    MSU1_MUSIC,
    REMOVE_UNUSED_ASSETS,
)
from yi_tools.msu import MsuError, MsuFile, msu_path
from yi_tools.packed import STORE_VARIABLE, Compiled, expandable, price, warm
from yi_tools.patches import PatchError
from yi_tools.paths import is_partial, replace_file
from yi_tools.progress import Meter
from yi_tools.rom_map import rom_offset, symbols_beside
from yi_tools.sprite_graphics_changer import ChangerError
from yi_tools.yoshi_modes import YoshiModesError

#: The merged tree, inside the project folder. Disposable.
TREE_DIR = "build-tree"

#: The folder in the application-data directory that every project's build
#: shares its compressed graphics through (:func:`share_compressed`).
COMPRESSED_DIR = "compressed-graphics"

#: About the seconds each stage of a build takes, for its progress: the
#: merge into a tree that is there and into none, each track decoded, the
#: assembly, and one that first compresses every graphics file for Expandable
#: graphics, and the work on the finished ROM.
MERGE_SECONDS, FIRST_MERGE_SECONDS = 0.3, 1.8
TRACK_SECONDS = 2.0
ASSEMBLY_SECONDS, FIRST_ASSEMBLY_SECONDS = 6.0, 20.0
FINISH_SECONDS = 0.5

#: How many files the reconcile stats and copies at once. Mirroring is bound
#: by per-file latency, not bandwidth -- most so across the WSL boundary.
WORKERS = 4

#: The overlay's graphics and tilemap folders, relative to the overlay:
#: what is in them the asset preview (:mod:`shiny_egg.asset_preview`) shows
#: without a build.
GRAPHICS_FOLDER = Path(ASSETS_NAME, "Graphics")
TILEMAPS_FOLDER = Path(ASSETS_NAME, "Tilemaps")
ASSET_FOLDERS = (GRAPHICS_FOLDER, TILEMAPS_FOLDER)


def _shown_asset(relative: Path) -> bool:
    """Whether ``relative``, overlay-relative, is in :data:`ASSET_FOLDERS`."""
    return any(relative.is_relative_to(folder) for folder in ASSET_FOLDERS)


def _level_file(relative: Path) -> bool:
    """Whether ``relative``, overlay-relative, is a level's object or sprite
    file."""
    return relative.parent == LEVEL_FOLDER and file_level(relative.name) is not None


class BuildError(Exception):
    """A project could not be assembled. :attr:`log_path` is the assembler's
    whole output, for a failure that came from running it."""

    def __init__(self, message: str, log_path: Path | None = None) -> None:
        super().__init__(message)
        self.log_path = log_path


class UnpricedUntilBuilt(Exception):
    """The project's compressed files are priced by its next build: the
    compile cache is cold and a build is owed (:func:`hold_priced`)."""

    def __init__(self, project: Project) -> None:
        super().__init__(
            f"the compressed graphics are measured by {project.name}'s next build"
        )


@dataclass(frozen=True)
class Merged:
    tree: Path
    #: A digest of every input's stamp: equal fingerprints build equal ROMs.
    fingerprint: str
    #: The same, less what the preview layer shows without a build: equal
    #: digests show equal levels, the preview's sets laid over the ROM.
    shown: str = ""
    #: The stamp of each file of the overlay's :data:`ASSET_FOLDERS`, by its
    #: path relative to the overlay as POSIX.
    assets: dict[str, Stamp] = field(default_factory=dict)
    #: The same of each level file of the overlay.
    levels: dict[str, Stamp] = field(default_factory=dict)
    #: The project's enabled patches, in apply order.
    patches: tuple[Path, ...] = ()
    #: The project's custom sprites, by ID, and each file's SHA-256 by its
    #: stem (:func:`shiny_egg.custom_sprites.digests`).
    sprites: tuple[CustomSprite, ...] = ()
    sprite_files: dict[str, str] = field(default_factory=dict)
    #: Each ID's enabled sprite patches
    #: (:func:`shiny_egg.custom_sprites.patch_digests`).
    sprite_patches: dict[str, list[list[str]]] = field(default_factory=dict)
    #: The music folder's files, by path in it, with their stamps
    #: (:func:`shiny_egg.project_audio.stamps`); empty without one.
    music: dict[str, Stamp] = field(default_factory=dict)


@dataclass(frozen=True)
class Build:
    rom: Path
    #: ``False`` when the ROM already on disk was built from these inputs.
    rebuilt: bool


def _state_file(project: Project) -> Path:
    return project.root / OUTPUT_DIR / BUILD_STATE


def _spread(work: Callable, over: Iterable) -> list:
    """``work`` over ``over``, :data:`WORKERS` at a time, results in order."""
    items = list(over)
    if len(items) < 2:
        return [work(item) for item in items]
    with ThreadPoolExecutor(min(WORKERS, len(items))) as pool:
        return list(pool.map(work, items))


def _stamps(root: Path) -> dict[Path, Stamp]:
    """Every file under ``root`` by relative path, with its stamp. A level of
    directories at a time, :data:`WORKERS` directories in flight."""
    found: dict[Path, Stamp] = {}

    def scan(directory: Path) -> tuple[list[Path], list[tuple[Path, Stamp]]]:
        directories: list[Path] = []
        files: list[tuple[Path, Stamp]] = []
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    directories.append(Path(entry.path))
                else:
                    stat = entry.stat()
                    files.append(
                        (
                            Path(entry.path).relative_to(root),
                            (stat.st_size, stat.st_mtime_ns),
                        )
                    )
        return directories, files

    pending = [root]
    while pending:
        level, pending = pending, []
        for directories, files in _spread(scan, level):
            pending += directories
            found.update(files)
    return found


def _link_or_copy(source: Path, destination: Path) -> None:
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)


def _source_stamps(root: Path) -> dict[Path, Stamp]:
    """:func:`_stamps` of a checkout root, less a partial file a killed
    ``yi extract`` left (:func:`~yi_tools.paths.is_partial`): it is never
    linked into the tree nor fingerprinted, and the next extract deletes it."""
    return {
        path: stamp for path, stamp in _stamps(root).items() if not is_partial(path)
    }


def _reconcile(
    source: Path, destination: Path, overlaid: frozenset[Path]
) -> dict[Path, Stamp]:
    """Bring ``destination`` into line with ``source``, moving as little as
    possible, and hand back the source's stamps. The paths of ``overlaid``
    are the overlay's (:func:`_apply`): they are left as they are, so a merge
    never puts the stock file back over a file the overlay still holds."""
    if not source.is_dir():
        raise BuildError(f"{source} is missing")
    destination.mkdir(parents=True, exist_ok=True)
    have = _stamps(destination)
    want = _source_stamps(source)
    stale = [
        path
        for path, stamp in want.items()
        if path not in overlaid and have.get(path) != stamp
    ]
    for parent in {(destination / path).parent for path in stale}:
        parent.mkdir(parents=True, exist_ok=True)

    def copy(relative: Path) -> None:
        replace_file(destination / relative, partial(_link_or_copy, source / relative))

    _spread(copy, stale)
    for relative in have.keys() - want.keys() - overlaid:
        gone = destination / relative
        gone.unlink()
        prune_empty(gone, destination)
    return want


def _overlay(project: Project) -> dict[Path, GraphicsFile | None]:
    """Each file of the overlay, by its path, with the graphics file it is
    the picture of, or ``None`` for one copied as it is.

    A file :meth:`Project.outside` names is refused by name: it would land
    in the tree, be read by nothing, and the build would succeed having
    assembled stock. So is an edit of a file the project's features leave out
    (:func:`shiny_egg.graphics_catalog.left_out`), which the build would not
    read either. So is a file the project added that the overlay holds
    neither a picture nor a raw form of, by its picture's path, before the
    compile step would name the merged tree's raw path.
    """
    changed = project.changed
    stray = sorted(str(path) for path in project.outside(changed))
    if stray:
        raise BuildError(
            f"{project.name}'s overlay folder holds files outside "
            f"{', '.join(f'{name}/' for name in project.roots)}: {', '.join(stray)}"
        )
    held = set(changed)
    gone = [
        one.name
        for one in left_out(project)
        if any(path in held for path in overlay_paths(one))
    ]
    if gone:
        raise BuildError(
            f"{project.name}'s overlay folder holds edits of {', '.join(gone)}, "
            f"which {REMOVE_UNUSED_ASSETS.name} leaves out: switch it off, or "
            f"remove those files from the overlay folder"
        )
    if ADDED_RECORDS in held:
        _check_added(project, held)
    pictures = _pictures(project, changed)
    return {relative: pictures.get(relative) for relative in changed}


def _check_added_levels(project: Project) -> None:
    """Refuse, by what leads there, a build without Additional level IDs of
    a project that leads to a level only that feature adds
    (:func:`shiny_egg.added_levels.leads`): the game would send the player
    into a level the cartridge does not have. Read before the build
    forgets the ROM whose property table the exits are read with."""
    if ADDITIONAL_LEVEL_IDS.on(project.feature_state):
        return
    # Here: the world map it reads imports the graphics, which import this.
    from shiny_egg import added_levels

    if found := added_levels.leads(project, {}):
        raise BuildError(
            f"{project.name}: {' '.join(found)} Switch it on in Project > Features."
        )


def _check_added(project: Project, held: set[Path]) -> None:
    """Refuse, by name, the overlay's records of added files where it cannot
    be read or declares a graphics file the overlay holds no picture or raw
    form of, or a tilemap it holds no raw form of."""
    text = (project.overlay / ADDED_RECORDS).read_text(encoding="utf-8")
    try:
        declared = added_records(text)
    except GraphicsError as error:
        raise BuildError(f"{project.name}'s {error}") from None
    pictures = [added_file(one) for one in declared if one.kind in GRAPHICS_KINDS]
    missing = [
        f"{one.name} ({one.picture_relative.as_posix()})"
        for one in pictures
        if one.picture_relative not in held and one.relative not in held
    ]
    if missing:
        raise BuildError(
            f"{project.name} has no picture for the added graphics "
            f"{', '.join(missing)}: put the picture back, or delete the file in "
            f"Project > Graphics"
        )
    tilemaps = [
        f"{one.name} ({relative.as_posix()})"
        for one in declared
        if one.kind not in GRAPHICS_KINDS
        and (relative := Path(ASSETS_NAME, *one.raw_relative.parts)) not in held
    ]
    if tilemaps:
        raise BuildError(
            f"{project.name} has no file for the added tilemap "
            f"{', '.join(tilemaps)}: put the file back, or delete it in "
            f"Project > Tilemaps"
        )


#: The record, at the merged tree's root, of what each overlay file last put
#: in the tree: by tree path, the overlay file's stamp, the form it was put in
#: and the stamp the tree's file had once written. The tree's own stamp
#: cannot be made the overlay file's: a mounted Windows drive keeps a set
#: modification time to the second.
OVERLAID_RECORD = ".overlaid.json"


def _apply(
    project: Project, tree: Path, overlay: dict[Path, GraphicsFile | None]
) -> dict[Path, Stamp]:
    """Lay ``overlay``, :func:`_overlay`'s, over the merged tree and hand back
    the stamps of its files.

    A file is written only when :data:`OVERLAID_RECORD` does not say the
    tree's file is the one it makes: the overlay file's stamp and form, and
    the tree file's stamp, all as recorded. Written through
    :func:`~yi_tools.paths.replace_file`.
    """
    record_path = tree / OVERLAID_RECORD
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        record = {}
    kept: dict[str, list] = {}
    applied: dict[Path, Stamp] = {}
    for relative, file in overlay.items():
        source = project.overlay / relative
        stat = source.stat()
        stamp = (stat.st_size, stat.st_mtime_ns)
        applied[relative] = stamp
        target = file.relative if file else relative
        destination = tree / target
        form = "copy" if file is None else f"{file.layout.name}:{file.size}"
        key = target.as_posix()
        try:
            there = destination.stat()
        except FileNotFoundError:
            destination.parent.mkdir(parents=True, exist_ok=True)
        else:
            if record.get(key) == [*stamp, form, there.st_size, there.st_mtime_ns]:
                kept[key] = record[key]
                continue
        if file is None:
            replace_file(destination, partial(shutil.copy2, source))
        else:
            raw = _converted(project, source, stamp, file)
            replace_file(destination, partial(Path.write_bytes, data=raw))
        there = destination.stat()
        kept[key] = [*stamp, form, there.st_size, there.st_mtime_ns]
    if kept != record:
        text = json.dumps(kept, indent=1, sort_keys=True)
        replace_file(record_path, partial(Path.write_text, data=text, encoding="utf-8"))
    return applied


def _pictures(project: Project, changed: list[Path]) -> dict[Path, GraphicsFile]:
    """The overlay's pictures of graphics files, by path, each refused by
    name when it is no graphics file's or the overlay holds the file's raw
    form too."""
    held = [
        relative
        for relative in changed
        if relative.parts[0] == ASSETS_NAME
        and relative.suffix.lower() == PICTURE_SUFFIX
    ]
    if not held:
        return {}
    try:
        known = by_relative(project)
    except GraphicsError as error:
        raise BuildError(
            f"{project.name}'s graphics cannot be listed: {error}"
        ) from None
    found = {}
    every = set(changed)
    for relative in held:
        file = known.get(relative)
        if file is None or file.picture_relative != relative:
            raise BuildError(
                f"{project.name}'s overlay folder holds {relative.as_posix()}, "
                f"which is not the picture of any graphics file: a picture goes "
                f"at its file's own path under {ASSETS_NAME}/, with "
                f"{PICTURE_SUFFIX} in place of .bin"
            )
        if file.relative in every:
            raise BuildError(
                f"{project.name}'s overlay folder holds both "
                f"{relative.as_posix()} and {file.relative.as_posix()}: remove one"
            )
        found[relative] = file
    return found


#: The raw form of each overlay picture converted, by the picture's path and
#: stamp and the form it was converted to: a picture whose stamp has not moved
#: is not decoded again. Process-lifetime; one entry a picture.
_CONVERTED: dict[Path, tuple[tuple[Stamp, str, int], bytes]] = {}


def _converted(
    project: Project, source: Path, stamp: Stamp, file: GraphicsFile
) -> bytes:
    key = (stamp, file.layout.name, file.size)
    held = _CONVERTED.get(source)
    if held is not None and held[0] == key:
        return held[1]
    raw = converted(project, file, source.read_bytes())
    _CONVERTED[source] = (key, raw)
    return raw


def converted(project: Project, file: GraphicsFile, data: bytes) -> bytes:
    """``file``'s raw form from its picture ``data``, or :class:`BuildError`
    with the sentence a build refuses it with: for the merge, and for a
    picture staged and not saved."""
    try:
        return raw_from_picture(file, data)
    except GraphicsError as error:
        raise BuildError(
            f"{project.name}'s {file.picture_relative.as_posix()} ({file.name}) "
            f"cannot be built: {error}"
        ) from None


def _fingerprint(
    stamps: dict[str, dict[Path, Stamp]], overlaid: dict[Path, Stamp]
) -> str:
    """A digest of every input's stamp.

    Stamps rather than contents, the reconcile's own trade: hashing every input
    to decide whether to assemble costs much of what assembling does.
    """
    digest = hashlib.sha256()
    for name, found in sorted(stamps.items()):
        for relative, (size, mtime) in sorted(found.items()):
            digest.update(f"{name}/{relative.as_posix()}:{size}:{mtime}\n".encode())
    for relative, (size, mtime) in sorted(overlaid.items()):
        digest.update(f"overlay/{relative.as_posix()}:{size}:{mtime}\n".encode())
    return digest.hexdigest()


def roots_digest(roots: dict[str, Path]) -> str:
    """:func:`_fingerprint` of ``roots``, by the name each is filed under,
    with no overlay: what another build of the same trees compares."""
    return _fingerprint(
        {name: _source_stamps(root) for name, root in roots.items()}, {}
    )


def _shown(
    stamps: dict[str, dict[Path, Stamp]],
    overlaid: dict[Path, Stamp],
    tree: Path,
    records_shown: frozenset[Path],
) -> str:
    """:func:`_fingerprint` less what the preview layer shows without a build:
    the overlay's :data:`ASSET_FOLDERS` are left out, the records files of
    ``records_shown`` too (:func:`_records_shown`), and each file of the
    preview's tables and of Yoshi's settings among the inputs is digested by
    its text with the values masked (:func:`shiny_egg.preview.masked`,
    :func:`shiny_egg.yoshi_preview.masked`) in place of its stamps. The
    overlay's level files are left out too, a run holding the levels saved
    since the build (:func:`levels_since_build`), but for the path of each
    the extracted levels lack: a level added or taken out needs a build.
    The extracted level files keep their stamps."""
    previewed_files = {table.path for table in EVERY_TABLE} | {*yoshi_preview.FILES}
    previewed = previewed_files | records_shown
    kept = {
        name: {
            relative: stamp
            for relative, stamp in found.items()
            if Path(name, relative) not in previewed
        }
        for name, found in stamps.items()
    }
    shown = {
        relative: stamp
        for relative, stamp in overlaid.items()
        if relative not in previewed
        and not _shown_asset(relative)
        and not _level_file(relative)
    }
    # Each input's stamp by its path in the tree, the overlay's winning.
    stock = {
        Path(name, relative): stamp
        for name, found in stamps.items()
        for relative, stamp in found.items()
    }
    measured = stock | overlaid
    digest = hashlib.sha256(_fingerprint(kept, shown).encode())
    for path in sorted(
        relative
        for relative in overlaid
        if _level_file(relative) and relative not in stock
    ):
        digest.update(f"level/{path.as_posix()}\n".encode())
    for path in sorted(previewed_files & measured.keys()):
        read = [path, *sorted(constants(path))]
        found = _masked_digest(tree, path, tuple(measured[one] for one in read))
        digest.update(f"{path.as_posix()}:{found}\n".encode())
    return digest.hexdigest()


#: The masked digest of each table file of a merged tree, by its path and
#: the stamps of the inputs it and its constants files came from: parsing a
#: file's runs costs up to tens of milliseconds, and the stamps are already
#: measured.
_MASKED: dict[Path, tuple[tuple[Stamp, ...], str]] = {}


def _masked_digest(tree: Path, relative: Path, stamps: tuple[Stamp, ...]) -> str:
    path = tree / relative
    held = _MASKED.get(path)
    if held is not None and held[0] == stamps:
        return held[1]
    mask = yoshi_preview.masked if relative in yoshi_preview.FILES else masked
    text = mask(lambda one: (tree / one).read_bytes(), relative)
    found = hashlib.sha256(text.encode()).hexdigest()
    _MASKED[path] = (stamps, found)
    return found


def _assets(overlaid: dict[Path, Stamp]) -> dict[str, Stamp]:
    """The stamps of the overlay's :data:`ASSET_FOLDERS`, among
    ``overlaid``."""
    return {
        relative.as_posix(): stamp
        for relative, stamp in overlaid.items()
        if _shown_asset(relative)
    }


def _levels(overlaid: dict[Path, Stamp]) -> dict[str, Stamp]:
    """The stamps of the overlay's level files, among ``overlaid``."""
    return {
        relative.as_posix(): stamp
        for relative, stamp in overlaid.items()
        if _level_file(relative)
    }


def overlay_levels(project: Project) -> dict[str, Stamp]:
    """The stamp of each level file of ``project``'s overlay, keyed as the
    build state records them (:func:`built_levels`): a ``stat`` apiece, no
    merge."""
    found = file_stamps([project.overlay / LEVEL_FOLDER])
    return {
        path.relative_to(project.overlay).as_posix(): stamp
        for path, stamp in found.items()
        if _level_file(path.relative_to(project.overlay))
    }


def overlay_assets(project: Project) -> dict[str, Stamp]:
    """The stamp of each file of ``project``'s overlay :data:`ASSET_FOLDERS`,
    keyed as the build state records them (:func:`built_assets`): a
    ``stat`` apiece, no merge."""
    found = file_stamps(project.overlay / folder for folder in ASSET_FOLDERS)
    return {
        path.relative_to(project.overlay).as_posix(): stamp
        for path, stamp in found.items()
    }


#: Held while a merged tree is written, and while one is read as merged: a
#: build, a level load's check, the memory map's and the Features dialog's
#: measuring, the graphics room and the asset gather each merge on
#: threads of their own, and a merge that ran while another read the tree
#: would change what it reads. Reentrant, so a holder may merge again.
#: Taken before ``yi_tools.packed``'s pricing lock, never after it.
_TREE = threading.RLock()


@contextmanager
def hold_tree(
    project: Project, on_progress: Callable[[str], None] | None = None
) -> Iterator[Merged]:
    """:func:`merge` ``project``, and hold its tree as merged until the block
    ends: any other merge waits. For a reader of the tree, and the build."""
    with _TREE:
        yield merge(project, on_progress)


@contextmanager
def hold_priced(
    project: Project, features: Sequence[str], *, fill_cold: bool = False
) -> Iterator[tuple[Merged, Compiled]]:
    """:func:`hold_tree`, and the build's own compile step over the merged
    tree with ``features`` on, into the project's build cache
    (:func:`yi_tools.packed.price`), the tree held until the block ends.

    A cold cache (:func:`yi_tools.packed.warm`) while a build is owed raises
    :class:`UnpricedUntilBuilt` after the merge, compiling nothing, unless
    ``fill_cold``: for a reader the person waits on with its progress shown.
    A cold cache with no build owed is filled, as no build would fill it."""
    output = project.rom.parent
    with hold_tree(project) as merged:
        tree = merged.tree
        if not (fill_cold or warm(output, features) or _built_from(project, merged)):
            raise UnpricedUntilBuilt(project)
        yield merged, price(tree, tree / ASSETS_NAME, output, features)


@contextmanager
def tree_as_merged(project: Project) -> Iterator[Path]:
    """``project``'s merged tree as the last merge left it, held until the
    block ends, with no merge: for a reader of what the ROM on disk was
    built from while nothing it reads has moved since."""
    with _TREE:
        yield project.root / TREE_DIR


def merge(project: Project, on_progress: Callable[[str], None] | None = None) -> Merged:
    """Bring ``project``'s merged tree up to date and fingerprint its inputs.
    One merge runs at a time. A merge that changes nothing writes nothing in
    the tree; one that does replaces each file whole
    (:func:`~yi_tools.paths.replace_file`)."""
    if on_progress:
        on_progress("Gathering the project's files")
    tree = project.root / TREE_DIR
    with _TREE:
        overlay = _overlay(project)
        # Each tree path the overlay writes, by the root it lies in.
        written: dict[str, set[Path]] = {}
        for relative, file in overlay.items():
            path = file.relative if file else relative
            written.setdefault(path.parts[0], set()).add(Path(*path.parts[1:]))
        stamps = {
            name: _reconcile(root, tree / name, frozenset(written.get(name, ())))
            for name, root in project.roots.items()
        }
        overlaid = _apply(project, tree, overlay)
        shown = _shown(stamps, overlaid, tree, _records_shown(project))
        chosen = project_patches.enabled(project)
        sprites = _custom_sprites(project)
        files = custom_sprites.digests(project)
        music = project_audio.stamps(project)
    return Merged(
        tree=tree,
        fingerprint=_with_music(
            _with_sprites(_with_patches(_fingerprint(stamps, overlaid), chosen), files),
            music,
        ),
        shown=_with_music(_with_sprites(_with_patches(shown, chosen), files), music),
        assets=_assets(overlaid),
        levels=_levels(overlaid),
        patches=tuple(patch.path for patch in chosen),
        sprites=sprites,
        sprite_files=files,
        sprite_patches=custom_sprites.patch_digests(chosen),
        music=music,
    )


def _records_shown(project: Project) -> frozenset[Path]:
    """The records files the preview layer shows while the project has their
    feature: the level settings' (:mod:`shiny_egg.settings_preview`) and the
    custom tiles' (:mod:`shiny_egg.custom_tiles_preview`). The built ROM
    holds the feature while it is the project's: a build is owed for as
    long as the two differ (:func:`_current`)."""
    held = project.feature_state
    return frozenset(
        path
        for feature, path in (
            (ADVANCED_LEVEL_SETTINGS, RECORDS),
            (CUSTOM_TILES, TILE_RECORDS),
        )
        if feature.id in held
    )


def _with_patches(digest: str, chosen: tuple[project_patches.ProjectPatch, ...]) -> str:
    """``digest`` with the enabled patches folded in, in order, by id and
    stamp: a patch is assembled into the cartridge, so the preview layer
    shows none of it."""
    folded = hashlib.sha256(digest.encode())
    for patch in chosen:
        stat = patch.path.stat()
        folded.update(f"patch/{patch.id}:{stat.st_size}:{stat.st_mtime_ns}\n".encode())
    return folded.hexdigest()


def _custom_sprites(project: Project) -> tuple[CustomSprite, ...]:
    try:
        return read_folder(project.sprites_dir)
    except (CustomSpriteError, UnicodeDecodeError) as error:
        raise BuildError(
            f"{project.name}'s custom sprites cannot be read: {error}"
        ) from None


def _with_sprites(digest: str, files: dict[str, str]) -> str:
    """``digest`` with the custom sprites' files folded in by name and
    SHA-256: a sprite's rows are derived at the build, so the preview layer
    shows none of them. A project with none keeps its digest."""
    if not files:
        return digest
    folded = hashlib.sha256(digest.encode())
    for stem, sha in sorted(files.items()):
        folded.update(f"sprite/{stem}:{sha}\n".encode())
    return folded.hexdigest()


def _with_music(digest: str, music: dict[str, Stamp]) -> str:
    """``digest`` with the music folder's files folded in by name and
    stamp: a song is compiled by the build, so the preview layer shows none
    of it. A project with none keeps its digest."""
    if not music:
        return digest
    return hashlib.sha256((digest + project_audio.digest(music)).encode()).hexdigest()


def held_rows(
    rom: Path, sprites: Sequence[CustomSprite], feature_on: bool
) -> dict[int, int]:
    """The bytes of the rows ``sprites`` wrote in the ROM at ``rom``, the
    stand-ins of stock sprites' patches among them
    (:attr:`yi_tools.build.BuildResult.rows`), and, with Custom
    sprites on (``feature_on``), the command sprites' block, offset to length:
    the build derives them, so the preview never lays a table file's row over
    one."""
    if not sprites and not feature_on:
        return {}
    resolve = symbols_beside(rom).resolve
    return {
        rom_offset(addr): 1
        for addrs in written(sprites, resolve, feature_on).values()
        for addr in addrs
    }


def _level_settings(project: Project) -> tuple[LevelSettings, ...]:
    """With Advanced level settings on, the records file's settings with
    every middle ring's checkpoint, stored or its default
    (:func:`shiny_egg.ring_checkpoints.built_settings`), from the files the
    tree was merged from; without it, none, and the source's file is read.
    A file that cannot be read, or rings the cartridge cannot tell apart,
    are refused by name."""
    if ADVANCED_LEVEL_SETTINGS.id not in project.feature_state:
        return ()
    try:
        settings = read_settings(saved(project))
    except LevelSettingsError as error:
        raise SettingsError(str(error)) from None
    return ring_checkpoints.built_settings(project.read, level_ids(project), settings)


def _sets_built(placed: Sequence, in_file: bool) -> dict[str, dict]:
    """Each song set a build placed (:class:`yi_tools.audio_songs.Placed`), by
    id, as the build state records it, the stream's bytes in the MSU-1 data
    file when ``in_file``, else in the cartridge."""
    return {
        one.group.id: {
            "settings": list(one.group.settings),
            "set": one.group.set,
            "template": one.group.template,
            "row": one.row,
            "block": one.block,
            "report": list(one.report),
            # Without the echo buffer (project_audio.built_total adds it).
            "used": one.layout.used,
            "room": one.layout.room,
            "echo": [one.layout.echo_asked, one.layout.echo_delay],
            "stream": len(one.stream),
            "in_file": in_file,
            # Each setting's entry song, the JSON's keys being text: its
            # music IDs', or a bound template's setting's.
            "entries": {
                str(setting): one.entry_of(setting) for setting in one.group.sent_for
            },
            "slots": [
                {
                    "key": cast.slot.key,
                    "song_id": cast.song_id,
                    "song": cast.song,
                    "via": cast.via,
                    "echo": cast.echo,
                }
                for cast in one.cast
            ],
            "songs": [
                {"id": id, "sequence": sequence, "samples": samples}
                for id, sequence, samples in one.member_bytes
            ],
        }
        for one in placed
    }


def _msu_parts(laid: MsuFile | None) -> list[list] | None:
    """What the build state records of the MSU-1 data file ``laid``: each
    part's name and length, in the file's order after the stamp; ``None``
    for a build without one."""
    if laid is None:
        return None
    starts = sorted(laid.offsets.items(), key=lambda item: item[1])
    ends = [at for _, at in starts[1:]] + [len(laid.data)]
    # With no part, ``ends`` is the file's end alone, and nothing is paired.
    return [[name, end - at] for (name, at), end in zip(starts, ends, strict=False)]


def built_data_file(project: Project) -> tuple[tuple[str, int], ...] | None:
    """The parts of the MSU-1 data file beside ``project``'s ROM on disk, as
    its build recorded them: each part's name and length, in the file's
    order after the stamp (:data:`yi_tools.msu.STAMP_BYTES`); ``None`` for a
    build without one."""
    found = project.build_state.get("msu")
    if found is None:
        return None
    return tuple((name, length) for name, length in found)


def built_features(project: Project) -> tuple[str, ...]:
    """The features ``project``'s cartridge on disk was built with. It parts
    from :attr:`Project.feature_state` for as long as a build is owed."""
    return tuple(project.build_state.get("features", ()))


def built_ram(project: Project) -> int:
    """The cartridge RAM ``project``'s cartridge on disk declares, in KB. It
    parts from :attr:`Project.cartridge_ram` as the features do."""
    return project.build_state.get("cartridge_ram", STOCK_RAM)


def as_switched(project: Project) -> bool:
    """Whether ``project``'s cartridge on disk has the features and the
    cartridge RAM Project > Features asks for."""
    return (
        built_features(project) == project.feature_state
        and built_ram(project) == project.cartridge_ram
    )


def _current(project: Project, key: str, value: str) -> bool:
    """Whether the build state's ``key`` is ``value`` and its features and
    cartridge RAM the project's."""
    return project.build_state.get(key) == value and as_switched(project)


def _on_disk(project: Project) -> bool:
    """Whether ``project``'s build is on disk: the ROM, and with MSU-1 data
    asked for, its data file beside it (:func:`yi_tools.msu.msu_path`),
    without which the ROM stops at boot; with MSU-1 music asked for, every
    track file its build recorded (:func:`shiny_egg.project_tracks.files_missing`),
    without which a level plays the chip's song in the track's place."""
    held = project.feature_state
    return (
        project.rom.is_file()
        and (MSU1.id not in held or msu_path(project.rom).is_file())
        and (MSU1_MUSIC.id not in held or not project_tracks.files_missing(project))
    )


def _built_from(project: Project, merged: Merged) -> bool:
    """Whether the ROM on disk was built from ``merged``: no build is owed."""
    return _on_disk(project) and _current(project, "fingerprint", merged.fingerprint)


def needs_build(project: Project) -> bool:
    """Whether :func:`build` would assemble. It answers by merging, which is
    everything a build does short of running asar, and leaves the tree ready
    for the build that follows."""
    if not _on_disk(project):
        return True
    return not _current(project, "fingerprint", merge(project).fingerprint)


def needs_build_to_show(project: Project) -> bool:
    """Whether a level of ``project`` can be shown or run only after a build:
    something has changed since it that neither the preview layer shows nor
    a run holds -- any input but the overlay's graphics and tilemap files,
    the values of the preview's tables, the contents of the overlay's level
    files and, while the built ROM holds Advanced level settings, the records
    file of level settings; or the features or the cartridge RAM. A build
    state that does not record its level files (:func:`built_levels`) needs a
    build. Merges, as :func:`needs_build` does."""
    if not _on_disk(project) or built_levels(project) is None:
        return True
    return not _current(project, "shown", merge(project).shown)


def built_assets(project: Project) -> dict[str, Stamp] | None:
    """The stamps of the overlay's graphics and tilemap files the ROM on
    disk was built from, keyed as :func:`overlay_assets` keys them; ``None``
    without a build state."""
    found = project.build_state.get("assets")
    if found is None:
        return None
    return {path: (stamp[0], stamp[1]) for path, stamp in found.items()}


def built_levels(project: Project) -> dict[str, Stamp] | None:
    """The stamps of the overlay's level files the ROM on disk was built
    from, keyed as :func:`overlay_levels` keys them; ``None`` without a build
    state, or with one from before the state recorded them."""
    found = project.build_state.get("levels")
    if found is None:
        return None
    return {path: (stamp[0], stamp[1]) for path, stamp in found.items()}


def levels_since_build(project: Project) -> frozenset[int] | None:
    """The levels whose object or sprite file in the overlay is not the one
    the ROM on disk was built from: its stamp differs, or it is there on one
    side only. A ``stat`` of each overlay level file, no merge. ``None``
    where :func:`built_levels` is: that ROM needs a build to show anything
    (:func:`needs_build_to_show`)."""
    built = built_levels(project)
    if built is None:
        return None
    now = overlay_levels(project)
    return frozenset(
        file_level(Path(path).name)[0]
        for path in built.keys() | now.keys()
        if built.get(path) != now.get(path)
    )


def disown(project: Project) -> None:
    """Forget the build of ``project``'s ROM, which the editor cannot read
    (:mod:`shiny_egg.built_symbols`): its symbol files, its state and its
    record of held bytes go, so :attr:`Project.built` is false and the next
    build assembles. The ROM image stays."""
    rom = project.rom
    for path in (*symbol_files(rom), _state_file(project), held_file(rom)):
        path.unlink(missing_ok=True)


def share_compressed() -> None:
    """Have every build of this process and its children share the graphics
    it compresses, in :data:`COMPRESSED_DIR`, through the compile step's
    stream store. A store the environment names already is kept."""
    os.environ.setdefault(STORE_VARIABLE, str(data_dir() / COMPRESSED_DIR))


def build(
    project: Project,
    on_progress: Callable[[str], None] | None = None,
    force: bool = False,
    workers: int = ASSEMBLERS,
    decode: project_tracks.Decode | None = None,
) -> Build:
    """Merge ``project`` and assemble it into :attr:`Project.rom`, unless the ROM
    there was built from exactly these inputs. ``force`` assembles anyway;
    ``workers`` assembler passes run at once
    (:func:`yi_tools.build.build_rom`). ``decode`` decodes the recordings of
    the tracks whose file is not current first
    (:func:`shiny_egg.project_tracks.decode_stale`). ``on_progress`` hears
    one job, each line with the share of it behind
    (:class:`yi_tools.progress.Progress`).

    The checkout's assets root is checked first, so an unextracted one is
    refused naming that root rather than the merged tree's copy. The window
    asks for the cartridge image before a build gets here.
    """
    try:
        read_state(project.assets)
    except AssetError as error:
        raise BuildError(
            f"the game data is not extracted at {project.assets}"
        ) from error
    merging = FIRST_MERGE_SECONDS
    if (project.root / TREE_DIR).is_dir():
        merging = MERGE_SECONDS
    # What follows the merge is known once it is done: until then, none of it.
    start = Meter(on_progress, {"merge": merging}).within("merge")
    # Held to the end of the assembly: a merge of a change made meanwhile
    # waits, so the tree assembled is the tree fingerprinted.
    with hold_tree(project, start) as merged:
        return _assemble(project, merged, on_progress, merging, force, workers, decode)


def _assemble(
    project: Project,
    merged: Merged,
    on_progress: Callable[[str], None] | None,
    merging: float,
    force: bool,
    workers: int,
    decode: project_tracks.Decode | None,
) -> Build:
    """:func:`build` once ``merged``, which took about ``merging`` seconds."""
    rom = project.rom
    if not force and _built_from(project, merged):
        return Build(rom=rom, rebuilt=False)
    _check_added_levels(project)
    # Forgotten before assembling: a build that fails part-way must not leave
    # a record vouching for whatever is on disk.
    _state_file(project).unlink(missing_ok=True)
    held_file(rom).unlink(missing_ok=True)
    wanted, size = project.feature_state, project.cartridge_ram
    # Digested before assembling: an edit made meanwhile is a build owed.
    applied = [list(pair) for pair in project_patches.applied(merged.patches)]
    try:
        project_audio.check_samples(project)
        settings = _level_settings(project)
        tracks = ()
        if decode is not None and merged.music:
            tracks = project_tracks.project_tracks(project, rom, merged.tree)
        compressed = not expandable(wanted) or warm(rom.parent, wanted)
        meter = Meter(
            on_progress,
            {
                "merge": merging,
                "tracks": TRACK_SECONDS * len(project_tracks.stale(tracks)),
                "assembly": ASSEMBLY_SECONDS if compressed else FIRST_ASSEMBLY_SECONDS,
                "finish": FINISH_SECONDS,
            },
        )
        if tracks:
            project_tracks.decode_stale(tracks, decode, meter.within("tracks"))
        result = build_rom(
            TARGET.id,
            src_dir=merged.tree,
            assets_dir=merged.tree / ASSETS_NAME,
            output_dir=rom.parent,
            on_progress=meter.within("assembly"),
            features=wanted,
            cartridge_ram=size,
            # The emulator worker reads the labels of the ROM it runs.
            symbols=True,
            patches=merged.patches,
            workers=workers,
            sprites=merged.sprites,
            level_settings=settings,
            music=project.music_dir if merged.music else None,
        )
    except AsarError as error:
        raise BuildError(str(error), error.log_path) from error
    except (
        PatchError,
        SettingsError,
        MsuError,
        YoshiModesError,
        ChangerError,
    ) as error:
        raise BuildError(str(error)) from error
    except (CustomSpriteError, CustomSongError, project_audio.SampleError) as error:
        raise BuildError(f"{project.name}: {error}") from error
    meter.at("finish", "Checking the finished cartridge")
    # With no patch and Custom sprites off the source is the ROM: the
    # preview layer's premise.
    built = result.output_path
    feature_on = CUSTOM_SPRITES.on(wanted)
    held = {}
    if merged.patches:

        def read(path: Path) -> bytes:
            return (merged.tree / path).read_bytes()

        held = held_by_build(read, built, tables(wanted))
        held |= yoshi_preview.held_by_build(read, built)
    write_held(built, held | held_rows(built, result.rows, feature_on))
    _state_file(project).write_text(
        json.dumps(
            {
                "fingerprint": merged.fingerprint,
                "shown": merged.shown,
                "assets": merged.assets,
                "levels": merged.levels,
                "features": list(wanted),
                "cartridge_ram": size,
                "patches": applied,
                "sprites": merged.sprite_files,
                "sprite_patches": merged.sprite_patches,
                # The emulator worker reads which IDs are clones of what.
                "bases": {f"{sprite.id:03X}": sprite.base for sprite in merged.sprites},
                # The Audio window reads what the build made of each song set.
                "sets": _sets_built(result.sets, result.msu is not None),
                # The bytes of bank $50's tail the sets took, of those free
                # for them; none without sets.
                "music_rom": None
                if result.song_room is None
                else list(result.song_room),
                # The Memory Map reads the data file's parts.
                "msu": _msu_parts(result.msu),
                # The Audio window and the export read the tracks.
                "tracks": project_tracks.built_record(result.tracks),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return Build(rom=result.output_path, rebuilt=True)
