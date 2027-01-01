"""Fixed, relocatable evidence inventories for independent engineering replays."""

from contextlib import contextmanager
import hashlib
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from stat import FILE_ATTRIBUTE_REPARSE_POINT
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from . import workspace
from .project_inputs import dump_json, load_json, same_json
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
    if not same_json(a, b):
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

    def _check_index(self, root):
        if load_json(root / INDEX) != self._index(root):
            raise ValueError("Candidate evidence hash mismatch")
        return file_hash(root / INDEX)

    def _native(self):
        return tuple(n for n in self.files if n.endswith((".sql", ".epw", ".osm", ".idf")))

    @contextmanager
    def view(self, root):
        """Open the original evidence layout, restoring at most one candidate per worker."""
        from . import work_area

        bundle = root / "native.zip"
        if not bundle.exists():
            self._layout(root, indexed=True)
            before = self._check_index(root)
            yield root
            self._layout(root, indexed=True)
            if self._check_index(root) != before:
                raise ValueError("Changed candidate during replay")
            return
        names = self._native()
        if not names or self.schema not in ("bsa.annual-evidence/1", "bsa.roomair-evidence/1"):
            raise ValueError("Unexpected native bundle")
        loose = tuple(n for n in self.files if n not in names)
        layout = Inventory(self.schema, (*loose, bundle.name))
        layout._layout(root, indexed=True)
        before = file_hash(bundle)
        with work_area.scratch() as job:
            for name in (*loose, INDEX):
                (job / name).parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(root / name, job / name)
            try:
                with ZipFile(bundle) as archive:
                    if tuple(archive.namelist()) != names:
                        raise ValueError("Unexpected native evidence members")
                    for item in archive.infolist():
                        target = job / item.filename
                        target.parent.mkdir(exist_ok=True, parents=True)
                        with archive.open(item) as src, target.open("xb") as dest:
                            shutil.copyfileobj(src, dest)
            except BadZipFile as exc:
                raise ValueError("Damaged native evidence") from exc
            digest = self._check_index(job)
            yield job
            layout._layout(root, indexed=True)
            if (file_hash(bundle) != before or file_hash(root / INDEX) != digest
                    or any(file_hash(root / n) != file_hash(job / n) for n in loose)):
                raise ValueError("Changed candidate during replay")

    def verify(self, root):
        if not (root / "native.zip").exists():
            self._layout(root, indexed=True)
            return self._check_index(root)
        with self.view(root) as folder:
            return file_hash(folder / INDEX)

    def retire_native(self, root):
        """Only called by the producer after selection, before the outer manifest."""
        if os.environ.get("BSA_KEEP_ENERGY_RAW") == "1":
            return
        names = self._native()
        if self.schema not in ("bsa.annual-evidence/1", "bsa.roomair-evidence/1"):
            return
        if not names or not workspace.intake_output(root):
            return
        from .work_area import _plain

        _plain(root)
        self._layout(root, indexed=True)
        digest = self._check_index(root)
        if any((root / n).stat().st_nlink != 1 for n in names):
            return
        bundle = root / "native.zip"
        with ZipFile(bundle, "x", compression=ZIP_DEFLATED, compresslevel=1) as archive:
            for name in names:
                archive.write(root / name, name)

        with ZipFile(bundle) as archive:
            hashes = load_json(root / INDEX)["files"]
            for name in names:
                with archive.open(name) as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != hashes[name]:
                        raise ValueError("Native archive mismatch")
        _plain(root)
        if _redirected(bundle) or any(_redirected(root / name) for name in names):
            raise ValueError("Redirected native evidence")
        if self._check_index(root) != digest:
            raise ValueError("Changed native evidence before cleanup")
        for name in names:
            (root / name).unlink()
