"""Test > Test Level Externally and Test World Map Externally: a run of a
level, or of the world map, in the person's own Mesen or BizHawk, as the
editor's test window would play it.

**The run is laid out in a file.** :func:`lay_out` writes into a copy of the
built ROM what the play worker writes into its core's mapped ROM
(:class:`~shiny_egg.emu.play.PlaySession`): the patch set, the seeded
decorations' generator for a level's run, and every held level's streams in
the free room with its row of the pointer table pointed at them. Both read
the ROM through :mod:`shiny_egg.run_layout`.

**The harness does the entry.** The emulator starts on that file with a Lua
harness beside it (``resources/harness``), which dials back to a localhost
port and runs one program of WRITE and WAIT lines: :func:`program`, the play
worker's entry spelled for a script -- for a level, from power-on to the base
level, then the run's world, seed, inventory, tutorials and egg throwing, an
exit record to the tested level at its start, the iris ended unless the run
is clean, and the seeded code put back once the level is loaded; for the
world map, from power-on to the map with its worlds unlocked and its egg
throwing. Then the editor lets go and the person plays.

Every failure the person can meet is an :class:`ExternalError` (or a
:class:`~shiny_egg.run_layout.Refused` run), worded to be shown. **The
emulator is the person's once it starts**: one that fails to reach the level
is left open on what it shows, and nothing stops it -- under WSL a Windows
program cannot be stopped from its Linux end. The files of the last run stay
in ``folder`` until :func:`forget` removes them.

Qt-free; loads no native library. ``docs/editor/test-level.md`` is the
design.
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path
from typing import NamedTuple

from shiny_egg import resources
from shiny_egg.external_emulator import Kind, host_path, kind_of, start
from shiny_egg.play_request import MapRun, Run
from shiny_egg.preview import patched
from shiny_egg.run_layout import (
    DEFAULT_ENTRY,
    Refused,
    differing_runs,
    level_entries,
    placements,
    refuse_map,
    refuse_run,
    stream_pointers,
)
from shiny_egg.stages import PROPERTIES, PROPERTIES_END
from yi_tools import rom_map
from yi_tools.emu import game, objects
from yi_tools.symbols import SymbolTable, load_symbol_file

#: Seconds from starting the emulator to its harness dialling in.
CONNECT_DEADLINE = 30.0
#: Seconds the entry may take, at the console's speed in Mesen.
ENTRY_DEADLINE = 120.0
#: Where the harness dials.
HOST = "127.0.0.1"
#: What the run's files are called in its folder.
ROM_NAME = "test-level.sfc"
SCRIPTS = {Kind.MESEN: "mesen.lua", Kind.BIZHAWK: "bizhawk.lua"}
#: Mesen's switches: Lua's sockets and environment opened for this session
#: only, and no tutorial script in the new script window.
MESEN_SWITCHES = (
    "--doNotSaveSettings",
    "--Debug.ScriptWindow.AllowIoOsAccess=true",
    "--Debug.ScriptWindow.AllowNetworkAccess=true",
    "--Debug.ScriptWindow.ScriptStartupBehavior=ShowBlankWindow",
)


class ExternalError(Exception):
    """An external run that did not reach its level, said for the person."""


class LaidOut(NamedTuple):
    """A run laid out: the ROM image the emulator opens, the exit record's
    X, Y and arrival state, and the seeded code's sites with the bytes the
    build has there; for the world map, no entry and no sites."""

    image: bytes
    entry: tuple[int, int, int] | None
    unseed: tuple[tuple[int, bytes], ...]


class _Mapped:
    """A ROM image, read and written as the routines of ``yi_tools.emu``
    read and write a core's mapped ROM. The seed's word of work RAM they
    write is the harness's to write, and is dropped."""

    def __init__(self, image: bytes) -> None:
        self.rom = bytearray(image)

    def read(self, memory: str, address: int, length: int = 1) -> bytes:
        self._rom(memory)
        return bytes(self.rom[address : address + length])

    def read_byte(self, memory: str, address: int) -> int:
        return self.read(memory, address)[0]

    def write(self, memory: str, address: int, data: bytes) -> None:
        self._rom(memory)
        self.rom[address : address + len(data)] = data

    def write_word(self, memory: str, address: int, value: int) -> None:
        if (memory, address) != ("wram", game.RANDOM_SEED):
            raise ValueError(f"a ROM file has no word of {memory} at ${address:X}")

    def dump(self, memory: str) -> bytes:
        self._rom(memory)
        return bytes(self.rom)

    @staticmethod
    def _rom(memory: str) -> None:
        if memory != "rom":
            raise ValueError(f"a ROM file has no {memory}")


def lay_out(rom: Path, run: Run | MapRun) -> LaidOut:
    """``run`` laid out over the built ROM ``rom``, as the play worker lays
    it out in its core. :class:`Refused` for a run it would refuse.

    The free room is found with the seeded generator in place, as the
    worker's is; a world map's run then has the cartridge's own code back."""
    world_map = isinstance(run, MapRun)
    for needed in (rom, *rom_map.symbol_files(rom)):
        if not needed.is_file():
            raise Refused(f"{needed} does not exist: build the project first")
    symbols = SymbolTable(*map(load_symbol_file, rom_map.symbol_files(rom)))
    names = symbols.names
    image = rom.read_bytes()
    properties = rom_map.table(image, names, PROPERTIES, PROPERTIES_END)
    pointers = stream_pointers(image, names)
    mapped = _Mapped(image)
    try:
        game.seed_random(mapped, symbols, 0 if world_map else run.seed)
    except ValueError as error:
        raise Refused(f"{rom.name}: {error}") from None
    seeded = differing_runs(image, mapped.dump("rom"))
    free, room = game.free_rom(mapped)
    if world_map:
        refuse_map(run.world, run.worlds, run.levels, pointers, properties, room)
    else:
        refuse_run(
            run.world,
            run.levels,
            run.start,
            pointers,
            properties,
            room,
            run.eggs,
            run.keys,
        )
    for offset, data in run.patches.items():
        mapped.write("rom", offset, data)
    for at, stock, code in seeded:
        mapped.write("rom", at, stock if world_map else code)
    for placed in placements(run.levels, free):
        mapped.write("rom", placed.objects_at, placed.objects)
        mapped.write("rom", placed.sprites_at, placed.sprites)
        objects.set_stream_pointer(
            mapped, symbols, placed.level, rom_map.bus_address(placed.objects_at)
        )
        objects.set_sprite_pointer(
            mapped, symbols, placed.level, rom_map.bus_address(placed.sprites_at)
        )
    if world_map:
        return LaidOut(mapped.dump("rom"), None, ())
    if run.start is not None:
        entry = (*run.start, 0)
    else:
        under = patched(image, 0, run.patches)
        entries = level_entries(under, names, pointers, properties)
        entry = entries.get(run.level, DEFAULT_ENTRY)
    return LaidOut(
        mapped.dump("rom"), entry, tuple((at, stock) for at, stock, _ in seeded)
    )


def program(laid: LaidOut, run: Run | MapRun) -> str:
    """The harness's entry into ``run``: the play worker's, from power-on.

    A level's run: ``yi_tools.emu.game.level_route`` to the base level, then
    ``Session._leave_base`` and ``PlaySession._reach_play``. The exit is
    asked for by writing what ``CODE_take_screen_exit`` writes, but its sound,
    and the run's inventory in place of its save of Yoshi's trail. A world
    map's run: ``game.map_route`` from the intro."""
    if isinstance(run, MapRun):
        return "\n".join(
            _route((*game.BOOTING, *game.map_route(run.world, run.worlds, run.hasty)))
        )
    x, y, state = laid.entry
    lines = [
        *_route(game.level_route(game.BASE_SLOT)),
        write(game.CURRENT_WORLD, _word((run.world - 1) * 2)),
        write(game.RANDOM_SEED, _word(run.seed & 0xFFFF)),
        write(game.INVENTORY, game.inventory(run.eggs, run.keys)),
        write(game.EGG_THROW, game.egg_throw(run.hasty), "gsuram"),
        *(
            [write(game.TUTORIAL_FLAGS, game.TUTORIALS_SHOWN)]
            if run.no_tutorials
            else []
        ),
        write(game.SCREEN_EXIT_TABLE, bytes((run.level, x, y, state))),
        write(game.SCREEN_EXIT, _word(0)),
        write(game.ENTRANCE_TYPE, _word(1)),
        write(game.GAME_MODE, _word(TAKE_EXIT_MODE)),
        wait(game.MODE_LEVEL_LOADED, game.LEVEL_FRAMES),
    ]
    if not run.clean:
        lines += [
            write(game.IRIS_STAGE, _word(game.IRIS_LAST_STAGE)),
            write(game.TRANSITION_PROGRESS, _word(game.IRIS_LAST_STEP)),
        ]
    lines += [write(at, stock, "rom") for at, stock in laid.unseed]
    lines.append(wait(game.MODE_RUN_LEVEL, game.LEVEL_FRAMES))
    return "\n".join(lines)


def _route(route: game.Route) -> list[str]:
    """``route``'s steps as the program's lines."""
    return [
        wait(step.mode, step.frames)
        if isinstance(step, game.Wait)
        else write(step.address, step.data, step.memory)
        for step in route
    ]


def write(address: int, data: bytes, memory: str = "wram") -> str:
    """A WRITE line: ``data`` at ``address`` of ``memory``."""
    return f"WRITE {memory} {address:X} {data.hex().upper()}"


def wait(mode: int, frames: int) -> str:
    """A WAIT line: until a frame ends in game mode ``mode``, at most
    ``frames``."""
    return f"WAIT {game.GAME_MODE:X} {mode:02X} {frames}"


def _word(value: int) -> bytes:
    return value.to_bytes(2, "little")


#: The game mode ``CODE_take_screen_exit`` asks for: the fade out of a level
#: through a screen exit.
TAKE_EXIT_MODE = 0x0B


# -- the wire --------------------------------------------------------------------


def frame(body: bytes) -> bytes:
    """``body`` as the wire carries it: its length, a space, itself."""
    return b"%d " % len(body) + body


def read_frame(connection: socket.socket) -> bytes:
    """One framed message. :class:`EOFError` when the link closes first."""
    length = b""
    while not length.endswith(b" "):
        length += _read(connection, 1)
    return _read(connection, int(length))


def _read(connection: socket.socket, count: int) -> bytes:
    data = b""
    while len(data) < count:
        chunk = connection.recv(count - len(data))
        if not chunk:
            raise EOFError
        data += chunk
    return data


# -- the run ---------------------------------------------------------------------


def play_level(
    executable: Path,
    rom: Path,
    run: Run | MapRun,
    folder: Path,
    *,
    connect_deadline: float = CONNECT_DEADLINE,
) -> None:
    """Lay ``run`` out over the built ROM ``rom`` into ``folder``, start
    ``executable`` on it with its harness, and have the harness enter the
    level or the world map; return once the person has it."""
    kind = kind_of(executable)
    if kind is Kind.OTHER:
        raise ExternalError(
            f"{executable.name} is neither Mesen nor BizHawk, the emulators that "
            f"run the harness a run is entered by."
        )
    laid = lay_out(rom, run)
    folder.mkdir(parents=True, exist_ok=True)
    cart = folder / ROM_NAME
    script = folder / SCRIPTS[kind]
    cart.write_bytes(laid.image)
    script.write_bytes(resources.read_bytes("harness", SCRIPTS[kind]))
    with socket.create_server((HOST, 0)) as server:
        port = server.getsockname()[1]
        process = start(executable, *_arguments(kind, executable, cart, script, port))
        with _accept(server, process, kind, connect_deadline) as connection:
            goal = "the world map" if isinstance(run, MapRun) else "the level"
            _converse(connection, program(laid, run), kind, ENTRY_DEADLINE, goal)


def forget(folder: Path) -> None:
    """Remove the last external run's files, if there are any."""
    if folder.exists():
        shutil.rmtree(folder)


def _arguments(
    kind: Kind, executable: Path, cart: Path, script: Path, port: int
) -> tuple[Sequence[str | Path], dict[str, str]]:
    if kind is Kind.MESEN:
        return (
            [cart, script, *MESEN_SWITCHES],
            {"SHINY_EGG_HOST": HOST, "SHINY_EGG_PORT": str(port)},
        )
    return (
        [
            f"--socket_ip={HOST}",
            f"--socket_port={port}",
            f"--lua={host_path(executable, script)}",
            cart,
        ],
        {},
    )


def _accept(
    server: socket.socket, process: subprocess.Popen, kind: Kind, deadline: float
) -> socket.socket:
    """The harness's connection, once it dials."""
    server.settimeout(0.25)
    until = time.monotonic() + deadline
    while time.monotonic() < until:
        try:
            connection, _ = server.accept()
        except TimeoutError:
            code = process.poll()
            if code is not None:
                raise ExternalError(_exited(kind, code)) from None
            continue
        connection.settimeout(None)
        return connection
    raise ExternalError(
        f"{kind.value}'s harness did not connect within {deadline:g} seconds."
    )


def _exited(kind: Kind, code: int) -> str:
    said = f"{kind.value} closed before its harness connected (exit code {code})."
    if kind is Kind.MESEN and code == 0:
        said += (
            " Another Mesen window is usually open: a second Mesen hands its "
            "ROM to the first and quits. Close the other Mesen and test again."
        )
    return said


def _converse(
    connection: socket.socket, lines: str, kind: Kind, deadline: float, goal: str
) -> None:
    """Send the program at the harness's first RDY, wait for its answer,
    and say goodbye."""
    connection.settimeout(deadline)
    try:
        ready = read_frame(connection)
        if ready != b"RDY":
            raise ExternalError(f"{kind.value}'s harness began with {ready!r}.")
        connection.sendall(frame(b"PROGRAM\n" + lines.encode()))
        answer = read_frame(connection).decode(errors="replace")
        if answer != "OK":
            raise ExternalError(
                f"{kind.value} did not reach {goal}: {answer.removeprefix('ERR ')}"
            )
        # Sent ahead of the next RDY, which the harness reads it at.
        connection.sendall(frame(b"BYE"))
    except EOFError:
        raise ExternalError(f"{kind.value} closed before {goal} was reached.") from None
    except TimeoutError:
        raise ExternalError(
            f"{kind.value} did not reach {goal} within {deadline:g} seconds."
        ) from None
