"""A level's object stream as records and screen exits, parsed and written
back.

``docs/yi/level-canvas.md`` "The stream as records" and
``docs/yi/level-data-engine.md`` are the format; ``docs/editor/objects.md``
and ``docs/editor/exits.md`` the model. What a record draws is not known here:
that is the loader's answer, in :attr:`LevelSnapshot.footprints`.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from shiny_egg.level_snapshot import (
    CELLS_TALL,
    CELLS_WIDE,
    SCREEN_CELLS,
    SCREENS_TALL,
    SCREENS_WIDE,
)
from yi_tools import level_data
from yi_tools.custom_tiles import CustomTilesError, pack_pattern, unpack_pattern
from yi_tools.level_data import HEADER_LENGTH as HEADER_LENGTH
from yi_tools.level_data import pattern_carried, record_length, word_carried

#: The first byte that ends the records.
TERMINATOR = 0xFF
#: The first byte of an extended object's record.
EXTENDED = 0x00
#: A screen exit's record: its screen, then four bytes the loader copies to
#: the screen's row of the live exit table (:class:`ScreenExit`).
EXIT_LENGTH = 5
#: How many screens a level has, each with at most one exit.
SCREENS = SCREENS_WIDE * SCREENS_TALL
#: The screen bit that, on the first exit record, says there are none.
NO_EXITS = 0x80
#: The mini-battles, by their destination byte
#: (:data:`yi_tools.level_data.MINI_BATTLES`):
#: ``CODE_apply_screen_exit_destination`` sends each to game mode ``$2E``
#: with ``(byte - $DE) * 2``, an index of ``DATA_bandit_minigame_init_ptrs``'s
#: twelve rows. In the cartridge every byte from ``$DE`` up is sent so, past
#: the rows too; with Additional level IDs on, those past them are levels.
MINI_BATTLES = level_data.MINI_BATTLES
#: The levels a warp may lead to: every level-data ID a build may have
#: (:data:`yi_tools.level_data.ANY_LEVEL`). Which of them a project's build
#: has is :func:`yi_tools.level_data.built_levels`.
WARP_LEVELS = level_data.ANY_LEVEL

#: The bits of a ``DATA_object_property_table`` byte that say which size bytes
#: a standard object's record carries.
_SIZE_MODE = 3
_HEIGHT_ONLY = 1
_WIDTH_ONLY = 0

#: What a size byte holds, in cells: 1 to :data:`MOST_ONWARD` right or down,
#: -2 to :data:`MOST_BACK` left or up; read unsigned, as a width is under BG1
#: tileset 2 (:attr:`LevelStream.unsigned_widths`), 1 to :data:`MOST_UNSIGNED`.
MOST_ONWARD = 128
MOST_BACK = -129
MOST_UNSIGNED = 256
#: The cell words a record carries: any page's, any tile's.
WORDS = range(0x10000)


class StreamError(ValueError):
    """The bytes are not an object stream."""

    def __init__(self, offset: int, reason: str) -> None:
        super().__init__(f"offset {offset}: {reason}")
        self.offset = offset
        self.reason = reason


class ObjectError(ValueError):
    """An object its record cannot hold, or a place the level does not have."""


@dataclass(frozen=True)
class Pattern:
    """The cell words a tile pattern's record carries: ``width`` by
    ``height`` cells, each 1 to 16, row by row from the top. The cell ``c``
    columns and ``r`` rows from the record's own cell, counted the way the
    object grows, takes :meth:`word` (``docs/yi/custom-tiles.md``)."""

    width: int
    height: int
    words: tuple[int, ...]

    def __post_init__(self) -> None:
        try:
            pack_pattern(self.width, self.height, self.words)
        except CustomTilesError as error:
            raise ObjectError(f"a tile pattern cannot hold that: {error}") from None

    @classmethod
    def unpacked(cls, carried: bytes) -> Pattern:
        """The pattern of ``carried``, what a record holds after its sizes."""
        return cls(*unpack_pattern(carried))

    def packed(self) -> bytes:
        """What the record holds after its sizes: ``dims``, then the words."""
        return pack_pattern(self.width, self.height, self.words)

    def word(self, column: int, row: int) -> int:
        """The word the cell ``column`` across and ``row`` down from the
        record's own cell takes: the pattern repeated from there."""
        return self.words[row % self.height * self.width + column % self.width]

    def __str__(self) -> str:
        return f"{self.width}\N{MULTIPLICATION SIGN}{self.height}"


@dataclass(frozen=True)
class LevelObject:
    """One record of the stream."""

    #: An extended object, whose record is ``00``, position, ID; otherwise a
    #: standard one, whose record is ID, position, sizes.
    extended: bool
    id: int
    #: The cell the record names, 0-255 across and 0-255 down. The level has
    #: 128 rows; a row past them is off the grid.
    x: int
    y: int
    #: The sizes as the loader reads them, each ``None`` where the record has
    #: no such byte (:func:`fits_size`). Which of the two readings a width has
    #: to fit is the stream's to say.
    width: int | None = None
    height: int | None = None
    #: The cell word the record carries after its sizes, ``None`` for a
    #: record that carries none: whether one does is the cartridge's to say
    #: (:func:`~yi_tools.level_data.word_carried`), so the stream and the
    #: document hold it to the property table (:func:`carries_word`).
    word: int | None = None
    #: The tile pattern the record carries after its sizes, ``None`` for a
    #: record that carries none: as for :attr:`word`, the property table
    #: says which do (:func:`~yi_tools.level_data.pattern_carried`,
    #: :func:`check_carried`).
    pattern: Pattern | None = None

    def __post_init__(self) -> None:
        if not 0 <= self.x < CELLS_WIDE or not 0 <= self.y < 256:
            raise ObjectError(f"{self}: the record cannot hold that position")
        if self.word is not None and self.word not in WORDS:
            raise ObjectError(f"{self}: a cell word of {self.word} is not a word")
        if self.word is not None and self.pattern is not None:
            raise ObjectError(f"{self}: a record carries a cell word or a pattern")
        if self.extended:
            if not 0 <= self.id <= 0xFF:
                raise ObjectError(f"{self}: there is no such extended object")
            if self.width is not None or self.height is not None:
                raise ObjectError(f"{self}: an extended object has no size")
            if self.word is not None:
                raise ObjectError(f"{self}: an extended object carries no cell word")
            if self.pattern is not None:
                raise ObjectError(f"{self}: an extended object carries no pattern")
            return
        if not EXTENDED < self.id < TERMINATOR:
            raise ObjectError(f"{self}: there is no such standard object")
        if self.width is None and self.height is None:
            raise ObjectError(
                f"{self}: a standard object has a width, a height or both"
            )
        if self.width is not None and not (
            fits_size(self.width) or fits_size(self.width, unsigned=True)
        ):
            raise ObjectError(
                f"{self}: a width of {self.width} does not fit the record, which"
                f" holds {_held(False)}; under BG1 tileset 2, {_held(True)}"
            )
        if self.height is not None and not fits_size(self.height):
            raise ObjectError(
                f"{self}: a height of {self.height} does not fit the record,"
                f" which holds {_held(False)}"
            )

    def __str__(self) -> str:
        kind = "extended" if self.extended else "standard"
        return f"{kind} object ${self.id:02X} at ({self.x}, {self.y})"

    def moved(self, x: int, y: int) -> LevelObject:
        """The same object at another cell of the level."""
        if not (0 <= x < CELLS_WIDE and 0 <= y < CELLS_TALL):
            raise ObjectError(
                f"{self}: ({x}, {y}) is off the level's"
                f" {CELLS_WIDE} x {CELLS_TALL} cells"
            )
        return replace(self, x=x, y=y)

    def resized(
        self, *, width: int | None = None, height: int | None = None
    ) -> LevelObject:
        """The same object with the sizes given; one left out is kept."""
        for name, size in (("width", width), ("height", height)):
            if size is not None and getattr(self, name) is None:
                raise ObjectError(f"{self}: its record has no {name}")
        return replace(
            self,
            width=self.width if width is None else width,
            height=self.height if height is None else height,
        )

    def retiled(self, word: int) -> LevelObject:
        """The same object placing cell word ``word``; refused for a record
        that carries no word."""
        if self.word is None:
            raise ObjectError(f"{self}: its record carries no cell word")
        return replace(self, word=word)

    def record(self, unsigned_widths: bool = False) -> bytes:
        """The record's bytes, its width written for a stream of
        ``unsigned_widths`` (:attr:`LevelStream.unsigned_widths`)."""
        position = (
            self.y // SCREEN_CELLS << 4 | self.x // SCREEN_CELLS,
            self.y % SCREEN_CELLS << 4 | self.x % SCREEN_CELLS,
        )
        if self.extended:
            return bytes((EXTENDED, *position, self.id))
        sizes = []
        if self.width is not None:
            sizes.append(self.width - 1 if unsigned_widths else _size_byte(self.width))
        if self.height is not None:
            sizes.append(_size_byte(self.height))
        word = () if self.word is None else tuple(self.word.to_bytes(2, "little"))
        pattern = b"" if self.pattern is None else self.pattern.packed()
        return bytes((self.id, *position, *sizes, *word)) + pattern


def carries_word(properties: bytes, item: LevelObject) -> bool:
    """Whether ``item``'s record carries a cell word under ``properties``,
    ``DATA_object_property_table``: never an extended object's."""
    return not item.extended and word_carried(properties, item.id)


def carries_pattern(properties: bytes, item: LevelObject) -> bool:
    """Whether ``item``'s record carries a tile pattern under ``properties``,
    ``DATA_object_property_table``: never an extended object's."""
    return not item.extended and pattern_carried(properties, item.id)


def check_carried(properties: bytes, item: LevelObject) -> None:
    """Refuse ``item`` where it holds a word or a pattern its record does not
    carry under ``properties``, or holds none where the record carries
    one."""
    for name, held, carried in (
        ("cell word", item.word, carries_word(properties, item)),
        ("tile pattern", item.pattern, carries_pattern(properties, item)),
    ):
        if carried and held is None:
            raise ObjectError(f"{item}: its record carries a {name}, and none is given")
        if not carried and held is not None:
            raise ObjectError(f"{item}: its record carries no {name}")


class ExitError(ValueError):
    """A screen exit its record cannot hold, or a place the level has no room
    for it."""


@dataclass(frozen=True)
class ScreenExit:
    """One screen exit's record: the screen it is on, then the four bytes
    the loader copies to that screen's row of the live exit table
    (``docs/yi/level-data-engine.md``). A warp's are its destination level,
    the cell it lands on and the arrival state; a mini-battle's, from
    :data:`MINI_BATTLES` up, its ID, the cell it returns to and the level."""

    screen: int
    b1: int
    b2: int
    b3: int
    b4: int

    def __post_init__(self) -> None:
        if not 0 <= self.screen < SCREENS:
            raise ExitError(f"{self}: a level has screens $00-${SCREENS - 1:02X}")
        if not all(0 <= byte <= 0xFF for byte in (self.b1, self.b2, self.b3, self.b4)):
            raise ExitError(f"{self}: each of its fields is a byte")

    @classmethod
    def warp(
        cls, screen: int, level: int, x: int, y: int, arrival: int = 0
    ) -> ScreenExit:
        """A warp on ``screen`` to ``level``, landing at cell ``x``, ``y``."""
        if level not in WARP_LEVELS:
            raise ExitError(f"a warp leads to a level, not ${level:02X}")
        return cls(screen, level, x, y, arrival)

    @classmethod
    def battle(cls, screen: int, battle: int, level: int, x: int, y: int) -> ScreenExit:
        """A mini-battle on ``screen`` that returns to ``level`` at cell
        ``x``, ``y``."""
        if battle not in MINI_BATTLES:
            raise ExitError(
                f"the mini-battles are ${MINI_BATTLES[0]:02X}-${MINI_BATTLES[-1]:02X},"
                f" not ${battle:02X}"
            )
        return cls(screen, battle, x, y, level)

    def __str__(self) -> str:
        return f"screen exit on screen ${self.screen:02X}"

    @property
    def is_battle(self) -> bool:
        """Whether its destination byte is a mini-battle's."""
        return self.b1 in MINI_BATTLES

    # -- a warp ---------------------------------------------------------------

    @property
    def destination(self) -> int:
        """The level a warp leads to."""
        return self.b1

    @property
    def landing(self) -> tuple[int, int]:
        """The cell a warp lands the player on: the top of the two he arrives
        in."""
        return self.b2, self.b3

    @property
    def arrival(self) -> int:
        """The player's state on arriving through a warp."""
        return self.b4

    # -- a mini-battle --------------------------------------------------------

    @property
    def battle_id(self) -> int:
        return self.b1

    @property
    def return_level(self) -> int:
        """The level a mini-battle returns the player to."""
        return self.b4

    @property
    def return_cell(self) -> tuple[int, int]:
        """The cell a mini-battle returns the player to."""
        return self.b2, self.b3

    # -- changing -------------------------------------------------------------

    def on(self, screen: int) -> ScreenExit:
        """The same exit on ``screen``."""
        return replace(self, screen=screen)

    def with_destination(self, level: int) -> ScreenExit:
        """A warp to ``level``; never a mini-battle's byte, which would make
        the exit one."""
        self._warp_only("destination")
        if level not in WARP_LEVELS:
            raise ExitError(f"{self}: a warp leads to a level, not ${level:02X}")
        return replace(self, b1=level)

    def with_battle(self, battle: int) -> ScreenExit:
        """A mini-battle's other ID."""
        if not self.is_battle:
            raise ExitError(f"{self}: a warp has no mini-battle")
        return ScreenExit.battle(self.screen, battle, self.b4, self.b2, self.b3)

    def with_cell(self, x: int, y: int) -> ScreenExit:
        """Another landing cell for a warp, return cell for a mini-battle."""
        return replace(self, b2=x, b3=y)

    def with_arrival(self, arrival: int) -> ScreenExit:
        self._warp_only("arrival state")
        return replace(self, b4=arrival)

    def with_return_level(self, level: int) -> ScreenExit:
        if not self.is_battle:
            raise ExitError(f"{self}: a warp has no return level")
        return replace(self, b4=level)

    def converted(self) -> ScreenExit:
        """A warp as the first mini-battle returning to its destination and
        landing cell; a mini-battle as a warp to its return level and cell,
        arriving in state 0."""
        if self.is_battle:
            return ScreenExit.warp(self.screen, self.b4, self.b2, self.b3, 0)
        return ScreenExit.battle(
            self.screen, MINI_BATTLES.start, self.b1, self.b2, self.b3
        )

    def _warp_only(self, field: str) -> None:
        if self.is_battle:
            raise ExitError(f"{self}: a mini-battle has no {field}")

    def record(self) -> bytes:
        return bytes((self.screen, self.b1, self.b2, self.b3, self.b4))


@dataclass(frozen=True)
class LevelStream:
    #: The ten bytes of the level's header, not read here.
    header: bytes
    #: The records in stream order, which is the order of
    #: :attr:`LevelSnapshot.footprints`.
    objects: tuple[LevelObject, ...]
    #: The screen exits in file order.
    exits: tuple[ScreenExit, ...] = ()
    #: Everything from the exits' terminator on, kept as bytes
    #: (:func:`exits_part`): ``$FF`` alone in every shipped level.
    rest: bytes = bytes((TERMINATOR,))
    #: The header names BG1 tileset 2, under which the loader reads a width
    #: byte as 1 to 256 cells rightwards and never as a leftward one.
    unsigned_widths: bool = False

    def __post_init__(self) -> None:
        for item in self.objects:
            if item.width is not None and not fits_size(
                item.width, self.unsigned_widths
            ):
                where = "under" if self.unsigned_widths else "outside"
                raise ObjectError(
                    f"{item}: a width of {item.width} cannot be written {where}"
                    f" BG1 tileset 2, where a width is"
                    f" {_held(self.unsigned_widths)}"
                )


def read_exits(tail: bytes) -> tuple[tuple[ScreenExit, ...], bytes]:
    """The screen exits at the start of ``tail``, what follows the object
    records' terminator, in file order, and the rest from their terminator
    on.

    As the loader reads them (``CODE_108BAF``): no exit when the first byte
    has bit 7 set, that byte then being the rest's first; else records up to
    one that starts with ``$FF``, a later screen byte masked to 7 bits. A
    stream that ends at the object records' terminator, whose loader would
    read the next file's byte, is refused, as are two exits on one screen. A
    :class:`StreamError`'s offset counts from the start of ``tail``."""
    if not tail:
        raise StreamError(0, "the stream ends before its screen exits")
    if tail[0] & NO_EXITS:
        return (), tail
    found: list[ScreenExit] = []
    at = 0
    while True:
        if at == len(tail):
            raise StreamError(at, "the screen exits end without their $FF")
        if at and tail[at] == TERMINATOR:
            return tuple(found), tail[at:]
        record = tail[at : at + EXIT_LENGTH]
        if len(record) < EXIT_LENGTH:
            raise StreamError(at, "the stream ends inside a screen exit")
        screen = record[0] & ~NO_EXITS
        if any(other.screen == screen for other in found):
            raise StreamError(at, f"a second screen exit on screen ${screen:02X}")
        found.append(ScreenExit(screen, *record[1:]))
        at += EXIT_LENGTH


def exits_part(exits: tuple[ScreenExit, ...], rest: bytes) -> bytes:
    """What follows the object records' terminator: :func:`read_exits`'
    inverse.

    The rest's first byte is the exits' terminator, or, with none, the byte
    whose bit 7 says so; every level that ships has ``$FF`` there, which is
    both. Where that byte cannot serve the exits it is written as ``$FF``:
    a level that gains its first exit ends its records with one, and one that
    loses its last is left with a byte that says it has none."""
    if exits and rest[:1] != bytes((TERMINATOR,)):
        rest = bytes((TERMINATOR,)) + rest[1:]
    return b"".join(item.record() for item in exits) + rest


def exit_records(tail: bytes) -> tuple[bytes, ...]:
    """The records of :func:`read_exits`' exits, 5 bytes each, a screen byte
    masked."""
    return tuple(item.record() for item in read_exits(tail)[0])


def exit_destinations(exits: tuple[ScreenExit, ...]) -> tuple[int, ...]:
    """Where each of ``exits`` leads: a level-data ID, or a mini-battle's
    from ``$DE``."""
    return tuple(item.b1 for item in exits)


def size_range(unsigned: bool = False) -> tuple[int, int]:
    """The smallest and largest size a size byte holds, read ``unsigned``
    or not; read signed, -1 and 0 between them are not sizes."""
    return (1, MOST_UNSIGNED) if unsigned else (MOST_BACK, MOST_ONWARD)


def fits_size(size: int, unsigned: bool = False) -> bool:
    """Whether a size byte read ``unsigned`` or not can hold ``size``."""
    lowest, highest = size_range(unsigned)
    return lowest <= size <= highest and not -2 < size < 1


def _held(unsigned: bool) -> str:
    """What a size byte read ``unsigned`` or not holds, in words."""
    if unsigned:
        return f"1 to {MOST_UNSIGNED}"
    return f"1 to {MOST_ONWARD} or -2 to {MOST_BACK}"


def sizes_carried(properties: bytes, id: int) -> tuple[bool, bool]:
    """Whether standard object ``id``'s record has a width byte, and a height
    byte."""
    mode = properties[id] & _SIZE_MODE
    return mode != _HEIGHT_ONLY, mode != _WIDTH_ONLY


def parse(
    stream: bytes, properties: bytes, unsigned_widths: bool = False
) -> LevelStream:
    """Read ``stream``; ``properties`` is ``DATA_object_property_table``, and
    ``unsigned_widths`` whether its header names BG1 tileset 2
    (:func:`shiny_egg.header.unsigned_widths`)."""
    if len(stream) < HEADER_LENGTH:
        raise StreamError(len(stream), "the stream ends inside its ten-byte header")
    objects = []
    at = HEADER_LENGTH
    while True:
        if at == len(stream):
            raise StreamError(
                at, "the stream ends without the $FF that closes its records"
            )
        first = stream[at]
        if first == TERMINATOR:
            break
        if first == EXTENDED:
            has_width = has_height = False
        else:
            has_width, has_height = sizes_carried(properties, first)
        try:
            length = record_length(stream, at, properties)
        except ValueError:
            raise StreamError(
                at, f"the stream ends inside object ${first:02X}'s pattern size"
            ) from None
        record = stream[at : at + length]
        if len(record) < length:
            raise StreamError(
                at,
                f"the stream ends inside a record: object ${first:02X} takes"
                f" {length} bytes and {len(record)} are left",
            )
        x = (record[1] & 0x0F) * SCREEN_CELLS | record[2] & 0x0F
        y = (record[1] >> 4) * SCREEN_CELLS | record[2] >> 4
        if first == EXTENDED:
            objects.append(LevelObject(True, record[3], x, y))
        else:
            sizes = iter(record[3:])
            width = height = None
            if has_width:
                byte = next(sizes)
                width = byte + 1 if unsigned_widths else _size(byte)
            if has_height:
                height = _size(next(sizes))
            word = pattern = None
            if word_carried(properties, first):
                word = int.from_bytes(record[-2:], "little")
            if pattern_carried(properties, first):
                pattern = Pattern.unpacked(bytes(record[3 + has_width + has_height :]))
            objects.append(
                LevelObject(False, first, x, y, width, height, word, pattern)
            )
        at += length
    try:
        exits, rest = read_exits(bytes(stream[at + 1 :]))
    except StreamError as error:
        raise StreamError(at + 1 + error.offset, error.reason) from None
    return LevelStream(
        bytes(stream[:HEADER_LENGTH]), tuple(objects), exits, rest, unsigned_widths
    )


def serialize(level: LevelStream) -> bytes:
    """The stream's bytes: :func:`parse`'s inverse."""
    return b"".join(
        (
            level.header,
            *(item.record(level.unsigned_widths) for item in level.objects),
            bytes((TERMINATOR,)),
            exits_part(level.exits, level.rest),
        )
    )


def _size(byte: int) -> int:
    """A size byte as the loader reads it: one more than the byte, or one
    less than it as a negative number when bit 7 is set."""
    return byte + 1 if byte < 0x80 else byte - 0x101


def _size_byte(size: int) -> int:
    return size - 1 if size > 0 else size + 0x101
