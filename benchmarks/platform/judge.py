"""Stand-alone project, installation perturbations and active floor against the full glazing survey."""

import runpy
from pathlib import Path
from copy import deepcopy
import math
import statistics
import shapely as sh

base = runpy.run_path(
    str(Path(__file__).resolve().parent.parent / "split-system" / "judge.py")
)


def review(m, b, p, hashes):
    cfg = b["split"]
    tol = cfg["setout_tolerance_m"]
    checks = 0
    failures = []
    trials = []
    samples = []
    for e in m["elements"]:
        if e["kind"] != "WINDOW":
            continue
        s = sh.from_wkt(e["wkt"]).centroid
        samples.append((e["id"], e["floor"], [s.x, s.y, e["z"] + 0.5 * e["h"]]))
    report = m["receivers"][m["zones"][0]["floor"]]
    actual = {r["id"]: r for r in report}
    if len(samples) != len(actual) or any(
        f != actual[k]["level"] or math.dist(xyz, actual[k]["xyz"]) > 1e-6
        for k, f, xyz in samples
    ):
        raise ValueError("Window survey integrity")
    for change in (0.0, -tol, tol):
        data = deepcopy(p)
        for v in data.get("choices", []):
            v["depth_m"] = round(v["depth_m"] + change, 10)
        r = base["review"](m, b, data, hashes, installation=True)
        if "details" not in r:
            return r
        checks += r["checks"]
        failures.extend([f"{change:+.3f} m / " + v for v in r["failures"]])
        trials.append(r)
    result = trials[0]
    for k, room in result["details"].items():
        detailed = [t["details"][k] for t in trials]
        reach = min(q["clean"] for q in detailed)
        loaded = min(q["filtered"] for q in detailed)
        far = max(q["far_m"] for q in detailed)
        room.update(
            worst_clean=reach,
            worst_filtered=loaded,
            worst_distance_m=far,
            score=15 * reach
            + 35 * loaded
            + 15 * min(1, room["t50_loaded_m"] / far)
            + 15 * max(0, 1 - room["length_m"] / 10),
        )
    score = statistics.mean(r["score"] for r in result["details"].values()) + min(
        20, max(0, cfg["window_dba"] - result["worst_dba"])
    )
    return dict(
        result,
        quality=score,
        checks=checks,
        passed=not failures,
        failures=failures,
        windows=len(samples),
    )
