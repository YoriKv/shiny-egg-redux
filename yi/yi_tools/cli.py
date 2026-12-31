"""Single entry point for every disassembly command.

Installed as the ``yi`` console script, so commands are ``uv run yi <cmd>``
from anywhere in the repository. A command is a subparser added in
:func:`build_parser` whose ``run`` default takes the parsed arguments and
returns an exit code.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from yi_tools import rom_diff
from yi_tools.added_graphics import AddedGraphicsError
from yi_tools.advanced_level_settings import SettingsError
from yi_tools.asar import AsarError
from yi_tools.audio import AudioError
from yi_tools.audio_commands import add_audio_commands
from yi_tools.audio_plan import PlanError
from yi_tools.bases_command import add_bases_command
from yi_tools.build import build_rom
from yi_tools.cartridge_ram import RAM_SIZES, STOCK_RAM, ram_name
from yi_tools.check import check
from yi_tools.cli_progress import Printed
from yi_tools.codegraph_commands import add_analysis_commands
from yi_tools.custom_songs import CustomSongError, spelled_list
from yi_tools.custom_sprites import CustomSpriteError, read_folder
from yi_tools.custom_tiles import CustomTilesError
from yi_tools.emu.commands import add_emu_commands
from yi_tools.extract import ExtractError, extract, read_cart
from yi_tools.features import (
    FEATURES,
    FeatureError,
    add_feature_argument,
    build_defines,
    checked,
)
from yi_tools.includes import STEPS, DiskSource, Graph, IncludeError, steps
from yi_tools.loaders import add_loaders_command
from yi_tools.mml import MmlError
from yi_tools.msu import MsuError
from yi_tools.patches import PatchError
from yi_tools.paths import SRC_DIR, add_tree_arguments, relative_or_absolute
from yi_tools.rom_versions import DEFAULT_VERSION, ROM_VERSIONS
from yi_tools.spc import SpcError
from yi_tools.spc_import import SpcImportError
from yi_tools.yoshi_modes import YoshiModesError

#: What ``build`` and ``check`` do with the assets root and the output.
_ASSETS = "extracted assets root"
_OUTPUT = "where the ROM and any failure log go"


_progress = Printed()


def run_build(args: argparse.Namespace) -> int:
    if args.sprites and not args.sprites.is_dir():
        raise FileNotFoundError(f"no custom sprites folder at {args.sprites}")
    if args.music and not args.music.is_dir():
        raise FileNotFoundError(f"no music folder at {args.music}")
    built = build_rom(
        DEFAULT_VERSION,
        args.src,
        args.assets,
        args.output_dir,
        _progress,
        symbols=args.symbols,
        features=args.feature,
        patches=args.patch,
        sprites=read_folder(args.sprites) if args.sprites else (),
        music=args.music,
        cartridge_ram=args.cartridge_ram,
    )
    print(f"  {relative_or_absolute(built.output_path)}")
    if built.msu_path is not None:
        print(f"  {relative_or_absolute(built.msu_path)}")
    for track in built.tracks:
        print(
            f"  {relative_or_absolute(track.path)}: {track.song.filename} "
            f"for {spelled_list(track.settings)}"
        )
    if built.features:
        print(f"  with {', '.join(built.features)}")
    if built.cartridge_ram != STOCK_RAM:
        print(f"  with {ram_name(built.cartridge_ram)} of cartridge RAM")
    if built.patches:
        print(f"  patched with {', '.join(built.patches)}")
    if built.sprites:
        print(f"  with custom sprites {', '.join(s.filename for s in built.sprites)}")
    for placed in built.sets:
        for line in placed.report:
            print(f"  {line}" if line else "")
    if built.song_room:
        used, free = built.song_room
        line = f"  song sets: {used:,} of the {free:,} free bytes of bank $50's tail"
        if built.msu is not None:
            streams = sum(len(placed.stream) for placed in built.sets)
            line += f"; their streams, {streams:,} bytes, in the MSU-1 data file"
        print(line)
    return 0


def run_features(args: argparse.Namespace) -> int:
    for found in FEATURES.values():
        print(f"{found.id}  {found.name}")
        for paragraph in found.described:
            for line in paragraph.splitlines():
                print(f"  {line}")
        if found.technical:
            print(f"  Technical: {found.technical}")
    return 0


def run_check(args: argparse.Namespace) -> int:
    cart = read_cart(args.against) if args.against else None
    started = time.monotonic()
    result = check(DEFAULT_VERSION, args.src, args.assets, args.output_dir, _progress)
    seconds = time.monotonic() - started
    shown = relative_or_absolute(result.path)
    print(f"{ROM_VERSIONS[DEFAULT_VERSION].label}  {shown}  {seconds:.0f}s")
    print(f"  crc32 {result.image.crc32}  sha1 {result.image.sha1}")
    if result.exact:
        print("OK    byte-exact")
        return 0
    print("FAIL  does not match the pinned hashes")
    for line in result.mismatches:
        print(f"      {line}")
    if cart is not None:
        for line in rom_diff.diagnose(
            result, cart, args.src, args.assets, args.output_dir, _progress
        ):
            print(f"  {line}")
    return 1


def run_extract(args: argparse.Namespace) -> int:
    started = time.monotonic()
    done = extract(args.cart, args.assets, args.src, _progress)
    seconds = time.monotonic() - started
    print(
        f"  {relative_or_absolute(done.root)}: {done.written} written, "
        f"{done.unchanged} unchanged  {seconds:.0f}s"
    )
    if done.strays:
        print(
            f"  {len(done.strays)} other file(s) there are not assets, "
            f"e.g. {done.strays[0]}"
        )
    return 0


def run_includes(args: argparse.Namespace) -> int:
    found = steps(DiskSource(args.src), build_defines(checked(args.feature)))
    for step, graph in found:
        if args.step is not None and step.id != args.step:
            continue
        passes = ", ".join(one.name for one in step.passes)
        print(f"{step.title} ({step.id}: {passes})")
        for line in tree_lines(graph):
            print(f"  {line}")
    return 0


def tree_lines(graph: Graph) -> list[str]:
    """``graph`` from its root, a file a line indented by its depth: a file
    included again shows its includes the first time only, and says so
    after."""
    lines: list[str] = []
    shown: set = set()

    def walk(path, depth: int) -> None:
        children = graph.children.get(path, ())
        again = path in shown and children
        lines.append(f"{'  ' * depth}{path}{'  (as above)' if again else ''}")
        if again:
            return
        shown.add(path)
        for child in children:
            walk(child, depth + 1)

    walk(graph.root, 0)
    return lines


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="yi",
        description="Build, verify and analyse the Yoshi's Island disassembly.",
    )
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    build = commands.add_parser("build", help="assemble the ROM")
    add_tree_arguments(build, _ASSETS, _OUTPUT)
    add_feature_argument(build, "build a feature in")
    build.add_argument(
        "--patch",
        action="append",
        default=[],
        type=Path,
        metavar="FILE",
        help="assemble a patch in, after the game (repeatable, applied in order)",
    )
    build.add_argument(
        "--sprites",
        type=Path,
        metavar="FOLDER",
        help="build in the custom sprites of a folder of <ID>.json files "
        "(with --feature custom-sprites)",
    )
    build.add_argument(
        "--music",
        type=Path,
        metavar="FOLDER",
        help="build in the <id>.set.json song sets of a music folder with the "
        "<id>.json songs they play (with --feature custom-audio) and its "
        "tracks (with --feature msu1-music), and report each; and its "
        "items.ids.json, the pause menu item locks",
    )
    build.add_argument(
        "--cartridge-ram",
        type=int,
        choices=RAM_SIZES,
        default=STOCK_RAM,
        metavar="KB",
        help=f"the cartridge RAM the ROM declares: "
        f"{', '.join(map(str, RAM_SIZES))} (default {STOCK_RAM}, the original)",
    )
    build.add_argument(
        "--symbols",
        action="store_true",
        help="also write the symbol files beside the ROM",
    )
    build.set_defaults(run=run_build)

    gate = commands.add_parser(
        "check", help="assemble, then verify against the pinned hashes"
    )
    add_tree_arguments(gate, _ASSETS, _OUTPUT)
    gate.add_argument(
        "--against",
        type=Path,
        metavar="CART",
        help="when the check fails, list where the build differs from this "
        "USA V1.0 image, with the nearest labels",
    )
    gate.set_defaults(run=run_check)

    cut = commands.add_parser(
        "extract", help="extract the assets a USA V1.0 build reads from a cart"
    )
    cut.add_argument(
        "cart", type=Path, help="a USA V1.0 image, with or without a copier header"
    )
    add_tree_arguments(cut, "assets root to extract into")
    cut.set_defaults(run=run_extract)

    listed = commands.add_parser(
        "features", help="list the features a build can switch on"
    )
    listed.set_defaults(run=run_features)

    graph = commands.add_parser(
        "includes", help="list the source files each build step includes, as trees"
    )
    graph.add_argument(
        "--src",
        type=Path,
        default=SRC_DIR,
        help="source root holding YI/ and Global/ (default yi/src)",
    )
    graph.add_argument(
        "--step",
        choices=[step.id for step in STEPS],
        help="list this step alone",
    )
    add_feature_argument(graph, "as a build with this feature on")
    graph.set_defaults(run=run_includes)

    add_analysis_commands(commands)
    add_bases_command(commands)
    add_loaders_command(commands)
    add_emu_commands(commands)
    add_audio_commands(commands)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    try:
        return args.run(args)
    except (
        AddedGraphicsError,
        AsarError,
        AudioError,
        CustomSongError,
        CustomSpriteError,
        CustomTilesError,
        ExtractError,
        FeatureError,
        IncludeError,
        MmlError,
        MsuError,
        PatchError,
        PlanError,
        SettingsError,
        SpcError,
        SpcImportError,
        YoshiModesError,
        FileNotFoundError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
