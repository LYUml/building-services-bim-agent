"""Read-only comparison of two KIT development issues and repeated BCF reviews."""

import json
import math
from pathlib import Path
import sys

from check_details import check
from check_program import read, require, sha


def physical(folder):
    data = read(folder / "issued/reopened.json")
    items = {}
    for group in data["items"], data["services"]["items"]:
        for k, v in group.items():
            v.pop("uid")
            v["ports"].sort(key=lambda p: (p["owners"], p["xyz"]))
            if k in items:
                continue
            items[k] = v
    return items


def changed(before, after, mark):
    require(set(before) == set(after) and len(before) == 40, "physical inventory")
    require(
        [k for k in before if before[k] != after[k]] == [mark], "other physical change"
    )

    def unchanged(v):
        return {
            k: y for k, y in v.items() if k not in ("selection", "diffuser_solids_mm")
        }

    require(unchanged(before[mark]) == unchanged(after[mark]), "siting or duty changed")


def replay(folder, findings):
    result = check(folder / "issued")
    d = folder / "network-review"
    record = read(d / "review.json")
    require(
        sha(d / "Coordination.bcf") == record["bcf_sha256"]
        and record["topics_reopened"] == len(findings),
        "BCF",
    )
    actual = sorted((i["rule"], i["ids"][0]) for i in record["issues"])
    require(actual == sorted(findings), "review locations")
    return dict(native=result, repeated_review=actual, bcf_sha256=record["bcf_sha256"])


def unchanged_energy(p, q):
    def results(folder):
        a = read(folder / "issued/energy/annual.json")
        for k in ("base", "alternative", "reference", "near_rating"):
            a[k].pop("sql_sha256")
        return a

    old, new = results(p), results(q)
    require(old == new, "annual comparison")
    return new["base"]["total_kwh"]


def interpolate(table, flow):
    cfm = flow / 0.4719474432
    for (a, r, p), (b, s, q) in zip(table, table[1:]):
        if a <= cfm <= b:
            t = (cfm - a) / (b - a)
            return (r + t * (s - r)) * 0.3048, (p + t * (q - p)) * 249.08891
    raise ValueError("flow outside table")


def close(x, y):
    require(abs(x - y) < 1e-7, f"expected {x}, found {y}")


def room207(folder, table):
    issue = folder / "issued"
    row = read(issue / "verified.json")[0]
    air = read(issue / "services.json")["rooms"]["Z001"]["air"]
    term = physical(folder)["S001"]
    (port,) = term["ports"]
    require(
        term["writable_flow"] and port["owners"] == ["BS001"] and port["connected"],
        "connected",
    )
    close(port["mm"], 355.6)
    close(term["airflow"], 263 * 3.6)
    x, y, z = term["xyz"]
    grid = [(33.16 + 0.12 * i, 2.36 + 0.12 * j) for i in range(72) for j in range(37)]

    def fraction(radius, dx=0):
        return sum(
            round(math.dist((x + dx, y), p), 6) <= round(radius, 6) for p in grid
        ) / len(grid)

    rated = []
    for q, k in zip((222, 243, 263), row["speed_checks"], strict=True):
        radius, dp = interpolate(table, q)
        ratio = fraction(radius)
        close(q, k["q_lps"])
        close(ratio, k["coverage"])
        close(dp, k["terminal_pa"])
        rated.append(ratio)

    def base(q):
        v = q / 1000 / (math.pi * 0.1778**2)
        return (
            (1.6 + 0.023 * 0.30 / 0.3556) * 0.6 * v * v
            + 5 * (q / 263) ** 2
            + interpolate(table, q)[1]
        )

    trim = 40.074 - base(263)
    close(trim, air["trim_pa"])
    close(base(263), air["path_pa"])
    low = air["low_fan"]["loaded"]
    q = low["lps"]
    require(205 <= q <= 210 and not air["field_verified"], "loaded low tap")
    available = 32.02 - 0.232 * (q - 205)
    close(available, base(q) + (trim + 10) * (q / 263) ** 2)
    close(available, low["fan_pa"])
    radius, _ = interpolate(table, q)
    close(fraction(radius), low["coverage"])
    return dict(
        model=term["selection"],
        rated_coverage=rated,
        path_pa=base(263),
        trim_pa=trim,
        l_loaded_lps=q,
        l_loaded_coverage=fraction(radius),
        worst_across_offsets=min(fraction(radius, d) for d in (-0.02, 0, 0.02)),
        indoor_catalogue_dba=air["indoor_catalogue_dba"],
        nc_upper=air["terminal_nc_upper"],
    )


def verify(old, new):
    a, b = physical(old), physical(new)
    changed(a, b, "S001")
    require(
        a["S001"]["selection"] == "TMRA" and b["S001"]["selection"] == "TMS24", "panel"
    )
    p = b["S001"]["diffuser_solids_mm"]
    for part, dims in zip(
        p,
        [
            (496, 496, -201.575, 208),
            (603.25, 603.25, -331.75, -236.5),
            (301.625, 301.625, -236.5, -201.575),
            (18, 375.6, -187.8, 187.8),
        ],
        strict=True,
    ):
        for actual, expected in zip(part[:4], dims, strict=True):
            close(actual, expected)
    clearance = b["S001"]["xyz"][2] - 3 + min(part[2] for part in p) / 1000
    close(clearance, 2.14825)
    change = read(new / "issued/revision.json")
    require(
        change["rooms"]["Z001"]["terminal_only"]
        and change["previous"] == change["current"],
        "change",
    )
    before = [(425, 10, 0.021), (530, 13, 0.033), (635, 15, 0.047)]
    after = [(393, 11, 0.027), (471, 14, 0.038), (550, 16, 0.052), (628, 18, 0.068)]
    upper = 37 * (math.floor(2 * interpolate(before, 222)[0] / 0.12) + 1)
    goal = math.ceil(0.82 * 72 * 37)
    plans = read(new / "issued/plan.json")["outlet_review"]["Z001"]
    require(
        upper < goal == plans["required_points"]
        and upper == plans["options"]["TMRA"]["tests"][0]["upper_points"],
        "grid",
    )
    left = [("low_fan_reach", "S003")]
    return dict(
        scope="KIT development, modelled reach and dry envelope only. No commissioning or comparative credit.",
        before=replay(old, left + [("low_fan_reach", "S001"), ("speed_range", "S001")]),
        after=replay(new, left),
        required_points=goal,
        previous_upper_points=upper,
        changed=["S001"],
        unchanged_marks=len(a) - 1,
        original=room207(old, before),
        revised=room207(new, after),
        dry_clearance_m=clearance,
        uninsulated_gap_mm=p[3][2] - p[2][3],
        outdoor_peak_dba=change["current"]["peak_dba"],
        unchanged_annual_kwh=unchanged_energy(old, new),
    )


if __name__ == "__main__":
    print(json.dumps(verify(*map(Path, sys.argv[1:])), indent=2, allow_nan=False))
