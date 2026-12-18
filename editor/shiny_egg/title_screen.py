"""The title screen above the Mode 7 split: the sky and the logo, the flat
Mode 7 island, where each world's star lands, and the logo letters' color
band and ripple.

The screen has two versions, the day island's and the night one's, which
each world picks (:func:`version`, as ``title_island``'s versions table
holds it): each is a
scene of the tilemap catalog (:func:`version_scene`), whose placements give
the sky on BG1, the logo on BG2 and the island on Mode 7's plane
(:func:`pieces`). :func:`top` reads what the sky and the logo draw from,
through the Tilemaps window's own placement, drawing and colors, and
:func:`top_layers` lays them out at a drift, a tick and a count of stars;
:func:`island_picture`
is the island through the Mode 7 drawing. They take plain values and a
workspace view, so they run off the UI thread. :mod:`shiny_egg.title_view`
puts the top over the plane and the objects.

The band is HDMA's: CGRAM 38, the letters' fill, written every line, white
outside the band's top line and the :data:`BAND_LINES` below it, a color of
the gradient (``DATA_5FCC2E``, in the palette blob's document) on those
lines, which a phase moving each tick picks (:func:`band_colors`). The top,
the phase's steps and where the stars are stamped are
:mod:`shiny_egg.title_scene`'s, as the source defines them. The same phase
ripples the logo on those lines (:func:`ripple`). The gradient is read and
edited through :mod:`shiny_egg.palettes`.

Revert Island puts back :data:`REVERTED`, the island's tables, the walks
and the tile slots' table (:func:`reverted`).

``docs/editor/title-screen.md`` is the design and ``docs/yi/title-screen.md``
the game's side. Qt-free.
"""

from __future__ import annotations

import enum
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from shiny_egg import (
    palette_map,
    palettes,
    title_behaviors,
    title_island,
    title_tiles,
    title_walk,
)
from shiny_egg.palette_map import WORD, row_offset
from shiny_egg.ppu import screen
from shiny_egg.raster import BYTES_PER_PIXEL, Raster, colors
from shiny_egg.tilemap_catalog import TITLE_FINAL_SCENE, TITLE_SCENE, Group, Scene
from shiny_egg.tilemap_layers import Slot, composite
from shiny_egg.tilemap_rows import mode7_colors, scene_colors
from shiny_egg.tilemaps import (
    Shown,
    Sources,
    placement,
    register_row,
    shown_layer,
    tilemap_layer,
    vram,
)
from shiny_egg.title_scene import (
    PHASE_MASK,
    Band,
    ColorBand,
    Stars,
    read_bands,
    read_color_band,
    read_stars,
    sky_scrolls,
)
from shiny_egg.title_tables import Read, Texts
from shiny_egg.workspace import Reads

#: The picture's width, and its lines: ``DATA_17807A`` keeps BG1, BG2 and
#: OBJ on the main screen for its first ``$70`` lines, BG1 and OBJ below.
WIDTH = 256
TOP_LINES = 0x70
#: A layer's first line on the screen is its vertical scroll plus one. The
#: HDMA tables count from the screen's first line.
SCROLL_LINE = 1
#: BG2's vertical scroll, ``CODE_gm_load_title_screen``'s Layer 2 Y; its
#: horizontal scroll is 0, and so is BG1's vertical one (Layer 3 Y).
LOGO_SCROLL = 0x8F

#: Where world ``w``'s star is stamped (``CODE_1782CB``): a 2x2 block of
#: 8x8 cells at the stars' row of the nametable BG1 and BG2 share, their
#: column + 2(w - 1) (``title_scene.Stars``).
STAR_CELLS = 2
#: The word a block without a star is stamped with: character ``$322``,
#: transparent.
NO_STAR = 0x2B22
#: The words a block with a star is stamped with, its top row then its
#: bottom one: characters ``$30B``, ``$30C``, ``$31B`` and ``$31C`` under
#: BG2's palette 3, CGRAM 44 to 47, in front.
STAR = (0x2F0B, 0x2F0C, 0x2F1B, 0x2F1C)

#: The band (``DATA_178033``, HDMA channel 5): CGRAM 38 white down to the
#: band's top, then a color of the buffer a line for ``$30``, white again
#: below (``UNK_17803D``). The phase steps a tick (``CODE_178847``) and a
#: line down (``CODE_00E152``) are ``title_scene.ColorBand``'s; this is
#: their mask.
BAND_INDEX = 38
BAND_LINES = 0x30
OUTSIDE = 0x7FFF
#: The phase from which a line takes the gradient's last color.
PAST = 0x1FE

#: The ripple (``CODE_00E152``): its sine
#: (:data:`~shiny_egg.title_behaviors.SINE`), a word an angle, and the
#: amplitude's growth, twice the band's line plus :data:`RIPPLE_START`, held
#: at :data:`RIPPLE_LINES`, for an offset of up to :data:`RIPPLE` pixels.
SINE_ANGLES = 256
RIPPLE_START = 8
RIPPLE_LINES = 0x20
RIPPLE = 4

#: The gradient: its label in the palette blob's document and its colors.
GRADIENT = "DATA_5FCC2E"
GRADIENT_COLORS = 64
#: The undo step of a gradient color's edit, which the window makes
#: through the color dialog.
GRADIENT_STEP = "Change Title Band Color"

#: What Revert Island puts back: the island's tables, the walks and the tile
#: slots' table.
REVERTED: tuple[Path, ...] = (
    *title_island.DOCUMENTS,
    title_walk.PATH,
    title_tiles.GRAPHICS,
)


class Piece(enum.Enum):
    """A part of the title the window edits on its own."""

    SKY = "Sky"
    LOGO = "Logo"
    ISLAND = "Island"


class Version(enum.Enum):
    """The title's two versions, by their scene's screen."""

    NORMAL = TITLE_SCENE
    FINAL = TITLE_FINAL_SCENE


def version(read_file: Read, world: int) -> Version:
    """The version world ``world``, 1 to 6, shows."""
    return Version.FINAL if title_island.final(read_file, world) else Version.NORMAL


def version_scene(known: Sources, shown: Version) -> Scene:
    """The scene of version ``shown``."""
    screen_name = shown.value
    for file in known.files:
        for scene in file.scenes:
            if scene.group is Group.TITLE and scene.screen == screen_name:
                return scene
    raise ValueError(f"no file is placed on {screen_name}")


def pieces(known: Sources, shown: Version) -> dict[Piece, Slot]:
    """The file each piece of version ``shown`` shows: the sky on BG1, the
    logo on BG2, the island on Mode 7's plane."""
    scene = version_scene(known, shown)
    found: dict[Piece, Slot] = {}
    for file in known.files:
        if scene not in file.scenes:
            continue
        shown = placement(file, scene, known)
        if not isinstance(shown, Shown):
            continue
        if shown.mode7:
            piece = Piece.ISLAND
        else:
            piece = {1: Piece.SKY, 2: Piece.LOGO}.get(shown.layer)
        if piece is not None:
            found[piece] = Slot(file, shown)
    missing = [piece.value for piece in Piece if piece not in found]
    if missing:
        raise ValueError(f"{scene.screen} places no {', '.join(missing)}")
    return found


# -- the scrolls ------------------------------------------------------------------


def _window(raster: Raster, top: int, offsets: Sequence[int]) -> Raster:
    """:data:`WIDTH` by ``len(offsets)`` of ``raster`` from its line ``top``,
    each line moved left by its offset, wrapping at the raster's width."""
    if top < 0 or top + len(offsets) > raster.height:
        raise ValueError(
            f"lines {top} to {top + len(offsets) - 1} of a layer {raster.height} tall"
        )
    out = Raster.blank(WIDTH, len(offsets))
    width, stride = raster.width, raster.stride
    span = WIDTH * BYTES_PER_PIXEL
    for y, offset in enumerate(offsets):
        line = raster.pixels[(top + y) * stride : (top + y + 1) * stride]
        start = offset % width * BYTES_PER_PIXEL
        doubled = line + line
        out.pixels[y * span : (y + 1) * span] = doubled[start : start + span]
    return out


def stamp_stars(image: bytearray, base: int, stars: Stars, count: int) -> None:
    """Stamp each world's block into VRAM ``image``'s nametable at ``base``
    as ``CODE_1782CB`` does: worlds 1 to ``count`` with :data:`STAR`, the
    rest with :data:`NO_STAR`."""
    for world in range(1, title_island.WORLDS + 1):
        column = stars.column + STAR_CELLS * (world - 1)
        for down in range(STAR_CELLS):
            for across in range(STAR_CELLS):
                word = STAR[down * STAR_CELLS + across] if world <= count else NO_STAR
                at = base + ((stars.row + down) * 32 + column + across) * WORD
                image[at : at + WORD] = word.to_bytes(WORD, "little")


def _stamped(
    reads: Reads, known: Sources, logo: Slot, stars: Stars, count: int
) -> bytes:
    """VRAM as the load leaves it with the logo in place and worlds 1 to
    ``count`` starred."""
    image = bytearray(vram(reads, known, logo.file, logo.shown))
    base = screen(register_row(known.tables, logo.scene)[row_offset(0x2108)])[0]
    stamp_stars(image, base, stars, count)
    return bytes(image)


def _first_line(known: Sources, shown: Shown) -> int:
    """The layer line ``shown``'s file starts at: its rows from its
    layer's tilemap base."""
    row = register_row(known.tables, shown.scene)
    base = screen(row[row_offset(0x2106 + shown.layer)])[0]
    return (shown.address - base) // WORD // 32 * shown.side


# -- the pictures -----------------------------------------------------------------


def _screen_cgram(known: Sources, scene: Scene, blob: bytes) -> bytes:
    own = scene_colors(scene, known, blob)
    if own is None:
        raise ValueError(f"{scene.screen}'s colors are not read")
    return own.cgram


def screen_cgram(known: Sources, shown: Version, blob: bytes) -> bytes:
    """Version ``shown``'s whole CGRAM, the island objects' OBJ palette 7
    among it."""
    return _screen_cgram(known, version_scene(known, shown), blob)


@dataclass(frozen=True)
class Top:
    """What the top draws from that no drift or tick changes: the backdrop;
    the sky's and the logo's layers drawn whole, a priority at a time, the
    logo with every star's block blank and with every world's star; on
    each of the logo's rows, the columns showing CGRAM 38, the letters'
    fill; the first layer line each shows; the sky's bands; the sine the
    ripple reads; and the stars' place and the color band as defined."""

    backdrop: bytes
    sky: Mapping[bool, Raster]
    logo: Mapping[bool, Raster]
    starred: Mapping[bool, Raster]
    fill: Mapping[bool, tuple[tuple[int, ...], ...]]
    sky_top: int
    logo_top: int
    bands: tuple[Band, ...]
    sine: tuple[int, ...]
    stars: Stars
    band: ColorBand


def _fill(one: Raster, other: Raster) -> tuple[tuple[int, ...], ...]:
    """Each row's columns that differ between ``one`` and ``other``."""
    rows = []
    for y in range(one.height):
        at = y * one.stride
        a = one.pixels[at : at + one.stride]
        b = other.pixels[at : at + other.stride]
        rows.append(
            tuple(
                x
                for x in range(one.width)
                if a[x * BYTES_PER_PIXEL : x * BYTES_PER_PIXEL + 3]
                != b[x * BYTES_PER_PIXEL : x * BYTES_PER_PIXEL + 3]
            )
        )
    return tuple(rows)


def read_sine(read_file: Read) -> tuple[int, ...]:
    """``CODE_00E152``'s sine, a signed word an angle."""
    words = title_behaviors.words_after(read_file, title_behaviors.SINE)
    if len(words) != SINE_ANGLES:
        raise ValueError(
            f"{title_behaviors.BANK00.as_posix()}: {title_behaviors.SINE} is "
            f"{len(words)} words, not {SINE_ANGLES}"
        )
    return tuple(one - 0x10000 if one & 0x8000 else one for one in words)


def top(reads: Reads, known: Sources, shown: Version, blob: bytes) -> Top:
    """Version ``shown``'s top under its own colors (``blob``, the palette
    blob)."""
    slots = pieces(known, shown)
    sky, logo = slots[Piece.SKY], slots[Piece.LOGO]
    cgram = _screen_cgram(known, version_scene(known, shown), blob)
    stars = read_stars(reads.read_file)
    unstarred = _stamped(reads, known, logo, stars, 0)
    starred = _stamped(reads, known, logo, stars, title_island.WORLDS)
    sky_layer = tilemap_layer(reads, known, sky.file, sky.shown, cgram)
    at = BAND_INDEX * WORD
    logos = [
        shown_layer(
            unstarred,
            cgram[:at] + word.to_bytes(WORD, "little") + cgram[at + WORD :],
            logo.shown,
        )
        for word in (0x0000, OUTSIDE)
    ]
    logo_layer = shown_layer(unstarred, cgram, logo.shown)
    starred_layer = shown_layer(starred, cgram, logo.shown)
    priorities = (False, True)
    return Top(
        backdrop=colors(cgram[:WORD])[0],
        sky={priority: sky_layer.render(priority) for priority in priorities},
        logo={priority: logo_layer.render(priority) for priority in priorities},
        starred={priority: starred_layer.render(priority) for priority in priorities},
        fill={
            priority: _fill(logos[0].render(priority), logos[1].render(priority))
            for priority in priorities
        },
        sky_top=SCROLL_LINE - _first_line(known, sky.shown),
        logo_top=LOGO_SCROLL + SCROLL_LINE - _first_line(known, logo.shown),
        bands=read_bands(reads.read_file),
        sine=read_sine(reads.read_file),
        stars=stars,
        band=read_color_band(reads.read_file),
    )


def _logo(
    top: Top,
    priority: bool,
    lines: int,
    fills: Sequence[bytes] | None,
    moves: Sequence[tuple[int, int]],
    stars: int = 0,
) -> Raster:
    """The logo's priority ``priority`` on the first ``lines`` screen lines
    with worlds 1 to ``stars`` starred: each line moved by its ripple
    (``moves``, a horizontal and a vertical offset a line) and its fill in
    its line's color (``fills``), or the palette's without."""
    layer = top.logo[priority]
    rows = top.fill[priority]
    width, stride = layer.width, layer.stride
    # Worlds 1 to n's blocks are side by side: one run of the starred
    # logo's pixels on each of their rows.
    left, star_top, side, _ = star_box(1, top.stars)
    star_top += top.logo_top
    run = slice(left * BYTES_PER_PIXEL, (left + side * stars) * BYTES_PER_PIXEL)
    starred = top.starred[priority].pixels if stars else b""
    out = Raster.blank(WIDTH, lines)
    span = WIDTH * BYTES_PER_PIXEL
    for y in range(min(lines, TOP_LINES)):
        across, down = moves[y]
        row = top.logo_top + y + down
        if not 0 <= row < layer.height:
            raise ValueError(f"line {row} of a logo {layer.height} tall")
        line = bytearray(layer.pixels[row * stride : (row + 1) * stride])
        if stars and star_top <= row < star_top + side:
            line[run] = starred[row * stride : (row + 1) * stride][run]
        if fills is not None:
            color = fills[y]
            for x in rows[row]:
                line[x * BYTES_PER_PIXEL : (x + 1) * BYTES_PER_PIXEL] = color
        start = across % width * BYTES_PER_PIXEL
        doubled = line + line
        out.pixels[y * span : (y + 1) * span] = doubled[start : start + span]
    return out


def ripple(
    sine: Sequence[int], tick: int, band: ColorBand
) -> tuple[tuple[int, int], ...]:
    """BG2's horizontal and vertical offset on each of ``band``'s
    :data:`BAND_LINES` lines at tick ``tick``, as ``CODE_00E152`` builds
    them: off the band's phases none; on them the sine of the line's phase
    times an amplitude growing down the band's first lines, up to
    :data:`RIPPLE` pixels, the vertical one held inside the band."""
    found = []
    for line, at in enumerate(_phases(tick, band)):
        if at >= PAST:
            found.append((0, 0))
            continue
        reach = 2 * min(line + RIPPLE_START, RIPPLE_LINES)
        wave = sine[at >> 1]
        offset = (reach * abs(wave) >> 8) >> 4
        if wave < 0:
            offset = -offset
        down = offset if (offset + line) & 0xFF < BAND_LINES else BAND_LINES - 1 - line
        found.append((offset, down))
    return tuple(found)


def top_layers(
    top: Top,
    layer3_x: int,
    lines: int,
    tick: int | None = None,
    gradient: Sequence[int] = (),
    stars: int = 0,
) -> tuple[tuple[Raster, Raster], tuple[Raster, Raster]]:
    """The top's layers on the first ``lines`` screen lines, :data:`WIDTH`
    wide, in Mode 0's order around OBJ priority 2: BG2's and BG1's low
    words behind it, their high words in front. The sky scrolls by its
    bands at Layer 3 X ``layer3_x``; the logo shows on the first
    :data:`TOP_LINES` with worlds 1 to ``stars`` starred. At tick ``tick``
    the letters' fill takes the band's colors from ``gradient`` and white
    outside it, and the band's lines ripple; without, the fill is the
    palette's color and nothing ripples."""
    scrolls = sky_scrolls(layer3_x, top.bands, lines)
    moves = [(0, 0)] * TOP_LINES
    fills = None
    if tick is not None:
        band_top = top.band.top
        moves[band_top : band_top + BAND_LINES] = ripple(top.sine, tick, top.band)
        fills = [
            colors(word.to_bytes(WORD, "little"))[0]
            for word in scanline_colors(gradient, tick, top.band)
        ]
    sky = {
        priority: _window(top.sky[priority], top.sky_top, scrolls)
        for priority in (False, True)
    }
    logo = {
        priority: _logo(top, priority, lines, fills, moves, stars)
        for priority in (False, True)
    }
    return (logo[False], sky[False]), (logo[True], sky[True])


def top_picture(
    top: Top,
    layer3_x: int = 0,
    tick: int | None = None,
    gradient: Sequence[int] = (),
    stars: int = 0,
) -> Raster:
    """The title above the main screen's split, :data:`WIDTH` by
    :data:`TOP_LINES`: :func:`top_layers` over the backdrop."""
    behind, front = top_layers(top, layer3_x, TOP_LINES, tick, gradient, stars)
    return composite(top.backdrop, (*behind, *front))


def island_picture(reads: Reads, known: Sources, shown: Version, blob: bytes) -> Raster:
    """Version ``shown``'s island, its whole map, under its Mode 7 colors."""
    scene = version_scene(known, shown)
    island = pieces(known, shown)[Piece.ISLAND]
    cgram = mode7_colors(scene, known, blob).cgram
    return tilemap_layer(reads, known, island.file, island.shown, cgram).render()


def star_box(world: int, stars: Stars) -> tuple[int, int, int, int]:
    """Where world ``world``'s star lands on the screen, ``stars`` placing
    them: x, y, width and height, in pixels."""
    side = STAR_CELLS * 8
    column = stars.column + STAR_CELLS * (world - 1)
    top = stars.row * 8 - LOGO_SCROLL - SCROLL_LINE
    return column * 8, top, side, side


# -- the band ---------------------------------------------------------------------


def _phases(tick: int, band: ColorBand) -> tuple[int, ...]:
    """The phase of each of ``band``'s :data:`BAND_LINES` lines at tick
    ``tick``: the tick's less the band's line step a line."""
    phase = tick * band.speed & PHASE_MASK
    return tuple(
        (phase - band.line_step * line) & PHASE_MASK for line in range(BAND_LINES)
    )


def band_colors(gradient: Sequence[int], tick: int, band: ColorBand) -> tuple[int, ...]:
    """CGRAM 38 on each of ``band``'s :data:`BAND_LINES` scanlines at tick
    ``tick``, from ``gradient``'s colors: line ``y``'s phase is the tick's
    less the band's line step a line, and from :data:`PAST` on a line takes
    the gradient's last color."""
    return tuple(gradient[min(at, PAST) >> 3] for at in _phases(tick, band))


def scanline_colors(
    gradient: Sequence[int], tick: int, color_band: ColorBand
) -> tuple[int, ...]:
    """CGRAM 38 on each of :data:`TOP_LINES` screen lines at tick ``tick``:
    white but on the band's lines."""
    band = band_colors(gradient, tick, color_band)
    found = []
    for y in range(TOP_LINES):
        line = y - color_band.top
        found.append(band[line] if 0 <= line < BAND_LINES else OUTSIDE)
    return tuple(found)


# -- the gradient -----------------------------------------------------------------


def gradient_offsets(text: str) -> tuple[int, ...]:
    """The blob offsets of the gradient's colors, in the palette blob's
    document ``text``."""
    run = palettes.blob_run(text)
    at = run.labels.get(GRADIENT)
    if at is None or at + WORD * GRADIENT_COLORS > len(run.data):
        raise ValueError(
            f"the palette blob has no {GRADIENT_COLORS} colors at {GRADIENT}"
        )
    return tuple(at + WORD * index for index in range(GRADIENT_COLORS))


def gradient(blob: bytes, offsets: Sequence[int]) -> tuple[int, ...]:
    """The gradient's colors in the palette blob ``blob``, at its
    ``offsets`` (:func:`gradient_offsets`)."""
    return tuple(palette_map.word(blob, at) for at in offsets)


# -- reverting --------------------------------------------------------------------


def reverted(read_file: Read, stock: Read) -> Texts:
    """Every file of :data:`REVERTED` the stock one again."""
    return {
        path: stock(path).decode("utf-8")
        for path in REVERTED
        if read_file(path) != stock(path)
    }
