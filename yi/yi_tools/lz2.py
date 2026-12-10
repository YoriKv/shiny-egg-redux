"""LC_LZ2, the command-stream format of the cartridge's LZ2 graphics and tilemaps.

The decoder this mirrors is the SuperFX routine ``CODE_lz2_decompress``: a
stream is a run of commands ended by a ``$FF`` byte, each command a header
followed by its operands.

==========  ============================================================
header      ``CCCLLLLL`` (length ``L+1``, 1-32) or, when ``CCC`` is ``111``,
            ``111CCCLL LLLLLLLL`` (length 1-1024)
``000``     literal: the next *length* bytes
``001``     fill: one byte, *length* times
``010``     word fill: two bytes, alternately, for *length* bytes
``011``     increasing: one byte, then each next one plus one
``1xx``     copy *length* bytes of the output from a big-endian 16-bit
            offset into it; the copy may overlap what it writes
==========  ============================================================

Nothing after a stream's terminator affects its decode, and copies and word
fills up to the long header's 1024 bytes decode as written, though the
cartridge's own streams never go past 512 and 1023.

:func:`encode` is the parse the cartridge's packer chose: it reproduces every
LZ2 stream the cartridge ships ([asset-pipeline](../../docs/yi/asset-pipeline.md)).
"""

from __future__ import annotations

from collections import deque

#: The output a 16-bit backreference offset can reach.
MAX_SIZE = 0x10000

TERMINATOR = 0xFF
MAX_SHORT = 32
MAX_LONG = 1024

OP_LITERAL = 0x00
OP_FILL = 0x20
OP_WORD = 0x40
OP_INCREASING = 0x60
OP_COPY = 0x80


class CorruptStream(ValueError):
    """Bytes that are not an LZ2 stream."""


def decode(data: bytes, limit: int | None = None) -> tuple[bytes, int]:
    """The output of the stream at the start of ``data`` and the offset just
    past its terminator; :class:`CorruptStream` once the output would pass
    ``limit`` bytes, for a stream of unknown bytes."""
    out = bytearray()
    at = 0
    end = len(data)

    def need(count: int) -> None:
        if at + count > end:
            raise CorruptStream(
                f"LZ2 stream runs past its {end} bytes "
                f"(at output {len(out)}, no terminator)"
            )

    while True:
        need(1)
        header = data[at]
        at += 1
        if header == TERMINATOR:
            return bytes(out), at
        if header & 0xE0 == 0xE0:
            need(1)
            op = (header << 3) & 0xE0
            length = ((header & 0x03) << 8 | data[at]) + 1
            at += 1
        else:
            op = header & 0xE0
            length = (header & 0x1F) + 1
        if limit is not None and len(out) + length > limit:
            raise CorruptStream(f"LZ2 stream decodes past {limit} bytes")
        if op == OP_LITERAL:
            need(length)
            out += data[at : at + length]
            at += length
        elif op == OP_FILL:
            need(1)
            out += bytes((data[at],)) * length
            at += 1
        elif op == OP_WORD:
            need(2)
            pair = data[at : at + 2]
            out += (pair * ((length + 1) // 2))[:length]
            at += 2
        elif op == OP_INCREASING:
            need(1)
            first = data[at]
            out += bytes((first + i) & 0xFF for i in range(length))
            at += 1
        else:
            need(2)
            source = data[at] << 8 | data[at + 1]
            at += 2
            if source >= len(out):
                raise CorruptStream(
                    f"LZ2 copy from {source:#x} reaches past the "
                    f"{len(out):#x} bytes written"
                )
            for i in range(length):
                out.append(out[source + i])


# -- writing ---------------------------------------------------------------

#: Below these lengths a command is not taken.
MIN_FILL = 3
MIN_WORD = 4
MIN_INCREASING = 3
MIN_COPY = 4

#: The longest each command is taken; the word fill and the copy stop short of
#: the format's 1024.
MAX_WORD = 1023
MAX_COPY = 512


def _header(out: bytearray, op: int, length: int) -> None:
    if length <= MAX_SHORT:
        out.append(op | (length - 1))
    else:
        count = length - 1
        out.append(0xE0 | (op >> 3) | (count >> 8))
        out.append(count & 0xFF)


def _command(
    out: bytearray, data: bytes, op: int, at: int, length: int, source: int = 0
) -> None:
    """Append the command ``op`` that writes ``length`` bytes of ``data`` from
    ``at``: its header and its operand, ``source`` for a copy."""
    _header(out, op, length)
    if op == OP_LITERAL:
        out += data[at : at + length]
    elif op in (OP_FILL, OP_INCREASING):
        out.append(data[at])
    elif op == OP_WORD:
        out += data[at : at + 2]
    elif op == OP_COPY:
        out += bytes((source >> 8, source & 0xFF))
    else:
        raise ValueError(f"no LZ2 command {op:#x}")


def encode(data: bytes) -> bytes:
    """``data`` as the cartridge's packer wrote it.

    One pass, left to right, no lookahead: at each byte the first of these
    that reaches its minimum length is taken, at its longest --

    1. a fill;
    2. a word fill, stopping where a fill starts;
    3. an increasing run, stopping where a fill or a word fill starts;
    4. a copy, from the earliest place in the output that matches longest,
       stopping where any of the three runs starts;

    -- and otherwise the byte joins the literal run in progress. A literal
    run is cut at 1024 bytes; an increasing run does not wrap past ``$FF``.
    """
    n = len(data)
    if n > MAX_SIZE:
        raise ValueError(f"{n:#x} bytes is past LZ2's {MAX_SIZE:#x}")
    fill = [1] * n
    word = [0] * n
    inc = [1] * n
    for i in range(n - 1, -1, -1):
        if i + 1 < n and data[i + 1] == data[i]:
            fill[i] = min(fill[i + 1] + 1, MAX_LONG)
        if i + 1 < n and data[i + 1] == data[i] + 1:
            inc[i] = min(inc[i + 1] + 1, MAX_LONG)
        word[i] = (
            min(word[i + 1] + 1, MAX_WORD)
            if i + 2 < n and data[i + 2] == data[i]
            else min(2, n - i)
        )
    # Where the next run of each kind starts, so a command can stop short of it.
    next_fill = [n] * (n + 1)
    next_word = [n] * (n + 1)
    next_run = [n] * (n + 1)
    word_len = [0] * n
    inc_len = [0] * n
    for i in range(n - 1, -1, -1):
        next_fill[i] = i if fill[i] >= MIN_FILL else next_fill[i + 1]
        word_len[i] = min(word[i], next_fill[i + 1] - i)
        next_word[i] = i if word_len[i] >= MIN_WORD else next_word[i + 1]
        inc_len[i] = min(inc[i], next_fill[i + 1] - i, next_word[i + 1] - i)
        starts = (
            fill[i] >= MIN_FILL
            or word_len[i] >= MIN_WORD
            or inc_len[i] >= MIN_INCREASING
        )
        next_run[i] = i if starts else next_run[i + 1]

    # Earliest first, so the earliest of equally long matches wins.
    chains: dict[bytes, list[int]] = {}
    indexed = 0

    def copy_at(at: int) -> tuple[int, int] | None:
        nonlocal indexed
        limit = min(MAX_COPY, n - at, next_run[at + 1] - at)
        if limit < MIN_COPY:
            return None
        while indexed < at and indexed + MIN_COPY <= n:
            chains.setdefault(data[indexed : indexed + MIN_COPY], []).append(indexed)
            indexed += 1
        best = source = 0
        for start in chains.get(data[at : at + MIN_COPY], ()):
            length = 0
            while length < limit and data[at + length] == data[start + length]:
                length += 1
            if length > best:
                best, source = length, start
                if best == limit:
                    break
        return (best, source) if best >= MIN_COPY else None

    out = bytearray()
    literal = -1

    def flush(end: int) -> None:
        nonlocal literal
        if literal < 0:
            return
        for at in range(literal, end, MAX_LONG):
            _command(out, data, OP_LITERAL, at, min(end - at, MAX_LONG))
        literal = -1

    at = 0
    while at < n:
        if fill[at] >= MIN_FILL:
            flush(at)
            _command(out, data, OP_FILL, at, fill[at])
            at += fill[at]
        elif word_len[at] >= MIN_WORD:
            flush(at)
            _command(out, data, OP_WORD, at, word_len[at])
            at += word_len[at]
        elif inc_len[at] >= MIN_INCREASING:
            flush(at)
            _command(out, data, OP_INCREASING, at, inc_len[at])
            at += inc_len[at]
        elif copy := copy_at(at):
            length, source = copy
            flush(at)
            _command(out, data, OP_COPY, at, length, source)
            at += length
        else:
            if literal < 0:
                literal = at
            at += 1
    flush(n)
    out.append(TERMINATOR)
    return bytes(out)


def _match_length(data: bytes, source: int, at: int, limit: int) -> int:
    """How many bytes from ``at`` repeat those from ``source``, up to ``limit``."""
    length = 0
    step = 32
    while (
        length + step <= limit
        and data[source + length : source + length + step]
        == data[at + length : at + length + step]
    ):
        length += step
    while length < limit and data[source + length] == data[at + length]:
        length += 1
    return length


def encode_smallest(data: bytes) -> bytes:
    """``data`` as a short LZ2 stream: a shortest-path parse over every command,
    each at its longest and cut to the short header's 32, and literal runs of
    any length. Smaller than the packer's parse, and not the cartridge's."""
    n = len(data)
    if n > MAX_SIZE:
        raise ValueError(f"{n:#x} bytes is past LZ2's {MAX_SIZE:#x}")
    fill = [1] * n
    word = [1] * n
    inc = [1] * n
    for i in range(n - 2, -1, -1):
        if data[i + 1] == data[i]:
            fill[i] = min(fill[i + 1] + 1, MAX_LONG)
        if data[i + 1] == (data[i] + 1) & 0xFF:
            inc[i] = min(inc[i + 1] + 1, MAX_LONG)
    for i in range(n - 1, -1, -1):
        if i + 2 >= n:
            word[i] = n - i
        elif data[i + 2] == data[i]:
            word[i] = min(word[i + 1] + 1, MAX_LONG) if word[i + 1] >= 2 else 3
        else:
            word[i] = 2
    inf = 1 << 30
    cost = [inf] * (n + 1)
    # How each position is reached: (op, length, source).
    via: list[tuple[int, int, int]] = [(0, 0, 0)] * (n + 1)
    cost[0] = 0
    chains: dict[bytes, list[int]] = {}
    # Literal runs ending here: the best start within reach of each header.
    short: deque[int] = deque()
    long: deque[int] = deque()

    def push(window: deque[int], i: int) -> None:
        while window and cost[window[-1]] - window[-1] >= cost[i] - i:
            window.pop()
        window.append(i)

    for at in range(n + 1):
        if at:
            # Literal runs into ``at``: from i with at - i in 1..32 (short) or
            # 33..1024 (long).
            push(short, at - 1)
            while short[0] < at - MAX_SHORT:
                short.popleft()
            i = short[0]
            if cost[i] + 1 + at - i < cost[at]:
                cost[at] = cost[i] + 1 + at - i
                via[at] = (OP_LITERAL, at - i, 0)
            if at - MAX_SHORT - 1 >= 0:
                push(long, at - MAX_SHORT - 1)
                while long[0] < at - MAX_LONG:
                    long.popleft()
                i = long[0]
                if cost[i] + 2 + at - i < cost[at]:
                    cost[at] = cost[i] + 2 + at - i
                    via[at] = (OP_LITERAL, at - i, 0)
        if at == n:
            break
        # (op, length, source, operand bytes) of each command that can start here.
        moves: list[tuple[int, int, int, int]] = []
        if fill[at] >= 2:
            moves.append((OP_FILL, fill[at], 0, 1))
        if word[at] >= 3:
            moves.append((OP_WORD, word[at], 0, 2))
        if inc[at] >= 2:
            moves.append((OP_INCREASING, inc[at], 0, 1))
        if at + 3 <= n:
            key = data[at : at + 3]
            limit = min(MAX_LONG, n - at)
            best = source = 0
            for start in reversed(chains.get(key, ())[-48:]):
                length = _match_length(data, start, at, limit)
                if length > best:
                    best, source = length, start
                    if best == limit:
                        break
            if best >= 3:
                moves.append((OP_COPY, best, source, 2))
            chains.setdefault(key, []).append(at)
        for op, length, source, operand in moves:
            for cut in {length, min(length, MAX_SHORT)}:
                total = cost[at] + (1 if cut <= MAX_SHORT else 2) + operand
                if total < cost[at + cut]:
                    cost[at + cut] = total
                    via[at + cut] = (op, cut, source)
    commands = []
    at = n
    while at:
        op, length, source = via[at]
        at -= length
        commands.append((op, at, length, source))
    out = bytearray()
    for op, at, length, source in reversed(commands):
        _command(out, data, op, at, length, source)
    out.append(TERMINATOR)
    return bytes(out)
