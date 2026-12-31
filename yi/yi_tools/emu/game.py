"""Yoshi's Island on a :class:`~yi_tools.emu.core.MesenCore`: reaching known states.

Everything here is a frame-counted run from power-on, so it lands on the same
machine state every time; nothing waits on the wall clock. Work RAM addresses
are offsets into ``wram`` (``$7E:0118`` is ``0x0118``), read from the
``!RAM_YI_*`` defines of ``yi/src/YI/Memory/`` by :mod:`yi_tools.emu.ram`.
"""

from __future__ import annotations

import re
from collections.abc import Generator, Sequence
from dataclasses import dataclass

from yi_tools.emu import objects, ram
from yi_tools.emu.core import MesenCore
from yi_tools.emu.structs import CpuState, MemoryType
from yi_tools.level_data import SLOTS_PER_WORLD, WORLDS
from yi_tools.rom_map import LOROM_BANK, bus_address, rom_offset
from yi_tools.symbols import SymbolTable
from yi_tools.symbols_memory import GSU_WINDOW, WRAM_BANK

#: What ``CODE_run_current_gamemode`` dispatches on.
GAME_MODE = ram.wram("RAM_YI_Global_CurrentGameMode")
#: The world, times two.
CURRENT_WORLD = ram.wram("RAM_YI_Level_CurrentWorldLo")
#: The world-map slot ("translevel").
LEVEL_FROM_MAP = ram.wram("RAM_YI_Level_CurrentLevelFromMapLo")
#: Where the level fade-in takes the entrance from; zero is the map's
#: entrance record.
ENTRANCE_TYPE = ram.wram("RAM_YI_Level_EntranceTypeLo")

#: Game modes this module waits for, by their ``DATA_game_mode_pointers`` entry.
MODE_INTRO_CUTSCENE = 0x07  # CODE_gm07_cutscene, the "long, long time ago" storybook
MODE_TITLE = 0x0A  # CODE_gm_fade_to_title_screen, then the title runs in it
MODE_LEVEL_FADE_IN = 0x0C  # CODE_gm0c_level_fadein_and_name
MODE_LEVEL_LOADED = 0x0D  # CODE_gm0d_level_fadein_post_pipe_or_door
MODE_RUN_LEVEL = 0x0F  # CODE_gm0f_run_level
MODE_PREPARE_OVERWORLD = 0x20  # CODE_gm20_prepare_overworld
MODE_OVERWORLD = 0x22  # CODE_gm22_overworld

#: The offset of the exit record in use.
SCREEN_EXIT = ram.wram("RAM_YI_Level_CurrentScreenExitLo")
#: Four bytes per screen: destination level, X, Y, the player state on
#: arrival.
SCREEN_EXIT_TABLE = ram.wram("RAM_YI_Level_ScreenExitTable")
#: ``CODE_02A4CB``: what the door and pipe states end in. Entered with a
#: 16-bit A holding the exit record's offset, it asks for the level fade.
TAKE_SCREEN_EXIT = 0x02A4CB
#: The player's position in pixels, words of ``gsuram``: an exit's arrival
#: writes its cell times 16 (``CODE_set_player_entrance_from_exit``).
PLAYER_X = ram.gsuram("EXRAM_YI_Player_XPosLo")
PLAYER_Y = ram.gsuram("EXRAM_YI_Player_YPosLo")
#: The arrival's iris (``CODE_gm0d_level_fadein_post_pipe_or_door``): its
#: stage, and the progress it steps by 8 a frame to past ``$0100`` per stage.
IRIS_STAGE = ram.wram("RAM_YI_Level_ArrivalIrisStageLo")
TRANSITION_PROGRESS = ram.wram("RAM_YI_Level_TransitionProgressLo")
#: The iris one step from done: its last stage, its last step.
IRIS_LAST_STAGE = 1
IRIS_LAST_STEP = 0x0100 - 8

#: Frames from power-on to the intro cutscene, with room to spare.
BOOT_FRAMES = 600
#: Frames a level load may take, from the map to control.
LEVEL_FRAMES = 1200


def game_mode(core: MesenCore) -> int:
    return core.read_byte(MemoryType.SNES_WORK_RAM, GAME_MODE)


def set_game_mode(core: MesenCore, mode: int) -> None:
    core.write(MemoryType.SNES_WORK_RAM, GAME_MODE, bytes((mode,)))


def wait_for_mode(core: MesenCore, mode: int, max_frames: int) -> int:
    """Run until a frame ends with the game mode at ``mode``; return the
    frames run. Raises once ``max_frames`` have run without it.

    The core runs freely to each write of the game mode, which is some six
    times faster than stopping it at every frame to look, and lands on the
    same frame boundary.
    """
    return run_out(waiting_for_mode(core, mode, max_frames))


def waiting_for_mode(
    core: MesenCore, mode: int, max_frames: int, step_frames: int | None = None
) -> Generator[None, None, int]:
    """:func:`wait_for_mode` in steps: it yields at a frame boundary at
    least every ``step_frames`` frames (by default only after each write of
    the game mode), so a caller may stop there, keep the machine as a
    savestate, and go on later from it restored. A step is a stop and
    nothing else: the machine it runs is the one an unstepped wait runs."""
    first = core.frame
    step = max_frames if step_frames is None else step_frames
    while game_mode(core) != mode:
        left = max_frames - (core.frame - first)
        run = min(left, step)
        written = run > 0 and core.run_to_write("wram", GAME_MODE, 1, run) is not None
        if not written and run == left:
            raise TimeoutError(
                f"game mode ${mode:02X} was not reached within {max_frames} "
                f"frames (at frame {core.frame})"
            )
        if written:
            core.run_frames(1)
        yield
    return core.frame - first


def run_out[T](steps: Generator[None, None, T]) -> T:
    """Run a stepped route (:func:`waiting_for_mode`) to its end without
    stopping; what it returns."""
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def set_world(core: MesenCore, world: int) -> None:
    """Make ``world`` (1 to 6) the current one: what the level load picks
    world 6's BG1 graphics and colors by."""
    if not 1 <= world <= WORLDS:
        raise ValueError(f"there is no world {world}")
    core.write_word(MemoryType.SNES_WORK_RAM, CURRENT_WORLD, (world - 1) * 2)


def set_slot(core: MesenCore, slot: int) -> None:
    """Make world-map ``slot`` the current one (:data:`LEVEL_FROM_MAP`): what
    a level's tutorials, Message Boxes, restart after a death and goal read
    as its stage."""
    if not 0 <= slot < SLOTS_PER_WORLD * WORLDS:
        raise ValueError(f"there is no world-map slot {slot}")
    core.write_word(MemoryType.SNES_WORK_RAM, LEVEL_FROM_MAP, slot)


def boot(core: MesenCore) -> int:
    """From power-on, run to the first frame of the intro cutscene (game mode
    ``$07``), the earliest point every route below starts from. Returns the
    frame it stopped on."""
    wait_for_mode(core, MODE_INTRO_CUTSCENE, BOOT_FRAMES)
    return core.frame


def boot_to_title(core: MesenCore) -> int:
    """From power-on, press Start through the intro and run to the title
    screen (game mode ``$0A``, the fade-in included). Returns the frame."""
    boot(core)
    core.set_buttons("start")
    core.run_frames(2)
    core.set_buttons()
    wait_for_mode(core, MODE_TITLE, BOOT_FRAMES)
    return core.frame


# -- the pause screen's items ------------------------------------------------------

#: The pause screen's items, a byte each. No run's route passes through what
#: else writes them: the save file's load (``CODE_1081B5``), an item won
#: (``CODE_109C80``) and the pause screen itself.
PAUSE_ITEMS = ram.wram("RAM_YI_Level_PauseMenuItemInventory")
#: Items the pause screen holds: ``CODE_109C80`` drops the oldest for one more.
PAUSE_ITEM_SLOTS = 27
#: The items' IDs in order, ``!Define_YI_ItemID_10Star`` to ``_RedMelon``.
PAUSE_ITEM_IDS = range(1, 10)
#: A count of each item, in ID order: none.
NO_PAUSE_ITEMS = (0,) * len(PAUSE_ITEM_IDS)


def pause_items(counts: Sequence[int]) -> bytes:
    """The pause screen's slots holding ``counts`` of each item, a count for
    each of :data:`PAUSE_ITEM_IDS`: packed from the front in that order, the
    rest free."""
    if len(counts) != len(PAUSE_ITEM_IDS):
        raise ValueError(
            f"{len(counts)} counts of pause items: there are "
            f"{len(PAUSE_ITEM_IDS)} kinds"
        )
    if min(counts) < 0 or sum(counts) > PAUSE_ITEM_SLOTS:
        raise ValueError(
            f"pause items {', '.join(map(str, counts))}: the pause screen holds "
            f"at most {PAUSE_ITEM_SLOTS} items"
        )
    held = b"".join(
        bytes((item,)) * count
        for item, count in zip(PAUSE_ITEM_IDS, counts, strict=True)
    )
    return held.ljust(PAUSE_ITEM_SLOTS, b"\x00")


# -- the routes ------------------------------------------------------------------

#: The world-map slot a run enters its base level from: 1-1's.
BASE_SLOT = 0


@dataclass(frozen=True)
class Write:
    """A route's write of ``data`` at offset ``address`` of ``memory``, work
    RAM or the SuperFX's (``gsuram``)."""

    address: int
    data: bytes
    memory: str = "wram"


@dataclass(frozen=True)
class Wait:
    """A route's wait until a frame ends in game mode ``mode``, for at most
    ``frames`` frames (:func:`waiting_for_mode`)."""

    mode: int
    frames: int


#: A route: its steps in order, which :func:`taking` runs in a core and an
#: external emulator's harness runs as a program.
type Route = tuple[Write | Wait, ...]

#: From power-on to the first frame of the intro cutscene, where every route
#: below starts.
BOOTING: Route = (Wait(MODE_INTRO_CUTSCENE, BOOT_FRAMES),)


def level_route(slot: int) -> Route:
    """From power-on into the level at world-map ``slot``, until the player
    has control (game mode ``$0F``).

    The route is the overworld's: from the intro cutscene, prepare the world
    map; once the map is running, set the slot and ask for the level fade-in,
    as selecting the level on the map does, in the slot's world. A slot is
    not a level ID: the slot indexes ``DATA_level_entrance_indexes``, whose
    record names the level."""
    return (*BOOTING, *_map_route(slot), *entry_route(slot))


def entry_route(slot: int) -> Route:
    """From the running world map or a running level into the level at
    world-map ``slot`` as selecting it on the map does, the level intro
    included, until the player has control."""
    return (
        Write(LEVEL_FROM_MAP, bytes((slot, 0))),
        Write(ENTRANCE_TYPE, bytes(4)),
        Write(GAME_MODE, bytes((MODE_LEVEL_FADE_IN,))),
        Wait(MODE_RUN_LEVEL, LEVEL_FRAMES),
    )


def map_route(world: int, worlds: int, hasty: bool, items: Sequence[int]) -> Route:
    """From the intro cutscene or a running level onto the world map on
    ``world``'s first slot with worlds 1 to ``worlds`` unlocked
    (:func:`map_unlocks`), eggs thrown Hasty when ``hasty``, else Patient
    (:data:`EGG_THROW`), and the pause screen holding ``items``
    (:func:`pause_items`), until the map is running (game mode ``$22``)."""
    return (
        *(Write(offset, data) for offset, data in map_unlocks(worlds)),
        *_held_writes(hasty, items),
        *_map_route((world - 1) * SLOTS_PER_WORLD),
    )


def run_writes(
    eggs: int, keys: int, no_tutorials: bool, hasty: bool, items: Sequence[int]
) -> tuple[Write, ...]:
    """What a level's run starts with, written any time before the level's
    player setup, the object loader's return included: ``eggs`` green eggs
    and ``keys`` keys following Yoshi (:func:`inventory`), eggs thrown Hasty
    when ``hasty``, else Patient, the pause screen holding ``items``, and
    every automatic tutorial message counted as shown when
    ``no_tutorials``."""
    shown = (Write(TUTORIAL_FLAGS, TUTORIALS_SHOWN),) if no_tutorials else ()
    return (
        Write(INVENTORY, inventory(eggs, keys)),
        *_held_writes(hasty, items),
        *shown,
    )


def _held_writes(hasty: bool, items: Sequence[int]) -> tuple[Write, ...]:
    """The egg throwing and the pause screen's items, which a level's run and
    the world map's both hold from here on."""
    return (
        Write(EGG_THROW, egg_throw(hasty), "gsuram"),
        Write(PAUSE_ITEMS, pause_items(items)),
    )


def _map_route(slot: int) -> Route:
    """Prepare the world map on ``slot`` in its world, and wait for it to
    run."""
    world = slot // SLOTS_PER_WORLD + 1
    if not 1 <= world <= WORLDS:
        raise ValueError(f"there is no world {world}")
    return (
        Write(CURRENT_WORLD, ((world - 1) * 2).to_bytes(2, "little")),
        Write(LEVEL_FROM_MAP, bytes((slot, 0))),
        Write(ENTRANCE_TYPE, bytes(4)),
        Write(GAME_MODE, bytes((MODE_PREPARE_OVERWORLD,))),
        Wait(MODE_OVERWORLD, LEVEL_FRAMES),
    )


def taking(
    core: MesenCore, route: Route, step_frames: int | None = None
) -> Generator[None, None, int]:
    """``route`` run in ``core``, in steps of at most ``step_frames`` frames
    (:func:`waiting_for_mode`); the frame it ends on."""
    for step in route:
        if isinstance(step, Wait):
            yield from waiting_for_mode(core, step.mode, step.frames, step_frames)
        else:
            core.write(step.memory, step.address, step.data)
    return core.frame


def enter_level(core: MesenCore, slot: int) -> int:
    """From power-on, enter the level at world-map ``slot``
    (:func:`level_route`). Returns the frame."""
    return run_out(entering_level(core, slot))


def entering_level(
    core: MesenCore, slot: int, step_frames: int | None = None
) -> Generator[None, None, int]:
    """:func:`enter_level` in steps of at most ``step_frames`` frames
    (:func:`waiting_for_mode`)."""
    return (yield from taking(core, level_route(slot), step_frames))


# -- the world map unlocked ------------------------------------------------------

#: One byte a slot, ``world × 12 + place``: 0 closed, ``$80`` open, 1 cleared.
CLEAR_FLAGS = ram.wram("RAM_YI_Map_LevelClearFlags")
#: One byte a slot: the panel's tile for the place, ``place + 1``, with bit 7
#: while the place is open and not cleared. ``CODE_gm20_prepare_overworld``
#: hides places 8 and 9, the Extra and the bonus, unless they hold ``$09 $0A``.
MAP_TILES = ram.wram("RAM_YI_Map_MapTileGraphics")
#: An open slot, not cleared: its first clear plays nothing on the map, where
#: a cleared slot's clear with a better score plays the high score's
#: sequence (game modes ``$25``, ``$26``).
OPEN = 0x80
#: An unlocked world's panel tiles: places 0-7 as the map's preparation
#: derives them for open slots, then the Extra, the bonus, the score and the
#: controls.
_OPEN_TILES = bytes(OPEN | place for place in range(1, 9)) + b"\x09\x0a\x0b\x0c"
#: A closed world's, as a new game leaves them (``CODE_179845``).
_CLOSED_TILES = bytes(8) + b"\xf0\xf0\x0b\x0c"


def map_unlocks(worlds: int) -> tuple[tuple[int, bytes], ...]:
    """What unlocks worlds 1 to ``worlds`` and closes the rest, written into
    work RAM before the map is prepared: each unlocked world's twelve slots
    open and its panel tiles shown, the Extra and the bonus with them; each
    closed world's slots closed, so the map's world tabs pass it by. As
    ``(offset, bytes)`` pairs."""
    if not 1 <= worlds <= WORLDS:
        raise ValueError(
            f"{worlds} worlds cannot be unlocked: the worlds are 1 to {WORLDS}"
        )
    flags = b"".join(
        bytes((OPEN if world <= worlds else 0,)) * SLOTS_PER_WORLD
        for world in range(1, WORLDS + 1)
    )
    tiles = b"".join(
        _OPEN_TILES if world <= worlds else _CLOSED_TILES
        for world in range(1, WORLDS + 1)
    )
    return ((CLEAR_FLAGS, flags), (MAP_TILES, tiles))


def enter_map(
    core: MesenCore,
    world: int,
    worlds: int,
    hasty: bool = False,
    items: Sequence[int] = NO_PAUSE_ITEMS,
) -> int:
    """From the intro cutscene or a running level, open the world map on
    ``world``'s first slot with worlds 1 to ``worlds`` unlocked
    (:func:`map_unlocks`), eggs thrown Hasty when ``hasty`` and the pause
    screen holding ``items`` (:func:`map_route`), and run until the map is
    running (game mode ``$22``). Returns the frame.

    The map plays nothing on arrival, and a clear on it opens nothing new,
    so no walk, world change or high score's sequence follows one."""
    if not 1 <= world <= worlds:
        raise ValueError(f"world {world} is not one of the {worlds} unlocked")
    return run_out(taking(core, map_route(world, worlds, hasty, items)))


# -- the title screen --------------------------------------------------------------

#: Why the title loads (``docs/yi/title-screen.md``, "Which version shows"):
#: the title itself, or a world's end.
TITLE_REASON = ram.wram("RAM_YI_TitleScreen_Reason")
REASON_TITLE = 0x00
REASON_WORLD_CLEARED = 0xFF
#: Bit 7 makes the title's load ask for its song (``CODE_1785FC``).
TITLE_SONG = ram.wram("RAM_YI_Cutscene_TitleSong")
ASK_TITLE_SONG = 0x80
#: Whether the final world is open: the night island and its song.
FINAL_WORLD_OPEN = ram.wram("RAM_YI_Level_FinalWorldUnlockedFlagLo")
#: The fade's direction, which the island's fade-in reads: 0 fades in.
FADE_DIRECTION = ram.wram("RAM_YI_Global_FadeInOutMode")
#: Yoshi's height over the island as the load places him.
TITLE_YOSHI_HEIGHT = ram.gsuram("EXRAM_YI_TitleScreen_YoshiHeightLo")
#: The save data the title's load reads (``CODE_gm_load_title_screen``):
#: the file last used, and that file's last level beaten and high scores, a
#: byte a map slot with bit 7 for cleared. The route uses file 1.
SAVE_FILE = ram.gsuram("EXRAM_YI_Global_CurrentSaveFileIndexLo")
LAST_LEVEL_BEATEN = ram.gsuram("EXRAM_YI_Global_SaveFile1_LastLevelBeaten")
SAVED_SCORES = ram.gsuram("EXRAM_YI_Global_SaveFile1_LevelHighScores")
#: A world's Extra, whose score of ``!Define_YI_Title_StarScore`` or more
#: stamps its star (``CODE_1782CB``), and 6-8, whose bit 7 flags Bowser's
#: castle (``DATA_save_data_6_8_ptr``): places in a world's twelve slots.
EXTRA_PLACE = 8
LAST_PLACE = 7
#: The best score, at least any star score the logo's define can ask.
TOP_SCORE = 100
SAVED_CLEARED = 0x80
#: ``!Define_YI_WorldID_FinalCutscene``: the world after 6-8, as
#: ``CODE_gm17_final_cinema_sequence`` writes it.
WORLD_FINAL_CUTSCENE = 0x0C
#: Game modes the title passes through: the fade ``CODE_17A9DE`` asks for
#: (``!Define_YI_GameMode08``), then ``$09`` loads the title and ``$0A`` runs
#: it; after Bowser the final cinema goes on to ``$18``, the same load, and
#: ``$19``, the same run.
MODE_FADE_TO_TITLE = 0x08
MODE_LOAD_FINAL_ISLAND = 0x18
MODE_FINAL_ISLAND = 0x19
#: Frames the way to the title may take, with room to spare.
TITLE_FRAMES = 300


def title_route(
    world: int, cleared: bool = False, stars: int = 0, final_cleared: bool = False
) -> Route:
    """From the intro cutscene to World ``world``'s title, or with
    ``cleared`` to the island after World ``world`` is cleared, until it runs
    (game mode ``$0A``, or ``$19`` after World 6).

    The title takes its world from the save file last used: the route makes
    that file 1 and writes its last level beaten in ``world``, the Extras of
    worlds 1 to ``stars`` at :data:`TOP_SCORE` and the rest at 0, and 6-8
    cleared with ``final_cleared`` (World 6 only) and not without; then asks
    for the title's song and fades to the title as the opening's Start does.
    The island after a world is cleared is written as ``CODE_17A9DE`` leaves
    it for worlds 1 to 5 and ``CODE_gm17_final_cinema_sequence`` for World 6,
    Yoshi at height 0. From a running level the screens are the same, but the
    title's song is not in the sound CPU's memory there, and the level's
    plays on."""
    if not 1 <= world <= WORLDS:
        raise ValueError(f"there is no world {world}")
    if not 0 <= stars <= WORLDS:
        raise ValueError(f"{stars} stars: a title shows 0 to {WORLDS}")
    if cleared and (stars or final_cleared):
        raise ValueError(
            "the island after a world is cleared shows neither the stars nor 6-8 "
            "cleared"
        )
    if final_cleared and world != WORLDS:
        raise ValueError(f"6-8 cleared shows on World 6's title, not World {world}'s")
    if cleared:
        return _cleared_route(world)
    scores = tuple(
        Write(
            SAVED_SCORES + (shown - 1) * SLOTS_PER_WORLD + EXTRA_PLACE,
            bytes((TOP_SCORE if shown <= stars else 0,)),
            "gsuram",
        )
        for shown in range(1, WORLDS + 1)
    )
    return (
        Write(SAVE_FILE, bytes(2), "gsuram"),
        Write(LAST_LEVEL_BEATEN, bytes(((world - 1) * SLOTS_PER_WORLD,)), "gsuram"),
        *scores,
        Write(
            SAVED_SCORES + (WORLDS - 1) * SLOTS_PER_WORLD + LAST_PLACE,
            bytes((SAVED_CLEARED if final_cleared else 0,)),
            "gsuram",
        ),
        Write(TITLE_SONG, bytes((ASK_TITLE_SONG,))),
        Write(TITLE_REASON, bytes((REASON_TITLE,))),
        Write(GAME_MODE, bytes((MODE_FADE_TO_TITLE,))),
        Wait(MODE_TITLE, TITLE_FRAMES),
    )


def _cleared_route(world: int) -> Route:
    """The island after World ``world`` is cleared, from the fade on."""
    height = Write(TITLE_YOSHI_HEIGHT, bytes(2), "gsuram")
    reason = Write(TITLE_REASON, bytes((REASON_WORLD_CLEARED,)))
    if world == WORLDS:
        return (
            height,
            reason,
            Write(CURRENT_WORLD, WORLD_FINAL_CUTSCENE.to_bytes(2, "little")),
            Write(FINAL_WORLD_OPEN, (1).to_bytes(2, "little")),
            Write(FADE_DIRECTION, bytes(1)),
            Write(GAME_MODE, bytes((MODE_LOAD_FINAL_ISLAND,))),
            Wait(MODE_FINAL_ISLAND, TITLE_FRAMES),
        )
    return (
        height,
        reason,
        # The world advanced to the next, whose first slot opens.
        Write(CURRENT_WORLD, (world * 2).to_bytes(2, "little")),
        Write(CLEAR_FLAGS + world * SLOTS_PER_WORLD, bytes((OPEN,))),
        Write(FINAL_WORLD_OPEN, bytes(2)),
        Write(GAME_MODE, bytes((MODE_FADE_TO_TITLE,))),
        Wait(MODE_TITLE, TITLE_FRAMES),
    )


def enter_title(
    core: MesenCore,
    world: int,
    cleared: bool = False,
    stars: int = 0,
    final_cleared: bool = False,
) -> int:
    """From the intro cutscene, run :func:`title_route` until the title or
    the island runs. Returns the frame."""
    return run_out(taking(core, title_route(world, cleared, stars, final_cleared)))


# -- the egg inventory -------------------------------------------------------------

#: The inventory carried into the next level: its bytes used (two an item),
#: then a word an item, the sprite ID. ``CODE_take_screen_exit`` and the
#: victory save Yoshi's trail into it; the level's player setup
#: (``CODE_restore_egg_inventory``) spawns each item onto the trail after the
#: object load, and empties it.
INVENTORY = ram.wram("RAM_YI_Level_BetweenLevelEggInventoryBytesUsedLo")
#: Items the trail holds: ``CODE_03BEB9`` drops the oldest for a seventh.
INVENTORY_SLOTS = 6
#: ``!Define_YI_NorSpr025_GreenEgg`` and ``!Define_YI_NorSpr027_Key``.
GREEN_EGG = 0x25
KEY = 0x27


def inventory(eggs: int, keys: int) -> bytes:
    """The carried inventory of ``eggs`` green eggs and ``keys`` keys, the
    keys last: the top of the trail, which a locked door reads."""
    if eggs < 0 or keys < 0 or eggs + keys > INVENTORY_SLOTS:
        raise ValueError(
            f"{eggs} eggs and {keys} keys: Yoshi carries at most "
            f"{INVENTORY_SLOTS} items"
        )
    items = (GREEN_EGG,) * eggs + (KEY,) * keys
    return b"".join(value.to_bytes(2, "little") for value in (2 * len(items), *items))


def carry(core: MesenCore, eggs: int, keys: int) -> None:
    """Have the level being loaded start with ``eggs`` green eggs and
    ``keys`` keys following Yoshi: written over the carried inventory any
    time before the level's player setup, the object loader's return
    included."""
    core.write(MemoryType.SNES_WORK_RAM, INVENTORY, inventory(eggs, keys))


# -- the tutorial messages ---------------------------------------------------------

#: Which automatic tutorial messages have been shown: each writer shows its
#: message only while its bit is clear, then sets it. Only the save file's
#: load writes the byte otherwise (``CODE_load_save_file``), which no run's
#: route passes through.
TUTORIAL_FLAGS = ram.wram("RAM_YI_Level_TutorialMessageFlagsLo")
#: ``!Define_YI_TutorialMessage_FirstMidpoint``, ``_FirstFlower`` and
#: ``_BabyMarioLost``: the byte's only bits.
TUTORIALS_SHOWN = bytes((0x20 | 0x40 | 0x80,))


def skip_tutorials(core: MesenCore) -> None:
    """Have every automatic tutorial message count as shown, so none is:
    written any time before play, and held from then on."""
    core.write(MemoryType.SNES_WORK_RAM, TUTORIAL_FLAGS, TUTORIALS_SHOWN)


# -- how eggs are thrown -----------------------------------------------------------

#: How Yoshi throws an egg, a word: :data:`PATIENT` or :data:`HASTY`. Only a
#: saved file's load (``CODE_load_save_file``), the world map's controls
#: panel (``CODE_17EDDF``) and a message box (``CODE_09B9CE``) write it, and
#: no run's route passes through any of them.
EGG_THROW = ram.gsuram("EXRAM_YI_Global_EggThrowSetting")
#: A press of A shows the aiming cursor, and another throws.
PATIENT = 0
#: A held shows the cursor, and its release throws.
HASTY = 2


def egg_throw(hasty: bool) -> bytes:
    """The word :data:`EGG_THROW` holds for Hasty, or for Patient."""
    return (HASTY if hasty else PATIENT).to_bytes(2, "little")


# -- the debug body ----------------------------------------------------------------

#: The player's normal state, whose first instruction is the release
#: build's switch over the debug body after it: a ``BRA`` past it
#: (``!Define_YI_Global_EnableDebugFeatures`` false), two ``NOP`` with the
#: debug features assembled. The body is the warp to a fort's or castle's
#: boss room (``ADDR_04F600``) and the free movement (``ADDR_04F718``).
DEBUG_SWITCH = "CODE_player_state_00_normal"
#: ``BRA``, the switch's opcode in the release build, and ``NOP``, in a
#: build with the debug features.
BRA = 0x80
NOP = 0xEA
#: The ``BRA``'s operand that falls into the body: a branch of zero bytes.
DEBUG_SWITCH_ON = b"\x00"


# -- a running level's debug controls ----------------------------------------------

#: Yoshi's trail as it is played: its bytes used (two an item), then each
#: item's sprite slot, oldest first and the keys on top.
TRAIL = ram.gsuram("EXRAM_YI_Level_EggInventorySizeLo")
TRAIL_SLOTS = ram.gsuram("EXRAM_YI_Level_EggInventoryIndices")
#: Per sprite slot: its ID, its position in pixels and its OAM attribute.
SPRITE_ID = ram.gsuram("EXRAM_YI_Level_NorSpr_SpriteID")
SPRITE_X = ram.gsuram("EXRAM_YI_Level_NorSpr_XPosLo")
SPRITE_Y = ram.gsuram("EXRAM_YI_Level_NorSpr_YPosLo")
SPRITE_OAM = ram.gsuram("EXRAM_YI_Level_NorSpr_OAMFlipPaletteFlags")
#: Yoshi's OAM priority, which an item joining his trail takes.
PLAYER_PRIORITY = ram.gsuram("EXRAM_YI_Player_OAMPriorityLo")
#: The sprite code's direct page (``CODE_handle_sprites``), the SuperFX RAM
#: through the 65816's window: the slot in hand is at ``$12`` of it.
SPRITE_SLOT = ram.gsuram("EXRAM_YI_Global_CurrentSpriteSlotLo")
SPRITE_DIRECT_PAGE = GSU_WINDOW + SPRITE_SLOT - 0x12
#: What ``CODE_restore_egg_inventory`` calls for each item: a sprite made
#: alive in a free slot, its Init skipped; and the trail taking it on.
SPAWN_ALIVE = "CODE_spawn_sprite_active"
JOIN_TRAIL = "CODE_03BEB9"
#: The bits of the OAM attribute an item keeps; Yoshi's priority fills the rest.
_ITEM_OAM_KEPT = 0x00CF
#: ``P`` for both calls, as that routine makes them: a 16-bit A, an 8-bit X
#: and Y. A spawn answers with the carry set when it found a slot.
SPRITE_P = 0x10
CARRY = 0x01


#: Frames :func:`to_quiet_frame_end` runs at most: a lag frame's work runs
#: into the next frame, never through several.
QUIET_FRAMES = 8


def to_quiet_frame_end(core: MesenCore) -> None:
    """Run to the next frame boundary at which the SuperFX is stopped: the
    game's work for the frame is done there, but a lag frame's, and the
    65816 may write the SuperFX's RAM, which it cannot while a job runs."""
    for _ in range(QUIET_FRAMES):
        core.run_frames(1)
        if not core.gsu_state().sfr.running:
            return
    raise TimeoutError(f"the SuperFX ran through {QUIET_FRAMES} frame boundaries")


def trail(core: MesenCore) -> tuple[int, ...]:
    """The sprite IDs on Yoshi's trail in a running level, oldest first."""
    used = core.read_word("gsuram", TRAIL)
    slots = core.read("gsuram", TRAIL_SLOTS, used)
    return tuple(
        core.read_word(
            "gsuram", SPRITE_ID + int.from_bytes(slots[at : at + 2], "little")
        )
        for at in range(0, used, 2)
    )


def give(core: MesenCore, symbols: SymbolTable, item: int) -> bool:
    """Put one more ``item`` (:data:`GREEN_EGG` or :data:`KEY`) on Yoshi's
    trail where he stands, the way ``CODE_restore_egg_inventory`` puts each
    carried item there: spawned alive (:data:`SPAWN_ALIVE`), placed under
    Yoshi with his priority, and joined to the trail (:data:`JOIN_TRAIL`),
    which plays its sound and keeps the keys on top. ``False`` when no sprite
    slot is free.

    On a core halted in a running level where :func:`to_quiet_frame_end`
    leaves it. A trail of six already is the caller's to refuse: joining a
    seventh drops the oldest."""
    # The data bank both routines run with under CODE_handle_sprites.
    bank = symbols.names[SPAWN_ALIVE] >> 16
    spawned = core.call(
        symbols.names[SPAWN_ALIVE],
        a=item,
        p=SPRITE_P,
        d=SPRITE_DIRECT_PAGE,
        dbr=bank,
    )
    if not spawned.ps & CARRY:
        return False
    slot = spawned.y & 0xFF
    core.write_word("gsuram", SPRITE_X + slot, core.read_word("gsuram", PLAYER_X))
    core.write_word("gsuram", SPRITE_Y + slot, core.read_word("gsuram", PLAYER_Y) + 16)
    oam = core.read_word("gsuram", SPRITE_OAM + slot) & _ITEM_OAM_KEPT
    priority = core.read_word("gsuram", PLAYER_PRIORITY)
    core.write_word("gsuram", SPRITE_OAM + slot, oam | priority)
    core.write_word("gsuram", SPRITE_SLOT, slot)
    core.call(
        symbols.names[JOIN_TRAIL],
        x=slot,
        p=SPRITE_P,
        d=SPRITE_DIRECT_PAGE,
        dbr=bank,
    )
    return True


#: The star counter, in tenths of a star.
STARS = ram.wram("RAM_YI_Level_StarTimerLo")
#: Thirty stars: ``!Define_YI_Level_SoftMaxStarTimerThreshold``, the most a
#: ring or an item adds up to.
FULL_STARS = 300


def fill_stars(core: MesenCore) -> None:
    """Set the star counter to thirty: the game's next frame draws it."""
    core.write_word("wram", STARS, FULL_STARS)


#: What ``CODE_player_hit`` refuses a hit for while it is not zero, and what
#: a hit sets it to. The game counts it down each frame (``CODE_04DE5F``).
INVINCIBILITY = ram.gsuram("EXRAM_YI_Player_InvincibilityTimerLo")
#: Held at least this, Yoshi is not hurt by a sprite and does not blink:
#: his draw skips frames by the timer's sixteens, and ``DATA_04FA4F`` skips
#: none below 32.
UNHURT = 0x1F


def hold_invincible(core: MesenCore) -> None:
    """Keep Yoshi from being hurt for this frame and the next: called at
    each frame's end while the level runs. A larger value the game set is
    left to count down."""
    if core.read_word("gsuram", INVINCIBILITY) < UNHURT:
        core.write_word("gsuram", INVINCIBILITY, UNHURT)


def _leave(core: MesenCore, record: int) -> None:
    """Ask for the exit whose record is at offset ``record`` of the exit
    table, by the game's own routine."""
    if core.read("bus", TAKE_SCREEN_EXIT, 3) != b"\x8d\x8e\x03":
        raise ValueError(f"${TAKE_SCREEN_EXIT:06X} is not CODE_02A4CB in this ROM")
    core.call(TAKE_SCREEN_EXIT, a=record, p=0x00)


def leave_for(core: MesenCore, level: int, x: int, y: int, state: int = 0) -> None:
    """From a running level, ask for an exit to level-data ID ``level`` at
    tile ``(x, y)``, ``state`` the exit's last byte: the record is written as
    the first of the exit table, which the destination's own load replaces."""
    core.write("wram", SCREEN_EXIT_TABLE, bytes((level, x, y, state)))
    _leave(core, 0)


def _arrive(core: MesenCore, until: int) -> int:
    """Run an exit asked for until ``until`` (:func:`take_exit`); the frame."""
    wait_for_mode(core, MODE_LEVEL_FADE_IN, LEVEL_FRAMES)
    wait_for_mode(core, until, LEVEL_FRAMES)
    return core.frame


def take_exit(core: MesenCore, record: int, until: int = MODE_RUN_LEVEL) -> int:
    """From a running level, leave through the screen exit whose record is at
    offset ``record`` of the exit table (four times the screen number), and
    run until the player has control in the destination. Returns the frame.

    The game's own routine does the leaving, so the rest is the cartridge's:
    the fade, the level fade-in entered with ``!RAM_YI_Level_EntranceTypeLo``
    at 1, the arrival. A record whose destination is not a level (a bandit
    minigame) never reaches a running level, and raises.

    ``until`` stops earlier, at a game mode the arrival passes through:
    :data:`MODE_LEVEL_LOADED` is the destination loaded, its graphics in VRAM
    and its header unpacked, with the fade-in still to run.
    """
    _leave(core, record)
    return _arrive(core, until)


def enter_through_exit(
    core: MesenCore,
    level: int,
    x: int,
    y: int,
    state: int = 0,
    until: int = MODE_RUN_LEVEL,
) -> int:
    """From a running level, enter level-data ID ``level`` at tile ``(x, y)``
    as a screen exit would, with ``state`` the exit's last byte (how the
    player arrives). Returns the frame the player has control on, or the
    frame ``until`` is reached on (:func:`take_exit`).

    This reaches the levels no map slot enters (:func:`leave_for`).
    """
    leave_for(core, level, x, y, state)
    return _arrive(core, until)


def exit_to_object_loader(
    core: MesenCore,
    symbols: SymbolTable,
    level: int,
    x: int,
    y: int,
    state: int = 0,
) -> int:
    """:func:`enter_through_exit` as far as the arrival's call of the object
    loader (:data:`objects.STREAM_LOADER`), stopped at its entry with the
    level's graphics, colors and header loaded and its stream not yet read.
    Returns the address the loader returns to.

    ``docs/yi/level-canvas.md`` has what the start's X and Y have touched by
    the loader's return."""
    leave_for(core, level, x, y, state)
    core.run_to(symbols.names[objects.STREAM_LOADER], max_frames=LEVEL_FRAMES)
    return core.long_return()


def place_player(core: MesenCore, x: int, y: int) -> None:
    """Put the player at cell ``(x, y)`` as an exit's arrival does, before
    the level's first frame."""
    core.write_word("gsuram", PLAYER_X, x * 16)
    core.write_word("gsuram", PLAYER_Y, y * 16)


def end_iris(core: MesenCore) -> None:
    """At the first frame of game mode :data:`MODE_LEVEL_LOADED`, bring the
    arrival's iris to its last step: the player has control three frames
    later rather than 67, the picture then the same as after the whole
    iris."""
    core.write_word("wram", IRIS_STAGE, IRIS_LAST_STAGE)
    core.write_word("wram", TRANSITION_PROGRESS, IRIS_LAST_STEP)


#: The instructions that read the PPU's beam counters, and what replaces each:
#: a constant load of the same length, valid with an 8-bit or a 16-bit
#: accumulator. ``count`` is how many of each the cartridge holds.
_BEAM_READS = (
    # LDA.w !REGISTER_HCounter -> LDA #$34 : NOP (16-bit: LDA #$EA34)
    (bytes((0xAD, 0x3C, 0x21)), bytes((0xA9, 0x34, 0xEA)), 5),
    # LDA.l !REGISTER_SoftwareLatchForHVCounter : LSR -> the same with CLC, in
    # CODE_prng: the shift's carry, out of an open-bus read, joins its sum
    (bytes((0xAF, 0x37, 0x21, 0x00, 0x4A)), bytes((0xAF, 0x37, 0x21, 0x00, 0x18)), 1),
    # LDA.l !REGISTER_HCounter -> LDA #$34 : NOP : NOP, in CODE_prng
    (bytes((0xAF, 0x3C, 0x21, 0x00)), bytes((0xA9, 0x34, 0xEA, 0xEA)), 1),
    # ADC.l !REGISTER_VCounter -> ADC #$12 : NOP : NOP, in CODE_prng
    (bytes((0x6F, 0x3D, 0x21, 0x00)), bytes((0x69, 0x12, 0xEA, 0xEA)), 1),
)


def pin_random(core: MesenCore) -> None:
    """Make the game's random numbers independent of timing, until the ROM is
    loaded again: every read of the PPU's beam counters becomes a constant.

    The cartridge seeds its random numbers from where the beam is
    (``CODE_random_number_gen``, ``CODE_prng``, the sprite loop at
    ``CODE_0398C5`` and three more), so two runs that differ by a cycle draw
    different numbers. The mapped ROM is patched in the emulator; the file is
    not. A ROM that does not hold exactly the expected reads is refused.
    """
    rom = core.dump("rom")
    sites: list[tuple[int, bytes]] = []
    for read, constant, count in _BEAM_READS:
        found = _occurrences(rom, read)
        if len(found) != count:
            raise ValueError(
                f"{len(found)} beam-counter reads {read.hex(' ')} in this ROM, "
                f"not {count}: already pinned, or not a build this pin knows"
            )
        sites += [(at, constant) for at in found]
    for at, constant in sites:
        core.write("rom", at, constant)


#: A bank of the image as the 65816 maps it: a routine or a stream the game
#: reads through a pointer stays inside one.
BANK = LOROM_BANK


def free_rom(core: MesenCore) -> tuple[int, int]:
    """:func:`free_room` of the mapped ROM."""
    return free_room(core.dump("rom"))


def free_room(image: bytes) -> tuple[int, int]:
    """The longest run of ``$FF`` in ``image`` that stays inside one bank,
    as ``(image offset, length)``: where a run-time routine or a made level
    stream can go. An image without a ``$FF`` byte raises: a built one has
    free bytes and level streams that end in ``$FF``."""
    best = (0, 0)
    for run in re.finditer(rb"\xff+", image):
        at = run.start()
        while at < run.end():
            end = min(run.end(), (at // BANK + 1) * BANK)
            if end - at > best[1]:
                best = (at, end - at)
            at = end
    if not best[1]:
        raise ValueError("the image has no $FF byte to find free room in")
    return best


#: The level's seed and the generator's state: two words of ``wram`` the game
#: does not use from a running level through a level load.
RANDOM_SEED = 0x2000
RANDOM_STATE = 0x2002
#: How ``CODE_prng`` starts: ``PHP : SEP #$20 : LDA.l``.
_PRNG_ENTRY = bytes((0x08, 0xE2, 0x20, 0xAF))
#: The ``LSR`` of ``CODE_prng``, which :func:`pin_random` makes a ``CLC``.
_PRNG_SHIFT = 7
#: Where the loader has just read a record's three first bytes, in the loop
#: at ``CODE_108BAF``: ``STA.b $1B : LDA.b $15``, with the cell byte in A and
#: its stream offset in Y. The four bytes become a call of the restart.
_RECORD_LOOP = "CODE_108BAF"
_RECORD_READ = bytes((0x85, 0x1B, 0xA5, 0x15))
_RECORD_SEARCH = 0x30
#: Where the loader has read a standard record's size bytes, at
#: ``CODE_108C81``: ``STY.b $99 : LDA.b $15``, with the record's end in Y and
#: its start still in ``$99``. The four bytes become a call of the size mix.
_SIZES_READ_AT = "CODE_108C81"
_SIZES_READ = bytes((0x84, 0x99, 0xA5, 0x15))
_SIZES_SEARCH = 8
_JML, _JSL = 0x5C, 0x22
#: Generator steps after each byte mixed into a record's start.
_MIX_STEPS = 2


def _seeded_prng(base: int) -> tuple[bytes, int, int, int]:
    """The run-time routines, assembled at bus address ``base``, with the
    offsets of the three entries: what ``CODE_prng`` jumps to, what the
    record loop calls, and what a standard record calls once its size bytes
    are read.

    The generator is a 16-bit xorshift (7, 9, 8) over :data:`RANDOM_STATE`
    that returns its new high byte. Like ``CODE_prng``, its entry changes the
    low byte of A and nothing else. The restart and the size mix each do what
    the four bytes they replace did, and leave A and the flags as their
    ``LDA`` does.
    """
    seed, seed_high, low, high = (
        (WRAM_BANK << 16 | offset).to_bytes(3, "little")
        for offset in (RANDOM_SEED, RANDOM_SEED + 1, RANDOM_STATE, RANDOM_STATE + 1)
    )
    lda, eor, sta, adc = b"\xaf", b"\x4f", b"\x8f", b"\x6f"

    def jsr(offset: int) -> bytes:
        return b"\x20" + (base + offset & 0xFFFF).to_bytes(2, "little")

    step = b"".join(
        (
            lda + high + b"\x4a",  # LDA.l high : LSR
            lda + low + b"\x6a",  # LDA.l low : ROR
            eor + high + sta + high,  # EOR.l high : STA.l high
            b"\x6a" + eor + low + sta + low,  # ROR : EOR.l low : STA.l low
            eor + high + sta + high,  # EOR.l high : STA.l high
            b"\x60",  # RTS
        )
    )
    prng = len(step)
    # PHP : SEP #$20 : JSR step : PLP : RTL
    code = step + b"\x08\xe2\x20" + jsr(0) + b"\x28\x6b"
    mix = len(code)
    # CLC : ADC.l low : STA.l low : JSR step (twice) : RTS
    code += b"\x18" + adc + low + sta + low + jsr(0) * _MIX_STEPS + b"\x60"
    # LDA.l low : ORA.l high : BNE + : INC : STA.l low : +
    never_zero = lda + low + b"\x0f" + high + b"\xd0\x05\x1a" + sta + low
    restart = len(code)
    code += b"".join(
        (
            b"\x85\x1b\x08",  # STA.b $1B : PHP
            lda + seed + sta + low,  # state = seed, a byte at a time: B is kept
            lda + seed_high + sta + high,
            b"\xa5\x15" + jsr(mix),  # LDA.b $15 : mix
            b"\xa5\x15\xd0\x06",  # LDA.b $15 : BNE standard
            b"\xc8\xb7\x32\x88\x80\x02",  # INY : LDA.b [$32],y : DEY : BRA +
            b"\xa9\x00" + jsr(mix),  # standard: LDA.b #$00 ; + mix
            b"\xa5\x1c" + jsr(mix),  # LDA.b $1C : mix
            b"\xa5\x1b" + jsr(mix),  # LDA.b $1B : mix
            never_zero,
            b"\x28\xa5\x15\x6b",  # PLP : LDA.b $15 : RTL
        )
    )
    sizes = len(code)
    # Entered with a 16-bit A that the replaced LDA overwrites. The last size
    # byte is mixed first; a five-byte record has one more before it.
    code += b"".join(
        (
            b"\x08\x5a\x88",  # PHP : PHY : DEY
            b"\xe2\x20\xb7\x32" + jsr(mix),  # SEP #$20 : LDA.b [$32],y : mix
            b"\xc2\x20\x98\x3a\x38\xe5\x99",  # REP #$20 : TYA : DEC : SEC : SBC.b $99
            b"\xc9\x03\x00\xd0\x08",  # CMP.w #$0003 : BNE +
            b"\x88\xe2\x20\xb7\x32" + jsr(mix),  # DEY : SEP #$20 : LDA.b [$32],y : mix
            b"\xe2\x20" + never_zero,  # + SEP #$20
            b"\x7a\x28\x84\x99\xa5\x15\x6b",  # PLY : PLP : STY.b $99 : LDA.b $15 : RTL
        )
    )
    return code, prng, restart, sizes


def _step(state: int) -> int:
    state ^= state << 7 & 0xFFFF
    state ^= state >> 9
    return state ^ state << 8 & 0xFFFF


def record_numbers(seed: int, record: bytes, count: int) -> list[int]:
    """The first ``count`` numbers a record's handler draws under ``seed``
    (:func:`seed_random`): the generator starts from the seed, the record's
    ID, its extended ID where the ID is zero, its screen and its cell, then
    a standard record's size bytes, the last first."""

    def mixed(state: int, mixing: bytes) -> int:
        for byte in mixing:
            state = state & 0xFF00 | state + byte & 0xFF
            for _ in range(_MIX_STEPS):
                state = _step(state)
        return state or 1

    extended = 0 if record[0] else record[3]
    state = mixed(seed & 0xFFFF, bytes((record[0], extended, record[1], record[2])))
    if record[0]:
        state = mixed(state, record[:2:-1])
    drawn = []
    for _ in range(count):
        state = _step(state)
        drawn.append(state >> 8)
    return drawn


def seed_random(core: MesenCore, symbols: SymbolTable, seed: int) -> None:
    """Draw the level's decorations from ``seed``: from here ``CODE_prng``
    returns a sequence that restarts at each record of the object stream from
    the seed and the record's ID, position and size (:func:`record_numbers`),
    whatever the timing and whatever the other records are.

    The first call on a loaded ROM writes the generator at the end of
    :func:`free_rom`, makes ``CODE_prng`` a jump to it and four bytes each of
    the loader's record loop and of its size read calls of the restart and
    the size mix, and pins the other beam reads
    (:func:`pin_random`) unless that is done; :func:`pin_random` after it
    finds its reads gone and refuses. All of it lasts until the ROM is loaded
    again. The seed is work RAM, which power-on clears and a savestate holds:
    seed after ``restore``. 65,536 seeds differ.
    """
    prng = rom_offset(symbols.names["CODE_prng"])
    if core.read_byte("rom", prng) != _JML:
        loop = rom_offset(symbols.names[_RECORD_LOOP])
        read = core.read("rom", loop, _RECORD_SEARCH).find(_RECORD_READ)
        sized = rom_offset(symbols.names[_SIZES_READ_AT])
        sizes_read = core.read("rom", sized, _SIZES_SEARCH).find(_SIZES_READ)
        if (
            core.read("rom", prng, len(_PRNG_ENTRY)) != _PRNG_ENTRY
            or read < 0
            or sizes_read < 0
        ):
            raise ValueError(
                "CODE_prng and the loader's record loop are not the code the "
                "seeded generator replaces"
            )
        if core.read_byte("rom", prng + _PRNG_SHIFT) == 0x4A:
            pin_random(core)
        at, room = free_rom(core)
        size = len(_seeded_prng(0)[0])
        if room < size:
            raise ValueError(f"no {size} bytes of free ROM for the seeded generator")
        at += room - size
        base = bus_address(at)
        code, entry, restart, sizes = _seeded_prng(base)
        core.write("rom", at, code)
        core.write("rom", prng, bytes((_JML,)) + (base + entry).to_bytes(3, "little"))
        for at, routine in ((loop + read, restart), (sized + sizes_read, sizes)):
            core.write(
                "rom", at, bytes((_JSL,)) + (base + routine).to_bytes(3, "little")
            )
    core.write_word("wram", RANDOM_SEED, seed & 0xFFFF)


def _occurrences(data: bytes, pattern: bytes) -> list[int]:
    found = []
    at = data.find(pattern)
    while at >= 0:
        found.append(at)
        at = data.find(pattern, at + 1)
    return found


# -- the SuperFX ---------------------------------------------------------------

#: ``YI_BeginSuperFXProcessingRt``: the 65816 side of a SuperFX call. It runs
#: relocated in work RAM, entered with an 8-bit X holding the program bank and
#: a 16-bit A holding R15, and returns (``RTL``) once the GSU has stopped.
SUPERFX_CALL = 0x7EDE44
#: ``P`` for that entry: 16-bit A, 8-bit X and Y.
SUPERFX_P = 0x10
#: The work-RAM copies of ``SCBR`` and, in the byte after, ``SCMR``, which
#: the trampoline loads.
SCREEN_BASE = ram.wram("RAM_YI_Global_SuperFX_SCBRMirror")
#: What ``CODE_load_compressed_gfx_files`` sets them to before decompressing:
#: screen base ``$16``; 160-pixel screen, 16 colors, the GSU owning ROM and RAM.
DECOMPRESS_SCREEN_BASE = 0x16
DECOMPRESS_SCREEN_MODE = 0x3D


def call_superfx(
    core: MesenCore,
    address: int,
    registers: dict[int, int] | None = None,
    *,
    screen_base: int = DECOMPRESS_SCREEN_BASE,
    screen_mode: int = DECOMPRESS_SCREEN_MODE,
) -> CpuState:
    """Run the SuperFX routine at ``address`` (``bank:offset`` as the GSU
    addresses it) to its ``STOP``, through the game's own trampoline, with
    ``registers`` (``{n: value}``) loaded into R0-R14 first. Returns the
    65816's state; :meth:`MesenCore.gsu_state` has the GSU's.

    The registers are set in the GSU's state directly: a debugger write to
    ``$3000-$301F`` on the 65816's bus does not reach them. ``screen_base``
    and ``screen_mode`` are the ``SCBR`` and ``SCMR`` the trampoline loads;
    the defaults are the decompressors' setting.
    """
    wram = MemoryType.SNES_WORK_RAM
    core.write(wram, SCREEN_BASE, bytes((screen_base, screen_mode)))
    gsu = core.gsu_state()
    for number, value in (registers or {}).items():
        if not 0 <= number < 15:
            raise ValueError(f"R{number} is not an input register")
        gsu.r[number] = value & 0xFFFF
    core.set_gsu_state(gsu)
    return core.call(
        SUPERFX_CALL,
        a=address & 0xFFFF,
        x=(address >> 16) & 0xFF,
        p=SUPERFX_P,
    )
