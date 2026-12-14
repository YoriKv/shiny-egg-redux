"""Which files a Python file depends on: the modules it imports, read from its
source rather than run, and theirs in turn; and which tests a set of changed
files reaches, the rules of ``pytest --changed`` (the root ``conftest.py``).

A module name resolves under the import roots it is given, in their order;
a name that resolves under none is the standard library or a third-party
package and is no dependency. A directory without ``__init__.py`` is not a
package. Every ``import`` and ``from ... import`` counts, at any depth (inside
a function too), relative ones included, and so does each name of a
module-level ``pytest_plugins``. ``import a.b.c`` depends on ``a/__init__.py``,
``a/b/__init__.py`` and ``a/b/c.py``; ``from a.b import c`` on ``a.b``, and on
``c`` when ``c`` is a module of its own.

The tree may be on a slow drive, so each file is parsed once and each folder
listed once: nothing asks the filesystem the same question twice.

A changed file is under one rule (:func:`plan`): one of :data:`RUN_ALL` runs
everything; a file under an import root is matched against a test's closure,
a non-Python one as its package's ``__init__.py``; one under a path a test
``watches`` keeps that test; :func:`ignored` selects nothing; and any other
file runs everything. A test's closure (:func:`kept`) is its module's, the
``conftest.py`` files' above it, and the Python files it watches.

A helper module that reads repository files it does not import names them in a
module-level :data:`DECLARED`; a test whose closure holds that helper watches
them (:func:`declaring` finds the helpers).

A file also spells paths (:meth:`Imports.spelled`): every string constant that
could be one, and each f-string's leading constant cut back to its last ``/``.
Every path a test watches is written with a literal start, so it is under a
path its closure spells.

What a file's source says is kept between runs in :func:`cache_file`
(:class:`Sources`), so an unchanged file is not read again.
"""

from __future__ import annotations

import ast
import getpass
import json
import os
import re
import tempfile
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

INIT = "__init__.py"

#: The import roots, repository-relative, in the order a name resolves: each
#: test folder is one, since its helpers are imported by their bare names.
IMPORT_ROOTS = ("yi", "editor", "yi/tests", "editor/tests", "editor/tests/ui")
#: The test folders, repository-relative.
TEST_ROOTS = ("yi/tests", "editor/tests")
#: A change to any of these runs everything.
RUN_ALL = frozenset({"pyproject.toml", "uv.lock", "conftest.py", ".envrc"})
#: Folders whose files no test reads, and the file names, in any folder,
#: besides ``*.md``.
IGNORED = ("docs/", "tmp/", ".claude/")
IGNORED_NAMES = frozenset({"LICENSE", "NOTICE"})
#: The module-level name of the repository paths a helper module reads.
DECLARED = "WATCHED"
#: The version of :class:`Sources`' file; another is ignored and rewritten.
SOURCES_FORMAT = 1
#: A string that could be a repository path: a name, then anything without
#: whitespace after a ``/``.
_PATHLIKE = re.compile(r"[\w.-]+(?:/\S*)?\Z")
_PATHLIKE_LONGEST = 255
#: How many threads :meth:`Sources.prefetch` stats with.
PREFETCH_THREADS = 16


def cache_file() -> Path:
    """:class:`Sources`' file: one per user, under the system temp directory."""
    user = re.sub(r"[^\w.-]", "_", getpass.getuser())
    return Path(tempfile.gettempdir()) / f"yi-test-sources-{user}" / "sources.json"


class Sources:
    """What each Python file's source says (:func:`_facts`), read once per
    file and kept in ``path`` between runs, keyed by the file's size and
    modification time; ``None`` keeps nothing. A file that is missing,
    unreadable or of another :data:`SOURCES_FORMAT` counts as empty. Several
    runs may share it, so :meth:`save` replaces it whole."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._kept: dict[str, list] = self._load() if path is not None else {}
        self._used: dict[str, list] = {}
        self._fresh = False
        self._stamps: dict[str, list[int]] = {}

    def prefetch(self) -> None:
        """Stats every file the kept file names at once, in threads: on a
        slow drive each stat waits on the drive, not the processor."""
        with ThreadPoolExecutor(PREFETCH_THREADS) as pool:
            for key, stamp in zip(
                self._kept, pool.map(_stamp, self._kept), strict=True
            ):
                if stamp is not None:
                    self._stamps[key] = stamp

    def facts(self, file: Path) -> dict:
        key = str(file)
        if key not in self._used:
            # Stat before reading: a write between the two changes the stamp.
            stamp = self._stamps.pop(key, None)
            if stamp is None:
                stat = file.stat()
                stamp = [stat.st_size, stat.st_mtime_ns]
            entry = self._kept.get(key)
            if entry is None or entry[0] != stamp:
                entry = [stamp, _facts(file.read_bytes(), file)]
                self._fresh = True
            self._used[key] = entry
        return self._used[key][1]

    def save(self) -> None:
        """Writes the files read since this was made, when any was new."""
        if self.path is None or not self._fresh:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"format": SOURCES_FORMAT, "files": self._used})
        fd, part = tempfile.mkstemp(dir=self.path.parent, suffix=".part")
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(text)
        try:
            os.replace(part, self.path)
        except PermissionError:  # Windows: another run is reading it
            os.unlink(part)

    def _load(self) -> dict[str, list]:
        try:
            told = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(told, dict) or told.get("format") != SOURCES_FORMAT:
            return {}
        return told["files"]


class Imports:
    """The import graph of the files under ``roots``.

    ``gone`` names files that count as present though they are missing (the
    files a change deleted), so what imported them still reaches them; each
    imports nothing.
    """

    def __init__(
        self,
        roots: Iterable[Path],
        *,
        gone: Iterable[Path] = (),
        sources: Sources | None = None,
    ) -> None:
        self._roots = tuple(Path(root) for root in roots)
        self._gone = frozenset(Path(path) for path in gone)
        self._sources = Sources() if sources is None else sources
        self._listings: dict[Path, dict[str, bool]] = {}
        self._direct: dict[Path, frozenset[Path]] = {}

    def is_file(self, path: Path) -> bool:
        if path in self._gone:
            return True
        is_dir = self._listing(path.parent).get(path.name)
        return is_dir is False

    def closure(self, *paths: Path) -> frozenset[Path]:
        """``paths`` and every file they import, transitively."""
        seen = set(paths)
        stack = list(paths)
        while stack:
            for found in self.direct(stack.pop()):
                if found not in seen:
                    seen.add(found)
                    stack.append(found)
        return frozenset(seen)

    def direct(self, path: Path) -> frozenset[Path]:
        """The files ``path`` itself imports."""
        if path not in self._direct:
            self._direct[path] = self._read(path)
        return self._direct[path]

    def declares(self, path: Path) -> bool:
        """Whether ``path`` assigns :data:`DECLARED` at module level."""
        return self._facts(path)["declares"]

    def spelled(self, path: Path) -> frozenset[str]:
        """The strings in ``path``'s source that could be repository paths:
        each string constant shaped like one, and each f-string's leading
        constant cut back to its last ``/`` (``f"yi/src/{x}"`` spells
        ``yi/src``)."""
        return frozenset(self._facts(path)["spelled"])

    def package(self, path: Path) -> Path | None:
        """The ``__init__.py`` of the innermost package holding ``path``, which
        is under an import root, or ``None`` when no folder between it and that
        root is one."""
        root = next(r for r in self._roots if path.is_relative_to(r))
        folder = path.parent
        while folder != root:
            if self.is_file(folder / INIT):
                return folder / INIT
            folder = folder.parent
        return None

    def _listing(self, folder: Path) -> dict[str, bool]:
        """``folder``'s entries, each with whether it is a folder. A folder
        under a root whose parent does not list it as one is not listed:
        each import tries every root for its first name."""
        if folder not in self._listings:
            parent = folder.parent
            if (
                folder not in self._roots
                and any(parent.is_relative_to(root) for root in self._roots)
                and self._listing(parent).get(folder.name) is not True
            ):
                listing = {}
            else:
                try:
                    with os.scandir(folder) as entries:
                        listing = {entry.name: entry.is_dir() for entry in entries}
                except (FileNotFoundError, NotADirectoryError):
                    listing = {}
            self._listings[folder] = listing
        return self._listings[folder]

    def _is_package(self, folder: Path) -> bool:
        return self.is_file(folder / INIT)

    def _facts(self, path: Path) -> dict:
        if (
            path in self._gone
            and self._listing(path.parent).get(path.name) is not False
        ):
            return _NO_FACTS
        return self._sources.facts(path)

    def _read(self, path: Path) -> frozenset[Path]:
        facts = self._facts(path)
        found: set[Path] = set()
        for name in facts["imports"]:
            found.update(self._absolute(name.split("."))[0])
        for level, module, names in facts["froms"]:
            found.update(self._from(path, level, module, names))
        found.discard(path)
        return frozenset(found)

    def _from(
        self, path: Path, level: int, module: str | None, names: list[str]
    ) -> set[Path]:
        parts = module.split(".") if module else []
        if level:
            base = path.parent
            for _ in range(level - 1):
                base = base.parent
            files, complete = self._walk(base, parts)
            if self._is_package(base):
                files.insert(0, base / INIT)
        else:
            files, complete = self._absolute(parts)
        found = set(files)
        # ``from package import name``: ``name`` may be a module of its own.
        if complete and (not parts or files[-1].name == INIT):
            folder = files[-1].parent if parts else base
            for name in names:
                if name != "*":
                    found.update(self._walk(folder, [name])[0])
        return found

    def _absolute(self, parts: list[str]) -> tuple[list[Path], bool]:
        """The files ``import <parts>`` runs, under the first root that has
        the top-level name, and whether the whole name resolved."""
        for root in self._roots:
            files, complete = self._walk(root, parts)
            if files:
                return files, complete
        return [], False

    def _walk(self, base: Path, parts: list[str]) -> tuple[list[Path], bool]:
        """The files of each part of ``parts``, a package or module in turn
        from ``base``; stops at the first part that is neither."""
        files: list[Path] = []
        for index, part in enumerate(parts):
            folder = base / part
            if self._is_package(folder):
                files.append(folder / INIT)
                base = folder
            elif index == len(parts) - 1 and self.is_file(base / f"{part}.py"):
                files.append(base / f"{part}.py")
            else:
                return files, False
        return files, True


def _stamp(file: str) -> list[int] | None:
    """A file's size and modification time, or ``None`` when it is gone, for
    :meth:`Sources.prefetch`."""
    try:
        stat = os.stat(file)
    except FileNotFoundError:
        return None
    return [stat.st_size, stat.st_mtime_ns]


#: A file a change deleted says nothing.
_NO_FACTS = {"imports": [], "froms": [], "declares": False, "spelled": []}


def _facts(source: bytes, path: Path) -> dict:
    """What :class:`Imports` needs of a file's source, as JSON: the dotted
    names of each ``import`` and module-level ``pytest_plugins``, each ``from``
    as ``[level, module, names]``, whether it assigns :data:`DECLARED` at module
    level, and the paths it spells (:meth:`Imports.spelled`)."""
    tree = ast.parse(source, filename=str(path))
    imports: list[str] = []
    froms: list[list] = []
    spelled: set[str] = set()
    parts: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            froms.append([node.level, node.module, [a.name for a in node.names]])
        elif isinstance(node, ast.JoinedStr):
            parts.update(id(value) for value in node.values)
            first = node.values[0] if node.values else None
            if isinstance(first, ast.Constant) and "/" in first.value:
                spelled.add(first.value[: first.value.rindex("/")])
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in parts
            and len(node.value) <= _PATHLIKE_LONGEST
            and _PATHLIKE.match(node.value)
        ):
            spelled.add(node.value)
    return {
        "imports": imports + _plugins(tree),
        "froms": froms,
        "declares": DECLARED in _assigned(tree),
        "spelled": sorted(spelled),
    }


def _assigned(tree: ast.Module) -> set[str]:
    """The names assigned at module level."""
    return {
        target.id
        for node in tree.body
        if isinstance(node, ast.Assign | ast.AnnAssign)
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name)
    }


def _plugins(tree: ast.Module) -> list[str]:
    """The names a module-level ``pytest_plugins`` assigns."""
    names: list[str] = []
    for node in tree.body:
        if not (
            isinstance(node, ast.Assign)
            and any(
                isinstance(t, ast.Name) and t.id == "pytest_plugins"
                for t in node.targets
            )
        ):
            continue
        value = node.value
        items = value.elts if isinstance(value, ast.Tuple | ast.List) else [value]
        names += [
            item.value
            for item in items
            if isinstance(item, ast.Constant) and isinstance(item.value, str)
        ]
    return names


# -- what a change reaches ---------------------------------------------------


@dataclass
class Plan:
    """What the changed files ask for: everything (with the reason), or the
    files a test's import closure is checked against."""

    files: list[str]
    everything: str | None = None
    imported: set[Path] = field(default_factory=set)


def plan(
    root: Path, files: list[str], watched: Iterable[str], imports: Imports
) -> Plan:
    """Sort each changed file under the rule that covers it; ``watched`` is
    every path a test watches."""
    watched = tuple(watched)
    result = Plan(files)
    for name in files:
        if name in RUN_ALL:
            result.everything = f"{name} changed"
            return result
        covered = any(under(name, path) for path in watched)
        path = root / name
        if in_roots(name) and name.endswith(".py"):
            result.imported.add(path)
        elif in_roots(name) and (package := imports.package(path)) is not None:
            result.imported.add(package)
        elif not covered and not ignored(name):
            result.everything = f"{name} changed and no rule covers it"
            return result
    return result


def kept(
    module: Path,
    watches: Sequence[str],
    plan: Plan,
    imports: Imports,
    root: Path,
    memo: dict,
) -> bool:
    """Whether a test of ``module`` that watches ``watches`` is kept: by the
    closure of its module and the ``conftest.py`` files above it, which takes
    in the Python files it watches (a script it runs), or by its watches."""
    scripts = tuple(root / path for path in watches if path.endswith(".py"))
    key = (module, scripts)
    if key not in memo:
        found = conftests(module, root, imports)
        memo[key] = not plan.imported.isdisjoint(
            imports.closure(module, *found, *scripts)
        )
    return memo[key] or any(
        under(name, path) for path in watches for name in plan.files
    )


def declaring(paths: Iterable[Path], imports: Imports) -> frozenset[Path]:
    """The files of ``paths``' closure that assign :data:`DECLARED`."""
    return frozenset(path for path in imports.closure(*paths) if imports.declares(path))


def conftests(module: Path, root: Path, imports: Imports) -> list[Path]:
    """Every ``conftest.py`` from ``module``'s folder up to ``root``."""
    found = []
    folder = module.parent
    while True:
        if imports.is_file(folder / "conftest.py"):
            found.append(folder / "conftest.py")
        if folder == root or folder == folder.parent:
            return found
        folder = folder.parent


def under(name: str, path: str) -> bool:
    """Whether the repository-relative ``name`` is ``path`` or inside it."""
    path = path.rstrip("/")
    return name == path or name.startswith(f"{path}/")


def in_roots(name: str) -> bool:
    return any(under(name, root) for root in IMPORT_ROOTS)


def ignored(name: str) -> bool:
    """Whether a change to ``name`` selects nothing of itself."""
    last = name.rsplit("/", 1)[-1]
    return last.endswith(".md") or last in IGNORED_NAMES or name.startswith(IGNORED)
