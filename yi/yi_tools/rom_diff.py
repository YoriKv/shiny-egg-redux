"""Where a build that missed the pins differs from the cartridge: the
diagnosis ``yi check --against`` prints. It rules on nothing; the verdict is
:mod:`yi_tools.check`'s.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from yi_tools.build import build_rom
from yi_tools.check import CheckResult, Image
from yi_tools.paths import GAME_FOLDER
from yi_tools.progress import Say
from yi_tools.rom_map import Bank, banks, rom_map_file, symbols_beside
from yi_tools.rom_versions import version as rom_version
from yi_tools.symbols import SymbolTable, format_address, names_a_place

#: Differences at most this many equal bytes apart are one range.
MERGE_GAP = 16
#: The ranges listed, and the bytes shown of each.
MAX_RANGES = 20
SHOWN_BYTES = 8

#: Moved bytes are looked for at the start of the longest range, when it is at
#: least ``SHIFT_RANGE`` long: ``SHIFT_WINDOW`` bytes of the cartridge, up to
#: ``MAX_SHIFT`` bytes either way in the build. They moved when
#: ``SHIFT_MATCH`` of them are there, the rest being operands that follow the
#: move, and under half are where the cartridge has them.
SHIFT_RANGE = 256
SHIFT_WINDOW = 1024
MAX_SHIFT = 256
SHIFT_MATCH = 0.8

_CHUNK = 4096


def differing_ranges(built: bytes, cart: bytes) -> list[tuple[int, int]]:
    """The spans in which two images of one length differ, each from its
    first differing byte to one past its last."""
    ranges: list[tuple[int, int]] = []
    for base in range(0, len(cart), _CHUNK):
        ours, theirs = built[base : base + _CHUNK], cart[base : base + _CHUNK]
        if ours == theirs:
            continue
        for at, (a, b) in enumerate(zip(ours, theirs, strict=True), base):
            if a == b:
                continue
            if ranges and at - ranges[-1][1] <= MERGE_GAP:
                ranges[-1] = ranges[-1][0], at + 1
            else:
                ranges.append((at, at + 1))
    return ranges


def shift_at(built: bytes, cart: bytes, start: int) -> int | None:
    """How many bytes later (earlier, when negative) the build has what the
    cartridge has from ``start``; ``None`` when it did not simply move."""
    window = cart[start : start + SHIFT_WINDOW]

    def match(shift: int) -> float:
        if start + shift < 0:
            return 0.0
        moved = built[start + shift :]
        return sum(a == b for a, b in zip(window, moved, strict=False)) / len(window)

    if match(0) >= 0.5:
        return None
    shifts = sorted((s for s in range(-MAX_SHIFT, MAX_SHIFT + 1) if s), key=abs)
    best = max(shifts, key=match)
    return best if match(best) >= SHIFT_MATCH else None


def describe(
    built: bytes, cart: bytes, layout: Sequence[Bank], symbols: SymbolTable
) -> list[str]:
    """The differences between two images of one length, at least one, as lines
    of text. ``layout`` is the banks as the source names them, and ``symbols``
    the build's labels."""

    def place(offset: int) -> str:
        bank = next(bank for bank in layout if bank.offset <= offset < bank.end)
        address = bank.address(offset)
        label = symbols.label_at(address, names_a_place)
        return f"{offset:06X}  {format_address(address)}  {label or '(no label)'}"

    ranges = differing_ranges(built, cart)
    count = sum(end - start for start, end in ranges)
    lines = [f"{len(ranges):,} differing range(s), {count:,} bytes"]
    start, end = max(ranges, key=lambda span: span[1] - span[0])
    if end - start >= SHIFT_RANGE:
        shift = shift_at(built, cart, start)
        if shift is not None:
            way = "later" if shift > 0 else "earlier"
            lines.append(f"moved {abs(shift)} byte(s) {way} from {place(start)}")
    for start, end in ranges[:MAX_RANGES]:
        shown = slice(start, min(end, start + SHOWN_BYTES))
        more = " ..." if end - start > SHOWN_BYTES else ""
        lines.append(f"{place(start)}  {end - start:,} byte(s)")
        lines.append(f"    built {built[shown].hex(' ').upper()}{more}")
        lines.append(f"    cart  {cart[shown].hex(' ').upper()}{more}")
    if rest := ranges[MAX_RANGES:]:
        left = sum(end - start for start, end in rest)
        lines.append(f"and {len(rest):,} more range(s), {left:,} bytes")
    return lines


def diagnose(
    result: CheckResult,
    cart: bytes,
    src_dir: Path,
    assets_dir: Path,
    output_dir: Path,
    on_progress: Say,
) -> list[str]:
    """:func:`describe` of a failed check. The check writes no symbols of its
    own, so this assembles again with them, which leaves them beside the
    ROM."""
    on_progress("Assembling again, for the labels")
    rom = build_rom(
        result.version, src_dir, assets_dir, output_dir, on_progress, symbols=True
    ).output_path
    built = rom.read_bytes()
    if Image.of(built) != result.image:
        return ["the source or the assets changed during the check: run it again"]
    release = rom_version(result.version)
    rom_map = src_dir / GAME_FOLDER / rom_map_file(release)
    layout = banks(rom_map.read_text(encoding="utf-8"), release.size)
    return describe(built, cart, layout, symbols_beside(rom))
