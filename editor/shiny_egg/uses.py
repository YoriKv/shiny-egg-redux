"""Where each object and sprite is used across a project's levels.

A :class:`Target` is a standard or an extended object, or a sprite, by ID; a
:class:`Use` is one record of it: its level, its index in its stream and its
cell. :class:`UseIndex` finds every use of a target in the levels
:func:`~shiny_egg.levels.level_ids` lists, each read as Save would leave it,
so an edit is found as soon as it is staged. A blank level has none.

Reading every level file is what costs, so the files are read through the
workspace's :class:`~shiny_egg.project_levels.ProjectLevels`, the one the
warp index reads through too, and the index parses a
level's stream again only when its bytes change; until the project is
built, objects cannot be found.
``docs/editor/search.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from shiny_egg import catalog, edit, sprite_catalog
from shiny_egg.edit import Item
from shiny_egg.levels import read_objects, read_sprites
from shiny_egg.objects import parse
from shiny_egg.project_levels import ProjectLevels
from shiny_egg.sprites import LevelSprite
from shiny_egg.sprites import parse as parse_sprites


class UseKind(Enum):
    OBJECT = "Objects"
    EXTENDED = "Extended objects"
    SPRITE = "Sprites"


@dataclass(frozen=True)
class Target:
    """What is searched for."""

    kind: UseKind
    id: int

    @classmethod
    def of_object(cls, extended: bool, id: int) -> Target:
        return cls(UseKind.EXTENDED if extended else UseKind.OBJECT, id)

    @classmethod
    def of_sprite(cls, id: int) -> Target:
        return cls(UseKind.SPRITE, id)

    @classmethod
    def of(cls, item: Item) -> Target:
        """What ``item``, a record, is a use of."""
        if isinstance(item, LevelSprite):
            return cls.of_sprite(item.id)
        return cls.of_object(item.extended, item.id)

    @property
    def sprite(self) -> bool:
        return self.kind is UseKind.SPRITE

    @property
    def named(self) -> str:
        """As the object or sprite list names it."""
        if self.sprite:
            return sprite_catalog.named(self.id)
        return catalog.named(self.kind is UseKind.EXTENDED, self.id)


def offered() -> tuple[Target, ...]:
    """What the lists offer, in their order: the objects that may be added,
    standard then extended, then the catalog's sprites and every new command
    sprite, which a level may still place once its patch is gone."""
    sprites = {*sprite_catalog.offered(), *sprite_catalog.NEW_COMMANDS}
    return (
        *(Target.of_object(extended, id) for extended, id in edit.offered()),
        *(Target.of_sprite(id) for id in sorted(sprites)),
    )


@dataclass(frozen=True)
class Use:
    level: int
    #: The record's index in its stream: the object stream for an object,
    #: the sprite stream for a sprite.
    index: int
    x: int
    y: int


def target_of(uses: Iterable[Item]) -> Target | None:
    """The one target every record of ``uses`` is a use of; ``None`` for
    none, or for records of more than one."""
    found = {Target.of(item) for item in uses}
    return found.pop() if len(found) == 1 else None


type _Found = dict[Target, tuple[Use, ...]]


class UseIndex:
    """Every use of every target in the levels ``files`` reads, kept up to
    date with them."""

    def __init__(self, files: ProjectLevels) -> None:
        self._files = files
        #: Each level's object stream and the property table it was parsed
        #: with, and what was found in it; each level's sprite stream so.
        self._objects: dict[int, tuple[bytes, bytes, _Found]] = {}
        self._sprites: dict[int, tuple[bytes, _Found]] = {}

    def uses(self, target: Target) -> tuple[Use, ...] | None:
        """Every use of ``target``, by level and then by index; ``None`` for
        an object while the project is not built."""
        self._files.check_stock()
        if target.sprite:
            found = self._sprite_uses
        else:
            properties = self._files.properties()
            if properties is None:
                return None

            def found(level: int) -> _Found:
                return self._object_uses(level, properties)

        return tuple(
            use
            for level in self._files.levels()
            for use in found(level).get(target, ())
        )

    def sprite_levels(self) -> dict[int, tuple[int, ...]]:
        """The levels that place each sprite ID, ascending: one pass over
        every level, where :meth:`uses` makes one per target."""
        self._files.check_stock()
        found: dict[int, list[int]] = {}
        for level in self._files.levels():
            for target in self._sprite_uses(level):
                found.setdefault(target.id, []).append(level)
        return {id: tuple(levels) for id, levels in found.items()}

    # -- each level --------------------------------------------------------------

    def _object_uses(self, level: int, properties: bytes) -> _Found:
        stream = read_objects(self._files.read, level)
        held = self._objects.get(level)
        if held is not None and held[0] == stream and held[1] == properties:
            return held[2]
        records = parse(stream, properties).objects
        found = _grouped(level, records)
        self._objects[level] = (stream, properties, found)
        return found

    def _sprite_uses(self, level: int) -> _Found:
        stream = read_sprites(self._files.read, level)
        held = self._sprites.get(level)
        if held is not None and held[0] == stream:
            return held[1]
        records = parse_sprites(stream).sprites
        found = _grouped(level, records)
        self._sprites[level] = (stream, found)
        return found


def _grouped(level: int, records: Iterable[Item]) -> _Found:
    """Each target's uses among ``records``, one stream's in order."""
    found: dict[Target, list[Use]] = {}
    for index, item in enumerate(records):
        found.setdefault(Target.of(item), []).append(Use(level, index, item.x, item.y))
    return {target: tuple(uses) for target, uses in found.items()}
