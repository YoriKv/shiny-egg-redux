"""Assemble one release from a source tree and an assets tree.

A build first compiles the assets root's compressed files into the streams the
source ``incbin``\\ s (:func:`yi_tools.packed.compile_assets`), into a cache in
the output directory that the passes search ahead of the assets root, then
runs the passes. ``Global/AssembleFile.asm`` is a dispatcher selected by
``--define FileType``, and a ROM takes thirteen passes over it:

==========  ========  ========================================================
pass        FileType  what it does
==========  ========  ========================================================
init        ``0``     lays down the ROM, ``--fix-checksum=on``
SuperFX     ``5``     assembles the GSU program to ``SuperFX/SuperFXCode_YI.bin``
SPC700 x8   ``4``     the sound engine and seven sample banks, each to a ``.bin``
main        ``1``     the game, which incbins those blobs and the assets
finalize    ``2``     end-of-ROM fixups
checksum    ``3``     writes the header checksum, ``--fix-checksum=off``
==========  ========  ========================================================

The first ten write ten different files and read none of each other's, so they
run ``workers`` at a time, :data:`WORKERS` unless a caller says fewer; the
last three patch the ROM in order.
:data:`PASSES` is the table.

The framework's ``FileType=6`` pass (a firmware file name) is skipped: the
SuperFX carries no firmware, and the target is byte-exact without it.

**Symbols are asked for, never implied.** With ``symbols=True`` the main pass
writes asar's WLA symbol file beside the ROM (:func:`symbols_path`) and the
SuperFX pass its own (:func:`superfx_symbols_path`): the GSU program is a
separate assemble, so its labels are in no other file. The sound engine's
pass writes a third (:func:`engine_symbols_path`), its labels at ARAM
addresses, which :mod:`yi_tools.audio` reads. Each file's
addr-to-line mapping is then rewritten to the true line of every statement
(:func:`yi_tools.symbol_lines.correct_lines`): asar writes one less inside a
macro definition. Neither option moves a byte; without it the passes are
exactly the gate's.

**Nothing is written into the source or assets tree.** The blobs go to a
directory of their own beside the ROM, which the main pass reaches through the
include path (:func:`_blobs`), and the compiled streams to the output
directory's cache, so a build reads its inputs and writes only to its output
directory. That is what lets an editor project's merged tree be hard-linked to
the checkout.

**Features are asked for, never implied.** ``features`` names the ones a build
has on (:mod:`yi_tools.features`): each one's defines go to every pass, and
the ids to the compile step. The compile step also places the intro story,
the ending and the credits (:func:`yi_tools.strings_layout.lay_out`) and the
level files (:func:`yi_tools.level_layout.lay_out`), the text's claim on the
level data's room first, refusing by name what does not fit; with Expandable
strings or Expandable levels on, it writes the asm that says where into the
output directory, on the include path. With Remove unused assets on it
writes, ahead of the compiled streams on the include path, a file of no bytes
for each file left out and the rows that point at their stand-ins
(:func:`yi_tools.packed.write_removal`). With Advanced level settings on,
``level_settings`` are written as the list's records ahead of the source's
own, which holds none (:func:`yi_tools.advanced_level_settings.write_records`).
A build given none is the stock cartridge, which is all the gate ever
assembles.

**Patches are asked for, never implied.** ``patches`` are the paths of a
build's own asar patches (:mod:`yi_tools.patches`), refused by name before
asar runs for a bad or repeated id or a freespace directive. They are copied
with the list the hook includes into the output directory, on the include
path, and :data:`~yi_tools.patches.HOOK_DEFINE` goes to every pass. The
SuperFX pass then also writes its symbol file, beside the blobs unless
``symbols`` asks for it, and the GSU program's labels and patch freespace are
written beside the list before the main pass runs
(:mod:`yi_tools.superfx_exports`).

**A staged build** (``stage``) runs the same steps over local copies and
copies back what it leaves (:mod:`yi_tools.staging`).

**One build at a time per output directory.** :func:`build_rom`,
:func:`assemble` and :func:`files_read` hold its lock
(:mod:`yi_tools.build_lock`), so a second build into it waits. A symbol file
is written beside the blobs and moved into place whole once corrected, dated
when the lock was taken: a reader finds the last build's file or this one's,
and a source edited while the build ran is newer than it.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from yi_tools.advanced_level_settings import (
    LevelSettings,
    SettingsError,
    check_declared,
    write_records,
)
from yi_tools.advanced_level_settings import checked as checked_settings
from yi_tools.advanced_level_settings import read as read_settings
from yi_tools.asar import AsarError, asar_binary, run_asar
from yi_tools.build_lock import build_lock
from yi_tools.custom_tiles import read as read_custom_tiles
from yi_tools.features import (
    ADVANCED_LEVEL_SETTINGS,
    CUSTOM_TILES,
    build_defines,
    checked,
)
from yi_tools.level_layout import Plan, lay_out
from yi_tools.packed import (
    Compiled,
    added,
    compile_assets,
    compiled_dir,
    write_removal,
)
from yi_tools.patches import HOOK_DEFINE, Patch, write_patch_dir
from yi_tools.patches import checked as checked_patches

# At home in yi_tools.paths; named here too for the callers that read them
# from this module.
from yi_tools.paths import ASSETS_DIR as ASSETS_DIR
from yi_tools.paths import BUILD_DIR as BUILD_DIR
from yi_tools.paths import DEFAULTS as DEFAULTS
from yi_tools.paths import (
    ENGINE_SYMBOLS_SUFFIX,
    GAME_FOLDER,
    GLOBAL_FOLDER,
    SUPERFX_SYMBOLS_SUFFIX,
    relative_or_absolute,
)
from yi_tools.paths import SRC_DIR as SRC_DIR
from yi_tools.rom_versions import version as rom_version
from yi_tools.staging import copy_tree, scratch, staging_would_help
from yi_tools.strings_layout import Placement
from yi_tools.strings_layout import lay_out as lay_out_strings
from yi_tools.superfx_exports import write_exports
from yi_tools.symbol_lines import correct_lines

#: The entry point, relative to the game folder, which is asar's working
#: directory for every pass.
ENTRY = f"../{GLOBAL_FOLDER}/AssembleFile.asm"

#: Assembled on their own, then incbin'd by the main pass by these paths.
SUPERFX_SOURCE = "SuperFX/SuperFXCode_YI"
#: The sound engine's source, the one SPC700 pass with labels anything reads.
ENGINE_SOURCE = "SPC700/SPC700_Engine_YI"
SPC_SOURCES = (
    ENGINE_SOURCE,
    "SPC700/AthleticSampleBank",
    "SPC700/EndingSampleBank",
    "SPC700/CaveFortBossSampleBank",
    "SPC700/BonusCastleBossGrasslandSampleBank",
    "SPC700/BowserSampleBank",
    "SPC700/IntroMapCastleFortSampleBank",
    "SPC700/GlobalSampleBank",
)

#: How many independent passes run at once, and the most a caller may ask
#: for. Each is mostly waiting on the filesystem; past four, the rest wait on
#: the four ahead of them.
WORKERS = 4


@dataclass
class BuildResult:
    version: str
    output_path: Path
    #: The main pass's and the SuperFX pass's symbol files, when asked for.
    symbols_path: Path | None = None
    superfx_symbols_path: Path | None = None
    #: The sound engine pass's, when asked for.
    engine_symbols_path: Path | None = None
    #: The compile step, for a build that ran one.
    compiled: Compiled | None = None
    #: The features it was built with, in declaration order.
    features: tuple[str, ...] = ()
    #: Where the level files went, for a build with Expandable levels on.
    level_layout: Plan | None = None
    #: Where the intro story, the ending and the credits went.
    strings_layout: Placement | None = None
    #: The ids of the patches it was built with, in apply order.
    patches: tuple[str, ...] = ()


def output_path(version_id: str, output_dir: Path = BUILD_DIR) -> Path:
    """Where a build of ``version_id`` into ``output_dir`` lands."""
    return output_dir / rom_version(version_id).output_name


def symbol_files(rom: Path) -> tuple[Path, Path]:
    """The main pass's symbol file of a built ROM, and the SuperFX pass's."""
    return rom.with_suffix(".sym"), rom.with_name(
        f"{rom.stem}{SUPERFX_SYMBOLS_SUFFIX}.sym"
    )


def engine_symbol_file(rom: Path) -> Path:
    """The sound engine pass's symbol file of a built ROM: ARAM labels."""
    return rom.with_name(f"{rom.stem}{ENGINE_SYMBOLS_SUFFIX}.sym")


def engine_symbols_path(version_id: str, output_dir: Path = BUILD_DIR) -> Path:
    """The sound engine pass's symbol file for a ``symbols=True`` build."""
    return engine_symbol_file(output_path(version_id, output_dir))


def symbols_path(version_id: str, output_dir: Path = BUILD_DIR) -> Path:
    """The main pass's symbol file for a ``symbols=True`` build."""
    return symbol_files(output_path(version_id, output_dir))[0]


def superfx_symbols_path(version_id: str, output_dir: Path = BUILD_DIR) -> Path:
    """The SuperFX pass's symbol file for a ``symbols=True`` build."""
    return symbol_files(output_path(version_id, output_dir))[1]


@contextmanager
def _blobs(output_dir: Path) -> Iterator[Path]:
    """A directory for one build's SuperFX and SPC700 blobs, removed when the
    build ends.

    Beside the ROM rather than in the system temp, because the output directory
    is somewhere asar has been shown it can write.
    """
    root = Path(tempfile.mkdtemp(prefix=".blobs-", dir=output_dir))
    try:
        (root / "SuperFX").mkdir()
        (root / "SPC700").mkdir()
        yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)


#: The files a build makes for itself and then reads: the blobs.
BLOB_FILES = frozenset(f"{source}.bin" for source in (SUPERFX_SOURCE, *SPC_SOURCES))


#: The framework's ``GameID``.
GAME_ID = "YI"


@dataclass(frozen=True)
class Pass:
    """One asar run over :data:`ENTRY`, as the table at the top of this
    module has it. The pass table is :data:`PASSES`; the build runs it, and
    :mod:`yi_tools.includes` reads which source files each reaches."""

    #: As progress and a failure name it: the source of a blob, else a word.
    name: str
    #: The dispatcher's ``FileType``.
    file_type: int
    #: The build step a person would know the pass as, shared by the eight
    #: sound passes.
    step: str
    #: The source assembled on its own to a blob, from the game folder and
    #: without ``.asm``, given as ``PathToFile``; ``None`` for a pass that
    #: writes the ROM.
    source: str | None = None
    #: asar options of the pass's own, ahead of everything else.
    options: tuple[str, ...] = ()
    #: Run after the others, in order, each patching the ROM.
    ordered: bool = False

    def defines(self, romid: str) -> tuple[tuple[str, str], ...]:
        """The defines a pass is given besides a build's own: the
        framework's three, then ``FileType`` and a blob's ``PathToFile``."""
        found = [
            ("MainFolder", GAME_FOLDER),
            ("GameID", GAME_ID),
            ("ROMID", romid),
            ("FileType", str(self.file_type)),
        ]
        if self.source is not None:
            found.append(("PathToFile", f"{self.source}.asm"))
        return tuple(found)


#: The thirteen passes, in the order they are listed and started.
PASSES = (
    Pass("init", 0, "init", options=("--fix-checksum=on",)),
    Pass(SUPERFX_SOURCE, 5, "superfx", SUPERFX_SOURCE, ("--no-title-check",)),
    *(
        Pass(source, 4, "sound", source, ("--no-title-check",))
        for source in SPC_SOURCES
    ),
    Pass("main", 1, "game", ordered=True),
    Pass("finalize", 2, "finalize", ordered=True),
    Pass("checksum", 3, "checksum", options=("--fix-checksum=off",), ordered=True),
)


@dataclass(frozen=True)
class _Run:
    name: str
    args: list[str]
    output: Path


def _passes(
    info,
    game: Path,
    includes: Sequence[Path],
    blobs: Path,
    rom: Path,
    sym: Path | None,
    superfx_sym: Path | None,
    defines: Sequence[tuple[str, str]] = (),
    *,
    engine_sym: Path | None = None,
) -> tuple[list[_Run], list[_Run]]:
    """:data:`PASSES` as runs: the ones that run side by side, then the ones
    that run in order. ``defines`` go to every one: a pass that reads none of
    them ignores them."""
    common = []
    for name, value in defines:
        common += ["--define", f"{name}={value}"]
    for include in includes:
        common += ["--include", relative_or_absolute(include, game)]

    def emit(path: Path | None) -> list[str]:
        if path is None:
            return []
        spelled = relative_or_absolute(path, game)
        return ["--symbols=wla", f"--symbols-path={spelled}"]

    def run(step: Pass) -> _Run:
        selecting = [
            arg
            for name, value in step.defines(info.romid)
            for arg in ("--define", f"{name}={value}")
        ]
        # The pass's own two after its options and any symbol file, the
        # framework's three with the other defines.
        own, framework = selecting[6:], selecting[:6]
        if step.source == SUPERFX_SOURCE:
            symbols = emit(superfx_sym)
        elif step.source == ENGINE_SOURCE:
            symbols = emit(engine_sym)
        elif step.name == "main":
            symbols = emit(sym)
        else:
            symbols = []
        output = rom if step.source is None else blobs / f"{step.source}.bin"
        args = [*step.options, *symbols, *own, *framework, *common, ENTRY]
        return _Run(step.name, [*args, relative_or_absolute(output, game)], output)

    independent = [run(step) for step in PASSES if not step.ordered]
    ordered = [run(step) for step in PASSES if step.ordered]
    return independent, ordered


def _game(src_dir: Path) -> Path:
    game = (src_dir / GAME_FOLDER).resolve()
    if not (game / ENTRY).is_file():
        raise AsarError(f"{src_dir} is not a source root: no {GAME_FOLDER}/{ENTRY}")
    return game


def assemble(
    version_id: str,
    src_dir: Path,
    asset_dirs: Sequence[Path],
    output_dir: Path,
    on_progress: Callable[[str], None] | None = None,
    symbols: bool = False,
    defines: Sequence[tuple[str, str]] = (),
    patch_dir: Path | None = None,
    workers: int = WORKERS,
) -> BuildResult:
    """Run the thirteen passes over ``src_dir`` with the game data in
    ``asset_dirs``, searched in that order, each also through its
    ``SPC700/`` folder (where the sample banks' ``Samples/`` paths start).
    ``defines`` are asar defines, as ``(name, value)``, given to every pass.
    ``patch_dir``, a build's patch directory, gets the SuperFX pass's exports
    before the main pass runs (:mod:`yi_tools.superfx_exports`). ``workers``
    independent passes run at once.

    :func:`build_rom` is this behind the compile step; extraction calls it
    directly on streams cut from the cart.
    """
    with build_lock(output_dir, on_progress) as stamp:
        return _assemble(
            version_id,
            src_dir,
            asset_dirs,
            output_dir.resolve(),
            stamp,
            on_progress,
            symbols,
            defines,
            patch_dir,
            workers,
        )


def _assemble(
    version_id: str,
    src_dir: Path,
    asset_dirs: Sequence[Path],
    output_dir: Path,
    stamp: int,
    on_progress: Callable[[str], None] | None,
    symbols: bool,
    defines: Sequence[tuple[str, str]],
    patch_dir: Path | None,
    workers: int,
) -> BuildResult:
    """:func:`assemble` with ``output_dir``'s lock held since ``stamp``."""
    info = rom_version(version_id)
    game = _game(src_dir)
    rom = output_dir / info.output_name
    # asar patches an existing file in place, so a stale image would keep bytes
    # wherever this build writes none.
    rom.unlink(missing_ok=True)
    sym = symbols_path(version_id, output_dir)
    superfx_sym = superfx_symbols_path(version_id, output_dir)
    engine_sym = engine_symbols_path(version_id, output_dir)
    if symbols:
        # A failed build must not leave the last one's symbols looking current.
        sym.unlink(missing_ok=True)
        superfx_sym.unlink(missing_ok=True)
        engine_sym.unlink(missing_ok=True)
    asar = asar_binary()
    includes = [p for d in asset_dirs for p in (d.resolve(), d.resolve() / "SPC700")]

    with _blobs(output_dir) as blobs:
        written = blobs / sym.name, blobs / superfx_sym.name, blobs / engine_sym.name
        exported = written[1] if symbols else blobs / f"{SUPERFX_SOURCE}.sym"
        independent, ordered = _passes(
            info,
            game,
            [*includes, blobs, game / DEFAULTS],
            blobs,
            rom,
            written[0] if symbols else None,
            exported if symbols or patch_dir is not None else None,
            defines,
            engine_sym=written[2] if symbols else None,
        )

        def run(step: _Run) -> None:
            run_asar(asar, step.args, cwd=game, log_dir=output_dir)

        if on_progress:
            on_progress(f"assembling {info.label}: init, SuperFX and SPC700 passes")
        # The first failure raises out of here.
        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(run, independent))
        if patch_dir is not None:
            write_exports(exported, patch_dir)
        if on_progress:
            on_progress(f"assembling {info.label}: main, finalize, checksum")
        for step in ordered:
            run(step)

        # A Windows process holding a handle on the output folder (Explorer, an
        # editor) lets asar exit cleanly with nothing written.
        if not rom.is_file():
            raise AsarError(
                f"asar reported success but wrote nothing at {rom} -- is "
                f"something holding {output_dir} open?"
            )
        # asar grows the image rather than refusing to place something past
        # its end.
        if (size := rom.stat().st_size) != info.size:
            raise AsarError(
                f"{rom.name} is {size:,} bytes; {info.label} is {info.size:,}"
            )
        if symbols:
            if not all(path.is_file() for path in written):
                raise AsarError(
                    f"asar reported success but wrote no symbols beside {rom}"
                )
            for path, final in zip(
                written, (sym, superfx_sym, engine_sym), strict=True
            ):
                correct_lines(path, game)
                _publish(path, final, stamp)
    return BuildResult(
        version=version_id,
        output_path=rom,
        symbols_path=sym if symbols else None,
        superfx_symbols_path=superfx_sym if symbols else None,
        engine_symbols_path=engine_sym if symbols else None,
    )


def _publish(written: Path, final: Path, stamp: int) -> None:
    """Move the finished symbol file ``written`` to ``final`` in one step,
    dated ``stamp``, the build's start: a source edited after that is newer."""
    os.utime(written, ns=(stamp, stamp))
    os.replace(written, final)


_MISSING = re.compile(r"Efile_not_found\): File '([^']+)' wasn't found")


def files_read(version_id: str, src_dir: Path, output_dir: Path) -> set[str]:
    """Every file a build of ``version_id`` reads from the assets root, as the
    ``incbin`` names it: each pass run over an empty assets root, with what
    asar reports missing collected. The build's own blobs are left out, and
    the source's defaults (:data:`DEFAULTS`) are on the include path.

    asar names every missing file of a pass, not only the first, so this is
    the source's own answer, conditionals and macros included.
    """
    info = rom_version(version_id)
    game = _game(src_dir)
    output_dir = output_dir.resolve()
    asar = asar_binary()
    found: set[str] = set()
    with (
        build_lock(output_dir),
        _blobs(output_dir) as blobs,
        tempfile.TemporaryDirectory(dir=output_dir) as nothing,
    ):
        empty = Path(nothing)
        independent, ordered = _passes(
            info,
            game,
            [empty, empty / "SPC700", blobs, game / DEFAULTS],
            blobs,
            output_dir / info.output_name,
            None,
            None,
        )
        for step in [*independent, ordered[0]]:
            try:
                run_asar(
                    asar,
                    ["--error-limit=100000", *step.args],
                    cwd=game,
                    log_dir=output_dir,
                )
            except AsarError as error:
                if error.log_path is None:
                    raise
                found |= set(
                    _MISSING.findall(error.log_path.read_text(encoding="utf-8"))
                )
    return found - BLOB_FILES


def build_rom(
    version_id: str,
    src_dir: Path = SRC_DIR,
    assets_dir: Path = ASSETS_DIR,
    output_dir: Path = BUILD_DIR,
    on_progress: Callable[[str], None] | None = None,
    symbols: bool = False,
    stage: bool | None = None,
    features: Iterable[str] = (),
    patches: Sequence[Path] = (),
    level_settings: Iterable[LevelSettings] = (),
    workers: int = WORKERS,
) -> BuildResult:
    """Compile ``assets_dir``'s compressed files, then assemble
    ``version_id`` from ``src_dir`` into ``output_dir``.

    ``src_dir`` holds :data:`GAME_FOLDER` and :data:`GLOBAL_FOLDER`;
    ``assets_dir`` is an extracted assets root (:mod:`yi_tools.assets`). The
    compiled streams are cached in ``output_dir``
    (:func:`yi_tools.packed.compile_assets`), and the passes search them before
    ``assets_dir``. A failed pass raises :class:`~yi_tools.asar.AsarError` and
    leaves its output in ``output_dir``'s failure log. ``symbols`` also writes
    the three WLA symbol files (:func:`symbols_path`, :func:`superfx_symbols_path`,
    :func:`engine_symbols_path`).

    A build stages, from local copies (:mod:`yi_tools.staging`) leaving the
    same files in ``output_dir``, where that is faster, unless ``stage``
    forces it on or off.

    ``features`` are the ids of the features to build in, refused by
    :func:`yi_tools.features.checked` if they cannot be built together.

    ``patches`` are patch files, assembled in that order at the end of the
    main pass (:mod:`yi_tools.patches`).

    ``level_settings`` are the levels' Advanced level settings
    (:mod:`yi_tools.advanced_level_settings`), refused by name when that
    feature is not among ``features`` or the cartridge cannot carry them;
    with the feature on, these or else the source's own are refused by name
    when a graphics slot names an added file the source does not declare
    (:func:`yi_tools.advanced_level_settings.check_declared`).

    With Custom tiles on, the source's declaration
    (:func:`yi_tools.custom_tiles.read`) is refused by name before anything
    runs.

    ``workers`` is how many independent passes :func:`assemble` runs at once.
    """
    rom_version(version_id)
    held = checked(features)
    applied = checked_patches(patches)
    settings = checked_settings(level_settings)
    if settings and not ADVANCED_LEVEL_SETTINGS.on(held):
        raise SettingsError(
            f"levels {', '.join(f'${one.level:02X}' for one in settings)} have "
            f"settings, which only a build with {ADVANCED_LEVEL_SETTINGS.name} "
            f"on carries"
        )
    _game(src_dir)
    if ADVANCED_LEVEL_SETTINGS.on(held):
        # Given settings replace the source's; a slot naming an added number
        # no record declares reads a gap row, or past the rows.
        check_declared(settings or read_settings(src_dir), added(src_dir, held))
    if CUSTOM_TILES.on(held):
        # The assembly checks only the room; the rest is refused here by name.
        read_custom_tiles(src_dir)
    if not assets_dir.is_dir():
        raise AsarError(f"no assets at {assets_dir} -- extract them from the cart")
    output_dir = output_dir.resolve()
    with (
        build_lock(output_dir, on_progress) as stamp,
        scratch(
            staging_would_help(src_dir, assets_dir, output_dir)
            if stage is None
            else stage,
            on_progress,
        ) as root,
    ):
        if root is None:
            compiled = compile_assets(
                src_dir, assets_dir, output_dir, on_progress, held
            )
            result, layout, text = _lay_out_and_assemble(
                version_id,
                src_dir,
                assets_dir,
                output_dir,
                compiled,
                on_progress,
                symbols,
                held,
                applied,
                settings,
                workers,
            )
        else:
            result, compiled, layout, text = _staged_build(
                version_id,
                src_dir,
                assets_dir,
                output_dir,
                root,
                stamp,
                on_progress,
                symbols,
                held,
                applied,
                settings,
                workers,
            )
    result.compiled = compiled
    result.features = held
    result.level_layout = layout[0] if layout else None
    result.strings_layout = text
    result.patches = tuple(patch.id for patch in applied)
    return result


def _defines(
    features: tuple[str, ...], patches: Sequence[Patch]
) -> tuple[tuple[str, str], ...]:
    """Every pass's defines: the features', and the hook's switch when there
    are patches."""
    return build_defines(features) + ((HOOK_DEFINE,) if patches else ())


def _lay_out_and_assemble(
    version_id: str,
    src_dir: Path,
    assets_dir: Path,
    output_dir: Path,
    compiled: Compiled,
    on_progress: Callable[[str], None] | None,
    symbols: bool,
    features: tuple[str, ...],
    patches: Sequence[Patch],
    settings: tuple[LevelSettings, ...],
    workers: int,
) -> tuple[BuildResult, tuple[Plan, Path] | None, Placement]:
    """What :func:`build_rom` does after the compile step: place the text and
    the level files, write the patches and the levels' settings, and
    assemble. The include roots these write go ahead of the compile cache and
    the assets root."""
    text, text_root = lay_out_strings(src_dir, output_dir, features)
    layout = lay_out(
        src_dir, assets_dir, output_dir, features, text.claim, compiled.room
    )
    patch_dir = write_patch_dir(output_dir, patches)
    removed = write_removal(src_dir, output_dir, features)
    records = write_records(output_dir, settings)
    written = [patch_dir, text_root, layout[1] if layout else None, removed, records]
    result = assemble(
        version_id,
        src_dir,
        [*(root for root in written if root is not None), compiled.root, assets_dir],
        output_dir,
        on_progress,
        symbols,
        _defines(features, patches),
        patch_dir,
        workers,
    )
    return result, layout, text


def _staged_build(
    version_id: str,
    src_dir: Path,
    assets_dir: Path,
    output_dir: Path,
    root: Path,
    stamp: int,
    on_progress: Callable[[str], None] | None,
    symbols: bool,
    features: tuple[str, ...],
    patches: Sequence[Patch],
    settings: tuple[LevelSettings, ...],
    workers: int,
) -> tuple[BuildResult, Compiled, tuple[Plan, Path] | None, Placement]:
    """:func:`build_rom` over copies in ``root``, with its products copied
    back to ``output_dir``, the symbol files dated ``stamp``. The text's and
    the level layout and the patches are written beside the staged build and
    read there."""
    src, assets, out = root / "src", root / "assets", root / "build"
    kept = compiled_dir(features)
    cache = output_dir / kept
    with ThreadPoolExecutor(3) as pool:
        list(
            pool.map(
                lambda pair: copy_tree(*pair),
                [(src_dir, src), (assets_dir, assets), (cache, out / kept)],
            )
        )
    copied = time.time()
    shown = {
        str(src): str(src_dir),
        str(assets): str(assets_dir),
        str(out): str(output_dir),
    }

    def real(text: str) -> str:
        for staged, home in shown.items():
            text = text.replace(staged, home)
        return text

    def unstaged(error: AsarError) -> AsarError:
        log = None
        if error.log_path is not None and error.log_path.is_file():
            log = output_dir / error.log_path.name
            log.write_text(
                real(error.log_path.read_text(encoding="utf-8")),
                encoding="utf-8",
                newline="\n",
            )
        return type(error)(real(str(error)), log)

    try:
        compiled = compile_assets(src, assets, out, on_progress, features)
    except AsarError as error:
        raise unstaged(error) from None
    finally:
        _copy_back(out / kept, cache, copied)
    try:
        result, layout, text = _lay_out_and_assemble(
            version_id,
            src,
            assets,
            out,
            compiled,
            on_progress,
            symbols,
            features,
            patches,
            settings,
            workers,
        )
    except AsarError as error:
        raise unstaged(error) from None
    rom = output_path(version_id, output_dir)
    shutil.copyfile(result.output_path, rom)
    result.output_path = rom
    if symbols:
        result.symbols_path = symbols_path(version_id, output_dir)
        result.superfx_symbols_path = superfx_symbols_path(version_id, output_dir)
        result.engine_symbols_path = engine_symbols_path(version_id, output_dir)
        for final, staged in (
            (result.symbols_path, symbols_path(version_id, out)),
            (result.superfx_symbols_path, superfx_symbols_path(version_id, out)),
            (result.engine_symbols_path, engine_symbols_path(version_id, out)),
        ):
            part = final.with_name(f".{final.name}.part")
            shutil.copyfile(staged, part)
            _publish(part, final, stamp)
    compiled.root = cache
    return result, compiled, layout, text


def _copy_back(staged: Path, cache: Path, since: float) -> None:
    """Bring home the staged compile cache's files written after ``since``,
    each with its modification time, which the cache's record names."""
    for path in staged.rglob("*"):
        if path.is_file() and path.stat().st_mtime > since:
            home = cache / path.relative_to(staged)
            home.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, home)
