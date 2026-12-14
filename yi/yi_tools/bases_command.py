"""``yi bases``: which normal sprites a custom sprite may take the rows of,
where the code says why not the rest, and what tests and spawns each ID.

It reads the code graph (:mod:`yi_tools.codegraph`), so it builds the symbols
first as ``xref`` does; ``--write`` rewrites :mod:`yi_tools.sprite_bases_table`
and :mod:`yi_tools.sprite_hitbox_table`, the code's answers the build and the
editor read without assembling.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable
from pathlib import Path

from yi_tools.codegraph_commands import command_graph
from yi_tools.custom_sprites import NORMAL_IDS, SLOTS, CustomSpriteError, spelled
from yi_tools.paths import add_tree_arguments, hex_id
from yi_tools.sprite_bases import SAID, draw_methods, reasons
from yi_tools.sprite_hitbox_sites import NONE, OWN, UNDECIDED, Verdict
from yi_tools.sprite_hitbox_sites import scan as hitbox_scan
from yi_tools.sprite_id_sites import OTHER_TEST, Scan, scan

#: The generated modules.
TABLE_MODULE = Path(__file__).with_name("sprite_bases_table.py")
HITBOX_MODULE = Path(__file__).with_name("sprite_hitbox_table.py")
#: How ``yi bases <ID>`` says each hitbox verdict.
HITBOX_SAID = {
    OWN: "its code sets its own hitbox",
    NONE: "its code reads nothing its hitbox decides",
    UNDECIDED: "whether its code reads its hitbox, the scan cannot tell",
}


def table_text(found: Scan) -> str:
    """:mod:`yi_tools.sprite_bases_table` as ``found`` says it."""
    lines = [
        '"""What the code says of each normal sprite\'s ID, by ID: what stands',
        "against it as a custom sprite's base (the kinds of",
        ":data:`yi_tools.sprite_bases.SAID`), where other code tests it and what",
        "spawns it. Written by ``uv run yi bases --write`` from the source; a test",
        "holds it to it.",
        '"""',
        "",
        "CODE: dict[int, frozenset[str]] = {",
    ]
    for id, findings in sorted(found.findings.items()):
        kinds = sorted({finding.kind for finding in findings})
        if kinds:
            listed = ", ".join(f'"{kind}"' for kind in kinds)
            lines.append(f"    0x{id:03X}: frozenset({{{listed}}}),")
    lines.append("}")
    bounds = sorted({bound for bound, _ in found.splits})
    listed = "".join(f"0x{bound:03X}, " for bound in bounds).rstrip(" ")
    lines += [
        "#: The IDs a lone ordering compare splits at: IDs below each are told",
        "#: from the rest there.",
        f"SPLITS: tuple[int, ...] = ({listed})",
        "#: By ID, the routines outside its own whose code tests its ID: another",
        "#: sprite in that ID is told apart there as this one.",
        "TESTED_BY: dict[int, tuple[str, ...]] = {",
    ]
    for id, findings in sorted(found.findings.items()):
        labels = _unique(one.label for one in findings if one.kind == OTHER_TEST)
        if labels:
            lines += _entry(id, [f'"{label}"' for label in labels])
    lines += [
        "}",
        "#: By ID, each site that spawns it or morphs a slot into it: its label",
        "#: and what it does (:attr:`yi_tools.sprite_spawn_sites.Spawn.said`).",
        "SPAWNED_BY: dict[int, tuple[tuple[str, str], ...]] = {",
    ]
    for id, spawns in sorted(found.spawned.items()):
        said = _unique((one.label, one.said) for one in spawns)
        lines += _entry(id, [f'("{label}", "{what}")' for label, what in said])
    lines += [
        "}",
        "#: The sites that spawn an ID the scan cannot read: label and what.",
        "COMPUTED: tuple[tuple[str, str], ...] = (",
    ]
    for label, said in _unique((one.label, one.said) for one in found.computed):
        lines.append(f'    ("{label}", "{said}"),')
    lines += [")", ""]
    return "\n".join(lines)


def hitbox_text(found: dict[int, Verdict]) -> str:
    """:mod:`yi_tools.sprite_hitbox_table` as ``found`` says it."""
    lines = [
        '"""What each normal sprite\'s code does with the hitbox the spawn seeds',
        "from its collision word's shape, by ID",
        "(:mod:`yi_tools.sprite_hitbox_sites`). Written by ``uv run yi bases",
        "--write`` from the source; an ID in none reads the hitbox as seeded.",
        '"""',
        "",
        "#: The sprites whose code writes their own hitbox after the spawn: the",
        "#: box in pixels, ``(width, height)``, where every write is one constant.",
        "OWN: dict[int, tuple[int, int] | None] = {",
    ]
    for id, verdict in sorted(found.items()):
        if verdict.kind == OWN:
            lines.append(f"    0x{id:03X}: {verdict.size},")
    lines += [
        "}",
        "#: The sprites whose code reads nothing the hitbox decides: their own",
        "#: code tests what touches them.",
        *_ids(found, NONE, "NONE: frozenset[int]"),
        "#: The sprites the scan cannot tell between none and reading the hitbox.",
        *_ids(found, UNDECIDED, "UNDECIDED: frozenset[int]"),
        "",
    ]
    return "\n".join(lines)


def _ids(found: dict[int, Verdict], kind: str, head: str) -> list[str]:
    """``head`` and the IDs of ``kind`` as a frozenset, on one line where it
    fits, as ruff formats it."""
    ids = [
        f"0x{id:03X}" for id, verdict in sorted(found.items()) if verdict.kind == kind
    ]
    one = f"{head} = frozenset({{{', '.join(ids)}}})"
    if len(one) <= 88:
        return [one]
    return [
        f"{head} = frozenset(",
        "    {",
        *(f"        {id}," for id in ids),
        "    }",
        ")",
    ]


def _entry(id: int, items: list[str]) -> list[str]:
    """One ID's tuple of ``items``, on one line where it fits, as ruff
    formats it."""
    one = f"    0x{id:03X}: ({', '.join(items)}{',' if len(items) == 1 else ''}),"
    if len(one) <= 88:
        return [one]
    return [f"    0x{id:03X}: (", *(f"        {item}," for item in items), "    ),"]


def _unique[T](items: Iterable[T]) -> list[T]:
    return list(dict.fromkeys(items))


def run_bases(args: argparse.Namespace) -> int:
    if args.id is not None and args.id not in NORMAL_IDS:
        raise CustomSpriteError(
            f"{spelled(args.id)} is not a normal sprite: those are "
            f"{spelled(NORMAL_IDS.start)}-{spelled(NORMAL_IDS.stop - 1)}"
        )
    graph = command_graph(args)
    found = scan(graph, args.src)
    boxes = hitbox_scan(graph, args.src, found)
    if args.write:
        TABLE_MODULE.write_text(table_text(found), encoding="utf-8", newline="\n")
        HITBOX_MODULE.write_text(hitbox_text(boxes), encoding="utf-8", newline="\n")
        print(f"wrote {TABLE_MODULE.name} and {HITBOX_MODULE.name}")
        return 0
    methods = draw_methods(args.src)
    ids = [args.id] if args.id is not None else list(NORMAL_IDS)
    clean = []
    for id in ids:
        said = reasons(id, methods)
        if not said:
            clean.append(id)
            if args.id is not None:
                print(f"{spelled(id)}  a base")
        else:
            print(f"{spelled(id)}  not a base: {'; '.join(said)}")
            for finding in found.findings[id]:
                where = f"{finding.file}:{finding.line}"
                print(f"    {SAID[finding.kind]}: {finding.label}  {where}")
        if args.id is not None:
            _print_spawns(found, id)
            _print_hitbox(boxes, id)
    if args.id is None:
        print(f"\n{len(clean)} bases: {', '.join(spelled(id) for id in clean)}")
        for bound, site in found.splits:
            print(f"split at {spelled(bound)}: {site.label}  {site.file}:{site.line}")
        print(f"slots: {', '.join(spelled(id) for id in SLOTS)}")
        print("spawns of an ID the scan cannot read:")
        for spawn in found.computed:
            print(f"    {spawn.said}: {spawn.label}  {spawn.file}:{spawn.line}")
        for kind in (OWN, NONE, UNDECIDED):
            ids = [spelled(id) for id, one in sorted(boxes.items()) if one.kind == kind]
            print(f"{HITBOX_SAID[kind]} ({len(ids)}): {', '.join(ids)}")
    return 0


def _print_hitbox(boxes: dict[int, Verdict], id: int) -> None:
    """What the code does with ``id``'s hitbox, and where."""
    verdict = boxes.get(id)
    if verdict is None:
        print("    its code reads its hitbox as seeded")
        return
    size = f", {verdict.size[0]}x{verdict.size[1]} px" if verdict.size else ""
    print(f"    {HITBOX_SAID[verdict.kind]}{size}")
    for one in verdict.accesses:
        where = f"{one.label}  {one.file}:{one.line}" if one.file else one.label
        print(
            f"        {one.kind} {one.field}: {where}"
            if one.field
            else f"        {one.kind}: {where}"
        )


def _print_spawns(found: Scan, id: int) -> None:
    """Whether other code tests ``id``, and what spawns it."""
    if not any(one.kind == OTHER_TEST for one in found.findings[id]):
        print("    other code tests its ID: nowhere")
    spawns = found.spawned.get(id, ())
    for spawn in spawns:
        print(f"    {spawn.said}: {spawn.label}  {spawn.file}:{spawn.line}")
    if not spawns:
        print("    spawned by code: nowhere the scan reads")
    print(
        f"    and {len(found.computed)} sites spawn an ID the scan cannot read "
        f"(`uv run yi bases` lists them)"
    )


def add_bases_command(commands) -> None:
    """Register ``bases`` on the ``yi`` parser."""
    bases = commands.add_parser(
        "bases",
        help="which normal sprites a custom sprite may copy, and what tests and "
        "spawns each",
    )
    bases.add_argument(
        "id",
        nargs="?",
        type=hex_id,
        help="one sprite ID, such as $113: also what tests and spawns it",
    )
    bases.add_argument(
        "--write",
        action="store_true",
        help="rewrite yi_tools/sprite_bases_table.py and sprite_hitbox_table.py "
        "from the source",
    )
    add_tree_arguments(
        bases, "assets root, for building the symbols", "where the symbols live"
    )
    bases.set_defaults(run=run_bases)
