"""One open level: its picture, its editor and what it says.

A :class:`LevelTab` is everything of a level that is its own: the notice laid
over the top of its canvas, the :class:`~shiny_egg.ui.canvas.CanvasView`, the
:class:`~shiny_egg.ui.level_editing.LevelEditor` on that view, the snapshot of
its last picture, and whether that picture is of a ROM since replaced. Its
first picture opens where the level was last looked at, or zoomed out to the
screens it uses. It is
handed each picture and knows nothing of the loader, the project's files or
other tabs: :class:`~shiny_egg.ui.level_pane.LevelPane` asks for the pictures
and routes them here. ``docs/editor/canvas.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QResizeEvent, QShowEvent
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from shiny_egg import parallax
from shiny_egg.autoscroll_run import CameraRun
from shiny_egg.background import backdrop_lines
from shiny_egg.bg1_regions import Swap
from shiny_egg.collision import collision_raster
from shiny_egg.custom_tiles_sheet import ghost_pieces
from shiny_egg.edit import Level
from shiny_egg.header import BG1_TILESET, BG3_TILESET, SCROLL_RATE
from shiny_egg.landmarks import LandmarkKey
from shiny_egg.level import CELL_SIDE, SCREEN_SIDE, used_screens
from shiny_egg.level_snapshot import LevelSnapshot, LevelTables, screen_cell
from shiny_egg.levels import label
from shiny_egg.marks import Box, middle
from shiny_egg.navigation import Look
from shiny_egg.play_start import Start
from shiny_egg.ppu import Registers
from shiny_egg.raster import Raster
from shiny_egg.sprite_art import SpriteArt
from shiny_egg.sprite_plane import pieces
from shiny_egg.sprite_spawns import all_pictured
from shiny_egg.status_log import Kind
from shiny_egg.ui.autoscroll_play import Playback
from shiny_egg.ui.canvas import JUMP_ZOOM, CanvasView, Plane, Preview
from shiny_egg.ui.level_editing import LevelEditor
from shiny_egg.ui.level_loader import Picture
from shiny_egg.ui.render import (
    Group,
    level_stack,
    overlay_planes,
    raster_to_image,
    start_plane,
)
from shiny_egg.warps import WarpKey
from yi_tools.advanced_level_settings import LevelSettings

#: The zooms Camera Preview pins the view to.
CAMERA_ZOOMS = (1, 2, 3, 4)
#: Where the middle of the view is held in Camera Preview: where a screen's
#: middle is while its camera is inside the camera's bounds.
CAMERA_MIDDLES = QRectF(
    QPointF(parallax.MIDDLE_X[0], parallax.MIDDLE_Y[0]),
    QPointF(parallax.MIDDLE_X[1], parallax.MIDDLE_Y[1]),
)


@dataclass(frozen=True)
class CameraSettings:
    """How Camera Preview shows: the zoom it pins the view to, one of
    :data:`CAMERA_ZOOMS`; how its camera snaps; and whether the canvas
    outside its frame is masked black rather than dimmed."""

    zoom: int = 2
    snap: parallax.Snap = parallax.Snap.NONE
    mask: bool = False


class LevelTab(QWidget):
    #: A notice put over the canvas, for the status log: the sentence after
    #: the level's label, and its :class:`Kind`.
    noticed = Signal(str, object)

    def __init__(
        self,
        level: int,
        base: QColor,
        look: Look | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """``level`` with no picture yet, drawn on ``base`` once it has
        one, which opens at ``look``: without one, on the screens it uses."""
        super().__init__(parent)
        self.level = level
        self._base = QColor(base)
        self._look = look
        #: The first picture landed while the tab was hidden, and so not laid
        #: out: it is opened again when the tab shows.
        self._unplaced = False
        #: ``None`` until the first picture lands: the tab is unloaded.
        self.snapshot: LevelSnapshot | None = None
        #: The document :attr:`snapshot` is a picture of, whose header it
        #: was loaded under; the editor's may have moved on since.
        self.pictured: Level | None = None
        #: The picture is of a ROM a build has since replaced.
        self.outdated = False
        #: Whether a load of this level that finds the ROM stale may build
        #: it: the pane's to set with each request.
        self.may_build = False
        #: The last preview's stream and changers, and its answer, a
        #: snapshot and its picture: the picture of the edit, should the
        #: gesture end there.
        self.previewed: (
            tuple[bytes, tuple[Swap, ...], LevelSnapshot, Picture] | None
        ) = None
        #: The level's settings its document is opened with, ``None`` for a
        #: document carrying none: the pane's to set.
        self.stored_settings: Callable[[], LevelSettings | None] = lambda: None
        #: The collision overlay of :attr:`snapshot`, while View shows it:
        #: ``None`` for a picture loaded while it was hidden.
        self.collision: Raster | None = None
        #: The layers of the picture shown, which the collision overlay is
        #: laid over.
        self._picture: Picture | None = None
        #: The object stream the last load was asked to draw: an edit that
        #: leaves it as it is needs no load, only the sprites' art.
        self.drawn_stream: bytes | None = None
        #: What the Graphic/Palette Changers change that load drew Layer 1
        #: under: an edit that moves it, of the level or of their table,
        #: needs a load too.
        self.drawn_changers: tuple[Swap, ...] = ()
        #: When the sprite art still being asked for began to be, by
        #: ``time.monotonic``; ``None`` once it is all drawn.
        self.art_started: float | None = None
        #: Where a test run of the level starts, drawn by its indicator; the
        #: pane's to set, and ``None`` for the level's own entrance.
        self.start: Start | None = None
        #: The player's art the indicator is drawn with; the pane's to set,
        #: and ``None`` until the emulator has drawn him.
        self.player: SpriteArt | None = None
        #: Sprites' art alone, by ID, that its generators are drawn by: the
        #: pane's to set.
        self.pictures: Mapping[int, Raster] = {}
        #: The records to select once the document exists, by their indexes
        #: in the object stream and in the sprite stream, the screen exits by
        #: their screens, the arrival markers by their warps' keys, the
        #: landmarks by theirs.
        self._revealing: (
            tuple[
                tuple[int, ...],
                tuple[int, ...],
                tuple[int, ...],
                tuple[WarpKey, ...],
                tuple[LandmarkKey, ...],
            ]
            | None
        ) = None
        #: The picture pixel the first picture opens on instead, while it
        #: is not yet placed: the first of the records revealed.
        self._centre: tuple[float, float] | None = None
        #: Whether that picture opens at the jump zoom: at least
        #: ``JUMP_ZOOM``, or the closer zoom it would open at anyway.
        self._close = False
        #: The BG scroll rates as the project has them, which Camera Preview
        #: scrolls by: the pane's to set, ``None`` with no built ROM.
        self._rates: bytes | None = None
        #: Camera Preview: its settings while it is on, what the frame handed
        #: to the canvas was made of, the camera first, and the gradient's
        #: lines of :attr:`snapshot`, once read (``None`` for a flat
        #: backdrop).
        self._settings: CameraSettings | None = None
        self._framed: (
            tuple[tuple[int, int], CameraSettings, bytes, LevelSnapshot, Level] | None
        ) = None
        self._gradient: tuple[LevelSnapshot, list[bytes] | None] | None = None
        #: Play Autoscroll's run while it drives the view; Camera Snap does
        #: not apply meanwhile.
        self.playback: Playback | None = None

        self.view = CanvasView(SCREEN_SIDE)
        #: Laid over the top of the view and outside the layout, so that
        #: its coming and going leaves the view where it is.
        self.notice = QLabel(self)
        self.notice.setAutoFillBackground(True)
        self.notice.setWordWrap(True)
        self.notice.setMargin(6)
        self.notice.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.notice.setVisible(False)
        self.canvas = self.view.canvas
        self.editor = LevelEditor(self.view, self)
        self.editor.sprites_changed.connect(self._relay)
        self.editor.objects_drawn.connect(self._relay)
        self.editor.document_changed.connect(self._relay)
        self.editor.markers_changed.connect(self._relay)
        self.editor.hand_moved.connect(self._lay_overlay)
        #: The overlay's planes :meth:`_relay` made, and whether a direct
        #: tile in hand is drawn over them.
        self._planes: tuple[Plane, ...] = ()
        self._ghosted = False
        self.view.viewed.connect(self._preview)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.view)
        self.notice.raise_()

    @property
    def look(self) -> Look | None:
        """Where the view is; ``None`` until its picture has opened in the
        tab as laid out."""
        if self.snapshot is None or self._unplaced:
            return None
        return (self.canvas.zoom, *self.view.centre)

    @property
    def aim(self) -> Look | None:
        """Where the view is, or, before its picture has opened, where it
        will open; ``None`` for a level that opens on the screens it uses."""
        if self.look is not None:
            return self.look
        if self._look is None:
            return None
        zoom, x, y = self._look
        return (self._opening_zoom(zoom), *(self._centre or (x, y)))

    def _opening_zoom(self, zoom: float) -> float:
        """The zoom the first picture opens at where ``zoom`` is the one it
        would have without a jump."""
        return max(JUMP_ZOOM, zoom) if self._close else zoom

    def _open(self) -> None:
        """Look where the level was last looked at; a level never looked at
        is zoomed out until the screens it uses fit, those in the middle.
        Most of a level's grid is screens it does not use."""
        if self._look is not None:
            zoom, x, y = self._look
            self.view.look_at(self._opening_zoom(zoom), self._centre or (x, y))
            self._placed()
            return
        corners = [screen_cell(screen) for screen in used_screens(self.snapshot)]
        image = self.canvas.image
        left, top, right, bottom = 0, 0, image.width(), image.height()
        if corners:
            left = min(x for x, _ in corners) * CELL_SIDE
            top = min(y for _, y in corners) * CELL_SIDE
            right = max(x for x, _ in corners) * CELL_SIDE + SCREEN_SIDE
            bottom = max(y for _, y in corners) * CELL_SIDE + SCREEN_SIDE
        self.view.look_at(
            self._opening_zoom(self.view.zoom_showing(right - left, bottom - top)),
            self._centre or ((left + right) / 2, (top + bottom) / 2),
        )
        self._placed()

    def _placed(self) -> None:
        """The first picture has opened, laid out where the tab shows."""
        if not self._unplaced:
            self._centre = None
            self._close = False

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._fit_notice()

    def _fit_notice(self) -> None:
        """Lay the notice across the top of the tab, as tall as its text
        wraps to."""
        width = self.width()
        self.notice.setGeometry(0, 0, width, self.notice.heightForWidth(width))

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        if self._unplaced:
            self._unplaced = False
            self._open()
            self.view.viewed.emit()

    @property
    def needs_load(self) -> bool:
        """It has no document, or a picture of a replaced ROM. A level the
        canvas does not draw has its document and no picture: a load asks
        for none."""
        return self.editor.document is None or self.outdated

    def show_picture(
        self,
        snapshot: LevelSnapshot,
        picture: Picture,
        stream: bytes,
        document: Level | None,
        sprites: bytes | None = None,
    ) -> None:
        """Show a load's answer. ``document`` is the one the load redrew, or
        ``None`` when it opened the level from ``stream``, its object file,
        and ``sprites``, its sprite file."""
        first = self.snapshot is None
        if document is None:
            self._read(stream, sprites, snapshot.tables)
        elif document is not self.editor.document:
            raise RuntimeError(
                f"a picture of level {label(snapshot.level)} arrived for a "
                f"document that is no longer the one being edited"
            )
        self.snapshot = snapshot
        if self.playback is not None:
            # The level loaded again: the run is of the level as it was.
            self.playback.interrupt()
        self.pictured = self.editor.document
        self.outdated = False
        self.editor.show_load(snapshot, picture.invisible)
        self._picture = picture
        self.collision = picture.collision
        self._stack()
        name = label(snapshot.level)
        if snapshot.off_grid is not None:
            self.say(
                f"Level {name}: object {snapshot.off_grid} is outside the level, so "
                f"the game stops loading there. Only the objects before it are shown.",
                Kind.ERROR,
            )
        elif snapshot.pages_spent is not None:
            self.say(
                f"Level {name} has run out of screen pages, so the game stops loading "
                f"at object {snapshot.pages_spent}. Only the objects before it are "
                f"shown.",
                Kind.ERROR,
            )
        else:
            self.say("")
        if first:
            self._unplaced = not self.isVisible()
            if self._revealing is not None:
                self._centre = middle(self._select_revealed())
            self._open()
        self._preview()

    def show_undrawn(
        self, tables: LevelTables, mode: int, stream: bytes, sprites: bytes
    ) -> None:
        """Open the level from ``stream``, its object file, and ``sprites``,
        its sprite file, read by ``tables``, with no picture: the worker
        does not draw level mode ``mode``. The canvas stays blank, and with
        no picture takes no gesture."""
        self._read(stream, sprites, tables)
        self.say(
            f"Level {label(self.level)} cannot be drawn here (level mode {mode}). "
            f"Level Header, Level Graphics and Test Level still work on it."
        )

    def _read(self, stream: bytes, sprites: bytes | None, tables: LevelTables) -> None:
        """Edit the level as read from its files by ``tables``."""
        self.editor.open(
            Level.read(
                self.level,
                stream,
                tables.object_properties,
                tables.header_bits,
                sprites,
                sprite_files=tables.sprite_files,
                spriteset_files=tables.spriteset_files,
                settings=self.stored_settings(),
            )
        )

    # -- the view modes --------------------------------------------------------

    def set_modes(
        self,
        render_only: bool,
        camera: CameraSettings | None,
        locked: str | None,
    ) -> None:
        """Paint the game's planes alone with ``render_only``; with
        ``camera``, the game's screen in a frame at the camera whose screen
        is centered on the middle of the view, the view's zoom pinned and its
        middle held where that camera stays inside its bounds; and lock the
        editor for ``locked``. Turning the preview off leaves the zoom and
        the scroll where they are."""
        self.canvas.set_bare(render_only)
        self.editor.lock(locked)
        self._settings = camera
        if camera is None:
            self.view.hold_middle(None)
            self.view.pin_zoom(None)
        else:
            self.view.hold_middle(CAMERA_MIDDLES)
            self.view.pin_zoom(camera.zoom)
        self._preview()

    @property
    def camera_preview(self) -> bool:
        return self._settings is not None

    def set_rates(self, rates: bytes | None) -> None:
        """Scroll Camera Preview by ``rates``, the BG scroll rates' tables
        (:data:`yi_tools.scroll_settings.TABLES`), from now on; no frame while
        they are ``None``."""
        self._rates = rates
        self._preview()

    def _preview(self) -> None:
        """Hand the canvas Camera Preview's frame at the camera the middle
        of the view makes, or none: a new one only when the camera, the
        settings, the rates, the snapshot or the document changed."""
        document = self.editor.document
        settings, rates = self._settings, self._rates
        if (
            settings is None
            or rates is None
            or self.snapshot is None
            or document is None
        ):
            if self._framed is not None:
                self._framed = None
                self.canvas.set_preview(None)
            return
        snap = parallax.Snap.NONE if self.playback is not None else settings.snap
        camera = parallax.camera_at(*self.view.centre, snap)
        framed = self._framed
        # The snapshot and the document by identity: each is a new one
        # wherever the frame would change with it.
        if (
            framed is not None
            and framed[:3] == (camera, settings, rates)
            and framed[3] is self.snapshot
            and framed[4] is document
        ):
            return
        self._framed = (camera, settings, rates, self.snapshot, document)
        x, y = camera
        bg3_tileset = document.field(BG3_TILESET)
        level_rates = parallax.rates(
            rates,
            document.field(SCROLL_RATE),
            document.field(BG1_TILESET),
            bg3_tileset,
        )
        scroll = parallax.scroll(level_rates, bg3_tileset, x, y)
        lines = self._gradient_lines()
        column = None
        if lines is not None:
            rows = parallax.gradient_rows(lines, y)
            column = raster_to_image(Raster(1, len(rows), bytearray(b"".join(rows))))
        self.canvas.set_preview(
            Preview(
                QRect(x, y, parallax.SCREEN_WIDE, parallax.SCREEN_TALL),
                {Group.LAYER_2: scroll.bg2, Group.LAYER_3: scroll.bg3},
                column,
                parallax.BLANK_ROWS,
                settings.mask,
            )
        )

    def play(self, run: CameraRun) -> Playback:
        """Drive the view in Camera Preview by ``run`` from now on, until
        :meth:`stop_playing`."""
        self.playback = Playback(self.view, run, parent=self)
        self.playback.start()
        self._preview()
        return self.playback

    def stop_playing(self) -> None:
        """Stop the run driving the view, the view left where it is."""
        playback, self.playback = self.playback, None
        playback.halt()
        playback.deleteLater()
        self._preview()

    def _gradient_lines(self) -> list[bytes] | None:
        """The backdrop of each line of the snapshot's gradient; ``None``
        where it is one color."""
        snapshot = self.snapshot
        if self._gradient is None or self._gradient[0] is not snapshot:
            lines = backdrop_lines(snapshot, Registers.decode(snapshot.registers))
            self._gradient = (snapshot, lines if len(lines) > 1 else None)
        return self._gradient[1]

    def _stack(self) -> None:
        """Hand the canvas the picture shown, with its collision overlay
        where it has one."""
        picture = self._picture
        self.canvas.set_stack(
            level_stack(picture.layer_1, picture.background, self.collision),
            self._base,
        )

    def draw_collision(self) -> None:
        """Draw the collision overlay of the picture shown, if it has none:
        the picture was loaded while the overlay was hidden."""
        if self.snapshot is not None and self.collision is None:
            self.collision = collision_raster(self.snapshot)
            self._stack()

    def reveal(
        self,
        objects: Iterable[int],
        sprites: Iterable[int],
        close: bool = False,
        exits: Iterable[int] = (),
        arrivals: Iterable[WarpKey] = (),
        landmarks: Iterable[LandmarkKey] = (),
    ) -> None:
        """Select the records at ``objects``, indexes in the object stream,
        and at ``sprites``, in the sprite stream, or the screen exit on
        ``exits``, a screen, or the arrival marker of ``arrivals``, a warp's
        key, or the landmark of ``landmarks``, its key, and bring the first
        of them into view: now, or once the first picture lands. With
        ``close`` it is put in the middle at ``JUMP_ZOOM``, or at the closer
        zoom the view has; a jump still to land keeps its own ``close``."""
        self._revealing = (
            tuple(objects),
            tuple(sprites),
            tuple(exits),
            tuple(arrivals),
            tuple(landmarks),
        )
        self._close = self._close or close
        if self.snapshot is None:
            return
        box = self._select_revealed()
        if self._unplaced:
            # The first picture opens on it when the tab shows.
            self._centre = middle(box)
        elif close:
            self._close = False
            self.view.look_at(max(JUMP_ZOOM, self.canvas.zoom), middle(box))
        elif not self.view.visible_pixels().contains(QRectF(*box)):
            self.view.centre_on(middle(box))

    def centre_on(self, point: tuple[float, float], zoom: float | None = None) -> None:
        """Put picture pixel ``point`` in the middle of the view, at ``zoom``,
        or without one at ``JUMP_ZOOM`` or the closer zoom it has: now, or as
        the first picture opens."""
        if self.snapshot is None or self._unplaced:
            self._centre = point
            self._close = zoom is None
            if zoom is not None:
                self._look = (zoom, *point)
        else:
            if zoom is None:
                zoom = max(JUMP_ZOOM, self.canvas.zoom)
            self.view.look_at(zoom, point)

    def _select_revealed(self) -> Box:
        """Select the records :meth:`reveal` was given, by their uids in the
        document; what the first of them is outlined around."""
        objects, sprites, exits, arrivals, landmarks = self._revealing
        self._revealing = None
        if arrivals:
            return self.editor.reveal_arrival(arrivals[0])
        if landmarks:
            return self.editor.reveal_landmark(landmarks[0])
        document = self.editor.document
        uids = [
            *(document.placed[index].uid for index in objects),
            *(document.sprites[index].uid for index in sprites),
            *(document.exit_on(screen) for screen in exits),
        ]
        self.editor.reveal(uids)
        return self.editor.box(uids[0])

    def set_base(self, base: QColor) -> None:
        """Draw the level on ``base``, the picture shown and the next."""
        self._base = QColor(base)
        self.canvas.set_base(base)

    def set_start(self, start: Start | None) -> None:
        """Draw the test start's indicator at ``start``; ``None`` takes it
        away. A level not loaded yet draws it with its first picture."""
        self.start = start
        self._relay()

    def set_player(self, player: SpriteArt | None) -> None:
        """Draw the test start's indicator with ``player``'s art."""
        self.player = player
        if self.start is not None:
            self._relay()

    def set_pictures(self, pictures: Mapping[int, Raster]) -> None:
        """Draw generators by ``pictures``, sprites' art alone by ID: laid
        over again only where the art of one the level holds changed, as the
        lists' fill brings a new mapping for every sprite."""
        old, self.pictures = self.pictures, pictures
        document = self.editor.document
        if document is not None and any(
            old.get(id) is not pictures.get(id)
            for id in all_pictured(placed.sprite.id for placed in document.sprites)
        ):
            self._relay()

    def _relay(self) -> None:
        """Lay over the picture again the glyphs of the objects it shows
        nothing of, over them the document's sprites, each by its art or its
        glyph, and over them the test start; and hand the canvas the
        generators' emblems, the sprites' variant and alert badges and the
        arrival markers' and the landmarks'."""
        editor = self.editor
        if editor.document is None:
            return
        start = () if self.start is None else (start_plane(self.start, self.player),)
        self._planes = (
            *overlay_planes(editor.object_glyphs(), Group.LAYER_1),
            *overlay_planes(pieces(editor.drawn(), self.pictures), Group.SPRITES),
            *start,
        )
        self._lay_overlay(always=True)
        # The alerts after the variants, so one is lifted above a variant's;
        # the emblems first, so a pill clears the emblem it would meet.
        self.canvas.set_badges(
            (
                *editor.generator_badges(),
                *editor.variant_badges(),
                *editor.alert_badges(),
                *editor.marker_badges(),
            )
        )

    def _lay_overlay(self, always: bool = False) -> None:
        """Hand the canvas :meth:`_relay`'s planes, and over them each
        record in hand that carries a cell word drawn as that word's tile
        where it would land (:func:`~shiny_egg.custom_tiles_sheet.ghost_pieces`);
        nothing is handed while no such record is in hand or was."""
        landing = self.editor.landing
        ghost = (
            overlay_planes(ghost_pieces(landing, self.snapshot), Group.LAYER_1)
            if self.snapshot is not None
            else ()
        )
        if always or ghost or self._ghosted:
            self._ghosted = bool(ghost)
            self.canvas.set_overlay((*self._planes, *ghost))

    def say(self, text: str, kind: Kind = Kind.STATUS) -> None:
        """Put ``text`` over the top of the canvas; ``""`` takes the notice
        away. A notice other than the one shown is :attr:`noticed` as
        ``kind``, after the level's label."""
        new = bool(text) and text != self.notice.text()
        self.notice.setText(text)
        self._fit_notice()
        self.notice.setVisible(bool(text))
        if new:
            self.noticed.emit(f"{label(self.level)}: {text}", kind)
