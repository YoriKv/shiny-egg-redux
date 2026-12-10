"""Injecting code: a small asar snippet assembled onto a copy of a built ROM.

Driving a routine from outside (:meth:`~yi_tools.emu.core.MesenCore.call`,
breakpoints, memory writes) needs no patched ROM and is preferred. A snippet is
for what cannot be done from outside: a hook inside a routine, or code that
must run on the game's own schedule. The snippet is assembled with the
repository's asar onto a copy; the source ROM, ``yi/src`` and ``yi/build`` are
never written.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from yi_tools.asar import asar_binary, run_asar

#: The mapper YI is assembled with: a SuperFX cartridge.
MAPPER = "sfxrom"


def patch_rom(
    rom: Path,
    snippet: str,
    output: Path,
    defines: dict[str, str] | None = None,
) -> Path:
    """Copy ``rom`` to ``output`` and assemble ``snippet`` onto the copy.

    The snippet is asar source under ``sfxrom``, placing itself with ``org``
    (or ``pushpc``/``pullpc``) and calling into the game by address, or by
    label through ``defines`` filled from a symbol file. The header checksum is
    left alone: Mesen loads a ROM whose checksum is wrong. Raises
    :class:`~yi_tools.asar.AsarError`, with asar's output logged beside
    ``output``, when the snippet does not assemble.
    """
    rom, output = Path(rom), Path(output)
    if rom.resolve() == output.resolve():
        raise ValueError("the patched ROM must be a copy, not the source ROM")
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(rom, output)
    source = output.with_suffix(".asm")
    source.write_text(f"{MAPPER}\n{snippet}\n", encoding="utf-8", newline="\n")
    args = ["--no-title-check", "--fix-checksum=off"]
    for name, value in (defines or {}).items():
        args += ["--define", f"{name}={value}"]
    run_asar(
        asar_binary(), [*args, source.name, output.name], output.parent, output.parent
    )
    return output
