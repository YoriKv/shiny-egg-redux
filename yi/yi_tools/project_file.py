"""The text and JSON files a project or a source tree holds, read with what is
wrong said by the file's name.

``refused`` is the reader's own error, raised with that one sentence.
Standard library only.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path


def read_text(path: Path, refused: Callable[[str], Exception]) -> str:
    """``path``'s text, refused when it is not UTF-8."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise refused(f"{path.name} is not UTF-8 text: {error}") from None


def read_shipped(
    path: Path, refused: Callable[[str], Exception], holding: str = ""
) -> str:
    """The text of ``path``, a file the source ships (``holding`` says with
    what in it), refused when the tree lacks it."""
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise refused(f"{path} is missing: the source ships it{holding}") from None


def json_object(path: Path, text: str, refused: Callable[[str], Exception]) -> dict:
    """The JSON object ``text``, ``path``'s, holds, refused when it is none."""
    try:
        held = json.loads(text)
    except json.JSONDecodeError as error:
        raise refused(f"{path.name} is not JSON: {error}") from None
    if not isinstance(held, dict):
        raise refused(f"{path.name} does not hold a JSON object")
    return held


def name_of(path: Path, held: dict, refused: Callable[[str], Exception]) -> str:
    """The ``name`` ``path``'s object ``held`` has, refused when it is not one
    line of text."""
    name = held.get("name")
    if not isinstance(name, str) or not name.strip() or "\n" in name:
        raise refused(f"{path.name}: name is not a line of text")
    return name
