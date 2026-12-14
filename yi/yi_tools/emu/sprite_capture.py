"""Make the game draw one record of a level's sprite stream, and read back
what it drew.

From a running level, :func:`draw` empties every sprite slot the level's own
sprites use, marks every record of the stream spawned but one, puts the
camera on that record's cell and the player far from it, and calls the
game's own spawn scan, ``CODE_check_newspr_screen``: the record spawns at its
cell with the slot fields a level spawn gives it, and its Init sees what it
would see in play. The game then runs whole frames, the SuperFX building the
OAM buffer, and the entries of the record's slot and of every slot it spawned
are read out of the buffer by the per-slot OAM pointer the OAM pass leaves.
``docs/yi/sprite-capture.md`` has what each step rests on.
"""

from __future__ import annotations

import hashlib
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from yi_tools.emu import objects, ram
from yi_tools.emu.core import CallStopped, MesenCore
from yi_tools.emu.frame import Frame
from yi_tools.emu.game import PLAYER_X, PLAYER_Y
from yi_tools.level_data import (
    FIRST_SPECIAL_SPRITE,
    MAX_SPRITE_RECORDS,
    SPRITE_RECORD_LENGTH,
    SPRITE_TERMINATOR,
    decode_sprite_record,
)
from yi_tools.symbols import SymbolTable

#: ``gsuram`` offsets of the slot tables (``SRAM_SpriteSlots.asm``): four bytes
#: a slot, the 16 ambient slots' table ``$40`` bytes before the 24 normal
#: slots' of each page.
NORMAL_SLOTS = 24
AMBIENT_SLOTS = 16
SLOT = 4
STATUS = ram.gsuram("EXRAM_YI_Level_NorSpr_CurrentStatus")
AMBIENT_EXISTS = ram.gsuram("EXRAM_YI_Level_AmbSpr_SpriteExistsFlag")
SPRITE_ID = ram.gsuram("EXRAM_YI_Level_NorSpr_SpriteID")
AMBIENT_OAM = ram.gsuram("EXRAM_YI_Level_AmbSpr_OAMIndex")
OAM_INDEX = ram.gsuram("EXRAM_YI_Level_NorSpr_OAMIndex")
STAGE_ID = ram.gsuram("EXRAM_YI_Level_NorSpr_StageID")
X_POSITION = ram.gsuram("EXRAM_YI_Level_NorSpr_XPosLo")
#: The slot's dynamic-tile slot, negative for none.
DYNAMIC_SLOT = ram.gsuram("EXRAM_YI_Level_NorSpr_DynTileIdxLo")
#: The slot tables (``SRAM_SpriteSlots.asm``): pages of an ambient table and
#: a normal one, then normal tables alone.
SLOT_PAGES = ram.gsuram("EXRAM_YI_Level_AmbSpr_SpriteExistsFlag")
SLOT_PAGE = 0xA0
PAGE_COUNT = 17
NORMAL_ONLY = ram.gsuram("EXRAM_YI_Level_NorSpr_GenericTable701976")
NORMAL_ONLY_COUNT = 12
#: Where each table starts, by kind.
AMBIENT_TABLES = tuple(SLOT_PAGES + page * SLOT_PAGE for page in range(PAGE_COUNT))
NORMAL_TABLES = tuple(table + 0x40 for table in AMBIENT_TABLES) + tuple(
    NORMAL_ONLY + n * NORMAL_SLOTS * SLOT for n in range(NORMAL_ONLY_COUNT)
)
#: The slots a level's records spawn into: ``CODE_039632`` searches from the
#: last down to this one. The ones below are the player's (Baby Mario, the
#: eggs) and are left as they are.
FIRST_LEVEL_SLOT = 6
#: Slot status: empty, and just spawned (Init not yet run).
EMPTY = 0
SPAWNED = 2
#: The value the game gives a slot's OAM pointer before the OAM pass has
#: drawn it (``CODE_check_new_sprites``).
NOT_DRAWN = 0xFFFF

#: Where the spawn scan reads the stream.
STREAM_POINTER = ram.gsuram("EXRAM_YI_Level_SpriteDataPtrLo")
#: One byte a record, ``$FF`` for one that is not to spawn. The scan reads
#: them in step with the records and tests the terminator only at a record
#: whose byte is 0, so the bytes past the last record stay 0.
SPAWN_FLAGS = ram.gsuram("EXRAM_YI_Level_StageSpriteSpawnFlags")
#: The dynamic-tile slots in use, one bit each, and each one's bit.
DYNAMIC_IN_USE = ram.gsuram("EXRAM_YI_Level_SuperFXChunksReservedLo")
DYNAMIC_MASKS = ram.gsuram("EXRAM_YI_Level_SuperFXPerSpriteChunks")
#: The slot the player stands on, as a slot offset.
PLAYER_PLATFORM = ram.gsuram("EXRAM_YI_Player_PlatformSpriteSlotLo")
#: A slot's draw priority, the low byte of the word (``$74A2``; ``$1462``
#: for an ambient slot): ``$FF`` is never drawn, whatever the status says.
DRAW_PRIORITY = ram.gsuram("EXRAM_YI_Level_NorSpr_DrawPriority")
AMBIENT_PRIORITY = 0x1462
NEVER_DRAWN = 0x00FF
#: The active special sprites, four words.
SPECIAL_TABLE = ram.wram("RAM_YI_Level_NorSpr_ActiveSpecialSpritesTable")
SPECIAL_LENGTH = 8

#: The latches of the Boo Guys carrying bombs (``$0EEF``, a ``wram`` word per
#: direction and cell parity, unnamed): set by a group's Init, which despawns
#: while its latch is set, and cleared by its despawn.
BOO_GUY_LATCHES = 0x0EEF
BOO_GUY_LATCH_LENGTH = 8
#: The player's state, and ``PlayerState1A_DisableInput``: Yoshi does
#: nothing, falls nowhere, and no sprite can hurt him.
PLAYER_STATE = ram.gsuram("EXRAM_YI_Player_CurrentStateLo")
PLAYER_FROZEN = 0x1A
#: ``PlayerState00_Normal``: Yoshi in play.
PLAYER_PLAYING = 0x00
#: Baby Mario's state, a ``gsuram`` word: 0 is Baby Mario off Yoshi's back,
#: which the Toadies come for.
BABY_MARIO = ram.gsuram("EXRAM_YI_Player_BabyMarioStateLo")
#: ``!Define_YI_NorSpr061_BabyMario``: the slot riding on Yoshi's back is
#: this sprite, drawn by a block of its own beside the player's.
BABY_MARIO_ID = 0x061
#: The player's form, a ``gsuram`` word, and
#: ``!Define_YI_PlayerForm10_SuperBabyMario``, the form a Stationary Super
#: Star shows itself to.
PLAYER_FORM = ram.gsuram("EXRAM_YI_Player_CurrentFormLo")
SUPER_BABY_MARIO = 0x10
#: The transformation timer, a ``gsuram`` word, and ``$0C8A``, a ``wram``
#: word (unnamed), the form a transformation turns Yoshi into: both nonzero
#: while Yoshi is transformed, when the End Transformation Block shows.
TRANSFORM_TIMER = ram.gsuram("EXRAM_YI_Player_TransformTimerLo")
TRANSFORMED = 0x0C8A
#: ``$0C50``, a ``wram`` word (unnamed): the spear dance the Spear Guy dance
#: trigger (``CODE_init_speardance_trigger``) starts, without which a
#: Dancing Spear Guy's Init despawns it.
SPEAR_DANCE = 0x0C50
#: The frame counter the sprite loop (``CODE_handle_sprites``) adds 1 to
#: after the OAM pass, before any Init or Main runs.
FRAME_COUNTER = ram.gsuram("EXRAM_YI_Global_SpriteFrameCounterLo")
#: Frame exceptions: sprites whose animation frame is a function of
#: :data:`FRAME_COUNTER` alone, by ID, and the counter their Init and Mains
#: read in a capture, so the picture is that frame rather than the one the
#: harvest lands on. Sprites with animation state of their own are not
#: exceptions.
FRAME_EXCEPTIONS = {
    0x065: 0x00,  # the coin face-on: frame 0, bits 3-4 of the counter
    0x1AF: 0x00,  # the floating coin, as the coin
}
#: First frames: sprites whose first drawn frame is not their picture, by
#: ID, and the first frame of a capture the harvest may take. Before it the
#: entries point at dynamic tiles the SuperFX has not yet drawn into, or
#: that have not been sent, or carry what the Init left for one frame.
FIRST_FRAMES = {
    # The Lava Log's Main draws it one frame in four, by the global frame
    # counter against its slot's dynamic tiles (CODE_02E440): its first Main
    # is frame 2, so by frame 5 one has run whatever the phase.
    0x000: 5,
    # A Rotating Mace's Init faces it by its column's parity and its Main
    # clears that (main_spiky_mace), after the OAM pass has drawn frame 2
    # with it: on an odd column that frame's entries are flipped in place.
    0x101: 3,
    0x102: 3,
    # A Yellow Bullet Bill Blaster's Init faces it right (CODE_05D228) where
    # its Main faces it left (CODE_058044) with the player up and left.
    0x079: 3,
    # A Vertical Cloud Drop's Init gives it the animation frame its Main
    # gives the other direction (CODE_06BA88): frame 2 is upside down.
    0x0EA: 3,
    # These Inits leave the facing the spawn gave (0, the camera's scroll
    # direction) and their first Main sets it, after the OAM pass has drawn
    # frame 2 with the spawn's: toward the player, by random, or turned.
    0x017: 3,  # main_frog_pirate (CODE_0EE571): by random
    0x020: 3,  # main_bandit (CODE_0ECDB8): by random, or toward the player
    0x037: 3,  # main_grim_leecher: toward the player
    0x058: 3,  # main_toadies (CODE_0EDCF2): toward the player
    0x063: 3,  # main_muddy_buddy (CODE_05E6F7): by random
    0x071: 3,  # main_big_boo (CODE_0CD9D3)
    0x078: 3,  # main_bullet_bill_blaster (CODE_05D531): toward the player
    0x07A: 3,  # as $078
    0x082: 3,  # main_chain_chomp (CODE_0594A1): toward the player, or by random
    0x090: 3,  # main_dangling_ghost (CODE_06D589): toward the player
    0x092: 3,  # main_melon_bug (CODE_05FA42): toward the player
    0x0F5: 3,  # main_slugger
    0x119: 3,  # main_spooky (CODE_05EC54): turned, standing still
    0x11A: 3,  # main_green_glove (CODE_07A1EB): turned, its turn timer at 0
    0x11B: 3,  # main_lakitu (CODE_07A754): toward the player
    0x143: 3,  # main_spray_fish (CODE_07BF39): toward the player
    0x1A5: 3,  # main_grinder_common (CODE_02B1F7): by the player's side
    0x1AA: 3,  # main_hot_lips (CODE_0CBA9C): toward the player
    0x1AC: 3,  # main_frog (CODE_0F91D5): by random
}
CAMERA_X = ram.gsuram("EXRAM_YI_Global_Layer1XPosLo")
CAMERA_Y = ram.gsuram("EXRAM_YI_Global_Layer1YPosLo")
CAMERA_COPY_X = ram.wram("RAM_YI_Global_Layer1XPosLo")
CAMERA_COPY_Y = ram.wram("RAM_YI_Global_Layer1YPosLo")
#: The terrain cache: the Map16 words of the screen a SuperFX tile probe
#: (``CODE_bg_unit_read_short``) reads from, a ring of 32 columns by 16 rows
#: by the level's cell. The probe reads it for a pixel inside the window at
#: the camera's tile, a screen wide and 14 rows tall, and the level's buffer
#: outside it.
TERRAIN_CACHE = ram.gsuram("EXRAM_YI_Level_BG1ForegroundMap16Cache")
TERRAIN_LEFT = ram.gsuram("EXRAM_YI_Global_LeftmostTileXLo")
TERRAIN_TOP = ram.gsuram("EXRAM_YI_Global_UppermostTileYLo")
#: The scroll's column stream: one 16-row column of the buffer into the
#: cache, from the camera's row (a ``JSR`` routine of bank ``$10``, A its
#: column less :data:`STREAM_AHEAD` while :data:`SCROLL_DIRECTION` says
#: right). The level's entry streams the screen with it, a column at a time.
#: At :data:`COLUMN_CACHED` the cache is written and the SuperFX is about to
#: build the column's VRAM tilemap, which the capture does not want.
NEW_COLUMN = "CODE_init_new_column"
COLUMN_CACHED = "CODE_109138"
STREAM_AHEAD = 0x100
SCROLL_DIRECTION = ram.wram("RAM_YI_Level_CameraMovingDirXLo")
#: The columns streamed for a screen: its 16, and the one it is scrolling
#: onto.
STREAMED_COLUMNS = 17
TERRAIN_CACHE_LENGTH = 0x400
#: Caches the stream filled, by the level's buffer and screen table and the
#: window: the same fill again is written back, not streamed.
STREAMED_KEPT = 64
_streamed: OrderedDict[tuple[bytes, tuple[int, int]], bytes] = OrderedDict()

#: The OAM buffer: 256 entries of four words, screen X, screen Y, tile and
#: attributes, size. Then the words holding the next free entry, and the
#: first of the player's block of 20, which the OAM pass reserves at the
#: player's priority.
OAM_BUFFER = ram.gsuram("EXRAM_YI_Global_OAMBuffer")
OAM_ENTRY = 8
OAM_NEXT = ram.gsuram("EXRAM_YI_Global_OAMNextFreeSlotPtrLo")
PLAYER_BLOCK = ram.gsuram("EXRAM_YI_Player_AboveLayerOAMPtrLo")
PLAYER_ENTRIES = 20
#: An entry's X when ``CODE_oam_clear`` parked it.
PARKED_X = 0x8000
#: The visible picture.
SCREEN_WIDTH = 256
SCREEN_HEIGHT = 224

#: Where the record's cell is put on the screen: its top-left pixel, the cell
#: centred.
SCREEN_CELL_X = 0x78
SCREEN_CELL_Y = 0x68
SCREEN_CELL = (SCREEN_CELL_X, SCREEN_CELL_Y)
#: Elsewhere on the screen, to tell art the screen placed from art the level
#: did.
SCREEN_CELL_MOVED = (SCREEN_CELL_X + 0x20, SCREEN_CELL_Y + 0x20)
#: Frames a record still changing after :data:`MAX_FRAMES` may take to come
#: on screen whole: a Flyguy waits for its timer, then drifts in from the
#: screen's edge; a Balloon Platform generator's balloon rises in from
#: below, whole by about frame 105.
LONG_FRAMES = 120
#: Frames run, with and without the record, before the pictures are compared.
DIFFERENCE_FRAMES = 4
#: The first line of the picture the core outputs that is the screen's line 0.
PICTURE_TOP = 6
#: The band round the screen's edge left out of the comparison: the rows and
#: columns of Layer 1 the camera streams in are drawn there a frame apart.
SCREEN_EDGE = 16
#: A group of differing pixels thinner than this is noise.
LEAST_SHOWN = 4
#: A difference this wide or this tall is the whole screen changing.
MOST_OF_SCREEN = (192, 160)
#: Frames run after the spawn before giving up on a record that draws nothing.
#: Over every shipped level's own stream, all but a few dozen of the records
#: that draw do so on frame 2, and all but ten by frame 12.
MAX_FRAMES = 12
#: Frames running a family that draws nothing must stay unchanged to be
#: still.
STILL_FRAMES = 2

#: How far the player is put from the record's cell on each axis, in pixels:
#: far enough that no sprite sees him (``docs/yi/sprite-capture.md``). Up and
#: left, or down and right where that would leave the level.
PLAYER_FAR = 0x180

SPAWN_SCAN = "CODE_check_newspr_screen"
#: The game loop, where the 65816 waits for the NMI with the frame's work
#: done, and where it starts a frame once the NMI has run.
GAME_LOOP = "CODE_GameLoop"
FRAME_START = "CODE_008130"
#: The level frame's OAM pass, after its camera update.
OAM_PASS = "CODE_0394D3"
#: Frames a game frame may take before the capture calls the game hung.
FRAME_WAIT = 8


@dataclass(frozen=True)
class Record:
    """One record of a sprite stream: the sprite's ID and its cell."""

    sprite: int
    x: int
    y: int


def records(stream: bytes) -> list[Record]:
    """The records of a sprite stream, to its terminator
    (:func:`yi_tools.level_data.decode_sprite_record`)."""
    found = []
    for at in range(0, len(stream), SPRITE_RECORD_LENGTH):
        if stream[at : at + 2] == SPRITE_TERMINATOR:
            return found
        found.append(
            Record(*decode_sprite_record(stream[at : at + SPRITE_RECORD_LENGTH]))
        )
    raise ValueError(f"the sprite stream has no $FF $FF after {len(found)} records")


@dataclass(frozen=True)
class Entry:
    """One OAM entry as the buffer holds it: screen position, sixteen bits
    signed; the low-table tile byte; the attribute byte ``vhoopppN``; and
    whether it is the large size."""

    x: int
    y: int
    tile: int
    attributes: int
    large: bool


@dataclass(frozen=True)
class Drawn:
    """What the game drew for a record, at the frame it is harvested.

    ``entries`` are front to back, as the buffer holds them (a lower index
    is in front). ``x``, ``y`` is where the screen's top-left pixel is in the
    level, so an entry's level pixel is its position plus these. ``vram`` and
    ``cgram`` are the PPU's as the entries are shown; ``obsel`` the sprite
    size and character registers as :func:`object_select` reads them."""

    entries: tuple[Entry, ...]
    x: int
    y: int
    vram: bytes
    cgram: bytes
    obsel: ObjectSelect
    frame: int


class Ended(Enum):
    """Why a capture has no entries to show."""

    #: A special sprite: a controller, never captured.
    SPECIAL = "special"
    #: Nothing of the record is left: it despawned, or spawned nothing.
    GONE = "gone"
    #: Alive, drawing nothing, and nothing of it changing from one frame to
    #: the next: it waits on something the capture does not do.
    STILL = "still"
    #: Alive and changing, and still drawing nothing when the frames ran out.
    RUNNING = "running"
    #: The game hung: the spawn scan ran past its cycle budget
    #: (:meth:`~yi_tools.emu.core.MesenCore.call`), or a frame did not reach
    #: its next stop within :data:`FRAME_WAIT` frames. Either is the game's:
    #: a capture from the same state with the same writes hangs at the same
    #: point. The core's wall-clock deadline behind both ends the same way,
    #: but only on a host stalled for its tens of seconds.
    HUNG = "hung"


@dataclass(frozen=True)
class Shown:
    """What a record changed on the screen: the box round the pixels that
    differ, as the PPU output them (RGB555 words, little-endian, row-major),
    and which of them differ (1) and which are the screen's own (0). ``x``,
    ``y`` is the box's top-left pixel in the level."""

    x: int
    y: int
    width: int
    height: int
    pixels: bytes
    differs: bytes


@dataclass(frozen=True)
class ObjectSelect:
    """OBSEL as the core decodes it: the size pair (0 is 8 and 16), and the
    byte addresses in VRAM of characters 0 and 256."""

    size: int
    low: int
    high: int


def object_select(core: MesenCore) -> ObjectSelect:
    ppu = core.ppu_state()
    # The core keeps both as word addresses, the gap with its 1 added.
    base = ppu.oam_base_address
    return ObjectSelect(
        ppu.oam_mode, base * 2, (base + ppu.oam_address_offset) * 2 % 0x10000
    )


def _word(core: MesenCore, offset: int) -> int:
    return core.read_word("gsuram", offset)


def _set_word(core: MesenCore, offset: int, value: int) -> None:
    core.write_word("gsuram", offset, value & 0xFFFF)


def _signed(value: int) -> int:
    return value - 0x10000 if value & 0x8000 else value


def set_stream(core: MesenCore, pointer: int) -> None:
    """Point the spawn scan at the sprite stream at bus address ``pointer``."""
    core.write("gsuram", STREAM_POINTER, pointer.to_bytes(3, "little"))


def stream_pointer(core: MesenCore) -> int:
    """The bus address of the sprite stream the running level spawns from."""
    return int.from_bytes(core.read("gsuram", STREAM_POINTER, 3), "little")


def live_slots(core: MesenCore) -> list[int]:
    return [s for s in range(NORMAL_SLOTS) if _word(core, STATUS + SLOT * s)]


def empty_level_slots(core: MesenCore) -> None:
    """Empty every slot a level's sprites use and every ambient slot as
    ``CODE_despawn_sprite_free_slot`` does (status 0, draw priority ``$FF``,
    the dynamic tiles and the player's platform let go), and the special
    sprites, and lets go of what a despawn lets go of beside the slot (the
    Boo Guy groups' latches). The player's slots stay."""
    in_use = _word(core, DYNAMIC_IN_USE)
    platform = _word(core, PLAYER_PLATFORM)
    for slot in range(FIRST_LEVEL_SLOT, NORMAL_SLOTS):
        _set_word(core, STATUS + SLOT * slot, EMPTY)
        _set_word(core, DRAW_PRIORITY + SLOT * slot, NEVER_DRAWN)
        dynamic = _word(core, DYNAMIC_SLOT + SLOT * slot)
        if not dynamic & 0x8000:
            in_use &= ~_word(core, DYNAMIC_MASKS + dynamic)
        if platform == SLOT * slot:
            platform = 0
    for slot in range(AMBIENT_SLOTS):
        _set_word(core, AMBIENT_EXISTS + SLOT * slot, EMPTY)
        _set_word(core, AMBIENT_PRIORITY + SLOT * slot, NEVER_DRAWN)
    _set_word(core, DYNAMIC_IN_USE, in_use)
    _set_word(core, PLAYER_PLATFORM, platform)
    core.write("wram", SPECIAL_TABLE, bytes(SPECIAL_LENGTH))
    core.write("wram", BOO_GUY_LATCHES, bytes(BOO_GUY_LATCH_LENGTH))


def spawn(
    core: MesenCore,
    symbols: SymbolTable,
    index: int,
    count: int,
    record: Record,
    screen: tuple[int, int] = SCREEN_CELL,
    open_air: bool = False,
) -> int | None:
    """Spawn record ``index`` of the ``count`` in the stream by the game's own
    scan, with the camera putting its cell's top-left pixel at ``screen``;
    the slot it took, or ``None`` for a special sprite, which takes none and
    whose Init the scan runs. ``open_air`` is :func:`stream_terrain`'s."""
    if not 0 <= index < count <= MAX_SPRITE_RECORDS:
        raise ValueError(f"record {index} of {count}: a stream holds at most 256")
    before = set(live_slots(core))
    _scan(core, symbols, index, count, record, screen, open_air)
    spawned = [s for s in live_slots(core) if s not in before]
    if record.sprite >= FIRST_SPECIAL_SPRITE:
        # Its Init has run, and may have spawned normal sprites.
        return None
    if len(spawned) != 1:
        raise RuntimeError(
            f"the spawn scan filled slots {spawned} for record {index} "
            f"(${record.sprite:03X})"
        )
    slot = spawned[0]
    if _word(core, STAGE_ID + SLOT * slot) & 0xFF != index:
        raise RuntimeError(f"slot {slot} holds another record than {index}")
    return slot


def _scan(
    core: MesenCore,
    symbols: SymbolTable,
    index: int | None,
    count: int,
    record: Record,
    screen: tuple[int, int],
    open_air: bool = False,
) -> None:
    """The camera on ``record``'s cell and the game's spawn scan run, with
    every record of the ``count`` marked spawned but ``index`` (all of them
    for ``None``)."""
    flags = bytearray(MAX_SPRITE_RECORDS)
    flags[:count] = b"\xff" * count
    if index is not None:
        flags[index] = 0
    core.write("gsuram", SPAWN_FLAGS, bytes(flags))
    _point_camera(core, record, screen)
    stream_terrain(core, symbols, open_air)
    core.call(symbols.names[SPAWN_SCAN])


def buffer_entries(core: MesenCore) -> list[Entry]:
    """The OAM buffer's entries this frame, to the next free one."""
    end = _word(core, OAM_NEXT)
    raw = core.read("gsuram", OAM_BUFFER, max(0, end - OAM_BUFFER))
    entries = []
    for at in range(0, len(raw), OAM_ENTRY):
        x, y, tile, size = (
            int.from_bytes(raw[at + n : at + n + 2], "little") for n in (0, 2, 4, 6)
        )
        entries.append(
            Entry(_signed(x), _signed(y), tile & 0xFF, tile >> 8, bool(size & 2))
        )
    return entries


def _player_block(core: MesenCore) -> range:
    """The buffer entries of the player's block this frame."""
    first = (_word(core, PLAYER_BLOCK) - OAM_BUFFER) // OAM_ENTRY
    return range(first, first + PLAYER_ENTRIES)


def _blocks(core: MesenCore) -> dict[tuple[str, int], range]:
    """Per slot the OAM pass drew this frame, the buffer entries it gave it:
    from the slot's pointer to the next start of a block, the player's
    included. Two slots that start at one entry both get the block."""
    end = (_word(core, OAM_NEXT) - OAM_BUFFER) // OAM_ENTRY
    starts = {}
    for kind, table, count in (
        ("ambient", AMBIENT_OAM, AMBIENT_SLOTS),
        ("normal", OAM_INDEX, NORMAL_SLOTS),
    ):
        for slot in range(count):
            pointer = _word(core, table + SLOT * slot)
            if pointer != NOT_DRAWN:
                starts[kind, slot] = (pointer - OAM_BUFFER) // OAM_ENTRY
    player = _player_block(core)
    bounds = sorted({*starts.values(), player.start, player.stop, end})
    return {
        key: range(start, next((b for b in bounds if b > start), start))
        for key, start in starts.items()
    }


def forget_pointers(core: MesenCore) -> None:
    """Mark every slot not drawn, as a spawn does, so the next OAM pass
    leaves a pointer only in the slots it draws."""
    for slot in range(AMBIENT_SLOTS):
        _set_word(core, AMBIENT_OAM + SLOT * slot, NOT_DRAWN)
    for slot in range(NORMAL_SLOTS):
        _set_word(core, OAM_INDEX + SLOT * slot, NOT_DRAWN)


def on_screen(entry: Entry) -> bool:
    side = 16 if entry.large else 8
    return (
        entry.x != _signed(PARKED_X)
        and -side < entry.x < SCREEN_WIDTH
        and -side < entry.y < SCREEN_HEIGHT
    )


def _wholly_on_screen(entry: Entry) -> bool:
    side = 16 if entry.large else 8
    return 0 <= entry.x <= SCREEN_WIDTH - side and 0 <= entry.y <= SCREEN_HEIGHT - side


def family_entries(
    core: MesenCore,
    player_slots: set[int],
    ambient: bool = True,
    off_screen: bool = False,
) -> list[Entry]:
    """The on-screen entries of this frame's buffer that belong to no slot of
    ``player_slots`` and are not the player's block, front to back; those of
    ambient sprites only when ``ambient``. With ``off_screen``, those off the
    screen too, all but the parked: a slot drawn at the screen's edge has
    entries the NMI drops."""
    entries = buffer_entries(core)
    theirs = set(_player_block(core))
    ours: set[int] = set()
    for (kind, slot), block in _blocks(core).items():
        if kind == "ambient" and not ambient:
            theirs.update(block)
        else:
            (theirs if kind == "normal" and slot in player_slots else ours).update(
                block
            )
    kept = _not_parked if off_screen else on_screen
    return [
        entries[n]
        for n in sorted(ours - theirs)
        if n < len(entries) and kept(entries[n])
    ]


def _not_parked(entry: Entry) -> bool:
    return entry.x != _signed(PARKED_X)


def player_entries(core: MesenCore) -> list[Entry]:
    """The on-screen entries of this frame's buffer that draw the player,
    front to back: Yoshi's block and the block of Baby Mario's slot (the
    slot holding :data:`BABY_MARIO_ID`), when he has one."""
    entries = buffer_entries(core)
    his = set(_player_block(core))
    blocks = _blocks(core)
    for slot in live_slots(core):
        if _word(core, SPRITE_ID + SLOT * slot) == BABY_MARIO_ID:
            his.update(blocks.get(("normal", slot), ()))
    return [
        entries[n]
        for n in sorted(his)
        if 0 <= n < len(entries) and on_screen(entries[n])
    ]


def player_position(core: MesenCore) -> tuple[int, int]:
    """The player's position in the level, in pixels."""
    return _word(core, PLAYER_X), _word(core, PLAYER_Y)


def camera(core: MesenCore) -> tuple[int, int]:
    """Where the screen's top-left pixel is in the level."""
    return _signed(_word(core, CAMERA_X)), _signed(_word(core, CAMERA_Y))


def _alive(core: MesenCore, player_slots: set[int]) -> bool:
    """Whether anything the record is, or spawned, is still there: a slot
    that is not the player's, an ambient sprite or a special sprite."""
    return (
        any(slot not in player_slots for slot in live_slots(core))
        or any(_word(core, AMBIENT_EXISTS + SLOT * s) for s in range(AMBIENT_SLOTS))
        or any(core.read("wram", SPECIAL_TABLE, SPECIAL_LENGTH))
    )


def _family_state(core: MesenCore, player_slots: set[int]) -> bytes:
    """Every table of each live slot that is not the player's and of each
    ambient sprite, and the special sprites' table: what the family keeps of
    itself from one frame to the next. Empty slots are left out: the pages
    hold other things there that change every frame."""
    end = NORMAL_TABLES[-1] + NORMAL_SLOTS * SLOT
    tables = core.read("gsuram", SLOT_PAGES, end - SLOT_PAGES)
    normal = [s for s in live_slots(core) if s not in player_slots]
    ambient = [
        s for s in range(AMBIENT_SLOTS) if _word(core, AMBIENT_EXISTS + SLOT * s)
    ]
    kept = bytearray(core.read("wram", SPECIAL_TABLE, SPECIAL_LENGTH))
    for starts, slots in ((NORMAL_TABLES, normal), (AMBIENT_TABLES, ambient)):
        for table in starts:
            for slot in slots:
                at = table - SLOT_PAGES + slot * SLOT
                kept += tables[at : at + SLOT]
    return bytes(normal) + b"/" + bytes(ambient) + bytes(kept)


def game_frame(core: MesenCore, symbols: SymbolTable) -> None:
    """Run the game's next frame to its end: from the game loop, past the
    NMI that releases it, back to the loop with the OAM buffer built."""
    core.run_to(symbols.names[FRAME_START], max_frames=FRAME_WAIT)
    core.run_to(symbols.names[GAME_LOOP], max_frames=FRAME_WAIT)


def _set_camera(core: MesenCore, at: tuple[int, int]) -> None:
    """Put the screen's top-left pixel at ``at`` in the level, and the copy
    the spawn scan reads with it."""
    for word, copy, value in (
        (CAMERA_X, CAMERA_COPY_X, at[0]),
        (CAMERA_Y, CAMERA_COPY_Y, at[1]),
    ):
        _set_word(core, word, value)
        core.write_word("wram", copy, value & 0xFFFF)


def stream_terrain(
    core: MesenCore, symbols: SymbolTable, open_air: bool = False
) -> None:
    """Fill the terrain cache for the camera as the level's entry does, by
    the game's own column stream, and put its window there: what the cache
    holds had the game scrolled to the camera over the level's buffer.

    The stream runs on the 65816 alone from a snapshot put back after it,
    stopped at :data:`COLUMN_CACHED` in each column: only the cache it filled
    and its window are carried into the machine. Run whole, from the game
    loop, it hung in a capture of level $1D. A fill of the same buffer,
    screen table and window is written back as it came out: the stream is a
    function of them alone.

    With ``open_air`` the cache is cleared instead: every probe inside the
    window finds tile ``$0000``, open air, whatever the level holds there."""
    x, y = camera(core)
    window = _tile_of((x, y))
    if open_air:
        core.write("gsuram", TERRAIN_CACHE, bytes(TERRAIN_CACHE_LENGTH))
        _set_word(core, TERRAIN_LEFT, window[0])
        _set_word(core, TERRAIN_TOP, window[1])
        return
    level = core.read("wram", objects.BUFFER, objects.BUFFER_LENGTH) + core.read(
        "gsuram", objects.SCREENS, objects.SCREEN_COUNT
    )
    key = (hashlib.sha1(level).digest(), window)
    cache = _streamed.get(key)
    if cache is None:
        cache = _stream_columns(core, symbols, x)
        _streamed[key] = cache
        if len(_streamed) > STREAMED_KEPT:
            _streamed.popitem(last=False)
    else:
        _streamed.move_to_end(key)
    core.write("gsuram", TERRAIN_CACHE, cache)
    _set_word(core, TERRAIN_LEFT, window[0])
    _set_word(core, TERRAIN_TOP, window[1])


def _stream_columns(core: MesenCore, symbols: SymbolTable, x: int) -> bytes:
    """The terrain cache once the column stream has run for the screen at
    camera X ``x`` and the camera's row; the machine as it was."""
    before = core.snapshot()
    stream, cached = symbols.names[NEW_COLUMN], symbols.names[COLUMN_CACHED]
    core.write_word("wram", SCROLL_DIRECTION, 0)
    first = (x & ~0xF) - STREAM_AHEAD
    for column in range(STREAMED_COLUMNS):
        try:
            core.call_cpu_only(
                stream,
                a=(first + column * 0x10) & 0xFFFF,
                p=0x00,
                dbr=stream >> 16,
                returns="rts",
                stops=(cached,),
            )
        except CallStopped as stopped:
            if stopped.address != cached:
                raise
        else:
            raise RuntimeError(f"${stream:06X} returned before ${cached:06X}")
    cache = core.read("gsuram", TERRAIN_CACHE, TERRAIN_CACHE_LENGTH)
    core.restore(before)
    return cache


def _tile_of(at: tuple[int, int]) -> tuple[int, int]:
    """The cache window's corner for the screen at ``at``: the tile its
    top-left pixel is in, as words."""
    return at[0] & 0xFFF0, at[1] & 0xFFF0


def _pinned_frame(
    core: MesenCore,
    symbols: SymbolTable,
    at: tuple[int, int],
    counter: int | None = None,
    open_air: bool = False,
) -> None:
    """:func:`game_frame`, with the camera put back where the spawn put it
    just before the OAM pass: the frame's camera update moves it, and
    streams the terrain cache for where it got, before the pass draws and
    despawns; the cache is streamed again for the pinned camera
    (:func:`stream_terrain`). With ``counter``, :data:`FRAME_COUNTER` is set
    there too, one short of it: the sprite loop's step brings it to
    ``counter`` for every Init and Main of the frame, and so for the entries
    the next pass draws.

    Two stops a frame, each costing the core's wake from a pause (about
    2 ms on Windows and 0.2 ms on Linux, against about 5 ms of emulation a
    frame): the pass comes after the frame starts, so that stop needs none
    before it."""
    core.run_to(symbols.names[OAM_PASS], max_frames=FRAME_WAIT)
    _set_camera(core, at)
    if (_word(core, TERRAIN_LEFT), _word(core, TERRAIN_TOP)) != _tile_of(at):
        # The frame's camera update moved it, and streamed for where it got.
        stream_terrain(core, symbols, open_air)
    if counter is not None:
        _set_word(core, FRAME_COUNTER, counter - 1)
    core.run_to(symbols.names[GAME_LOOP], max_frames=FRAME_WAIT)
    if counter is not None and _word(core, FRAME_COUNTER) != counter & 0xFFFF:
        raise RuntimeError(
            f"the sprite loop did not step the frame counter to ${counter:04X}"
        )


def far_from(record: Record) -> tuple[int, int]:
    """Where the player stands for a capture, from the record's cell: up and
    left by :data:`PLAYER_FAR`, or down and right on an axis where that
    would put him outside the level, where sprites do not behave as in
    play."""
    return tuple(
        -PLAYER_FAR if cell * 16 >= PLAYER_FAR else PLAYER_FAR
        for cell in (record.x, record.y)
    )


def draw(
    core: MesenCore,
    symbols: SymbolTable,
    stream: list[Record],
    index: int,
    player: tuple[int, int] | None = None,
    max_frames: int = MAX_FRAMES,
    screen: tuple[int, int] = SCREEN_CELL,
    whole: bool = False,
    free: bool = False,
    baby_off: bool = False,
    form: int | None = None,
    transformed: bool = False,
    dance: bool = False,
    ambient: bool = True,
    open_air: bool = False,
    stock: Mapping[int, int | None] | None = None,
) -> Drawn | Ended:
    """What the game draws for record ``index`` of ``stream``, the sprite
    stream the running level spawns from (:func:`set_stream`), alone; or why
    it has nothing to show (:class:`Ended`).

    From a running level stopped in the game loop with its frame done, as
    :func:`game_frame` leaves it. ``player`` is where the player stands, in
    pixels from the record's cell, held there; :func:`far_from` by default.
    ``screen`` is where the cell's top-left pixel is put on the screen.
    ``whole`` waits for a frame whose entries, those off the screen
    included, lie wholly on the screen, as many as the frame before: a
    sprite coming in from the edge, all in.
    ``free`` runs it with the player in play rather than frozen, ``baby_off`` with
    Baby Mario off his back (:data:`BABY_MARIO`), ``form`` with the player
    in that form (:data:`PLAYER_FORM`), ``transformed`` with Yoshi
    transformed (:data:`TRANSFORM_TIMER`), ``dance`` with a spear dance
    started (:data:`SPEAR_DANCE`). Not ``ambient`` leaves the ambient sprites
    out of the picture: the dust, splashes and puffs of what a second capture
    changed. ``open_air`` runs it with the terrain around it open air
    (:func:`stream_terrain`), for a sprite its terrain holds back.
    ``stock`` is the custom sprites the ROM has, each ID with its base or
    ``None`` for none: a record of one is captured under its base's
    :data:`FRAME_EXCEPTIONS` and :data:`FIRST_FRAMES`, and one with no base
    under none of them. A game
    that hangs is :data:`Ended.HUNG`. The machine is left wherever the
    capture ended: restore a snapshot before the next."""
    record = stream[index]
    if record.sprite >= FIRST_SPECIAL_SPRITE:
        # A controller: what it spawns, often at the screen's edge, is not a
        # picture of it.
        return Ended.SPECIAL
    player_slots = _stage(core, record, player, frozen=not free)
    if baby_off:
        _set_word(core, BABY_MARIO, 0)
    if form is not None:
        _set_word(core, PLAYER_FORM, form)
    if transformed:
        _set_word(core, TRANSFORM_TIMER, 0x100)
        core.write_word("wram", TRANSFORMED, 1)
    if dance:
        core.write_word("wram", SPEAR_DANCE, 1)
    try:
        slot = spawn(core, symbols, index, len(stream), record, screen, open_air)
        return _harvest(
            core,
            symbols,
            slot,
            player_slots,
            record,
            max_frames,
            whole,
            ambient,
            open_air,
            record.sprite if stock is None else stock.get(record.sprite, record.sprite),
        )
    except TimeoutError:
        return Ended.HUNG


def _harvest(
    core: MesenCore,
    symbols: SymbolTable,
    slot: int,
    player_slots: set[int],
    record: Record,
    max_frames: int,
    whole: bool,
    ambient: bool,
    open_air: bool,
    stock: int | None,
) -> Drawn | Ended:
    """:func:`draw`'s frames, from the spawn: the harvest or an early stop,
    under ``stock``'s frame tables."""
    pinned = camera(core)
    counter = FRAME_EXCEPTIONS.get(stock)
    first = FIRST_FRAMES.get(stock, 1)
    before = None
    unchanged = 0
    shown = 0
    for frame in range(1, max_frames + 1):
        initialised = _word(core, STATUS + SLOT * slot) != SPAWNED
        forget_pointers(core)
        _pinned_frame(core, symbols, pinned, counter, open_air)
        if not _alive(core, player_slots):
            return Ended.GONE
        entries = family_entries(core, player_slots, ambient)
        if not entries:
            now = _family_state(core, player_slots)
            unchanged = unchanged + 1 if now == before else 0
            if unchanged >= STILL_FRAMES:
                return Ended.STILL
            before = now
        if whole and entries:
            # Off the screen too: a sprite coming in from the edge has
            # entries still wholly beyond it, and none of those is on it.
            every = family_entries(core, player_slots, ambient, off_screen=True)
            count, shown = shown, len(every)
            if count != len(every) or not all(map(_wholly_on_screen, every)):
                continue
        if initialised and entries and frame >= first:
            x, y = pinned
            # The next NMI sends this buffer to OAM and the frame's dynamic
            # tiles to VRAM: the picture that shows these entries.
            core.run_to(symbols.names[FRAME_START], max_frames=FRAME_WAIT)
            return Drawn(
                tuple(entries),
                x,
                y,
                core.dump("vram"),
                core.dump("cgram"),
                object_select(core),
                frame,
            )
    return Ended.RUNNING


def _stage(
    core: MesenCore,
    record: Record,
    player: tuple[int, int] | None,
    frozen: bool = True,
) -> set[int]:
    """Empty the level's slots and put the player where a capture of
    ``record`` wants him, frozen unless not ``frozen``; the player's own
    slots."""
    empty_level_slots(core)
    player_slots = set(live_slots(core))
    if player is None:
        player = far_from(record)
    _set_word(core, PLAYER_X, record.x * 16 + player[0])
    _set_word(core, PLAYER_Y, record.y * 16 + player[1])
    _set_word(core, PLAYER_STATE, PLAYER_FROZEN if frozen else PLAYER_PLAYING)
    return player_slots


def difference(
    core: MesenCore,
    symbols: SymbolTable,
    stream: list[Record],
    index: int,
) -> Shown | None:
    """What record ``index`` changes on the screen's background layers: the
    same :data:`DIFFERENCE_FRAMES` run, the record in :data:`SCREEN_CELL`,
    with the record spawned and with nothing spawned, sprites hidden, and the
    pictures compared. ``None`` when they are the
    same, or when what differs is most of the screen (a record that moves
    the camera, a palette or a whole layer is not a picture of a thing).

    From the state :func:`draw` starts from; the machine is left wherever
    the second run ended."""
    record = stream[index]
    start = core.snapshot()
    pictures = []
    core.hide_layers("sprites")
    try:
        for spawned in (True, False):
            core.restore(start)
            _stage(core, record, None)
            if spawned:
                spawn(core, symbols, index, len(stream), record, SCREEN_CELL)
            else:
                # The same scan, spawning nothing: the record is all that differs.
                _scan(core, symbols, None, len(stream), record, SCREEN_CELL)
            pinned = camera(core)
            for _ in range(DIFFERENCE_FRAMES):
                _pinned_frame(core, symbols, pinned)
            core.run_to(symbols.names[FRAME_START], max_frames=FRAME_WAIT)
            pictures.append(core.frame_image())
    finally:
        core.hide_layers()
    return _differing(*pictures, pinned, SCREEN_CELL)


def _point_camera(core: MesenCore, record: Record, screen: tuple[int, int]) -> None:
    _set_camera(core, (record.x * 16 - screen[0], record.y * 16 - screen[1]))


def _differing(
    shown: Frame, plain: Frame, camera: tuple[int, int], cell: tuple[int, int]
) -> Shown | None:
    """The box round the pixels of the visible picture that differ: the
    group of them, joined through the 8 by 8 blocks they fall in, nearest to
    the record's cell on screen, inside :data:`SCREEN_EDGE`. A group thinner
    than :data:`LEAST_SHOWN` on either axis is the picture's own noise."""
    width = shown.width
    a, b = shown.pixels, plain.pixels
    changed = set()
    for y in range(SCREEN_EDGE, SCREEN_HEIGHT - SCREEN_EDGE):
        row = (y + PICTURE_TOP) * width * 2
        if a[row : row + SCREEN_WIDTH * 2] == b[row : row + SCREEN_WIDTH * 2]:
            continue
        for x in range(SCREEN_EDGE, SCREEN_WIDTH - SCREEN_EDGE):
            if a[row + x * 2 : row + x * 2 + 2] != b[row + x * 2 : row + x * 2 + 2]:
                changed.add((x, y))
    blocks: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for x, y in changed:
        blocks.setdefault((x // 8, y // 8), []).append((x, y))
    groups = []
    unseen = set(blocks)
    while unseen:
        todo = [unseen.pop()]
        group: list[tuple[int, int]] = []
        while todo:
            bx, by = todo.pop()
            group += blocks[bx, by]
            for near in [(bx + i, by + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]:
                if near in unseen:
                    unseen.remove(near)
                    todo.append(near)
        xs = [x for x, _ in group]
        ys = [y for _, y in group]
        box = (min(xs), min(ys), max(xs) + 1, max(ys) + 1)
        if box[2] - box[0] >= LEAST_SHOWN and box[3] - box[1] >= LEAST_SHOWN:
            groups.append(box)
    if not groups:
        return None

    def apart(box: tuple[int, int, int, int]) -> int:
        return max(0, box[0] - cell[0] - 16, cell[0] - box[2]) + max(
            0, box[1] - cell[1] - 16, cell[1] - box[3]
        )

    left, top, right, bottom = min(groups, key=apart)
    if right - left > MOST_OF_SCREEN[0] or bottom - top > MOST_OF_SCREEN[1]:
        return None
    pixels, differs = bytearray(), bytearray()
    for y in range(top, bottom):
        for x in range(left, right):
            at = ((y + PICTURE_TOP) * width + x) * 2
            pixels += a[at : at + 2]
            differs.append((x, y) in changed)
    return Shown(
        camera[0] + left,
        camera[1] + top,
        right - left,
        bottom - top,
        bytes(pixels),
        bytes(differs),
    )
