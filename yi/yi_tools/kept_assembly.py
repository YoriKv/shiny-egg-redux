"""An assembly a build keeps, and reuses while what it was made from is
unchanged.

A build with custom-audio assembles itself in other audio layouts only to read
the audio tables out of the result (:func:`yi_tools.build._plan_audio`). Each
such assembly has a directory of its own, whose :data:`KEY_FILE` holds the
:func:`digest` of the inputs that decide those tables. The key is there only
while the files beside it are whole and made from those inputs.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from collections.abc import Iterable
from pathlib import Path

#: The key's file in a kept assembly's directory.
KEY_FILE = "inputs.sha256"


def digest(facts: Iterable[str], roots: Iterable[Path]) -> str:
    """The SHA-256 of ``facts`` and of every file under each of ``roots`` in
    order, by its path inside its root and its bytes. Where a root is does not
    count, so copies of the roots give the same one."""
    found = hashlib.sha256()

    def add(data: bytes) -> None:
        found.update(len(data).to_bytes(8, "little"))
        found.update(data)

    for fact in facts:
        add(fact.encode())
    for root in roots:
        files = {
            (Path(folder) / name).relative_to(root).as_posix(): Path(folder) / name
            for folder, _dirs, names in os.walk(root)
            for name in names
        }
        add(f"{len(files)} files".encode())
        for relative in sorted(files):
            add(relative.encode())
            add(files[relative].read_bytes())
    return found.hexdigest()


def is_kept(files: Iterable[Path], folder: Path, key: str) -> bool:
    """Whether ``folder`` holds the assembly of ``key``, all of ``files``."""
    path = folder / KEY_FILE
    return (
        path.is_file()
        and path.read_bytes() == key.encode()
        and all(file.is_file() for file in files)
    )


def forget(folder: Path) -> None:
    """Drop ``folder``'s key, before its files are written again."""
    (folder / KEY_FILE).unlink(missing_ok=True)


def keep(files: Iterable[Path], folder: Path, key: str) -> None:
    """Keep the finished assembly ``files`` in ``folder``, copied there from
    where a staged build made them, and then ``key``."""
    folder.mkdir(parents=True, exist_ok=True)
    for file in files:
        if file.parent != folder:
            shutil.copy2(file, folder / file.name)
    (folder / KEY_FILE).write_bytes(key.encode())
