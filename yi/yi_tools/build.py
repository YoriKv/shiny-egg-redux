"""Assemble one release from a source tree and an assets tree.

A build first compiles the assets root's compressed files into the streams the
source ``incbin``\\ s (:func:`yi_tools.packed.compile_assets`), into a cache in
the output directory that the passes search ahead of the assets root, then
runs the passes. ``Global/AssembleFile.asm`` is a dispatcher selected by
``--define FileType``, and a ROM takes twenty-three passes over it:

==========  ========  ========================================================
pass        FileType  what it does
==========  ========  ========================================================
init        ``0``     lays down the ROM, ``--fix-checksum=on``
SuperFX     ``5``     assembles the GSU program to ``SuperFX/SuperFXCode_YI.bin``
SPC700 x20  ``4``     the sound engine, seven sample banks and twelve music
                      blocks, each to a ``.bin``
main        ``1``     the game, which incbins those blobs and the assets, and
                      the header checksum
==========  ========  ========================================================

The first twenty-two write twenty-two different files and read none of each
other's, so they run ``workers`` at a time, :data:`WORKERS` unless a caller
says fewer; the main pass patches the ROM after them.
:data:`PASSES` is the table.

asar corrects the header checksum of a ROM whose checksum was right before the
pass, which init's ``--fix-checksum=on`` makes it. The framework's other passes
are skipped: its finalize (``2``) and checksum (``3``) passes change no byte,
and the SuperFX carries no firmware for ``6`` to name.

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
With MSU-1 data on, the data file is laid out first, with Expandable
graphics' added files as its parts (:func:`yi_tools.added_graphics.parts`), and
its stamp and the files' offsets written on the include path; with custom-audio
and song sets, it is laid out again once the sets are placed, their streams after
the graphics (:func:`_msu_file`), and its stamp written again before the final
assembly. The file is written beside the ROM once the passes succeed
(:mod:`yi_tools.msu`). With it off, a file an earlier build left there is
removed. With MSU-1 music on, the tracks' table is written on the include
path, and the track files beside the ROM once the passes succeed
(:mod:`yi_tools.msu_music`); without it, those an earlier build left are
removed. A build given none is the
stock cartridge, which is all the gate ever assembles.

**Patches are asked for, never implied.** ``patches`` are the paths of a
build's own asar patches (:mod:`yi_tools.patches`), refused by name before
asar runs for a bad or repeated id or a freespace directive. They are copied
with the list the hook includes into the output directory, on the include
path, and :data:`~yi_tools.patches.HOOK_DEFINE` goes to every pass; for a
level or game-mode patch the hook sites it needs are switched on by a fragment
written there too (:mod:`yi_tools.patch_hooks`). The GSU program's labels
and patch freespace are written beside the list before the main pass runs
(:mod:`yi_tools.superfx_exports`). With Advanced level Yoshi settings on, an
image in which a patch broke a read of a mode's number is refused
(:func:`_patches_check`).

**The SuperFX pass always writes its symbol file**, beside the blobs unless
``symbols`` asks for it: the main pass's ``FXCODE_`` and ``FXDATA_`` labels
are written from it, beside the blobs, once the pass is done
(:mod:`yi_tools.superfx_exports`).

**With custom-audio on**, the build first assembles itself in the cartridge's
audio layout, and with song sets once more in the planned one, to read its
audio tables (:func:`_plan_audio`). Both assemblies stay in the output
directory and are reused while the inputs that decide those tables are
unchanged (:mod:`yi_tools.kept_assembly`), and what this process read of them
is kept in memory for as long.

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
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING

from yi_tools import (
    added_graphics,
    advanced_title_screen_settings,
    audio,
    audio_plan,
    kept_assembly,
    layer1_changer,
    sprite_graphics_changer,
)
from yi_tools.advanced_level_settings import (
    LevelSettings,
    SettingsError,
    check_built,
    check_declared,
    check_yoshi_modes,
    write_records,
)
from yi_tools.advanced_level_settings import checked as checked_settings
from yi_tools.advanced_level_settings import read as read_settings
from yi_tools.advanced_level_yoshi_settings import check_reads
from yi_tools.asar import AsarError, asar_binary, run_asar
from yi_tools.assets import upgrade as upgrade_assets
from yi_tools.audio import Tables
from yi_tools.audio_plan import Need
from yi_tools.audio_plan import Plan as AudioPlan
from yi_tools.build_lock import build_lock
from yi_tools.build_outputs import (
    engine_symbol_file,
    engine_symbols_path,
    output_path,
    superfx_symbols_path,
    symbol_files,
    symbols_path,
)
from yi_tools.cartridge_ram import STOCK_RAM, ram_defines
from yi_tools.custom_songs import (
    ADDED_SETTINGS,
    CustomSongError,
    only_track,
    read_sets,
    spelled,
    track_slot,
)
from yi_tools.custom_songs import checked as checked_songs
from yi_tools.custom_songs import read_folder as read_songs
from yi_tools.custom_sprites import (
    CustomSprite,
    CustomSpriteError,
    check_command_sprites,
    patch_entries,
    with_stand_ins,
    write_rows,
)
from yi_tools.custom_tiles import read as read_custom_tiles
from yi_tools.features import (
    ADVANCED_LEVEL_SETTINGS,
    ADVANCED_LEVEL_YOSHI_SETTINGS,
    ADVANCED_TITLE_SCREEN_SETTINGS,
    CUSTOM_AUDIO,
    CUSTOM_SPRITES,
    CUSTOM_TILES,
    MSU1,
    MSU1_MUSIC,
    build_defines,
    checked,
    checked_ram,
)
from yi_tools.item_locks import read_locks, write_defines
from yi_tools.level_data import built_levels
from yi_tools.level_layout import TAILS, Plan, lay_out, tail_name, tail_spans
from yi_tools.msu import MsuFile, Part, write_beside, write_stamp
from yi_tools.msu import lay_out as lay_out_msu
from yi_tools.msu_music import Track, check_files, place_files, write_table
from yi_tools.msu_music import tracks as music_tracks
from yi_tools.packed import (
    ENCODERS,
    Compiled,
    added,
    compile_assets,
    compiled_dir,
    expandable,
    stock_lengths,
    warm,
    write_removal,
)
from yi_tools.patch_hooks import write_hooks
from yi_tools.patches import HOOK_DEFINE, Patch, write_patch_dir
from yi_tools.patches import check_built as check_built_patches
from yi_tools.patches import checked as checked_patches

# At home in yi_tools.paths; named here too for the callers that read them
# from this module.
from yi_tools.paths import ASSETS_DIR as ASSETS_DIR
from yi_tools.paths import BUILD_DIR as BUILD_DIR
from yi_tools.paths import DEFAULTS as DEFAULTS
from yi_tools.paths import (
    GAME_FOLDER,
    GLOBAL_FOLDER,
    relative_or_absolute,
)
from yi_tools.paths import SRC_DIR as SRC_DIR
from yi_tools.progress import Meter, Say, share_of
from yi_tools.rom_map import rom_offset
from yi_tools.rom_versions import RomVersion
from yi_tools.rom_versions import version as rom_version
from yi_tools.sprite_bases import checked as checked_sprites
from yi_tools.staging import copy_tree, scratch, staging_would_help
from yi_tools.strings_layout import Placement
from yi_tools.strings_layout import lay_out as lay_out_strings
from yi_tools.superfx_exports import LINKS_FILE, exported_labels, write_exports
from yi_tools.symbol_lines import correct_lines
from yi_tools.symbols import SymbolFile, load_symbol_file
from yi_tools.yoshi_modes import YoshiModesError
from yi_tools.yoshi_modes import read_tree as read_yoshi_modes

# yi_tools.audio_songs is imported where it is used: it brings the song
# compiler with it, which whatever loads this module, the emulator child among
# them, would wait for.
if TYPE_CHECKING:
    from yi_tools.audio_songs import Placed, PreparedSet, Stock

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
    # The music blocks (yi_tools.audio_source writes them).
    *(
        f"SPC700/Music/Block{block}"
        for block in (
            "04",
            "07",
            "0A",
            "0D",
            "10",
            "13",
            "1C",
            "1F",
            "28",
            "2E",
            "34",
            "3A",
        )
    ),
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
    #: The cartridge RAM it declares, in KB.
    cartridge_ram: int = STOCK_RAM
    #: Where the level files went, for a build with Expandable levels on.
    level_layout: Plan | None = None
    #: Where the intro story, the ending and the credits went.
    strings_layout: Placement | None = None
    #: The ids of the patches it was built with, in apply order.
    patches: tuple[str, ...] = ()
    #: The custom sprites it was built with.
    sprites: tuple[CustomSprite, ...] = ()
    #: The sprites whose rows it wrote: :attr:`sprites` and the stand-ins of
    #: the sprite patches for stock IDs none of them holds
    #: (:func:`yi_tools.custom_sprites.with_stand_ins`).
    rows: tuple[CustomSprite, ...] = ()
    #: Where audio RAM's pieces went, for a build with custom-audio on.
    audio_plan: AudioPlan | None = None
    #: The song sets it was built with, placed, and the bytes of bank
    #: ``$50``'s tail they took of those left free
    #: (:mod:`yi_tools.audio_songs`).
    sets: tuple[Placed, ...] = ()
    song_room: tuple[int, int] | None = None
    #: The MSU-1 data file beside the ROM, and the file laid out, its parts'
    #: offsets by name, for a build with MSU-1 data on.
    msu_path: Path | None = None
    msu: MsuFile | None = None
    #: The MSU-1 tracks, each with its file beside the ROM, for a build with
    #: MSU-1 music on (:mod:`yi_tools.msu_music`).
    tracks: tuple[Track, ...] = ()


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
        (root / "SPC700" / "Music").mkdir(parents=True)
        yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)


#: About the seconds each stage of a build takes, for its progress
#: (:func:`_meter`): the copy a staged build makes; every graphics file
#: compressed as small as it can be by one interpreter, or into the cartridge's
#: streams, and the compile step with a cache; an audio layout planned from an
#: assembly made for it and from the one kept; and the assembly.
COPY_SECONDS = 2.0
SMALLEST_SECONDS, STOCK_STREAMS_SECONDS, CACHED_SECONDS = 60.0, 1.5, 0.4
AUDIO_SECONDS, KEPT_AUDIO_SECONDS = 5.0, 0.5
ASSEMBLE_SECONDS = 4.2

#: What planning the audio layout says: without song sets, and each step with
#: them.
_AUDIO_LINE = "Custom music: arranging the sound memory"
_AUDIO_LINES = (
    "Custom music, step 1 of 2: measuring the game's own sounds",
    "Custom music, step 2 of 2: fitting your songs",
)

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
    #: The build step a person would know the pass as, shared by the sound
    #: passes: the engine, the sample banks and the music blocks.
    step: str
    #: The source assembled on its own to a blob, from the game folder and
    #: without ``.asm``, given as ``PathToFile``; ``None`` for a pass that
    #: writes the ROM.
    source: str | None = None
    #: asar options of the pass's own, ahead of everything else.
    options: tuple[str, ...] = ()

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


#: The twenty-three passes, in the order they are listed and started: the main
#: one, last, patches the ROM once the others are done.
PASSES = (
    Pass("init", 0, "init", options=("--fix-checksum=on",)),
    Pass(SUPERFX_SOURCE, 5, "superfx", SUPERFX_SOURCE, ("--no-title-check",)),
    *(
        Pass(source, 4, "sound", source, ("--no-title-check",))
        for source in SPC_SOURCES
    ),
    Pass("main", 1, "game"),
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
) -> tuple[list[_Run], _Run]:
    """:data:`PASSES` as runs: the ones that run side by side, then the main
    one. ``defines`` go to every one: a pass that reads none of them ignores
    them."""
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

    *independent, main = map(run, PASSES)
    return independent, main


def _game(src_dir: Path) -> Path:
    game = (src_dir / GAME_FOLDER).resolve()
    if not (game / ENTRY).is_file():
        raise AsarError(f"{src_dir} is not a source root: no {GAME_FOLDER}/{ENTRY}")
    return game


#: Refuses an assembled image, given with the SuperFX pass's symbols.
type Check = Callable[[bytes, SymbolFile], None]


def assemble(
    version_id: str,
    src_dir: Path,
    asset_dirs: Sequence[Path],
    output_dir: Path,
    on_progress: Say | None = None,
    symbols: bool = False,
    defines: Sequence[tuple[str, str]] = (),
    patch_dir: Path | None = None,
    workers: int = WORKERS,
    check: Check | None = None,
    *,
    for_audio: bool = False,
) -> BuildResult:
    """Run the twenty-three passes over ``src_dir`` with the game data in
    ``asset_dirs``, searched in that order, each also through its
    ``SPC700/`` folder (where the sample banks' ``Samples/`` paths start).
    ``defines`` are asar defines, as ``(name, value)``, given to every pass.
    The SuperFX pass's labels are linked into the main pass, and a build's
    patch directory, ``patch_dir``, gets its exports, between the two
    (:mod:`yi_tools.superfx_exports`). ``workers``
    independent passes run at once.

    ``check`` is given the image and the SuperFX pass's symbols once every
    pass is done; what it raises leaves no ROM and no symbol file.

    ``for_audio`` leaves the symbol files' lines as asar wrote them, for a ROM
    only its audio tables are read from.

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
            check,
            for_audio,
        )


#: What the assembly says, by its stages, and about the seconds each takes.
_ASSEMBLY_LINES = {
    "sound": "Assembling the cartridge: sound and effects",
    "game": "Assembling the cartridge: levels and game code",
}
_ASSEMBLY_WEIGHTS = {"sound": 0.6, "game": 2.8}


def _assemble(
    version_id: str,
    src_dir: Path,
    asset_dirs: Sequence[Path],
    output_dir: Path,
    stamp: int,
    on_progress: Say | None,
    symbols: bool,
    defines: Sequence[tuple[str, str]],
    patch_dir: Path | None,
    workers: int,
    check: Check | None,
    for_audio: bool,
) -> BuildResult:
    """:func:`assemble` with ``output_dir``'s lock held since ``stamp``.

    The SuperFX and sound engine symbol files' lines are corrected on a thread
    beside the main pass, the main pass's own after it, and nothing is
    published until every pass and every file is done."""
    meter = Meter(on_progress, _ASSEMBLY_WEIGHTS)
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
        independent, main = _passes(
            info,
            game,
            [*includes, blobs, game / DEFAULTS],
            blobs,
            rom,
            written[0] if symbols else None,
            exported,
            defines,
            engine_sym=written[2] if symbols else None,
        )

        def run(step: _Run) -> None:
            run_asar(asar, step.args, cwd=game, log_dir=output_dir)

        def say(stage: str) -> None:
            meter.at(stage, _ASSEMBLY_LINES[stage])

        say("sound")
        # The first failure raises out of here.
        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(run, independent))
        write_exports(exported, blobs, patch_dir)
        say("game")
        with _corrector(symbols and not for_audio, game) as correct:
            for path in written[1:]:
                correct(path)
            run(main)
            correct(written[0])
            _check_written(rom, info, output_dir, written if symbols else ())
        if check is not None:
            try:
                check(rom.read_bytes(), load_symbol_file(exported))
            except BaseException:
                rom.unlink()
                raise
        if symbols:
            for path, final in zip(
                written, (sym, superfx_sym, engine_sym), strict=True
            ):
                _publish(path, final, stamp)
    return BuildResult(
        version=version_id,
        output_path=rom,
        symbols_path=sym if symbols else None,
        superfx_symbols_path=superfx_sym if symbols else None,
        engine_symbols_path=engine_sym if symbols else None,
    )


@contextmanager
def _corrector(on: bool, game: Path) -> Iterator[Callable[[Path], None]]:
    """What has a finished symbol file's lines corrected
    (:func:`yi_tools.symbol_lines.correct_lines`) on a thread beside the
    block, one file at a time; nothing unless ``on``. The block ends once all
    are done, and what one raised is raised then, unless the block itself
    raised."""
    if not on:
        yield lambda _path: None
        return
    corrected: list[Future] = []
    with ThreadPoolExecutor(1) as pool:
        yield lambda path: corrected.append(pool.submit(correct_lines, path, game))
    for one in corrected:
        one.result()


def _check_written(
    rom: Path, info: RomVersion, output_dir: Path, symbols: Sequence[Path]
) -> None:
    """Refuse a ROM or one of its ``symbols`` files that asar left out, and a
    ROM of another size than the release's."""
    # A Windows process holding a handle on the output folder (Explorer, an
    # editor) lets asar exit cleanly with nothing written.
    if not rom.is_file():
        raise AsarError(
            f"asar reported success but wrote nothing at {rom} -- is "
            f"something holding {output_dir} open?"
        )
    # asar grows the image rather than refusing to place something past its
    # end.
    if (size := rom.stat().st_size) != info.size:
        raise AsarError(f"{rom.name} is {size:,} bytes; {info.label} is {info.size:,}")
    if not all(path.is_file() for path in symbols):
        raise AsarError(f"asar reported success but wrote no symbols beside {rom}")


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
        independent, main = _passes(
            info,
            game,
            [empty, empty / "SPC700", blobs, game / DEFAULTS],
            blobs,
            output_dir / info.output_name,
            None,
            None,
        )
        # The SuperFX pass fails over no assets and writes no symbols, so the
        # main pass gets no links; the labels it then misses name no file.
        (blobs / LINKS_FILE).touch()
        for step in [*independent, main]:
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
    on_progress: Say | None = None,
    symbols: bool = False,
    stage: bool | None = None,
    features: Iterable[str] = (),
    patches: Sequence[Path] = (),
    level_settings: Iterable[LevelSettings] = (),
    workers: int = WORKERS,
    sprites: Iterable[CustomSprite] = (),
    music: Path | None = None,
    cartridge_ram: int = STOCK_RAM,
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
    main pass (:mod:`yi_tools.patches`), refused by name when a level patch
    is for a level the build does not have, and when a level of
    ``assets_dir`` places a new command sprite no sprite patch among them
    targets (:func:`yi_tools.custom_sprites.check_command_sprites`).

    ``level_settings`` are the levels' Advanced level settings
    (:mod:`yi_tools.advanced_level_settings`), refused by name when that
    feature is not among ``features``, the cartridge cannot carry them or
    they name a level the build does not have;
    with the feature on, these or else the source's own are refused by name
    when a graphics slot names an added file the source does not declare
    (:func:`yi_tools.advanced_level_settings.check_declared`), and when a
    level names a Yoshi mode the source does not have. With the feature on and
    Advanced level Yoshi settings off, a level naming one and a mode the source
    adds are refused.

    With Advanced title screen settings on, the source's title tile slots
    are refused by slot when the title cannot load a file
    (:func:`yi_tools.advanced_title_screen_settings.check`).

    The source's Sprite Graphics Changers are refused by ID when the build
    cannot carry them (:func:`yi_tools.sprite_graphics_changer.check`); with
    Custom sprites on, a level may place one without a sprite patch. So are its
    Graphic/Palette Changers with files or a palette of their own
    (:func:`yi_tools.layer1_changer.check`).

    With Custom tiles on, the source's declaration
    (:func:`yi_tools.custom_tiles.read`) is refused by name before anything
    runs.

    ``workers`` is how many independent passes :func:`assemble` runs at once.

    ``sprites`` are the custom sprites (:mod:`yi_tools.custom_sprites`),
    which only a build with custom-sprites on carries: refused by name
    before anything runs without it, and when one cannot be built. Their
    rows are derived from ``src_dir``'s tables and the sprite patches among
    ``patches``. A sprite patch for a stock sprite's ID none of them holds
    is built as if one that is its own base held it, with the feature or
    without; one for a stub none holds is refused by name.

    ``music`` is a music folder of songs and song sets
    (:mod:`yi_tools.custom_songs`). A set only a build with custom-audio on
    carries: its songs are compiled before anything is assembled, placed
    together and written as its upload stream (:mod:`yi_tools.audio_songs`),
    refused by name when they cannot be. A set with a track only a build with
    MSU-1 music on carries, custom-audio or not when the track is all it has:
    the table is written before anything is assembled, the track files beside
    the ROM once the passes succeed (:mod:`yi_tools.msu_music`); a build
    without it removes those an earlier build left. A song or a track no set
    plays builds nothing. The folder's locks of the pause menu's items, by
    music ID (:mod:`yi_tools.item_locks`), every build carries.

    ``cartridge_ram`` is the cartridge RAM the ROM declares, in KB
    (:mod:`yi_tools.cartridge_ram`), refused by name when one of
    ``features`` needs more.

    ``on_progress`` hears one job: each line a
    :class:`~yi_tools.progress.Progress` with the share of it behind. Each
    is said once, but for the count of files compressed and custom audio's,
    said again as their share grows.
    """
    rom_version(version_id)
    # Before anything reads the root: one of an older layout is brought
    # forward rather than refused.
    upgrade_assets(assets_dir)
    held = checked(features)
    checked_ram(cartridge_ram, held)
    sprites = tuple(sprites)
    if sprites and not CUSTOM_SPRITES.on(held):
        names = ", ".join(sorted(sprite.filename for sprite in sprites))
        raise CustomSpriteError(
            f"{names}: a custom sprite is carried only by a build with "
            f"{CUSTOM_SPRITES.name} on"
        )
    applied = checked_patches(patches)
    check_built_patches(applied, held)
    settings = checked_settings(level_settings)
    customs = checked_sprites(sprites, src_dir)
    patch_entries(customs, applied)
    rowed = with_stand_ins(customs, applied)
    if settings and not ADVANCED_LEVEL_SETTINGS.on(held):
        raise SettingsError(
            f"levels {', '.join(f'${one.level:02X}' for one in settings)} have "
            f"settings, which only a build with {ADVANCED_LEVEL_SETTINGS.name} "
            f"on carries"
        )
    check_built(settings, held)
    _game(src_dir)

    @cache
    def declared() -> tuple[added_graphics.AddedFile, ...]:
        # Read where first needed: what is refused ahead of it still is.
        return added(src_dir, held)

    # Read once an edited changer or a title slot names a stock file.
    lengths = stock_lengths(src_dir, assets_dir, held)
    if ADVANCED_LEVEL_SETTINGS.on(held):
        # Given settings replace the source's; a slot naming an added number
        # no record declares reads a gap row, or past the rows.
        given = settings or read_settings(src_dir)
        check_declared(given, declared())
        modes = len(read_yoshi_modes(src_dir)[1])
        if ADVANCED_LEVEL_YOSHI_SETTINGS.on(held):
            check_yoshi_modes(given, modes)
        else:
            check_yoshi_modes(given, None)
            if modes:
                raise YoshiModesError(
                    f"the project has {modes} added Yoshi modes, which only a build "
                    f"with {ADVANCED_LEVEL_YOSHI_SETTINGS.name} on carries"
                )
    if CUSTOM_TILES.on(held):
        # The assembly checks only the room; the rest is refused here by name.
        read_custom_tiles(src_dir)
    changers = sprite_graphics_changer.read(src_dir)
    sprite_graphics_changer.check(changers, held, declared(), applied)
    layer1_changer.check(
        layer1_changer.read(src_dir),
        held,
        declared(),
        applied,
        lengths,
    )
    rom = output_path(version_id, output_dir.resolve())
    sets, tracks = _music(music, held, src_dir, rom)
    locks = {} if music is None else read_locks(music)
    if not assets_dir.is_dir():
        raise AsarError(f"no assets at {assets_dir} -- extract them from the cart")
    if ADVANCED_TITLE_SCREEN_SETTINGS.on(held):
        # The asm loads whatever a slot names; what would not fit is refused here.
        advanced_title_screen_settings.check(
            advanced_title_screen_settings.read(src_dir),
            held,
            declared(),
            lengths,
        )
    graphics = None
    if MSU1.on(held):
        in_file = declared() if added_graphics.in_file(held) else ()
        graphics = added_graphics.parts(in_file, assets_dir)
    check_command_sprites(
        assets_dir,
        built_levels(held),
        applied,
        sprite_graphics_changer.changers(
            sprite_graphics_changer.in_force(
                changers, sprite_graphics_changer.patched_ids(applied)
            )
        )
        if CUSTOM_SPRITES.on(held)
        else None,
    )
    job = _Job(
        version_id=version_id,
        symbols=symbols,
        features=held,
        patches=applied,
        settings=settings,
        workers=workers,
        sprites=rowed,
        sets=sets,
        graphics=graphics,
        tracks=tracks,
        locks=locks,
        cartridge_ram=cartridge_ram,
    )
    output_dir = output_dir.resolve()
    if stage is None:
        stage = staging_would_help(src_dir, assets_dir, output_dir)
    with build_lock(output_dir, on_progress) as stamp:
        meter = _meter(on_progress, output_dir, held, stage, bool(sets))
        copying = meter.within("copy") if stage else None
        with scratch(stage, copying) as root:
            files = check_files(tracks)
            if root is None:
                compiled = compile_assets(
                    src_dir, assets_dir, output_dir, meter.within("compile"), held
                )
                result, layout, text = _lay_out_and_assemble(
                    job,
                    src_dir,
                    assets_dir,
                    output_dir,
                    output_dir,
                    compiled,
                    meter,
                )
            else:
                result, compiled, layout, text = _staged_build(
                    job, src_dir, assets_dir, output_dir, root, stamp, meter
                )
            result.msu_path = write_beside(result.output_path, result.msu)
            place_files(result.output_path, tracks, files)
            result.tracks = tracks
    result.compiled = compiled
    result.features = held
    result.cartridge_ram = cartridge_ram
    result.level_layout = layout[0] if layout else None
    result.strings_layout = text
    result.patches = tuple(patch.id for patch in applied)
    result.sprites = customs
    result.rows = rowed
    return result


def _meter(
    on_progress: Say | None,
    output_dir: Path,
    features: tuple[str, ...],
    staged: bool,
    sets: bool,
) -> Meter:
    """The stages of a build into ``output_dir``, as :func:`build_rom` runs
    them. Whether a kept audio assembly serves is known only once its key is,
    so one that is there is taken to."""
    stages = {"copy": COPY_SECONDS} if staged else {}
    if warm(output_dir, features):
        stages["compile"] = CACHED_SECONDS
    elif expandable(features):
        stages["compile"] = SMALLEST_SECONDS / ENCODERS
    else:
        stages["compile"] = STOCK_STREAMS_SECONDS
    if CUSTOM_AUDIO.on(features):
        for name in (AUDIO_STAND_IN_DIR, AUDIO_PLANNED_DIR)[: 2 if sets else 1]:
            kept = kept_assembly.holds_one(output_dir / name)
            stages[name] = KEPT_AUDIO_SECONDS if kept else AUDIO_SECONDS
    stages["assemble"] = ASSEMBLE_SECONDS
    return Meter(on_progress, stages)


def _music(
    music: Path | None, features: tuple[str, ...], src_dir: Path, rom: Path
) -> tuple[tuple[PreparedSet, ...], tuple[Track, ...]]:
    """The sets of the music folder ``music`` with AddmusicK songs, compiled,
    refused by name without custom-audio; and the tracks of the ROM at
    ``rom`` that its sets play, refused by name without MSU-1 music, and a
    set of a track alone on an added music ID without custom-audio."""
    if music is None:
        return (), ()
    from yi_tools import audio_songs

    sets = read_sets(music)
    songs = checked_songs(read_songs(music), sets)
    by_id = {song.id: song for song in songs}
    recorded = tuple(one for one in sets if track_slot(one, by_id) is not None)
    on_chip = tuple(one for one in sets if not only_track(one, by_id))
    for held, feature, what in (
        (on_chip, CUSTOM_AUDIO, "a song set"),
        (recorded, MSU1_MUSIC, "a song set with a track"),
    ):
        if held and not feature.on(features):
            raise CustomSongError(
                f"{', '.join(one.filename for one in held)}: {what} is carried "
                f"only by a build with {feature.name} on"
            )
    if not CUSTOM_AUDIO.on(features):
        # A set with AddmusicK songs needs it already.
        for one in recorded:
            if added := [s for s in one.settings if s in ADDED_SETTINGS]:
                raise CustomSongError(
                    f"{one.filename}: {spelled(added[0])} is an added music ID, "
                    f"which only a build with {CUSTOM_AUDIO.name} on carries"
                )
    return (
        audio_songs.prepare(music, songs, on_chip),
        music_tracks(music, songs, sets, rom, src_dir),
    )


def _defines(
    features: tuple[str, ...],
    patches: Sequence[Patch],
    cartridge_ram: int,
) -> tuple[tuple[str, str], ...]:
    """Every pass's defines: the features', the cartridge RAM's when it is
    not the original's, and the hook's switch when there are patches."""
    given = build_defines(features) + ram_defines(cartridge_ram)
    return given + ((HOOK_DEFINE,) if patches else ())


@dataclass(frozen=True)
class _Job:
    """What :func:`build_rom` was asked to build, checked: the same for a
    staged build, which changes only the paths."""

    version_id: str
    #: Whether the symbol files are asked for.
    symbols: bool
    features: tuple[str, ...]
    patches: Sequence[Patch]
    settings: tuple[LevelSettings, ...]
    #: How many independent passes run at once.
    workers: int
    #: The custom sprites whose rows are written, the stand-ins among them.
    sprites: tuple[CustomSprite, ...]
    sets: tuple[PreparedSet, ...]
    #: The added graphics files' parts of the MSU-1 data file, ``None`` with
    #: MSU-1 data off.
    graphics: tuple[Part, ...] | None
    #: MSU-1 music's, whose table is written.
    tracks: tuple[Track, ...]
    #: The music IDs' item locks, whose defines are written.
    locks: Mapping[int, str]
    cartridge_ram: int


def _lay_out_and_assemble(
    job: _Job,
    src_dir: Path,
    assets_dir: Path,
    output_dir: Path,
    home_dir: Path,
    compiled: Compiled,
    meter: Meter,
) -> tuple[BuildResult, tuple[Plan, Path] | None, Placement]:
    """What :func:`build_rom` does after the compile step: place the text and
    the level files, write the patches, the levels' settings and the MSU-1
    file's stamp, and assemble. The include roots these write go ahead of the
    compile cache and the assets root. The result's :attr:`~BuildResult.msu`
    is the MSU-1 data file laid out. ``meter`` is the build's (:func:`_meter`).
    ``home_dir`` is the build's own output directory, which ``output_dir``
    stands in for in a staged build."""
    features, patches = job.features, job.patches
    laid = None if job.graphics is None else _msu_file(job.graphics, ())
    text, text_root = lay_out_strings(src_dir, output_dir, features)
    layout = lay_out(
        src_dir, assets_dir, output_dir, features, text.claim, compiled.room
    )
    patch_dir = write_patch_dir(output_dir, patches)
    hooks = write_hooks(output_dir, patches)
    removed = write_removal(src_dir, output_dir, features)
    records = write_records(output_dir, job.settings)
    rows = write_rows(
        output_dir, job.sprites, src_dir, patches, CUSTOM_SPRITES.on(features)
    )
    stamp = write_stamp(output_dir, laid)
    table = write_table(output_dir, job.tracks, src_dir)
    items = write_defines(output_dir, job.locks)
    offsets = added_graphics.write_offsets(
        output_dir,
        added(src_dir, features) if added_graphics.in_file(features) else (),
        laid,
    )
    written = [
        patch_dir,
        hooks,
        rows,
        text_root,
        layout[1] if layout else None,
        removed,
        records,
        stamp,
        table,
        items,
        offsets,
    ]
    roots = [*(root for root in written if root is not None), compiled.root, assets_dir]
    defines = _defines(features, patches, job.cartridge_ram)
    planned, placed = None, None
    if CUSTOM_AUDIO.on(features):
        # The roots that decide the audio tables. The moved text, the level
        # layout, the compiled streams and the other assets only fill room
        # the tables and the sound streams are not in.
        layout_root = layout[1] if layout else None
        audible = [
            *(
                r
                for r in written
                if r is not None and r not in (text_root, layout_root)
            ),
            assets_dir / "SPC700",
        ]
        planned, audio_roots, placed = _plan_audio(
            job.version_id,
            src_dir,
            roots,
            audible,
            output_dir,
            home_dir,
            meter,
            defines,
            patch_dir,
            job.workers,
            job.sets,
            layout[0] if layout else None,
            laid is not None,
        )
        roots[:0] = audio_roots
        if placed is not None:
            from yi_tools import audio_songs

            offsets = None
            if job.graphics is not None:
                # The sets' streams are final and do not depend on where
                # they go in the file: lay it out again, and write the stamp
                # the final assembly reads.
                laid = _msu_file(job.graphics, placed.sets)
                write_stamp(output_dir, laid)
                offsets = laid.offsets
            songs_root = audio_songs.write(
                output_dir, placed.stock, placed.sets, offsets
            )
            assert songs_root is not None
            roots.insert(0, songs_root)
    result = assemble(
        job.version_id,
        src_dir,
        roots,
        output_dir,
        meter.within("assemble"),
        job.symbols,
        defines,
        patch_dir,
        job.workers,
        _patches_check(features, patches),
    )
    result.audio_plan = planned
    result.msu = laid
    if placed is not None:
        if laid is None:
            _check_songs_placed(result.output_path.read_bytes(), placed)
        result.sets = placed.sets
        result.song_room = placed.used, placed.free
    return result, layout, text


def _msu_file(graphics: Sequence[Part], sets: Sequence[Placed]) -> MsuFile:
    """The MSU-1 data file: the added graphics files' parts first, as
    :func:`yi_tools.added_graphics.offsets` counts them, then the sets'
    streams in their order (:func:`yi_tools.audio_songs.parts`)."""
    from yi_tools import audio_songs

    return lay_out_msu((*graphics, *audio_songs.parts(sets)))


#: Where a build with custom-audio assembles itself in the stand-in audio
#: layout, and writes the layout planned from it, inside its output directory;
#: and where a build with sets assembles itself in that layout without them.
#: The two assemblies are kept there for the next build
#: (:mod:`yi_tools.kept_assembly`), so outside the audio tables they hold what
#: the build that made them did. Neither has its symbol files' lines corrected
#: (:func:`assemble`'s ``for_audio``).
AUDIO_STAND_IN_DIR = ".audio-stand-in"
AUDIO_LAYOUT_DIR = ".audio-layout"
AUDIO_PLANNED_DIR = ".audio-planned"


class _StandIn:
    """What is read of a build assembled in the stand-in layout, each part
    once: its tables, and the plans made from them."""

    def __init__(self, files: Sequence[Path], fragment: Path) -> None:
        rom, *symbols = files
        self.tables: Tables = audio_plan.read_build(rom.read_bytes(), *symbols)
        self._layout = audio_plan.read_stand_in(fragment)
        self._routes = audio_plan.RouteCheck(self.tables, self._layout)
        self._plans: kept_assembly.Recent[AudioPlan] = kept_assembly.Recent(
            RECENT_PLANS
        )

    def plan(self, need: Need | None = None) -> AudioPlan:
        """:func:`yi_tools.audio_plan.plan` for ``need``."""
        return self._plans.get(
            need,
            lambda: audio_plan.plan(self.tables, self._layout, need, self._routes),
        )


@dataclass(frozen=True)
class _Planned:
    """What is read of a build assembled in the planned layout without its
    sets."""

    tables: Tables
    stock: Stock
    #: Where the sound engine's stream starts in the image.
    engine: int


def _read_planned(files: Sequence[Path]) -> _Planned:
    from yi_tools import audio_songs

    rom, *symbols = files
    image = rom.read_bytes()
    tables = audio_plan.read_build(image, *symbols)
    labels = dict(load_symbol_file(symbols[0]).labels)
    stock = audio_songs.read_stock(image, tables, labels)
    return _Planned(tables, stock, rom_offset(labels[ENGINE_LABEL]))


#: What this process read of its last builds' two assemblies, by their keys
#: (:mod:`yi_tools.kept_assembly`), and the plans each stand-in keeps: the one
#: for no need and the last sets'.
_STAND_INS: kept_assembly.Recent[_StandIn] = kept_assembly.Recent(2)
_PLANNED: kept_assembly.Recent[_Planned] = kept_assembly.Recent(2)
RECENT_PLANS = 3


@dataclass(frozen=True)
class _SetsPlaced:
    """The sets placed, the tables they were placed in, where their streams
    start in the ROM, and the bytes of bank ``$50``'s tail they take of those
    free after the sound engine."""

    sets: tuple[Placed, ...]
    stock: Stock
    #: The image offset the first stream starts at, or the tables' copies
    #: with the streams in the MSU-1 data file.
    start: int
    used: int
    free: int


def _plan_audio(
    version_id: str,
    src_dir: Path,
    roots: Sequence[Path],
    audible: Sequence[Path],
    output_dir: Path,
    home_dir: Path,
    meter: Meter,
    defines: Sequence[tuple[str, str]],
    patch_dir: Path | None,
    workers: int,
    sets: Sequence[PreparedSet],
    levels: Plan | None,
    in_file: bool = False,
) -> tuple[AudioPlan, list[Path], _SetsPlaced | None]:
    """Custom-audio's layout (:mod:`yi_tools.audio_plan`): the build assembled
    once in the stand-in layout of ``Features/Defaults``, whose streams the
    plan reads, sized for ``sets``' rows and entries, and the plan written as
    an include root of its own, which goes ahead of ``roots``. With sets,
    the build assembled again in that layout and the sets placed in it
    (:mod:`yi_tools.audio_songs`), for the caller to write; refused by name
    when their streams and tables, the tables alone with the streams
    ``in_file``, are past the free bytes of bank ``$50``'s tail that the
    sound engine and the level data ``levels`` placed there leave.

    Each assembly is the one kept in ``home_dir`` when the version, the
    defines, the source and the ``audible`` roots, and for the second the
    plan, are those it was made from. What this process has read of it
    already is not read again (:data:`_STAND_INS`, :data:`_PLANNED`)."""
    from yi_tools import audio_songs

    def say(folder: str, part: float = 0.0) -> None:
        line = _AUDIO_LINE
        if sets:
            line = _AUDIO_LINES[folder == AUDIO_PLANNED_DIR]
        meter.at(folder, line, part)

    def assembled(folder: str, key: str, roots: Sequence[Path]) -> tuple[Path, ...]:
        """The files of the assembly in ``folder``, three quarters of the
        stage, whose own line stands for the assembly's. One with no share,
        the build lock's, is said as it is."""

        def heard(line: str) -> None:
            part = share_of(line)
            if part is None:
                meter.at(folder, line)
            else:
                say(folder, 0.75 * part)

        say(folder)
        files = _kept_or_assembled(
            version_id, src_dir, roots, output_dir, home_dir, folder, key,
            heard, defines, patch_dir, workers,
        )  # fmt: skip
        say(folder, 0.75)
        return files

    # Before either assembly: each writes the SuperFX exports into the patch
    # directory, one of the audible roots.
    inputs = kept_assembly.digest(
        [version_id, *(f"{name}={value}" for name, value in defines)],
        [src_dir / GAME_FOLDER, src_dir / GLOBAL_FOLDER, *audible],
    )
    files = assembled(AUDIO_STAND_IN_DIR, inputs, roots)
    fragment = _game(src_dir) / DEFAULTS / audio_plan.FRAGMENT
    stand_in = _STAND_INS.get(inputs, lambda: _StandIn(files, fragment))
    planned = stand_in.plan()
    if sets:
        audio_songs.check_sets(stand_in.tables, sets)
        planned = stand_in.plan(audio_songs.need(stand_in.tables, planned, sets))
    root = output_dir / AUDIO_LAYOUT_DIR
    audio_plan.write(planned, root)
    # A root an earlier build with sets left is never read by this one.
    audio_songs.write(output_dir, None, ())
    if not sets:
        return planned, [root], None
    key = kept_assembly.digest([inputs], [root])
    planned_files = assembled(AUDIO_PLANNED_DIR, key, [root, *roots])
    read = _PLANNED.get(key, lambda: _read_planned(planned_files))
    tables, stock = read.tables, read.stock
    placed = audio_songs.place_songs(tables, stock.entry_songs, sets, in_file)
    bank = TAILS[-1]
    tail_start, tail_end = tail_spans(src_dir)[tail_name(bank)]
    # The sets' streams follow the engine's, and the stock title's unless a
    # Title set takes its place, which frees its bytes for them.
    start = read.engine + tables.engine.size
    if not any(audio_songs.is_title(item.group) for item in sets):
        title = audio.title_block(tables)
        assert title is not None
        start += tables.streams[title].size
    levels_used = 0
    if levels is not None:
        levels_used = next(
            (r.used for r in levels.regions if r.name == tail_name(bank)), 0
        )
    free = rom_offset(tail_start) + (tail_end - tail_start) - start - levels_used
    used = audio_songs.check_room(stock, placed, free, levels_used, in_file)
    return planned, [root], _SetsPlaced(placed, stock, start, used, free)


#: The label of the sound engine's stream, which the sets' follow.
ENGINE_LABEL = "YI_SPCEngine"


def _kept_or_assembled(
    version_id: str,
    src_dir: Path,
    roots: Sequence[Path],
    output_dir: Path,
    home_dir: Path,
    name: str,
    key: str,
    on_progress: Say | None,
    defines: Sequence[tuple[str, str]],
    patch_dir: Path | None,
    workers: int,
) -> tuple[Path, Path, Path, Path]:
    """The build assembled for its audio tables (:func:`assemble`'s
    ``for_audio``), as its ROM and three symbol files: the one kept as
    ``key`` in ``home_dir``'s folder ``name``, else assembled into
    ``output_dir``'s and kept."""
    home, folder = home_dir / name, output_dir / name

    def files(at: Path) -> tuple[Path, Path, Path, Path]:
        rom = output_path(version_id, at)
        return rom, *symbol_files(rom), engine_symbol_file(rom)

    if kept_assembly.is_kept(files(home), home, key):
        return files(home)
    kept_assembly.forget(home)
    assemble(
        version_id, src_dir, roots, folder, on_progress, True, defines,
        patch_dir, workers, for_audio=True,
    )  # fmt: skip
    kept_assembly.keep(files(folder), home, key)
    return files(folder)


def _patches_check(features: Sequence[str], patches: Sequence[Patch]) -> Check | None:
    """What ``patches`` may not have done to a build with ``features`` on:
    broken a read of a Yoshi mode's number
    (:func:`~yi_tools.advanced_level_yoshi_settings.check_reads`)."""
    if not patches or not ADVANCED_LEVEL_YOSHI_SETTINGS.on(features):
        return None

    def check(image: bytes, superfx: SymbolFile) -> None:
        labels = dict(exported_labels(superfx))
        check_reads(image, labels, [patch.id for patch in patches])

    return check


def _check_songs_placed(image: bytes, placed: _SetsPlaced) -> None:
    """Raise when the assembled ``image`` does not hold the sets' streams
    where they were measured to go: the sound engine's stream moved since."""
    from yi_tools import audio_songs

    at = placed.start
    for name, stream in audio_songs.streams_of(placed.sets):
        if image[at : at + len(stream)] != stream:
            raise AsarError(
                f"{name}'s stream is not at image offset ${at:06X}, where the "
                "build placed it"
            )
        at += len(stream)


def _staged_build(
    job: _Job,
    src_dir: Path,
    assets_dir: Path,
    output_dir: Path,
    root: Path,
    stamp: int,
    meter: Meter,
) -> tuple[BuildResult, Compiled, tuple[Plan, Path] | None, Placement]:
    """:func:`build_rom` over copies in ``root``, with its products copied
    back to ``output_dir``, the symbol files dated ``stamp``. The text's and
    the level layout and the patches are written beside the staged build and
    read there; the assemblies kept for the audio tables are read from
    ``output_dir`` and brought back as each is made."""
    src, assets, out = root / "src", root / "assets", root / "build"
    kept = compiled_dir(job.features)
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
        compiled = compile_assets(
            src, assets, out, meter.within("compile"), job.features
        )
    except AsarError as error:
        raise unstaged(error) from None
    finally:
        _copy_back(out / kept, cache, copied)
    try:
        result, layout, text = _lay_out_and_assemble(
            job, src, assets, out, output_dir, compiled, meter
        )
    except AsarError as error:
        raise unstaged(error) from None
    version_id = job.version_id
    rom = output_path(version_id, output_dir)
    shutil.copyfile(result.output_path, rom)
    result.output_path = rom
    if job.symbols:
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
