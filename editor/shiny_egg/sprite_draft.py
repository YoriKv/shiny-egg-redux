"""The pending changes of the sprite Project > Sprites shows: what it holds
until Apply writes it, and Apply itself.

A :class:`Draft` is overrides over what the project holds for one sprite ID
(:class:`Held`): field values, the custom sprite (a new or changed one,
``None`` to make the ID stock, or :data:`AS_IS`), a changer's row
(:func:`~shiny_egg.changer_kinds.changers_of`: its files and palette,
``None`` to make a Sprite Graphics Changer's ID empty, or :data:`AS_IS`) and
the nickname. What the window shows is the project's state with the overrides
laid over it. An override equal to what the project holds is dropped
(:meth:`Draft.prune`), so a change taken back leaves nothing pending, and the
window prunes on every reading, so an Undo or an edit made elsewhere keeps the
rest.

A draft keeps a history of its own changes (:meth:`Draft.step`,
:meth:`Draft.undo`, :meth:`Draft.redo`): each step is the whole draft
before and after it, so an undo puts back the custom sprite and the field
overrides together. A new draft starts with none.

:func:`apply` writes them in order: the sprite file, then (after the catalog
reads it again) the nickname, then every field, or the changer's row, in one
step of the project's history. Patches are no part of a draft: the window
writes them as they are asked for. ``docs/editor/sprites-window.md`` is the
design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from shiny_egg import (
    custom_sprites,
    patches,
    sprite_catalog,
    sprite_properties,
)
from shiny_egg.changer_kinds import changers_of
from shiny_egg.custom_sprite_choices import OFF
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.project import ProjectError
from shiny_egg.project import nickname as trimmed
from shiny_egg.sprite_properties import (
    Derived,
    Field,
    Properties,
    SpritePropertiesError,
    Table,
)
from yi_tools.custom_sprites import STOCK, CustomSprite, CustomSpriteError, spelled
from yi_tools.custom_sprites import slot as slot_of
from yi_tools.patches import PatchError
from yi_tools.sprite_graphics_changer import ChangerError, Row

if TYPE_CHECKING:
    from shiny_egg.workspace import Workspace

#: The draft's steps' names: a field's is :data:`CHANGE_STEP` with its label.
CHANGE_STEP = "Change {field}"
RESET_STEP = "Reset Sprite"
TYPE_STEP = "Change Type"
KIND_STEP = "Change Kind"
CLONE_STEP = "Change Clone of"
GRAPHICS_STEP = "Change Graphics file"
#: A changer's slot or palette, by its name, its slots from a tileset, and a
#: clone made of another.
SLOT_STEP = "Change {slot}"
TILESET_STEP = "Change {slots} to tileset {number}"
CLONED_STEP = "Clone {id}"
NICKNAME_STEP = "Change Nickname"
NAME_STEP = "Rename"
DESCRIPTION_STEP = "Change Description"

#: What a write may be refused with, said by name.
REFUSALS = (
    CustomSpriteError,
    ChangerError,
    GraphicsError,
    PatchError,
    ProjectError,
    OSError,
)
#: Why a command sprite with a sprite patch may be no changer.
HAS_PATCH = "it has a sprite patch, which gives it its code"


class _AsIs:
    """The custom sprite, or the changer's row, as the project holds it: no
    override."""

    def __repr__(self) -> str:
        return "AS_IS"


AS_IS: Final = _AsIs()


@dataclass(frozen=True)
class Held:
    """What the project holds for one sprite ID, as the window last read
    it."""

    #: The ID's file as listed; ``None`` for none.
    found: custom_sprites.ProjectSprite | None
    #: Its nickname in ``project.json``; ``""`` for none.
    nickname: str
    #: The property tables' words; ``None`` for files that cannot be read.
    words: Properties | None
    #: Its row as a changer; ``None`` for no changer.
    changer: Row = None

    @property
    def custom(self) -> CustomSprite | None:
        """The ID's custom sprite; ``None`` for none or a file that cannot
        be read."""
        return None if self.found is None else self.found.sprite


def switched_off(
    listed: tuple[patches.ProjectPatch, ...], id: int
) -> list[patches.ProjectPatch]:
    """The enabled sprite patches of ``id`` among ``listed``: what making it
    stock switches off, written for it and not for what is left in its ID."""
    return [row for row in custom_sprites.sprite_patches(listed, id) if row.enabled]


@dataclass(frozen=True)
class Snapshot:
    """A draft's overrides at one moment."""

    fields: dict[Field, int]
    custom: CustomSprite | None | _AsIs
    nickname: str | None
    changer: Row | _AsIs


@dataclass
class Step:
    """One change of a draft: its name, the draft before and after it, and
    what consecutive changes merge into it (``None`` for nothing)."""

    name: str
    before: Snapshot
    after: Snapshot
    merge: object


class Draft:
    """The pending changes of sprite :attr:`sprite`."""

    def __init__(self, sprite: int) -> None:
        self.sprite = sprite
        #: Each changed field's value.
        self.fields: dict[Field, int] = {}
        #: The custom sprite: a new or changed one, ``None`` for stock, or
        #: :data:`AS_IS`.
        self.custom: CustomSprite | None | _AsIs = AS_IS
        #: The nickname as typed; ``None`` for as it is.
        self.nickname: str | None = None
        #: The changer's row: a new or changed one, ``None`` for none, or
        #: :data:`AS_IS`.
        self.changer: Row | _AsIs = AS_IS
        self._undo: list[Step] = []
        self._redo: list[Step] = []
        #: Whether the last step takes the next change of its ``merge``.
        self._open = False

    @property
    def pending(self) -> bool:
        """Whether anything waits for Apply."""
        return (
            bool(self.fields)
            or self.custom is not AS_IS
            or self.nickname is not None
            or self.changer is not AS_IS
        )

    @property
    def builds(self) -> bool:
        """Whether Apply writes what a normal sprite's picture is built from:
        the sprite file or the words. A nickname alone is not."""
        return bool(self.fields) or self.custom is not AS_IS

    # -- what is shown ---------------------------------------------------------

    def shown_custom(self, held: Held) -> CustomSprite | None:
        """The custom sprite shown: the pending one, else the held one."""
        return held.custom if self.custom is AS_IS else self.custom

    def is_custom(self, held: Held) -> bool:
        """Whether the ID is shown custom: a file that cannot be read is."""
        if self.custom is AS_IS:
            return held.found is not None
        return self.custom is not None

    def going_stock(self, held: Held) -> bool:
        """Whether Apply deletes the ID's file."""
        return self.custom is None and held.found is not None

    def shown_changer(self, held: Held) -> Row:
        """The changer's row shown: the pending one, else the held one."""
        return held.changer if self.changer is AS_IS else self.changer

    def going_empty(self, held: Held) -> bool:
        """Whether Apply makes a changer an empty ID."""
        return self.changer is None and held.changer is not None

    def shown_nickname(self, held: Held) -> str:
        return held.nickname if self.nickname is None else self.nickname

    def derived(self, held: Held) -> Derived | None:
        """The rows the build derives as the shown custom sprite has it."""
        return sprite_properties.derived_of(self.shown_custom(held))

    def derives(self, held: Held, table: Table) -> bool:
        found = self.derived(held)
        return found is not None and table in found.tables

    def word(self, held: Held, table: Table) -> int:
        """The sprite's word of ``table`` as shown: a derived row as the
        build writes it for the shown custom sprite, else the table's with
        the pending fields laid over it."""
        custom = self.shown_custom(held)
        if self.derives(held, table):
            return sprite_properties.built_word_of(
                held.words, table, self.sprite, custom
            )
        word = held.words.word(table, self.sprite)
        for field, value in self.fields.items():
            if field.table is table:
                word = field.set(word, value)
        return word

    # -- the changes -----------------------------------------------------------

    def set_field(self, held: Held, field: Field, value: int) -> None:
        self.fields[field] = value
        self.prune(held)

    def set_custom(self, held: Held, custom: CustomSprite | None | _AsIs) -> None:
        self.custom = custom
        self.prune(held)

    def set_changer(self, held: Held, row: Row) -> None:
        self.changer = row
        self.prune(held)

    def set_nickname(self, held: Held, text: str) -> None:
        self.nickname = text
        self.prune(held)

    def reset(self, held: Held, stock: Properties) -> None:
        """Make every field of the sprite's own tables, those not derived,
        the stock value."""
        for table in sprite_properties.TABLES:
            if self.derives(held, table):
                continue
            word = stock.word(table, self.sprite)
            for field in sprite_properties.fields(table):
                self.fields[field] = field.get(word)
        self.prune(held)

    def prune(self, held: Held) -> None:
        """Drop each override equal to what ``held`` holds, and the fields
        of a table the shown custom sprite derives."""
        if self.custom is not AS_IS and (
            (self.custom is None and held.found is None)
            or (held.custom is not None and self.custom == held.custom)
        ):
            self.custom = AS_IS
        if self.nickname is not None and trimmed(self.nickname) == held.nickname:
            self.nickname = None
        if self.changer is not AS_IS and self.changer == held.changer:
            self.changer = AS_IS
        if held.words is None:
            return
        self.fields = {
            field: value
            for field, value in self.fields.items()
            if not self.derives(held, field.table)
            and field.get(held.words.word(field.table, self.sprite)) != value
        }

    # -- the history -----------------------------------------------------------

    def _snapshot(self) -> Snapshot:
        return Snapshot(dict(self.fields), self.custom, self.nickname, self.changer)

    def _restore(self, held: Held, snapshot: Snapshot) -> None:
        self.fields = dict(snapshot.fields)
        self.custom, self.nickname = snapshot.custom, snapshot.nickname
        self.changer = snapshot.changer
        self.prune(held)

    @contextmanager
    def step(self, name: str, merge: object = None) -> Iterator[None]:
        """Make what the block changes one step called ``name``. A change
        of the same ``merge`` as the last step's, while that is open
        (until :meth:`seal`, another step, an undo or a redo), joins it; a
        step that leaves the draft as it was is none."""
        before = self._snapshot()
        yield
        after = self._snapshot()
        last = self._undo[-1] if self._undo else None
        if self._open and merge is not None and last.merge == merge:
            last.after = after
            if last.after == last.before:
                self._undo.pop()
                self._open = False
            self._redo.clear()
            return
        if after == before:
            return
        self._undo.append(Step(name, before, after, merge))
        self._redo.clear()
        self._open = merge is not None

    def seal(self) -> None:
        """End the open step's merging: the field it merges was left."""
        self._open = False

    @property
    def undo_name(self) -> str | None:
        """The name of the step :meth:`undo` takes back; ``None`` for none."""
        return self._undo[-1].name if self._undo else None

    @property
    def redo_name(self) -> str | None:
        return self._redo[-1].name if self._redo else None

    def undo(self, held: Held) -> None:
        """Put the draft back as it was before its last step."""
        step = self._undo.pop()
        self._redo.append(step)
        self._open = False
        self._restore(held, step.before)

    def redo(self, held: Held) -> None:
        """Make the step :meth:`undo` took back again."""
        step = self._redo.pop()
        self._undo.append(step)
        self._open = False
        self._restore(held, step.after)

    def differs_from(self, held: Held, stock: Properties) -> bool:
        """Whether a word of the sprite's own tables, as shown, is not the
        stock one: what Reset Sprite would change."""
        return any(
            self.word(held, table) != stock.word(table, self.sprite)
            for table in sprite_properties.TABLES
            if not self.derives(held, table)
        )


@dataclass
class Applied:
    """What an :func:`apply` wrote that a sprite's picture is built from."""

    #: The sprite file, or a patch it switched off.
    file: bool = False
    #: A property table's words.
    words: bool = False


class Refused(Exception):
    """A write of :func:`apply` was refused: :attr:`message` names it,
    :attr:`error` says why and :attr:`applied` is what was written before
    it."""

    def __init__(self, message: str, error: Exception, applied: Applied) -> None:
        super().__init__(message)
        self.message, self.error, self.applied = message, error, applied


def apply(
    draft: Draft,
    workspace: Workspace,
    held: Held,
    listed: tuple[patches.ProjectPatch, ...],
    changed: Callable[[], None],
) -> Applied:
    """Write ``draft``, ``held`` and ``listed`` the project's state it was
    made over: the sprite file (new, saved, or deleted with its enabled
    sprite patches switched off), then ``changed`` so the catalog reads it,
    the nickname and ``changed`` again, then the fields, or the changer's row
    and ``changed`` again, in one step. A new file is refused with Custom
    sprites off, and so is a changer's row, and one that takes the ID from a
    sprite patch. A refusal raises :class:`Refused`; what was written before
    it stays."""
    project = workspace.project
    id = draft.sprite
    done = Applied()
    custom = draft.custom
    if custom is not AS_IS:
        try:
            if custom is None:
                name = held.found.path.name if held.custom is None else held.custom.name
                message = f"{name} could not be made stock."
                if held.custom is not None:
                    for row in switched_off(listed, id):
                        patches.set_enabled(project, row.id, False)
                        done.file = True
                held.found.path.unlink()
            elif held.found is None:
                message = f"{spelled(id)} could not be made custom."
                # A draft made custom before the feature was switched off.
                if not custom_sprites.is_on(project):
                    raise CustomSpriteError(OFF)
                custom_sprites.new(project, custom)
            else:
                message = f"{custom.name} could not be saved."
                custom_sprites.save(project, custom)
        except REFUSALS as error:
            raise Refused(message, error, done) from error
        done.file = True
        changed()
    if draft.nickname is not None:
        try:
            project.set_sprite_nickname(id, draft.nickname)
        except REFUSALS as error:
            raise Refused(
                f"{spelled(id)}'s nickname could not be saved.", error, done
            ) from error
        changed()
    if draft.fields:
        try:
            words = sprite_properties.read(workspace)
            tables: dict[Table, int] = {}
            for field, value in draft.fields.items():
                word = tables.get(field.table, words.word(field.table, id))
                tables[field.table] = field.set(word, value)
            sprite_properties.set_words(
                workspace,
                {table: {id: word} for table, word in tables.items()},
                sprite_properties.changes_step(id, list(draft.fields)),
            )
        except SpritePropertiesError as error:
            name = sprite_catalog.info(id).name
            raise Refused(
                f"{name}'s properties could not be changed.", error, done
            ) from error
        done.words = True
    if draft.changer is not AS_IS:
        model = changers_of(id)
        try:
            # A draft made before the feature was switched off.
            if not custom_sprites.is_on(project):
                raise ChangerError(OFF)
            if custom_sprites.sprite_patches(listed, id) and not model.leaves_patch(
                id, draft.changer
            ):
                raise ChangerError(HAS_PATCH)
            model.edit(workspace, id, draft.changer)
        except ChangerError as error:
            raise Refused(
                f"{model.NAME} {spelled(id)} could not be changed.",
                error,
                done,
            ) from error
        changed()
    return done


def made_custom(id: int, nickname: str) -> CustomSprite:
    """The custom sprite Type: Custom makes of ``id``: a stock sprite's with
    its own behavior under its name, a free slot's with no base under
    ``Custom $ID``; ``nickname``, where there is one, is the name."""
    if slot_of(id).kind == STOCK:
        return CustomSprite(id, nickname or sprite_catalog.bundled(id).name, id)
    return CustomSprite(id, nickname or default_name(id))


def default_name(id: int) -> str:
    """What a free slot made custom is called until renamed."""
    return f"Custom {spelled(id)}"
