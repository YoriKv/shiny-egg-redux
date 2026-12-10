"""A toolbar whose square buttons wear marks from the icon font."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Mapping
from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor
from PySide6.QtWidgets import QToolBar, QWidget

from shiny_egg.ui.icon_font import palette_icon, swatch_icon
from shiny_egg.ui.icons import Icon
from shiny_egg.ui.keys import key_text, keyed, label_text
from shiny_egg.ui.theme import follow_theme

#: The box a bar draws a mark in. Said rather than left to the platform,
#: whose 24 px and up takes a bite out of the canvas.
ICON = 20

#: A square button wearing a menu action's mark.
BUTTON = 28


@dataclass(frozen=True)
class Face:
    """What a cycling button wears for one row of its group: ``icon``, and
    whether that row is the ``off`` one, worn dimmed on a button not
    pressed."""

    icon: Icon
    off: bool = False


@dataclass(frozen=True)
class Swatch:
    """What a color button wears: a square of ``fill``, and over it a
    ``mark``, an icon in a color of its own."""

    fill: QColor
    mark: tuple[Icon, QColor] | None = None


class IconBar(QToolBar):
    """Icon-only buttons whose marks are re-baked when the theme or the
    screen's scale changes: both are baked into the pixmap.

    The actions keep their text: a screen reader announces it, and the
    overflow menu shows it.
    """

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(title, parent)
        self.setIconSize(QSize(ICON, ICON))
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._faces: list[tuple[QAction, Icon]] = []
        self._cycles: list[_Cycling] = []
        self._swatches: list[tuple[QAction, Callable[[], Swatch]]] = []
        follow_theme(self, self._rebake, scale=True)

    def wear(self, action: QAction, icon: Icon) -> QAction:
        """Put a window's menu action on the bar as a square button wearing
        ``icon``. The action stays the menu's, whose row stays text-only; the
        button's tooltip carries the row's key, once however often the action
        is worn."""
        self._put(action)
        self.face(action, icon)
        return action

    def wear_swatch(self, action: QAction, swatch: Callable[[], Swatch]) -> QAction:
        """Put a window's menu action on the bar as :meth:`wear` does, as a
        button wearing a color: ``swatch``'s, asked again on
        :meth:`show_swatches` and on a theme or scale change."""
        self._put(action)
        self._swatches.append((action, swatch))
        self._paint(action, swatch)
        return action

    def show_swatches(self) -> None:
        """Wear each color button's swatch as it is now."""
        for action, swatch in self._swatches:
            self._paint(action, swatch)

    def _put(self, action: QAction) -> None:
        action.setIconVisibleInMenu(False)
        if key_text(action) and not action.property("tooltip-keyed"):
            action.setToolTip(keyed(action.toolTip(), action))
            action.setProperty("tooltip-keyed", True)
        self.addAction(action)
        self._square(action)

    def wear_cycle(
        self,
        name: str,
        group: QActionGroup,
        cycle: QAction,
        faces: Mapping[Hashable, Face],
    ) -> QAction:
        """Put a menu's exclusive ``group`` on the bar as one square button
        showing its checked row: that row's face from ``faces``, by the
        row's ``data``, and a tooltip of ``name``, the row and ``cycle``'s
        key. A click triggers ``cycle``, which steps the group; the button
        follows the group however it changes. The button's action is the
        bar's own, returned."""
        worn = _Cycling(self, name, group, cycle, faces)
        self._cycles.append(worn)
        self.addAction(worn.action)
        self._square(worn.action)
        return worn.action

    def face(self, action: QAction, icon: Icon) -> QAction:
        """Give ``action`` ``icon``'s mark, kept in step with the theme."""
        self._faces.append((action, icon))
        self._bake(action, icon)
        return action

    def _square(self, action: QAction) -> None:
        self.widgetForAction(action).setFixedSize(BUTTON, BUTTON)

    def _rebake(self) -> None:
        for action, icon in self._faces:
            self._bake(action, icon)
        for worn in self._cycles:
            worn.show()
        self.show_swatches()

    def _paint(self, action: QAction, swatch: Callable[[], Swatch]) -> None:
        worn = swatch()
        action.setIcon(
            swatch_icon(
                worn.fill,
                self.palette(),
                QSize(ICON, ICON),
                self.devicePixelRatioF(),
                worn.mark,
            )
        )

    def _bake(self, action: QAction, icon: Icon) -> None:
        action.setIcon(
            palette_icon(
                icon,
                self.palette(),
                QSize(ICON, ICON),
                self.devicePixelRatioF(),
                checkable=action.isCheckable(),
            )
        )


class _Cycling:
    """A cycling button's action, kept showing its group's checked row.

    Checkable, so the button wears the pressed look and a face baked for
    both states: checked on every row but the off one, whose mark is then
    the dimmed one. A click's own toggle is overwritten by the group's state
    as soon as the step lands."""

    def __init__(
        self,
        bar: IconBar,
        name: str,
        group: QActionGroup,
        cycle: QAction,
        faces: Mapping[Hashable, Face],
    ) -> None:
        self._bar = bar
        self._name = name
        self._group = group
        self._cycle = cycle
        self._faces = faces
        self.action = QAction(name, bar)
        self.action.setCheckable(True)
        self.action.triggered.connect(lambda _checked=False: cycle.trigger())
        for row in group.actions():
            # The row checked, and not the one unchecked for it: the group
            # unchecks that one before it takes the new one as checked.
            row.toggled.connect(lambda checked, row=row: checked and self.show(row))
        self.show()

    def show(self, row: QAction | None = None) -> None:
        """Wear ``row``'s face, by default the checked row's."""
        row = row or self._group.checkedAction()
        face = self._faces[row.data()]
        self.action.setChecked(not face.off)
        self.action.setToolTip(keyed(f"{self._name}: {label_text(row)}", self._cycle))
        self._bar._bake(self.action, face.icon)
