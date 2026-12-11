"""The normal sprites' property tables, as Project > Sprite Properties edits
them: seven words per sprite ID, each table a file of ``YI/Tables/Sprites/``
that the SuperFX program's ``Bank0A.asm`` includes, which the spawn routines
copy into a fresh slot.

The schema is :data:`TABLES` and :data:`FIELDS`: each table's title and
summary and its :class:`~shiny_egg.preview.SourceTable`, and each field's
bits in its table's word, with a field's value got and set by
:meth:`Field.get` and :meth:`Field.set`. The bits and what they do are the
legends above each table in the source; ``docs/yi/sprite-state-engine.md``
§4.2 is their summary.

:func:`read` is every table's words as a :class:`~shiny_egg.workspace.Reads`
gives the files, :func:`stock` the shipped files'; :func:`set_word`,
:func:`set_words` and :func:`reset_sprite` are each one step of the
project's history.
``docs/editor/sprite-properties.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING

from shiny_egg import sprite_catalog
from shiny_egg.preview import (
    SPRITE_COLLISION,
    SPRITE_GFX_FILE,
    SPRITE_GRAVITY,
    SPRITE_PRIORITY,
    SPRITE_PROPERTIES_BANK,
    SPRITE_RENDER,
    SPRITE_SPIT_GRAPHIC,
    SPRITE_TERRAIN,
    SourceTable,
)
from shiny_egg.project_history import record_files
from yi_tools import asm_data

if TYPE_CHECKING:
    from shiny_egg.project import Project
    from shiny_egg.workspace import Reads, Workspace

#: How many sprite IDs have a row: the normal sprites, ``$000`` up to the
#: first special one.
SPRITES = sprite_catalog.SPECIAL
WORD = 2
#: The highest a word holds.
MAX_WORD = 0xFFFF


class SpritePropertiesError(ValueError):
    """The file cannot be read as the sprite property tables."""


@dataclass(frozen=True)
class Table:
    """One table: a word per sprite."""

    key: str
    title: str
    summary: str
    source: SourceTable


COLLISION = Table(
    "collision",
    "Contact with Yoshi and sprites",
    "What happens when Yoshi or another sprite touches it.",
    SPRITE_COLLISION,
)
TERRAIN = Table(
    "terrain",
    "Terrain and sprite behaviour",
    "How it meets the level's tiles, and what the game takes it for.",
    SPRITE_TERRAIN,
)
RENDER = Table(
    "render",
    "Sprite reactions",
    "When it disappears off-screen, and what fire, ice and bubbles do to it.",
    SPRITE_RENDER,
)
PRIORITY = Table(
    "priority",
    "Appearance",
    "Its colors, layering and flips.",
    SPRITE_PRIORITY,
)
GRAVITY = Table(
    "gravity",
    "Gravity",
    "How it speeds up as it falls or rises.",
    SPRITE_GRAVITY,
)
GFX_FILE = Table(
    "gfx-file",
    "Graphics file",
    "The graphics file it needs in the level's spriteset.",
    SPRITE_GFX_FILE,
)
SPIT_GRAPHIC = Table(
    "spit-graphic",
    "Spit-out graphic",
    "The spinning picture shown as Yoshi spits it out.",
    SPRITE_SPIT_GRAPHIC,
)
#: The seven tables, in the source's order.
TABLES = (COLLISION, TERRAIN, RENDER, PRIORITY, GRAVITY, GFX_FILE, SPIT_GRAPHIC)
#: The tables' files, overlay-relative, in :data:`TABLES`' order.
DOCUMENTS: tuple[Path, ...] = tuple(table.source.path for table in TABLES)

#: The bank file :data:`HITBOX_SHAPES` is in, overlay-relative.
SHAPES_FILE: Path = SPRITE_PROPERTIES_BANK
#: ``DATA_sprite_hitbox_shapes``, the 32 shapes the collision word's low five
#: bits index: read, never written.
HITBOX_SHAPES = SourceTable(SHAPES_FILE, "DATA_sprite_hitbox_shapes", "DATA_0A9320")
HITBOX_COUNT = 32


class Kind(Enum):
    """How a field is offered."""

    FLAG = "flag"
    ENUM = "enum"
    NUMBER = "number"
    #: The collision word's hitbox shape, an index of :data:`HITBOX_SHAPES`.
    HITBOX = "hitbox"


@dataclass(frozen=True)
class Field:
    """Some bits of a table's word."""

    table: Table
    id: str
    label: str
    #: The field's lowest bit.
    shift: int
    bits: int
    kind: Kind
    tooltip: str
    #: An enum's names, by value: one for each value its bits hold.
    options: tuple[str, ...] = ()
    #: A number read as two's complement.
    signed: bool = False
    #: Offered only while the window shows advanced fields.
    advanced: bool = False
    #: No reader of it is known: changing it may do nothing.
    unverified: bool = False

    @property
    def mask(self) -> int:
        return ((1 << self.bits) - 1) << self.shift

    @property
    def lowest(self) -> int:
        return -(1 << self.bits - 1) if self.signed else 0

    @property
    def highest(self) -> int:
        return (1 << self.bits - 1) - 1 if self.signed else (1 << self.bits) - 1

    def get(self, word: int) -> int:
        """The field's value in ``word``."""
        raw = (word & self.mask) >> self.shift
        if self.signed and raw >> self.bits - 1:
            return raw - (1 << self.bits)
        return raw

    def set(self, word: int, value: int) -> int:
        """``word`` with the field made ``value``; one outside the field's
        range raises."""
        if not self.lowest <= value <= self.highest:
            raise ValueError(
                f"{value} does not fit {self.label}, {self.lowest} to {self.highest}"
            )
        raw = value & (1 << self.bits) - 1
        return word & ~self.mask & MAX_WORD | raw << self.shift


def _flag(
    table: Table, id: str, label: str, bit: int, tooltip: str, **more: bool
) -> Field:
    return Field(table, id, label, bit, 1, Kind.FLAG, tooltip, **more)


#: Each terrain point set by ``DATA_0ACECB``'s index, named by its shape and
#: the sprites that use it; the indexes no sprite uses have no name.
TERRAIN_PRESETS = (
    "No terrain checks",
    "Standard (Shy Guy)",
    "Small (Bird)",
    "Wide (Poochy, crates)",
    "Wide with tile details (Lava Log)",
    "Tall (Dr. Freezegood)",
    "Standard sensing with tile details (Icicle)",
    "Wide with two feet (Boo Blah)",
    "Tall and wide (Doors)",
    "Wide, raised sides (Georgette Jelly)",
    "Wide corner sensing (Mini Raven, Hootie)",
    "Corner sensing (Piro Dangle)",
    "Two-foot sensing (Expanding Block)",
    "Preset 13",
    "Wide with side tile details (Chomp Rock)",
    "Baby Mario",
    "Preset 16",
    "Size-based sides (Snowball)",
    "Wide sensing (Fishin' Lakitu)",
    "Narrow with two feet (Sluggies)",
    "Preset 20",
    "Tall with two feet (Slugger, Green Glove)",
    "Tall and narrow (Koopa)",
    "Large (Giant Shy Guy)",
    "Standard with tile details (Koopa shell)",
    "Slightly tall (Snifit, Kamek)",
    "Wide, raised centre (Giant Egg)",
    "Square sensing with tile details (Platforms, Bomb)",
    "Centre only (Eggs, Torpedo)",
    "Centre with coin checks (Watermelon Seed)",
    "Centre with tile details (Flame, Ski Lift)",
    "Extra large (Large Milde)",
)

FIELDS: tuple[Field, ...] = (
    # -- DATA_sprite_collision_flags_table --
    Field(
        COLLISION,
        "hitbox",
        "Hitbox shape",
        0,
        5,
        Kind.HITBOX,
        "The box contact with Yoshi and other sprites is tested in. Some "
        "sprites change it as they run.",
    ),
    _flag(
        COLLISION,
        "thrown-immune",
        "Resists thrown attacks",
        5,
        "Thrown eggs, thrown sprites and the Fuzzy puff do not defeat it.",
    ),
    _flag(
        COLLISION,
        "tongue-passes",
        "Tongue passes through",
        6,
        "Yoshi's tongue goes straight through it.",
    ),
    _flag(
        COLLISION,
        "inedible",
        "Tongue bounces off",
        7,
        "Yoshi's tongue hits it and bounces back.",
    ),
    _flag(
        COLLISION,
        "freed-on-death",
        "Disappears when Yoshi dies",
        8,
        "Set on the ghosts and bosses drawn on a background layer.",
    ),
    _flag(
        COLLISION,
        "sprite-target",
        "Other sprites can detect it",
        9,
        "Other sprites' collision checks include it.",
    ),
    _flag(
        COLLISION,
        "sprite-checker",
        "Checks for other sprites",
        10,
        "It checks for collisions with other sprites on the frames it does "
        "not touch Yoshi.",
    ),
    Field(
        COLLISION,
        "stomp",
        "When Yoshi lands on it",
        11,
        3,
        Kind.ENUM,
        "What happens when Yoshi lands on top of it.",
        (
            "Defeated if Yoshi is jumping, else hurts him",
            "Head-bopped: its own reaction",
            "Head-bopped (2, unused)",
            "Head-bopped (3, unused)",
            "Vanishes in a pop",
            "Hurts Yoshi",
            "A platform Yoshi stands on",
            "Defeated by the stomp",
        ),
    ),
    Field(
        COLLISION,
        "side",
        "Side contact",
        14,
        2,
        Kind.ENUM,
        "What happens when Yoshi touches it from the side.",
        ("Solid push", "Hurts Yoshi", "Knocked away", "No contact"),
    ),
    # -- DATA_sprite_terrain_flags_table --
    Field(
        TERRAIN,
        "terrain-checks",
        "Terrain checks",
        0,
        5,
        Kind.ENUM,
        "Where and how it checks the level's tiles.",
        TERRAIN_PRESETS,
    ),
    _flag(
        TERRAIN,
        "keep-y-speed",
        "Keep vertical speed on landing",
        5,
        "Landing or catching a ledge keeps its vertical speed rather than "
        "pressing it down.",
    ),
    _flag(TERRAIN, "wall-turn", "Turn at walls", 6, "A wall turns it around."),
    _flag(
        TERRAIN,
        "wall-stop",
        "Stop at walls",
        7,
        "A wall stops it moving across. Wins over turning.",
    ),
    _flag(
        TERRAIN,
        "ledge-turn",
        "Turn at ledges",
        8,
        "A ledge turns it around and steps it back onto it.",
    ),
    _flag(
        TERRAIN,
        "ledge-stop",
        "Stop at ledges",
        9,
        "A ledge stops it at the edge. Wins over turning.",
    ),
    _flag(
        TERRAIN,
        "turn-stops",
        "Stop moving when turning",
        10,
        "Turning at a wall or a ledge stops it rather than sending it back.",
    ),
    _flag(
        TERRAIN,
        "knockable",
        "Knocked out by sprites",
        11,
        "Other sprites' attacks knock it out: Muddy Buddy, blasts, Georgette "
        "Jelly, Chomp Rock.",
    ),
    _flag(
        TERRAIN,
        "no-swallow",
        "Cannot be swallowed",
        12,
        "Held in Yoshi's mouth until he spits it out.",
    ),
    Field(
        TERRAIN,
        "class",
        "Sprite type",
        13,
        2,
        Kind.ENUM,
        "Whether the game takes it for an enemy or an item.",
        (
            "Enemy",
            "Not an enemy",
            "Not an enemy, immune to contact kills",
            "Item or collectible",
        ),
    ),
    _flag(
        TERRAIN,
        "no-egg",
        "No egg when swallowed",
        15,
        "Yoshi takes it in as his tongue comes back, as a coin or a star.",
    ),
    # -- DATA_sprite_render_control_table --
    Field(
        RENDER,
        "draw-method",
        "Draw method",
        0,
        2,
        Kind.ENUM,
        "How the SuperFX writes its OAM records.",
        (
            "One OAM record",
            "Cel walker",
            "Its own code writes the records",
            "Cel walker with 32 more records",
        ),
        advanced=True,
    ),
    Field(
        RENDER,
        "despawn",
        "Disappears off-screen",
        2,
        2,
        Kind.ENUM,
        "How far past the screen's edge it may go before it disappears. It "
        "can appear again when the screen comes back.",
        (
            "Stays active",
            "96 px across, 96 px down",
            "144 px across, 96 px down",
            "144 px across, 160 px down",
        ),
    ),
    _flag(RENDER, "burnable", "Can be burned", 4, "A watermelon's flame defeats it."),
    _flag(
        RENDER,
        "bubble",
        "Launched by the air bubble",
        5,
        "The air bubble pops on touching it and launches it.",
    ),
    _flag(RENDER, "freezable", "Can be frozen", 6, "An icy watermelon freezes it."),
    _flag(
        RENDER,
        "instant-swallow",
        "Swallowed at once",
        7,
        "Yoshi swallows it as soon as his tongue catches it.",
    ),
    _flag(
        RENDER,
        "egg-aim",
        "Egg-aim target",
        8,
        "A target of the egg-aim search, which nothing calls.",
        advanced=True,
        unverified=True,
    ),
    Field(
        RENDER,
        "reward",
        "Defeat reward",
        9,
        2,
        Kind.NUMBER,
        "A reward asked for on defeat: 3 is a 1-up, which Cactus Jack sets.",
        advanced=True,
        unverified=True,
    ),
    Field(
        RENDER,
        "oam-count",
        "OAM record count",
        11,
        5,
        Kind.NUMBER,
        "How many OAM records the cel walker draws each frame.",
        advanced=True,
    ),
    # -- DATA_sprite_priority_attr_table --
    Field(
        PRIORITY,
        "layer",
        "Draw layer",
        0,
        8,
        Kind.NUMBER,
        "The layer it is drawn on among the sprites: 0 in front, then 1 to 7 "
        "behind in turn. $FF is never drawn.",
        advanced=True,
    ),
    _flag(
        PRIORITY,
        "tile-high",
        "Tile bit 8 (N)",
        8,
        "The OAM name-table bit. Never set in the shipped game.",
        advanced=True,
    ),
    Field(
        PRIORITY,
        "palette",
        "Palette row",
        9,
        3,
        Kind.NUMBER,
        "Which of the level's eight sprite palette rows it is drawn with.",
    ),
    Field(
        PRIORITY,
        "obj-priority",
        "OBJ priority",
        12,
        2,
        Kind.ENUM,
        "Its OAM priority against the background layers, stored with the "
        "high bit inverted: the spawn applies EOR #$20.",
        (
            "Priority 2",
            "Priority 3, in front",
            "Priority 0, behind",
            "Priority 1",
        ),
        advanced=True,
    ),
    _flag(
        PRIORITY,
        "x-flip",
        "Flip left to right",
        14,
        "Mirrors its picture against the way it faces.",
    ),
    _flag(PRIORITY, "y-flip", "Flip upside down", 15, "Turns its picture over."),
    # -- DATA_sprite_gravity_table --
    Field(
        GRAVITY,
        "acceleration",
        "Vertical acceleration",
        0,
        8,
        Kind.NUMBER,
        "How far its vertical speed moves toward the target each frame. 0 "
        "leaves the speed as its own code sets it.",
        signed=True,
    ),
    Field(
        GRAVITY,
        "target",
        "Target vertical speed",
        8,
        8,
        Kind.NUMBER,
        "Positive falls, negative rises. The game multiplies it by 16.",
        signed=True,
    ),
    # -- DATA_sprite_gfx_file_table --
    Field(
        GFX_FILE,
        "gfx-file",
        "Graphics file",
        0,
        8,
        Kind.NUMBER,
        "Looked for among the level's six spriteset files to set its tile "
        "base. 0, or a file the spriteset lacks, draws from the common "
        "sprite page.",
        advanced=True,
    ),
    Field(
        GFX_FILE,
        "gfx-high",
        "High byte",
        8,
        8,
        Kind.NUMBER,
        "Not read: the lookup reads the low byte alone.",
        advanced=True,
    ),
    # -- DATA_sprite_spit_graphic_table --
    Field(
        SPIT_GRAPHIC,
        "spit-code",
        "Texel code",
        0,
        15,
        Kind.NUMBER,
        "Where the spinning picture is in the chunky sprite bitmap, as a "
        "packed code. 0 with the size bit clear is none.",
        advanced=True,
    ),
    _flag(
        SPIT_GRAPHIC,
        "spit-large",
        "32×32 picture",
        15,
        "The spinning picture is 32×32 rather than 16×16.",
        advanced=True,
    ),
)


def fields(table: Table) -> tuple[Field, ...]:
    """``table``'s fields, lowest bit first."""
    return tuple(
        sorted((field for field in FIELDS if field.table is table), key=_shift)
    )


def _shift(field: Field) -> int:
    return field.shift


@dataclass(frozen=True)
class Properties:
    """Every table's words: a tuple of :data:`SPRITES` for each of
    :data:`TABLES`, in its order."""

    words: tuple[tuple[int, ...], ...]

    def word(self, table: Table, sprite: int) -> int:
        return self.words[TABLES.index(table)][sprite]

    def of(self, sprite: int) -> tuple[int, ...]:
        """Sprite ``sprite``'s seven words, in :data:`TABLES`' order."""
        return tuple(words[sprite] for words in self.words)


def _error(path: Path, reason: str) -> SpritePropertiesError:
    return SpritePropertiesError(
        f"{path.as_posix()} cannot be read as a sprite property table: {reason}"
    )


def _words(text: str, source: SourceTable) -> tuple[int, ...]:
    """``source``'s run in ``text``, its file's, as words, one for each
    sprite."""
    try:
        data = source.run(text, {}).data
    except asm_data.AsmDataError as error:
        raise _error(source.path, str(error)) from error
    if len(data) != SPRITES * WORD:
        raise _error(
            source.path,
            f"{source.start} lays out {len(data)} bytes, not {SPRITES * WORD}",
        )
    return tuple(
        int.from_bytes(data[at : at + WORD], "little")
        for at in range(0, len(data), WORD)
    )


def parse(texts: Mapping[Path, str]) -> Properties:
    """The tables in ``texts``, each of :data:`DOCUMENTS`' text by its path;
    a run that cannot be read as :data:`SPRITES` words is a
    :class:`SpritePropertiesError`."""
    return Properties(
        tuple(_words(texts[table.source.path], table.source) for table in TABLES)
    )


def read(reads: Reads) -> Properties:
    """The tables as ``reads`` gives the files: a staged edit counts."""
    return parse({path: reads.read_file(path).decode("utf-8") for path in DOCUMENTS})


def stock(project: Project) -> Properties:
    """The tables as the stock files have them."""
    return parse({path: project.stock(path).decode("utf-8") for path in DOCUMENTS})


def edited(have: Properties, shipped: Properties) -> frozenset[int]:
    """The sprites any of whose words in ``have`` differ from ``shipped``'s."""
    return frozenset(
        sprite for sprite in range(SPRITES) if have.of(sprite) != shipped.of(sprite)
    )


@dataclass(frozen=True)
class Shape:
    """A hitbox shape: its middle from the sprite's position, and its half
    extents, in pixels."""

    x: int
    y: int
    half_width: int
    half_height: int

    @property
    def width(self) -> int:
        return 2 * self.half_width

    @property
    def height(self) -> int:
        return 2 * self.half_height

    def option(self, index: int) -> str:
        """Its row in the hitbox dropdown, as shape ``index``."""
        return f"${index:02X}  {self.width}×{self.height} px"


def hitbox_shapes(reads: Reads) -> tuple[Shape, ...]:
    """``DATA_sprite_hitbox_shapes`` as ``reads`` gives :data:`SHAPES_FILE`."""
    return shapes(reads.read_file(SHAPES_FILE).decode("utf-8"))


def shapes(text: str) -> tuple[Shape, ...]:
    """``DATA_sprite_hitbox_shapes`` in ``text``, :data:`SHAPES_FILE`'s; a run
    that cannot be read as its shapes is a :class:`SpritePropertiesError`."""
    try:
        data = HITBOX_SHAPES.run(text, {}).data
    except asm_data.AsmDataError as error:
        raise _error(SHAPES_FILE, str(error)) from error
    if len(data) != HITBOX_COUNT * 4 * WORD:
        raise _error(SHAPES_FILE, f"{HITBOX_SHAPES.start} lays out {len(data)} bytes")
    signed = [
        int.from_bytes(data[at : at + WORD], "little", signed=True)
        for at in range(0, len(data), WORD)
    ]
    return tuple(Shape(*signed[at : at + 4]) for at in range(0, len(signed), 4))


# -- the edit -------------------------------------------------------------------

#: The step a field's change is, by the sprite's name and the field's label.
CHANGE_STEP = "Change {name} {field}"
#: The step :func:`reset_sprite` is, by the sprite's name.
RESET_STEP = "Reset {name}"
#: The step a ROM import's words are (:func:`set_words`).
IMPORT_STEP = "Import Sprite Properties"


def change_step(sprite: int, field: Field) -> str:
    """The step changing ``field`` of ``sprite`` is called."""
    return CHANGE_STEP.format(name=sprite_catalog.info(sprite).name, field=field.label)


def _sprite(sprite: int) -> None:
    if not 0 <= sprite < SPRITES:
        raise ValueError(f"${sprite:03X} is not a normal sprite")


def _edit(
    workspace: Workspace, words: Mapping[Table, Mapping[int, int]], label: str
) -> None:
    """Write ``words``, each table's by sprite, as one step called ``label``;
    none when the files read as they did. A file that cannot be read is
    refused before anything is written."""
    before = {path: workspace.read_file(path) for path in DOCUMENTS}
    parse({path: data.decode("utf-8") for path, data in before.items()})
    changed: dict[Path, bytes] = {}
    for table, changes in words.items():
        source = table.source
        after = asm_data.rewritten(
            before[source.path].decode("utf-8"),
            source.start,
            source.run_end,
            {sprite * WORD: word for sprite, word in changes.items()},
            source.path.as_posix(),
        ).encode("utf-8")
        if after != before[source.path]:
            changed[source.path] = after
    if not changed:
        return
    for path, after in changed.items():
        workspace.put(path, after)
    record_files(workspace, {path: before[path] for path in changed}, label)


def set_word(
    workspace: Workspace, table: Table, sprite: int, value: int, label: str
) -> None:
    """Make ``sprite``'s word of ``table`` ``value``, as one step called
    ``label`` (:func:`change_step`)."""
    set_words(workspace, {table: {sprite: value}}, label)


def set_words(
    workspace: Workspace, words: Mapping[Table, Mapping[int, int]], label: str
) -> None:
    """Make each of ``words``, each table's by sprite, as one step called
    ``label``: the ROM import's (:data:`IMPORT_STEP`). Only the values that
    change are rewritten."""
    for changes in words.values():
        for sprite, value in changes.items():
            _sprite(sprite)
            if not 0 <= value <= MAX_WORD:
                raise ValueError(f"{value:#x} is not a word")
    _edit(workspace, words, label)


def reset_sprite(workspace: Workspace, sprite: int) -> None:
    """Put ``sprite``'s seven words back to the stock file's, as one step."""
    _sprite(sprite)
    shipped = stock(workspace.project).of(sprite)
    _edit(
        workspace,
        {table: {sprite: word} for table, word in zip(TABLES, shipped, strict=True)},
        RESET_STEP.format(name=sprite_catalog.info(sprite).name),
    )
