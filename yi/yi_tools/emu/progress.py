"""Yoshi's Island's later states on a :class:`~yi_tools.emu.core.MesenCore`:
a level's goal and its clear, a saved file, a middle-ring restart, Baby Mario
carried off, and Baby Bowser to the end of the credits.

Each helper plays the game's own flow by scripted input where that is short,
and otherwise writes what the game's own routine writes at that point, named
in its docstring; it ends where the game then runs, never where the write
lands. Work RAM is ``wram`` offsets and SuperFX RAM ``gsuram`` offsets, read
from the source's defines (:mod:`yi_tools.emu.ram`).
"""

from __future__ import annotations

from yi_tools.emu import game, ram
from yi_tools.emu.core import MesenCore
from yi_tools.emu.sprite_capture import NORMAL_SLOTS, SLOT, STATUS
from yi_tools.symbols import SymbolTable

#: Game modes these helpers wait for or pass through.
MODE_VICTORY = 0x10  # CODE_gm10_victory_cutscene: the score of a goal
MODE_BABY_MARIO_TAKEN = 0x12  # the fade CODE_04DA48 asks for
MODE_WORLD_END = 0x16  # CODE_gm16_world_end_cutscene_load, after Baby Bowser
MODE_MIDRING_PROMPT = 0x35  # CODE_gm35_load_restart_from_midring
MODE_CREDITS = 0x1D  # CODE_gm1d_credits

# -- a level's goal --------------------------------------------------------------

#: ``!Define_YI_NorSpr00D_GoalRing``.
GOAL_RING = 0x00D
#: Cells left of the goal ring's record where the walk to it starts.
GOAL_RUN_UP = 6
#: Frames the walk may take, and the clear from the score to the map.
GOAL_FRAMES = 1500
CLEAR_FRAMES = 4000
#: The walk: right, jumping every other :data:`_STRIDE` frames, which
#: clears a step up.
_WALK = (("right", "b"), ("right",))
_STRIDE = 20
#: Frames between two looks in a long run: under the 31 frames
#: :func:`game.hold_invincible` keeps Yoshi unhurt for.
_LOOK = 15
#: The score's prompt takes any face button (CODE_victory_state_wait_for_button);
#: a press every :data:`_PRESS_EVERY` frames, held three.
_PRESS_EVERY = 60
_PRESS = 3


def touch_goal(core: MesenCore, level: int, x: int, y: int) -> int:
    """From a running level, enter level-data ID ``level``
    :data:`GOAL_RUN_UP` cells left of the goal ring whose sprite record is at
    cell ``(x, y)``, and walk right into it, Yoshi held unhurt, until the
    ring's watch (``CODE_goal_ring_state_00_spin_watch``) asks for the score
    (game mode ``$10``). Returns the frame.

    The clear is the current map slot's: enter the slot first
    (:func:`game.enter_level`). A walk that dies or does not reach the ring
    within :data:`GOAL_FRAMES` raises."""
    game.enter_through_exit(core, level, x - GOAL_RUN_UP, y)
    first = core.frame
    while game.game_mode(core) != MODE_VICTORY:
        if game.game_mode(core) != game.MODE_RUN_LEVEL:
            raise RuntimeError(
                f"the walk to the goal ring at ({x}, {y}) in ${level:02X} ended "
                f"in game mode ${game.game_mode(core):02X}"
            )
        if core.frame - first >= GOAL_FRAMES:
            raise TimeoutError(
                f"the goal ring at ({x}, {y}) in ${level:02X} was not reached "
                f"within {GOAL_FRAMES} frames"
            )
        buttons = _WALK[(core.frame - first) // _STRIDE % len(_WALK)]
        core.set_buttons(*buttons)
        core.run_frames(1)
        if game.game_mode(core) == game.MODE_RUN_LEVEL:
            game.hold_invincible(core)
    core.set_buttons()
    return core.frame


def play_clear(core: MesenCore, until: int = game.MODE_OVERWORLD) -> tuple[int, ...]:
    """From the score (game mode ``$10``), answer its prompt and run the
    clear's sequences until game mode ``until``, the map by default: the
    walk to the slot it opens (``$24``), a better score's (``$25``, ``$26``)
    or a world's change (``$27``, ``$28``, the island), as the map's
    preparation finds the slot (``docs/yi/world-map.md`` §3). Returns the
    game modes passed through, in order. Raises after :data:`CLEAR_FRAMES`."""
    modes = [game.game_mode(core)]
    if modes[0] != MODE_VICTORY:
        raise ValueError(f"game mode ${modes[0]:02X} is not the score ($10)")
    first = core.frame
    while modes[-1] != until:
        if core.frame - first >= CLEAR_FRAMES:
            raise TimeoutError(
                f"game mode ${until:02X} was not reached within {CLEAR_FRAMES} "
                f"frames of the score: {' '.join(f'{m:02X}' for m in modes)}"
            )
        pressed = (core.frame - first) % _PRESS_EVERY < _PRESS
        core.set_buttons(*(("a",) if pressed and modes[-1] == MODE_VICTORY else ()))
        core.run_frames(1)
        if game.game_mode(core) != modes[-1]:
            modes.append(game.game_mode(core))
    core.set_buttons()
    return tuple(modes)


#: One byte a slot: the slot's best score.
HIGH_SCORES = ram.wram("RAM_YI_Map_LevelHighScores")
#: ``CODE_17A871``'s mark of a cleared slot in :data:`game.CLEAR_FLAGS`.
CLEARED = 1


def cleared(core: MesenCore, slot: int, score: int) -> None:
    """Have ``slot`` cleared before with best score ``score``: its clear flag
    as ``CODE_17A871`` leaves it and its score as the score's prompt
    (``CODE_victory_state_wait_for_button``) keeps it. A clear of the slot
    with a better score then plays the high score's sequence (``$25``,
    ``$26``). Written any time before the score's prompt is answered."""
    core.write("wram", game.CLEAR_FLAGS + slot, bytes((CLEARED,)))
    core.write("wram", HIGH_SCORES + slot, bytes((score,)))


# -- a saved file ----------------------------------------------------------------

#: The battery-backed part of the SuperFX RAM the game saves into: the three
#: files, their backups, their checksums and the last file loaded
#: (``Memory/SRAM_SaveData.asm``).
SAVE_DATA = ram.gsuram("EXRAM_YI_Global_SaveFile1")
SAVE_DATA_END = ram.gsuram("EXRAM_YI_Global_UnusedSaveScratch")


def save_data(core: MesenCore) -> bytes:
    """The save data as the game has written it (``CODE_save_game``, on the
    map after a clear opens a slot), to keep over a power-on."""
    return core.read("gsuram", SAVE_DATA, SAVE_DATA_END - SAVE_DATA)


def keep_save_data(core: MesenCore, data: bytes) -> None:
    """Put :func:`save_data`'s bytes back, as the cartridge's battery keeps
    them over power off: right after :meth:`MesenCore.load_rom`, before the
    title or the file menu reads them."""
    if len(data) != SAVE_DATA_END - SAVE_DATA:
        raise ValueError(
            f"{len(data)} bytes are not save data ({SAVE_DATA_END - SAVE_DATA})"
        )
    core.write("gsuram", SAVE_DATA, data)


# -- a middle-ring restart -------------------------------------------------------

LIVES = ram.wram("RAM_YI_Level_CurrentLifeCountLo")
#: Counted by each middle ring's touch, the restart's condition.
RINGS_TOUCHED = ram.wram("RAM_YI_Level_MiddleRingsTouchedLo")
#: The level header field the middle-ring restart picks its record by.
CHECKPOINT_PAGE = ram.wram("RAM_YI_Level_CheckpointReentryPageLo")
#: The middle ring's touch: counts the ring, and keeps the level state from
#: ``$03B2`` (the page among it) for the restart to put back.
MIDRING_TOUCH = "CODE_029507"
#: The player's death: game mode ``$11``, the sprites frozen.
DEATH = "CODE_04F6CA"
#: The lives a file starts with (``CODE_179932``); the route from the intro
#: leaves none, and a death there wraps the count, which
#: ``CODE_star_timer_and_lives_tick`` caps at 999.
FILE_LIVES = 3
MIDRING_FRAMES = 600
#: Cells beside a middle ring's record where the walk into it starts, and the
#: frames the walk and the ring's sparkle may take.
RING_RUN_UP = 4
RING_FRAMES = 900


def touch_middle_ring(
    core: MesenCore, level: int, x: int, y: int, from_right: bool = False
) -> int:
    """From a running level, enter level-data ID ``level`` :data:`RING_RUN_UP`
    cells left of the middle ring whose sprite record is at cell ``(x, y)``,
    or right of it, a row above it, and walk into it
    (:func:`walk_into_middle_ring`). Returns the frame.

    A row above: a ring is placed a row above the ground, and a player
    placed on the ring's row in the 1-1 level holding the ring stands in it
    and cannot walk."""
    side = RING_RUN_UP if from_right else -RING_RUN_UP
    game.enter_through_exit(core, level, x + side, y - 1)
    return walk_into_middle_ring(core, "left" if from_right else "right")


def walk_into_middle_ring(core: MesenCore, direction: str = "right") -> int:
    """From a running level, walk ``direction``, Yoshi held unhurt, until a
    middle ring's touch has counted (:data:`RINGS_TOUCHED` goes up, the
    ring's sparkle over and its touch run, the game's own). Returns the
    frame. A walk that leaves the level or touches none within
    :data:`RING_FRAMES` raises.

    The walk does not jump: a ring counts Yoshi passing its middle inside
    its box (``main_middle_ring``), and a jump can carry him over it."""
    touched = core.read_word("wram", RINGS_TOUCHED)
    first = core.frame
    while core.read_word("wram", RINGS_TOUCHED) == touched:
        if game.game_mode(core) != game.MODE_RUN_LEVEL:
            raise RuntimeError(
                f"the walk {direction} to a middle ring ended in game mode "
                f"${game.game_mode(core):02X}"
            )
        if core.frame - first >= RING_FRAMES:
            raise TimeoutError(
                f"no middle ring was touched walking {direction} for "
                f"{RING_FRAMES} frames"
            )
        core.set_buttons(direction)
        core.run_frames(1)
        game.hold_invincible(core)
    core.set_buttons()
    return core.frame


def die_to_midring_prompt(core: MesenCore, symbols: SymbolTable) -> int:
    """From a running level with a middle ring touched, die with the lives a
    file starts with (:data:`DEATH`) and run until the middle ring's prompt
    (game mode ``$35``). Returns the frame."""
    core.write("wram", LIVES, bytes((FILE_LIVES,)))
    core.call(symbols.names[DEATH], p=0x00, dbr=0)
    game.wait_for_mode(core, MODE_MIDRING_PROMPT, MIDRING_FRAMES)
    return core.frame


def to_midring_prompt(core: MesenCore, symbols: SymbolTable, page: int) -> int:
    """From a running level, touch a middle ring in a level whose header
    names restart page ``page`` and die, with the lives a file starts with:
    run until the middle ring's prompt (game mode ``$35``). Returns the frame.

    The page is written as ``CODE_unpack_level_header`` copies it from the
    level's header, then the ring's touch (:data:`MIDRING_TOUCH`) and the
    death (:func:`die_to_midring_prompt`) are called. The touch keeps the
    page with the rest of the level state, and the restart takes the kept
    one. :func:`touch_middle_ring` touches a ring of the level instead."""
    if not 0 <= page <= 3:
        raise ValueError(f"page {page}: a header's field holds 0 to 3")
    core.write_word("wram", CHECKPOINT_PAGE, page)
    core.call(symbols.names[MIDRING_TOUCH], p=0x10, dbr=0)
    return die_to_midring_prompt(core, symbols)


def restart_from_midring(core: MesenCore) -> int:
    """At the prompt (:func:`to_midring_prompt`), answer Yes and run until
    the player has control at the middle ring's record (game mode ``$0F``).
    Returns the frame."""
    if game.game_mode(core) != MODE_MIDRING_PROMPT:
        raise ValueError(
            f"game mode ${game.game_mode(core):02X} is not the middle ring's prompt"
        )
    while game.game_mode(core) == MODE_MIDRING_PROMPT:
        core.set_buttons("a")
        core.run_frames(_PRESS)
        core.set_buttons()
        core.run_frames(_PRESS_EVERY)
    game.wait_for_mode(core, game.MODE_RUN_LEVEL, game.LEVEL_FRAMES)
    return core.frame


# -- Baby Mario carried off ------------------------------------------------------

#: Yoshi hurt as by a sprite's contact: Baby Mario knocked off, the star
#: count running down.
HURT = "CODE_03A858"
#: Frames from the hurt to the Red Toadies' carry-off with ten stars.
CARRY_OFF_FRAMES = 1500


def lose_baby_mario(core: MesenCore, symbols: SymbolTable) -> int:
    """From a running level, hurt Yoshi (:data:`HURT`) and run until the
    star count runs out and the Red Toadies carry Baby Mario off: game mode
    ``$12``, which their last state asks for (``CODE_04DA48``). Returns the
    frame. The tutorial messages are skipped (:func:`game.skip_tutorials`):
    the Baby Mario one stops the level until a button."""
    game.skip_tutorials(core)
    core.call(symbols.names[HURT], p=0x10)
    game.wait_for_mode(core, MODE_BABY_MARIO_TAKEN, CARRY_OFF_FRAMES)
    return core.frame


# -- Baby Bowser and the ending --------------------------------------------------

#: Baby Bowser's room and the arrival its shipped exits name.
BOWSER_ROOM = 0xDD
BOWSER_ARRIVAL = (0x04, 0x7A)
#: ``!Define_YI_NorSpr134_BabyBowser``, and his phase: ``$76`` of the
#: sprite's direct page, ``DATA_baby_bowser_phase_ptrs``' index.
BABY_BOWSER = 0x134
PHASE = ram.gsuram("EXRAM_YI_Level_NorSpr_GenericTable7019D6")
X_SPEED = ram.gsuram("EXRAM_YI_Level_NorSpr_XSpeedLo")
#: The phase the fight starts in once Kamek has spoken, the third hit's
#: (``CODE_0DCB82``: Kamek's spell), the giant's first (``CODE_0DD267``) and
#: the defeat's text (``CODE_0DF4F7``).
PHASE_FIGHT = 0x01
PHASE_SPELL = 0x0E
PHASE_GIANT = 0x16
PHASE_ENDING_TEXT = 0x25
#: The small form's hits, three of which end it (``CODE_0DCAFD``), and the
#: giant's: the egg's impact flag and the count of hits, seven of which end
#: the fight (``CODE_0DD913``). The defines carry other bosses' names for
#: the same words.
SMALL_HITS = ram.wram("RAM_YI_Level_NorSpr_RaphaelFacing")
GIANT_HIT = ram.wram("RAM_YI_Level_NorSpr_BigBowserHitByEggFlagLo")
GIANT_HITS = ram.wram("RAM_YI_Level_NorSpr_HookbillScaleXLo")
SMALL_LAST_HIT = 3
GIANT_LAST_HIT = 7
#: Frames from the room to the fight (Kamek's messages answered), from the
#: spell to the giant, and from the giant's last hit to game mode ``$16``.
MEET_FRAMES = 3000
GROW_FRAMES = 1500
DEFEAT_FRAMES = 12000


def baby_bowser(core: MesenCore) -> int | None:
    """Baby Bowser's sprite slot offset, or ``None`` while there is none."""
    for slot in range(0, NORMAL_SLOTS * SLOT, SLOT):
        if core.read_word("gsuram", STATUS + slot) and (
            core.read_word("gsuram", game.SPRITE_ID + slot) == BABY_BOWSER
        ):
            return slot
    return None


def bowser_phase(core: MesenCore) -> int:
    slot = baby_bowser(core)
    if slot is None:
        raise RuntimeError("Baby Bowser is not in play")
    return core.read_word("gsuram", PHASE + slot)


def _playing(core: MesenCore, until, frames: int, what: str) -> int:
    """Run the fight, answering the messages and keeping Yoshi unhurt with
    his stars full, until ``until(core)``, looked at every :data:`_LOOK`
    frames; the frame."""
    first = core.frame
    while not until(core):
        if game.game_mode(core) != game.MODE_RUN_LEVEL:
            raise RuntimeError(
                f"{what}: game mode ${game.game_mode(core):02X} at frame {core.frame}"
            )
        if core.frame - first >= frames:
            raise TimeoutError(f"{what} within {frames} frames")
        pressed = (core.frame - first) % _PRESS_EVERY < _LOOK
        core.set_buttons(*(("a",) if pressed else ()))
        core.run_frames(_PRESS)
        core.set_buttons()
        core.run_frames(_LOOK - _PRESS)
        if game.game_mode(core) == game.MODE_RUN_LEVEL:
            game.hold_invincible(core)
            game.fill_stars(core)
    return core.frame


def meet_baby_bowser(core: MesenCore) -> int:
    """From a running level, enter Baby Bowser's room in World 6, walk to him
    and answer Kamek's messages until the fight runs (his phase past
    :data:`PHASE_FIGHT`'s start). Returns the frame."""
    game.set_world(core, game.WORLDS)
    game.enter_through_exit(core, BOWSER_ROOM, *BOWSER_ARRIVAL)
    core.set_buttons("right")
    core.run_frames(GOAL_RUN_UP * 60)
    core.set_buttons()

    def fighting(core: MesenCore) -> bool:
        slot = baby_bowser(core)
        return slot is not None and (
            PHASE_FIGHT <= core.read_word("gsuram", PHASE + slot) < PHASE_SPELL
        )

    return _playing(core, fighting, MEET_FRAMES, "Baby Bowser's fight did not start")


def grow_baby_bowser(core: MesenCore) -> int:
    """From his fight (:func:`meet_baby_bowser`), give the small Baby Bowser
    his third hit as ``CODE_0DCAFD`` does (his speed stopped, the hits
    counted to three, the phase of Kamek's spell) and run until he is giant
    (:data:`PHASE_GIANT`). Returns the frame."""
    game.to_quiet_frame_end(core)
    slot = baby_bowser(core)
    if slot is None:
        raise RuntimeError("Baby Bowser is not in play")
    core.write_word("gsuram", X_SPEED + slot, 0)
    core.write_word("wram", SMALL_HITS, SMALL_LAST_HIT)
    core.write_word("gsuram", PHASE + slot, PHASE_SPELL)
    return _playing(
        core,
        lambda core: bowser_phase(core) >= PHASE_GIANT,
        GROW_FRAMES,
        "Baby Bowser did not grow",
    )


#: The phase the giant's fight loops through once he has walked in
#: (``CODE_0DDA15``), where an egg's hit is counted.
PHASE_GIANT_FIGHT = 0x1C
#: Frames from the giant's first phase to that loop.
GIANT_FRAMES = 3000


def fight_giant_baby_bowser(core: MesenCore) -> int:
    """From the giant Baby Bowser (:func:`grow_baby_bowser`), run until his
    fight loops (:data:`PHASE_GIANT_FIGHT`), past the upload of setting
    ``$0C`` (``CODE_0DD300``). Returns the frame."""
    return _playing(
        core,
        lambda core: bowser_phase(core) >= PHASE_GIANT_FIGHT,
        GIANT_FRAMES,
        "the giant Baby Bowser's fight did not start",
    )


def defeat_baby_bowser(core: MesenCore) -> tuple[int, ...]:
    """From the giant Baby Bowser (:func:`grow_baby_bowser`), once his fight
    loops (:func:`fight_giant_baby_bowser`), give him his last hit as a
    giant egg's impact does: the impact flag set (``main_baby_bowser_egg``)
    over six hits counted, so the giant's next frame counts the seventh.
    Then run his fall, Kamek's flight, the stork and the ending text
    (``CODE_0DF4F7``) until ``CODE_0DF5F7`` asks for game mode ``$16``.
    Returns the phases passed through, in order."""
    fight_giant_baby_bowser(core)
    game.to_quiet_frame_end(core)
    core.write_word("wram", GIANT_HITS, GIANT_LAST_HIT - 1)
    core.write_word("wram", GIANT_HIT, 1)
    phases = [bowser_phase(core)]

    def ended(core: MesenCore) -> bool:
        if game.game_mode(core) == MODE_WORLD_END:
            return True
        if bowser_phase(core) != phases[-1]:
            phases.append(bowser_phase(core))
        return False

    _playing(
        core,
        ended,
        DEFEAT_FRAMES,
        "Baby Bowser's defeat did not reach game mode $16",
    )
    return tuple(phases)


#: The staff roll's step: ``DATA_credits_line_handler_ptrs``' index, which
#: passes its last entry once the roll has shown THE END.
ROLL_STEP = ram.wram("RAM_YI_Credits_RollStepLo")
ROLL_ENDED = 0x46
#: Frames from game mode ``$16`` to the roll's end, and from there until
#: its last page, THE END, has faded in.
ENDING_FRAMES = 30000
LAST_PAGE_FRAMES = 600


def play_ending(core: MesenCore) -> tuple[int, ...]:
    """From game mode ``$16`` (:func:`defeat_baby_bowser`), run the final
    cinema (``$17``-``$1A``) and the credits (``$1B``-``$1D``) until the
    staff roll has ended on its last page (:data:`ROLL_ENDED`). Returns the
    game modes passed through, in order. Nothing is pressed.

    The roll's last step comes before its last page shows: the run goes on
    :data:`LAST_PAGE_FRAMES` frames, to where THE END is on screen."""
    modes = [game.game_mode(core)]
    if modes[0] != MODE_WORLD_END:
        raise ValueError(f"game mode ${modes[0]:02X} is not the world's end ($16)")
    first = core.frame
    while modes[-1] != MODE_CREDITS:
        left = ENDING_FRAMES - (core.frame - first)
        if left <= 0 or core.run_to_write("wram", game.GAME_MODE, 1, left) is None:
            raise TimeoutError(
                f"the credits were not reached within {ENDING_FRAMES} frames: "
                f"{' '.join(f'{m:02X}' for m in modes)}"
            )
        core.run_frames(1)
        if game.game_mode(core) != modes[-1]:
            modes.append(game.game_mode(core))
    while core.read_word("wram", ROLL_STEP) < ROLL_ENDED:
        if core.frame - first >= ENDING_FRAMES:
            raise TimeoutError(
                f"the staff roll did not end within {ENDING_FRAMES} frames"
            )
        core.run_frames(_LOOK)
    core.run_frames(LAST_PAGE_FRAMES)
    return tuple(modes)
