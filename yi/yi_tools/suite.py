"""How the test suite runs, for the root ``conftest.py``: the time limit of one
test, how many workers ``-n auto`` starts, the files ``--touched`` names, and
the import closures an xdist controller decides once for ``--changed``.

A test that outlives its limit ends its process (:class:`Watchdog`);
``@pytest.mark.limit(seconds)`` gives one a limit of its own, and the opt-in
tests' shared skip marks give theirs as ``limit=``.
"""

from __future__ import annotations

import faulthandler
import fnmatch
import os
import threading
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

from yi_tools.affected import IMPORT_ROOTS, Imports, conftests, declaring, plan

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


class Watchdog:
    """Ends this process once an armed limit passes: it writes the test's name
    to ``fd``, every thread's stack, and the name again (last, so that the
    tail of piped output has it), then exits with status 1."""

    def __init__(self, fd: int) -> None:
        self.fd = fd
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
        os._exit(1)


def count_crashed_run(sched, crashitem: str) -> None:
    """Counts ``crashitem``, the test an xdist worker died in, as run in
    ``sched``, a scheduler that queues by scope (``--dist loadfile``): its
    ``remove_node`` queues the worker's units again whole, the crashed test
    still not run, and it would end the next worker too. A unit left with
    nothing to run leaves the queue.

    Reads xdist's internals (``_split_scope``, ``workqueue``), so a change in
    them raises here; ``yi/tests/test_crashed_test.py`` holds this against the
    installed xdist. A unit already handed back to a live worker is not
    queued, and that worker runs the test again: xdist sent it before this
    runs."""
    scope = sched._split_scope(crashitem)
    unit = sched.workqueue.get(scope)
    if unit is None:
        return
    if unit.get(crashitem) is not False:
        raise RuntimeError(f"xdist's queued {scope} holds no unrun {crashitem}")
    unit[crashitem] = True
    if all(unit.values()):
        del sched.workqueue[scope]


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


def reaching(
    root: Path, files: list[str], modules: Iterable[Path]
) -> tuple[set[str], set[str], dict[str, list[str]]]:
    """The files the import closures hold of the test ``modules``, their
    ``conftest.py`` files and every Python file of the import roots' packages
    (the scripts a test watches are among them); of those, the ones whose
    own closure takes in a changed Python file (as
    :func:`~yi_tools.affected.plan` sorts ``files``); and for each module and
    conftest whose closure holds a helper that declares what it reads, those
    helpers (:func:`~yi_tools.affected.declaring`). Repository-relative. A
    test whose module, conftests and watched Python files are all in the
    first set is kept, by its closure, exactly when one of them is in the
    second."""
    imports = Imports(
        [root / name for name in IMPORT_ROOTS], gone=[root / name for name in files]
    )
    # Every file counts as watched, so no file ends the sorting early: the
    # files run everything only through :data:`~yi_tools.affected.RUN_ALL`.
    imported = plan(root, files, files, imports).imported
    starts = {
        path
        for module in modules
        for path in (module, *conftests(module, root, imports))
    }
    walked = imports.closure(*starts, *_package_files(root))
    users: dict[Path, set[Path]] = {}
    for path in walked:
        for used in imports.direct(path):
            users.setdefault(used, set()).add(path)
    found = imported & walked
    stack = list(found)
    while stack:
        for user in users.get(stack.pop(), ()):
            if user not in found:
                found.add(user)
                stack.append(user)
    declared = {
        start.relative_to(root).as_posix(): sorted(_names(root, helpers))
        for start in starts
        if (helpers := declaring([start], imports))
    }
    return _names(root, walked), _names(root, found), declared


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
