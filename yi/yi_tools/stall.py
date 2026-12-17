"""A run with xdist workers ends itself when it stalls, for the root
``conftest.py``.

Each worker publishes what it is doing to a small file in a folder the run
shares (:class:`Publisher`): running a test, waiting for a test slot
(:mod:`yi_tools.slots`), or neither, and since when. The controller reads the
live workers' files every :data:`POLL` seconds (:class:`Guard`) and calls the
run stalled (:func:`stalled`) when no worker has run a test or waited for a
slot for :data:`IDLE_LIMIT` seconds, tests remaining or not, or when one worker has
waited for a slot for :data:`SLOT_LIMIT` seconds. A running test is the
per-test watchdog's (:class:`yi_tools.suite.Watchdog`), never a stall by
itself.

On a stall the controller writes one report to stderr: the rule, each
worker's state, the tests outstanding and, where :func:`faulthandler.register`
exists (not on Windows), every worker's stacks; then it has its main thread
end the run, which pytest unwinds as on Ctrl-C, with its summary. A run that
has not unwound within :data:`UNWIND` seconds has its workers killed and
exits.

Times are :func:`time.monotonic`, one clock for every process of a machine.
"""

from __future__ import annotations

import contextlib
import faulthandler
import json
import os
import signal
import threading
import time
import traceback
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

from yi_tools.suite import GRACE

#: How long, in seconds, a run may go on while no worker runs a test or waits
#: for a slot. A worker starting and collecting the whole suite on a crowded
#: host, at the start or as a replacement mid-run, is idle for under a minute.
IDLE_LIMIT = 300.0
#: How long, in seconds, one worker may wait for a test slot. A module holds
#: its slot across its tests, so a wait may outlast a real build's limit
#: (:data:`~yi_tools.suite.REAL_BUILD_LIMIT`), twice over, or the whole
#: suite's ten minutes behind another run, and still end.
SLOT_LIMIT = 1800.0
#: How often the controller reads the workers' states, in seconds.
POLL = 5.0
#: How long a stalled run has to unwind before its workers are killed and the
#: controller exits, in seconds: xdist gives its workers 10 s to stop.
UNWIND = 30.0
#: How long the controller waits for the workers' stacks, in seconds.
STACKS_WAIT = 3.0
#: How many outstanding tests the report names.
SHOWN = 30
#: A stalled run's exit status: pytest's for an interrupt.
INTERRUPTED = 2

TEST = "test"
SLOT = "slot"
IDLE = "idle"

_STACKS_SIGNAL = getattr(signal, "SIGUSR1", None)


@dataclass(frozen=True)
class State:
    """What one worker is doing (:data:`TEST`, :data:`SLOT` or :data:`IDLE`),
    since when, and its process id; a running test's id and time limit."""

    doing: str
    since: float
    pid: int
    test: str = ""
    limit: float = 0.0


@dataclass
class Outstanding:
    """The tests not yet finished, by the worker they are given to or
    ``"unassigned"``; while the workers are still collecting, unknown."""

    tests: dict[str, list[str]] = field(default_factory=dict)
    collected: bool = True

    @property
    def remaining(self) -> bool:
        return not self.collected or any(self.tests.values())


def state_file(folder: Path, worker: str) -> Path:
    return folder / f"state-{worker}.json"


def stacks_file(folder: Path, worker: str) -> Path:
    return folder / f"stacks-{worker}.txt"


class Publisher:
    """A worker's side: writes its :class:`State` to :func:`state_file`, one
    atomic replace per change, and dumps its stacks to :func:`stacks_file`
    when the controller asks with ``SIGUSR1`` (where there is one). Made at
    the worker's start, which counts as idle."""

    def __init__(self, folder: Path, worker: str) -> None:
        self.path = state_file(folder, worker)
        self._part = self.path.with_suffix(".part")
        self._stacks = None
        if _STACKS_SIGNAL is not None:
            self._stacks = stacks_file(folder, worker).open("w", encoding="utf-8")
            faulthandler.register(_STACKS_SIGNAL, file=self._stacks, all_threads=True)
        self.idle()

    def idle(self) -> None:
        self._write(State(IDLE, time.monotonic(), os.getpid()))

    def waiting(self) -> None:
        """Waiting for a test slot."""
        self._write(State(SLOT, time.monotonic(), os.getpid()))

    def running(self, test: str, limit: float) -> None:
        self._write(State(TEST, time.monotonic(), os.getpid(), test, limit))

    def close(self) -> None:
        if self._stacks is not None:
            faulthandler.unregister(_STACKS_SIGNAL)
            self._stacks.close()
            self._stacks = None

    def _write(self, state: State) -> None:
        self._part.write_text(json.dumps(asdict(state)), encoding="utf-8")
        # On Windows the controller reading the file blocks a replace for a
        # moment.
        for _ in range(100):
            try:
                os.replace(self._part, self.path)
                return
            except PermissionError:
                time.sleep(0.001)
        os.replace(self._part, self.path)


def read_state(path: Path) -> State | None:
    """The state in ``path``; ``None`` when Windows has it mid-replace."""
    try:
        return State(**json.loads(path.read_text(encoding="utf-8")))
    except PermissionError:
        return None


def stalled(
    states: Mapping[str, State], floor: float, now: float, remaining: bool
) -> str | None:
    """Which rule a stall trips, as a sentence, or ``None``: ``states`` are
    the live workers', ``floor`` the latest moment a worker started or died
    (the run's start at the least), ``remaining`` whether tests remain, which
    the sentence says.

    A test still running past its limit and :data:`~yi_tools.suite.GRACE`
    has ended its worker, whatever its file says: it counts as idle from
    then."""
    for worker, state in sorted(states.items()):
        waited = now - state.since
        if state.doing == SLOT and waited > SLOT_LIMIT:
            return (
                f"{worker} has waited {waited:.0f} s for a test slot, past the "
                f"{SLOT_LIMIT:g} s limit"
            )
    busy = floor
    for state in states.values():
        if state.doing == SLOT:
            return None
        if state.doing == TEST:
            ended = state.since + state.limit + GRACE
            if now < ended:
                return None
            busy = max(busy, ended)
        else:
            busy = max(busy, state.since)
    if now - busy > IDLE_LIMIT:
        left = "tests remain" if remaining else "no test remains and the run goes on"
        return (
            f"{left}, and no worker has run one or waited for a test "
            f"slot for {now - busy:.0f} s, past the {IDLE_LIMIT:g} s limit"
        )
    return None


def describe(state: State, now: float) -> str:
    """What a worker is doing, for the report."""
    took = f"{now - state.since:.0f} s"
    if state.doing == TEST:
        return f"running {state.test} for {took} (limit {state.limit:g} s)"
    if state.doing == SLOT:
        return f"waiting for a test slot for {took}"
    return f"neither running a test nor waiting for a slot, for {took}"


def report(
    rule: str,
    states: Mapping[str, State],
    outstanding: Outstanding,
    stacks: Mapping[str, str] | None,
    now: float,
) -> str:
    """The stall report: the rule, each worker's state, the outstanding tests
    (at most :data:`SHOWN`), and the workers' stacks, ``None`` where the
    platform cannot dump them."""
    lines = [f"the run stalled: {rule}", "workers:"]
    lines += [
        f"  {worker} (pid {state.pid}): {describe(state, now)}"
        for worker, state in sorted(states.items())
    ]
    if not states:
        lines.append("  none alive")
    if not outstanding.collected:
        lines.append("tests outstanding: unknown, the workers have not all collected")
    else:
        tests = [
            (worker, test)
            for worker, names in sorted(outstanding.tests.items())
            for test in names
        ]
        lines.append(f"tests outstanding: {len(tests)}")
        lines += [f"  {worker}: {test}" for worker, test in tests[:SHOWN]]
        if len(tests) > SHOWN:
            lines.append(f"  and {len(tests) - SHOWN} more")
    if stacks is None:
        lines.append(
            "workers' stacks: not available on this platform (no faulthandler.register)"
        )
    else:
        for worker, text in sorted(stacks.items()):
            lines += [f"{worker}'s stacks:", text.rstrip() or "  (none written)"]
    return "\n".join(lines) + "\n"


class Guard:
    """The controller's side: watches the live workers' states in ``folder``
    from a thread, and on a stall writes :func:`report` to ``fd`` and calls
    ``interrupt(rule)``, which has the main thread end the run.
    ``outstanding`` gives the tests not yet finished, from the thread.

    :meth:`node_up` and :meth:`node_down` follow xdist's view of which
    workers are alive; set :attr:`unwound` once the run has ended."""

    def __init__(
        self,
        folder: Path,
        fd: int,
        outstanding: Callable[[], Outstanding],
        interrupt: Callable[[str], None],
    ) -> None:
        self.folder = folder
        self.fd = fd
        self.outstanding = outstanding
        self.interrupt = interrupt
        #: The rule that ended the run; ``None`` while it has not stalled.
        self.stalled: str | None = None
        self.unwound = threading.Event()
        self._floor = time.monotonic()
        self._live: set[str] = set()
        self._known: dict[str, State] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._watch, name="stall", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def node_up(self, worker: str) -> None:
        with self._lock:
            self._live.add(worker)

    def node_down(self, worker: str) -> None:
        """A worker ended; a replacement may now start and collect."""
        with self._lock:
            self._live.discard(worker)
            self._known.pop(worker, None)
            self._floor = time.monotonic()

    def check(self, now: float) -> tuple[str | None, dict[str, State], Outstanding]:
        """The rule a stall trips at ``now`` (:func:`stalled`), the live
        workers' states, and the outstanding tests."""
        with self._lock:
            for worker in self._live:
                state = read_state(state_file(self.folder, worker))
                if state is not None:
                    self._known[worker] = state
            states = {w: self._known[w] for w in self._live if w in self._known}
            floor = self._floor
        outstanding = self.outstanding()
        return stalled(states, floor, now, outstanding.remaining), states, outstanding

    def _watch(self) -> None:
        while not self._stop.wait(POLL):
            now = time.monotonic()
            try:
                rule, states, outstanding = self.check(now)
            except Exception as error:  # an unwatched run may hang: end it
                os.write(self.fd, traceback.format_exc().encode())
                self.stalled = f"the stall guard failed: {error!r}"
                self.interrupt(self.stalled)
                return
            if rule is not None and not self._stop.is_set():
                self._end(rule, states, outstanding, now)
                return

    def _end(
        self, rule: str, states: dict[str, State], outstanding: Outstanding, now: float
    ) -> None:
        self.stalled = rule
        stacks = self._stacks(states)
        os.write(
            self.fd, ("\n" + report(rule, states, outstanding, stacks, now)).encode()
        )
        os.write(self.fd, b"the controller's threads:\n")
        faulthandler.dump_traceback(file=self.fd, all_threads=True)
        os.write(self.fd, f"the run stalled: {rule}; ending it\n".encode())
        self.interrupt(rule)
        if self.unwound.wait(UNWIND):
            return
        for state in states.values():
            with contextlib.suppress(OSError):  # one that has ended meanwhile
                os.kill(state.pid, getattr(signal, "SIGKILL", signal.SIGTERM))
        os.write(
            self.fd,
            f"the run did not end within {UNWIND:g} s of its stall: its workers "
            "were killed and it ends here\n".encode(),
        )
        os._exit(INTERRUPTED)

    def _stacks(self, states: dict[str, State]) -> dict[str, str] | None:
        """Each live worker's stacks, asked for with a signal."""
        if _STACKS_SIGNAL is None:
            return None
        paths = {worker: stacks_file(self.folder, worker) for worker in states}
        sizes = {worker: path.stat().st_size for worker, path in paths.items()}
        for state in states.values():
            with contextlib.suppress(ProcessLookupError):  # ended meanwhile
                os.kill(state.pid, _STACKS_SIGNAL)
        deadline = time.monotonic() + STACKS_WAIT
        while time.monotonic() < deadline and any(
            path.stat().st_size == sizes[worker] for worker, path in paths.items()
        ):
            time.sleep(0.05)
        # A dump may still be under way: a moment more lets it finish.
        time.sleep(0.2)
        found = {}
        for worker, path in paths.items():
            with path.open("rb") as dumped:
                dumped.seek(sizes[worker])
                found[worker] = dumped.read().decode("utf-8", "replace")
        return found
