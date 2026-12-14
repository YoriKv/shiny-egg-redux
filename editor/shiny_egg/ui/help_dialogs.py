"""Help's two dialogs: the shortcut guide and About.

The guide is read from the live menu bar (:func:`shortcut_sections`), so a row
given a key is in it without being added here. A row the window renames sets a
``guideLabel`` property to the name the guide shows; a key a row writes after
a tab in its label, and does not register, is read as the menu draws it. A
submenu's rows are in its menu's section.

What no menu holds is :data:`MAIN_WINDOW`, :data:`LEVEL_CANVAS`,
:data:`MINIMAP`, :data:`PREVIEW`, :data:`TILEMAP_EDITOR`,
:data:`CUSTOM_TILES` and :data:`PIXEL_EDITOR`, written by hand: a gesture
or a bare key that changes is changed there too. Those of a view whose wheel
follows Editor Settings are shown through :func:`wheel_rows`. Only the
editors' tool rows are read, from their ``TOOL_SPECS``. The test window's
own keys are :func:`test_window_rows`, read from the keys it binds.

The guide opens on a filter box: a row stays while its section, name and keys
between them carry every word typed, in any order. Its page has as many
columns as :data:`COLUMN_CHARS`-wide columns fit across the window, and its
rows wrap.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QResizeEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from shiny_egg import APP_NAME, __version__, pixel_tools, tilemap_tools
from shiny_egg.text_search import holds_words
from shiny_egg.ui import editor_settings_dialog
from shiny_egg.ui.icon_font import app_pixmap
from shiny_egg.ui.keys import (
    ACTUAL_SIZE_KEY,
    ZOOM_IN_KEYS,
    ZOOM_OUT_KEY,
    key_text,
    label_text,
)
from shiny_egg.ui.messages import SectionHeader, close_box, filter_line
from shiny_egg.ui.play_window import MENUS as TEST_WINDOW_MENUS

#: One titled section of the guide: ``(title, [(what, keys), ...])``.
Section = tuple[str, list[tuple[str, str]]]

AUTHOR = "Epi"
HOMEPAGE = "https://github.com/YoriKv/shiny-egg-redux"
DISASSEMBLY = "https://github.com/Yoshifanatic1/SNES-ROM-Framework"

#: What the guide says in place of its rows when the filter leaves none.
NO_MATCH = "No shortcut matches."

#: A column of the guide's page, in average character widths.
COLUMN_CHARS = 64

#: The narrowest the guide goes, in average character widths.
MINIMUM_CHARS = 52

#: The guide's default height, in lines of text.
DEFAULT_LINES = 40

#: How a section's width is split between the names and the keys.
NAME_STRETCH = 3
KEY_STRETCH = 2

_PAGE_MARGIN = 12
_COLUMN_SPACING = 28

# The mouse's side buttons, anywhere in the window (`ui.side_buttons`).
MAIN_WINDOW: tuple[tuple[str, str], ...] = (
    ("Back / Forward along the places visited", "Mouse 4 / Mouse 5"),
)

# The gestures and bare keys of the level's canvas (`ui.canvas`,
# `ui.level_editing`), in the order a hand finds them: look around, pick
# something out, change it, put something new down.
LEVEL_CANVAS: tuple[tuple[str, str], ...] = (
    ("Scroll the view", "Scroll, or arrows over no selection"),
    ("Scroll the view across", "Shift + Scroll"),
    ("Pan the view", "Middle-button drag, or Space + drag"),
    ("Zoom, anchored on the pointer", "Ctrl + Scroll"),
    ("Select the object under the pointer", "Click"),
    ("Select the next object down a stack", "Click it again"),
    ("Add to or take from the selection", "Shift + click"),
    ("Box a selection; add a box to it", "Drag on bare level; Shift + drag"),
    ("Select a screen exit", "Click its label"),
    ("Open the level a warp leads to, at its landing", "Double-click its label"),
    ("Select a warp's arrival marker", "Click its glyph or its label"),
    ("Open the exit a warp lands from", "Double-click its arrival marker"),
    (
        "Open Project > World Map on a stage's entrance or checkpoint",
        "Double-click its flag",
    ),
    ("Move the selection", "Drag an object"),
    ("Resize the one object selected", "Drag its far edge or corner"),
    ("Move the selection a cell", "Arrow keys"),
    ("Move a screen exit to another screen", "Drag its label, or arrow keys"),
    (
        "Move where a warp lands, in its own level",
        "Drag its arrival marker, or arrow keys",
    ),
    (
        "Move where the world map enters a stage, or a checkpoint restarts",
        "Drag its flag, or arrow keys",
    ),
    ("Resize the object in hand, or the one selected", "Shift + arrows"),
    ("Delete the selection", "Backspace"),
    ("Take an object in hand", "Click its row in the object list"),
    ("Find every use of an object or sprite", "Shift + click its row in a list"),
    ("Take a custom tile in hand as a direct tile", "Click it in the Custom Tiles tab"),
    (
        "Take a rectangle of custom tiles in hand as a tile pattern",
        "Right-drag in the Custom Tiles tab",
    ),
    (
        "Open a custom tile in Level > Custom Tiles",
        "Double-click it in the Custom Tiles tab",
    ),
    (
        "Take a copy of the object under the pointer in hand; a direct tile or "
        "a tile pattern brings its tiles forward in the Custom Tiles tab",
        "Right-click",
    ),
    ("Place what is in hand: an object, or a paste", "Click"),
    ("Place the object in hand at a size", "Drag"),
    ("Place it and keep it in hand", "Shift + click"),
    ("Put down what is in hand", "Esc, or right-click over nothing"),
    ("Clear the selection", "Esc, or click bare level"),
)

MINIMAP: tuple[tuple[str, str], ...] = (
    ("Centre the view on a point of the level", "Click or drag"),
)

# The gestures of the picture Project > Graphics and Project > Tilemaps show a
# file in (`ui.tile_sheet`): the canvas's pan and zoom, and Shift's wheel.
PREVIEW: tuple[tuple[str, str], ...] = (
    ("Scroll the picture down, or across", "Scroll, or Shift + Scroll"),
    ("Pan the picture", "Middle-button drag, or Space + drag"),
    ("Zoom, anchored on the pointer", "Ctrl + Scroll"),
)


# The gestures of Project > World Map's map (`ui.world_map_window`,
# `shiny_egg.world_map_rows`).
WORLD_MAP: tuple[tuple[str, str], ...] = (
    ("Select a stage's Yoshi or a walk point", "Click it"),
    ("Move it, one step on release", "Drag"),
    ("Drop a drag", "Esc"),
    ("Nudge the selection a pixel, or eight", "Arrows, or Shift + Arrows"),
)


# The gestures of Project > Strings (`ui.strings_window`).
STRINGS: tuple[tuple[str, str], ...] = (
    (
        "Keep a message, intro story body, the ending or a credits page, one undo step",
        "Leave its field: Tab or a click away",
    ),
    ("Keep a level name's line", "Return, or leave the field"),
    ("Put a token in at the cursor", "Choose it from its group's menu"),
    (
        "Choose the message a slot shows, one undo step",
        "Double-click its Message cell, or F2 (Return on macOS); Esc leaves it",
    ),
    ("Edit a slot's message in Messages", "Its Edit button"),
    ("Start a credits line at a place", "[at x y] first on its line"),
    ("Centre a credits line under the one before", "Leave out its [at x y]"),
    ("Put a word gap after a credits letter", "Space"),
    ("Put n blank pixels after a credits letter", "[gap n]"),
)


def _tool_row(
    specs: Sequence[pixel_tools.ToolSpec] | Sequence[tilemap_tools.ToolSpec],
) -> tuple[str, str]:
    """An editor's tools, in its rail's order, and their number keys."""
    labels = [spec.label for spec in specs]
    return (
        f"Pick {', '.join(labels[:-1])} or {labels[-1]}",
        f"{specs[0].key} to {specs[-1].key}",
    )


# The editor window's keys and gestures in Tiles, titled Tilemap Editor
# (`ui.editor_window`, `ui.tiles_pane`, `ui.tilemap_canvas`,
# `shiny_egg.tilemap_tools`): its canvas pans and zooms as the preview does.
TILEMAP_EDITOR: tuple[tuple[str, str], ...] = (
    ("Paint the layer's pixels: Pixels mode", "E"),
    ("Show one layer alone and edit it", "Ctrl + 1, 2 or 3"),
    ("Show the layers together, a view only", "Ctrl + 4"),
    _tool_row(tilemap_tools.TOOL_SPECS),
    ("Take a tile in hand", "Click it in the picker"),
    ("Take a rectangle of tiles in hand", "Right-drag in the picker"),
    ("Lay what is in hand, and keep it", "Click with Pencil"),
    ("Paint with what is in hand, one undo step", "Drag with Pencil"),
    ("Flood the joined cells like the one clicked", "Click with Fill"),
    ("Change every cell like the one clicked", "Click with Replace"),
    ("Pick up the tile under the pointer", "Right-click, or Alt + click"),
    ("Pick up a rectangle of tiles", "Right-drag"),
    (
        "Put down what is in hand and go back to Select",
        "Esc, or right-click over nothing",
    ),
    ("Take back what was put down", "Pick Pencil, Fill or Replace"),
    ("Select a cell; box a rectangle of them", "Click; drag with Select"),
    ("Clear the selection", "Esc with Select, or click beside the tilemap"),
    ("Mirror the selection or the hand across / down", "H / V"),
    ("Flip each tile across / down where it stands", "Shift + H / Shift + V"),
    ("Blank the selection", "Delete or Backspace"),
)


# Level > Custom Tiles' keys and gestures (`ui.custom_tiles_window`,
# `ui.custom_tiles_parts`): its tile is painted as the Tilemap Editor's
# canvas is in Tiles, with the same picker.
CUSTOM_TILES: tuple[tuple[str, str], ...] = (
    ("Edit whole tiles / 8x8 cells", "1 / 2"),
    ("Show each tile's collision", "4"),
    ("Tiles: select a place, or sweep a rectangle", "Click / drag"),
    ("Tiles: move the selection, one undo step", "Drag it"),
    ("Tiles: arm Place in Level with a tile", "Double-click it"),
    ("Tiles: take a tile's four cells in hand", "Right-click it"),
    ("Tiles: mirror the selection as one picture across / down", "H / V"),
    ("Tiles: flip each tile where it stands", "Shift + H / Shift + V"),
    ("Take a character in hand, and edit cells", "Click it in the picker"),
    ("Take a block of cells in hand", "Right-drag in the picker or the sheet"),
    ("Cells: lay what is in hand, one undo step a stroke", "Click or drag"),
    ("Cells: pick up a cell's character, palette row and flips", "Right-click it"),
    ("Cells: select cells with nothing in hand", "Drag"),
    ("Cells: mirror what is in hand, or the cells selected", "H / V"),
    ("Cells: flip each cell where it stands", "Shift + H / Shift + V"),
    ("Delete the tiles, or blank the cells, selected", "Delete"),
    ("Put down what is in hand, else close", "Esc"),
    ("Show a behaviour's shape before choosing it", "Highlight its row"),
)


# The editor window's keys and gestures in Pixels, titled Pixel Editor
# (`ui.editor_window`, `ui.pixels_pane`, `ui.pixel_canvas`,
# `shiny_egg.pixel_tools`): its canvas pans and zooms as the preview does.
PIXEL_EDITOR: tuple[tuple[str, str], ...] = (
    ("Place tiles on the layer: Tiles mode, a tilemap open", "E"),
    ("Paint another layer of the tilemap open", "Ctrl + 1, 2 or 3"),
    _tool_row(pixel_tools.TOOL_SPECS),
    ("Paint with the tool, one undo step a stroke", "Drag"),
    ("Take the color under the pointer", "Right-click, or right-drag"),
    ("Select a square", "Shift + drag with Select"),
    ("Select the whole tile", "Double-click with Select"),
    ("Lift the selected pixels and move them", "Drag from inside the selection"),
    ("Land the pixels in the air, go back to Select, then drop the selection", "Esc"),
    ("Flip the selection across / down", "H / V"),
    ("Rotate a square selection right / left", "C / X"),
    ("Cycle the grid: none, tiles, pixels", "G"),
    ("Blank the selection", "Delete or Backspace"),
    ("Change a pen's color in the game, a project step", "Double-click the pen"),
)


def native(*keys: QKeySequence.StandardKey | str) -> str:
    """``keys`` in the platform's spelling, joined by commas."""
    return ", ".join(
        QKeySequence(key).toString(QKeySequence.SequenceFormat.NativeText)
        for key in keys
    )


#: A bare and a Ctrl wheel, swapped where Editor Settings has the wheel zoom.
_WHEEL_SWAP = {"Scroll": "Ctrl + Scroll", "Ctrl + Scroll": "Scroll"}


def wheel_rows(rows: Sequence[tuple[str, str]]) -> list[tuple[str, str]]:
    """``rows``, written for a wheel that scrolls and Ctrl's that zooms, with
    each alternative of a row's keys that is one of the two swapped where
    Editor Settings has the bare wheel zoom."""
    if not editor_settings_dialog.preferences().wheel_zooms:
        return list(rows)
    return [
        (name, ", or ".join(_WHEEL_SWAP.get(key, key) for key in keys.split(", or ")))
        for name, keys in rows
    ]


def _zoom_row() -> tuple[str, str]:
    """The editor window's zoom keys, which both its modes take."""
    return (
        "Zoom in, out, actual size",
        native(*ZOOM_IN_KEYS, ZOOM_OUT_KEY, ACTUAL_SIZE_KEY),
    )


def pixel_editor_rows() -> list[tuple[str, str]]:
    """:data:`PIXEL_EDITOR`, then its keys with modifiers in the platform's
    spelling."""
    standard = QKeySequence.StandardKey
    return [
        *PIXEL_EDITOR,
        (
            "Cut, copy, paste pixels",
            native(standard.Cut, standard.Copy, standard.Paste),
        ),
        ("Select all", native(standard.SelectAll)),
        (
            "Undo, redo the window's steps, in the mode each was made in",
            native(standard.Undo, standard.Redo),
        ),
        ("Save the pictures and tilemaps edited", native(standard.Save)),
        _zoom_row(),
    ]


def custom_tiles_rows() -> list[tuple[str, str]]:
    """:data:`CUSTOM_TILES`, then its clipboard's keys in the platform's
    spelling."""
    standard = QKeySequence.StandardKey
    return [
        *CUSTOM_TILES,
        (
            "Cut, copy, paste tiles or cells, at the grain in force",
            native(standard.Cut, standard.Copy, standard.Paste),
        ),
    ]


def tilemap_editor_rows() -> list[tuple[str, str]]:
    """:data:`TILEMAP_EDITOR`, then its clipboard's, the window's undo's,
    Save's and zoom's keys in the platform's spelling."""
    standard = QKeySequence.StandardKey
    return [
        *TILEMAP_EDITOR,
        (
            "Cut, copy, paste tiles",
            native(standard.Cut, standard.Copy, standard.Paste),
        ),
        ("Select all", native(standard.SelectAll)),
        (
            "Undo, redo the window's steps, in the mode each was made in",
            native(standard.Undo, standard.Redo),
        ),
        ("Save the tilemaps and pictures edited", native(standard.Save)),
        _zoom_row(),
    ]


def test_window_rows() -> list[tuple[str, str]]:
    """The test window's menu rows with a key
    (:data:`shiny_egg.ui.play_window.MENUS`), in its menus' order and the
    platform's spelling, every key of a row as its menu shows them."""
    found = []
    for _title, rows in TEST_WINDOW_MENUS:
        for row in rows:
            if row is None or row.key is None:
                continue
            if isinstance(row.key, QKeySequence.StandardKey):
                sequences = QKeySequence.keyBindings(row.key)
            else:
                keys = (row.key,) if isinstance(row.key, str) else row.key
                sequences = [QKeySequence(one) for one in keys]
            native_keys = (
                sequence.toString(QKeySequence.SequenceFormat.NativeText)
                for sequence in sequences
            )
            found.append((row.guide, " / ".join(native_keys)))
    return found


def shortcut_sections(window: QMainWindow) -> list[Section]:
    """The guide's contents: a section per menu with a key in it, then what
    no menu holds."""
    bar = window.menuBar()
    # Found as the bar's descendants and never through QAction.menu(), which
    # hands PySide6 ownership of the menu.
    menus = {menu.menuAction(): menu for menu in bar.findChildren(QMenu)}

    def entries(menu: QMenu) -> list[tuple[str, str]]:
        found = []
        for row in menu.actions():
            if row in menus:
                found += entries(menus[row])
            elif keys := key_text(row):
                found.append((label_text(row), keys))
        return found

    sections: list[Section] = []
    for holder in bar.actions():
        if rows := entries(menus[holder]):
            sections.append((label_text(holder), rows))
    sections.append(("Main Window", list(MAIN_WINDOW)))
    sections.append(("Level Canvas", wheel_rows(LEVEL_CANVAS)))
    sections.append(("Minimap", list(MINIMAP)))
    sections.append(("Graphics and Tilemaps", list(PREVIEW)))
    sections.append(("Tilemap Editor", tilemap_editor_rows()))
    sections.append(("Custom Tiles", custom_tiles_rows()))
    sections.append(("Pixel Editor", pixel_editor_rows()))
    sections.append(("World Map", list(WORLD_MAP)))
    sections.append(("Strings", list(STRINGS)))
    sections.append(("Test Window", test_window_rows()))
    return sections


def filtered_sections(sections: list[Section], query: str) -> list[Section]:
    """The rows whose section, name and keys carry every word of ``query``;
    a section left with none is dropped."""
    kept: list[Section] = []
    for title, entries in sections:
        rows = [
            (name, keys)
            for name, keys in entries
            if holds_words(f"{title} {name} {keys}", query)
        ]
        if rows:
            kept.append((title, rows))
    return kept


def _section_widget(title: str, entries: list[tuple[str, str]]) -> QWidget:
    """A bold caption over a rule, then names on the left and keys on the
    right."""
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(2)
    layout.addWidget(SectionHeader(title))
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(18)
    grid.setVerticalSpacing(1)
    # The columns split the width by their stretch and not by what a wrapped
    # label asks for, which squeezes one side while the other has room; no
    # label goes narrower than its longest word.
    grid.setColumnStretch(0, NAME_STRETCH)
    grid.setColumnStretch(1, KEY_STRETCH)
    top = Qt.AlignmentFlag.AlignTop
    for row, (name, keys) in enumerate(entries):
        for column, text, side in (
            (0, name, Qt.AlignmentFlag.AlignLeft),
            (1, keys, Qt.AlignmentFlag.AlignRight),
        ):
            label = QLabel(text)
            label.setWordWrap(True)
            label.setAlignment(side | top)
            policy = label.sizePolicy()
            policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
            label.setSizePolicy(policy)
            label.setMinimumWidth(label.minimumSizeHint().width())
            grid.addWidget(label, row, column)
    layout.addLayout(grid)
    return box


def _balanced_columns(sections: list[Section], count: int) -> list[list[Section]]:
    """``sections`` across ``count`` columns, whole and in order, each going
    to the column shortest so far."""
    columns: list[list[Section]] = [[] for _ in range(count)]
    heights = [0] * count
    for section in sections:
        target = heights.index(min(heights))
        columns[target].append(section)
        heights[target] += len(section[1]) + 2  # the rows, the caption, the rule
    return columns


class ShortcutGuide(QDialog):
    """Help > Shortcuts: every key and gesture the window answers to."""

    def __init__(self, sections: list[Section], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} - Shortcuts")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._sections = sections
        self._shown = sections
        char = self.fontMetrics().averageCharWidth()
        self._column_width = COLUMN_CHARS * char

        self._filter = filter_line("Filter")
        self._filter.textChanged.connect(self._apply_filter)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = self._build_body(2)

        layout = QVBoxLayout(self)
        layout.addWidget(self._filter)
        layout.addWidget(self._scroll)
        buttons = close_box(self)
        layout.addWidget(buttons)
        self.setMinimumWidth(MINIMUM_CHARS * char)
        # Two columns wide and DEFAULT_LINES tall, no taller than the page
        # needs, and no larger than the screen it opens on.
        margins = layout.contentsMargins()
        page = 2 * self._column_width + _COLUMN_SPACING + 2 * _PAGE_MARGIN
        wide = (
            page
            + self._scroll.verticalScrollBar().sizeHint().width()
            + margins.left()
            + margins.right()
        )
        tall = min(
            DEFAULT_LINES * self.fontMetrics().lineSpacing(),
            body.heightForWidth(page)
            + self._filter.sizeHint().height()
            + buttons.sizeHint().height()
            + 2 * layout.spacing()
            + margins.top()
            + margins.bottom(),
        )
        room = self.screen().availableSize()
        self.resize(min(wide, room.width() - 80), min(tall, room.height() - 80))
        self._filter.setFocus()

    def _column_count(self) -> int:
        """As many columns as fit across the page, one per section shown at
        most. The page is measured with the scroll bar, shown or not, so its
        coming and going never changes the count."""
        page = (
            self._scroll.width() - self._scroll.verticalScrollBar().sizeHint().width()
        )
        fit = page // self._column_width
        return max(1, min(fit, len(self._shown)))

    def _build_body(self, count: int) -> QWidget:
        """Lay the sections shown out as the scroll area's page, in ``count``
        columns. Rebuilt whole when the filter or the column count changes, so
        what is shown is balanced across the columns."""
        #: How many columns the page is laid out in.
        self.columns = count
        body = QWidget()
        columns = QHBoxLayout(body)
        columns.setContentsMargins(*[_PAGE_MARGIN] * 4)
        columns.setSpacing(_COLUMN_SPACING)
        if not self._shown:
            columns.addWidget(QLabel(NO_MATCH), 0, Qt.AlignmentFlag.AlignTop)
        for column in _balanced_columns(self._shown, self.columns):
            lane = QVBoxLayout()
            lane.setSpacing(14)
            for title, entries in column:
                lane.addWidget(_section_widget(title, entries))
            lane.addStretch(1)
            columns.addLayout(lane, 1)
        self._scroll.setWidget(body)  # the old page is deleted
        return body

    def _apply_filter(self, text: str) -> None:
        self._shown = filtered_sections(self._sections, text)
        self._build_body(self._column_count())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if (count := self._column_count()) != self.columns:
            self._build_body(count)


class AboutDialog(QDialog):
    """Help > About: what this is, its version, who wrote it, what it is
    built on, and the licence."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        icon = QLabel()
        icon.setPixmap(
            app_pixmap().scaled(
                64,
                64,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        icon.setAlignment(Qt.AlignmentFlag.AlignTop)

        # One rich-text label: the links open and the whole of it can be
        # selected for a bug report.
        text = QLabel(
            f"<h2 style='margin-bottom:2px'>{APP_NAME} {__version__}</h2>"
            "<p style='margin-top:0'>A Yoshi's Island romhack editor.</p>"
            f"<p>By <b>{AUTHOR}</b><br>"
            f"<a href='{HOMEPAGE}'>{HOMEPAGE}</a></p>"
            "<p>A project is built from a disassembly of Yoshi's Island based"
            " on <b>Yoshifanatic</b>'s, under the GPLv3, and assembled with"
            " <b>asar</b>, under the LGPLv3.<br>"
            f"<a href='{DISASSEMBLY}'>{DISASSEMBLY}</a></p>"
            "<p>The interface icons are <b>Material Symbols</b> by Google,"
            " under the Apache License 2.0; the controller buttons are"
            " <b>PromptFont</b> by Yukari Hafner, under the SIL Open Font"
            " License 1.1.</p>"
            "<p>Released under the GPLv3. Built on Python and Qt via PySide6,"
            " which is licensed under the LGPLv3; levels are loaded on the"
            " Mesen SNES core, which is GPLv3. Yoshi's Island is Nintendo's,"
            " and no game data is distributed with this editor.</p>"
        )
        text.setWordWrap(True)
        text.setOpenExternalLinks(True)
        text.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction
            | Qt.TextInteractionFlag.TextSelectableByMouse
        )

        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(icon)
        top.addWidget(text, 1)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(close_box(self))
        self.setMinimumWidth(440)
