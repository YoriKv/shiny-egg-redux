"""What has to be on disk before the editor can work, and how it gets there.

The game data is not in the checkout: it is cut from the person's own cartridge
image, once, into :func:`~shiny_egg.project.assets_root`. So the editor is
always at one step of :class:`Readiness`, and :func:`readiness` asks the disk
which each time, because an assets folder or a project can go while the editor
is closed.

The extraction is :func:`yi_tools.extract.extract` on that root, and the cart
is judged by :func:`yi_tools.extract.read_cart` before anything is written.
What this adds is the question of whether the step is needed and
:class:`SetupError`, the refusal the window shows.

Qt-free; :mod:`shiny_egg.ui.extract_dialog` asks and shows.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum
from pathlib import Path

from shiny_egg.project import assets_root, projects
from yi_tools.assets import AssetError, read_state, upgrade
from yi_tools.extract import Extracted, ExtractError, extract, read_cart
from yi_tools.paths import SRC_DIR


class Readiness(Enum):
    """What the first run still has to get."""

    NEEDS_ASSETS = "assets"
    NEEDS_PROJECT = "project"
    READY = "ready"


class SetupError(Exception):
    """A cartridge image that cannot be used, or an extraction that failed."""


def assets_ready() -> bool:
    """Whether :func:`~shiny_egg.project.assets_root` holds an extraction a
    build accepts, once one of an older layout is brought forward
    (:func:`yi_tools.assets.upgrade`)."""
    try:
        upgrade(assets_root())
        read_state(assets_root())
    except AssetError:
        return False
    return True


def readiness() -> Readiness:
    if not assets_ready():
        return Readiness.NEEDS_ASSETS
    return Readiness.READY if projects() else Readiness.NEEDS_PROJECT


def check_cart(cart: Path) -> None:
    """Refuse, saying what it is, a ``cart`` extraction cannot use."""
    try:
        read_cart(cart)
    except ExtractError as error:
        raise SetupError(str(error)) from error


def extract_assets(
    cart: Path, on_progress: Callable[[str], None] | None = None
) -> Extracted:
    """Extract ``cart`` into :func:`~shiny_egg.project.assets_root`. Blocking,
    and long: the caller keeps it off the UI thread."""
    try:
        return extract(cart, assets_root(), SRC_DIR, on_progress)
    except (ExtractError, OSError) as error:
        raise SetupError(str(error)) from error
