"""Which six graphics files a level's sprite slots hold, and which sprite
palette is in effect, at each of its cells, from its Sprite Graphics Changers.

A changer swaps files in the slots, and the palette, when the camera reaches
it, and each lasts until the next one that names the slot or a palette
(``docs/yi/sprite-graphics-changer.md``). The canvas sweeps the camera as it
does for Layer 1 (:mod:`shiny_egg.changer_regions`), each slot and the palette
apart, from the level's own: its header's, its graphics setting's files over
them (:func:`shiny_egg.list_filters.spriteset`). ``docs/editor/sprites.md`` has
the rule and what reads it.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from operator import itemgetter

from shiny_egg.asset_loading import SPRITE_SLOTS
from shiny_egg.changer_regions import Bands, sprite_rows
from shiny_egg.custom_sprites import is_on
from shiny_egg.edit import Level
from shiny_egg.header import SPRITE_PALETTE
from shiny_egg.level_settings import Graphics, shown_graphics
from shiny_egg.list_filters import spriteset
from shiny_egg.sprite_art import NO_CHANGES, InEffect
from shiny_egg.sprites import LevelSprite
from shiny_egg.workspace import Reads
from yi_tools.level_data import FIRST_SPECIAL_SPRITE
from yi_tools.sprite_graphics_changer import (
    FIRST,
    KEEP,
    NEW_ROW,
    NO_ROWS,
    OWN,
    SLOT_LENGTH,
    SLOTS,
    ChangerError,
    Rows,
    files,
    is_changer,
    palette,
)

#: The first slot's characters in VRAM, in bytes, the others' after them.
SLOTS_AT = 0xA000


def read_rows(reads: Reads) -> Rows:
    """The changers' table as Save would leave it, with the feature on.
    :class:`~yi_tools.sprite_graphics_changer.ChangerError` for a table
    file that cannot be read, by line."""
    return sprite_rows(reads)


def shown_rows(reads: Reads) -> Rows:
    """:func:`read_rows` for a reader beside the canvas: :data:`NO_ROWS` with
    the feature off, and for a table that cannot be read, whose reason the
    level pane says in the status bar: the level is shown with no changer in
    effect. The IDs that are changers go by
    :func:`shiny_egg.sprite_graphics_changers.rows_held`, which keeps
    ``$1F5`` one."""
    if not is_on(reads.project):
        return NO_ROWS
    try:
        return read_rows(reads)
    except ChangerError:
        return NO_ROWS


@dataclass(frozen=True)
class Changer:
    #: Its table row: a word a slot, then the sprite palette's.
    row: tuple[int, ...]
    x: int
    y: int

    @property
    def loads_file(self) -> bool:
        """Whether it changes a slot, not the palette alone."""
        return any(word != KEEP for word in files(self.row))


def changers(rows: Rows, sprites: Iterable[LevelSprite]) -> tuple[Changer, ...]:
    """The changers among a level's sprite records that change a file or the
    palette, in stream order. ``$1F5`` is no changer while a row that changes
    nothing leaves its ID to a sprite patch
    (:func:`~yi_tools.sprite_graphics_changer.in_force`)."""
    return tuple(
        Changer(rows[sprite.id - FIRST], sprite.x, sprite.y)
        for sprite in sprites
        if is_changer(rows, sprite.id) and rows[sprite.id - FIRST] != NEW_ROW
    )


def loaded(own: bytes, found: Iterable[Changer]) -> bytes:
    """Every file the level has in a sprite slot somewhere: its ``own`` six,
    then those its changers ``found`` name."""
    named = {
        word
        for changer in found
        for word in files(changer.row)
        if word not in (KEEP, OWN)
    }
    return own + bytes(sorted(named - set(own)))


class SpriteRegions(Bands[InEffect]):
    """What is in effect at each cell of a level whose own is ``own``,
    entered at ``entrance``: a changer that keeps a slot or the palette is not
    among those of it, and one that loads the level's own puts it back."""

    def __init__(
        self, found: Iterable[Changer], own: InEffect, entrance: tuple[int, int]
    ) -> None:
        found = tuple(found)
        self.own = own
        super().__init__(((changer.x, changer.y) for changer in found), entrance)

        def sweep(word_of: Callable[[tuple[int, ...]], int], held: int) -> list[int]:
            placed = []
            for changer in found:
                word = word_of(changer.row)
                if word != KEEP:
                    placed.append(
                        ((changer.x, changer.y), held if word == OWN else word)
                    )
            return self._swept(placed, held)

        slots = [sweep(itemgetter(slot), own.files[slot]) for slot in range(SLOTS)]
        self.bands = tuple(
            InEffect(bytes(six), one)
            for *six, one in zip(*slots, sweep(palette, own.palette), strict=True)
        )

    def changed(self, sprites: Sequence[LevelSprite]) -> dict[int, InEffect]:
        """What is in effect at each of ``sprites`` where it is not the
        level's own, by index. A special sprite draws nothing, and is left
        out."""
        return {
            index: held
            for index, sprite in enumerate(sprites)
            if sprite.id < FIRST_SPECIAL_SPRITE
            and (held := self.at(sprite.x, sprite.y)) != self.own
        }


def past_changers(
    rows: Rows, reads: Reads | None, document: Level, entrance: tuple[int, int]
) -> Mapping[int, InEffect]:
    """What is in effect at each sprite record of ``document`` where a
    changer of ``rows`` makes it other than the level's own, by the
    record's uid; the level is entered at ``entrance``, and ``reads`` has its
    graphics setting."""
    sprites = [placed.sprite for placed in document.sprites]
    found = changers(rows, sprites)
    if not found:
        return NO_CHANGES
    own = InEffect(
        spriteset(document, shown_graphics(reads, document.level)),
        document.field(SPRITE_PALETTE),
    )
    changed = SpriteRegions(found, own, entrance).changed(sprites)
    return {document.sprites[index].uid: held for index, held in changed.items()}


def unchanged(addresses: Iterable[int], own: bytes, files: bytes) -> set[int]:
    """The VRAM bytes ``addresses`` but for those in a sprite slot where
    ``files`` has another file than the level's ``own``."""
    held = set()
    for address in addresses:
        slot = (address - SLOTS_AT) // SLOT_LENGTH
        if not 0 <= slot < SLOTS or own[slot] == files[slot]:
            held.add(address)
    return held


def as_setting(graphics: Graphics | None, files: bytes) -> Graphics:
    """The graphics setting under which a load of the level puts ``files`` in
    its sprite slots, ``graphics`` its own: what a record past a changer is
    traced to its files with."""
    start = SPRITE_SLOTS.start
    return (*((None,) * start if graphics is None else graphics[:start]), *files)
