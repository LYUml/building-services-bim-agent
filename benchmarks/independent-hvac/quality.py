"""Anonymous paired engineering comparison. All materiality values are study choices."""

import argparse
import json
import math
from pathlib import Path
from statistics import fmean

from parity import read, require
from seals import CASES, ROUNDS, SLOTS, reveal


# Minimum absolute improvement and fraction of the higher value. A material
# advantage must persist after the change. Time is never an engineering metric.
SCALES = {
    "hvac_kwh": (50.0, 0.05),
    "peak_kw": (0.25, 0.05),
    "comfort_pct": (3.0, 0),
    "unmet_h": (12.0, 0),
    "receptor_dba": (3.0, 0),
    "duct_skin_m2": (2.0, 0.1),
}
CORE = set(SCALES) - {"duct_skin_m2"}
AUX = ("duct_m", "pipe_m", "equipment", "terminal_paths", "supply_m3h")
GATES_BY_GROUP = {
    "eligibility": ("independence",),
    "engineering": (
        "loads",
        "airflow",
        "selection",
        "distribution",
        "clearance",
        "sound",
        "comfort",
        "annual",
        "outdoor",
        "refrigerant",
        "condensate",
    ),
    "delivery": ("scope", "native", "drawings", "report"),
    "change": ("change",),
}


def numeric(x):
    return type(x) in (int, float) and math.isfinite(x)


def evaluate(submission, review, verdict, attempt):
    """Called before reveal. Empty deliveries and failed attempts stay in the denominator."""
    gates = verdict["gates"]
    checks = {
        name: {k: gates[k]["status"] for k in keys if k in gates}
        for name, keys in GATES_BY_GROUP.items()
    }
    require(set(gates) == {k for row in checks.values() for k in row}, "Ungrouped gate")
    failed = {k: row["status"] for k, row in gates.items() if row["status"] != "pass"}
    elapsed = None
    operator = submission.parent / "operator"
    if "timing.json" in attempt["operator"]:
        elapsed = read(operator / "timing.json")["elapsed_s"]
        require(numeric(elapsed) and elapsed > 0, "Invalid timed record")
    entry = dict(
        entry=verdict["entry"],
        checks=checks,
        elapsed_s=elapsed,
        failed=failed,
        valid=not failed,
    )
    if not failed:
        from measurements import observe

        require(elapsed is not None, "Preserve the operator timing")
        entry.update(observe(submission, review, attempt))
    return entry


def compare_metrics(a, b):
    """Keep the native units and the denominator. dB and percentage points stay additive."""
    result = {}
    for k in (*SCALES, *AUX):
        x, y = a[k], b[k]
        require(numeric(x) and numeric(y), "Invalid quantity " + k)
        delta = x - y
        row = dict(first=x, second=y, delta=delta)
        if k not in ("receptor_dba", "comfort_pct"):
            row["relative_pct"] = 100 * delta / y if y else None
        if k in SCALES:
            minimum, rate = SCALES[k]
            limit = max(minimum, rate * max(x, y))
            improvement = delta if k == "comfort_pct" else -delta
            material = (
                0 if abs(improvement) < limit - 1e-9 else (1 if improvement > 0 else -1)
            )
            row.update(
                threshold=limit,
                material=material,
                signed_units=max(-2, min(2, improvement / limit)) if material else 0,
            )
        result[k] = row
    return result


def pair(first, second):
    require(set(first) == set(second) == set(ROUNDS), "Both issues required")
    result = dict(valid=False, outcome="ineligible", first=first, second=second)
    if not all(r["valid"] for group in (first, second) for r in group.values()):
        return result
    if any(first[p]["basis"] != second[p]["basis"] for p in ROUNDS):
        return dict(result, outcome="incomparable")
    metrics = {
        p: compare_metrics(first[p]["values"], second[p]["values"]) for p in ROUNDS
    }

    def persistent(sign):
        return sorted(
            k for k in CORE if all(metrics[p][k]["material"] == sign for p in ROUNDS)
        )

    leads = persistent(1)
    trails = persistent(-1)
    directions = {row[k]["material"] for row in metrics.values() for k in SCALES}
    outcome = "tie"
    if 1 in directions and -1 in directions:
        outcome = "trade-off"
    elif leads:
        outcome = "first"
    elif trails:
        outcome = "second"
    elif directions != {0}:
        outcome = "limited"
    score = fmean(row[k]["signed_units"] for row in metrics.values() for k in SCALES)
    return dict(
        result,
        valid=True,
        metrics=metrics,
        first_persistent=leads,
        second_persistent=trails,
        outcome=outcome,
        mean_advantage=score,
    )


def compare_all(records, mapping):
    require(
        set(mapping) == set(CASES)
        and all(
            set(row) == set(SLOTS) and set(row.values()) == {"augmented", "control"}
            for row in mapping.values()
        ),
        "Invalid party labels",
    )
    require(
        set(records)
        == {
            "/".join((phase, case, s))
            for case in CASES
            for phase in ROUNDS
            for s in SLOTS
        },
        "Keep all attempts",
    )
    cases = {}
    for case in CASES:
        arms = {
            party: {p: records["/".join((p, case, s))] for p in ROUNDS}
            for s, party in mapping[case].items()
        }
        cases[case] = pair(arms["augmented"], arms["control"])
    valid = [v for v in cases.values() if v["valid"]]
    wins = sum(v["outcome"] == "first" for v in valid)
    losses = sum(v["outcome"] == "second" for v in valid)
    accepted = {
        label: sum(all(v[arm][p]["valid"] for p in ROUNDS) for v in cases.values())
        for label, arm in (("augmented", "first"), ("control", "second"))
    }
    means = dict(
        paired=fmean(v["mean_advantage"] for v in valid) if valid else None,
        overall=fmean(v.get("mean_advantage", 0) for v in cases.values()),
    )
    conditions = dict(
        all_augmented=accepted["augmented"] == 3,
        paired=len(valid) >= 2,
        wins=wins >= 2,
        positive_means=means["overall"] > 0
        and means["paired"] is not None
        and means["paired"] > 0,
        same_conditions=not any(v["outcome"] == "incomparable" for v in cases.values()),
    )
    return dict(
        roles=dict(first="augmented", second="control"),
        cases=cases,
        accepted=accepted,
        pairs=len(valid),
        wins=wins,
        losses=losses,
        mean_advantage=means,
        conditions=conditions,
        comparison_pass=all(conditions.values()),
    )


def result(root, draw_hash, review):
    labels = reveal(root, draw_hash, review)
    return compare_all(read(root / "reviews.json")["observations"], labels)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("draw")
    p.add_argument("review")
    args = p.parse_args()
    print(
        json.dumps(result(args.root, args.draw, args.review), indent=2, allow_nan=False)
    )
