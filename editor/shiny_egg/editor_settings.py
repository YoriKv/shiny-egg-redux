"""File > Editor Settings' model: the person's preferences about how the
editor works on their machine, their shipped defaults, and stored values
brought into range.

The dialog and the store are :mod:`shiny_egg.ui.editor_settings_dialog`'s;
``docs/editor/editor-settings.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from yi_tools.build import WORKERS

#: How many assembler passes a build may run at once: up to as many as the
#: build runs by default.
BUILD_PROCESSES_RANGE = (1, WORKERS)


class ThumbnailSize(Enum):
    """How large the object and sprite lists draw each row's picture, stored
    by its value."""

    NONE = "none"
    NORMAL = "normal"
    LARGE = "large"

    @property
    def factor(self) -> int:
        """How many times Normal's size the box is: 0 for none."""
        return _FACTORS[self]


_FACTORS = {ThumbnailSize.NONE: 0, ThumbnailSize.NORMAL: 1, ThumbnailSize.LARGE: 2}


@dataclass(frozen=True)
class Preferences:
    """The person's preferences; the defaults are what ships."""

    #: Whether the test session boots and readies a run before Test Level.
    prepare_ahead: bool = True
    #: How many assembler passes a build runs at once.
    build_processes: int = WORKERS
    #: Whether the bare wheel zooms the editing views and Ctrl's scrolls.
    wheel_zooms: bool = False
    #: How large the object and sprite lists draw each row's picture.
    thumbnail_size: ThumbnailSize = ThumbnailSize.NORMAL
    #: Whether the wheel over an open dropdown steps its highlight, as the
    #: arrow keys do, rather than scrolling its list.
    wheel_steps_popup: bool = False
    #: Whether the wheel over a closed dropdown that can keep still
    #: chooses its previous or next option, as the arrow keys do.
    wheel_turns_dropdowns: bool = False
    #: Whether Shift and Ctrl trade places for selecting and moving on the
    #: level canvas.
    swap_shift_ctrl: bool = False
    #: Whether the released app checks for a newer release as it starts.
    check_updates: bool = True

    @classmethod
    def read(
        cls,
        prepare_ahead: bool,
        build_processes: int,
        wheel_zooms: bool,
        thumbnail_size: ThumbnailSize,
        wheel_steps_popup: bool,
        wheel_turns_dropdowns: bool,
        swap_shift_ctrl: bool,
        check_updates: bool,
    ) -> Preferences:
        """The preferences from stored values, the count brought into its
        range: a store edited by hand may hold anything. A stored size that
        is none of the sizes was read as the default
        (:func:`~shiny_egg.ui.settings.load_enum_setting`)."""
        low, high = BUILD_PROCESSES_RANGE
        return cls(
            prepare_ahead,
            min(max(build_processes, low), high),
            wheel_zooms,
            thumbnail_size,
            wheel_steps_popup,
            wheel_turns_dropdowns,
            swap_shift_ctrl,
            check_updates,
        )
