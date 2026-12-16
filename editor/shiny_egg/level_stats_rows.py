"""What Level > Statistics says of the level's own counts: each count's
wording, their layout in columns, the rich-text table holding them, and the
header fields above them. ``docs/editor/statistics.md`` is the design.

Qt-free.
"""

from __future__ import annotations

import html
from collections.abc import Mapping, Sequence

from shiny_egg import header
from shiny_egg.level_stats import SPRITE_LIMIT, LevelStats, value_name

COUNTING = "counting..."
#: A count that failed; a finding gives the reason.
UNCOUNTED = "?"
#: The columns the level's own counts are laid in, filled down each first.
COUNT_COLUMNS = 3
#: Between a label and its count, and between two columns, in ems.
COUNT_GAP = 1
COLUMN_GAP = 2.5
#: Each cell's of the level's counts: no label or count wraps.
NOWRAP = "white-space:nowrap;"


def coins_text(stats: LevelStats, failed: str | None) -> str:
    if stats.coins is not None:
        return f"{stats.coins:,}"
    return UNCOUNTED if failed is not None else COUNTING


def stats_rows(stats: LevelStats, failed: str | None = None) -> list[tuple[str, str]]:
    """The level's own counts, in order: what is counted, and its count."""
    measured = stats.measured
    screens = COUNTING if measured is None else f"{measured.used_screens:,}"
    if measured is None and failed is not None:
        screens = UNCOUNTED
    rows = [
        ("Red coins", f"{stats.red_coins:,}"),
        ("Flowers", f"{stats.flowers:,}"),
        ("Stars", f"{stats.stars:,}"),
        ("Coins", coins_text(stats, failed)),
    ]
    if measured is not None and measured.switch_coins:
        rows.append(("Coins a !-switch shows", f"{measured.switch_coins:,}"))
    rows += [
        ("Objects", f"{stats.objects:,}"),
        ("Extended objects", f"{stats.extended:,}"),
        ("Sprites", f"{stats.sprites:,} of {SPRITE_LIMIT}"),
        ("Screen exits", f"{stats.exits:,}"),
        ("Screens used", screens),
        ("Middle rings", f"{stats.middle_rings:,}"),
        ("Keys", f"{stats.keys:,}"),
        ("Locked doors", f"{stats.locked_doors:,}"),
        ("Winged clouds", f"{stats.winged_clouds:,}"),
        ("Egg sources", f"{stats.egg_sources:,}"),
        ("Object data bytes", f"{stats.object_bytes:,}"),
        ("Sprite data bytes", f"{stats.sprite_bytes:,}"),
        ("Total bytes", f"{stats.total_bytes:,}"),
    ]
    return rows


def grid_rows(pairs: Sequence[tuple[str, str]]) -> list[list[str]]:
    """``pairs`` laid out :data:`COUNT_COLUMNS` across, filled down each
    column before the next, a label and its count per column and the short
    columns padded with empty strings."""
    height = -(-len(pairs) // COUNT_COLUMNS)
    rows = [[""] * (2 * COUNT_COLUMNS) for _ in range(height)]
    for at, (label, value) in enumerate(pairs):
        row, column = at % height, 2 * (at // height)
        rows[row][column : column + 2] = label, value
    return rows


def counts_text(rows: Sequence[Sequence[str]], em: int) -> str:
    """``rows`` of :func:`grid_rows` as a borderless rich-text table: each
    label left and its count right and bold, :data:`COUNT_GAP` ems apart, and
    :data:`COLUMN_GAP` ems between columns; ``em`` is the font's em in
    pixels. The table takes its content's width."""
    gap, between = round(COUNT_GAP * em), round(COLUMN_GAP * em)
    lines = []
    for cells in rows:
        line = []
        for at in range(0, len(cells), 2):
            label, value = (html.escape(text) for text in cells[at : at + 2])
            after = between if at + 2 < len(cells) else 0
            line.append(
                f'<td style="{NOWRAP}padding-right:{gap}px">{label}</td>'
                f'<td align="right" style="{NOWRAP}padding-right:{after}px">'
                f"<b>{value}</b></td>"
            )
        lines.append(f"<tr>{''.join(line)}</tr>")
    return f'<table border="0" cellspacing="0" cellpadding="0">{"".join(lines)}</table>'


def header_lines(stats: LevelStats, music: Mapping[int, str]) -> str:
    """``stats``' Item Memory, music and level mode as rich text, a line
    each, its value bold beside its label; ``music`` names each music
    setting."""
    fields = (
        ("Item Memory", value_name(header.ITEM_MEMORY, stats.item_memory)),
        ("Music", music[stats.music]),
        ("Level mode", value_name(header.MODE_FIELD, stats.mode)),
    )
    return "<br>".join(
        f"{html.escape(label)}: <b>{html.escape(value)}</b>" for label, value in fields
    )
