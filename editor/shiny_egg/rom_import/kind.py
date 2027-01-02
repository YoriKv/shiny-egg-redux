"""What one kind of content is to the ROM import: the contract every kind
module meets, and the values it hands the framework.

A kind reads its content out of any image (:meth:`Kind.read`), plans what
importing it would do to a project (:meth:`Kind.plan`), stages that plan
(:meth:`Kind.apply`), and says how a build differs from what the plan made
the project hold (:meth:`Kind.compare`). Importing a kind replaces the
project's content of that kind: afterward each entry is the image's, or the
stock cartridge's where the plan skips it, and nothing of the project's own
remains.
``docs/editor/rom-import.md`` is the design.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.cartridge_ram import STOCK_RAM
from yi_tools.foreign import Range, Rom

#: What a plan says of what the import puts back to the cartridge's.
PUT_BACK = "the original game's, replacing the edit"


@dataclass(frozen=True)
class Reading:
    """A kind's content read out of one image."""

    #: The content, where nothing depends on where it lies: two readings
    #: compare equal when the game would behave the same.
    content: object
    #: The image ranges it read: its streams, its table rows, the operands
    #: of the sites it found them through.
    claims: tuple[Range, ...] = ()
    #: Ranges besides those that the build writes for this kind wherever its
    #: content lies. A stock reading's claims are its homes already.
    homes: tuple[Range, ...] = ()


@dataclass(frozen=True)
class Item:
    """One line of a plan: what it is about, and what happens to it."""

    subject: str
    detail: str


def overwritten[T](have: Iterable[T], stock: Iterable[T], target: Iterable[T]) -> bool:
    """Whether the import puts ``target`` over a value of the project's own:
    one of ``have`` that is neither ``stock``'s, the original game's, nor
    what the import leaves."""
    return any(
        mine not in (held, final)
        for mine, held, final in zip(have, stock, target, strict=True)
    )


@dataclass(frozen=True)
class KindPlan:
    """What importing one kind would do to the project, before anything is
    written."""

    #: What lands in the project, the cartridge's put back over an edit of
    #: the project's included.
    lands: tuple[Item, ...] = ()
    #: What the hack holds and is not imported, and why: the project holds
    #: the cartridge's there.
    skipped: tuple[Item, ...] = ()
    #: The project's own overlay files whose content of this kind the import
    #: discards, for the image's or the cartridge's.
    replaces: tuple[Path, ...] = ()
    #: The features the project must have on, by id, that it has off.
    features: tuple[str, ...] = ()
    #: The cartridge RAM the project must have at least, in KB.
    cartridge_ram: int = STOCK_RAM
    #: Why this kind cannot be applied as planned; a plan with any is not
    #: applied.
    problems: tuple[str, ...] = ()
    #: What :meth:`Kind.apply` writes: the kind's own.
    payload: object = None

    @property
    def empty(self) -> bool:
        """Nothing to do and nothing to say."""
        return not (
            self.lands
            or self.skipped
            or self.replaces
            or self.features
            or self.problems
        )


class Kind(Protocol):
    """One kind of content the import reads and writes."""

    #: A short id, and what a person reads.
    id: str
    title: str

    def read(self, rom: Rom) -> Reading:
        """The content of ``rom``; :class:`yi_tools.foreign.CannotLocate`
        when it cannot be found."""
        ...

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        """What importing ``theirs`` does to the project as ``view`` reads it,
        as Save would leave it with the kinds planned before applied;
        ``stock`` is the stock cartridge's. Reads nothing but files, so it
        runs off the UI thread."""
        ...

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        """Stage ``plan`` into ``workspace``, through the editor's own write
        paths for this content."""
        ...

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        """What differs between ``built``, a build's reading's content, and
        what ``plan`` made the project hold, a line each; none when they
        are equal: ``theirs``, the image's content, where the plan imported
        it, and ``stock``, the stock cartridge's, where it skipped it."""
        ...
