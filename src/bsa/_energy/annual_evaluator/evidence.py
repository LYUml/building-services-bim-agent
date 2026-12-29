"""Fixed evidence inventory and a separate rerun of the solver for each design."""

import math

from .. import candidate_evidence, energy_completion
from ..readback.codec import load_json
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
ARTIFACTS = candidate_evidence.Inventory("bsa.annual-evidence/1", FILES)


def verify_index(root, source):
    digest = ARTIFACTS.verify(root)
    candidate_evidence.require_same(source, load_json(root / "source.json"), "inputs")
    if file_hash(root / "weather.epw") != source["project"]["weather"]["sha256"]:
        raise ValueError("Annual weather file changed")
    return digest


def native_checks(root, fresh_proof):
    saved = energy_completion.inspect(root, 0, fresh_proof["engine_version"], fresh_proof["engine_sha256"])
    if not saved["completion_verified"]:
        raise ValueError("Saved native process completion is unverified")
    candidate_evidence.require_same(saved, load_json(root / "completion.json"), "completion")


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
