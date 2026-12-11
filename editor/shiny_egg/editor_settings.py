"""File > Editor Settings: whether Test Level is prepared in the background,
and how many assembler passes a build runs at once.

The dialog and the store are :mod:`shiny_egg.ui.editor_settings_dialog`'s;
``docs/editor/editor-settings.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass

from yi_tools.build import WORKERS

#: How many assembler passes a build may run at once: up to as many as the
#: build runs by default.
BUILD_PROCESSES_RANGE = (1, WORKERS)


@dataclass(frozen=True)
class Preferences:
    """Whether the test session is booted and a run prepared before Test
    Level is asked for, and how many assembler passes run at once."""

    prepare_ahead: bool = True
    build_processes: int = WORKERS

    @classmethod
    def read(cls, prepare_ahead: bool, build_processes: int) -> Preferences:
        """The preferences from stored values, the count brought into its
        range: a store edited by hand may hold anything."""
        low, high = BUILD_PROCESSES_RANGE
        return cls(prepare_ahead, min(max(build_processes, low), high))
