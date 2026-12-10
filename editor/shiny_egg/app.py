"""QApplication bootstrap and the ``shiny-egg`` entry point."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from shiny_egg import APP_NAME, __version__
from shiny_egg.ui.icon_font import app_pixmap
from shiny_egg.ui.main_window import MainWindow
from shiny_egg.ui.theme import apply_theme, saved_theme
from shiny_egg.ui.tooltips import install as wrap_tooltips


def create_app(argv: Sequence[str]) -> QApplication:
    app = QApplication(list(argv))
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    # The Linux desktop file's id (packaging/linux/), so a desktop that
    # installed it matches the window to its entry and icon.
    app.setDesktopFileName("io.github.yorikv.shiny_egg_redux")
    # Before any window is built. View > Theme switches it live afterwards.
    apply_theme(saved_theme())
    wrap_tooltips(app)
    app.setWindowIcon(QIcon(app_pixmap()))
    return app


def main() -> int:
    app = create_app(sys.argv)
    window = MainWindow()
    # Before the window is shown: without the game data and a project there
    # is nothing to show, and quitting either dialog ends the process.
    if not window.require_setup():
        return 0
    window.restore_layout()
    window.show()
    return app.exec()
