"""Help's two dialogs: the shortcut guide and About.

The guide is read from the live menu bar (:func:`shortcut_sections`), so a row
given a key is in it without being added here. A row the window renames sets a
``guideLabel`` property to the name the guide shows; a key a row writes after
a tab in its label, and does not register, is read as the menu draws it. A
submenu's rows are in its menu's section.

What no menu holds is :data:`MAIN_WINDOW`, :data:`LEVEL_CANVAS`,
:data:`MINIMAP`, :data:`PREVIEW`, :data:`TILEMAP_EDITOR`, :data:`CUSTOM_TILES`,
:data:`PIXEL_EDITOR` and :data:`PALETTES`, written by hand: a gesture or a bare
key that changes is changed there too. Those of a view whose wheel follows
Editor Settings are shown through :func:`wheel_rows`, and the level canvas's
through :func:`canvas_rows`. Only the editors' tool rows are read, from their
``TOOL_SPECS``. The test window's own keys are :func:`test_window_rows`, read
from the keys it binds.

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
    canvas_keys,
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
    ("Go back / forward through places visited", "Mouse 4 / Mouse 5"),
)

# The gestures and bare keys of the level's canvas (`ui.canvas`,
# `ui.level_editing`), in the order a hand finds them: look around, pick
# something out, change it, put something new down.
LEVEL_CANVAS: tuple[tuple[str, str], ...] = (
    ("Scroll the view", "Scroll, or arrow keys with nothing selected"),
    ("Scroll the view sideways", "Shift + Scroll"),
    ("Pan the view", "Middle-button drag, or Space + drag"),
    ("Zoom at the pointer", "Ctrl + Scroll"),
    ("Select an object", "Click it"),
    ("Select the next object underneath", "Click it again"),
    ("Add to or remove from the selection", "Shift + click"),
    ("Select with a box", "Drag on empty space"),
    ("Add a box to the selection", "Shift + drag on empty space"),
    ("Select a screen exit", "Click its label"),
    ("Open the level a screen exit leads to", "Double-click its label"),
    ("Select a screen exit's landing", "Click it or its label"),
    ("Open the screen exit that lands there", "Double-click a landing"),
    ("Open a stage's entrance or checkpoint in the World Map", "Double-click its flag"),
    ("Move the selection", "Drag an object"),
    ("Move the selection along one axis", "Ctrl + drag an object"),
    ("Resize the selected object", "Drag its far edge or corner"),
    ("Move the selection one cell", "Arrow keys"),
    (
        "Move an autoscroller and its whole track",
        "Ctrl + drag, or Ctrl + arrow keys, while the track shows",
    ),
    ("Select an autoscroll checkpoint", "Click its box"),
    ("Move an autoscroll checkpoint", "Drag its box, or arrow keys"),
    ("Move a screen exit to another screen", "Drag its label, or arrow keys"),
    ("Move where a screen exit lands", "Drag its landing, or arrow keys"),
    ("Move a stage's entrance or checkpoint", "Drag its flag, or arrow keys"),
    ("Resize the object you are placing, or the selected one", "Shift + arrow keys"),
    ("Delete the selection", "Backspace"),
    ("Pick an object to place", "Click its row in the object list"),
    ("Find where an object or sprite is used", "Shift + click its row in a list"),
    (
        "Pick a custom tile to place as a direct tile",
        "Click it in the Custom Tiles tab",
    ),
    (
        "Pick a block of custom tiles to place as a tile pattern",
        "Right-drag in the Custom Tiles tab",
    ),
    (
        "Edit a custom tile in Level > Custom Tiles",
        "Double-click it in the Custom Tiles tab",
    ),
    (
        "Pick up a copy of the object under the pointer (custom tiles are also "
        "selected in the Custom Tiles tab)",
        "Right-click",
    ),
    ("Place the held object or paste", "Click"),
    ("Place the held object at a chosen size", "Drag"),
    ("Place it and keep holding it", "Shift + click"),
    ("Stop placing", "Esc, or right-click empty space"),
    ("Clear the selection", "Esc, or click empty space"),
)

#: The rows of :data:`LEVEL_CANVAS` whose Shift and Ctrl Editor Settings swaps.
SWAPPED_ROWS = frozenset(
    {
        "Add to or remove from the selection",
        "Add a box to the selection",
        "Move the selection along one axis",
        "Move an autoscroller and its whole track",
    }
)

MINIMAP: tuple[tuple[str, str], ...] = (
    ("Center the view on a point of the level", "Click or drag"),
)

# The gestures of the picture Project > Graphics and Project > Tilemaps show a
# file in (`ui.tile_sheet`): the canvas's pan and zoom, and Shift's wheel.
PREVIEW: tuple[tuple[str, str], ...] = (
    ("Scroll the picture", "Scroll"),
    ("Scroll the picture sideways", "Shift + Scroll"),
    ("Pan the picture", "Middle-button drag, or Space + drag"),
    ("Zoom at the pointer", "Ctrl + Scroll"),
)


# The gestures of Project > World Map's map (`ui.world_map_window`,
# `shiny_egg.world_map_rows`).
WORLD_MAP: tuple[tuple[str, str], ...] = (
    ("Select a stage's Yoshi or a walk point", "Click it"),
    ("Move it", "Drag"),
    ("Cancel a drag", "Esc"),
    ("Move the selection 1 pixel, or 8", "Arrow keys, or Shift + arrow keys"),
)


# The gestures of Project > Title Screen (`ui.title_screen_window`).
TITLE_SCREEN: tuple[tuple[str, str], ...] = (
    ("Change a letter band color", "Double-click its swatch, or Return"),
    ("Select an island object", "Click it on either picture, or its row"),
    ("Move it", "Drag it on the flat island"),
    ("Add an object, a copy of the selected one", "Add Object"),
    ("Delete the selected object", "Delete, or Delete Object"),
    ("Run the title, a tick each four frames", "Play; again to stop"),
    (
        "Play the title, or the island after its world, in the test window",
        "Test Title Screen",
    ),
    ("Cancel a drag", "Esc"),
    ("Move the selection 1 unit, or 8", "Arrow keys, or Shift + arrow keys"),
    (
        "Give a cloud band lines",
        "Its box in Sky & Timing; the sky's band gives them",
    ),
    (
        "Show the night island on a world's title",
        "Version, with Advanced title screen settings on",
    ),
    (
        "Load a graphics file into the title's extra tiles",
        "Logo tab: Extra tiles, with Advanced title screen settings on",
    ),
    (
        "Reroute Yoshi's walk after a castle",
        "Walk tab: drag a point; Add Point, Remove Point",
    ),
)


# The gestures of Project > Strings (`ui.strings_window`).
STRINGS: tuple[tuple[str, str], ...] = (
    (
        "Finish editing a message, the intro story, the ending or a credits page",
        "Tab, or click outside the field",
    ),
    ("Finish editing a level name line", "Return, or leave the field"),
    ("Insert a token at the cursor", "Choose it from its menu"),
    (
        "Change which message a slot shows",
        "Double-click its Message cell, or F2 (Return on macOS); Esc cancels",
    ),
    ("Edit a slot's message in the Messages tab", "Click its Edit button"),
    ("Place a credits line at a position", "Start the line with [at x y]"),
    ("Center a credits line under the previous one", "Leave out [at x y]"),
    ("Add a word gap after a credits letter", "Space"),
    ("Add n blank pixels after a credits letter", "[gap n]"),
)


def _tool_row(
    specs: Sequence[pixel_tools.ToolSpec] | Sequence[tilemap_tools.ToolSpec],
) -> tuple[str, str]:
    """An editor's tools, in its rail's order, and their number keys: a run
    from 1, and the 0 after the 9 said on its own."""
    labels = [spec.label for spec in specs]
    run = specs[:-1] if specs[-1].key == "0" else specs
    keys = f"{run[0].key} to {run[-1].key}"
    return (
        f"Choose the {', '.join(labels[:-1])} or {labels[-1]} tool",
        keys if run is specs else f"{keys}, 0",
    )


# The editor window's keys and gestures in Tiles, titled Tilemap Editor
# (`ui.editor_window`, `ui.tiles_pane`, `ui.tilemap_canvas`,
# `shiny_egg.tilemap_tools`): its canvas pans and zooms as the preview does.
TILEMAP_EDITOR: tuple[tuple[str, str], ...] = (
    ("Switch to Pixels mode to paint the layer", "E"),
    ("Show and edit one layer alone", "Ctrl + 1, 2 or 3"),
    ("Show all layers together (view only)", "Ctrl + 4"),
    _tool_row(tilemap_tools.TOOL_SPECS),
    ("Pick a tile to place", "Click a tile in the picker"),
    ("Pick a block of tiles to place", "Right-drag in the picker"),
    ("Place the picked tiles", "Click with Pencil"),
    ("Paint with the picked tiles", "Drag with Pencil"),
    ("Fill the connected area of matching tiles", "Click with Fill"),
    ("Replace every matching tile", "Click with Replace"),
    ("Pick up the tile under the pointer", "Right-click, or Alt + click"),
    ("Pick up a block of tiles", "Right-drag"),
    ("Stop placing and go back to Select", "Esc, or right-click beside the tilemap"),
    ("Pick the previous tiles again", "Choose Pencil, Fill or Replace"),
    ("Select a cell", "Click with Select"),
    ("Select a rectangle of cells", "Drag with Select"),
    ("Clear the selection", "Esc with Select, or click beside the tilemap"),
    ("Mirror the selection or picked tiles horizontally / vertically", "H / V"),
    ("Flip each tile in place horizontally / vertically", "Shift + H / Shift + V"),
    ("Erase the selection", "Delete or Backspace"),
)


# Level > Custom Tiles' keys and gestures (`ui.custom_tiles_window`,
# `ui.custom_tiles_parts`): its tile is painted as the Tilemap Editor's
# canvas is in Tiles, with the same picker.
CUSTOM_TILES: tuple[tuple[str, str], ...] = (
    ("Edit whole tiles / 8x8 cells", "1 / 2"),
    ("Show each tile's collision", "4"),
    ("Tiles: select a tile, or a rectangle of them", "Click / drag"),
    ("Tiles: move the selection", "Drag it"),
    ("Tiles: pick up a tile to place in the level", "Double-click it"),
    ("Tiles: pick up a tile's four cells", "Right-click it"),
    ("Tiles: mirror the selection horizontally / vertically", "H / V"),
    ("Tiles: flip each tile in place", "Shift + H / Shift + V"),
    ("Pick a character to place, and edit cells", "Click it in the picker"),
    ("Pick a block of cells to place", "Right-drag in the picker or the sheet"),
    ("Cells: place the picked cells", "Click or drag"),
    ("Cells: pick up a cell's character, palette row and flips", "Right-click it"),
    ("Cells: select cells when none are picked", "Drag"),
    ("Cells: mirror the picked or selected cells", "H / V"),
    ("Cells: flip each cell in place", "Shift + H / Shift + V"),
    ("Delete the selected tiles, or erase the selected cells", "Delete"),
    ("Stop placing, or close the window", "Esc"),
    ("Preview a behavior's shape before choosing it", "Highlight its row"),
)


# The editor window's keys and gestures in Pixels, titled Pixel Editor
# (`ui.editor_window`, `ui.pixels_pane`, `ui.pixel_canvas`,
# `shiny_egg.pixel_tools`): its canvas pans and zooms as the preview does.
PIXEL_EDITOR: tuple[tuple[str, str], ...] = (
    ("Switch to Tiles mode (with a tilemap open)", "E"),
    ("Paint another layer of the open tilemap", "Ctrl + 1, 2 or 3"),
    _tool_row(pixel_tools.TOOL_SPECS),
    ("Paint with the current tool", "Drag"),
    ("Pick the color under the pointer", "Right-click, or right-drag"),
    ("Select a square", "Shift + drag with Select"),
    ("Select the whole tile", "Double-click with Select"),
    ("Move the selected pixels", "Drag inside the selection"),
    ("Drop moved pixels, then clear the selection", "Esc"),
    ("Flip the selection horizontally / vertically", "H / V"),
    ("Rotate a square selection clockwise / counterclockwise", "C / X"),
    ("Cycle the grid: none, tiles, pixels", "G"),
    ("Erase the selection", "Delete or Backspace"),
    ("Change a palette color", "Double-click a pen"),
)


# Project > Palettes' and the gradient window's keys and gestures
# (`ui.color_window`, `ui.swatch_grid`).
PALETTES: tuple[tuple[str, str], ...] = (
    ("Change a color", "Double-click it, or Return"),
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


def canvas_rows() -> list[tuple[str, str]]:
    """:data:`LEVEL_CANVAS` as Editor Settings has the wheel, and Shift and
    Ctrl in :data:`SWAPPED_ROWS`."""
    return [
        (name, canvas_keys(keys) if name in SWAPPED_ROWS else keys)
        for name, keys in wheel_rows(LEVEL_CANVAS)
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
            "Undo, redo (switches to the mode of the change)",
            native(standard.Undo, standard.Redo),
        ),
        ("Save edited pictures and tilemaps", native(standard.Save)),
        _zoom_row(),
    ]


def palettes_rows() -> list[tuple[str, str]]:
    """:data:`PALETTES`, then its clipboard's keys in the platform's
    spelling."""
    standard = QKeySequence.StandardKey
    return [
        *PALETTES,
        ("Copy, paste a color", native(standard.Copy, standard.Paste)),
    ]


def custom_tiles_rows() -> list[tuple[str, str]]:
    """:data:`CUSTOM_TILES`, then its clipboard's keys in the platform's
    spelling."""
    standard = QKeySequence.StandardKey
    return [
        *CUSTOM_TILES,
        (
            "Cut, copy, paste tiles or cells, whichever you are editing",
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
            "Undo, redo (switches to the mode of the change)",
            native(standard.Undo, standard.Redo),
        ),
        ("Save edited tilemaps and pictures", native(standard.Save)),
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
    sections.append(("Level Canvas", canvas_rows()))
    sections.append(("Minimap", list(MINIMAP)))
    sections.append(("Graphics and Tilemaps", list(PREVIEW)))
    sections.append(("Tilemap Editor", tilemap_editor_rows()))
    sections.append(("Custom Tiles", custom_tiles_rows()))
    sections.append(("Pixel Editor", pixel_editor_rows()))
    sections.append(("Palettes", palettes_rows()))
    sections.append(("World Map", list(WORLD_MAP)))
    sections.append(("Title Screen", list(TITLE_SCREEN)))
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
