"""What every kind of added file shares as a project holds it: the records
file read, the numbers free, the room for rows, and a record's line
rewritten or taken away. :mod:`shiny_egg.graphics_added` (LZ16 and LZ2
graphics files) and :mod:`shiny_egg.tilemap_added` (tilemaps) are the
operations over them, each its kind's file on disk.

The records file is :data:`~shiny_egg.graphics_catalog.ADDED_RECORDS`,
written by :func:`yi_tools.added_graphics.fragment`; each kind is a
:class:`~yi_tools.added_graphics.AddedKind`, data that says what differs.
Every refusal is a :class:`~shiny_egg.graphics_png.GraphicsError` naming the
file or the number. ``docs/editor/graphics.md#added-files`` has the rules.

Qt-free.
"""

from __future__ import annotations

from dataclasses import replace

from shiny_egg.graphics import needs_expandable
from shiny_egg.graphics_catalog import ADDED_RECORDS, added_records
from shiny_egg.graphics_png import GraphicsError
from shiny_egg.project import Project
from shiny_egg.workspace import Reads
from yi_tools.added_graphics import (
    AddedFile,
    AddedKind,
    description_refusal,
    fragment,
    highest_fitting,
    refusal,
    rows_refusal,
)


def declared(project: Project) -> tuple[AddedFile, ...]:
    """The added files ``project``'s records file declares, the overlay's
    copy first."""
    return added_records(project.read(ADDED_RECORDS).decode("utf-8"))


def declared_in(reads: Reads) -> tuple[AddedFile, ...]:
    """The added files the records file declares as ``reads`` has it (a
    staged one counts)."""
    return added_records(reads.read_file(ADDED_RECORDS).decode("utf-8"))


def free_numbers(project: Project, kind: AddedKind) -> tuple[int, ...]:
    """The numbers a new file of ``kind`` may take, ascending: those no
    record of the kind declares, up to the highest whose rows still fit
    beside the other kinds' (:func:`yi_tools.added_graphics.highest_fitting`)."""
    held = declared(project)
    taken = {one.number for one in held if one.kind is kind}
    highest = highest_fitting(held, kind)
    return tuple(
        number for number in kind.numbers if number not in taken and number <= highest
    )


def addable(project: Project, one: AddedFile) -> tuple[AddedFile, ...]:
    """The files ``project`` declares, once ``one`` is a file it may add.
    Refused with Expandable graphics off, for a number, length or
    description :func:`yi_tools.added_graphics.refusal` refuses, for a
    number taken, and for rows past the room
    (:func:`yi_tools.added_graphics.rows_refusal`)."""
    name = one.name
    needs_expandable(
        project, f"{name} cannot be added: a file the original game does not have"
    )
    if (refused := refusal(one)) is not None:
        raise GraphicsError(refused)
    held = declared(project)
    if any(other.order == one.order for other in held):
        raise GraphicsError(f"{name} is already a file of {project.name}")
    if (refused := rows_refusal((*held, one))) is not None:
        raise GraphicsError(f"{name} cannot be added: {refused}")
    return held


def with_record(held: tuple[AddedFile, ...], one: AddedFile) -> bytes:
    """The records file declaring ``held`` and ``one``."""
    return fragment((*held, one)).encode("utf-8")


def described(
    project: Project, kind: AddedKind, number: int, description: str
) -> AddedFile:
    """Give ``kind``'s added file ``number`` the description
    ``description``, ``""`` for none: its record line rewritten, in one
    save; the record as it now stands. Refused for a description
    :func:`yi_tools.added_graphics.description_refusal` refuses."""
    if (refused := description_refusal(description)) is not None:
        raise GraphicsError(
            f"{kind.file_name(number)} cannot be described so: {refused}"
        )
    held = declared(project)
    (one,) = (one for one in held if (one.kind, one.number) == (kind, number))
    made = replace(one, description=description)
    rest = (made, *(other for other in held if other is not one))
    project.save({ADDED_RECORDS: fragment(rest).encode("utf-8")})
    return made


def without(project: Project, kind: AddedKind, number: int) -> bytes | None:
    """The records file with ``kind``'s file ``number`` taken out; ``None``
    where no line is left, so it leaves the overlay."""
    rest = tuple(
        one for one in declared(project) if (one.kind, one.number) != (kind, number)
    )
    return fragment(rest).encode("utf-8") if rest else None


def said_levels(levels: list[int]) -> str:
    """The levels whose setting names a file, as a refusal says them, and
    where to give them another: ``level $00 loads it; give it another file
    in Level > Level Graphics first``."""
    named = ", ".join(f"${level:02X}" for level in levels)
    many = len(levels) > 1
    return (
        f"level{'s' if many else ''} {named} load{'' if many else 's'} it; "
        f"give {'them' if many else 'it'} another file in Level > Level Graphics first"
    )
