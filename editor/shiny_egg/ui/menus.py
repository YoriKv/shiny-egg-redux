"""The main window's menu bar, and the rows the window keeps in step.

Help > Shortcuts reads this bar (:mod:`shiny_egg.ui.help_dialogs`): a row the
window renames carries the name the guide shows as its ``guideLabel``. A
setting of more than two values is a submenu of radio rows and a Cycle row
whose bare key is the canvas's (:func:`_setting`).
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject
from PySide6.QtGui import QAction, QActionGroup, QColor, QKeySequence
from PySide6.QtWidgets import QColorDialog, QMenu, QWidget

from shiny_egg import APP_NAME, autoscroll
from shiny_egg.parallax import Snap
from shiny_egg.ui.editing_kinds import Editing, RecordKind, Tracks
from shiny_egg.ui.keys import (
    ACTUAL_SIZE_KEY,
    CAMERA_PREVIEW_KEY,
    REDO_KEYS,
    RENDER_ONLY_KEY,
    ZOOM_IN_KEYS,
    ZOOM_OUT_KEY,
    label_text,
)
from shiny_egg.ui.level_tab import CAMERA_ZOOMS
from shiny_egg.ui.render import Grid, Group
from shiny_egg.ui.theme import Theme, saved_theme
from shiny_egg.ui.toolbars import RadioGroup

if TYPE_CHECKING:
    from shiny_egg.ui.level_pane import LevelPane
    from shiny_egg.ui.main_window import MainWindow


@dataclass
class Actions:
    """The rows the window enables, fills or reads."""

    #: Enabled only while there is something unsaved.
    save: QAction
    build: QAction
    #: The projects on disk, rebuilt each time it opens.
    open_project: QMenu
    features: QAction
    open_level: QAction
    close_level: QAction
    header: QAction
    level_graphics: QAction
    custom_tiles: QAction
    exit_map: QAction
    #: Enabled while the current tab's level is other than the cartridge's.
    revert_level: QAction
    #: Each enabled while the current tab has its picture.
    reroll: QAction
    export_png: QAction
    place_start: QAction
    #: Test's rows that test the current tab's level, which needs no
    #: picture: a run enters a level the canvas does not draw.
    test_level: QAction
    clean_test_level: QAction
    test_level_externally: QAction
    #: Enabled while a project is open and an external emulator is chosen.
    test_rom_externally: QAction
    #: Enabled while a project is open and the emulator is Mesen or BizHawk.
    test_map_externally: QAction
    next_level: QAction
    previous_level: QAction
    #: Each enabled while the trail has a place that way.
    back: QAction
    forward: QAction
    zoom_in: QAction
    zoom_out: QAction
    actual_size: QAction
    #: View > Layer 1, Layer 2, Layer 3, Background Color and Sprites, each
    #: checked while that part of the level shows.
    layer_1: QAction
    layer_2: QAction
    layer_3: QAction
    background_color: QAction
    sprites: QAction
    #: View > Grid's rows, one per :class:`Grid` as its ``data``, and its
    #: Cycle row, which triggers the next of them.
    grid: RadioGroup
    cycle_grid: QAction
    #: View > Canvas Color and Grid Color, each asking for a color.
    canvas_color: QAction
    grid_color: QAction
    #: View > Sprite Editing and Object Editing, each as View > Grid is,
    #: their rows' ``data`` an :class:`Editing`.
    sprite_editing: RadioGroup
    cycle_sprite_editing: QAction
    object_editing: RadioGroup
    cycle_object_editing: QAction
    #: View > Exits, checked while the screen exits show and can be picked.
    exits: QAction
    #: View > Collision, checked while the collision overlay shows.
    collision: QAction
    #: View > Autoscrollers, its rows, each row's ``data`` a :class:`Tracks`
    #: or the uid of an autoscroller the current tab's level places, and its
    #: Cycle row.
    autoscrollers_menu: QMenu
    autoscrollers: RadioGroup
    cycle_autoscrollers: QAction
    #: View > Render Only and Camera Preview, each checked while it is on;
    #: Camera Zoom's rows, one per zoom as its ``data``; Camera Snap's, one
    #: per :class:`Snap`; and Mask Outside Camera, checked while it masks.
    render_only: QAction
    camera_preview: QAction
    camera_zoom: QActionGroup
    camera_snap: QActionGroup
    camera_mask: QAction
    #: View > Theme, a row per theme whose ``data`` is the theme.
    theme: QActionGroup
    #: Edit's rows, each enabled while it has something to act on. Undo and
    #: Redo are renamed for the step they would cross.
    undo: QAction
    redo: QAction
    cut: QAction
    copy: QAction
    paste: QAction
    duplicate: QAction
    delete: QAction
    select_all: QAction
    copy_info: QAction
    bring_forward: QAction
    send_back: QAction
    add_exit: QAction
    #: Enabled while the selection is all of one object or sprite.
    find_uses: QAction
    #: Panels > Status Log, as the status bar's button.
    status_log: QAction
    #: The rows enabled while a project is open.
    needs_project: tuple[QAction, ...]
    #: The rows enabled while a tab is open.
    needs_tab: tuple[QAction, ...]


def step(group: QActionGroup) -> None:
    """Trigger the row after ``group``'s checked one, wrapping: triggered and
    not checked, so the group's own handler applies it."""
    rows = group.actions()
    at = next((index for index, row in enumerate(rows) if row.isChecked()), -1)
    rows[(at + 1) % len(rows)].trigger()


def check(group: QActionGroup, data: object) -> None:
    """Check ``group``'s row whose ``data`` is ``data``, triggering nothing:
    the setting is already so."""
    next(row for row in group.actions() if row.data() == data).setChecked(True)


def _action(
    menu: QMenu,
    text: str,
    shortcut: QKeySequence.StandardKey | str | None,
    slot: Callable[[], object],
) -> QAction:
    row = menu.addAction(text)
    if shortcut is not None:
        row.setShortcut(QKeySequence(shortcut))
    row.triggered.connect(lambda _checked=False: slot())
    return row


def _shows(
    menu: QMenu, text: str, shortcut: str, pane: LevelPane, group: Group
) -> QAction:
    """A checkable row that shows or hides ``group`` on every tab."""
    row = menu.addAction(text)
    row.setShortcut(QKeySequence(shortcut))
    row.setCheckable(True)
    row.setChecked(pane.shown(group))
    row.toggled.connect(lambda shown: pane.set_shown(group, shown))
    return row


def _radio_row(menu: QMenu, group: RadioGroup, data: object, text: str) -> QAction:
    """A row of ``group``, unchecked, for the caller to put in ``menu``."""
    row = QAction(text, menu)
    row.setCheckable(True)
    row.setData(data)
    return group.addAction(row)


def _radio[T](
    menu: QMenu,
    owner: QObject,
    rows: Sequence[tuple[T, str]],
    current: T,
    apply: Callable[[T], object],
) -> RadioGroup:
    """An exclusive radio row in ``menu`` per value of ``rows``, its
    ``data`` the value, ``current`` checked and ``apply`` called with the
    one chosen; the group is ``owner``'s."""
    group = RadioGroup(owner)
    for member, text in rows:
        menu.addAction(_radio_row(menu, group, member, text))
    check(group, current)
    group.triggered.connect(lambda chosen: apply(chosen.data()))
    return group


def _setting(
    submenu: QMenu,
    rows: Sequence[tuple[Enum, str]],
    current: Enum,
    apply: Callable[[Enum], object],
    key: str,
    pane: LevelPane,
) -> tuple[RadioGroup, QAction]:
    """Fill ``submenu`` with the radio rows of ``rows`` (:func:`_radio`);
    then Cycle, which steps to the next row, wrapping, on a bare ``key`` on
    the canvas. Named and not bound, as = and - are, so it never fires while
    a text field has the keyboard; the guide calls it Cycle and the
    submenu's title."""
    group = _radio(submenu, submenu, rows, current, apply)
    submenu.addSeparator()
    cycle = _action(submenu, f"C&ycle\t{key}", None, lambda: step(group))
    cycle.setProperty("guideLabel", f"Cycle {label_text(submenu.menuAction())}")
    pane.bind_key(key, cycle.trigger)
    return group, cycle


def _autoscrollers(
    submenu: QMenu, key: str, pane: LevelPane
) -> tuple[RadioGroup, QAction]:
    """Fill ``submenu`` as :func:`_setting` does, with a row after Off and On
    for each autoscroller the current tab's level places: its number, 0 for
    ``$1CA``, and its cell. The rows and the one checked follow the current
    tab."""

    def choose(shown: Tracks | int) -> None:
        if isinstance(shown, Tracks):
            pane.set_autoscrollers(shown)
        else:
            pane.show_autoscroller(shown)

    group, cycle = _setting(
        submenu,
        ((Tracks.OFF, "&Off"), (Tracks.ON, "O&n")),
        pane.autoscrollers,
        choose,
        key,
        pane,
    )
    # With no row between them, Qt draws the two separators as one.
    end = submenu.insertSeparator(cycle)
    rows: list[QAction] = []
    numbers = autoscroll.sprites()

    def follow() -> None:
        editor = pane.editor
        placed = () if editor is None else editor.placed_autoscrollers
        listed = [
            (
                one.uid,
                f"{numbers.index(one.sprite.id)}: {one.sprite.x}, {one.sprite.y}",
            )
            for one in placed
        ]
        if listed != [(row.data(), row.text()) for row in rows]:
            for row in rows:
                group.removeAction(row)
                submenu.removeAction(row)
                row.deleteLater()
            rows[:] = [_radio_row(submenu, group, *one) for one in listed]
            submenu.insertActions(end, rows)
        shown = None if editor is None else editor.always_shown
        check(group, pane.autoscrollers if shown is None else shown)

    pane.changed.connect(follow)
    pane.autoscrollers_set.connect(follow)
    return group, cycle


def _pick_color(
    parent: QWidget,
    title: str,
    current: QColor,
    apply: Callable[[QColor], object],
) -> None:
    """Ask for an opaque color, starting on ``current``, and ``apply`` the
    one chosen; a cancel applies nothing."""
    chosen = QColorDialog.getColor(current, parent, title)
    if chosen.isValid():
        apply(chosen)


#: Level > Level Graphics' status tip.
LEVEL_GRAPHICS_TIP = "Choose which graphics files the current level loads."
#: Level > Revert Level's status tip.
REVERT_LEVEL_TIP = "Revert to the stock version of the level."
#: Level > Custom Tiles' status tip.
CUSTOM_TILES_TIP = (
    "Paint your own tiles from the current level's graphics and choose how each "
    "behaves."
)

#: A kind's editing rows.
EDITING_ROWS = (
    (Editing.OFF, "&Off"),
    (Editing.ON, "O&n"),
    (Editing.OUTLINES, "On with Out&lines"),
)


def build(window: MainWindow) -> Actions:
    """Fill ``window``'s menu bar."""
    file_menu = window.menuBar().addMenu("&File")
    _action(
        file_menu, "&New Project...", QKeySequence.StandardKey.New, window.new_project
    )
    open_project = file_menu.addMenu("&Open Project")
    open_project.aboutToShow.connect(window.fill_project_menu)
    close_project = _action(file_menu, "&Close Project", None, window.close_project)
    file_menu.addSeparator()
    save = _action(file_menu, "&Save", QKeySequence.StandardKey.Save, window.save)
    file_menu.addSeparator()
    build = _action(file_menu, "&Build", "Ctrl+B", window.build_project)
    export = _action(file_menu, "&Export ROM...", None, window.export_rom)
    export_headered = _action(
        file_menu,
        "Export &Headered ROM...",
        None,
        lambda: window.export_rom(with_header=True),
    )
    export_patch = _action(file_menu, "Export &BPS Patch...", None, window.export_patch)
    import_rom = _action(file_menu, "&Import ROM...", None, window.import_rom)
    add_song = _action(file_menu, "&Add Song...", None, window.add_song)
    file_menu.addSeparator()
    _action(file_menu, "Open Projects &Folder", None, window.reveal_projects)
    _action(file_menu, "Bac&kup Settings...", None, window.backup_settings)
    _action(file_menu, "E&ditor Settings...", None, window.editor_settings)
    file_menu.addSeparator()
    # Spelled out: Qt's StandardKey.Quit is empty on Windows. Ctrl is Cmd on
    # macOS, so this is the key every platform's applications quit with.
    _action(file_menu, "E&xit", "Ctrl+Q", window.close)
    # Each row acts on the tab current when it fires, and is enabled only
    # while there is one.
    pane = window.level_pane
    edit_menu = window.menuBar().addMenu("&Edit")
    # Undo and Redo are the pane's: the tab's steps and the project's.
    undo = _action(edit_menu, "&Undo", QKeySequence.StandardKey.Undo, pane.undo)
    redo = _action(edit_menu, "&Redo", None, pane.redo)
    redo.setShortcuts(list(REDO_KEYS))
    undo.setProperty("guideLabel", "Undo")
    redo.setProperty("guideLabel", "Redo")
    edit_menu.addSeparator()
    # The clipboard is the pane's: one for every tab.
    cut = _action(edit_menu, "Cu&t", QKeySequence.StandardKey.Cut, pane.cut)
    copy = _action(edit_menu, "&Copy", QKeySequence.StandardKey.Copy, pane.copy)
    paste = _action(edit_menu, "&Paste", QKeySequence.StandardKey.Paste, pane.paste)
    duplicate = _action(
        edit_menu, "Dup&licate", "Ctrl+D", lambda: pane.editor.duplicate()
    )
    delete = _action(
        edit_menu,
        "&Delete",
        QKeySequence.StandardKey.Delete,
        lambda: pane.editor.delete(),
    )
    select_all = _action(
        edit_menu,
        "Select &All",
        QKeySequence.StandardKey.SelectAll,
        lambda: pane.editor.select_all(),
    )
    # For debugging: the selection as text an agent can find it by.
    copy_info = _action(edit_menu, "Copy Object &Info", "Ctrl+I", pane.copy_info)
    edit_menu.addSeparator()
    # The keys are named and not bound: a bare = or - is the canvas's
    # (LevelEditor.key_pressed), and would otherwise fire in a text box.
    bring_forward = _action(
        edit_menu, "Bring &Forward\t=", None, lambda: pane.editor.reorder(forward=True)
    )
    send_back = _action(
        edit_menu, "Send &Back\t-", None, lambda: pane.editor.reorder(forward=False)
    )
    edit_menu.addSeparator()
    add_exit = _action(
        edit_menu, "Add Screen E&xit", None, lambda: pane.editor.arm_exit()
    )
    edit_menu.addSeparator()
    find = _action(edit_menu, "&Find...", QKeySequence.StandardKey.Find, window.find)
    find_uses = _action(
        edit_menu,
        "Find &Uses of Selection",
        "Ctrl+Shift+F",
        window.find_selection_uses,
    )
    # The editor's own emulator, then the person's, then what both use.
    test_menu = window.menuBar().addMenu("&Test")
    testing = window.testing
    # Named and not bound, as Bring Forward is: R is the canvas's key.
    place_start = _action(
        test_menu, "Place Test &Start\tR", None, pane.place_start_mid_view
    )
    place_start.setProperty(
        "guideLabel",
        "Place the test start under the pointer, or remove it",
    )
    test_menu.addSeparator()
    test_level = _action(test_menu, "&Test Level", "Ctrl+R", testing.test_level)
    clean_test_level = _action(
        test_menu,
        "C&lean Test Level",
        None,
        lambda: testing.test_level(clean=True),
    )
    test_map = _action(test_menu, "Test &World Map", None, testing.test_map)
    test_rom = _action(test_menu, "Test &ROM", None, testing.test_rom)
    test_menu.addSeparator()
    test_level_externally = _action(
        test_menu, "Test Level E&xternally", None, testing.test_level_externally
    )
    test_map_externally = _action(
        test_menu, "Test World Map Externall&y", None, testing.test_map_externally
    )
    test_rom_externally = _action(
        test_menu, "Test R&OM Externally", None, testing.test_rom_externally
    )
    test_menu.addSeparator()
    _action(test_menu, "Test O&ptions...", None, testing.edit_options)
    _action(test_menu, "&Edit Test Controls...", None, testing.edit_controls)
    _action(test_menu, "External E&mulator...", None, testing.choose_emulator)
    project_menu = window.menuBar().addMenu("&Project")
    features = _action(project_menu, "&Features...", None, window.edit_features)
    patches = _action(project_menu, "Pa&tches...", None, window.edit_patches)
    files = _action(project_menu, "Fil&es...", None, window.view_files)
    memory_map = _action(project_menu, "&Memory Map...", None, window.view_memory_map)
    project_menu.addSeparator()
    title_screen = _action(
        project_menu, "Title Scree&n...", None, window.view_title_screen
    )
    world_map = _action(project_menu, "&World Map...", None, window.view_world_map)
    levels = _action(project_menu, "&Levels...", None, window.view_levels)
    scroll_settings = _action(
        project_menu, "&BG Scroll Settings...", None, window.view_scroll_settings
    )
    project_menu.addSeparator()
    yoshi = _action(project_menu, "&Yoshi...", None, window.view_yoshi)
    sprites = _action(project_menu, "Sp&rites...", None, window.view_sprites)
    project_menu.addSeparator()
    graphics = _action(project_menu, "&Graphics...", None, window.view_graphics)
    tilemaps = _action(project_menu, "T&ilemaps...", None, window.view_tilemaps)
    palettes = _action(project_menu, "&Palettes...", None, window.view_palettes)
    audio = _action(project_menu, "&Audio...", None, window.view_audio)
    strings = _action(project_menu, "&Strings...", None, window.view_strings)
    level_menu = window.menuBar().addMenu("&Level")
    open_level = _action(level_menu, "&Open Level...", "Ctrl+L", window.find_level)
    close_level = _action(
        level_menu, "&Close Level", "Ctrl+W", lambda: pane.close_level(pane.level)
    )
    duplicate_level = _action(
        level_menu, "D&uplicate Level...", None, window.duplicate_level
    )
    revert_level = _action(level_menu, "Re&vert Level...", None, window.revert_level)
    revert_level.setStatusTip(REVERT_LEVEL_TIP)
    export_png = _action(level_menu, "E&xport as PNG...", None, window.export_level_png)
    level_menu.addSeparator()
    header = _action(level_menu, "Level &Header...", None, window.view_header)
    level_graphics = _action(
        level_menu, "Level &Graphics...", None, window.view_level_graphics
    )
    level_graphics.setStatusTip(LEVEL_GRAPHICS_TIP)
    colors = _action(level_menu, "Level Co&lors...", None, window.view_level_colors)
    custom_tiles = _action(
        level_menu, "Custom &Tiles...", None, window.view_custom_tiles
    )
    custom_tiles.setStatusTip(CUSTOM_TILES_TIP)
    exit_map = _action(level_menu, "&Exits Map...", None, window.view_exit_map)
    statistics = _action(level_menu, "&Statistics...", None, window.view_statistics)
    level_menu.addSeparator()
    reroll = _action(level_menu, "Re&roll Decorations", "Ctrl+Shift+R", pane.reroll)
    level_menu.addSeparator()
    # Rows, so the keys work wherever the keyboard is in the window: a tab
    # bar's own Ctrl+Tab needs the keyboard inside it. Spelled out: the
    # platform's own set for these has the mouse's Back and Forward in it.
    # Qt's Ctrl is Cmd on macOS, where Cmd+Tab is the system's, so there it
    # is Meta, the key marked Control.
    tab = "Meta" if sys.platform == "darwin" else "Ctrl"
    previous_level = _action(
        level_menu, "&Previous Level", None, lambda: pane.step_level(-1)
    )
    # Shift and Tab arrive as Backtab on some platforms.
    previous_level.setShortcuts([f"{tab}+Shift+Tab", f"{tab}+Shift+Backtab"])
    next_level = _action(
        level_menu, "&Next Level", f"{tab}+Tab", lambda: pane.step_level(1)
    )
    # A browser's keys, spelled out for the same reason; the mouse's side
    # buttons are ui.side_buttons'.
    back = _action(level_menu, "&Back", "Alt+Left", pane.go_back)
    forward = _action(level_menu, "&Forward", "Alt+Right", pane.go_forward)
    view_menu = window.menuBar().addMenu("&View")
    zoom_in = _action(view_menu, "Zoom &In", None, lambda: pane.view.zoom_in())
    zoom_in.setShortcuts([QKeySequence(key) for key in ZOOM_IN_KEYS])
    zoom_out = _action(
        view_menu, "Zoom &Out", ZOOM_OUT_KEY, lambda: pane.view.zoom_out()
    )
    actual_size = _action(
        view_menu, "&Actual Size", ACTUAL_SIZE_KEY, lambda: pane.view.actual_size()
    )
    view_menu.addSeparator()
    # Bare keys, as Exits' is: never off in a text field, and the views of
    # the game and not of the editor.
    render_only = view_menu.addAction(f"Render Onl&y\t{RENDER_ONLY_KEY}")
    render_only.setCheckable(True)
    render_only.toggled.connect(pane.set_render_only)
    pane.bind_key(RENDER_ONLY_KEY, render_only.trigger)
    camera_preview = view_menu.addAction(f"Camera &Preview\t{CAMERA_PREVIEW_KEY}")
    camera_preview.setCheckable(True)
    camera_preview.toggled.connect(pane.set_camera_preview)
    # Play Autoscroll turns it on and off.
    pane.camera_preview_set.connect(camera_preview.setChecked)
    pane.bind_key(CAMERA_PREVIEW_KEY, camera_preview.trigger)
    camera_zoom = _radio(
        view_menu.addMenu("Camera &Zoom"),
        view_menu,
        [(zoom, f"&{zoom}\N{MULTIPLICATION SIGN}") for zoom in CAMERA_ZOOMS],
        pane.camera_zoom,
        pane.set_camera_zoom,
    )
    camera_snap = _radio(
        view_menu.addMenu("Ca&mera Snap"),
        view_menu,
        (
            (Snap.NONE, "&None"),
            (Snap.ROWS, "Screen &Rows"),
            (Snap.COLUMNS, "Screen &Columns"),
        ),
        pane.camera_snap,
        pane.set_camera_snap,
    )
    camera_mask = view_menu.addAction("Mas&k Outside Camera")
    camera_mask.setCheckable(True)
    camera_mask.setChecked(pane.camera_mask)
    camera_mask.toggled.connect(pane.set_camera_mask)
    view_menu.addSeparator()
    # In the toolbar's order: each kind's editing, then the layers. The bare
    # digits run left to right along the editing set, the Ctrl ones along
    # the layers.
    editing = {}
    for kind, title, key in (
        (RecordKind.SPRITES, "Sprite &Editing", "1"),
        (RecordKind.OBJECTS, "O&bject Editing", "2"),
    ):
        editing[kind] = _setting(
            view_menu.addMenu(title),
            EDITING_ROWS,
            pane.editing(kind),
            lambda chosen, kind=kind: pane.set_editing(kind, chosen),
            key,
            pane,
        )
    # A switch, not a setting of three: shown and picked, or neither.
    exits = view_menu.addAction("E&xits\t3")
    exits.setCheckable(True)
    exits.setChecked(pane.editing(RecordKind.EXITS) is not Editing.OFF)
    exits.toggled.connect(
        lambda shown: pane.set_editing(
            RecordKind.EXITS, Editing.ON if shown else Editing.OFF
        )
    )
    pane.bind_key("3", exits.trigger)
    # A view group, but beside the editing set: what the cells are to the
    # player is read while editing them. "C" is Background Color's.
    collision = view_menu.addAction("Co&llision\t4")
    collision.setCheckable(True)
    collision.setChecked(pane.shown(Group.COLLISION))
    collision.toggled.connect(lambda shown: pane.set_shown(Group.COLLISION, shown))
    pane.bind_key("4", collision.trigger)
    autoscrollers_menu = view_menu.addMenu("A&utoscrollers")
    autoscrollers, cycle_autoscrollers = _autoscrollers(autoscrollers_menu, "5", pane)

    def follow(kind: RecordKind, chosen: Editing) -> None:
        """A kind taken in hand turns its editing on from the canvas."""
        if kind is RecordKind.EXITS:
            exits.setChecked(chosen is not Editing.OFF)
        else:
            check(editing[kind][0], chosen)

    pane.editing_changed.connect(follow)
    view_menu.addSeparator()
    # The digits run left to right along the toolbar.
    layer_1 = _shows(view_menu, "Layer &1", "Ctrl+1", pane, Group.LAYER_1)
    layer_2 = _shows(view_menu, "Layer &2", "Ctrl+2", pane, Group.LAYER_2)
    layer_3 = _shows(view_menu, "Layer &3", "Ctrl+3", pane, Group.LAYER_3)
    background_color = _shows(
        view_menu, "Background &Color", "Ctrl+4", pane, Group.BACKGROUND_COLOR
    )
    sprites = _shows(view_menu, "&Sprites", "Ctrl+5", pane, Group.SPRITES)
    grid, cycle_grid = _setting(
        view_menu.addMenu("&Grid"),
        ((Grid.OFF, "&Off"), (Grid.SCREENS, "&Screens"), (Grid.CELLS, "&Cells")),
        pane.grid,
        pane.set_grid,
        "G",
        pane,
    )
    canvas_color = _action(
        view_menu,
        "Ca&nvas Color...",
        None,
        lambda: _pick_color(
            window, "Canvas Color", pane.canvas_color, pane.set_canvas_color
        ),
    )
    canvas_color.setToolTip(
        "Canvas Color: the color behind the level where Background Color is off"
    )
    grid_color = _action(
        view_menu,
        "G&rid Color...",
        None,
        lambda: _pick_color(window, "Grid Color", pane.grid_color, pane.set_grid_color),
    )
    grid_color.setToolTip("Grid Color")
    view_menu.addSeparator()
    theme_menu = view_menu.addMenu("&Theme")
    theme = _radio(
        theme_menu,
        window,
        ((Theme.LIGHT, "&Light"), (Theme.DARK, "&Dark")),
        saved_theme(),
        window.set_theme,
    )
    # A row per dock, shown while it is: its own toggle.
    panels_menu = window.menuBar().addMenu("&Panels")
    for dock, text, shortcut in (
        (window.list_dock, "&Objects and Sprites", None),
        (window.minimap_dock, "&Minimap", "Ctrl+M"),
        (window.validation_dock, "&Validation", None),
        (window.properties_dock, "&Properties", None),
        (window.search_dock, "&Search", None),
    ):
        row = dock.toggleViewAction()
        row.setText(text)
        if shortcut is not None:
            row.setShortcut(QKeySequence(shortcut))
        panels_menu.addAction(row)
    panels_menu.addSeparator()
    status_log = _action(panels_menu, "Status &Log...", None, window.view_status_log)
    panels_menu.addSeparator()
    _action(panels_menu, "&Reset Layout", None, window.reset_layout)
    help_menu = window.menuBar().addMenu("&Help")
    _action(
        help_menu,
        "&Shortcuts...",
        QKeySequence.StandardKey.HelpContents,
        window.show_shortcuts,
    )
    help_menu.addSeparator()
    _action(help_menu, "Check for &Updates...", None, window.check_for_updates)
    _action(help_menu, f"&About {APP_NAME}", None, window.show_about)
    return Actions(
        save=save,
        build=build,
        open_project=open_project,
        features=features,
        open_level=open_level,
        close_level=close_level,
        header=header,
        level_graphics=level_graphics,
        custom_tiles=custom_tiles,
        exit_map=exit_map,
        revert_level=revert_level,
        reroll=reroll,
        export_png=export_png,
        place_start=place_start,
        test_level=test_level,
        clean_test_level=clean_test_level,
        test_level_externally=test_level_externally,
        test_rom_externally=test_rom_externally,
        test_map_externally=test_map_externally,
        next_level=next_level,
        previous_level=previous_level,
        back=back,
        forward=forward,
        zoom_in=zoom_in,
        zoom_out=zoom_out,
        actual_size=actual_size,
        layer_1=layer_1,
        layer_2=layer_2,
        layer_3=layer_3,
        background_color=background_color,
        sprites=sprites,
        grid=grid,
        cycle_grid=cycle_grid,
        canvas_color=canvas_color,
        grid_color=grid_color,
        sprite_editing=editing[RecordKind.SPRITES][0],
        cycle_sprite_editing=editing[RecordKind.SPRITES][1],
        object_editing=editing[RecordKind.OBJECTS][0],
        cycle_object_editing=editing[RecordKind.OBJECTS][1],
        exits=exits,
        collision=collision,
        autoscrollers_menu=autoscrollers_menu,
        autoscrollers=autoscrollers,
        cycle_autoscrollers=cycle_autoscrollers,
        render_only=render_only,
        camera_preview=camera_preview,
        camera_zoom=camera_zoom,
        camera_snap=camera_snap,
        camera_mask=camera_mask,
        theme=theme,
        undo=undo,
        redo=redo,
        cut=cut,
        copy=copy,
        paste=paste,
        duplicate=duplicate,
        delete=delete,
        select_all=select_all,
        copy_info=copy_info,
        bring_forward=bring_forward,
        send_back=send_back,
        add_exit=add_exit,
        find_uses=find_uses,
        status_log=status_log,
        needs_project=(
            close_project,
            build,
            export,
            export_headered,
            export_patch,
            import_rom,
            add_song,
            features,
            patches,
            memory_map,
            files,
            levels,
            scroll_settings,
            palettes,
            graphics,
            tilemaps,
            world_map,
            title_screen,
            sprites,
            yoshi,
            audio,
            strings,
            open_level,
            find,
            test_map,
            test_rom,
        ),
        needs_tab=(
            close_level,
            duplicate_level,
            header,
            level_graphics,
            custom_tiles,
            colors,
            exit_map,
            statistics,
            next_level,
            previous_level,
            zoom_in,
            zoom_out,
            actual_size,
            test_level,
            clean_test_level,
        ),
    )
