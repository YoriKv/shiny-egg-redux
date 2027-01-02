"""Where the game scrolls Layers 2 and 3 and the gradient for a camera.

Camera Preview's math (``docs/editor/canvas.md``): the game derives BG2's
and BG3's scroll from the camera every frame (``CODE_04FD28``, the multiply
in ``FXCODE_0993B3``), each axis at a rate the header's BG scroll setting
picks from its tables (:mod:`yi_tools.scroll_settings`), and the gradient's
first line from the camera's Y. ``docs/yi/bg23-rendering.md`` §5 is the
derivation. The camera is Layer 1's scroll: the level pixel at the screen's
top-left corner.

Qt-free.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from yi_tools.scroll_settings import (
    BG3_Y,
    follows_camera,
    signed,
    word,
)

#: The screen, in pixels.
SCREEN_WIDE = 256
SCREEN_TALL = 224
#: The rows the game blanks at the top of the screen and at its bottom.
BLANK_ROWS = 8
#: The camera's farthest right and down, which ``CODE_04DC2E`` sets at every
#: level's load (sprites may narrow them while it runs); its least is 0.
CAMERA_RIGHT = 0x0F00
CAMERA_BOTTOM = 0x070C
#: The camera Y from which ``FXCODE_0993B3`` measures a layer's Y, and each
#: layer's Y there.
FLOOR = 0x070C
BG2_ANCHOR = 0x0326
BG3_ANCHOR = 0x0126
#: Under BG1 tileset 3, BG3's X rate is 0; under BG3 tileset $1C, its Y rate
#: (``CODE_04FE43``).
STILL_BG3_X_TILESET = 0x03
STILL_BG3_Y_TILESET = 0x1C
#: BG3 tileset $2D puts BG3 on the camera, plus an eighth of a frame count
#: on X that a still picture leaves out. The drifting tilesets add a frame
#: count and an offset taken at the load to BG3's scroll, also left out
#: (``docs/yi/bg23-rendering.md`` §5.2). Under BG3 tileset $01 the rate
#: tables never write BG3's Y: its bands put it on the camera's (§6.2).
CAMERA_BG3_TILESET = 0x2D
DRIFTING_ACROSS_TILESET = 0x01
DRIFTING_TILESET = 0x1A
#: The gradient's streams advance a line every this many camera rows.
GRADIENT_ROWS_A_LINE = 8


@dataclass(frozen=True)
class Rates:
    """A level's four scroll rates, each a word of 8.8 fixed point: ``$0100``
    moves with the camera, ``$0080`` at half its speed. A Y rate with its
    top bit set puts the layer's Y on the camera's; a rate of 0 leaves the
    layer where the level's load put it, at 0."""

    bg2_x: int
    bg2_y: int
    bg3_x: int
    bg3_y: int


def rates(table: bytes, setting: int, bg1_tileset: int, bg3_tileset: int) -> Rates:
    """The rates of BG scroll ``setting`` in ``table``, the bytes of
    :data:`yi_tools.scroll_settings.TABLES`, as the tilesets change them."""
    held = Rates(*(word(table, at, setting) for at in range(BG3_Y + 1)))
    return under_tilesets(held, bg1_tileset, bg3_tileset)


def under_tilesets(held: Rates, bg1_tileset: int, bg3_tileset: int) -> Rates:
    """``held``, a setting's rates, as a level's tilesets change them."""
    if bg1_tileset == STILL_BG3_X_TILESET:
        held = replace(held, bg3_x=0)
    if bg3_tileset == STILL_BG3_Y_TILESET:
        held = replace(held, bg3_y=0)
    return held


class Snap(Enum):
    """Where a camera may stand: anywhere; on a row of screens counted up
    from :data:`FLOOR`, where a level that scrolls across keeps its camera;
    or on a column of screens from the level's left edge."""

    NONE = "none"
    ROWS = "rows"
    COLUMNS = "columns"


#: A screen of the level's grid, which a snapped camera steps by.
SNAP_STEP = 256


#: Where a screen's middle may be, in level pixels, while its camera is
#: inside the camera's bounds: the least and the most X, then Y.
MIDDLE_X = (SCREEN_WIDE / 2, CAMERA_RIGHT + SCREEN_WIDE / 2)
MIDDLE_Y = (SCREEN_TALL / 2, CAMERA_BOTTOM + SCREEN_TALL / 2)


def camera_at(x: float, y: float, snap: Snap = Snap.NONE) -> tuple[int, int]:
    """The camera whose screen's middle is level pixel ``x``, ``y``, snapped
    by ``snap``, held inside the bounds the game's camera keeps to."""
    left, top = round(x - SCREEN_WIDE / 2), round(y - SCREEN_TALL / 2)
    if snap is Snap.COLUMNS:
        left = round(left / SNAP_STEP) * SNAP_STEP
    elif snap is Snap.ROWS:
        top = FLOOR - max(0, round((FLOOR - top) / SNAP_STEP)) * SNAP_STEP
    return (
        max(0, min(CAMERA_RIGHT, left)),
        max(0, min(CAMERA_BOTTOM, top)),
    )


def _scaled(distance: int, rate: int) -> int:
    """``FXCODE_0993B3``'s multiply of a whole ``distance`` by a signed 8.8
    ``rate``, as a word."""
    return distance * signed(rate) >> 8 & 0xFFFF


def scroll_x(camera: int, rate: int) -> int:
    """A layer's horizontal scroll for camera X ``camera``."""
    return 0 if rate == 0 else _scaled(camera, rate)


def scroll_y(camera: int, rate: int, anchor: int) -> int:
    """A layer's vertical scroll for camera Y ``camera``: ``anchor`` less the
    camera's height over :data:`FLOOR` at ``rate``, never under 0; the
    camera's own Y for a rate with its top bit set."""
    if rate == 0:
        return 0
    if follows_camera(rate):
        return camera
    return max(0, anchor - _scaled(FLOOR - camera, rate))


@dataclass(frozen=True)
class Scroll:
    """BG2's and BG3's scroll, X then Y, as the game keeps it
    (``!RAM_YI_Global_Layer2XPosLo`` on): the layer's pixel at the screen's
    top-left corner, wrapping around its tilemap. The PPU holds Y modulo
    1024."""

    bg2: tuple[int, int]
    bg3: tuple[int, int]


def scroll(
    level_rates: Rates,
    bg3_tileset: int,
    x: int,
    y: int,
) -> Scroll:
    """The scroll of camera ``x``, ``y``, a whole pixel each: the game's
    camera also has a sub-pixel byte, which moves a layer by at most one
    pixel more."""
    if bg3_tileset == CAMERA_BG3_TILESET:
        bg3 = (x, y)
    elif bg3_tileset == DRIFTING_ACROSS_TILESET:
        bg3 = (scroll_x(x, level_rates.bg3_x), y)
    else:
        bg3 = (
            scroll_x(x, level_rates.bg3_x),
            scroll_y(y, level_rates.bg3_y, BG3_ANCHOR),
        )
    return Scroll(
        (
            scroll_x(x, level_rates.bg2_x),
            scroll_y(y, level_rates.bg2_y, BG2_ANCHOR),
        ),
        bg3,
    )


def gradient_rows(lines: list[bytes], y: int) -> list[bytes]:
    """The backdrop of each screen row for camera Y ``y``, from ``lines``,
    the gradient's streams a line each: the streams start
    ``y >> 3`` lines in, and the first row after the blanked ones shows
    that line. The blanked rows repeat it, and a row past the streams'
    end shows their last."""
    first = y // GRADIENT_ROWS_A_LINE
    last = len(lines) - 1
    return [
        lines[min(last, max(first, first + row - BLANK_ROWS))]
        for row in range(SCREEN_TALL)
    ]
