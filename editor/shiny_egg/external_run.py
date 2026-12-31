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
level, then the run's world and world-map slot, seed, inventory, pause items,
tutorials and egg throwing, an exit record to the tested level at its start,
the iris ended unless the run is clean, and the seeded code put back once the
level is loaded; for the world map, from power-on to the map with its worlds
unlocked, its egg throwing and its pause items. Then the editor lets go and
the person plays.

Every failure the person can meet is an :class:`ExternalError` (or a
:class:`~shiny_egg.run_layout.Refused` run), worded to be shown. **The
emulator is the person's once it starts**: one that fails to reach the level
is left open on what it shows, and nothing stops it -- under WSL a Windows
program cannot be stopped from its Linux end. The files of the last run stay
in ``folder`` until :func:`forget` removes them; the built ROM's MSU-1 data
file goes with the copy, under its name, with the set's patches of it
(:func:`~shiny_egg.preview.in_data_file`), and so do its MSU-1 track files,
linked where the filesystem allows (:func:`_carry_tracks`).

Qt-free; loads no native library. ``docs/editor/test-level.md`` is the
design.
"""

from __future__ import annotations

import os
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
from shiny_egg.preview import in_data_file, in_rom, patched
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
from shiny_egg.track_files import link_or_copy, track_files
from yi_tools import rom_map
from yi_tools.build_outputs import symbol_files
from yi_tools.emu import game, objects
from yi_tools.msu import msu_path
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
    symbols, image, mapped = _seeded(rom, 0 if world_map else run.seed)
    names = symbols.names
    properties = rom_map.table(image, names, PROPERTIES, PROPERTIES_END)
    pointers = stream_pointers(image, names)
    seeded = differing_runs(image, mapped.dump("rom"))
    free, room = game.free_rom(mapped)
    if world_map:
        refuse_map(
            run.world,
            run.worlds,
            run.levels,
            pointers,
            properties,
            room,
            run.items,
        )
    else:
        refuse_run(
            run.world,
            run.levels,
            run.start,
            pointers,
            properties,
            room,
            run.loadout.eggs,
            run.loadout.keys,
            run.loadout.items,
        )
    for offset, data in in_rom(run.patches).items():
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


def free_room(rom: Path) -> int:
    """The bytes of free room a run of the built ROM ``rom`` holds its levels
    in, found as :func:`lay_out` and the play worker find it, with the seeded
    generator in place. :class:`Refused` as :func:`lay_out` refuses."""
    return game.free_rom(_seeded(rom, 0)[2])[1]


def _seeded(rom: Path, seed: int) -> tuple[SymbolTable, bytes, _Mapped]:
    """The built ROM ``rom``'s symbols, its image, and the image mapped with
    the seeded generator installed for ``seed``. :class:`Refused` for a ROM
    without its symbol files or the code the generator replaces."""
    for needed in (rom, *symbol_files(rom)):
        if not needed.is_file():
            raise Refused(f"{needed} does not exist: build the project first")
    symbols = SymbolTable(*map(load_symbol_file, symbol_files(rom)))
    image = rom.read_bytes()
    mapped = _Mapped(image)
    try:
        game.seed_random(mapped, symbols, seed)
    except ValueError as error:
        raise Refused(f"{rom.name}: {error}") from None
    return symbols, image, mapped


def program(laid: LaidOut, run: Run | MapRun) -> str:
    """The harness's entry into ``run``: the play worker's, from power-on.

    A level's run: ``yi_tools.emu.game.level_route`` to the base level, then
    ``Session._leave_base``, the slot ``PlaySession._load`` writes, and
    ``PlaySession._reach_play``. The exit is
    asked for by writing what ``CODE_take_screen_exit`` writes, but its sound,
    and the run's inventory in place of its save of Yoshi's trail. A world
    map's run: ``game.map_route`` from the intro."""
    if isinstance(run, MapRun):
        route = game.map_route(run.world, run.worlds, run.hasty, run.items)
        return "\n".join(_route((*game.BOOTING, *route)))
    x, y, state = laid.entry
    loadout = run.loadout
    lines = [
        *_route(game.level_route(game.BASE_SLOT)),
        write(game.CURRENT_WORLD, _word((run.world - 1) * 2)),
        write(game.LEVEL_FROM_MAP, _word(run.slot)),
        write(game.RANDOM_SEED, _word(run.seed & 0xFFFF)),
        *_route(
            game.run_writes(
                loadout.eggs,
                loadout.keys,
                loadout.no_tutorials,
                loadout.hasty,
                loadout.items,
            )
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
            f"{executable.name} is neither Mesen nor BizHawk. Testing a level or "
            f"the world map externally needs one of those."
        )
    laid = lay_out(rom, run)
    folder.mkdir(parents=True, exist_ok=True)
    cart = folder / ROM_NAME
    script = folder / SCRIPTS[kind]
    cart.write_bytes(laid.image)
    _carry_data_file(rom, cart, in_data_file(run.patches))
    _carry_tracks(rom, cart)
    script.write_bytes(resources.read_bytes("harness", SCRIPTS[kind]))
    with socket.create_server((HOST, 0)) as server:
        port = server.getsockname()[1]
        process = start(executable, *_arguments(kind, executable, cart, script, port))
        with _accept(server, process, kind, connect_deadline) as connection:
            goal = "the world map" if isinstance(run, MapRun) else "the level"
            _converse(connection, program(laid, run), kind, ENTRY_DEADLINE, goal)


def _carry_data_file(rom: Path, cart: Path, patches: dict[int, bytes]) -> None:
    """The built ROM ``rom``'s MSU-1 data file beside its copy ``cart``,
    under the copy's name, with the run's ``patches`` of it (offset into the
    file to bytes) over it, written in place as the copy is; with none
    beside the built ROM, none beside the copy, and ``patches`` raise
    :class:`ValueError`. An emulator left open on an earlier run holds the
    file, and Windows lets a held file be written but not replaced or
    deleted."""
    built = msu_path(rom)
    if built.is_file():
        msu_path(cart).write_bytes(patched(built.read_bytes(), 0, patches))
    elif patches:
        raise ValueError(
            f"the run's patch set writes the MSU-1 data file, and {rom.name} has "
            f"none beside it"
        )
    else:
        _remove(msu_path(cart))


def _carry_tracks(rom: Path, cart: Path) -> None:
    """The built ROM ``rom``'s MSU-1 track files beside its copy ``cart``,
    under the copy's name (:func:`~shiny_egg.track_files.link_or_copy`),
    each put there only when it is not already the build's file or a copy
    of it; the copy's tracks the build no longer has go. A file an emulator
    left open on an earlier run holds is written in place, as the data file
    is."""
    built = track_files(rom)
    for number, source in built.items():
        target = cart.with_name(f"{cart.stem}-{number}.pcm")
        if target.is_file() and _same(source, target):
            continue
        try:
            target.unlink(missing_ok=True)
        except PermissionError:
            shutil.copyfile(source, target)
            continue
        link_or_copy(source, target)
    for number, path in track_files(cart).items():
        if number not in built:
            _remove(path)


def _same(source: Path, target: Path) -> bool:
    """Whether ``target`` is ``source``, a link to it, or a copy of it with
    its size and modification time."""
    if os.path.samefile(source, target):
        return True
    one, other = source.stat(), target.stat()
    return (one.st_size, one.st_mtime_ns) == (other.st_size, other.st_mtime_ns)


def forget(folder: Path) -> None:
    """Remove the last external run's files, if there are any. A file the
    emulator still holds open stays, and the folder with it: the next run
    writes over it and the next forget removes it."""
    if not folder.exists():
        return
    for path in folder.iterdir():
        _remove(path)
    if not any(folder.iterdir()):
        folder.rmdir()


def _remove(path: Path) -> None:
    """Delete ``path`` if it is there, unless a program holds it open, which
    on Windows keeps it: an external emulator holds its MSU-1 data file for
    as long as it runs."""
    try:
        path.unlink(missing_ok=True)
    except PermissionError:
        pass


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
    raise ExternalError(f"{kind.value} did not respond within {deadline:g} seconds.")


def _exited(kind: Kind, code: int) -> str:
    said = f"{kind.value} closed before the test could start (exit code {code})."
    if kind is Kind.MESEN and code == 0:
        said += (
            " This usually means another Mesen window is open. Close it and test again."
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
            raise ExternalError(f"{kind.value} sent an unexpected reply: {ready!r}.")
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
