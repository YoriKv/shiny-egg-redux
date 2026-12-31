"""Custom sprites: a normal-sprite ID given another sprite's rows, its own
stock rows, or none.

The game dispatches a normal sprite through thirteen tables indexed by its ID
(:data:`TABLES`), so an ID whose rows are another sprite's is that sprite
(``docs/yi/custom-sprites.md``). A custom sprite is a file,
``<id>.json``, the ID as three uppercase hex digits: its name, description,
``base`` (the stock sprite whose rows it takes, its own ID to keep its own
stock rows, or none) and ``graphics`` (the graphics file its
``DATA_sprite_gfx_file_table`` row names in place of the base's). :func:`read`
and :func:`write` keep the keys they do not know. **A sprite patch** for its
ID (:data:`yi_tools.patches.SPRITE`) gives its pointer rows the patch's entry
points; a sprite with no base, or its own, has only those rows and its
graphics row, the rest staying as the tables have them. A sprite patch for a
stock sprite's ID that no custom sprite holds is built as if one that is its
own base held it (:func:`stand_in`, :func:`with_stand_ins`). A special
sprite's patch is built with a stand-in too, which writes no row: the stock
special tables stay as they are, and the build sends their three dispatches
through a bridge to tables of its own (:func:`special_block`).

**Derived at every build, from the tree being built.** :func:`write_rows`
writes ``CustomSprites/Rows.asm`` into a build's output directory, ahead of
the source's own in ``YI/Features/Defaults/``, which has none: per table, the
custom IDs' rows, each the base's row as that table's source spells it
(:func:`table_rows`). So the tables stay the one place a row is written, and
a project whose overlay edits a table copies its edited row. Each table is
followed by ``%CUSTOM_SPRITE_ROWS(<table>)``, which writes the rows over the
table's from where it ends, in the table's own pass. The fragment also
defines :data:`INIT_SWITCH` per ID, which sends the code that spawns the ID
and calls its stock Init by name to the ID's Init row; with Custom sprites
on, every such site goes there (:func:`identify`). A build given none, with
the feature off, is the stock cartridge.

**The IDs** are every normal sprite's (:data:`NORMAL_IDS`): a free one of
:data:`SLOTS`, the three stubs and the unused stock sprites no code but
their own tests (``docs/yi/unused-data.md``), or any other, which replaces
the stock sprite there (:func:`slot`). **A base** is a sprite
:func:`yi_tools.sprite_bases.reasons` finds nothing against, which
:func:`yi_tools.sprite_bases.checked` holds a build's sprites to.

Standard library only.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from yi_tools import asm_lex, layer1_changer, sprite_graphics_changer
from yi_tools.changer_tables import patched_ids, spelled
from yi_tools.features import CUSTOM_SPRITES
from yi_tools.level_data import (
    FIRST_SPECIAL_SPRITE,
    SPRITE_RECORD_LENGTH,
    SPRITE_TERMINATOR,
    decode_sprite_record,
    level_file,
    level_label,
)
from yi_tools.patches import (
    KIND_ENTRIES,
    NEW_SPECIAL_SPRITE_IDS,
    SPECIAL_ENTRIES,
    SPECIAL_SPRITE_IDS,
    SPRITE,
    Patch,
    PatchError,
    entry_label,
)
from yi_tools.paths import GAME_FOLDER, write_overlay
from yi_tools.sites import (
    JSL,
    LDA_LONG_X,
    CannotLocate,
    Holding,
    Hook,
    Identified,
    Site,
    Step,
    agreed,
    hook_ranges,
    hooked,
    listed,
)

if TYPE_CHECKING:
    from yi_tools.foreign import Rom

#: A normal sprite's IDs: the tables' rows.
NORMAL_IDS = range(FIRST_SPECIAL_SPRITE)
#: The suffix of a custom sprite's file.
SUFFIX = ".json"
#: Under a build's output directory: the include root of the derived rows.
ROWS_DIR = ".custom-sprites"
#: The derived fragment, as ``Features_YI.asm`` includes it.
FRAGMENT = PurePosixPath("CustomSprites/Rows.asm")
#: The fragment's define per ID it writes pointer rows of, the ID's three
#: hex digits after it: ``%CUSTOM_SPRITE_INIT`` sends the ID's stock-Init
#: call sites to its Init row (``Features/CustomSpriteInit.asm``).
INIT_SWITCH = "CustomSprite_"


class CustomSpriteError(ValueError):
    """A custom sprite that cannot be read or built, said in one sentence
    that names its file."""


@dataclass(frozen=True)
class Table:
    """One of the thirteen tables a normal sprite's ID indexes."""

    label: str
    #: The bytes of a row.
    width: int
    #: The file its rows are in, from the source root.
    file: str


_BANK03 = f"{GAME_FOLDER}/Banks/Bank03.asm"
_BANK4D = f"{GAME_FOLDER}/SuperFX/Banks/Bank4D.asm"
_PROPERTIES = f"{GAME_FOLDER}/Tables/Sprites"

#: The thirteen tables, in source order: the four pointer tables, the seven
#: property tables, then bank ``$4D``'s two.
TABLES = (
    Table("DATA_sprite_inits", 3, _BANK03),
    Table("DATA_sprite_mains", 3, _BANK03),
    Table("DATA_head_bops", 3, _BANK03),
    Table("DATA_sprite_ridings", 3, _BANK03),
    Table("DATA_sprite_collision_flags_table", 2, f"{_PROPERTIES}/CollisionFlags.asm"),
    Table("DATA_sprite_terrain_flags_table", 2, f"{_PROPERTIES}/TerrainFlags.asm"),
    Table("DATA_sprite_render_control_table", 2, f"{_PROPERTIES}/RenderControl.asm"),
    Table("DATA_sprite_priority_attr_table", 2, f"{_PROPERTIES}/PriorityAttr.asm"),
    Table("DATA_sprite_gravity_table", 2, f"{_PROPERTIES}/Gravity.asm"),
    Table("DATA_sprite_gfx_file_table", 2, f"{_PROPERTIES}/GfxFile.asm"),
    Table("DATA_sprite_spit_graphic_table", 2, f"{_PROPERTIES}/SpitGraphic.asm"),
    Table("DATA_enemy_object_data_ptrs", 2, _BANK4D),
    Table("DATA_enemy_special_chr_addrs", 2, _BANK4D),
)
#: The four pointer tables, the sprite's Init, Main, head-bop and riding
#: routines.
POINTER_TABLES = tuple(table.label for table in TABLES[:4])
#: Each pointer table's entry point in a sprite patch.
POINTER_ENTRIES = dict(zip(POINTER_TABLES, KIND_ENTRIES[SPRITE], strict=True))
#: The pointer rows of a sprite with no base and no patch's entry point:
#: stub ``$04D``'s, which return at once.
INERT = dict(
    zip(
        POINTER_TABLES,
        (
            "YI_NorSpr04D_UnusedSpriteIndex_Init",
            "YI_NorSpr04D_UnusedSpriteIndex_Main",
            "YI_NorSpr04D_UnusedSpriteIndex_StompRt",
            "YI_NorSpr04D_UnusedSpriteIndex_RideYoshiRt",
        ),
        strict=True,
    )
)
#: The stock special sprites' Init and Main tables, 16-bit rows in bank
#: ``$03`` read as ``table-2,x`` with X ``(ID - $1B9) * 2``; never rewritten.
SPECIAL_TABLES = (
    Table("DATA_special_sprite_inits", 2, _BANK03),
    Table("DATA_special_sprite_mains", 2, _BANK03),
)
SPECIAL_POINTER_ENTRIES = dict(
    zip((table.label for table in SPECIAL_TABLES), SPECIAL_ENTRIES, strict=True)
)
#: The three ``JSR.w (table-2,x)`` a build with special sprite patches
#: rewrites as a ``JSR.w`` to the bridge of the entry point they dispatch.
SPECIAL_DISPATCHES = {
    "CODE_special_init_dispatch": "init",
    "CODE_special_main_dispatch": "main",
    "CODE_autoscroll_main_dispatch": "main",
}
#: The bytes of each rewritten dispatch.
DISPATCH_BYTES = 3
#: The bank the bridges are in: the one whose ``JSR`` reaches them.
BRIDGE_BANK = 0x03
#: The writer the special block is reported under
#: (:func:`yi_tools.patch_conflicts.find_conflicts`): no patch ID has a
#: space.
SPECIAL_WRITER = "special sprites"
#: The table whose row names the graphics file.
GRAPHICS_TABLE = "DATA_sprite_gfx_file_table"
#: The table whose row's bits 0-1 are the draw method.
RENDER_TABLE = "DATA_sprite_render_control_table"
#: The graphics file numbers a row may name: its low byte, the only one read.
GRAPHICS = range(0x100)


@dataclass(frozen=True)
class Slot:
    """An ID a custom sprite may take, and what it is."""

    id: int
    #: ``stub``, an ID with no sprite; ``unused``, a stock sprite nothing
    #: places or spawns and only its own routines test; ``stock``, a stock
    #: sprite the custom sprite replaces.
    kind: str


STUB = "stub"
UNUSED = "unused"
STOCK = "stock"
#: The free IDs, as ``docs/yi/unused-data.md`` records them: the three
#: stubs, and the unused IDs no code tests but the sprite's own routines,
#: which a custom sprite there does not run.
SLOTS: dict[int, Slot] = {
    slot.id: slot
    for slot in (
        *(Slot(id, STUB) for id in (0x04D, 0x05D, 0x086)),
        *(
            Slot(id, UNUSED)
            for id in (
                0x078,
                0x0BC,
                0x0C4,
                0x0C9,
                0x0E3,
                0x0F1,
                0x14A,
                0x14C,
                0x14E,
                0x150,
                0x162,
                0x17B,
                0x17C,
            )
        ),
    )
}

#: The keys a file has, in the order they are written. ``graphics`` is
#: written only when set.
KEYS = ("name", "description", "base", "graphics")
_HEX = re.compile(r"^\$([0-9A-Fa-f]{1,3})$")
_STEM = re.compile(r"^[0-9A-F]{3}$")


@dataclass(frozen=True)
class CustomSprite:
    id: int
    name: str
    #: The stock sprite whose rows it takes; ``None`` for none, its code a
    #: sprite patch's (:data:`yi_tools.patches.SPRITE`).
    base: int | None = None
    description: str = ""
    #: The graphics file its row names; ``None`` for the base's own.
    graphics: int | None = None
    #: The file's keys this module does not read, kept as they were.
    extra: Mapping[str, object] = field(default_factory=dict)
    #: For a special sprite's :func:`stand_in`, the entry points its sprite
    #: patches give it, in :data:`~yi_tools.patches.SPECIAL_ENTRIES` order:
    #: each a row of the build's special tables. No file has it.
    entries: tuple[str, ...] = ()

    @property
    def special(self) -> bool:
        """Whether it is a special sprite's stand-in."""
        return self.id in SPECIAL_SPRITE_IDS

    @property
    def filename(self) -> str:
        return file_name(self.id)

    @property
    def replaces(self) -> bool:
        """Whether its ID is a stock sprite's, which it replaces: no free
        slot."""
        return slot(self.id).kind == STOCK

    @property
    def keeps_own(self) -> bool:
        """Whether its base is its own ID: it keeps that ID's stock rows, and
        a sprite patch overrides the entry points it declares."""
        return self.base == self.id

    @property
    def clones(self) -> int | None:
        """The other stock sprite whose rows it takes; ``None`` for none or
        its own."""
        return None if self.keeps_own else self.base


def slot(id: int) -> Slot:
    """What normal sprite ID ``id`` is to a custom sprite: a free
    :data:`SLOTS` entry, or a stock sprite it replaces."""
    return SLOTS.get(id) or Slot(id, STOCK)


def file_name(id: int) -> str:
    """The file of the custom sprite in ID ``id``: ``04D.json``."""
    return f"{id:03X}{SUFFIX}"


def sprite_id(path: Path) -> int:
    """The ID a file's name says, refused by name when it is not three
    uppercase hex digits or not a normal sprite's."""
    if path.suffix != SUFFIX or not _STEM.fullmatch(path.stem):
        raise CustomSpriteError(
            f"{path.name} is not named as a custom sprite: three uppercase hex "
            f"digits and {SUFFIX}, such as 04D{SUFFIX}"
        )
    found = int(path.stem, 16)
    if found not in NORMAL_IDS:
        raise CustomSpriteError(
            f"{path.name}: {spelled(found)} is not a normal sprite's ID: those "
            f"are {spelled(NORMAL_IDS.start)}-{spelled(NORMAL_IDS.stop - 1)}"
        )
    return found


def _hex(path: Path, key: str, written: object, limit: range) -> int:
    found = _HEX.fullmatch(written) if isinstance(written, str) else None
    value = int(found[1], 16) if found else None
    if value is None or value not in limit:
        raise CustomSpriteError(
            f"{path.name}: {key} {json.dumps(written)} is not ${limit.start:X}-"
            f"${limit.stop - 1:X} written as a $ and hex digits"
        )
    return value


def parse(path: Path, text: str) -> CustomSprite:
    """The custom sprite ``text`` holds, ``path`` its file: refused by name
    for a file that is not a JSON object, a name that is not one line of
    text, a description that is not text, a base that is not a normal
    sprite's ID, a stub's own ID, which has no rows to keep, and graphics
    past a file number. A base absent or ``null`` is none."""
    id = sprite_id(path)
    try:
        held = json.loads(text)
    except json.JSONDecodeError as error:
        raise CustomSpriteError(f"{path.name} is not JSON: {error}") from None
    if not isinstance(held, dict):
        raise CustomSpriteError(f"{path.name} does not hold a JSON object")
    name = held.get("name")
    if not isinstance(name, str) or not name.strip() or "\n" in name:
        raise CustomSpriteError(f"{path.name}: name is not a line of text")
    description = held.get("description", "")
    if not isinstance(description, str):
        raise CustomSpriteError(f"{path.name}: description is not text")
    base = held.get("base")
    if base is not None:
        base = _hex(path, "base", base, NORMAL_IDS)
    if base == id and slot(id).kind == STUB:
        raise CustomSpriteError(
            f"{path.name}: {spelled(id)} is a stub, with no stock rows to keep "
            f"as its own base: give it no base"
        )
    graphics = held.get("graphics")
    if graphics is not None:
        graphics = _hex(path, "graphics", graphics, GRAPHICS)
    return CustomSprite(
        id,
        name,
        base,
        description,
        graphics,
        {key: value for key, value in held.items() if key not in KEYS},
    )


def read(path: Path) -> CustomSprite:
    """The custom sprite in file ``path`` (:func:`parse`)."""
    return parse(path, path.read_text(encoding="utf-8"))


def text(sprite: CustomSprite) -> str:
    """``sprite`` as its file holds it: its keys, then the ones kept."""
    held: dict[str, object] = {
        "name": sprite.name,
        "description": sprite.description,
        "base": None if sprite.base is None else spelled(sprite.base),
    }
    if sprite.graphics is not None:
        held["graphics"] = f"${sprite.graphics:02X}"
    held.update(sprite.extra)
    return json.dumps(held, indent=2, ensure_ascii=False) + "\n"


def write(folder: Path, sprite: CustomSprite) -> Path:
    """Write ``sprite`` to its file in ``folder``; that file."""
    path = folder / sprite.filename
    path.write_text(text(sprite), encoding="utf-8", newline="\n")
    return path


def read_folder(folder: Path) -> tuple[CustomSprite, ...]:
    """The custom sprites of ``folder``, by ID: each ``.json`` in it. A
    missing folder holds none."""
    if not folder.is_dir():
        return ()
    return tuple(
        sorted(
            (read(path) for path in folder.iterdir() if path.suffix == SUFFIX),
            key=lambda sprite: sprite.id,
        )
    )


# ---------------------------------------------------------------------------
# The rows


def table_rows(text: str, table: Table, name: str) -> list[str]:
    """Every row of ``table`` in ``text`` (the file that holds it, ``name``
    in an error), each as written: a number, a define or a label, to its
    ``%CUSTOM_SPRITE_ROWS`` or the end of the file. A line in their run that
    is neither data of the table's width, a comment nor a label raises
    naming it, as does a normal sprite's row that is a relative or local
    label, which means another place where copied, and a table shorter than
    :data:`NORMAL_IDS`."""
    lines = text.split("\n")
    found = asm_lex.label_lines(text, table.label)
    if len(found) != 1:
        raise CustomSpriteError(f"{name} has {len(found)} labels {table.label}")
    start = text.count("\n", 0, found[0])
    mnemonic = {2: "dw", 3: "dl"}[table.width]
    rows: list[str] = []
    for number, line in enumerate(lines[start + 1 :], start + 2):
        code = asm_lex.code(line).strip()
        if code.startswith("%CUSTOM_SPRITE_ROWS("):
            break
        if not code or asm_lex.label(code) is not None:
            continue
        directive = asm_lex.directive(code)
        if directive is None or directive.mnemonic != mnemonic:
            raise CustomSpriteError(
                f"{name} line {number}: {line.strip()!r} is not a {mnemonic} row "
                f"of {table.label}"
            )
        for operand in directive.operands():
            written = operand.written
            if len(rows) < len(NORMAL_IDS) and written.startswith((".", "+", "-")):
                raise CustomSpriteError(
                    f"{name} line {number}: row {written} of {table.label} is "
                    f"a relative or local label, which a copy cannot name"
                )
            rows.append(written)
    if len(rows) < len(NORMAL_IDS):
        raise CustomSpriteError(
            f"{name} has {len(rows)} rows of {table.label}, not {len(NORMAL_IDS)}"
        )
    return rows


def special_table_rows(text: str, table: Table, name: str) -> list[str]:
    """The rows of stock special table ``table`` in ``text`` (the file that
    holds it, ``name`` in an error), each as written: the run of ``dw``
    lines after its label, which must hold one row per stock special sprite
    (:data:`~yi_tools.patches.SPECIAL_SPRITE_IDS` before
    :data:`~yi_tools.patches.NEW_SPECIAL_SPRITE_IDS`)."""
    found = asm_lex.label_lines(text, table.label)
    if len(found) != 1:
        raise CustomSpriteError(f"{name} has {len(found)} labels {table.label}")
    rows: list[str] = []
    for line in text[found[0] :].split("\n")[1:]:
        code = asm_lex.code(line).strip()
        if not code:
            continue
        directive = asm_lex.directive(code)
        if directive is None or directive.mnemonic != "dw":
            break
        rows += [operand.written for operand in directive.operands()]
    stock = NEW_SPECIAL_SPRITE_IDS.start - SPECIAL_SPRITE_IDS.start
    if len(rows) != stock:
        raise CustomSpriteError(
            f"{name} has {len(rows)} rows of {table.label}, not {stock}"
        )
    return rows


def read_tables(src_dir: Path) -> dict[str, list[str]]:
    """Each table's rows in the tree ``src_dir``, by label."""
    texts: dict[str, str] = {}
    found = {}
    for table in TABLES:
        if table.file not in texts:
            texts[table.file] = (src_dir / table.file).read_text(encoding="utf-8")
        found[table.label] = table_rows(texts[table.file], table, table.file)
    return found


def stand_in(id: int, entries: Iterable[str] = ()) -> CustomSprite:
    """The custom sprite a sprite patch for stock sprite ``id`` is built as
    where no custom sprite holds the ID: its own base, so the entry points
    the patch declares replace its routines and nothing else changes. It has
    no file. A special sprite's has the entry points its patches give it,
    ``entries``; one of :data:`~yi_tools.patches.NEW_SPECIAL_SPRITE_IDS` is
    no stock sprite and has no base."""
    new = id in NEW_SPECIAL_SPRITE_IDS
    return CustomSprite(
        id,
        f"command sprite {spelled(id)}" if new else f"stock {spelled(id)}",
        None if new else id,
        entries=tuple(entry for entry in SPECIAL_ENTRIES if entry in set(entries)),
    )


def with_stand_ins(
    sprites: Sequence[CustomSprite], patches: Iterable
) -> tuple[CustomSprite, ...]:
    """The sprites a build writes rows for, by ID: ``sprites``, and a
    :func:`stand_in` for each ID a sprite patch among ``patches`` (each with
    a ``header`` and its ``entries``) names that none of them holds, a
    special sprite's with every entry point they give it.
    :func:`patch_entries` has refused a stub's."""
    held = {sprite.id: sprite for sprite in sprites}
    special: dict[int, set[str]] = {}
    for patch in patches:
        if patch.header.kind != SPRITE:
            continue
        (target,) = patch.header.targets
        if target in SPECIAL_SPRITE_IDS:
            special.setdefault(target, set()).update(patch.entries)
        elif target not in held:
            held[target] = stand_in(target)
    for id, entries in special.items():
        held[id] = stand_in(id, entries)
    return tuple(held[id] for id in sorted(held))


def check_command_sprites(
    assets_dir: Path,
    levels: Iterable[int],
    patches: Iterable[Patch],
    changers: Iterable[int] | None,
) -> None:
    """Refuse by name a level of ``levels`` whose sprite file in
    ``assets_dir`` places a new command sprite
    (:data:`~yi_tools.patches.NEW_SPECIAL_SPRITE_IDS`) no sprite patch of
    ``patches`` targets: with no code its dispatch reads past the stock
    tables and the level's load never ends (``docs/yi/custom-sprites.md``).
    ``changers`` are the IDs a build with Custom sprites on makes Sprite
    Graphics Changers (:func:`yi_tools.sprite_graphics_changer.changers`);
    ``None`` is a build without."""
    coded = patched_ids(patches) | set(changers or ())
    found = []
    for level in levels:
        data = (assets_dir / level_file(level_label(level, "spr"))).read_bytes()
        placed = set()
        for at in range(0, len(data) - 2, SPRITE_RECORD_LENGTH):
            if data[at : at + 2] == SPRITE_TERMINATOR:
                break
            id, _, _ = decode_sprite_record(data[at : at + SPRITE_RECORD_LENGTH])
            if id in NEW_SPECIAL_SPRITE_IDS and id not in coded:
                placed.add(id)
        if placed:
            ids = ", ".join(spelled(id) for id in sorted(placed))
            noun = "command sprite" if len(placed) == 1 else "command sprites"
            found.append(f"level ${level:02X} places {noun} {ids}")
    if found:
        raise PatchError(
            f"{', '.join(found)}, which no enabled sprite patch gives code"
            + ("" if changers is None else " and is no Sprite Graphics Changer")
        )


def patch_entries(
    sprites: Sequence[CustomSprite], patches: Sequence[Patch]
) -> dict[tuple[int, str], Patch]:
    """Which sprite patch each custom sprite's entry point is, by ``(ID,
    entry)``, a stock sprite's ID no sprite of ``sprites`` holds standing
    for its :func:`stand_in`: refused by name for a sprite patch for a stub
    no sprite of ``sprites`` holds, which has no stock routines to keep, and
    for two declaring one entry point of one ID."""
    ids = {sprite.id for sprite in sprites}
    found: dict[tuple[int, str], Patch] = {}
    for patch in patches:
        if patch.header.kind != SPRITE:
            continue
        (target,) = patch.header.targets
        if target not in ids and slot(target).kind == STUB:
            raise CustomSpriteError(
                f"patch {patch.path.name} says @sprite {spelled(target)}, a stub "
                f"with no sprite, and no custom sprite of this build is there: "
                f"a stub's code is a custom sprite's"
            )
        for entry in patch.entries:
            if (target, entry) in found:
                raise CustomSpriteError(
                    f"patches {found[target, entry].path.name} and "
                    f"{patch.path.name} both declare {entry}: for "
                    f"{spelled(target)}"
                )
            found[target, entry] = patch
    return found


def tables_written(sprite: CustomSprite) -> tuple[Table, ...]:
    """The tables ``sprite`` writes a row of, in :data:`TABLES` order: the
    pointer tables always, every table for a clone of another sprite, and
    the graphics table when it names a file; none for a special sprite's
    stand-in, whose rows are the build's own tables' (:func:`special_block`)."""
    if sprite.special:
        return ()
    return tuple(
        table
        for table in TABLES
        if sprite.clones is not None
        or table.label in POINTER_TABLES
        or (table.label == GRAPHICS_TABLE and sprite.graphics is not None)
    )


def rows(
    sprite: CustomSprite,
    tables: Mapping[str, Sequence[str]],
    entries: Mapping[tuple[int, str], Patch],
) -> dict[str, str]:
    """``sprite``'s rows, by table label (:func:`tables_written`). A pointer
    row is the label of the sprite patch in ``entries`` that declares its
    entry point, else the base's row (its own stock row for a sprite that
    keeps its own), else stub ``$04D``'s (:data:`INERT`). The graphics row
    is the file ``sprite`` names, where it names one; every other row is the
    base's. The base's rows are the tables' as the source spells them, never
    another custom sprite's (:func:`yi_tools.sprite_bases.checked`)."""
    found: dict[str, str] = {}
    for table in tables_written(sprite):
        label = table.label
        entry = POINTER_ENTRIES.get(label)
        patch = None if entry is None else entries.get((sprite.id, entry))
        if patch is not None:
            found[label] = entry_label(patch.id, entry)
        elif label == GRAPHICS_TABLE and sprite.graphics is not None:
            found[label] = f"${sprite.graphics:04X}"
        elif sprite.base is not None:
            found[label] = tables[label][sprite.base]
        else:
            found[label] = INERT[label]
    return found


def fragment(
    sprites: Sequence[CustomSprite],
    src_dir: Path,
    patches: Sequence[Patch],
    feature_on: bool,
) -> str:
    """The derived ``CustomSprites/Rows.asm`` for ``sprites``, the stand-ins
    among them (:func:`with_stand_ins`), the rows read from ``src_dir`` and
    the sprite patches among ``patches``: an :data:`INIT_SWITCH` define per
    normal sprite, then the tables' macros. ``feature_on`` is a build with
    Custom sprites on, which carries both kinds of changer."""
    tables = read_tables(src_dir)
    entries = patch_entries(sprites, patches)
    made = {sprite.id: rows(sprite, tables, entries) for sprite in sprites}
    lines = ["; Written by yi_tools/custom_sprites.py from this build's sprites.", ""]
    lines += [
        f"!{INIT_SWITCH}{spelled(sprite.id)[1:]} = 1"
        for sprite in sprites
        if not sprite.special
    ]
    for table in TABLES:
        mnemonic = {2: "dw", 3: "dl"}[table.width]
        lines += ["", f"macro CustomSpriteRows_{table.label}()"]
        for sprite in sprites:
            if table.label not in made[sprite.id]:
                continue
            source = (
                "no base"
                if sprite.base is None
                else "its own"
                if sprite.keeps_own
                else f"from {spelled(sprite.base)}"
            )
            lines.append(
                f"\t%CUSTOM_SPRITE_ROW({table.label}, {table.width}, "
                f"{len(tables[table.label])}, {spelled(sprite.id)}, {mnemonic}, "
                f"{made[sprite.id][table.label]})\t; {sprite.name}, {source}"
            )
        lines.append("endmacro")
    lines += ["", *special_block(sprites, entries, feature_on)]
    return "\n".join([*lines, ""])


#: The labels of the special block's parts.
SPECIAL_LABELS = {
    "init": "CustomSprites_SpecialInits",
    "main": "CustomSprites_SpecialMains",
}
_CALLS = {
    "init": "CustomSprites_SpecialInitCall",
    "main": "CustomSprites_SpecialMainCall",
}
_BRIDGES = {
    "init": "CustomSprites_SpecialInitBridge",
    "main": "CustomSprites_SpecialMainBridge",
}
_NONE = "CustomSprites_SpecialNone"
#: The entry points a build with Custom sprites on gives each new ID no
#: sprite patch targets (``Features/SpriteGraphicsChanger.asm``).
CHANGER_ENTRIES = {
    "init": "CODE_SpriteGraphicsChanger_Init",
    "main": "CODE_SpriteGraphicsChanger_Main",
}
#: The entry points it gives each Graphic/Palette Changer no sprite patch
#: targets (``Features/Layer1Changer.asm``).
LAYER1_ENTRIES = {
    "init": "CODE_Layer1Changer_Init",
    "main": "CODE_Layer1Changer_Main",
}
#: The special block's two runs, each from its label to its end's.
SPECIAL_RUNS = (
    ("CustomSprites_SpecialTables", "CustomSprites_SpecialTablesEnd"),
    ("CustomSprites_SpecialBridges", "CustomSprites_SpecialBridgesEnd"),
)


def special_rows(
    sprites: Sequence[CustomSprite],
    entries: Mapping[tuple[int, str], Patch],
    feature_on: bool,
) -> dict[str, list[str]]:
    """The build's special tables' rows, by entry point, one for each of
    :data:`~yi_tools.patches.SPECIAL_SPRITE_IDS`: the label of the patch
    that gives the ID that entry point, else ``$0000`` for a stock sprite,
    which the bridge sends to its stock row, else the lone ``RTL`` for a new
    ID. With ``feature_on`` one no patch gives anything has
    :data:`CHANGER_ENTRIES` if it is a new ID, and :data:`LAYER1_ENTRIES` if it
    is a Graphic/Palette Changer."""
    given = {sprite.id: sprite.entries for sprite in sprites if sprite.special}

    def row(id: int, entry: str) -> str:
        if entry in given.get(id, ()):
            return f"{entry_label(entries[id, entry].id, entry)}&$FFFF"
        new = id in NEW_SPECIAL_SPRITE_IDS
        if feature_on and id not in given:
            if new:
                return f"{CHANGER_ENTRIES[entry]}&$FFFF"
            if id in layer1_changer.IDS:
                return f"{LAYER1_ENTRIES[entry]}&$FFFF"
        return _NONE if new else "$0000"

    return {
        entry: [row(id, entry) for id in SPECIAL_SPRITE_IDS]
        for entry in SPECIAL_ENTRIES
    }


def special_block(
    sprites: Sequence[CustomSprite],
    entries: Mapping[tuple[int, str], Patch],
    feature_on: bool,
) -> list[str]:
    """``CustomSpriteSpecial``, which ``YI_InsertFeatureCode`` runs, empty
    unless ``sprites`` hold a special sprite's stand-in or ``feature_on`` says
    the build has Custom sprites on. Else, in the default
    patch freespace, a table of 16-bit rows per entry point
    (:func:`special_rows`), a dispatcher per entry point, ``JMP.w
    (table-2,x)``, and the lone ``RTL``; in bank ``$03``'s, a bridge per
    entry point that reads the ID's row and, where it is zero, jumps through
    the stock table with A as the stock dispatch left it, else calls the
    dispatcher far; and the three dispatches rewritten as ``JSR.w`` to the
    bridges. A patch's entry point, or a changer's, must be in the
    tables' bank: an assert names it otherwise."""
    lines = ["macro CustomSpriteSpecial()"]
    if not feature_on and not any(sprite.special for sprite in sprites):
        return [*lines, "endmacro"]
    rows = special_rows(sprites, entries, feature_on)
    lines += ["\t%patchcode()", f"{SPECIAL_RUNS[0][0]}:"]
    for entry in SPECIAL_ENTRIES:
        lines.append(f"{SPECIAL_LABELS[entry]}:")
        for at in range(0, len(rows[entry]), 8):
            lines.append(f"\tdw {','.join(rows[entry][at : at + 8])}")
    for entry in SPECIAL_ENTRIES:
        lines += [f"{_CALLS[entry]}:", f"\tJMP.w ({SPECIAL_LABELS[entry]}-$02,x)"]
    lines += [f"{_NONE}:", "\tRTL", f"{SPECIAL_RUNS[0][1]}:"]
    placed = [
        (entry_label(patch.id, entry), entry)
        for (id, entry), patch in sorted(entries.items())
        if id in SPECIAL_SPRITE_IDS
    ]
    if feature_on:
        for entries_given in (CHANGER_ENTRIES, LAYER1_ENTRIES):
            placed += [(label, entry) for entry, label in entries_given.items()]
    for label, entry in placed:
        lines.append(
            f"\tassert {label}>>16 == {SPECIAL_LABELS[entry]}>>16, "
            f'"{label} is not in the bank of the special sprite tables."'
        )
    lines += [
        "\t%endpatchcode()",
        f"\t%patchcode_in(${BRIDGE_BANK:02X})",
        f"{SPECIAL_RUNS[1][0]}:",
    ]
    for entry, table in zip(SPECIAL_ENTRIES, SPECIAL_TABLES, strict=True):
        bridge = _BRIDGES[entry]
        lines += [
            f"{bridge}:",
            f"\tLDA.l {SPECIAL_LABELS[entry]}-$02,x",
            f"\tBNE {bridge}_Patched",
            "\tTXA",
            f"\tJMP.w ({table.label}-$02,x)",
            f"{bridge}_Patched:",
            "\tTXA",
            f"\tJSL.l {_CALLS[entry]}",
            "\tRTS",
        ]
    lines += [f"{SPECIAL_RUNS[1][1]}:", "\t%endpatchcode()", "\tpushpc"]
    for site, entry in SPECIAL_DISPATCHES.items():
        lines += [f"\torg {site}", f"\tJSR.w {_BRIDGES[entry]}"]
    return [*lines, "\tpullpc", "endmacro"]


def write_rows(
    output_dir: Path,
    sprites: Sequence[CustomSprite],
    src_dir: Path,
    patches: Sequence[Patch],
    feature_on: bool,
) -> Path | None:
    """Write the fragment for ``sprites``, the stand-ins among them
    (:func:`with_stand_ins`), into ``output_dir``/:data:`ROWS_DIR` and return
    that root for the include path; with none and no ``feature_on``, clear it
    and return ``None``, so the source's own, with no rows, is read."""
    text = (
        fragment(sprites, src_dir, patches, feature_on)
        if sprites or feature_on
        else None
    )
    return write_overlay(output_dir, ROWS_DIR, FRAGMENT, text)


# ---------------------------------------------------------------------------
# What a build wrote


def writer(id: int) -> str:
    """The name a custom sprite writes its rows under, beside patch IDs in a
    conflict (:func:`yi_tools.patch_conflicts.find_conflicts`): no patch ID
    has a space."""
    return f"sprite {spelled(id)}"


def written(
    sprites: Iterable[CustomSprite], resolve, feature_on: bool
) -> dict[str, list[int]]:
    """The bus addresses of the rows each of ``sprites`` writes, by
    :func:`writer`, and, where a special sprite's stand-in is among them
    or the build has Custom sprites on (``feature_on``), the special
    block's (:func:`special_block`) under
    :data:`SPECIAL_WRITER`; ``resolve`` gives a label's address (a
    :class:`~yi_tools.symbols.SymbolTable`'s ``resolve``)."""
    found: dict[str, list[int]] = {}
    special = feature_on
    for sprite in sprites:
        if sprite.special:
            special = True
            continue
        at = found.setdefault(writer(sprite.id), [])
        for table in tables_written(sprite):
            start = resolve(table.label) + sprite.id * table.width
            at += range(start, start + table.width)
    if special:
        at = found.setdefault(SPECIAL_WRITER, [])
        for start, end in SPECIAL_RUNS:
            at += range(resolve(start), resolve(end))
        for site in SPECIAL_DISPATCHES:
            at += range(resolve(site), resolve(site) + DISPATCH_BYTES)
    return found


# ---------------------------------------------------------------------------
# Identifying the feature in an image

#: The stock Init call sites (``%CUSTOM_SPRITE_INIT``,
#: ``docs/yi/custom-sprites.md#the-stock-init-call-sites``), each a ``JSL``
#: the feature points at the wrapper in place of the stock Init: the bat,
#: Flutter, Nipper spore and Baron von Zeppelin generators and the Zeus Guy,
#: then the tongued spore's, which calls the wrapper's ``_THEN_MAIN`` form.
INIT_SITES = (
    Hook(Site("CODE_03DA88", 0x57), 4),
    Hook(Site("CODE_03DB30", 0x49), 4),
    Hook(Site("CODE_03DDE2", 0x60), 4),
    Hook(Site("CODE_03DE9C", 0x67), 4),
    Hook(Site("CODE_03DF4B", 0x9C), 4),
    Hook(Site("CODE_03E01F", 0x85), 4),
    Hook(Site("CODE_07D446", 0x3D), 4),
)
THEN_MAIN_SITE = Hook(Site("main_nipper_spore", 0x18), 4)
#: ``Features/CustomSpriteInit.asm``: its bytes, and where
#: ``CustomSprites_InitRowThenMain`` is in it, whose first instruction is a
#: ``JSL CustomSprites_InitRow``.
WRAPPER_BYTES = 58
THEN_MAIN_STEP = Step("CustomSprites_InitRowThenMain", 0, JSL)
THEN_MAIN_OFFSET = 0x30
#: The special sprite tables' and bridges' bytes (:func:`special_block`), and a
#: bridge's, whose first instruction reads its table.
SPECIAL_BYTES = 2 * len(SPECIAL_SPRITE_IDS) * 2 + 2 * 3 + 1
BRIDGE_BYTES = 16
JSR = 0x20
#: The two kinds of changer the feature carries, each with its hook, its table
#: and its reader of an image.
CHANGERS = (sprite_graphics_changer, layer1_changer)
CHANGER_HOOKS = tuple(kind.HOOK for kind in CHANGERS)


def identify(rom: Rom) -> Identified:
    """Whether ``rom`` holds the feature: every one of :data:`INIT_SITES`
    a ``JSL`` to one wrapper, and :data:`THEN_MAIN_SITE` a ``JSL`` to its
    ``_THEN_MAIN`` form, which calls the wrapper. Some sites and not others
    is part of it, as a build with a stock sprite's patch and the feature off
    has. With them the hook, code and table of the Sprite Graphics Changers and
    of the Graphic/Palette Changers, and the special sprites' dispatches a
    ``JSR`` to the bridge, with its tables, which sprite patches for command
    sprites share. All of it is its own; the two tables are its places."""
    every = (*INIT_SITES, THEN_MAIN_SITE, *CHANGER_HOOKS)
    found = hooked(rom, every, CUSTOM_SPRITES.name)
    if found is not None:
        return found
    sites = hook_ranges(rom, every)
    places: dict[str, int] = {}
    try:
        wrapper = agreed(
            listed((rom.hook(hook.site, JSL), str(hook.site)) for hook in INIT_SITES),
            "CustomSprites_InitRow",
        )
        then_main = rom.hook(THEN_MAIN_SITE.site, JSL)
        if (
            then_main - wrapper != THEN_MAIN_OFFSET
            or rom.step_operand(then_main, THEN_MAIN_STEP) != wrapper
        ):
            raise CannotLocate(
                f"{THEN_MAIN_SITE.site} calls ${then_main:06X}, which is not "
                f"the _THEN_MAIN form of the wrapper at ${wrapper:06X}"
            )
        start = rom.offset(wrapper)
        ranges = [*sites, (start, start + WRAPPER_BYTES)]
        for kind in CHANGERS:
            places[kind.TABLE], block = kind.located(rom)
            ranges.append(block)
        ranges += special_ranges(rom)
    except CannotLocate as error:
        return Identified(Holding.PARTLY, str(error), sites, sites)
    return Identified(Holding.HELD, "", sites, tuple(ranges), places)


def special_ranges(rom: Rom) -> list[tuple[int, int]]:
    """The ranges of the special sprites' dispatches, of the two bridges they
    call and of the tables those read; :class:`CannotLocate` naming a dispatch
    that is not a ``JSR`` to one."""
    ranges = []
    bridges = {}
    for label, entry in SPECIAL_DISPATCHES.items():
        at = rom.address(label)
        code = rom.read(at, DISPATCH_BYTES)
        if code[0] != JSR:
            raise CannotLocate(
                f"{label} does not call the bridge {SPECIAL_RUNS[1][0]} starts: its "
                f"opcode is ${code[0]:02X}"
            )
        bridges[entry] = BRIDGE_BANK << 16 | int.from_bytes(code[1:], "little")
        ranges.append((rom.offset(at), rom.offset(at) + DISPATCH_BYTES))
    for bridge in bridges.values():
        start = rom.offset(bridge)
        ranges.append((start, start + BRIDGE_BYTES))
    tables = rom.step_operand(bridges["init"], Step("the Init bridge", 0, LDA_LONG_X))
    start = rom.offset(tables + 2)  # read as the table less 2
    return [*ranges, (start, start + SPECIAL_BYTES)]
