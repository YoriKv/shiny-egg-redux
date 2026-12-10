"""The app-wide light and dark appearance: one palette, applied in one place.

The editor themes through **QPalette**, not a stylesheet: every widget draws
from palette roles, so a different application palette recolors the whole UI
with no per-widget rule. The literals left are deliberately not theme colors:
the canvas's surround, grid and marks, which have to read the same against the
artwork whichever theme is on.

**Both themes run on Fusion.** The native Windows and macOS styles paint many
controls from platform colors and ignore the application palette, so a dark
palette under them comes out half-light. ``setColorScheme`` is requested
alongside for what a palette cannot reach, most visibly the Windows title bar.

**A theme is a data row** (:class:`_PaletteSpec` in :data:`_PALETTES`): a
surface color the whole palette is derived from, plus the roles whose derived
value is wrong. Light names no surface: it is Fusion's own
``standardPalette()``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import Enum

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QStyle, QStyleFactory, QWidget

from shiny_egg.ui.settings import load_enum_setting

#: The person's, not a project's.
THEME_KEY = "view/theme"


class Theme(Enum):
    """The app's appearance. ``value`` is what is stored under
    :data:`THEME_KEY`."""

    LIGHT = "light"
    DARK = "dark"


def saved_theme() -> Theme:
    """The theme the person last chose; light before they have."""
    return load_enum_setting(THEME_KEY, Theme.LIGHT)


@dataclass(frozen=True)
class _PaletteSpec:
    """One theme's palette as data.

    ``surface`` is the color the palette is derived from, or ``None`` for the
    style's own ``standardPalette()``. ``roles`` and ``disabled`` override
    what the derivation gets wrong, the latter in the Disabled color group.
    """

    surface: QColor | None = None
    roles: Mapping[QPalette.ColorRole, QColor] = field(default_factory=dict)
    disabled: Mapping[QPalette.ColorRole, QColor] = field(default_factory=dict)


# Dark enough that the level is the brightest thing in the window, light
# enough that the bevel shades Qt derives still separate a raised control from
# its ground.
_DARK_SURFACE = QColor(0x35, 0x35, 0x35)

# Qt derives a palette as if the seed were a button color on a light desktop:
#
# - Base/AlternateBase: derived pure black, a hole punched in the window. A
#   shade under the surface keeps the light theme's figure and ground.
# - Highlight: the derived navy is nearly the surface color.
# - ToolTip*: Qt keeps the light desktop's pale yellow.
# - PlaceholderText: derived as full-strength Text, so a hint reads as a value.
# - Link: the default blue is too dark to read on the surface.
_DARK_ROLES = {
    QPalette.ColorRole.Base: QColor(0x2B, 0x2B, 0x2B),
    QPalette.ColorRole.AlternateBase: QColor(0x34, 0x34, 0x34),
    QPalette.ColorRole.Highlight: QColor(0x2A, 0x6E, 0xB8),
    QPalette.ColorRole.HighlightedText: QColor(Qt.GlobalColor.white),
    QPalette.ColorRole.ToolTipBase: QColor(0x3C, 0x3C, 0x3C),
    QPalette.ColorRole.ToolTipText: QColor(0xE6, 0xE6, 0xE6),
    QPalette.ColorRole.PlaceholderText: QColor(0xFF, 0xFF, 0xFF, 0x66),
    QPalette.ColorRole.Link: QColor(0x54, 0xA6, 0xFF),
}

# Qt derives disabled ink by darkening the text color, which on a dark surface
# lands a shade off black. Greyed toward the surface instead.
_DARK_DISABLED_TEXT = QColor(0x7A, 0x7A, 0x7A)
_DARK_DISABLED = {
    QPalette.ColorRole.WindowText: _DARK_DISABLED_TEXT,
    QPalette.ColorRole.Text: _DARK_DISABLED_TEXT,
    QPalette.ColorRole.ButtonText: _DARK_DISABLED_TEXT,
    QPalette.ColorRole.HighlightedText: _DARK_DISABLED_TEXT,
    QPalette.ColorRole.Highlight: QColor(0x45, 0x45, 0x45),
}

_PALETTES: dict[Theme, _PaletteSpec] = {
    Theme.LIGHT: _PaletteSpec(),
    Theme.DARK: _PaletteSpec(
        surface=_DARK_SURFACE, roles=_DARK_ROLES, disabled=_DARK_DISABLED
    ),
}


#: An error's ink: a deep red on a light ground, a pale one on a dark ground.
#: The palette has no role for it, so it is picked by the ground it is read on.
_ERROR_ON_LIGHT = QColor(0xB0, 0x1C, 0x22)
_ERROR_ON_DARK = QColor(0xFF, 0x7A, 0x75)


def error_color(palette: QPalette, ground: QPalette.ColorRole) -> QColor:
    """The ink of an error, readable on ``palette``'s ``ground`` role."""
    return (
        _ERROR_ON_DARK if palette.color(ground).lightnessF() < 0.5 else _ERROR_ON_LIGHT
    )


#: A warning's ink, picked as an error's is: an amber, the canvas's cap
#: badge's on a dark ground and a deep one on a light ground.
_WARNING_ON_LIGHT = QColor(0x9A, 0x5B, 0x00)
_WARNING_ON_DARK = QColor(0xFF, 0xC0, 0x40)


def warning_color(palette: QPalette, ground: QPalette.ColorRole) -> QColor:
    """The ink of a warning, readable on ``palette``'s ``ground`` role."""
    dark = palette.color(ground).lightnessF() < 0.5
    return _WARNING_ON_DARK if dark else _WARNING_ON_LIGHT


def paint_error(widget: QWidget, error: bool) -> None:
    """Give ``widget`` the application's palette, its text in the error's
    ink when ``error``: again whenever the theme changes."""
    palette = QPalette()
    if error:
        palette.setColor(
            QPalette.ColorRole.WindowText,
            error_color(palette, QPalette.ColorRole.Window),
        )
    widget.setPalette(palette)


def palette_for(theme: Theme, style: QStyle) -> QPalette:
    """``theme``'s palette as ``style`` wears it. ``style`` is the one about
    to be installed: a theme with no surface is that style's standard
    palette."""
    spec = _PALETTES[theme]
    palette = (
        style.standardPalette() if spec.surface is None else QPalette(spec.surface)
    )
    for role, color in spec.roles.items():
        palette.setColor(role, color)
    for role, color in spec.disabled.items():
        palette.setColor(QPalette.ColorGroup.Disabled, role, color)
    return palette


def apply_theme(theme: Theme) -> None:
    """Put ``theme`` on the running application, live.

    **The palette is installed before the style.** Qt delivers an application
    palette through the event loop, and installing a style in between
    re-polishes every widget against the palette it already has: the queued
    ``PaletteChange`` then counts as satisfied and never arrives.
    """
    app = QApplication.instance()
    # Before the palette is read: a platform that honours the scheme
    # regenerates the style's standard palette to match.
    app.styleHints().setColorScheme(
        Qt.ColorScheme.Dark if theme is Theme.DARK else Qt.ColorScheme.Light
    )
    style = QStyleFactory.create("Fusion")
    app.setPalette(palette_for(theme, style))
    app.setStyle(style)


# All three, because which one a widget hears depends on which roles it
# resolves for itself, and a switch changes the style as well as the palette.
_THEME_CHANGED = (
    QEvent.Type.ApplicationPaletteChange,
    QEvent.Type.PaletteChange,
    QEvent.Type.StyleChange,
)


class _ThemeFollower(QObject):
    """Calls back when its widget hears the theme change: see
    :func:`follow_theme`."""

    def __init__(
        self, widget: QWidget, callback: Callable[[], object], scale: bool
    ) -> None:
        super().__init__(widget)
        self._callback = callback
        self._events = (
            (*_THEME_CHANGED, QEvent.Type.DevicePixelRatioChange)
            if scale
            else _THEME_CHANGED
        )
        self._calling = False
        widget.installEventFilter(self)

    def eventFilter(  # noqa: N802 - Qt override
        self, watched: QObject, event: QEvent
    ) -> bool:
        if event.type() in self._events and not self._calling:
            self._calling = True
            try:
                self._callback()
            finally:
                self._calling = False
        return False


def follow_theme(
    widget: QWidget, callback: Callable[[], object], *, scale: bool = False
) -> None:
    """Call ``callback`` whenever ``widget`` hears the theme change, to
    re-derive what Qt cannot recolor by itself, such as a baked pixmap.
    ``scale`` adds a change of the screen's device pixel ratio.

    A callback that sets the widget's palette sends it a ``PaletteChange``
    synchronously; it is not re-entered.
    """
    _ThemeFollower(widget, callback, scale)
