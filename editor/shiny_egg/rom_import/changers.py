"""What the ROM import's two kinds of changer share: the Sprite Graphics
Changers' (:mod:`shiny_egg.rom_import.sprite_graphics_changers`) and the
Graphic/Palette Changers' (:mod:`shiny_egg.rom_import.layer1_changers`), each a
table of the files and the palette a command sprite ID loads.

**Only an image that holds Custom sprites with them has rows of its own**: the
feature's identification (:func:`yi_tools.custom_sprites.identify`, asked
through :mod:`shiny_egg.rom_import.identify`) has the table among its places.
One holding part of the feature is :class:`~yi_tools.foreign.CannotLocate`.

**The plan** (:meth:`ChangersKind.plan`) makes the project's table the image's,
the source's for an image without one. A slot that loads an added file the
project will not hold, or one of a length the slot does not take, keeps what
the slot has, and is said. An enabled sprite patch of the project on an ID
whose row keeps one from it is a problem: a build refuses the two together. The
feature is asked for where the table is not the source's own or a level places
a clone.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from types import ModuleType

from shiny_egg import custom_sprites, patches
from shiny_egg.added_files import declared_in
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.project import Project
from shiny_egg.project_history import edit_files
from shiny_egg.rom_import.identify import held, identity
from shiny_egg.rom_import.kind import Item, KindPlan, Reading
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.added_graphics import AddedKind
from yi_tools.changer_tables import KEEP, ChangerError, spelled
from yi_tools.features import CUSTOM_SPRITES as FEATURE
from yi_tools.foreign import Rom

#: A changer's words, and a table of them (:data:`yi_tools`' modules' own).
type Row = tuple[int, ...] | None
type Rows = tuple[Row, ...]


class ChangersKind:
    """One kind of changer's table; a subclass says which, and what differs."""

    id: str
    title: str
    #: The step of the project's history an import of it is.
    step: str
    #: The kind's model, and its table's module of :mod:`yi_tools`.
    model: ModuleType
    table: ModuleType
    #: The added files its slots load, and why one whose length a slot does not
    #: take fits none.
    files: AddedKind
    wrong_length: str

    def placed(self, view: WorkspaceView) -> Mapping[int, Collection[int]]:
        """The levels that place each changer, for a kind whose IDs may be none:
        one the image lacks is kept where it is placed, and one placed needs
        the feature. Nothing for a kind the original game has."""
        return {}

    def refusing(self, rows: Rows, project: Project) -> Iterable[int]:
        """The IDs whose row in ``rows`` a build refuses a sprite patch for."""
        raise NotImplementedError

    def said(self, view: WorkspaceView, id: int, row: Row) -> str:
        """What a changer that lands loads."""
        raise NotImplementedError

    def read(self, rom: Rom) -> Reading:
        """The image's rows, ``None`` without them, whose table is among the
        ranges the framework claims for the feature."""
        if not held(rom, FEATURE):
            return Reading(None)
        return Reading(self.table.rows_in(rom, identity(rom, FEATURE).found))

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        model, project = self.model, view.project
        image: Rows = theirs.content or model.STOCK  # type: ignore[assignment]
        try:
            have = model.read(view)
            lengths = {
                one.number: one.length
                for one in declared_in(view)
                if one.kind == self.files
            }
        except (ChangerError, GraphicsError) as error:
            return KindPlan(problems=(str(error),))
        placed = self.placed(view)
        target, skipped = [], []
        for id, mine, wanted in zip(model.IDS, have, image, strict=True):
            if wanted is not None:
                wanted, lines = self._loadable(id, wanted, lengths)
                skipped += lines
            elif mine is not None and id in placed:
                named = ", ".join(f"${level:02X}" for level in placed[id])
                skipped.append(
                    Item(self._named(id), f"the project's, kept: placed in {named}")
                )
                wanted = mine
            target.append(wanted)
        rows = tuple(target)
        refusing = tuple(self.refusing(rows, project))
        needs = rows != model.STOCK or any(id in placed for id in refusing)
        lands = tuple(
            Item(self._named(id), self.said(view, id, row))
            for id, mine, row in zip(model.IDS, have, rows, strict=True)
            if mine != row
        )
        on = custom_sprites.is_on(project)
        return KindPlan(
            lands=lands,
            skipped=tuple(skipped),
            replaces=(model.TABLE,) if lands and view.holds(model.TABLE) else (),
            features=(FEATURE.id,) if needs and not on else (),
            problems=_patched(project, refusing),
            payload=rows,
        )

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        rows: Rows = plan.payload  # type: ignore[assignment]
        if rows != self.model.read(workspace):
            text = self.table.fragment(rows)
            edit_files(workspace, {self.model.TABLE: text}, self.step)

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        wanted: Rows = plan.payload  # type: ignore[assignment]
        have: Rows = built or self.model.STOCK  # type: ignore[assignment]
        return tuple(
            f"{self._named(id)}: the built cartridge's loads another file or palette"
            for id, one, other in zip(self.model.IDS, wanted, have, strict=True)
            if one != other
        )

    def _named(self, id: int) -> str:
        return f"{self.model.NAME} {spelled(id)}"

    def _loadable(
        self, id: int, row: tuple[int, ...], lengths: Mapping[int, int]
    ) -> tuple[tuple[int, ...], list[Item]]:
        """``row`` of ``id`` with each slot the project cannot load a file into
        keeping its own, and a line for each; ``lengths`` the added files' the
        project will hold, by number."""
        words, lines = list(row), []
        for slot, name in enumerate(self.model.SLOT_NAMES):
            word = words[slot]
            if not self.files.first <= word <= self.files.last:
                continue
            if word not in lengths:
                why = "the project has not"
            elif not self.table.takes_length(lengths[word]):
                why = self.wrong_length
            else:
                continue
            words[slot] = KEEP
            file = self.files.file_name(word)
            said = f"{name} not imported: it loads {file}, which {why}"
            lines.append(Item(self._named(id), said))
        return tuple(words), lines


def _patched(project: Project, ids: Iterable[int]) -> tuple[str, ...]:
    """A problem for each enabled sprite patch of the project on one of
    ``ids``, the changers a build refuses one for."""
    enabled = patches.enabled(project)
    return tuple(
        f"command sprite {spelled(id)} has code from the project's patch {row.name}: "
        f"uncheck it in Project > Patches"
        for id in ids
        for row in custom_sprites.sprite_patches(enabled, id)
    )
