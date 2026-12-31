"""A tilemap session of the editor window: the tilemaps on BG1, BG2 and BG3
of a screen, their slots, their drawing and their document, and the layer
on view in either mode.

Opened on an :class:`~shiny_egg.tilemap_layers.EditRequest`
(:meth:`TilemapSession.open`), under the screen and colors the window
asking draws it with: the file fills its layer's slot and the screen's
files on the other layers fill theirs
(:func:`~shiny_egg.tilemap_layers.slots_for`); each slot's box offers the
files some screen places on its layer, found off the UI thread
(:func:`~shiny_egg.tilemap_layers.offers`). Each slot is drawn over its own
scene's VRAM, built once off the UI thread and kept by file and scene until
the graphics move; the drawing itself is a
:class:`~shiny_egg.tilemap_layers.LayerPicture`, repainted a cell at a time.

**The VRAM draws the paint.** Built from the workspace, it is the base a
rebuild starts from. While Pixels mode holds unsaved paint, the window hands
it here as whole pictures (:meth:`TilemapSession.set_painted`) and every
slot is built again over the workspace's view with those pictures read as
Save would leave them (:class:`~shiny_egg.graphics.WithPictures`), so each
layer, the picker and the layers together draw it exactly as a save would.

**The document is the window's own**
(:class:`shiny_egg.tilemap_edit.TilemapDocument`), its history ticked by the
session's clock, which the pixel history shares. Pixels mode paints the
layer on view as an :class:`~shiny_egg.pixel_documents.AreaDocument` read
from the words as they stand (:meth:`TilemapSession.read_area`); a Tiles
copy reads its pixels so (:meth:`TilemapSession.pixels_of`).

**A tilemap in code** (:mod:`shiny_egg.code_tilemaps`) is held as a file
keyed by its :attr:`~shiny_egg.code_tilemaps.InCode.key`, its bytes its box
laid as a tilemap (:func:`~shiny_egg.tilemaps.tilemap_data`): a commit
changes every cell of a tile word (:func:`~shiny_egg.code_tilemaps.spread`),
one :func:`~shiny_egg.code_tilemaps.unlaid` refuses is said and not made, and
Save stages its words in its table file
(:func:`~shiny_egg.code_tilemaps.set_words`, one step of the project's
history), which is what the window's save writes.

``docs/editor/tilemap-editor.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING

from shiny_egg import (
    code_tilemaps,
    graphics,
    image_import_tilemap,
    layer_area,
    tilemaps,
    title_tiles,
)
from shiny_egg.asset_preview import Held, held_graphics
from shiny_egg.code_tilemaps import EDIT_STEP, CodeTilemapError, Declared
from shiny_egg.graphics import GraphicsError, GraphicsFile, WithPictures
from shiny_egg.graphics_source import VramFiles
from shiny_egg.history import Clock, walked
from shiny_egg.layer_area import LayerArea
from shiny_egg.pixel_documents import AreaDocument
from shiny_egg.pixel_edit import Region
from shiny_egg.raster import colors
from shiny_egg.tilemap_catalog import Scene, TilemapFile
from shiny_egg.tilemap_edit import TilemapDocument
from shiny_egg.tilemap_layers import (
    LAYERS,
    EditRequest,
    LayerPicture,
    Slot,
    offers,
    pictures_layered,
    retitled_slot,
    slots_for,
)
from shiny_egg.tilemap_rows import AUTOMATIC, PaletteChoice, offer_palettes, screen_text
from shiny_egg.tilemap_stamps import Cell
from shiny_egg.tilemap_tools import Box
from shiny_egg.tilemaps import Sources, tilemap_data
from shiny_egg.ui.files_window import REFUSALS
from shiny_egg.ui.messages import failure_text
from shiny_egg.ui.reader import Reader
from shiny_egg.ui.render import raster_to_image
from shiny_egg.ui.tile_sheet import fill_palette_picker
from shiny_egg.ui.tiles_pane import LayerSurface
from shiny_egg.workspace import Reads, WorkspaceView

if TYPE_CHECKING:
    from shiny_egg.ui.editor_window import EditorWindow

#: Said when a file edited here changed elsewhere and was read again, so its
#: steps no longer hold.
STARTED_OVER = (
    "A tilemap open here changed outside this window: it was read again, and "
    "its undo history cleared."
)
#: Said when a file the window's undo held steps of left the slots.
CLOSED_OVER = "A tilemap was taken off the layers: its undo history was cleared."
#: Said when files with unsaved edits here changed elsewhere.
CHANGED_KEPT = (
    "{names} changed outside this window: your edits here are kept, and saving "
    "overwrites the outside change."
)
#: Said on BG2's and BG3's boxes while a Mode 7 map is on BG1.
MODE7_ALONE = (
    "Mode 7 has only one layer, BG1. Pick None or another tilemap on BG1 to "
    "use this layer."
)
#: Said where the layer's graphics files cannot be read.
PIXELS_UNREAD = "BG{layer}'s graphics cannot be read: {reason}"
#: Said in Pixels mode for a press on the layers together.
NO_PAINT_TOGETHER = (
    "All layers together are for viewing only: press Ctrl+1, Ctrl+2 or Ctrl+3 "
    "to paint one."
)
#: The view of the three layers together.
TOGETHER = 4
VIEW_NAMES = {1: "BG1", 2: "BG2", 3: "BG3", TOGETHER: "All"}
NONE = "None"
EMPTY = "No tilemap is on BG{layer}: pick one in its box above."
NOTHING = "No tilemap is on any layer: pick one in a box above."
DRAWING = "Drawing the layers..."
UNDRAWN = "The layers cannot be drawn: {reason}"
UNOFFERED = "The tilemaps each layer can show could not be found: {reason}"
TOGETHER_LINE = "All layers, BG1 over BG2 over BG3 by priority, for viewing only."
#: Why the layer on view cannot take an imported picture now
#: (:meth:`TilemapSession.import_ready`).
IMPORT_TOGETHER = (
    "All layers together are for viewing only: press Ctrl+1, Ctrl+2 or Ctrl+3 "
    "to import into one."
)
IMPORT_MODE7 = "A picture cannot be imported into a Mode 7 map."
IMPORT_DRAWING = "BG{layer} is being drawn again: import once it is drawn."
IMPORT_PIXELS = "Pictures are imported in Tiles: press E to switch to it."


def _slot_text(slot: Slot) -> str:
    return f"{slot.file.name}: {screen_text(slot.scene)}"


class TilemapSession:
    """The window's tilemaps, their drawing and their document, while a
    tilemap is open (:attr:`open`)."""

    def __init__(self, window: EditorWindow) -> None:
        self._window = window
        self._offerer = Reader(window)
        self._drawer = Reader(window)
        self.reset()

    def reset(self) -> None:
        """Nothing open: no slot, no drawing, a document and a clock of its
        own."""
        self.clock = Clock()
        self.known: Sources | None = None
        #: Each layer's slot, and the layer the colors are chosen for.
        self.slots: dict[int, Slot | None] = dict.fromkeys(LAYERS)
        #: The file of each path the document holds.
        self._files: dict[Path, TilemapFile] = {}
        self._primary: int | None = None
        self.offered: dict[int, tuple[Slot, ...]] = {}
        #: Each slot box's rows after None.
        self._listed: dict[int, list[Slot]] = {}
        #: Each slot's VRAM, by file and scene, while the graphics stand: as
        #: the workspace reads them, and with the paint handed in.
        self._vrams: dict[tuple[Path, Scene], bytes] = {}
        self._painted: dict[GraphicsFile, bytes] = {}
        self._painted_vrams: dict[tuple[Path, Scene], bytes] = {}
        #: The characters the picker offers on each slot's layer
        #: (:func:`tilemaps.offered_characters`), found with its VRAM and
        #: dropped with it.
        self._characters_offered: dict[tuple[Path, Scene], frozenset[int] | None] = {}
        #: Where each scene's load puts each graphics file, and each file's
        #: bytes as the layers are drawn over them, kept as the VRAM is.
        self._vram_files: dict[
            Scene, tuple[VramFiles, Callable[[GraphicsFile], bytes]]
        ] = {}
        #: What the VRAM kept was built over beyond the tilemaps: the
        #: overlay's graphics stamps, and the graphics staged.
        self._graphics: dict | None = None
        self._held_graphics: Held | None = None
        self.pictures: dict[int, LayerPicture] = {}
        #: The layers whose picture is drawn over a VRAM being built again:
        #: kept on view, words and all, until the new one lands.
        self._stale: set[int] = set()
        #: The layer Pixels last read and the words it read it with, while
        #: it takes paint.
        self._pixels_read: tuple[int, bytes] | None = None
        self.view = 1
        self.chosen = AUTOMATIC
        self.choices: list[PaletteChoice] = []
        #: The choice the layers are drawn under, and its CGRAM.
        self.choice: PaletteChoice | None = None
        self.cgram: bytes | None = None
        self._problem = ""
        #: The open document and its undo, over the layer on view and the
        #: selection.
        self.document: TilemapDocument[tuple[int, Box | None]] = TilemapDocument(
            (1, None), self.clock
        )

    @property
    def open(self) -> bool:
        return self.known is not None

    def leave(self) -> None:
        """Drop the readings asked for."""
        self._offerer.forget()
        self._drawer.forget()

    def close_readers(self) -> None:
        self._offerer.close()
        self._drawer.close()

    @property
    def busy(self) -> bool:
        """A reading asked for has not landed yet."""
        return self._offerer.reading or self._drawer.reading

    # -- the workspace ---------------------------------------------------------

    def heard(self) -> None:
        """The workspace changed, not by the window's own Save: each open
        file compared with its base (:meth:`look_underneath`), the title's
        tile slots followed (:meth:`follow_title`), and the VRAM built again
        where the graphics staged moved."""
        self.look_underneath()
        if self.follow_title():
            return
        if (
            self._held_graphics is not None
            and held_graphics(self._window.workspace.view()) != self._held_graphics
        ):
            self.redraw()

    def follow_title(self) -> bool:
        """Where the title's tile slots or the features moved, every slot
        and the sources take the title's scenes as they now load
        (:func:`tilemaps.retitled`), the offers are found again and every
        layer is drawn again. Whether they moved."""
        known = self.known
        view = self._window.workspace.view()
        try:
            title = title_tiles.loads_in(view, known.graphics)
        except ValueError as error:
            self._window.say(UNDRAWN.format(reason=error))
            return False
        if title == known.title:
            return False
        self.known = tilemaps.retitled(known, title)
        self.slots = {
            layer: None if slot is None else retitled_slot(slot, title)
            for layer, slot in self.slots.items()
        }
        self._files = {
            slot.file.relative: slot.file for slot in self.slots.values() if slot
        }
        if self._primary is not None:
            self._offer()
        self.redraw()
        return True

    def look_underneath(self) -> None:
        """A file the workspace no longer reads as its base: read again and
        drawn where it has no unsaved edits, the history started over where
        it held steps of it; kept over the new base where it has, and
        said."""
        found = self.document.underneath(self._read)
        self.sync_layers(found.read)
        if found.started_over:
            self._window.say(STARTED_OVER)
        if found.kept:
            self._window.say(
                CHANGED_KEPT.format(names=", ".join(self.names(found.kept)))
            )
        if found.read or found.kept:
            self._window.sync_actions()

    def activated(self) -> None:
        """The window came back: graphics files moved outside draw again."""
        if self._graphics is not None:
            if graphics.stamps(self._window.project) != self._graphics:
                self.redraw()

    def _read(self, path: Path) -> bytes:
        """The file the document holds at ``path`` as the workspace reads
        it: a tilemap in code's box laid as a tilemap."""
        return tilemap_data(self._window.workspace, self._files[path])

    def redraw(self) -> None:
        """The graphics moved: every VRAM kept dropped, and the filled slots
        built again off the UI thread over the document as it stands."""
        self._graphics = None
        self._held_graphics = None
        self._vrams = {}
        self._painted_vrams = {}
        self._characters_offered = {}
        self._vram_files = {}
        self._stale = set(self.pictures)
        self._draw()

    def graphics_saved(self) -> None:
        """The window's Save wrote the paint: it is the graphics now, and
        every slot is built again over them."""
        self._painted = {}
        self.redraw()

    def set_painted(self, painted: Mapping[GraphicsFile, bytes]) -> None:
        """Draw every layer with ``painted``, each file's picture with the
        unsaved paint in it, built again where it moved."""
        painted = dict(painted)
        if painted == self._painted:
            return
        self._painted = painted
        self._painted_vrams = {}
        self._vram_files = {}
        self._stale = set(self.pictures)
        self._draw()

    def _reads(self, view: WorkspaceView) -> Reads:
        """What the layers are drawn over: ``view``, with the paint."""
        return WithPictures(view, self._painted) if self._painted else view

    # -- opening ---------------------------------------------------------------

    def open_on(self, request: EditRequest, before: Callable[[], None]) -> bool:
        """Edit ``request``'s file: its slot and the screen's other layers
        filled, its layer shown, its colors picked. Files the new slots
        still hold keep their edits; an unsaved file they drop is asked
        about first, and Cancel (``False``) leaves the session as it is.
        ``before`` runs once it goes on."""
        slot = request.slot
        workspace = self._window.workspace
        slots: dict[int, Slot | None] = dict.fromkeys(LAYERS)
        slots.update(
            slots_for(
                slot,
                request.known,
                lambda file: len(workspace.read_file(file.relative)) == file.size,
            )
        )
        if not self._settle_leaving(slots):
            return False
        before()
        self.known = request.known
        self._vram_files = {}
        self.chosen = request.chosen
        self._hold(slots)
        self._primary = slot.layer
        self.pictures = {}
        self._stale = set()
        self.view = slot.layer
        self._window.tiles.tools.put_down()
        self._window.follower.read()
        self.choose_colors()
        self._offer()
        self._draw()
        return True

    def _offer(self) -> None:
        """Find what each slot offers, off the UI thread."""
        known, view = self.known, self._window.workspace.view()
        scene = self.slots[self._primary].scene
        self.fill_slots()

        def readable(file: TilemapFile) -> bool:
            return len(view.read_file(file.relative)) == file.size

        self._offerer.ask(
            lambda: offers(known, scene, readable),
            self._offered,
            lambda error: self._window.say(
                UNOFFERED.format(reason=failure_text(error, REFUSALS))
            ),
        )

    def _offered(self, found: dict[int, tuple[Slot, ...]]) -> None:
        self.offered = found
        self.fill_slots()

    def fill_slots(self) -> None:
        """Each slot's box: None, then what it offers under its files'
        groups, the slot's own first where it is not among them; with a
        Mode 7 map shown, the other layers' boxes off, saying why."""
        mode7 = next(
            (one for one in self.slots.values() if one is not None and one.shown.mode7),
            None,
        )
        for layer, box in self._window.slot_boxes.items():
            held = self.slots[layer]
            offered = list(self.offered.get(layer, ()))
            if held is not None and held not in offered:
                offered.insert(0, held)
            self._listed[layer] = offered
            box.blockSignals(True)
            box.clear()
            # Each row's data is its place in the list: Qt cannot find a
            # Python value by equality.
            box.addItem(NONE, -1)
            heading = None
            for at, slot in enumerate(offered):
                if slot.file.group.value != heading:
                    heading = slot.file.group.value
                    box.add_category(heading)
                box.addItem(_slot_text(slot), at)
            box.setCurrentIndex(
                box.findData(offered.index(held) if held is not None else -1)
            )
            box.blockSignals(False)
            alone = mode7 is not None and layer != mode7.layer
            box.setEnabled(self.open and not alone)
            box.setToolTip(MODE7_ALONE if alone else "")

    def slot_picked(self, layer: int) -> None:
        """A slot's box was picked: that layer shows the file picked, or
        nothing."""
        at = self._window.slot_boxes[layer].currentData()
        slot = None if at == -1 else self._listed[layer][at]
        if slot == self.slots[layer]:
            return
        slots = {**self.slots, layer: slot}
        if slot is not None and slot.shown.mode7:
            # Mode 7 has one layer: the map fills BG1 alone.
            slots = {one: slot if one == layer else None for one in LAYERS}
        if not self._settle_leaving(slots):
            self.fill_slots()
            return
        self._hold(slots)
        self.pictures.pop(layer, None)
        self._stale.discard(layer)
        if self._primary == layer or self._primary is None:
            self._primary = next(
                (one for one in LAYERS if self.slots[one] is not None), None
            )
            self.choose_colors()
        self._draw()

    def _settle_leaving(self, slots: Mapping[int, Slot | None]) -> bool:
        """Ask about the unsaved files ``slots`` no longer hold. ``True`` to
        go on."""
        held = {slot.file.relative for slot in slots.values() if slot is not None}
        dropped = [path for path in self.document.unsaved if path not in held]
        return not dropped or self._window.settle_tilemaps(dropped)

    def _hold(self, slots: Mapping[int, Slot | None]) -> None:
        """Make ``slots`` the slots: a file they no longer hold closed in the
        document, the history started over where it held steps of one and
        said, and each file they hold opened as the workspace reads it."""
        self.slots = dict(slots)
        held = {
            slot.file.relative: slot.file for slot in slots.values() if slot is not None
        }
        started_over = False
        for path in self.document.paths:
            if path not in held:
                started_over |= self.document.close(path)
        self._files = held
        for path in held:
            self.document.open(path, self._read(path))
        if started_over:
            self._window.say(CLOSED_OVER)
        self._window.sync_actions()

    # -- the colors --------------------------------------------------------------

    def colors_changed(self, moved: bool) -> None:
        """The follower read the colors again: chosen again where they
        moved."""
        if moved:
            self.choose_colors()

    def choose_colors(self) -> None:
        """The choices for the primary slot's file, and the CGRAM picked;
        every layer drawn again where it moved."""
        window = self._window
        slot = self.slots[self._primary] if self._primary is not None else None
        if slot is None:
            self.choices = []
            fill_palette_picker(window.palette_box, (), None, self.chosen, False, {})
            return
        offer = offer_palettes(
            slot.shown,
            slot.scene,
            self.known,
            window.colors,
            window.project.read,
            window.level_current,
            self.chosen,
        )
        self.choices = offer.choices
        fill_palette_picker(
            window.palette_box, self.choices, offer.automatic, self.chosen, True, {}
        )
        moved = offer.choice != self.choice
        self.choice = offer.choice
        cgram = self.choice.cgram
        if cgram != self.cgram:
            self.cgram = cgram
            for picture in self.pictures.values():
                picture.recolor(cgram)
        if moved:
            window.refresh()

    def palette_picked(self, chosen: str) -> None:
        self.chosen = chosen
        self.choose_colors()

    # -- drawing -----------------------------------------------------------------

    def _wanted(self) -> dict[int, Slot]:
        """The filled slots not drawn, or drawn over a VRAM built again."""
        return {
            layer: slot
            for layer, slot in self.slots.items()
            if slot is not None and (layer not in self.pictures or layer in self._stale)
        }

    def _draw(self) -> None:
        """Draw every filled slot not yet drawn, or drawn over a VRAM built
        again: the VRAM not kept is built off the UI thread, with the paint
        where there is any, the pictures on view staying until it lands."""
        wanted = self._wanted()
        painted = self._painted
        kept = self._painted_vrams if painted else self._vrams
        missing = {
            (slot.file.relative, slot.scene): slot
            for slot in wanted.values()
            if (slot.file.relative, slot.scene) not in kept
        }
        if not missing:
            self._build(wanted)
            return
        known, view = self.known, self._window.workspace.view()
        reads = self._reads(view)
        self._held_graphics = held_graphics(view)
        self._problem = ""
        self._window.refresh()
        self._drawer.ask(
            lambda: {
                key: (
                    tilemaps.vram(reads, known, slot.file, slot.shown),
                    tilemaps.offered_characters(slot.shown, known),
                )
                for key, slot in missing.items()
            },
            self._drawn,
            self._undrawn,
        )

    def _drawn(
        self,
        found: dict[tuple[Path, Scene], tuple[bytes, frozenset[int] | None]],
    ) -> None:
        if self._graphics is None:
            self._graphics = graphics.stamps(self._window.project)
        kept = self._painted_vrams if self._painted else self._vrams
        for key, (image, offered) in found.items():
            kept[key] = image
            self._characters_offered[key] = offered
        self._problem = ""
        self._build(self._wanted())

    def _undrawn(self, error: Exception) -> None:
        # A picture over the VRAM that could not be built again is stale:
        # the reason is shown in its place.
        for layer in self._stale:
            del self.pictures[layer]
        self._stale = set()
        self._problem = UNDRAWN.format(reason=failure_text(error, REFUSALS))
        self._window.refresh()

    def _build(self, wanted: Mapping[int, Slot]) -> None:
        kept = self._painted_vrams if self._painted else self._vrams
        for layer, slot in wanted.items():
            data = self.document.read(slot.file.relative)
            key = slot.file.relative, slot.scene
            self.pictures[layer] = LayerPicture(
                slot, kept[key], data, self.cgram, offered=self._characters_offered[key]
            )
            self._stale.discard(layer)
        self._window.refresh()

    # -- what is on view -------------------------------------------------------

    def show_tiles(self) -> None:
        """Put the view on the Tiles canvas: a layer to edit, the layers
        together, or why neither."""
        tiles = self._window.tiles
        if self.view == TOGETHER:
            raster = self._together()
            if isinstance(raster, str):
                tiles.show_message(raster)
                return
            tiles.show_together(raster)
            self._window.line.setText(TOGETHER_LINE)
            return
        picture = self.pictures.get(self.view)
        if picture is None:
            tiles.show_message(self._why_not())
            return
        tiles.show_layer(
            picture,
            LayerSurface(self.document.read, picture, tiles.repaint, self._commit),
        )

    def show_pixels(self) -> None:
        """Put the view on the Pixels canvas: the layer read as its
        characters and painted, else what Tiles shows there, taking no
        paint."""
        pixels = self._window.pixels
        if self.view == TOGETHER:
            self._pixels_read = None
            raster = self._together()
            if isinstance(raster, str):
                pixels.show_message(raster)
            else:
                pixels.show_still(raster_to_image(raster), (8, 8), NO_PAINT_TOGETHER)
            return
        picture = self.pictures.get(self.view)
        if picture is None:
            self._pixels_read = None
            pixels.show_message(self._why_not())
            return
        if self.view in self._stale:
            # Its VRAM is being built again, so its characters cannot be
            # checked against the files: what Pixels read stands while the
            # words are those it read, else it waits for the new one.
            words = self.document.read(picture.slot.file.relative)
            if self._pixels_read == (self.view, words):
                pixels.choose_colors()
            else:
                self._pixels_read = None
                pixels.show_message(DRAWING)
            return
        try:
            self._pixels_stand(picture)
        except GraphicsError as error:
            self._pixels_read = None
            pixels.show_message(
                PIXELS_UNREAD.format(layer=picture.slot.layer, reason=error)
            )

    def _pixels_stand(self, picture: LayerPicture) -> None:
        """Make the pixel document ``picture``'s layer as Pixels reads it
        over the words as they stand (:meth:`read_area`): started on it, or
        following it there, its steps made at the layer on view; and draw it
        under its colors. :class:`GraphicsError` where its characters cannot
        be read, nothing changed."""
        pixels, slot = self._window.pixels, picture.slot
        words = self.document.read(slot.file.relative)
        picked = self.read_area(picture)
        if pixels.document is None:
            document = AreaDocument(picked, slot.scene.screen)
            surface = document.read(self._window.workspace)
            pixels.start(document, surface, self.clock, self.view)
        else:
            pixels.follow(picked, slot.scene.screen, self.view)
        self._pixels_read = (self.view, words)
        pixels.choose_colors()

    def read_area(self, picture: LayerPicture) -> LayerArea:
        """``picture``'s layer as it is drawn now, with the document's words,
        its characters' files found by its scene's load
        (:meth:`VramFiles.of_scene`) and checked against the files as the
        layer was drawn over them, under the colors it is drawn with."""
        slot = picture.slot
        vram, file_bytes = self._layer_files(picture)
        return layer_area.read_tilemap(
            picture.layer,
            slot.shown.depth,
            f"BG{slot.layer}, {slot.file.name}",
            vram,
            file_bytes,
            picture.cgram,
            self.choice.offsets,
        )

    def _layer_files(
        self, picture: LayerPicture
    ) -> tuple[VramFiles, Callable[[GraphicsFile], bytes]]:
        """Where ``picture``'s scene loads each graphics file, and each
        file's bytes as the layer was drawn over them, the paint included:
        kept per scene until the VRAM is built again, each file read once."""
        known, scene = self.known, picture.slot.scene
        found = self._vram_files.get(scene)
        if found is None:
            reads = self._reads(self._window.workspace.view())
            found = self._vram_files[scene] = (
                VramFiles.of_scene(known.graphics, known.read, scene),
                cache(lambda file: graphics.raw(reads, file)),
            )
        return found

    def tile_text(self, picture: LayerPicture, number: int) -> str:
        """``picture``'s character ``number`` as the line says it: its tile
        number, and the graphics file of its scene's load it is drawn from
        where it is one's (:func:`~shiny_egg.layer_area.character_source`)."""
        vram, file_bytes = self._layer_files(picture)
        found = layer_area.character_source(picture.layer, number, vram, file_bytes)
        return tilemaps.describe_tile(
            number, picture.slot.shown.mode7, None if found is None else found.name
        )

    def import_target(
        self, others: Mapping[layer_area.TileKey, tuple[str, ...]]
    ) -> image_import_tilemap.Target:
        """The layer on view as an import reads it
        (:func:`~shiny_egg.image_import_tilemap.target`), its characters'
        files read as :meth:`read_area` reads them; ``others`` the
        characters other tilemaps draw (:meth:`others_reading`)."""
        picture = self.pictures[self.view]
        vram, file_bytes = self._layer_files(picture)
        return image_import_tilemap.target(
            picture, vram, file_bytes, self.choice.offsets, others
        )

    def others_reading(
        self,
    ) -> Callable[[], dict[layer_area.TileKey, tuple[str, ...]]]:
        """What finds the characters every other tilemap draws
        (:func:`~shiny_egg.image_import_tilemap.others_use`), to run off the
        UI thread: each file a slot holds read as the document holds it, the
        rest as the workspace reads them now."""
        known, view = self.known, self._window.workspace.view()
        own = self.pictures[self.view].slot.file
        held = {
            slot.file.relative: self.document.read(slot.file.relative)
            for slot in self.slots.values()
            if slot is not None
        }
        current = self._window.level_current
        shown_level = None if current is None else current.scene_key

        def data_of(file: TilemapFile) -> bytes:
            data = held.get(file.relative)
            return tilemap_data(view, file) if data is None else data

        return lambda: image_import_tilemap.others_use(
            known,
            (*known.files, *tilemaps.code_files(known, view)),
            data_of,
            own,
            shown_level,
        )

    def pixels_of(
        self, picture: LayerPicture, x: int, y: int, width: int, height: int
    ) -> Region | None:
        """The rectangle at ``(x, y)`` of ``picture``'s layer as Pixels reads
        it (:meth:`read_area`), unsaved paint included: its pixels' indices.
        ``None`` while the layer's VRAM is being built again or where its
        characters cannot be read."""
        if picture.slot.layer in self._stale:
            return None
        reads = self._reads(self._window.workspace.view())
        try:
            picked = self.read_area(picture)
            surface = layer_area.surface_of(
                picked, lambda file: graphics.picture(reads, file)
            )
        except GraphicsError:
            return None
        return surface.region(x, y, width, height)

    def _together(self):  # noqa: ANN202 - a raster or why not
        """The filled layers laid together, or why there is nothing to
        show."""
        pictures = [self.pictures[layer] for layer in LAYERS if layer in self.pictures]
        if not pictures:
            return self._problem or (DRAWING if any(self.slots.values()) else NOTHING)
        return pictures_layered(colors(self.cgram[:2])[0], pictures)

    def _why_not(self) -> str:
        """Why the layer on view is not drawn."""
        if self._problem:
            return self._problem
        if self.slots[self.view] is None:
            return EMPTY.format(layer=self.view)
        return DRAWING

    def sync_layers(self, paths: Iterable[Path]) -> None:
        """Each layer drawn from a file of ``paths`` made what the document
        holds for it."""
        paths = set(paths)
        for picture in self.pictures.values():
            path = picture.slot.file.relative
            if path in paths:
                self._repainted(picture, picture.sync(self.document.read(path)))

    def _repainted(self, picture: LayerPicture, cells: list[Cell]) -> None:
        """``picture`` changed at ``cells`` from outside the tools."""
        if not cells:
            return
        if self.view == TOGETHER:
            self._window.refresh()
        else:
            self._window.tiles.repaint(picture, cells)

    # -- the history -------------------------------------------------------------------

    def _held(self) -> tuple[int, Box | None]:
        return self.view, self._window.tiles.tools.selection

    def _commit(self, path: Path, data: bytes, label: str) -> bool:
        """Make ``data`` the document's file at ``path``, a step of the
        window's own called ``label``; every layer of the file drawn so. In
        a tilemap in code, a tile that covers several cells changes in all of
        them (:func:`~shiny_egg.code_tilemaps.spread`); words it cannot hold
        are said, and nothing is made."""
        code = self._files[path].code
        if code is not None:
            data = code_tilemaps.spread(
                code.declared, self._tilemap(path), self.document.read(path), data
            )
        if self._refused(path, data):
            return False
        self._make(path, data, label)
        return True

    def _refused(self, path: Path, data: bytes) -> bool:
        """Whether the file at ``path`` cannot hold ``data``: a tilemap in
        code that cannot hold those words, said."""
        code = self._files[path].code
        if code is None:
            return False
        try:
            code_tilemaps.unlaid(code.declared, self._tilemap(path), data)
        except CodeTilemapError as error:
            self._window.say(f"{error}.")
            return True
        return False

    def _make(self, path: Path, data: bytes, label: str) -> None:
        """Make ``data`` the document's file at ``path`` as the step
        ``label``, held to be possible (:meth:`_refused`); every layer of
        the file drawn so."""
        if self.document.commit(path, data, label, self._held()):
            self.sync_layers([path])
        self._window.sync_actions()

    def import_ready(self) -> str:
        """Why the layer on view cannot take an imported picture now
        (:meth:`import_tiles`); ``""`` where it can."""
        if self.view == TOGETHER:
            return IMPORT_TOGETHER
        picture = self.pictures.get(self.view)
        if picture is None:
            return self._why_not()
        if picture.slot.shown.mode7:
            return IMPORT_MODE7
        if self.view in self._stale:
            return IMPORT_DRAWING.format(layer=self.view)
        window = self._window
        if window.stack.currentWidget() is window.pixels:
            return IMPORT_PIXELS
        return ""

    def import_tiles(
        self, data: bytes, tiles: Mapping[layer_area.TileKey, bytes], label: str
    ) -> bool:
        """Import a picture into the layer on view, in Tiles
        (:meth:`import_ready` says ``""``): ``data`` its file's whole bytes,
        and ``tiles`` the 64 color indices of each character the new words
        draw that the import writes, as one step of both histories called
        ``label`` (:meth:`~shiny_egg.history.Clock.together`). A tilemap in
        code that cannot hold ``data``, or a layer whose characters cannot
        be read, is said and nothing changes (``False``)."""
        window, picture = self._window, self.pictures[self.view]
        path = picture.slot.file.relative
        if self._refused(path, data):
            return False
        try:
            self.read_area(picture)
        except GraphicsError as error:
            window.say(PIXELS_UNREAD.format(layer=picture.slot.layer, reason=error))
            return False
        with self.clock.together():
            self._make(path, data, label)
            # Every character ``tiles`` names is drawn by a new word, so the
            # layer read again over them holds it.
            self._pixels_stand(picture)
            window.pixels.tools.replace_tiles(tiles, label)
        self.set_painted(window.pixels.painted())
        window.sync_actions()
        return True

    def walk(self, back: bool, *, left: bool) -> None:
        """Cross a step of the document: its files put back, the layer on
        view and the selection restored, and said. ``left`` where Tiles was
        on, so the present carries the layer and selection it was left
        with; from Pixels it keeps its own."""
        held = self._held() if left else self.document.held
        label, (view, selection), moved = self.document.walk(back, held)
        self.sync_layers(moved)
        if view != self.view:
            self._window.show_view(view)
        tools = self._window.tiles.tools
        # A layer not drawn has no cells to select.
        tools.select(selection if tools.surface is not None else None)
        self._window.sync_actions()
        self._window.say(f"{walked(back, label)}.")

    # -- saving --------------------------------------------------------------------

    def names(self, paths: Iterable[Path]) -> list[str]:
        """The names of the open files at ``paths``, as the slots know them."""
        known = {
            slot.file.relative: slot.file.name
            for slot in self.slots.values()
            if slot is not None
        }
        return [known[path] for path in paths]

    def stage(self, paths: Iterable[Path]) -> None:
        """Stage the files at ``paths`` as the project's other windows stage
        theirs (:meth:`~shiny_egg.workspace.Workspace.put`); the tilemaps in
        code among them as their table file's tile words, one step of the
        project's history a table file
        (:func:`~shiny_egg.code_tilemaps.set_words`)."""
        workspace = self._window.workspace
        in_code: dict[Declared, dict[str, tuple[int, ...]]] = {}
        names: dict[Declared, list[str]] = {}
        for path in paths:
            code = self._files[path].code
            if code is None:
                workspace.put(path, self.document.read(path))
                continue
            words = code_tilemaps.unlaid(
                code.declared, self._tilemap(path), self.document.read(path)
            )
            in_code.setdefault(code.declared, {})[code.entry.label] = words
            names.setdefault(code.declared, []).append(code.entry.name)
        for declared, words in in_code.items():
            code_tilemaps.set_words(
                workspace,
                declared,
                words,
                EDIT_STEP.format(name=", ".join(names[declared])),
            )

    def written(self, paths: Iterable[Path]) -> tuple[Path, ...]:
        """The overlay files :meth:`stage` writes for the files at
        ``paths``: a tilemap in code's table file in its place."""
        found = []
        for path in paths:
            code = self._files[path].code
            found.append(path if code is None else code.declared.document)
        return tuple(dict.fromkeys(found))

    def _tilemap(self, path: Path) -> code_tilemaps.Tilemap:
        """The tilemap in code at ``path`` as the workspace reads its
        document: its layout, which a commit and a save keep."""
        code = self._files[path].code
        found = code_tilemaps.read(code.declared, self._window.workspace)
        return code_tilemaps.by_label(found)[code.entry.label]

    def discard(self, paths: Iterable[Path]) -> bool:
        """The files at ``paths`` put back as last read and drawn so; ``True``
        where the history started over."""
        paths = tuple(paths)
        started_over = self.document.discard(paths)
        self.sync_layers(paths)
        return started_over
