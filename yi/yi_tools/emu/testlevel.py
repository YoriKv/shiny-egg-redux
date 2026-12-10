"""Run a hand-made level: what one object or one sprite draws.

A level's object and sprite streams are written to free ROM
(:func:`game.free_rom`) and a host level's two pointers pointed at them, in
the ROM as the emulator has it mapped: the file is not changed and nothing is
built, so one loaded ROM serves any number of test levels. The object stream
starts with the host's ten-byte header, and with it its tilesets, palettes
and level mode; pick the host for those.

The ROM stays changed until it is loaded again, and a snapshot does not hold
it, so the host is a level the run does not otherwise visit.
"""

from __future__ import annotations

from dataclasses import dataclass

from yi_tools.emu import game
from yi_tools.emu.core import MesenCore
from yi_tools.emu.frame import Frame
from yi_tools.emu.objects import (
    BUFFER,
    BUFFER_LENGTH,
    set_sprite_pointer,
    set_stream_pointer,
    stream_pointer,
)
from yi_tools.level_data import HEADER_LENGTH, SPRITE_TERMINATOR
from yi_tools.rom_map import bus_address, rom_offset
from yi_tools.symbols import SymbolTable

#: What ends the object records and, as a screen byte with bit 7 set, the
#: screen exits before the first.
NO_EXITS = b"\xff\xff"


@dataclass(frozen=True)
class Capture:
    """The machine's picture of a level at one frame boundary."""

    vram: bytes
    cgram: bytes
    oam: bytes
    #: The level's Map16 cells, as the object handlers stamped them.
    tilemap: bytes
    image: Frame


def capture(core: MesenCore) -> Capture:
    return Capture(
        core.dump("vram"),
        core.dump("cgram"),
        core.dump("oam"),
        core.read("wram", BUFFER, BUFFER_LENGTH),
        core.frame_image(),
    )


def enter(
    core: MesenCore,
    symbols: SymbolTable,
    level: int,
    objects: bytes,
    sprites: bytes,
    x: int,
    y: int,
) -> Capture:
    """From a running level, replace level-data ID ``level`` with a level of
    its header, ``objects`` (whole object records) and ``sprites`` (whole
    sprite records) and no screen exits, enter it at tile ``(x, y)`` and
    capture it. Both streams go at the start of :func:`game.free_rom`, and
    a ``ValueError`` names their sizes when they do not fit it.

    A sprite spawns only inside the camera's band, so place it near
    ``(x, y)``; a level with no ground under ``(x, y)`` has the player
    falling when the capture is taken.
    """
    header = core.read(
        "rom", rom_offset(stream_pointer(core, symbols, level)), HEADER_LENGTH
    )
    stream = header + objects + NO_EXITS
    tail = sprites + SPRITE_TERMINATOR
    at, room = game.free_rom(core)
    if len(stream) + len(tail) > room:
        raise ValueError(
            f"a test level of {len(objects)} bytes of objects and {len(sprites)} "
            f"of sprites takes {len(stream) + len(tail)} bytes with its header "
            f"and terminators, and the free ROM holds {room}"
        )
    core.write("rom", at, stream + tail)
    set_stream_pointer(core, symbols, level, bus_address(at))
    set_sprite_pointer(core, symbols, level, bus_address(at + len(stream)))
    game.enter_through_exit(core, level, x, y)
    # The frame the player gets control on still shows the fade's last picture.
    core.run_frames(1)
    return capture(core)
