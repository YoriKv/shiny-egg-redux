"""Cut the assets a USA V1.0 build reads out of the user's cart.

Which files, and where each one is in the cart, come from the source:

1. **What the build reads.** :func:`yi_tools.build.files_read` runs every
   pass over an empty assets root and collects the files asar reports
   missing: the source's own answer, conditionals and macros included.
2. **Where most of them are.** ``AsarScripts/AssetPointersAndFiles.asm``
   assembles to a table of every file it declares: its cart range and its
   name, in groups whose folders are :data:`GROUP_FOLDERS`. A last group is
   the cart's blocks of level data, ranges with no names.
3. **Where the rest are.** The per-level files
   ``LevelData/DATA_level_<id>_{obj,spr}.bin`` are not in that table. Each
   starts where row ``<id>`` of the level pointer table
   (``YI_LevelDataPtrsAndEntranceData_Ptrs``) points in the cart, and ends at
   the next level file's start, at a declared ``LevelData`` file's edge or
   at the end of its block of level data. The pointer table's address comes
   from a probe build, which assembles the source with the declared files in
   place and the level files empty: the table sits in a bank no asset moves.

A read file none of these accounts for is refused by name, so the extraction
covers exactly what the build reads. To that it adds the level files the
cartridge has none of (:data:`yi_tools.level_layout.DERIVED`), derived from
the ones it cut, which only a build with Expandable levels reads (an
added level's, with Additional level IDs too). The
compressed files are stored raw (:mod:`yi_tools.packed`), and
:data:`~yi_tools.assets.STATE_FILE` records the cart and the sizes. A file
already holding the right bytes is left alone; one that differs is replaced
(:func:`~yi_tools.paths.replace_file`), never rewritten, so a build tree that
hard-links it keeps the bytes it was built from.
"""

from __future__ import annotations

import hashlib
import shutil
import tempfile
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path, PurePosixPath

from yi_tools import lz2
from yi_tools.asar import AsarError, asar_binary, run_asar
from yi_tools.assets import STATE_FILE, Sizes, State
from yi_tools.build import assemble, files_read
from yi_tools.build_outputs import symbols_path
from yi_tools.level_data import (
    LEVEL_FILE_LABEL,
    LEVEL_FOLDER,
    LEVEL_POINTERS,
    level_file,
    pointer_offset,
)
from yi_tools.level_layout import derived_files
from yi_tools.packed import Format, registry
from yi_tools.patch_formats import strip_header
from yi_tools.paths import (
    GAME_FOLDER,
    is_partial,
    relative_or_absolute,
    replace_file,
)
from yi_tools.rom_map import rom_offset
from yi_tools.rom_versions import ROM_VERSIONS, UNSUPPORTED, identify
from yi_tools.staging import staged_source
from yi_tools.symbols import format_address, load_symbol_file

#: The one release extraction supports.
RELEASE = "U1"

#: The asset table's groups, in the order its group directory lists them, and
#: the folder under the assets root each group's files go to: where the
#: source's include paths expect them.
GROUP_FOLDERS = (
    "Graphics",
    "Graphics/SuperFX",
    LEVEL_FOLDER,
    "Tilemaps",
    "SPC700",
    *(
        f"SPC700/Samples/{bank}"
        for bank in (
            "TitleScreen",
            "Athletic",
            "Ending",
            "CaveFortBoss",
            "BonusCastleBossGrassland",
            "Bowser",
            "IntroMapCastleFort",
            "Global",
        )
    ),
)


class ExtractError(ValueError):
    """A cart, or a source tree, extraction cannot work from."""


def read_cart(path: Path) -> bytes:
    """The headerless image at ``path`` if it is USA V1.0, with or without a
    copier header ahead of it, or :class:`ExtractError` saying what it is."""
    info = ROM_VERSIONS[RELEASE]
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise ExtractError(f"cannot read {path}: {error.strerror}") from None
    data = strip_header(raw)
    digest = hashlib.sha1(data).hexdigest()
    if identify(digest) == RELEASE:
        return data
    if digest in UNSUPPORTED:
        raise ExtractError(
            f"{path} is {UNSUPPORTED[digest]}; extraction supports {info.label} only"
        )
    if len(data) != info.size:
        header = len(raw) - len(data)
        raise ExtractError(
            f"{path} is {len(data):,} bytes"
            f"{f' behind a {header}-byte copier header' if header else ''}; "
            f"{info.label} is {info.size:,}"
        )
    raise ExtractError(
        f"{path} is not {info.label} (SHA-1 {digest}, "
        f"want {info.sha1}): a modified or bad dump"
    )


def _cart_offset(address: int) -> int:
    """The cart offset of a ROM address (:func:`yi_tools.rom_map.rom_offset`),
    refused by name where the address is not ROM."""
    offset = rom_offset(address)
    if offset is None:
        raise ExtractError(f"{format_address(address)} is not a ROM address")
    return offset


def _u24(data: bytes, at: int) -> int:
    return int.from_bytes(data[at : at + 3], "little")


@dataclass(frozen=True)
class Slice:
    """One file: where it goes and the cart range it is cut from."""

    relative: PurePosixPath
    start: int
    end: int


@dataclass(frozen=True)
class AssetTable:
    """What ``AssetPointersAndFiles.asm`` declares, as cart ranges."""

    #: Every file, by its path under the assets root.
    files: dict[PurePosixPath, tuple[int, int]]
    #: The blocks of level data the per-level files are cut from.
    level_blocks: list[tuple[int, int]]


def asset_table(src_dir: Path, work: Path) -> AssetTable:
    """``AssetPointersAndFiles.asm``, assembled and read."""
    scripts = (src_dir / GAME_FOLDER / "AsarScripts").resolve()
    out = work / "asset-table.sfc"
    run_asar(
        asar_binary(),
        [
            "--fix-checksum=off",
            "--no-title-check",
            "AssetPointersAndFiles.asm",
            relative_or_absolute(out, scripts),
        ],
        cwd=scripts,
        log_dir=work,
    )
    table = out.read_bytes()
    directory = _cart_offset(0x008000)

    def rows(group: int, size: int) -> range:
        at = directory + group * 6
        entries, count = _cart_offset(_u24(table, at)), _u24(table, at + 3)
        return range(entries, entries + count * size, size)

    def cart_range(row: int) -> tuple[int, int]:
        return _cart_offset(_u24(table, row)), _cart_offset(_u24(table, row + 3))

    files: dict[PurePosixPath, tuple[int, int]] = {}
    for group, folder in enumerate(GROUP_FOLDERS, start=1):
        for row in rows(group, 12):
            name = table[
                _cart_offset(_u24(table, row + 6)) : _cart_offset(_u24(table, row + 9))
            ]
            files[PurePosixPath(folder) / name.decode("ascii")] = cart_range(row)
    return AssetTable(
        files, [cart_range(row) for row in rows(len(GROUP_FOLDERS) + 1, 6)]
    )


def _level_pointers(
    src_dir: Path,
    cart: bytes,
    declared: list[Slice],
    levels: list[str],
    work: Path,
    on_progress: Callable[[str], None] | None,
) -> int:
    """The cart offset of the level pointer table, from a probe build with the
    declared files cut from ``cart`` and the level files empty."""
    tree = work / "probe-assets"
    placed = [(item.relative, cart[item.start : item.end]) for item in declared]
    for relative, data in [*placed, *((PurePosixPath(name), b"") for name in levels)]:
        path = tree / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if on_progress:
        on_progress("Finding where the cartridge keeps its levels")
    assemble(RELEASE, src_dir, [tree], work / "probe", symbols=True)
    labels = dict(load_symbol_file(symbols_path(RELEASE, work / "probe")).labels)
    if LEVEL_POINTERS not in labels:
        raise ExtractError(f"the source has no {LEVEL_POINTERS}")
    return _cart_offset(labels[LEVEL_POINTERS])


def catalog(
    src_dir: Path,
    cart: bytes,
    work: Path,
    on_progress: Callable[[str], None] | None = None,
) -> list[Slice]:
    """Every file a USA V1.0 build reads, with where it is in ``cart``."""
    if on_progress:
        on_progress("Finding which files the game reads")
    read = files_read(RELEASE, src_dir, work / "read")
    table = asset_table(src_dir, work)
    declared: list[Slice] = []
    levels: list[tuple[str, int, str]] = []
    for name in sorted(read):
        for candidate in (PurePosixPath(name), PurePosixPath("SPC700") / name):
            if candidate in table.files:
                declared.append(Slice(candidate, *table.files[candidate]))
                break
        else:
            relative = PurePosixPath(name)
            match = LEVEL_FILE_LABEL.fullmatch(relative.stem)
            if not match or relative != level_file(relative.stem):
                raise ExtractError(
                    f"the build reads {name}, which neither the asset table nor "
                    f"the level pointer table accounts for"
                )
            levels.append((name, int(match[1], 16), match[2]))
    if not levels:
        return declared
    with tempfile.TemporaryDirectory(dir=work) as probe:
        pointers = _level_pointers(
            src_dir,
            cart,
            declared,
            [name for name, _, _ in levels],
            Path(probe),
            on_progress,
        )
    starts = {
        name: _cart_offset(_u24(cart, pointer_offset(pointers, level, kind)))
        for name, level, kind in levels
    }
    bounds = set(starts.values())
    named = [r for path, r in table.files.items() if path.parts[0] == LEVEL_FOLDER]
    for cart_range in (*table.level_blocks, *named):
        bounds.update(cart_range)
    edges = sorted(bounds)
    sliced = list(declared)
    for name, start in sorted(starts.items()):
        end = edges[bisect_right(edges, start)] if start < edges[-1] else start
        if end <= start:
            raise ExtractError(f"{name}: no level data at cart offset {start:#x}")
        sliced.append(Slice(PurePosixPath(name), start, end))
    _check_disjoint(sliced)
    return sliced


def _check_disjoint(slices: list[Slice]) -> None:
    ordered = sorted(slices, key=lambda item: (item.start, item.end))
    for before, after in zip(ordered, ordered[1:], strict=False):
        if after.start < before.end and after.start != after.end:
            raise ExtractError(
                f"{before.relative} and {after.relative} overlap in the cart "
                f"at {after.start:#x}"
            )


@dataclass
class Extracted:
    root: Path
    #: Files written, files already right, and files under the root that are
    #: not part of the extraction.
    written: int = 0
    unchanged: int = 0
    strays: list[PurePosixPath] = field(default_factory=list)


def _add(
    files: dict[PurePosixPath, bytes], relative: PurePosixPath, data: bytes
) -> None:
    if relative in files:
        raise ExtractError(f"two extracted files would both be stored as {relative}")
    files[relative] = data


def stored_files(
    src_dir: Path, cart: bytes, slices: list[Slice]
) -> tuple[dict[PurePosixPath, bytes], dict[PurePosixPath, Sizes]]:
    """What goes in the assets root for ``slices``: every file by its path,
    and the sizes of the compressed ones."""
    packed = registry(src_dir)
    files: dict[PurePosixPath, bytes] = {}
    sizes: dict[PurePosixPath, Sizes] = {}
    for item in slices:
        data = cart[item.start : item.end]
        entry = packed.get(item.relative)
        if entry is None:
            _add(files, item.relative, data)
            continue
        try:
            raw = entry.decode(data)
        except ValueError as error:
            raise ExtractError(f"{item.relative} does not decode: {error}") from None
        if entry.format is Format.LZ2 and lz2.encode(raw) != data:
            raise ExtractError(
                f"{item.relative}: the LZ2 packer's parse does not reproduce the "
                f"shipped stream, so it cannot be stored raw only"
            )
        _add(files, entry.raw_relative, raw)
        if entry.format.keeps_shipped:
            _add(files, entry.shipped_relative, data)
        sizes[item.relative] = Sizes(len(raw), len(data), hashlib.sha1(raw).hexdigest())
    missing = set(packed) - set(sizes)
    if missing:
        raise ExtractError(
            f"the source incbins compressed files the build does not read: "
            f"{', '.join(sorted(map(str, missing)))}"
        )
    return files, sizes


def extract(
    cart_path: Path,
    assets_dir: Path,
    src_dir: Path,
    on_progress: Callable[[str], None] | None = None,
) -> Extracted:
    """Extract every asset a USA V1.0 build of ``src_dir`` reads from the cart
    at ``cart_path`` into ``assets_dir``."""
    cart = read_cart(cart_path)
    work = Path(tempfile.mkdtemp(prefix="yi-extract-"))
    try:
        with staged_source(src_dir, on_progress=on_progress) as source:
            slices = catalog(source, cart, work, on_progress)
    except AsarError as error:
        raise ExtractError(
            f"the source does not assemble for extraction: {error}"
        ) from None
    finally:
        shutil.rmtree(work, ignore_errors=True)
    files, sizes = stored_files(src_dir, cart, slices)
    for relative, data in derived_files(files).items():
        _add(files, relative, data)
    return store(assets_dir, files, sizes)


def store(
    assets_dir: Path,
    files: dict[PurePosixPath, bytes],
    sizes: dict[PurePosixPath, Sizes],
) -> Extracted:
    """Put ``files`` in ``assets_dir``, each replaced only where it differs,
    and record the extraction. A partial file a killed extraction left
    (:func:`~yi_tools.paths.is_partial`) is deleted."""
    result = Extracted(root=assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)
    for path in assets_dir.rglob("*"):
        if is_partial(path) and path.is_file():
            path.unlink()
    for relative, data in sorted(files.items()):
        path = assets_dir / relative
        try:
            if path.read_bytes() == data:
                result.unchanged += 1
                continue
        except FileNotFoundError:
            path.parent.mkdir(parents=True, exist_ok=True)
        replace_file(path, partial(Path.write_bytes, data=data))
        result.written += 1
    on_disk = {
        PurePosixPath(path.relative_to(assets_dir).as_posix())
        for path in assets_dir.rglob("*")
        if path.is_file()
    }
    result.strays = sorted(on_disk - set(files) - {PurePosixPath(STATE_FILE)})
    State(
        release=RELEASE,
        sha1=ROM_VERSIONS[RELEASE].sha1,
        files=len(files),
        compressed=sizes,
    ).write(assets_dir)
    return result
