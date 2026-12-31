"""The two kinds of changer by command sprite ID: which kind's model an ID has
(:func:`changers_of`), and both tables as Project > Sprites reads them, with
the row each ID has beside the project's sprite patches
(:class:`ChangerTables`). Above the kinds' models, which know nothing of each
other. Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from types import ModuleType
from typing import TYPE_CHECKING

from shiny_egg import custom_sprites, layer1_changers, sprite_graphics_changers
from yi_tools import layer1_changer, sprite_graphics_changer
from yi_tools.changer_tables import ChangerError, patched_ids
from yi_tools.sprite_graphics_changer import Row

if TYPE_CHECKING:
    from shiny_egg.patches import ProjectPatch
    from shiny_egg.workspace import Reads

#: Each kind's model: the Sprite Graphics Changers' and the Graphic/Palette
#: Changers'.
MODELS = (sprite_graphics_changers, layer1_changers)


def changers_of(id: int) -> ModuleType | None:
    """The model of the changers command sprite ``id`` is or may be one of;
    ``None`` for any other ID."""
    return next((model for model in MODELS if id in model.IDS), None)


def unpatched(reads: Reads) -> frozenset[int]:
    """The command sprites whose row, of either kind, keeps a sprite patch from
    them."""
    return frozenset().union(*(model.unpatched(reads) for model in MODELS))


@dataclass(frozen=True)
class ChangerTables:
    """Both kinds' tables at one reading, and why one cannot be read."""

    #: The Sprite Graphics Changers' rows; ``None`` with the feature off, and
    #: for a table that cannot be read.
    sprite: sprite_graphics_changer.Rows | None = None
    sprite_error: str = ""
    #: The Graphic/Palette Changers' rows, the original game's with the feature
    #: off; ``None`` for a table that cannot be read.
    layer1: layer1_changer.Rows | None = None
    layer1_error: str = ""

    @classmethod
    def read(cls, reads: Reads) -> ChangerTables:
        if not custom_sprites.is_on(reads.project):
            return cls(layer1=layer1_changers.STOCK)
        sprite, sprite_error = _read(sprite_graphics_changers, reads)
        layer1, layer1_error = _read(layer1_changers, reads)
        return cls(sprite, sprite_error, layer1, layer1_error)

    def row_of(self, id: int, listed: Iterable[ProjectPatch]) -> Row:
        """``id``'s row as a changer beside the project's patches ``listed``;
        ``None`` for none, as an enabled sprite patch makes ``$1F5`` where its
        row changes nothing. A Graphic/Palette Changer's is its table's,
        whatever has its ID."""
        if id in layer1_changers.IDS:
            rows = self.layer1
            return None if rows is None else layer1_changers.row_of(rows, id)
        if self.sprite is None:
            return None
        patched = patched_ids(patch for patch in listed if patch.enabled)
        rows = sprite_graphics_changer.in_force(self.sprite, patched)
        return sprite_graphics_changers.row_of(rows, id)

    def free(self, listed: Iterable[ProjectPatch]) -> int | None:
        """The ID the next clone takes, one with no sprite patch among
        ``listed``, enabled or not; ``None`` for none free."""
        return sprite_graphics_changers.free(self.sprite, patched_ids(listed))

    def error_of(self, id: int) -> str:
        """Why the table with ``id``'s row cannot be read; ``""`` for nothing."""
        if id in layer1_changers.IDS:
            return self.layer1_error
        return self.sprite_error if id in sprite_graphics_changers.IDS else ""

    @property
    def edited_sprite(self) -> tuple[int, ...]:
        """The Sprite Graphics Changers whose row is not the source's."""
        return (
            () if self.sprite is None else sprite_graphics_changers.edited(self.sprite)
        )

    @property
    def edited_layer1(self) -> tuple[int, ...]:
        """The Graphic/Palette Changers whose row is not the original game's."""
        return () if self.layer1 is None else layer1_changers.edited(self.layer1)


def _read(model: ModuleType, reads: Reads) -> tuple[tuple[Row, ...] | None, str]:
    try:
        return model.read(reads), ""
    except ChangerError as error:
        return None, str(error)
