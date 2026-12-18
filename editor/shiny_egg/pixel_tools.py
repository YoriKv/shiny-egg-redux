"""The editor window's pixel tools and what a gesture means, over a
:class:`~shiny_egg.pixel_edit.PixelSurface`, with no window.

:data:`TOOL_SPECS` is what the rail draws, what the number keys pick and how
a tool reads the mouse; its order is the rail's and the ``1``-``9`` then ``0`` keys'.
:class:`Tools` turns presses, drags and keys into new surfaces and keeps
the undo history over them; the window reads :attr:`Tools.surface` when it
saves.

**The history holds pages**: the surface and the selection as it stood on
it, a marquee or pixels in the air (:class:`Selection`), in a
:class:`shiny_egg.history.PagedHistory`, so an undo puts back the surface
and what was held over it together. A step that writes no pixel -- a float
dragged, a paste, a lift landed where it was -- is a page with the same
surface. Its steps are ticked by a :class:`~shiny_egg.history.Clock` the
window may share with its tilemap history, and each step remembers the
window's :attr:`Tools.place` -- the layer on view in a tilemap session --
so an undo can say where it was made. A surface laid out anew over the same
tiles (:meth:`Tools.rearrange`) rewrites every page alike.

**A selection is a mask and a handle.** While a marquee is up every tool
paints only inside it, and the fill's walk stops at its edge. Pressing inside
it with the Select tool lifts its pixels into the air: the source shows blank
and the pixels follow the pointer, and they come down -- the hole and the
landing as one step -- when the selection is dropped or replaced, when a tool
paints, and before the window saves or asks about saving.

Qt-free; ``docs/editor/pixel-editor.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Mapping
from dataclasses import dataclass, replace
from enum import Enum
from typing import NamedTuple

from shiny_egg import pixel_edit
from shiny_egg.history import Clock, Page, PagedHistory, walked
from shiny_egg.pixel_edit import PixelSurface, Region, TiledSurface


class Gesture(Enum):
    """How a tool reads the mouse."""

    #: Paint under the pointer, joining one sample to the next.
    FREEHAND = "freehand"
    #: Anchor on the press, rubber-band a shape to the pointer, commit on
    #: the release.
    SHAPE = "shape"
    #: A click floods the region under it.
    FILL = "fill"
    #: A click replaces the color under it everywhere it shows.
    REPLACE = "replace"
    #: A click takes the color under it; nothing is painted.
    SAMPLE = "sample"
    #: A drag selects a rectangle of pixels.
    MARQUEE = "marquee"


class Tool(Enum):
    """The tools, ``value`` the key they are remembered under and the face
    the rail draws."""

    SELECT = "select"
    PENCIL = "pencil"
    EYEDROPPER = "eyedropper"
    FILL = "fill"
    LINE = "line"
    RECT = "rect"
    RECT_FILLED = "rect_filled"
    ELLIPSE = "ellipse"
    ELLIPSE_FILLED = "ellipse_filled"
    REPLACE = "replace"


class GridMode(Enum):
    """What lattice is drawn over the picture. ``value`` is the settings
    key, and the order is the one ``G`` cycles through."""

    NONE = "none"
    #: The layout's cells: characters, glyphs, or a bitmap's 8 x 8 blocks.
    TILES = "tiles"
    #: Every pixel, once a pixel is wide enough to have edges, and the
    #: cells over it.
    PIXELS = "pixels"

    def next(self) -> GridMode:
        members = list(GridMode)
        return members[(members.index(self) + 1) % len(members)]


#: Two corners to the pixels between them.
Rasterize = Callable[[int, int, int, int], list[pixel_edit.Coord]]


@dataclass(frozen=True)
class ToolSpec:
    """One tool: its name, its tip, its key, how it reads the mouse, and for
    the pencil and the shapes the pixels a drag covers."""

    tool: Tool
    label: str
    tip: str
    key: str
    gesture: Gesture
    rasterize: Rasterize | None = None


TOOL_SPECS: tuple[ToolSpec, ...] = (
    ToolSpec(
        Tool.SELECT,
        "Select",
        "Select a rectangle of pixels; drag from inside it to move them, "
        "double-click for the whole tile, Shift for a square.",
        "1",
        Gesture.MARQUEE,
    ),
    ToolSpec(
        Tool.PENCIL, "Pencil", "Paint freehand.", "2", Gesture.FREEHAND, pixel_edit.line
    ),
    ToolSpec(
        Tool.EYEDROPPER,
        "Eyedropper",
        "Pick the color under the pointer. Right-click does this with any tool.",
        "3",
        Gesture.SAMPLE,
    ),
    ToolSpec(Tool.FILL, "Fill", "Fill the area under the pointer.", "4", Gesture.FILL),
    ToolSpec(Tool.LINE, "Line", "Draw a line.", "5", Gesture.SHAPE, pixel_edit.line),
    ToolSpec(
        Tool.RECT,
        "Rectangle",
        "Draw a rectangle's outline.",
        "6",
        Gesture.SHAPE,
        pixel_edit.rect_outline,
    ),
    ToolSpec(
        Tool.RECT_FILLED,
        "Filled Rectangle",
        "Draw a filled rectangle.",
        "7",
        Gesture.SHAPE,
        pixel_edit.rect_filled,
    ),
    ToolSpec(
        Tool.ELLIPSE,
        "Ellipse",
        "Draw an ellipse's outline.",
        "8",
        Gesture.SHAPE,
        pixel_edit.ellipse_outline,
    ),
    ToolSpec(
        Tool.ELLIPSE_FILLED,
        "Filled Ellipse",
        "Draw a filled ellipse.",
        "9",
        Gesture.SHAPE,
        pixel_edit.ellipse_filled,
    ),
    ToolSpec(
        Tool.REPLACE,
        "Replace Color",
        "Replace the color you click with the pen's, everywhere or inside the "
        "selection.",
        "0",
        Gesture.REPLACE,
    ),
)

SPEC_BY_TOOL: dict[Tool, ToolSpec] = {spec.tool: spec for spec in TOOL_SPECS}
#: The tools that paint with the pen, so the pointer previews it.
PAINTING = frozenset({Gesture.FREEHAND, Gesture.SHAPE, Gesture.FILL, Gesture.REPLACE})


class Rect(NamedTuple):
    """A rectangle of picture pixels."""

    x: int
    y: int
    width: int
    height: int

    def contains(self, x: int, y: int) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height

    @property
    def bounds(self) -> tuple[int, int, int, int]:
        """``(left, top, right, bottom)``, inclusive."""
        return self.x, self.y, self.x + self.width - 1, self.y + self.height - 1


@dataclass(frozen=True)
class Float:
    """Pixels in the air: the region, where its top-left hovers, and the
    hole it owes -- the rectangle a move lifted it from, or ``None`` for a
    paste, which removed nothing."""

    region: Region
    x: int
    y: int
    source: Rect | None

    @property
    def rect(self) -> Rect:
        return Rect(self.x, self.y, self.region.width, self.region.height)


@dataclass(frozen=True)
class Selection:
    """The selection at one moment: a marquee, or pixels in the air, or
    neither."""

    marquee: Rect | None = None
    floating: Float | None = None


def stroke_label(tool: Tool) -> str:
    """What a stroke of ``tool`` is called on the undo stack."""
    if tool is Tool.PENCIL:
        return "Pencil Stroke"
    return f"Draw {SPEC_BY_TOOL[tool].label}"


class Tools:
    """The gestures over one surface, and its history.

    ``cell`` is the layout's cell (a double-click with Select takes one);
    ``changed`` is called after anything the window shows moved, and ``say``
    with a sentence for the status line. ``clock`` ticks the steps, one of
    their own when not given; a reset keeps it."""

    def __init__(
        self,
        surface: PixelSurface,
        cell: tuple[int, int],
        changed: Callable[[], None],
        say: Callable[[str], None],
        clock: Clock | None = None,
    ) -> None:
        self._changed = changed
        self._say = say
        self._clock = Clock() if clock is None else clock
        self.tool = Tool.PENCIL
        self.pen = 1
        #: Where the window says the surface stands -- the layer on view in a
        #: tilemap session -- remembered by each step, by its tick.
        self.place: Hashable | None = None
        self.reset(surface, cell)

    def reset(self, surface: PixelSurface, cell: tuple[int, int]) -> None:
        """Start over on ``surface``, as read: a fresh history, nothing
        selected, the pen kept where the picture holds it. Not called back:
        the caller shows what it started."""
        self.cell = cell
        self._history: PagedHistory[PixelSurface, Selection] = PagedHistory(
            surface, Selection(), self._clock
        )
        self._places: dict[int, Hashable | None] = {}
        self.marquee: Rect | None = None
        self.floating: Float | None = None
        #: A stroke under way: the surface it began over and the working copy.
        self._stroke: PixelSurface | None = None
        self._stroke_base: PixelSurface | None = None
        self._anchor: tuple[int, int] = (0, 0)
        self._last: tuple[int, int] = (0, 0)
        #: Where in the float the pointer took hold, and the selection as it
        #: stood when the press on it began.
        self._grab: tuple[int, int] = (0, 0)
        self._before = Selection()
        #: A marquee drag under way.
        self._sweeping = False
        self.pen = min(self.pen, surface.colors - 1)

    # -- what stands -----------------------------------------------------------

    @property
    def surface(self) -> PixelSurface:
        """The picture as it stands, floating pixels not yet in it."""
        return self._history.page.document

    @property
    def selection(self) -> Selection:
        return Selection(self.marquee, self.floating)

    @property
    def held(self) -> Rect | None:
        """The selection's rectangle: the floating pixels' while any are up."""
        return self.floating.rect if self.floating is not None else self.marquee

    @property
    def can_undo(self) -> bool:
        return self._history.can_undo

    @property
    def can_redo(self) -> bool:
        return self._history.can_redo

    @property
    def undo_label(self) -> str:
        return self._history.undo_label

    @property
    def redo_label(self) -> str:
        return self._history.redo_label

    @property
    def undo_at(self) -> int | None:
        return self._history.undo_at

    @property
    def redo_at(self) -> int | None:
        return self._history.redo_at

    def place_across(self, back: bool) -> Hashable | None:
        """The place the step an undo (``back``) or a redo would cross was
        made at."""
        at = self._history.undo_at if back else self._history.redo_at
        return None if at is None else self._places[at]

    def shown(self, surface: PixelSurface | None = None) -> PixelSurface:
        """The surface as the canvas shows it: a stroke's working copy, else
        what stands, with a float's hole blanked and its pixels laid over --
        the very picture landing would write."""
        if surface is None:
            surface = self._stroke if self._stroke is not None else self.surface
        held = self.floating
        if held is None:
            return surface
        if held.source is not None:
            surface = surface.cleared(*held.source)
        return surface.blitted(held.region, held.x, held.y)

    def rearrange(
        self, change: Callable[[PixelSurface], PixelSurface], place: Hashable | None
    ) -> None:
        """Every surface held, past, present and future, made
        ``change(surface)`` -- the same tiles laid out anew -- and the place
        ``place``. The selection is dropped on every page; a stroke or a
        sweep under way is dropped, and pixels in the air are the caller's
        to land first. A surface several pages share is changed once, so they
        still share it."""
        if self.floating is not None:
            raise ValueError("pixels in the air land before a rearrangement")
        self.abandon()
        made: dict[int, PixelSurface] = {}

        def changed(page: Page[PixelSurface, Selection]) -> Page:
            surface = page.document
            if id(surface) not in made:
                made[id(surface)] = change(surface)
            return Page(made[id(surface)], Selection())

        self._history.rewrite(changed)
        self.place = place
        self.marquee = None
        self.pen = min(self.pen, self.surface.colors - 1)
        self._changed()

    def replace_tiles(self, tiles: Mapping[Hashable, bytes], label: str) -> bool:
        """One step called ``label``, made at :attr:`place`, making each tile
        of ``tiles`` those 64 indices (:meth:`TiledSurface.with_tiles`):
        ``False``, and no step, where every one already holds them. The
        surface is a :class:`TiledSurface`."""
        surface: TiledSurface = self.surface
        return self._step(surface.with_tiles(tiles), label)

    def abandon(self) -> None:
        """Drop a stroke or a marquee drag under way, writing nothing."""
        self._stroke = self._stroke_base = None
        self._sweeping = False

    # -- the pen and the tool --------------------------------------------------

    def set_tool(self, tool: Tool) -> None:
        self.tool = tool
        self._changed()

    def set_pen(self, index: int) -> None:
        if not 0 <= index < self.surface.colors:
            raise ValueError(f"pen {index} is past {self.surface.colors} colors")
        self.pen = index
        self._changed()

    def eyedrop(self, x: int, y: int) -> None:
        """Take the index under ``(x, y)`` as the pen, from the picture as
        shown, floating pixels included."""
        shown = self.shown()
        if not shown.contains(x, y):
            return
        self.set_pen(shown.get(x, y))
        self._say(f"Picked color {self.pen}.")

    # -- the mouse -------------------------------------------------------------

    def press(self, x: int, y: int) -> None:
        """The left button went down on pixel ``(x, y)``."""
        spec = SPEC_BY_TOOL[self.tool]
        if spec.gesture is Gesture.SAMPLE:
            self.eyedrop(x, y)
            return
        if spec.gesture is Gesture.MARQUEE:
            self._marquee_press(x, y)
            return
        # Painting under pixels in the air would paint beneath them: they
        # come down first, and the selection they land on stays as the mask.
        self.land(keep_selection=True)
        if spec.gesture is Gesture.FILL:
            self._fill(x, y)
        elif spec.gesture is Gesture.REPLACE:
            self._replace(x, y)
        else:
            self._stroke_base = self._stroke = self.surface
            self._anchor = self._last = (x, y)
            self._paint(x, y)

    def drag(self, x: int, y: int, square: bool = False) -> None:
        """The left button is held and the pointer reached ``(x, y)``,
        clamped to the picture; ``square`` with Shift held."""
        if self._stroke is not None:
            self._paint(x, y)
        elif self.floating is not None and self.tool is Tool.SELECT:
            gx, gy = self._grab
            self.floating = replace(self.floating, x=x - gx, y=y - gy)
            self._changed()
        elif self._sweeping:
            self._marquee_drag(x, y, square)

    def release(self, x: int, y: int) -> None:
        """The left button came up on ``(x, y)``."""
        if self._stroke is not None:
            self._paint(x, y)
            stroke = self._stroke
            self._stroke = self._stroke_base = None
            self._step(stroke, stroke_label(self.tool))
        elif self.floating is not None and self.tool is Tool.SELECT:
            self._park_float()
        elif self._sweeping:
            self._sweeping = False
            # A bare click -- a selection that never grew -- is a deselect.
            if self.marquee[2:] == (1, 1):
                self.marquee = None
            self._changed()

    def double_click(self, x: int, y: int) -> None:
        """Double-click with Select: take the whole cell the pixel is in."""
        self.land()
        width, height = self.cell
        surface = self.surface
        left, top = x // width * width, y // height * height
        self.marquee = Rect(
            left,
            top,
            min(width, surface.width - left),
            min(height, surface.height - top),
        )
        self._sweeping = False
        self._changed()
        self._say("Selected the tile.")

    # -- strokes ---------------------------------------------------------------

    def _mask(self, pixels: list[pixel_edit.Coord]) -> list[pixel_edit.Coord]:
        """``pixels`` inside the selection, where there is one: the one rule
        every tool's paint goes through."""
        mask = self.marquee
        if mask is None:
            return pixels
        return [(x, y) for x, y in pixels if mask.contains(x, y)]

    def _paint(self, x: int, y: int) -> None:
        spec = SPEC_BY_TOOL[self.tool]
        if spec.gesture is Gesture.FREEHAND:
            lx, ly = self._last
            self._stroke = self._stroke.filled(
                self._mask(spec.rasterize(lx, ly, x, y)), self.pen
            )
        else:
            ax, ay = self._anchor
            self._stroke = self._stroke_base.filled(
                self._mask(spec.rasterize(ax, ay, x, y)), self.pen
            )
        self._last = (x, y)
        self._changed()

    def _fill(self, x: int, y: int) -> None:
        surface = self.surface
        bounds = None if self.marquee is None else self.marquee.bounds
        self._step(
            surface.filled(pixel_edit.flood_fill(surface, x, y, bounds), self.pen),
            "Fill",
        )

    def _replace(self, x: int, y: int) -> None:
        """Every pixel showing the index under ``(x, y)`` painted with the
        pen, inside the selection where one is up; the click itself may fall
        outside it."""
        surface = self.surface
        if not surface.contains(x, y):
            return
        bounds = None if self.marquee is None else self.marquee.bounds
        matching = pixel_edit.matching(surface, surface.get(x, y), bounds)
        self._step(surface.filled(matching, self.pen), "Replace Color")

    def _step(
        self, surface: PixelSurface, label: str, before: Selection | None = None
    ) -> bool:
        """Make ``surface`` the present as the step ``label``, the present
        page first amended to carry ``before`` -- the selection the step was
        made under, by default the one that stands -- so an undo puts both
        back. No step where neither the surface nor the selection moved."""
        after = self.selection
        stepped = self._history.step(
            surface, label, after if before is None else before, after
        )
        if stepped:
            self._places[self._history.undo_at] = self.place
        self._changed()
        return stepped

    # -- the selection, and pixels in the air ----------------------------------

    def _marquee_press(self, x: int, y: int) -> None:
        held = self.held
        if held is not None and held.contains(x, y):
            # What the drag that follows is undone back to: a marquee, when
            # this press lifts the pixels; the float where it hovered, when
            # it takes hold of one already up.
            self._before = self.selection
            if self.floating is None:
                self._lift()
            self._grab = (x - self.floating.x, y - self.floating.y)
            return
        self.land()
        self._anchor = (x, y)
        self._sweeping = True
        self.marquee = Rect(x, y, 1, 1)
        self._changed()

    def _marquee_drag(self, x: int, y: int, square: bool) -> None:
        ax, ay = self._anchor
        if square:
            # The side is held to the room there is on both axes, so the
            # edge does not cut the square short on one alone.
            surface = self.surface
            across, down = (1 if x >= ax else -1), (1 if y >= ay else -1)
            side = min(
                max(abs(x - ax), abs(y - ay)),
                surface.width - 1 - ax if across > 0 else ax,
                surface.height - 1 - ay if down > 0 else ay,
            )
            x, y = ax + across * side, ay + down * side
        self.marquee = Rect(min(ax, x), min(ay, y), abs(x - ax) + 1, abs(y - ay) + 1)
        self._changed()

    def _lift(self) -> None:
        """Pick the selection's pixels up. Nothing is written until they land."""
        rect = self.marquee
        self.floating = Float(self.surface.region(*rect), rect.x, rect.y, rect)
        self.marquee = None
        self._changed()

    def _park_float(self) -> None:
        """The drag ends with the pixels still in the air: nothing is written,
        and the drag is a step of its own, so an undo puts the float back
        where it hovered before -- or, for the press that lifted it, back
        down as the marquee it was lifted from. A press that never moved the
        pixels is no step: pixels it lifted go back down as that marquee,
        and pixels already in the air stay there."""
        before = self._before
        was = before.floating.rect if before.floating is not None else before.marquee
        if was != self.floating.rect:
            self._step(self.surface, "Move Pixels", before)
            return
        if before.floating is None:
            self.marquee, self.floating = before.marquee, None
        self._changed()

    def land(self, *, keep_selection: bool = False) -> None:
        """Set floating pixels down where they hover: the hole a move owes and
        the pixels over whatever is under them, as one step whose selection
        is the float itself -- so undoing a landing lifts the same pixels back
        up, still owing the same hole."""
        held = self.floating
        if held is None:
            return
        before = self.selection
        landed = self.shown(self.surface)
        self.floating = None
        self.marquee = held.rect if keep_selection else None
        self._step(landed, "Drop Pixels", before)

    def escape(self) -> None:
        """Escape, one step at a time: a stroke under way holds, a float
        lands, any tool but Select gives way to it, and then the selection
        drops."""
        if self._stroke is not None:
            return
        if self.floating is not None:
            self.land()
        elif self.tool is not Tool.SELECT:
            self.set_tool(Tool.SELECT)
        elif self.marquee is not None:
            self.select(None)

    def select_all(self) -> None:
        surface = self.surface
        self.select(Rect(0, 0, surface.width, surface.height))

    def select(self, rect: Rect | None) -> None:
        """Select ``rect`` outright, a float landed first."""
        self.land()
        self.marquee = rect
        self._sweeping = False
        self._changed()

    # -- cut, copy, paste and delete -------------------------------------------

    def selected_region(self) -> Region | None:
        """The pixels the selection holds: the float's, or the marquee's."""
        if self.floating is not None:
            return self.floating.region
        if self.marquee is None:
            return None
        return self.surface.region(*self.marquee)

    def delete(self) -> None:
        """Blank the selection. Floating pixels are simply never set down;
        only the hole a move owed is written -- and the step carries the
        float, so an undo puts the deleted pixels back in the air."""
        held = self.floating
        before = self.selection
        if held is not None:
            surface = self.surface
            if held.source is not None:
                surface = surface.cleared(*held.source)
        elif self.marquee is not None:
            surface = self.surface.cleared(*self.marquee)
        else:
            return
        self.floating = None
        self.marquee = None
        self._step(surface, "Delete Pixels", before)

    def paste(self, region: Region, middle: tuple[int, int]) -> None:
        """Bring ``region`` in as floating pixels, with the Select tool armed
        to drag them: into the selection where one is up of its own size, a
        place already chosen, else centred on ``middle``, inside the picture
        where it fits. A paste is a step: an undo takes the pixels back out
        of the air. An index past the picture's colors raises: the caller
        refuses such a clipboard."""
        surface = self.surface
        if region.pixels and max(region.pixels) >= surface.colors:
            raise ValueError(
                f"the region uses color {max(region.pixels)}; the picture "
                f"holds {surface.colors}"
            )
        held = self.held
        self.land()
        before = self.selection
        if held is not None and held[2:] == (region.width, region.height):
            x, y = held.x, held.y
        else:
            cx, cy = middle
            x = max(0, min(cx - region.width // 2, surface.width - region.width))
            y = max(0, min(cy - region.height // 2, surface.height - region.height))
        self.floating = Float(region, x, y, None)
        self.marquee = None
        self.tool = Tool.SELECT
        self._step(surface, "Paste", before)
        self._say(
            "Pasted: drag the pixels into place; they stay there once deselected."
        )

    # -- transforms ------------------------------------------------------------

    @property
    def can_rotate(self) -> bool:
        held = self.held
        return held is not None and held.width == held.height

    def transform(self, op: Callable[[Region], Region], said: str, label: str) -> None:
        """``op`` on the floating pixels in place, else on the selection's
        pixels as one step."""
        held = self.floating
        if held is not None:
            before = self.selection
            self.floating = replace(held, region=op(held.region))
            self._step(self.surface, label, before)
            self._say(f"{said} the floating pixels.")
            return
        rect = self.marquee
        if rect is None:
            return
        region = op(self.surface.region(*rect))
        if self._step(self.surface.blitted(region, rect.x, rect.y), label):
            self._say(f"{said} the selection.")

    def flip_horizontal(self) -> None:
        self.transform(Region.flipped_h, "Flipped", "Flip Horizontally")

    def flip_vertical(self) -> None:
        self.transform(Region.flipped_v, "Flipped", "Flip Vertically")

    def rotate_right(self) -> None:
        self._rotate(Region.rotated_cw, "Rotate Right")

    def rotate_left(self) -> None:
        self._rotate(Region.rotated_ccw, "Rotate Left")

    def _rotate(self, op: Callable[[Region], Region], label: str) -> None:
        """A quarter turn in place, which only a square has; any other
        selection is told so."""
        if self.can_rotate:
            self.transform(op, "Rotated", label)
        elif self.held is not None:
            self._say("Only a square selection rotates in place.")

    # -- history ---------------------------------------------------------------

    def undo(self) -> None:
        self._walk(back=True)

    def redo(self) -> None:
        self._walk(back=False)

    def _walk(self, *, back: bool) -> None:
        """Step the history, carrying the selection both ways: the page
        stepped off records what stands now, for the walk back, and the page
        stepped onto puts its own back -- a float included, since one writes
        nothing until it lands."""
        if self._stroke is not None:
            return
        label = self._history.walk(back, self.selection)
        if label is None:
            return
        restored = self._history.page.selection
        self.marquee, self.floating = restored.marquee, restored.floating
        self._sweeping = False
        self._changed()
        self._say(f"{walked(back, label)}.")
