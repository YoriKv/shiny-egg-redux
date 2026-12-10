"""The SuperFX program's labels and patch freespace, handed to a build's patches.

The GSU program is its own asar pass, and a patch assembles at the end of the
main pass (:mod:`yi_tools.patches`), where none of its labels or defines
exist. So a build with patches has the SuperFX pass write its symbol file and,
between that pass and the main one, writes :data:`EXPORTS_FILE` into the patch
directory, which the hook includes before the patch list:

- **each patch freespace region** of a GSU code bank, as
  ``%SUPERFX_PATCH_FREESPACE(<start>, <end>)`` (``YI/SNES_Macros_YI.asm``). In
  the SuperFX pass a region is a fill written ``%PATCH_FREESPACE``
  (``YI/SuperFX/SuperFX_Macros_YI.asm``), which puts
  :data:`PATCH_FREESPACE_LABEL` ``PATCH_FREESPACE_<n>`` beside free run
  ``<n>``'s end;
- **each label of the GSU program**, as ``<name> = $<address>``: those inside
  a GSU bank's run (:func:`~yi_tools.symbols.superfx_runs`), at the bus
  address the GSU and the main pass share, free-run and freespace markers left out.
  That leaves out the blob's layout and the RAM labels the two passes declare
  from one shared file. In the main pass these are ordinary labels, so they
  also land in a patched build's main symbol file, at the addresses the
  SuperFX file gives them.

A build without patches writes none of it.
"""

from __future__ import annotations

import re
from pathlib import Path

from yi_tools.symbols import (
    FREE_BYTES_LABEL,
    FreeRun,
    SymbolFile,
    free_runs,
    load_symbol_file,
    superfx_on_bus,
    superfx_runs,
)

#: What the hook includes before the patch list, in the patch directory.
EXPORTS_FILE = "SuperFXLabels_YI.asm"

#: The label the SuperFX pass's ``%PATCH_FREESPACE`` puts beside the end of
#: the free run it makes a patch freespace region: ``PATCH_FREESPACE_<n>``
#: for run ``<n>``.
PATCH_FREESPACE_LABEL = re.compile(r"^PATCH_FREESPACE_(\d+)$")


def exported_labels(superfx: SymbolFile) -> list[tuple[str, int]]:
    """``(name, bus address)`` of every label the SuperFX symbol file places
    inside a GSU bank's run, but the free-run and patch freespace markers."""
    spans = [
        (run.base, run.base + run.end - run.start) for run in superfx_runs(superfx)
    ]
    return [
        (name, address)
        for name, address in superfx_on_bus(superfx).labels
        if any(low <= address < high for low, high in spans)
        and not FREE_BYTES_LABEL.match(name)
        and not PATCH_FREESPACE_LABEL.match(name)
    ]


def patch_freespace(superfx: SymbolFile) -> tuple[FreeRun, ...]:
    """The free runs the SuperFX pass made patch freespace regions, lowest
    first. A freespace label without its run raises."""
    runs = {
        int(found[1]): run
        for run in free_runs(superfx)
        if (found := FREE_BYTES_LABEL.match(run.name))
    }
    regions = []
    for name, _ in superfx.labels:
        if found := PATCH_FREESPACE_LABEL.match(name):
            if int(found[1]) not in runs:
                raise ValueError(f"{name} marks no free run of the SuperFX pass")
            regions.append(runs[int(found[1])])
    return tuple(sorted(regions, key=lambda run: run.start))


def exports_asm(superfx: SymbolFile) -> str:
    """:data:`EXPORTS_FILE`'s text for the SuperFX symbol file ``superfx``."""
    lines = [
        "; Written by yi_tools/superfx_exports.py from this build's SuperFX symbol "
        "file: the GSU program's",
        "; patch freespace and labels, for the patches.",
        "",
    ]
    lines += [
        f"%SUPERFX_PATCH_FREESPACE(${region.start:06X}, ${region.end:06X})"
        for region in patch_freespace(superfx)
    ]
    lines.append("")
    lines += [f"{name} = ${address:06X}" for name, address in exported_labels(superfx)]
    return "\n".join([*lines, ""])


def write_exports(superfx_symbols: Path, folder: Path) -> Path:
    """Write :data:`EXPORTS_FILE` into ``folder`` from the SuperFX symbol file
    at ``superfx_symbols``, and return its path."""
    path = folder / EXPORTS_FILE
    path.write_text(
        exports_asm(load_symbol_file(superfx_symbols)), encoding="utf-8", newline="\n"
    )
    return path
