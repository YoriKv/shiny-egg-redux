"""Level > Statistics' counts of one level: what its records hold toward
the score and against the game's limits (:class:`LevelStats`), and what only
the loaded level knows, its coin cells, where each screen's page is, the
sprites its spriteset has no graphics for and the needs its terrain does
not meet (:class:`Measure`).

A level's counts come from its records as Save would leave them, each classed
by :mod:`shiny_egg.stat_roles`. Its :class:`Measure` is taken of its
snapshot on the loader's thread (:func:`measure`) and joined to the counts
when it lands.

**The item memory** is four tables of a bit per screen page and column
(``CODE_item_memory_bit_lookup``, ``CODE_03D3F8``): a level's header picks the
table, a placed item's bit is its screen's page and its column within the
screen, whatever its row. ``docs/yi/item-memory.md`` has the game's rules,
``docs/editor/statistics.md`` the design; :mod:`shiny_egg.stage_stats` puts
levels together into a stage.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field

from shiny_egg import header, header_catalog, objects, sprites, stat_roles
from shiny_egg.catalog import info as object_info
from shiny_egg.collision import COIN, SWITCH_COIN, cell_tag
from shiny_egg.level import PAGE_MASK, PAGE_WORDS, used_screens
from shiny_egg.level_snapshot import (
    SCREEN_CELLS,
    LevelSnapshot,
    screen_cell,
    screen_of,
)
from shiny_egg.levels import level_files
from shiny_egg.list_filters import in_spriteset, spriteset_row
from shiny_egg.objects import ScreenExit
from shiny_egg.sprite_art import InEffect
from shiny_egg.sprite_catalog import info as sprite_info
from shiny_egg.sprite_neighbors import Need, Surroundings, needs
from shiny_egg.sprite_regions import NO_ROWS, Changer, SpriteRegions
from shiny_egg.sprite_regions import changers as changers_among
from shiny_egg.sprites import LevelSprite
from shiny_egg.stages import holds_doors
from shiny_egg.stat_roles import Kind, Role
from shiny_egg.workspace import Reads
from yi_tools.sprite_graphics_changer import Rows

RED_COINS_NEEDED = 20
FLOWERS_NEEDED = 5
STAR_CAP = 30
#: The stars a play of a stage starts with: ``CODE_01AFA4`` sets the star
#: timer to ``!Define_YI_Level_PlayFinishRegenStarTimerSoundThreshold``, ten
#: stars in tenths.
START_STARS = 10
#: A level's sprite records the game keeps apart: a record's index is its
#: byte of ``!EXRAM_YI_Level_StageSpriteSpawnFlags``, 256 of them, and index
#: ``$FF`` is the one every sprite the game spawns itself carries
#: (``CODE_spawn_sprite_init``), so the record there spawns again whenever
#: one of those goes (``CODE_despawn_sprite_stage_ID``).
SPRITE_LIMIT = 255

type Slot = tuple[int, int]


# -- a loaded level ----------------------------------------------------------


@dataclass(frozen=True)
class CoinCells:
    """The coin cells on one item-memory bit."""

    count: int
    #: The first one's cell in the level, on the first screen that shows it.
    cell: tuple[int, int]
    #: The screens the cells are on, in screen order.
    screens: tuple[int, ...]


@dataclass(frozen=True)
class Measure:
    """What a level's snapshot says that its records do not."""

    #: Layer 1 cells collected as coins, and those only a !-switch makes
    #: collectable.
    coins: int
    switch_coins: int
    used_screens: int
    #: Each screen's page, ``!EXRAM_YI_Level_ScreenIDTable`` masked: 0 for a
    #: screen with none.
    pages: bytes
    #: The item-memory bits of the coin cells, each with the cells on it.
    coin_slots: Mapping[Slot, CoinCells]
    #: The object record the loader stopped at, as
    #: :attr:`LevelSnapshot.off_grid` and :attr:`LevelSnapshot.pages_spent`
    #: give it.
    off_grid: int | None = None
    pages_spent: int | None = None
    #: Each sprite ID placed on a screen with a page whose graphics the
    #: spriteset, or a Sprite Graphics Changer before it, does not load there
    #: (:func:`~shiny_egg.list_filters.in_spriteset`), with the
    #: indexes of its records in the sprite stream.
    unloaded: Mapping[int, tuple[int, ...]] = field(default_factory=dict)
    #: Each sprite record's required need the level does not meet, by its
    #: index in the sprite stream.
    unmet: tuple[tuple[int, Need], ...] = ()

    @property
    def stopped(self) -> int | None:
        """The object record the loader stopped at, or ``None``."""
        return self.off_grid if self.off_grid is not None else self.pages_spent


def measure(
    snapshot: LevelSnapshot,
    placed: tuple[LevelSprite, ...],
    spriteset: int,
    *,
    mode: int,
    graphics: Sequence[int | None] | None,
    changers: Sequence[Changer] = (),
) -> Measure:
    """The coin cells, screens and pages of a loaded level, and what its
    sprite records ``placed`` miss of it: their graphics in its
    ``spriteset`` under its graphics setting ``graphics`` in level ``mode``
    (:func:`~shiny_egg.list_filters.spriteset_row`), as its Sprite Graphics
    Changers ``changers`` have it at each, their needs in its terrain. The
    stamps have run, so a coin a later record covered is not counted."""
    # Each page's tag, read once: a page past the collision table raises.
    tags: dict[int, int] = {}
    coins = switch = 0
    slots: dict[Slot, int] = {}
    firsts: dict[Slot, tuple[int, int]] = {}
    on: dict[Slot, list[int]] = {}
    pages = bytes(byte & PAGE_MASK for byte in snapshot.screens)
    used = used_screens(snapshot)
    for screen in used:
        page = pages[screen]
        left, top = screen_cell(screen)
        words = PAGE_WORDS.unpack_from(snapshot.tilemap, page * PAGE_WORDS.size)
        for at, word in enumerate(words):
            map16 = word >> 8
            tag = tags.get(map16)
            if tag is None:
                tag = tags[map16] = cell_tag(snapshot, word)
            if tag == COIN:
                coins += 1
            elif tag == SWITCH_COIN:
                switch += 1
            else:
                continue
            across, down = at % SCREEN_CELLS, at // SCREEN_CELLS
            slot = (page, across)
            slots[slot] = slots.get(slot, 0) + 1
            firsts.setdefault(slot, (left + across, top + down))
            held = on.setdefault(slot, [])
            if not held or held[-1] != screen:
                held.append(screen)
    regions = SpriteRegions(
        changers,
        # The files alone are measured, so the palette is any.
        InEffect(spriteset_row(snapshot.spriteset_files, spriteset, mode, graphics), 0),
        snapshot.entrance,
    )
    unloaded: dict[int, list[int]] = {}
    for index, record in enumerate(placed):
        # A record on a screen with no page is off the level: never seen.
        if pages[screen_of(record.x, record.y)] and not in_spriteset(
            snapshot.sprite_files, regions.at(record.x, record.y).files, record.id
        ):
            unloaded.setdefault(record.id, []).append(index)
    around = Surroundings(snapshot, dict(enumerate(placed)))
    unmet = tuple(
        (index, need)
        for index, record in enumerate(placed)
        for need in needs(record, around)
        if need.required and not need.met
    )
    return Measure(
        coins,
        switch,
        len(used),
        pages,
        {
            slot: CoinCells(count, firsts[slot], tuple(on[slot]))
            for slot, count in slots.items()
        },
        snapshot.off_grid,
        snapshot.pages_spent,
        {id: tuple(indexes) for id, indexes in unloaded.items()},
        unmet,
    )


# -- a level's records -------------------------------------------------------


@dataclass(frozen=True)
class Remembered:
    """A record the item memory keeps, where it is."""

    x: int
    y: int
    name: str
    precious: bool
    #: A coin placed as a sprite.
    coin: bool
    #: Its index in its stream: the sprite stream's, or the object stream's.
    index: int
    sprite: bool
    #: What it yields toward the score (:class:`~shiny_egg.stat_roles.Role`).
    red_coins: int = 0
    flowers: int = 0


@dataclass(frozen=True)
class LevelStats:
    """One level's counts from its records as Save would leave them."""

    level: int
    objects: int
    extended: int
    sprites: int
    exits: int
    object_bytes: int
    sprite_bytes: int
    item_memory: int
    music: int
    mode: int
    red_coins: int
    flowers: int
    stars: int
    #: Coins placed as sprites; :attr:`coins` adds the cells once measured.
    sprite_coins: int
    middle_rings: int
    keys: int
    locked_doors: int
    winged_clouds: int
    egg_sources: int
    remembered: tuple[Remembered, ...] = ()
    #: A record gives stars past any count (:attr:`Role.endless_stars`).
    endless_stars: bool = False
    #: It places the Rotating Doors, whose warps are alternative routes.
    doors: bool = False
    #: The header's sprite tileset: its spriteset's row.
    spriteset: int = 0
    #: The graphics setting a load lays over its header's files
    #: (:func:`shiny_egg.level_settings.loaded_graphics`).
    graphics: tuple[int | None, ...] | None = None
    #: Its Sprite Graphics Changers, in stream order.
    changers: tuple[Changer, ...] = ()
    #: The number of its Yoshi mode, where the project has no such mode.
    missing_mode: int | None = None
    placed: tuple[LevelSprite, ...] = ()
    #: Its warps to a level with no data (``stats_of``'s ``blank``).
    empty_warps: tuple[ScreenExit, ...] = ()
    measured: Measure | None = None

    @property
    def total_bytes(self) -> int:
        return self.object_bytes + self.sprite_bytes

    @property
    def coins(self) -> int | None:
        """Every coin placed, sprites and cells; ``None`` until measured."""
        if self.measured is None:
            return None
        return self.sprite_coins + self.measured.coins

    @property
    def off_level(self) -> tuple[Remembered, ...]:
        """Its red coins and flowers on a screen with no page, off the
        level's terrain: counted, since the game spawns them there, but a
        play may not reach them. None until measured."""
        if self.measured is None:
            return ()
        pages = self.measured.pages
        return tuple(
            item
            for item in self.remembered
            if (item.red_coins or item.flowers) and not pages[screen_of(item.x, item.y)]
        )

    def slots(self) -> dict[Slot, list[Remembered | CoinCells]]:
        """Each item-memory bit the level uses: the records on it, then the
        coin cells on it. Needs :attr:`measured`."""
        pages = self.measured.pages
        found: dict[Slot, list[Remembered | CoinCells]] = {}
        for item in self.remembered:
            slot = (pages[screen_of(item.x, item.y)], item.x % SCREEN_CELLS)
            found.setdefault(slot, []).append(item)
        for slot, cells in self.measured.coin_slots.items():
            found.setdefault(slot, []).append(cells)
        return found


def value_name(index: int, value: int) -> str:
    """A header value by its catalog name, or in hex where it has none."""
    known = header_catalog.field(index).values.get(value)
    return known.name if known else f"${value:02X}"


def stats_of(
    level: int,
    stream: bytes,
    sprite_stream: bytes,
    properties: bytes,
    bits: bytes,
    sizes: tuple[int, int],
    blank: Collection[int] = frozenset(),
    *,
    graphics: Sequence[int | None] | None,
    music: int | None = None,
    missing_mode: int | None = None,
    changers: Rows = NO_ROWS,
) -> LevelStats:
    """``level``'s counts from its object and sprite streams, its files
    being ``sizes`` bytes long (:func:`file_bytes`), ``blank`` the levels
    with no data a warp may lead to, ``graphics`` its graphics setting as a
    load lays it, ``music`` the added music ID it loads in place of its
    header's, ``missing_mode`` its Yoshi mode the project does not have,
    ``changers`` the project's Sprite Graphics Changers.
    A stream that does not parse raises: every file is the cartridge's or the
    editor's."""
    parsed = objects.parse(stream, properties)
    placed = sprites.parse(sprite_stream).sprites
    fields = header.fields(parsed.header, bits)
    gains: dict[str, int] = dict.fromkeys(("red_coins", "flowers", "stars", "coins"), 0)
    kinds = dict.fromkeys(Kind, 0)
    remembered = []
    endless = False

    def add(
        role: Role, x: int, y: int, name: Callable[[], str], index: int, sprite: bool
    ) -> None:
        nonlocal endless
        for gain in gains:
            gains[gain] += getattr(role, gain)
        for kind in role.kinds:
            kinds[kind] += 1
        endless |= role.endless_stars
        if role.remembered:
            coin = role.coins == 1 and not role.kinds
            remembered.append(
                Remembered(
                    x,
                    y,
                    name(),
                    role.precious,
                    coin,
                    index,
                    sprite,
                    role.red_coins,
                    role.flowers,
                )
            )

    for index, record in enumerate(placed):
        add(
            stat_roles.sprite_role(record),
            record.x,
            record.y,
            lambda record=record: sprite_info(record.id).name,
            index,
            True,
        )
    extended = 0
    for index, record in enumerate(parsed.objects):
        extended += record.extended
        add(
            stat_roles.object_role(record),
            record.x,
            record.y,
            lambda record=record: object_info(True, record.id).name,
            index,
            False,
        )
    return LevelStats(
        level,
        objects=len(parsed.objects) - extended,
        extended=extended,
        sprites=len(placed),
        exits=len(parsed.exits),
        object_bytes=sizes[0],
        sprite_bytes=sizes[1],
        item_memory=fields[header.ITEM_MEMORY],
        music=fields[header.MUSIC] if music is None else music,
        mode=fields[header.MODE_FIELD],
        red_coins=gains["red_coins"],
        flowers=gains["flowers"],
        stars=gains["stars"],
        sprite_coins=gains["coins"],
        middle_rings=kinds[Kind.MIDDLE_RING],
        keys=kinds[Kind.KEY],
        locked_doors=kinds[Kind.LOCKED_DOOR],
        winged_clouds=kinds[Kind.WINGED_CLOUD],
        egg_sources=kinds[Kind.EGG_SOURCE],
        remembered=tuple(remembered),
        endless_stars=endless,
        doors=holds_doors(sprite_stream),
        spriteset=fields[header.SPRITE_TILESET],
        graphics=None if graphics is None else tuple(graphics),
        changers=changers_among(changers, placed),
        missing_mode=missing_mode,
        placed=placed,
        empty_warps=tuple(
            item
            for item in parsed.exits
            if not item.is_battle and item.destination in blank
        ),
    )


def file_bytes(view: Reads, level: int) -> tuple[int, int]:
    """``level``'s object and sprite files' bytes as Save would leave them,
    as Project > Levels counts them: a blank level's are none."""
    first, second = level_files(level)
    return len(view.read_file(first)), len(view.read_file(second))
