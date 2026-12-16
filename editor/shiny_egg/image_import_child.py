"""Import Image's pure-Python work in a child process, so that it never
holds the editor's GIL: the dialog's UI thread would wait for it after every
Qt call that lets it go. The child runs the engine
(:func:`~shiny_egg.image_import.convert_drawn`) and compresses the import's
own files to price their room (:func:`compressed_sizes`).

The child is this same program started with :data:`FLAG`
(``shiny_egg/__main__.py``); :func:`main` is its side, and
:class:`Converter` the dialog's. A message either way is a four-byte
big-endian length, then that many bytes of pickle: both ends are this
program. A request is ``(kind, arguments)``, a kind of :data:`_KINDS`; the
reply is ``(True, its answer)`` or ``(False, the exception it raised)``. The
end of the child's input ends it.

Standard library, ``yi_tools.packed`` and shiny_egg's Qt-free engine only:
the child loads no Qt and no project. ``docs/editor/image-import.md`` "The
dialog" is where it sits.
"""

from __future__ import annotations

import pickle
import struct
import sys
import threading
from collections.abc import Callable, Collection, Sequence
from dataclasses import replace
from pathlib import PurePosixPath
from typing import BinaryIO

from shiny_egg.child_process import ChildProcess, program_command
from shiny_egg.image_import import (
    LayerSpec,
    Picture,
    Result,
    Row,
    Settings,
    convert_drawn,
)
from yi_tools.packed import Packed

#: The argument that makes ``python -m shiny_egg`` this child.
FLAG = "--image-import"

_LENGTH = struct.Struct(">I")

#: What prices the import's own files: each compressed file's path in the
#: source and its raw bytes in, the length of each one's stream out.
type Sizer = Callable[[Sequence[tuple[PurePosixPath, bytes]]], tuple[int, ...]]


def compressed_sizes(streams: Sequence[tuple[PurePosixPath, bytes]]) -> tuple[int, ...]:
    """The length of each of ``streams`` compressed as the build compresses
    an edited file, its smallest encoding."""
    return tuple(
        len(Packed.of(relative).compile(raw, None, True, True))
        for relative, raw in streams
    )


#: The kinds of request, by the name a request carries.
_KINDS: dict[str, Callable[..., object]] = {
    "convert": convert_drawn,
    "size": compressed_sizes,
}


class Stopped(Exception):
    """The request was ended by :meth:`Converter.stop`: its answer is wanted by
    no one."""


class ConverterLost(RuntimeError):
    """The child ended during a request, and not by :meth:`Converter.stop`; the
    message says how."""


def _write(stream: BinaryIO, value: object) -> None:
    data = pickle.dumps(value, pickle.HIGHEST_PROTOCOL)
    stream.write(_LENGTH.pack(len(data)))
    stream.write(data)
    stream.flush()


def _read(stream: BinaryIO) -> object | None:
    """The next message, ``None`` at the end of the stream; one cut short is
    an :class:`EOFError`."""
    head = stream.read(_LENGTH.size)
    if not head:
        return None
    if len(head) < _LENGTH.size:
        raise EOFError("the stream ended inside a message's length")
    (length,) = _LENGTH.unpack(head)
    data = stream.read(length)
    if len(data) < length:
        raise EOFError(f"the stream ended {length - len(data)} bytes into a message")
    return pickle.loads(data)  # noqa: S301 - both ends are this program


def main() -> int:
    """The child: answer each request until the input ends."""
    requests, replies = sys.stdin.buffer, sys.stdout.buffer
    while (asked := _read(requests)) is not None:
        kind, arguments = asked
        try:
            answer = (True, _KINDS[kind](*arguments))
        except Exception as error:  # noqa: BLE001 - handed back as it was raised
            answer = (False, error)
        _write(replies, answer)
    return 0


class Converter:
    """The dialog's side: a child started on the first request and kept for
    the next, one at a time. :meth:`run` and :meth:`sizes` are called on the
    dialog's reading thread, :meth:`stop` and :meth:`close` on the UI
    thread."""

    def __init__(self, command: Sequence[str] | None = None) -> None:
        self._command = list(command) if command else program_command(FLAG)
        self._lock = threading.Lock()
        self._child: ChildProcess | None = None
        #: The child of the request in flight, and whether :meth:`stop` ended it.
        self._running: ChildProcess | None = None
        self._stopped = False

    def run(
        self,
        picture: Picture,
        spec: LayerSpec,
        rows: Sequence[Row],
        settings: Settings,
        reserved: Collection[int],
    ) -> tuple[Result, Picture]:
        """:func:`~shiny_egg.image_import.convert_drawn` run in the child,
        its result's spec the very ``spec`` given."""
        result, drawn = self._ask(
            "convert", (picture, spec, tuple(rows), settings, frozenset(reserved))
        )
        return replace(result, spec=spec), drawn

    def sizes(self, streams: Sequence[tuple[PurePosixPath, bytes]]) -> tuple[int, ...]:
        """:func:`compressed_sizes` run in the child."""
        return self._ask("size", (tuple(streams),))

    def _ask(self, kind: str, arguments: tuple) -> object:
        """``kind``'s answer to ``arguments`` from the child; what it raised
        is raised here. :class:`Stopped` where :meth:`stop` ended it,
        :class:`ConverterLost` where the child ended otherwise."""
        with self._lock:
            if self._child is None:
                self._child = ChildProcess(self._command, "image import child")
            child = self._running = self._child
            self._stopped = False
        try:
            _write(child.process.stdin, (kind, arguments))
            reply = _read(child.process.stdout)
            if reply is None:
                raise EOFError("the child ended before it answered")
        except (OSError, ValueError, EOFError) as error:
            with self._lock:
                stopped, self._running = self._stopped, None
                if self._child is child:
                    self._child = None
            if stopped:
                raise Stopped from None
            raise ConverterLost(
                f"the image import child was lost: {error}; {child.stop()}"
                f"{child.said()}"
            ) from None
        with self._lock:
            self._running = None
        ok, answer = reply
        if not ok:
            raise answer
        return answer

    def stop(self) -> None:
        """End the request in flight, killing its child; the next run starts
        another. An idle child is kept."""
        with self._lock:
            child = self._running
            if child is None:
                return
            self._stopped = True
            if self._child is child:
                self._child = None
        child.stop()

    def close(self) -> None:
        """End the child, stopping a request in flight."""
        self.stop()
        with self._lock:
            child, self._child = self._child, None
        if child is not None:
            child.close()
