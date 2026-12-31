"""An assembly a build keeps, and reuses while what it was made from is
unchanged.

A build with custom-audio assembles itself in other audio layouts only to read
the audio tables out of the result (:func:`yi_tools.build._plan_audio`). Each
such assembly has a directory of its own, whose :data:`KEY_FILE` holds the
:func:`digest` of the inputs that decide those tables. The key is there only
while the files beside it are whole and made from those inputs.

What a process has read of its last few assemblies it keeps by the same key
(:class:`Recent`): the files are there or made either way, and only reading
them again is spared.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterable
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


class Recent[Value]:
    """The values of the last ``size`` keys asked for, in memory. A value is
    shared by every build that asks for its key, on any thread, so none is
    changed."""

    def __init__(self, size: int) -> None:
        self._size = size
        self._held: OrderedDict[object, Value] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: object, make: Callable[[], Value]) -> Value:
        """The value held for ``key``, else ``make``'s, held from then on. Two
        threads that miss one key together both make it."""
        with self._lock:
            if key in self._held:
                self._held.move_to_end(key)
                return self._held[key]
        value = make()
        with self._lock:
            self._held[key] = value
            self._held.move_to_end(key)
            while len(self._held) > self._size:
                self._held.popitem(last=False)
        return value


def is_kept(files: Iterable[Path], folder: Path, key: str) -> bool:
    """Whether ``folder`` holds the assembly of ``key``, all of ``files``."""
    path = folder / KEY_FILE
    return (
        path.is_file()
        and path.read_bytes() == key.encode()
        and all(file.is_file() for file in files)
    )


def holds_one(folder: Path) -> bool:
    """Whether ``folder`` holds an assembly, of whatever key: what a build
    guesses its time by before it knows the key."""
    return (folder / KEY_FILE).is_file()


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
