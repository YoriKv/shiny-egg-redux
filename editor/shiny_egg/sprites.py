"""A level's sprite stream as records, parsed and written back.

Three bytes a record, ``iiiiiiii YYYYYYYI XXXXXXXX``: the ID's low eight bits,
then the row in bits 7-1 and the ID's ninth bit in bit 0, then the column;
``$FF $FF`` ends the list. ``CODE_pixel_to_tile_coord`` reads it so: the
first two bytes as a word, ``$FFFF`` the end, ``& $01FF`` the ID, the high
byte shifted right once the row. ``docs/editor/sprites.md`` is the model.

Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from shiny_egg.level_snapshot import CELLS_TALL, CELLS_WIDE
from yi_tools.level_data import (
    SPRITE_RECORD_LENGTH,
    SPRITE_TERMINATOR,
    decode_sprite_record,
    encode_sprite_record,
)

#: The largest ID the record holds: nine bits.
MOST_ID = 0x1FF
#: The record a sprite ``$1FF`` on the last row would be: the terminator.
_ENDING = (MOST_ID, CELLS_TALL - 1)


class StreamError(ValueError):
    """The bytes are not a sprite stream."""

    def __init__(self, offset: int, reason: str) -> None:
        super().__init__(f"offset {offset}: {reason}")
        self.offset = offset
        self.reason = reason


class SpriteError(ValueError):
    """A sprite its record cannot hold."""


@dataclass(frozen=True)
class LevelSprite:
    """One record of the sprite stream: a sprite ID and the cell it is
    spawned on. It has no size."""

    id: int
    #: 0-255 across, 0-127 down: the record holds seven bits of row.
    x: int
    y: int

    def __post_init__(self) -> None:
        if not 0 <= self.id <= MOST_ID:
            raise SpriteError(f"{self}: the record holds an ID of $000 to $1FF")
        if not (0 <= self.x < CELLS_WIDE and 0 <= self.y < CELLS_TALL):
            raise SpriteError(
                f"{self}: the record holds a cell of the level's"
                f" {CELLS_WIDE} x {CELLS_TALL}"
            )
        if (self.id, self.y) == _ENDING:
            raise SpriteError(f"{self}: its record would be the stream's terminator")

    def __str__(self) -> str:
        return f"sprite ${self.id:03X} at ({self.x}, {self.y})"

    def moved(self, x: int, y: int) -> LevelSprite:
        """The same sprite on another cell of the level."""
        return replace(self, x=x, y=y)

    def record(self) -> bytes:
        return encode_sprite_record(self.id, self.x, self.y)


@dataclass(frozen=True)
class SpriteStream:
    #: The records in stream order: a record's index is what the game
    #: remembers it by (``!EXRAM_YI_Level_StageSpriteSpawnFlags``).
    sprites: tuple[LevelSprite, ...]
    #: Whatever follows the terminator. Not read here; no shipped file has any.
    tail: bytes = b""


def parse(stream: bytes) -> SpriteStream:
    """Read ``stream``, a level's sprite file."""
    sprites = []
    at = 0
    while True:
        if stream[at : at + 2] == SPRITE_TERMINATOR:
            return SpriteStream(tuple(sprites), bytes(stream[at + 2 :]))
        record = stream[at : at + SPRITE_RECORD_LENGTH]
        if len(record) < SPRITE_RECORD_LENGTH:
            raise StreamError(
                at,
                "the stream ends without the $FF $FF that closes its records"
                if len(record) < 2
                else "the stream ends inside a record",
            )
        sprites.append(LevelSprite(*decode_sprite_record(record)))
        at += SPRITE_RECORD_LENGTH


def serialize(stream: SpriteStream) -> bytes:
    """The stream's bytes: :func:`parse`'s inverse."""
    return b"".join(
        (
            *(sprite.record() for sprite in stream.sprites),
            SPRITE_TERMINATOR,
            stream.tail,
        )
    )
