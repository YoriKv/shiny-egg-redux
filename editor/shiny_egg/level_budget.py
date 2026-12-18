"""How much room the level data has, as Save would leave the project: the
totals Project > Levels shows and the budget of one level that an edit is
warned by and Level > Statistics reports, from one sizing rule.

**A snapshot** (:class:`LevelData`) is everything this reads from disk: the
runs and the tails' rooms the source declares, and every level file's size
as saved, the overlay's over the stock one. :func:`read_level_data` reads it,
off the UI thread; everything else here reads nothing, so a budget is
computed on the UI thread per edit from a snapshot and the pending changes.

**A file's size as Save would leave it** (:meth:`LevelData.sizer`) is its
pending bytes' length, the stock file's size when it waits to be put back,
or its size as saved. So is bank ``$51``'s text block
(:meth:`LevelData.text_growth`), which shares the first tail, and with
Expandable strings the text of every home it moves, whose claim
on the level data's room (:meth:`LevelData.claim`) comes off that tail and
off bank ``$00``'s run. :meth:`LevelData.rooms` is the one place both this
budget and Project > Strings' work the tails' rooms out.

**The graphics share the room after them.** With Expandable graphics on as
well, the bytes the compressed graphics and tilemaps leave before
``DATA_5F9380`` are a further tail (:class:`yi_tools.level_layout.
AfterGraphics`), worked out once from the graphics as saved by the build's
own compile step (:func:`shiny_egg.graphics.after_graphics`): a graphics edit
moves the level data's room once it is saved. On a compile cache the owed
build has not filled yet it is not known, and :func:`read_level_data` raises
:class:`~shiny_egg.build.UnpricedUntilBuilt`. The build's own plan
(:func:`yi_tools.level_layout.arrange`) places the files there, so the bytes
it leaves before a sprite file it moves to a bank's first byte are no room.

**The totals** (:func:`totals`) are every file the next build places against
the room it has, as ``docs/editor/levels-window.md`` says. **A level's
budget** (:func:`budget`) is the region that limits it and the bytes free
there: with Expandable levels the whole level data, else the tightest run
holding one of its files.

Qt-free.
"""

from __future__ import annotations

import functools
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from shiny_egg.graphics import after_graphics
from shiny_egg.levels import LEVEL_FOLDER, expandable, label, level_files, stock_folder
from shiny_egg.project import ASSETS_NAME, Project
from shiny_egg.project_history import stock as stock_file
from shiny_egg.stages import FONT_TABLE
from shiny_egg.wording import plural
from yi_tools import asm_text, strings_layout
from yi_tools.assets import EXTRACT
from yi_tools.features import (
    ADDITIONAL_LEVEL_IDS,
    EXPANDABLE_GRAPHICS,
    EXPANDABLE_STRINGS,
)
from yi_tools.level_data import level_file
from yi_tools.level_layout import (
    BLANK_STREAM_LENGTH,
    NO_CLAIM,
    TEXT_BANK,
    AfterGraphics,
    Claim,
    LayoutError,
    Plan,
    Pool,
    Sizer,
    arrange,
    home_runs,
    placed_labels,
    pools,
    stock_text_size,
    tail_rooms,
    with_text,
)
from yi_tools.paths import GAME_FOLDER
from yi_tools.strings_layout import HOMES, Home, Sizes

#: What a budget with Expandable levels on calls its region: every run and
#: tail together.
LEVEL_DATA = "Level data"
#: Bank ``$51``'s text, and the bank file that places it and its tail.
TEXT_DOCUMENT = Path(GAME_FOLDER) / asm_text.TEXT_FILE
TEXT_BANK_FILE = Path(GAME_FOLDER, "Banks", f"{TEXT_BANK}.asm")


def scene_document(home: Home) -> Path:
    """The project path of the file ``home``'s bodies are in: its table file
    or its bank."""
    return Path(GAME_FOLDER) / home.file


#: Every document whose text takes room from the level data's.
TEXT_DOCUMENTS = tuple(
    dict.fromkeys((TEXT_DOCUMENT, *(scene_document(home) for home in HOMES)))
)


@functools.lru_cache(maxsize=8)
def text_size(data: bytes) -> int:
    """The bytes the text block of the file ``data`` emits: kept for the
    last few, as a budget is worked out per edit."""
    return asm_text.block_size(data.decode("utf-8"))


@functools.cache
def _scanned(folder: Path, extracted: int) -> dict[str, int]:
    """The size of every file in ``folder``, an extraction's level files,
    by name; ``extracted`` is when its extraction was recorded, so a new
    one is scanned again."""
    with os.scandir(folder) as found:
        return {entry.name: entry.stat().st_size for entry in found}


@functools.lru_cache(maxsize=32)
def scene_sizes(
    data: bytes, home: Home, table: tuple[tuple[str, int], ...]
) -> tuple[int, ...]:
    """The bytes of each of ``home``'s bodies in the file ``data``, read
    through the font ``table``: kept for the last few, as a budget is worked
    out per edit."""
    found = strings_layout.bodies(data.decode("utf-8"), home, dict(table))
    return tuple(len(body.data) for body in found)


@dataclass(frozen=True)
class SceneData:
    """Expandable strings' text as read from disk once: what its claim on
    the level data's room needs besides the pending changes."""

    #: Each home's room, by name (:func:`yi_tools.strings_layout.home_room`).
    rooms: Mapping[str, int]
    #: The bodies' sizes as saved, and as the stock files hold them.
    saved: Sizes
    stock: Sizes
    #: The font table, as items: what a pending document is read through.
    table: tuple[tuple[str, int], ...]

    def sizes(self, changes: Mapping[Path, bytes | None]) -> Sizes:
        """The bodies' sizes as Save would leave them, with ``changes`` the
        pending ones."""
        found = {}
        for home in HOMES:
            path = scene_document(home)
            if path not in changes:
                found[home.name] = self.saved.of(home)
            elif (held := changes[path]) is None:
                found[home.name] = self.stock.of(home)
            else:
                found[home.name] = scene_sizes(held, home, self.table)
        return Sizes(found)


def read_scene_data(project: Project) -> SceneData:
    """``project``'s :class:`SceneData`: the homes' rooms from the stock
    bank files, and the bodies saved and stock."""
    table = tuple(asm_text.font(project.read(FONT_TABLE).decode("utf-8")).items())
    rooms = {}
    for home in HOMES:
        bank = project.stock(Path(GAME_FOLDER) / home.bank).decode("utf-8")
        rooms[home.name] = strings_layout.home_room(bank, home)
    return SceneData(
        rooms,
        Sizes(
            {
                home.name: scene_sizes(project.read(scene_document(home)), home, table)
                for home in HOMES
            }
        ),
        Sizes(
            {
                home.name: scene_sizes(project.stock(scene_document(home)), home, table)
                for home in HOMES
            }
        ),
        table,
    )


@dataclass(frozen=True)
class LevelData:
    """A project's level data as read from disk once: what a budget needs
    besides the pending changes."""

    #: Whether the next build has Expandable levels, and Additional level
    #: IDs, which places the added levels' files.
    expandable: bool
    added: bool
    pools: tuple[Pool, ...]
    #: Each tail's room by region (:func:`yi_tools.level_layout.tail_rooms`).
    tail_rooms: Mapping[str, int]
    #: Every stock level file's size, by name.
    stock: Mapping[str, int]
    #: Every level file's size as saved, the overlay's over the stock one,
    #: by name.
    saved: Mapping[str, int]
    #: Where the stock files are, for what is missing from them.
    assets: Path
    #: The text block's bytes as the bank file places it (the cartridge's),
    #: as the stock file emits it, and as saved.
    stock_text: int
    stock_text_file: int
    saved_text: int
    #: Expandable strings' text, for a next build that has it; ``None``
    #: without, which claims no room.
    scenes: SceneData | None = None
    #: The room the compressed graphics leave, for a next build with
    #: Expandable levels and Expandable graphics; ``None`` without.
    after: AfterGraphics | None = None

    def text_growth(self, changes: Mapping[Path, bytes | None]) -> int:
        """The bytes the text block has grown by as Save would leave it,
        with ``changes`` the pending ones; below zero, shrunk by."""
        if TEXT_DOCUMENT in changes:
            held = changes[TEXT_DOCUMENT]
            size = self.stock_text_file if held is None else text_size(held)
        else:
            size = self.saved_text
        return size - self.stock_text

    def claim(self, changes: Mapping[Path, bytes | None]) -> Claim:
        """The room Expandable strings' text takes of the level data's as
        Save would leave it, with ``changes`` the pending ones
        (:func:`yi_tools.strings_layout.claim`); none without the feature."""
        if self.scenes is None:
            return NO_CLAIM
        return strings_layout.claim(self.scenes.sizes(changes), self.scenes.rooms)

    def rooms(self, growth: int, claim: Claim = NO_CLAIM) -> dict[str, int]:
        """The tails' rooms with the text block ``growth`` bytes over the
        cartridge's and ``claim`` taken
        (:func:`~yi_tools.level_layout.with_text`)."""
        return with_text(self.tail_rooms, growth, claim)

    @functools.cached_property
    def homes(self) -> dict[str, str]:
        """Each placed file's run by label (:func:`~yi_tools.level_layout.
        home_runs`)."""
        return home_runs(self.pools, self.expandable)

    def sizer(self, changes: Mapping[Path, bytes | None]) -> Sizer:
        """Each level file's size as Save would leave it, with ``changes``
        the pending ones (``Workspace.view().changes``); a file with none
        that is missing raises :class:`LayoutError`."""

        def size(relative: PurePosixPath) -> int:
            name = relative.name
            path = _asset_path(relative)
            if path in changes:
                held = changes[path]
                return self.stock[name] if held is None else len(held)
            if name not in self.saved:
                raise LayoutError(
                    f"{relative} is missing from {self.assets} -- extract the "
                    f"assets again: {EXTRACT}"
                )
            return self.saved[name]

        return size


@functools.cache
def _asset_path(relative: PurePosixPath) -> Path:
    """Where the level file ``relative`` is among a workspace's changes:
    kept, since making the path and hashing it is most of a budget's time,
    and the budget is asked on every change of tab."""
    return Path(ASSETS_NAME, *relative.parts)


def read_level_data(project: Project, *, fill_cold: bool = False) -> LevelData:
    """``project``'s :class:`LevelData`: the source's pools and tails, one
    listing of the stock files, kept until they are extracted again, and
    one of the overlay's. The room after the graphics fills a cold compile
    cache only with ``fill_cold``
    (:class:`~shiny_egg.build.UnpricedUntilBuilt`)."""
    stock = _scanned(stock_folder(project), project.extracted())
    folder = project.overlay / LEVEL_FOLDER
    saved = dict(stock)
    if folder.is_dir():
        with os.scandir(folder) as found:
            saved |= {entry.name: entry.stat().st_size for entry in found}
    on = expandable(project)
    return LevelData(
        on,
        ADDITIONAL_LEVEL_IDS.on(project.feature_state),
        pools(project.source),
        tail_rooms(project.source),
        stock,
        saved,
        project.assets,
        stock_text_size(project.read(TEXT_BANK_FILE).decode("utf-8")),
        text_size(stock_file(project, TEXT_DOCUMENT)),
        text_size(project.read(TEXT_DOCUMENT)),
        (
            read_scene_data(project)
            if EXPANDABLE_STRINGS.id in project.feature_state
            else None
        ),
        (
            after_graphics(project, fill_cold=fill_cold)
            if on and EXPANDABLE_GRAPHICS.id in project.feature_state
            else None
        ),
    )


@dataclass(frozen=True)
class Totals:
    """Every level file the next build places against the room it has."""

    expandable: bool
    #: The bytes of every placed file, the blank stream included.
    used: int
    #: The room the runs have, and with Expandable levels the tails, that
    #: after the compressed graphics included, less the bytes the plan
    #: leaves before a sprite file it moves to a bank's first byte there.
    room: int
    #: The build's plan; ``None`` when Expandable levels' cannot place the
    #: level data, and :attr:`problem` says why.
    plan: Plan | None
    problem: str = ""

    @property
    def free(self) -> int:
        """The bytes left; below zero, the bytes over."""
        return self.room - self.used


def totals(data: LevelData, changes: Mapping[Path, bytes | None]) -> Totals:
    """``data``'s totals with ``changes`` pending: each file's size as
    :meth:`LevelData.sizer` has it, and the room less what the text takes
    (:meth:`LevelData.text_growth`, :meth:`LevelData.claim`)."""
    size = data.sizer(changes)
    growth = data.text_growth(changes)
    claim = data.claim(changes)
    files = [
        size(level_file(one))
        for one in placed_labels(data.pools, data.expandable, added=data.added)
    ]
    used = sum(files)
    room = sum(pool.room for pool in data.pools) - sum(claim.pools.values())
    if not data.expandable:
        found = arrange(data.pools, data.tail_rooms, size, False, claim)
        return Totals(False, used, room, found)
    used += BLANK_STREAM_LENGTH if 0 in files else 0
    room += sum(data.tail_rooms.values()) - growth - claim.tail
    if data.after:
        room += data.after.room
    try:
        found = arrange(
            data.pools,
            data.rooms(growth, claim),
            size,
            True,
            claim,
            data.after,
            added=data.added,
        )
    except LayoutError as error:
        return Totals(True, used, room, None, str(error))
    return Totals(True, used, room - sum(tail.gaps for tail in found.tails), found)


@dataclass(frozen=True)
class Budget:
    """The room one level has left."""

    #: The region that limits it: a run's name, or :data:`LEVEL_DATA`.
    region: str
    #: The bytes left there; below zero, the bytes over.
    free: int
    #: Why Expandable levels' plan cannot place the level data; ``""`` when
    #: it can, and always with the feature off.
    problem: str = ""

    @property
    def over(self) -> bool:
        return self.free < 0 or bool(self.problem)


def budget(
    data: LevelData, changes: Mapping[Path, bytes | None], level: int
) -> Budget | None:
    """``level``'s budget with ``changes`` pending; ``None`` with Expandable
    levels off for a level none of whose files the stock build places."""
    found = totals(data, changes)
    if data.expandable:
        return Budget(LEVEL_DATA, found.free, found.problem)
    runs = {
        data.homes[path.stem] for path in level_files(level) if path.stem in data.homes
    }
    if not runs:
        return None
    tightest = min(
        (found.plan.region(run) for run in sorted(runs)), key=lambda run: run.free
    )
    return Budget(tightest.name, tightest.free)


def over_text(found: Budget) -> str:
    """What an over budget means, lower-case: ``Bank4C is 12 bytes over its
    room; the build will refuse it until...``."""
    if found.free < 0:
        what = f"{found.region} is {_bytes(-found.free)} over its space"
    else:
        what = f"{found.region} does not fit: {found.problem}"
    return (
        f"{what}; File > Build fails until you make room in "
        "Project > Levels or Project > Features"
    )


def outgrown(level: int, found: Budget) -> str:
    """The sentence that says an edit took ``level`` past its room."""
    return f"Level {label(level)}: {over_text(found)}"


def _bytes(count: int) -> str:
    return f"{count:,} {plural(count, 'byte')}"
