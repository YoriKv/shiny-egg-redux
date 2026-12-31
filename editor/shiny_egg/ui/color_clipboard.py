"""A color on the system clipboard, as the text ``#rrggbb``: what copying
and pasting a swatch exchange, with other programs too.
``docs/editor/palettes.md`` is the design."""

from __future__ import annotations

from PySide6.QtGui import QGuiApplication

from shiny_egg import palettes


def put(word: int) -> None:
    """Copy the color ``word``."""
    QGuiApplication.clipboard().setText(palettes.hex_rgb(word))


def taken() -> int | None:
    """The color the clipboard's text is (:func:`shiny_egg.palettes.parsed_rgb`),
    or ``None``."""
    return palettes.parsed_rgb(QGuiApplication.clipboard().text())
