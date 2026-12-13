"""Supplementary diagnostics for sealed platform decisions. Never used for qualification."""

from copy import deepcopy
from pathlib import Path
import math
import argparse
import hashlib
import json
import runpy
import statistics

root = Path(__file__).resolve().parent
base = runpy.run_path(str(root.parent / "split-system" / "judge.py"))
review = base["review"]
robust = runpy.run_path(str(root / "judge.py"))["review"]


def read(path):
    return json.loads(path.read_bytes().decode("utf-8-sig"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def trial(m, b, p, hashes):
    base_result = robust(m, b, p, hashes)
    if not base_result["passed"]:
        return {"evaluated": False, "reason": "Did not meet original design limits"}

    def stats(rows):
        details = list(rows.values())
        return dict(
            supply_lps=[round(z["loaded_lps"], 3) for z in details],
            min_fraction=round(min(z["loaded_lps"] / z["lps"] for z in details), 6),
            mean_coverage=round(
                statistics.mean(z["worst_filtered"] for z in details), 6
            ),
            min_coverage=round(min(z["worst_filtered"] for z in details), 6),
        )

    filters = []
    for pa in [0.0, 5.0, 10.0, 15.0, 20.0]:
        bp = deepcopy(b)
        bp["split"]["filter_allowance_pa"] = pa
        r = robust(m, bp, p, hashes)
        filters.append(
            dict(
                pa=pa, passed=r["passed"], failures=r["failures"], **stats(r["details"])
            )
        )
    moves = []
    for step in range(-20, 21, 5):
        shifted = deepcopy(p)
        for z in shifted["choices"]:
            z["depth_m"] = round(z["depth_m"] + step / 1000, 6)
        r = review(m, b, shifted, hashes, installation=True)
        moves.append(
            dict(
                mm=step,
                failures=r["failures"],
                coverage={k: round(v["filtered"], 6) for k, v in r["details"].items()},
            )
        )
    far = base_result["worst_dba"]
    return dict(
        evaluated=True,
        filter=filters,
        placement=moves,
        level_db=round(far, 4),
        directivity_four_db=round(far + 10 * math.log10(2), 4),
    )


def replay(folder):
    info = read(folder / "frozen.json")
    if info["study"] != "platform" or not (folder / "visual.json").is_file():
        raise ValueError("Use a locked platform study")
    result = []
    for row in read(folder / "anonymous.json"):
        case = folder / row["case"]
        source = case / "inputs"
        model = source / "building.json"
        brief = source / "brief.json"
        plan = case / (row["slot"] + "-plan.json")
        z = dict(case=row["case"], slot=row["slot"], evaluated=False)
        if row["passed"]:
            hashes = [digest(model), digest(brief)]
            c = next(t for t in info["cases"] if t["case"] == row["case"])
            if (
                hashes != [c["input"], info["brief"]]
                or digest(plan) != row["plan_sha256"]
            ):
                raise ValueError("Input or solution changed")
            z.update(trial(read(model), read(brief), read(plan), hashes))
        result.append(z)
    return dict(
        scope="Virtual checks after visual lock. One offset at a time, one filter allowance at a time. No change to the frozen grades.",
        results=result,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paired", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = replay(args.paired)
    with args.output.open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
