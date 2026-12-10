"""The Mesen core's pin and patches, and the stamp that identifies them.

Shared by ``build_mesen_core.py``, which writes the stamp into each core's
``provenance.json``, and ``build.py``, which refuses to bundle a core whose
stamp is not the current one. Standard library only, Python 3.9+, as
``build.py`` is.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

PACKAGING = Path(__file__).resolve().parent
PIN_FILE = PACKAGING / "mesen-pin.json"
PATCH_DIR = PACKAGING / "mesen-patches"


def pin() -> dict[str, str]:
    return json.loads(PIN_FILE.read_text())


def patches() -> list[Path]:
    """The patches applied on top of the pin, in name order.

    Files rather than a fork, so what is changed is reviewable in one place and
    the pin stays a plain upstream commit -- and because GPL-3.0 requires a
    modified version to carry prominent notices of what was changed.
    """
    return sorted(PATCH_DIR.glob("*.patch"))


def stamp() -> str:
    """What a core is built from: a digest of the pinned commit and each patch
    by name and content. Patches are checked out LF on every platform, so
    every runner computes the same stamp."""
    lines = [pin()["commit"]]
    for patch in patches():
        lines.append(f"{patch.name} {hashlib.sha256(patch.read_bytes()).hexdigest()}")
    return hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()
