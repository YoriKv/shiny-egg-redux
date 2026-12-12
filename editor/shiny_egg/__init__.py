"""Shiny Egg - a cross-platform editor built on the disassembly in ``yi/``.

Only :mod:`shiny_egg.ui` and the :mod:`shiny_egg.app` bootstrap import Qt.
Every other module stays Qt-free, so the model side is testable headless.

- :mod:`shiny_egg.app` - QApplication bootstrap and entry point.
- :mod:`shiny_egg.ui` - the Qt front end.
- :mod:`shiny_egg.resources` - bundled read-only assets.

``yi_tools`` is a sibling package in the same environment: the editor may
import it to read the disassembly, never the reverse.
"""

__version__ = "0.1.4"

# The name shown to a person: window titles, dialogs, the About box.
APP_NAME = "Shiny Egg Redux"

# The name the platform files this application's data and preferences under
# (the application-data directory, the QSettings store). Never shown, and
# without APP_NAME's space, which is awkward to type and quote in a path.
APP_ID = "shiny-egg-redux"
