"""The emulator worker: a level's :class:`~shiny_egg.level_snapshot.LevelSnapshot`
from the game's own loader, run in a child process.

This package's own names are the editor's side: :mod:`.supervisor`,
:mod:`.play_supervisor` and :mod:`.protocol` load no native library.
:mod:`.worker`, :mod:`.session`, :mod:`.art_session` and :mod:`.play` run in
the child and are imported there only. ``docs/editor/emulator-worker.md``
is the design.
"""

from shiny_egg.emu.play_supervisor import PlaySupervisor
from shiny_egg.emu.supervisor import (
    CrashError,
    EmulatorError,
    EmulatorSupervisor,
    UndrawnError,
    WorkerLost,
    log_unreported,
)

__all__ = [
    "CrashError",
    "EmulatorError",
    "EmulatorSupervisor",
    "PlaySupervisor",
    "UndrawnError",
    "WorkerLost",
    "log_unreported",
]
