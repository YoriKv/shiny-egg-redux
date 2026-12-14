"""Which normal sprites a custom sprite may take the rows of, and why not
the rest.

A base is a sprite that is the same sprite in another ID: no code tells its ID
apart or reads it, it draws by the single-record method or the cel walker
(``DATA_sprite_render_control_table`` bits 0-1 at 0 or 1), and it draws
without dynamic tiles (``docs/yi/custom-sprites.md``). What the code says is
:mod:`yi_tools.sprite_bases_table`, which ``uv run yi bases --write``
derives from the source (:func:`yi_tools.sprite_id_sites.scan`) and a test
holds to it; the draw method is read from the tree being built, which a
project's sprite properties edit. :func:`checked` is the build's verdict on
its custom sprites' bases.

Standard library only.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path

from yi_tools import asm_lex
from yi_tools.custom_sprites import (
    NORMAL_IDS,
    RENDER_TABLE,
    SLOTS,
    STUB,
    TABLES,
    CustomSprite,
    CustomSpriteError,
    file_name,
    spelled,
    table_rows,
)
from yi_tools.sprite_bases_table import CODE, SPLITS

#: What each kind of :data:`~yi_tools.sprite_bases_table.CODE` says.
SAID = {
    "own-test": "its own code tests its ID",
    "other-test": "other code tests its ID",
    "own-read": "its own code reads its ID",
    "dyntiles": "it draws with dynamic tiles",
}
#: The draw methods a base may have: the single record and the cel walker.
DRAW_METHODS = (0, 1)


#: The table whose rows hold the draw method, and the file it is in.
(RENDER,) = (one for one in TABLES if one.label == RENDER_TABLE)


def draw_methods(src_dir: Path) -> list[int]:
    """Each normal sprite's draw method in the tree ``src_dir``."""
    return draw_methods_in((src_dir / RENDER.file).read_text(encoding="utf-8"))


def draw_methods_in(text: str) -> list[int]:
    """Each normal sprite's draw method in ``text``, :data:`RENDER`'s file:
    for a reader with the file and no tree, the editor's."""
    table = RENDER
    found = []
    for id, row in enumerate(table_rows(text, table, table.file)):
        number = asm_lex.number(row)
        if number is None:
            raise CustomSpriteError(
                f"{table.file}: row {spelled(id)} of {RENDER_TABLE}, {row}, is "
                f"not a number"
            )
        found.append(number & 3)
    return found


def reasons(
    base: int, methods: Sequence[int], slot: int | None = None
) -> tuple[str, ...]:
    """Why ``base`` is not a base, each a phrase; none for one that is.
    ``methods`` is :func:`draw_methods`' answer for the tree. With ``slot``,
    also where code tells IDs below a number from the rest and the two are
    on either side."""
    if base not in NORMAL_IDS:
        return (f"{spelled(base)} is not a normal sprite",)
    found: list[str] = []
    if base in SLOTS and SLOTS[base].kind == STUB:
        found.append("it is a stub, no sprite")
    found += [SAID[kind] for kind in sorted(CODE.get(base, ()))]
    method = methods[base]
    if method not in DRAW_METHODS:
        found.append(f"it draws by method {method}")
    if slot is not None:
        low, high = sorted((slot, base))
        for bound in SPLITS:
            if low < bound <= high:
                found.append(
                    f"code tells IDs below {spelled(bound)} from the rest, and "
                    f"{spelled(slot)} is on the other side"
                )
    return tuple(found)


def bases(src_dir: Path, slot: int | None = None) -> tuple[int, ...]:
    """The normal sprites :func:`reasons` finds nothing against."""
    methods = draw_methods(src_dir)
    return tuple(id for id in NORMAL_IDS if not reasons(id, methods, slot))


def checked(sprites: Iterable[CustomSprite], src_dir: Path) -> tuple[CustomSprite, ...]:
    """``sprites``, by ID, refused by name for a base that is another custom
    sprite, the stock sprite there replaced or never there, and a base
    :func:`reasons` finds against in the tree ``src_dir``. A sprite whose
    base is its own ID moves to no other ID, so nothing is found against
    it."""
    held = sorted(sprites, key=lambda sprite: sprite.id)
    ids = {sprite.id for sprite in held}
    clones = [sprite for sprite in held if sprite.clones is not None]
    methods = draw_methods(src_dir) if clones else []
    for sprite in clones:
        if sprite.base in ids:
            raise CustomSpriteError(
                f"{sprite.filename}: its base {spelled(sprite.base)} is a custom "
                f"sprite, {file_name(sprite.base)}: a base is a stock sprite, "
                f"and this project's {spelled(sprite.base)} is not"
            )
        against = reasons(sprite.base, methods, sprite.id)
        if against:
            raise CustomSpriteError(
                f"{sprite.filename}: {spelled(sprite.base)} is not a base: "
                f"{'; '.join(against)}"
            )
    return tuple(held)
