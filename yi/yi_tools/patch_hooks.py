"""Where the game calls level and game-mode patches: the fragment a build
derives from its patches.

A patch whose header says ``@level`` or ``@gamemode``
(:data:`yi_tools.patches.KINDS`) is called by the game at the entry points it
declares (:func:`yi_tools.patches.declared`). ``YI/Features/PatchHooks.asm``
holds the routines that call them and the bank files the hook sites; each
site is planted only where some patch declares that kind's entry point, so a
build given none is the stock cartridge. Which, and the calls each routine
makes in apply order, is :data:`FRAGMENT`, on the include path ahead of the
source's own in ``YI/Features/Defaults/``, which switches every site off.
``docs/yi/patches.md`` has when each entry point runs.

Standard library only.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path, PurePosixPath

from yi_tools.patches import GAMEMODE, HOOKED, KIND_ENTRIES, LEVEL, Patch, entry_label
from yi_tools.paths import write_overlay

#: Under a build's output directory: the include root of the derived fragment.
HOOKS_DIR = ".patch-hooks"
#: The fragment, as ``Features_YI.asm`` includes it.
FRAGMENT = PurePosixPath("PatchHooks/Hooks.asm")

#: Each kind's word in the fragment's switches and macros.
_SPELLED = {LEVEL: "Level", GAMEMODE: "GameMode"}


def wanted(patches: Sequence[Patch]) -> frozenset[tuple[str, str]]:
    """The ``(kind, entry)`` pairs some of ``patches`` declare: the hook
    sites a build of them plants."""
    return frozenset(
        (patch.header.kind, entry)
        for patch in patches
        if patch.header.kind in HOOKED
        for entry in patch.entries
    )


def fragment(patches: Sequence[Patch]) -> str:
    """The fragment for ``patches``, in apply order: a switch per kind and
    entry point, on where one declares it, and the calls each makes."""
    on = wanted(patches)
    lines = [
        "; Written by yi_tools/patch_hooks.py from this build's patches.",
        "",
    ]
    for kind in HOOKED:
        for entry in KIND_ENTRIES[kind]:
            state = "!TRUE" if (kind, entry) in on else "!FALSE"
            lines.append(f"!PatchHooks_{_SPELLED[kind]}{entry.capitalize()} = {state}")
    for kind in HOOKED:
        for entry in KIND_ENTRIES[kind]:
            lines += [
                "",
                f"macro PatchHooks_{_SPELLED[kind]}{entry.capitalize()}Calls(Key)",
            ]
            for patch in patches:
                if patch.header.kind == kind and entry in patch.entries:
                    targets = ", ".join(f"${one:02X}" for one in patch.header.targets)
                    label = entry_label(patch.id, entry)
                    lines.append(f"\t%PATCH_HOOK(<Key>, {label}, {targets})")
            lines.append("endmacro")
    return "\n".join([*lines, ""])


def write_hooks(output_dir: Path, patches: Sequence[Patch]) -> Path | None:
    """Write the fragment for ``patches`` into ``output_dir``/
    :data:`HOOKS_DIR` and return that root for the include path; with no
    level or game-mode patch among them, clear it and return ``None``, so the
    source's own, every site off, is read."""
    text = fragment(patches) if wanted(patches) else None
    return write_overlay(output_dir, HOOKS_DIR, FRAGMENT, text)
