"""An autoscroll track on the level canvas: its checkpoints' keys, where a
press finds one, how the track is drawn, and the names of its edits' steps.

The track is drawn with the World Map window's walk marks
(:mod:`shiny_egg.ui.walk_marks`): a box on each checkpoint's camera middle,
a solid line through them in order, a dashed line from the sprite to the
first, the selected checkpoint in the ants with its camera's rectangle
outlined, each box numbered. A checkpoint added,
dragged or nudged is held with its camera's middle inside the level's
picture (:data:`PICTURE_CELL`).
:class:`~shiny_egg.ui.level_editing.LevelEditor` selects, drags and
nudges; ``docs/editor/autoscroll.md`` is the design.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil

from shiny_egg import autoscroll
from shiny_egg.autoscroll import Autoscroll, Checkpoint
from shiny_egg.level import HEIGHT, WIDTH
from shiny_egg.marks import boxed
from shiny_egg.ui.canvas import NOTE, Label, Mark
from shiny_egg.ui.walk_marks import (
    WALK_COLOR,
    hop_mark,
    line_marks,
    point_marks,
    walk_line,
)

#: A checkpoint's box: this many picture pixels each side of its camera's
#: middle, a cell across.
CHECKPOINT_SIDE = 8
#: How near a press finds a checkpoint, in logical pixels, where the level
#: is shrunk past its box.
REACH = 6
#: The last checkpoint cell whose camera's middle is inside the level's
#: picture: where an added, dragged or nudged checkpoint is held.
PICTURE_CELL = autoscroll.last_cell(WIDTH, HEIGHT)

type Point = tuple[int, int]


@dataclass(frozen=True)
class CheckpointKey:
    """A checkpoint of an autoscroller's track, ``number`` counted from its
    start, 0 first."""

    sprite: int
    number: int

    @property
    def name(self) -> str:
        """As a step and the status bar name it: counted from 1."""
        return checkpoint_name(self.sprite, self.number)


@dataclass(frozen=True)
class PlayFrom:
    """Where Play Autoscroll starts ``sprite``'s run: at rest on its
    checkpoint ``number``, or, with none, from the camera middled on the
    sprite's ``cell``."""

    sprite: int
    number: int | None = None
    cell: Point | None = None


def is_autoscroller(sprite_id: int) -> bool:
    return sprite_id in autoscroll.sprites()


def checkpoint_name(sprite: int, number: int) -> str:
    return f"${sprite:03X}'s Checkpoint {number + 1}"


def checkpoints_under(
    track: tuple[Checkpoint, ...], pixel: Point, scale: float
) -> list[int]:
    """The checkpoints of ``track`` whose box is under ``pixel``, or within
    :data:`REACH` logical pixels of it at ``scale`` logical pixels a picture
    pixel: the last drawn, on top, first."""
    reach = max(CHECKPOINT_SIDE, ceil(REACH / scale))
    found = []
    for number in reversed(range(len(track))):
        x, y = track[number].middle
        if max(abs(x - pixel[0]), abs(y - pixel[1])) <= reach:
            found.append(number)
    return found


def track_marks(
    track: tuple[Checkpoint, ...], sprite: Point | None, selected: int | None
) -> list[Mark]:
    """``track`` drawn: the line through its checkpoints, a dashed line from
    ``sprite``, the middle of the record it was reached from, to the first,
    and each checkpoint's box, ``selected``'s in the ants with its camera's
    rectangle outlined, over the others."""
    points = [checkpoint.middle for checkpoint in track]
    marks = line_marks(walk_line(points))
    if sprite is not None:
        marks.append(hop_mark(sprite, points[0]))
    held: list[Mark] = []
    for number, at in enumerate(points):
        if number == selected:
            held += point_marks(at, CHECKPOINT_SIDE, True)
            held.append(Mark(boxed(track[number].camera), WALK_COLOR, cased=True))
        else:
            marks += point_marks(at, CHECKPOINT_SIDE, False)
    return marks + held


def track_numbers(track: tuple[Checkpoint, ...]) -> list[Label]:
    """Each checkpoint's number, counted from 1, hung right of its box's
    top: the same size at every zoom."""
    return [
        Label(
            (x + CHECKPOINT_SIDE + 1, y - CHECKPOINT_SIDE),
            str(number + 1),
            key=("checkpoint", number),
            fill=NOTE,
        )
        for number, (x, y) in enumerate(checkpoint.middle for checkpoint in track)
    ]


def dragged_to(checkpoint: Checkpoint, middle: Point) -> Checkpoint:
    """``checkpoint`` moved to the cell whose camera's middle is nearest
    ``middle``, held inside the level's picture."""
    x, y = autoscroll.pointed(*middle, PICTURE_CELL)
    return Checkpoint(x, y, checkpoint.speed)


def nudged(checkpoint: Checkpoint, dx: int, dy: int) -> Point:
    """``checkpoint``'s cell ``dx``, ``dy`` cells on, as an arrow moves it:
    held inside the level's picture, where an axis already past it is
    held where it is, so an arrow brings it back and takes it no further."""
    last_x, last_y = PICTURE_CELL
    return (
        min(max(checkpoint.x + dx, 0), max(checkpoint.x, last_x)),
        min(max(checkpoint.y + dy, 0), max(checkpoint.y, last_y)),
    )


def moved_track(
    model: Autoscroll, sprite: int, number: int, to: Checkpoint
) -> tuple[Checkpoint, ...]:
    """``sprite``'s track with its checkpoint ``number`` ``to``, as a drag
    shows it."""
    track = list(model.track(sprite))
    track[number] = to
    return tuple(track)


def speed_words(speed: int) -> str:
    """A record's speed as the camera moves: the game heads for the
    checkpoint at ``speed`` times 16 in 256ths of a pixel a frame on its
    longer axis."""
    return f"{speed / 16:g} px a frame"


# -- the steps -----------------------------------------------------------------


def move_step(key: CheckpointKey) -> str:
    return f"Move {key.name}"


def speed_step(key: CheckpointKey) -> str:
    return f"Change {key.name}'s Speed"


def add_step(key: CheckpointKey) -> str:
    """Adding the checkpoint ``key`` names: the one added."""
    return f"Add {key.name}"


def remove_step(key: CheckpointKey) -> str:
    return f"Remove {key.name}"


def end_step(sprite: int) -> str:
    return f"Change ${sprite:03X}'s Track End"


def copy_step(sprite: int) -> str:
    return f"Make ${sprite:03X}'s Own Copy"
