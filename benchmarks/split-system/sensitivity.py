"""Post-freeze sensitivity only. Do not change any plan, acceptance limit or blind score."""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
from itertools import product
from pathlib import Path
import runpy
import hashlib


def read(path):
    return json.loads(path.read_bytes().decode("utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sample(model, brief, submission, hashes, judge):
    # Change only virtual fan resistance or virtual indoor set-out. ODU stays fixed.
    result = {}
    decision = judge(model, brief, submission, hashes)
    if not decision["passed"]:
        return {"applicable": False, "reason": "Original design outside primary limits"}
    for loss in (0.0, 2.5, 5.0, 7.5, 10.0):
        b = deepcopy(brief)
        b["split"]["filter_allowance_pa"] = loss
        r = judge(model, b, submission, hashes)
        z = list(r["details"].values())
        result[str(loss)] = dict(
            score=round(r["quality"], 6),
            failures=r["failures"],
            min_delivery=round(min(t["loaded_lps"] / t["lps"] for t in z), 6),
            min_cover=round(min(t["filtered"] for t in z), 6),
            mean_cover=round(sum(t["filtered"] for t in z) / len(z), 6),
        )
    totals = []
    failures = {}
    n = len(submission["choices"])
    if n > 5:
        raise ValueError("Calibration envelope restricted to study size")
    # Independent errors towards or away from the facade, all corner combinations plus zero.
    for steps in product((-0.02, 0.0, 0.02), repeat=n):
        changed = deepcopy(submission)
        for z, shift in zip(changed["choices"], steps, strict=True):
            z["depth_m"] = round(z["depth_m"] + shift, 10)
        r = judge(model, brief, changed, hashes)
        if r["passed"]:
            totals.append(r["quality"])
        else:
            for label in r["failures"]:
                failures[label] = failures.get(label, 0) + 1
    return dict(
        applicable=True,
        filter_pa=result,
        depth_20mm=dict(
            total=3**n,
            passed=len(totals),
            failed_checks=failures,
            min_valid=round(min(totals), 6) if totals else None,
            max_valid=round(max(totals), 6) if totals else None,
        ),
    )


def calculate(paired, judge):
    records = read(paired / "anonymous.json")
    frozen = read(paired / "frozen.json")
    scores = []
    for e in records:
        f = paired / e["case"]
        m = f / "inputs/building.json"
        b = f / "inputs/brief.json"
        s = f / (e["slot"] + "-plan.json")
        if not e["plan_sha256"] or not e["passed"]:
            continue
        if (
            sha(s) != e["plan_sha256"]
            or sha(m)
            != next(r["input"] for r in frozen["cases"] if r["case"] == e["case"])
            or sha(b) != frozen["brief"]
        ):
            raise ValueError("Altered submission")
        trial = sample(read(m), read(b), read(s), [sha(m), sha(b)], judge)
        if abs(e["quality"] - trial["filter_pa"]["5.0"]["score"]) > 0.000001:
            raise ValueError("Mismatch at nominal allowance")
        scores.append(dict(case=e["case"], slot=e["slot"], **trial))
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paired", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--judge", type=Path, default=Path(__file__).with_name("judge.py")
    )
    args = parser.parse_args()
    scores = calculate(args.paired, runpy.run_path(str(args.judge))["review"])
    with args.out.open("x") as f:
        json.dump(scores, f, indent=2, allow_nan=False)
    print("Post-freeze diagnostics", len(scores))
