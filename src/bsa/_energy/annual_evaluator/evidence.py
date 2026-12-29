"""Fixed evidence inventory and a separate rerun of the solver for each design."""

import json
import math
import shutil
from pathlib import Path

from .. import energy_completion, workspace
from ..readback.codec import dump_json, load_json
from ..source_refs import file_hash
from . import native

FILES = (
    *native.MODEL_FILES,
    *native.ENGINE_FILES,
    "completion.json",
    "source.json",
    "geometry.json",
    "annual.json",
    "hourly.csv",
    "result.json",
)
INDEX = "evidence.json"


def fresh(out):
    root = Path(out).resolve()
    if not workspace.intake_output(root) or root.exists():
        raise ValueError("A fresh candidate directory under runs or the selected project is required")
    root.mkdir(parents=True, exist_ok=False)
    return root


def copy(folder, root, *, partial=False):
    for name in FILES:
        path = folder / name
        if partial and not path.is_file():
            continue
        with path.open("rb") as src, (root / name).open("xb") as dest:
            shutil.copyfileobj(src, dest)
    if not partial:
        dump_json(root / INDEX, dict(schema="bsa.annual-evidence/1", files=_hashes(root)))


def _hashes(root):
    result = {}
    for name in FILES:
        path = root / name
        if not path.is_file() or path.resolve() != path or path.is_symlink():
            raise ValueError("Missing or redirected candidate evidence: " + name)
        result[name] = file_hash(path)
    return result


def require_same(a, b, label):
    def canonical(value):
        return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))

    if canonical(a) != canonical(b):
        raise ValueError("Changed annual candidate " + label)


def verify_index(root, source):
    path = root / INDEX
    if (
        not workspace.allowed(root)
        or not root.is_dir()
        or not path.is_file()
        or path.resolve() != path
        or set(p.name for p in root.iterdir()) != set(FILES) | {INDEX}
    ):
        raise ValueError("Missing or unexpected annual candidate evidence")
    expected = load_json(path)
    hashes = _hashes(root)
    if expected != dict(schema="bsa.annual-evidence/1", files=hashes):
        raise ValueError("Annual candidate evidence hash mismatch")
    require_same(source, load_json(root / "source.json"), "inputs")
    if hashes["weather.epw"] != source["project"]["weather"]["sha256"]:
        raise ValueError("Annual weather file changed")
    return file_hash(path)


def native_checks(root, fresh_proof):
    saved = energy_completion.inspect(root, 0, fresh_proof["engine_version"], fresh_proof["engine_sha256"])
    if not saved["completion_verified"]:
        raise ValueError("Saved native process completion is unverified")
    require_same(saved, load_json(root / "completion.json"), "completion")


def compare(a, b):
    if (
        a["failures"] != b["failures"]
        or a["metrics"].keys() != b["metrics"].keys()
        or any(
            not math.isclose(value, b["metrics"][key], abs_tol=1e-7, rel_tol=1e-9)
            for key, value in a["metrics"].items()
        )
    ):
        raise ValueError("Independent annual rerun differs from the saved metrics or constraints")
