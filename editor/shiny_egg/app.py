"""QApplication bootstrap and the ``shiny-egg`` entry point."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from shiny_egg import APP_NAME, __version__
from shiny_egg.build import share_compressed
from shiny_egg.project import projects, projects_root
from shiny_egg.ui.icon_font import app_pixmap
from shiny_egg.ui.main_window import MainWindow
from shiny_egg.ui.reader import wait_for_let_go
from shiny_egg.ui.theme import apply_theme, saved_theme
from shiny_egg.ui.tooltips import install as wrap_tooltips
from yi_tools.paths import FROZEN

PROG = "shiny-egg"


def build_parser() -> argparse.ArgumentParser:
    """The editor's own command line. Qt's options (``-platform``,
    ``-style``) are not in it: :class:`QApplication` takes those out of
    what it is handed."""
    parser = argparse.ArgumentParser(prog=PROG, description=f"{APP_NAME}.")
    parser.add_argument(
        "--version", action="version", version=f"{APP_NAME} {__version__}"
    )
    parser.add_argument(
        "project",
        nargs="?",
        metavar="PROJECT",
        help="the name of a project in the projects folder, opened in place of "
        "the last one worked in",
    )
    return parser


def project_problem(name: str) -> str:
    """Why the project ``name`` cannot be opened from the command line, or
    ``""`` when it can: it must be a project in the projects folder that
    :meth:`~shiny_egg.project.Project.open` accepts."""
    for listed in projects():
        if listed.name == name:
            if listed.problem:
                return f"the project {name} cannot be opened: {listed.problem}"
            return ""
    return f"there is no project called {name!r} in {projects_root()}"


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
    # A window closed while it read left its thread running.
    app.aboutToQuit.connect(wait_for_let_go)
    app.setWindowIcon(QIcon(app_pixmap()))
    return app


def main(argv: Sequence[str] | None = None) -> int:
    raw = list(sys.argv if argv is None else argv)
    parser = build_parser()
    # --help and --version are answered here, before Qt starts, so they work
    # with no display. Known args only: a Qt option beside them is not ours.
    parser.parse_known_args(raw[1:])
    share_compressed()
    app = create_app(raw)
    # Qt has taken its own options, and a value of one, out by now: parsed
    # before, `-platform offscreen` would read as a project called
    # offscreen.
    named = parser.parse_args(app.arguments()[1:]).project
    if named is not None and (problem := project_problem(named)):
        print(f"{PROG}: {problem}", file=sys.stderr)
        return 1
    window = MainWindow()
    # Before the window is shown: without the game data and a project there
    # is nothing to show, and quitting either dialog ends the process.
    if not window.require_setup(named):
        return 0
    window.restore_layout()
    window.show()
    # The released app only: a checkout is updated with git.
    if FROZEN:
        window.updates.check_on_startup()
    return app.exec()
