"""The SuperFX program's labels, handed to the main pass, and its patch
freespace, handed to a build's patches.

The GSU program is its own asar pass, and none of its labels or defines exist
in the main one. So the SuperFX pass writes its symbol file, and between that
pass and the main one a build writes :data:`LINKS_FILE`, which the ROM map
includes: ``FX<name> = $<address>`` for each ``CODE_`` and ``DATA_`` label of
the program. That is how 65816 code names a GSU routine or table; a name the
program does not have is asar's own error at the line that uses it.

A patch assembles at the end of the main pass (:mod:`yi_tools.patches`), so a
build with patches also writes :data:`EXPORTS_FILE` into the patch directory,
which the hook includes before the patch list:

- **each patch freespace region** of a GSU code bank, as
  ``%SUPERFX_PATCH_FREESPACE(<start>, <end>, <n>)`` (``YI/SNES_Macros_YI.asm``),
  ``<n>`` its free run's number, which names its claim in the main pass. In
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

A build without patches writes no :data:`EXPORTS_FILE`.
"""

from __future__ import annotations

from pathlib import Path

from yi_tools.symbols import (
    FREE_BYTES_LABEL,
    PATCH_FREESPACE_LABEL,
    FreeRun,
    SymbolFile,
    free_runs,
    load_symbol_file,
    superfx_on_bus,
    superfx_runs,
)

#: What the ROM map includes in the main pass, on the include path.
LINKS_FILE = "SuperFXLinks_YI.asm"
#: The labels it links, by the start of their names, and what goes in front.
LINKED = ("CODE_", "DATA_")
LINK_PREFIX = "FX"

#: What the hook includes before the patch list, in the patch directory.
EXPORTS_FILE = "SuperFXLabels_YI.asm"


def exported_labels(superfx: SymbolFile) -> list[tuple[str, int]]:
    """``(name, bus address)`` of every label the SuperFX symbol file places
    inside a GSU bank's run or at its end, but the free-run and patch freespace
    markers."""
    spans = [
        (run.base, run.base + run.end - run.start) for run in superfx_runs(superfx)
    ]
    return [
        (name, address)
        for name, address in superfx_on_bus(superfx).labels
        if any(low <= address <= high for low, high in spans)
        and not FREE_BYTES_LABEL.match(name)
        and not PATCH_FREESPACE_LABEL.match(name)
    ]


def links_asm(superfx: SymbolFile) -> str:
    """:data:`LINKS_FILE`'s text for the SuperFX symbol file ``superfx``."""
    lines = [
        "; Written by yi_tools/superfx_exports.py from this build's SuperFX symbol "
        "file.",
        *(
            f"{LINK_PREFIX}{name} = ${address:06X}"
            for name, address in exported_labels(superfx)
            if name.startswith(LINKED)
        ),
    ]
    return "\n".join([*lines, ""])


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
        f"%SUPERFX_PATCH_FREESPACE(${region.start:06X}, ${region.end:06X}, "
        f"{FREE_BYTES_LABEL.match(region.name)[1]})"
        for region in patch_freespace(superfx)
    ]
    lines.append("")
    lines += [f"{name} = ${address:06X}" for name, address in exported_labels(superfx)]
    return "\n".join([*lines, ""])


def write_exports(superfx_symbols: Path, links: Path, patches: Path | None) -> None:
    """Write :data:`LINKS_FILE` into the folder ``links`` and, for a build with
    patches, :data:`EXPORTS_FILE` into ``patches``, from the SuperFX symbol file
    at ``superfx_symbols``."""
    superfx = load_symbol_file(superfx_symbols)
    written = {links / LINKS_FILE: links_asm(superfx)}
    if patches is not None:
        written[patches / EXPORTS_FILE] = exports_asm(superfx)
    for path, text in written.items():
        path.write_text(text, encoding="utf-8", newline="\n")
