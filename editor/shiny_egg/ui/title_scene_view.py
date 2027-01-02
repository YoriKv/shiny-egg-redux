"""The title's scene in Project > Title Screen: the Logo tab and the Sky &
Timing tab beside the Island one.

:class:`SceneEditor` edits what both versions share and hands two pages to
the window to lay out: :attr:`SceneEditor.logo`, the letters' colors (the
window's gradient strip), the logo's color band, where the stars are
stamped with the score that earns one, and the two tile slots' files
(:mod:`shiny_egg.title_tiles`); and :attr:`SceneEditor.timing`, the
idle time, the island's turn speeds and the sky's bands. Each field commits
as the window's other spin boxes do, as one step the window makes
(:attr:`SceneEditor.edit`).

The bands keep their sum, the line Mode 7 starts at: the first band, the
sky's own, takes the lines the others give or take, so a cloud band's
change is one edit the model can accept.

``docs/editor/title-screen.md`` "The window" is the design.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from shiny_egg import title_scene as model
from shiny_egg import title_tiles
from shiny_egg.graphics_catalog import LZ2_TABLE, GraphicsFile, by_slot, file_name
from shiny_egg.ui.messages import note, section
from shiny_egg.ui.searchable_combo import StillSpinBox
from yi_tools.advanced_title_screen_settings import SLOT_LENGTH, SLOTS
from yi_tools.features import ADVANCED_TITLE_SCREEN_SETTINGS

#: A tile slot's first item: no file.
NONE = "None"
#: A tile slot box's tooltip with the feature off, as the Version picker's.
TILES_OFF = (
    f"Turn on {ADVANCED_TITLE_SCREEN_SETTINGS.name} in Project > Features to "
    "choose a file."
)
TILES_TIP = "The graphics file for the logo's and the sky's tiles {range}."
#: The note under the tile slots.
TILES_NOTE = (
    "The logo and the sky share these tiles, on both versions.\n"
    f"To add a file ({SLOT_LENGTH:,} bytes, 128 tiles), use Project > Graphics with "
    "Expandable graphics on."
)
#: A slot's file the catalog does not list, or one no slot takes.
MISSING = "{name} (missing)"
MISSING_TIP = "The project has no such file. Pick another, or None."
MISFIT = "{name} (not a tile slot's file)"
MISFIT_TIP = (
    f"A tile slot takes only an LZ2 file of {SLOT_LENGTH:,} bytes. Pick another."
)


class SceneEditor(QObject):
    """The scene's fields. :attr:`edit` asks the window for a step: the
    edit, as a function of the files, and its label."""

    edit = Signal(object, str)

    def __init__(self, strip: QWidget, parent: QObject | None = None) -> None:
        """``strip`` is the letters' colors, laid first on the Logo page."""
        super().__init__(parent)
        self.scene: model.Scene | None = None

        self.logo = QWidget()
        column = QVBoxLayout(self.logo)
        colors = section(column, "Letter colors")
        colors.addRow(strip)
        colors.addRow(note("Double-click a color to change it."))
        band = section(column, "Color band")
        self.band_top = StillSpinBox(
            model.BAND_TOPS[1],
            "The screen line the band starts at.",
            model.BAND_TOPS[0],
        )
        self.band_speed = StillSpinBox(model.PHASE_MASK, "How fast the band moves.")
        self.band_step = StillSpinBox(
            model.PHASE_MASK,
            ("How far the color moves along the band from one line to the next."),
        )
        for box in (self.band_speed, self.band_step):
            box.setSingleStep(2)
        for text, box in (
            ("Top", self.band_top),
            ("Speed", self.band_speed),
            ("Line step", self.band_step),
        ):
            box.valueChanged.connect(lambda _v: self._color_band_typed())
            band.addRow(text, box)
        self.band_cycle = QLabel()
        band.addRow(self.band_cycle)
        stars = section(column, "Stars")
        self.star_row = StillSpinBox(
            model.STAR_ROWS[1],
            "The row of World 1's star on the logo.",
            model.STAR_ROWS[0],
        )
        self.star_column = StillSpinBox(
            model.STAR_COLUMNS[1],
            "The column of World 1's star. Each later world's is two further.",
            model.STAR_COLUMNS[0],
        )
        self.star_score = StillSpinBox(
            model.SCORES[1],
            "The score from which a level has a star.",
            model.SCORES[0],
        )
        for text, box in (
            ("Row", self.star_row),
            ("Column", self.star_column),
            ("Score", self.star_score),
        ):
            box.valueChanged.connect(lambda _v: self._stars_typed())
            stars.addRow(text, box)
        tiles = section(column, "Extra tiles")
        self.tile_boxes: list[QComboBox] = []
        for slot in range(SLOTS):
            box = QComboBox()
            box.activated.connect(lambda _at, slot=slot: self._tile_chosen(slot))
            tiles.addRow(title_tiles.slot_text(slot), box)
            self.tile_boxes.append(box)
        tiles.addRow(note(TILES_NOTE))
        #: The slots as last shown; ``None`` where the table cannot be read.
        self.tile_slots: tuple[int | None, ...] | None = None
        self.show_tiles(None, (), False)
        column.addStretch(1)

        self.timing = QWidget()
        column = QVBoxLayout(self.timing)
        timing = section(column, "Timing")
        self.idle_box = StillSpinBox(
            0xFFFF,
            (
                "How long the title waits before the opening plays, in ticks of "
                "four frames."
            ),
            lowest=1,
        )
        self.idle_box.valueChanged.connect(self._idle_typed)
        self.idle_seconds = QLabel()
        idle = QHBoxLayout()
        idle.addWidget(self.idle_box, 1)
        idle.addWidget(self.idle_seconds)
        timing.addRow("Idle time", idle)
        self.turn_box = StillSpinBox(
            127, "How far the island turns each tick while waiting.", lowest=-128
        )
        self.yoshi_box = StillSpinBox(
            model.MOST_TO_YOSHI,
            "How far the island turns each tick toward Yoshi, after Start.",
            lowest=1,
        )
        for box in (self.turn_box, self.yoshi_box):
            box.valueChanged.connect(lambda _v: self._turn_typed())
        timing.addRow("Idle turn", self.turn_box)
        timing.addRow("Turn to Yoshi", self.yoshi_box)
        self.bands_form = section(column, "Sky bands")
        self.bands_note = note()
        self.bands_form.addRow(self.bands_note)
        self.band_boxes: list[StillSpinBox] = []
        self.band_words: list[QLabel] = []
        column.addStretch(1)
        #: What is off while the scene cannot be read: all but the strip.
        self._fields: list[QWidget] = [
            self.band_top,
            self.band_speed,
            self.band_step,
            self.star_row,
            self.star_column,
            self.star_score,
            self.timing,
        ]
        self._enable(False)

    # -- what is shown ---------------------------------------------------------

    def _enable(self, on: bool) -> None:
        for field in self._fields:
            field.setEnabled(on)

    def show_scene(self, scene: model.Scene | None) -> None:
        """``scene``'s fields; nothing for ``None``."""
        self.scene = scene
        self._enable(scene is not None)
        if scene is None:
            return
        self.idle_box.show_value(scene.idle_ticks)
        self.idle_seconds.setText(f"{model.seconds(scene.idle_ticks):.1f} s")
        self.turn_box.show_value(scene.turns[model.IDLE_TURN])
        self.yoshi_box.show_value(scene.to_yoshi)
        self.star_row.show_value(scene.stars.row)
        self.star_column.show_value(scene.stars.column)
        self.star_score.show_value(scene.stars.score)
        self.band_top.show_value(scene.color_band.top)
        self.band_speed.show_value(scene.color_band.speed)
        self.band_step.show_value(scene.color_band.line_step)
        self.band_cycle.setText(f"{model.cycle(scene.color_band)} ticks a cycle")
        self._show_bands(scene)

    def _show_bands(self, scene: model.Scene) -> None:
        bands = scene.sky_bands
        while len(self.band_boxes) < len(bands):
            number = len(self.band_boxes)
            box = StillSpinBox(model.MOST_LINES, lowest=1)
            box.valueChanged.connect(
                lambda value, number=number: self._band_typed(number, value)
            )
            words = QLabel()
            row = QHBoxLayout()
            row.addWidget(box)
            row.addWidget(words, 1)
            self.bands_form.addRow(f"Band {number + 1}", row)
            self.band_boxes.append(box)
            self.band_words.append(words)
        for number, (box, words, band) in enumerate(
            zip(self.band_boxes, self.band_words, bands, strict=False)
        ):
            box.show_value(band.lines)
            words.setText(band.words)
            box.setReadOnly(number == 0)
            box.setToolTip(
                f"The sky's own lines: what the other bands leave of {scene.split}."
                if number == 0
                else (
                    "This band's lines. The sky's band gives or takes the difference."
                )
            )
        self.bands_note.setText(
            f"Lines from the top. Together they reach line {scene.split}, where the "
            "island starts."
        )

    def show_tiles(
        self,
        slots: Sequence[int | None] | None,
        files: Sequence[GraphicsFile],
        on: bool,
    ) -> None:
        """Each tile slot's box: None, then what a slot offers of ``files``,
        the catalog (:func:`~shiny_egg.title_tiles.offered`), a slot's
        own file first where it is not among them, said as missing or as not
        fitting; on with Advanced title screen settings (``on``) and
        ``slots`` read."""
        self.tile_slots = None if slots is None else tuple(slots)
        offered = title_tiles.offered(files)
        listed = by_slot(files)
        for slot, box in enumerate(self.tile_boxes):
            held = None if slots is None else slots[slot]
            box.blockSignals(True)
            box.clear()
            box.addItem(NONE, None)
            if held is not None and all(one.ids[0] != held for one in offered):
                file = listed.get((LZ2_TABLE, held))
                if file is None:
                    text, tip = (
                        MISSING.format(name=file_name(LZ2_TABLE, held)),
                        MISSING_TIP,
                    )
                else:
                    text, tip = MISFIT.format(name=file.name), MISFIT_TIP
                box.addItem(text, held)
                box.setItemData(box.count() - 1, tip, Qt.ItemDataRole.ToolTipRole)
            for one in offered:
                box.addItem(one.name, one.ids[0])
                box.setItemData(
                    box.count() - 1, one.purpose, Qt.ItemDataRole.ToolTipRole
                )
            box.setCurrentIndex(box.findData(held) if held is not None else 0)
            box.setEnabled(on and slots is not None)
            box.setToolTip(
                TILES_TIP.format(range=title_tiles.slot_range(slot))
                if on
                else TILES_OFF
            )
            box.blockSignals(False)

    # -- the edits -------------------------------------------------------------

    def _tile_chosen(self, slot: int) -> None:
        number = self.tile_boxes[slot].currentData()
        if number == self.tile_slots[slot]:
            return
        self.edit.emit(
            lambda read: title_tiles.set_tile_slot(read, slot, number),
            title_tiles.TILE_SLOT_STEP.format(title_tiles.slot_range(slot)),
        )

    def _idle_typed(self, ticks: int) -> None:
        self.edit.emit(
            lambda read: model.set_idle_ticks(read, ticks), model.CHANGE_IDLE
        )

    def _turn_typed(self) -> None:
        idle, to_yoshi = self.turn_box.value(), self.yoshi_box.value()
        self.edit.emit(
            lambda read: model.set_turn_steps(read, idle, to_yoshi), model.CHANGE_TURN
        )

    def _stars_typed(self) -> None:
        row, column = self.star_row.value(), self.star_column.value()
        score = self.star_score.value()
        self.edit.emit(
            lambda read: model.set_stars(read, row, column, score), model.CHANGE_STARS
        )

    def _color_band_typed(self) -> None:
        top, speed = self.band_top.value(), self.band_speed.value()
        step = self.band_step.value()
        self.edit.emit(
            lambda read: model.set_band(read, top, speed, step), model.CHANGE_BAND
        )

    def _band_typed(self, number: int, value: int) -> None:
        """Band ``number`` given ``value`` lines, the sky's band giving or
        taking the difference, from the bands as the files hold them."""
        self.edit.emit(
            lambda read: model.set_sky_bands(
                read, model.with_band_lines(model.read(read).sky_bands, number, value)
            ),
            model.CHANGE_BANDS,
        )
