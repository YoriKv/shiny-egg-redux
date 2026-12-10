"""The app-wide preference store.

One :class:`QSettings` identified explicitly rather than inherited from the
:class:`QApplication`, so a test or a script gets the same store whether or
not a bootstrap ran first. Preferences here belong to the person, not to a
project.

**Read a preference through a typed accessor**, never ``settings().value()``:
the store keeps text, so a value read back after a restart is a string
whatever was written.
"""

from __future__ import annotations

import re
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings
from PySide6.QtGui import QColor

from shiny_egg import APP_ID

# Organization and application are both APP_ID: there is no separate
# organization, and Qt nests the two.
_DEFAULT_STORE = (APP_ID, APP_ID)

#: Which store :func:`settings` opens. Only :func:`use_store` changes it.
_store: tuple[str, str] = _DEFAULT_STORE


def settings() -> QSettings:
    """The application's preference store."""
    return QSettings(*_store)


def use_store(organization: str, application: str) -> None:
    """Point every later :func:`settings` call at another store. For tests:
    the same backend as the app's (``QSettings(organization, application)``
    is always the native format), under a name that is not the developer's."""
    global _store
    _store = (organization, application)


def use_default_store() -> None:
    """Go back to the real preference store."""
    global _store
    _store = _DEFAULT_STORE


def load_str_setting(key: str) -> str:
    """Read ``key`` as text, empty when it is absent."""
    stored = settings().value(key)
    return "" if stored is None else str(stored)


def save_str_setting(key: str, value: str) -> None:
    settings().setValue(key, value)


def load_int_setting(key: str, default: int) -> int:
    """Read ``key`` as a whole number; ``default`` when it is absent or is
    not one, as a store edited by hand may hold anything."""
    try:
        return int(load_str_setting(key))
    except ValueError:
        return default


def save_int_setting(key: str, value: int) -> None:
    save_str_setting(key, str(value))


def load_bool_setting(key: str, default: bool) -> bool:
    """Read ``key`` as a switch, stored as ``1`` or ``0``."""
    return load_int_setting(key, int(default)) != 0


def save_bool_setting(key: str, value: bool) -> None:
    save_int_setting(key, int(value))


def load_enum_setting[E: Enum](key: str, default: E) -> E:
    """Read ``key`` as a member of ``default``'s enum, stored by its
    ``value``; ``default`` when it is absent or is not one."""
    try:
        return type(default)(load_str_setting(key))
    except ValueError:
        return default


def save_enum_setting(key: str, value: Enum) -> None:
    save_str_setting(key, value.value)


def load_color_setting(key: str, default: QColor) -> QColor:
    """Read ``key`` as an opaque color, stored as ``#rrggbb``; ``default``
    when it is absent or is not one."""
    stored = load_str_setting(key)
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", stored) is None:
        return QColor(default)
    return QColor(stored)


def save_color_setting(key: str, value: QColor) -> None:
    save_str_setting(key, value.name(QColor.NameFormat.HexRgb))


def load_bytes_setting(key: str) -> QByteArray | None:
    """Read ``key`` as an opaque blob; ``None`` when it is absent or is not
    one. No default: what is stored this way is Qt's own window layout, and
    a window with none keeps the one it was built with."""
    stored = settings().value(key)
    return stored if isinstance(stored, QByteArray) else None


def save_bytes_setting(key: str, value: QByteArray) -> None:
    settings().setValue(key, value)


def load_folder_setting(key: str) -> Path:
    """The folder remembered under ``key``, or the home folder before one
    is."""
    return Path(load_str_setting(key) or Path.home())


def save_folder_setting(key: str, file: Path) -> None:
    """Remember the folder ``file`` is in under ``key``."""
    save_str_setting(key, str(file.parent))
