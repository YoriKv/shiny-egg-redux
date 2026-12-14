"""The driver and layout a compile is for: how much of the instrument table
and directory a song may fill, the echo delay it may set, the stock rows
AddMusicY's ``#default`` and ``#fg_set`` copy, and the policy for each
AddmusicK construct the driver may have no command for
(:mod:`~yi_tools.mml.gaps`).

The front ends never decide a gap themselves: they call
:meth:`~yi_tools.mml.core.Compiler.gap` by name, so a driver that gains a
command changes the policy here, not the parser.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from yi_tools import audio
from yi_tools.mml.gaps import CUSTOM_GAPS, STOCK_GAPS


@dataclass(frozen=True)
class Target:
    name: str
    #: The directory entry a song's first own sample takes: the stock
    #: layout's global pack fills entries ``$00-$17``.
    local_base: int = 0x18
    #: The entries from there to the instrument table.
    local_entries: int = 40
    #: The rows from the instrument table to the engine code after it.
    instrument_rows: int = 48
    #: The largest echo delay (EDL) a song may set. The buffer ends at the
    #: sample directory and grows down 2 KB a step; at 3 it covers the song
    #: data the stock layout keeps resident in every level.
    echo_delay_limit: int = 2
    #: 24 rows for AddMusicY's ``#default`` and 4 for ``#fg_set``, six bytes
    #: each, from the cartridge; a song using one without them raises.
    default_rows: bytes | None = None
    add_on_rows: bytes | None = None
    #: Each gap's policy by name.
    gaps: Mapping[str, Callable] = field(
        default_factory=lambda: MappingProxyType(dict(STOCK_GAPS)), hash=False
    )
    #: The driver's commands, and how deep its subroutine calls nest.
    commands: Mapping[int, tuple[str, int]] = field(
        default=MappingProxyType(audio.HANDLERS), hash=False
    )
    call_depth: int = audio.STOCK_CALL_DEPTH

    def with_gap(self, name: str, policy: Callable) -> Target:
        if name not in self.gaps:
            raise KeyError(f"no gap named {name!r}")
        return replace(self, gaps=MappingProxyType({**self.gaps, name: policy}))


#: The stock driver in the stock layout.
STOCK = Target("the stock layout")
#: The custom-audio driver, laid out by :mod:`yi_tools.audio_layout` over a
#: level's song: its rows follow the level's 28, which the songs resident in
#: every level play, up to the 48 the build's layout keeps
#: (:mod:`yi_tools.audio_plan`); any echo delay, which the layout fits or
#: shortens.
CUSTOM = Target(
    "the custom-audio driver",
    instrument_rows=20,
    echo_delay_limit=15,
    gaps=MappingProxyType(STOCK_GAPS | CUSTOM_GAPS),
    commands=MappingProxyType(audio.CUSTOM_HANDLERS),
    call_depth=audio.CUSTOM_CALL_DEPTH,
)
