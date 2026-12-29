"""Regenerate saved evidence, then compare it with a separate native execution."""

import csv
import math

from .. import ubuntu_completion
from ..candidate_evidence import Inventory, require_same
from ..readback.codec import load_json
from ..source_refs import file_hash
from . import audit

ARTIFACTS = Inventory(
    "bsa.moosas-energyplus/1",
    (
        "eplusout.sql",
        "eplusout.err",
        "eplusout.end",
        "engine.log",
        "completion.json",
        "hourly.csv",
        "results.json",
    ),
)


def compare_hourly(path, fresh):
    # MOOSAS can change the IDF surface order. Keep the resulting roundoff
    # tolerance explicit and check every value, hour and heading.
    with path.open(encoding="utf8", newline="") as a, fresh.open(encoding="utf8", newline="") as b:
        first, second = csv.reader(a), csv.reader(b)
        if next(first) != next(second):
            raise ValueError("Replayed EnergyPlus series headers differ")
        for left, right in zip(first, second, strict=True):
            if left[:4] != right[:4] or any(
                not math.isclose(float(x), float(y), abs_tol=1e-6, rel_tol=1e-8)
                for x, y in zip(left[4:], right[4:], strict=True)
            ):
                raise ValueError("Replayed EnergyPlus series differ at " + str(left[:4]))


def compare_result(saved, actual):
    a, b = saved.copy(), actual.copy()
    for key, tolerance in (("zone_c", 1e-6), ("ideal_loads_thermal_kwh", 1e-4)):
        first, second = a.pop(key), b.pop(key)
        if first.keys() != second.keys() or any(
            not math.isclose(v, second[k], abs_tol=tolerance, rel_tol=1e-8) for k, v in first.items()
        ):
            raise ValueError("Replayed annual result differs for " + key)
    require_same(a, b, "EnergyPlus geometry, schedules or warnings")


def verify(root, job, request, source, rerun):
    before = ARTIFACTS.verify(root)
    proof = ubuntu_completion.inspect(root, 0)
    if not proof["completion_verified"]:
        raise ValueError("Original EnergyPlus completion is unverified")
    require_same(proof, load_json(root / "completion.json"), "EnergyPlus completion")
    file = job / "original.csv"
    original = audit.results(root, request, source, file)
    require_same(original, load_json(root / "results.json"), "EnergyPlus results")
    if file_hash(file) != file_hash(root / "hourly.csv"):
        raise ValueError("Saved EnergyPlus series differs from its SQL")
    compare_hourly(file, job / "solver/hourly.csv")
    compare_result(original, rerun)
    if ARTIFACTS.verify(root) != before:
        raise ValueError("EnergyPlus evidence changed during replay")
    return original
