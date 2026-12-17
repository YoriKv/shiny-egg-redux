"""Bringing a versioned store forward: the extracted assets root
(:data:`yi_tools.assets.LAYOUT`) and a project folder
(``shiny_egg.project.FORMAT_VERSION``).

A store records the version it was written at. Each :class:`Migration` takes
it from one version to the next; a store's steps are an ordered tuple beside
its version constant, the last producing that constant, or none while the
constant is the store's first version (:func:`check_steps`).
:func:`migrate` applies the steps a store is owed in order and records the
version after each, so a step that fails leaves the store at the last version
whose step finished. A version the steps do not cover, older or newer, is the
caller's to refuse.

``docs/editor/project-overlay.md`` "Format steps" is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path


class MigrationError(Exception):
    """Steps that do not chain to their store's version."""


@dataclass(frozen=True)
class Migration:
    """One step: ``apply`` brings the store at a root from ``version - 1`` to
    ``version``, raising the store's own error by name when it cannot."""

    version: int
    description: str
    apply: Callable[[Path], None]


def check_steps(steps: Sequence[Migration], current: int) -> None:
    """Refuse ``steps`` unless each produces the version after the one before
    and the last produces ``current``; with none, ``current`` must be 1."""
    if not steps:
        if current != 1:
            raise MigrationError(f"no step leads to version {current}")
        return
    for before, after in zip(steps, steps[1:], strict=False):
        if after.version != before.version + 1:
            raise MigrationError(
                f"the step to version {after.version} follows the one to "
                f"{before.version}"
            )
    if steps[-1].version != current:
        raise MigrationError(
            f"the last step produces version {steps[-1].version}, not {current}"
        )


def migrate(
    root: Path,
    held: int,
    steps: Sequence[Migration],
    record: Callable[[int], None],
) -> tuple[Migration, ...]:
    """Apply to ``root``, at version ``held``, each of ``steps`` newer than
    it, in order, calling ``record`` with each step's version once that step
    has succeeded; the steps applied. A ``held`` the steps do not cover,
    older or newer, is the caller's to refuse first."""
    owed = tuple(step for step in steps if step.version > held)
    for step in owed:
        step.apply(root)
        record(step.version)
    return owed
