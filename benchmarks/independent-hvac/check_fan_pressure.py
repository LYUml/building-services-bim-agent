"""Audit pressure reductions and rollbacks. Keep all fixed-task comfort failures."""

import json
from pathlib import Path
import sys

from pypdf import PdfReader
from check_program import read, require, sha
from check_schedule import replay, match


def verify(root):
    info = read(root / "issue.json")
    require(sha(root / "plan.json") == info["sha256"]["Proposal"], "Choice")
    require(sha(root / "Performance.pdf") == info["report_sha256"], "Report")
    study = read(root / "plan.json")["control_study"]
    tuning = study["ventilation_pressure"]
    require(tuning["field_verified"] is False, "Do not claim commissioning")
    first = tuning["baseline"]
    selected = study["selected"]
    modes = ["base", "near_rating"]
    traces = {m: {} for m in modes}
    baseline = {m: replay(root, m, first, observed=traces[m]) for m in modes}
    installed = {m: replay(root, m) for m in modes}
    protected = set().union(*(s["failed"] for s in baseline.values()))
    pending = {
        k: q["proposed_pa"]
        for k, q in tuning["options"].items()
        if q["proposed_pa"] < q["initial_pa"]
    }
    require(not protected.intersection(pending), "Changed a failed room")
    retained = {}
    expected = first
    rejected = []
    for row in tuning["trials"]:
        n = row["index"]
        trial = study["attempts"][n]
        require(pending and pending == trial["fan_pa"], "Partial rollback")
        blocked = set()
        for m in modes:
            observed = {}
            actual = replay(root, m, n, observed=observed)
            old = baseline[m]
            for key, v in actual["rooms"].items():
                past = old["rooms"][key]
                if (
                    any(
                        x < y
                        for x, y in zip(v["inside_h"], past["inside_h"], strict=True)
                    )
                    or v["unmet_h"] > past["unmet_h"] + 1e-6
                ):
                    if key in pending:
                        blocked.add(key)
                    else:
                        require(n != selected, "Protected room regressed")
                if "occupied_sha256" in trial["cases"][m]:
                    lost = any(
                        a == "P" and b != "P"
                        for test, q in observed[key].items()
                        for a, b in zip(
                            traces[m][key][test]["states"], q["states"], strict=True
                        )
                    )
                    if lost:
                        require(n != selected, "Fan trim lost an occupied hour")
                        if key in pending:
                            blocked.add(key)
            if n == selected:
                require(actual["rooms"] == installed[m]["rooms"], "Applied trial")
                require(set(actual["failed"]) <= set(old["failed"]), "New failure")
                require(
                    actual["metrics"]["hvac_kwh"] < old["metrics"]["hvac_kwh"]
                    and actual["metrics"]["peak_kw"]
                    <= old["metrics"]["peak_kw"] + 1e-6,
                    "Annual or peak regression",
                )
                for key in ("peak_kw", "hvac_kwh"):
                    match(actual["metrics"][key], installed[m]["metrics"][key], key)
        require(
            blocked == set(row["blocked"]) and blocked <= set(pending),
            "Unexplained zone rollback",
        )
        if blocked:
            rejected.extend(sorted(blocked))
            pending = {k: v for k, v in pending.items() if k not in blocked}
        elif not row["reasons"]:
            retained = pending
            expected = n
            pending = {}
        else:
            pending = {}
    require(
        not pending and retained == tuning["selected_pa"] and selected == expected,
        "Decision",
    )
    text = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(root / "Performance.pdf").pages
        ).split()
    )
    require("Outdoor fan pressure and balancing" in text, "Pressure report")
    require(
        f"Rooms to review at either air speed or for unmet hours {len(installed['near_rating']['failed'])} total"
        in text,
        "Rating comfort summary",
    )
    result = {}
    for m, label in zip(modes, ("Primary", "Rating"), strict=True):
        pre, post = [t[m]["metrics"] for t in (baseline, installed)]
        change = post["hvac_kwh"] - pre["hvac_kwh"]
        require(
            f"{label} Annual electricity change {change:+.2f} kWh" in text,
            "Report change",
        )
        result[m] = dict(
            change_kwh=round(change, 6),
            peak_kw=post["peak_kw"],
            failed=installed[m]["failed"],
        )
    return dict(
        selected=retained,
        protected=sorted(protected),
        reverted=rejected,
        results=result,
        acceptable=not any(v["failed"] for v in installed.values()),
    )


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), allow_nan=False))
