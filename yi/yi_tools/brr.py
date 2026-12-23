"""BRR, the S-DSP's sample format: decoded to 16-bit PCM as the DSP decodes
it, encoded from PCM with an optional loop, read and written in its two file
forms, and read out of an AddmusicK sample bank.

The block format, the DSP's arithmetic, what the encoder searches and
guarantees, and the file forms are in ``docs/yi/audio-samples.md``. In
short: :func:`decode` is the DSP's decode, wrap included, entered with a zero
state; :func:`encode` searches every filter and shift 0-12 per block, puts the
first block and the loop-start block on filter 0, and puts the loop start on a
block boundary with silence ahead of the sample; :func:`resample` fits a loop
to whole blocks; :func:`parse` and :func:`write` are the raw and the
AddmusicK file forms, and :func:`bank_sample` a slot of a bank.

Ported from shiny-egg (GPL-3.0). Stdlib-only and Qt-free.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from yi_tools.audio import BRR_BLOCK

#: Samples in a block.
BLOCK_SAMPLES = 16

_END = 0x01
_LOOP = 0x02
_SHIFTS = range(13)

#: AddmusicK's loop header ahead of the blocks.
ADDMUSICK_HEADER = 2

#: AddmusicK's sample bank: its file's extension and size, the bytes ahead of
#: the slots, and the slots, each a start and a loop address. The addresses
#: count from :data:`_BANK_BASE` at the first slot.
BANK_SUFFIX = ".bnk"
BANK_SIZE = 0x8000
BANK_HEADER = 12
BANK_SLOTS = 64
_BANK_BASE = 0x8000


class BrrError(ValueError):
    """BRR data, or a request of it, the DSP or the encoder cannot take."""


class LoopPastEnd(BrrError):
    """A loop start on a block boundary, at or past the sample's end."""


@dataclass(frozen=True)
class Decoded:
    #: 16-bit output, 16 samples a block.
    pcm: list[int]
    #: The end block's loop bit.
    loops: bool
    #: Bytes through the end block.
    size: int


@dataclass(frozen=True)
class Sample:
    #: The blocks, the end block last.
    data: bytes
    #: The loop start as a byte offset into :attr:`data`, or ``None`` when the
    #: sample does not loop or its form does not carry the offset.
    loop: int | None = None

    @property
    def loops(self) -> bool:
        return bool(self.data[-BRR_BLOCK] & _LOOP)


# --- Decode -------------------------------------------------------------------


def check_loop(loop: int, size: int) -> None:
    """:class:`BrrError` unless the byte offset ``loop`` starts one of the
    blocks of a ``size``-byte sample; :class:`LoopPastEnd` when it starts a
    block at or past the end."""
    if loop % BRR_BLOCK:
        raise BrrError(
            f"loop start ${loop:04X} is not on a {BRR_BLOCK}-byte block boundary"
        )
    if loop >= size:
        raise LoopPastEnd(
            f"loop start ${loop:04X} is past its {size // BRR_BLOCK} blocks"
        )


def sample_end(data: bytes) -> int:
    """The bytes of the sample at the start of ``data``, through its end
    block, or :class:`BrrError` when no whole block ends it."""
    for at in range(0, len(data) - BRR_BLOCK + 1, BRR_BLOCK):
        if data[at] & _END:
            return at + BRR_BLOCK
    raise BrrError(
        f"no end block in {len(data)} bytes ({len(data) // BRR_BLOCK} whole blocks)"
    )


def decode(data: bytes) -> Decoded:
    """The sample at the start of ``data`` as the DSP outputs it, through its
    end block, entered with a zero state."""
    size = sample_end(data)
    pcm: list[int] = []
    out = pcm.append
    p1 = p2 = 0
    for at in range(0, size, BRR_BLOCK):
        head = data[at]
        shift = head >> 4
        flt = (head >> 2) & 3
        for byte in data[at + 1 : at + BRR_BLOCK]:
            for nib in (byte >> 4, byte & 15):
                if nib >= 8:
                    nib -= 16
                if shift <= 12:
                    s = (nib << shift) >> 1
                else:
                    s = -2048 if nib < 0 else 0
                if flt == 1:
                    s += p1 + (-p1 >> 4)
                elif flt == 2:
                    s += 2 * p1 + (-3 * p1 >> 5) - p2 + (p2 >> 4)
                elif flt == 3:
                    s += 2 * p1 + (-13 * p1 >> 6) - p2 + (3 * p2 >> 4)
                s = -32768 if s < -32768 else 32767 if s > 32767 else s
                s = ((s * 2 + 0x8000) & 0xFFFF) - 0x8000
                out(s)
                p2 = p1
                p1 = s >> 1
    return Decoded(pcm, bool(data[size - BRR_BLOCK] & _LOOP), size)


#: The silent blocks :func:`trimmed` keeps, the end block the last. The DSP
#: stops the voice once it has decoded the end block, a few samples before
#: they play, so one silent block would cut the interpolation of the sound's
#: last samples into silence; two keep the output as it was.
_SILENT_KEPT = 2


def trimmed(data: bytes, loop: int) -> bytes:
    """``data``, a sample looping from byte ``loop`` when it loops, without
    what the DSP never plays or plays as silence: the blocks after its end
    block, unless the loop starts there, and, for a sample that does not
    loop, the blocks that end it in silence past the second of them, that
    one made its end block (:data:`_SILENT_KEPT`). The DSP stops a voice
    whose sample ends without a loop, which outputs nothing as the silent
    blocks would, so the output is the same."""
    size = sample_end(data)
    decoded = decode(data)
    if decoded.loops:
        return data if loop >= size else data[:size]
    blocks = size // BRR_BLOCK
    kept = blocks
    while kept and not any(
        decoded.pcm[(kept - 1) * BLOCK_SAMPLES : kept * BLOCK_SAMPLES]
    ):
        kept -= 1
    if blocks - kept < 1 + _SILENT_KEPT:
        return data[:size]
    at = (kept + _SILENT_KEPT - 1) * BRR_BLOCK
    head = (data[at] | _END) & ~_LOOP
    return data[:at] + bytes((head,)) + data[at + 1 : at + BRR_BLOCK]


# --- Encode -------------------------------------------------------------------


def encoded_size(samples: int, loop: int | None = None) -> int:
    """The bytes :func:`encode` makes of ``samples`` samples looping from
    sample ``loop``."""
    pad = 0 if loop is None else -loop % BLOCK_SAMPLES
    return -(-(samples + pad) // BLOCK_SAMPLES) * BRR_BLOCK


def encode(pcm: Sequence[int], loop: int | None = None) -> Sample:
    """``pcm`` as BRR, looping from sample ``loop`` when given.

    Silence ahead of the sample puts the loop start on a block boundary; the
    loop itself must be whole blocks, or :class:`BrrError`. Without a loop the
    last block is filled with silence.
    """
    pcm = list(pcm)
    loop_block = None
    if loop is not None:
        body = len(pcm) - loop
        if body <= 0 or body % BLOCK_SAMPLES:
            raise BrrError(
                f"the loop from sample {loop} of {len(pcm)} is {body} samples, "
                f"not whole {BLOCK_SAMPLES}-sample blocks: resample it to fit"
            )
        pad = -loop % BLOCK_SAMPLES
        pcm = [0] * pad + pcm
        loop_block = (loop + pad) // BLOCK_SAMPLES
    pcm += [0] * (-len(pcm) % BLOCK_SAMPLES)
    blocks = len(pcm) // BLOCK_SAMPLES
    out = bytearray()
    p1 = p2 = 0
    for b in range(blocks):
        target = pcm[b * BLOCK_SAMPLES : (b + 1) * BLOCK_SAMPLES]
        filters = (0,) if b == 0 or b == loop_block else (0, 1, 2, 3)
        best = _best_block(target, p1, p2, filters)
        _, flt, shift, nibs, p1, p2 = best
        head = shift << 4 | flt << 2
        if b == blocks - 1:
            head |= _END | (_LOOP if loop is not None else 0)
        out.append(head)
        out.extend((nibs[i] & 15) << 4 | (nibs[i + 1] & 15) for i in range(0, 16, 2))
    return Sample(bytes(out), None if loop_block is None else loop_block * BRR_BLOCK)


def _best_block(target: list[int], p1: int, p2: int, filters: Sequence[int]):
    """The least-error ``(error, filter, shift, nibbles, p1, p2)`` for one
    block, entered with the state ``p1``, ``p2``."""
    best_err = 1 << 62
    best = None
    for flt in filters:
        for shift in _SHIFTS:
            half = (1 << shift) >> 1
            a, b = p1, p2
            err = 0
            nibs = []
            for t in target:
                if flt == 0:
                    p = 0
                elif flt == 1:
                    p = a + (-a >> 4)
                elif flt == 2:
                    p = 2 * a + (-3 * a >> 5) - b + (b >> 4)
                else:
                    p = 2 * a + (-13 * a >> 6) - b + (3 * b >> 4)
                d = t - 2 * p
                n = (d + half) >> shift
                if -8 <= n <= 7:
                    s = ((n << shift) >> 1) + p
                    s = -32768 if s < -32768 else 32767 if s > 32767 else s
                    s = ((s * 2 + 0x8000) & 0xFFFF) - 0x8000
                    e = (s - t) * (s - t)
                else:
                    # Out of reach: the nearest end of the range, or the
                    # nibble whose sum wraps nearest the target.
                    n, s, e = _saturated(d, t, p, shift, half)
                err += e
                if err >= best_err:
                    break
                nibs.append(n)
                b = a
                a = s >> 1
            else:
                best_err = err
                best = (err, flt, shift, nibs, a, b)
    return best


def _saturated(d: int, t: int, p: int, shift: int, half: int) -> tuple[int, int, int]:
    """``(nibble, output, squared error)`` for a sample whose nearest nibble is
    out of range: the range's end toward the target, or the nibble nearest
    the target 65536 away, which the doubling wraps onto it."""
    best = None
    for target in (d, d - 0x10000 if d > 0 else d + 0x10000):
        n = (target + half) >> shift
        n = -8 if n < -8 else 7 if n > 7 else n
        s = ((n << shift) >> 1) + p
        s = -32768 if s < -32768 else 32767 if s > 32767 else s
        s = ((s * 2 + 0x8000) & 0xFFFF) - 0x8000
        e = (s - t) * (s - t)
        if best is None or e < best[2]:
            best = (n, s, e)
    return best


# --- Resample -----------------------------------------------------------------


@dataclass(frozen=True)
class Resampled:
    pcm: list[int]
    #: The loop start, a sample index, or ``None``.
    loop: int | None
    #: The ratio applied, output samples per input sample: the one asked, moved
    #: as far as a loop of whole blocks needs.
    ratio: Fraction


def resample(
    pcm: Sequence[int], ratio: Fraction | int, loop: int | None = None
) -> Resampled:
    """``pcm`` at ``ratio`` output samples per input sample, each output the
    mean of the input it spans (a box filter: no taps to choose, exact in
    integers, and at ratio 1/2 the pair average).

    With a loop from sample ``loop``, the loop becomes the nearest whole number
    of blocks (one at least) and the whole sample takes that loop's ratio, so
    the head and the loop keep one pitch. Ratio 1 fits a loop alone.
    """
    ratio = Fraction(ratio)
    if loop is None:
        size = max(1, round(len(pcm) * ratio))
        return Resampled(_box(pcm, size), None, Fraction(size, len(pcm)))
    body = len(pcm) - loop
    blocks = max(1, round(body * ratio / BLOCK_SAMPLES))
    ratio = Fraction(blocks * BLOCK_SAMPLES, body)
    head = round(loop * ratio)
    return Resampled(
        _box(pcm[:loop], head) + _box(pcm[loop:], blocks * BLOCK_SAMPLES), head, ratio
    )


def _box(pcm: Sequence[int], size: int) -> list[int]:
    """``pcm`` as ``size`` samples, each the mean of the span it covers,
    rounded half up. In units of ``1/size`` of an input sample, input ``i``
    covers ``[i*size, (i+1)*size)`` and output ``j`` covers ``[j*n, (j+1)*n)``.
    """
    n = len(pcm)
    if not n or not size:
        return []
    out = []
    i = 0
    for j in range(size):
        lo, hi = j * n, (j + 1) * n
        acc = 0
        while i * size < hi:
            acc += pcm[i] * (min((i + 1) * size, hi) - max(i * size, lo))
            if (i + 1) * size > hi:
                break
            i += 1
        out.append((2 * acc + n) // (2 * n))
    return out


# --- File forms ---------------------------------------------------------------


def parse(data: bytes, addmusick: bool) -> Sample:
    """A ``.brr`` file's bytes, AddmusicK's form or the raw one: whole blocks,
    the end block last, an AddmusicK loop start on a block inside it; else
    :class:`BrrError` saying what was found."""
    header = ADDMUSICK_HEADER if addmusick else 0
    if len(data) < header:
        raise BrrError(f"{len(data)} bytes, shorter than the loop header")
    blocks = data[header:]
    if not blocks or len(blocks) % BRR_BLOCK:
        raise BrrError(
            f"{len(blocks)} bytes of blocks, not a whole number of "
            f"{BRR_BLOCK}-byte blocks"
            + (" after the 2-byte loop header" if addmusick else "")
        )
    end = sample_end(blocks)
    if end != len(blocks):
        raise BrrError(
            f"the end block is block {end // BRR_BLOCK - 1} of "
            f"{len(blocks) // BRR_BLOCK}: blocks follow it"
        )
    sample = Sample(blocks)
    if not addmusick or not sample.loops:
        return sample
    loop = int.from_bytes(data[:ADDMUSICK_HEADER], "little")
    check_loop(loop, len(blocks))
    return Sample(blocks, loop)


def bank_sample(bank: bytes, slot: int) -> Sample | None:
    """The sample in ``slot`` of an AddmusicK sample bank's bytes, through its
    end block, or ``None`` for an empty slot; :class:`BrrError` for a bank of
    another size or a slot that names no whole sample in it. The loop start
    is as the bank gives it: :func:`check_loop` rules on it."""
    if len(bank) != BANK_SIZE:
        raise BrrError(f"{len(bank)} bytes, not the {BANK_SIZE} of a sample bank")
    body = bank[BANK_HEADER:]
    at = slot * 4
    start = int.from_bytes(body[at : at + 2], "little")
    loop = int.from_bytes(body[at + 2 : at + 4], "little")
    if start == loop == 0:
        return None
    offset = start - _BANK_BASE
    if not 0 <= offset < len(body):
        raise BrrError(f"start ${start:04X} is outside the bank")
    data = body[offset:]
    sample = Sample(data[: sample_end(data)])
    if not sample.loops:
        return sample
    if loop < start:
        raise BrrError(f"loop start ${loop:04X} is ahead of its start ${start:04X}")
    return Sample(sample.data, loop - start)


def write(sample: Sample, addmusick: bool) -> bytes:
    """``sample`` as a ``.brr`` file in AddmusicK's form or the raw one."""
    if not addmusick:
        return sample.data
    return (sample.loop or 0).to_bytes(ADDMUSICK_HEADER, "little") + sample.data
