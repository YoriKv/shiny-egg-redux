"""The autoscrollers' tracks, as the level canvas edits them.

**The documents are three table files** of ``YI/Tables/Autoscroll/`` that
``Bank03.asm`` includes: each autoscroller's start offset
(:data:`STARTS`), the checkpoint records in their home (:data:`CHECKPOINTS`)
and, with Expandable levels on, the tail of more records in bank ``$03``'s
patch freespace (:data:`TAIL`). :func:`read` makes an :class:`Autoscroll` of
the bytes they emit, of what a live track reaches only; :func:`written`
makes their whole text again, in the one canonical form, from a model.

**A path is a run of records and its end command**; a track starts on any
record of a path (:class:`Start`), so tracks may share one. Runs are packed
into the home first, and with Expandable levels on, those that do not fit
into the tail, whose start offsets are past the home (:data:`TAIL_OFFSET`).

**An edit is a function of a model answering a model**, refusing by name
what the bytes cannot hold (:class:`AutoscrollError`); a structural edit
re-points every start in its path so each track keeps the record it
started on. :func:`edit` stages one as one step of the project's history.

``docs/editor/autoscroll.md`` is the design; ``docs/yi/sprite-state-engine.md``
has the game's side. Qt-free.
"""

from __future__ import annotations

import pathlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from enum import Enum
from typing import TYPE_CHECKING

from shiny_egg.level import CELL_SIDE, HEIGHT, WIDTH
from shiny_egg.parallax import SCREEN_TALL, SCREEN_WIDE
from shiny_egg.preview import AUTOSCROLL_CHECKPOINTS as CHECKPOINTS
from shiny_egg.preview import AUTOSCROLL_STARTS as STARTS
from shiny_egg.preview import AUTOSCROLL_TAIL as TAIL
from shiny_egg.preview import SourceTable
from shiny_egg.project_history import edit_files
from shiny_egg.uses import Target, UseIndex
from yi_tools.asm_data import AsmDataError

if TYPE_CHECKING:
    from shiny_egg.workspace import Workspace

type Read = Callable[[pathlib.Path], bytes]
type Cell = tuple[int, int]

#: The first autoscroller; the live ones run to :data:`LAST`.
FIRST = 0x1CA
LAST = 0x1D4
#: The autoscrollers that leave vertical scrolling to the player.
FREE_VERTICAL = frozenset({0x1CA, 0x1D4})
#: Where ``DATA_autoscroller_tail`` lies, counted from
#: ``DATA_autoscroller_values``: the one constant a start into the tail is
#: written with, which ``Bank03.asm`` asserts.
TAIL_OFFSET = 0x2829

#: A record's bytes, x, y and speed; a path's end command's.
RECORD = 3
END = 1
#: The highest x: ``$FE`` and ``$FF`` after a record are end commands.
MAX_X = 0xFD
MAX_Y = 0xFF
#: A record's speed, a signed byte.
MIN_SPEED = -0x80
MAX_SPEED = 0x7F
#: Where a checkpoint's camera top is below its y's cell, in pixels.
TOP = 0x1C
#: The last checkpoint cell, across and down, whose camera's middle is inside
#: the level's picture: where an added, dragged or nudged checkpoint is held.
PICTURE_CELL: Cell = (
    (WIDTH - 1 - SCREEN_WIDE // 2) // CELL_SIDE,
    (HEIGHT - 1 - SCREEN_TALL // 2 - TOP) // CELL_SIDE,
)
#: How far "a screen further on" is, in cells, across and down.
SCREEN_CELLS = (SCREEN_WIDE // CELL_SIDE, SCREEN_TALL // CELL_SIDE)
#: The ``$FF`` unused bytes are written with, and how many a line.
FILL = 0xFF
FILL_LINE = 16


class AutoscrollError(ValueError):
    """Tables that cannot be read as tracks, or an edit the bytes cannot
    hold."""


class End(Enum):
    """A path's end command."""

    #: End the scroll and give the camera back to the player.
    FREE = 0xFE
    #: End the scroll with the camera locked where it stopped.
    LOCK = 0xFF


#: The bytes that end a run after a record.
COMMANDS = frozenset(end.value for end in End)


@dataclass(frozen=True)
class Checkpoint:
    """A record: the camera's top-left heads for ``x * 16``,
    ``y * 16 + $1C`` at ``speed``, a signed byte."""

    x: int
    y: int
    speed: int

    @property
    def target(self) -> tuple[int, int]:
        """The camera's top-left on arriving, in level pixels."""
        return self.x * CELL_SIDE, self.y * CELL_SIDE + TOP

    @property
    def camera(self) -> tuple[int, int, int, int]:
        """The camera's rectangle on arriving: left, top, width, height,
        in level pixels."""
        return *self.target, SCREEN_WIDE, SCREEN_TALL

    @property
    def middle(self) -> tuple[int, int]:
        """The middle of :attr:`camera`."""
        left, top, width, height = self.camera
        return left + width // 2, top + height // 2

    @property
    def record(self) -> bytes:
        return bytes((self.x, self.y, self.speed & 0xFF))

    def moved(self, dx: int, dy: int) -> Checkpoint:
        """This one ``dx``, ``dy`` cells on."""
        return replace(self, x=self.x + dx, y=self.y + dy)


@dataclass(frozen=True)
class Path:
    """A run of records and the end command after its last."""

    checkpoints: tuple[Checkpoint, ...]
    end: End

    @property
    def size(self) -> int:
        return len(self.checkpoints) * RECORD + END


@dataclass(frozen=True)
class Start:
    """Where a track starts: a record of a path, by their indices."""

    path: int
    checkpoint: int


@dataclass(frozen=True)
class Autoscroll:
    """Every live track: the paths, and each autoscroller's start from
    :data:`FIRST`. ``home`` and ``tail`` are the bytes the records have,
    ``tail`` 0 without Expandable levels."""

    paths: tuple[Path, ...]
    starts: tuple[Start, ...]
    home: int
    tail: int

    @property
    def room(self) -> int:
        return self.home + self.tail

    @property
    def used(self) -> int:
        return sum(path.size for path in self.paths)

    @property
    def free(self) -> int:
        """The bytes left for records."""
        return self.room - self.used

    def start(self, sprite: int) -> Start:
        return self.starts[_track(sprite)]

    def track(self, sprite: int) -> tuple[Checkpoint, ...]:
        """The checkpoints ``sprite``'s track visits, in order."""
        start = self.start(sprite)
        return self.paths[start.path].checkpoints[start.checkpoint :]

    def end(self, sprite: int) -> End:
        return self.paths[self.start(sprite).path].end

    def sharing(self, sprite: int) -> tuple[int, ...]:
        """The other autoscrollers whose tracks visit records ``sprite``'s
        does: every other one starting in its path, since a track runs to
        its path's end."""
        path = self.start(sprite).path
        return tuple(
            other
            for other in sprites()
            if other != sprite and self.start(other).path == path
        )


def sprites() -> range:
    """The live autoscrollers."""
    return range(FIRST, LAST + 1)


def _track(sprite: int) -> int:
    if sprite not in sprites():
        raise ValueError(f"${sprite:03X} is not an autoscroller")
    return sprite - FIRST


# -- reading -----------------------------------------------------------------


def _data(read_file: Read, table: SourceTable) -> bytes:
    try:
        return table.data(read_file)
    except AsmDataError as error:
        raise AutoscrollError(str(error)) from error


def _offsets(read_file: Read) -> tuple[int, ...]:
    """Each live autoscroller's start offset, as the starts file gives it."""
    words = _data(read_file, STARTS)
    return tuple(
        int.from_bytes(words[index * 2 : index * 2 + 2], "little")
        for index in range(len(sprites()))
    )


def read(read_file: Read, expandable: bool) -> Autoscroll:
    """The tracks the files hold as ``read_file`` gives them, the tail's
    with ``expandable``, Expandable levels on. A start past the room, or a
    run off the end of the area it starts in, raises naming the file."""
    home = _data(read_file, CHECKPOINTS)
    tail = _data(read_file, TAIL) if expandable else b""
    areas = ((0, home, CHECKPOINTS), (TAIL_OFFSET, tail, TAIL))
    # Each track's start, and the offset of the end command it reaches.
    walked: list[tuple[int, int]] = []
    #: Each path's first start, by its end's offset.
    firsts: dict[int, int] = {}
    stream = {
        base + at: byte for base, data, _ in areas for at, byte in enumerate(data)
    }
    for sprite, offset in zip(sprites(), _offsets(read_file), strict=True):
        found = [area for area in areas if area[0] <= offset < area[0] + len(area[1])]
        if not found:
            raise AutoscrollError(
                f"{STARTS.path.as_posix()}: ${sprite:03X} starts at "
                f"${offset:04X}, past the {len(home) + len(tail)} bytes the "
                f"checkpoints have"
            )
        ((base, data, table),) = found
        end = offset - base + RECORD
        while end < len(data) and data[end] not in COMMANDS:
            end += RECORD
        if end >= len(data):
            raise AutoscrollError(
                f"{table.path.as_posix()}: ${sprite:03X}'s run from "
                f"${offset:04X} has no end command before the file's end"
            )
        walked.append((offset, base + end))
        firsts[base + end] = min(firsts.get(base + end, offset), offset)
    # A path is the records from its first start to its end command; the
    # paths in the order their first starts are.
    ends = sorted(firsts, key=firsts.__getitem__)
    paths = tuple(
        Path(
            tuple(
                _checkpoint(bytes(stream[at + one] for one in range(RECORD)))
                for at in range(firsts[end], end, RECORD)
            ),
            End(stream[end]),
        )
        for end in ends
    )
    starts = tuple(
        Start(ends.index(end), (offset - firsts[end]) // RECORD)
        for offset, end in walked
    )
    return Autoscroll(paths, starts, len(home), len(tail))


def inputs(read_file: Read, expandable: bool) -> tuple[bytes, ...]:
    """The bytes of every file :func:`read` consults, as ``read_file``
    gives them, the tail's with ``expandable``."""
    tables = (STARTS, CHECKPOINTS, TAIL) if expandable else (STARTS, CHECKPOINTS)
    return tuple(read_file(path) for table in tables for path in table.files)


def in_tail(read_file: Read) -> tuple[int, ...]:
    """The autoscrollers whose start in the files ``read_file`` gives is
    past the home: in the tail, which only Expandable levels has."""
    home = len(_data(read_file, CHECKPOINTS))
    return tuple(
        sprite
        for sprite, offset in zip(sprites(), _offsets(read_file), strict=True)
        if offset >= home
    )


def _checkpoint(record: bytes) -> Checkpoint:
    x, y, speed = record
    return Checkpoint(x, y, speed - 0x100 if speed & 0x80 else speed)


# -- writing -----------------------------------------------------------------


def layout(model: Autoscroll) -> tuple[int, ...]:
    """Each path's offset from ``DATA_autoscroller_values``: in order, into
    the home where it still fits, else into the tail. A path that fits
    neither is refused with the bytes each has left."""
    home = tail = 0
    placed = []
    for path in model.paths:
        if home + path.size <= model.home:
            placed.append(home)
            home += path.size
        elif tail + path.size <= model.tail:
            placed.append(TAIL_OFFSET + tail)
            tail += path.size
        else:
            raise AutoscrollError(
                f"A path of {path.size} bytes fits neither the "
                f"{model.home - home} bytes left in the home nor the "
                f"{model.tail - tail} left in the tail"
            )
    return tuple(placed)


def written(model: Autoscroll) -> dict[pathlib.Path, str]:
    """The whole text of each file, the tail's only with Expandable levels
    on (``model.tail``)."""
    placed = layout(model)
    offsets = [placed[start.path] + start.checkpoint * RECORD for start in model.starts]
    starting: dict[tuple[int, int], list[int]] = {}
    for sprite, start in zip(sprites(), model.starts, strict=True):
        starting.setdefault((start.path, start.checkpoint), []).append(sprite)
    home, tail = [], []
    home_left, tail_left = model.home, model.tail
    for index, (path, at) in enumerate(zip(model.paths, placed, strict=True)):
        if at < TAIL_OFFSET:
            lines = home
            home_left -= path.size
        else:
            lines = tail
            tail_left -= path.size
        for number, checkpoint in enumerate(path.checkpoints):
            for sprite in starting.get((index, number), ()):
                lines.append(f"; ${sprite:03X}")
            lines.append("\tdb " + ",".join(f"${b:02X}" for b in checkpoint.record))
        lines.append(f"\tdb ${path.end.value:02X}\t\t{END_COMMENTS[path.end]}")
    texts = {
        STARTS.path: _starts_text(offsets),
        CHECKPOINTS.path: _records_text(CHECKPOINTS_HEADER, home, home_left),
    }
    if model.tail:
        texts[TAIL.path] = _records_text(TAIL_HEADER, tail, tail_left)
    return texts


END_COMMENTS = {
    End.FREE: "; end: free the camera",
    End.LOCK: "; end: keep the camera locked",
}

STARTS_HEADER = """\
; Each autoscroller's start, a word per sprite from $1CA: the byte offset of its
; first checkpoint from DATA_autoscroller_values, which CODE_init_autoscroller
; reads with the data bank on bank $03. An offset past that table's bytes reads
; on into the bank: with Expandable levels on, into DATA_autoscroller_tail.
; Included by Banks/Bank03.asm.

DATA_autoscroller_indices:
"""

CHECKPOINTS_HEADER = """\
; The autoscrollers' checkpoints: runs of records x, y, speed, each run closed
; by an end command. The camera's top-left heads for x*16, y*16+$1C at the
; speed, a signed byte; on arriving, CODE_main_autoscroller reads the byte after
; the record: $FE ends the scroll and frees the camera, $FF ends it and keeps
; the camera locked, anything else is the next record's x. A track starts on any
; record (Starts.asm), so tracks may share a run; a comment names each where it
; starts. Unused bytes are $FF at the end; the bank's code follows.
; Included by Banks/Bank03.asm.

DATA_autoscroller_values:
"""

TAIL_HEADER = """\
; With Expandable levels on, more autoscroll checkpoints, written as
; Checkpoints.asm is: the runs DATA_autoscroller_values has no room for. A start
; reaches them by its offset from that table, which Banks/Bank03.asm asserts.
; Unused bytes are $FF at the end; the bank's patch freespace follows.
; Included by Banks/Bank03.asm.

DATA_autoscroller_tail:
"""

#: The starts table's last line: a word for ``$1D5``, which is no
#: autoscroller.
_UNREAD_START = (
    "\tdw $0000\t; $1D5, unread: its Init is CODE_init_horizontal_scroll_stop"
)


def _starts_text(offsets: Iterable[int]) -> str:
    lines = [
        f"\tdw ${offset:04X}\t; ${sprite:03X}"
        for sprite, offset in zip(sprites(), offsets, strict=True)
    ]
    return STARTS_HEADER + "\n".join((*lines, _UNREAD_START)) + "\n"


def _records_text(header: str, lines: list[str], unused: int) -> str:
    fill = [
        "\tdb " + ",".join([f"${FILL:02X}"] * min(FILL_LINE, unused - at))
        for at in range(0, unused, FILL_LINE)
    ]
    return header + "".join(f"{line}\n" for line in (*lines, *fill))


# -- edits -------------------------------------------------------------------


def _limited(name: str, value: int, low: int, high: int) -> None:
    if not low <= value <= high:
        raise AutoscrollError(f"{name} {value} is outside {low} to {high}")


def _at(model: Autoscroll, sprite: int, number: int) -> tuple[int, int]:
    """The path and record of ``sprite``'s checkpoint ``number``, from 0."""
    start = model.start(sprite)
    count = len(model.track(sprite))
    if not 0 <= number < count:
        raise AutoscrollError(
            f"${sprite:03X}'s track has {count} checkpoints, not {number + 1}"
        )
    return start.path, start.checkpoint + number


def _with_path(model: Autoscroll, index: int, path: Path) -> Autoscroll:
    paths = list(model.paths)
    paths[index] = path
    return replace(model, paths=tuple(paths))


def _replaced(model: Autoscroll, sprite: int, number: int, **changes) -> Autoscroll:
    index, record = _at(model, sprite, number)
    path = model.paths[index]
    checkpoints = list(path.checkpoints)
    checkpoints[record] = replace(checkpoints[record], **changes)
    return _with_path(model, index, replace(path, checkpoints=tuple(checkpoints)))


def move(model: Autoscroll, sprite: int, number: int, x: int, y: int) -> Autoscroll:
    """``sprite``'s checkpoint ``number`` at cell ``x``, ``y``."""
    _limited("X", x, 0, MAX_X)
    _limited("Y", y, 0, MAX_Y)
    return _replaced(model, sprite, number, x=x, y=y)


def move_track(model: Autoscroll, sprite: int, dx: int, dy: int) -> Autoscroll:
    """Every checkpoint of ``sprite``'s track ``dx``, ``dy`` cells on; a
    record of its path before its start stays."""
    track = tuple(checkpoint.moved(dx, dy) for checkpoint in model.track(sprite))
    for checkpoint in track:
        _limited("X", checkpoint.x, 0, MAX_X)
        _limited("Y", checkpoint.y, 0, MAX_Y)
    start = model.start(sprite)
    path = model.paths[start.path]
    before = path.checkpoints[: start.checkpoint]
    return _with_path(model, start.path, replace(path, checkpoints=(*before, *track)))


def set_speed(model: Autoscroll, sprite: int, number: int, speed: int) -> Autoscroll:
    """The speed ``sprite``'s track heads for checkpoint ``number`` at."""
    _limited("Speed", speed, MIN_SPEED, MAX_SPEED)
    return _replaced(model, sprite, number, speed=speed)


def set_end(model: Autoscroll, sprite: int, end: End) -> Autoscroll:
    """``sprite``'s path's end command: every track in it ends so."""
    index = model.start(sprite).path
    return _with_path(model, index, replace(model.paths[index], end=end))


def _fits(model: Autoscroll, more: int) -> None:
    if more > model.free:
        raise AutoscrollError(
            f"That needs {more} bytes and the checkpoints have {model.free} free"
        )


def insert(model: Autoscroll, sprite: int, number: int) -> Autoscroll:
    """A checkpoint after ``sprite``'s checkpoint ``number``: midway to the
    next, or a screen further on past the last, at the speed the track
    already heads there at; held to cells from 0 to :data:`PICTURE_CELL`."""
    _fits(model, RECORD)
    index, record = _at(model, sprite, number)
    path = model.paths[index]
    here = path.checkpoints[record]
    if record + 1 < len(path.checkpoints):
        after = path.checkpoints[record + 1]
        x, y = (here.x + after.x) // 2, (here.y + after.y) // 2
        speed = after.speed
    else:
        (x, y), speed = _further(path, record), here.speed
    added = Checkpoint(*_held(x, y), speed)
    checkpoints = (
        *path.checkpoints[: record + 1],
        added,
        *path.checkpoints[record + 1 :],
    )
    moved = _with_path(model, index, replace(path, checkpoints=checkpoints))
    return _repointed(moved, index, lambda at: at + 1 if at > record else at)


def _further(path: Path, record: int) -> Cell:
    """A screen past ``path``'s last checkpoint, ``record``, the way the
    track last went: across, unless it went further down than across."""
    here = path.checkpoints[record]
    dx = dy = 0
    if record:
        before = path.checkpoints[record - 1]
        dx, dy = here.x - before.x, here.y - before.y
    if abs(dy) > abs(dx):
        return here.x, here.y + (SCREEN_CELLS[1] if dy > 0 else -SCREEN_CELLS[1])
    return here.x + (-SCREEN_CELLS[0] if dx < 0 else SCREEN_CELLS[0]), here.y


def remove(model: Autoscroll, sprite: int, number: int) -> Autoscroll:
    """Take out ``sprite``'s checkpoint ``number``. A track that starts on
    it then starts on the one after; a track left with none is refused."""
    index, record = _at(model, sprite, number)
    path = model.paths[index]
    if record == len(path.checkpoints) - 1:
        stranded = [
            other for other in sprites() if model.start(other) == Start(index, record)
        ]
        if stranded:
            names = ", ".join(f"${one:03X}" for one in stranded)
            raise AutoscrollError(
                f"{names} would have no checkpoint left: a track keeps one"
            )
    checkpoints = path.checkpoints[:record] + path.checkpoints[record + 1 :]
    moved = _with_path(model, index, replace(path, checkpoints=checkpoints))
    return _repointed(moved, index, lambda at: at - 1 if at > record else at)


def own_copy(model: Autoscroll, sprite: int) -> Autoscroll:
    """``sprite``'s track on a path of its own: a copy of the records it
    visits and its end. Refused for a track that shares none."""
    if not model.sharing(sprite):
        raise AutoscrollError(f"${sprite:03X}'s track shares no checkpoint")
    track = model.track(sprite)
    starts = list(model.starts)
    starts[_track(sprite)] = Start(len(model.paths), 0)
    copied = _settled(
        replace(
            model,
            paths=(*model.paths, Path(track, model.end(sprite))),
            starts=tuple(starts),
        )
    )
    # Settled first: the records only this track reached are room again.
    _fits(model, copied.used - model.used)
    return copied


def _repointed(
    model: Autoscroll, index: int, moved: Callable[[int], int]
) -> Autoscroll:
    """``model`` with every start in path ``index`` at ``moved`` of its
    record."""
    starts = tuple(
        Start(index, moved(start.checkpoint)) if start.path == index else start
        for start in model.starts
    )
    return _settled(replace(model, starts=starts))


def _settled(model: Autoscroll) -> Autoscroll:
    """``model`` with only what a track reaches: each path from its first
    start, a path no track starts in gone."""
    firsts: dict[int, int] = {}
    for start in model.starts:
        firsts[start.path] = min(
            firsts.get(start.path, start.checkpoint), start.checkpoint
        )
    kept = [index for index in range(len(model.paths)) if index in firsts]
    renumbered = {old: new for new, old in enumerate(kept)}
    paths = tuple(
        replace(
            model.paths[index],
            checkpoints=model.paths[index].checkpoints[firsts[index] :],
        )
        for index in kept
    )
    starts = tuple(
        Start(renumbered[start.path], start.checkpoint - firsts[start.path])
        for start in model.starts
    )
    return replace(model, paths=paths, starts=starts)


def edit(workspace: Workspace, model: Autoscroll, label: str) -> None:
    """Stage ``model``'s files in ``workspace`` as one step called
    ``label``: those that read otherwise, and none when none does."""
    changes = {
        path: text
        for path, text in written(model).items()
        if workspace.read_file(path) != text.encode("utf-8")
    }
    edit_files(workspace, changes, label)


# -- the canvas ----------------------------------------------------------------


def _held(x: int, y: int) -> Cell:
    return min(max(x, 0), PICTURE_CELL[0]), min(max(y, 0), PICTURE_CELL[1])


def pointed(x: int, y: int) -> Cell:
    """The checkpoint cell whose camera's middle is nearest level pixel
    ``x``, ``y``, held to cells from 0 to :data:`PICTURE_CELL`."""
    cell_x = round((x - SCREEN_WIDE // 2) / CELL_SIDE)
    cell_y = round((y - SCREEN_TALL // 2 - TOP) / CELL_SIDE)
    return _held(cell_x, cell_y)


def track_held(track: tuple[Checkpoint, ...], dx: int, dy: int) -> Cell:
    """How far a move of the whole of ``track`` by ``dx``, ``dy`` cells
    goes, keeping its shape: each axis stopped where a checkpoint would
    leave the level's picture (:data:`PICTURE_CELL`). An axis already past
    the picture is held where it is, so an arrow brings it back and takes it
    no further."""
    steps = []
    for wanted, cells, last in (
        (dx, [checkpoint.x for checkpoint in track], PICTURE_CELL[0]),
        (dy, [checkpoint.y for checkpoint in track], PICTURE_CELL[1]),
    ):
        steps.append(min(max(wanted, -min(cells)), max(0, last - max(cells))))
    return steps[0], steps[1]


def nudged(checkpoint: Checkpoint, dx: int, dy: int) -> Cell:
    """``checkpoint``'s cell ``dx``, ``dy`` cells on, as an arrow moves it:
    as far as :func:`track_held` lets it alone go."""
    dx, dy = track_held((checkpoint,), dx, dy)
    return checkpoint.x + dx, checkpoint.y + dy


def placing(index: UseIndex, sprite: int) -> tuple[int, ...]:
    """The levels that place ``sprite``, as ``index`` finds them."""
    return tuple(sorted({use.level for use in index.uses(Target.of_sprite(sprite))}))
