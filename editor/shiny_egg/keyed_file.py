"""The file format of the caches kept beside a ROM, the worker's and the
editor's: a magic line, the key the body was made under, the body's digest,
and the body.

A file is written whole or not at all: to a file of this process's own beside
it, then moved over it, so a reader or a second writer never sees part of
one. Each cache encodes its own body and words its own misses.

Needs no core and no Qt: the child and the editor both use it.
"""

from __future__ import annotations

import hashlib
import os
import struct
import tempfile
from enum import Enum
from pathlib import Path

_DIGEST = hashlib.sha256().digest_size
_LENGTH = struct.Struct("<I")


class Miss(Enum):
    """Why a file gave no body, unless it could not be read: then
    :func:`read` answers the error."""

    MISSING = "missing"
    #: Not this format, cut short, changed, or empty.
    DAMAGED = "damaged"
    #: Whole, and made under another key.
    OTHER_KEY = "other key"


def key(*parts: bytes) -> bytes:
    """A key made of ``parts``: a digest of each one's length and bytes, so
    no two lists of parts share one."""
    digest = hashlib.sha256()
    for part in parts:
        digest.update(_LENGTH.pack(len(part)) + part)
    return digest.digest()


def read(
    path: Path, magic: bytes, key: bytes
) -> tuple[bytes | None, Miss | OSError | None]:
    """The body of the file at ``path`` when it is whole, starts with
    ``magic`` and was made under ``key``; else ``None`` and why."""
    try:
        held = path.read_bytes()
    except FileNotFoundError:
        return None, Miss.MISSING
    except OSError as error:
        return None, error
    start = len(magic)
    made_under = held[start : start + _DIGEST]
    digest = held[start + _DIGEST : start + 2 * _DIGEST]
    body = held[start + 2 * _DIGEST :]
    if (
        not held.startswith(magic)
        or not body
        or hashlib.sha256(body).digest() != digest
    ):
        return None, Miss.DAMAGED
    if made_under != key:
        return None, Miss.OTHER_KEY
    return body, None


def write(path: Path, magic: bytes, key: bytes, body: bytes) -> OSError | None:
    """Write ``body`` under ``key`` to ``path``, whole or not at all; the
    error that stopped it, or ``None``."""
    try:
        handle, made = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(magic + key + hashlib.sha256(body).digest() + body)
            os.replace(made, path)
        except OSError:
            os.unlink(made)
            raise
    except OSError as error:
        return error
    return None
