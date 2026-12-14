"""A foreign Yoshi's Island image read without its symbols: a hack of USA
V1.0 made by any tool or by hand, its data possibly moved, its image possibly
larger, some of its code possibly changed.

**Nothing of the foreign image's layout is assumed.** What it holds is found
the way the game finds it: through the operand of an instruction that reads
it (a :class:`Site`, a label of the stock build and an offset into it), then
through the game's own pointer tables. Code stays where the stock cartridge
has it far more often than data does, so a site is trusted while the opcode
byte at it is stock's, and :class:`CannotLocate` names it otherwise. The
sites that read one table must agree (:meth:`Rom.locate`). Code a build of
this editor adds is at no stock label: it is reached through the operand of
the hook in stock code (:meth:`Rom.hook`), and an instruction in it is a
:class:`Step` into the routine found, its opcode the build's.

:class:`Site`, :class:`Step` and what a feature's identification answers
live in :mod:`yi_tools.sites`, which the modules defining a feature import.

**Which images are read** (:func:`read_image`): a copier header is taken
off; the image must be whole 32 KB banks and at least the stock cartridge's
size, and not a release named by its SHA-1. Whether it is a hack of the
stock cartridge is judged by code, not by its internal header (a hack may
overwrite that) nor by its share of stock bytes (a hack changes more of them
than USA V1.1 does): the level loader's reads of the level pointer table
(:data:`BASE_SITES`) must hold stock's opcodes (:func:`check_base`). Every
hack keeps them; USA V1.1 and another game have other code there.

**Spans** are ``(start, end)`` image ranges: :func:`union`, :func:`subtract`
and :func:`differences`, what an image changes against the stock one.

Standard library only.
"""

from __future__ import annotations

import hashlib
from bisect import bisect_right
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from yi_tools.patch_formats import (
    Span,
    changed_spans,
    strip_header,
)
from yi_tools.rom_map import LOROM_BANK, bank_reach, carried_reach, rom_offset
from yi_tools.rom_versions import DEFAULT_VERSION, ROM_VERSIONS, UNSUPPORTED
from yi_tools.sites import (  # noqa: F401 - re-exported: readers name them here
    JSL,
    LDA_LONG,
    LDA_LONG_X,
    CannotLocate,
    Holding,
    Hook,
    Identified,
    Range,
    Site,
    Step,
    agreed,
    hooked,
)

#: What an expanded image fills its unused bytes with: a run of other bytes
#: beyond the stock image's size is something put there.
FILL = frozenset({0x00, 0xFF})
#: Runs of non-fill bytes this close are listed as one.
FILL_GAP = 0x10


class ForeignError(ValueError):
    """An image that is not a Yoshi's Island USA V1.0 image or a hack of
    one, or cannot be read."""


#: The level loader, ``CODE_load_level_data_pointers``: where each of its
#: ``LDA.l`` instructions that read the level pointer table is, and the byte
#: of a row its operand names.
LEVEL_LOADER = "CODE_load_level_data_pointers"
LEVEL_TABLE_READS = ((0x0A, 0), (0x10, 1), (0x16, 3), (0x1E, 5))
#: What tells a hack of the stock cartridge: the level loader's reads, which
#: every hack keeps (a hack's hook before them included) and another release
#: or game has other code at.
BASE_SITES = tuple(Site(LEVEL_LOADER, offset) for offset, _ in LEVEL_TABLE_READS)


class Rom:
    """An image read through the stock build's labels: ``image``, possibly
    foreign, and the stock cartridge's ``stock_image`` and main-pass
    ``labels`` (name to bus address); ``data``, the MSU-1 data file beside
    an image that holds MSU-1 data (:mod:`yi_tools.msu`), whose file rows
    name its parts, else ``None``."""

    def __init__(
        self,
        image: bytes,
        stock_image: bytes,
        labels: Mapping[str, int],
        data: bytes | None = None,
    ) -> None:
        self.image = image
        self.stock_image = stock_image
        self.labels = labels
        self.data = data

    @classmethod
    def stock(cls, stock_image: bytes, labels: Mapping[str, int]) -> Rom:
        """The stock cartridge itself, read as a foreign image is."""
        return cls(stock_image, stock_image, labels)

    @property
    def size(self) -> int:
        return len(self.image)

    def address(self, label: str) -> int:
        """The stock build's bus address of ``label``."""
        return self.labels[label]

    def stock_offset(self, label: str) -> int:
        """Where ``label`` is in the stock image."""
        offset = rom_offset(self.labels[label])
        if offset is None:
            raise ValueError(f"{label} is not a ROM label")
        return offset

    def site_offset(self, site: Site) -> int:
        """Where ``site``'s opcode is: the same place in either image."""
        return self.stock_offset(site.label) + site.offset

    def holds(self, site: Site) -> bool:
        """Whether this image's opcode at ``site`` is stock's."""
        at = self.site_offset(site)
        return at < self.size and self.image[at] == self.stock_image[at]

    def operand(self, site: Site) -> int:
        """The operand of the instruction at ``site``, little-endian;
        :class:`CannotLocate` when its opcode is not stock's."""
        at = self.site_offset(site)
        if not self.holds(site):
            raise CannotLocate(
                f"the code at {site} is not the stock cartridge's: its opcode "
                f"is ${self.image[at]:02X} where stock has "
                f"${self.stock_image[at]:02X}"
            )
        return int.from_bytes(self.image[at + 1 : at + 1 + site.width], "little")

    def operand_span(self, site: Site) -> Range:
        """The image range of ``site``'s operand."""
        at = self.site_offset(site) + 1
        return at, at + site.width

    def step_operand(self, start: int, step: Step) -> int:
        """The operand of ``step`` in the routine at bus ``start``,
        little-endian; :class:`CannotLocate` when it is not in the image or
        its opcode is not ``step``'s."""
        at = self.offset(start + step.offset)
        if at + 1 + step.width > self.size:
            raise CannotLocate(
                f"{step} at ${start + step.offset:06X} is not in the image"
            )
        if self.image[at] != step.opcode:
            raise CannotLocate(
                f"the code at {step} (${start + step.offset:06X}) is not the "
                f"build's: its opcode is ${self.image[at]:02X} where the build "
                f"has ${step.opcode:02X}"
            )
        return int.from_bytes(self.image[at + 1 : at + 1 + step.width], "little")

    def step_span(self, start: int, step: Step) -> Range:
        """The image range of the operand of ``step`` in the routine at bus
        ``start``."""
        at = self.offset(start + step.offset) + 1
        return at, at + step.width

    def hook(self, site: Site, opcode: int) -> int:
        """The operand of the instruction a build of this editor puts at the
        stock ``site`` in place of stock's, whose opcode is ``opcode``;
        :class:`CannotLocate` when the image holds another."""
        return self.step_operand(
            self.address(site.label), Step(site.label, site.offset, opcode, site.width)
        )

    def target(self, site: Site) -> int:
        """The bus address ``site`` names: its operand, a 16-bit one in its
        bank (:class:`Site`); :class:`CannotLocate` when an opcode is not
        stock's."""
        operand = self.operand(site)
        if site.width == 3:
            return operand
        if site.bank is None:
            bank = self.labels[site.label] >> 16
        else:
            bank = self.operand(site.bank) & 0xFF
        return bank << 16 | operand

    def target_spans(self, site: Site) -> tuple[Range, ...]:
        """The image ranges of the operands :meth:`target` reads."""
        found = (self.operand_span(site),)
        return found if site.bank is None else (*found, self.operand_span(site.bank))

    def locate(self, readers: Iterable[tuple[Site, int]], name: str) -> int:
        """Where the table ``name`` is in this image: where each of
        ``readers``, a site and the byte of the table its operand names,
        reads it, less that byte. :class:`CannotLocate` when a site's code is
        not stock's or they disagree."""
        found: dict[int, list[str]] = {}
        for site, byte in readers:
            at = self.offset(self.target(site) - byte)
            found.setdefault(at, []).append(str(site))
        if len(found) > 1:
            said = "; ".join(
                f"{', '.join(sites)} at image offset ${at:X}"
                for at, sites in found.items()
            )
            raise CannotLocate(f"the readers of {name} disagree: {said}")
        return next(iter(found))

    def offset(self, address: int) -> int:
        """Where bus ``address`` is in this image; :class:`CannotLocate` for
        one that is not ROM or past the image's end."""
        at = rom_offset(address)
        if at is None or at >= self.size:
            raise CannotLocate(f"${address:06X} is not in the image")
        return at

    def read(self, address: int, length: int) -> bytes:
        """``length`` bytes from bus ``address``, all of them in the image."""
        at = self.offset(address)
        if at + length > self.size:
            raise CannotLocate(f"${address:06X} runs past the image's end")
        return self.image[at : at + length]

    def stream(self, address: int, carries: bool = True) -> tuple[int, bytes]:
        """Where bus ``address`` is in the image, and the bytes a reader
        reaches from it there in image order: one whose 16-bit index
        ``carries`` into the bank byte (:func:`~yi_tools.rom_map.
        carried_reach`, the 65816's ``[dp],y``), else one that wraps inside
        the bank (:func:`~yi_tools.rom_map.bank_reach`, the SuperFX's)."""
        at = self.offset(address)
        reach = carried_reach(address) if carries else bank_reach(address)
        return at, self.image[at : at + reach]


def read_image(path: Path) -> bytes:
    """The headerless image at ``path``: refused by name unless it is whole
    32 KB banks, at least the stock cartridge's size, and not a release this
    tool does not read. Whether it is based on USA V1.0 is
    :func:`check_base`'s."""
    stock = ROM_VERSIONS[DEFAULT_VERSION]
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise ForeignError(f"cannot read {path.name}: {error.strerror}") from None
    image = strip_header(raw)
    digest = hashlib.sha1(image).hexdigest()
    if digest in UNSUPPORTED:
        raise ForeignError(
            f"{path.name} is {UNSUPPORTED[digest]}; only {stock.label} and hacks "
            f"of it are read"
        )
    if len(image) % LOROM_BANK or len(image) < stock.size:
        raise ForeignError(
            f"{path.name} is {len(raw):,} bytes: not a {stock.label} image or a "
            f"hack of one, which is at least {stock.size:,}"
        )
    return image


def check_base(rom: Rom, name: str) -> None:
    """Refuse ``rom``, the image called ``name``, unless every one of
    :data:`BASE_SITES` holds stock's opcode."""
    if not all(rom.holds(site) for site in BASE_SITES):
        raise ForeignError(
            f"{name} is not {ROM_VERSIONS[DEFAULT_VERSION].label} or a hack of "
            f"it: the level loader's code is not where that cartridge has it"
        )


# -- spans ---------------------------------------------------------------------


def union(ranges: Iterable[Range]) -> list[Range]:
    """``ranges`` joined where they overlap or abut, lowest first; empty
    ones dropped."""
    out: list[list[int]] = []
    for start, end in sorted(r for r in ranges if r[1] > r[0]):
        if out and start <= out[-1][1]:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return [(start, end) for start, end in out]


def subtract(spans: Iterable[Span], taken: Iterable[Range]) -> list[Span]:
    """``spans`` without the bytes in ``taken``: the pieces left, lowest
    first."""
    holes = union(taken)
    ends = [end for _, end in holes]
    out: list[Span] = []
    for span in sorted(spans, key=lambda one: one.offset):
        at = span.offset
        index = bisect_right(ends, at)
        while at < span.end:
            if index < len(holes) and holes[index][0] <= at:
                at = holes[index][1]
                index += 1
                continue
            stop = min(span.end, holes[index][0]) if index < len(holes) else span.end
            out.append(Span(at, span.data[at - span.offset : stop - span.offset]))
            at = stop
    return out


@dataclass(frozen=True)
class Differences:
    """What an image changes against the stock one."""

    #: The bytes changed inside the stock image's size.
    inside: tuple[Span, ...]
    #: Beyond it, the runs of bytes other than :data:`FILL`, as spans.
    beyond: tuple[Span, ...]


def differences(stock: bytes, image: bytes) -> Differences:
    """Where ``image``, at least ``stock``'s size, differs from ``stock``."""
    inside = changed_spans(stock, image[: len(stock)])
    beyond: list[Span] = []
    start = None
    last = 0
    for at in range(len(stock), len(image)):
        if image[at] in FILL:
            continue
        if start is not None and at - last > FILL_GAP:
            beyond.append(Span(start, image[start : last + 1]))
            start = None
        if start is None:
            start = at
        last = at
    if start is not None:
        beyond.append(Span(start, image[start : last + 1]))
    return Differences(tuple(inside), tuple(beyond))
