"""``yi emu run``: one investigation as one command line.

Reach a state, run, then observe; anything longer belongs in a script under
``tmp/`` that imports :mod:`yi_tools.emu` directly. The emulator is imported
only when the command runs, so the rest of the CLI never touches ctypes.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from yi_tools.build_outputs import output_path, symbol_files
from yi_tools.emu import ram
from yi_tools.emu.frame import Frame
from yi_tools.emu.machine_args import (
    BUILD_COMMAND,
    NO_LABELS,
    machine_files,
    resolver,
)
from yi_tools.emu.structs import MEMORY_NAMES
from yi_tools.emu.sweep_command import add_sweep_command
from yi_tools.paths import REPOSITORY
from yi_tools.rom_versions import DEFAULT_VERSION
from yi_tools.symbols import TARGET_GRAMMAR, parse_number
from yi_tools.symbols_memory import WRAM_BANK

DEFAULT_DUMP_LENGTH = 0x10


@dataclass(frozen=True)
class DumpSpec:
    memory: str
    start: str
    length: int
    output: Path | None


def parse_dump(text: str) -> DumpSpec:
    """``MEMORY:START[:LENGTH][=FILE]``; START is a target without a bank
    colon (``$7E0118``, ``0x118``, a label, a ``!define``), LENGTH a number."""
    spec, _, output = text.partition("=")
    parts = spec.split(":")
    if len(parts) not in (2, 3) or not parts[0] or not parts[1]:
        raise argparse.ArgumentTypeError(
            f"{text!r}: expected MEMORY:START[:LENGTH][=FILE], e.g. wram:0x0134:0x20"
        )
    length = parse_number(parts[2]) if len(parts) == 3 else DEFAULT_DUMP_LENGTH
    return DumpSpec(parts[0], parts[1], length, Path(output) if output else None)


def memory_offset(memory: str, address: int) -> int:
    """A bus address of work RAM, as an offset into ``wram``."""
    if memory == "wram" and WRAM_BANK << 16 <= address < (WRAM_BANK + 2) << 16:
        return address - (WRAM_BANK << 16)
    return address


def dump_offset(spec: DumpSpec, resolve: Callable[[str], int]) -> int:
    """Where ``spec`` starts in its memory. A ``!define`` must name a place
    in that memory (:func:`yi_tools.emu.ram.offset`)."""
    address = resolve(spec.start)
    if spec.start.strip().startswith("!"):
        return ram.offset(spec.memory, address, spec.start)
    return memory_offset(spec.memory, address)


def hex_rows(address: int, data: bytes, width: int = 16) -> list[str]:
    return [
        f"  ${address + i:06X}  {data[i : i + width].hex(' ')}"
        for i in range(0, len(data), width)
    ]


def _registers(text: str) -> dict[str, int]:
    values = {}
    for item in filter(None, text.split(",")):
        name, _, value = item.partition("=")
        name = name.strip().lower()
        if name not in ("a", "x", "y", "p", "d", "dbr", "sp") or not value:
            raise argparse.ArgumentTypeError(
                f"{item!r}: expected one of a,x,y,p,d,dbr,sp=VALUE"
            )
        values[name] = parse_number(value)
    return values


def parse_crop(text: str) -> tuple[int, int, int, int]:
    """``LEFT,TOP,RIGHT,BOTTOM`` in frame pixels, right and bottom exclusive."""
    parts = text.split(",")
    if len(parts) != 4:
        raise argparse.ArgumentTypeError(
            f"{text!r}: expected LEFT,TOP,RIGHT,BOTTOM, e.g. 96,80,160,144"
        )
    return tuple(parse_number(part) for part in parts)


def _zoom(text: str) -> int:
    factor = parse_number(text)
    if factor < 1:
        raise argparse.ArgumentTypeError(f"{text!r}: a zoom factor is 1 or more")
    return factor


def screenshot_frame(
    picture: Frame, crop: tuple[int, int, int, int] | None, zoom: int
) -> Frame:
    """What ``--screenshot`` writes of ``picture``: cropped, then enlarged."""
    return (picture.crop(*crop) if crop else picture).zoom(zoom)


def run_emu(args: argparse.Namespace) -> int:
    from yi_tools.emu.core import EmulatorUnavailable

    try:
        return _run(args)
    except (EmulatorUnavailable, TimeoutError, KeyError, ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


def _run(args: argparse.Namespace) -> int:
    from yi_tools.emu import coverage, game
    from yi_tools.emu.core import MesenCore
    from yi_tools.emu.structs import CpuType

    rom, labels = machine_files(args.rom, args.sym)
    if args.labels_run and labels is None:
        raise ValueError(f"--labels-run needs labels: {NO_LABELS}")
    resolve = resolver(labels)
    cpus = [CpuType[name.upper()] for name in args.trace]
    # Every address is resolved before the machine runs, so a bad one fails first.
    call = resolve(args.call) if args.call else None
    dumps = [(spec, dump_offset(spec, resolve)) for spec in args.dump]
    symbols = labels if args.labels_run else None
    if (args.crop or args.zoom != 1) and not args.screenshot:
        raise ValueError("--crop and --zoom apply to --screenshot, which is not given")
    with MesenCore() as core:
        core.load_rom(rom)
        if args.load_state:
            core.load_state(args.load_state)
        elif args.level is not None:
            game.enter_level(core, args.level)
        elif args.title:
            game.boot_to_title(core)
        elif args.boot:
            game.boot(core)
        core.set_buttons(*args.hold)
        trace = core.tracing(args.trace_file, cpus) if cpus else None
        if trace:
            trace.__enter__()
        try:
            if symbols:
                coverage.start(core)
            if args.frames:
                core.run_frames(args.frames)
            if call is not None:
                if args.silence:
                    core.silence_interrupts()
                state = core.call(
                    call,
                    returns="rts" if args.rts else "rtl",
                    **args.registers,
                )
                print(f"returned {state!r}")
        finally:
            if trace:
                trace.__exit__(None, None, None)
        core.set_buttons()
        print(
            f"frame {core.frame}  game mode ${game.game_mode(core):02X}  "
            f"pc ${core.cpu_state().address:06X}"
        )
        for spec, address in dumps:
            data = core.read(spec.memory, address, spec.length)
            if spec.output:
                spec.output.parent.mkdir(parents=True, exist_ok=True)
                spec.output.write_bytes(data)
                print(f"{spec.memory} ${address:06X}+{spec.length} -> {spec.output}")
            else:
                print(f"{spec.memory} ${address:06X}+{spec.length}")
                print("\n".join(hex_rows(address, data)))
        if symbols:
            ran = coverage.labels_run(core, symbols)
            print(f"{len(ran)} labels ran")
            for label, count in ran.items():
                print(f"{count:8d}  {label}")
        if args.screenshot:
            picture = screenshot_frame(core.frame_image(), args.crop, args.zoom)
            args.screenshot.parent.mkdir(parents=True, exist_ok=True)
            args.screenshot.write_bytes(picture.png())
            print(f"screenshot -> {args.screenshot}")
        if args.save_state:
            core.save_state(args.save_state)
            print(f"state -> {args.save_state}")
        if cpus:
            print(f"trace -> {args.trace_file}")
    return 0


def add_emu_commands(commands: argparse._SubParsersAction) -> None:
    emu = commands.add_parser(
        "emu", help="run the game headless in the Mesen core and observe it"
    )
    sub = emu.add_subparsers(dest="emu_command", metavar="<emu command>", required=True)
    run = sub.add_parser(
        "run",
        help="reach a state, run frames or a routine, then dump, capture or trace",
        description="Power on ROM, reach a state, run, observe. An address may "
        "be a !define of the source's memory map, as `yi symbol` reads it, and "
        "a label when the ROM has its symbol files beside it, or with --sym. "
        f"{TARGET_GRAMMAR}",
    )
    built = output_path(DEFAULT_VERSION)
    run.add_argument(
        "rom",
        type=Path,
        nargs="?",
        help="a built ROM (default the build's, "
        f"{built.relative_to(REPOSITORY).as_posix()}, with both symbol files "
        f"beside it: `{BUILD_COMMAND}`)",
    )
    run.add_argument(
        "--sym",
        type=Path,
        action="append",
        default=[],
        metavar="FILE",
        help="a WLA symbol file: the main one, then optionally the SuperFX one "
        "(default the two beside ROM, when both are there: "
        + ", ".join(path.name for path in symbol_files(built))
        + ")",
    )
    start = run.add_mutually_exclusive_group()
    start.add_argument("--boot", action="store_true", help="run to the intro cutscene")
    start.add_argument("--title", action="store_true", help="run to the title screen")
    start.add_argument(
        "--level",
        type=parse_number,
        metavar="SLOT",
        help="enter the level at map SLOT",
    )
    start.add_argument(
        "--load-state", type=Path, metavar="FILE", help="start from a savestate"
    )
    run.add_argument(
        "--frames", type=int, default=0, help="frames to run after the start"
    )
    run.add_argument(
        "--hold",
        type=lambda v: v.split(","),
        default=[],
        metavar="B,..",
        help="buttons held while running, e.g. right,b",
    )
    run.add_argument("--call", metavar="ADDR", help="call a routine after the frames")
    run.add_argument(
        "--registers",
        type=_registers,
        default={},
        metavar="a=..,x=..",
        help="entry registers for --call (a, x, y, p, d, dbr, sp)",
    )
    run.add_argument("--rts", action="store_true", help="the routine returns with RTS")
    run.add_argument(
        "--silence", action="store_true", help="disable NMI and IRQ before --call"
    )
    run.add_argument(
        "--dump",
        type=parse_dump,
        action="append",
        default=[],
        metavar="SPEC",
        help=f"MEMORY:START[:LENGTH][=FILE]; memories: {', '.join(MEMORY_NAMES)}",
    )
    run.add_argument(
        "--labels-run",
        action="store_true",
        help="list the labels executed over the frames and the call, with counts",
    )
    run.add_argument("--screenshot", type=Path, metavar="PNG", help="capture the frame")
    run.add_argument(
        "--crop",
        type=parse_crop,
        metavar="L,T,R,B",
        help="capture only this rectangle, right and bottom exclusive",
    )
    run.add_argument(
        "--zoom",
        type=_zoom,
        default=1,
        metavar="N",
        help="enlarge the capture N times each way",
    )
    run.add_argument("--save-state", type=Path, metavar="FILE", help="save the machine")
    run.add_argument(
        "--trace",
        type=lambda v: v.split(","),
        default=[],
        metavar="CPU",
        help="trace snes and/or gsu over the frames and the call",
    )
    run.add_argument(
        "--trace-file",
        type=Path,
        default=Path("tmp/trace.txt"),
        metavar="FILE",
        help="where --trace writes (default tmp/trace.txt)",
    )
    run.set_defaults(run=run_emu)
    add_sweep_command(sub)
