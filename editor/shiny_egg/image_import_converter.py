"""Import Image's pure-Python work in interpreters of their own, each with
its own GIL: in the editor's, the dialog's UI thread would wait for it after
every Qt call that lets the GIL go. :class:`Converter` runs the engine
(:func:`~shiny_egg.image_import.convert_drawn`) in one and compresses the
import's own files, to price their room (:func:`compressed_sizes`), over
several.

A run no longer wanted is let go and ends itself
(:mod:`shiny_egg.stoppable`), as an interpreter cannot be killed.

Standard library, ``yi_tools.packed`` and shiny_egg's Qt-free engine only: an
interpreter loads no Qt and no project. ``docs/editor/image-import.md`` "The
dialog" is where it sits.
"""

from __future__ import annotations

import pickle
import threading
from collections.abc import Callable, Collection, Iterator, Sequence
from concurrent.futures import (
    FIRST_COMPLETED,
    Future,
    InterpreterPoolExecutor,
    wait,
)
from dataclasses import replace
from functools import partial
from pathlib import Path, PurePosixPath

from shiny_egg.image_import import (
    LayerSpec,
    Picture,
    Result,
    Row,
    Settings,
    convert_drawn,
)
from shiny_egg.stoppable import Stopped, answer
from yi_tools import packed
from yi_tools.packed import Encode, Packed, RawFile

#: The folder ``shiny_egg`` is imported from, which an interpreter is given.
_ROOT = Path(__file__).resolve().parent.parent

#: What prices the import's own files: each compressed file's path in the
#: source and its raw bytes in, the length of each one's stream out.
type Sizer = Callable[[Sequence[tuple[PurePosixPath, bytes]]], tuple[int, ...]]


def compressed_sizes(
    streams: Sequence[tuple[PurePosixPath, bytes]], encode: Encode | None = None
) -> tuple[int, ...]:
    """The length of each of ``streams`` compressed as a build with
    Expandable graphics compresses an added file
    (:func:`yi_tools.packed.compiled_sizes`)."""
    files = [
        RawFile(Packed.of(relative), raw, None, "", True) for relative, raw in streams
    ]
    # A picture tried may never be imported, so its streams are not kept.
    if encode is None:
        return packed.compiled_sizes(files, fill=False)
    return packed.compiled_sizes(files, encode, fill=False)


class _Request:
    """One request's tasks over ``pool``, and what ends them."""

    def __init__(self, pool: InterpreterPoolExecutor) -> None:
        self._pool = pool
        self._lock = threading.Lock()
        #: The byte its tasks' checkpoints read.
        self._flag = bytearray(1)
        self._tasks: list[Future] = []
        #: Done once the request is stopped: what a wait for a task wakes on.
        self._stopped: Future[None] = Future()

    def submit(self, function: Callable, *arguments: object) -> Future:
        """``function(*arguments)`` in an interpreter."""
        # Arguments cross as they are only where all of them can, and a
        # memoryview cannot be pickled, so the rest are pickled here. The
        # partial is pickled by name, so the interpreter imports ``answer``'s
        # module; a plain function would cross as its code alone, and run
        # without its module's globals.
        asked = pickle.dumps((function, arguments), pickle.HIGHEST_PROTOCOL)
        with self._lock:
            if self._stopped.done():
                raise Stopped
            task = self._pool.submit(partial(answer), memoryview(self._flag), asked)
            self._tasks.append(task)
        return task

    def result(self, task: Future) -> object:
        """What ``task`` returned or raised, or :class:`Stopped` as soon as
        the request is, the task left to end by itself."""
        wait((task, self._stopped), return_when=FIRST_COMPLETED)
        if self._stopped.done():
            raise Stopped
        return task.result()

    def encode(self, files: Sequence[RawFile]) -> Iterator[bytes]:
        """The streams of ``files``, one file a task."""
        tasks = [self.submit(one.packed.stream, *one.arguments) for one in files]
        for task in tasks:
            yield self.result(task)

    def stop(self) -> None:
        """End the request, waiting for nothing: the asker is answered
        :class:`Stopped`, a task running ends at its next checkpoint, and one
        not begun never runs."""
        with self._lock:
            if self._stopped.done():
                return
            self._flag[0] = 1
            for task in self._tasks:
                task.cancel()
            self._stopped.set_result(None)


class Converter:
    """The dialog's interpreters: a pool made at the first request and kept
    for the next, one request at a time. :meth:`run` and :meth:`sizes` are
    called on the dialog's reading thread, :meth:`stop` and :meth:`close` on
    the UI thread, and neither of those waits."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pool: InterpreterPoolExecutor | None = None
        #: The request in flight.
        self._running: _Request | None = None
        self._closed = False

    def run(
        self,
        picture: Picture,
        spec: LayerSpec,
        rows: Sequence[Row],
        settings: Settings,
        reserved: Collection[int],
    ) -> tuple[Result, Picture]:
        """:func:`~shiny_egg.image_import.convert_drawn` run in an
        interpreter, its result's spec the very ``spec`` given."""
        asked = (picture, spec, tuple(rows), settings, frozenset(reserved))
        result, drawn = self._ask(
            lambda request: request.result(request.submit(convert_drawn, *asked))
        )
        return replace(result, spec=spec), drawn

    def sizes(self, streams: Sequence[tuple[PurePosixPath, bytes]]) -> tuple[int, ...]:
        """:func:`compressed_sizes`, each file compressed in an
        interpreter."""
        return self._ask(lambda request: compressed_sizes(streams, request.encode))

    def _ask[T](self, asking: Callable[[_Request], T]) -> T:
        """``asking``'s answer, given the request it makes; what it raised is
        raised here, and :class:`Stopped` where :meth:`stop` or :meth:`close`
        ended it, or the converter is closed."""
        with self._lock:
            if self._closed:
                raise Stopped
            if self._pool is None:
                self._pool = packed.encoders(_ROOT)
            request = self._running = _Request(self._pool)
        try:
            return asking(request)
        finally:
            # An error leaves the request's other files unwanted.
            request.stop()
            with self._lock:
                self._running = None

    def stop(self) -> None:
        """End the request in flight. An idle pool is kept."""
        with self._lock:
            request = self._running
        if request is not None:
            request.stop()

    def close(self) -> None:
        """End the request in flight and the interpreters, each once it is
        idle; whatever is asked from now on is :class:`Stopped`."""
        with self._lock:
            self._closed = True
            pool, self._pool = self._pool, None
        self.stop()
        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)
