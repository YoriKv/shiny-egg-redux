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
"""

from __future__ import annotations

import ast
import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

INIT = "__init__.py"

#: The import roots, repository-relative, in the order a name resolves: each
#: test folder is one, since its helpers are imported by their bare names.
IMPORT_ROOTS = ("yi", "editor", "yi/tests", "editor/tests", "editor/tests/ui")
#: A change to any of these runs everything.
RUN_ALL = frozenset({"pyproject.toml", "uv.lock", "conftest.py", ".envrc"})
#: Folders whose files no test reads, and root-level files besides ``*.md``.
IGNORED = ("docs/", "tmp/", ".claude/")
IGNORED_AT_ROOT = frozenset({"LICENSE"})
#: The module-level name of the repository paths a helper module reads.
DECLARED = "WATCHED"


class Imports:
    """The import graph of the files under ``roots``.

    ``gone`` names files that count as present though they are missing (the
    files a change deleted), so what imported them still reaches them; each
    imports nothing.
    """

    def __init__(self, roots: Iterable[Path], *, gone: Iterable[Path] = ()) -> None:
        self._roots = tuple(Path(root) for root in roots)
        self._gone = frozenset(Path(path) for path in gone)
        self._listings: dict[Path, dict[str, bool]] = {}
        self._direct: dict[Path, frozenset[Path]] = {}
        self._declares: set[Path] = set()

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
        self.direct(path)
        return path in self._declares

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
        """``folder``'s entries, each with whether it is a folder."""
        if folder not in self._listings:
            try:
                with os.scandir(folder) as entries:
                    listing = {entry.name: entry.is_dir() for entry in entries}
            except (FileNotFoundError, NotADirectoryError):
                listing = {}
            self._listings[folder] = listing
        return self._listings[folder]

    def _is_package(self, folder: Path) -> bool:
        return self.is_file(folder / INIT)

    def _read(self, path: Path) -> frozenset[Path]:
        if (
            path in self._gone
            and self._listing(path.parent).get(path.name) is not False
        ):
            return frozenset()
        tree = ast.parse(path.read_bytes(), filename=str(path))
        found: set[Path] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    found.update(self._absolute(alias.name.split("."))[0])
            elif isinstance(node, ast.ImportFrom):
                found.update(self._from(path, node))
        for name in _plugins(tree):
            found.update(self._absolute(name.split("."))[0])
        if DECLARED in _assigned(tree):
            self._declares.add(path)
        found.discard(path)
        return frozenset(found)

    def _from(self, path: Path, node: ast.ImportFrom) -> set[Path]:
        parts = node.module.split(".") if node.module else []
        if node.level:
            base = path.parent
            for _ in range(node.level - 1):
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
            for alias in node.names:
                if alias.name != "*":
                    found.update(self._walk(folder, [alias.name])[0])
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
    if "/" not in name:
        return name.endswith(".md") or name in IGNORED_AT_ROOT
    return name.startswith(IGNORED)
