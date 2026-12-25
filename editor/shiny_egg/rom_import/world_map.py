"""The World map kind of the ROM import: the entrance and midway tables and
their index tables, the Yoshi colors, the path Yoshi colors, the map positions,
the walk points, the standing Yoshis' tile words and the level icon palettes, as
:mod:`shiny_egg.world_map` holds them.

**Found as the game finds them**, each table through the operands of the
instructions that read it (:data:`READERS`), less the byte of a record each
reads; they must agree. A 16-bit operand reads its table in the bank its code
sets (:class:`yi_tools.foreign.Site`). A table whose readers' code is not
stock's cannot be located and is skipped, said in the plan; the other tables
proceed.

**A table's content is its bytes**, as many as the stock one has, from where
its readers point: the game reads them through the index tables, which are
imported with them, so a hack that laid its slots out otherwise reads the
same. A value the World map's model cannot hold is skipped (:func:`refused`):
an index word whose record lies past its table, a Yoshi color past the
eight, a path Yoshi color past ``DATA_map_active_yoshi_color_ptr``'s ten, a
standing Yoshi's word that is none of the looks.

**The plan** makes the project's tables the image's, the cartridge's where
a table or a value is skipped: an entry that ends up stock's puts back a
project's edit of it. It names each slot that changes by its parts, a
standing Yoshi Worlds 1-5 share once by its stage, asks
for Additional level IDs, with Expandable levels it is built on, when an
entrance or a midway entrance plays a level that feature adds
(:data:`yi_tools.level_data.ADDED_LEVELS`), and writes
through the model (:func:`world_map.written`), staged by
:func:`~shiny_egg.project_history.edit_files`.

Qt-free.
"""

from __future__ import annotations

from collections.abc import Mapping

from shiny_egg import world_map
from shiny_egg.levels import added_features
from shiny_egg.project_history import edit_files
from shiny_egg.rom_import.kind import PUT_BACK, Item, KindPlan, Reading
from shiny_egg.stages import ENTRANCE_LENGTH, entrance_offset, slot_label
from shiny_egg.wording import plural
from shiny_egg.workspace import Workspace, WorkspaceView
from yi_tools.foreign import CannotLocate, Range, Rom, Site
from yi_tools.level_data import SLOTS_PER_WORLD

#: The bank the midway reader puts in the data bank before its 16-bit reads.
MIDWAY_BANK = Site("CODE_01E652", 0x04, 1)


def _w(label: str, offset: int, bank: Site | None = None) -> Site:
    """A 16-bit read."""
    return Site(label, offset, 2, bank)


#: Each table's readers, by :data:`shiny_egg.world_map.TABLES` field: a
#: site, and the byte of a record its operand names.
READERS: dict[str, tuple[tuple[Site, int], ...]] = {
    "entrance_indexes": (
        (Site("CODE_01AFC0", 0x33), 0),
        (Site("CODE_gm38_load_intro_cutscene", 0x28), 0),
        (Site("CODE_17A871", 0x29), 0),
    ),
    "entrances": (
        (Site("CODE_01AFC0", 0x38), 1),
        (Site("CODE_01AFC0", 0x46), 2),
        (Site("CODE_01AFC0", 0x54), 0),
        (Site("CODE_gm38_load_intro_cutscene", 0x2D), 0),
        (Site("CODE_17A871", 0x2E), 3),
    ),
    "midway_indexes": ((_w("CODE_01E652", 0x17, MIDWAY_BANK), 0),),
    "midways": (
        (_w("CODE_01E652", 0x1B, MIDWAY_BANK), 1),
        (_w("CODE_01E652", 0x24, MIDWAY_BANK), 0),
        (_w("CODE_01E652", 0x2B, MIDWAY_BANK), 3),
    ),
    "yoshi_colors": (
        (Site("CODE_17E729", 0x03), 0),
        (Site("CODE_goal_ring_state_01_activate_goal", 0x75), 1),
    ),
    "path_yoshi_colors": ((_w("CODE_17C6F7", 0x00), 0), (_w("CODE_17C6F7", 0x0D), 1)),
    "dots_x": tuple(
        (_w(label, offset), 0)
        for label, offset in (
            ("CODE_17A780", 0x1B),
            ("CODE_17A825", 0x1F),
            ("CODE_17BF22", 0x1A),
            ("CODE_17C05C", 0x00),
            ("CODE_17C1A0", 0x00),
        )
    ),
    "dots_y": tuple(
        (_w(label, offset), 0)
        for label, offset in (
            ("CODE_17A780", 0x12),
            ("CODE_17A825", 0x14),
            ("CODE_17BF22", 0x11),
            ("CODE_17C05C", 0x1B),
            ("CODE_17C1A0", 0x08),
        )
    ),
    "walk_x": tuple(
        (_w(label, offset), 0)
        for label, offset in (
            ("CODE_17BC18", 0x02),
            ("CODE_17BC66", 0x12),
            ("CODE_17BC66", 0x1C),
            ("CODE_17BCBF", 0x19),
        )
    ),
    "walk_y": tuple(
        (_w(label, offset), 0)
        for label, offset in (
            ("CODE_17BC18", 0x08),
            ("CODE_17BC95", 0x0D),
            ("CODE_17BC95", 0x17),
            ("CODE_17BCBF", 0x1C),
        )
    ),
    "standing_yoshis": ((_w("CODE_17C0B2", 0x00), 0), (_w("CODE_17C1FD", 0x41), 0)),
    "standing_yoshis_world6": ((_w("CODE_17C05C", 0x51), 0),),
    "icon_palettes": (
        (Site("CODE_17B097", 0x1C), 0),
        (Site("CODE_17B0E7", 0x1C), 0),
        (_w("CODE_17B706", 0x0D), 0),
    ),
}

#: Each table as a plan names it.
TITLES = {
    "entrance_indexes": "Entrance indexes",
    "entrances": "Entrances",
    "midway_indexes": "Midway entrance indexes",
    "midways": "Midway entrances",
    "yoshi_colors": "Yoshi colors",
    "path_yoshi_colors": "Path Yoshi colors",
    "dots_x": "Map positions, x",
    "dots_y": "Map positions, y",
    "walk_x": "Walk points, x",
    "walk_y": "Walk points, y",
    "standing_yoshis": "Standing Yoshis, Worlds 1-5",
    "standing_yoshis_world6": "Standing Yoshis, World 6",
    "icon_palettes": "Level icon palettes",
}

#: Each index table, the table its words are offsets into, and that
#: table's record.
_INDEXED = {
    "entrance_indexes": ("entrances", ENTRANCE_LENGTH),
    "midway_indexes": ("midways", world_map.MIDWAY_LENGTH),
}
#: Each table of a byte per slot, and the values the model holds.
_COLORS = {
    "yoshi_colors": world_map.YOSHI_COLOR_COUNT,
    "path_yoshi_colors": world_map.PATH_YOSHI_COLOR_COUNT,
}
#: Each standing Yoshi table, and the world of its slots it names, from 0:
#: World 1's for the table Worlds 1-5 share, which a plan names by stage.
_STANDING = {
    "standing_yoshis": 0,
    "standing_yoshis_world6": world_map.OWN_STANDING_WORLD,
}

#: The values a plan names of those a table cannot hold; the rest it counts.
SAID = 5

#: A table's bytes, or why it cannot be located.
type Content = Mapping[str, bytes | str]

#: What the plan stages: bytes over a table from an offset.
type Writes = tuple[world_map.Write, ...]


def length(rom: Rom, field: str) -> int:
    """The stock table ``field``'s bytes."""
    start, end = world_map.TABLES[field].symbols
    return rom.stock_offset(end) - rom.stock_offset(start)


def _table(rom: Rom, field: str) -> tuple[bytes, int]:
    """Table ``field``'s bytes in ``rom`` and its image offset."""
    at = rom.locate(READERS[field], world_map.TABLES[field].start)
    end = at + length(rom, field)
    if end > rom.size:
        raise CannotLocate(f"{world_map.TABLES[field].start} runs past the image's end")
    return rom.image[at:end], at


def refused(field: str, data: bytes, lengths: Mapping[str, int]) -> dict[int, str]:
    """The entries of table ``field``, its bytes ``data``, that the model
    cannot hold, by offset, and why; ``lengths`` is each table's bytes."""
    found: dict[int, str] = {}
    if field in _INDEXED:
        records, record = _INDEXED[field]
        for slot in range(len(data) // 2):
            at = entrance_offset(data, slot)
            if at is not None and at + record > lengths[records]:
                found[2 * slot] = (
                    f"{slot_label(slot)} names a record at ${at:04X}, past the "
                    f"{TITLES[records].lower()}"
                )
    elif field in _COLORS:
        for slot, value in enumerate(data):
            if value >= _COLORS[field]:
                found[slot] = f"{slot_label(slot)} has ${value:02X}"
    elif field in _STANDING:
        for place in range(len(data) // world_map.WORD):
            at = place * world_map.WORD
            word = int.from_bytes(data[at : at + world_map.WORD], "little")
            if word not in world_map.STANDING_YOSHI_WORDS:
                slot = _STANDING[field] * SLOTS_PER_WORLD + place
                found[at] = f"{_standing_subject(slot)} has ${word:04X}"
    return found


def _standing_subject(slot: int) -> str:
    """``slot``'s standing Yoshi as a plan names it: by its stage for one
    Worlds 1-5 share, else by the slot."""
    if world_map.shares_standing_yoshi(slot):
        return f"Stage {slot % SLOTS_PER_WORLD + 1} in Worlds 1-5"
    return slot_label(slot)


def _width(field: str) -> int:
    """The bytes of one entry of :func:`refused`'s."""
    return 2 if field in _INDEXED or field in _STANDING else 1


class WorldMapKind:
    """The world map's tables."""

    id = "world-map"
    title = "World map"

    def read(self, rom: Rom) -> Reading:
        content: dict[str, bytes | str] = {}
        claims: list[Range] = []
        for field in world_map.TABLES:
            try:
                data, at = _table(rom, field)
            except CannotLocate as error:
                content[field] = str(error)
                continue
            content[field] = data
            claims.append((at, at + len(data)))
            for site, _ in READERS[field]:
                claims += rom.target_spans(site)
        return Reading(content, tuple(claims))

    def plan(self, theirs: Reading, stock: Reading, view: WorkspaceView) -> KindPlan:
        found: Content = theirs.content  # type: ignore[assignment]
        have = world_map.read(view.read_file)
        cartridge = world_map.read(view.project.stock)
        target = _wanted(found, _tables(cartridge))
        skipped: list[Item] = []
        lengths = {field: len(getattr(cartridge, field)) for field in world_map.TABLES}
        for field, data in found.items():
            if isinstance(data, str):
                skipped.append(Item(TITLES[field], f"cannot locate: {data}"))
                continue
            gone = refused(field, data, lengths)
            width = _width(field)
            changed = [
                offset
                for offset in gone
                if data[offset : offset + width]
                != getattr(cartridge, field)[offset : offset + width]
            ]
            if changed:
                reasons = [gone[offset] for offset in sorted(changed)]
                said = "; ".join(reasons[:SAID])
                if len(reasons) > SAID:
                    said += f"; and {len(reasons) - SAID} more"
                skipped.append(
                    Item(
                        TITLES[field],
                        f"{len(changed)} {plural(len(changed), 'value')} the "
                        f"World map cannot hold: {said}",
                    )
                )
        after = world_map.WorldMap(**target)
        writes = tuple(
            (world_map.TABLES[field], start, target[field][start:end])
            for field in world_map.TABLES
            for start, end in _runs(target[field], getattr(have, field))
        )
        lands = []
        shared = set()
        for slot, parts in sorted(world_map.changed(after, have).items()):
            if world_map.shares_standing_yoshi(slot):
                if world_map.Part.STANDING_YOSHI in parts:
                    shared.add(slot % SLOTS_PER_WORLD)
                parts -= {world_map.Part.STANDING_YOSHI}
            if parts:
                lands.append(
                    Item(slot_label(slot), self._detail(after, cartridge, slot, parts))
                )
        # A standing Yoshi Worlds 1-5 share is named once, by World 1's slot.
        lands += [
            Item(
                _standing_subject(place),
                self._detail(
                    after, cartridge, place, frozenset({world_map.Part.STANDING_YOSHI})
                ),
            )
            for place in sorted(shared)
        ]
        if writes and not lands:
            lands.append(Item("World map tables", "laid out otherwise, read the same"))
        # The documents whose own values, the project's, the import overwrites.
        own = {
            world_map.TABLES[field].path
            for field in world_map.TABLES
            if any(
                mine not in (held, final)
                for mine, held, final in zip(
                    getattr(have, field),
                    getattr(cartridge, field),
                    target[field],
                    strict=True,
                )
            )
        }
        replaces = tuple(
            path for path in world_map.DOCUMENTS if path in own and view.holds(path)
        )
        features = (
            added_features(view.project.feature_state)
            if world_map.added_played(after)
            else ()
        )
        return KindPlan(
            lands=tuple(lands),
            skipped=tuple(skipped),
            replaces=replaces,
            features=features,
            payload=writes,
        )

    @staticmethod
    def _detail(
        after: world_map.WorldMap,
        cartridge: world_map.WorldMap,
        slot: int,
        parts: frozenset[world_map.Part],
    ) -> str:
        named = " and ".join(sorted(part.value for part in parts))
        theirs = world_map.held(after, slot)
        stock = world_map.held(cartridge, slot)
        if all(theirs.get(part) == stock.get(part) for part in parts):
            return f"{named}: {PUT_BACK}"
        return f"{named} changed"

    def apply(self, plan: KindPlan, workspace: Workspace) -> None:
        writes: Writes = plan.payload  # type: ignore[assignment]
        if writes:
            edit_files(
                workspace,
                world_map.written(workspace.read_file, writes),
                "Import World Map",
            )

    def compare(
        self, theirs: object, stock: object, built: object, plan: KindPlan
    ) -> tuple[str, ...]:
        lines = []
        wanted = _wanted(theirs, stock)  # type: ignore[arg-type]
        for field, data in wanted.items():
            other = built.get(field)  # type: ignore[attr-defined]
            if isinstance(other, str):
                lines.append(
                    f"{TITLES[field]}: the built cartridge's cannot be located: {other}"
                )
            elif other != data:
                runs = _runs(data, other)
                lines.append(
                    f"{TITLES[field]}: {plural(len(runs), 'run')} of bytes differ, "
                    f"the first at ${runs[0][0]:X}"
                )
        return tuple(lines)


def _tables(found: world_map.WorldMap) -> dict[str, bytes]:
    return {field: getattr(found, field) for field in world_map.TABLES}


def _wanted(theirs: Content, stock: Content) -> dict[str, bytes]:
    """Each table as the import leaves the project: the image's, the stock
    cartridge's where it cannot be located or holds a value the model
    cannot (:func:`refused`)."""
    lengths = {field: len(stock[field]) for field in world_map.TABLES}
    out: dict[str, bytes] = {}
    for field in world_map.TABLES:
        cartridge = stock[field]
        assert isinstance(cartridge, bytes)
        data = theirs[field]
        if isinstance(data, str):
            out[field] = cartridge
            continue
        kept = bytearray(data)
        width = _width(field)
        for offset in refused(field, data, lengths):
            kept[offset : offset + width] = cartridge[offset : offset + width]
        out[field] = bytes(kept)
    return out


def _runs(one: bytes, other: bytes) -> list[tuple[int, int]]:
    """The runs where ``one`` and ``other``, of one length, differ."""
    out: list[tuple[int, int]] = []
    for at in range(len(one)):
        if one[at] == other[at]:
            continue
        if out and out[-1][1] == at:
            out[-1] = (out[-1][0], at + 1)
        else:
            out.append((at, at + 1))
    return out


WORLD_MAP = WorldMapKind()
