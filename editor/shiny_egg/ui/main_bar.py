"""The window's one toolbar: the level picker, the zoom, and the view's
switches, each kind's editing, the grid, Reroll Decorations and the canvas's
and the grid's colors worn as buttons."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Mapping
from typing import TYPE_CHECKING

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QWidget

from shiny_egg.ui.canvas import ZOOM_STEPS
from shiny_egg.ui.editing_kinds import Editing, Tracks
from shiny_egg.ui.icons import Icon
from shiny_egg.ui.level_picker import LevelPicker
from shiny_egg.ui.menus import Actions
from shiny_egg.ui.picture_view import ZoomBox
from shiny_egg.ui.render import Grid
from shiny_egg.ui.toolbars import Face, IconBar, Swatch

if TYPE_CHECKING:
    from shiny_egg.ui.level_pane import LevelPane

#: The grid button's face for each setting.
GRID_FACES = {
    Grid.OFF: Face(Icon.SCREENS, off=True),
    Grid.SCREENS: Face(Icon.SCREENS),
    Grid.CELLS: Face(Icon.CELLS),
}

#: Each kind's editing button's face for each setting: the kind's mark, then
#: the kind framed for its outlines, and that dimmed while it is off.
SPRITE_EDITING_FACES = {
    Editing.OFF: Face(Icon.SPRITE_OUTLINES, off=True),
    Editing.ON: Face(Icon.SPRITE_EDITING),
    Editing.OUTLINES: Face(Icon.SPRITE_OUTLINES),
}
OBJECT_EDITING_FACES = {
    Editing.OFF: Face(Icon.OBJECT_OUTLINES, off=True),
    Editing.ON: Face(Icon.OBJECTS),
    Editing.OUTLINES: Face(Icon.OBJECT_OUTLINES),
}


def autoscrollers_face(shown: object) -> Face:
    """The Autoscrollers button's face for the row whose ``data`` is
    ``shown``: dimmed on Off alone."""
    return Face(Icon.AUTOSCROLLERS, off=shown is Tracks.OFF)


#: The editing set, left to right as the bare digits run: each button's
#: name, which is its attribute here and its row's or group's in
#: ``Actions``, the setting it names, and its faces: a cycling button's by
#: setting; what answers a dropdown's, whose menu is suffixed ``_menu``; a
#: switch's one icon, dimmed while it is off. A group's Cycle row is prefixed
#: ``cycle_``.
EDITING_BUTTONS: tuple[
    tuple[str, str, Mapping[Hashable, Face] | Callable[[object], Face] | Icon], ...
] = (
    ("sprite_editing", "Sprite Editing", SPRITE_EDITING_FACES),
    ("object_editing", "Object Editing", OBJECT_EDITING_FACES),
    ("exits", "Exits", Icon.EXITS),
    ("collision", "Collision", Icon.COLLISION),
    ("autoscrollers", "Autoscrollers", autoscrollers_face),
)


class MainBar(IconBar):
    #: The editing set's buttons, one per row of :data:`EDITING_BUTTONS`.
    sprite_editing: QAction
    object_editing: QAction
    exits: QAction
    collision: QAction
    autoscrollers: QAction

    def __init__(
        self, actions: Actions, pane: LevelPane, parent: QWidget | None = None
    ) -> None:
        super().__init__("Toolbar", parent)
        self.setObjectName("main-bar")
        self.setMovable(False)
        self.picker = LevelPicker()
        self.addWidget(self.picker)
        self.addSeparator()
        self.zoom = ZoomBox(ZOOM_STEPS)
        self.addWidget(self.zoom)
        self.addSeparator()
        for name, setting, faces in EDITING_BUTTONS:
            if isinstance(faces, Icon):
                worn = self.wear(getattr(actions, name), faces)
            elif callable(faces):
                worn = self.wear_menu(
                    setting,
                    getattr(actions, name),
                    getattr(actions, f"cycle_{name}"),
                    getattr(actions, f"{name}_menu"),
                    faces,
                )
            else:
                worn = self.wear_cycle(
                    setting,
                    getattr(actions, name),
                    getattr(actions, f"cycle_{name}"),
                    faces,
                )
            setattr(self, name, worn)
        self.addSeparator()
        for action, icon in (
            (actions.layer_1, Icon.LAYER_1),
            (actions.layer_2, Icon.LAYER_2),
            (actions.layer_3, Icon.LAYER_3),
            (actions.background_color, Icon.BACKGROUND_COLOR),
            (actions.sprites, Icon.SPRITES),
        ):
            self.wear(action, icon)
        self.grid = self.wear_cycle(
            "Grid", actions.grid, actions.cycle_grid, GRID_FACES
        )
        self.addSeparator()
        self.wear(actions.reroll, Icon.REROLL)
        # The canvas's color alone, then the grid's lines on it.
        self.wear_swatch(actions.canvas_color, lambda: Swatch(pane.canvas_color))
        self.wear_swatch(
            actions.grid_color,
            lambda: Swatch(pane.canvas_color, (Icon.CELLS, pane.grid_color)),
        )
        pane.colors_changed.connect(self.show_swatches)
