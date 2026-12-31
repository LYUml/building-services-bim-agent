"""Fixed, relocatable evidence inventories for independent engineering replays."""

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from stat import FILE_ATTRIBUTE_REPARSE_POINT

from . import workspace
from .project_inputs import dump_json, load_json
from .source_refs import file_hash

INDEX = "evidence.json"


def _redirected(p):
    return p.is_symlink() or bool(getattr(p.lstat(), "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)


def fresh(out):
    root = Path(out).resolve()
    if not workspace.intake_output(root) or root.exists():
        raise ValueError("A fresh candidate directory under runs or the selected project is required")
    root.mkdir(parents=True, exist_ok=False)
    return root


def require_same(a, b, label):
    def canonical(value):
        return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))

    if canonical(a) != canonical(b):
        raise ValueError("Changed candidate " + label)


@dataclass(frozen=True)
class Inventory:
    schema: str
    files: tuple[str, ...]

    def __post_init__(self):
        if len(set(self.files)) != len(self.files) or any(
            not name
            or name in {INDEX, "."}
            or ":" in name
            or "\\" in name
            or Path(name).anchor
            or ".." in Path(name).parts
            or Path(name).as_posix() != name
            for name in self.files
        ):
            raise ValueError("Unique relative evidence names required")

    def _index(self, root):
        return dict(schema=self.schema, files={name: file_hash(root / name) for name in self.files})

    def copy(self, folder, root, *, partial=False):
        for name in self.files:
            path = folder / name
            if partial and not path.is_file():
                continue
            if not path.is_file() or _redirected(path) or path.resolve() != path:
                raise ValueError("Missing or redirected candidate artifact: " + name)
            target = root / name
            target.parent.mkdir(exist_ok=True, parents=True)
            if target.parent.resolve() != target.parent or _redirected(target.parent):
                raise ValueError("Unexpected candidate output link")
            with path.open("rb") as src, target.open("xb") as dest:
                shutil.copyfileobj(src, dest)
        if not partial:
            dump_json(root / INDEX, self._index(root))

    def _layout(self, root, *, indexed):
        if not workspace.allowed(root) or not root.is_dir() or _redirected(root):
            raise ValueError("Select a project candidate directory")
        expected = {Path(name) for name in self.files}
        if indexed:
            expected.add(Path(INDEX))
        folders = {p for n in expected for p in n.parents}
        for folder in sorted(folders, key=lambda p: len(p.parts)):
            entries = set()
            for p in (root / folder).iterdir():
                if _redirected(p) or p.resolve() != p:
                    raise ValueError("Redirected candidate evidence")
                relative = p.relative_to(root)
                if (relative in folders and p.is_dir()) or (relative in expected and p.is_file()):
                    entries.add(relative)
                else:
                    raise ValueError("Unexpected candidate evidence: " + p.name)
            if entries != {p for p in expected | folders if p != folder and p.parent == folder}:
                raise ValueError("Missing candidate evidence")

    def seal(self, root):
        """Index a new, already written delivery only after checking every path."""
        if not self.files or not workspace.intake_output(root):
            raise ValueError("A nonempty project delivery under runs or the selected project is required")
        self._layout(root, indexed=False)
        dump_json(root / INDEX, self._index(root))
        return self.verify(root)

    def verify(self, root):
        self._layout(root, indexed=True)
        if load_json(root / INDEX) != self._index(root):
            raise ValueError("Candidate evidence hash mismatch")
        return file_hash(root / INDEX)
