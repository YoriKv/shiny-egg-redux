"""What a test run is asked for, and what it answers: the pad as bits, the
items the debug controls give, the levels a run carries, the run of a level,
of the world map, of the title screen or of the whole ROM, an entry and a
turn of the pump. Plain data,
so the window names them without loading a core.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum, IntFlag, StrEnum
from typing import NamedTuple

from shiny_egg.crash import SuperFX

#: ``!RAM_YI_Global_CurrentGameMode`` while the player has control
#: (``CODE_gm0f_run_level``).
RUN_LEVEL = 0x0F
#: The same while the world map runs (``CODE_gm22_overworld``).
OVERWORLD = 0x22
#: The same while the title screen or the island between worlds runs
#: (``CODE_gm_fade_to_title_screen``): ``$19`` after Bowser.
TITLE_MODES = (0x0A, 0x19)
#: ``yi_tools.emu.game.NO_PAUSE_ITEMS``, said here since this module and the
#: protocol import no core binding.
NO_ITEMS = (0,) * 9


class Kind(Enum):
    """What a test window runs: a level, the world map, the title screen or
    the whole ROM."""

    LEVEL = "level"
    WORLD_MAP = "world map"
    TITLE = "title"
    ROM = "ROM"


class Buttons(IntFlag):
    """A SNES pad, in the order it shifts its buttons out: a bit position here
    is the bit position on the wire."""

    NONE = 0
    B = 1 << 0
    Y = 1 << 1
    SELECT = 1 << 2
    START = 1 << 3
    UP = 1 << 4
    DOWN = 1 << 5
    LEFT = 1 << 6
    RIGHT = 1 << 7
    A = 1 << 8
    X = 1 << 9
    L = 1 << 10
    R = 1 << 11


class Item(StrEnum):
    """What the test window's Egg and Key put on Yoshi's trail."""

    EGG = "egg"
    KEY = "key"


class HeldLevel(NamedTuple):
    """A level a run carries as the editor holds it: its level-data ID, its
    whole object stream (header, records, exits) and its whole sprite stream
    (records and their ``$FF $FF``)."""

    level: int
    objects: bytes
    sprites: bytes


@dataclass(frozen=True)
class Loadout:
    """What a level's run starts with, of the test options
    (:attr:`shiny_egg.test_options.TestOptions.loadout`)."""

    #: Green eggs and keys following Yoshi as play begins, the keys on top.
    eggs: int = 0
    keys: int = 0
    #: Every automatic tutorial message counted as shown, so none is.
    no_tutorials: bool = False
    #: Eggs thrown Hasty rather than Patient.
    hasty: bool = False
    #: How many of each item the pause screen holds, in ID order
    #: (``yi_tools.emu.game.PAUSE_ITEM_IDS``).
    items: tuple[int, ...] = NO_ITEMS


#: Nothing carried, and the game as it is.
NO_LOADOUT = Loadout()


@dataclass(frozen=True)
class Run:
    """What a run is asked to enter: the tested level first in ``levels``,
    then every other level it carries as held."""

    world: int
    #: The world-map slot the level plays in (``StageMap.slot_of``), which
    #: ``!RAM_YI_Level_CurrentLevelFromMapLo`` holds through play.
    slot: int
    seed: int
    levels: tuple[HeldLevel, ...]
    #: The exit cell the run enters at; ``None`` enters where the canvas's
    #: load does.
    start: tuple[int, int] | None
    #: The patch set the run plays the built ROM with: headerless ROM offset,
    #: or an offset into the MSU-1 data file
    #: (:data:`~shiny_egg.preview.DATA_FILE`), to the bytes shown there.
    #: Empty plays the built ROM.
    patches: Mapping[int, bytes] = field(default_factory=dict)
    #: Entered as the cartridge enters it, without the entry's short cuts
    #: (Test > Clean Test Level).
    clean: bool = False
    loadout: Loadout = NO_LOADOUT

    @property
    def level(self) -> int:
        """The tested level's level-data ID."""
        return self.levels[0].level


@dataclass(frozen=True)
class MapRun:
    """What Test > Test World Map asks: the world map with worlds 1 to
    ``worlds`` open, every stage, Extra and bonus in them, and every level it
    carries as held, so a level chosen on the map loads as held and plays
    with the map's egg throwing and pause items."""

    #: The world the map opens on, one of the unlocked.
    world: int
    worlds: int
    levels: tuple[HeldLevel, ...]
    #: The patch set shown over the built ROM, as :attr:`Run.patches`.
    patches: Mapping[int, bytes] = field(default_factory=dict)
    #: Eggs thrown Hasty rather than Patient, as :attr:`Loadout.hasty`.
    hasty: bool = False
    #: The pause screen's items, as :attr:`Loadout.items`.
    items: tuple[int, ...] = NO_ITEMS


@dataclass(frozen=True)
class TitleRun:
    """What Test Title Screen asks: World ``world``'s title, or with
    ``cleared`` the island after World ``world`` is cleared, and every level
    it carries as held, so a level played after Start loads as held
    (``docs/yi/title-screen.md`` is what each shows)."""

    world: int
    #: The island after ``world`` is cleared, not its title.
    cleared: bool = False
    #: The stars of worlds 1 to this count on the logo.
    stars: int = 0
    #: World 6's title with 6-8 cleared: a flag on Bowser's castle.
    final_cleared: bool = False
    levels: tuple[HeldLevel, ...] = ()
    #: The patch set shown over the built ROM, as :attr:`Run.patches`.
    patches: Mapping[int, bytes] = field(default_factory=dict)


@dataclass(frozen=True)
class RomRun:
    """What Test > Test ROM asks: the built ROM from power-on, nothing
    entered, every level it carries as held, so a level played loads as
    held."""

    levels: tuple[HeldLevel, ...] = ()
    #: The patch set shown over the built ROM, as :attr:`Run.patches`.
    patches: Mapping[int, bytes] = field(default_factory=dict)


@dataclass(frozen=True)
class Entry:
    """What entering a run cost and where it left the game."""

    #: Seconds from the request to the run going, in the child.
    duration: float
    #: Whether the run was restored from a kept state rather than entered.
    reused: bool
    #: ``!RAM_YI_Global_CurrentGameMode`` once the run goes.
    game_mode: int


@dataclass(frozen=True)
class Pumped:
    """One turn of the pump: the run's status, and a picture when one newer
    than the turn's ``seen`` was drawn within the wait."""

    #: The number of the newest picture; it moves only when the picture
    #: changes.
    sequence: int
    #: Frames the emulator has finished since the session opened, identical
    #: pictures included: its rate is the emulator's health.
    presented: int
    paused: bool
    game_mode: int
    width: int = 0
    height: int = 0
    #: ``width * height`` little-endian ``0xAARRGGBB`` words, which is Qt's
    #: ``Format_RGB32``; ``None`` on a heartbeat.
    pixels: bytes | None = None
    #: Frames the run finished without the game's loop going around, since
    #: it began: its lag.
    lag: int = 0
    #: With a picture, or while paused, the memory the turn asked for
    #: (:data:`Read`), read as it showed; else empty.
    reads: tuple[bytes, ...] = ()
    #: With the reads, when the turn asked for it: the SuperFX as the last
    #: frame ended, or where it stands while paused.
    superfx: SuperFX | None = None


#: A range of memory a pump reads with each new picture: the memory
#: (``wram``, ``gsuram``), the offset into it and the length.
type Read = tuple[str, int, int]
