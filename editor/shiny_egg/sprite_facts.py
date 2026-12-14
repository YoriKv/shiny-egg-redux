"""What a sprite record does that its bytes do not say, worked out from the
level it is in: the Properties page's computed rows.

- **A Message Box** (``$0AD``) shows message ``slot × 4 + index``, ``slot``
  the world-map slot of the stage the level is played in and ``index`` its
  variant (:mod:`shiny_egg.sprite_variants`); a room of several stages shows
  each stage's (``docs/yi/sprites/pipes-signs.md`` §5.3).
- **A Chomp Rock** (``$09E``) is drawn in OBJ palette 4, and its stage
  keeps count of it, in 1-1 and 4-5 alone
  (``YI_NorSpr09E_ChompRock_Init``, ``docs/yi/sprites/misc.md`` §14.11).

The text is read through :mod:`shiny_egg.strings`' model, as the Strings
window reads it. ``docs/editor/sprites.md`` has the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from shiny_egg import strings
from shiny_egg.sprite_variants import variant
from shiny_egg.sprites import LevelSprite
from shiny_egg.stages import FONT_TABLE, StageMap
from shiny_egg.strings_font import Codec
from shiny_egg.strings_slots import FIXED_SLOTS, HINTS_PER_SLOT
from shiny_egg.strings_table import read_codec
from yi_tools import asm_text

MESSAGE_BOX = 0x0AD
CHOMP_ROCK = 0x09E
#: The message 1-1's second hint block shows instead with the egg throw set
#: to press and hold (``CODE_05DC05``).
HOLD_SLOT = 0x11C
HOLD_REPLACES = 0x01
#: The world-map slots whose Chomp Rocks ``YI_NorSpr09E_ChompRock_Init``
#: treats apart: 1-1, by its room's item memory, and 4-5.
FIRST_STAGE = 0x00
CHOMP_ROCK_ZONE = 0x28
#: The header's Item Memory value that draws 1-1's rocks in palette 4.
CHOMP_ITEM_MEMORY = 1


@dataclass(frozen=True)
class Hint:
    """The message one stage's playing of a Message Box shows."""

    #: The stage, as a person names it: ``1-1``.
    stage: str
    #: The message slot, ``DATA_message_box_text_ptrs``' index.
    slot: int


def hints(sprite: LevelSprite, level: int, stages: StageMap) -> tuple[Hint, ...]:
    """The message Message Box ``sprite`` in ``level`` shows in each stage
    the level is a room of; none for a level in no stage."""
    index = variant(sprite).index
    return tuple(
        Hint(stage.label, stage.slot * HINTS_PER_SLOT + index)
        for stage in stages.stages_of(level)
    )


@dataclass(frozen=True)
class Messages:
    """Bank ``$51``'s messages as the workspace has them, and the
    character table in use they are spelled with."""

    text: strings.Text
    codec: Codec

    @classmethod
    def read(cls, read: Callable[[Path], bytes]) -> Messages:
        table = asm_text.font(read(FONT_TABLE).decode("utf-8"))
        text = strings.read_text(read(strings.DOCUMENT).decode("utf-8"), table)
        return cls(text, read_codec(read))

    def shown(self, slot: int) -> str:
        """Slot ``slot``'s message as a sentence: its number, its title and
        its lines' text."""
        message = self.text.shows(slot)
        if message is None:
            return f"${slot:03X}: no message"
        lines = strings.plain_lines(message.items, self.codec)
        lines = [line for line in lines if line]
        return f"${slot:03X} {message.title}\n" + "\n".join(lines)


def hint_words(hints_shown: tuple[Hint, ...], messages: Messages) -> str:
    """The Message row's paragraph: each stage's message and its text."""
    if not hints_shown:
        return (
            "This level is in no stage: a Message Box shows the message of the"
            " stage it is played in."
        )
    parts = []
    for hint in hints_shown:
        part = f"In {hint.stage}: {messages.shown(hint.slot)}"
        if hint.slot == HOLD_REPLACES:
            part += f"\n(with the egg throw set to hold: ${HOLD_SLOT:03X}, "
            part += f"{FIXED_SLOTS[HOLD_SLOT]})"
        parts.append(part)
    return "\n\n".join(parts)


def chomp_rock(level: int, stages: StageMap, item_memory: int) -> str:
    """What a Chomp Rock in ``level`` does apart from any other, by the
    stages it is played in, the header's Item Memory ``item_memory``; ``""``
    where it is a plain one."""
    lines = []
    for stage in stages.stages_of(level):
        if stage.slot == FIRST_STAGE:
            if item_memory == CHOMP_ITEM_MEMORY:
                lines.append(
                    f"In {stage.label}: drawn in OBJ palette 4, as this room's"
                    f" Item Memory is {CHOMP_ITEM_MEMORY}."
                )
            else:
                lines.append(
                    f"In {stage.label}: its own palette; an Item Memory of"
                    f" {CHOMP_ITEM_MEMORY} would draw it in OBJ palette 4."
                )
        elif stage.slot == CHOMP_ROCK_ZONE:
            lines.append(
                f"In {stage.label}: the first Chomp Rock the stage"
                " spawns is drawn in OBJ palette 4, and every later one is"
                " removed as it spawns."
            )
    return "\n".join(lines)
