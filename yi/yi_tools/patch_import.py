"""Importing a patch: a binary patch or somebody else's asar file, made asm.

A patch here is asm (:mod:`yi_tools.patches`), so every import ends as one:
the source and the notes on what the conversion did or could not do, which
are also written into the source's header as ``; import:`` lines.

**A binary patch addresses the stock cartridge.** :func:`import_ips` and
:func:`import_bps` turn the bytes it writes into ``org <label>+$<offset>`` and
``db`` lines, each run anchored at the nearest label at or below it among the
stock build's main-pass labels and the SuperFX labels a patch sees
(:func:`yi_tools.superfx_exports.exported_labels`), so it keeps its place in a
build where that label moves, and a run in GSU code is named by the GSU
routine it is in. Whether an IPS patch's offsets count a copier header is
the caller's answer where they do not tell
(:func:`yi_tools.patch_formats.ips_header`), and never guessed. A run
inside a span a build lays data into (:func:`placed_runs`) gets a note: the
editor places those, and the patch will fight an edited level, text or
graphics file.

**An asar file** (:func:`import_asm`) is written for a tool that owns the
assembly; here the framework does. Its 24-bit ROM literals become labels the
same way; mapper lines, the ``asar`` version line and ``autoclean`` go;
``freecode``/``freedata``/``freespace`` become ``%patchcode()`` or
``%patchdata()``, ended at the next ``org`` or ``pullpc`` not under a
``pushpc`` of the block's own, the next freespace claim or the end of the
file; and a ``!LABEL`` written for a tool that injected the game's labels as
defines loses its ``!``.

The stock cartridge image and its two symbol files are the caller's: nothing
here builds one.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from yi_tools import asm_lex
from yi_tools.features import EXPANDABLE_GRAPHICS, EXPANDABLE_LEVELS, FEATURES
from yi_tools.level_layout import TAILS, TEXT_BANK, tail_name, tail_spans
from yi_tools.packed import FILL_END, RUN_END, RUN_START
from yi_tools.patch_formats import (
    HeaderUnknown,
    Span,
    apply_bps,
    changed_spans,
    ips_header,
    ips_spans,
    read_ips,
)
from yi_tools.patches import with_imports
from yi_tools.paths import SRC_DIR
from yi_tools.rom_map import (
    LOROM_BANK,
    bus_address,
    free_spans,
    image_span,
    in_bank_of,
    level_runs,
    rom_offset,
)
from yi_tools.superfx_exports import exported_labels
from yi_tools.symbols import SymbolFile, fold_mirror, names_a_place, preferred


@dataclass(frozen=True)
class Imported:
    """An imported patch: its source, header notes included, and the notes."""

    source: str
    notes: tuple[str, ...]


class Anchors:
    """The stock build's labels a patch sees by image offset -- its main
    pass's and its SuperFX program's -- for anchoring an address to a label,
    and the runs the editor places with every feature on
    (:func:`placed_runs`)."""

    def __init__(self, stock: SymbolFile, superfx: SymbolFile) -> None:
        self._stock = stock
        by_offset: dict[int, list[str]] = {}
        #: Label -> address, for the names an asm patch may already use.
        self.names: dict[str, int] = {}
        for name, address in [*stock.labels, *exported_labels(superfx)]:
            self.names.setdefault(name, address)
            offset = rom_offset(address)
            if offset is None or not names_a_place(name):
                continue
            by_offset.setdefault(offset, []).append(name)
        self._offsets = sorted(by_offset)
        self._names = {o: preferred(names) for o, names in by_offset.items()}
        self._address = {o: self.names[name] for o, name in self._names.items()}

    @cached_property
    def placed(self) -> list[tuple[str, tuple[int, int]]]:
        """:func:`placed_runs` with every feature on, read from the source
        the first time it is asked for."""
        return placed_runs(self._stock, SRC_DIR, FEATURES)

    def anchor(self, offset: int) -> tuple[str, int] | None:
        """The label at or below image ``offset`` in its bank, and how far
        past it ``offset`` is; ``None`` when the bank has none below."""
        index = bisect_right(self._offsets, offset)
        if not index:
            return None
        at = self._offsets[index - 1]
        if not in_bank_of(self._address[at], offset):
            return None
        return self._names[at], offset - at

    def placed_by(self, start: int, end: int) -> str | None:
        """What the editor places in image ``[start, end)``, if anything."""
        for what, (low, high) in self.placed:
            if start < high and low < end:
                return what
        return None


def placed_runs(
    stock: SymbolFile, src_dir: Path, features: Iterable[str]
) -> list[tuple[str, tuple[int, int]]]:
    """The image spans a build with ``features`` lays data into, named: each
    level-data run with the free bytes after it, its room; bank ``$51``'s
    text block and the tail it grows into; with Expandable levels, the tail
    of bank ``$50``; and the compressed-stream run, with Expandable graphics
    to the end of the free bytes it grows into."""
    features = set(features)
    free = {span.start: span.end for span in free_spans(stock)}
    placed = [
        ("a level-data run", (run.start, free.get(run.end, run.end)))
        for run in level_runs(stock)
    ]
    tails = tail_spans(src_dir)
    placed.append(
        (
            f"bank ${TEXT_BANK[4:]}'s text and its tail",
            image_span(*tails[tail_name(TEXT_BANK)]),
        )
    )
    if EXPANDABLE_LEVELS.on(features):
        placed += [
            (
                f"Expandable levels' tail in bank ${bank[4:]}",
                image_span(*tails[tail_name(bank)]),
            )
            for bank in TAILS
            if bank != TEXT_BANK
        ]
    names = dict(stock.labels)
    end = FILL_END if EXPANDABLE_GRAPHICS.on(features) else RUN_END
    placed.append(
        ("the compressed-stream run", image_span(names[RUN_START], names[end]))
    )
    return placed


def _hex(value: int) -> str:
    return f"${value:X}"


def spans_asm(
    spans: list[Span] | tuple[Span, ...], anchors: Anchors
) -> tuple[str, list[str]]:
    """``spans`` as ``org`` and ``db`` lines, and the notes they need: one
    ``org`` per run within one 32 KB bank, anchored at its label."""
    lines: list[str] = []
    notes: list[str] = []
    placed: dict[str, list[str]] = {}
    for span in spans:
        for piece in _within_banks(span):
            found = anchors.anchor(piece.offset)
            if found is None:
                target = f"${bus_address(piece.offset):06X}"
                notes.append(
                    f"no label at or below {target}; its org is the stock address"
                )
            else:
                name, past = found
                target = name if not past else f"{name}+{_hex(past)}"
            lines.append(f"org {target}")
            lines += asm_lex.db_rows(piece.data)
            if what := anchors.placed_by(piece.offset, piece.end):
                placed.setdefault(what, []).append(target)
    for what, targets in placed.items():
        shown = ", ".join(targets[:3]) + (", ..." if len(targets) > 3 else "")
        notes.append(
            f"{len(targets)} org(s) write into {what} ({shown}), which the editor "
            f"places: an edited level or graphics file there will fight the patch"
        )
    return "\n".join([*lines, ""]), notes


def _within_banks(span: Span) -> list[Span]:
    """``span`` cut where it crosses a 32 KB bank, which one ``org`` cannot."""
    out = []
    at = span.offset
    while at < span.end:
        stop = min(span.end, (at // LOROM_BANK + 1) * LOROM_BANK)
        out.append(Span(at, span.data[at - span.offset : stop - span.offset]))
        at = stop
    return out


def _finish(body: str, notes: list[str]) -> Imported:
    return Imported(with_imports(body, notes), tuple(notes))


def import_ips(
    raw: bytes,
    stock_image: bytes,
    stock: SymbolFile,
    superfx: SymbolFile,
    headered: bool | None = None,
) -> Imported:
    """The IPS patch ``raw`` as asm against the stock cartridge, whose image
    and main and SuperFX symbol files are given. ``headered`` says whether
    its offsets count a copier header; ``None`` leaves it to the offsets,
    and a patch they do not tell for raises :class:`HeaderUnknown`."""
    patch = read_ips(raw)
    told = ips_header(patch, len(stock_image))
    if headered is None:
        if told is None:
            raise HeaderUnknown(
                "the IPS patch does not say whether it was made for an image "
                "with a copier header"
            )
        head_note = (
            "its offsets counted a 512-byte copier header, as it writes past "
            "the image's end: taken off; what it wrote into the header is dropped"
        )
    elif headered:
        head_note = (
            "the importer was told it was made for an image with a 512-byte "
            "copier header: its offsets taken down; what it wrote into the "
            "header is dropped"
        )
    else:
        head_note = (
            "the importer was told it was made for an image with no copier header"
        )
    found = ips_spans(
        patch, len(stock_image), told is True if headered is None else headered
    )
    body, notes = spans_asm(found.spans, Anchors(stock, superfx))
    written = sum(len(span.data) for span in found.spans)
    head = [f"from IPS: {written:,} bytes in {len(found.spans)} runs"]
    if found.runs:
        head.append(f"{found.runs} run-length records expanded")
    head.append(head_note)
    return _finish(body, [*head, *notes])


def import_bps(
    raw: bytes, stock_image: bytes, stock: SymbolFile, superfx: SymbolFile
) -> Imported:
    """The BPS patch ``raw`` as asm against the stock cartridge: applied to
    its image, CRCs checked, and the bytes it changed converted."""
    spans = changed_spans(stock_image, apply_bps(raw, stock_image))
    body, notes = spans_asm(spans, Anchors(stock, superfx))
    written = sum(len(span.data) for span in spans)
    return _finish(
        body, [f"from BPS: {written:,} bytes changed in {len(spans)} runs", *notes]
    )


# --------------------------------------------------------------------------
# asar files

#: A whole-line mapper directive: the framework has set the mapping, and one
#: mid-assembly would remap everything after it.
_MAPPER = re.compile(
    r"^\s*(lorom|hirom|exlorom|exhirom|sa1rom|fullsa1rom|sfxrom|norom|fastrom"
    r"|slowrom)\s*$",
    re.IGNORECASE,
)
_ASAR_VERSION = re.compile(r"^\s*asar\s+[\d.]+\s*$", re.IGNORECASE)
_ASAR_FREESPACE = re.compile(
    r"^(\s*)(freecode|freedata|freespace)\b(.*)$", re.IGNORECASE
)
_FREESPACEBYTE = re.compile(r"^\s*freespacebyte\b", re.IGNORECASE)
_AUTOCLEAN_JUMP = re.compile(r"^(\s*)autoclean\s+(jsl|jml|dl)\b", re.IGNORECASE)
_AUTOCLEAN = re.compile(r"^\s*autoclean\b", re.IGNORECASE)
_PC_STATEMENT = re.compile(r"^\s*(org|pushpc|pullpc)\b", re.IGNORECASE)

#: A line asar evaluates as it reads, where a label is not static and a
#: number must stay one.
_STATIC_ONLY = re.compile(
    r"^\s*(?:(?:if|elseif|while|assert)\b|![A-Za-z0-9_]+\s*#=)", re.IGNORECASE
)

#: A 24-bit address literal, not an immediate and not part of a longer one.
_LONG_ADDRESS = re.compile(r"(?<![#$\w])\$([0-9A-Fa-f]{6})\b")

#: A define, which a tool that injected the game's labels as defines spelled
#: a label with.
_DEFINE_USE = re.compile(r"!([A-Za-z_][A-Za-z0-9_]*)")
_DEFINE_SET = re.compile(r"^\s*!([A-Za-z_][A-Za-z0-9_]*)\s*[#:?]?=")

#: A token spelled like one of the disassembly's own labels.
_LABEL_TOKEN = re.compile(r"\b(?:CODE|DATA|ADDR|UNK|FXCODE|FXDATA)_\w+\b")


def import_asm(source: str, stock: SymbolFile, superfx: SymbolFile) -> Imported:
    """The asar file ``source`` rewritten for the hook, against the stock
    build's main and SuperFX symbol files."""
    anchors = Anchors(stock, superfx)
    defined = {m[1] for line in source.split("\n") if (m := _DEFINE_SET.match(line))}
    notes: list[str] = []
    counts = {"labels": 0, "not_rom": 0, "static": 0, "defines": 0}
    out: list[str] = []
    open_block = ""
    #: The pushpc's inside the open block not yet pulled: an org or pullpc
    #: under one moves the code elsewhere and back, and leaves the block open.
    pushed = 0

    def close() -> None:
        nonlocal open_block
        if open_block:
            out.append(f"%end{open_block}()")
            open_block = ""

    def symbolize(match: re.Match[str], number: int) -> str:
        address = int(match[1], 16)
        offset = rom_offset(address)
        if offset is None:
            counts["not_rom"] += 1
            return match[0]
        found = anchors.anchor(offset)
        if found is None:
            notes.append(f"line {number}: no label at or below {match[0]}; left as is")
            return match[0]
        counts["labels"] += 1
        name, past = found
        text = name if not past else f"{name}+{_hex(past)}"
        return f"{text}|$800000" if fold_mirror(address) != address else text

    def undefine(match: re.Match[str]) -> str:
        name = match[1]
        if name in anchors.names and name not in defined:
            counts["defines"] += 1
            return name
        return match[0]

    lines = source.replace("\r\n", "\n").split("\n")
    for number, raw in enumerate(lines, start=1):
        code, marker, comment = raw.partition(";")
        if _ASAR_VERSION.match(code):
            notes.append(f"line {number}: dropped the asar version line")
            continue
        if _MAPPER.match(code):
            notes.append(f"line {number}: dropped {code.strip()}: the mapping is set")
            continue
        if _FREESPACEBYTE.match(code):
            notes.append(f"line {number}: dropped freespacebyte")
            continue
        if found := _ASAR_FREESPACE.match(code):
            close()
            open_block = "patchdata" if found[2].lower() == "freedata" else "patchcode"
            pushed = 0
            out.append(f"{found[1]}%{open_block}(){marker}{comment}")
            notes.append(f"line {number}: {found[2]} became %{open_block}()")
            continue
        if open_block and (moved := _PC_STATEMENT.match(code)):
            word = moved[1].lower()
            if word == "pushpc":
                pushed += 1
            elif pushed and word == "pullpc":
                pushed -= 1
            elif not pushed:
                close()
        if found := _AUTOCLEAN_JUMP.match(code):
            code = found[1] + code[found.end() - len(found[2]) :]
            notes.append(f"line {number}: dropped autoclean")
        elif _AUTOCLEAN.match(code):
            notes.append(f"line {number}: dropped {code.strip()}")
            continue
        code = _DEFINE_USE.sub(undefine, code)
        if _STATIC_ONLY.match(code):
            counts["static"] += len(_LONG_ADDRESS.findall(code))
        else:
            code = _LONG_ADDRESS.sub(lambda m, at=number: symbolize(m, at), code)
        for token in _LABEL_TOKEN.findall(code):
            if token not in anchors.names:
                notes.append(f"line {number}: {token} is not a label of this build")
        out.append(code + marker + comment)
    while out and not out[-1].strip():
        out.pop()
    close()
    head = []
    if counts["labels"]:
        head.append(f"{counts['labels']} ROM address(es) rewritten as labels")
    if counts["defines"]:
        head.append(f"{counts['defines']} !LABEL define(s) written as the label")
    if counts["not_rom"]:
        head.append(f"{counts['not_rom']} address(es) outside ROM left as they are")
    if counts["static"]:
        head.append(
            f"{counts['static']} address(es) left as numbers on a conditional, "
            f"where asar wants one"
        )
    return _finish("\n".join([*out, ""]), [*head, *notes])
