"""What the Tilemap Editor's gestures mean on the layer being edited: the
tools, the hand, the selection, the stroke, the fill, the clipboard and the
flips.

:class:`Tools` is handed cells, never pixels or events: a press, a drag, a
release, a right click, a right drag's box, a key's meaning. It reads and
changes the layer through a :class:`Surface` -- the words, the picture
shown before a commit, and a commit as one undo step -- and tells the window
what to say, what the attribute controls should read, and that its marks
moved. With no surface, the layered view, every tool is inert.

- **The tool** is one of :data:`TOOL_SPECS`, the rail's order. Select
  holds no hand and the others no selection: choosing Select puts the hand
  down, choosing another clears the selection, and taking a stamp in hand
  under Select chooses the Pencil. Escape or a right click on nothing puts
  the hand down and goes back to Select. A hand put down is remembered, and
  choosing another tool with nothing in hand takes it back.
- **The hand** is a :class:`~shiny_egg.tilemap_stamps.Stamp`. Under the
  Pencil a click lays it and it stays; a drag paints a stroke, shown as it
  goes and committed as one step on release. The Fill lays it as a pattern
  over the cells joined to the one clicked that hold its word, the Replace
  over every cell that holds it.
- **The clipboard** is :attr:`Tools.clipboard`, a stamp in memory. A
  :class:`SystemClipboard` port, where the window gives one, puts each copy
  on the system clipboard too and retires the stamp once anything else is
  copied after it: a paste then lands nothing and says so.
- **The right button** picks up the word under the pointer, or a right drag
  grabs a rectangle as a stamp; Alt and a click is the pick's spelling.
- **The selection**, under Select, is one rectangle of cells: a click
  selects one, a drag sweeps one clamped to the layer, a click away clears
  it.
- **The controls** act on the hand where there is one, and on the
  selection's words as one step where there is not; a drag over the palette
  rows is shown as a stroke is and is one step on release.
- **A layer of bare cells** (:attr:`Surface.attributes` false: a Mode 7
  map, a character a cell) has no palette, priority or flips: the controls
  and the flips do nothing there, and the hand, the one remembered and the
  clipboard are dropped as the tools move between it and a layer of words,
  their values meaning other things on each.

``docs/editor/tilemap-editor.md`` is the design. Qt-free.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from shiny_egg.tilemap_stamps import (
    Cell,
    Stamp,
    attributes,
    flagged_words,
    flipped,
    flipped_words,
    mirrored,
    mirrored_words,
    recolored_words,
    with_flag,
    with_palette,
)
from shiny_egg.tiles import H_FLIP, TILE_NUMBER, V_FLIP
from shiny_egg.wording import quantity

PAINT = "Paint Tiles"
FILL = "Fill Tiles"
REPLACE = "Replace Tiles"
PASTE = "Paste Tiles"
FLIP = "Flip Tiles"
DELETE = "Delete Tiles"
CUT = "Cut Tiles"
EDIT = "Edit Tiles"
INERT = (
    "All layers together are for viewing only: press Ctrl+1, Ctrl+2 or Ctrl+3 "
    "to edit one."
)
NOTHING_IN_HAND = (
    "Pick a tile first: click one in the picker or right-click one on the tilemap."
)
#: Said for a paste once something else was copied since the tiles were.
NO_TILES = "The clipboard holds no tiles to paste."


class Tool(Enum):
    """The tools, in the rail's order."""

    SELECT = "select"
    PENCIL = "pencil"
    FILL = "fill"
    REPLACE = "replace"


@dataclass(frozen=True)
class ToolSpec:
    """One tool as the rail shows it: its name, its tip and its key."""

    tool: Tool
    label: str
    tip: str
    key: str


TOOL_SPECS: tuple[ToolSpec, ...] = (
    ToolSpec(
        Tool.SELECT,
        "Select",
        "Click a cell or drag a rectangle to select it.",
        "1",
    ),
    ToolSpec(
        Tool.PENCIL,
        "Pencil",
        "Click or drag to place the picked tiles.",
        "2",
    ),
    ToolSpec(
        Tool.FILL,
        "Fill",
        "Fill the area of matching tiles around the cell you click.",
        "3",
    ),
    ToolSpec(
        Tool.REPLACE,
        "Replace",
        "Replace every tile on the layer that matches the one you click.",
        "4",
    ),
)


@dataclass(frozen=True)
class Box:
    """A rectangle of cells."""

    left: int
    top: int
    width: int
    height: int

    @classmethod
    def between(cls, a: Cell, b: Cell) -> Box:
        """The rectangle with ``a`` and ``b`` at opposite corners."""
        left, right = sorted((a[0], b[0]))
        top, bottom = sorted((a[1], b[1]))
        return cls(left, top, right - left + 1, bottom - top + 1)

    @property
    def corner(self) -> Cell:
        return self.left, self.top

    @property
    def count(self) -> int:
        return self.width * self.height

    def cells(self) -> Iterator[Cell]:
        for y in range(self.top, self.top + self.height):
            for x in range(self.left, self.left + self.width):
                yield x, y


class Surface(Protocol):
    """The layer the tools edit."""

    @property
    def size(self) -> tuple[int, int]:
        """Cells wide by tall."""

    @property
    def attributes(self) -> bool:
        """Whether a cell is a word with a palette, priority and flips, or
        a bare character (a Mode 7 map's)."""

    @property
    def blank(self) -> int:
        """The word Cut and Delete leave in a cell."""

    def word(self, cell: Cell) -> int: ...

    def show(self, words: Mapping[Cell, int]) -> None:
        """Draw ``words`` before they are committed: a stroke under way."""

    def commit(self, words: Mapping[Cell, int], label: str) -> bool:
        """Make ``words`` the file's, as one undo step called ``label``;
        ``False`` where the file refuses them, having said why."""

    def restore(self) -> None:
        """Draw the file as it reads again, dropping what :meth:`show` drew."""


class SystemClipboard(Protocol):
    """The system clipboard as the tools see it."""

    def copied(self, box: Box) -> None:
        """``box`` of the layer edited was just copied: put what stands for
        it on the system clipboard."""

    def current(self) -> bool:
        """Whether the system clipboard still holds the last copy put."""


class Tools:
    """The gestures over one layer at a time. ``say`` takes a sentence for
    the status line, ``describe`` the word the attribute controls should
    read, and ``changed`` hears that a mark moved: the hand, its ghost, the
    selection or a right drag's box. ``system``, where given, is told of
    each copy and asked before a paste."""

    def __init__(
        self,
        say: Callable[[str], None],
        describe: Callable[[int], None],
        changed: Callable[[], None],
        system: SystemClipboard | None = None,
    ) -> None:
        self._system = system
        self._say = say
        self._describe = describe
        self._changed = changed
        self.surface: Surface | None = None
        self.tool = Tool.SELECT
        self.hand: Stamp | None = None
        #: The hand last put down, taken back by choosing a tool that lays.
        self.remembered: Stamp | None = None
        self.selection: Box | None = None
        self.clipboard: Stamp | None = None
        #: The cell under the pointer, on the layer; ``None`` off it.
        self.pointer: Cell | None = None
        #: A right drag's box while it is under way.
        self.grabbing: Box | None = None
        self._anchor: Cell | None = None
        self._stroke: dict[Cell, int] | None = None
        #: The selection's words before a palette drag under way: its stroke
        #: is ``_stroke``, the selection recolored.
        self._recoloring: dict[Cell, int] | None = None

    # -- the tool --------------------------------------------------------------

    def set_tool(self, tool: Tool) -> None:
        """Choose ``tool``: Select puts the hand down, another clears the
        selection and takes back the hand remembered where none is held; a
        stroke or a sweep under way is dropped."""
        self._drop_stroke()
        self._anchor = None
        self.tool = tool
        if tool is Tool.SELECT:
            self._remember()
        else:
            self.selection = None
            if self.hand is None and self.remembered is not None:
                self.hand = self.remembered
                self._describe(attributes(self.hand.words))
        self._changed()

    # -- the layer -------------------------------------------------------------

    def set_surface(self, surface: Surface | None) -> None:
        """Edit ``surface`` from now on, or nothing. A stroke under way is
        dropped and the selection put down, its cells being another
        layer's; the hand, the one remembered and the clipboard stay."""
        self._drop_stroke()
        if (
            surface is not None
            and self.surface is not None
            and surface.attributes != self.surface.attributes
        ):
            self.hand = self.remembered = self.clipboard = None
        self.surface = surface
        self.selection = None
        self._anchor = None
        self.grabbing = None
        self.pointer = None
        self._changed()

    def redrawn(self, surface: Surface) -> None:
        """The layer edited drawn again as ``surface``, over a VRAM built
        again: the same cells, so the selection and a stroke under way carry
        on over it, the stroke shown on it again."""
        if (surface.size, surface.attributes) != (
            self.surface.size,
            self.surface.attributes,
        ):
            raise ValueError("a layer drawn again has the cells it had")
        self.surface = surface
        if self._stroke:
            surface.show(self._stroke)
        self._changed()

    def holds(self, cell: Cell | None) -> bool:
        if cell is None or self.surface is None:
            return False
        wide, tall = self.surface.size
        return 0 <= cell[0] < wide and 0 <= cell[1] < tall

    def _clamped(self, cell: Cell) -> Cell:
        wide, tall = self.surface.size
        return min(max(cell[0], 0), wide - 1), min(max(cell[1], 0), tall - 1)

    def _inert(self) -> bool:
        if self.surface is None:
            self._say(INERT)
            return True
        return False

    # -- the pointer -----------------------------------------------------------

    def hover(self, cell: Cell | None) -> None:
        """The pointer is over ``cell``, or off the layer."""
        cell = cell if self.holds(cell) else None
        if cell != self.pointer:
            self.pointer = cell
            if self.hand is not None:
                self._changed()

    @property
    def ghost(self) -> Cell | None:
        """Where the hand would land: its top-left corner's cell."""
        return self.pointer if self.hand is not None else None

    # -- the left button ---------------------------------------------------------

    def press(self, cell: Cell | None, alt: bool = False) -> None:
        """A left press on ``cell``, or away from the layer; with ``alt``,
        the right button's pick."""
        if self._inert():
            return
        if alt:
            if self.holds(cell):
                self.pick(cell)
            return
        if self.tool is not Tool.SELECT:
            if not self.holds(cell):
                return
            if self.hand is None:
                self._say(NOTHING_IN_HAND)
            elif self.tool is Tool.PENCIL:
                self._stroke = {}
                self._paint(cell)
            else:
                self._fill(cell, joined=self.tool is Tool.FILL)
            return
        if not self.holds(cell):
            self._select(None)
            return
        self._anchor = cell
        self._select(Box.between(cell, cell))

    def drag(self, cell: Cell) -> None:
        """The pressed pointer moved on to ``cell``, which may be off the
        layer."""
        if self._stroke is not None:
            if self.holds(cell):
                self._paint(cell)
            return
        if self._anchor is not None:
            self._select(Box.between(self._anchor, self._clamped(cell)))

    def release(self) -> None:
        """The left button came up: a stroke is committed whole, a sweep
        said."""
        if self._stroke is not None:
            stroke, self._stroke = self._stroke, None
            if stroke:
                self.surface.commit(stroke, PAINT)
            return
        if self._anchor is not None:
            self._anchor = None
            self._say_selected()

    def _paint(self, cell: Cell) -> None:
        placed = {
            at: word
            for at, word in self.hand.placed(cell).items()
            if self.holds(at) and self.surface.word(at) != word
        }
        if placed:
            self._stroke.update(placed)
            self.surface.show(placed)

    def _fill(self, cell: Cell, *, joined: bool) -> None:
        """Lay the hand as a pattern from ``cell`` over the cells holding its
        word: those joined to it, or every one."""
        target = self.surface.word(cell)
        cells = self._joined(cell, target) if joined else self._holding(target)
        words = {}
        for at in cells:
            word = self.hand.tiled(cell, at)
            if self.surface.word(at) != word:
                words[at] = word
        if words and not self.surface.commit(words, FILL if joined else REPLACE):
            return
        done = "Filled" if joined else "Replaced"
        self._say(f"{done} {quantity(len(words), 'cell')}.")

    def _joined(self, start: Cell, target: int) -> set[Cell]:
        """The cells holding ``target`` reached from ``start`` across
        edges."""
        found = {start}
        waiting = [start]
        while waiting:
            x, y = waiting.pop()
            for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if (
                    near not in found
                    and self.holds(near)
                    and self.surface.word(near) == target
                ):
                    found.add(near)
                    waiting.append(near)
        return found

    def _holding(self, target: int) -> list[Cell]:
        wide, tall = self.surface.size
        return [
            (x, y)
            for y in range(tall)
            for x in range(wide)
            if self.surface.word((x, y)) == target
        ]

    def _drop_stroke(self) -> None:
        self._recoloring = None
        if self._stroke is not None:
            self._stroke = None
            self.surface.restore()

    # -- the right button --------------------------------------------------------

    def right_click(self, cell: Cell | None) -> None:
        """The eyedropper: pick up the word under the pointer, or put the
        hand down over nothing."""
        if self._inert():
            return
        if self.holds(cell):
            self.pick(cell)
        else:
            self.put_down()

    def grab_moved(self, start: Cell, reached: Cell) -> None:
        """A right drag from ``start`` has reached ``reached``: the box it
        would grab, clamped to the layer."""
        if self.surface is None:
            return
        self.grabbing = Box.between(self._clamped(start), self._clamped(reached))
        self._changed()

    def grab(self, start: Cell, reached: Cell) -> None:
        """A right drag ended: the rectangle it swept, clamped to the layer,
        in hand, or the pick it started as where it covers one cell."""
        self.grabbing = None
        if self._inert():
            return
        box = Box.between(self._clamped(start), self._clamped(reached))
        if box.count == 1:
            self.pick(box.corner)
            return
        self.arm(
            Stamp.taken(self.surface.word, box.left, box.top, box.width, box.height)
        )
        self._say(f"Picked up {box.width}×{box.height} cells.")

    def pick(self, cell: Cell) -> None:
        word = self.surface.word(cell)
        self.arm(Stamp.single(word))
        what = (
            f"tile ${word & TILE_NUMBER:03X}"
            if self.surface.attributes
            else f"tile ${word:02X}"
        )
        self._say(f"Picked up {what} from cell {cell[0]}, {cell[1]}.")

    # -- the hand ------------------------------------------------------------------

    def arm(self, stamp: Stamp) -> None:
        """Take ``stamp`` in hand: the selection goes down, the controls read
        it, and Select gives way to the Pencil."""
        self._drop_stroke()
        if self.tool is Tool.SELECT:
            self.tool = Tool.PENCIL
        self.hand = stamp
        self.selection = None
        self._anchor = None
        self._describe(attributes(stamp.words))
        self._changed()

    def put_down(self) -> None:
        """Put down the hand, and a stroke under way with it, and go back to
        Select."""
        self._drop_stroke()
        if self.hand is not None or self.tool is not Tool.SELECT:
            self._remember()
            self.tool = Tool.SELECT
            self._changed()

    def _remember(self) -> None:
        """Put the hand down, remembered."""
        if self.hand is not None:
            self.remembered = self.hand
            self.hand = None

    def escape(self) -> None:
        """Escape: under any tool but Select, the hand put down and Select
        chosen; under Select, the selection put down."""
        if self.tool is not Tool.SELECT:
            self.put_down()
        else:
            self._select(None)

    def _rearm(self, stamp: Stamp) -> None:
        self.hand = stamp
        self._describe(attributes(stamp.words))
        self._changed()

    # -- the controls ----------------------------------------------------------------

    def _bare(self) -> bool:
        """Whether the layer edited has no attributes to change."""
        return self.surface is not None and not self.surface.attributes

    def palette_changed(self, row: int) -> None:
        """The palette row control moved: set on every word in hand, or on
        the selection's."""
        if self._bare():
            return
        if self.hand is not None:
            self._rearm(with_palette(self.hand, row))
        elif self._recoloring is not None:
            self._stroke = recolored_words(self._recoloring, row)
            self.surface.show(self._stroke)
        elif self.surface is not None and self.selection is not None:
            self._commit_selection(recolored_words(self._held(), row), EDIT)

    def palette_drag_began(self) -> None:
        """A press on the palette rows: with the selection's words under the
        controls, the rows asked for until :meth:`palette_drag_ended` are
        shown as a stroke is."""
        if (
            self.hand is None
            and self.surface is not None
            and self.surface.attributes
            and self.selection is not None
        ):
            self._drop_stroke()
            self._recoloring = self._held()
            self._stroke = {}

    def palette_drag_ended(self) -> None:
        """The press on the palette rows came up: the selection recolored is
        one step, none where it ends on the words it began with."""
        before = self._recoloring
        if before is None:
            return
        stroke, self._stroke, self._recoloring = self._stroke, None, None
        changed = {at: word for at, word in stroke.items() if before[at] != word}
        if changed:
            self._commit_selection(changed, EDIT)
        elif stroke:
            self.surface.restore()

    def flag_changed(self, flag: int, on: bool) -> None:
        """A flag control was checked or unchecked. In hand, a flip mirrors the
        stamp as a picture and the priority is set on every word; over a
        selection, the flag is set on each word."""
        if self._bare():
            return
        if self.hand is not None:
            if flag in (H_FLIP, V_FLIP):
                self._rearm(mirrored(self.hand, flag == H_FLIP, flag == V_FLIP))
            else:
                self._rearm(with_flag(self.hand, flag, on))
        elif self.surface is not None and self.selection is not None:
            self._commit_selection(flagged_words(self._held(), flag, on), EDIT)

    # -- the selection ---------------------------------------------------------------

    def select(self, box: Box | None) -> None:
        """Make ``box`` the selection, as an undo puts it back: a selection
        brings Select back, the hand put down."""
        if box is not None and self.tool is not Tool.SELECT:
            self.put_down()
        self._select(box)

    def select_all(self) -> None:
        """The whole layer as the selection, by :meth:`select`, said as a
        swept one is."""
        if self._inert():
            return
        wide, tall = self.surface.size
        self.select(Box(0, 0, wide, tall))
        self._say_selected()

    def _select(self, box: Box | None) -> None:
        if box == self.selection:
            return
        self.selection = box
        if box is not None and self.hand is None:
            self._describe(attributes(self._held().values()))
        self._changed()

    def _held(self) -> dict[Cell, int]:
        return {cell: self.surface.word(cell) for cell in self.selection.cells()}

    def _say_selected(self) -> None:
        box = self.selection
        if box is not None:
            self._say(
                f"Selected {box.width}×{box.height} cells from {box.left}, "
                f"{box.top} ({quantity(box.count, 'cell')})."
            )

    def _commit_selection(self, words: Mapping[Cell, int], label: str) -> bool:
        made = self.surface.commit(words, label)
        self._describe(attributes(self._held().values()))
        return made

    # -- the keys ----------------------------------------------------------------------

    def flip(self, x: bool = False, y: bool = False, mirror: bool = True) -> None:
        """H or V, mirroring the hand or the selection as one picture; with
        Shift (not ``mirror``), each word's bit toggled where it stands.
        Nothing on a layer of bare cells, which cannot flip a character."""
        if self._inert() or self._bare():
            return
        if self.hand is not None:
            change = mirrored if mirror else flipped
            self._rearm(change(self.hand, x, y))
            return
        if self.selection is None:
            return
        change_words = mirrored_words if mirror else flipped_words
        self._commit_selection(change_words(self._held(), x, y), FLIP)

    def copy(self) -> None:
        if self._inert() or self.selection is None:
            return
        box = self.selection
        self.clipboard = Stamp.taken(
            self.surface.word, box.left, box.top, box.width, box.height
        )
        if self._system is not None:
            self._system.copied(box)
        self._say(f"Copied {quantity(box.count, 'cell')}.")

    def cut(self) -> None:
        if self._inert() or self.selection is None:
            return
        self.copy()
        if self._blank(CUT):
            self._say(f"Cut {quantity(self.selection.count, 'cell')}.")

    def delete(self) -> None:
        """Blank the selection to the surface's blank word."""
        if self._inert() or self.selection is None:
            return
        self._blank(DELETE)

    def _blank(self, label: str) -> bool:
        blank = self.surface.blank
        return self._commit_selection(
            dict.fromkeys(self.selection.cells(), blank), label
        )

    def paste(self, middle: Cell) -> None:
        """Land the clipboard at the selection's corner, else under the
        pointer, else centered on ``middle`` and kept inside the layer, as
        one step; select what landed and say what fell off the edge. Each
        corner is a cell of the layer, so something always lands. Nothing
        lands, said, where the system clipboard holds another copy since."""
        if self._inert():
            return
        if self._system is not None and not self._system.current():
            self._say(NO_TILES)
            return
        if self.clipboard is None:
            return
        held = self.clipboard
        self.put_down()
        if self.selection is not None:
            corner = self.selection.corner
        elif self.pointer is not None:
            corner = self.pointer
        else:
            wide, tall = self.surface.size
            corner = (
                max(min(middle[0] - held.width // 2, wide - held.width), 0),
                max(min(middle[1] - held.height // 2, tall - held.height), 0),
            )
        words = {at: word for at, word in held.placed(corner).items() if self.holds(at)}
        if not self.surface.commit(words, PASTE):
            return
        right = max(x for x, _ in words)
        bottom = max(y for _, y in words)
        self.selection = None
        self._select(Box.between(corner, (right, bottom)))
        short = held.count - len(words)
        if short:
            self._say(
                f"Pasted {len(words):,} of {quantity(held.count, 'cell')}: "
                f"{short:,} fell off the edge."
            )
        else:
            self._say(f"Pasted {quantity(held.count, 'cell')}.")
