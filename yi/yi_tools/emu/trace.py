"""Mesen's trace log read back, in the rows
:data:`~yi_tools.emu.structs.DEFAULT_FORMATS` asks for.

The logger writes the program counter first, two spaces, then the format's
own output. Each format starts with a literal CPU tag, so one file
holding the 65816 and the SuperFX interleaved in execution order says which
CPU ran each row. Nothing here opens a file: a trace is an iterable of lines.

The logger's condition is evaluated on the instruction fetch, so it can test
``pc`` but not the target of a store; its numbers are safest in decimal,
which :func:`pc_between` writes. ``[MemoryValue]`` comes back empty for the
SNES CPU *(as recorded by shiny-mushroom; unverified here)*, so values are read
out of memory after the run.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from yi_tools.emu.structs import CpuType

#: The tag each CPU's rows carry, right after the program counter.
TAGS = {CpuType.SNES: "65816", CpuType.GSU: "GSU", CpuType.SPC: "SPC"}

_FIELD = re.compile(r"\b([A-Z][A-Z0-9]*):([0-9A-Fa-f]+)\b")
#: The columns the formats print in decimal: scanline, H clock, frame count.
_DECIMAL = frozenset({"V", "H", "F"})
_EFFECTIVE = re.compile(r"\[\$([0-9A-Fa-f]{2,6})\]")


@dataclass(frozen=True)
class Row:
    pc: int
    cpu: str
    #: The instruction as the core disassembled it, e.g. ``LDA $0118``.
    instruction: str
    effective_address: int | None
    #: Every ``NAME:value`` column of the row, e.g. ``{"A": 0x1234}``.
    registers: dict[str, int]

    @property
    def mnemonic(self) -> str:
        return self.instruction.split(" ", 1)[0].upper()


def pc_between(start: int, end: int) -> str:
    """A trace condition for ``start <= pc < end``."""
    return f"pc >= {start} && pc < {end}"


def rows(lines: Iterable[str]) -> Iterator[Row]:
    """Each complete row of a trace written with
    :data:`~yi_tools.emu.structs.DEFAULT_FORMATS`.

    A line without a program counter and a known tag is skipped: the last line
    of a file written while the machine ran can be a partial one.
    """
    tags = set(TAGS.values())
    for line in lines:
        parts = line.split(None, 2)
        if len(parts) < 3 or parts[1] not in tags:
            continue
        try:
            pc = int(parts[0], 16)
        except ValueError:
            continue
        rest = parts[2]
        registers = {
            name: int(value, 10 if name in _DECIMAL else 16)
            for name, value in _FIELD.findall(rest)
        }
        head = re.split(r"\s{2,}|\s[A-Z][A-Z0-9]*:", rest, maxsplit=1)[0]
        effective = _EFFECTIVE.search(head)
        instruction = _EFFECTIVE.sub("", head).strip()
        yield Row(
            pc=pc,
            cpu=parts[1],
            instruction=instruction,
            effective_address=int(effective.group(1), 16) if effective else None,
            registers=registers,
        )
