"""Locate public modules using the same search roots as bsa.__path__."""

import ast
import io
import subprocess
import tarfile
from dataclasses import dataclass
from pathlib import Path

PACKAGE = Path("src/bsa")


@dataclass(frozen=True)
class Source:
    name: str
    path: str
    package: str
    domain: str
    data: bytes

    @property
    def group(self):
        return ".".join(self.name.split(".")[:2])


def files(root: Path, revision: str | None = None):
    """Read a checkout or immutable Git tree. Nothing is checked out or extracted."""
    if revision is None:
        base = root / PACKAGE
        for file in sorted(base.rglob("*.py")):
            if not file.resolve().is_relative_to(base.resolve()):
                raise ValueError(f"Source outside package: {file}")
            yield file.relative_to(base).as_posix(), file.read_bytes()
        return
    commit = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", revision + "^{commit}"], cwd=root, text=True
    ).strip()
    data = subprocess.check_output(["git", "archive", "--format=tar", commit, PACKAGE.as_posix()], cwd=root)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for item in archive:
            if item.name.endswith(".py"):
                if not item.isfile():
                    raise ValueError("Expected Git source file: " + item.name)
                yield Path(item.name).relative_to(PACKAGE).as_posix(), archive.extractfile(item).read()


def _roots(data):
    for node in ast.parse(data, filename="src/bsa/__init__.py").body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "DOMAINS" for t in node.targets
        ):
            domains = ast.literal_eval(node.value)
            if isinstance(domains, (tuple, list)) and all(
                isinstance(d, str) and d.isidentifier() for d in domains
            ):
                return {"_" + d: d for d in domains}
    raise ValueError("src/bsa/__init__.py must declare literal DOMAINS for the flat namespace")


class Catalog(dict):
    """Public names with a reverse map for accidental physical imports."""

    def __init__(self, roots, init):
        super().__init__()
        self.roots = roots
        self.exports = {"__version__", "__name__", "__path__", "__file__", "__package__"}
        for stmt in ast.parse(init).body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self.exports.add(stmt.name)
            if isinstance(stmt, ast.Assign):
                self.exports.update(t.id for t in stmt.targets if isinstance(t, ast.Name))
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                self.exports.update(a.asname or a.name.partition(".")[0] for a in stmt.names)

    def public(self, name):
        head, _, tail = name.partition(".")
        folder, _, leaf = tail.partition(".")
        if head == "bsa" and folder in self.roots and leaf:
            short = "bsa." + leaf
            if short in self and self[short].domain == self.roots[folder]:
                return short
        return name


def catalog(entries):
    files = dict(entries)
    if "__init__.py" not in files:
        raise ValueError("Missing src/bsa/__init__.py")
    roots = _roots(files["__init__.py"])
    result = Catalog(roots, files["__init__.py"])
    names = {}
    for path, data in sorted(files.items()):
        parts = list(Path(path).with_suffix("").parts)
        domain = parts[0]
        if domain in roots:
            domain = roots[parts.pop(0)]
        package = parts[-1:] == ["__init__"]
        if package:
            parts.pop()
        if not all(p.isidentifier() for p in parts):
            raise ValueError("Invalid Python module path: " + path)
        key = ".".join(["bsa", *parts])
        name = key.casefold()
        if name in names:
            raise ValueError(f"Ambiguous module {key}: {names[name]} and {path}")
        names[name] = path
        result[key] = Source(
            key,
            (PACKAGE / path).as_posix(),
            key if package else key.rpartition(".")[0],
            domain if parts else "root",
            data,
        )
    return result
