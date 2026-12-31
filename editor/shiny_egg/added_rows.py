"""Where a graphics or tilemap file's row is in a built ROM's pointer tables,
an added file's among them, and whether the ROM has it.

Qt-free, and light: the emulator's child reads by it too.
"""

from __future__ import annotations

from collections.abc import Mapping
from itertools import pairwise

from yi_tools.added_graphics import KINDS, ROW_BYTES, AddedKind

#: The kind whose rows follow each kind's own.
_NEXT = dict(pairwise(KINDS))


def row_at(names: Mapping[str, int], kind: AddedKind, number: int) -> int | None:
    """The address of ``kind``'s file ``number``'s row in the ROM whose labels
    are ``names``: the stock table's for a number the cartridge has, else
    among the kind's added rows, which end where the next kind's start.
    ``None`` for an added number past those the ROM was built with, or in a
    ROM built without added files. The last kind's rows end at no label, so
    it is not asked for an added number of that one."""
    if number < kind.first:
        return names[kind.table] + ROW_BYTES * number
    end = names.get(_NEXT[kind].rows_table)
    if end is None:
        return None
    # The LZ16 rows continue the LZ16 table, whose first row is file $00's.
    first = 0 if kind.rows_table == kind.table else kind.first
    at = names[kind.rows_table] + ROW_BYTES * (number - first)
    return at if at < end else None
