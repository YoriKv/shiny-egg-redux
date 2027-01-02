"""What crosses the pipe between the editor and its emulator worker.

A frame is a four-byte big-endian length, that many bytes of UTF-8 JSON, then
the payloads whose lengths the JSON lists under ``blobs``. The bulk (VRAM, the
Map16 buffer, a stream) travels as payloads, never inside the JSON.

Standard library only, and no core: both processes import it, and
``shiny_egg/__main__.py`` reads :data:`WORKER_FLAG` before either is decided.
"""

from __future__ import annotations

import json
import struct
from collections.abc import Mapping
from dataclasses import asdict, astuple, dataclass
from types import MappingProxyType
from typing import Any, BinaryIO, ClassVar

from shiny_egg.crash import CrashReport, SuperFX
from shiny_egg.level_intro import Miss, Missed
from shiny_egg.level_snapshot import LevelSnapshot, LevelTables
from shiny_egg.play_request import (
    NO_ITEMS,
    NO_LOADOUT,
    Entry,
    HeldLevel,
    Item,
    Loadout,
    Pumped,
)
from shiny_egg.raster import Raster
from shiny_egg.sprite_art import (
    BUILT_RATES,
    InEffect,
    SpriteArt,
    color_mask,
    mask_colors,
    pack_characters,
    unpack_characters,
)
from yi_tools.level_data import SPRITE_RECORD_LENGTH

#: The argument that makes ``python -m shiny_egg`` the worker, not the editor.
WORKER_FLAG = "--emu-worker"

_LENGTH = struct.Struct(">I")
#: Limits on what a frame may claim, so a stream out of step is an error and
#: not an allocation: a header is a few hundred bytes, the largest payload VRAM.
MAX_HEADER = 1 << 20
MAX_BLOB = 1 << 24

#: The snapshot's byte fields, in the order their payloads travel.
_FIELDS = (
    "tilemap",
    "screens",
    "vram",
    "cgram",
    "map16_offsets",
    "map16_tiles",
    "object_properties",
    "header_bits",
    "sprite_files",
    "spriteset_files",
    "bg_types",
    "slope_panels",
    "pipe_entries",
    "registers",
    "gradient",
)


class ProtocolError(RuntimeError):
    """The stream ended or carried something that is not a frame."""


#: What a child is opened for: drawing levels, or playing one
#: (``docs/editor/test-level.md``).
MODE_RENDER = "render"
MODE_PLAY = "play"
#: A child that plays ``.spc`` files, no ROM at all (``docs/editor/audio.md``).
MODE_AUDITION = "audition"
#: The empty patch set: the built ROM as it is.
NO_PATCHES: Mapping[int, bytes] = MappingProxyType({})

#: A patch set as it travels: ``(offset, bytes)`` pairs in offset order.
type PatchItems = tuple[tuple[int, bytes], ...]


def patch_items(patches: Mapping[int, bytes]) -> PatchItems:
    """A patch set (headerless ROM offset, or an offset into the MSU-1 data
    file under :data:`~shiny_egg.preview.DATA_FILE`, to the bytes shown
    there) in the one order two equal sets share."""
    return tuple(sorted((offset, bytes(data)) for offset, data in patches.items()))


@dataclass(frozen=True)
class Open:
    """Load a built ROM, with its two symbol files beside it, and boot it,
    in a core for ``mode``; a play core with sound unless ``audio`` is off."""

    op: ClassVar[str] = "open"
    rom: str
    mode: str = MODE_RENDER
    audio: bool = True


@dataclass(frozen=True)
class Audition:
    """Audition: play the ``.spc`` at ``spc`` from its start until told
    otherwise, in place of what was playing."""

    op: ClassVar[str] = "audition"
    spc: str


@dataclass(frozen=True)
class Silence:
    """Audition: stop what is playing; nothing playing is no error."""

    op: ClassVar[str] = "silence"


@dataclass(frozen=True)
class LoadLevel:
    """Level-data ID ``level`` as a snapshot, entered in ``world`` (1 to 6),
    its decorations drawn from ``seed``, from ``stream``: the whole object
    stream, header, records and exits, loaded in place of the ROM's. With
    what its Graphic/Palette Changers name
    (:class:`shiny_egg.bg1_regions.Wanted`): the LZ2 files ``files``, the BG1
    palettes ``palettes``, and the BG1 tilesets ``tilesets`` for the tile
    animation (:attr:`LevelSnapshot.layer1_files`)."""

    op: ClassVar[str] = "load"
    level: int
    world: int
    seed: int
    stream: bytes
    files: tuple[int, ...] = ()
    palettes: tuple[int, ...] = ()
    tilesets: tuple[int, ...] = ()


@dataclass(frozen=True)
class DrawSprites:
    """What the game draws for each record of the sprite stream ``sprites``
    (with its terminator) that ``wanted`` names by index, in that order,
    spawned alone in level-data ID ``level`` as the object stream ``stream``
    stamps it, entered in ``world``, decorations drawn from ``seed``.
    ``changed`` has what is in effect at each record of the stream, wanted or
    not, where a Sprite Graphics Changer makes it other than the level's own,
    by index in order. ``bg2_rates`` has BG2's rates of the level's scroll
    setting where they are not the ROM's, for the records of
    :data:`~shiny_egg.sprite_art.SCROLLED_BY_BG2`."""

    op: ClassVar[str] = "sprites"
    level: int
    world: int
    seed: int
    stream: bytes
    sprites: bytes
    wanted: tuple[int, ...]
    changed: tuple[tuple[int, InEffect], ...] = ()
    bg2_rates: bytes = BUILT_RATES


@dataclass(frozen=True)
class DrawPlayer:
    """The player standing at a level's start as a build with the set shown
    would draw him, or a part of drawing him: answered ``None`` until a part
    finishes him (``Session.draw_player``)."""

    op: ClassVar[str] = "player"


@dataclass(frozen=True)
class CheckIntro:
    """Whether Yoshi lands at the entrance of 1-1 entered from the map on
    ``numbers`` for :data:`shiny_egg.level_intro.NUMBERS`."""

    op: ClassVar[str] = "intro"
    numbers: tuple[int, ...]


@dataclass(frozen=True)
class ShowPatches:
    """Show ``patches`` over the built ROM and its MSU-1 data file from now
    on, in place of the set shown before: the bytes that set replaced are
    the build's again.
    Sent only when the set changes, and to every new child before its first
    request that carries one."""

    op: ClassVar[str] = "patches"
    patches: PatchItems


@dataclass(frozen=True)
class KeepLevels:
    """Keep warm-state files for ``levels`` alone, the levels with a tab:
    every other file in the folder beside the ROM is deleted, and from now
    on a file is written only for one of them. Sent only when the set
    changes, and to every new child before its first request."""

    op: ClassVar[str] = "keep"
    levels: tuple[int, ...]


@dataclass(frozen=True)
class EnterLevel:
    """Play: enter the first of ``levels`` in ``world``, its decorations
    drawn from ``seed``, through an exit record at ``start`` (cells) or at
    the level's own entry, every one of ``levels`` placed for the run;
    without the entry's short cuts when ``clean``; starting with
    ``loadout``; played in world-map slot ``slot``."""

    op: ClassVar[str] = "enter"
    world: int
    slot: int
    seed: int
    levels: tuple[HeldLevel, ...]
    start: tuple[int, int] | None = None
    clean: bool = False
    loadout: Loadout = NO_LOADOUT


@dataclass(frozen=True)
class PrepareLevel(EnterLevel):
    """Play: everything :class:`EnterLevel` does up to keeping the state the
    run starts from; then the machine is left halted, the pad released and
    the sound down, so the same run entered after is a restore."""

    op: ClassVar[str] = "prepare"


@dataclass(frozen=True)
class EnterMap:
    """Play: the world map on ``world`` with worlds 1 to ``worlds`` open,
    eggs thrown Hasty when ``hasty`` and the pause screen holding ``items``,
    every one of ``levels`` placed for the run, left running (Test > Test
    World Map)."""

    op: ClassVar[str] = "map"
    world: int
    worlds: int
    levels: tuple[HeldLevel, ...]
    hasty: bool = False
    items: tuple[int, ...] = NO_ITEMS


@dataclass(frozen=True)
class EnterTitle:
    """Play: World ``world``'s title, or with ``cleared`` the island after
    World ``world`` is cleared; the stars of worlds 1 to ``stars``, Bowser's castle
    flagged with ``final_cleared``; every one of ``levels`` placed for the
    run, left running (Test Title Screen)."""

    op: ClassVar[str] = "title"
    world: int
    cleared: bool = False
    stars: int = 0
    final_cleared: bool = False
    levels: tuple[HeldLevel, ...] = ()


@dataclass(frozen=True)
class PowerOn:
    """Play: the built ROM from power-on, the patch set shown and every one
    of ``levels`` placed for the run, nothing entered, left running (Test >
    Test ROM)."""

    op: ClassVar[str] = "power_on"
    levels: tuple[HeldLevel, ...] = ()


@dataclass(frozen=True)
class Pump:
    """Play: the pause state in when given, then the next picture newer
    than ``seen`` or a heartbeat."""

    op: ClassVar[str] = "pump"
    seen: int = 0
    paused: bool | None = None
    #: Memory read with a new picture (:class:`~shiny_egg.play_request.Pumped`).
    reads: tuple[tuple[str, int, int], ...] = ()
    #: Whether the SuperFX's registers are read with it.
    superfx: bool = False


@dataclass(frozen=True)
class HoldButtons:
    """Play: hold exactly ``buttons``. The one request with no reply: the
    worker's reading thread applies it the moment it is read."""

    op: ClassVar[str] = "buttons"
    buttons: int


@dataclass(frozen=True)
class Peek:
    """Play: ``length`` bytes of ``memory`` (a ``yi_tools.emu.core`` name)
    from ``offset``, read while the run goes: for tests and probes."""

    op: ClassVar[str] = "peek"
    memory: str
    offset: int
    length: int


@dataclass(frozen=True)
class Idle:
    """Play: pause, releasing the buttons; the session and its states stay."""

    op: ClassVar[str] = "idle"


@dataclass(frozen=True)
class Advance:
    """Play: pause when running, then run one frame with what the pad
    holds."""

    op: ClassVar[str] = "advance"


@dataclass(frozen=True)
class Give:
    """Play: one more ``item`` on Yoshi's trail where he stands. Answered
    with why not, or ``None``."""

    op: ClassVar[str] = "give"
    item: Item


@dataclass(frozen=True)
class FillStars:
    """Play: the star counter at thirty. Answered with why not, or
    ``None``."""

    op: ClassVar[str] = "stars"


@dataclass(frozen=True)
class SetInvincible:
    """Play: Yoshi unhurt by sprites while ``on``, in every level from now
    on, until the run is idled."""

    op: ClassVar[str] = "invincible"
    on: bool


@dataclass(frozen=True)
class SetMuted:
    """Play: the run silent while ``on``, immediately and in every run from now
    on, until the run is idled."""

    op: ClassVar[str] = "muted"
    on: bool


@dataclass(frozen=True)
class PassBreak:
    """Play: the run stands stopped before a ``BRK``, ``COP``, ``WDM`` or
    ``STP``: execute it and run on (``docs/editor/test-debugging.md``)."""

    op: ClassVar[str] = "pass_break"


@dataclass(frozen=True)
class SetDebugging:
    """Play: from the next entry on, stop before every ``BRK``, ``COP``,
    ``WDM`` and ``STP`` and at the guards while ``on``, at the debugger
    flag's and the breakpoints' cost."""

    op: ClassVar[str] = "debugging"
    on: bool


@dataclass(frozen=True)
class SetSuperFXTrace:
    """Play: from the next entry on, keep the SuperFX's last instructions
    for a report while ``on``, at the trace logger's cost."""

    op: ClassVar[str] = "superfx_trace"
    on: bool


Request = (
    Open
    | LoadLevel
    | DrawSprites
    | DrawPlayer
    | CheckIntro
    | ShowPatches
    | KeepLevels
    | EnterLevel
    | PrepareLevel
    | EnterMap
    | EnterTitle
    | PowerOn
    | Pump
    | HoldButtons
    | Peek
    | Idle
    | Advance
    | Give
    | FillStars
    | SetInvincible
    | SetMuted
    | PassBreak
    | SetDebugging
    | SetSuperFXTrace
    | Audition
    | Silence
)

#: The kinds with no field but plain scalars, by op: each travels as its
#: fields by name. Every other kind has a branch in :func:`encode_request` and
#: :func:`decode_request`.
_PLAIN = {
    kind.op: kind
    for kind in (
        Open,
        Audition,
        Silence,
        DrawPlayer,
        HoldButtons,
        Peek,
        Idle,
        Advance,
        FillStars,
        SetInvincible,
        SetMuted,
        PassBreak,
        SetDebugging,
        SetSuperFXTrace,
    )
}


def write_message(stream: BinaryIO, header: dict[str, Any], blobs=()) -> None:
    encoded = json.dumps(
        {**header, "blobs": [len(blob) for blob in blobs]}, separators=(",", ":")
    ).encode()
    stream.write(_LENGTH.pack(len(encoded)) + encoded)
    for blob in blobs:
        stream.write(blob)
    stream.flush()


def read_message(stream: BinaryIO) -> tuple[dict[str, Any], list[bytes]]:
    """One frame. Raises :class:`ProtocolError` when the stream has ended."""
    (length,) = _LENGTH.unpack(_read(stream, _LENGTH.size))
    if length > MAX_HEADER:
        raise ProtocolError(f"a header of {length} bytes: the stream is out of step")
    try:
        header = json.loads(_read(stream, length))
        lengths = header["blobs"]
        if not all(type(n) is int and 0 <= n <= MAX_BLOB for n in lengths):
            raise ValueError(f"payload lengths {lengths}")
    except (ValueError, TypeError, KeyError) as error:
        raise ProtocolError(f"not a frame header: {error}") from error
    return header, [_read(stream, n) for n in lengths]


def _read(stream: BinaryIO, count: int) -> bytes:
    """Exactly ``count`` bytes: a pipe read may return fewer."""
    chunks = []
    remaining = count
    while remaining:
        chunk = stream.read(remaining)
        if not chunk:
            raise ProtocolError(
                "the stream ended"
                if remaining == count
                else f"the stream ended {remaining} bytes short of {count}"
            )
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def encode_request(request: Request) -> tuple[dict[str, Any], list[bytes]]:
    if type(request) in _PLAIN.values():
        return {"op": request.op, **vars(request)}, []
    if isinstance(request, EnterLevel):
        header = {
            "op": request.op,
            "world": request.world,
            "seed": request.seed,
            "levels": [held.level for held in request.levels],
            "start": None if request.start is None else list(request.start),
            "clean": request.clean,
            "loadout": _loadout_header(request.loadout),
            "slot": request.slot,
        }
        return header, _held_blobs(request.levels)
    if isinstance(request, EnterMap):
        header = {
            "op": request.op,
            "world": request.world,
            "worlds": request.worlds,
            "levels": [held.level for held in request.levels],
            "hasty": request.hasty,
            "items": list(request.items),
        }
        return header, _held_blobs(request.levels)
    if isinstance(request, EnterTitle):
        header = {
            "op": request.op,
            "world": request.world,
            "cleared": request.cleared,
            "stars": request.stars,
            "final_cleared": request.final_cleared,
            "levels": [held.level for held in request.levels],
        }
        return header, _held_blobs(request.levels)
    if isinstance(request, PowerOn):
        header = {
            "op": request.op,
            "levels": [held.level for held in request.levels],
        }
        return header, _held_blobs(request.levels)
    if isinstance(request, Pump):
        return {
            "op": request.op,
            "seen": request.seen,
            "paused": request.paused,
            "reads": [list(read) for read in request.reads],
            "superfx": request.superfx,
        }, []
    if isinstance(request, Give):
        return {"op": request.op, "item": str(request.item)}, []
    if isinstance(request, CheckIntro):
        return {"op": request.op, "numbers": list(request.numbers)}, []
    if isinstance(request, ShowPatches):
        offsets = [offset for offset, _ in request.patches]
        return {"op": request.op, "offsets": offsets}, [
            data for _, data in request.patches
        ]
    if isinstance(request, KeepLevels):
        return {"op": request.op, "levels": list(request.levels)}, []
    if isinstance(request, DrawSprites):
        header = {
            "op": request.op,
            "level": request.level,
            "world": request.world,
            "seed": request.seed,
            "wanted": list(request.wanted),
            "changed": [
                [at, one.files.hex(), one.palette] for at, one in request.changed
            ],
            "bg2_rates": request.bg2_rates.hex(),
        }
        return header, [request.stream, request.sprites]
    if isinstance(request, LoadLevel):
        header = {
            "op": request.op,
            "level": request.level,
            "world": request.world,
            "seed": request.seed,
            "files": list(request.files),
            "palettes": list(request.palettes),
            "tilesets": list(request.tilesets),
        }
        return header, [request.stream]
    raise TypeError(f"{type(request).__name__} has no codec")


def decode_request(header: dict[str, Any], blobs: list[bytes]) -> Request:
    op = header["op"]
    if op in _PLAIN:
        fields = {k: v for k, v in header.items() if k not in ("op", "blobs")}
        return _PLAIN[op](**fields)
    if op in (EnterLevel.op, PrepareLevel.op):
        start = header["start"]
        kind = PrepareLevel if op == PrepareLevel.op else EnterLevel
        return kind(
            header["world"],
            header["slot"],
            header["seed"],
            _held(header["levels"], blobs),
            None if start is None else tuple(start),
            header["clean"],
            _loadout(header["loadout"]),
        )
    if op == EnterMap.op:
        return EnterMap(
            header["world"],
            header["worlds"],
            _held(header["levels"], blobs),
            header["hasty"],
            tuple(header["items"]),
        )
    if op == EnterTitle.op:
        return EnterTitle(
            header["world"],
            header["cleared"],
            header["stars"],
            header["final_cleared"],
            _held(header["levels"], blobs),
        )
    if op == PowerOn.op:
        return PowerOn(_held(header["levels"], blobs))
    if op == Pump.op:
        return Pump(
            header["seen"],
            header["paused"],
            tuple(tuple(read) for read in header["reads"]),
            header["superfx"],
        )
    if op == Give.op:
        return Give(Item(header["item"]))
    if op == CheckIntro.op:
        return CheckIntro(tuple(header["numbers"]))
    if op == ShowPatches.op:
        return ShowPatches(tuple(zip(header["offsets"], blobs, strict=True)))
    if op == KeepLevels.op:
        return KeepLevels(tuple(header["levels"]))
    if op == LoadLevel.op:
        (stream,) = blobs
        return LoadLevel(
            header["level"],
            header["world"],
            header["seed"],
            stream,
            tuple(header["files"]),
            tuple(header["palettes"]),
            tuple(header["tilesets"]),
        )
    if op == DrawSprites.op:
        stream, sprites = blobs
        return DrawSprites(
            header["level"],
            header["world"],
            header["seed"],
            stream,
            sprites,
            tuple(header["wanted"]),
            tuple(
                (at, InEffect(bytes.fromhex(files), palette))
                for at, files, palette in header["changed"]
            ),
            bytes.fromhex(header["bg2_rates"]),
        )
    raise ProtocolError(f"no request is called {op!r}")


def _held_blobs(levels: tuple[HeldLevel, ...]) -> list[bytes]:
    """Each held level's two streams, as payloads in order."""
    return [part for held in levels for part in held[1:]]


def _held(levels: list[int], blobs: list[bytes]) -> tuple[HeldLevel, ...]:
    return tuple(
        HeldLevel(level, blobs[2 * n], blobs[2 * n + 1])
        for n, level in enumerate(levels)
    )


def _loadout_header(loadout: Loadout) -> dict[str, Any]:
    return {**asdict(loadout), "items": list(loadout.items)}


def _loadout(header: dict[str, Any]) -> Loadout:
    return Loadout(**{**header, "items": tuple(header["items"])})


def _items(counts: tuple[int, ...]) -> str:
    """The pause screen's items in :func:`describe`'s line: how many of
    each by ID, or nothing for none."""
    held = (f"{n} of ${item:02X}" for item, n in enumerate(counts, 1) if n)
    said = ", ".join(held)
    return f", pause items {said}" if said else ""


#: The kinds :func:`describe` says the same of whatever they carry.
_PHRASES: dict[type, str] = {
    PowerOn: "powering the ROM on",
    Pump: "pumping the run",
    Idle: "idling the run",
    Advance: "advancing the run a frame",
    FillStars: "filling the star counter",
    PassBreak: "running the test on past where it stopped",
    DrawPlayer: "drawing the player under the patch set",
    CheckIntro: "checking the level intro",
    Silence: "stopping the audition",
}


def describe(request: Request) -> str:
    """A request in a phrase, for the line that reports a failure."""
    if type(request) in _PHRASES:
        return _PHRASES[type(request)]
    if isinstance(request, Open):
        return f"opening {request.rom}"
    if isinstance(request, EnterLevel):
        tested = request.levels[0].level
        loadout = request.loadout
        where = "its entry" if request.start is None else f"cell {request.start}"
        doing = "preparing" if isinstance(request, PrepareLevel) else "entering"
        if request.clean:
            doing += " clean"
        return (
            f"{doing} level ${tested:02X} at {where} (world {request.world}, "
            f"slot ${request.slot:02X}, "
            f"seed {request.seed}, {len(request.levels)} held, "
            f"{loadout.eggs} eggs, {loadout.keys} keys"
            f"{', no tutorials' if loadout.no_tutorials else ''}"
            f"{', hasty' if loadout.hasty else ''}{_items(loadout.items)})"
        )
    if isinstance(request, EnterMap):
        return (
            f"entering the world map on world {request.world} (worlds 1 to "
            f"{request.worlds} open, {len(request.levels)} held"
            f"{', hasty' if request.hasty else ''}{_items(request.items)})"
        )
    if isinstance(request, EnterTitle):
        what = "the island after" if request.cleared else "the title of"
        return (
            f"entering {what} world {request.world} ({len(request.levels)} held"
            f"{f', {request.stars} stars' if request.stars else ''}"
            f"{', 6-8 cleared' if request.final_cleared else ''})"
        )
    if isinstance(request, Peek):
        return f"reading {request.length} bytes of {request.memory}"
    if isinstance(request, Give):
        return f"giving Yoshi one more {request.item}"
    if isinstance(request, SetInvincible):
        return f"turning invincibility {'on' if request.on else 'off'}"
    if isinstance(request, SetMuted):
        return f"{'muting' if request.on else 'unmuting'} the run"
    if isinstance(request, SetDebugging):
        return f"turning debugging {'on' if request.on else 'off'}"
    if isinstance(request, SetSuperFXTrace):
        return f"turning the SuperFX trace {'on' if request.on else 'off'}"
    if isinstance(request, Audition):
        return f"playing {request.spc}"
    if isinstance(request, ShowPatches):
        size = sum(len(data) for _, data in request.patches)
        return f"showing {len(request.patches)} patches ({size} bytes) over the ROM"
    if isinstance(request, KeepLevels):
        return f"keeping the warm-state files of {len(request.levels)} levels"
    if isinstance(request, DrawSprites):
        count = len(request.sprites) // SPRITE_RECORD_LENGTH
        return (
            f"drawing {len(request.wanted)} of the {count} sprites of level "
            f"${request.level:02X} (world {request.world}, seed {request.seed})"
        )
    if isinstance(request, LoadLevel):
        variants = len(request.files) + len(request.palettes)
        return (
            f"loading level ${request.level:02X} (world {request.world}, "
            f"seed {request.seed}, {len(request.stream)}-byte stream"
            f"{f', {variants} BG1 variants' if variants else ''})"
        )
    raise TypeError(f"{type(request).__name__} has no phrase")


def encode_snapshot(snapshot: LevelSnapshot) -> tuple[dict[str, Any], list[bytes]]:
    cells = [cell for record in snapshot.footprints for cell in record]
    header = {
        "level": snapshot.level,
        "off_grid": snapshot.off_grid,
        "pages_spent": snapshot.pages_spent,
        "bg3_tilemap_loaded": snapshot.bg3_tilemap_loaded,
        "footprints": [len(record) for record in snapshot.footprints],
        "entrance": list(snapshot.entrance),
        "files": list(snapshot.layer1_files),
        "palettes": list(snapshot.palette_cgrams),
        "tilesets": list(snapshot.tileset_vrams),
    }
    blobs = [getattr(snapshot, name) for name in _FIELDS]
    return header, [
        *blobs,
        *snapshot.layer1_files.values(),
        *snapshot.palette_cgrams.values(),
        *snapshot.tileset_vrams.values(),
        struct.pack(f"<{len(cells)}H", *cells),
    ]


def decode_snapshot(header: dict[str, Any], blobs: list[bytes]) -> LevelSnapshot:
    *rest, packed = blobs
    fields, rest = rest[: len(_FIELDS)], rest[len(_FIELDS) :]
    parts = iter(rest)
    files, cgrams, vrams = (
        {number: next(parts) for number in header[name]}
        for name in ("files", "palettes", "tilesets")
    )
    cells = struct.unpack(f"<{len(packed) // 2}H", packed)
    footprints = []
    at = 0
    for count in header["footprints"]:
        footprints.append(cells[at : at + count])
        at += count
    return LevelSnapshot(
        level=header["level"],
        **dict(zip(_FIELDS, fields, strict=True)),
        bg3_tilemap_loaded=header["bg3_tilemap_loaded"],
        footprints=tuple(footprints),
        entrance=tuple(header["entrance"]),
        off_grid=header["off_grid"],
        pages_spent=header["pages_spent"],
        layer1_files=files,
        palette_cgrams=cgrams,
        tileset_vrams=vrams,
    )


def _placed(art: SpriteArt) -> list[int]:
    """An art's x, y, width and height, as a header carries them; its pixels
    go as a payload."""
    return [art.x, art.y, art.raster.width, art.raster.height]


def _art(
    placed: list[int],
    pixels: bytes,
    hidden: bool = False,
    colors: frozenset[int] = frozenset(),
    characters: frozenset[tuple[int, int, bytes]] = frozenset(),
) -> SpriteArt:
    """The art :func:`_placed` and its payload describe."""
    x, y, width, height = placed
    return SpriteArt(
        x, y, Raster(width, height, bytearray(pixels)), hidden, colors, characters
    )


def encode_not_drawn(
    message: str, mode: int, tables: LevelTables
) -> tuple[dict[str, Any], list[bytes]]:
    """The reply to a load of a level in a mode the worker does not draw: a
    refusal that carries the mode and the tables its files are read by."""
    return {"ok": False, "error": message, "not_drawn": mode}, list(astuple(tables))


def decode_not_drawn(
    header: dict[str, Any], blobs: list[bytes]
) -> tuple[int, LevelTables] | None:
    """The mode and the tables a refusal of a level not drawn carries, or
    ``None`` for any other refusal."""
    if "not_drawn" not in header:
        return None
    return header["not_drawn"], LevelTables(*blobs)


def encode_crash(report: CrashReport) -> dict[str, Any]:
    """The reply to a request the cartridge stopped: a refusal that carries
    the report."""
    return {
        "ok": False,
        "error": report.title,
        "crash": report.as_dict(),
    }


def decode_crash(header: dict[str, Any]) -> CrashReport | None:
    """The report a refusal carries, or ``None`` for one the cartridge did
    not make."""
    return CrashReport.from_dict(header["crash"]) if "crash" in header else None


def encode_arts(
    arts: tuple[SpriteArt | None, ...],
) -> tuple[dict[str, Any], list[bytes]]:
    """Per record its art's place, size, whether it is hidden, its colors
    as a :func:`~shiny_egg.sprite_art.color_mask` and its characters as
    :func:`~shiny_egg.sprite_art.pack_characters` wrote them, both in hex, or
    ``None``; a payload of pixels per art."""
    header = {
        "arts": [
            None
            if art is None
            else [
                *_placed(art),
                art.hidden,
                color_mask(art.colors).hex(),
                pack_characters(art.characters).hex(),
            ]
            for art in arts
        ],
    }
    return header, [bytes(art.raster.pixels) for art in arts if art is not None]


def decode_arts(
    header: dict[str, Any], blobs: list[bytes]
) -> tuple[SpriteArt | None, ...]:
    pixels = iter(blobs)
    return tuple(
        None
        if placed is None
        else _art(
            placed[:4],
            next(pixels),
            placed[4],
            mask_colors(bytes.fromhex(placed[5])),
            unpack_characters(bytes.fromhex(placed[6])),
        )
        for placed in header["arts"]
    )


def encode_opened(opened: dict[str, Any]) -> tuple[dict[str, Any], list[bytes]]:
    """An open's reply: what the session said, its ``player`` art, when it
    has one, as a place and a size with a payload of pixels."""
    said = dict(opened)
    player = said.pop("player", None)
    if player is None:
        return said, []
    said["player"] = _placed(player)
    return said, [bytes(player.raster.pixels)]


def decode_player(header: dict[str, Any], blobs: list[bytes]) -> SpriteArt:
    """The player art a render open's reply carries."""
    return _art(header["player"], blobs[0])


def encode_drawn_player(
    art: SpriteArt | None,
) -> tuple[dict[str, Any], list[bytes]]:
    """A :class:`DrawPlayer` reply: the art as an open's reply carries it, or
    ``None`` while it is not drawn yet."""
    if art is None:
        return {"player": None}, []
    return encode_opened({"player": art})


def decode_drawn_player(header: dict[str, Any], blobs: list[bytes]) -> SpriteArt | None:
    return None if header["player"] is None else decode_player(header, blobs)


def encode_intro(found: Missed | None) -> tuple[dict[str, Any], list[bytes]]:
    """A :class:`CheckIntro` reply: how he missed, or ``None``."""
    return {"missed": None if found is None else [found.how.value, found.right]}, []


def decode_intro(header: dict[str, Any], blobs: list[bytes]) -> Missed | None:
    if header["missed"] is None:
        return None
    how, right = header["missed"]
    return Missed(Miss(how), right)


def encode_entry(entry: Entry) -> tuple[dict[str, Any], list[bytes]]:
    return {
        "duration": entry.duration,
        "reused": entry.reused,
        "game_mode": entry.game_mode,
    }, []


def decode_entry(header: dict[str, Any], blobs: list[bytes]) -> Entry:
    return Entry(header["duration"], header["reused"], header["game_mode"])


def encode_declined(declined: str | None) -> tuple[dict[str, Any], list[bytes]]:
    """A debug control's answer: why it did nothing, in the child's words, or
    ``None`` when it did what it was asked."""
    return {"declined": declined}, []


def decode_declined(header: dict[str, Any], blobs: list[bytes]) -> str | None:
    return header["declined"]


def encode_pumped(pumped: Pumped) -> tuple[dict[str, Any], list[bytes]]:
    header = {
        "sequence": pumped.sequence,
        "presented": pumped.presented,
        "paused": pumped.paused,
        "game_mode": pumped.game_mode,
        "width": pumped.width,
        "height": pumped.height,
        "lag": pumped.lag,
        "reads": [read.hex() for read in pumped.reads],
        "superfx": pumped.superfx and pumped.superfx.as_dict(),
    }
    return header, [] if pumped.pixels is None else [pumped.pixels]


def decode_pumped(header: dict[str, Any], blobs: list[bytes]) -> Pumped:
    return Pumped(
        header["sequence"],
        header["presented"],
        header["paused"],
        header["game_mode"],
        header["width"],
        header["height"],
        blobs[0] if blobs else None,
        header["lag"],
        tuple(bytes.fromhex(read) for read in header["reads"]),
        header["superfx"] and SuperFX.from_dict(header["superfx"]),
    )
