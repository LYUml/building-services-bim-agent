"""Reconcile the published room study with its visual log and optionally its original files."""

import argparse
from collections import Counter
import hashlib
import json
from math import isclose
from pathlib import Path

HERE = Path(__file__).resolve().parent


def require(ok, detail):
    if not ok:
        raise ValueError("Room study evidence mismatch: " + detail)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def visual(records, submissions):
    expected = Counter(
        h
        for r in submissions
        for h in [r["independent"]["report"], *r["independent"]["plots"]]
    )
    require(Counter(v["sha256"] for v in records) == expected, "visual files")
    require(
        all(v["accepted"] is True and v["note"].strip() for v in records), "inspection"
    )


def match_native(folder, model, row):
    from readback import read, verify

    extracted = verify(folder, read(model)["zones"])
    require(all(row["independent"][k] == v for k, v in extracted.items()), "readback")
    require(sha(folder / "energy/annual.json") == row["annual_sha256"], "annual")
    for sheet in row["sheets"]:
        require(sha(folder / sheet["name"] / "Drawing.dwg") == sheet["sha256"], "DWG")
    if "bcf_sha256" in row:
        require(
            sha(folder / "Coordination/Coordination.bcf") == row["bcf_sha256"], "BCF"
        )


def check(data, paired=None, targeted=None):
    require(bool(paired) == bool(targeted), "supply both native paths or neither")
    require(data["construction_approved"] is False, "scope")
    rows = data["results"]
    follow = data["post_freeze"]
    for attempt in (data, follow):
        setup = attempt["setup"]
        require(
            setup["exit_code"] == 0
            and setup["revit_exit_codes"] == [0]
            and not any(setup["prior_tools_on_path"].values()),
            "setup",
        )
    visual(data["visual"], rows)
    visual(follow["visual"], [follow])
    sites = set()
    require(len(rows) == 6, "submission count")
    for case in ("case-1", "case-2", "case-3"):
        pair = [r for r in rows if r["case"] == case]
        require(
            len(pair) == 2
            and {r["arm"] for r in pair} == {"bsa", "stock"}
            and {r["slot"] for r in pair} == {"A", "B"},
            "pair",
        )
        require(
            all(
                pair[0][k] == pair[1][k]
                for k in (
                    "input_sha256",
                    "building",
                    "site",
                    "rooms",
                    "areas",
                    "floors",
                )
            ),
            "common input",
        )
        sites.add(pair[0]["site"])
        for r in pair:
            x = r["independent"]
            require(
                r["inputs_unchanged"]
                and r["exit_code"] == 0
                and r["passed"]
                and not r["failures"]
                and r["checks"] == 3 + 6 * r["rooms"],
                "design",
            )
            require(
                r["completed"]
                and r["plots_pass"]
                and x["rooms"] == r["rooms"]
                and x["editable"] == 5 * x["rooms"]
                and x["physical_edges"] == 4 * x["rooms"]
                and len(x["plots"]) == r["floors"] == len(r["sheets"]),
                "delivery",
            )
            require(
                r["hours"] == 8760
                and not any(r["energy_warnings"].values())
                and not x["warnings"]
                and abs(r["electricity_kwh"] - x["kwh"]["base"]) < 0.001,
                "annual check",
            )
            require(
                r["nominal_reviews"] == x["checks_failed"]
                and not x["review"]
                and r["limited_pass"] == (not r["nominal_reviews"])
                and r["pmv_ok"] + len(r["nominal_reviews"]) == r["rooms"]
                and r["sensitivity_ok"] + len(r["air_speed_review"]) == r["rooms"],
                "screen",
            )
            require(not r["diagnostic"]["unresolved"], "component identity")
            if paired:
                path = paired / case
                model = path / "inputs/building.json"
                folder = path / (r["slot"] + "-issue")
                require(
                    sha(model) == r["input_sha256"]
                    and sha(path / "inputs/brief.json") == data["brief"]
                    and sha(folder / "plan.json") == r["plan_sha256"],
                    "submitted files",
                )
                match_native(folder, model, r)
    require(len(sites) == 3, "site split")
    p = next(
        r for r in rows if r["arm"] == "bsa" and r["building"] == follow["building"]
    )
    require(
        follow["prior_plan_sha256"] == p["plan_sha256"]
        and follow["original_sha256"] == p["independent"]["model"]
        and follow["source_sha256"] == p["input_sha256"]
        and follow["initial_kwh"] == p["electricity_kwh"]
        and isclose(
            follow["targeted_kwh"] - follow["initial_kwh"], follow["change_kwh"]
        )
        and abs(follow["targeted_kwh"] - follow["independent"]["kwh"]["base"]) < 0.001,
        "conditional comparison",
    )
    require(
        set(follow["zones"]) == set(p["nominal_reviews"])
        and all(
            v["before"] < 0.8 <= v["after"] and v["meets"]
            for v in follow["zones"].values()
        )
        and follow["main_comfort"] == p["rooms"]
        and follow["air_speed_review"] == p["air_speed_review"]
        and not follow["unresolved"]
        and not any(follow["warnings"].values())
        and follow["construction_approved"] is False,
        "option scope",
    )
    if paired:
        require(sha(paired / "climate.epw") == data["weather_sha256"], "weather")
        require(sha(targeted / "plan.json") == p["plan_sha256"], "unchanged plan")
        match_native(targeted, paired / p["case"] / "inputs/building.json", follow)
    totals = {}
    for arm in ("bsa", "stock"):
        grp = [r for r in rows if r["arm"] == arm]
        totals[arm] = {
            k: sum(r[k] for r in grp)
            for k in (
                "checks",
                "limited_pass",
                "rooms",
                "pmv_ok",
                "sensitivity_ok",
                "duct_m",
                "design_seconds",
                "delivery_seconds",
                "electricity_kwh",
            )
        }
        totals[arm]["combined_seconds"] = (
            totals[arm]["design_seconds"] + totals[arm]["delivery_seconds"]
        )
    return dict(
        totals,
        time_reduction_percent={
            k: 100 * (1 - totals["bsa"][k] / totals["stock"][k])
            for k in ("design_seconds", "combined_seconds")
        },
        follow_up_kwh_delta=follow["change_kwh"],
        native_files_rechecked=bool(paired),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paired", type=Path)
    parser.add_argument("--targeted", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            check(
                json.loads((HERE / "evidence.json").read_bytes()),
                args.paired,
                args.targeted,
            ),
            indent=2,
        )
    )
