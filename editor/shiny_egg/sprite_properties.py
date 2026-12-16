"""The normal sprites' property tables, as Project > Sprites edits them:
seven words per sprite ID, each table a file of ``YI/Tables/Sprites/`` that
the SuperFX program's ``Bank0A.asm`` includes, which the spawn routines copy
into a fresh slot.

The schema is :data:`TABLES` and :data:`FIELDS`: each table's title and
summary and its :class:`~shiny_egg.preview.SourceTable`, and each field's
bits in its table's word, with a field's value got and set by
:meth:`Field.get` and :meth:`Field.set`. The bits and what they do are the
legends above each table in the source; ``docs/yi/sprite-state-engine.md``
§4.2 is their summary.

:func:`read` is every table's words as a :class:`~shiny_egg.workspace.Reads`
gives the files, :func:`stock` the shipped files'; :func:`set_word` and
:func:`set_words` are each one step of the project's history.

**A custom sprite's rows may be derived** (:func:`derived`, or
:func:`derived_of` for a custom sprite given): the build writes a clone's
seven rows from its base's, and a custom sprite's graphics row from its
file (``docs/yi/custom-sprites.md``), over whatever the tables hold in its
ID. Those rows are shown as the build writes them (:func:`built_word`,
:func:`built_word_of`) and never written: a write of one raises.

A field lives in its table's word and is shown in that table's section,
or in :attr:`Field.section`'s (:func:`shown_in`).
``docs/editor/sprite-properties.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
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
    from yi_tools.custom_sprites import CustomSprite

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
    "Terrain and sprite behavior",
    "How it handles walls, ledges and floors, and whether it counts as an enemy.",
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
    "The spinning picture shown as Yoshi spits it out: a 16×16 or 32×32 piece "
    "of the spit-out picture sheet, graphics files DATA_540000 and DATA_548000.",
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
    #: A spriteset graphics file's number, offered by name.
    GRAPHICS = "graphics"


@dataclass(frozen=True)
class Field:
    """Some bits of a table's word."""

    table: Table
    id: str
    label: str
    #: The field's lowest bit.
    shift: int
    #: How many bits run up from :attr:`shift`.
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
    #: The table whose section the window shows it in, where that is not
    #: :attr:`table`, the word it lives in.
    section: Table | None = None
    #: The value's higher bits, where they are not next to the first run:
    #: (shift, bits) runs, each holding the value's next bits up.
    more: tuple[tuple[int, int], ...] = ()

    @property
    def runs(self) -> tuple[tuple[int, int], ...]:
        """The field's (shift, bits) runs, the value's lowest bits first."""
        return ((self.shift, self.bits), *self.more)

    @property
    def width(self) -> int:
        """How many bits the value has, over every run."""
        return sum(bits for _, bits in self.runs)

    @property
    def mask(self) -> int:
        return sum(((1 << bits) - 1) << shift for shift, bits in self.runs)

    @property
    def lowest(self) -> int:
        return -(1 << self.width - 1) if self.signed else 0

    @property
    def highest(self) -> int:
        return (1 << self.width - 1) - 1 if self.signed else (1 << self.width) - 1

    def get(self, word: int) -> int:
        """The field's value in ``word``."""
        raw = 0
        at = 0
        for shift, bits in self.runs:
            raw |= (word >> shift & (1 << bits) - 1) << at
            at += bits
        if self.signed and raw >> self.width - 1:
            return raw - (1 << self.width)
        return raw

    def set(self, word: int, value: int) -> int:
        """``word`` with the field made ``value``; one outside the field's
        range raises."""
        if not self.lowest <= value <= self.highest:
            raise ValueError(
                f"{value} does not fit {self.label}, {self.lowest} to {self.highest}"
            )
        raw = value & (1 << self.width) - 1
        word &= ~self.mask & MAX_WORD
        for shift, bits in self.runs:
            word |= (raw & (1 << bits) - 1) << shift
            raw >>= bits
        return word


def _flag(
    table: Table, id: str, label: str, bit: int, tooltip: str, **more: object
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
    "Wide, raised center (Giant Egg)",
    "Square sensing with tile details (Platforms, Bomb)",
    "Center only (Eggs, Torpedo)",
    "Center with coin checks (Watermelon Seed)",
    "Center with tile details (Flame, Ski Lift)",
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
        "The area where Yoshi and other sprites touch it. Some sprites change "
        "it in play.",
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
        "Removed when Yoshi dies. The game uses it for ghosts and bosses drawn "
        "on a background layer.",
    ),
    _flag(
        COLLISION,
        "sprite-target",
        "Other sprites collide with it",
        9,
        "Sprites that collide with other sprites can hit it.",
    ),
    _flag(
        COLLISION,
        "sprite-checker",
        "Collides with other sprites",
        10,
        "It can hit other sprites, except while it is touching Yoshi.",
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
        "The points it uses to find walls and floors, by its shape.",
        TERRAIN_PRESETS,
    ),
    _flag(
        TERRAIN,
        "keep-y-speed",
        "Keep vertical speed on landing",
        5,
        "It keeps its vertical speed when it lands or catches a ledge, rather "
        "than being held to the ground.",
    ),
    _flag(TERRAIN, "wall-turn", "Turn at walls", 6, "A wall turns it around."),
    _flag(
        TERRAIN,
        "wall-stop",
        "Stop at walls",
        7,
        "A wall stops it. Overrides Turn at walls.",
    ),
    _flag(
        TERRAIN,
        "ledge-turn",
        "Turn at ledges",
        8,
        "At a ledge it turns around and steps back.",
    ),
    _flag(
        TERRAIN,
        "ledge-stop",
        "Stop at ledges",
        9,
        "A ledge stops it at the edge. Overrides Turn at ledges.",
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
        section=COLLISION,
    ),
    Field(
        TERRAIN,
        "class",
        "Sprite type",
        13,
        2,
        Kind.ENUM,
        "Whether it counts as an enemy or an item.",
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
        "Yoshi collects it as his tongue comes back, like a coin or a star.",
        section=COLLISION,
    ),
    # -- DATA_sprite_render_control_table --
    Field(
        RENDER,
        "draw-method",
        "Draw method",
        0,
        2,
        Kind.ENUM,
        "How the game builds its picture out of hardware sprites (OAM records).",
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
        "How far off-screen it can go before it disappears. It can come back "
        "when the screen scrolls back to it.",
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
        "Swallowed immediately",
        7,
        "Yoshi swallows it as soon as his tongue catches it.",
        section=COLLISION,
    ),
    _flag(
        RENDER,
        "egg-aim",
        "Egg-aim target",
        8,
        "Marks it as a target for egg aiming, which the game never uses.",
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
        "A reward for defeating it: 3 is a 1-up, as Cactus Jack has.",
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
        "How many hardware sprites (OAM records) its frame layouts draw.",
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
        "Its place among the sprites: 0 is drawn in front, 1 to 7 further "
        "back in turn. $FF is never drawn.",
        advanced=True,
    ),
    _flag(
        PRIORITY,
        "tile-high",
        "Second tile page",
        8,
        "The OAM name-table bit (N): draws from sprite tiles 256 to 511. "
        "Never set in the original game.",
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
        "Whether it is drawn in front of or behind the background layers.",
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
        "How quickly its vertical speed changes toward the target speed. 0 "
        "leaves the speed to the sprite's own code.",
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
        Kind.GRAPHICS,
        "The graphics file it draws from, when the level's spriteset loads "
        "it. 0, or a file the spriteset lacks, draws from the common sprite "
        "page.",
        advanced=True,
    ),
    Field(
        GFX_FILE,
        "gfx-high",
        "Unused",
        8,
        8,
        Kind.NUMBER,
        "The game ignores this.",
        advanced=True,
    ),
    # -- DATA_sprite_spit_graphic_table --
    Field(
        SPIT_GRAPHIC,
        "spit-column",
        "Column",
        0,
        4,
        Kind.NUMBER,
        "Where the picture starts across the spit-out picture sheet, in "
        "steps of 8 pixels.",
        more=((7, 1),),
    ),
    Field(
        SPIT_GRAPHIC,
        "spit-row",
        "Row",
        4,
        3,
        Kind.NUMBER,
        "Where the picture starts down the sheet, in steps of 8 pixels. 16 "
        "and up is in the sheet's second file.",
        more=((8, 1), (10, 1)),
    ),
    _flag(
        SPIT_GRAPHIC,
        "spit-high",
        "Second picture",
        9,
        "The sheet stores two pictures in each place, one in each half of "
        "every byte: this draws the one in the high four bits.",
    ),
    Field(
        SPIT_GRAPHIC,
        "spit-unread",
        "Unused",
        11,
        4,
        Kind.NUMBER,
        "The game ignores these.",
        advanced=True,
    ),
    _flag(
        SPIT_GRAPHIC,
        "spit-large",
        "32×32 picture",
        15,
        "The spinning picture is 32×32 rather than 16×16.",
    ),
)


def fields(table: Table) -> tuple[Field, ...]:
    """``table``'s fields, lowest bit first."""
    return tuple(
        sorted((field for field in FIELDS if field.table is table), key=_shift)
    )


def _shift(field: Field) -> int:
    return field.shift


def shown_in(table: Table) -> tuple[Field, ...]:
    """The fields ``table``'s section shows: its own that it shows, lowest
    bit first, then those of other tables shown there, as :data:`FIELDS`
    has them."""
    own = [field for field in fields(table) if field.section is None]
    return (
        *own,
        *(field for field in FIELDS if field.section is table),
    )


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


@dataclass(frozen=True)
class Derived:
    """Rows of a custom sprite the build writes from elsewhere."""

    #: The tables whose row is derived.
    tables: tuple[Table, ...]
    #: Why, and where to change them, in a sentence.
    reason: str


def derived(sprite: int) -> Derived | None:
    """The rows of ``sprite`` the build derives as the catalog has its
    custom sprite (:func:`derived_of`)."""
    return derived_of(sprite_catalog.custom(sprite))


def derived_of(custom: CustomSprite | None) -> Derived | None:
    """The rows the build derives for a sprite whose custom sprite is
    ``custom``: a clone's seven from its base, a custom sprite's graphics
    row from the ``graphics`` its file names; ``None`` for a sprite whose
    rows are all the tables' own, a sprite that keeps its own stock rows
    among them, or one that is not custom."""
    if custom is None:
        return None
    if custom.clones is not None:
        base = sprite_catalog.bundled(custom.clones).name
        said = f"${custom.clones:03X} {base}"
        return Derived(TABLES, f"Same as {said}.")
    if custom.graphics is not None:
        return Derived((GFX_FILE,), "Its graphics file is its custom sprite's.")
    return None


def built_word(properties: Properties, table: Table, sprite: int) -> int:
    """``sprite``'s word of ``table`` as the build writes it, as the catalog
    has its custom sprite (:func:`built_word_of`)."""
    return built_word_of(properties, table, sprite, sprite_catalog.custom(sprite))


def built_word_of(
    properties: Properties, table: Table, sprite: int, custom: CustomSprite | None
) -> int:
    """``sprite``'s word of ``table`` as the build writes it where its
    custom sprite is ``custom``: a derived row's (:func:`derived_of`) from
    its base or its custom sprite's file, else the table's own."""
    if custom is not None:
        if table is GFX_FILE and custom.graphics is not None:
            return custom.graphics
        if custom.clones is not None:
            return properties.word(table, custom.clones)
    return properties.word(table, sprite)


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
#: The step several fields' change is, by the sprite's name.
CHANGES_STEP = "Change {name} Properties"
#: The step a ROM import's words are (:func:`set_words`).
IMPORT_STEP = "Import Sprite Properties"


def change_step(sprite: int, field: Field) -> str:
    """The step changing ``field`` of ``sprite`` is called."""
    return CHANGE_STEP.format(name=sprite_catalog.info(sprite).name, field=field.label)


def changes_step(sprite: int, changed: Sequence[Field]) -> str:
    """The step changing the ``changed`` fields of ``sprite`` is called:
    :func:`change_step` for one, else :data:`CHANGES_STEP`."""
    if len(changed) == 1:
        return change_step(sprite, changed[0])
    return CHANGES_STEP.format(name=sprite_catalog.info(sprite).name)


def _sprite(sprite: int) -> None:
    if not 0 <= sprite < SPRITES:
        raise ValueError(f"${sprite:03X} is not a normal sprite")


def _own(table: Table, sprite: int) -> None:
    """Refuse a write of a row the build derives (:func:`derived`)."""
    found = derived(sprite)
    if found is not None and table in found.tables:
        raise ValueError(
            f"${sprite:03X}'s {table.title.lower()} row is derived at build: "
            f"{found.reason}"
        )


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
    for table, changes in words.items():
        for sprite, value in changes.items():
            _sprite(sprite)
            _own(table, sprite)
            if not 0 <= value <= MAX_WORD:
                raise ValueError(f"{value:#x} is not a word")
    _edit(workspace, words, label)
