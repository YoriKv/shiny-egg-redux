"""Where a build places the text outside bank ``$51``'s block: the intro
story, the ending, the credits, the file select's text and the boot screens.

**Each home is of fixed size** (:data:`HOMES`): the bytes the cartridge
gives it, declared once by the ``%TEXT_FILL`` that closes it in its bank
file (:func:`home_room`), which fills what the bodies leave so that what
follows stays where it is. The intro story's, the ending's and the credits'
bodies are a table file the bank includes; the file select's and the boot
screens' are in the bank file itself (:attr:`Home.inside`). Without
Expandable strings a home past its size is refused by name (:func:`lay_out`)
before asar would refuse it less plainly.

**Expandable strings** (:data:`yi_tools.features.EXPANDABLE_STRINGS`):

- The bodies of :data:`TAIL_HOMES` (all but the credits') leave their homes,
  which keep their size as a fill, for the end of bank ``$51``'s tail, after
  the level files Expandable levels puts there and before its free bytes.
  The GSU reads each home's bodies through ROMB, set from a bank its code
  hands it, so any one bank serves. Their bytes come off that tail's room
  (:attr:`yi_tools.level_layout.Claim.tail`), which bank ``$51``'s text
  block and Expandable levels share.
- The credits are read from the copy of bank ``$00``'s block in WRAM, so they
  stay inside that block. The pages stay home while they fit; past that the
  largest leave, the earlier first among equals, until the rest fit
  (:func:`~yi_tools.level_layout.leaving`), and go to the end of bank
  ``$00``'s level run (:data:`CREDITS_POOL`), before its free bytes, inside
  the same block. Their
  bytes come off that run's room (:attr:`~yi_tools.level_layout.Claim.pools`).
  The page table keeps its place and its rows.

:func:`write` emits the result as the asm ``%MOVED_TEXT`` includes, each body
as its labels and its bytes, into the build's output directory.

Standard library only.
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath

from yi_tools import asm_lex, asm_text, scene_text, screen_text
from yi_tools.asm_text import Body
from yi_tools.features import EXPANDABLE_STRINGS
from yi_tools.level_layout import (
    NO_CLAIM,
    TEXT_BANK,
    Claim,
    LayoutError,
    bytes_text,
    leaving,
    tail_name,
)
from yi_tools.paths import GAME_FOLDER


@dataclass(frozen=True)
class Home:
    """A home of text, fixed in size."""

    #: The name its ``%TEXT_FILL`` gives it.
    name: str
    #: What a refusal calls it.
    what: str
    #: The file that holds its bodies, and the bank file that closes it with
    #: ``%TEXT_FILL``, within the game folder: a table file the bank
    #: includes, which holds the bodies and nothing else, or the bank file
    #: itself.
    file: PurePosixPath
    bank: PurePosixPath
    #: The label of its first body, and the bank's label of no bytes after
    #: its last.
    first: str
    end: str

    @property
    def inside(self) -> bool:
        """Whether its bodies are in its bank file, between :attr:`first`
        and :attr:`end`, and not a table file of their own."""
        return self.file == self.bank


def _inside(name: str, what: str, bank: PurePosixPath, first: str, end: str) -> Home:
    return Home(name, what, bank, bank, first, end)


INTRO = Home(
    "IntroStory",
    "the intro story",
    scene_text.INTRO_FILE,
    scene_text.INTRO_BANK,
    scene_text.INTRO_FIRST,
    scene_text.INTRO_LAST,
)
ENDING = Home(
    "EndingText",
    "the ending text",
    scene_text.ENDING_FILE,
    scene_text.ENDING_BANK,
    scene_text.ENDING,
    scene_text.ENDING_LAST,
)
CREDITS = Home(
    "Credits",
    "the credits",
    scene_text.CREDITS_FILE,
    scene_text.CREDITS_BANK,
    scene_text.CREDITS_FIRST,
    scene_text.CREDITS_LAST,
)
OPENING = _inside(
    "FileSelectOpening",
    "the file select's opening text",
    screen_text.FILE_SELECT_BANK,
    screen_text.OPENING,
    screen_text.OPENING_END,
)
TITLES = _inside(
    "FileSelectTitles",
    "the file select's titles",
    screen_text.FILE_SELECT_BANK,
    screen_text.TITLES_FIRST,
    screen_text.TITLES_END,
)
PROMPTS = _inside(
    "FileSelectPrompts",
    "the file select's prompts",
    screen_text.FILE_SELECT_BANK,
    screen_text.PROMPTS_FIRST,
    screen_text.PROMPTS_END,
)
PAL_CONSOLE = _inside(
    "PalConsoleText",
    "the PAL console screen",
    screen_text.BOOT_BANK,
    screen_text.PAL_CONSOLE,
    screen_text.PAL_CONSOLE_END,
)
CONTROLLER_ERROR = _inside(
    "ControllerErrorText",
    "the controller-error screen",
    screen_text.BOOT_BANK,
    screen_text.CONTROLLER_ERROR,
    screen_text.CONTROLLER_ERROR_END,
)
#: The homes in the bank files whose code reads them: the file select's and
#: the boot screens', in the order the editor lists them.
SCREEN_HOMES = (OPENING, TITLES, PROMPTS, PAL_CONSOLE, CONTROLLER_ERROR)
#: Every home, in the order the editor lists them.
HOMES = (INTRO, ENDING, CREDITS, *SCREEN_HOMES)
#: The homes whose bodies Expandable strings moves after bank ``$51``'s tail.
TAIL_HOMES = (INTRO, ENDING, *SCREEN_HOMES)

#: The level run whose end takes the credits pages that leave home.
CREDITS_POOL = "Bank00"
#: The generated asm, inside a build's output directory: the include root,
#: the folder under it ``%MOVED_TEXT`` names, and its files.
GENERATED_DIR = ".strings-layout"
GENERATED_FOLDER = "ExpandableStrings"
TAIL_FILE = tail_name(TEXT_BANK)
CREDITS_HOME_FILE = "Credits"


def home_room(text: str, home: Home) -> int:
    """The bytes ``home``'s ``%TEXT_FILL`` in ``text``, its bank file's, gives
    it: the cartridge's."""
    found = re.findall(
        rf"^\s*%TEXT_FILL\(\s*{home.name}\s*,\s*\$[0-9A-Fa-f]+\s*,\s*(\d+)\s*\)",
        text,
        re.M,
    )
    if len(found) != 1:
        raise LayoutError(
            f"{home.bank} closes {home.what} with %TEXT_FILL({home.name}, ...) "
            f"{len(found)} times, not once"
        )
    return int(found[0])


def bodies(text: str, home: Home, table: Mapping[str, int]) -> tuple[Body, ...]:
    """``home``'s bodies in ``text``, the text of the file that holds them:
    a table file's to its end, or the bank's to the end label, which is left
    out."""
    where = home.file.as_posix()
    if not home.inside:
        return tuple(asm_text.bodies(text, home.first, None, table, where))
    return tuple(asm_text.bodies(text, home.first, home.end, table, where)[:-1])


def aliases(bank: str, home: Home) -> tuple[str, ...]:
    """The labels ``bank``, ``home``'s bank file's text, declares on the lines
    right above the one that includes its table file: names of its first
    body's address, which a build that moves the bodies declares with
    them. None for a home inside its bank, whose first body holds its own
    labels."""
    if home.inside:
        return ()
    include = ["incsrc", f'"{home.file.as_posix()}"']
    lines = bank.splitlines()
    found = [
        at
        for at, line in enumerate(lines)
        if "incsrc" in line and asm_lex.code(line).split() == include
    ]
    if len(found) != 1:
        raise LayoutError(
            f"{home.bank} includes {home.file} {len(found)} times, not once"
        )
    labels: list[str] = []
    for line in reversed(lines[: found[0]]):
        label = asm_lex.label(asm_lex.code(line))
        if label is None:
            break
        labels.insert(0, label)
    return tuple(labels)


@dataclass(frozen=True)
class Sizes:
    """The bytes of each home's bodies, in order, by the home's name."""

    bodies: Mapping[str, tuple[int, ...]]

    def of(self, home: Home) -> tuple[int, ...]:
        return self.bodies[home.name]

    def used(self, home: Home) -> int:
        return sum(self.of(home))

    @property
    def credits(self) -> tuple[int, ...]:
        return self.of(CREDITS)

    def moving(self, credits_room: int) -> int:
        """The bytes of the credits pages that leave a home of
        ``credits_room`` bytes (:func:`~yi_tools.level_layout.leaving`)."""
        return sum(self.credits[index] for index in leaving(self.credits, credits_room))


def claim(sizes: Sizes, rooms: Mapping[str, int]) -> Claim:
    """The room the text of ``sizes`` takes from the level data's with
    Expandable strings, its homes' rooms ``rooms`` by name."""
    moved = sizes.moving(rooms[CREDITS.name])
    return Claim(
        tail=sum(sizes.used(home) for home in TAIL_HOMES),
        pools={CREDITS_POOL: moved} if moved else {},
    )


def over_home(home: Home, used: int, room: int) -> str:
    """What a kind of ``used`` bytes needs past a home of ``room``, as what
    "the text needs" goes on with; ``""`` when it fits."""
    if used <= room:
        return ""
    return (
        f"{bytes_text(used - room)} more than the {room:,} the cartridge has for "
        f"{home.what}"
    )


def over_homes(sizes: Sizes, rooms: Mapping[str, int]) -> str:
    """What the homes of ``sizes`` need past their size, their rooms
    ``rooms`` by name, as a sentence; ``""`` when every one fits."""
    over = [
        found
        for home in HOMES
        if (found := over_home(home, sizes.used(home), rooms[home.name]))
    ]
    return f"The text needs {' and '.join(over)}" if over else ""


@dataclass(frozen=True)
class Scenes:
    """Every home's bodies as a source holds them, and the homes' rooms."""

    bodies: Mapping[Home, tuple[Body, ...]]
    #: Each home's room, by its name.
    rooms: Mapping[str, int]

    @property
    def sizes(self) -> Sizes:
        return Sizes(
            {
                home.name: tuple(len(body.data) for body in self.bodies[home])
                for home in HOMES
            }
        )


def read(src_dir: Path) -> Scenes:
    """Every home as ``src_dir`` holds it, each first body named by its
    bank's :func:`aliases` too."""
    game = src_dir / GAME_FOLDER
    table = asm_text.font((game / asm_text.FONT_FILE).read_text(encoding="utf-8"))
    found: dict[Home, tuple[Body, ...]] = {}
    rooms: dict[str, int] = {}
    for home in HOMES:
        bank = (game / home.bank).read_text(encoding="utf-8")
        first, *rest = bodies(
            (game / home.file).read_text(encoding="utf-8"), home, table
        )
        named = replace(first, labels=(*aliases(bank, home), *first.labels))
        found[home] = (named, *rest)
        rooms[home.name] = home_room(bank, home)
    return Scenes(found, rooms)


@dataclass(frozen=True)
class Placement:
    """Where a build places the homes' bodies."""

    #: Whether it is Expandable strings', or the cartridge's.
    expandable: bool
    scenes: Scenes
    #: The credits pages that leave home, by their first label.
    moved: tuple[str, ...]
    claim: Claim


def place(scenes: Scenes, expandable: bool) -> Placement:
    """Where the bodies of ``scenes`` go: in their homes without Expandable
    strings, where :class:`LayoutError` refuses by name each home past its
    size; with it, as this module's rule says."""
    sizes = scenes.sizes
    if not expandable:
        if over := over_homes(sizes, scenes.rooms):
            raise LayoutError(
                f"{over}; only a build with {EXPANDABLE_STRINGS.name} gives it "
                f"more room"
            )
        return Placement(False, scenes, (), NO_CLAIM)
    pages = scenes.bodies[CREDITS]
    moved = tuple(
        pages[index].labels[0]
        for index in sorted(leaving(sizes.credits, scenes.rooms[CREDITS.name]))
    )
    return Placement(True, scenes, moved, claim(sizes, scenes.rooms))


def _rows(body: Body) -> list[str]:
    labels = [f"{label}:" for label in body.labels]
    return [*labels, *asm_lex.db_rows(body.data), ""]


def _same_bank(home: Home) -> str:
    return (
        f"\tassert (pc()-1)>>16 == {home.first}>>16, "
        f'"{home.what.capitalize()} ends in another bank than it starts in."'
    )


def _inside_block(start: str) -> str:
    return (
        f"\tassert {start} >= YI_MainRAMCodeBlock && pc() <= ROMBANK00_END, "
        f'"A credits page is outside the block copied to WRAM."'
    )


def write(found: Placement, output_dir: Path) -> Path:
    """Emit ``found``, Expandable strings' placement, as the asm
    ``%MOVED_TEXT`` includes: after bank ``$51``'s tail the bodies of
    :data:`TAIL_HOMES`, at the credits' home the pages that stay, and at the end of
    :data:`CREDITS_POOL` the ones that leave. Into
    ``output_dir``/:data:`GENERATED_DIR`, replacing what an earlier build
    left; that directory is returned for the include path."""
    assert found.expandable
    root = output_dir / GENERATED_DIR
    folder = root / GENERATED_FOLDER
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    written = (
        f"Written by yi_tools/strings_layout.py for a build with "
        f"{EXPANDABLE_STRINGS.name} on"
    )
    bodies = found.scenes.bodies
    sizes = found.scenes.sizes

    tail = [
        f"; {written}: the text of "
        f"{', '.join(home.what for home in TAIL_HOMES)}, "
        f"{bytes_text(found.claim.tail)}.",
        "",
        f"#MOVED_TEXT_{TAIL_FILE}_start:",
    ]
    for home in TAIL_HOMES:
        for body in bodies[home]:
            tail += _rows(body)
        tail += [f"{home.end}:", _same_bank(home), ""]
    tail.append(f"#MOVED_TEXT_{TAIL_FILE}_end:")

    stay = [body for body in bodies[CREDITS] if body.labels[0] not in found.moved]
    leave = [body for body in bodies[CREDITS] if body.labels[0] in found.moved]
    room = found.scenes.rooms[CREDITS.name]
    home = [
        f"; {written}: the credits pages that fit their home, "
        f"{sum(len(body.data) for body in stay):,} of its {room:,} bytes.",
        "",
    ]
    for body in stay:
        home += _rows(body)
    home.append(f"{CREDITS.end}:")

    pool = [
        f"; {written}: the credits pages that leave their home, "
        f"{bytes_text(sum(len(body.data) for body in leave))} "
        f"of {bytes_text(sizes.used(CREDITS))}.",
        "",
    ]
    if leave:
        pool.append(f"#MOVED_TEXT_{CREDITS_POOL}_start:")
        for body in leave:
            pool += _rows(body)
        pool += [
            f"#MOVED_TEXT_{CREDITS_POOL}_end:",
            _inside_block(f"MOVED_TEXT_{CREDITS_POOL}_start"),
        ]

    for name, lines in (
        (TAIL_FILE, tail),
        (CREDITS_HOME_FILE, home),
        (CREDITS_POOL, pool),
    ):
        (folder / f"{name}.asm").write_text(
            "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
        )
    return root


def lay_out(
    src_dir: Path, output_dir: Path, features: Sequence[str]
) -> tuple[Placement, Path | None]:
    """The compile step's part for the homes: :func:`place`, and with
    Expandable strings on :func:`write`, returning the placement and the
    include root, ``None`` without it. The room the placement claims of the
    level data's is the level layout's to check
    (:func:`yi_tools.level_layout.lay_out`)."""
    found = place(read(src_dir), EXPANDABLE_STRINGS.on(features))
    if not found.expandable:
        return found, None
    return found, write(found, output_dir)
