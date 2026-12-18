"""Labels and their addresses, read from the symbol files a build emits.

A symbol file is what the assembler resolved, so it is the authority on where a
label is -- grep over the source cannot say which arm of a version conditional
assembled, or where anything landed. A ``symbols=True`` build writes two per
target (:mod:`yi_tools.build`): the main pass's, and the SuperFX program's,
which is a separate assemble whose labels are in no other file. A
:class:`SymbolTable` is the two merged, the SuperFX one brought onto the bus
(:func:`superfx_on_bus`).

Both answer each way: :meth:`SymbolTable.address_of` a label's address, and
:meth:`SymbolTable.label_at` the label an address belongs to, with the offset
into it. :meth:`SymbolTable.resolve` reads a target written in text, by the
grammar :func:`parse_target` states for every command.
:mod:`yi_tools.symbol_build` builds the files first when they are missing or
older than the source.
"""

from __future__ import annotations

import posixpath
import re
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from yi_tools.asm_lex import NAME
from yi_tools.paths import GAME_FOLDER
from yi_tools.symbol_lines import SOURCE_FILE

_LABEL = re.compile(r"^([0-9A-Fa-f]{2}):([0-9A-Fa-f]{4})\s+(\S+)")
_LINE = re.compile(
    r"^([0-9A-Fa-f]{2}):([0-9A-Fa-f]{4})\s+([0-9A-Fa-f]+):([0-9A-Fa-f]+)"
)

#: Where the GSU program's source lives.
SUPERFX_FOLDER = f"{GAME_FOLDER}/SuperFX/"

#: Banks whose labels in the SuperFX symbol file are offsets into the assembled
#: blob -- its pointer table's -- rather than addresses on the bus. The GSU
#: program's lowest ROM bank is ``$08``.
SUPERFX_BLOB_BANKS = range(0x00, 0x08)

#: The labels ``%SuperFXBankStart`` and ``%SuperFXBankEnd``
#: (``YI/SuperFX/SuperFX_Macros_YI.asm``) put at the two ends of each GSU
#: bank's run in the blob: ``FXCODE_<Base>_Start`` at its first byte and
#: ``FXCODE_<Base>_End`` one past its last, both blob offsets. ``<Base>`` is
#: the macro's argument, the bus address the run is assembled at.
SUPERFX_RUN_LABEL = re.compile(r"^FXCODE_([0-9A-Fa-f]{6})_(Start|End)$")

#: Where the SuperFX pass records the two statements it assembles before
#: ``norom`` makes its addresses blob offsets -- the memory map's ``sfxrom``
#: and that ``norom`` -- at ``sfxrom``'s origin. Neither emits a byte.
SUPERFX_PREAMBLE = 0x008000

#: A name that only spells its own address: ``CODE_008000``, ``DATA_00816A``.
AUTO_NAME = re.compile(r"^(?:CODE|DATA|ADDR|UNK|FXCODE|FXDATA)_[0-9A-Fa-f]{6}$")


@dataclass
class SymbolFile:
    """One WLA symbol file, parsed."""

    #: ``(name, address)`` in file order.
    labels: list[tuple[str, int]] = field(default_factory=list)
    #: Source-root-relative path per file index.
    files: list[str] = field(default_factory=list)
    #: ``(address, file index, 1-based line)``: the true line of the statement
    #: that emitted the byte.
    lines: list[tuple[int, int, int]] = field(default_factory=list)


def parse_wla(text: str) -> SymbolFile:
    """A WLA symbol file as asar writes it.

    Its source paths are spelled from asar's working directory, the game
    folder, and are returned relative to the source root. Each line is the
    true 1-based one, as the build leaves the file
    (:func:`yi_tools.symbol_lines.correct_lines`).
    """
    out = SymbolFile()
    files: dict[int, str] = {}
    section = ""
    for raw in text.split("\n"):
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("["):
            section = line.lower()
            continue
        if section == "[labels]":
            if m := _LABEL.match(line):
                addr = (int(m.group(1), 16) << 16) | int(m.group(2), 16)
                out.labels.append((m.group(3), addr))
        elif section == "[source files]":
            if m := SOURCE_FILE.match(line):
                path = posixpath.normpath(
                    f"{GAME_FOLDER}/{m.group(2).replace(chr(92), '/')}"
                )
                files[int(m.group(1), 16)] = path
        elif section == "[addr-to-line mapping]":
            if m := _LINE.match(line):
                addr = (int(m.group(1), 16) << 16) | int(m.group(2), 16)
                out.lines.append((addr, int(m.group(3), 16), int(m.group(4), 16)))
    out.files = [files.get(i, "") for i in range(max(files, default=-1) + 1)]
    return out


@dataclass(frozen=True)
class SuperFXRun:
    """One GSU bank's run of the SuperFX blob: the bus address it is
    assembled at, and the blob offsets of its first byte and one past its
    last."""

    base: int
    start: int
    end: int


def superfx_runs(superfx: SymbolFile) -> tuple[SuperFXRun, ...]:
    """The runs the SuperFX symbol file's :data:`SUPERFX_RUN_LABEL` markers
    bound, lowest first. A marker without its other half raises."""
    halves: dict[int, dict[str, int]] = {}
    for name, address in superfx.labels:
        if found := SUPERFX_RUN_LABEL.match(name):
            halves.setdefault(int(found[1], 16), {})[found[2]] = address
    runs = []
    for base, pair in halves.items():
        if pair.keys() != {"Start", "End"}:
            raise ValueError(f"SuperFX bank ${base:06X} is marked at one end only")
        runs.append(SuperFXRun(base, pair["Start"], pair["End"]))
    return tuple(sorted(runs, key=lambda run: run.start))


def superfx_on_bus(superfx: SymbolFile) -> SymbolFile:
    """The SuperFX symbol file with every address on the bus and the blob's
    own layout left out.

    A label inside a run is already a bus address, the run being assembled
    under ``base``; the run markers and the labels in
    :data:`SUPERFX_BLOB_BANKS` are blob offsets, and are left out. Every
    addr-to-line entry is a blob offset: one inside a run moves to the run's
    base plus its offset into the run; one outside every run is the pointer
    table or a run's header, and is left out, as is the preamble
    (:data:`SUPERFX_PREAMBLE`).
    """
    runs = superfx_runs(superfx)
    starts = [run.start for run in runs]
    lines = []
    for addr, index, line in superfx.lines:
        if addr == SUPERFX_PREAMBLE and not superfx.files[index].startswith(
            SUPERFX_FOLDER
        ):
            continue
        at = bisect_right(starts, addr) - 1
        if at >= 0 and addr < runs[at].end:
            lines.append((runs[at].base + addr - runs[at].start, index, line))
    return SymbolFile(
        labels=[
            (name, addr)
            for name, addr in superfx.labels
            if addr >> 16 not in SUPERFX_BLOB_BANKS
            and not SUPERFX_RUN_LABEL.match(name)
        ],
        files=superfx.files,
        lines=lines,
    )


#: A label one past the last byte of what it closes, so at the first address
#: of whatever follows: asar's spelling of a sublabel ``.End:`` under
#: ``Parent:``, ``Parent_End``, and the source's hand-written
#: ``DATA_<table>_end:`` after a table. A ``CODE_..._end`` label is not one:
#: those the tables hold label code (``CODE_bg_floor_end``).
END_MARKER = re.compile(r"^(?:\w+_End|DATA_\w+_end)$")


def is_marker(name: str) -> bool:
    """Whether label ``name`` marks a bound rather than naming what is at its
    address: a layout marker or a struct's field (not :func:`names_a_place`),
    an end marker (:data:`END_MARKER`), or the bounds of a run of moved text
    or of a text home's fill (:data:`MOVED_TEXT_LABEL`,
    :data:`TEXT_FILL_LABEL`)."""
    return (
        not names_a_place(name)
        or bool(END_MARKER.match(name))
        or bool(MOVED_TEXT_LABEL.match(name))
        or bool(TEXT_FILL_LABEL.match(name))
    )


def preferred(names: list[str]) -> str:
    """The name to show for an address several labels share: one that is no
    marker (:func:`is_marker`) over a marker; then a descriptive one over one
    that only spells the address; then the first alphabetically."""
    return min(names, key=lambda n: (is_marker(n), bool(AUTO_NAME.match(n)), n))


def fold_mirror(addr: int) -> int:
    """ROM banks ``$80-$FF`` mirror ``$00-$7F``; WRAM ``$7E``/``$7F`` has none."""
    bank = addr >> 16
    if bank >= 0x80:
        return addr - 0x800000
    return addr


@dataclass(frozen=True)
class Located:
    """What :meth:`SymbolTable.label_at` answers: the label an address
    belongs to, how far into it, and the source line that emitted the byte."""

    name: str
    offset: int
    #: Every label at the label's address, :attr:`name` included.
    aliases: tuple[str, ...]
    #: ``(file, line)`` of the byte at the asked address, when the build
    #: emitted one there.
    source: tuple[str, int] | None

    def __str__(self) -> str:
        return self.name + (format_offset(self.offset) if self.offset else "")


class SymbolTable:
    """The labels of one target: its main symbol file and its SuperFX one."""

    def __init__(self, main: SymbolFile, superfx: SymbolFile | None = None) -> None:
        self.names: dict[str, int] = {}
        by_addr: dict[int, list[str]] = {}
        files = [main] + ([superfx_on_bus(superfx)] if superfx else [])
        for part in files:
            for name, addr in part.labels:
                if name in self.names:
                    continue
                self.names[name] = addr
                by_addr.setdefault(addr, []).append(name)
        self.by_addr = {a: sorted(n) for a, n in by_addr.items()}
        self._sorted = sorted(by_addr)
        #: Address -> ``(file, line)`` of the byte there; the first line wins,
        #: the SuperFX pass's before the main pass's, which only ``incbin``\ s
        #: the blob where both map an address.
        self.lines: dict[int, tuple[str, int]] = {}
        for part in reversed(files):
            for addr, index, line in part.lines:
                self.lines.setdefault(addr, (part.files[index], line))

    def address_of(self, name: str) -> int | None:
        return self.names.get(name)

    def resolve(self, target: str | int) -> int:
        """The address ``target`` names: a number, or a target in text
        (:func:`parse_target`). An unknown label raises, naming it."""
        if isinstance(target, int):
            return target
        base, offset = parse_target(target)
        if isinstance(base, str):
            if base not in self.names:
                raise ValueError(f"no label {base} in the symbol files")
            base = self.names[base]
        return base + offset

    def names_at(self, addr: int) -> list[str]:
        return self.by_addr.get(fold_mirror(addr), [])

    def label_at(
        self, addr: int, keep: Callable[[str], bool] | None = None
    ) -> Located | None:
        """The label at ``addr`` or the nearest one below it in the same bank,
        of those ``keep`` keeps (:func:`names_a_place`); ``None`` when the
        bank has none below."""
        addr = fold_mirror(addr)
        idx = bisect_right(self._sorted, addr)
        while idx and (base := self._sorted[idx - 1]) >> 16 == addr >> 16:
            names = [n for n in self.by_addr[base] if keep is None or keep(n)]
            if names:
                return Located(
                    preferred(names), addr - base, tuple(names), self.lines.get(addr)
                )
            idx -= 1
        return None


#: The labels ``%FREE_BYTES`` (``Global/Global_Macros.asm``) puts around each
#: run of free bytes it emits: ``FREE_BYTES_<n>_start`` at the first byte and
#: ``FREE_BYTES_<n>_end`` one past the last, ``<n>`` counting one pass's runs;
#: and ``FREE_BYTES_<n>_claimed`` where a 65816 patch freespace region's
#: blocks (a build's patches, a feature's code and data) end, which
#: ``%YI_LabelClaimedFreespace()`` (``YI/SNES_Macros_YI.asm``) puts in a run
#: any block claimed bytes of.
FREE_BYTES_LABEL = re.compile(r"^FREE_BYTES_(\d+)_(start|end|claimed)$")

#: The claim ``%YI_LabelClaimedFreespace()`` puts in the main pass's symbol
#: file for a SuperFX patch freespace region a block claimed bytes of:
#: ``FREE_BYTES_SUPERFX_<n>_claimed``, ``<n>`` the SuperFX pass's run.
SUPERFX_CLAIMED_LABEL = re.compile(r"^FREE_BYTES_SUPERFX_(\d+)_claimed$")


#: The labels the framework's ``%BANK_START`` and ``%BANK_END`` put at each
#: image bank's two ends. They mark the layout and name nothing in it: an end
#: marker is at the first address of whatever follows.
BANK_MARKER_LABEL = re.compile(r"^ROMBANK[0-9A-F]{2}_(START|END)$")


#: The label the SuperFX pass's ``%PATCH_FREESPACE`` puts beside the end of
#: the free run it makes a patch freespace region: ``PATCH_FREESPACE_<n>``
#: for run ``<n>``.
PATCH_FREESPACE_LABEL = re.compile(r"^PATCH_FREESPACE_(\d+)$")


#: The labels Expandable strings puts around a run of moved text
#: (:mod:`yi_tools.strings_layout`): ``MOVED_TEXT_<file>_start`` and ``_end``.
MOVED_TEXT_LABEL = re.compile(r"^MOVED_TEXT_(\w+)_(start|end)$")
#: The labels ``%TEXT_FILL`` (``YI/SNES_Macros_YI.asm``) puts around a text
#: home's fill: ``TEXT_FILL_<name>_start`` and ``_end``.
TEXT_FILL_LABEL = re.compile(r"^TEXT_FILL_(\w+)_(start|end)$")


_PLACE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def names_a_place(name: str) -> bool:
    """Whether a place in the ROM is named after label ``name``: not the
    layout's markers (a free-bytes run's labels, a patch freespace region's,
    a bank's ends), and not a
    name that is no plain identifier (asar's ``+``/``-`` labels, a struct's
    fields)."""
    return bool(
        _PLACE_NAME.fullmatch(name)
        and not FREE_BYTES_LABEL.match(name)
        and not SUPERFX_CLAIMED_LABEL.match(name)
        and not PATCH_FREESPACE_LABEL.match(name)
        and not BANK_MARKER_LABEL.match(name)
    )


@dataclass(frozen=True)
class FreeRun:
    """One run of free bytes a build emitted, by the bus addresses of its two
    labels."""

    #: The label it starts at: the run's start, or its claimed label.
    name: str
    start: int
    #: Where its end label is: one past its last byte.
    end: int


def free_runs(
    symbols: SymbolFile, claims: SymbolFile | None = None
) -> tuple[FreeRun, ...]:
    """The runs of free bytes one symbol file labels, lowest first: from a
    run's claimed label where it has one, so the bytes a patch freespace
    block took are not free. ``claims`` is the main pass's symbol file when
    ``symbols`` is the SuperFX pass's, whose runs' claims it carries
    (:data:`SUPERFX_CLAIMED_LABEL`). An empty run is no run, and is left out;
    a label without its other half, or a claim outside its run, raises."""
    halves: dict[int, dict[str, tuple[str, int]]] = {}
    for name, address in symbols.labels:
        if found := FREE_BYTES_LABEL.match(name):
            halves.setdefault(int(found[1]), {})[found[2]] = name, address
    for name, address in claims.labels if claims is not None else ():
        if found := SUPERFX_CLAIMED_LABEL.match(name):
            halves.setdefault(int(found[1]), {})["claimed"] = name, address
    runs = []
    for number, pair in halves.items():
        if not {"start", "end"} <= pair.keys():
            raise ValueError(f"free bytes run {number} is labelled at one end only")
        name, start = pair["claimed" if "claimed" in pair else "start"]
        end = pair["end"][1]
        if not pair["start"][1] <= start <= end:
            raise ValueError(f"free bytes run {number}'s claim is outside it")
        if end != start:
            runs.append(FreeRun(name, start, end))
    return tuple(sorted(runs, key=lambda run: run.start))


def load_symbol_file(path: Path) -> SymbolFile:
    return parse_wla(path.read_text(encoding="latin-1"))


# --------------------------------------------------------------------------
# Targets in text: the one grammar, in parse_target's docstring.

_NUMBER = re.compile(r"\$([0-9A-Fa-f]+)|0[xX]([0-9A-Fa-f]+)|([0-9]+)")
_BANKED = re.compile(r"\$?([0-9A-Fa-f]{1,2}):([0-9A-Fa-f]{4})")
_TARGET = re.compile(r"([^+\-\s]+)\s*(?:([+-])\s*(\S+))?")


def parse_number(text: str) -> int:
    """``text`` as a number: decimal when bare, hexadecimal after ``$`` or
    ``0x``. Anything else raises, quoting it."""
    m = _NUMBER.fullmatch(text.strip())
    if m is None:
        raise ValueError(
            f"{text!r} is not a number: write it in decimal, or in hex after $ or 0x"
        )
    hex_digits = m.group(1) or m.group(2)
    return int(hex_digits, 16) if hex_digits else int(m.group(3))


def parse_address(text: str) -> int | None:
    """``text`` as a 24-bit address -- ``$BB:AAAA``, ``BB:AAAA``, or a number
    (:func:`parse_number`) -- or ``None`` when it is not one: a label, a
    ``!define``, a target with an offset, a number past 24 bits."""
    text = text.strip()
    if m := _BANKED.fullmatch(text):
        return (int(m.group(1), 16) << 16) | int(m.group(2), 16)
    if _NUMBER.fullmatch(text) is None:
        return None
    address = parse_number(text)
    return address if address <= 0xFFFFFF else None


def parse_target(text: str) -> tuple[int | str, int]:
    """``text`` as ``(address or label, signed offset)``. Anything else
    raises, quoting it.

    The one grammar of every command that takes a target (``yi symbol``,
    ``xref``, ``closure``, ``yi emu run``):

    - a number is decimal when bare, hexadecimal after ``$`` or ``0x``:
      ``16``, ``$10`` and ``0x10`` are one value (:func:`parse_number`);
    - an address is a number, or ``BB:AAAA`` with or without ``$``, which is
      always hexadecimal (:func:`parse_address`);
    - a label is a word that starts with a letter or ``_``: ``BEEF`` is a
      label, ``$BEEF`` an address;
    - a target is an address or a label, optionally followed by ``+N`` or
      ``-N`` with ``N`` a number: ``CODE_reset+10`` is ten bytes in,
      ``CODE_reset+$10`` sixteen.
    """
    m = _TARGET.fullmatch(text.strip())
    if m is None:
        raise ValueError(f"cannot read {text!r} as an address, label or label+offset")
    base_text, sign, offset_text = m.groups()
    base: int | str | None = parse_address(base_text)
    if base is None:
        if NAME.fullmatch(base_text) is None:
            raise ValueError(
                f"cannot read {text!r} as an address, label or label+offset"
            )
        base = base_text
    if sign is None:
        return base, 0
    try:
        offset = parse_number(offset_text)
    except ValueError as error:
        raise ValueError(f"in {text!r}: {error}") from None
    return base, -offset if sign == "-" else offset


#: :func:`parse_address`'s grammar in one line, for a command's help.
ADDRESS_GRAMMAR = "A number is decimal, or hex after $ or 0x; BB:AAAA is hex."
#: :func:`parse_target`'s grammar in one line, for a command's help.
TARGET_GRAMMAR = (
    f"{ADDRESS_GRAMMAR[:-1]}; LABEL+N and LABEL-N offset a label "
    "(FOO+10 is ten bytes in, FOO+$10 sixteen)."
)


def format_offset(offset: int) -> str:
    """A signed offset as a target writes it: ``+$10``, ``-$2``."""
    return f"{'-' if offset < 0 else '+'}${abs(offset):X}"


def format_address(addr: int) -> str:
    return f"${addr >> 16:02X}:{addr & 0xFFFF:04X}"
