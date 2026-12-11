"""The binary patch formats a patch is imported from, IPS and BPS, and the
BPS a project is exported as.

Both are read to :class:`Span`\\ s, the bytes a patch writes and where in the
image; :mod:`yi_tools.patch_import` turns those into asm. A patch inside a
project is asm; the one binary patch written is :func:`encode_bps`'s, how a
hack is shared.

**IPS** is records of offset and bytes, a literal or a run of one byte, ending
in ``EOF``; :func:`read_ips` expands the runs and joins records that abut,
later bytes winning where two overlap. Its offsets are file offsets, and a
patch made for an image with a 512-byte copier header has every one 512
higher, and nothing in the file says so. :func:`ips_header` tells it by the
offsets only where they reach past the image's end; otherwise
:func:`ips_spans` is told.

**BPS** describes the whole target in terms of the source, with the source's,
the target's and its own CRC32. :func:`apply_bps` applies it to the stock
image, refusing any CRC that does not match; :func:`changed_spans` then reads
what it changed.

:func:`encode_bps` writes one with four actions: **SourceRead** for the
source's own bytes at the same offset, **TargetRead** for literal bytes,
**SourceCopy** for a run of the source found elsewhere through an index of its
aligned blocks, and **TargetCopy** from one byte behind, which is a fill. The
aim is a patch the size of the change rather than the smallest one; runs are
measured by comparing slices that double and halve (:func:`_agreeing`), so
only a changed byte is looked at alone, which keeps a cartridge to well under
a second.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass

from yi_tools.rom_map import LOROM_BANK

IPS_MAGIC = b"PATCH"
IPS_EOF = b"EOF"
BPS_MAGIC = b"BPS1"

#: The copier header some images carry ahead of the cartridge's first byte.
COPIER_HEADER = 0x200


def has_copier_header(raw: bytes) -> bool:
    """Whether ``raw`` is a LoROM image with a copier header ahead of it."""
    return len(raw) % LOROM_BANK == COPIER_HEADER


def strip_header(raw: bytes) -> bytes:
    """``raw`` without the copier header an image may carry."""
    return raw[COPIER_HEADER:] if has_copier_header(raw) else raw


#: The four BPS actions, the low two bits of each action's header.
SOURCE_READ, TARGET_READ, SOURCE_COPY, TARGET_COPY = range(4)

#: :func:`encode_bps` indexes the source at every multiple of this, so a moved
#: run twice this long always holds one whole indexed block.
BLOCK = 16

#: Shortest unchanged run worth leaving the literal for: a SourceRead and the
#: TargetRead that resumes after it cost about this much.
MIN_SAME = 4

#: Shortest fill worth a TargetCopy, which carries an offset as well.
MIN_FILL = 8

#: The largest slice one comparison takes while a run is being measured.
_STRIDE = 1 << 16


class PatchFormatError(ValueError):
    """A binary patch that cannot be read, or not against this image."""


class HeaderUnknown(PatchFormatError):
    """An IPS patch whose offsets do not tell whether they count a copier
    header, converted without the answer."""


@dataclass(frozen=True)
class Span:
    """Bytes a patch writes, at an offset into the headerless image."""

    offset: int
    data: bytes

    @property
    def end(self) -> int:
        return self.offset + len(self.data)


@dataclass(frozen=True)
class IpsPatch:
    """An IPS file read: its records, literal or expanded from a run, in file
    order, and the size its truncation extension asks for, if any."""

    records: tuple[Span, ...]
    truncate: int | None = None
    #: Records that were runs of one byte.
    runs: int = 0


def read_ips(raw: bytes) -> IpsPatch:
    """The records of the IPS file ``raw``; a file cut short or not IPS
    raises :class:`PatchFormatError`."""
    if not raw.startswith(IPS_MAGIC):
        raise PatchFormatError("not an IPS patch: it does not start with PATCH")
    records: list[Span] = []
    runs = 0
    at = len(IPS_MAGIC)
    while True:
        if raw[at : at + 3] == IPS_EOF and len(raw) - at in (3, 6):
            break
        if at + 5 > len(raw):
            raise PatchFormatError(f"the IPS patch ends inside a record at byte {at}")
        offset = int.from_bytes(raw[at : at + 3], "big")
        size = int.from_bytes(raw[at + 3 : at + 5], "big")
        at += 5
        if size == 0:
            if at + 3 > len(raw):
                raise PatchFormatError(f"the IPS patch ends inside a run at byte {at}")
            count = int.from_bytes(raw[at : at + 2], "big")
            records.append(Span(offset, bytes([raw[at + 2]]) * count))
            runs += 1
            at += 3
        else:
            if at + size > len(raw):
                raise PatchFormatError(
                    f"the IPS patch ends inside a record's {size} bytes at byte {at}"
                )
            records.append(Span(offset, raw[at : at + size]))
            at += size
    at += len(IPS_EOF)
    truncate = int.from_bytes(raw[at : at + 3], "big") if at < len(raw) else None
    return IpsPatch(tuple(records), truncate, runs)


def joined(spans: list[Span] | tuple[Span, ...]) -> list[Span]:
    """``spans`` applied in order and read back: the bytes written, as runs
    of adjacent offsets, lowest first."""
    written: dict[int, int] = {}
    for span in spans:
        for index, byte in enumerate(span.data):
            written[span.offset + index] = byte
    out: list[Span] = []
    run: list[int] = []
    start = 0
    for offset in sorted(written):
        if run and offset != start + len(run):
            out.append(Span(start, bytes(run)))
            run = []
        if not run:
            start = offset
        run.append(written[offset])
    if run:
        out.append(Span(start, bytes(run)))
    return out


@dataclass(frozen=True)
class IpsSpans:
    """What an IPS patch writes into a headerless image."""

    spans: tuple[Span, ...]
    #: Records that were runs of one byte.
    runs: int


def ips_header(patch: IpsPatch, image_size: int) -> bool | None:
    """Whether ``patch``'s offsets count a copier header, as far as they
    tell: ``True`` when it writes past the end of an image of
    ``image_size`` bytes by no more than :data:`COPIER_HEADER`, ``None``
    when it writes within the image, which a patch for either kind of image
    may. One that reaches further, or asks to truncate the image, is
    refused."""
    if patch.truncate is not None:
        raise PatchFormatError(
            f"the IPS patch truncates the image to {patch.truncate:,} bytes; "
            f"a cartridge here is always {image_size:,}"
        )
    end = max((record.end for record in patch.records), default=0)
    if end > image_size + COPIER_HEADER:
        raise PatchFormatError(
            f"the IPS patch writes up to offset ${end:X}, past the "
            f"{image_size:,}-byte image"
        )
    return True if end > image_size else None


def ips_spans(patch: IpsPatch, image_size: int, headered: bool) -> IpsSpans:
    """What ``patch`` writes into a headerless image of ``image_size`` bytes,
    ``headered`` saying whether its offsets count a copier header.

    A headered patch's offsets are taken down by :data:`COPIER_HEADER`, and
    what it wrote into the header is dropped. What :func:`ips_header`
    refuses is refused, and so is a patch past the image's end said to have
    no header.
    """
    told = ips_header(patch, image_size)
    spans = joined(patch.records)
    if told and not headered:
        raise PatchFormatError(
            f"the IPS patch writes up to offset ${spans[-1].end:X}, past the "
            f"{image_size:,}-byte image"
        )
    if headered:
        spans = [
            Span(max(span.offset, COPIER_HEADER) - COPIER_HEADER, span.data[cut:])
            for span in spans
            if (cut := max(0, COPIER_HEADER - span.offset)) < len(span.data)
        ]
    return IpsSpans(tuple(spans), patch.runs)


def _number(raw: bytes, at: int, end: int) -> tuple[int, int]:
    """A BPS variable-length number at ``at``, and where the next starts."""
    value, shift = 0, 1
    while True:
        if at >= end:
            raise PatchFormatError("the BPS patch ends inside a number")
        byte = raw[at]
        at += 1
        value += (byte & 0x7F) * shift
        if byte & 0x80:
            return value, at
        shift <<= 7
        value += shift


def _signed(raw: bytes, at: int, end: int) -> tuple[int, int]:
    value, at = _number(raw, at, end)
    return (-1 if value & 1 else 1) * (value >> 1), at


def _crc(raw: bytes, at: int) -> int:
    return int.from_bytes(raw[at : at + 4], "little")


def apply_bps(raw: bytes, source: bytes) -> bytes:
    """The BPS patch ``raw`` applied to ``source``. Its own CRC, the source's
    size and CRC, every command's reach and the target's CRC are checked, and
    a mismatch raises :class:`PatchFormatError` saying which."""
    if not raw.startswith(BPS_MAGIC) or len(raw) < len(BPS_MAGIC) + 15:
        raise PatchFormatError("not a BPS patch: it does not start with BPS1")
    end = len(raw) - 12
    if zlib.crc32(raw[:-4]) != _crc(raw, len(raw) - 4):
        raise PatchFormatError(
            "the BPS patch's own CRC32 does not match: it is damaged"
        )
    source_size, at = _number(raw, len(BPS_MAGIC), end)
    target_size, at = _number(raw, at, end)
    metadata, at = _number(raw, at, end)
    at += metadata
    want_source, want_target = _crc(raw, end), _crc(raw, end + 4)
    if source_size != len(source) or zlib.crc32(source) != want_source:
        raise PatchFormatError(
            f"the BPS patch is for another image: it wants {source_size:,} bytes "
            f"with CRC32 {want_source:08X}, the stock cartridge is "
            f"{len(source):,} with {zlib.crc32(source):08X}"
        )
    target = bytearray()
    source_at = target_at = 0
    while at < end:
        command, at = _number(raw, at, end)
        action, length = command & 3, (command >> 2) + 1
        if len(target) + length > target_size:
            raise PatchFormatError("the BPS patch writes past its target's size")
        if action == SOURCE_READ:
            if len(target) + length > len(source):
                raise PatchFormatError("the BPS patch reads past its source")
            target += source[len(target) : len(target) + length]
        elif action == TARGET_READ:
            if at + length > end:
                raise PatchFormatError("the BPS patch ends inside its data")
            target += raw[at : at + length]
            at += length
        elif action == SOURCE_COPY:
            delta, at = _signed(raw, at, end)
            source_at += delta
            if source_at < 0 or source_at + length > len(source):
                raise PatchFormatError("the BPS patch copies from outside its source")
            target += source[source_at : source_at + length]
            source_at += length
        else:
            delta, at = _signed(raw, at, end)
            target_at += delta
            if target_at < 0 or target_at >= len(target):
                raise PatchFormatError("the BPS patch copies from outside its target")
            for _ in range(length):
                target.append(target[target_at])
                target_at += 1
    if len(target) != target_size or zlib.crc32(target) != want_target:
        raise PatchFormatError(
            f"the BPS patch's result does not match its target CRC32 {want_target:08X}"
        )
    return bytes(target)


def encode_bps(source: bytes, target: bytes) -> bytes:
    """The BPS patch that turns ``source`` into ``target``, with no
    metadata."""
    out = bytearray(BPS_MAGIC)
    out += _bps_number(len(source)) + _bps_number(len(target)) + _bps_number(0)
    index: dict[bytes, int] = {}
    for at in range(0, len(source) - BLOCK + 1, BLOCK):
        block = source[at : at + BLOCK]
        # A uniform block is a fill, which the fill branch encodes better.
        if block.count(block[0]) != BLOCK:
            index.setdefault(block, at)

    shared = min(len(source), len(target))
    size = len(target)
    source_cursor = 0  # where the last SourceCopy ended
    target_cursor = 0  # where the last TargetCopy ended
    literal = 0  # where the pending literal bytes start
    at = 0

    def flush(end: int) -> None:
        if end > literal:
            out.extend(_bps_action(TARGET_READ, end - literal))
            out.extend(target[literal:end])

    while at < size:
        # Unchanged: the source's own byte at the same offset.
        if at < shared and target[at] == source[at]:
            length = _agreeing(target, at, source, at, shared - at)
            if length >= MIN_SAME:
                flush(at)
                out += _bps_action(SOURCE_READ, length)
                at += length
                literal = at
                continue
        # A fill: one byte, repeated. Its first byte is copied from the one
        # before it, so a fill that does not continue one starts as a literal.
        if at + 1 < size and target[at] == target[at + 1]:
            length = _agreeing(target, at, target, at + 1, size - at - 1) + 1
            if length >= MIN_FILL:
                if at == 0 or target[at - 1] != target[at]:
                    at += 1
                    length -= 1
                flush(at)
                out += _bps_action(TARGET_COPY, length)
                out += _bps_offset(at - 1 - target_cursor)
                target_cursor = at - 1 + length
                at += length
                literal = at
                continue
        # Moved: a block of the source somewhere else.
        found = index.get(target[at : at + BLOCK])
        if found is not None:
            start = at
            length = BLOCK + _agreeing(
                target,
                at + BLOCK,
                source,
                found + BLOCK,
                min(size - at, len(source) - found) - BLOCK,
            )
            # Back over the literal too: the block was found at its first
            # aligned piece, which need not be where the moved run begins.
            while start > literal and found and target[start - 1] == source[found - 1]:
                start -= 1
                found -= 1
                length += 1
            flush(start)
            out += _bps_action(SOURCE_COPY, length)
            out += _bps_offset(found - source_cursor)
            source_cursor = found + length
            at = start + length
            literal = at
            continue
        at += 1
    flush(size)

    out += zlib.crc32(source).to_bytes(4, "little")
    out += zlib.crc32(target).to_bytes(4, "little")
    out += zlib.crc32(out).to_bytes(4, "little")
    return bytes(out)


def _agreeing(a: bytes, a_at: int, b: bytes, b_at: int, limit: int) -> int:
    """How many bytes ``a`` from ``a_at`` and ``b`` from ``b_at`` share, up to
    ``limit``: slices that double while they match, then halve onto the first
    byte that does not."""
    length = 0
    step = 8
    growing = True
    while step:
        if (
            length + step <= limit
            and a[a_at + length : a_at + length + step]
            == b[b_at + length : b_at + length + step]
        ):
            length += step
            if not growing:
                step >>= 1
            elif step < _STRIDE:
                step <<= 1
        else:
            growing = False
            step >>= 1
    return length


def _bps_number(value: int) -> bytes:
    """``value`` as :func:`_number` reads it: seven bits a byte, low first,
    the last byte marked by its top bit, and each continuation worth one more
    than its bits, so every number has exactly one spelling."""
    out = bytearray()
    while True:
        bits = value & 0x7F
        value >>= 7
        if not value:
            out.append(0x80 | bits)
            return bytes(out)
        out.append(bits)
        value -= 1


def _bps_action(kind: int, length: int) -> bytes:
    """An action's header: its length less one, over its kind."""
    return _bps_number((length - 1) << 2 | kind)


def _bps_offset(delta: int) -> bytes:
    """A copy's move from its cursor as :func:`_signed` reads it: the
    distance, over the sign in bit 0."""
    return _bps_number(abs(delta) << 1 | (delta < 0))


def changed_spans(source: bytes, target: bytes) -> list[Span]:
    """Where ``target`` differs from ``source``, as runs of changed bytes;
    a target of another size is refused."""
    if len(target) != len(source):
        raise PatchFormatError(
            f"the patch makes a {len(target):,}-byte image of the "
            f"{len(source):,}-byte cartridge; a patch here cannot resize it"
        )
    spans: list[Span] = []
    offset = 0
    while offset < len(source):
        if source[offset] == target[offset]:
            offset += 1
            continue
        start = offset
        while offset < len(source) and source[offset] != target[offset]:
            offset += 1
        spans.append(Span(start, target[start:offset]))
    return spans
