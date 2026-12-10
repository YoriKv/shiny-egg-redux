"""LC_LZ16, the bit-stream format of the cartridge's LZ16 graphics.

The decoder this mirrors is the SuperFX routine ``CODE_lz16_decompress``. It
draws a picture 128 pixels wide, a row of 4-bit pixels at a time, and the
SuperFX's plot hardware stores the picture as 4bpp tiles, sixteen to a row of
tiles. The stream does not say how many rows it holds: the caller passes the
count in R3, so a stream is decoded for a number of rows.

**The stream.** Bits are read from the least significant end of each byte. The
first four bytes, little-endian, hold seven 4-bit colors (the *predictors*,
lowest nibble first) and, in the top nibble, the stream's first four bits. Each
row starts as a copy of the row above (row 0 as color 0), and a cursor walks
it from pixel 127 leftwards until it leaves the row. A row opens with one bit:
0 means every command in it is a fill, 1 that each command carries a 2-bit
kind, its first bit read the high bit. A command is a count, then its kind,
then its operands:

- **count**: pairs of bits ``1 b`` add ``b`` at the next bit position, up from
  bit 0; a ``0`` ends it and sets the bit above the last. ``0`` is 1, ``1 0 0``
  is 2, ``1 1 0`` 3, ``1 0 1 0 0`` 4.
- kind **0**, skip: move the cursor left past *count* runs of equal pixels.
- kind **1**, fill: a 3-bit index (most significant bit first) names a
  predictor; index 7 is followed by the fill's color itself, four bits, most
  significant first. The *count* pixels ending at the cursor take that color.
- kind **2**, extend: the run under the cursor carries on over the *count*
  pixels past it, and the pixel after those takes the color that was just
  past the run.
- kind **3**, jump: the cursor moves left past the run under it, then right
  by *count*, and the pixel it lands on takes the color past the run.

:func:`encode` searches each row for its fewest bits over all four kinds, and
against fills alone, and chooses for each row whether its commands carry a
kind. It does not reproduce the shipped streams (``yi_tools.packed``
measures it).
"""

from __future__ import annotations

#: Pixels in a row, and the bytes a row of 4bpp pixels takes.
ROW_PIXELS = 128
ROW_BYTES = ROW_PIXELS // 2

#: Rows in a row of 8x8 tiles, and the bytes a 4bpp tile takes.
TILE_ROWS = 8
TILE_BYTES = 32
TILES_PER_ROW = ROW_PIXELS // 8

#: The plot hardware places a 128-pixel-wide picture as consecutive tiles only
#: in its top half.
MAX_ROWS = 128

_PREDICTORS = 7


class CorruptStream(ValueError):
    """Bytes that are not an LZ16 stream of the asked-for size."""


def rows_for(size: int) -> int:
    """The rows a decoded picture of ``size`` bytes holds, or
    :class:`ValueError` for a size that is not whole rows of tiles."""
    tile_row = ROW_BYTES * TILE_ROWS
    if size <= 0 or size % tile_row or size // ROW_BYTES > MAX_ROWS:
        raise ValueError(
            f"an LZ16 picture is 1 to {MAX_ROWS // TILE_ROWS} rows of "
            f"{tile_row} bytes, not {size} bytes"
        )
    return size // ROW_BYTES


class _Bits:
    def __init__(self, data: bytes) -> None:
        if len(data) < 4:
            raise CorruptStream("LZ16 stream shorter than its 4-byte header")
        header = int.from_bytes(data[:4], "little")
        self.predictors = [(header >> (4 * i)) & 0xF for i in range(_PREDICTORS)]
        self.data = data
        self.at = 4
        self.buffer = header >> 28
        self.left = 4

    def bit(self) -> int:
        if not self.left:
            if self.at >= len(self.data):
                raise CorruptStream("LZ16 stream runs past its end")
            self.buffer = self.data[self.at]
            self.at += 1
            self.left = 8
        bit = self.buffer & 1
        self.buffer >>= 1
        self.left -= 1
        return bit

    def number(self, width: int) -> int:
        value = 0
        for _ in range(width):
            value = value << 1 | self.bit()
        return value


def _walk_run(row: list[int], cursor: int) -> int:
    """The cursor moved left past the run of equal pixels it is on."""
    color = row[cursor]
    cursor -= 1
    while cursor >= 0 and row[cursor] == color:
        cursor -= 1
    return cursor


def decode_pixels(data: bytes, rows: int) -> tuple[list[list[int]], int]:
    """The picture's rows of pixels, and the offset of the byte holding the
    stream's last bit plus one."""
    bits = _Bits(data)
    picture: list[list[int]] = []
    row = [0] * ROW_PIXELS
    for _ in range(rows):
        row = list(row)
        kinds = bits.bit()
        cursor = ROW_PIXELS - 1
        while 0 <= cursor < ROW_PIXELS:
            count = 0
            mask = 1
            while bits.bit():
                count |= bits.bit() * mask
                mask <<= 1
                if mask > ROW_PIXELS:
                    raise CorruptStream(f"LZ16 count overflows at row {len(picture)}")
            count |= mask
            kind = bits.number(2) if kinds else 1
            if kind == 1:
                index = bits.number(3)
                color = bits.number(4) if index == 7 else bits.predictors[index]
                if count > cursor + 1:
                    raise CorruptStream(f"LZ16 fill runs off row {len(picture)}")
                row[cursor - count + 1 : cursor + 1] = [color] * count
                cursor -= count
            elif kind == 0:
                for _ in range(count):
                    if cursor < 0:
                        raise CorruptStream(f"LZ16 skip runs off row {len(picture)}")
                    cursor = _walk_run(row, cursor)
            elif kind == 2:
                color = row[cursor]
                cursor = _walk_run(row, cursor)
                if cursor < 0 or count > cursor + 1:
                    raise CorruptStream(f"LZ16 extend runs off row {len(picture)}")
                kept = row[cursor]
                row[cursor - count + 1 : cursor + 1] = [color] * count
                cursor -= count
                if cursor >= 0:
                    row[cursor] = kept
            else:
                cursor = _walk_run(row, cursor)
                kept = row[cursor] if cursor >= 0 else 0
                cursor += count
                if not 0 <= cursor < ROW_PIXELS:
                    raise CorruptStream(f"LZ16 jump leaves row {len(picture)}")
                row[cursor] = kept
        picture.append(row)
    return picture, bits.at


def to_tiles(picture: list[list[int]]) -> bytes:
    """Rows of 128 4-bit pixels as SNES 4bpp tiles, sixteen to a row of tiles."""
    out = bytearray(len(picture) * ROW_BYTES)
    for y, row in enumerate(picture):
        tile_base = (y // TILE_ROWS) * TILES_PER_ROW * TILE_BYTES + (y % TILE_ROWS) * 2
        for tile in range(TILES_PER_ROW):
            planes = [0, 0, 0, 0]
            for x in range(8):
                pixel = row[tile * 8 + x]
                shift = 7 - x
                for plane in range(4):
                    planes[plane] |= ((pixel >> plane) & 1) << shift
            at = tile_base + tile * TILE_BYTES
            out[at], out[at + 1] = planes[0], planes[1]
            out[at + 16], out[at + 17] = planes[2], planes[3]
    return bytes(out)


def from_tiles(tiles: bytes) -> list[list[int]]:
    """The inverse of :func:`to_tiles`."""
    rows = rows_for(len(tiles))
    picture = []
    for y in range(rows):
        tile_base = (y // TILE_ROWS) * TILES_PER_ROW * TILE_BYTES + (y % TILE_ROWS) * 2
        row = []
        for tile in range(TILES_PER_ROW):
            at = tile_base + tile * TILE_BYTES
            planes = (tiles[at], tiles[at + 1], tiles[at + 16], tiles[at + 17])
            for x in range(8):
                shift = 7 - x
                row.append(sum(((planes[p] >> shift) & 1) << p for p in range(4)))
        picture.append(row)
    return picture


def decode(data: bytes, rows: int) -> tuple[bytes, int]:
    """``rows`` rows of the stream at the start of ``data`` as 4bpp tiles, and
    the offset just past the last byte it read."""
    rows_for(rows * ROW_BYTES)
    picture, end = decode_pixels(data, rows)
    return to_tiles(picture), end


def rows_in(stream: bytes) -> int:
    """How many rows ``stream`` holds: the whole rows of tiles whose decode
    reads exactly its bytes.

    A row costs at least four bits, so each further row of tiles reads at
    least four more bytes, and at most one count fits.
    """
    for tile_rows in range(1, MAX_ROWS // TILE_ROWS + 1):
        try:
            _, end = decode_pixels(stream, tile_rows * TILE_ROWS)
        except CorruptStream:
            break
        if end == len(stream):
            return tile_rows * TILE_ROWS
        if end > len(stream):
            break
    raise CorruptStream(f"no whole number of tile rows reads all {len(stream)} bytes")


# -- writing ---------------------------------------------------------------

#: Commands an encoded row may be made of, as ``(kind, count, color)``;
#: ``color`` is the fill's, and ``-1`` for the other kinds.
_Command = tuple[int, int, int]

#: The shorter-than-longest fills, extends and jumps the row search tries.
_SHORT = 4


def _count_bits(count: int) -> int:
    return 2 * (count.bit_length() - 1) + 1


class _Row:
    """The search for the cheapest commands drawing ``target`` over ``above``.

    The cursor walks left, and every pixel left of it still holds the row
    above; the one under it may hold another color (an extend or a jump
    writes there). So a state is the cursor and that color, and each command
    moves to a state further left, or to the same cursor with a new color.
    """

    def __init__(self, target: list[int], above: list[int]) -> None:
        self.target = target
        self.above = above
        n = ROW_PIXELS
        #: Where the run of equal pixels holding ``x`` starts, in each row.
        self.above_start = [0] * n
        self.target_start = [0] * n
        #: Where the stretch over which the row above already equals the
        #: target, ending at ``x``, starts; ``x + 1`` where it does not.
        self.same_start = [0] * n
        for x in range(n):
            self.above_start[x] = (
                self.above_start[x - 1] if x and above[x - 1] == above[x] else x
            )
            self.target_start[x] = (
                self.target_start[x - 1] if x and target[x - 1] == target[x] else x
            )
            if target[x] != above[x]:
                self.same_start[x] = x + 1
            else:
                self.same_start[x] = self.same_start[x - 1] if x else 0

    def same(self, low: int, high: int) -> bool:
        """Whether the row above already equals the target over low..high."""
        return high < low or self.same_start[high] <= low

    def walk(self, cursor: int, color: int) -> int:
        """Where walking left past a run of ``color`` from ``cursor`` stops."""
        x = cursor - 1
        if x < 0 or self.above[x] != color:
            return x
        return self.above_start[x] - 1

    def moves(self, cursor: int, under: int, fill_bits) -> list:
        """Every ``(command, to_cursor, to_under, bits)`` from one state, the
        kind's two bits not counted."""
        target = self.target
        found = []
        color = target[cursor]
        longest = cursor - self.target_start[cursor] + 1
        for count in {longest, *range(1, min(_SHORT, longest) + 1)}:
            found.append(((1, count, color), cursor - count, -1, fill_bits(color)))
        done = under == target[cursor]
        stop = self.walk(cursor, under)
        kept = self.above[stop] if stop >= 0 else 0
        if done and self.same(stop + 1, cursor - 1):
            # Skips: the first run is the one under the cursor.
            runs, at = 1, stop
            found.append(((0, 1, -1), at, -1, 0))
            while at >= 0:
                after = self.above_start[at] - 1
                if not self.same(after + 1, at):
                    break
                runs, at = runs + 1, after
                found.append(((0, runs, -1), at, -1, 0))
            # Extends: the run carries on over pixels the target colors alike.
            if stop >= 0 and target[stop] == under:
                most = min(stop - self.target_start[stop] + 1, stop + 1)
                for count in {most, *range(1, min(_SHORT, most) + 1)}:
                    to = stop - count
                    found.append(((2, count, -1), to, kept if to >= 0 else -1, 0))
        # Jumps: back right, onto a pixel that takes the color past the run.
        for to in {cursor, *range(stop + 1, min(stop + _SHORT, cursor) + 1)}:
            if to <= stop or (
                to < cursor and not (done and self.same(to + 1, cursor - 1))
            ):
                continue
            if to == cursor and kept == under:
                continue
            found.append(((3, to - stop, -1), to, kept, 0))
        return found

    def cheapest(self, fill_bits) -> tuple[int, list[_Command]]:
        """The fewest bits drawing the row with every kind of command, and
        those commands."""
        inf = 1 << 30
        # best[cursor][under] = (bits, previous state, command); under -1 means
        # the pixel is the row above's.
        best: list[dict[int, tuple[int, tuple[int, int] | None, _Command | None]]] = [
            {} for _ in range(ROW_PIXELS + 1)
        ]
        best[ROW_PIXELS - 1][-1] = (0, None, None)
        end: tuple[int, tuple[int, int] | None, _Command | None] = (inf, None, None)
        for cursor in range(ROW_PIXELS - 1, -1, -1):
            states = best[cursor]
            for _ in range(2):
                for under, (bits, _, _) in list(states.items()):
                    color = self.above[cursor] if under < 0 else under
                    for command, to, to_under, extra in self.moves(
                        cursor, color, fill_bits
                    ):
                        if to != cursor:
                            continue
                        cost = bits + _count_bits(command[1]) + 2 + extra
                        if cost < states.get(to_under, (inf,))[0]:
                            states[to_under] = (cost, (cursor, under), command)
            for under, (bits, _, _) in list(states.items()):
                color = self.above[cursor] if under < 0 else under
                for command, to, to_under, extra in self.moves(
                    cursor, color, fill_bits
                ):
                    if to == cursor:
                        continue
                    cost = bits + _count_bits(command[1]) + 2 + extra
                    if to < 0:
                        if cost < end[0]:
                            end = (cost, (cursor, under), command)
                    elif cost < best[to].get(to_under, (inf,))[0]:
                        best[to][to_under] = (cost, (cursor, under), command)
        commands = []
        bits, state, command = end
        while command is not None:
            commands.append(command)
            cursor, under = state
            _, state, command = best[cursor][under]
        commands.reverse()
        return bits, commands

    def fills(self, fill_bits) -> tuple[int, list[_Command]]:
        """The row as fills alone, one per run, and their bits."""
        commands = []
        cursor = ROW_PIXELS - 1
        while cursor >= 0:
            start = self.target_start[cursor]
            commands.append((1, cursor - start + 1, self.target[cursor]))
            cursor = start - 1
        bits = sum(_count_bits(c) + fill_bits(v) for _, c, v in commands)
        return bits, commands


class _Writer:
    def __init__(self) -> None:
        self.bits: list[int] = []

    def put(self, value: int, width: int) -> None:
        for i in range(width - 1, -1, -1):
            self.bits.append((value >> i) & 1)

    def count(self, count: int) -> None:
        for i in range(count.bit_length() - 1):
            self.bits += (1, (count >> i) & 1)
        self.bits.append(0)


def _plan(rows: list[_Row], predictors: list[int]) -> list[tuple[bool, list[_Command]]]:
    """Each row's commands, and whether they carry their kinds."""

    def fill_bits(color: int) -> int:
        return 3 if color in predictors else 7

    plan = []
    for row in rows:
        mixed_bits, mixed = row.cheapest(fill_bits)
        fill_only_bits, fills = row.fills(fill_bits)
        plan.append((True, mixed) if mixed_bits < fill_only_bits else (False, fills))
    return plan


def _choose(counts: dict[int, int]) -> list[int]:
    chosen = sorted(counts, key=lambda color: (-counts[color], color))[:_PREDICTORS]
    return (
        chosen + [c for c in range(16) if c not in chosen][: _PREDICTORS - len(chosen)]
    )


def encode(tiles: bytes) -> bytes:
    """4bpp tiles, sixteen to a row of tiles, as an LZ16 stream."""
    picture = from_tiles(tiles)
    above = [0] * ROW_PIXELS
    rows = []
    for target in picture:
        rows.append(_Row(target, above))
        above = target
    # The seven predictors: the commonest colors, then the commonest fills.
    pixels: dict[int, int] = {}
    for target in picture:
        for color in target:
            pixels[color] = pixels.get(color, 0) + 1
    predictors = _choose(pixels)
    plan = _plan(rows, predictors)
    used: dict[int, int] = {}
    for _kinds, commands in plan:
        for kind, _count, color in commands:
            if kind == 1:
                used[color] = used.get(color, 0) + 1
    if (refined := _choose(used)) != predictors:
        predictors, plan = refined, _plan(rows, refined)
    index = {color: i for i, color in enumerate(predictors)}

    writer = _Writer()
    for kinds, commands in plan:
        writer.put(int(kinds), 1)
        for kind, count, color in commands:
            writer.count(count)
            if kinds:
                writer.put(kind, 2)
            if kind == 1:
                if color in index:
                    writer.put(index[color], 3)
                else:
                    writer.put(7, 3)
                    writer.put(color, 4)
    bits = writer.bits
    head = sum(bit << i for i, bit in enumerate(bits[:4]))
    header = sum(p << (4 * i) for i, p in enumerate(predictors)) | head << 28
    out = bytearray(header.to_bytes(4, "little"))
    rest = bits[4:]
    for at in range(0, len(rest), 8):
        out.append(sum(bit << i for i, bit in enumerate(rest[at : at + 8])))
    return bytes(out)
