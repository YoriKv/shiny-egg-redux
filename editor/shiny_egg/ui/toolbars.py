"""A toolbar whose square buttons wear marks from the icon font."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Mapping
from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor
from PySide6.QtWidgets import QMenu, QToolBar, QToolButton, QWidget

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
    """What a group's button wears for one row of the group: ``icon``, and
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


class RadioGroup(QActionGroup):
    """A menu's exclusive rows, which may come and go."""

    #: The row checked, however it came to be.
    row_checked = Signal(QAction)

    def addAction(self, row: QAction) -> QAction:
        # The row checked, and not the one unchecked for it: the group
        # unchecks that one before it takes the new one as checked.
        row.toggled.connect(lambda checked: checked and self.row_checked.emit(row))
        return super().addAction(row)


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
        self._groups: list[_GroupButton] = []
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
        group: RadioGroup,
        cycle: QAction,
        faces: Mapping[Hashable, Face],
    ) -> QAction:
        """Put a menu's exclusive ``group`` on the bar as one square button
        showing its checked row: that row's face from ``faces``, by the
        row's ``data``, and a tooltip of ``name``, the row and ``cycle``'s
        key. A click triggers ``cycle``, which steps the group; the button
        follows the group however it changes. The button's action is the
        bar's own, returned."""
        worn = self._wear_group(name, group, cycle, faces.__getitem__)
        worn.action.triggered.connect(lambda _checked=False: cycle.trigger())
        return worn.action

    def wear_menu(
        self,
        name: str,
        group: RadioGroup,
        cycle: QAction,
        menu: QMenu,
        face: Callable[[object], Face],
    ) -> QAction:
        """Put a menu's exclusive ``group`` on the bar as :meth:`wear_cycle`
        does, as a button a click drops ``menu``, which holds the group,
        down from. ``face`` answers a row's face by its ``data``, so the
        rows may come and go."""
        worn = self._wear_group(name, group, cycle, face)
        # The click that opens the menu toggles the action: not a setting.
        worn.action.triggered.connect(lambda _checked=False: worn.show())
        button = self.widgetForAction(worn.action)
        button.setMenu(menu)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        return worn.action

    def _wear_group(
        self,
        name: str,
        group: RadioGroup,
        cycle: QAction,
        face: Callable[[object], Face],
    ) -> _GroupButton:
        worn = _GroupButton(self, name, group, cycle, face)
        self._groups.append(worn)
        self.addAction(worn.action)
        self._square(worn.action)
        return worn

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
        for worn in self._groups:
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


class _GroupButton:
    """A group's button's action, kept showing the group's checked row, its
    tooltip with ``cycle``'s key.

    Checkable, so the button wears the pressed look and a face baked for
    both states: checked on every row but the off one, whose mark is then
    the dimmed one. A cycling click's own toggle is overwritten by the
    group's state as soon as the step lands."""

    def __init__(
        self,
        bar: IconBar,
        name: str,
        group: RadioGroup,
        cycle: QAction,
        face: Callable[[object], Face],
    ) -> None:
        self._bar = bar
        self._name = name
        self._group = group
        self._cycle = cycle
        self._face = face
        self.action = QAction(name, bar)
        self.action.setCheckable(True)
        group.row_checked.connect(self.show)
        self.show()

    def show(self, row: QAction | None = None) -> None:
        """Wear ``row``'s face, by default the checked row's."""
        row = row or self._group.checkedAction()
        face = self._face(row.data())
        self.action.setChecked(not face.off)
        tip = f"{self._name}: {label_text(row)}"
        self.action.setToolTip(keyed(tip, self._cycle))
        self._bar._bake(self.action, face.icon)
