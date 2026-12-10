"""``yi emu sweep``: the coverage sweep (:mod:`yi_tools.emu.sweep`) as a
command, and its report. The emulator is imported only when the command runs.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from yi_tools.emu.machine_args import machine_files, resolver
from yi_tools.emu.sweep import (
    MEMORIES,
    MEMORY,
    ROM,
    Labels,
    Recording,
    counts,
    coverage_address,
    coverage_offset,
    default_workers,
    elapsed,
    free_offsets,
    load_map,
    memory_counts,
    merged,
    save_map,
    select,
    sweep,
    unit_path,
    units,
    unread_leads,
    untouched_runs,
)
from yi_tools.rom_map import rom_offset
from yi_tools.symbols import format_address, parse_number

#: Where ``yi emu sweep`` keeps its units' maps by default.
DEFAULT_OUT = Path("tmp/coverage")


def parse_range(text: str, resolve) -> tuple[int, int]:
    """``START..END`` (targets, END exclusive) as image offsets."""
    start, sep, end = text.partition("..")
    if not sep or not start or not end:
        raise ValueError(
            f"{text!r}: expected START..END, e.g. DATA_570000..DATA_570000+$3C00"
        )
    first, last = rom_offset(resolve(start)), rom_offset(resolve(end) - 1)
    if first is None or last is None or last < first:
        raise ValueError(f"{text!r} is not a range of ROM")
    return first, last + 1


def parse_memory_range(text: str, resolve) -> tuple[int, int]:
    """``START..END`` (targets, END exclusive) as memory map offsets, within
    one memory."""
    start, sep, end = text.partition("..")
    if not sep or not start or not end:
        raise ValueError(f"{text!r}: expected START..END, e.g. $7F0000..$7F56DE")
    first, last = coverage_offset(resolve(start)), coverage_offset(resolve(end) - 1)
    if last < first or _memory_of(first) != _memory_of(last):
        raise ValueError(f"{text!r} is not a range of one memory")
    return first, last + 1


def _memory_of(offset: int) -> str:
    at = 0
    for name, _, size in MEMORIES:
        if offset < at + size:
            return name
        at += size
    raise ValueError(f"{offset:#x} is past a memory map's {at:#x} bytes")


def _by_unit(out: Path, names: list[str], recording: Recording, start: int, end: int):
    """Each unit of ``names`` that touches ``[start, end)``, with its counts."""
    for name in names:
        part = load_map(unit_path(out, name, recording))
        found = memory_counts(part, start, end)
        if any(found):
            yield name, found


def _report_rom(args, rom, symbols, out, names, coverage, ranges) -> None:
    read, executed, either = counts(coverage, 0, len(coverage))
    kept = "" if args.only else f" -> {out / ('merged' + ROM.suffix)}"
    print(
        f"merged {len(names)} units: {either} of {len(coverage)} bytes read or "
        f"executed ({read} read, {executed} executed){kept}"
    )
    labels = Labels(symbols)
    for text, (start, end) in ranges:
        read, executed, either = counts(coverage, start, end)
        print(f"{text}: {end - start} bytes, {read} read, {executed} executed")
        if args.runs:
            for a, b in untouched_runs(coverage, start, end):
                where = f"{labels.name(a)} .. {labels.name(b - 1)}"
                print(f"  never read: {where} ({b - a} bytes)")
        if args.by_unit:
            for name, (r, x, _) in _by_unit(out, names, ROM, start, end):
                print(f"  {name}: {r} read, {x} executed")
    if args.unread:
        leads = unread_leads(coverage, free_offsets(rom), args.unread)
        print(
            f"{len(leads)} runs of {args.unread}+ bytes never read, free runs left out:"
        )
        for a, b in sorted(leads, key=lambda r: r[0] - r[1]):
            print(f"  {b - a:7d}  {labels.name(a)} .. {labels.name(b - 1)}")


def _report_memory(args, out, names, coverage, ranges) -> None:
    kept = "" if args.only else f" -> {out / ('merged' + MEMORY.suffix)}"
    print(f"merged {len(names)} units{kept}")
    at = 0
    for name, base, size in MEMORIES:
        read, executed, written = memory_counts(coverage, at, at + size)
        unread = sum(b - a for a, b in untouched_runs(coverage, at, at + size))
        print(
            f"{name} {format_address(base)}-{format_address(base + size - 1)}: "
            f"{unread} of {size} bytes never read ({read} read, {executed} "
            f"executed, {written} written)"
        )
        if args.unread:
            for a, b in untouched_runs(coverage, at, at + size):
                if b - a >= args.unread:
                    print(
                        f"  never read: {format_address(coverage_address(a))} .. "
                        f"{format_address(coverage_address(b - 1))} ({b - a} bytes)"
                    )
        at += size
    for text, (start, end) in ranges:
        read, executed, written = memory_counts(coverage, start, end)
        print(
            f"{text}: {end - start} bytes, {read} read, {executed} executed, "
            f"{written} written"
        )
        if args.runs:
            for a, b in untouched_runs(coverage, start, end):
                print(
                    f"  never read: {format_address(coverage_address(a))} .. "
                    f"{format_address(coverage_address(b - 1))} ({b - a} bytes)"
                )
        if args.by_unit:
            for name, (r, x, w) in _by_unit(out, names, MEMORY, start, end):
                print(f"  {name}: {r} read, {x} executed, {w} written")


def run_sweep(args) -> int:
    rom, symbols = machine_files(args.rom, [])
    if symbols is None:
        raise ValueError("the sweep needs the ROM's two symbol files beside it")
    resolve = resolver(symbols)
    recording = MEMORY if args.memory else ROM
    locate = parse_memory_range if args.memory else parse_range
    ranges = [(text, locate(text, resolve)) for text in args.range]
    if (args.runs or args.by_unit) and not ranges:
        raise ValueError("--runs and --by-unit report on a --range")
    names = select(units(), args.only)
    if not names:
        raise ValueError(
            f"no unit matches {' '.join(args.only)}; units: {' '.join(units())}"
        )
    out = args.out
    todo = [
        n for n in names if args.again or not unit_path(out, n, recording).is_file()
    ]
    kind = "memory" if args.memory else "ROM"
    print(
        f"{len(names)} units, {len(todo)} to play over {args.workers} workers, "
        f"recording {kind}",
        flush=True,
    )
    started = time.monotonic()
    sweep(rom, out, todo, args.workers, recording)
    if todo:
        print(f"played {len(todo)} units in {elapsed(time.monotonic() - started)}")
    coverage = merged(out, names, recording)
    if not args.only:
        save_map(out / ("merged" + recording.suffix), coverage)
    if args.memory:
        _report_memory(args, out, names, coverage, ranges)
    else:
        _report_rom(args, rom, symbols, out, names, coverage, ranges)
    return 0


def add_sweep_command(sub) -> None:
    def number(text: str) -> int:
        return parse_number(text)

    command = sub.add_parser(
        "sweep",
        help="play every scene and level over worker processes and report "
        "which ROM bytes were read or executed",
        description="The coverage sweep (docs/yi/investigating.md). Units already "
        "played into --out are reused; ranges are START..END targets, END "
        "exclusive.",
    )
    command.add_argument(
        "rom",
        type=Path,
        nargs="?",
        help="a built ROM with its symbol files (default the build's)",
    )
    command.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"where units' maps go (default {DEFAULT_OUT})",
    )
    command.add_argument(
        "--workers", type=int, default=default_workers(), help="worker processes"
    )
    command.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="GLOB",
        help="units to play and merge, e.g. 'level:*' (default all)",
    )
    command.add_argument(
        "--again", action="store_true", help="play units already played"
    )
    command.add_argument(
        "--range",
        action="append",
        default=[],
        metavar="START..END",
        help="report a range's bytes read and executed",
    )
    command.add_argument(
        "--runs",
        action="store_true",
        help="with --range, list each range's runs never read",
    )
    command.add_argument(
        "--unread",
        type=number,
        default=0,
        metavar="BYTES",
        help="list runs of BYTES or more never read, outside the free runs "
        "(with --memory, per memory)",
    )
    command.add_argument(
        "--by-unit",
        action="store_true",
        help="with --range, list each unit that reads, executes or writes it",
    )
    command.add_argument(
        "--memory",
        action="store_true",
        help="record and report work RAM and SuperFX RAM instead of the ROM: "
        "read, executed and written; ranges are bus addresses ($7E0000-$7FFFFF, "
        "$700000-$707FFF)",
    )

    def run(args: argparse.Namespace) -> int:
        from yi_tools.emu.core import EmulatorUnavailable

        try:
            return run_sweep(args)
        except (EmulatorUnavailable, KeyError, ValueError, OSError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1

    command.set_defaults(run=run)
