"""How the test suite runs, for the root ``conftest.py``: the time limit of one
test, how many workers ``-n auto`` starts, the files ``--touched`` names, and
the import closures and skipped modules an xdist controller decides once for
``--changed``; and, for the fixtures of the real builds, a build made once by
all of a run's workers (:func:`once`).

A test that outlives its limit ends its process (:class:`Watchdog`);
``@pytest.mark.limit(seconds)`` gives one a limit of its own, and the opt-in
tests' shared skip marks give theirs as ``limit=``.
"""

from __future__ import annotations

import faulthandler
import fnmatch
import os
import pickle
import shutil
import threading
import time
import traceback
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from yi_tools.affected import (
    IMPORT_ROOTS,
    TEST_ROOTS,
    Imports,
    Sources,
    conftests,
    plan,
    under,
)
from yi_tools.file_lock import try_lock, unlock

#: A test's time limit, in seconds: its setup, call and teardown together.
LIMIT = 60.0
#: The limit of a test that may make a real asar build, its module's or the
#: session's included.
REAL_BUILD_LIMIT = 900.0
#: The limit of a test that may boot the emulator core.
EMULATOR_LIMIT = 180.0
#: How long after the limit :mod:`faulthandler` ends the process, should the
#: watchdog's thread never get the interpreter lock.
GRACE = 10.0
#: How often a process waiting in :func:`once` tries the lock again, in seconds.
ONCE_POLL = 0.1
#: The :func:`once` folder of the stock build, in :func:`run_folder`: one
#: build serves both suites' fixtures of it.
STOCK_BUILD = "stock-build"


# -- what a run's workers make once --------------------------------------------


def run_folder(basetemp: Path, worker_id: str) -> Path:
    """The temporary folder every process of this pytest run shares, given
    this process's ``basetemp`` and xdist's ``worker_id`` (``"master"``
    outside a worker): a worker's basetemp is a folder in the controller's,
    which no other run shares."""
    return basetemp if worker_id == "master" else basetemp.parent


def once[T](folder: Path, make: Callable[[Path], T]) -> T:
    """``make(folder)``, made by the first process to ask for ``folder`` and
    read back by every later one, this one included.

    The asker holds an OS lock on ``<folder>.lock`` throughout, so the others
    wait; the result is pickled to ``<folder>.made``. A ``make`` that raised
    leaves its traceback in ``<folder>.failed``, and every later asker raises
    it as a :class:`RuntimeError` rather than making it again. A process that
    died mid-make leaves neither, and the next asker makes it afresh."""
    folder.parent.mkdir(parents=True, exist_ok=True)
    made = folder.with_name(f"{folder.name}.made")
    failed = folder.with_name(f"{folder.name}.failed")
    fd = os.open(folder.with_name(f"{folder.name}.lock"), os.O_RDWR | os.O_CREAT)
    try:
        while not try_lock(fd):
            time.sleep(ONCE_POLL)
        try:
            if failed.exists():
                raise RuntimeError(
                    f"making {folder} failed earlier in this run:\n"
                    + failed.read_text(encoding="utf-8")
                )
            if made.exists():
                return pickle.loads(made.read_bytes())
            if folder.exists():
                shutil.rmtree(folder)
            folder.mkdir()
            try:
                result = make(folder)
            except Exception:
                failed.write_text(traceback.format_exc(), encoding="utf-8")
                raise
            made.write_bytes(pickle.dumps(result))
            return result
        finally:
            unlock(fd)
    finally:
        os.close(fd)


class Watchdog:
    """Ends this process once an armed limit passes: it writes the test's name
    to ``fd``, every thread's stack, and the name again (last, so that the
    tail of piped output has it), records the test in ``crashed``
    (:func:`record_crashed`) when given one, then exits with status 1."""

    def __init__(self, fd: int, crashed: Path | None = None) -> None:
        self.fd = fd
        self.crashed = crashed
        self._timer: threading.Timer | None = None

    def arm(self, seconds: float, name: str) -> None:
        self.disarm()
        self._timer = threading.Timer(seconds, self._fire, (seconds, name))
        self._timer.daemon = True
        self._timer.start()
        faulthandler.dump_traceback_later(seconds + GRACE, exit=True, file=self.fd)

    def disarm(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
            faulthandler.cancel_dump_traceback_later()

    def _fire(self, seconds: float, name: str) -> None:
        said = f"{name} ran past its {seconds:g} s time limit\n"
        os.write(self.fd, f"\n{said}".encode())
        faulthandler.dump_traceback(file=self.fd, all_threads=True)
        os.write(self.fd, said.encode())
        if self.crashed is not None:
            record_crashed(self.crashed, name)
        os._exit(1)


def record_crashed(path: Path, nodeid: str) -> None:
    """Adds ``nodeid`` to the tests that ended an xdist worker of this run,
    which no worker runs again (:func:`crashed_tests`).

    xdist queues a dead worker's tests again, the one it died in included, and
    a worker may be sent them before the controller hears of the death: so
    the watchdog records a test past its limit before it ends the worker, and
    the controller records any other crash when xdist reports it."""
    with path.open("a", encoding="utf-8") as out:
        out.write(nodeid + "\n")


def crashed_tests(path: Path) -> set[str]:
    """The tests :func:`record_crashed` recorded in ``path``."""
    return set(path.read_text(encoding="utf-8").splitlines())


def module_count(args: Iterable[str], root: Path, patterns: Sequence[str]) -> int:
    """How many test modules the paths in ``args`` (as pytest takes them,
    relative to ``root``) name: a file counts once, ``path::test`` as its file,
    and a folder holds every file under it matching one of ``patterns``."""
    return len(modules_under(args, root, patterns))


def modules_under(
    args: Iterable[str], root: Path, patterns: Sequence[str]
) -> set[Path]:
    """The test modules :func:`module_count` counts."""
    found: set[Path] = set()
    for arg in args:
        path = root / arg.split("::", 1)[0]
        if path.is_dir():
            for folder, dirs, files in os.walk(path):
                dirs[:] = [d for d in dirs if not d.startswith((".", "__"))]
                found.update(
                    Path(folder, name)
                    for name in files
                    if any(fnmatch.fnmatch(name, pattern) for pattern in patterns)
                )
        elif path.is_file():
            found.add(path)
    return found


def touched_files(
    root: Path, values: Iterable[str], tracked: Callable[[list[str]], set[str]]
) -> list[str]:
    """The repository-relative files ``--touched`` names, sorted: ``values``
    are comma-separated lists of paths relative to ``root`` (or absolute under
    it), and a folder stands for every file under it. A path that exists
    nowhere must be one of ``tracked(missing)``, the files git knows: a deleted
    file. Raises :class:`ValueError` naming any other."""
    names: set[str] = set()
    missing: list[str] = []
    for value in values:
        for given in filter(None, (part.strip() for part in value.split(","))):
            name = _relative(root, given)
            path = root / name
            if path.is_dir():
                names.update(_files_under(root, path))
            elif path.exists():
                names.add(name)
            else:
                missing.append(name)
    unknown = [name for name in missing if name not in tracked(missing)]
    if unknown:
        raise ValueError(
            f"--touched: no such file, here or deleted from git: {', '.join(unknown)}"
        )
    return sorted(names.union(missing))


def _relative(root: Path, given: str) -> str:
    path = Path(given.replace("\\", "/"))
    if path.is_absolute():
        if not path.is_relative_to(root):
            raise ValueError(f"--touched: {given} is outside {root}")
        path = path.relative_to(root)
    name = os.path.normpath(path.as_posix()).replace("\\", "/")
    if name in (".", "..") or name.startswith("../"):
        raise ValueError(f"--touched: {given} is not a path inside {root}")
    return name


def _files_under(root: Path, folder: Path) -> list[str]:
    found = []
    for at, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        found += [Path(at, name).relative_to(root).as_posix() for name in files]
    return found


# -- --changed's closures, decided once ----------------------------------------


@dataclass
class Reached:
    """What an xdist controller decides once for ``--changed``, for every
    worker (:func:`reaching`); paths are repository-relative.

    A test whose module, conftests and watched Python files are all in
    ``walked`` is kept, by its closure, exactly when one of them is in
    ``reaching``. ``declared`` names, for each module and conftest whose
    closure holds a helper that declares what it reads, those helpers
    (:func:`~yi_tools.affected.declaring`). ``skipped`` are the test modules
    the changes cannot reach, which are not collected; ``spelled`` has, for
    each other module, the paths its closure spells, under one of which each
    path its tests watch must be."""

    walked: set[str]
    reaching: set[str]
    declared: dict[str, list[str]]
    skipped: set[str] = field(default_factory=set)
    spelled: dict[str, list[str]] = field(default_factory=dict)

    def as_json(self) -> dict:
        return {
            "walked": sorted(self.walked),
            "reaching": sorted(self.reaching),
            "declared": self.declared,
            "skipped": sorted(self.skipped),
            "spelled": self.spelled,
        }

    @classmethod
    def from_json(cls, told: dict) -> Reached:
        return cls(
            set(told["walked"]),
            set(told["reaching"]),
            told["declared"],
            set(told["skipped"]),
            told["spelled"],
        )


def reaching(
    root: Path,
    files: list[str],
    modules: Iterable[Path],
    sources: Sources | None = None,
) -> Reached:
    """The files the import closures hold of the test ``modules``, their
    ``conftest.py`` files, the Python files they spell and every Python file
    of the import roots' packages (the scripts a test watches are among them);
    of those, the ones whose own closure takes in a changed Python file (as
    :func:`~yi_tools.affected.plan` sorts ``files``); the helpers each
    declares; and which modules need not be collected (:class:`Reached`).

    A module is skipped when none of its module, conftests and the Python
    files they spell reaches a changed file, no changed file is under a path
    they spell, and the changes do not run everything. Only the test folders'
    files and the conftests count as spelling (:func:`spelled`).
    ``sources`` caches what each file's source says."""
    if sources is not None:
        sources.prefetch()
    imports = Imports(
        [root / name for name in IMPORT_ROOTS],
        gone=[root / name for name in files],
        sources=sources,
    )
    # Every file counts as watched, so no file ends the sorting early: the
    # files run everything only through :data:`~yi_tools.affected.RUN_ALL`.
    imported = plan(root, files, files, imports).imported
    starts = {module: [module, *conftests(module, root, imports)] for module in modules}
    top = {entry.name for entry in os.scandir(root)}
    memo: dict[Path, set[str] | None] = {}
    spells = {
        module: spelled(root, top, imports, paths, memo)
        for module, paths in starts.items()
    }
    scripts = {
        module: [
            root / name
            for name in names
            if name.endswith(".py") and imports.is_file(root / name)
        ]
        for module, names in spells.items()
    }
    walked = imports.closure(
        *{path for paths in starts.values() for path in paths},
        *{path for paths in scripts.values() for path in paths},
        *_package_files(root),
    )
    users: dict[Path, set[Path]] = {}
    for path in walked:
        for used in imports.direct(path):
            users.setdefault(used, set()).add(path)
    found = _users_of(imported & walked, users)
    declarers: dict[Path, set[Path]] = {}
    for helper in (path for path in walked if imports.declares(path)):
        for user in _users_of([helper], users):
            declarers.setdefault(user, set()).add(helper)
    declared = {
        start.relative_to(root).as_posix(): sorted(_names(root, declarers[start]))
        for start in {path for paths in starts.values() for path in paths}
        if start in declarers
    }
    every = {name for names in spells.values() for name in names}
    skipped: set[Path] = set()
    if not plan(root, files, every, imports).everything:
        skipped = {
            module
            for module in modules
            if found.isdisjoint([*starts[module], *scripts[module]])
            and not any(under(name, path) for path in spells[module] for name in files)
        }
    if sources is not None:
        sources.save()
    return Reached(
        _names(root, walked),
        _names(root, found),
        declared,
        _names(root, skipped),
        {
            module.relative_to(root).as_posix(): sorted(names)
            for module, names in spells.items()
            if module not in skipped
        },
    )


def spelled(
    root: Path,
    top: set[str],
    imports: Imports,
    starts: Iterable[Path],
    memo: dict[Path, set[str] | None],
) -> set[str]:
    """The paths the closure of ``starts`` spells
    (:meth:`~yi_tools.affected.Imports.spelled`) whose first part is one of
    ``top``, the entries of ``root``. Only a conftest and a file of the test
    folders spell: a test's watches are written there, while the tooling and
    the editor spell the repository's own top folders. Neither imports a test
    file, so the walk follows the test files' imports alone. ``memo`` holds
    each file's paths, ``None`` for a file that does not spell."""
    tests = [root / name for name in TEST_ROOTS]

    def own(path: Path) -> set[str] | None:
        if path not in memo:
            memo[path] = (
                {name for name in imports.spelled(path) if name.split("/", 1)[0] in top}
                if path.name == "conftest.py"
                or any(path.is_relative_to(folder) for folder in tests)
                else None
            )
        return memo[path]

    found: set[str] = set()
    seen = set(starts)
    stack = list(seen)
    while stack:
        path = stack.pop()
        names = own(path)
        if names is None:
            continue
        found |= names
        for used in imports.direct(path):
            if used not in seen:
                seen.add(used)
                stack.append(used)
    return found


def _users_of(paths: Iterable[Path], users: dict[Path, set[Path]]) -> set[Path]:
    """``paths`` and every file that imports one of them, transitively."""
    found = set(paths)
    stack = list(found)
    while stack:
        for user in users.get(stack.pop(), ()):
            if user not in found:
                found.add(user)
                stack.append(user)
    return found


def _package_files(root: Path) -> list[Path]:
    """The Python files directly in each import root and in the packages
    under it, at any depth."""
    found = []
    for name in IMPORT_ROOTS:
        for folder, dirs, files in os.walk(root / name):
            dirs[:] = [d for d in dirs if Path(folder, d, "__init__.py").is_file()]
            found += [Path(folder, file) for file in files if file.endswith(".py")]
    return found


def _names(root: Path, paths: Iterable[Path]) -> set[str]:
    return {path.relative_to(root).as_posix() for path in paths}
